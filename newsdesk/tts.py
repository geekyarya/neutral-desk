"""Step 5: free offline voice with Piper."""
import wave
from pathlib import Path

import numpy as np
import requests

from .config import ROOT

HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"


def ensure_voice(voice):
    models = ROOT / "models"
    models.mkdir(exist_ok=True)
    onnx = models / (Path(voice).name + ".onnx")
    for f, suffix in ((onnx, ".onnx"), (onnx.with_suffix(".onnx.json"), ".onnx.json")):
        if not f.exists():
            print(f"Downloading voice {f.name}...")
            r = requests.get(HF + voice + suffix, timeout=300)
            r.raise_for_status()
            f.write_bytes(r.content)
    return onnx


OUT_SR = 24000  # every voice track is written at this rate, whichever engine made it


def _ffmpeg_audio(audio, sr_in, chain):
    import subprocess
    p = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(sr_in), "-ac", "1", "-i", "-",
                        "-af", chain, "-ar", str(OUT_SR), "-f", "s16le", "-"],
                       input=audio.tobytes(), capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.int16)


class Speaker:
    """Text to speech. Engines:
      edge   - Microsoft Edge neural Hindi voice (free, no key, no daily quota, one consistent voice)
      gemini - Gemini speech model with acting directions (natural, expressive; uses GEMINI_API_KEY)
      piper  - offline Piper voice (always available; the last fallback)
    """

    def __init__(self, cfg):
        from .persona import persona
        self.cfg, self.t = cfg, cfg["tts"]
        self.pz = persona(cfg)
        self.engine = self.pz.get("tts_engine", self.t.get("engine", "piper"))
        self.gemini_off = False
        self.edge_off = False
        self.pinned = None  # when set, only this Gemini speech model is used (keeps one voice per episode)
        self.variant = 0    # prompt style for the voice; stepped down if the voice reads its instructions
        self._piper_voice = None
        self.last_engine = None
        self.last_spans = []

    # ---------------- Gemini (expressive) ----------------
    def _gemini_models(self):
        import os
        import requests
        if hasattr(self, "_models"):
            return self._models
        wanted = list(self.t.get("gemini_models", []))
        try:  # also discover whatever speech models this key can use
            r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", timeout=30,
                             headers={"x-goog-api-key": os.environ.get("GEMINI_API_KEY", "")},
                             params={"pageSize": 200})
            found = [m["name"].split("/")[-1] for m in r.json().get("models", []) if "tts" in m["name"]]
            wanted += [m for m in found if m not in wanted]
            print(f"   speech models available: {', '.join(found) or 'none'}")
        except Exception:
            pass
        self._models = wanted
        return wanted

    def _prompt(self, text, mood):
        """What is sent to the speech model. The acting notes must never be spoken, so they are kept apart from the
        words to say. Variant 0: labelled director's notes + TRANSCRIPT marker. 1: a short 'Say ...:' line.
        2: just the words (used if the voice still reads its instructions aloud)."""
        notes = (self.pz.get("tts_styles", {}).get(mood) or self.pz.get("tts_styles", {}).get("default", "")).strip()
        if not notes or self.variant >= 2:
            return text
        if self.variant == 1:
            return f"Say in this manner ({notes}):\n{text}"
        return ("# AUDIO PROFILE: Prime-time news anchor\n"
                "## THE SCENE: A busy Indian TV news studio.\n"
                "### DIRECTOR'S NOTES (never speak these)\n"
                f"{notes}\n"
                "Language: Hindi, with natural Indian rhythm.\n"
                "Speak ONLY the words under TRANSCRIPT, exactly as written.\n"
                "#### TRANSCRIPT\n"
                f"{text}")

    def _reads_instructions(self, pcm, rate):
        """Listen to the first seconds of a clip: does the voice read out stage directions (like 'read this in
        Hindi as ...')? Returns False when unsure or when the check itself can't run."""
        import base64
        import io
        import json
        import os
        import wave
        import requests
        key = os.environ.get("GEMINI_API_KEY")
        if not key or len(pcm) < rate:
            return False
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm[: rate * 8].tobytes())
        body = {"contents": [{"parts": [
            {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(buf.getvalue()).decode()}},
            {"text": "This is the opening of a Hindi news clip. Does the speaker say any sentence in ENGLISH that "
                     "sounds like an instruction to a voice actor (for example 'read this in Hindi', 'say it "
                     "loudly', 'as a news anchor', 'transcript', 'audio profile')? Single English words or names "
                     "inside the Hindi news do not count. Answer JSON: {\"reads_instructions\": true or false}"}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
        llm = self.cfg.get("llm", {})
        for model in [llm.get("gemini_model", "gemini-flash-latest"), *llm.get("gemini_fallback_models", [])]:
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key}, json=body, timeout=60)
                if r.ok:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    leak = bool(json.loads(txt).get("reads_instructions"))
                    print(f"   voice check ({model}): {'READS INSTRUCTIONS ALOUD' if leak else 'clean'}")
                    return leak
            except Exception:
                continue
        print("   voice check: could not run (treated as clean)")
        return False

    def _gemini(self, text, mood):
        import base64
        import os
        import re
        import time
        import requests
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("no GEMINI_API_KEY")
        body = {"contents": [{"parts": [{"text": self._prompt(text, mood)}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": self.pz.get("gemini_voice", "Fenrir")}}}}}
        last = None
        for model in ([self.pinned] if self.pinned else self._gemini_models()):
            for attempt in range(3):
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key}, json=body, timeout=300)
                if r.ok:
                    cand = (r.json().get("candidates") or [{}])[0]
                    parts = (cand.get("content") or {}).get("parts") or []
                    part = next((p_["inlineData"] for p_ in parts if "inlineData" in p_), None)
                    if part:
                        rate = int((re.search(r"rate=(\d+)", part.get("mimeType", "")) or [0, 24000])[1])
                        pcm = np.frombuffer(base64.b64decode(part["data"]), dtype=np.int16)
                        self.last_engine = f"gemini:{model}"
                        if self.variant < 2 and self._reads_instructions(pcm, rate):
                            self.variant += 1  # sticky: the same prompt style would leak again
                            print(f"   the voice read its instructions aloud; switching to prompt style {self.variant}")
                            return self._gemini(text, mood)
                        return pcm, rate
                    # empty answer (it happens now and then, or a filter tripped): retry, then the next model
                    last = f"{model}: no audio (finishReason={cand.get('finishReason')})"
                    print(f"   {last}; retrying")
                    if attempt < 2:
                        time.sleep(3)
                        continue
                    break
                last = f"{model}: HTTP {r.status_code} {r.text[:160]}"
                if r.status_code == 429 and "PerDay" not in r.text and attempt < 2:
                    time.sleep(25)  # per-minute limit: wait and retry
                    continue
                break  # retired, not allowed, or out of daily quota: try the next model
        raise RuntimeError(last or "no Gemini speech model available")

    # ---------------- Piper (offline fallback) ----------------
    def _piper(self, text):
        from piper import PiperVoice
        from piper.config import SynthesisConfig
        if self._piper_voice is None:
            self._piper_voice = PiperVoice.load(str(ensure_voice(self.t["voice"])))
        v = self._piper_voice
        syn = SynthesisConfig(length_scale=self.pz.get("length_scale", self.t["length_scale"]))
        sr = v.config.sample_rate
        if not self.pz.get("emphasis"):
            return np.concatenate([c.audio_int16_array for c in v.synthesize(text, syn_config=syn)]), sr
        # same voice throughout; exclamations are only a little louder, with smooth fades (no pitch change)
        import re
        parts = []
        fade = int(sr * 0.03)
        for sent in [x for x in re.split(r"(?<=[!?।.])\s+", text) if x.strip()]:
            a = np.concatenate([c.audio_int16_array for c in v.synthesize(sent, syn_config=syn)]).astype(np.float32)
            if sent.rstrip().endswith("!") and len(a) > 2 * fade:
                gain = np.full(len(a), 1.4, np.float32)
                gain[:fade] = np.linspace(1, 1.4, fade)
                gain[-fade:] = np.linspace(1.4, 1, fade)
                a = a * gain
            parts += [np.clip(a, -32767, 32767).astype(np.int16), np.zeros(int(sr * 0.06), np.int16)]
        self.last_engine = "piper"
        return np.concatenate(parts), sr

    # ---------------- Edge neural voice (free, consistent) ----------------
    EDGE_PROSODY = {  # mood -> (speed change on top of the base speed, pitch) for the Edge voice
        "story": (0, 0), "intro": (0, 2), "calm": (0, 0), "angry": (8, 4), "upbeat": (5, 2), "somber": (-8, -2),
        "serious": (-12, -4), "hushed": (-25, -8), "default": (0, 0),
    }
    REVEAL = ("लेकिन", "मगर", "पर ", "तभी", "अचानक", "आखिर", "सच ये है", "असल में", "हालांकि")
    GRIM = ("मौत", "मृत", "हादसा", "निधन", "शहीद", "हिंसा", "लाश", "भूकंप", "बाढ़", "हमला", "घायल")
    HYPE = ("रिकॉर्ड", "शानदार", "जीत", "बंपर", "धमाका", "कमाल", "ऐतिहासिक", "जबरदस्त", "छा गए", "सबसे बड़ा")

    def prosody_plan(self, text, mood):
        """Split a script into chunks, each with its own speed/pitch/volume and a pause after it, so the voice
        follows the content: hook slower, questions lifted, numbers clear, grim words low and slow, hype words
        brighter, reveals slowed, and a settled last line."""
        import re
        sents = [x.strip() for x in re.split(r"(?<=[।.!?])\s+", text.strip()) if x.strip()]
        base_delta, base_pitch = self.EDGE_PROSODY.get(mood, self.EDGE_PROSODY["default"])
        solemn = mood in ("serious", "hushed", "somber")
        plan = []
        for i, sent in enumerate(sents):
            dr, dp, dv, pause = base_delta, base_pitch, 0, 0.12
            if sent.endswith("?"):
                dp += 4; dr -= 3; pause = 0.22
            if sent.endswith("!") and not solemn:
                dr += 6; dp += 3; dv += 8
            if re.search(r"\d|₹|%", sent):
                dr -= 8  # numbers: slower and clearer
            if any(w in sent for w in self.GRIM):
                dr -= 14; dp -= 4; dv -= 5; pause = 0.35
            elif any(w in sent for w in self.HYPE) and not solemn:
                dr += 5; dp += 2; dv += 5
            if any(sent.startswith(w) or (" " + w) in sent[:14] for w in self.REVEAL):
                dr -= 6
                if plan:
                    plan[-1]["pause"] = max(plan[-1]["pause"], 0.28)  # a beat before the turn
            if i == 0:
                dr -= 4; dp += 1  # the hook
            if i == len(sents) - 1 and len(sents) > 2:
                dr -= 6; dp -= 2; pause = 0.3  # the landing line
            plan.append({"text": sent, "dr": max(-30, min(15, dr)), "dp": max(-9, min(6, dp)),
                         "dv": max(-10, min(10, dv)), "pause": pause})
        merged = []  # fewer requests: neighbours with the same delivery are voiced together
        for item in plan:
            if merged and all(merged[-1][k] == item[k] for k in ("dr", "dp", "dv")) and merged[-1]["pause"] <= 0.15:
                merged[-1]["text"] += " " + item["text"]
                merged[-1]["pause"] = item["pause"]
            else:
                merged.append(dict(item))
        return merged

    def _edge_chunk(self, text, rate, pitch, volume):
        import asyncio
        import subprocess
        import time

        import edge_tts
        voice = self.t.get("edge_voice", "hi-IN-MadhurNeural")

        async def run():
            data = b""
            async for chunk in edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume).stream():
                if chunk["type"] == "audio":
                    data += chunk["data"]
            return data

        last = None
        for attempt in range(5):
            time.sleep(0.8 if attempt == 0 else 3 * attempt + 2)  # the free service throttles rapid requests
            try:
                mp3 = asyncio.run(run())
                if len(mp3) > 1000:
                    p = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "s16le", "-ar", "24000",
                                        "-ac", "1", "-"], input=mp3, capture_output=True, check=True)
                    return np.frombuffer(p.stdout, dtype=np.int16)
            except Exception as e:  # network hiccup: try again
                last = e
        raise RuntimeError(f"Edge voice failed: {str(last)[:120]}")

    def _edge(self, text, mood):
        base = int(str(self.t.get("edge_rate", "+50%")).strip("%+") or 0)  # +50% = 1.5x speed
        parts = []
        for item in self.prosody_plan(text, mood):
            audio = self._edge_chunk(item["text"], f"{base + item['dr']:+d}%", f"{item['dp']:+d}Hz",
                                     f"{item['dv']:+d}%")
            parts += [audio, np.zeros(int(24000 * item["pause"]), np.int16)]
        self.last_engine = "edge"
        return np.concatenate(parts), 24000

    # ---------------- Parler (Daily Curio's voice: realistic, a direction for every line) ----------------
    PARLER_MOODS = {"intro": "energetic", "story": "normal", "calm": "calm", "angry": "energetic", "upbeat": "energetic",
                    "somber": "calm", "serious": "reveal", "hushed": "suspense", "default": "normal"}
    REVEAL = ("सच", "लेकिन", "मगर", "हैरान", "अचानक", "दरअसल", "सबसे बड़ा", "खुलासा", "असली", "लेकिन")

    def _parler_lines(self, text, mood):
        import re
        base = self.PARLER_MOODS.get(mood, "normal")
        sents = [x.strip() for x in re.split(r"(?<=[.!?\u0964])\s+", text.strip()) if x.strip()] or [text]
        out = []
        for i, sn in enumerate(sents):
            st = base
            if i == 0 and mood in ("intro", "story", "default", "calm"):
                st = "energetic"                      # the hook: fast and bright
            elif "?" in sn:
                st = "energetic"                      # questions lift
            elif any(w in sn for w in self.REVEAL) and base != "suspense":
                st = "reveal"                         # turns and reveals: slow and weighty
            elif i == len(sents) - 1 and len(sents) > 2:
                st = "calm"                           # the last line settles
            out.append((sn, st))
        return out

    def _parler(self, text, mood):
        if getattr(self, "_narrator", None) is None:
            import os
            if not os.environ.get("HF_TOKEN"):
                raise RuntimeError("HF_TOKEN is not set")
            from .parler_voice import Narrator
            self._narrator = Narrator(self.t.get("parler_speaker", "Aman"))
        lines = self._parler_lines(text, mood)
        clips = self._narrator.synth_many(lines)
        parts = []
        for (sn, st), c in zip(lines, clips):
            gap = 0.45 if st == "reveal" else 0.22
            parts += [c, np.zeros(int(24000 * gap), np.float32)]
        a = np.concatenate(parts)
        self.last_engine = "parler"
        return (np.clip(a, -1, 1) * 32767).astype(np.int16), 24000

    def say(self, text, path, pause=0.0, mood="default"):
        """Write text as speech to a wav file; returns the duration in seconds."""
        audio = None
        if self.engine == "parler" and not getattr(self, "parler_off", False):
            try:
                pcm, rate = self._parler(text, mood)
                audio = _ffmpeg_audio(pcm, rate, "highpass=f=70,alimiter=limit=0.97")
            except Exception as e:
                print(f"   Parler voice unavailable ({str(e)[:140]}); using the Edge voice")
                self.parler_off = True
                self.engine = "edge"
        if audio is None and self.engine == "edge" and not self.edge_off:
            try:
                pcm, rate = self._edge(text, mood)
                audio = _ffmpeg_audio(pcm, rate, "highpass=f=70,alimiter=limit=0.97")
            except Exception as e:
                self.edge_fails = getattr(self, "edge_fails", 0) + 1
                print(f"   Edge voice failed for this segment ({str(e)[:120]}); trying Gemini for it")
                if self.edge_fails >= 3:  # one hiccup must not switch the whole video's voice
                    self.edge_off = True
        if audio is None and self.engine in ("gemini", "edge") and not self.gemini_off:
            try:
                pcm, rate = self._gemini(text, mood)
                audio = _ffmpeg_audio(pcm, rate, "highpass=f=70,alimiter=limit=0.97")
            except Exception as e:
                print(f"   Gemini voice unavailable ({str(e)[:160]}); using the offline voice")
                self.gemini_off = True
        if audio is None:
            pcm, rate = self._piper(text)
            pitch = float(self.pz.get("pitch", 1.0))
            chain = [f"asetrate={int(rate * pitch)},aresample={rate},atempo={1 / pitch:.4f}"] if abs(pitch - 1) > 0.01 else []
            chain += [self.pz["voice_fx"]] if self.pz.get("voice_fx") else []
            audio = _ffmpeg_audio(pcm, rate, ",".join(chain) or "anull")
        audio = np.concatenate([audio, np.zeros(int(OUT_SR * pause), dtype=np.int16)])
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(OUT_SR)
            w.writeframes(audio.tobytes())
        return round(len(audio) / OUT_SR, 3)


def segment_mood(seg):
    if seg.get("kind") == "intro":
        return "intro"
    if seg.get("section") == "horror":
        return "hushed"  # horror stories: a low, hushed whisper-narration
    if seg.get("voice") == "story":
        return "story"  # case studies: warm, conversational storyteller
    if seg.get("tragedy"):
        return "serious"  # deaths, disasters, violence: calm and respectful, no jokes
    if seg.get("angry"):
        return "angry"
    return {"good": "upbeat", "bad": "somber"}.get(seg.get("mood"), "calm")  # follows the editor's read of the news


def synthesize_episode(episode, cfg, out_dir):
    """Voice every segment. All segments must come from the same voice: if Gemini switched speech model (or fell
    back to the offline voice) part-way, redo the whole episode with the last model that worked, then offline."""
    speaker = Speaker(cfg)
    if episode.get("format") and cfg["tts"].get("long_engine"):
        speaker.engine = cfg["tts"]["long_engine"]  # long videos: one consistent voice, no daily quota
    audio_dir = Path(out_dir) / "audio"
    audio_dir.mkdir(exist_ok=True)
    for attempt in range(3):
        used = []
        for seg in episode["segments"]:
            path = audio_dir / f"{seg['id']}.wav"
            seg["duration"] = speaker.say(seg["script"], path, cfg["tts"]["pause_after_segment"], segment_mood(seg))
            seg["audio"] = str(path.relative_to(out_dir))
            used.append(speaker.last_engine or "piper")
            print(f"  {seg['id']:<8} {seg['duration']:6.1f}s  [{speaker.last_engine}]")
        if len(set(used)) <= 1:
            break
        print(f"   voices got mixed ({', '.join(dict.fromkeys(used))}): redoing the episode in one voice")
        last = used[-1]
        if "parler" in used:
            speaker.parler_off = True  # the Parler voice dropped out part-way: redo everything with Edge
            speaker.engine = "edge"
        elif last == "edge":
            speaker.gemini_off = True  # edge worked last: stay on it (a failure falls through to the offline voice)
        elif last.startswith("gemini:") and not speaker.pinned:
            speaker.pinned = last.split(":", 1)[1]
        else:
            speaker.gemini_off = True
            speaker.edge_off = True
    return episode


def read_wav(path):
    with wave.open(str(path)) as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data, sr

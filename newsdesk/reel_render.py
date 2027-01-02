"""Render a 1080x1920 Reel: hook title, big spoken captions, and either a slowly zooming photo or the anchor."""
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from . import anchor as anchor_mod
from .persona import persona
from .render import ACCENT, AMBER, BG_BOTTOM, BG_TOP, GREEN, WHITE, _cover, _kenburns, _pip_sprites, _VideoReader, encode
from . import host as host_mod
from .memes import MEME_SECONDS, make_sticker, paste_sticker
from .sound import mix
from .strings import T
from .text import Font, wrap
from .tts import Speaker, read_wav

W, H, FPS = 1080, 1920, 25
TAG_COLORS = {"news": ACCENT, "mystery": (124, 77, 255), "supernatural": (230, 126, 34), "cricket": (30, 150, 80), "celeb": (214, 51, 132), "cars": (230, 80, 40),
              "business": (30, 120, 200), "explainer": (30, 150, 140), "scam": (200, 60, 40)}


def caption_chunks(text, max_words=4):
    """Split narration into short on-screen phrases, breaking at punctuation where possible."""
    chunks = []
    for part in re.split(r"(?<=[।.!?,;:])\s+", text.strip()):
        words = part.split()
        for i in range(0, len(words), max_words):
            chunks.append(" ".join(words[i:i + max_words]))
    return [c for c in chunks if c]


def _timeline(chunks, speech_seconds, n_frames):
    """Frame index -> chunk index, with each phrase on screen in proportion to its length."""
    weights = np.array([len(c) + 3 for c in chunks], dtype=float)
    ends = np.cumsum(weights) / weights.sum() * speech_seconds * FPS
    return np.minimum(np.searchsorted(ends, np.arange(n_frames), side="right"), len(chunks) - 1)


def _gradient():
    g = np.linspace(0, 1, H)[:, None, None]
    arr = (np.array(BG_TOP) * (1 - g) + np.array(BG_BOTTOM) * g).astype(np.uint8)
    return Image.fromarray(np.repeat(arr, W, axis=1), "RGB").convert("RGBA")


def _shade():
    """Dark top and bottom so white text stays readable over any photo."""
    y = np.linspace(0, 1, H)
    alpha = np.clip(np.maximum(0.85 - y * 2.2, (y - 0.45) * 1.6) * 255, 70, 235).astype(np.uint8)
    a = np.repeat(alpha[:, None], W, axis=1)
    return Image.fromarray(np.dstack([np.zeros((H, W, 3), np.uint8), a]), "RGBA")


def _overlay(cfg, content, f):
    """Everything static on top of the background: brand bar, AI label, type tag, hook title."""
    t = T(cfg)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([44, 70, 84, 110], fill=ACCENT)
    f["brand"].draw(d, (100, 62), cfg["channel"]["name"].upper(), WHITE, 3, (0, 0, 0))

    tag = t["reel_tags"][content["type"]]
    tw = f["tag"].length(d, tag)
    d.rounded_rectangle([44, 170, 44 + tw + 48, 234], radius=14, fill=TAG_COLORS[content["type"]])
    f["tag"].draw(d, (68, 176), tag, WHITE)
    if content.get("chip"):
        f["small"].draw(d, (44 + tw + 72, 186), content["chip"], (190, 235, 225), 2, (0, 0, 0))

    y = 270
    for line in wrap(d, content["title"], f["title"], W - 88, 3):
        f["title"].draw(d, (44, y), line, WHITE, 4, (0, 0, 0))
        y += 100
    return img


def render_reel(content, cfg, out_dir):
    out_dir = Path(out_dir)
    t = T(cfg)
    f = {k: Font(sz, b) for k, (sz, b) in {"brand": (40, True), "small": (26, True), "tag": (34, True),
                                           "title": (70, True), "cap": (64, True), "credit": (22, False)}.items()}
    name = cfg["channel"].get("spoken_name") or cfg["channel"]["name"]
    variants = t.get("reel_outros") or [t["reel_outro"]]
    outro = variants[sum(map(ord, content["title"])) % len(variants)].format(name=name)
    if content.get("outro"):  # e.g. a Short cut from a long video points to that video
        outro = content["outro"]
    wav = out_dir / "voice.wav"
    speaker = Speaker(cfg)
    if cfg["tts"].get("short_engine"):
        speaker.engine = cfg["tts"]["short_engine"]  # Aman (Parler) for Reels too; falls back to Edge by itself
    angry = bool(content.get("angry")) and not content.get("tragedy")
    mood = "serious" if content.get("tragedy") else "angry" if angry else "calm"
    speaker.say(f"{content['script']} {outro}", wav, 0.5, mood)
    audio, sr = read_wav(wav)
    n = int(len(audio) / sr * FPS)
    chunks = caption_chunks(f"{content['script']} {outro}")
    which = _timeline(chunks, len(audio) / sr - 0.5, n)
    mixed = out_dir / "voice_music.wav"  # light music under the voice
    speech_s = len(audio) / sr - 0.5
    meme_t = speech_s * content.get("meme_at", 0.5)
    _write_wav(mixed, mix(audio, sr, [], 0.10, content.get("music") or "chill",
                          memes=[meme_t] if content.get("meme_line") else []), sr)
    sticker = make_sticker(content["meme_line"], 56) if content.get("meme_line") else None

    overlay = _overlay(cfg, content, f)
    pz = persona(cfg)
    media = content.get("media") or []
    items = []
    for m in media:
        try:
            if m["type"] == "video":
                items.append(("video", m["path"], m.get("credit")))
            else:
                items.append(("img", _cover(Image.open(m["path"]), int(W * 1.15), int(H * 1.15)), m.get("credit")))
        except OSError:
            pass
    mouths = anchor_mod.mouth_track(audio, sr, FPS)
    blinks = anchor_mod.blink_track(n, FPS)
    show_anchor = cfg["video"].get("anchor", True)
    pip = None
    if items:
        shade = _shade()
        cap_y = 1080
        if show_anchor and content["type"] != "mystery":  # the anchor in a round corner window over the visuals
            face_y = 0.52 if pz["character"] == "lion" else None
            sp = anchor_mod.sprites(420, 520, pz["character"], cool=not angry)
            pip = _pip_sprites(sp, 330, face_y)
            pip_pos = (W - 342 - 36, H - 342 - 70)
    else:
        base = _gradient()
        sprites = None
        if show_anchor:
            ah = 820
            aw = int(ah * 420 / 520)
            sprites = anchor_mod.sprites(aw, ah, pz["character"], cool=not angry)
            pos = ((W - aw) // 2, H - ah - 60)
        cap_y = 640 if show_anchor else 900
    readers = {}

    sub_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # "subscribe" button for the last 3.5 seconds
    sd = ImageDraw.Draw(sub_layer)
    sf = Font(46, True)
    stext = "सब्सक्राइब करें"
    sw_ = sf.length(sd, stext)
    sx, sy = (W - sw_ - 120) // 2, H - 330
    sd.rounded_rectangle([sx, sy, sx + sw_ + 120, sy + 84], radius=42, fill=(210, 20, 30))
    sd.polygon([(sx + 30, sy + 22), (sx + 30, sy + 62), (sx + 66, sy + 42)], fill=(255, 255, 255))
    sf.draw(sd, (sx + 84, sy + 14), stext, (255, 255, 255))
    total_s = n / FPS
    hcfg = cfg.get("host") or {}
    host_pic = host_mod.bust(560) if (hcfg.get("enabled") and hcfg.get("shorts")) else None
    ask_layer = None
    if host_pic is not None:
        ask_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ad = ImageDraw.Draw(ask_layer)
        af = Font(44, True)
        q = "आप क्या सोचते हैं? कमेंट करें"
        lines = wrap(ad, q, af, 460, 3)
        aw = max(af.length(ad, ln) for ln in lines) + 50
        ah = len(lines) * 58 + 36
        ax, ay = W - host_pic.width - aw - 6, H - 560 - 40
        ad.rounded_rectangle([ax, ay, ax + aw, ay + ah], radius=26, fill=(255, 255, 255, 245), outline=(20, 20, 20, 255), width=5)
        ad.polygon([(ax + aw - 2, ay + ah * 0.4), (ax + aw + 36, ay + ah * 0.55), (ax + aw - 2, ay + ah * 0.7)],
                   fill=(255, 255, 255, 245), outline=(20, 20, 20, 255))
        for n_, ln in enumerate(lines):
            af.draw(ad, (ax + 25, ay + 18 + n_ * 58), ln, (15, 15, 15))

    cap_cache = {}

    def caption_layer(ci):
        if ci not in cap_cache:
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            lines = wrap(d, chunks[ci], f["cap"], W - 120, 2)
            y = cap_y
            for line in lines:
                x = (W - f["cap"].length(d, line)) / 2
                f["cap"].draw(d, (x, y), line, (255, 236, 120), 7, (0, 0, 0))
                y += 92
            cap_cache[ci] = layer
        return cap_cache[ci]

    frame_cache = {}

    def frame_rgb(i):
        ci = int(which[i])
        mouth, blink = int(mouths[min(i, len(mouths) - 1)]), bool(blinks[i])
        if items:  # news photos (slow zoom) and video clips fill the screen, one after another
            slot = n / len(items)
            k = min(int(i / slot), len(items) - 1)
            p = (i - k * slot) / slot
            kind, src, credit = items[k]
            if kind == "video":
                if k not in readers:
                    for rd in readers.values():
                        rd.close()
                    readers.clear()
                    readers[k] = _VideoReader(src, W, H, FPS)
                img = readers[k].read()
            else:
                img = _kenburns(src, p, W, H, k % 2 == 1)
                if p > 0.9 and k + 1 < len(items) and items[k + 1][0] == "img":  # soft dissolve to the next photo
                    img = Image.blend(img.convert("RGB"), _kenburns(items[k + 1][1], 0.0, W, H, (k + 1) % 2 == 1),
                                      (p - 0.9) / 0.1)
            img = img.convert("RGBA")
            img.alpha_composite(shade)
            img.alpha_composite(overlay)
            img.alpha_composite(caption_layer(ci))
            if credit:
                d = ImageDraw.Draw(img)
                f["credit"].draw(d, (44, H - 52), (("Video: " if kind == "video" else "Photo: ") + credit)[:80],
                                 (220, 220, 220), 2, (0, 0, 0))
            if pip is not None:
                img.alpha_composite(pip[(mouth, blink)], (pip_pos[0], pip_pos[1] + int(6 * math.sin(i / 7))))
        else:
            key = (mouth, blink, ci) if sprites is not None else (0, False, ci)
            if key not in frame_cache:
                img = base.copy()
                if sprites is not None:
                    img.alpha_composite(sprites[key[:2]], pos)
                ImageDraw.Draw(img).rectangle([0, H - 190, W, H], fill=(14, 22, 42))
                ImageDraw.Draw(img).rectangle([0, H - 190, W, H - 184], fill=ACCENT)
                img.alpha_composite(overlay)
                img.alpha_composite(caption_layer(ci))
                frame_cache[key] = img
            img = frame_cache[key].copy()
        if host_pic is not None and i / FPS > total_s * 0.5:  # the host appears for the second half
            img = img.convert("RGBA")
            bob = int(6 * math.sin(i / 6))
            img.alpha_composite(host_pic, (W - host_pic.width + 10, H - host_pic.height + 30 + bob))
            if i / FPS > total_s - 5.0:
                img.alpha_composite(ask_layer)
        if i / FPS > total_s - 3.5:
            img = img.convert("RGBA")
            img.alpha_composite(sub_layer)
        if sticker is not None and meme_t <= i / FPS < meme_t + MEME_SECONDS:
            img = paste_sticker(img.convert("RGBA"), sticker, i / FPS - meme_t, MEME_SECONDS,
                                (W // 2, 760 if items else 900))
        img = img.convert("RGB")
        ImageDraw.Draw(img).rectangle([0, H - 12, int(W * (i + 1) / n), H], fill=GREEN)
        return img.tobytes()

    out = out_dir / "reel.mp4"
    encode(frame_rgb, n, W, H, FPS, mixed, out)
    for rd in readers.values():
        rd.close()
    wav.unlink()
    mixed.unlink()
    return out


def _write_wav(path, audio, sr):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(audio.tobytes())

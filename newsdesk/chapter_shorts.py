"""Vertical Shorts cut from the day's long video: the most gripping chapters, with the same pictures, a hook and a
pointer to the full video. Shorts feed discovery; the long video earns the watch time."""
import re
from pathlib import Path

from .reel_render import render_reel
from .strings import T


def _trim(script, max_words=85):
    """Whole sentences up to about max_words (a Short should stay under a minute at 1.5x speed)."""
    out, n = [], 0
    for sent in re.split(r"(?<=[।.!?])\s+", script.strip()):
        w = len(sent.split())
        if out and n + w > max_words:
            break
        out.append(sent)
        n += w
    return " ".join(out)


def make_chapter_shorts(ep, cfg, out_dir, count=2):
    out_dir = Path(out_dir)
    t = T(cfg)
    name = cfg["channel"].get("spoken_name") or cfg["channel"]["name"]
    chapters = [s for s in ep["segments"] if s["kind"] == "story"]
    picked = [chapters[i] for i in (0, 2, 4, 1) if i < len(chapters)][:count]
    for seg in picked:
        media = []
        for sc in seg.get("scenes") or []:
            if sc.get("video") and (out_dir / sc["video"]).exists():
                media.append({"type": "video", "path": str(out_dir / sc["video"]), "credit": sc.get("credit")})
            elif sc.get("path") and (out_dir / sc["path"]).exists():
                media.append({"type": "img", "path": str(out_dir / sc["path"]), "credit": sc.get("credit")})
        seen, uniq = set(), []
        for m in media:
            if m["path"] not in seen:
                seen.add(m["path"])
                uniq.append(m)
        content = {"type": ep["format"], "title": seg["headline"][:45], "script": _trim(seg["script"]),
                   "caption": "", "music": seg.get("music") or "chill", "meme_line": "", "angry": False,
                   "tragedy": False, "chip": None, "media": uniq[:6],
                   "outro": f"पूरा वीडियो हमारे चैनल {name} पर देखिए, लिंक डिस्क्रिप्शन में है, और यूट्यूब पर सब्सक्राइब व इंस्टाग्राम पर फॉलो ज़रूर कीजिए।"}
        folder = out_dir / "shorts" / seg["id"]
        folder.mkdir(parents=True, exist_ok=True)
        try:
            video = render_reel(content, cfg, folder)
        except Exception as e:  # one failed Short must not lose the long video
            print(f"   Short for {seg['id']} failed: {e}")
            continue
        seg["short"] = {"file": str(Path(video).relative_to(out_dir)), "duration": 0}
        print(f"   Short ready: {seg['id']}")
    return ep

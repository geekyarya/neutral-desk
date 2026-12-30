"""Free AI illustrations for the case-study videos (Pollinations: no key, no cost). Never depicts real people:
the prompts ask for generic fictional characters. Failures just fall back to photos or a title card."""
import base64
import os
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

STYLE = ("Vibrant 2D digital comic-book illustration in a modern Indian graphic-novel style, bright saturated colours, "
         "bold clean outlines, warm dramatic lighting, expressive cartoon faces, not photorealistic, not dark, "
         "widescreen 16:9, no text, no letters, no logos, no watermark. Scene: ")


GEMINI_IMAGE_MODELS = ["gemini-2.5-flash-image", "gemini-2.0-flash-preview-image-generation"]
_gemini_off = set()   # models whose free quota ran out (or that this key can't use) in this run


def gemini_image(prompt, path):
    """Try Gemini's image models (better quality). Returns the path, or None if unavailable/out of quota."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    for model in GEMINI_IMAGE_MODELS:
        if model in _gemini_off:
            continue
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": key}, timeout=120, json={
                                  "contents": [{"parts": [{"text": STYLE + prompt[:600]}]}],
                                  "generationConfig": {"responseModalities": ["IMAGE", "TEXT"],
                                                       "imageConfig": {"aspectRatio": "16:9"}}})
        except requests.RequestException:
            continue
        if r.status_code in (400, 403, 404, 429):
            print(f"   (image model {model}: HTTP {r.status_code} {r.text[:120].strip()!r}; not using it today)")
            _gemini_off.add(model)
            continue
        if not r.ok:
            continue
        for part in ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []:
            data = (part.get("inlineData") or part.get("inline_data") or {}).get("data")
            if data:
                try:
                    Image.open(BytesIO(base64.b64decode(data))).convert("RGB").save(path, quality=92)
                    return str(path)
                except OSError:
                    pass
    return None


def generate(prompt, path, seed=1, tries=5):
    """One 16:9 illustration at `path` (jpg): Gemini image model first, then the free Pollinations service."""
    got = gemini_image(prompt, path)
    if got:
        return got
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(STYLE + prompt[:600]) +
           f"?width=1280&height=720&nologo=true&enhance=false&model=flux&seed={seed}")
    for attempt in range(tries):
        try:
            r = requests.get(url, timeout=120)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                img = Image.open(BytesIO(r.content)).convert("RGB")
                w, h = img.size
                img = img.crop((0, 0, w, int(h * 0.93)))  # the service stamps a small credit along the bottom edge
                img.save(path, quality=92)
                return str(path)
        except (requests.RequestException, OSError):
            pass
        time.sleep(8 * (attempt + 1))
    return None


def stock_photo(query, path_stem):
    """A real, freely licensed photo matching a short search phrase (Openverse, then Commons). -> (path, credit)."""
    from .media import commons_photos, openverse_images
    folder = Path(path_stem).parent
    import re
    got = openverse_images(query, folder, Path(path_stem).name, limit=1, min_hits=2, min_width=1200)  # sharp photos only
    got = [g for g in got if not re.search(r"\b(pdf|letter|report|document|scan|page|audit|memo|form|sign)\b",
                                           g.get("title") or "", re.I)]  # no scanned paperwork
    if not got:
        got = commons_photos(query, folder, Path(path_stem).name, limit=1)
    if got:
        return got[0]["path"], got[0].get("credit")
    return None, None


def generate_scenes(ep, out_dir, workers=1, photos_first=True):
    """Illustrate every scene of a case-study episode; stores scene['path'] (relative) when it worked."""
    out_dir = Path(out_dir)
    folder = out_dir / "scenes"
    folder.mkdir(exist_ok=True)
    from .media import pixabay_video, video_still
    jobs, stock_n, clips = [], 0, 0
    for seg in ep["segments"]:
        for j, sc in enumerate(seg.get("scenes") or []):
            if sc.get("photo") and os.environ.get("PIXABAY_KEY"):  # real footage first (needs a free Pixabay key)
                clip = pixabay_video(sc["photo"], folder, f"{seg['id']}-{j:02d}", min_hits=1)
                if clip:
                    still = video_still(clip["path"], folder / f"{seg['id']}-{j:02d}-still.jpg")
                    if still:
                        sc["video"] = str(Path(clip["path"]).relative_to(out_dir))
                        sc["path"] = str(Path(still).relative_to(out_dir))
                        sc["credit"] = clip["credit"]
                        clips += 1
                        continue
            if photos_first and sc.get("photo"):  # real photos first: they match the topic and look like the reference
                path, credit = stock_photo(sc["photo"], folder / f"{seg['id']}-{j:02d}-p")
                if path:
                    sc["path"], sc["credit"] = str(Path(path).relative_to(out_dir)), credit
                    stock_n += 1
                    continue
            if sc.get("image"):
                jobs.append((sc, folder / f"{seg['id']}-{j:02d}.jpg", len(jobs) + 11))
    if photos_first and ep.get("thumb_photo"):
        path, credit = stock_photo(ep["thumb_photo"], folder / "thumb-p")
        if path:
            ep["thumb_path"], ep["thumb_credit"] = str(Path(path).relative_to(out_dir)), credit
            stock_n += 1
    if ep.get("thumb_image") and not ep.get("thumb_path"):
        jobs.append((ep, folder / "thumb.jpg", 3))
    # scenes still without a picture: use the Wikipedia photos of the people/teams/places named in the chapter
    # for every other scene (real photos beat generic illustrations); the rest get AI illustrations
    from .media import dedupe, topic_images
    for seg in ep["segments"]:
        scenes = [sc for sc in seg.get("scenes") or [] if not sc.get("path")]
        if not scenes or not seg.get("visuals"):
            continue
        try:
            pics = dedupe([{"path": m["path"], "credit": m["credit"]} for m in
                           topic_images(seg["visuals"], folder, f"{seg['id']}-wp", limit=3)])
        except Exception as e:
            print(f"   (chapter photos failed: {e})")
            continue
        for k, sc in enumerate(scenes):
            if pics and k % 2 == 0:
                pic = pics[(k // 2) % len(pics)]
                sc["path"], sc["credit"] = str(Path(pic["path"]).relative_to(out_dir)), pic["credit"]
                stock_n += 1
    jobs = [j for j in jobs if not (j[0].get("path") if isinstance(j[0], dict) else None)]
    print(f"   stock footage clips: {clips}; stock photos: {stock_n}")

    def run(job):
        target, path, seed = job
        prompt = target.get("image") or target.get("thumb_image")
        got = generate(prompt, path, seed)
        return target, got

    def keep(target, got):
        key = "path" if "image" in target else "thumb_path"
        target[key] = str(Path(got).relative_to(out_dir))

    done, missing = 0, []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for job, (target, got) in zip(jobs, pool.map(run, jobs)):
            if got:
                keep(target, got)
                done += 1
            else:
                missing.append(job)
            time.sleep(3)  # the free service throttles bursts
    for target, path, seed in missing:  # second pass, different seeds, after a pause
        time.sleep(20)
        got = generate(target.get("image") or target.get("thumb_image"), path, seed + 100)
        if got:
            keep(target, got)
            done += 1
    print(f"   illustrations: {done}/{len(jobs)} generated")
    return ep


def real_scenes(ep, out_dir):
    """Real pictures only (no AI illustrations): for every scene, Pixabay footage, Pixabay photo, Openverse,
    Wikimedia Commons, then the Wikipedia photos of the people/teams/places named in the chapter, then any real
    picture already found for this video (never the same one twice in a row). Scenes that still have nothing get a
    clean title card."""
    out_dir = Path(out_dir)
    folder = out_dir / "scenes"
    folder.mkdir(exist_ok=True)
    import re

    from .media import (commons_photos, dedupe, openverse_images, pixabay_photo, pixabay_video, topic_images,
                        video_still)
    key = os.environ.get("PIXABAY_KEY")
    rel = lambda p: str(Path(p).relative_to(out_dir))
    paperwork = re.compile(r"\b(pdf|letter|report|document|scan|page|audit|memo|form|sign)\b", re.I)
    found, stats = [], {"clips": 0, "photos": 0, "reused": 0}

    def find(query, stem):
        """-> {"kind", "path", "credit", "video"?} or None"""
        words = query.split()
        for q, hits in ((query, 2 if len(words) > 2 else 1), (" ".join(words[:2]), 1) if len(words) > 2 else (None, 1)):
            if not q:
                continue
            if key:
                clip = pixabay_video(q, folder, stem, min_hits=hits)
                if clip:
                    still = video_still(clip["path"], folder / f"{stem}-still.jpg")
                    if still:
                        return {"path": still, "credit": clip["credit"], "video": clip["path"]}
                pic = pixabay_photo(q, folder, stem, min_hits=hits)
                if pic:
                    return pic
            got = [g for g in openverse_images(q, folder, stem + "-ov", limit=1, min_hits=hits, min_width=1200)
                   if not paperwork.search(g.get("title") or "")]
            if got:
                return got[0]
            got = commons_photos(q, folder, stem + "-cm", limit=1)
            if got:
                return got[0]
        return None

    for seg in ep["segments"]:
        scenes = seg.get("scenes") or []
        if not scenes:
            continue
        try:  # the people / teams / places named in this chapter, from Wikipedia
            titles, must = list(seg.get("visuals") or []), None
            if ep.get("format") == "cricket":  # pick the cricketer, not a namesake (actor, politician...)
                must = "cricket"
                titles = [x for t in titles for x in ([t] if "(" in t or re.search(
                    r"team|cricket|stadium|ground|league|board|cup|trophy", t, re.I) else [f"{t} (cricketer)", t])]
            chapter = dedupe([{"path": m["path"], "credit": m["credit"]} for m in
                              topic_images(titles, folder, f"{seg['id']}-wp", limit=3, must_mention=must)])
        except Exception:
            chapter = []
        last = None
        for j, sc in enumerate(scenes):
            stem = f"{seg['id']}-{j:02d}"
            hit = find(sc["photo"], stem) if sc.get("photo") else None
            if hit:
                stats["clips" if hit.get("video") else "photos"] += 1
            else:  # fall back to real pictures we already have, avoiding an immediate repeat
                pool = [c for c in chapter + found if c["path"] != last]
                hit = pool[(j * 2) % len(pool)] if pool else None
                if hit:
                    stats["reused"] += 1
            if hit:
                sc["path"], sc["credit"] = rel(hit["path"]), hit.get("credit")
                if hit.get("video"):
                    sc["video"] = rel(hit["video"])
                last = hit["path"]
                if not hit.get("video") and hit not in found:
                    found.append({"path": hit["path"], "credit": hit.get("credit")})
    for seg in ep["segments"]:  # a second picture per scene: the screen changes every few seconds (better retention)
        scenes = seg.get("scenes") or []
        pool = [c for c in found]
        for j, sc in enumerate(scenes):
            if sc.get("video") or not sc.get("path") or not pool:
                continue
            near = {scenes[x].get("path") for x in (j - 1, j, j + 1) if 0 <= x < len(scenes)}
            options = [c for c in pool if rel(c["path"]) not in near]
            if options:
                alt = options[(j * 3 + len(seg["id"])) % len(options)]
                sc["alt"] = rel(alt["path"])
                if alt.get("credit") and alt.get("credit") != sc.get("credit"):
                    sc["alt_credit"] = alt["credit"]
    if ep.get("thumb_photo"):
        hit = find(ep["thumb_photo"], "thumb")
        if hit:
            ep["thumb_path"], ep["thumb_credit"] = rel(hit["path"]), hit.get("credit")
    if not ep.get("thumb_path") and found:
        ep["thumb_path"], ep["thumb_credit"] = rel(found[0]["path"]), found[0].get("credit")
    print(f"   real pictures: {stats['clips']} clips, {stats['photos']} photos, {stats['reused']} reused")
    return ep

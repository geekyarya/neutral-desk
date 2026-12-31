"""Step 8: upload to YouTube with the free YouTube Data API."""
import datetime as dt
import os
from pathlib import Path

from .config import ROOT
from .strings import T, date_text

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
SECRET = ROOT / "client_secret.json"
TOKEN = ROOT / "token.json"


def credentials(interactive=True):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and not creds.valid and creds.refresh_token:  # also covers a token.json with only a refresh token
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("No valid token.json. Run: python run.py auth")
        if not SECRET.exists():
            raise FileNotFoundError(f"Put your OAuth client file at {SECRET} (see README, step 'YouTube')")
        creds = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES).run_local_server(port=0)
    TOKEN.write_text(creds.to_json())
    return creds


def build_metadata(episode, cfg):
    if episode.get("format"):  # special long videos carry their own title and description
        desc = episode["description"]
        credits = list(dict.fromkeys(("Pixabay" if sc["credit"].startswith("Pixabay") else sc["credit"])
                                     for seg in episode["segments"] for sc in seg.get("scenes") or []
                                     if sc.get("credit")))
        if episode.get("thumb_credit"):
            credits.append(episode["thumb_credit"])
        if all("duration" in sg for sg in episode["segments"]) and "0:00" not in desc:  # YouTube chapters
            t, rows = 0.0, []
            for sg in episode["segments"]:
                label = "Intro" if sg["kind"] == "intro" else "Outro" if sg["kind"] == "outro" else sg["headline"]
                rows.append(f"{int(t // 60)}:{int(t % 60):02d} {label}")
                t += sg["duration"]
            if "अध्याय:" in desc:
                head, _, rest = desc.partition("अध्याय:")
                tail = rest.split("\n\n", 1)[1] if "\n\n" in rest else ""
                desc = head + "Chapters:\n" + "\n".join(rows) + "\n\n" + tail
        if credits and "Photos:" not in desc:
            desc = desc.replace("\n\n#", "\n\nPhotos: " + "; ".join(dict.fromkeys(credits))[:1200] + "\n\n#", 1)
        names = []  # the people and teams in the video make good tags (search)
        for sg in episode["segments"]:
            for v in sg.get("visuals") or []:
                v = v.split(" (")[0].strip()
                if v and v not in names:
                    names.append(v)
        tags, total = [], 0
        for t_ in list(cfg["youtube"]["tags"]) + names:
            if t_ and t_ not in tags and total + len(t_) + 3 < 480:
                tags.append(t_)
                total += len(t_) + 3
        tg = cfg["channel"].get("telegram_url")
        if tg:
            desc = f"Telegram पर जुड़िए: {tg}\n\n" + desc
        from .policy import FOOTER
        if "AI assistance" not in desc:
            desc = desc.rstrip() + FOOTER
        return {"title": episode["title"], "description": desc[:4900], "tags": tags}
    t = T(cfg)
    name = cfg["channel"]["name"]
    stories = [s for s in episode["segments"] if s["kind"] == "story"]
    date_str = date_text(cfg, dt.date.fromisoformat(episode["date"]), short=True)
    top = stories[0]["headline"] if stories else ""
    if episode.get("weekly"):
        title = t["weekly_yt_title"].format(
            start=date_text(cfg, dt.date.fromisoformat(episode["week_start"]), short=True), end=date_str)
    else:
        title = t["title"].format(headline=top, date=date_str)
    if len(title) > 100:
        title = t["title_short"].format(date=date_str, name=name)

    lines = [f"{name} – {cfg['channel']['tagline']}",
             t["desc_checked"].format(n=len({x['outlet'] for s in stories for x in s['sources']})),
             "", t["desc_stories"]]
    for i, s in enumerate(stories, 1):
        lines.append(f"{i}. {s['headline']}")
    lines += ["", t["desc_sources"]]
    for s in stories:
        lines.append(f"\n▶ {s['headline']}")
        for src in s["sources"]:
            lines.append(f"• {src['outlet']}: {src['url']}")
        if s.get("reaction_links"):
            lines.append(t["desc_reactions"] + ": " + " ".join(f"{r['sub']} {r['url']}" for r in s["reaction_links"]))
    lines += ["", t["desc_how"], t["desc_how_text"].format(k=cfg["editor"]["confirm_threshold"]),
              "", t["desc_disclosure"], t["desc_disclosure_text"], "", t["hashtags"]]
    desc = "\n".join(lines)
    return {"title": title, "description": desc[:4900]}


def short_metadata(seg, cfg, main_url=None):
    t = T(cfg)
    title = t["short_title"].format(headline=seg["headline"])
    if len(title) > 100:
        title = seg["headline"][:90] + " #Shorts"
    lines = [seg["headline"], ""]
    if cfg["channel"].get("telegram_url"):
        lines += [f"Telegram पर जुड़िए: {cfg['channel']['telegram_url']}", ""]
    if main_url:
        lines += [t["short_desc_full"].format(url=main_url), ""]
    lines += [t["desc_sources"]] + [(f"• {src['outlet']}: {src['url']}" if src.get("url") else f"• {src['outlet']}")
                                         for src in seg["sources"]]
    lines += ["", t["desc_disclosure_text"], "", "#Shorts " + t["hashtags"]]
    return {"title": title, "description": "\n".join(lines)[:4900]}


class QuotaExceeded(Exception):
    pass


def next_slot(hhmm, now=None, min_minutes=25):
    """Next time (UTC ISO string) it is hhmm in India, at least min_minutes ahead."""
    import datetime as dt
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    now = (now or dt.datetime.now(ist)).astimezone(ist)
    h, m = (int(x) for x in hhmm.split(":"))
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if t < now + dt.timedelta(minutes=min_minutes):
        t += dt.timedelta(days=1)
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def upload_video(yt, cfg, path, meta, thumb=None, publish_at=None):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    body = {
        "snippet": {"title": meta["title"], "description": meta["description"],
                    "tags": meta.get("tags") or cfg["youtube"]["tags"], "categoryId": cfg["youtube"]["category_id"],
                    "defaultLanguage": cfg["channel"]["language"],
                    "defaultAudioLanguage": cfg["channel"]["language"]},
        "status": {"privacyStatus": os.environ.get("YT_PRIVACY", cfg["youtube"]["privacy"]),
                   "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},  # YouTube's "altered or synthetic content" flag
    }
    if publish_at:  # scheduled release: uploaded now, goes public at a steady time every day
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at
        print(f"  scheduled to go public at {publish_at}")
    media = MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    try:
        while resp is None:
            status, resp = req.next_chunk()
            if status:
                print(f"  uploaded {int(status.progress() * 100)}%")
    except HttpError as e:
        if "quotaExceeded" in str(e) or "uploadLimitExceeded" in str(e):
            raise QuotaExceeded(str(e)) from e
        raise
    vid = resp["id"]
    print(f"Uploaded: https://youtu.be/{vid} ({body['status']['privacyStatus']})  {meta['title']}")
    try:  # tell the Telegram channel (if set up); scheduled videos say when they go live
        from . import telegram
        when = ""
        if publish_at:
            import datetime as dt
            ist = dt.datetime.fromisoformat(publish_at.replace("Z", "+00:00")).astimezone(
                dt.timezone(dt.timedelta(hours=5, minutes=30)))
            when = f"\n(लाइव होगा {ist.strftime('%d %b, %I:%M %p')} IST)"
        telegram.post(f"{meta['title']}{when}\nhttps://youtu.be/{vid}")
    except Exception as e:
        print(f"   (telegram skipped: {e})")
    if thumb and Path(thumb).exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb))).execute()
        except Exception as e:  # custom thumbnails need a phone-verified channel
            print(f"  (thumbnail skipped: {str(e)[:150]})")
    return vid


def upload_reel_short(cfg, reel_dir, interactive=False):
    """Post a finished Reel (vertical, under a minute) to YouTube as a Short, with its sources in the description."""
    import json
    from googleapiclient.discovery import build

    reel_dir = Path(reel_dir)
    meta = json.loads((reel_dir / "meta.json").read_text(encoding="utf-8"))
    caption = (reel_dir / "caption.txt").read_text(encoding="utf-8")
    title = f"{meta['title']} #Shorts"
    if len(title) > 100:
        title = meta["title"][:88] + " #Shorts"
    yt_line = T(cfg)["reel_yt_line"].format(name=cfg["channel"]["name"])  # "watch on YouTube" is pointless on YouTube
    lines = [l for l in caption.split("\n") if not l.startswith(yt_line) and not l.startswith("http")]
    if cfg["channel"].get("telegram_url"):
        lines = [f"Telegram पर जुड़िए: {cfg['channel']['telegram_url']}", ""] + lines
    desc = "\n".join(lines)[:4900]
    yt = build("youtube", "v3", credentials=credentials(interactive))
    try:
        return upload_video(yt, cfg, reel_dir / "reel.mp4", {"title": title, "description": desc})
    except QuotaExceeded as e:
        print(f"YouTube daily upload quota reached; this Short was not uploaded. ({str(e)[:150]})")
        return None


def upload(episode, cfg, out_dir, interactive=True):
    """Main bulletin first, then each Short (linking back to the bulletin). Skips anything already uploaded."""
    from googleapiclient.discovery import build

    out_dir = Path(out_dir)
    yt = build("youtube", "v3", credentials=credentials(interactive))
    try:
        sched = cfg["youtube"].get("schedule") or {}  # steady release times (India time), e.g. long: "19:00"
        if not episode.get("video_id") and episode.get("format"):
            from .policy import recent_titles, review
            blockers, warnings = review(episode, cfg, recent_titles(yt))
            for w_ in warnings:
                print("Policy warning:", w_)
            if blockers:
                print("Upload held back by the monetisation guard:", "; ".join(blockers))
                return episode
        if not episode.get("video_id"):
            episode["video_id"] = upload_video(
                yt, cfg, out_dir / "episode.mp4", build_metadata(episode, cfg), out_dir / "thumbnail.jpg",
                publish_at=next_slot(sched["long"]) if sched.get("long") and episode.get("format") else None)
        main_url = f"https://youtu.be/{episode['video_id']}"
        times = list(sched.get("shorts") or [])
        n = 0
        for seg in episode["segments"]:
            short = seg.get("short")
            if short and not short.get("video_id"):
                at = next_slot(times[n % len(times)]) if times and episode.get("format") else None
                n += 1
                short["video_id"] = upload_video(yt, cfg, out_dir / short["file"], short_metadata(seg, cfg, main_url),
                                                 publish_at=at)
    except QuotaExceeded as e:
        print(f"YouTube daily upload quota reached; the rest will not be uploaded today. ({str(e)[:150]})")
    return episode

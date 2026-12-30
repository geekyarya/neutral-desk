"""Reply to viewers' comments on our videos (YouTube Data API, scope youtube.force-ssl).

Safety first: the AI drafts a short, warm reply only to comments that are friendly, on-topic or a plain question;
anything hostile, political/communal, spam, a link, personal, medical/legal or unclear is skipped. Live posting is off
until comments.live is true (until then it only prints what it WOULD post). Each reply costs 50 of the day's 10,000
YouTube quota units, so there is a hard cap per run."""
import datetime as dt
import json
import os
import re

from .config import ROOT
from .editor import complete_json

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
TOKEN = ROOT / "token_comments.json"
SECRET = ROOT / "client_secret.json"

PROMPT = """You manage the YouTube channel "Only Masala" (Hindi cricket news and explainers). Below are viewer comments
that have no reply yet. For each one decide whether to reply, and if so write the reply.
Reply ONLY to comments that are friendly, appreciative, on-topic, or a simple question you can answer from the video
title. SKIP (set "skip": true) anything that is: hostile or abusive, political or communal or about religion/caste,
hateful, spam, self-promotion, a link or a request to contact somewhere else, personal information, medical or legal
advice, asking for money, sexual, a rumour you cannot verify, a claim that the video is wrong (we do not argue in
comments), or too short or unclear to answer.
Reply rules: same language and script as the comment (Hindi in Devanagari, Hinglish, or English); 1 or 2 short
sentences; warm and natural; at most one emoji and often none; never argue; never invent facts, scores or quotes; no
promises; never ask for likes or subscriptions; no links or @mentions; vary the wording so no two replies are alike; speak as the
channel team ("हम"/"we"), never claim to be a human with personal experiences.
Return JSON: {{"replies": [{{"index": <number>, "skip": true|false, "reply": "<text or empty>"}}]}}

COMMENTS:
{items}
"""


def credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    raw = os.environ.get("YT_TOKEN_COMMENTS")
    if raw:
        creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    elif TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    else:
        raise RuntimeError("No comment token. Run: python run.py auth-comments (then save it as YT_TOKEN_COMMENTS)")
    if not creds.valid:
        creds.refresh(Request())
    return creds


def authorize():
    """One-time login on your own computer: opens the browser, saves token_comments.json."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not SECRET.exists():
        raise FileNotFoundError(f"Put your OAuth client file at {SECRET}")
    creds = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES).run_local_server(port=0)
    TOKEN.write_text(creds.to_json())
    print(f"Saved {TOKEN.name}. Add its whole contents to the GitHub secret YT_TOKEN_COMMENTS.")


def candidates(yt, days=3, limit=40):
    ch = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    resp = yt.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=ch, order="time",
                                    maxResults=min(limit, 100), textFormat="plainText").execute()
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    out = []
    for item in resp.get("items", []):
        top = item["snippet"]["topLevelComment"]["snippet"]
        author = (top.get("authorChannelId") or {}).get("value")
        when = dt.datetime.fromisoformat(top["publishedAt"].replace("Z", "+00:00"))
        if author == ch or when < cutoff or item["snippet"].get("totalReplyCount", 0) > 0:
            continue
        if not item["snippet"].get("canReply", True):
            continue
        out.append({"thread": item["id"], "video": top.get("videoId"), "text": top["textDisplay"].strip(),
                    "author": top.get("authorDisplayName", "")})
    return out


def video_titles(yt, ids):
    titles = {}
    ids = [i for i in dict.fromkeys(ids) if i]
    for k in range(0, len(ids), 50):
        for v in yt.videos().list(part="snippet", id=",".join(ids[k:k + 50])).execute().get("items", []):
            titles[v["id"]] = v["snippet"]["title"]
    return titles


def clean_reply(text):
    text = (text or "").strip()
    if not text or len(text) > 240 or re.search(r"https?://|www\.|@\w", text):
        return ""
    return text


def run(cfg, live=None, yt=None):
    from googleapiclient.discovery import build
    c = cfg.get("comments") or {}
    live = bool(c.get("live")) if live is None else live
    if os.environ.get("REPLIES_LIVE") in ("true", "false"):
        live = os.environ["REPLIES_LIVE"] == "true"
    yt = yt or build("youtube", "v3", credentials=credentials())
    cands = candidates(yt, days=c.get("days", 3))
    print(f"{len(cands)} comments without a reply ({'LIVE' if live else 'dry run'})")
    if not cands:
        return 0
    cands = cands[:12]
    titles = video_titles(yt, [x["video"] for x in cands])
    items = "\n".join(f"[{i}] video: {titles.get(x['video'], '?')[:80]} | comment: {x['text'][:300]!r}"
                      for i, x in enumerate(cands))
    res = complete_json(cfg, PROMPT.format(items=items))
    posted, seen = 0, set()
    for r in res.get("replies") or []:
        i = r.get("index")
        if not isinstance(i, int) or not 0 <= i < len(cands):
            continue
        reply = "" if r.get("skip") else clean_reply(r.get("reply"))
        x = cands[i]
        if not reply or reply in seen:
            print(f"  skip   | {x['text'][:70]!r}")
            continue
        if posted >= c.get("max_per_run", 10):
            break
        seen.add(reply)
        print(f"  {'POST' if live else 'would post'} | {x['text'][:70]!r}\n         -> {reply}")
        if live:
            yt.comments().insert(part="snippet", body={"snippet": {"parentId": x["thread"],
                                                                    "textOriginal": reply}}).execute()
        posted += 1
    print(f"{posted} repl{'y' if posted == 1 else 'ies'} {'posted' if live else 'drafted (dry run)'}")
    return posted

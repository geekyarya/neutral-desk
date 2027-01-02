"""Reply to comments on our Instagram posts (Instagram API; needs the comments permission on IG_TOKEN).
Same safety rules as the YouTube replies: only friendly/on-topic comments get a short reply, everything else is
skipped, a hard cap per run, and a dry run until comments.live is true (or REPLIES_LIVE=true)."""
import datetime as dt
import os

import requests

from .editor import complete_json
from .instagram import FB_BASE, IG_BASE, _account, _check
from .replies import PROMPT, clean_reply


def candidates(base, uid, token, v, days=3, media_limit=12):
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    media = _check(requests.get(f"{base}/{v}/{uid}/media", timeout=30, params={
        "fields": "id,caption,timestamp", "limit": media_limit, "access_token": token}))["data"]
    out = []
    for m in media:
        cs = _check(requests.get(f"{base}/{v}/{m['id']}/comments", timeout=30, params={
            "fields": "id,text,username,timestamp,replies{id}", "limit": 30, "access_token": token})).get("data", [])
        for c in cs:
            ts = dt.datetime.fromisoformat(c["timestamp"].replace("Z", "+00:00").replace("+0000", "+00:00"))
            if ts < since or c.get("replies", {}).get("data") or len(c.get("text", "")) < 4:
                continue
            out.append({"id": c["id"], "text": c["text"], "media": (m.get("caption") or "")[:80]})
    return out


def run(cfg, live=None):
    token = os.environ.get("IG_TOKEN")
    if not token:
        print("IG_TOKEN is not set; nothing to do.")
        return 0
    c = cfg.get("comments") or {}
    live = bool(c.get("live")) if live is None else live
    if os.environ.get("REPLIES_LIVE") in ("true", "false"):
        live = os.environ["REPLIES_LIVE"] == "true"
    v = cfg["instagram"]["api_version"]
    base, uid, username, token = _account(token, v)
    cands = candidates(base, uid, token, v, days=c.get("days", 3))[:12]
    print(f"Instagram @{username}: {len(cands)} comments without a reply ({'LIVE' if live else 'dry run'})")
    if not cands:
        return 0
    items = "\n".join(f"[{i}] post: {x['media']!r} | comment: {x['text'][:300]!r}" for i, x in enumerate(cands))
    res = complete_json(cfg, PROMPT.replace("YouTube channel", "Instagram account").format(items=items))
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
            _check(requests.post(f"{base}/{v}/{x['id']}/replies", timeout=30,
                                 data={"message": reply, "access_token": token}))
        posted += 1
    print(f"{posted} repl{'y' if posted == 1 else 'ies'} {'posted' if live else 'drafted (dry run)'}")
    return posted

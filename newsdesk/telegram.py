"""Post new videos to a Telegram channel (free Bot API, no review, no business account). Telegram is big in India
for cricket, and a channel gives viewers a second way to come back. Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID."""
import os

import requests


def enabled():
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def post(text):
    """Send a message to the channel; never raises (a Telegram hiccup must not affect the upload)."""
    if not enabled():
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage", timeout=30,
                          json={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text,
                                "disable_web_page_preview": False})
        print("   Telegram:", "posted" if r.ok else f"HTTP {r.status_code}")
        return r.ok
    except requests.RequestException as e:
        print(f"   Telegram failed: {e}")
        return False

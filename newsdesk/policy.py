"""Monetisation-policy guard: checks a video before upload against the things YouTube reviewers reject channels for
(misleading titles, thin or templated content, duplicates) and adds an honest disclosure footer."""
import re

FOOTER = ("\n\nℹ️ इस वीडियो की रिसर्च और स्क्रिप्ट हमारी टीम ने तैयार की है (AI टूल की मदद से); आवाज़ AI वॉइस है। "
          "यह विश्लेषण और राय है, किसी पर आरोप नहीं। तस्वीरें क्रेडिट के साथ Wikimedia Commons/Pixabay जैसे खुले स्रोतों से हैं। "
          "त्रुटि मिले तो कमेंट में बताइए, हम सुधारेंगे।\n"
          "Research and script by our team with AI assistance; the narration voice is synthetic. Analysis and opinion, "
          "not accusations. Photos are credited above.")


def _tokens(text):
    return {w.lower() for w in re.findall(r"[\w\u0900-\u097F]{3,}", text or "")}


def narration(ep):
    parts = []
    for sg in ep.get("segments", []):
        parts.append(sg.get("narration") or sg.get("text") or "")
        for sc in sg.get("scenes") or []:
            parts.append(sc.get("text", ""))
    return " ".join(parts)


def review(ep, cfg, recent_titles=()):
    """Returns (blockers, warnings). Blockers stop the upload; warnings are only printed."""
    blockers, warnings = [], []
    if not ep.get("format"):
        return blockers, warnings
    body = narration(ep)
    words = len(body.split())
    if words < 300:
        blockers.append(f"too little narration ({words} words): thin content is rejected as low-value")
    title = ep.get("title", "")
    tt = _tokens(title) | _tokens(ep.get("thumb_text", ""))
    stop = {"और", "का", "की", "के", "है", "में", "से", "पर", "क्या", "क्यों", "कैसे", "यह", "ये", "वो", "भी", "तो", "सच", "पूरा"}
    key = {t for t in tt if t not in stop}
    body_t = _tokens(body)
    if key:
        hit = len(key & body_t) / len(key)
        if hit < 0.34:
            blockers.append(f"title/thumbnail words rarely appear in the script ({hit:.0%}): misleading metadata risk")
    for old in recent_titles:
        a, b = _tokens(title), _tokens(old)
        if a and b and len(a & b) / max(1, len(a | b)) > 0.7:
            blockers.append(f"title almost duplicates a recent upload: {old[:60]}")
            break
    caps = sum(1 for c in title if c.isupper())
    if caps > max(8, len(title) * 0.5):
        warnings.append("title is mostly capitals")
    if re.search(r"(?i)(100% ?sach|pakka|guarantee|shocking truth|\bexposed\b)", title):
        warnings.append("title uses a sensational claim; make sure the video delivers it")
    return blockers, warnings


def recent_titles(yt, n=30):
    try:
        ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
        pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        items = yt.playlistItems().list(part="snippet", playlistId=pl, maxResults=n).execute().get("items", [])
        return [i["snippet"]["title"] for i in items]
    except Exception:
        return []

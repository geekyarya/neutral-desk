"""The channel host: the owner's own photos, shown either 'toonified' (cartoon look) or with a 'mystery mask' so the
person is not easily identified. Used in thumbnails and as a presenter cut-in during videos. Photos are the owner's own
and live in assets/host/ (never taken from anyone else)."""
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HOST_DIR = Path(__file__).resolve().parent.parent / "assets" / "host"


def _cv():
    import cv2
    return cv2


def toonify(img, colors=9):
    """Cartoon look: smooth colour regions plus bold outlines."""
    cv2 = _cv()
    w, h = img.size
    scale = 2 if max(w, h) < 900 else 1
    img = img.convert("RGB").resize((w * scale, h * scale), Image.LANCZOS)
    arr = np.array(img)
    for _ in range(3):
        arr = cv2.bilateralFilter(arr, 9, 60, 60)
    gray = cv2.medianBlur(cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY), 7)
    edges = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 6)
    # flatten colours (k-means) for the poster look
    data = np.float32(arr.reshape(-1, 3))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0)
    _, labels, centers = cv2.kmeans(data, colors, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    flat = np.uint8(centers)[labels.flatten()].reshape(arr.shape)
    cart = cv2.bitwise_and(flat, flat, mask=edges)
    out = Image.fromarray(cart)
    out = ImageEnhance.Color(out).enhance(1.35)
    return ImageEnhance.Contrast(out).enhance(1.1)


def _face_box(img):
    cv2 = _cv()
    gray = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
    for name in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"):
        casc = cv2.CascadeClassifier(cv2.data.haarcascades + name)
        faces = casc.detectMultiScale(gray, 1.1, 4, minSize=(max(40, img.width // 8),) * 2)
        if len(faces):
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
            return int(x), int(y), int(fw), int(fh)
    return None


def mystery_mask(img, eyes=None, width=None, angle=0):
    """A black-and-gold masquerade eye mask over the eyes. `eyes` (x, y) = the middle of the eye line in pixels and
    `width` its width, as measured once per photo (assets/host/meta.json); without them face detection is used."""
    img = img.convert("RGB")
    w, h = img.size
    if eyes:
        mw0 = int(width or w * 0.3)
        fw = int(mw0 / 1.05)
        fh = fw
        cx0, cy0 = eyes
        x, y = int(cx0 - fw / 2), int(cy0 - fh * 0.40)
        box = (x, y, fw, fh)
    else:
        box = _face_box(img)
    if box:
        x, y, fw, fh = box
    else:  # no face found: assume the face is in the upper-middle of the photo
        fw, fh = int(w * 0.45), int(w * 0.45)
        x, y = (w - fw) // 2, int(h * 0.12)
    cx, cy = x + fw // 2, y + int(fh * 0.40)  # eye line
    mw, mh = int(fw * 1.05), int(fh * 0.30)
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    pts = [(cx - mw // 2, cy), (cx - mw // 2 + mw // 8, cy - mh // 2), (cx - mw // 6, cy - mh // 2 + mh // 8),
           (cx, cy - mh // 4), (cx + mw // 6, cy - mh // 2 + mh // 8), (cx + mw // 2 - mw // 8, cy - mh // 2),
           (cx + mw // 2, cy), (cx + mw // 2 - mw // 10, cy + mh // 2), (cx + mw // 5, cy + mh // 3),
           (cx, cy + mh // 6), (cx - mw // 5, cy + mh // 3), (cx - mw // 2 + mw // 10, cy + mh // 2)]
    d.polygon(pts, fill=(12, 12, 16, 255), outline=(230, 184, 60, 255))
    d.line(pts + [pts[0]], fill=(230, 184, 60, 255), width=max(2, fw // 40))
    for ex in (cx - mw // 4, cx + mw // 4):  # eye holes (darker, with a gold rim)
        d.ellipse([ex - mw // 11, cy - mh // 9, ex + mw // 11, cy + mh // 9], fill=(0, 0, 0, 255),
                  outline=(230, 184, 60, 255), width=max(1, fw // 70))
    d.ellipse([cx - mw // 40, cy - mh // 2 - mh // 10, cx + mw // 40, cy - mh // 2 + mh // 12], fill=(230, 184, 60, 255))
    if angle:  # tilt the mask with the head, around the eye line
        over = over.rotate(angle, center=(cx, cy), resample=Image.BICUBIC)
    out = img.convert("RGBA")
    out.alpha_composite(over)
    return out.convert("RGB")


def cutout(img):
    """Person cut out from the background, as RGBA. Uses the small u2netp model (rembg) when installed; otherwise
    GrabCut, which only works on plain backgrounds."""
    try:
        from rembg import new_session, remove
        return remove(img.convert("RGB"), session=new_session("u2netp")).convert("RGBA")
    except Exception:
        pass
    cv2 = _cv()
    arr = np.array(img.convert("RGB"))
    h, w = arr.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    rect = (int(w * 0.03), int(h * 0.02), int(w * 0.94), int(h * 0.96))
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(arr, mask, rect, bgd, fgd, 6, cv2.GC_INIT_WITH_RECT)
    alpha = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    alpha = cv2.GaussianBlur(cv2.morphologyEx(alpha, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)), (7, 7), 0)
    out = Image.fromarray(arr).convert("RGBA")
    out.putalpha(Image.fromarray(alpha))
    return out


def host_images(style="mask"):
    """The owner's photos from assets/host/, processed in the chosen style ('mask' or 'toon' or 'both')."""
    out = []
    for p in sorted(HOST_DIR.glob("*.*")):
        try:
            im = Image.open(p).convert("RGB")
        except OSError:
            continue
        if style in ("toon", "both"):
            out.append(toonify(mystery_mask(im) if style == "both" else im))
        else:
            out.append(mystery_mask(im))
    return out


READY = HOST_DIR / "ready"   # processed (masked + cartoon + cut out) host images; safe to keep in the public repo


def make_ready(src, out, eyes, width, angle=0, crop=None):
    """Original photo -> mystery mask -> cut out -> cartoon -> transparent PNG. Originals never leave the machine."""
    img = Image.open(src).convert("RGB")
    if crop:
        img = img.crop(crop)
    masked = mystery_mask(img, eyes=eyes, width=width, angle=angle)
    alpha = cutout(masked).getchannel("A")
    toon = toonify(masked)
    alpha = alpha.resize(toon.size, Image.LANCZOS)
    toon = toon.convert("RGBA")
    toon.putalpha(alpha)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    toon.save(out)
    return out


def ready_images():
    out = []
    for p in sorted(READY.glob("*.png")):
        try:
            out.append(Image.open(p).convert("RGBA"))
        except OSError:
            pass
    return out


def outlined(rgba, color=(255, 255, 255), px=7):
    """The cut-out with a thick clean outline (sticker look), so it pops against any background."""
    cv2 = _cv()
    a = np.array(rgba.getchannel("A"))
    grown = cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1)))
    base = Image.new("RGBA", rgba.size, color + (0,))
    base.putalpha(Image.fromarray(grown))
    pad = Image.new("RGBA", (rgba.width + 2 * px, rgba.height + 2 * px), (0, 0, 0, 0))
    pad.alpha_composite(base, (px, px))
    pad.alpha_composite(rgba, (px, px))
    return pad


def scaled(rgba, height):
    return rgba.resize((max(1, int(rgba.width * height / rgba.height)), height), Image.LANCZOS)


def feathered(rgba, side=0.10, bottom=0.22):
    """Soften the photo's straight cut edges (left, right, bottom) so a head-and-shoulders crop looks natural."""
    a = np.array(rgba.getchannel("A"), np.float32)
    h, w = a.shape
    x = np.linspace(0, 1, w)
    fx = np.minimum(np.minimum(x / side, (1 - x) / side), 1)
    y = np.linspace(0, 1, h)
    fy = np.minimum((1 - y) / bottom, 1)
    out = rgba.copy()
    out.putalpha(Image.fromarray((a * np.clip(fx, 0, 1)[None, :] * np.clip(fy, 0, 1)[:, None]).astype(np.uint8)))
    return out


def bust(height):
    """The first ready host image as a sticker-style cut-out of the given height, or None."""
    imgs = ready_images()
    if not imgs:
        return None
    return outlined(feathered(scaled(imgs[0], height)))


def box_head(img, face, body=(24, 24, 30), glow=(255, 214, 64)):
    """Real photo, head hidden under a sleek matte-black cube with a softly glowing smile (our own design).
    Rounded edges, light gradient on the faces, a soft shadow on the shoulders. `face` = (x, y, w, h)."""
    from PIL import ImageFilter
    img = img.convert("RGB")
    x, y, fw, fh = face
    cx, cy = x + fw / 2, y + fh * 0.40
    bw, bh = fw * 1.95, fw * 2.05
    depth = fw * 0.40
    x0, y0, x1, y1 = cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2
    W, H = img.size
    sc = 3                                           # draw big, shrink: smooth edges
    def lay(): return Image.new("RGBA", (W * sc, H * sc), (0, 0, 0, 0))
    def P(pts): return [(a * sc, b * sc) for a, b in pts]
    # soft shadow under the cube, onto the neck and shoulders
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([x0 - fw * 0.1, y1 - fw * 0.55, x1 + depth, y1 + fw * 0.45], fill=(0, 0, 0, 150))
    out = img.convert("RGBA")
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(fw * 0.12)))
    over = lay(); d = ImageDraw.Draw(over)
    top = [(x0, y0), (x1, y0), (x1 + depth, y0 - depth * 0.8), (x0 + depth, y0 - depth * 0.8)]
    side = [(x1, y0), (x1 + depth, y0 - depth * 0.8), (x1 + depth, y1 - depth * 0.8), (x1, y1)]
    rim = (70, 70, 84, 255)
    d.polygon(P(top), fill=(58, 58, 70, 255), outline=rim)
    d.polygon(P(side), fill=(14, 14, 18, 255), outline=rim)
    # front face with a vertical sheen
    front = Image.new("RGBA", (W * sc, H * sc), (0, 0, 0, 0))
    g = np.zeros((int((y1 - y0) * sc), int((x1 - x0) * sc), 4), np.uint8)
    t = np.linspace(0, 1, g.shape[1])[None, :]
    shade = (1.25 - 0.55 * t) * np.ones((g.shape[0], 1))
    for k in range(3):
        g[..., k] = np.clip(body[k] * shade * 1.0 + 14, 0, 255)
    g[..., 3] = 255
    gi = Image.fromarray(g, "RGBA")
    m = Image.new("L", gi.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, gi.width - 1, gi.height - 1], radius=int(fw * 0.10 * sc), fill=255)
    gi.putalpha(m)
    over.alpha_composite(gi, (int(x0 * sc), int(y0 * sc)))
    d = ImageDraw.Draw(over)
    d.rounded_rectangle(P([(x0, y0), (x1, y1)]) and [x0 * sc, y0 * sc, x1 * sc, y1 * sc], radius=int(fw * 0.10 * sc),
                        outline=rim, width=int(fw * 0.012 * sc))
    # glowing face: two soft eyes and a smile
    gl = lay(); g2 = ImageDraw.Draw(gl)
    ew, eh = bw * 0.085, bw * 0.17
    ey = cy - bh * 0.07
    for ex in (cx - bw * 0.2, cx + bw * 0.2):
        g2.rounded_rectangle([(ex - ew / 2) * sc, (ey - eh / 2) * sc, (ex + ew / 2) * sc, (ey + eh / 2) * sc],
                             radius=int(ew / 2 * sc), fill=glow + (255,))
    g2.arc([(cx - bw * 0.2) * sc, (cy + bh * 0.00) * sc, (cx + bw * 0.2) * sc, (cy + bh * 0.26) * sc], 20, 160,
           fill=glow + (255,), width=int(fw * 0.05 * sc))
    halo = gl.filter(ImageFilter.GaussianBlur(fw * 0.07 * sc))
    over.alpha_composite(halo); over.alpha_composite(halo); over.alpha_composite(gl)
    over = over.resize((W, H), Image.LANCZOS)
    out.alpha_composite(over)
    return out.convert("RGB")

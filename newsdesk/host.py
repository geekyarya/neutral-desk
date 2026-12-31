"""The channel host: the owner's own photos, shown either 'toonified' (cartoon look) or with a 'mystery mask' so the
person is not easily identified. Used in thumbnails and as a presenter cut-in during videos. Photos are the owner's own
and live in assets/host/ (never taken from anyone else)."""
import random
from pathlib import Path

import numpy as np
from PIL import ImageChops, Image, ImageDraw, ImageEnhance, ImageFilter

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


def box_head(img, face, glow=(255, 205, 70)):
    """Real photo, head inside a glossy black LED-screen cube: bevelled edges, glass reflections, a glowing pixel
    smile with bloom, a dark gap at the collar and a contact shadow. Our own design. `face` = (x, y, w, h)."""
    from PIL import ImageFilter
    img = img.convert("RGB")
    x, y, fw, fh = face
    W, H = img.size
    cx, cy = x + fw / 2, y + fh * 0.40
    bw, bh = fw * 1.95, fw * 2.05
    dp = fw * 0.40
    x0, y0, x1, y1 = cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2
    sc = 3
    SW, SH = W * sc, H * sc
    rgba = lambda: Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    S = lambda pts: [(a * sc, b * sc) for a, b in pts]
    base = img.convert("RGBA")
    # contact shadow on collar and shoulders
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([x0 - fw * 0.15, y1 - fw * 0.45, x1 + dp, y1 + fw * 0.5], fill=(0, 0, 0, 190))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(fw * 0.10)))
    # dark gap between box and collar
    gap = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(gap).rectangle([x0 + bw * 0.08, y1 - 2, x1 - bw * 0.05, y1 + fw * 0.08], fill=(5, 5, 8, 255))
    base.alpha_composite(gap.filter(ImageFilter.GaussianBlur(fw * 0.02)))

    def gradient(w, h, top, bot, angle_mix=0.0):
        yy = np.linspace(0, 1, h)[:, None]; xx = np.linspace(0, 1, w)[None, :]
        t = np.clip(yy * (1 - angle_mix) + xx * angle_mix, 0, 1)
        arr = np.zeros((h, w, 4), np.uint8)
        for k in range(3):
            arr[..., k] = (top[k] * (1 - t) + bot[k] * t).astype(np.uint8)
        arr[..., 3] = 255
        return Image.fromarray(arr, "RGBA")

    over = rgba()
    def face_poly(pts, top, bot, mix):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        bx0, by0, bx1, by1 = int(min(xs) * sc), int(min(ys) * sc), int(max(xs) * sc) + 1, int(max(ys) * sc) + 1
        g = gradient(bx1 - bx0, by1 - by0, top, bot, mix)
        m = Image.new("L", g.size, 0)
        ImageDraw.Draw(m).polygon([(px * sc - bx0, py * sc - by0) for px, py in pts], fill=255)
        g.putalpha(m); over.alpha_composite(g, (bx0, by0))
    top = [(x0, y0), (x1, y0), (x1 + dp, y0 - dp * 0.8), (x0 + dp, y0 - dp * 0.8)]
    side = [(x1, y0), (x1 + dp, y0 - dp * 0.8), (x1 + dp, y1 - dp * 0.8), (x1, y1)]
    face_poly(top, (150, 160, 178), (60, 64, 76), 0.0)       # top catches the sky light
    face_poly(side, (34, 36, 44), (6, 6, 9), 0.0)            # side in shade
    face_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (46, 48, 58), (10, 10, 14), 0.35)
    d = ImageDraw.Draw(over)
    # bevel: bright upper edges, dark lower edges
    lw = max(2, int(fw * 0.018 * sc))
    d.line(S([(x0, y1), (x0, y0), (x1, y0)]), fill=(190, 198, 215, 230), width=lw)
    d.line(S([(x1, y0), (x1, y1), (x0, y1)]), fill=(8, 8, 10, 255), width=lw)
    d.line(S([(x0, y0), (x0 + dp, y0 - dp * 0.8), (x1 + dp, y0 - dp * 0.8), (x1, y0)]), fill=(205, 212, 228, 235), width=lw)
    d.line(S([(x1 + dp, y0 - dp * 0.8), (x1 + dp, y1 - dp * 0.8), (x1, y1)]), fill=(70, 74, 88, 255), width=lw)
    # LED pixel grid on the front (fine dots make it read as a real screen)
    grid = rgba(); gd = ImageDraw.Draw(grid)
    step = max(3, int(fw * 0.032 * sc))
    for gx in range(int(x0 * sc), int(x1 * sc), step):
        gd.line([(gx, y0 * sc), (gx, y1 * sc)], fill=(0, 0, 0, 38), width=1)
    for gy in range(int(y0 * sc), int(y1 * sc), step):
        gd.line([(x0 * sc, gy), (x1 * sc, gy)], fill=(0, 0, 0, 38), width=1)
    over.alpha_composite(grid)
    # glowing smile + eyes made of pixels, with bloom
    gl = rgba(); g2 = ImageDraw.Draw(gl)
    ew, eh = bw * 0.085, bw * 0.17
    ey = cy - bh * 0.07
    for ex in (cx - bw * 0.2, cx + bw * 0.2):
        g2.rounded_rectangle([(ex - ew / 2) * sc, (ey - eh / 2) * sc, (ex + ew / 2) * sc, (ey + eh / 2) * sc],
                             radius=int(ew / 2 * sc), fill=glow + (255,))
    g2.arc([(cx - bw * 0.2) * sc, cy * sc, (cx + bw * 0.2) * sc, (cy + bh * 0.26) * sc], 20, 160, fill=glow + (255,),
           width=int(fw * 0.05 * sc))
    gl_px = gl.copy(); ImageDraw.Draw(gl_px)
    px = rgba(); pd = ImageDraw.Draw(px)
    for gx in range(int(x0 * sc), int(x1 * sc), step):
        pd.line([(gx, y0 * sc), (gx, y1 * sc)], fill=(0, 0, 0, 120), width=1)
    gl = ImageChops.multiply(gl, Image.new("RGBA", gl.size, (255, 255, 255, 255))) if False else gl
    over.alpha_composite(gl)
    bloom1 = gl.filter(ImageFilter.GaussianBlur(fw * 0.05 * sc)); bloom2 = gl.filter(ImageFilter.GaussianBlur(fw * 0.16 * sc))
    over.alpha_composite(bloom1); over.alpha_composite(bloom2)
    # glass reflections: a diagonal sheen and a soft window highlight
    sheen = rgba(); sd = ImageDraw.Draw(sheen)
    sd.polygon(S([(x0, y0), (x0 + bw * 0.42, y0), (x0 + bw * 0.12, y1), (x0, y1)]), fill=(255, 255, 255, 34))
    sd.polygon(S([(x0 + bw * 0.50, y0), (x0 + bw * 0.58, y0), (x0 + bw * 0.28, y1), (x0 + bw * 0.20, y1)]), fill=(255, 255, 255, 18))
    sd.rectangle(S([(x0 + bw * 0.08, y0 + bh * 0.06), (x0 + bw * 0.32, y0 + bh * 0.14)]), fill=(255, 255, 255, 40))
    over.alpha_composite(sheen.filter(ImageFilter.GaussianBlur(fw * 0.012 * sc)))
    # rim of cool light from the snow on the lower-left edge
    rim = rgba(); ImageDraw.Draw(rim).line(S([(x0, y1 - bh * 0.5), (x0, y1)]), fill=(150, 190, 255, 120), width=lw * 2)
    over.alpha_composite(rim.filter(ImageFilter.GaussianBlur(fw * 0.02 * sc)))
    over = over.resize((W, H), Image.LANCZOS)
    base.alpha_composite(over)
    return base.convert("RGB")


def toonify_heavy(img, colors=6):
    """A strongly stylised cartoon: big flat colour regions, thick outlines and no fine facial detail, so the person
    is not easy to recognise but the pose and expression still read."""
    cv2 = _cv()
    img = img.convert("RGB")
    w, h = img.size
    sc = 900 / max(w, h)
    arr = np.array(img.resize((int(w * sc), int(h * sc)), Image.LANCZOS))
    small = cv2.resize(arr, (arr.shape[1] // 3, arr.shape[0] // 3), interpolation=cv2.INTER_AREA)   # drop fine detail
    small = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
    for _ in range(4):
        small = cv2.bilateralFilter(small, 9, 80, 9)
    arr2 = cv2.resize(cv2.cvtColor(small, cv2.COLOR_BGR2RGB), (arr.shape[1], arr.shape[0]), interpolation=cv2.INTER_CUBIC)
    arr2 = cv2.GaussianBlur(arr2, (0, 0), 2.2)
    gray = cv2.medianBlur(cv2.cvtColor(arr2, cv2.COLOR_RGB2GRAY), 9)
    edges = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, 7)
    edges = cv2.erode(edges, np.ones((3, 3), np.uint8))          # thicker black lines
    data = np.float32(arr2.reshape(-1, 3))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0)
    _, labels, centers = cv2.kmeans(data, colors, None, crit, 3, cv2.KMEANS_PP_CENTS if False else cv2.KMEANS_PP_CENTERS)
    flat = np.uint8(centers)[labels.flatten()].reshape(arr2.shape)
    out = Image.fromarray(cv2.bitwise_and(flat, flat, mask=edges))
    out = ImageEnhance.Color(out).enhance(1.5)
    return ImageEnhance.Contrast(out).enhance(1.15)

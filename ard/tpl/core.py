"""Shared core for the themed template engine: fonts, text, easing, themes, textures, flags, icons."""
import functools, math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1920, 1080, 30
FD = '/home/claude/tpl/fonts/'
VF = '/home/claude/vox/fonts/'
FONTS = {'changa': FD + 'changa.ttf', 'changa8': FD + 'changa8.ttf', 'messiri': FD + 'messiri.ttf', 'reem': FD + 'reem.ttf',
         'rakkas': FD + 'rakkas.ttf', 'tajawal': FD + 'tajawal.ttf', 'tajawal5': FD + 'tajawal5.ttf',
         'amiri': FD + 'amiri.ttf', 'lemonada': FD + 'lemonada.ttf', 'marhey': FD + 'marhey.ttf', 'ruqaa': FD + 'ruqaa.ttf',
         'mada': FD + 'mada.ttf', 'mada9': FD + 'mada9.ttf',
         'oswald': VF + 'Oswald.ttf', 'plexb': VF + 'IBMPlexSansArabic-Bold.ttf', 'kufi': VF + 'NotoKufi.ttf'}


@functools.lru_cache(None)
def font(name, size):
    f = ImageFont.truetype(FONTS[name], size, layout_engine=ImageFont.Layout.RAQM)
    if name == 'oswald':
        try:
            f.set_variation_by_axes([650])
        except Exception:
            pass
    return f


@functools.lru_cache(4096)
def text_img(text, fname, size, fill, stroke=0, sfill=None):
    f = font(fname, size)
    if fname != 'oswald':
        text = text.replace('≈', '~')
    direction = 'rtl' if any('؀' <= ch <= 'ۿ' for ch in text) else 'ltr'
    bb = f.getbbox(text, direction=direction, stroke_width=stroke)
    w, h = bb[2] - bb[0] + 12 + 2 * stroke, bb[3] - bb[1] + 12 + 2 * stroke
    im = Image.new('RGBA', (max(1, w), max(1, h)), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((6 - bb[0] + stroke, 6 - bb[1] + stroke), text, font=f, fill=fill, direction=direction,
                            stroke_width=stroke, stroke_fill=sfill)
    return im


def wrap(text, fname, size, maxw):
    words, lines, cur = text.split(), [], ''
    for wd in words:
        trial = (cur + ' ' + wd).strip()
        if cur and text_img(trial, fname, size, (0, 0, 0)).width > maxw:
            lines.append(cur)
            cur = wd
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def text_block(text, fname, size, fill, maxw, lh=1.35, align='c'):
    lines = wrap(text, fname, size, maxw)
    ims = [text_img(l, fname, size, fill) for l in lines]
    if not ims:
        return Image.new('RGBA', (1, 1))
    step = int(size * lh)
    w = max(i.width for i in ims)
    out = Image.new('RGBA', (w, step * (len(ims) - 1) + ims[-1].height), (0, 0, 0, 0))
    for k, im in enumerate(ims):
        x = (w - im.width) // 2 if align == 'c' else (w - im.width if align == 'r' else 0)
        out.alpha_composite(im, (x, k * step))
    return out


# ---------- easing ----------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def prog(t, t0, d):
    return clamp((t - t0) / d) if d > 0 else float(t >= t0)


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_io(x):
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def back_out(x, s=1.6):
    x -= 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def lerp(a, b, f):
    return a + (b - a) * f


def mix(c1, c2, f):
    return tuple(int(lerp(a, b, f)) for a, b in zip(c1, c2))


# ---------- compositing ----------
def put(base, im, cx, cy, alpha=1.0, scale=1.0, anchor='c'):
    if im is None or alpha <= 0.003:
        return
    if abs(scale - 1) > 0.004:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    if alpha < 0.997:
        a = im.getchannel('A').point(lambda v: int(v * alpha))
        im = im.copy()
        im.putalpha(a)
    if anchor == 'c':
        x, y = int(cx - im.width / 2), int(cy - im.height / 2)
    elif anchor == 'r':
        x, y = int(cx - im.width), int(cy - im.height / 2)
    else:
        x, y = int(cx), int(cy - im.height / 2)
    base.alpha_composite(im, (x, y)) if 0 <= x and 0 <= y and x + im.width <= base.width and y + im.height <= base.height \
        else _safe_comp(base, im, x, y)


def _safe_comp(base, im, x, y):
    l, t = max(0, x), max(0, y)
    r, b = min(base.width, x + im.width), min(base.height, y + im.height)
    if r <= l or b <= t:
        return
    base.alpha_composite(im.crop((l - x, t - y, r - x, b - y)), (l, t))


def shadow(im, off=(8, 10), blur=12, op=0.45):
    pad = blur * 2 + max(abs(off[0]), abs(off[1]))
    out = Image.new('RGBA', (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    a = im.getchannel('A').point(lambda v: int(v * op))
    sh = Image.new('RGBA', im.size, (0, 0, 0, 255))
    sh.putalpha(a)
    out.alpha_composite(sh, (pad + off[0], pad + off[1]))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(im, (pad, pad))
    return out


def rounded(w, h, r, fill, outline=None, width=0):
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=fill, outline=outline, width=width)
    return im


# ---------- themes ----------
THEMES = {
    'cold': dict(name='cold', look='cold', bg=(19, 35, 58), bg2=(31, 55, 88), text=(238, 230, 212), dim=(150, 165, 185),
                 card=(236, 228, 210), cink=(26, 30, 38), a=(214, 176, 92), b=(109, 150, 196), r=(206, 55, 46), c=(176, 172, 160),
                 sea=(20, 38, 62), land=(56, 74, 98), border=(16, 26, 42), coast=(120, 140, 165),
                 ftitle='reem', fhead='changa8', fbody='tajawal5', fnum='oswald', trans='wipe', enter='slide', grain=8),
    'hazard': dict(name='hazard', look='hazard', bg=(16, 17, 14), bg2=(32, 34, 28), text=(240, 238, 228), dim=(150, 152, 140),
                   card=(34, 36, 30), cink=(240, 238, 228), a=(244, 208, 40), b=(150, 226, 88), r=(232, 72, 52), c=(105, 110, 98),
                   sea=(18, 22, 22), land=(44, 48, 42), border=(78, 84, 72), coast=(96, 104, 90),
                   ftitle='changa8', fhead='changa8', fbody='tajawal5', fnum='oswald', trans='glitch', enter='flicker', grain=7),
    'ocean': dict(name='ocean', look='night', bg=(6, 24, 38), bg2=(12, 52, 72), text=(234, 244, 248), dim=(140, 176, 190),
                  card=(10, 40, 58), cink=(234, 244, 248), a=(228, 192, 112), b=(124, 212, 232), r=(218, 78, 62), c=(104, 138, 150),
                  sea=(8, 36, 54), land=(36, 64, 72), border=(76, 116, 126), coast=(110, 160, 170),
                  ftitle='ruqaa', fhead='messiri', fbody='mada', fnum='oswald', trans='wave', enter='rise', grain=6),
    'paper': dict(name='paper', look='cold', bg=(236, 228, 208), bg2=(244, 238, 222), text=(30, 28, 26), dim=(112, 102, 92),
                  card=(252, 250, 244), cink=(30, 28, 26), a=(200, 58, 38), b=(36, 66, 108), r=(200, 58, 38), c=(206, 192, 160),
                  sea=(206, 218, 222), land=(238, 228, 206), border=(122, 112, 96), coast=(122, 112, 96),
                  ftitle='amiri', fhead='mada9', fbody='mada', fnum='oswald', trans='push', enter='stamp', grain=5),
    'night': dict(name='night', look='night', bg=(6, 20, 16), bg2=(12, 38, 30), text=(232, 242, 226), dim=(140, 170, 150),
                  card=(10, 34, 28), cink=(232, 242, 226), a=(222, 170, 70), b=(92, 228, 140), r=(226, 86, 62), c=(92, 124, 104),
                  sea=(8, 26, 32), land=(30, 50, 40), border=(70, 104, 82), coast=(92, 140, 108),
                  ftitle='rakkas', fhead='messiri', fbody='tajawal5', fnum='oswald', trans='iris', enter='scale', grain=7),
}


@functools.lru_cache(None)
def background(name):
    T = THEMES[name]
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W * 0.5) / W) ** 2 + ((y - H * 0.45) / H) ** 2)
    f = np.clip(1 - d * 1.5, 0, 1)[..., None]
    img = np.array(T['bg'], np.float32) * (1 - f) + np.array(T['bg2'], np.float32) * f
    im = Image.fromarray(img.astype(np.uint8)).convert('RGBA')
    dr = ImageDraw.Draw(im)
    if name == 'cold':
        for gx in range(0, W, 120):
            dr.line((gx, 0, gx, H), fill=T['bg2'] + (60,), width=1)
        for gy in range(0, H, 120):
            dr.line((0, gy, W, gy), fill=T['bg2'] + (60,), width=1)
    elif name == 'hazard':
        for gx in range(0, W, 60):
            dr.line((gx, 0, gx, H), fill=(40, 42, 36, 255), width=1)
        for gy in range(0, H, 60):
            dr.line((0, gy, W, gy), fill=(40, 42, 36, 255), width=1)
    elif name == 'ocean':
        for k in range(14):
            y0 = 140 + k * 70
            pts = [(x, y0 + 10 * math.sin(x / 140 + k)) for x in range(0, W + 40, 40)]
            dr.line(pts, fill=(20, 70, 92, 255), width=2)
    elif name == 'paper':
        a = np.asarray(im).astype(np.int16)
        rng = np.random.default_rng(9)
        a[..., :3] += rng.integers(-9, 10, (H, W, 1), dtype=np.int16)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
        dr = ImageDraw.Draw(im)
        for gx in range(160, W, 400):
            dr.line((gx, 60, gx, H - 60), fill=(200, 190, 168, 255), width=2)
        dr.line((60, 46, W - 60, 46), fill=(60, 55, 50, 255), width=4)
        dr.line((60, 56, W - 60, 56), fill=(60, 55, 50, 255), width=1)
        dr.line((60, H - 46, W - 60, H - 46), fill=(60, 55, 50, 255), width=1)
    else:
        cx, cy = W // 2, H // 2
        for r in range(160, 1400, 160):
            dr.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(20, 52, 40, 255), width=2)
        dr.line((0, cy, W, cy), fill=(20, 52, 40, 255), width=2)
        dr.line((cx, 0, cx, H), fill=(20, 52, 40, 255), width=2)
    return im


@functools.lru_cache(None)
def _grain(seed, amp):
    rng = np.random.default_rng(seed)
    return rng.normal(0, amp, (H, W, 1)).astype(np.float32)


@functools.lru_cache(None)
def _vign(name):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    k = {'night': 0.42, 'ocean': 0.38, 'paper': 0.16}.get(name, 0.32)
    v = 1 - k * np.clip(d - 0.45, 0, 1) ** 1.6
    if name == 'hazard':
        v = v * np.where((np.arange(H) % 4) < 1, 0.9, 1.0)[:, None]
    return v[..., None].astype(np.float32)


def finish(img, name, t):
    T = THEMES[name]
    a = np.asarray(img.convert('RGB'), np.float32)
    a = a * _vign(name) + _grain(int(t * FPS) % 6, T['grain'])
    if name == 'cold':
        a *= 1 + 0.012 * math.sin(t * 23.0) * math.sin(t * 7.1)
    elif name == 'ocean':
        a[..., 2] *= 1.03
    elif name == 'night':
        a[..., 1] *= 1.015
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def grade_photo(im, name, w, h, night=False):
    """Fit-crop a photo to w×h and grade it in the theme's look."""
    im = im.convert('RGB')
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s + 1), int(im.height * s + 1)), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((l, t, l + w, t + h))
    g = np.asarray(im.convert('L'), np.float32) / 255
    g = np.clip((g - 0.08) * 1.12, 0, 1)
    T = THEMES[name]
    if name == 'cold':
        lo, hi = np.array((22, 30, 46), np.float32), np.array((236, 224, 198), np.float32)
        out = lo + (hi - lo) * g[..., None]
    elif name == 'ocean':
        lo, hi = np.array((6, 28, 46), np.float32), np.array((214, 238, 244), np.float32)
        out = lo + (hi - lo) * (g ** 0.95)[..., None]
    elif name == 'paper':
        yy, xx = np.mgrid[0:h, 0:w]
        dots = (np.sin(xx * 0.9) * np.sin(yy * 0.9) * 0.5 + 0.5).astype(np.float32)
        gg = np.clip((g - 0.5) * 1.35 + 0.5, 0, 1)
        v = np.where(gg < 0.25, 0.0, np.where(gg > 0.85, 1.0, (gg > dots * 0.6 + 0.2).astype(np.float32) * 0.35 + gg * 0.65))
        ink, pap = np.array((30, 28, 26), np.float32), np.array((236, 228, 208), np.float32)
        out = ink + (pap - ink) * v[..., None]
    elif name == 'hazard':
        rgb = np.asarray(im, np.float32) / 255
        out = (0.35 * rgb + 0.65 * g[..., None]) * np.array((222, 232, 196), np.float32)
    else:
        rgb = np.asarray(im, np.float32)
        if night:
            out = g[..., None] ** 0.9 * np.array((120, 255, 150), np.float32)
        else:
            out = rgb * np.array((1.05, 0.97, 0.82), np.float32) * 0.92
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).convert('RGBA')


# ---------- flags ----------
def _star(dr, cx, cy, r, fill, rot=-90):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.4
        a = math.radians(rot + i * 36)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    dr.polygon(pts, fill=fill)


def _hstripes(dr, w, h, cols):
    n = len(cols)
    for i, c in enumerate(cols):
        dr.rectangle((0, h * i / n, w, h * (i + 1) / n), fill=c)


@functools.lru_cache(None)
def flag(code, w, h=None):
    h = h or int(w * 2 / 3)
    S = 3
    W2, H2 = w * S, h * S
    im = Image.new('RGBA', (W2, H2), (255, 255, 255, 255))
    dr = ImageDraw.Draw(im)
    R, Wt, B, G, K, Y = (206, 17, 38), (255, 255, 255), (0, 52, 120), (0, 122, 61), (0, 0, 0), (255, 206, 0)
    if code == 'USA':
        for i in range(13):
            dr.rectangle((0, H2 * i / 13, W2, H2 * (i + 1) / 13), fill=(178, 34, 52) if i % 2 == 0 else Wt)
        cw, ch = W2 * 0.4, H2 * 7 / 13
        dr.rectangle((0, 0, cw, ch), fill=(60, 59, 110))
        for r in range(9):
            for c in range(11 if r % 2 == 0 else 10):
                if c % 2 == r % 2:
                    _star(dr, cw * (c + 1) / 12, ch * (r + 1) / 10, ch / 26, Wt)
    elif code == 'KOR':
        cx, cy, r = W2 / 2, H2 / 2, H2 / 4
        dr.pieslice((cx - r, cy - r, cx + r, cy + r), 180 + 33.7, 33.7, fill=(205, 46, 58))
        dr.pieslice((cx - r, cy - r, cx + r, cy + r), 33.7, 180 + 33.7, fill=(0, 71, 160))
        a = math.radians(33.7)
        for sgn, col in ((1, (205, 46, 58)), (-1, (0, 71, 160))):
            ox, oy = cx + sgn * r / 2 * math.cos(a + math.pi), cy + sgn * r / 2 * math.sin(a + math.pi)
            dr.ellipse((ox - r / 2, oy - r / 2, ox + r / 2, oy + r / 2), fill=col)
        for ang, pat in ((-33.7 - 90, (1, 1, 1)), (33.7 - 90, (1, 0, 1)), (146.3 - 90, (0, 1, 0)), (-146.3 - 90, (0, 0, 0))):
            for j, solid in enumerate(pat):
                d0 = r * 1.5 + j * r * 0.25
                bl = Image.new('RGBA', (int(r), int(r * 0.17)), (0, 0, 0, 0))
                bd = ImageDraw.Draw(bl)
                if solid:
                    bd.rectangle((0, 0, bl.width, bl.height), fill=K)
                else:
                    bd.rectangle((0, 0, bl.width * 0.46, bl.height), fill=K)
                    bd.rectangle((bl.width * 0.54, 0, bl.width, bl.height), fill=K)
                bl = bl.rotate(-(ang + 90), expand=True, resample=Image.BICUBIC)
                px, py = cx + d0 * math.cos(math.radians(ang)), cy + d0 * math.sin(math.radians(ang))
                im.alpha_composite(bl, (int(px - bl.width / 2), int(py - bl.height / 2)))
    elif code == 'PRK':
        _hstripes(dr, W2, H2, [(2, 79, 162)] * 1 + [(237, 28, 39)] * 4 + [(2, 79, 162)])
        dr.rectangle((0, H2 / 6, W2, H2 * 0.2), fill=Wt)
        dr.rectangle((0, H2 * 0.8, W2, H2 * 5 / 6), fill=Wt)
        dr.ellipse((W2 * 0.22, H2 * 0.3, W2 * 0.22 + H2 * 0.4, H2 * 0.7), fill=Wt)
        _star(dr, W2 * 0.22 + H2 * 0.2, H2 * 0.5, H2 * 0.19, (237, 28, 39))
    elif code == 'CHN':
        dr.rectangle((0, 0, W2, H2), fill=(222, 41, 16))
        _star(dr, W2 * 0.166, H2 * 0.25, H2 * 0.15, Y)
        for (x, y) in ((0.33, 0.1), (0.4, 0.2), (0.4, 0.35), (0.33, 0.45)):
            _star(dr, W2 * x, H2 * y, H2 * 0.05, Y)
    elif code == 'SUN':
        dr.rectangle((0, 0, W2, H2), fill=(204, 0, 0))
        u = H2 / 20
        dr.arc((u * 2.2, u * 2.6, u * 7.6, u * 8.0), 120, 330, fill=Y, width=int(u * 0.9))
        dr.line((u * 3.0, u * 7.6, u * 6.4, u * 4.2), fill=Y, width=int(u * 0.8))
        dr.line((u * 5.4, u * 3.2, u * 7.2, u * 5.0), fill=Y, width=int(u * 1.0))
        _star(dr, u * 5, u * 1.7, u * 1.0, Y)
    elif code == 'UN':
        dr.rectangle((0, 0, W2, H2), fill=(91, 146, 229))
        cx, cy, r = W2 / 2, H2 / 2, H2 * 0.27
        for k in range(4):
            rr = r * (1 - k * 0.25)
            dr.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=Wt, width=max(2, int(H2 * 0.012)))
        dr.line((cx - r, cy, cx + r, cy), fill=Wt, width=max(2, int(H2 * 0.012)))
        dr.line((cx, cy - r, cx, cy + r), fill=Wt, width=max(2, int(H2 * 0.012)))
        for s in (-1, 1):
            dr.arc((cx - r * 1.45, cy - r * 1.35, cx + r * 1.45, cy + r * 1.35), 100 if s < 0 else -60, 240 if s < 0 else 80, fill=Wt,
                   width=int(H2 * 0.03))
    elif code == 'GBR':
        dr.rectangle((0, 0, W2, H2), fill=(1, 33, 105))
        t = H2 * 0.2
        dr.line((0, 0, W2, H2), fill=Wt, width=int(t))
        dr.line((0, H2, W2, 0), fill=Wt, width=int(t))
        dr.line((0, 0, W2, H2), fill=(200, 16, 46), width=int(t / 3))
        dr.line((0, H2, W2, 0), fill=(200, 16, 46), width=int(t / 3))
        dr.rectangle((W2 / 2 - t * 0.85, 0, W2 / 2 + t * 0.85, H2), fill=Wt)
        dr.rectangle((0, H2 / 2 - t * 0.85, W2, H2 / 2 + t * 0.85), fill=Wt)
        dr.rectangle((W2 / 2 - t / 2, 0, W2 / 2 + t / 2, H2), fill=(200, 16, 46))
        dr.rectangle((0, H2 / 2 - t / 2, W2, H2 / 2 + t / 2), fill=(200, 16, 46))
    elif code == 'TUR':
        dr.rectangle((0, 0, W2, H2), fill=(227, 10, 23))
        r = H2 * 0.25
        dr.ellipse((W2 * 0.25 - r, H2 / 2 - r, W2 * 0.25 + r, H2 / 2 + r), fill=Wt)
        r2 = r * 0.8
        dr.ellipse((W2 * 0.29 - r2, H2 / 2 - r2, W2 * 0.29 + r2, H2 / 2 + r2), fill=(227, 10, 23))
        _star(dr, W2 * 0.45, H2 / 2, H2 * 0.12, Wt, rot=180)
    elif code == 'FRA':
        for i, c in enumerate(((0, 35, 149), Wt, (237, 41, 57))):
            dr.rectangle((W2 * i / 3, 0, W2 * (i + 1) / 3, H2), fill=c)
    elif code == 'KWT':
        _hstripes(dr, W2, H2, [(0, 122, 61), Wt, (206, 17, 38)])
        dr.polygon([(0, 0), (W2 * 0.25, H2 / 3), (W2 * 0.25, H2 * 2 / 3), (0, H2)], fill=K)
    elif code == 'SAU':
        dr.rectangle((0, 0, W2, H2), fill=(0, 108, 53))
        ti = text_img('لا إله إلا الله محمد رسول الله', 'kufi', int(H2 * 0.11), Wt)
        im.alpha_composite(ti, (int(W2 / 2 - ti.width / 2), int(H2 * 0.3 - ti.height / 2)))
        dr.line((W2 * 0.22, H2 * 0.66, W2 * 0.78, H2 * 0.66), fill=Wt, width=int(H2 * 0.035))
        dr.rectangle((W2 * 0.7, H2 * 0.6, W2 * 0.72, H2 * 0.72), fill=Wt)
    elif code in ('EGY', 'SYR', 'IRQ'):
        _hstripes(dr, W2, H2, [(206, 17, 38), Wt, K])
        if code == 'EGY':
            dr.polygon([(W2 * 0.5, H2 * 0.38), (W2 * 0.56, H2 * 0.46), (W2 * 0.54, H2 * 0.62), (W2 * 0.46, H2 * 0.62), (W2 * 0.44, H2 * 0.46)],
                       fill=(192, 147, 0))
        elif code == 'SYR':
            for x in (0.33, 0.67):
                _star(dr, W2 * x, H2 / 2, H2 * 0.12, (0, 122, 61))
        else:
            for x in (0.3, 0.5, 0.7):
                _star(dr, W2 * x, H2 / 2, H2 * 0.09, (0, 122, 61))
            ti = text_img('الله أكبر', 'kufi', int(H2 * 0.085), (0, 122, 61))
            im.alpha_composite(ti, (int(W2 * 0.5 - ti.width / 2), int(H2 * 0.585)))
    elif code == 'ISR':
        dr.rectangle((0, H2 * 0.1, W2, H2 * 0.25), fill=(0, 56, 184))
        dr.rectangle((0, H2 * 0.75, W2, H2 * 0.9), fill=(0, 56, 184))
        cx, cy, r = W2 / 2, H2 / 2, H2 * 0.17
        for rot in (-90, 90):
            pts = [(cx + r * math.cos(math.radians(rot + k * 120)), cy + r * math.sin(math.radians(rot + k * 120))) for k in range(3)]
            dr.polygon(pts, outline=(0, 56, 184), width=max(2, int(H2 * 0.03)))
    elif code == 'SWE':
        dr.rectangle((0, 0, W2, H2), fill=(0, 106, 167))
        dr.rectangle((W2 * 5 / 16, 0, W2 * 7 / 16, H2), fill=(254, 204, 0))
        dr.rectangle((0, H2 * 0.4, W2, H2 * 0.6), fill=(254, 204, 0))
    im = im.resize((w, h), Image.LANCZOS)
    out = Image.new('RGBA', (w + 4, h + 4), (0, 0, 0, 0))
    out.alpha_composite(im, (2, 2))
    ImageDraw.Draw(out).rectangle((1, 1, w + 2, h + 2), outline=(0, 0, 0, 90), width=2)
    return out


FLAG_CODES = {'ISR', 'USA', 'KOR', 'PRK', 'CHN', 'SUN', 'UN', 'GBR', 'TUR', 'FRA', 'KWT', 'SAU', 'EGY', 'SYR', 'IRQ', 'SWE'}


# ---------- icons (drawn on a 100-unit grid) ----------
@functools.lru_cache(None)
def icon(name, size, col):
    S = 4
    s = size * S
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = s / 100
    c = tuple(col) + (255,) if len(col) == 3 else col

    def P(*pts):
        return [(x * u, y * u) for x, y in pts]

    def E(x0, y0, x1, y1, **k):
        d.ellipse((x0 * u, y0 * u, x1 * u, y1 * u), **k)

    def Rr(x0, y0, x1, y1, r=0, **k):
        d.rounded_rectangle((x0 * u, y0 * u, x1 * u, y1 * u), r * u, **k)

    if name in ('person', 'diver', 'firefighter', 'soldier'):
        E(38, 8, 62, 32, fill=c)
        d.polygon(P((30, 38), (70, 38), (76, 70), (64, 70), (62, 96), (52, 96), (50, 72), (48, 96), (38, 96), (36, 70), (24, 70)), fill=c)
        if name == 'soldier':
            d.pieslice((33 * u, 3 * u, 67 * u, 30 * u), 180, 360, fill=c)
            Rr(29, 14, 71, 18, 1, fill=c)
            d.line(P((74, 30), (80, 92)), fill=c, width=int(4 * u))
        elif name == 'firefighter':
            d.polygon(P((28, 18), (72, 18), (64, 8), (36, 8)), fill=c)
            Rr(26, 16, 74, 21, 2, fill=c)
        elif name == 'diver':
            E(42, 14, 58, 26, fill=(0, 0, 0, 0), outline=(0, 0, 0, 255), width=int(3 * u))
            Rr(64, 40, 74, 66, 3, fill=c)
    elif name == 'tank':
        Rr(8, 58, 92, 84, 12, fill=c)
        d.polygon(P((20, 58), (80, 58), (72, 40), (30, 40)), fill=c)
        Rr(40, 30, 66, 44, 4, fill=c)
        Rr(62, 33, 98, 38, 1, fill=c)
        for x in (18, 34, 50, 66, 82):
            E(x - 6, 65, x + 6, 77, fill=(0, 0, 0, 0), outline=(0, 0, 0, 160), width=int(2 * u))
    elif name == 'jet':
        d.polygon(P((50, 4), (56, 30), (56, 44), (94, 62), (94, 70), (56, 62), (55, 82), (68, 92), (68, 97), (50, 92), (32, 97), (32, 92),
                    (45, 82), (44, 62), (6, 70), (6, 62), (44, 44), (44, 30)), fill=c)
    elif name == 'heli':
        E(24, 40, 70, 70, fill=c)
        Rr(66, 50, 96, 56, 2, fill=c)
        Rr(88, 42, 94, 60, 2, fill=c)
        Rr(8, 30, 90, 34, 1, fill=c)
        Rr(46, 32, 50, 42, 0, fill=c)
        Rr(26, 74, 66, 77, 1, fill=c)
        d.line(P((36, 68), (32, 76)), fill=c, width=int(3 * u))
        d.line(P((58, 68), (62, 76)), fill=c, width=int(3 * u))
    elif name == 'ship':
        d.polygon(P((4, 60), (96, 60), (84, 82), (14, 82)), fill=c)
        Rr(34, 40, 66, 60, 2, fill=c)
        Rr(46, 24, 54, 40, 1, fill=c)
    elif name == 'bomb':
        E(26, 18, 74, 84, fill=c)
        d.polygon(P((38, 80), (62, 80), (72, 98), (28, 98)), fill=c)
    elif name == 'reactor':
        d.polygon(P((20, 96), (30, 30), (70, 30), (80, 96)), fill=c)
        Rr(8, 70, 18, 96, 1, fill=c)
        Rr(84, 60, 92, 96, 1, fill=c)
        for k, x in enumerate((36, 50, 64)):
            E(x - 9, 10 - k * 2, x + 9, 26 - k * 2, fill=c[:3] + (110,))
    elif name == 'clock':
        E(8, 8, 92, 92, outline=c, width=int(8 * u))
        d.line(P((50, 50), (50, 22)), fill=c, width=int(7 * u))
        d.line(P((50, 50), (70, 60)), fill=c, width=int(7 * u))
    elif name == 'bus':
        Rr(6, 20, 94, 80, 10, fill=c)
        for x in (14, 34, 54, 74):
            Rr(x, 28, x + 14, 46, 2, fill=(0, 0, 0, 120))
        E(16, 72, 32, 88, fill=(0, 0, 0, 255))
        E(68, 72, 84, 88, fill=(0, 0, 0, 255))
    elif name == 'money':
        Rr(4, 26, 96, 74, 6, fill=c)
        E(36, 34, 64, 66, fill=(0, 0, 0, 90))
        ti = text_img('$', 'oswald', int(26 * u), (0, 0, 0, 200))
        im.alpha_composite(ti, (int(50 * u - ti.width / 2), int(50 * u - ti.height / 2)))
    elif name == 'fire':
        d.polygon(P((50, 2), (70, 30), (84, 56), (80, 80), (64, 96), (36, 96), (20, 80), (16, 56), (30, 36), (38, 48), (42, 22)), fill=c)
        d.polygon(P((50, 50), (62, 66), (62, 84), (50, 94), (38, 84), (40, 68)), fill=(255, 255, 255, 140))
    elif name == 'wave':
        for k in range(3):
            pts = [(x * u, (30 + k * 22 + 8 * math.sin(x / 100 * 2 * math.pi * 2)) * u) for x in range(0, 101, 4)]
            d.line(pts, fill=c, width=int(7 * u), joint='curve')
    elif name == 'rad':
        E(2, 2, 98, 98, fill=c)
        for a0 in (-90, 30, 150):
            d.pieslice((14 * u, 14 * u, 86 * u, 86 * u), a0 - 30, a0 + 30, fill=(0, 0, 0, 255))
        E(38, 38, 62, 62, fill=c)
        E(43, 43, 57, 57, fill=(0, 0, 0, 255))
    elif name == 'who':
        E(6, 6, 94, 94, outline=c, width=int(6 * u))
        d.line(P((50, 16), (50, 88)), fill=c, width=int(6 * u))
        d.arc((34 * u, 26 * u, 66 * u, 50 * u), 180, 90, fill=c, width=int(5 * u))
        d.arc((34 * u, 46 * u, 66 * u, 70 * u), 270, 180, fill=c, width=int(5 * u))
    elif name == 'book':
        d.polygon(P((6, 20), (48, 28), (48, 90), (6, 82)), fill=c)
        d.polygon(P((94, 20), (52, 28), (52, 90), (94, 82)), fill=c)
    elif name == 'missile':
        d.polygon(P((50, 2), (60, 18), (60, 74), (72, 92), (72, 98), (28, 98), (28, 92), (40, 74), (40, 18)), fill=c)
    elif name == 'radio':
        d.polygon(P((50, 20), (30, 96), (38, 96), (50, 50), (62, 96), (70, 96)), fill=c)
        E(44, 12, 56, 24, fill=c)
        for k, r in enumerate((16, 28)):
            d.arc(((50 - r) * u, (18 - r) * u, (50 + r) * u, (18 + r) * u), 200, 340, fill=c, width=int(5 * u))
    elif name == 'boat':
        d.polygon(P((4, 52), (96, 52), (82, 80), (18, 80)), fill=c)
        Rr(46, 20, 52, 52, 0, fill=c)
        d.polygon(P((52, 22), (80, 46), (52, 46)), fill=c)
    elif name == 'barrel':
        Rr(22, 8, 78, 94, 10, fill=c)
        for y in (30, 70):
            d.line(P((22, y), (78, y)), fill=(0, 0, 0, 140), width=int(5 * u))
    elif name == 'flag_down':
        Rr(20, 8, 26, 96, 1, fill=c)
        d.polygon(P((26, 52), (86, 60), (26, 82)), fill=c)
    else:
        E(10, 10, 90, 90, fill=c)
    return im.resize((size, size), Image.LANCZOS)

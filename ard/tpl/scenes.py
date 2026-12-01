"""Data-driven themed scenes. build(theme, kind, params, dur) -> draw(t) returning an RGBA frame (W×H)."""
import functools, json, math, os, re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from core import *

IMG = '/home/claude/tpl/img/'


# ---------- theme widgets ----------
def card(T, w, h, kind='card'):
    n = T['look']
    if n == 'cold':
        im = Image.new('RGBA', (w, h), T['card'] + (255,))
        a = np.asarray(im).astype(np.int16)
        rng = np.random.default_rng(w * 7 + h)
        a[..., :3] += rng.integers(-7, 8, (h, w, 1), dtype=np.int16)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, w, 9), fill=T['r'] + (255,))
        d.rectangle((14, 22, w - 15, h - 15), outline=T['cink'] + (40,), width=2)
    elif n == 'hazard':
        im = Image.new('RGBA', (w, h), T['card'] + (245,))
        d = ImageDraw.Draw(im)
        for x in range(-40, w + 40, 34):
            d.polygon([(x, 0), (x + 17, 0), (x + 3, 14), (x - 14, 14)], fill=T['a'] + (255,))
        d.rectangle((0, 14, w, 16), fill=(0, 0, 0, 255))
        L = 34
        for (x, y, sx, sy) in ((6, 22, 1, 1), (w - 7, 22, -1, 1), (6, h - 7, 1, -1), (w - 7, h - 7, -1, -1)):
            d.line((x, y, x + sx * L, y), fill=T['a'] + (255,), width=4)
            d.line((x, y, x, y + sy * L), fill=T['a'] + (255,), width=4)
    else:
        im = rounded(w, h, 18, T['card'] + (225,), T['a'] + (255,), 3)
        d = ImageDraw.Draw(im)
        for (x, y, sx, sy) in ((12, 12, 1, 1), (w - 13, 12, -1, 1), (12, h - 13, 1, -1), (w - 13, h - 13, -1, -1)):
            d.line((x, y, x + sx * 26, y), fill=T['b'] + (255,), width=3)
            d.line((x, y, x, y + sy * 26), fill=T['b'] + (255,), width=3)
    return im


def tag_img(T, text, size=40):
    n = T['look']
    if n == 'cold':
        ti = text_img(text, T['fhead'], size, T['cink'])
        im = Image.new('RGBA', (ti.width + 50, ti.height + 22), T['card'] + (255,))
        ImageDraw.Draw(im).rectangle((im.width - 12, 0, im.width, im.height), fill=T['r'] + (255,))
        im.alpha_composite(ti, (20, 11))
        return im.rotate(1.2, expand=True, resample=Image.BICUBIC)
    if n == 'hazard':
        ti = text_img(text, T['fhead'], size, (0, 0, 0))
        im = Image.new('RGBA', (ti.width + 44, ti.height + 20), T['a'] + (255,))
        im.alpha_composite(ti, (22, 10))
        return im
    ti = text_img(text, T['fhead'], size, T['a'])
    im = rounded(ti.width + 48, ti.height + 22, 12, (4, 16, 12, 220), T['a'] + (255,), 2)
    im.alpha_composite(ti, (24, 11))
    return im


def head_col(T):
    return T['cink'] if T['look'] == 'cold' else T['a']


def num_font(T, s):
    return T['fnum'] if all(ord(ch) < 0x2300 for ch in s) and not re.search('[؀-ۿ]', s) else T['fhead']


def enter(T, base, im, cx, cy, t, t0, d=0.45, anchor='c', alpha=1.0):
    if im is None or t < t0:
        return
    p = prog(t, t0, d)
    n = T['look']
    if T['enter'] == 'rise':
        f = ease_out(p)
        put(base, im, cx, cy + (1 - f) * 70, alpha * f, anchor=anchor)
        return
    if T['enter'] == 'stamp':
        f = ease_out(p)
        put(base, im, cx, cy, alpha * min(1, p * 3), scale=1.22 - 0.22 * f, anchor=anchor)
        return
    if n == 'cold':
        f = ease_out(p)
        put(base, im, cx + (1 - f) * 110, cy, alpha * f, anchor=anchor)
    elif n == 'hazard':
        seq = (0, 1, 0, 0, 1, 1, 0, 1, 1, 1, 1)
        on = seq[min(10, int(p * 10))] if p < 1 else 1
        jit = 0 if p >= 1 else (8 if int(t * 60) % 2 else -8)
        put(base, im, cx + jit, cy, alpha * (on * 0.95 + 0.05 * (p >= 1)), anchor=anchor)
    else:
        f = back_out(p, 1.3)
        put(base, im, cx, cy, alpha * min(1, p * 2.2), scale=0.86 + 0.14 * f, anchor=anchor)


def bg_frame(T, t):
    im = background(T['name']).copy()
    if T['name'] == 'night':
        d = ImageDraw.Draw(im)
        a = t * 0.9
        cx, cy = W // 2, H // 2
        for k in range(14):
            ang = a - k * 0.025
            d.line((cx, cy, cx + 1300 * math.cos(ang), cy + 1300 * math.sin(ang)), fill=(40, 120, 80, max(0, 30 - k * 2)), width=3)
    return im


def camera(im, t, dur, z0=1.0, z1=1.05, pan=(0, 0)):
    f = ease_io(clamp(t / max(dur, 0.1)))
    z = z0 + (z1 - z0) * f
    if abs(z - 1) < 0.002 and pan == (0, 0) and im.size == (W, H):
        return im
    w, h = im.width / z, im.height / z
    cx = im.width / 2 + pan[0] * f
    cy = im.height / 2 + pan[1] * f
    cx = min(max(cx, w / 2), im.width - w / 2)
    cy = min(max(cy, h / 2), im.height - h / 2)
    box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return im.resize((W, H), Image.BILINEAR, box=box)


@functools.lru_cache(None)
def load_photo(key, name, w, h, night=False):
    p = IMG + key + '.jpg'
    if not os.path.exists(p):
        return None
    return grade_photo(Image.open(p), name, w, h, night)


def caption(T, text):
    n = T['look']
    ti = text_img(text, T['fbody'], 42, T['cink'] if n == 'cold' else T['text'])
    if n == 'cold':
        im = Image.new('RGBA', (ti.width + 80, ti.height + 30), T['card'] + (250,))
        ImageDraw.Draw(im).rectangle((im.width - 16, 0, im.width, im.height), fill=T['r'] + (255,))
        im.alpha_composite(ti, (30, 15))
    elif n == 'hazard':
        im = Image.new('RGBA', (ti.width + 90, ti.height + 30), (0, 0, 0, 225))
        d = ImageDraw.Draw(im)
        d.rectangle((im.width - 14, 0, im.width, im.height), fill=T['a'] + (255,))
        d.ellipse((18, im.height / 2 - 8, 34, im.height / 2 + 8), fill=T['r'] + (255,))
        im.alpha_composite(ti, (46, 15))
    else:
        im = rounded(ti.width + 80, ti.height + 30, 12, (4, 16, 12, 225), T['a'] + (255,), 2)
        im.alpha_composite(ti, (40, 15))
    return im


# ---------- geography ----------
@functools.lru_cache(None)
def countries():
    return json.load(open('/home/claude/tpl/countries.json'))


def _polys(g):
    if g['type'] == 'Polygon':
        yield g['coordinates']
    elif g['type'] == 'MultiPolygon':
        yield from g['coordinates']


class Proj:
    def __init__(self, view, w, h):
        self.lon, self.lat, span = view
        self.w, self.h = w, h
        self.s = w / span
        self.k = self.s / math.cos(math.radians(self.lat))

    def __call__(self, lon, lat):
        return self.w / 2 + (lon - self.lon) * self.s, self.h / 2 - (lat - self.lat) * self.k

    def bbox(self):
        return (self.lon - self.w / 2 / self.s - 1, self.lon + self.w / 2 / self.s + 1,
                self.lat - self.h / 2 / self.k - 1, self.lat + self.h / 2 / self.k + 1)


def draw_country(d, P, feat, fill, outline, width, bb):
    for poly in _polys(feat['g']):
        ring = poly[0]
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        if max(xs) < bb[0] or min(xs) > bb[1] or max(ys) < bb[2] or min(ys) > bb[3]:
            continue
        pts = [P(x, y) for x, y in ring]
        if len(pts) > 2:
            d.polygon(pts, fill=fill, outline=outline, width=width)


def map_label(T, text, size=50):
    n = T['look']
    if n == 'cold':
        return tag_img(T, text, size)
    col = T['a'] if n == 'night' else T['text']
    return text_img(text, T['fhead'], size, col, stroke=5, sfill=(0, 0, 0, 230))


def build_map(T, p, dur):
    MW, MH = int(W * 1.1), int(H * 1.1)
    P = Proj(p['view'], MW, MH)
    bb = P.bbox()
    base = Image.new('RGBA', (MW, MH), T['sea'] + (255,))
    d = ImageDraw.Draw(base)
    if T['look'] == 'night':
        for gx in range(0, MW, 90):
            d.line((gx, 0, gx, MH), fill=(14, 40, 44, 255))
        for gy in range(0, MH, 90):
            d.line((0, gy, MW, gy), fill=(14, 40, 44, 255))
    feats = countries()
    for f in feats:
        draw_country(d, P, f, T['land'] + (255,), T['border'] + (255,), 2, bb)
    hl = p.get('hl', {})
    layers = []
    for name, key in hl.items():
        lay = Image.new('RGBA', (MW, MH), (0, 0, 0, 0))
        dl = ImageDraw.Draw(lay)
        for f in feats:
            if f['n'] == name:
                draw_country(dl, P, f, T[key] + (235,), T['border'] + (255,), 3, bb)
        if T['look'] == 'hazard' and key in ('a', 'r'):
            hat = Image.new('RGBA', (MW, MH), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hat)
            for x in range(-MH, MW, 26):
                hd.line((x, MH, x + MH, 0), fill=(0, 0, 0, 70), width=8)
            hat.putalpha(Image.fromarray(np.minimum(np.asarray(hat.getchannel('A')), np.asarray(lay.getchannel('A')))))
            lay.alpha_composite(hat)
        layers.append(lay)
    masks = {}
    for (name, key), lay in zip(hl.items(), layers):
        masks[name] = lay.getchannel('A')
    pins = []
    for pin in p.get('pins', []):
        lon, lat, lab = pin[:3]
        fl = pin[3] if len(pin) > 3 else None
        x, y = P(lon, lat)
        im = None
        if fl in FLAG_CODES:
            im = shadow(flag(fl, 120), (4, 6), 6, 0.5)
        elif fl == 'rad':
            im = icon('rad', 84, T['a'])
        li = map_label(T, lab) if lab else None
        pins.append((x, y, im, li))
    tag = tag_img(T, p['tag'], 46) if p.get('tag') else None
    lines = []
    for pts, style, lab in p.get('lines', []):
        lines.append(([P(*q) for q in pts], style, map_label(T, lab, 36) if lab else None))
    arrows = [([P(*q) for q in pts], key, map_label(T, lab, 40) if lab else None) for pts, key, lab in p.get('arrows', [])]
    zones = []
    for pts, key, lab in p.get('zones', []):
        zl = Image.new('RGBA', (MW, MH), (0, 0, 0, 0))
        zd = ImageDraw.Draw(zl)
        pp = [P(*q) for q in pts]
        zd.polygon(pp, fill=T[key] + (150,), outline=T[key] + (255,), width=6)
        for x in range(-MH, MW, 30):
            zd.line((x, MH, x + MH, 0), fill=(255, 255, 255, 0), width=1)
        cx = sum(q[0] for q in pp) / len(pp)
        cy = sum(q[1] for q in pp) / len(pp)
        zones.append((zl, (cx, cy), map_label(T, lab, 40) if lab else None))
    circ = None
    if p.get('circle'):
        lon, lat, km, lab = p['circle']
        cx, cy = P(lon, lat)
        rx = km / (111.3 * math.cos(math.radians(lat))) * P.s
        ry = km / 111.3 * P.k
        circ = (cx, cy, rx, ry, map_label(T, lab, 40))
    cloud = None
    if p.get('cloud'):
        lon, lat, g = p['cloud']
        cx, cy = P(lon, lat)
        rng = np.random.default_rng(3)
        R = 700
        yy, xx = np.mgrid[-R:R, -R:R].astype(np.float32)
        r = np.sqrt((xx * 0.75) ** 2 + yy ** 2) / R
        n = np.array(Image.fromarray(rng.random((28, 28)).astype(np.float32)).resize((2 * R, 2 * R), Image.BICUBIC))
        a = np.clip((1 - r) * 1.6 + (n - 0.5) * 0.9, 0, 1) ** 1.3
        cl = np.zeros((2 * R, 2 * R, 4), np.uint8)
        cl[..., :3] = T['a'] if T['look'] != 'cold' else T['r']
        cl[..., 3] = (a * 150).astype(np.uint8)
        cloud = (Image.fromarray(cl, 'RGBA').filter(ImageFilter.GaussianBlur(30)), cx, cy, g)
    troops = [P(*q) for q in p.get('troops', [])]
    tro_ic = icon('soldier', 64, T['r'])
    bands = []
    for lat0, lat1, lab in p.get('bands', []):
        bl = Image.new('RGBA', (MW, MH), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bl)
        y0, y1 = P(0, lat1)[1], P(0, lat0)[1]
        for x in range(-MH, MW, 28):
            bd.line((x, y1, x + (y1 - y0), y0), fill=T['r'] + (190,), width=7)
        mk = masks.get('Iraq')
        if mk is not None:
            bl.putalpha(Image.fromarray(np.minimum(np.asarray(bl.getchannel('A')), np.asarray(mk))))
        bands.append((bl, (MW * 0.5, (y0 + y1) / 2), map_label(T, lab, 38)))

    def draw(t):
        im = base.copy()
        for k, lay in enumerate(layers):
            a = ease_out(prog(t, 0.15 + 0.15 * k, 0.6))
            if a > 0:
                put(im, lay, MW / 2, MH / 2, a)
        for k, (zl, c, li) in enumerate(zones):
            a = ease_out(prog(t, 0.5 + 0.3 * k, 0.6))
            put(im, zl, MW / 2, MH / 2, a * 0.9)
            if li:
                enter(T, im, li, c[0], c[1], t, 0.8 + 0.3 * k)
        for k, (bl, c, li) in enumerate(bands):
            a = ease_out(prog(t, 0.5 + 0.4 * k, 0.7))
            put(im, bl, MW / 2, MH / 2, a)
            enter(T, im, li, c[0], c[1], t, 0.9 + 0.4 * k)
        if cloud:
            cl, cx, cy, g = cloud
            f = ease_out(prog(t, 0.3, max(1.0, dur * 0.7)))
            sc = 0.05 + g * 1.1 * f
            put(im, cl, cx - 260 * sc, cy - 300 * sc, 0.9, scale=sc)
        dr = ImageDraw.Draw(im)
        for k, (pts, style, li) in enumerate(lines):
            f = ease_io(prog(t, 0.3 + 0.25 * k, 1.0))
            if f <= 0:
                continue
            seg = _partial(pts, f)
            if style == 'dash':
                _dashed(dr, seg, T['cink'] if T['name'] == 'paper' else (T['a'] if T['look'] != 'cold' else T['card']), 6, 22, 14)
            elif style == 'front':
                dr.line(seg, fill=T['r'] + (255,), width=10, joint='curve')
            elif style == 'canal':
                dr.line(seg, fill=(30, 110, 200, 255), width=12, joint='curve')
            elif style == 'river':
                dr.line(seg, fill=(90, 170, 230, 255), width=6, joint='curve')
            elif style == 'dmz':
                dr.line(seg, fill=T['a'] + (150,), width=34, joint='curve')
                dr.line(seg, fill=T['r'] + (255,), width=4, joint='curve')
            if li and f > 0.6:
                mx, my = pts[len(pts) // 2] if len(pts) > 2 else ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
                enter(T, im, li, mx + (160 if style == 'dash' else 0), my - 50, t, 0.3 + 0.25 * k + 0.6)
        for k, (pts, key, li) in enumerate(arrows):
            f = ease_io(prog(t, 0.5 + 0.35 * k, 1.1))
            if f > 0:
                _arrow(dr, _partial(pts, f), T[key], 16)
                if li and f >= 1:
                    enter(T, im, li, pts[-1][0], pts[-1][1] - 70, t, 0.5 + 0.35 * k + 1.1)
        if circ:
            cx, cy, rx, ry, li = circ
            f = ease_out(prog(t, 0.4, 1.0))
            dr.ellipse((cx - rx * f, cy - ry * f, cx + rx * f, cy + ry * f), fill=T['a'] + (50,), outline=T['a'] + (255,), width=6)
            enter(T, im, li, cx, cy - ry - 50, t, 1.2)
        for k, (x, y) in enumerate(troops):
            enter(T, im, tro_ic, x, y, t, 0.4 + 0.18 * k)
        for k, (x, y, pi, li) in enumerate(pins):
            t0 = 0.6 + 0.3 * k
            if t >= t0:
                r = 13 * back_out(prog(t, t0, 0.35))
                dr.ellipse((x - r, y - r, x + r, y + r), fill=T['r'] + (255,) if T['look'] != 'hazard' else T['a'] + (255,),
                           outline=(255, 255, 255, 255), width=4)
            if pi:
                enter(T, im, pi, x, y - 80, t, t0 + 0.1)
            if li:
                enter(T, im, li, x, y + (60 if pi is None else 0) + (0 if pi is None else 60), t, t0 + 0.2)
        fr = camera(im, t, dur, 1.0, 1.06)
        if tag:
            enter(T, fr, tag, W - 70, 90, t, 0.4, anchor='r')
        return fr
    return draw


def _partial(pts, f):
    if f >= 1 or len(pts) < 2:
        return pts
    L = [0]
    for a, b in zip(pts, pts[1:]):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    tgt = L[-1] * f
    out = [pts[0]]
    for i in range(1, len(pts)):
        if L[i] >= tgt:
            seg = (tgt - L[i - 1]) / max(1e-6, L[i] - L[i - 1])
            out.append((lerp(pts[i - 1][0], pts[i][0], seg), lerp(pts[i - 1][1], pts[i][1], seg)))
            break
        out.append(pts[i])
    return out


def _smooth(pts, n=12):
    if len(pts) < 3:
        return pts
    out = []
    for i in range(len(pts) - 1):
        p0 = pts[max(0, i - 1)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[min(len(pts) - 1, i + 2)]
        for k in range(n):
            s = k / n
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * s + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * s * s +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * s ** 3) for j in range(2)))
    out.append(pts[-1])
    return out


def _arrow(dr, pts, col, wd):
    pts = _smooth(pts) if len(pts) > 2 else pts
    if len(pts) < 2:
        return
    dr.line(pts, fill=(0, 0, 0, 120), width=wd + 8, joint='curve')
    dr.line(pts, fill=col + (255,), width=wd, joint='curve')
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    a = math.atan2(y1 - y0, x1 - x0)
    L = wd * 2.6
    tip = (x1 + math.cos(a) * L * 0.5, y1 + math.sin(a) * L * 0.5)
    l = (x1 + math.cos(a + 2.5) * L, y1 + math.sin(a + 2.5) * L)
    r = (x1 + math.cos(a - 2.5) * L, y1 + math.sin(a - 2.5) * L)
    dr.polygon([tip, l, r], fill=col + (255,), outline=(0, 0, 0, 160))


def _dashed(dr, pts, col, wd, on, off):
    for a, b in zip(pts, pts[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = int(L // (on + off)) + 1
        for k in range(n):
            s0, s1 = k * (on + off) / L, min(1, (k * (on + off) + on) / L)
            if s0 >= 1:
                break
            dr.line((lerp(a[0], b[0], s0), lerp(a[1], b[1], s0), lerp(a[0], b[0], s1), lerp(a[1], b[1], s1)), fill=col + (255,), width=wd)


# ---------- simple scene kinds ----------
def build_title_paper(T, p, dur):
    ph = load_photo(p['img'], 'paper', 1180, 560) if p.get('img') else None
    mast = text_img('معلومات الأرض', 'amiri', 64, T['cink'])
    big = text_img(p['h'], T['ftitle'], 150 if len(p['h']) < 14 else 112, T['cink'])
    sub = text_img(p['s'], num_font(T, p['s']), 64, T['a'])
    edition = text_img('عدد خاص', T['fhead'], 36, T['card'])
    ed = Image.new('RGBA', (edition.width + 40, edition.height + 16), T['a'] + (255,))
    ed.alpha_composite(edition, (20, 8))
    frame = None
    if ph is not None:
        frame = Image.new('RGBA', (ph.width + 16, ph.height + 16), T['cink'] + (255,))
        frame.alpha_composite(ph, (8, 8))

    def draw(t):
        im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        enter(T, im, mast, W / 2, 110, t, 0.0, 0.3)
        f = ease_out(prog(t, 0.1, 0.5))
        d.line((W / 2 - 800 * f, 160, W / 2 + 800 * f, 160), fill=T['cink'] + (255,), width=3)
        enter(T, im, big, W / 2, 270, t, 0.25, 0.4)
        enter(T, im, ed, W - 230, 110, t, 0.5, 0.3)
        if frame is not None:
            enter(T, im, frame, W / 2, 690, t, 0.55, 0.5)
            enter(T, im, sub, W - 260, 960, t, 0.9, 0.3)
        else:
            enter(T, im, sub, W / 2, 470, t, 0.6, 0.3)
        return camera(im, t, dur, 1.0, 1.04)
    return draw


def build_title(T, p, dur):
    if T['name'] == 'paper':
        return build_title_paper(T, p, dur)
    ph = load_photo(p['img'], T['name'], int(W * 1.12), int(H * 1.12)) if p.get('img') else None
    big = text_img(p['h'], T['ftitle'], 170 if len(p['h']) < 14 else 130, T['text'], stroke=3, sfill=(0, 0, 0, 160))
    sub = text_img(p['s'], num_font(T, p['s']), 70, T['a'])
    n = T['look']

    def draw(t):
        if ph is not None:
            im = camera(ph, t, dur, 1.0, 1.08)
            im.alpha_composite(Image.new('RGBA', (W, H), (0, 0, 0, 120)))
        else:
            im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        f = ease_out(prog(t, 0.2, 0.6))
        if n == 'cold':
            d.rectangle((W / 2 - 420 * f, 640, W / 2 + 420 * f, 652), fill=T['r'] + (255,))
        elif n == 'hazard':
            band = Image.new('RGBA', (W, 40), (0, 0, 0, 0))
            bd = ImageDraw.Draw(band)
            for x in range(-60, W + 60, 60):
                bd.polygon([(x, 0), (x + 30, 0), (x + 10, 40), (x - 20, 40)], fill=T['a'] + (255,))
            put(im, band, W / 2 - (1 - f) * W, 120, 1)
            put(im, band, W / 2 + (1 - f) * W, H - 120, 1)
            enter(T, im, icon('rad', 120, T['a']), W / 2, 290, t, 0.1)
        else:
            d.line((W / 2 - 500 * f, 650, W / 2 + 500 * f, 650), fill=T['a'] + (255,), width=4)
            d.line((W / 2 - 300 * f, 664, W / 2 + 300 * f, 664), fill=T['b'] + (255,), width=2)
        enter(T, im, big, W / 2, 500, t, 0.15, 0.6)
        enter(T, im, sub, W / 2, 740, t, 0.55, 0.6)
        return im
    return draw


def build_text(T, p, dur):
    hc = head_col(T)
    h = text_block(p['h'], T['fhead'], 104, hc, 1300)
    sub = text_block(p['sub'], T['fbody'], 52, T['cink'] if T['look'] == 'cold' else T['text'], 1300) if p.get('sub') else None
    cw = max(h.width, sub.width if sub else 0) + 200
    ch = h.height + (sub.height + 60 if sub else 0) + 190
    extra = None
    if p.get('flag'):
        extra = flag(p['flag'], 170)
    elif p.get('icon'):
        extra = icon(p['icon'], 150, T['a'])
    elif p.get('memorial'):
        extra = icon('fire', 90, T['a'])
    if extra:
        ch += extra.height + 30
    cd = shadow(card(T, cw, ch))
    stamp = None
    if p.get('stamp'):
        st = text_img(p['stamp'], T['fhead'], 110, T['r'])
        s2 = Image.new('RGBA', (st.width + 60, st.height + 30), (0, 0, 0, 0))
        ImageDraw.Draw(s2).rounded_rectangle((3, 3, s2.width - 4, s2.height - 4), 14, outline=T['r'] + (255,), width=8)
        s2.alpha_composite(st, (30, 15))
        stamp = s2.rotate(-12, expand=True, resample=Image.BICUBIC)
    dim = 0.75 if p.get('memorial') else 1.0

    def draw(t):
        im = bg_frame(T, t)
        enter(T, im, cd, W / 2, H / 2, t, 0.05, 0.5, alpha=dim)
        y = H / 2 - ch / 2 + 95
        if extra:
            enter(T, im, extra, W / 2, y + extra.height / 2, t, 0.3)
            y += extra.height + 30
        enter(T, im, h, W / 2, y + h.height / 2, t, 0.25)
        if sub:
            enter(T, im, sub, W / 2, y + h.height + 60 + sub.height / 2, t, 0.6)
        if stamp and t > 0.9:
            s = 1.5 - 0.5 * ease_out(prog(t, 0.9, 0.25))
            put(im, stamp, W / 2 + cw / 2 - 160, H / 2 + ch / 2 - 90, min(1, (t - 0.9) * 5), scale=s)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_date(T, p, dur):
    n = T['look']
    has_date = bool(p.get('d'))
    pieces = []
    if has_date:
        day = text_img(p['d'], 'oswald', 300, T['cink'] if n == 'cold' else T['a'])
        my = text_img(f"{p['m']} {p['y']}", T['fhead'], 70, T['cink'] if n == 'cold' else T['text'])
    tm = text_img(p['time'], 'oswald', 230 if has_date else 280, T['b'] if n == 'night' else (T['r'] if n == 'cold' else T['a'])) \
        if p.get('time') else None
    cap = text_img(p['cap'], T['fbody'], 50, T['text']) if p.get('cap') else None
    if has_date:
        cw, chh = 620, 640
        cal = card(T, cw, chh)
        d = ImageDraw.Draw(cal)
        if n == 'cold':
            d.rectangle((0, 0, cw, 150), fill=T['r'] + (255,))
            for x in range(60, cw, 90):
                d.ellipse((x - 12, -12, x + 12, 12), fill=T['bg'] + (255,))
            my = text_img(f"{p['m']} {p['y']}", T['fhead'], 70, T['card'])
        cal.alpha_composite(my, (cw // 2 - my.width // 2, 75 - my.height // 2 + (0 if n == 'cold' else 20)))
        cal.alpha_composite(day, (cw // 2 - day.width // 2, 390 - day.height // 2))
        cal = shadow(cal)
    btn = None
    if p.get('button'):
        btn = Image.new('RGBA', (420, 420), (0, 0, 0, 0))
        bd = ImageDraw.Draw(btn)
        bd.ellipse((10, 10, 410, 410), fill=(40, 40, 40, 255), outline=T['a'] + (255,), width=10)
        bd.ellipse((70, 70, 350, 350), fill=(210, 30, 30, 255))
        lab = text_img('AZ-5', 'oswald', 90, (255, 255, 255))
        btn.alpha_composite(lab, (210 - lab.width // 2, 210 - lab.height // 2))

    def draw(t):
        im = bg_frame(T, t)
        if has_date:
            x_cal = W / 2 + (300 if tm else 0)
            enter(T, im, cal, x_cal, H / 2 - 40, t, 0.05, 0.55)
            if tm:
                blink = 1.0 if int(t * 2) % 2 == 0 else 0.6
                enter(T, im, tm, W / 2 - 430, H / 2 - 60, t, 0.5, alpha=blink)
        else:
            if tm:
                enter(T, im, tm, W / 2 + (230 if btn else 0), H / 2 - 80, t, 0.1)
            if btn:
                pt = dur * 0.45
                s = 1.0 - 0.08 * (1 if t > pt else 0) * (1 - prog(t, pt + 0.15, 0.3))
                enter(T, im, btn, W / 2 - 380, H / 2 - 40, t, 0.2, alpha=1.0)
                if t > pt:
                    put(im, Image.new('RGBA', (W, H), (255, 60, 40, 255)), W / 2, H / 2, 0.35 * (1 - prog(t, pt, 0.5)))
        if cap:
            enter(T, im, cap, W / 2, H - 150, t, 0.8)
        return camera(im, t, dur, 1.0, 1.04)
    return draw


def build_photo(T, p, dur):
    ph = load_photo(p['img'], T['name'], int(W * 1.12), int(H * 1.12), night=p.get('night', False))
    if ph is None:
        return build_text(T, {'h': p.get('cap', ''), 'sub': ''}, dur)
    cap = caption(T, p['cap']) if p.get('cap') else None
    badge = None
    if p.get('badge'):
        bt = text_img(p['badge'], num_font(T, p['badge']), 110, T['cink'] if T['look'] == 'cold' else T['a'])
        badge = shadow(card(T, bt.width + 90, bt.height + 70))
        badge.alpha_composite(bt, (badge.width // 2 - bt.width // 2, badge.height // 2 - bt.height // 2 + 6))
    mv = p.get('move', 'in')
    pan = {'in': (0, 0), 'left': (-90, 0), 'right': (90, 0)}.get(mv, (0, 0))

    def draw(t):
        im = camera(ph, t, dur, 1.0, 1.1 if mv == 'in' else 1.04, pan)
        if cap:
            enter(T, im, cap, W - 80, H - 130, t, 0.5, anchor='r')
        if badge:
            enter(T, im, badge, 300, 220, t, 0.8)
        return im
    return draw


def _count(s, f):
    m = re.search(r'\d[\d,]*', s)
    if not m or f >= 1:
        return s
    v = int(m.group().replace(',', ''))
    cur = int(v * ease_out(f))
    txt = f'{cur:,}' if ',' in m.group() else str(cur)
    return s[:m.start()] + txt + s[m.end():]


def build_stat(T, p, dur):
    n = T['look']
    col = T['card'] if T['name'] == 'cold' else T['a']
    lab = text_block(p['lab'], T['fbody'], 58, T['text'], 1400)
    ph = load_photo(p['img'], T['name'], W, H) if p.get('img') else None
    fl = [flag(c, 150) for c in p.get('flags', [])]
    ic = p.get('icon')
    grid = p.get('grid')
    nf = num_font(T, p['n'])

    def draw(t):
        if ph is not None:
            im = ph.copy()
            im.alpha_composite(Image.new('RGBA', (W, H), (0, 0, 0, 165)))
        else:
            im = bg_frame(T, t)
        f = prog(t, 0.15, 1.3)
        num = text_img(_count(p['n'], f), nf, 220, col, stroke=2, sfill=(0, 0, 0, 120))
        y0 = 330 if (ic or fl) else 430
        enter(T, im, num, W / 2, y0, t, 0.1, 0.4)
        enter(T, im, lab, W / 2, y0 + 190, t, 0.5)
        if ic:
            mnum = re.search(r'\d[\d,]*', p['n'])
            nv = int(mnum.group().replace(',', '')) if mnum else 99
            cnt = (nv if nv <= 60 else 40) if grid else 10
            sz = 54 if grid else 96
            cols = 20 if grid else 10
            gap = sz + (14 if grid else 26)
            rows = (cnt + cols - 1) // cols
            for k in range(cnt):
                r, c = divmod(k, cols)
                x = W / 2 + (cols - 1) / 2 * gap - c * gap
                y = 760 + r * gap - (rows - 1) * gap / 2 + (20 if grid else 0)
                put_c = T['r'] if (n == 'cold') else (T['a'] if k % 7 else T['b'])
                enter(T, im, icon(ic, sz, put_c), x, y, t, 0.8 + k * (0.03 if grid else 0.08), 0.3)
        if fl:
            gap = 190
            for k, f_ in enumerate(fl):
                x = W / 2 + (len(fl) - 1) / 2 * gap - k * gap
                enter(T, im, f_, x, 800, t, 0.8 + k * 0.12, 0.35)
        return camera(im, t, dur, 1.0, 1.04)
    return draw


def silhouette(T, w, h):
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = {'cold': (90, 104, 122), 'hazard': (70, 74, 64), 'night': (30, 70, 52), 'ocean': (40, 80, 100), 'paper': (150, 140, 128)}.get(T['name'], (90, 104, 122)) + (255,)
    d.ellipse((w * 0.32, h * 0.12, w * 0.68, h * 0.55), fill=c)
    d.chord((w * 0.08, h * 0.58, w * 0.92, h * 1.45), 180, 360, fill=c)
    d.rectangle((w * 0.43, h * 0.5, w * 0.57, h * 0.64), fill=c)
    return im


def person_card(T, name, role, code):
    n = T['look']
    cw, chh = 560, 700
    cd = card(T, cw, chh)
    d = ImageDraw.Draw(cd)
    fx, fy, fw, fh = 70, 70, cw - 140, 380
    d.rectangle((fx, fy, fx + fw, fy + fh), fill=(18, 26, 38, 255) if n == 'cold' else (14, 16, 12, 255) if n == 'hazard' else (4, 18, 14, 255))
    cd.alpha_composite(silhouette(T, fw, fh), (fx, fy))
    q = text_img('?', 'oswald', 120, (255, 255, 255, 60))
    cd.alpha_composite(q, (fx + fw // 2 - q.width // 2, fy + int(fh * 0.27) - q.height // 2))
    if code in FLAG_CODES:
        fl = flag(code, 130)
        cd.alpha_composite(fl, (fx + fw - fl.width + 20, fy + fh - fl.height + 20))
    nc = T['cink'] if n == 'cold' else T['a']
    nm = text_block(name, T['fhead'], 56 if len(name) < 16 else 46, nc, cw - 70)
    rl = text_block(role, T['fbody'], 36, T['cink'] if n == 'cold' else T['text'], cw - 70)
    cd.alpha_composite(nm, (cw // 2 - nm.width // 2, fy + fh + 40))
    cd.alpha_composite(rl, (cw // 2 - rl.width // 2, fy + fh + 50 + nm.height + 6))
    if n == 'cold':
        d.rectangle((cw - 130, -2, cw - 110, 60), fill=(150, 150, 160, 255))
    return shadow(cd)


def build_figure(T, p, dur):
    cards = [person_card(T, *x) for x in p['people']]
    tag = tag_img(T, p['tag'], 44) if p.get('tag') else None

    def draw(t):
        im = bg_frame(T, t)
        k = len(cards)
        for i, cd in enumerate(cards):
            x = W / 2 + ((k - 1) / 2 - i) * 640
            enter(T, im, cd, x, H / 2 - (20 if tag else 0), t, 0.1 + i * 0.35, 0.5)
            if T['look'] == 'night' and t > 0.5:
                d = ImageDraw.Draw(im)
                yy = H / 2 - 290 + ((t * 160 + i * 90) % 380)
                d.line((x - 210, yy, x + 210, yy), fill=T['b'] + (120,), width=3)
        if tag:
            enter(T, im, tag, W / 2, H - 80, t, 0.9)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def _emblem(T, code, size):
    if code in FLAG_CODES:
        return shadow(flag(code, size))
    return icon(code, int(size * 0.7), T['a'])


def build_vs(T, p, dur):
    sides = []
    for key in ('a', 'b'):
        code, title, sub = p[key]
        em = _emblem(T, code, 330)
        ti = text_block(title, T['fhead'], 70, head_col(T), 700)
        su = text_block(sub, T['fbody'], 46, T['cink'] if T['look'] == 'cold' else T['text'], 700)
        cd = shadow(card(T, 780, 760))
        sides.append((cd, em, ti, su))
    ic = icon(p['icon'], 150, T['a']) if p.get('icon') else None
    mid = text_img('×', 'oswald', 140, T['r'])

    def draw(t):
        im = bg_frame(T, t)
        for i, (cd, em, ti, su) in enumerate(sides):
            x = W / 2 + (430 if i == 0 else -430)
            t0 = 0.1 + i * 0.45
            enter(T, im, cd, x, H / 2, t, t0)
            enter(T, im, em, x, H / 2 - 180, t, t0 + 0.15)
            if ic:
                enter(T, im, ic, x, H / 2 - 20, t, t0 + 0.25)
            enter(T, im, ti, x, H / 2 + 110, t, t0 + 0.25)
            enter(T, im, su, x, H / 2 + 220, t, t0 + 0.35)
        enter(T, im, mid, W / 2, H / 2, t, 0.8)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_flags(T, p, dur):
    items = p['items']
    big = 520 if len(items) == 1 else 380
    fl = [shadow(flag(c, big)) for c, _ in items]
    labs = [text_img(l, T['fhead'], 60, T['text']) for _, l in items]
    h = text_img(p['h'], T['fhead'], 84, T['a']) if p.get('h') else None

    def draw(t):
        im = bg_frame(T, t)
        if h:
            enter(T, im, h, W / 2, 170, t, 0.1)
        k = len(fl)
        gap = 560
        for i in range(k):
            x = W / 2 + ((k - 1) / 2 - i) * gap
            enter(T, im, fl[i], x, H / 2 + 20, t, 0.3 + i * 0.3, 0.5)
            enter(T, im, labs[i], x, H / 2 + 20 + fl[i].height / 2 + 50, t, 0.5 + i * 0.3)
        if k == 3 and t > 1.5:
            d = ImageDraw.Draw(im)
            f = ease_out(prog(t, 1.5, 0.8))
            for i in range(2):
                x0 = W / 2 + ((k - 1) / 2 - i) * gap - 200
                x1 = x0 - (gap - 400) * f
                _dashed(d, [(x0, H / 2 + 20), (x1, H / 2 + 20)], T['a'], 6, 18, 12)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_timeline(T, p, dur):
    y0, y1 = p['y0'], p['y1']
    X0, X1, Y = 1700, 220, 620

    def X(y):
        return X0 + (y - y0) / (y1 - y0) * (X1 - X0)
    ticks = [(yr, text_img(str(yr), 'oswald', 46, T['text'])) for yr in range(int(y0), int(y1) + 1)]
    lab = text_img(p['lab'], T['fhead'], 66, T['a']) if p.get('lab') else None
    marks = [(yr, map_label(T, l, 44)) for yr, l in p.get('marks', [])]

    def draw(t):
        im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        f = ease_io(prog(t, 0.1, 0.8))
        d.line((X0, Y, X0 + (X1 - X0) * f, Y), fill=T['text'] + (255,), width=6)
        for k, (yr, ti) in enumerate(ticks):
            x = X(yr)
            if (X0 - x) / (X0 - X1) <= f:
                d.line((x, Y - 18, x, Y + 18), fill=T['text'] + (255,), width=4)
                put(im, ti, x, Y + 70, 1)
        if p.get('span'):
            a, b = p['span']
            g = ease_io(prog(t, 0.9, 1.4))
            if g > 0:
                xa, xb = X(a), X(a + (b - a) * g)
                d.rectangle((xb, Y - 34, xa, Y + 34), fill=T['r'] + (230,) if T['look'] != 'night' else T['a'] + (220,))
            if lab:
                enter(T, im, lab, (X(a) + X(b)) / 2, Y - 140, t, 1.2)
        for k, (yr, li) in enumerate(marks):
            t0 = 1.0 + 0.6 * k
            if t > t0:
                x = X(yr)
                r = 22 * back_out(prog(t, t0, 0.3))
                d.ellipse((x - r, Y - r, x + r, Y + r), fill=T['a'] + (255,), outline=(0, 0, 0, 255), width=4)
            enter(T, im, li, X(yr), Y - 120 - (k % 2) * 90, t, t0 + 0.15)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_icons(T, p, dur):
    rows = []
    for name, cnt, lab in p['items']:
        sz = 150 if cnt <= 4 else 110 if cnt <= 8 else 84
        rows.append((name, cnt, sz, text_img(lab, T['fhead'], 58, T['text'])))
    off = p.get('off')
    dimc = p.get('dim')

    def draw(t):
        im = bg_frame(T, t)
        nr = len(rows)
        for ri, (name, cnt, sz, li) in enumerate(rows):
            cy = H / 2 - (nr - 1) * 170 + ri * 340 - 40
            gap = sz + 30
            for k in range(cnt):
                x = W / 2 + (cnt - 1) / 2 * gap - k * gap
                col = T['c'] if dimc else (T['r'] if T['look'] == 'cold' and name in ('soldier', 'tank') else T['a'])
                if off and t > 1.6 + k * 0.5:
                    col = T['c']
                enter(T, im, icon(name, sz, col), x, cy, t, 0.2 + ri * 0.5 + k * 0.09, 0.3)
            enter(T, im, li, W / 2, cy + sz / 2 + 70, t, 0.5 + ri * 0.5)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_list(T, p, dur):
    items = p['items']
    upto = p.get('upto', len(items))
    h = text_img(p['h'], T['fhead'], 88, T['a'] if T['look'] != 'cold' else T['text'])
    rows = [text_img(s, T['fbody'], 60, T['text']) for s in items]
    fl = flag(p['flag'], 150) if p.get('flag') else None
    warn = p.get('warn')

    def draw(t):
        im = bg_frame(T, t)
        enter(T, im, h, W / 2, 170, t, 0.05)
        if fl:
            enter(T, im, fl, 260, 170, t, 0.2)
        d = ImageDraw.Draw(im)
        n = len(items)
        step = min(150, 640 / max(1, n))
        y0 = H / 2 + 60 - (n - 1) * step / 2
        span = max(0.6, (dur * 0.65) / max(1, upto))
        for k, ti in enumerate(rows):
            y = y0 + k * step
            t0 = 0.5 + k * span
            show = k < upto
            a = 1.0 if show else 0.0
            if show and t > t0:
                xm = 1540
                if warn:
                    put(im, icon('rad', 64, T['a']) if T['look'] == 'hazard' else icon('flag_down', 64, T['r']), xm, y, ease_out(prog(t, t0, 0.3)))
                else:
                    r = 16
                    d.ellipse((xm - r, y - r, xm + r, y + r), fill=(T['r'] if T['look'] == 'cold' else T['a']) + (255,))
            if show:
                enter(T, im, ti, 1480, y, t, t0, anchor='r', alpha=a)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_quote(T, p, dur):
    q = text_block(p['q'], T['fhead'], 80, T['text'], 1400)
    who = text_img(p['who'], T['fbody'], 40, T['dim'])
    mk = text_img('«', 'kufi', 260, T['a'])

    def draw(t):
        im = bg_frame(T, t)
        enter(T, im, mk, W - 300, 300, t, 0.05)
        n = len(p['q'])
        f = prog(t, 0.3, max(1.0, min(dur * 0.5, n * 0.05)))
        if T['look'] == 'hazard':
            sub = p['q'][:max(1, int(n * f))]
            q2 = text_block(sub, T['fhead'], 80, T['text'], 1400)
            put(im, q2, W / 2, H / 2 - 30, 1)
        else:
            enter(T, im, q, W / 2, H / 2 - 30, t, 0.3, 0.7)
        d = ImageDraw.Draw(im)
        g = ease_out(prog(t, 1.0, 0.6))
        d.line((W / 2 + 300 * g, H / 2 + q.height / 2 + 40, W / 2 - 300 * g, H / 2 + q.height / 2 + 40), fill=T['a'] + (255,), width=4)
        enter(T, im, who, W / 2, H / 2 + q.height / 2 + 100, t, 1.2)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_bars(T, p, dur):
    items = p['items']
    vmax = max(v for _, _, v, _ in items)
    h = text_img(p['h'], T['fhead'], 80, T['a'] if T['look'] != 'cold' else T['text'])
    rows = []
    for code, lab, v, disp in items:
        rows.append((flag(code, 110) if code in FLAG_CODES else None, text_img(lab, T['fhead'], 54, T['text']), v / vmax,
                     text_img(disp, num_font(T, disp), 54, T['card'] if T['name'] == 'cold' else T['a'])))
    XR, XL = 1340, 660

    def draw(t):
        im = bg_frame(T, t)
        enter(T, im, h, W / 2, 150, t, 0.05)
        d = ImageDraw.Draw(im)
        n = len(rows)
        step = min(190, 700 / max(1, n))
        y0 = H / 2 + 60 - (n - 1) * step / 2
        for k, (fl, li, fr, vi) in enumerate(rows):
            y = y0 + k * step
            t0 = 0.4 + k * 0.45
            enter(T, im, li, 1755 if fl else 1830, y, t, t0, anchor='r')
            if fl:
                enter(T, im, fl, 1830, y, t, t0)
            g = ease_out(prog(t, t0 + 0.2, 1.2)) * max(fr, 0.012)
            if g > 0:
                xl = XR - (XR - XL) * g
                col = T['r'] if (T['look'] == 'cold' or k == n - 1) else T['a']
                d.rectangle((xl, y - 40, XR, y + 40), fill=col + (255,))
                put(im, vi, xl - 30, y, ease_out(prog(t, t0 + 0.6, 0.4)), anchor='r')
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def build_chart(T, p, dur):
    xs, ys = p['xs'], p['ys']
    lo, hi = 10, 24
    X0, X1, Y0, Y1 = 1640, 380, 860, 300

    def P(i, v):
        return X0 + (X1 - X0) * i / (len(xs) - 1), Y0 + (Y1 - Y0) * (v - lo) / (hi - lo)
    lab = text_img(p['lab'], T['fhead'], 66, T['a'])
    xl = [text_img(x, T['fbody'], 40, T['text']) for x in xs]
    yl = [(v, text_img(str(v), 'oswald', 38, T['dim'])) for v in range(lo, hi + 1, 4)]
    vl = [text_img(f'{v:g}$', 'oswald', 42, T['a']) for v in ys]
    ic = icon('money', 0 + 120, T['a'])

    def draw(t):
        im = bg_frame(T, t)
        enter(T, im, lab, W / 2, 160, t, 0.05)
        d = ImageDraw.Draw(im)
        for v, ti in yl:
            y = P(0, v)[1]
            d.line((X1 - 40, y, X0 + 40, y), fill=T['c'] + (90,), width=2)
            put(im, ti, X1 - 90, y, 1)
        for i, ti in enumerate(xl):
            put(im, ti, P(i, lo)[0], Y0 + 60, 1)
        f = ease_io(prog(t, 0.4, max(1.5, dur * 0.55)))
        pts = [P(i, v) for i, v in enumerate(ys)]
        part = _partial(pts, f)
        if len(part) > 1:
            d.line(part, fill=T['r'] + (255,), width=10, joint='curve')
        for i, (x, y) in enumerate(pts):
            if (X0 - x) / (X0 - X1) <= f + 1e-6:
                d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=T['a'] + (255,), outline=(0, 0, 0, 255), width=3)
                put(im, vl[i], x, y - 55, 1)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


# ---------- special kinds ----------
def build_reactor(T, p, dur):
    st = p['state']
    lab = tag_img(T, p['lab'], 46) if p.get('lab') else None
    VX0, VX1, VY0, VY1 = 700, 1220, 300, 860
    power = {'normal': (0.5, 0.5), 'rods_up': (0.08, 0.22), 'boil': (0.22, 0.55), 'rods_down': (0.4, 1.35), 'explode': (1.4, 1.4),
             'fire': (0.0, 0.0)}[st]
    rods = {'normal': (0.6, 0.6), 'rods_up': (0.6, 0.08), 'boil': (0.08, 0.08), 'rods_down': (0.08, 0.45), 'explode': (0.4, 0.4),
            'fire': (0.4, 0.4)}[st]
    rng = np.random.default_rng(5)
    bub = rng.random((60, 3))
    deb = rng.random((70, 4))
    pl = text_img('القدرة', T['fhead'], 44, T['text'])

    def draw(t):
        im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        boom = st == 'explode' and t > 0.5
        # vessel
        d.rectangle((VX0 - 30, VY0 - 20, VX1 + 30, VY1 + 30), fill=(30, 32, 28, 255), outline=T['c'] + (255,), width=6)
        hot = power[0] + (power[1] - power[0]) * ease_io(prog(t, 0.3, max(1.0, dur * 0.7)))
        if st == 'fire':
            hot = 0.9
        core = mix((40, 50, 60), (255, 120, 30), clamp(hot / 1.2))
        d.rectangle((VX0, VY0 + 40, VX1, VY1), fill=core + (255,))
        lvl = 0.75 if st in ('normal', 'rods_up') else 0.75 - 0.35 * prog(t, 0.3, 2.0) if st == 'boil' else 0.4
        wy = VY1 - (VY1 - VY0 - 40) * lvl
        if st not in ('explode', 'fire'):
            d.rectangle((VX0, wy, VX1, VY1), fill=(40, 110, 200, 170))
        for k in range(9):
            x = VX0 + 30 + k * (VX1 - VX0 - 60) / 8
            d.rectangle((x - 7, VY0 + 60, x + 7, VY1 - 20), fill=(200, 200, 190, 255))
        rp = rods[0] + (rods[1] - rods[0]) * ease_io(prog(t, 0.4, 1.6))
        for k in range(8):
            x = VX0 + 30 + (k + 0.5) * (VX1 - VX0 - 60) / 8
            ylow = VY0 + 40 + (VY1 - VY0 - 60) * rp
            d.rectangle((x - 11, VY0 - 160, x + 11, ylow), fill=(20, 20, 22, 255), outline=T['c'] + (255,), width=2)
            if st == 'rods_down':
                d.rectangle((x - 11, ylow - 40, x + 11, ylow), fill=(240, 200, 60, 255))
        if st in ('boil', 'rods_down'):
            for bx, by, bs in bub:
                yy = VY1 - ((by + t * (0.4 + bs)) % 1) * (VY1 - wy)
                xx = VX0 + 20 + bx * (VX1 - VX0 - 40)
                r = 5 + bs * 8
                d.ellipse((xx - r, yy - r, xx + r, yy + r), outline=(220, 240, 255, 220), width=3)
        # lid
        if st == 'explode' and boom:
            g = prog(t, 0.5, 1.2)
            ly = VY0 - 40 - 900 * ease_out(g)
            lid = Image.new('RGBA', (VX1 - VX0 + 120, 60), (90, 92, 86, 255))
            put(im, lid.rotate(35 * g, expand=True), (VX0 + VX1) / 2 + 200 * g, ly, 1)
            for dx, dy, ds, dr_ in deb:
                a = math.radians(200 + dx * 140)
                sp = 300 + dy * 900
                xx = (VX0 + VX1) / 2 + math.cos(a) * sp * g
                yy = VY0 + math.sin(a) * sp * g + 600 * g * g
                r = 6 + ds * 14
                d.rectangle((xx - r, yy - r, xx + r, yy + r), fill=(255, 140 + int(dr_ * 100), 40, 255))
        elif st != 'fire':
            d.rectangle((VX0 - 60, VY0 - 60, VX1 + 60, VY0 - 20), fill=(90, 92, 86, 255), outline=T['c'] + (255,), width=3)
        if st in ('fire', 'explode') and (st == 'fire' or t > 0.9):
            for k in range(26):
                ph = (k * 0.37 + t * 0.35) % 1
                xx = (VX0 + VX1) / 2 + math.sin(k * 2.1 + t) * 120 * ph
                yy = VY0 - ph * 520
                r = 40 + ph * 160
                c = mix((255, 150, 40), (60, 60, 60), clamp(ph * 1.6))
                d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=c + (int(160 * (1 - ph)),))
        # power meter
        MX, MY0, MY1 = 1500, 860, 300
        d.rectangle((MX - 40, MY1, MX + 40, MY0), outline=T['text'] + (255,), width=4)
        hv = min(hot, 1.0)
        col = T['b'] if hot < 0.7 else T['r']
        if hot > 1.0 and int(t * 8) % 2:
            col = (255, 255, 255)
        d.rectangle((MX - 32, MY0 - (MY0 - MY1) * hv, MX + 32, MY0 - 4), fill=col + (255,))
        d.line((MX - 60, MY0 - (MY0 - MY1) * 0.5, MX + 60, MY0 - (MY0 - MY1) * 0.5), fill=T['a'] + (255,), width=3)
        put(im, pl, MX, MY0 + 60, 1)
        if lab:
            enter(T, im, lab, 420, 180, t, 0.2)
        if boom:
            fl = 1 - prog(t, 0.5, 0.6)
            put(im, Image.new('RGBA', (W, H), (255, 250, 230, 255)), W / 2, H / 2, fl * 0.9)
            sh = int(18 * (1 - prog(t, 0.5, 1.0)))
            if sh:
                im = im.transform(im.size, Image.AFFINE, (1, 0, sh * math.sin(t * 90), 0, 1, sh * math.cos(t * 70)))
        return im
    return draw


def build_cycle(T, p, dur):
    nodes = p['nodes']
    loop = p.get('loop')
    ims = [shadow(_node(T, s, loop)) for s in nodes]
    lab = text_img(p['lab'], T['fhead'], 76, T['a']) if p.get('lab') else None

    def draw(t):
        im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        if lab:
            enter(T, im, lab, W / 2, 140, t, 0.05)
        n = len(nodes)
        if loop:
            pos = [(W / 2 + 430, H / 2 + 60), (W / 2 - 430, H / 2 + 60)]
            sp = 1 + 2.5 * prog(t, 1.0, dur)
            ang = t * sp * 2.2
            for k in range(2):
                a0 = 200 if k == 0 else 20
                d.arc((W / 2 - 330, H / 2 - 220, W / 2 + 330, H / 2 + 340), a0, a0 + 140, fill=T['r'] + (255,), width=14)
            for k in range(2):
                a = ang + k * math.pi
                x, y = W / 2 + 330 * math.cos(a), H / 2 + 60 + 280 * math.sin(a)
                d.ellipse((x - 18, y - 18, x + 18, y + 18), fill=T['a'] + (255,))
            for i, ni in enumerate(ims):
                pulse = 1 + 0.06 * math.sin(t * 6 * sp) * prog(t, 1, 1)
                enter(T, im, ni.resize((int(ni.width * pulse), int(ni.height * pulse))), *pos[i], t, 0.2 + i * 0.3)
        else:
            R = 330
            pos = [(W / 2 + R * 1.5 * math.sin(math.radians(i * 360 / n)), H / 2 + 70 - R * math.cos(math.radians(i * 360 / n)))
                   for i in range(n)]
            per = max(0.6, (dur * 0.7) / n)
            for i in range(n):
                t0 = 0.3 + i * per
                if i > 0 and t > t0 - 0.3:
                    a, b = pos[i - 1], pos[i]
                    f = ease_out(prog(t, t0 - 0.3, 0.4))
                    _arrow(d, _partial([(lerp(a[0], b[0], 0.28), lerp(a[1], b[1], 0.28)), (lerp(a[0], b[0], 0.72), lerp(a[1], b[1], 0.72))], f),
                           T['a'], 10)
                enter(T, im, ims[i], *pos[i], t, t0)
        return camera(im, t, dur, 1.0, 1.03)
    return draw


def _node(T, s, big=False):
    w = 520 if big else 470
    ti = text_block(s, T['fhead'], 58 if big else 48, T['cink'] if T['look'] == 'cold' else T['text'], w - 60)
    cd = card(T, w, ti.height + 110)
    cd.alpha_composite(ti, (w // 2 - ti.width // 2, 60))
    return cd


def build_gauge(T, p, dur):
    lab = text_block(p['lab'], T['fhead'], 58, T['text'], 1400)
    val = text_img(p['val'], 'oswald', 150, T['a'])
    unit = text_img(p['unit'], T['fbody'], 46, T['dim'])
    CX, CY, R = W / 2, 690, 420
    nums = [(v, text_img(f'{v:g}', 'oswald', 40, T['text'])) for v in (0, 0.9, 1.8, 2.7, 3.6)]

    def draw(t):
        im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        d.pieslice((CX - R, CY - R, CX + R, CY + R), 180, 360, fill=(26, 28, 24, 255), outline=T['c'] + (255,), width=8)
        d.arc((CX - R + 30, CY - R + 30, CX + R - 30, CY + R - 30), 315, 360, fill=T['r'] + (255,), width=30)
        for k in range(19):
            a = math.radians(180 + k * 10)
            d.line((CX + (R - 70) * math.cos(a), CY + (R - 70) * math.sin(a), CX + (R - 30) * math.cos(a), CY + (R - 30) * math.sin(a)),
                   fill=T['text'] + (255,), width=5 if k % 2 == 0 else 2)
        for v, ti in nums:
            a = math.radians(180 + v / 3.6 * 180)
            put(im, ti, CX + (R - 120) * math.cos(a), CY + (R - 120) * math.sin(a), 1)
        f = ease_io(prog(t, 0.3, 1.2))
        jit = 0.012 * math.sin(t * 40) if f >= 1 else 0
        a = math.radians(180 + 180 * min(1.0, f) - (1.5 if f >= 1 else 0) + jit * 60)
        d.line((CX, CY, CX + (R - 50) * math.cos(a), CY + (R - 50) * math.sin(a)), fill=T['r'] + (255,), width=12)
        d.ellipse((CX - 30, CY - 30, CX + 30, CY + 30), fill=T['a'] + (255,))
        enter(T, im, val, CX, CY - 150, t, 1.2)
        enter(T, im, unit, CX, CY - 60, t, 1.3)
        enter(T, im, lab, W / 2, 900, t, 1.6)
        return im
    return draw


def build_nightsky(T, p, dur):
    rng = np.random.default_rng(11)
    sky = np.zeros((H, W, 3), np.float32)
    g = np.linspace(0, 1, H)[:, None]
    c0, c1 = ((4, 14, 10), (14, 48, 32)) if T['name'] == 'night' else (tuple(int(v * 0.6) for v in T['bg']), T['bg2'])
    for ch in range(3):
        sky[..., ch] = c0[ch] + (c1[ch] - c0[ch]) * g
    base = Image.fromarray(sky.astype(np.uint8)).convert('RGBA')
    d = ImageDraw.Draw(base)
    x = 0
    while x < W:
        bw = rng.integers(40, 140)
        bh = rng.integers(60, 230)
        d.rectangle((x, H - bh, x + bw, H), fill=(2, 8, 6, 255))
        if rng.random() < 0.15:
            d.ellipse((x + bw / 2 - 50, H - bh - 60, x + bw / 2 + 50, H - bh + 40), fill=(2, 8, 6, 255))
        if rng.random() < 0.12:
            d.rectangle((x + bw / 2 - 8, H - bh - 200, x + bw / 2 + 8, H - bh), fill=(2, 8, 6, 255))
        x += bw
    rockets = p.get('mode') == 'rockets' or T['name'] == 'ocean'
    if rockets:
        d.rectangle((0, H - 260, W, H), fill=(4, 14, 22, 255))
        d.polygon([(560, H - 300), (1420, H - 300), (1380, H - 250), (600, H - 250)], fill=(10, 10, 12, 255))
        for k in range(4):
            x = 760 + k * 140
            d.rectangle((x, H - 400 - k * 6, x + 50, H - 300), fill=(12, 12, 14, 255))
        for k in range(40):
            x = 620 + k * 19
            d.ellipse((x - 3, H - 285, x + 3, H - 279), fill=(255, 220, 140, 255))
    tr = rng.random((90, 4))
    live = Image.new('RGBA', (230, 70), (0, 0, 0, 0))
    ld = ImageDraw.Draw(live)
    ld.rounded_rectangle((0, 0, 229, 69), 10, fill=(200, 30, 30, 230))
    lt = text_img('مباشر', T['fhead'], 42, (255, 255, 255))
    live.alpha_composite(lt, (150 - lt.width // 2 - 20, 35 - lt.height // 2))
    cap = caption(T, p['cap'])

    def draw_rockets(t):
        im = base.copy()
        d = ImageDraw.Draw(im)
        for k in range(3):
            per = 3.2
            tt = (t + k * 1.1) % per
            x = 900 + (k - 1) * 120
            if tt < 1.2:
                y = H - 400 - tt / 1.2 * 520
                d.line((x, y, x, y + 60), fill=(255, 255, 240, 220), width=4)
            else:
                g = (tt - 1.2) / (per - 1.2)
                cy = H - 920
                for j in range(18):
                    a = j / 18 * 2 * math.pi
                    rr = 30 + 240 * ease_out(g)
                    px, py = x + rr * math.cos(a), cy + rr * math.sin(a) + 120 * g * g
                    r = 6 * (1 - g) + 1
                    d.ellipse((px - r, py - r, px + r, py + r), fill=(255, 255, 255, int(255 * (1 - g))))
        enter(T, im, cap, W - 80, H - 130, t, 0.6, anchor='r')
        return im

    if rockets:
        return draw_rockets

    def draw(t):
        im = base.copy()
        d = ImageDraw.Draw(im)
        for k, (x0, sp, ph, c) in enumerate(tr):
            life = 1.6 + sp
            tt = (t + ph * life) % life
            x = x0 * W + (x0 - 0.5) * 300 * tt
            y = H - 120 - tt * (380 + sp * 300)
            col = (120, 255, 150) if c < 0.6 else (255, 190, 90)
            for j in range(6):
                yy = y + j * 26
                r = 5 - j * 0.6
                d.ellipse((x - r, yy - r, x + r, yy + r), fill=col + (int(255 * (1 - j / 6)),))
        fl = max(0.0, math.sin(t * 1.7) ** 30) + max(0.0, math.sin(t * 1.13 + 2) ** 40)
        if fl > 0.05:
            put(im, Image.new('RGBA', (W, H), (160, 255, 190, 255)), W / 2, H / 2, min(0.35, fl * 0.35))
        if int(t * 1.5) % 2 == 0:
            put(im, live, W - 170, 90, 1)
        enter(T, im, cap, W - 80, H - 130, t, 0.6, anchor='r')
        return im
    return draw


def ship_img(T, L=1300):
    H2 = int(L * 0.42)
    im = Image.new('RGBA', (L, H2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    base = H2 * 0.78
    d.polygon([(0, base - 70), (L, base - 70), (L * 0.985, H2), (L * 0.03, H2)], fill=(18, 18, 20, 255))
    d.polygon([(0, base - 70), (L, base - 70), (L * 0.997, base - 40), (L * 0.004, base - 40)], fill=(150, 30, 30, 255))
    d.rectangle((L * 0.1, base - 150, L * 0.9, base - 70), fill=(236, 236, 230, 255))
    d.rectangle((L * 0.2, base - 190, L * 0.8, base - 150), fill=(228, 228, 222, 255))
    for k in range(14):
        x = L * 0.12 + k * L * 0.055
        d.rectangle((x, base - 120, x + 14, base - 106), fill=(40, 60, 80, 255))
    for k in range(4):
        x = L * (0.3 + k * 0.13)
        d.polygon([(x, base - 190), (x + 52, base - 190), (x + 62, base - 330), (x + 10, base - 330)], fill=(214, 168, 90, 255))
        d.polygon([(x + 8, base - 300), (x + 60, base - 300), (x + 62, base - 330), (x + 10, base - 330)], fill=(20, 20, 20, 255))
    d.line((L * 0.12, base - 190, L * 0.15, base - 420), fill=(30, 30, 30, 255), width=5)
    d.line((L * 0.86, base - 190, L * 0.83, base - 420), fill=(30, 30, 30, 255), width=5)
    return im


def build_ship(T, p, dur):
    st = p['state']
    lab = tag_img(T, p['lab'], 46) if p.get('lab') else None
    L = 1300
    sh = ship_img(T, L)
    SX = W / 2
    sea_y = 670
    YC = 507
    HT = YC - sh.height / 2 + sh.height * 0.78 - 70
    HB = YC + sh.height / 2
    SY = HT
    rng = np.random.default_rng(4)
    bub = rng.random((50, 3))
    berg = Image.new('RGBA', (360, 420), (0, 0, 0, 0))
    ImageDraw.Draw(berg).polygon([(20, 420), (90, 160), (150, 60), (210, 120), (260, 40), (330, 250), (350, 420)], fill=(226, 240, 246, 255))

    def sea(im, t):
        d = ImageDraw.Draw(im)
        d.rectangle((0, sea_y, W, H), fill=(4, 30, 48, 235))
        for k in range(6):
            y = sea_y + 10 + k * 40
            pts = [(x, y + 6 * math.sin(x / 90 + t * 1.5 + k)) for x in range(0, W + 30, 30)]
            d.line(pts, fill=(30, 90, 120, 255), width=2)

    def draw(t):
        im = bg_frame(T, t)
        d = ImageDraw.Draw(im)
        if st in ('side', 'compartments', 'flood'):
            x = SX + (1 - ease_out(prog(t, 0, 1.2))) * 900 if st == 'side' else SX
            put(im, sh, x, YC, 1)
            sea(im, t)
            if st == 'side' and t > 1.2:
                f = ease_out(prog(t, 1.2, 0.6))
                y = HB + 40
                d.line((x - L / 2 * f, y, x + L / 2 * f, y), fill=T['a'] + (255,), width=4)
                for sgn in (-1, 1):
                    d.line((x + sgn * L / 2 * f, y - 16, x + sgn * L / 2 * f, y + 16), fill=T['a'] + (255,), width=4)
            if st in ('compartments', 'flood'):
                x0 = SX - L / 2 + L * 0.03
                wseg = (L * 0.95) / 16
                for k in range(16):
                    xx = x0 + k * wseg
                    if st == 'compartments' and t > 0.4 + k * 0.12:
                        d.line((xx, HT + 4, xx, HB - 4), fill=T['b'] + (255,), width=4)
                    if st == 'flood':
                        d.line((xx, HT + 4, xx, HB - 4), fill=T['b'] + (160,), width=3)
                if st == 'flood':
                    for k in range(5):
                        f = ease_io(prog(t, 0.4 + k * 0.35, 0.9))
                        xx = SX + L / 2 - L * 0.02 - (k + 1) * wseg
                        d.rectangle((xx, HB - 4 - (HB - HT - 8) * f, xx + wseg - 4, HB - 4), fill=(40, 130, 220, 200))
        elif st in ('iceberg', 'hit'):
            g = prog(t, 0, dur)
            bx = 300 + (180 if st == 'hit' else 0) + (1 - g) * (500 if st == 'iceberg' else 60)
            put(im, sh, SX + 320 - g * (180 if st == 'iceberg' else 40), YC, 1)
            put(im, berg, bx, sea_y - 150, 1)
            sea(im, t)
            if st == 'iceberg' and int(t * 4) % 2 == 0 and t > 1.0:
                d.rectangle((0, 0, W, 16), fill=T['r'] + (255,))
                d.rectangle((0, H - 16, W, H), fill=T['r'] + (255,))
            if st == 'hit':
                for k in range(5):
                    f = ease_out(prog(t, 0.5 + k * 0.25, 0.3))
                    x = SX - 300 + k * 70
                    d.line((x, HT + 90, x + 50 * f, HT + 105), fill=(240, 60, 40, 255), width=7)
                if t < 1.2:
                    for k in range(18):
                        a = rng.random() * 6.28
                        r = 30 + rng.random() * 90
                        d.ellipse((bx + 120 + r * math.cos(a) - 4, SY + 60 + r * math.sin(a) - 4, bx + 120 + r * math.cos(a) + 4, SY + 60 + r * math.sin(a) + 4), fill=(240, 250, 255, 220))
        elif st == 'tilt':
            ang = 3 + 9 * ease_io(prog(t, 0, dur))
            rs = sh.rotate(ang, expand=True, resample=Image.BICUBIC)
            put(im, rs, SX, YC + ang * 8, 1)
            sea(im, t)
        elif st == 'break':
            g = prog(t, 0.5, max(1.0, dur - 1.0))
            left = sh.crop((0, 0, int(L * 0.58), sh.height))
            right = sh.crop((int(L * 0.58), 0, L, sh.height))
            a1 = 12 + 25 * ease_io(g)
            a2 = 12 + 50 * ease_io(min(1, g * 1.4))
            put(im, left.rotate(a1, expand=True, resample=Image.BICUBIC), SX - 170, YC + 40 + 600 * g * g, 1)
            put(im, right.rotate(a2, expand=True, resample=Image.BICUBIC), SX + 330, YC - 40 * g + 420 * max(0, g - 0.4) ** 2 * 2, 1)
            sea(im, t)
            for bx, by, bs in bub:
                yy = H - ((by + t * (0.3 + bs * 0.4)) % 1) * (H - sea_y)
                xx = SX - 300 + bx * 700
                r = 3 + bs * 7
                d.ellipse((xx - r, yy - r, xx + r, yy + r), outline=(200, 230, 255, 200), width=2)
        if lab:
            enter(T, im, lab, 380, 170, t, 0.3)
        return im
    return draw


BUILD = {'ship': build_ship, 'title': build_title, 'text': build_text, 'date': build_date, 'map': build_map, 'photo': build_photo, 'stat': build_stat,
         'figure': build_figure, 'vs': build_vs, 'flags': build_flags, 'timeline': build_timeline, 'icons': build_icons,
         'list': build_list, 'quote': build_quote, 'bars': build_bars, 'chart': build_chart, 'reactor': build_reactor,
         'cycle': build_cycle, 'gauge': build_gauge, 'nightsky': build_nightsky}


def build(theme, kind, p, dur):
    T = THEMES[theme]
    return BUILD[kind](T, p, dur)

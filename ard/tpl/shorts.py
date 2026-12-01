"""Themed Shorts (1080x1920) cut from a finished long video + thumbnails. python3 shorts.py <id>"""
import os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
from core import *
import render as R
import scenes as S

SW, SH = 1080, 1920
ROOT = '/home/claude/tpl'

SHORTS = {
    'titanic': [('وفي الحادية عشرة وأربعين دقيقة، صاح', 'اللحظة التي اصطدمت فيها تيتانيك بالجبل الجليدي', 3)],
    'suez': [('في خطابه الشهير', 'كلمة السرّ التي أمّمت قناة السويس', 2)],
    'korea': [('في صباحِ الخامسِ', 'حربٌ لم تنتهِ... منذ 1950!', 3), ('عندها قرّر ماك آرثر', 'مقامرة إنتشون: الإنزال الذي قلب الحرب', 3)],
    'chernobyl': [('بعد ستٍّ وثلاثين ثانية', 'الزرّ الذي فجّر تشيرنوبيل', 3), ('ففي صباح الثامنِ والعشرين', 'كيف اكتشف العالم كارثة تشيرنوبيل؟', 3)],
    'gulf': [('في الساعة الثانية من فجر', 'ليلة سقوط الكويت: 2 أغسطس 1990', 3), ('مرّت المهلة', 'الليلة التي شاهد فيها العالم حربًا على الهواء', 2)],
}


def strip(s):
    return re.sub('[ً-ْ]', '', s)


def find(items, prefix):
    p = strip(prefix)
    for k, it in enumerate(items):
        if strip(it['text']).startswith(p) or p in strip(it['text'])[:40]:
            return k
    raise SystemExit('not found: ' + prefix)


def title_band(T, title):
    n = T['look']
    col = T['cink'] if n == 'cold' else ((0, 0, 0) if n == 'hazard' else T['a'])
    tb = text_block(title, T['ftitle'] if n != 'hazard' else T['fhead'], 76, col, 960, 1.25)
    band = Image.new('RGBA', (SW, tb.height + 90), (0, 0, 0, 0))
    d = ImageDraw.Draw(band)
    if n == 'cold':
        d.rectangle((40, 0, SW - 40, band.height), fill=T['card'] + (255,))
        d.rectangle((SW - 60, 0, SW - 40, band.height), fill=T['r'] + (255,))
    elif n == 'hazard':
        d.rectangle((0, 0, SW, band.height), fill=T['a'] + (255,))
    else:
        d.rounded_rectangle((40, 0, SW - 40, band.height - 1), 20, fill=(4, 16, 12, 235), outline=T['a'] + (255,), width=3)
    band.alpha_composite(tb, (SW // 2 - tb.width // 2, 45))
    return band


def base_frame(T, title):
    im = Image.new('RGBA', (SW, SH), T['bg'] + (255,))
    bg = background(T['name']).resize((SH * W // H, SH)).crop((0, 0, SW, SH))
    im.alpha_composite(bg)
    ch = text_img('معلومات الأرض', T['fhead'], 44, T['dim'])
    im.alpha_composite(ch, (SW // 2 - ch.width // 2, 120))
    band = title_band(T, title)
    im.alpha_composite(band, (0, 470 - band.height))
    return im


def end_card(T, t):
    im = Image.new('RGBA', (SW, SH), T['bg'] + (255,))
    im.alpha_composite(background(T['name']).resize((SH * W // H, SH)).crop((0, 0, SW, SH)))
    a = text_img('القصة كاملة', T['ftitle'], 130, T['a'] if T['name'] != 'cold' else T['text'])
    b = text_img('في الفيديو المرتبط', T['fhead'], 84, T['text'])
    c = text_img('اضغط الرابط أسفل الشاشة', T['fbody'], 50, T['dim'])
    put(im, a, SW / 2, 700, ease_out(prog(t, 0, 0.4)))
    put(im, b, SW / 2, 860, ease_out(prog(t, 0.2, 0.4)))
    d = ImageDraw.Draw(im)
    y = 1080 + 30 * math.sin(t * 6)
    col = T['r'] + (255,)
    d.rectangle((SW / 2 - 28, y, SW / 2 + 28, y + 160), fill=col)
    d.polygon([(SW / 2 - 90, y + 150), (SW / 2 + 90, y + 150), (SW / 2, y + 270)], fill=col)
    put(im, c, SW / 2, 1520, ease_out(prog(t, 0.4, 0.4)))
    return im


def make_short(eid, name, k_from, k_to, title, end_len=2.8):
    m, items, total = R.plan(eid)
    T = THEMES[m.THEME]
    t0 = items[k_from]['start'] - 0.3
    t1 = items[k_to]['start'] + items[k_to]['dur'] + 0.35
    clip = t1 - t0
    tot = clip + end_len
    base = base_frame(T, title)
    caps = [(it['start'] - t0, it['start'] + it['dur'] - t0, strip(it['text'])) for it in items[k_from:k_to + 1]]
    src = f'{ROOT}/build/{eid}/{eid}.mp4'
    vin = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{t0:.3f}', '-t', f'{clip:.3f}', '-i', src, '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                            '-s', '1080x608', '-r', '30', '-'], stdout=subprocess.PIPE)
    tmp = f'{ROOT}/build/{eid}/{name}.v.mp4'
    out = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{SW}x{SH}', '-r', '30', '-i', '-',
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
    n = int(round(tot * 30))
    fsize = 1080 * 608 * 3
    cache = {}
    last = b'\0' * fsize
    edge = T['a'] + (255,)
    for j in range(n):
        t = j / 30
        if t < clip:
            raw = vin.stdout.read(fsize)
            if len(raw) < fsize:
                raw = last
            last = raw
            im = base.copy()
            im.paste(Image.frombytes('RGB', (1080, 608), raw), (0, 560))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 554, SW, 560), fill=edge)
            d.rectangle((0, 1168, SW, 1174), fill=edge)
            cap = next((c for c in caps if c[0] - 0.1 <= t <= c[1] + 0.25), None)
            if cap:
                if cap[2] not in cache:
                    cache[cap[2]] = text_block(cap[2], T['fhead'], 56, T['text'], 960, 1.45)
                ci = cache[cap[2]]
                im.alpha_composite(ci, (SW // 2 - ci.width // 2, 1240))
            fr = im
        else:
            fr = end_card(T, t - clip)
        out.stdin.write(np.asarray(fr.convert('RGB')).tobytes())
    out.stdin.close()
    out.wait()
    vin.stdout.close()
    vin.kill()
    vin.wait()
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tmp, '-ss', f'{t0:.3f}', '-t', f'{clip:.3f}', '-i', f'{ROOT}/build/{eid}/mix.wav',
                    '-filter_complex', f'[1:a]afade=t=out:st={clip - 0.4:.2f}:d=0.4,apad=whole_dur={tot:.2f}[a]', '-map', '0:v', '-map', '[a]',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', f'{ROOT}/build/{eid}/{name}.mp4'],
                   check=True)
    os.remove(tmp)
    return round(tot, 1)


THUMB = {
    'titanic': dict(img='t_depart', l1='السفينة التي', l2='قالوا إنها لا تغرق', flags=[], small='تيتانيك 1912'),
    'suez': dict(img='s_title', l1='مصر في مواجهة', l2='ثلاثة جيوش', flags=['EGY'], small='أزمة السويس 1956'),
    'korea': dict(img='k_tank', l1='الحرب التي', l2='لم تنتهِ!', flags=['KOR', 'PRK'], small='1950 – 1953'),
    'chernobyl': dict(img='c_plant', l1='الليلة التي', l2='هزّت السوفييت', flags=[], small='تشيرنوبيل 1986', icon='rad'),
    'gulf': dict(img='g_fires', l1='من غزو الكويت', l2='إلى عاصفة الصحراء', flags=['IRQ', 'KWT'], small='حرب الخليج 1991'),
}


def thumb(eid):
    m, items, total = R.plan(eid)
    T = THEMES[m.THEME]
    cfg = THUMB[eid]
    ph = S.load_photo(cfg['img'], T['name'], 1280, 720)
    im = ph.copy() if ph is not None else background(T['name']).resize((1280, 720)).convert('RGBA')
    g = np.zeros((720, 1280, 4), np.uint8)
    g[..., 3] = (np.clip((np.arange(1280)[None, :] - 300) / 700, 0, 1) * 225).astype(np.uint8)
    im.alpha_composite(Image.fromarray(g, 'RGBA'))
    d = ImageDraw.Draw(im)
    l1 = text_img(cfg['l1'], T['ftitle'], 104, (255, 255, 255) if T['name'] == 'paper' else T['text'], stroke=4, sfill=(0, 0, 0, 255))
    hl = T['r'] if T['name'] == 'cold' else T['a']
    l2 = text_img(cfg['l2'], T['ftitle'], 118, (255, 255, 255) if T['name'] == 'cold' else (0, 0, 0))
    x2 = 1240 - l2.width
    d.rectangle((x2 - 14, 330, 1250, 330 + l2.height + 10), fill=hl + (255,))
    im.alpha_composite(l1, (1240 - l1.width, 175))
    im.alpha_composite(l2, (x2, 335))
    sm = text_img(cfg['small'], T['fhead'], 52, T['a'] if T['name'] != 'cold' else T['text'], stroke=3, sfill=(0, 0, 0, 255))
    im.alpha_composite(sm, (1240 - sm.width, 520))
    for k, c in enumerate(cfg['flags']):
        f = shadow(flag(c, 170), (5, 6), 6, 0.6)
        im.alpha_composite(f, (40 + k * 200, 560))
    if cfg.get('icon'):
        im.alpha_composite(icon('rad', 200, T['a']), (60, 470))
    im.convert('RGB').save(f'{ROOT}/build/{eid}/thumb.jpg', quality=92)


if __name__ == '__main__':
    eid = sys.argv[1]
    what = sys.argv[2] if len(sys.argv) > 2 else 'all'
    if what in ('thumb', 'all'):
        thumb(eid)
        print('thumb ok')
    if what in ('shorts', 'all'):
        m, items, total = R.plan(eid)
        for i, (prefix, title, cnt) in enumerate(SHORTS[eid], 1):
            k = find(items, prefix)
            print(f'short{i}', k, k + cnt - 1, make_short(eid, f'short{i}', k, k + cnt - 1, title), 's', flush=True)

"""Render an episode: python3 render.py <id> [scenes|audio|mux|all|frames k,k,...]"""
import importlib, json, math, os, subprocess, sys, time
from multiprocessing import Pool
import numpy as np
from PIL import Image
sys.path.insert(0, '/home/claude/tpl/eps')
from core import W, H, FPS, finish, THEMES
import scenes as S

ROOT = '/home/claude/tpl'
SR = 48000
LEAD, GAP, TAIL = 0.5, 0.42, 4.0
TR = {'wipe': 0.5, 'glitch': 0.32, 'iris': 0.6, 'wave': 0.6, 'push': 0.5}


def episode(eid):
    m = importlib.import_module(eid)
    items = []
    extra = []
    try:
        extra = importlib.import_module(eid + '_extra').EXTRA
    except ModuleNotFoundError:
        pass
    for i, (text, vis) in enumerate(m.SEGS):
        items.append(dict(adir=eid, idx=i, text=text, vis=vis))
        for j, (after, t2, v2) in enumerate(extra):
            if after == i:
                items.append(dict(adir=eid + '2', idx=j, text=t2, vis=v2))
    return m, items


def plan(eid):
    m, items = episode(eid)
    tims = {}
    cur = LEAD
    for it in items:
        if it['adir'] not in tims:
            tims[it['adir']] = json.load(open(f"{ROOT}/audio/{it['adir']}/timings.json"))
        it['dur'] = tims[it['adir']][it['idx']]['dur']
        it['file'] = f"{ROOT}/audio/{it['adir']}/seg_{it['idx']:02d}.mp3"
        it['start'] = cur
        cur += it['dur'] + GAP
    total = cur - GAP + TAIL
    bounds = [0] + [int(round((it['start'] - 0.25) * FPS)) for it in items[1:]] + [int(round(total * FPS))]
    for k, it in enumerate(items):
        it['f0'], it['f1'] = bounds[k], bounds[k + 1]
    return m, items, total


_DIST = None


def transition(kind, prev, new, p, seed):
    global _DIST
    if kind == 'wipe':
        e = p * p * (3 - 2 * p)
        pos = int(W * (1 - e))
        out = prev.copy()
        out[:, pos:] = new[:, pos:]
        out[:, max(0, pos - 12):min(W, pos + 12)] = (206, 55, 46)
        return out
    if kind == 'iris':
        if _DIST is None:
            y, x = np.mgrid[0:H, 0:W].astype(np.float32)
            _DIST = np.sqrt((x - W / 2) ** 2 + (y - H / 2) ** 2)
        e = p * p * (3 - 2 * p)
        r = e * math.hypot(W / 2, H / 2) * 1.02
        m = (_DIST < r)[..., None]
        out = np.where(m, new, prev)
        ring = ((_DIST > r - 5) & (_DIST < r + 5))
        out[ring] = (222, 170, 70)
        return out
    if kind == 'wave':
        e = p * p * (3 - 2 * p)
        xs = np.arange(W)
        edge = (H * (1.08 - 1.16 * e) + 28 * np.sin(xs / 70.0 + p * 9)).astype(int)
        yy = np.arange(H)[:, None]
        m = (yy >= edge[None, :])[..., None]
        out = np.where(m, new, prev)
        band = (np.abs(yy - edge[None, :]) < 6)
        out[band] = (230, 244, 250)
        return out
    if kind == 'push':
        e = p * p * (3 - 2 * p)
        off = int(W * e)
        out = np.empty_like(new)
        out[:, :W - off] = prev[:, off:] if off < W else prev[:, :0]
        out[:, W - off:] = new[:, :off] if off > 0 else new[:, :0]
        if 0 < off < W:
            x = W - off
            out[:, max(0, x - 10):x] = (out[:, max(0, x - 10):x] * 0.55).astype(np.uint8)
        return out
    # glitch
    amt = 1 - abs(p - 0.5) * 2
    src = (prev if p < 0.5 else new).astype(np.int16)
    rng = np.random.default_rng(seed)
    out = src.copy()
    for _ in range(10):
        y0 = rng.integers(0, H - 20)
        h = rng.integers(8, 90)
        out[y0:y0 + h] = np.roll(src[y0:y0 + h], int(rng.integers(-120, 120) * amt), axis=1)
    sh = int(14 * amt)
    if sh:
        out[..., 0] = np.roll(out[..., 0], sh, axis=1)
        out[..., 2] = np.roll(out[..., 2], -sh, axis=1)
    out = out * (1 - 0.45 * amt) + np.array((255, 236, 120)) * 0.45 * amt
    return np.clip(out, 0, 255).astype(np.uint8)


def _frame(draw, t):
    im = draw(t)
    return np.asarray(im.convert('RGB'))


def render_scene(args):
    eid, k = args
    m, items, total = plan(eid)
    th = m.THEME
    it = items[k]
    out = f'{ROOT}/build/{eid}/scene{k:02d}.mp4'
    if os.path.exists(out):
        return k, 0
    n = it['f1'] - it['f0']
    dur = n / FPS
    kind, p = it['vis']
    draw = S.build(th, kind, p, dur)
    prev = None
    tk = THEMES[th]['trans']
    if k > 0:
        pit = items[k - 1]
        pdur = (pit['f1'] - pit['f0']) / FPS
        pdraw = S.build(th, *pit['vis'], pdur) if False else S.build(th, pit['vis'][0], pit['vis'][1], pdur)
        prev = _frame(pdraw, pdur - 1 / FPS)
    tmp = out.replace('.mp4', '.tmp.mp4')
    ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '22', '-maxrate', '1500k', '-bufsize', '3000k', '-g', '60',
                           '-pix_fmt', 'yuv420p', tmp], stdin=subprocess.PIPE)
    t0 = time.time()
    trd = TR[tk]
    for f in range(n):
        t = f / FPS
        fr = _frame(draw, t)
        if prev is not None and t < trd:
            fr = transition(tk, prev, fr, t / trd, k * 1000 + f)
        ff.stdin.write(np.asarray(finish(Image.fromarray(fr), th, (it['f0'] + f) / FPS)).tobytes())
    ff.stdin.close()
    ff.wait()
    if ff.returncode == 0:
        os.replace(tmp, out)
    return k, time.time() - t0


# ---------- audio ----------
def env(n, a, r):
    e = np.ones(n)
    na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na:
        e[:na] = np.linspace(0, 1, na)
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr)
    return e


def lowpass(x, fc):
    a = math.exp(-2 * math.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)


def note(f, d, kind='pluck', amp=1.0):
    n = int(d * SR)
    t = np.arange(n) / SR
    if kind == 'pluck':
        x = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(4 * np.pi * f * t) + 0.25 * np.sin(6 * np.pi * f * t)
        x *= np.exp(-t * 4.5)
    elif kind == 'piano':
        x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t + 0.3) + 0.12 * np.sin(6 * np.pi * f * t)
        x *= np.exp(-t * 2.2)
    elif kind == 'pad':
        x = sum(np.sin(2 * np.pi * f * (1 + dt) * t + ph) for dt, ph in ((0, 0), (0.004, 1), (-0.005, 2), (0.5, 0.3)))
        x *= env(n, d * 0.35, d * 0.4) * 0.35
    elif kind == 'saw':
        x = 2 * ((f * t) % 1) - 1
        x = lowpass(x, 900) * np.exp(-t * 6)
    return x * amp


def add(track, clip, at, gain=1.0):
    i = int(at * SR)
    if i >= len(track):
        return
    j = min(len(track), i + len(clip))
    track[i:j] += clip[:j - i] * gain


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def music(theme, total):
    n = int(total * SR)
    out = np.zeros(n)
    rng = np.random.default_rng(7)
    if theme == 'cold':
        bpm, root = 72, 50
        chords = [[0, 3, 7], [-4, 0, 3], [3, 7, 10], [-2, 2, 5]]
        beat = 60 / bpm
        bar = beat * 4
        t = 0.0
        ci = 0
        while t < total:
            ch = chords[ci % 4]
            add(out, note(hz(root - 12 + ch[0]), bar * 1.05, 'pad'), t, 0.5)
            for c in ch:
                add(out, note(hz(root + c), bar * 1.05, 'pad'), t, 0.25)
            for b in range(4):
                if rng.random() < 0.7:
                    add(out, note(hz(root + 12 + ch[rng.integers(0, 3)]), beat * 2, 'piano'), t + b * beat, 0.22)
            sn = rng.normal(0, 1, int(beat * SR)) * np.linspace(0, 1, int(beat * SR)) ** 2
            add(out, lowpass(sn, 3000) * 0.05, t + 3 * beat)
            t += bar
            ci += 1
    elif theme == 'hazard':
        tt = np.arange(n) / SR
        drone = np.sin(2 * np.pi * hz(33) * tt) + 0.6 * np.sin(2 * np.pi * hz(40) * tt * 1.002) + 0.3 * np.sin(2 * np.pi * hz(57) * tt)
        drone *= 0.55 + 0.45 * np.sin(2 * np.pi * tt / 11) ** 2
        out += drone * 0.35
        eerie = np.sin(2 * np.pi * hz(81) * tt + 3 * np.sin(2 * np.pi * 0.2 * tt)) * (0.5 + 0.5 * np.sin(2 * np.pi * tt / 17)) * 0.05
        out += eerie
        for b in np.arange(0, total, 1.0):
            k = note(hz(28), 0.35, 'pluck') * 0.8
            add(out, k, b, 0.5)
            add(out, k * 0.6, b + 0.22, 0.5)
        tclick = 0.0
        while tclick < total:
            tclick += rng.exponential(0.35)
            c = rng.normal(0, 1, 90) * np.exp(-np.arange(90) / 12)
            add(out, c, tclick, 0.25)
    elif theme == 'ocean':
        tt = np.arange(n) / SR
        chords = [[0, 4, 7], [-3, 0, 4], [-7, -3, 0], [-5, -1, 2]]
        bar = 4.0
        t = 0.0
        ci = 0
        while t < total:
            for c in chords[ci % 4]:
                add(out, note(hz(57 + c), bar * 1.1, 'pad'), t, 0.32)
            add(out, note(hz(45 + chords[ci % 4][0]), bar * 1.1, 'pad'), t, 0.4)
            for b in range(4):
                if rng.random() < 0.55:
                    add(out, note(hz(69 + chords[ci % 4][rng.integers(0, 3)]), 2.0, 'piano'), t + b, 0.16)
            t += bar
            ci += 1
        surf = lowpass(rng.normal(0, 1, n), 500) * (0.5 + 0.5 * np.sin(2 * np.pi * tt / 7.0) ** 2)
        out += surf * 0.25
    elif theme == 'paper':
        beat = 60 / 70
        t = 0.0
        k = 0
        chords = [[0, 3, 7], [5, 8, 12], [-2, 2, 5], [3, 7, 10]]
        while t < total:
            tick = rng.normal(0, 1, 300) * np.exp(-np.arange(300) / 25)
            add(out, lowpass(tick, 5000), t, 0.18)
            if k % 4 == 0:
                ch = chords[(k // 4) % 4]
                for c in ch:
                    add(out, note(hz(55 + c), beat * 4.2, 'pad'), t, 0.22)
                add(out, note(hz(43 + ch[0]), beat * 4.2, 'pad'), t, 0.35)
            if rng.random() < 0.45:
                add(out, note(hz(67 + chords[(k // 4) % 4][rng.integers(0, 3)]), beat * 2, 'piano'), t, 0.2)
            t += beat
            k += 1
    else:
        bpm, root = 96, 52
        scale = [0, 1, 4, 5, 7, 8, 10, 12]
        beat = 60 / bpm
        tt = np.arange(n) / SR
        out += (np.sin(2 * np.pi * hz(root - 24) * tt) + 0.4 * np.sin(2 * np.pi * hz(root - 17) * tt)) * 0.22
        t = 0.0
        step = 0
        pat = [0, 2, 4, 2, 5, 4, 2, 1]
        while t < total:
            if step % 4 == 0:
                kick = np.sin(2 * np.pi * (50 + 80 * np.exp(-np.arange(int(0.3 * SR)) / SR * 25)) * np.arange(int(0.3 * SR)) / SR)
                add(out, kick * np.exp(-np.arange(len(kick)) / SR * 9), t, 0.5)
            deg = scale[pat[step % 8] + (2 if (step // 32) % 2 else 0)]
            add(out, note(hz(root + deg), beat * 0.9, 'saw'), t, 0.35)
            t += beat / 2
            step += 1
    out = lowpass(out, 5000)
    out /= np.abs(out).max() + 1e-9
    return out * env(n, 2.0, 3.5)


def sfx(theme, k):
    rng = np.random.default_rng(k)
    if theme == 'cold':
        n = int(0.45 * SR)
        x = lowpass(rng.normal(0, 1, n), 1800) * np.sin(np.linspace(0, np.pi, n)) ** 2
        return x * 0.5
    if theme in ('ocean', 'paper'):
        n = int(0.6 * SR)
        x = lowpass(rng.normal(0, 1, n), 900 if theme == 'ocean' else 2500) * np.sin(np.linspace(0, np.pi, n)) ** (1.5 if theme == 'ocean' else 6)
        return x * (0.5 if theme == 'ocean' else 0.35)
    if theme == 'hazard':
        n = int(0.3 * SR)
        x = np.sign(rng.normal(0, 1, n)) * (rng.random(n) < 0.3) * np.exp(-np.arange(n) / SR * 10)
        return lowpass(x, 4000) * 0.35
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 7)
    x += 0.4 * np.sin(2 * np.pi * 1320 * (t - 0.25)) * np.exp(-np.clip(t - 0.25, 0, None) * 7) * (t > 0.25)
    return x * 0.18


def boom(seed=1):
    rng = np.random.default_rng(seed)
    n = int(2.2 * SR)
    t = np.arange(n) / SR
    x = lowpass(rng.normal(0, 1, n), 220) * np.exp(-t * 2.2) * 3 + np.sin(2 * np.pi * 42 * t) * np.exp(-t * 3)
    return x / np.abs(x).max()


def build_audio(eid):
    m, items, total = plan(eid)
    th = m.THEME
    n = int(total * SR)
    voice = np.zeros(n)
    for it in items:
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', it['file'], '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                             capture_output=True).stdout
        add(voice, np.frombuffer(raw, np.float32).astype(np.float64), it['start'])
    fx = np.zeros(n)
    for k, it in enumerate(items[1:], 1):
        add(fx, sfx(th, k), it['f0'] / FPS - 0.05, 0.6)
    for k, it in enumerate(items):
        kind, p = it['vis']
        st = it['f0'] / FPS
        if kind == 'reactor' and p.get('state') == 'explode':
            add(fx, boom(1), st + 0.5, 0.8)
        if kind == 'nightsky':
            for j in range(4):
                add(fx, boom(10 + j), st + 0.6 + j * 1.7, 0.25)
        if kind == 'date' and p.get('button'):
            add(fx, boom(3)[: int(0.6 * SR)], st + (it['f1'] - it['f0']) / FPS * 0.45, 0.35)
    mus = music(th, total) * 0.085
    venv = np.convolve(np.abs(voice), np.ones(int(0.25 * SR)) / int(0.25 * SR), mode='same')
    duck = 1 - 0.45 * np.clip(venv / (venv.max() * 0.25 + 1e-9), 0, 1)
    mixd = voice / (np.abs(voice).max() + 1e-9) * 0.9 + fx * 0.5 + mus * duck
    mixd = np.tanh(mixd * 1.05) * 0.95
    os.makedirs(f'{ROOT}/build/{eid}', exist_ok=True)
    np.stack([mixd, mixd], 1).astype(np.float32).tofile(f'{ROOT}/build/{eid}/mix.f32')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', f'{ROOT}/build/{eid}/mix.f32',
                    '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', str(SR), '-c:a', 'pcm_s16le', f'{ROOT}/build/{eid}/mix.wav'], check=True)
    os.remove(f'{ROOT}/build/{eid}/mix.f32')


def mux(eid):
    m, items, total = plan(eid)
    d = f'{ROOT}/build/{eid}'
    with open(f'{d}/list.txt', 'w') as f:
        for k in range(len(items)):
            f.write(f"file 'scene{k:02d}.mp4'\n")
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', f'{d}/list.txt', '-c', 'copy', f'{d}/video_only.mp4'],
                   check=True)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', f'{d}/video_only.mp4', '-i', f'{d}/mix.wav', '-map', '0:v', '-map', '1:a',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', f'{d}/final.tmp.mp4'], check=True)
    os.replace(f'{d}/final.tmp.mp4', f'{d}/{eid}.mp4')


def frames(eid, ks, at=0.65):
    m, items, total = plan(eid)
    os.makedirs(f'{ROOT}/build/{eid}', exist_ok=True)
    outs = []
    for k in ks:
        it = items[k]
        dur = (it['f1'] - it['f0']) / FPS
        im = S.build(m.THEME, it['vis'][0], it['vis'][1], dur)(dur * at)
        p = f'{ROOT}/build/{eid}/f{k:02d}.jpg'
        finish(im, m.THEME, 1.0).save(p, quality=88)
        outs.append(p)
    return outs


if __name__ == '__main__':
    eid, what = sys.argv[1], sys.argv[2]
    os.makedirs(f'{ROOT}/build/{eid}', exist_ok=True)
    if what == 'frames':
        print(frames(eid, [int(x) for x in sys.argv[3].split(',')], float(sys.argv[4]) if len(sys.argv) > 4 else 0.65))
    if what in ('scenes', 'all'):
        m, items, total = plan(eid)
        print(eid, len(items), 'scenes', round(total, 1), 's', flush=True)
        with Pool(2) as pool:
            for k, dt in pool.imap_unordered(render_scene, [(eid, k) for k in range(len(items))]):
                print('scene', k, round(dt, 1), flush=True)
    if what in ('audio', 'all'):
        build_audio(eid)
    if what in ('mux', 'all'):
        mux(eid)
        print('done', eid, flush=True)

"""Measures the rhythm of finished videos: how long a shot stays, how long a pause may be. No model, only counting."""
import json, re, subprocess, time
from pathlib import Path
import numpy as np
from .jobs import slug, write_json
from .media import FLAGS, probe, tool
W, H, F, MOST = 64, 36, 12.5, 3600                                            # small grey pictures are enough; the first hour is enough

def shots(path):
    """seconds of every shot: a cut is where the structure of the picture changes at once"""
    p = subprocess.Popen([tool('ffmpeg'), '-v', 'error', '-threads', '2', '-t', str(MOST), '-i', str(path), '-an', '-vf', f'fps={F},scale={W}:{H}:flags=area,format=gray', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, **FLAGS); X = []
    while b := p.stdout.read(W * H * 500):
        a = np.frombuffer(b[:len(b) // (W * H) * W * H], np.uint8).reshape(-1, W * H).astype(np.float32); X.append(((a - a.mean(1, keepdims=True)) / np.maximum(a.std(1, keepdims=True), 2)).astype(np.float16))
    p.stdout.close(); p.wait()
    if not X: return []
    X = np.concatenate(X); n = len(X); far = lambda i, j: 1 - (X[i].astype(np.float32) * X[j].astype(np.float32)).mean(1); d = np.zeros(n)
    for k in range(1, n, 2000): e = min(n, k + 2000); d[k:e] = far(slice(k, e), slice(k - 1, e - 1))
    cuts = []
    for i in range(1, n - 4):
        if d[i] < .45 or d[i] < d[max(0, i - 3):i + 4].max(): continue
        near = np.concatenate([d[max(1, i - 10):max(1, i - 1)], d[i + 2:i + 11]])
        if len(near) and d[i] < 4 * np.median(near) + .04: continue
        if far(slice(max(0, i - 2), max(0, i - 2) + 1), slice(min(n - 1, i + 3), min(n - 1, i + 3) + 1))[0] < .35: continue          # a flash: the same picture before and after
        if not cuts or i - cuts[-1] >= 3: cuts.append(i)
    return np.diff(np.array([0, *cuts, n]) / F).tolist()

def pauses(path):
    r = subprocess.run([tool('ffmpeg'), '-hide_banner', '-nostats', '-t', str(MOST), '-i', str(path), '-vn', '-af', 'loudnorm=I=-16,silencedetect=n=-38dB:d=0.25', '-f', 'null', '-'], capture_output=True, stdin=subprocess.DEVNULL, **FLAGS)
    return [float(x) for x in re.findall(r'silence_duration: ([\d.]+)', r.stderr.decode('utf-8', 'replace')) if float(x) < 6]

def numbers(S, Q):
    """measured lists -> the two rules the program works with"""
    held = [s for s in S if s >= 3] or S; lo = float(np.clip(np.percentile(held, 50), 3, 60)); hi = float(np.clip(np.percentile(held, 85), lo + 2, 90)); out = {'pace': [round(lo, 1), round(hi, 1)]}
    if len(Q) >= 20: over = float(np.clip(np.percentile(Q, 95), .5, 3)); out['pauses'] = [round(over, 2), round(float(np.clip(np.median(Q), .25, over)), 2)]
    return out

def folder(root): return Path(root) / '.styles'
def load(root, id):
    try: return json.loads((folder(root) / f'{id}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
def every(root): return sorted((s for p in folder(root).glob('*.json') if (s := load(root, p.stem))), key=lambda s: s['name'].casefold())
def save(root, s): folder(root).mkdir(parents=True, exist_ok=True); write_json(folder(root) / f"{s['id']}.json", s); return s
def create(root, name):
    base = re.sub(r'\W+', '-', slug(name).casefold()).strip('-') or 'style'; id, i = base, 2
    while load(root, id) or id == 'std': id = f'{base}-{i}'; i += 1
    return save(root, dict(id=id, name=name.strip(), videos=[], waiting=[], error='', numbers={}, made=time.time()))

def learn(root, id):
    """measures the waiting videos one by one; what is measured is kept"""
    while (s := load(root, id)) and s['waiting']:
        p = Path(s['waiting'][0]); v, err = None, ''
        try:
            m = probe(p)
            if not m.frames: raise ValueError('it has no picture')
            v = dict(name=p.name, minutes=round(min(float(m.seconds), MOST) / 60, 2), shots=[round(x, 2) for x in shots(p)], pauses=pauses(p) if m.channels else [])
        except Exception as e: err = f'{p.name} could not be measured ({getattr(e, "reason", e)}).'
        s = load(root, id)
        if not s: return                                                      # removed meanwhile
        s['waiting'] = s['waiting'][1:]; s['error'] = err or s['error']
        if v: s['videos'].append(v); s['numbers'] = numbers([x for w in s['videos'] for x in w['shots']], [x for w in s['videos'] for x in w['pauses']])
        save(root, s)

def shown(s):
    S = [x for v in s['videos'] for x in v['shots']]; mins = sum(v['minutes'] for v in s['videos'])
    return dict(id=s['id'], name=s['name'], waiting=len(s['waiting']), error=s['error'], videos=[v['name'] for v in s['videos']], minutes=round(mins, 1), numbers=s['numbers'], cpm=round((len(S) - len(s['videos'])) / mins, 1) if mins else 0, median=round(float(np.median(S)), 1) if S else 0)

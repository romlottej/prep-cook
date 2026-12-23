"""Everything that is done by ear: lining up recorders, who speaks, quiet places, equal voices."""
import hashlib
from fractions import Fraction
import numpy as np
from . import edit
from .edit import Angle, Sound
from .jobs import many
from .media import tc_frame, tool
SR, HOP = 16000, 160                                    # sound is looked at in 1/100 s steps

def audio(job, f, ctx):
    """a recording as 16 kHz mono, files of one recording in a row; kept, so the next version does not read it again"""
    d = job.dir / 'work' / 'listen'; d.mkdir(parents=True, exist_ok=True)
    key = hashlib.md5(repr([(str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in f.paths]).encode()).hexdigest()[:12]; path = d / f'{f.id}_{key}.s16'
    if not path.exists():
        with ctx.whole(path) as tmp, open(tmp, 'wb') as out:
            for p, m in zip(f.paths, f.media):
                want = round(m.seconds * SR); got = 0
                if m.channels:
                    q = ctx.popen([tool('ffmpeg'), '-v', 'quiet', '-i', p, '-map', '0:a:0', '-ac', '1', '-ar', SR, '-f', 's16le', '-'], stdout=-1)
                    while got < want and (b := q.stdout.read(1 << 20)): b = b[:(want - got) * 2]; out.write(b); got += len(b) // 2; ctx.wait()
                    q.stdout.close(); q.wait(); ctx.children_done(q)
                while got < want: n = min(want - got, 1 << 19); out.write(bytes(n * 2)); got += n
    return np.memmap(path, np.int16, 'r') if path.stat().st_size else np.zeros(1, np.int16)

def db(x):
    """loudness in dB, one value per 1/100 s"""
    n = len(x) // HOP; out = np.empty(n, np.float32)
    for i in range(0, n, 60000):
        y = np.asarray(x[i * HOP:(i + 60000) * HOP + 1], np.float32)[:min(60000, n - i) * HOP]; y = np.diff(y, prepend=y[:1])        # less rumble
        out[i:i + 60000] = 10 * np.log10((y.reshape(-1, HOP) ** 2).mean(1) + 1e-1)
    return out
def silent(d): return len(d) < 100 or np.percentile(d, 95) < 6

def coarse(a, b):
    """best few guesses of where b starts inside a, in 1/100 s"""
    def shape(d): d = np.maximum(d, np.percentile(d, 25)); w = np.ones(301); d = d - np.convolve(d, w, 'same') / np.convolve(np.ones(len(d)), w, 'same'); return d / (d.std() + 1e-6)
    a, b = shape(a), shape(b); n = 1 << (len(a) + len(b)).bit_length(); c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    lag = np.arange(-len(b) + 1, len(a)); c = c[lag]; over = np.minimum(len(a), lag + len(b)) - np.maximum(0, lag); c = np.where(over > min(500, len(b) // 2), c / np.sqrt(np.maximum(over, 1)), -np.inf); out = []
    for _ in range(4):
        i = int(c.argmax()); out.append(int(lag[i])); c[max(0, i - 100):i + 100] = -np.inf
    return out

def fine(ref, x, lag):
    """(offset seconds, drift, share of agreeing places) from many short places compared exactly"""
    win, room = min(8 * SR, len(x) // 4), SR; lo, hi = max(0, -lag * HOP), min(len(x), len(ref) - lag * HOP) - win; pts = []
    if hi <= lo or win < SR // 2: return None
    many_ = min(24, int((hi - lo) / (win / 2)) + 1)                         # places must differ, or agreement proves nothing
    if many_ < 3: win = max(SR // 2, int((min(len(x), len(ref) - lag * HOP) - lo) / 3)); hi = min(len(x), len(ref) - lag * HOP) - win; many_ = 4
    n = 1 << (win + 2 * room).bit_length(); f = np.fft.rfftfreq(n, 1 / SR); band = (f > 120) & (f < 4000)
    for s in np.unique(np.linspace(lo, hi, many_).astype(int)):
        p = np.asarray(x[s:s + win], np.float32); r0 = s + lag * HOP - room; r = np.zeros(win + 2 * room, np.float32); a, b = max(0, r0), min(len(ref), r0 + len(r)); r[a - r0:b - r0] = ref[a:b]
        if p.std() < 3 or r.std() < 3: continue
        g = np.fft.rfft(r - r.mean(), n) * np.conj(np.fft.rfft(p - p.mean(), n)); g = np.where(band, g / (np.abs(g) + 1e-6), 0); c = np.fft.irfft(g, n)[:2 * room]; pts.append((s / SR, (r0 + int(c.argmax())) / SR))
    if len(pts) < 3: return None
    s, t = np.array(pts).T; best = (0, 0., 0.)
    for i in range(len(s)):
        for j in range(i, len(s)):
            m = 1. if i == j else (t[j] - t[i]) / (s[j] - s[i])
            if abs(m - 1) > .004: continue
            k = int((np.abs(t - t[i] - m * (s - s[i])) < .008).sum()) + (.5 if i == j else 0)
            if k > best[0]: best = (k, m, t[i] - m * s[i])
    k, m, q = best; ok = np.abs(t - q - m * s) < .008
    if ok.sum() < 3 or ok.mean() < .5: return None
    if m != 1. and ok.sum() > 2: m, q = np.polyfit(s[ok], t[ok], 1)
    else: q = np.median(t[ok] - s[ok])
    return float(q), float(1 / m - 1), float(ok.mean())

def sync(job, ctx):
    """[Angle], [Sound] on one clock. What cannot be placed for certain is left out and reported, never guessed."""
    rate = Fraction(*job.rate); fs = job.of('sound') + job.of('camera'); x, d = {}, {}
    for i, f in enumerate(fs): x[f.id] = audio(job, f, ctx); d[f.id] = db(x[f.id]); ctx.progress(.5 * (i + 1) / len(fs))
    seconds = {f.id: float(sum(m.seconds for m in f.media)) for f in fs}; heard = [f for f in fs if not silent(d[f.id])]; placed = {}
    first = max([f for f in heard if f.kind == 'sound'] or heard or job.of('camera'), key=lambda f: seconds[f.id]); placed[first.id] = (0., 0.); todo = [f for f in fs if f is not first]; todo.sort(key=lambda f: -seconds[f.id])
    moved = True
    while todo and moved:
        moved = False
        for f in list(todo):
            hit = None
            if f in heard:
                for g in [g for g in fs if g.id in placed and g in heard]:
                    for lag in coarse(d[g.id], d[f.id]):
                        r = fine(x[g.id], x[f.id], lag); ctx.wait()
                        if r and (not hit or r[2] > hit[2]): hit = r
                        if r and r[2] > .8: break
                    if hit: o, dr = placed[g.id]; hit = (o + hit[0] / (1 + dr), (1 + hit[1]) * (1 + dr) - 1, hit[2]); break
            if hit: placed[f.id] = hit[:2]; todo.remove(f); moved = True; ctx.progress(1 - .5 * len(todo) / len(fs))
    for f in list(todo):                                 # no sound to compare: the time code, if both have one and they overlap
        a = f.media[0]
        for g in [g for g in fs if g.id in placed and g.media[0].start_tc and a.start_tc and g.kind == 'camera']:
            o = placed[g.id][0] + float(Fraction(tc_frame(a.start_tc, a.rate)) / Fraction(*a.rate) - Fraction(tc_frame(g.media[0].start_tc, g.media[0].rate)) / Fraction(*g.media[0].rate))
            if o < placed[g.id][0] + seconds[g.id] and o + seconds[f.id] > placed[g.id][0]:
                placed[f.id] = (o, 0.); todo.remove(f); ctx.problem(f'{f.name} was lined up by time code only', 'It has no usable sound. Check the lips once.'); break
    for f in todo: ctx.problem(f'{f.name} could not be lined up', 'Its sound does not match the other recordings. It is in the project, but not in the cut.')
    zero = min(o for o, _ in placed.values()); snap = lambda i, dr: 0. if abs(dr) * seconds[i] * float(rate) < .5 else dr
    place = lambda f: dict(file_id=f.id, offset=round((placed[f.id][0] - zero) * rate), drift=snap(f.id, placed[f.id][1]))
    sounds = [Sound(person=f.label, **place(f)) for f in job.of('sound') if f.id in placed and f in heard]; angles = [Angle(**place(f)) for f in job.of('camera') if f.id in placed]
    for f in job.of('sound'):
        if f not in heard: ctx.problem(f'{f.name} is silent', 'Nothing was recorded on it.')
    if not sounds:                                       # the clearest camera microphone
        cams = [f for f in heard if f.kind == 'camera' and f.id in placed]
        if cams: f = max(cams, key=lambda f: (seconds[f.id] > .8 * max(seconds[c.id] for c in cams), np.percentile(d[f.id], 95) - np.percentile(d[f.id], 10))); sounds = [Sound(**place(f))]
    ctx.progress(1); return angles, sounds

def on_clock(e, job, s, ctx, n):
    """loudness of one microphone, 1/100 s steps of the job clock"""
    d = db(audio(job, job.file(s.file_id), ctx)); t = (np.arange(n) / 100 - float(s.offset / Fraction(*e.rate))) * (1 + s.drift) * 100; i = np.round(t).astype(int); out = np.full(n, -20., np.float32); ok = (i >= 0) & (i < len(d)); out[ok] = d[i[ok]]; return out
def smooth(d, w): return 10 * np.log10(np.convolve(10 ** (d / 10), np.ones(w) / w, 'same') + 1e-3)
def clock_end(e, job): return max(edit.bounds(e, job, a)[1] for a in e.angles + e.source_sound)
def runs(mask):
    k = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))); return list(zip(k[::2], k[1::2]))
def talking(e, job, ctx):
    n = int(clock_end(e, job) / Fraction(*e.rate) * 100); lv = np.array([smooth(on_clock(e, job, s, ctx, n), 15) for s in e.source_sound]); top = np.array([np.percentile(l[l > -20], 98) if (l > -20).any() else 99. for l in lv]); rel = lv - top[:, None]
    best = rel.max(0); real = best[lv.max(0) > -20]; low = np.percentile(real, 3) if len(real) else -60; return rel, best > max(-27., min(low + 9, -14.))

def turns(e, job, ctx):
    """[(start, end, person)] in clock frames, longest pauses left empty. Needs one microphone per person."""
    if len(e.source_sound) < 2: return []
    rel, on = talking(e, job, ctx); rel = np.array([smooth(r, 25) for r in rel]); who = rel.argmax(0); r = float(Fraction(*e.rate)); out = []
    for p in range(len(rel)):
        mine = [list(x) for x in runs(on & ((who == p) | (rel[p] > -7)))]; joined = []
        for a, b in mine:
            if joined and a - joined[-1][1] < 60: joined[-1][1] = b
            else: joined.append([a, b])
        out += [(round(a / 100 * r), round(b / 100 * r), p) for a, b in joined if b - a >= 25]
    return sorted(out)

def quiet(e, job, ctx):
    """[(start, end)] in clock frames where nobody makes a sound for 0.4 s or more"""
    _, on = talking(e, job, ctx); r = float(Fraction(*e.rate)); return [(round(a / 100 * r), round(b / 100 * r)) for a, b in runs(~on) if b - a >= 40]

def levels(e, job, turns, ctx):
    """makes the voices equally loud"""
    if len(e.source_sound) < 2: return
    n = int(clock_end(e, job) / Fraction(*e.rate) * 100); r = float(Fraction(*e.rate)); own = {}
    for i, s in enumerate(e.source_sound):
        d = on_clock(e, job, s, ctx, n); m = np.zeros(n, bool)
        for a, b, p in turns:
            if p == i: m[round(a / r * 100):round(b / r * 100)] = True
        if m.sum() > 100: v = d[m]; own[i] = 10 * np.log10((10 ** (v[v > np.percentile(v, 40)] / 10)).mean())
    if own: mid = np.mean(list(own.values()))
    for i, v in own.items(): e.source_sound[i].level = float(np.clip(10 ** ((mid - v) / 20), .25, 4))

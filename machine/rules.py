"""The fixed editing rules. Numbers come from measuring talk shows; every choice carries a reason and how sure it is."""
import random
from bisect import bisect_left
from fractions import Fraction
from . import edit
from .edit import Cut, Part, Span

PAUSES = {'keep': None, 'calm': (1.5, .7), 'tight': (.7, .35)}             # longer than this -> shortened to this, seconds
PACE = {'calm': (25, 40), 'normal': (14, 26), 'lively': (7, 14)}           # a face stays this long before something changes
LISTENER, WIDE, CLOSER = (1.2, 2.3), (3.3, 6.5), (6, 14)

def fps(e): return float(Fraction(*e.rate))
def covered(e, job):
    """stretches of the clock where at least one camera ran"""
    out = []
    for a, b in sorted(edit.bounds(e, job, x) for x in e.angles):
        if out and a <= out[-1][1]: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return out

def parts(e, job, turns, quiet):
    r = fps(e); cover = covered(e, job); lo, hi = cover[0][0], cover[-1][1]; cut = job.order.get('numbers', {}).get('pauses') or PAUSES[job.order['pauses']]; gone = [(a[1], b[0]) for a, b in zip(cover, cover[1:])]
    if cut:
        for a, b in quiet:
            if a <= lo + r / 4: gone.append((lo, b - round(.5 * r))); continue
            if b >= hi - r / 4: gone.append((a + round(r), hi)); continue
            if b - a > cut[0] * r: keep = round(cut[1] * r); x = round(keep * .55); gone.append((a + x, b - (keep - x)))
    spans, t = [], lo
    for a, b in sorted(g for g in gone if g[1] > g[0]):
        if a > t: spans.append(Span(t, a))
        t = max(t, b)
    if t < hi: spans.append(Span(t, hi))
    n = job.order['parts']; total = sum(s.end - s.start for s in spans); marks = []
    for i in range(1, n):                                                   # a long pause near the even split; else where the speaker changes; else the even split
        want = clock_at(spans, total * i / n); room = total / n * .3
        near = [(b - a - abs((a + b) / 2 - want) / room * r, (a + b) // 2) for a, b in quiet if abs((a + b) / 2 - want) < room] or [(-abs(a - want), a) for a, _, _ in turns if abs(a - want) < room]
        t = max(near)[1] if near else want; marks.append(max(t, marks[-1] + 1) if marks else t)
    out = []
    for i, (a, b) in enumerate(zip([lo, *marks], [*marks, hi])):
        s = [Span(max(a, s.start), min(b, s.end)) for s in spans if min(b, s.end) > max(a, s.start)]
        if s: out.append(Part(f'Part {i + 1}', s, []))
    return out
def clock_at(spans, f):
    for s in spans:
        if f < s.end - s.start: return int(s.start + f)
        f -= s.end - s.start
    return spans[-1].end

def cast(e, job, turns, problem):
    """which camera shows whom: {person: angle}, wide angle or None"""
    label = {a.file_id: job.file(a.file_id).label.casefold().strip() for a in e.angles}; wide = next((i for i, l in label.items() if any(w in l for w in ('wide', 'total', 'both', 'everyone'))), None)
    people = sorted({p for *_, p in turns}); name = {p: e.source_sound[p].person.casefold().strip() if p < len(e.source_sound) else '' for p in people}; got = {}
    for p in people:
        hit = next((i for i, l in label.items() if name[p] and name[p] in l), None)
        if hit: got[p] = hit
    left = [i for i in label if i != wide and i not in got.values()]; guessed = []
    for p in people:
        if p not in got and left: got[p] = left.pop(0); guessed.append(f'{job.file(got[p]).label} for {e.source_sound[p].person or f"voice {p + 1}" if p < len(e.source_sound) else f"voice {p + 1}"}')
    if guessed and len(label) > 1: problem('I had to guess which camera shows whom', 'Used ' + ', '.join(guessed) + '. If it is the wrong way round, write the person\'s name beside the camera and make a new version.')
    return got, wide, bool(guessed)

def main_line(turns, r):
    """who carries the talk: [(start, person or 'both')], short remarks left out"""
    out = []; long = [t for t in turns if t[1] - t[0] >= 2 * r]
    for a, b, p in long:
        if out and out[-1][1] == p: continue
        out.append((a, p))
    for a, b, p in turns:                                                   # two people at once for a while
        for c, d, q in turns:
            x, y = max(a, c), min(b, d)
            if p < q and y - x >= 1.5 * r:
                after = max((t for t in long if t[0] <= y < t[1]), default=None); out = [o for o in out if not x <= o[0] <= y] + [(x, 'both')] + ([(y, after[2])] if after else [])
    return sorted(out, key=lambda o: o[0])

def pictures(e, job, turns, quiet, problem):
    r = fps(e); who, wide, guessed = cast(e, job, turns, problem); cams = [a.file_id for a in e.angles]; line = main_line(turns, r); lo, hi = job.order.get('numbers', {}).get('pace') or PACE[job.order['pace']]
    if not turns and len(cams) > 1: problem('Nobody could be told apart', 'The cameras change by time, not by who speaks. One microphone per person fixes this.')
    limits = {a.file_id: edit.bounds(e, job, a) for a in e.angles}
    for n, p in enumerate(e.parts):
        rnd = random.Random(f'{n} {p.spans[0].start}'); total = edit.length(p); starts, pos = [], 0
        for s in p.spans: starts.append((s.start, s.end, pos)); pos += s.end - s.start
        joins = [x[2] for x in starts[1:]]
        def out(t):                                                         # clock -> output frame
            for a, b, o in starts:
                if t < b: return o + max(0, t - a)
            return total
        # 1. the speaker, a little before or after the voice
        base = []
        for t, q in line:
            f = out(t)
            if f >= total: break
            angle = (wide or who.get(0) or cams[0]) if q == 'both' else who.get(q) or wide or cams[0]
            if f: f = max(1, f + round(rnd.triangular(-.25, .7, .1) * r)); f = min(joins, key=lambda j: abs(j - f), default=f) if joins and min(abs(j - f) for j in joins) <= .6 * r else f
            f = min(f, total)
            while base and (f <= base[-1][0]): base.pop()
            if not base and f: base.append((0, angle, 'start', q)) if not line or t <= p.spans[0].start else base.append((0, before(line, p.spans[0].start, who, wide, cams), 'start', before_who(line, p.spans[0].start)))
            if f >= total: break
            if base and (base[-1][1] == angle): continue
            if base and f - base[-1][0] < 1.6 * r and base[-1][0] > 0: base.pop()
            if base and base[-1][1] == angle: continue
            base.append((f, angle, 'both talk' if q == 'both' else 'voice' if f else 'start', q))
        if not base: base = [(0, cams[0], 'start', None)]
        # 2. changes inside long shots, first of all where something was taken out
        shots = []; add = lambda at, a, why, sure, zoom=1.0: shots.append([at, a, why, sure, zoom]); rests = sorted(out(a) for a, b in quiet if any(s.start <= a < s.end for s in p.spans)); turn = 0
        for (at, angle, why, q), end in zip(base, [b[0] for b in base[1:]] + [total]):
            add(at, angle, why, .5 if guessed else .9); pos = at; others = [who[k] for k in who if k != q and who[k] != angle]
            if at == 0 and wide and angle != wide and end > 5 * r:
                shots[-1][1:4] = [wide, 'opening', .9]; pos = near(joins, round(rnd.uniform(3.5, 6) * r), r, end); add(pos, angle, 'to the speaker', .8)
            if not turns: others = [c for c in cams if c != angle]
            while True:
                hold = pos + round(rnd.uniform(lo, hi) * r); j = next((j for j in joins if pos + 1.2 * r <= j < end - 1.2 * r), None)
                if j is not None and j <= hold: go, why2 = j, 'hides a removed pause'
                elif hold < end - 3 * r: i = bisect_left(rests, hold - 2 * r); go, why2 = (rests[i], 'change') if i < len(rests) and rests[i] < min(hold + 2 * r, end - 3 * r) else (hold, 'change')
                else: break
                pick = [('listener', rnd.choice(others), LISTENER)] if others and turns else [('other angle', rnd.choice(others), (lo, hi))] if others else []
                if wide and wide != angle: pick.append(('wide', wide, WIDE))
                turn += 1
                if pick: name, a, (x, y) = pick[turn % len(pick)]; zoom = 1.0
                else: name, a, (x, y), zoom = 'closer', angle, CLOSER, 1.15
                back = go + round(rnd.uniform(x, y) * r)
                if name != 'listener' or why2 != 'change': k = next((k for k in joins if go + 1.2 * r <= k <= back + r), None); back = k if k and (name != 'listener' or k - go <= 2.3 * r) else back
                add(go, a, name if why2 == 'change' else why2, .7, zoom)
                if back > end - 1.2 * r: break
                add(back, angle, 'back to the speaker' if turns else 'change', .9); pos = back
        # 3. never an angle that was not recording
        cuts = []
        for (at, a, why, sure, zoom), end in zip(shots, [s[0] for s in shots[1:]] + [total]):
            marks = {at}
            for f0, x, y in edit.clock_ranges(p, at, end): marks |= {f0} | {f0 + t - x for lim in limits.values() for t in (lim[0] + 2, lim[1] - 2) if x < t < y}
            for f0, f1 in zip(sorted(marks), sorted(marks)[1:] + [end]):
                rs = edit.clock_ranges(p, f0, f1); ok = lambda c, m=2: all(limits[c][0] + m <= x and y <= limits[c][1] - m for _, x, y in rs)
                good = a if ok(a) or ok(a, 0) else next((c for m in (2, 0) for c in [wide, *cams] if c and ok(c, m)), a)
                if cuts and (cuts[-1].angle, cuts[-1].zoom) == (good, zoom): continue
                cuts.append(Cut(f0, good, why if good == a else 'the other camera was off', sure if good == a else .4, zoom))
        p.cuts = cuts

def before_who(line, t): return next((q for s, q in reversed(line) if s <= t), line[0][1])
def before(line, t, who, wide, cams):
    q = before_who(line, t); return wide or cams[0] if q == 'both' else who.get(q) or wide or cams[0]
def near(joins, f, r, end):
    j = min(joins, key=lambda j: abs(j - f), default=None); return j if j is not None and abs(j - f) < 2 * r and 2 * r < j < end else f

def gains(e, turns):
    """opens a microphone just before its person speaks"""
    if len(e.source_sound) < 2: e.gains = []; return                      # one microphone stays open for everybody
    lead = round(fps(e) / 8); marks = sorted({max(0, a - lead) for a, b, _ in turns} | {b for a, b, _ in turns}); out = []
    for t in marks:
        on = {p for a, b, p in turns if a - lead <= t < b}
        if on: i = on.pop() if len(on) == 1 else -1; out += [[t, i]] if not out or out[-1][1] != i else []
    if out: out[0][0] = 0
    e.gains = out

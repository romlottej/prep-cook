"""edit.json, the only truth: videos and project files are both made from it. All times are whole frames of the job's rate on the shared job clock."""
import json
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path
from .jobs import write_json

@dataclass
class Span: start: int; end: int                                  # a kept stretch of the job clock
@dataclass
class Cut:
    at: int; angle: str; reason: str; sure: float; zoom: float = 1.0; crop: float | list | None = None          # crop: fill the frame, with this spot of the picture width (0..1) in the middle, or [[seconds from the cut, x, y, zoom], ...]
    check: str = ''; people: list = field(default_factory=list); group: int = -1      # upright only: why a person should look at the crop, x of everybody seen, the same number = the same standing camera
    # this angle from output frame `at` of the part
@dataclass
class Part: name: str; spans: list; cuts: list
@dataclass
class Angle: file_id: str; offset: int; drift: float = 0.0        # its first frame is at `offset`; drift 0.0001 = its clock runs 0.01 % fast
@dataclass
class Sound: file_id: str; offset: int; person: str = ''; drift: float = 0.0; level: float = 1.0
@dataclass
class Edit:
    rate: tuple
    size: tuple
    parts: list
    angles: list
    source_sound: list
    gains: list = field(default_factory=list)                    # [clock frame, sound index or -1 for all]: which microphone is open from there

    def save(self, path): write_json(path, asdict(self))
    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text(encoding='utf-8'))
        return cls(tuple(d['rate']), tuple(d['size']), [Part(p['name'], [Span(**s) for s in p['spans']], [Cut(**c) for c in p['cuts']]) for p in d['parts']],
                   [Angle(**a) for a in d['angles']], [Sound(**s) for s in d['source_sound']], d.get('gains', []))
    def angle(self, id): return next((a for a in self.angles if a.file_id == id), None)

@dataclass
class Piece: at: int; path: Path; start: int; length: int; index: int = 0     # start = frame in the file, counted in the job's rate

CLOSED = .18                                                    # a closed microphone is turned down 15 dB, not muted

def keys(crop): return crop if isinstance(crop, list) else [[0.0, crop, .5, 1.0]]
def spot(crop, t):
    """(x, y, zoom) of a crop, t seconds after the cut"""
    K = keys(crop); b = next((i for i, k in enumerate(K) if k[0] > t), len(K))
    if b in (0, len(K)): return tuple(K[min(b, len(K) - 1)][1:])
    p, q = K[b - 1], K[b]; f = (t - p[0]) / (q[0] - p[0]); return tuple(u + (v - u) * f for u, v in zip(p[1:], q[1:]))

def length(part): return sum(s.end - s.start for s in part.spans)

def clock_ranges(part, a, b):
    """output frames a..b of a part -> [(output frame, clock start, clock end)]"""
    out, pos = [], 0
    for s in part.spans:
        x, y = max(a, pos), min(b, pos + s.end - s.start)
        if x < y: out.append((x, s.start + x - pos, s.start + y - pos))
        pos += s.end - s.start
    return out

def lengths(e, job, src):
    """length of each file of a recording, in job frames"""
    r = Fraction(*e.rate); return [int(m.seconds * r) if m.frames else int(m.seconds * r) for m in job.file(src.file_id).media]

def bounds(e, job, src):
    """where this recording lies on the job clock"""
    return src.offset, src.offset + int(sum(lengths(e, job, src)) / (1 + src.drift))

def pieces(e, job, src, start, end):
    """clock start..end -> pieces of real files. Used by the renderer AND the project writer, so they cannot disagree."""
    f = job.file(src.file_id); where = lambda t: round((t - src.offset) * (1 + src.drift)); out, first, r = [], Fraction(0), Fraction(*e.rate)
    edges, t = [start], start
    while where(end) - end != where(t) - t:                     # drift: a new piece each time a whole frame has built up
        lo, hi = t, end
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if where(mid) - mid == where(t) - t else (lo, mid)
        t = hi; edges.append(t)
    edges.append(end)
    for i, (p, m) in enumerate(zip(f.paths, f.media)):
        a = round(first * r); n = int(m.seconds * r); first += m.seconds
        for x, y in zip(edges, edges[1:]):
            s = where(x); lo, hi = max(s, a), min(s + y - x, a + n)
            if lo < hi: out.append(Piece(x - start + lo - s, p, lo - a, hi - lo, i))
    return sorted(out, key=lambda p: p.at)

def open_mics(e, index, start, end):
    """clock start..end -> [(start, end, open?)] for one microphone"""
    marks = [(t, i) for t, i in e.gains if t < end] or [(start, -1)]; out = []
    for (t, i), nxt in zip(marks, [t for t, _ in marks[1:]] + [end]):
        a, b = max(t, start), min(nxt, end)
        if out and a > start or not out: a = start if not out and nxt > start else a
        if a >= b: continue
        on = i in (-1, index)
        if out and out[-1][2] == on: out[-1] = (out[-1][0], b, on)
        else: out.append((a, b, on))
    return out

def validate(e, job):
    bad = []
    for p in e.parts:
        n = length(p)
        for a, b in zip(p.spans, p.spans[1:]):
            if b.start < a.start: bad.append(f'{p.name}: spans are out of order')
            elif b.start < a.end: bad.append(f'{p.name}: spans overlap')
        if any(s.end <= s.start for s in p.spans) or not p.spans: bad.append(f'{p.name}: an empty span')
        if not p.cuts or p.cuts[0].at != 0: bad.append(f'{p.name}: the first cut is not at the start')
        if any(b.at <= a.at for a, b in zip(p.cuts, p.cuts[1:])): bad.append(f'{p.name}: cuts are out of order')
        for c, nxt in zip(p.cuts, [c.at for c in p.cuts[1:]] + [n]):
            if not 0 <= c.at < n: bad.append(f'{p.name}: a cut is outside the part'); continue
            src = e.angle(c.angle)
            if not src or not job.file(c.angle): bad.append(f'{p.name}: unknown angle {c.angle}'); continue
            got = sum(x.length for _, a, b in clock_ranges(p, c.at, nxt) for x in pieces(e, job, src, a, b))
            if got < nxt - c.at: bad.append(f'{p.name}: no picture from {job.file(c.angle).label or c.angle} for {nxt - c.at - got} frames after {c.at}')
    return bad

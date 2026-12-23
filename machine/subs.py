"""Subtitles of a finished part: made from the words, edited on the pages, written as .srt. Words between *stars* are bleeped."""
import json, re
from difflib import SequenceMatcher
import numpy as np
from . import edit, media, words
from .edit import Edit
from .jobs import write_json
from .render import encoder, remove
from .rules import fps
from .runner import Problem
STAR = re.compile(r'\*([^*]+)\*'); TOKEN = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*"); PAD = .06          # a bleep starts this much before the word and ends as much after it
# Beginnings of words, or whole words with \b behind them. Only strong ones: a wrong flag costs a look, so mild words are left out.
SWEAR = re.compile(r'''
  kurv | \w*bas+z(?!us|ur|a[lm]|k(?:\b|o|f|u|i)) | fas+z(?!om[aá]?ny) | \w*fasz(?:om|od|a|ság|kalap|fej|szop)?\b | \w*geci | p[iu]cs[aá] | pin[aá](?:k|t|d|m|ja|j[aá]t|ban|ba|s)?\b | segg | \w*szar(?!v|k|d[ií]n|u|of) | \w*fos(?:ik|ni|ás|ol|t|sal|ok|ós)?\b | buzi | köcsög | ribanc | szop(?:ni|ás|d|ja|j|tam|sz|jon|jál|ik|at)\b | (?:el|be|szét|meg|le|fel)k[uú]r(?:ni|t|ta|tam|tad|ás|ja|od)?\b | csöcs
  | \w*fuck | (?:bull|horse|dip)?shit(?!ak|t[ai]) | bitch | \w*ass(?:hole|holes)\b | bastard | cunt | dick(?:s|head|heads)?\b | puss(?:y|ies)\b | cock(?:s|sucker|suckers)?\b | slut | whore | twat | wank | pricks?\b | (?:god)?damn
''', re.I | re.X)

def path(work, i): return work / f'subtitles_{i:02d}.json'
def srt_path(dir, i): return dir / 'subtitles' / f'part_{i:02d}.srt'

def stamp(s): ms = round(s * 1000); return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'
def two_rows(t, chars=42):
    if len(t) <= chars: return t
    cut = min((i for i, c in enumerate(t) if c == ' '), key=lambda i: abs(i - len(t) / 2), default=None); return t if cut is None else t[:cut] + '\n' + t[cut + 1:]

def make(ws, r, end):
    """[[start, end, text]] in seconds, from the words of a part"""
    L = words.lines(ws, r); out = []
    for i, g in enumerate(L):
        stop = min(max(g[-1].end, g[0].start + round(r)), L[i + 1][0].start if i + 1 < len(L) else end); out.append([round(g[0].start / r, 3), round(max(stop, g[0].start + 1) / r, 3), two_rows(' '.join(w.text.replace('*', '') for w in g))])
    return out

def shown(text): return STAR.sub(lambda m: re.sub(r'\w+', lambda w: w[0][0] + '*' * (len(w[0]) - 1), m[1]), text)
def write_srt(p, lines):
    out = [f'{stamp(a)} --> {stamp(b)}\n' + '\n'.join(x.strip() for x in shown(t).splitlines() if x.strip()) + '\n' for a, b, t in lines if t.strip()]
    p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix('.partial'); tmp.write_text('\n'.join(f'{i + 1}\n{x}' for i, x in enumerate(out)), encoding='utf-8-sig'); tmp.replace(p)             # the mark at the start keeps ő and ű right in Windows programs

def clean(lines):
    """what the pages send, made safe: numbers in order, never two at once"""
    out = []
    for a, b, t in sorted(((float(a), float(b), str(t).replace('\r', '')[:2000]) for a, b, t in lines), key=lambda l: l[0]):
        if not (np.isfinite(a) and np.isfinite(b)): raise ValueError('time')
        a = max(0., a)
        if out and out[-1][1] > a: out[-1][1] = max(out[-1][0], a)
        out.append([round(a, 3), round(max(b, a + .04), 3), t])
    return out
def save(work, dir, i, lines): write_json(path(work, i), lines); write_srt(srt_path(dir, i), lines)
def load(work, i): return json.loads(path(work, i).read_text(encoding='utf-8')) if path(work, i).exists() else []

def part_words(work, dir, i):
    """[(start, end, text)] in seconds, as they were spoken; empty when no speech model was used"""
    e = Edit.load(dir / 'edit.json'); r = fps(e); p = e.parts[i - 1]; f = work / 'words.json'; return [(w.start / r, w.end / r, w.text) for w in (words.on_screen(p, words.load(f)) if f.exists() else [])], r, edit.length(p)
def fresh(work, dir, i):
    e = Edit.load(dir / 'edit.json'); p = e.parts[i - 1]; return make(words.on_screen(p, words.load(work / 'words.json')), fps(e), edit.length(p))

plain = lambda s: ''.join(TOKEN.findall(s)).casefold()
def times(line, spoken):
    """[(start, end)] for each word of an edited line. Words that were typed in get their share of the gap they stand in."""
    a, b, text = line; toks = [m for m in TOKEN.finditer(text)]; near = [w for w in spoken if a - .3 <= (w[0] + w[1]) / 2 <= b + .3 and plain(w[2])]; got = [None] * len(toks)
    for i, j, n in SequenceMatcher(None, [plain(m[0]) for m in toks], [plain(w[2]) for w in near], False).get_matching_blocks():
        for k in range(n): got[i + k] = near[j + k][:2]
    i = 0
    while i < len(got):
        if got[i]: i += 1; continue
        j = i
        while j < len(got) and not got[j]: j += 1
        lo = got[i - 1][1] if i else min(a, got[j][0] if j < len(got) else a); hi = got[j][0] if j < len(got) else max(b, lo); inside = [w for w in near if w[0] >= lo - .01 and w[1] <= hi + .01]
        if inside: lo, hi = inside[0][0], inside[-1][1]                               # the word that was misheard sits right here
        size = [len(m[0]) for m in toks[i:j]]; t = lo
        for k, n in enumerate(size): got[i + k] = (t, t + (hi - lo) * n / sum(size)); t = got[i + k][1]
        i = j
    return toks, got

def marks(lines, spoken):
    """every swear word and every word between stars: where it is in the text and when it is heard"""
    out = []; at = 0
    for n, l in enumerate(lines):
        if '*' not in l[2] and not SWEAR.search(l[2]): continue
        stars = [m.span() for m in STAR.finditer(l[2])]; toks, when = times(l, spoken)
        for m, (a, b) in zip(toks, when):
            on = any(x < m.start() and m.end() < y for x, y in stars)
            if on or SWEAR.match(m[0]): out.append(dict(line=n, at=m.start(), to=m.end(), text=m[0], start=round(max(0, a - PAD), 3), end=round(b + PAD, 3), bleep=on))
    return out

def bleep(raw, ranges, rate=48000):
    """puts a tone over these seconds of a stereo 16 bit sound file"""
    if not ranges: return
    x = np.memmap(raw, np.int16, 'r+').reshape(-1, 2); ramp = np.linspace(0, 1, rate // 250)
    for a, b in ranges:
        i, k = int(a * rate), min(int(b * rate), len(x)); n = k - i
        if n < 2 * len(ramp): continue
        g = np.ones(n); g[:len(ramp)] = ramp; g[-len(ramp):] = ramp[::-1]; tone = .11 * 32767 * np.sin(2 * np.pi * 1000 * np.arange(n) / rate); x[i:k] = (x[i:k] * (1 - g)[:, None] + (tone * g)[:, None]).astype(np.int16)
    x.flush()

def can_burn():
    import subprocess
    return b' subtitles ' in subprocess.run([media.tool('ffmpeg'), '-hide_banner', '-filters'], capture_output=True, stdin=subprocess.DEVNULL, **media.FLAGS).stdout

def finish(c, burn):
    """the videos once more, with the bleeps and, if asked, the subtitles in the picture"""
    if burn and not can_burn(): raise Problem('This ffmpeg cannot write subtitles into the picture: it was built without libass. The README names one that can.')
    e = Edit.load(c.version_dir / 'edit.json'); real = c.progress
    for i, p in enumerate(e.parts, 1):
        c.progress = lambda x, i=i: real((i - 1 + x) / len(e.parts)); lines = load(c.work_dir, i); spoken, r, n = part_words(c.work_dir, c.version_dir, i); src = c.version_dir / 'parts' / f'part_{i:02d}.mp4'; raw = c.work_dir / 'bleep.s16'; text = c.work_dir / 'burn.srt'
        try:
            c.run([media.tool('ffmpeg'), '-v', 'error', '-y', '-i', src, '-map', '0:a:0', '-ar', 48000, '-ac', 2, '-f', 's16le', raw]); bleep(raw, [(m['start'], m['end']) for m in marks(lines, spoken) if m['bleep']]); c.progress(.1); write_srt(text, lines); w, h = e.size
            look = f"subtitles=burn.srt:force_style='FontName=Arial,FontSize={16 if w >= h else 9},Outline=1,Shadow=0,MarginV={18 if w >= h else 40}'"
            with c.whole(c.version_dir / 'final' / f'part_{i:02d}.mp4') as tmp:
                with open(c.work_dir / 'finish.txt', 'w+b') as log:
                    q = c.popen([media.tool('ffmpeg'), '-v', 'error', '-y', '-i', src.resolve(), '-f', 's16le', '-ar', 48000, '-ac', 2, '-i', raw.resolve(), '-map', '0:v:0', '-map', '1:a:0', *(['-vf', look, *encoder(), '-pix_fmt', 'yuv420p'] if burn and text.stat().st_size > 3 else ['-c:v', 'copy']), '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', '-progress', 'pipe:1', '-nostats', tmp.resolve()], stdout=-1, stderr=log, cwd=c.work_dir)
                    for l in q.stdout:
                        m = re.match(rb'out_time_us=(\d+)', l)
                        if m: c.progress(.1 + .9 * min(1, int(m[1]) / 1e6 / (n / r)))
                    q.stdout.close(); q.wait(); log.seek(0); c.done(q, log.read())
        finally: remove(raw); remove(text)

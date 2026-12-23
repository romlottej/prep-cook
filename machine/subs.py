"""Subtitles of a finished part: made from the words, edited on the pages, written as .srt. Words between *stars* are bleeped."""
import bisect, json, re, shutil, wave
from difflib import SequenceMatcher
from pathlib import Path
import numpy as np
from . import edit, media, render, words
from .edit import Edit
from .jobs import write_json
from .render import encoder, remove
from .rules import fps
from .runner import Problem
STAR = re.compile(r'\*([^*]+)\*'); TOKEN = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*"); PAD = .06; FONTS = Path(__file__).parent / 'data'; FONT = 'Montserrat SemiBold'          # a bleep starts this much before the word and ends as much after it
# Beginnings of words, or whole words with \b behind them. Only strong ones: a wrong flag costs a look, so mild words are left out.
SWEAR = re.compile(r'''
  kurv | \w*bas+z(?!us|ur|a[lm]|k(?:\b|o|f|u|i)) | fas+z(?!om[aá]?ny) | \w*fasz(?:om|od|a|ság|kalap|fej|szop)?\b | \w*geci | p[iu]cs[aá] | pin[aá](?:k|t|d|m|ja|j[aá]t|ban|ba|s)?\b | segg | \w*szar(?!v|k|d[ií]n|u|of) | \w*fos(?:ik|ni|ás|ol|t|sal|ok|ós)?\b | buzi | köcsög | ribanc | szop(?:ni|ás|d|ja|j|tam|sz|jon|jál|ik|at)\b | (?:el|be|szét|meg|le|fel)k[uú]r(?:ni|t|ta|tam|tad|ás|ja|od)?\b | csöcs
  | \w*fuck | (?:bull|horse|dip)?shit(?!ak|t[ai]) | bitch | \w*ass(?:hole|holes)\b | bastard | cunt | dick(?:s|head|heads)?\b | puss(?:y|ies)\b | cock(?:s|sucker|suckers)?\b | slut | whore | twat | wank | pricks?\b | (?:god)?damn
''', re.I | re.X)

def path(work, i): return work / f'subtitles_{i:02d}.json'
SHORT = 100                                                             # numbers from 101 on are the shorts, below are the parts
def name(i): return f'short_{i - SHORT:02d}' if i > SHORT else f'part_{i:02d}'
def srt_path(dir, i): return dir / 'subtitles' / f'{name(i)}.srt'
def source(work, dir, i): return work / f'clean_{i - SHORT:02d}.mp4' if i > SHORT else dir / 'parts' / f'{name(i)}.mp4'      # the video without captions
def place(work, dir, i): e = Edit.load(work / 'shorts.json' if i > SHORT else dir / 'edit.json'); return e, e.parts[i % SHORT - 1]
def every(work, dir): return [*range(1, len(Edit.load(dir / 'edit.json').parts) + 1), *(range(SHORT + 1, SHORT + 1 + len(Edit.load(work / 'shorts.json').parts)) if (work / 'shorts.json').exists() else ())]

def stamp(s): ms = round(s * 1000); return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'
def two_rows(t, chars=42):
    if len(t) <= chars: return t
    cut = min((i for i, c in enumerate(t) if c == ' '), key=lambda i: abs(i - len(t) / 2), default=None); return t if cut is None else t[:cut] + '\n' + t[cut + 1:]

def make(ws, r, end):
    """[[start, end, text]] in seconds, from the words of a part"""
    L = words.lines(ws, r); out = []
    for i, g in enumerate(L):
        stop = min(max(g[-1].end, g[0].start + round(r)), L[i + 1][0].start if i + 1 < len(L) else end); out.append([round(g[0].start / r, 3), round(max(stop, g[0].start + 1) / r, 3), two_rows(' '.join(w.text if STAR.fullmatch(w.text) else w.text.replace('*', '') for w in g))])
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
    e, p = place(work, dir, i); r = fps(e); f = work / 'words.json'; return [(w.start / r, w.end / r, w.text) for w in (words.on_screen(p, words.load(f)) if f.exists() else [])], r, edit.length(p)
def fresh(work, dir, i, said=None):
    e, p = place(work, dir, i); return make(words.on_screen(p, words.load(work / 'words.json') if said is None else said), fps(e), edit.length(p))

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

def chunks(line, spoken):
    """an edited line as [start, end, text] for each word; bleeped words keep their stars"""
    toks, when = times(line, spoken); stars = [m.span() for m in STAR.finditer(line[2])]; out = []
    for m in re.finditer(r'\S+', line[2]):
        mine = [(w, any(x < t.start() and t.end() < y for x, y in stars)) for t, w in zip(toks, when) if m.start() <= t.start() < m.end()]; text = m[0].replace('*', '')
        if mine: out.append([mine[0][0][0], mine[-1][0][1], f'*{text}*' if any(on for _, on in mine) else text])
        elif out and text: out[-1][2] += ' ' + text
    return out

def touched(work): return sorted({int(p.stem.split('_')[1]) for k in ('touched', 'kept') for p in work.glob(k + '_*')})
def before(job, work):
    """work folder and package of the newest earlier version in which a person corrected subtitles; the clock must still be the same"""
    n = int(work.name[1:]); old = next((w for w in sorted(work.parent.glob('v*'), key=lambda p: -int(p.name[1:])) if int(w.name[1:]) < n and any(i <= SHORT for i in touched(w))), None)
    if not old: return None
    d = job.versions_dir / old.name; same = lambda f: (old / f).read_bytes() == (work / f).read_bytes(); return (old, d, (d / 'edit.json').exists() and same('sync.json'))
def said(job, work):
    """what was spoken, with everything a person corrected in an earlier version"""
    f = work / 'words.json'; W = raw = words.load(f) if f.exists() else []; b = before(job, work)
    if not b or not b[2]: return W
    starts = [w.start for w in raw]; new = []
    for i in (i for i in touched(b[0]) if i <= SHORT):
        spoken, r, n = part_words(b[0], b[1], i); _, p = place(b[0], b[1], i); W = [w for w in W if not any(s.start <= (w.start + w.end) / 2 < s.end for s in p.spans)]
        for l in load(b[0], i):
            for a, z, t in chunks(l, spoken):
                a, z = (min(max(0, round(x * r)), n - 1) for x in (a, z)); _, x, _ = edit.clock_ranges(p, a, a + 1)[0]; stop = next(s.end for s in p.spans if s.start <= x < s.end); k = bisect.bisect(starts, x) - 1
                new.append(words.Word(x, max(x + 1, min(x + z - a, stop)), t, raw[k].who if k >= 0 else -1))
    W = sorted(W + new, key=lambda w: w.start)
    for a, z in zip(W, W[1:]): a.end = max(a.start + 1, min(a.end, z.start))
    return W
def first(c):
    """the subtitles of a new version. A part with the same cut keeps its lines as they were; else only the corrected words are kept."""
    b = before(c.job, c.work_dir); W = said(c.job, c.work_dir); old = {i: place(b[0], b[1], i)[1].spans for i in touched(b[0]) if i <= SHORT} if b and b[2] else {}
    if b and not b[2]: c.problem('Your corrected subtitles were not taken over', f'The footage was changed since version {b[0].name[1:]}. They are still there.')
    for i in range(1, len(Edit.load(c.version_dir / 'edit.json').parts) + 1):
        same = next((k for k, s in old.items() if s == place(c.work_dir, c.version_dir, i)[1].spans), None); save(c.work_dir, c.version_dir, i, load(b[0], same) if same else fresh(c.work_dir, c.version_dir, i, W))
        if old: (c.work_dir / f'kept_{i:02d}').touch()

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

def look(c, i, e, lines, spoken, burn):
    """picture filter for the subtitles of a part, or the big captions of a short; None when there is nothing to write"""
    from . import shorts
    if not any(l[2].strip() for l in lines) or not (c.job.order['caps'] if i > SHORT else burn): return None
    (c.work_dir / 'fonts').mkdir(exist_ok=True); [shutil.copy(f, c.work_dir / 'fonts') for f in FONTS.glob('*.?tf')]; w, h = e.size; r = fps(e)
    if i > SHORT: shorts.ass(c.work_dir / 'captions.ass', [words.Word(round(a * r), round(b * r), shown(t), -1) for l in lines for a, b, t in chunks(l, spoken)], r, edit.length(place(c.work_dir, c.version_dir, i)[1]), e.size); return 'ass=captions.ass:fontsdir=fonts'
    write_srt(c.work_dir / 'burn.srt', lines); return f"subtitles=burn.srt:fontsdir=fonts:force_style='FontName={FONT},FontSize={15 if w >= h else 9},Outline=1,Shadow=0,MarginV={18 if w >= h else 40}'"

def dress(c, i, out, burn=True):
    """one video with its bleeps and its subtitles"""
    lines = load(c.work_dir, i); spoken, r, n = part_words(c.work_dir, c.version_dir, i); e, _ = place(c.work_dir, c.version_dir, i); src = source(c.work_dir, c.version_dir, i); raw = c.work_dir / 'bleep.s16'; real = c.progress
    try:
        c.run([media.tool('ffmpeg'), '-v', 'error', '-y', '-i', src, '-map', '0:a:0', '-ar', 48000, '-ac', 2, '-f', 's16le', raw]); bleep(raw, [(m['start'], m['end']) for m in marks(lines, spoken) if m['bleep']]); real(.1); vf = look(c, i, e, lines, spoken, burn)
        with c.whole(out) as tmp:
            with open(c.work_dir / 'finish.txt', 'w+b') as log:
                q = c.popen([media.tool('ffmpeg'), '-v', 'error', '-y', '-i', src.resolve(), '-f', 's16le', '-ar', 48000, '-ac', 2, '-i', raw.resolve(), '-map', '0:v:0', '-map', '1:a:0', *(['-vf', vf, *encoder(), '-pix_fmt', 'yuv420p'] if vf else ['-c:v', 'copy']), '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', '-progress', 'pipe:1', '-nostats', tmp.resolve()], stdout=-1, stderr=log, cwd=c.work_dir)
                for l in q.stdout:
                    m = re.match(rb'out_time_us=(\d+)', l)
                    if m: real(.1 + .9 * min(1, int(m[1]) / 1e6 / (n / r)))
                q.stdout.close(); q.wait(); log.seek(0); c.done(q, log.read())
    finally: remove(raw); remove(c.work_dir / 'burn.srt')

def finish(c, burn):
    """all videos once more, with the bleeps and, if asked, the subtitles in the picture"""
    ids = every(c.work_dir, c.version_dir); real = c.progress
    if not can_burn() and (burn or len(ids) > ids.index(max(i for i in ids if i <= SHORT)) + 1 and c.job.order['caps']): raise Problem('This ffmpeg cannot write subtitles into the picture: it was built without libass. The README names one that can.')
    for k, i in enumerate(ids):
        c.progress = lambda x, k=k: real((k + x) / len(ids)); moved = c.work_dir / f'cropped_{i}'
        if moved.exists(): render.part(place(c.work_dir, c.version_dir, i)[0], c.job, i - SHORT - 1, source(c.work_dir, c.version_dir, i), c); moved.unlink()          # a person moved a crop
        dress(c, i, c.version_dir / 'final' / f'{name(i)}.mp4', burn)
    c.progress = real

def bleeps(c):
    """{number of the video: [(first frame, last frame)]}, and a sound file with the tone, for the project"""
    out = {}
    for i in every(c.work_dir, c.version_dir):
        spoken, r, n = part_words(c.work_dir, c.version_dir, i); R = []
        for m in sorted((m for m in marks(load(c.work_dir, i), spoken) if m['bleep']), key=lambda m: m['start']):
            a, b = max(0, int(m['start'] * r)), min(n, int(m['end'] * r) + 1)
            if R and a <= R[-1][1]: R[-1] = (R[-1][0], max(b, R[-1][1]))
            elif a < b: R.append((a, b))
        if R: out[i] = R
    p = c.version_dir / 'final' / 'bleep.wav'
    if out:
        s = max(b - a for R in out.values() for a, b in R) / r + 2; p.parent.mkdir(exist_ok=True)
        with wave.open(str(p), 'wb') as f: f.setparams((1, 2, 48000, 0, 'NONE', '')); f.writeframes((.11 * 32767 * np.sin(2 * np.pi * 1000 * np.arange(int(s * 48000)) / 48000)).astype('<i2').tobytes())
    return out, p

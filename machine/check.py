"""Watches the finished videos once more and compares them with the cut list."""
import re, subprocess
from dataclasses import dataclass
from fractions import Fraction
from . import edit, media, xmeml
from .media import FLAGS, tool

@dataclass
class Finding: level: str; part: str; at: float; text: str               # level: fail or look; at = seconds in the part

def scan(path, ctx=None):
    cmd = [tool('ffmpeg'), '-hide_banner', '-nostats', '-i', str(path), '-vf', 'scale=320:-2,blackdetect=d=1:pix_th=0.08', '-af', 'silencedetect=n=-50dB:d=3', '-f', 'null', '-']
    err = ctx.run(cmd)[1] if ctx else subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, **FLAGS).stderr
    t = err.decode('utf-8', 'replace'); return [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+).*?black_duration:([\d.]+)', t)], [(max(0., float(a)), float(b)) for a, b in re.findall(r'silence_start: (-?[\d.]+).*?silence_duration: ([\d.]+)', t, re.S)]

def video(dir, i): return dir / 'parts' / f'part_{i + 1:02d}.mp4'

def version(dir, e, job, ctx=None, video=video):
    out = []
    for i, p in enumerate(e.parts):
        f = video(dir, i); want = edit.length(p)
        try: m = media.probe(f)
        except media.Unreadable: out.append(Finding('fail', p.name, 0, 'The video is missing or damaged')); continue
        if m.frames != want: out.append(Finding('fail', p.name, 0, f'The length is wrong: {m.frames} pictures, the project has {want}'))
        black, silence = scan(f, ctx)
        out += [Finding('look', p.name, a, f'The picture is black for {d:.0f} seconds') for a, d in black] + [Finding('look', p.name, a, f'There is no sound for {d:.0f} seconds') for a, d in silence]
        if ctx: ctx.progress((i + 1) / len(e.parts))
    for x in ('premiere.xml', 'edius.xml') if video is globals()['video'] else ():
        if (dir / x).exists(): out += [Finding('fail', x, 0, t) for t in xmeml.validate(dir / x)]
    return out

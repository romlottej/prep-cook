"""edit.json -> mp4. One encoder is fed picture by picture, so the length is exact and there are no seams."""
import json, subprocess, wave
from fractions import Fraction
import numpy as np
from . import edit
from .media import FLAGS, tool
from .runner import remove
SR, LUFS, PEAK = 48000, -14.0, -2.0         # the peak leaves room for what AAC adds
_encoder = _hdr = None

def encoder():
    """the graphics card if a test picture really works, else the processor"""
    global _encoder
    if _encoder is None:
        nv = ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', '19', '-b:v', '0']
        r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=s=640x360:d=0.2', *nv, '-f', 'null', '-'], capture_output=True, stdin=subprocess.DEVNULL, **FLAGS)
        _encoder = nv if r.returncode == 0 else ['-c:v', 'libx264', '-preset', 'fast', '-crf', '18']
    return _encoder

HDR = ',zscale=transfer=linear:npl=203,format=gbrpf32le,zscale=primaries=bt709,tonemap=mobius:desat=0,zscale=transfer=bt709:matrix=bt709:range=tv'      # to normal colours, else it looks grey
def hdr_works():
    """not every ffmpeg was built with the filters for it"""
    global _hdr
    if _hdr is None:
        o = subprocess.run([tool('ffmpeg'), '-hide_banner', '-filters'], capture_output=True, stdin=subprocess.DEVNULL, **FLAGS).stdout; _hdr = b' zscale ' in o and b' tonemap ' in o
    return _hdr

def piece_sound(piece, rate, ctx):
    """exactly the samples of this piece, mono"""
    n = sample(piece.start + piece.length, rate) - sample(piece.start, rate)
    out, _ = ctx.run([tool('ffmpeg'), '-v', 'error', '-ss', f'{sample(piece.start, rate) / SR:.6f}', '-i', piece.path, '-map', '0:a:0', '-t', f'{n / SR + .1:.6f}', '-ac', '1', '-ar', SR, '-f', 'f32le', '-'])
    x = np.frombuffer(out[:len(out) // 4 * 4], np.float32)[:n]; return np.pad(x, (0, n - len(x)))
def sample(frame, rate): return int(Fraction(frame) * SR * rate[1] / rate[0])

def mix(e, job, part, path, ctx, share):
    """all microphones of a part into one wav"""
    total = edit.length(part); step = 60 * round(Fraction(*e.rate)); fade = np.linspace(0, 1, 240, dtype=np.float32)
    with wave.open(str(path), 'wb') as w:
        w.setparams((1, 4, SR, 0, 'NONE', ''))
        for at, a, b in edit.clock_ranges(part, 0, total):
            for x in range(a, b, step):
                y = min(x + step, b); base = sample(at + x - a, e.rate); out = np.zeros(sample(at + y - a, e.rate) - base, np.float32)
                for i, s in enumerate(e.source_sound):
                    gain = np.zeros(len(out), np.float32); marks, lv = [], []
                    for p, q, on in edit.open_mics(e, i, x, y):
                        l = s.level * (1 if on else edit.CLOSED)
                        if lv: marks += [sample(at + p - a, e.rate) - base - 700, sample(at + p - a, e.rate) - base + 700]; lv += [lv[-1], l]
                        else: marks, lv = [0], [l]
                    gain = np.interp(np.arange(len(out)), marks, lv).astype(np.float32)
                    for p in edit.pieces(e, job, s, x, y):
                        o = sample(at + x - a + p.at, e.rate) - base; d = piece_sound(p, e.rate, ctx)[:len(out) - o]; out[o:o + len(d)] += d * gain[o:o + len(d)]
                if x == a: out[:240] *= fade[:len(out[:240])]              # no click where something was taken out
                if y == b: out[-240:] *= fade[::-1][-len(out[-240:]):]
                w.writeframes((np.clip(out / 4, -1, 1) * 2147483000).astype('<i4').tobytes())     # / 4 keeps loud sums whole
                ctx.progress(share * (at + y - a) / total)

def loudness(path, ctx):
    """how much to turn it up, so that it lands on -14 LUFS after the limiter"""
    gain = 12.04                                                           # takes back the / 4
    def measure(g):
        _, err = ctx.run([tool('ffmpeg'), '-hide_banner', '-nostats', '-i', path, '-af', limiter(g) + ',loudnorm=print_format=json', '-f', 'null', '-'])
        t = err.decode('utf-8', 'replace'); return float(json.loads(t[t.rindex('{'):t.rindex('}') + 1])['input_i'])
    for _ in range(4):
        i = measure(gain)
        if i < -60: return 12.04                                           # nobody speaks: leave it as it is
        if abs(LUFS - i) < .2: break
        gain = min(gain + LUFS - i, 60)
    return gain
def limiter(g): return f'volume={g:.2f}dB,aresample=192000,alimiter=limit={10 ** (PEAK / 20):.4f}:attack=3:release=60:level=0:latency=1,aresample={SR}'

def upright(e, zoom, crop, t):
    """filter: fills the frame around the spot, which may move. t: seconds from the cut to the first picture here"""
    w, h = e.size; K = edit.keys(crop); z = zoom * K[0][3]; now = f'n/{float(Fraction(*e.rate)):.6f}+{t:.4f}'
    line = lambda k: f'{K[0][k]:.6f}' + ''.join(f'{b[k] - a[k]:+.6f}*clip(({now}-{a[0]:.4f})/{max(b[0] - a[0], .001):.4f}\\,0\\,1)' for a, b in zip(K, K[1:]) if abs(b[k] - a[k]) > 1e-6)
    return f',scale={round(w * z / 2) * 2}:{round(h * z / 2) * 2}:force_original_aspect_ratio=increase:flags=bicubic' + (',format=yuv444p' if len(K) > 1 else '') + f',crop={w}:{h}:clip(({line(1)})*iw-{w}/2\\,0\\,iw-{w}):clip(({line(2)})*ih-{h}/2\\,0\\,ih-{h}),setsar=1'      # 444: moves by single pixels
def pictures(piece, m, e, ctx, zoom=1.0, crop=None, t=0.0):
    """raw pictures of one piece at the job's rate"""
    w, h = e.size; rate = Fraction(*e.rate); same = m.rate == tuple(e.rate) and not m.variable_rate
    lead = 0 if same else min(piece.start, round(rate))                   # start a second early, so the picture that is showing is known
    first = Fraction(piece.start - lead) / rate; ss = max(Fraction(0), first - (1 / rate / 2 if same else 0)); shift = float(first - ss)
    vf = f'setpts=PTS-{shift:.6f}/TB,fps={rate}:start_time=0' + (f',trim=start_frame={lead},setpts=PTS-STARTPTS' if lead else '')
    vf += (f',scale={w}:{h}:force_original_aspect_ratio=decrease:flags=bicubic,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1' if crop is None else upright(e, zoom, crop, t)) + (HDR if m.hdr and hdr_works() else '') + (f',scale={round(w * zoom / 2) * 2}:{round(h * zoom / 2) * 2}:flags=bicubic,crop={w}:{h}' if zoom != 1 and crop is None else '') + ',format=yuv420p'
    return ctx.popen([tool('ffmpeg'), '-v', 'error', '-ss', f'{float(ss):.6f}', '-i', piece.path, '-map', '0:v:0', '-vf', vf, '-frames:v', piece.length, '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE, bufsize=0)

def part(e, job, index, out, ctx):
    """makes the video of one part; returns how much the sound was turned up"""
    p = e.parts[index]; total = edit.length(p); w, h = e.size; size = w * h * 3 // 2; wav = ctx.work_dir / f'mix_{index}.wav'; done = lost = 0
    try:
        mix(e, job, p, wav, ctx, .1); gain = loudness(wav, ctx)
        with ctx.whole(out) as tmp:
            with open(ctx.work_dir / 'encoder.txt', 'w+b') as log:
                enc = ctx.popen([tool('ffmpeg'), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{w}x{h}', '-r', str(Fraction(*e.rate)), '-i', '-', '-i', wav.resolve(), '-map', '0:v', '-map', '1:a', '-af', limiter(gain), *encoder(),
                                 '-pix_fmt', 'yuv420p', '-g', round(Fraction(*e.rate)) * 2, '-c:a', 'aac', '-b:a', '256k', '-ac', '2', '-movflags', '+faststart', tmp.resolve()], stdin=subprocess.PIPE, stderr=log, cwd=ctx.work_dir)
                last = bytes([16]) * (w * h) + bytes([128]) * (w * h // 2)
                try:
                    for c, nxt in zip(p.cuts, [c.at for c in p.cuts[1:]] + [total]):
                        for at, a, b in edit.clock_ranges(p, c.at, nxt):
                            for x in edit.pieces(e, job, e.angle(c.angle), a, b):
                                dec = pictures(x, job.file(c.angle).media[x.index], e, ctx, c.zoom, c.crop, (at + x.at - c.at) / float(Fraction(*e.rate)))
                                for _ in range(x.length):
                                    buf = read(dec.stdout, size)
                                    if len(buf) < size: lost += 1
                                    else: last = buf
                                    enc.stdin.write(last); done += 1
                                    if done % 10 == 0: ctx.progress(.1 + .9 * done / total)
                                dec.stdout.close(); dec.wait(); ctx.children_done(dec)
                    enc.stdin.close()
                except (BrokenPipeError, OSError): pass                    # the encoder died: its own message is below
                enc.wait(); log.seek(0); ctx.done(enc, log.read())
        if done != total: raise RuntimeError(f'{done} of {total} pictures')
        if lost > 1: ctx.problem(f'{p.name}: {lost} pictures could not be read', 'The picture before them stands still there. Look at the camera file.')
        return 10 ** ((gain - 12.04) / 20)
    finally: remove(wav)

def read(pipe, n):
    parts = []
    while n:
        b = pipe.read(n)
        if not b: break
        parts.append(b); n -= len(b)
    return parts[0] if len(parts) == 1 else b''.join(parts)

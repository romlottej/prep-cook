"""Test clips whose pictures carry a readable frame number, so a test can prove which frame of which camera is on screen."""
import subprocess, sys, tempfile
from fractions import Fraction
from pathlib import Path
import numpy as np, pytest
sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent), str(Path(__file__).parent / 'ai')]
BITS = 18   # 14 bits frame number, 4 bits camera

def picture(frame, cam, w, h, white=False):
    img = np.full((h, w), 235 if white else 60, np.uint8); bw = w // BITS
    for b in range(BITS): img[h // 4:h // 2, b * bw:(b + 1) * bw] = 220 if ((cam << 14) | frame) >> b & 1 else 20
    return img

def make_clip(path, **k):
    """the same clip is made only once per test run"""
    import hashlib, os, shutil
    path = Path(path); own = k.get('audio') is not None
    if own: return build_clip(path, **k)
    store = Path(tempfile.gettempdir()) / 'clip_store'; store.mkdir(exist_ok=True)
    kept = store / (hashlib.md5(repr(sorted(k.items())).encode()).hexdigest() + path.suffix)
    if not kept.exists():
        mine = store / f'{os.getpid()}_{kept.name}'; build_clip(mine, **k); os.replace(mine, kept)
    shutil.copy(kept, path); return path

def build_clip(path, seconds=4, rate='25', size='640x360', tone=440, cam=0, tc=None, beep=False, vfr=False, audio=None, black=None, video=True, channels=1):
    """audio: float array at 48 kHz instead of the tone. beep: white picture and beep in the first 2 frames of each second."""
    path = Path(path); w, h = map(int, size.split('x')); r = Fraction(rate); n = round(seconds * r); sr = 48000
    t = np.arange(round(seconds * sr)) / sr
    if audio is None: audio = .2 * np.sin(2 * np.pi * tone * t) if not beep else .5 * np.sin(2 * np.pi * 1000 * t) * (t % 1 < .08)
    raw = path.with_suffix('.f32'); np.repeat(audio.astype(np.float32)[:, None], channels, 1).tofile(raw)
    a = ['-f', 'f32le', '-ar', str(sr), '-ac', str(channels), '-i', str(raw)]
    if not video:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *a, str(path)], check=True); raw.unlink(); return path
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', size, '-r', rate, '-i', '-', *a]
    if vfr: cmd += ['-vf', r"select='not(eq(mod(n\,7)\,3))'", '-fps_mode', 'vfr']      # drops every 7th picture, like a phone
    if tc: cmd += ['-timecode', tc]
    p = subprocess.Popen(cmd + ['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '20', '-pix_fmt', 'yuv420p', '-g', '50', '-c:a', 'aac', str(path)], stdin=subprocess.PIPE)
    for i in range(n):
        white = beep and float(i / r % 1) < .08
        img = np.zeros((h, w), np.uint8) if black and black[0] <= i / r < black[1] else picture(i, cam, w, h, white)
        p.stdin.write(img.tobytes())
    p.stdin.close(); assert p.wait() == 0; raw.unlink(); return path

def read_frames(path, w=640, h=360):
    """[(camera, frame)] for every picture of a video"""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vf', f'scale={w}:{h}', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout
    v = np.frombuffer(raw, np.uint8).reshape(-1, h, w); bw = w // BITS; out = []
    for f in v:
        code = sum(1 << b for b in range(BITS) if f[h // 4 + 20:h // 2 - 20, b * bw + bw // 3:(b + 1) * bw - bw // 3].mean() > 120)
        out.append((code >> 14, code & 0x3fff))
    return out

@pytest.fixture
def clip(tmp_path):
    d = tmp_path / 'footage'; d.mkdir(exist_ok=True)
    return lambda name, **k: make_clip(d / name, **k)

@pytest.fixture
def job(tmp_path):
    from machine import jobs
    return jobs.create(tmp_path / 'jobs', 'Bor & pince')

@pytest.fixture
def ctx(job):
    from machine.runner import Context, Runner, Step
    r = Runner(job, [Step('test', '', None)], 'v1'); r.version_dir.mkdir(parents=True); r.work_dir.mkdir(parents=True); return Context(r)

def sound(path, sr=48000):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)

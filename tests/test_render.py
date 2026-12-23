import subprocess, time
import numpy as np, pytest
from conftest import read_frames, sound
from machine import edit, media, render
from machine.edit import Angle, Cut, Edit, Part, Sound, Span
from machine.runner import Runner, Step
from test_runner import wait

def test_right_frame_everywhere(job, clip, ctx, tmp_path):
    a, b = job.add([clip('camA.mp4', seconds=20, cam=1), clip('camB.mp4', seconds=20, cam=2)])
    e = Edit((25, 1), (640, 360), [Part('P', [Span(20, 120), Span(150, 300)], [Cut(0, a.id, '', 1), Cut(80, b.id, '', 1), Cut(200, a.id, '', 1)])], [Angle(a.id, 0), Angle(b.id, 7)], [Sound(a.id, 0)])
    render.part(e, job, 0, tmp_path / 'o.mp4', ctx)
    want = [(1, 20 + f) for f in range(80)] + [(2, 93 + f) for f in range(20)] + [(2, 143 + f) for f in range(100)] + [(1, 250 + f) for f in range(50)]
    assert read_frames(tmp_path / 'o.mp4') == want                                    # every single picture, so length too

def test_split_recording_has_no_gap(job, clip, ctx, tmp_path):
    f, = job.add([clip('C1.mp4', tc='10:00:00:00', cam=1), clip('C2.mp4', tc='10:00:04:00', cam=2)])
    render.part(Edit((25, 1), (640, 360), [Part('P', [Span(90, 110)], [Cut(0, f.id, '', 1)])], [Angle(f.id, 0)], [Sound(f.id, 0)]), job, 0, tmp_path / 'o.mp4', ctx)
    assert read_frames(tmp_path / 'o.mp4') == [(1, i) for i in range(90, 100)] + [(2, i) for i in range(10)]

@pytest.mark.parametrize('other', [dict(rate='30000/1001'), dict(vfr=True), dict(rate='50')])
def test_sound_stays_with_picture(job, clip, ctx, tmp_path, other):
    a, b = job.add([clip('camA.mp4', seconds=20, beep=True), clip('camB.mp4', seconds=20, beep=True, **other)]); job.files[0].media[0]
    e = Edit((25, 1), (640, 360), [Part('P', [Span(10, 490)], [Cut(0, b.id, '', 1)])], [Angle(a.id, 0), Angle(b.id, 0)], [Sound(a.id, 0)])
    render.part(e, job, 0, tmp_path / 'o.mp4', ctx)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(tmp_path / 'o.mp4'), '-vf', 'scale=16:8', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
    light = np.frombuffer(raw, np.uint8).reshape(-1, 128).mean(1) > 130; flash = [i / 25 for i in range(1, len(light)) if light[i] and not light[i - 1]]
    s = np.abs(sound(tmp_path / 'o.mp4')) > .05; on = np.flatnonzero(s); beeps = [on[i] / 48000 for i in range(1, len(on)) if on[i] - on[i - 1] > 24000]
    assert len(light) == 480 and len(flash) >= 18 and len(beeps) >= 18
    for f, b in zip(flash[-5:], beeps[-5:]): assert abs(f - b) <= 1 / 25 + .002, (f, b)

def loud(p):
    out = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(p), '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr.split('Summary:')[1]
    val = lambda k: float(out.split(k)[1].split()[0]); return val('I:'), val('Peak:')

@pytest.mark.parametrize('peaky', [False, True])
def test_loudness(job, clip, ctx, tmp_path, peaky):
    rng = np.random.default_rng(1); t = np.arange(20 * 48000) / 48000
    x = .02 * rng.standard_normal(len(t)) * (1 + np.sin(2 * np.pi * 3 * t))
    if peaky: x[::48000] = .95
    a, m = job.add([clip('camA.mp4', seconds=20), clip('mic_guest.wav', seconds=20, video=False, audio=x)])
    e = Edit((25, 1), (640, 360), [Part('P', [Span(0, 500)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(m.id, 0)])
    level = render.part(e, job, 0, tmp_path / 'o.mp4', ctx); i, peak = loud(tmp_path / 'o.mp4')
    assert -15 <= i <= -13 and peak <= -1 and level > 1

def test_only_the_open_microphone_is_loud(job, clip, ctx, tmp_path):
    a, g, h = job.add([clip('camA.mp4', seconds=8), clip('mic_guest.wav', seconds=8, tone=500, video=False), clip('mic_host.wav', seconds=8, tone=2000, video=False)])
    e = Edit((25, 1), (640, 360), [Part('P', [Span(0, 200)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(g.id, 0), Sound(h.id, 0)], [[0, 0], [100, 1]])
    render.part(e, job, 0, tmp_path / 'o.mp4', ctx); s = sound(tmp_path / 'o.mp4')
    def tone(x, f): return np.abs(np.dot(x, np.exp(-2j * np.pi * f * np.arange(len(x)) / 48000)))
    first, second = s[24000:168000], s[216000:360000]
    assert 4 < tone(first, 500) / tone(first, 2000) < 8 and 4 < tone(second, 2000) / tone(second, 500) < 8

def test_no_half_file_after_stop(job, clip, tmp_path):
    a, = job.add([clip('camA.mp4', seconds=20)]); e = Edit((25, 1), (1920, 1080), [Part('P', [Span(0, 500)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(a.id, 0)])
    r = Runner(job, [Step('Render', '', lambda c: [render.part(e, job, 0, c.version_dir / 'parts' / 'p.mp4', c) for _ in range(20)])], 'v1'); r.start()
    while r.status()['progress'] < .3: time.sleep(.01)
    r.stop(); wait(r, 'stopped')
    assert not list(r.version_dir.rglob('*.partial*')) and not list(r.work_dir.rglob('*.wav'))

def test_zoom_cuts_in_closer(job, clip, ctx, tmp_path):
    a, = job.add([clip('camA.mp4', cam=1)]); e = Edit((25, 1), (640, 360), [Part('P', [Span(0, 20)], [Cut(0, a.id, '', 1), Cut(10, a.id, '', 1, 2.0)])], [Angle(a.id, 0)], [Sound(a.id, 0)])
    render.part(e, job, 0, tmp_path / 'o.mp4', ctx)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(tmp_path / 'o.mp4'), '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout; v = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640)
    band = lambda f: int((np.abs(v[f].astype(int) - 60).max(1) > 30).sum())
    assert len(v) == 20 and 85 <= band(5) <= 95 and band(15) >= 170

def test_hdr_becomes_normal_colours(job, clip, ctx, tmp_path):
    if not render.hdr_works(): pytest.skip('this ffmpeg has no zscale')
    p = clip('camA.mp4', seconds=2, size='320x180'); q = p.with_name('phone.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=0xBFBFBF:s=320x180:r=25:d=2', '-i', p, '-map', '0:v', '-map', '1:a', '-vf', 'format=yuv420p10le,setparams=color_trc=arib-std-b67:color_primaries=bt2020:colorspace=bt2020nc', '-c:v', 'libx264', q], check=True)
    a, = job.add([q]); assert a.media[0].hdr
    render.part(Edit((25, 1), (320, 180), [Part('P', [Span(0, 40)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(a.id, 0)]), job, 0, tmp_path / 'o.mp4', ctx)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', tmp_path / 'o.mp4', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
    assert len(raw) == 40 * 320 * 180 and np.frombuffer(raw, np.uint8).mean() > 200                # 75 % HLG is the white of a page

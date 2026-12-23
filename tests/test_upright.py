"""The upright picture: it moves as planned, the project says the same, and a person has the last word."""
import json, os, subprocess, time
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np, pytest
from machine import crop, edit, models, render, shorts, steps, subs, words, xmeml
from machine.edit import Angle, Cut, Edit, Part, Sound, Span
from test_package import shoot
from test_subs import Speech

def bar(p, at='640', seconds=2, size='1280x720'):
    """a white bar, its middle at x"""
    Path(p).parent.mkdir(exist_ok=True); w, h = size.split('x'); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=black:s={size}:r=25:d={seconds}', '-f', 'lavfi', '-i', f'color=white:s=20x{h}:r=25:d={seconds}', '-f', 'lavfi', '-i', f'sine=440:d={seconds}', '-filter_complex', f"[0][1]overlay=x='{at}-10':y=0:shortest=1", '-map', '2:a', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(p)], check=True); return p
def middles(p, w=270, h=480):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout; return [float(np.flatnonzero(f[h // 2] > 128).mean()) if (f[h // 2] > 128).any() else None for f in np.frombuffer(raw, np.uint8).reshape(-1, h, w)]

def test_the_moving_crop_follows_in_the_video_and_in_the_project(job, ctx, tmp_path):
    p = bar(tmp_path / 'footage' / 'c.mp4', '320+320*t'); job.add([p]); K = [[0, .25, .5, 1.2], [1, .5, .5, 1.2], [1.96, .74, .5, 1.2]]                  # the bar goes 320 pixels a second, so does the crop
    e = Edit((25, 1), (270, 480), [Part('S', [Span(0, 20), Span(20, 50)], [Cut(0, 'f1', '', 1, crop=K)])], [Angle('f1', 0)], [Sound('f1', 0)]); render.part(e, job, 0, tmp_path / 'o.mp4', ctx); M = middles(tmp_path / 'o.mp4'); assert len(M) == 50 and all(abs(m - 135) < 3 for m in M), M
    x = tmp_path / 'p.xml'; xmeml.write(e, job, x); assert xmeml.validate(x) == []; s = next(s for s in ET.parse(x).getroot().iter('sequence') if s.findtext('name') == 'S'); v = 480 / 720 * 1.2
    for c in s.find('media/video/track').findall('clipitem'):
        assert abs(float(c.findtext('.//parameter[parameterid="scale"]/value')) - v * 100) < .01; F = c.findall('.//parameter[parameterid="center"]/keyframe'); assert len(F) >= 2 and int(F[0].findtext('when')) == int(c.findtext('in'))
        for f in F: t = int(f.findtext('when')) / 25; assert abs(float(f.findtext('value/horiz')) * 1280 - (.5 - edit.spot(K, t)[0]) * 1280 * v) < .1

def test_what_was_cut_out_does_not_shift_the_crop(job, ctx, tmp_path, monkeypatch):
    p = bar(tmp_path / 'footage' / 'c.mp4', '320+160*t', 4); job.add([p]); real = lambda path, a, b, *x, **k: crop.Crop([(0., .25 + .125 * a, .5, 1.), (b - a, .25 + .125 * b, .5, 1.)], .9, '', []); monkeypatch.setattr(crop, 'find', real); monkeypatch.setattr(crop, 'shots', lambda path, a, b, **k: [a, 3.0])
    e = Edit((25, 1), (270, 480), [Part('S', [Span(0, 25), Span(50, 100)], [Cut(0, 'f1', '', 1)])], [Angle('f1', 0)], [Sound('f1', 0)]); shorts.crops(e, job, ctx); assert [c.at for c in e.parts[0].cuts] == [0, 50]; render.part(e, job, 0, tmp_path / 'o.mp4', ctx); M = middles(tmp_path / 'o.mp4'); assert len(M) == 75 and all(abs(m - 135) < 3 for m in M), M
    got = shorts.shots; e.save(tmp_path / 'shorts.json'); d = got(tmp_path, 0, job); assert [s['moves'] for s in d['shots']] == [True, True] and d['shots'][1]['at'] == 2

def test_a_finished_video_is_cut_at_its_own_cuts(job, ctx, tmp_path):
    a, b = bar(tmp_path / 'a.mp4', '300'), bar(tmp_path / 'b.mp4', '1000'); p = tmp_path / 'c.mp4'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(a), '-i', str(b), '-filter_complex', '[1:v]negate[n];[0:v][0:a][n][1:a]concat=n=2:v=1:a=1', '-c:v', 'libx264', str(p)], check=True); job.add([p])
    e = Edit((25, 1), (270, 480), [Part('S', [Span(0, 100)], [Cut(0, 'f1', '', 1)])], [Angle('f1', 0)], [Sound('f1', 0)]); shorts.crops(e, job, ctx); assert [c.at for c in e.parts[0].cuts] == [0, 50]

def test_a_person_has_the_last_word(tmp_path, clip, monkeypatch):
    pytest.importorskip('cv2'); from fastapi.testclient import TestClient; from machine import app, jobs, server
    monkeypatch.setattr(words, 'ready', lambda n: None); monkeypatch.setattr(words, 'speech', lambda *a: Speech()); monkeypatch.setattr(models, 'installed', lambda: True); monkeypatch.setattr(models, 'here', lambda n: True); monkeypatch.setattr(words, 'card', lambda: False); monkeypatch.setattr(shorts, 'SIZE', (270, 480))
    real = crop.find; monkeypatch.setattr(crop, 'find', lambda *a, **k: real(*a, **k)._replace(sure=.2, reason='nobody can be seen'))
    j = shoot(jobs.create(tmp_path / 'r', 'x'), clip); a, url = app.serve(tmp_path / 'r', 0); c = TestClient(a, base_url='http://127.0.0.1', headers={'X-Token': url.split('t=')[1]}); u = f'/api/jobs/{j.dir.name}'
    def cook(path='/start', **data):
        r = c.post(u + path, json=data or None); assert r.status_code == 200, r.text
        for _ in range(3000):
            s = c.get(u).json()
            if s['cook']['state'] not in ('run', 'pause'): break
            time.sleep(.1)
        assert s['cook']['state'] == 'done', s['cook']; return s['versions'][0]
    c.put(u + '/order', json={'parts': 1, 'pauses': 'keep', 'upright': True}); v = cook(); f = Path(v['folder']); q = u + '/versions/1/crops/101'; assert [(x['name'], x['by']) for x in v['shorts']] == [('Part 1, upright', 'whole')] and any('crops' in x['title'] for x in v['look'])
    D = c.get(q).json()['shots']; to = .2 if D[0]['x'] > .5 else .8; assert D and all(s['check'] for s in D) and c.get(u + '/versions/1/crops/1').status_code == 404 and c.put(q + '/99', json={'x': .5}).status_code == 404 and c.put(q + '/0', json={'x': 2}).status_code == 422 and c.get(u + '/versions/1/crop_picture/101/0').content[:2] == b'\xff\xd8'
    seq = lambda p: next(s for s in ET.parse(p).getroot().iter('sequence') if s.findtext('name') == 'Part 1, upright'); T = seq(f / 'premiere.xml').find('media/video').findall('track'); assert len(T) == 3 and all(t.findall('clipitem') for t in T)                          # the cut, and both cameras whole under it
    pw = pytest.importorskip('playwright.sync_api'); err = []
    with pw.sync_playwright() as p:
        g = p.chromium.launch().new_page(viewport=dict(width=1440, height=900)); g.set_default_timeout(60000); g.on('pageerror', lambda e: err.append(str(e))); g.goto(url); g.click('text="x"'); g.click('text="Crops"'); b = g.locator('#shot0 .pic').bounding_box(); g.wait_for_timeout(500)
        with g.expect_response(lambda r: r.request.method == 'PUT'): g.mouse.move(b['x'] + b['width'] / 2, b['y'] + 50); g.mouse.down(); g.mouse.move(b['x'] + b['width'] * to, b['y'] + 50, steps=4); g.mouse.up()
        g.wait_for_selector('#live:has-text("Saved")'); g.screenshot(path=Path(os.environ.get('SHOTS', tmp_path)) / 'c_1_crops.png'); g.click('[data-do=allshots]'); g.focus('#cx0')
        with g.expect_response(lambda r: r.request.method == 'PUT'): g.keyboard.press('ArrowLeft')
        g.set_viewport_size(dict(width=390, height=844)); assert g.evaluate('document.documentElement.scrollWidth<=innerWidth') and not err
    s = c.get(q).json()['shots'][0]; assert abs(s['x'] - to + .005) < .01 and not s['check']; was = (f / 'premiere.xml').read_bytes(), (f / 'shorts/short_01.mp4').read_bytes(); v = cook('/finish'.join(['/versions/1', '']), burn=False); assert v['final'] == 'ready' and was == ((f / 'premiere.xml').read_bytes(), (f / 'shorts/short_01.mp4').read_bytes())
    first = lambda p: seq(p).find('media/video/track/clipitem').findtext('.//parameter[parameterid="center"]/value/horiz'); assert first(f / 'final/premiere.xml') != first(f / 'premiere.xml')
    look = lambda p: np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout, np.uint8).astype(int); assert np.abs(look(f / 'final/short_01.mp4') - look(f / 'shorts/short_01.mp4')).mean() > 5
    c.put(q + '/0', json={'x': .3}); assert c.get(u).json()['versions'][0]['final'] == 'old'; c.put(u + '/order', json={'premiere': True, 'caps': False}); cook(); s = c.get(u + '/versions/2/crops/101').json()['shots'][0]; assert s['x'] == .3 and not s['check']                          # comes along to the next version

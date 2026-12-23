import subprocess, time
import numpy as np, pytest
from machine import style

@pytest.fixture(scope='module')
def film(tmp_path_factory):
    """six shots with known lengths and three pauses in the sound"""
    d = tmp_path_factory.mktemp('film'); p = d / 'old.mp4'; L = [6, 2, 5, 4, 3, 8]; g = np.random.default_rng(3); raw = b''; w, h = 160, 90
    for s in L:
        img = np.kron(g.integers(20, 235, (9, 16)), np.ones((10, 10))).astype(np.uint8)
        for i in range(s * 25): raw += np.roll(img, i // 25, 1).tobytes()                       # a slow pan inside the shot is not a cut
    t = np.arange(28 * 48000) / 48000; a = (.3 * np.sin(2 * np.pi * 300 * t) * ~(((t % 9) > 8) & (t < 27))).astype(np.float32); (d / 'a.f32').write_bytes(a.tobytes())
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '160x90', '-r', '25', '-i', '-', '-f', 'f32le', '-ar', '48000', '-ac', '1', '-i', str(d / 'a.f32'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(p)], input=raw, check=True); return p, L

def test_shots_and_pauses_are_found(film):
    p, L = film; got = style.shots(p); assert len(got) == len(L) and np.allclose(got, L, atol=.12), got
    q = style.pauses(p); assert len(q) == 3 and all(.8 < x < 1.2 for x in q)
def test_numbers_stay_usable(): assert style.numbers([.5] * 9, [])['pace'][0] >= 3 and 'pauses' not in style.numbers([5] * 9, [1] * 3) and style.numbers([5, 9, 20, 40], [.4] * 30 + [1.4] * 3)['pauses'][0] <= 3

def test_a_style_over_the_api(film, tmp_path):
    from fastapi.testclient import TestClient
    from machine import server
    c = TestClient(server.make(tmp_path / 'r', 'k'), base_url='http://127.0.0.1', headers={'X-Token': 'k'}); bad = tmp_path / 'bad.mp4'; bad.write_text('x')
    s = c.post('/api/styles', json={'name': 'Bor / show ő'}).json()['styles'][0]; assert c.post(f"/api/styles/{s['id']}/videos", json={'paths': [str(film[0]), str(bad)]}).status_code == 200
    for _ in range(3000):
        s = c.get('/api/teach').json()['styles'][0]
        if not s['waiting']: break
        time.sleep(.1)
    assert s['videos'] == ['old.mp4'] and 'bad.mp4' in s['error'] and s['cpm'] > 5 and s['numbers']['pace'][0] >= 3
    u = f"/api/jobs/{c.post('/api/jobs', json={'name': 'x'}).json()['id']}"; o = c.put(u + '/order', json={'style': s['id'], 'shorts': 99, 'len': 90, 'lang': 'xx'}).json()['order']; assert o['numbers'] == s['numbers'] and o['shorts'] == 20 and o['len'] == 90 and o['lang'] == 'auto'
    assert c.put(u + '/order', json={'style': '../../x'}).status_code == 404 and len(c.get(u).json()['cook']['steps']) == 13
    assert c.delete(f"/api/styles/{s['id']}").json()['styles'] == [] and film[0].exists()

def test_measured_numbers_steer_the_cut(job):
    from test_rules import make
    job.order['numbers'] = {'pace': [3, 5], 'pauses': [2, 1]}; quick = len(make(job)[0].parts[0].cuts); job.order['numbers'] = {'pace': [40, 60]}; assert quick > 2 * len(make(job)[0].parts[0].cuts)

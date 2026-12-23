import time
import pytest
from fastapi.testclient import TestClient
from machine import server
from test_package import shoot

@pytest.fixture
def api(tmp_path):
    a = server.make(tmp_path / 'library', 'secret'); c = TestClient(a, base_url='http://127.0.0.1'); c.headers['X-Token'] = 'secret'; return c
def new(api, name='Bor & pince'): return api.post('/api/jobs', json={'name': name}).json()['id']

def test_token_and_host_needed(api):
    assert api.get('/api/jobs').status_code == 200 and api.get('/api/jobs', headers={'X-Token': 'no'}).status_code == 403 and api.get('/api/jobs', headers={'Host': 'evil.example'}).status_code == 403
    assert api.get('/', headers={'X-Token': ''}).status_code == 403 and 'main' in api.get('/?t=secret', headers={'X-Token': ''}).text

def test_full_run_over_api(api, job, clip):
    shoot(job, clip); files = [str(p) for f in job.files for p in f.paths]; id = new(api); u = f'/api/jobs/{id}'
    assert api.post(u + '/start').status_code == 409                                     # nothing there yet
    j = api.post(u + '/files', json={'paths': files}).json(); assert len(j['files']) == 4 and any(x['state'] == 'stop' for x in j['shopping'])
    assert api.patch(f"{u}/files/{j['files'][0]['id']}", json={'label': 'Guest'}).json()['files'][0]['label'] == 'Guest'
    api.post(u + '/accept'); j = api.put(u + '/order', json={'parts': 2, 'pauses': 'tight', 'nonsense': 1}).json(); assert j['order']['parts'] == 2 and 'nonsense' not in j['order']
    assert api.post(u + '/start').status_code == 200 and api.post(u + '/start').status_code == 409
    for _ in range(600):
        j = api.get(u).json()
        if j['cook']['state'] not in ('run', 'idle'): break
        time.sleep(.1)
    assert j['cook']['state'] == 'done', j['cook']
    v, = j['versions']; assert v['n'] == 1 and [p['name'] for p in v['parts']] == ['Part 1', 'Part 2'] and v['projects'] == ['premiere.xml'] and v['look'] is not None
    r = api.get(f'{u}/versions/1/part/1', headers={'Range': 'bytes=0-9'}); assert r.status_code == 206 and len(r.content) == 10
    assert api.get(f'{u}/versions/1/picture/1').content[:2] == b'\xff\xd8' and api.get(f'{u}/versions/1/report').status_code == 200

def test_only_listed_folders_open(api, monkeypatch):
    got = []; monkeypatch.setattr(server.package, 'open_folder', got.append); id = new(api)
    assert api.post(f'/api/jobs/{id}/versions/1/open').status_code == 404 and api.post('/api/jobs/..%2f..%2fetc/versions/1/open').status_code in (404, 405) and got == []

def test_order_is_kept_within_limits(api):
    id = new(api); o = api.put(f'/api/jobs/{id}/order', json={'parts': 999, 'pauses': 'x', 'pace': 'lively'}).json()['order']; assert (o['parts'], o['pauses'], o['pace']) == (20, 'calm', 'lively')

def test_missing_path_is_explained(api): id = new(api); r = api.post(f'/api/jobs/{id}/files', json={'paths': ['/no/such/file.mp4']}); assert r.status_code == 400 and '/no/such/file.mp4' in r.json()['detail']

def test_removed_job_is_kept_aside(api, tmp_path):
    id = new(api); assert api.delete(f'/api/jobs/{id}').status_code == 200 and api.get('/api/jobs').json() == [] and (tmp_path / 'library' / '.removed' / id / 'job.json').exists()

def test_interrupted_night_is_shown(api, tmp_path, job, clip):
    from machine import jobs, package
    id = new(api); j = jobs.Job.load(tmp_path / 'library' / id); j.add([clip('camA.mp4')]); j.save(); package.new_version(j); w = j.dir / 'work' / 'v1'; w.mkdir(parents=True)
    jobs.write_json(w / 'state.json', {'state': 'run', 'step': 3, 'of': 9, 'name': 'Pictures', 'problems': [], 'progress': .4, 'version': 'v1', 'message': '', 'text': '', 'started': 1, 'finished': None, 'steps': []})
    assert api.get(f'/api/jobs/{id}').json()['cook']['state'] == 'cut off'

def test_two_jobs_take_turns(api, clip):
    ids = [new(api, n) for n in 'ab']; p = str(clip('camA.mp4', seconds=8))
    for i in ids: api.post(f'/api/jobs/{i}/files', json={'paths': [p]}); api.post(f'/api/jobs/{i}/accept'); api.put(f'/api/jobs/{i}/order', json={'parts': 1, 'out': 'jobs'}); assert api.post(f'/api/jobs/{i}/start').status_code == 200
    seen = set()
    for _ in range(400):
        s = [api.get(f'/api/jobs/{i}').json()['cook'] for i in ids]; seen.add(tuple(x['waiting'] for x in s))
        if all(x['state'] == 'done' for x in s): break
        time.sleep(.05)
    assert all(x['state'] == 'done' for x in s), s; assert (False, True) in seen

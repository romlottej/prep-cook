import re, subprocess

import numpy as np, pytest
from types import SimpleNamespace as N
from machine import subs, words
from machine.edit import Angle, Cut, Edit, Part, Sound, Span
from machine.words import Word
from conftest import sound
from test_package import shoot

def W(text, start=0, who=0, step=10): return [Word(start + i * step, start + i * step + 8, t, who) for i, t in enumerate(text.split())]
def spoken(text, step=.5): return [(i * step, i * step + .4, t) for i, t in enumerate(text.split())]

def test_words_follow_the_cut():
    p = Part('P', [Span(100, 200), Span(300, 400)], []); got = words.on_screen(p, [Word(50, 60, 'before', 0), Word(110, 120, 'a', 0), Word(250, 260, 'gone', 0), Word(310, 320, 'b', 0)]); assert [(w.text, w.start, w.end) for w in got] == [('a', 10, 20), ('b', 110, 120)]

def test_long_talks_are_heard_in_blocks_cut_in_pauses():
    q = [(i * 1000, i * 1000 + 30) for i in range(1, 180)]; b = words.blocks(q, 180000, 25); assert b[0][0] == 0 and b[-1][1] == 180000 and all(x[1] == y[0] for x, y in zip(b, b[1:]))
    assert all(60 * 25 < y - x <= 12 * 60 * 25 for x, y in b) and all(any(s < c < e for s, e in q) for _, c in b[:-1])
    assert words.blocks([], 5000, 25) == [(0, 5000)] and len(words.blocks([], 180000, 25)) > 10

def test_the_model_fits_the_pc(monkeypatch):
    ram = lambda n: monkeypatch.setattr(words.psutil, 'virtual_memory', lambda: N(total=n)); o = {'ear': 'auto', 'own': ''}
    ram(4e9); assert words.chosen(o, False) == 'small'; ram(8e9); assert words.chosen(o, False) == 'turbo' and words.chosen(o, True) == 'large-v3' and words.chosen({'ear': 'own', 'own': ' "D:\\m" '}, True) == 'D:\\m'

def test_srt_is_readable_and_never_overlaps(tmp_path):
    L = subs.make(W('Ez egy hosszú mondat, amelyet két sorba kell törni, mert különben nem fér ki a képre őszintén. Rövid.', step=9), 25, 200); p = tmp_path / 'c' / 'x.srt'; subs.write_srt(p, L); t = p.read_text(encoding='utf-8-sig'); assert 'őszintén' in t and p.read_bytes()[:3] == b'\xef\xbb\xbf'
    assert all(a < b for a, b, _ in L) and all(x[1] <= y[0] for x, y in zip(L, L[1:])) and L[-1][1] <= 8 and all(len(l) <= 48 for l in t.splitlines()) and all(len(b.splitlines()) <= 4 for b in t.split('\n\n'))

def test_times_are_put_in_order():
    assert subs.clean([[5, 6, 'b'], [1, 5.5, 'a']]) == [[1, 5, 'a'], [5, 6, 'b']] and subs.clean([[2, 1, 'x']])[0][1] > 2
    for bad in ([[float('nan'), 1, 'x']], [['x', 1, 'y']], [[1, 2]]):
        with pytest.raises((ValueError, TypeError)): subs.clean(bad)

@pytest.mark.parametrize('text', ['kurva', 'A Kurvára', 'bassza', 'megbaszták', 'baszd', 'Fasz', 'faszom', 'geci', 'picsába', 'segg', 'seggfej', 'szar', 'szarok', 'beszart', 'leszarom', 'szopni', 'elkúrta', 'fuck', 'motherfucker', 'Fucking', 'bullshit', 'shitty', 'asshole', 'dickhead', 'goddamn'])
def test_swear_words_are_found(text): assert [m['text'] for m in subs.marks([[0, 1, text]], [])]
@pytest.mark.parametrize('text', ['segít a segéd segítség', 'szarvas szarka szarkasztikus szaru', 'szárny szárított', 'baszk Baszkföld baszkok', 'szoprán szoptat szoport', 'fosztás fosztogat foszfor', 'pince pincér Pinafore', 'kúra kúrál', 'cocktail peacock', 'assess class grass passage', 'Dickens dictionary', 'shiitake', 'bukás borászat szabad'])
def test_harmless_words_are_left_alone(text): assert not subs.marks([[0, 1, text]], [])

def test_a_bleep_sits_on_its_word():
    s = spoken('Ez egy kurva jó bor volt'); m, = subs.marks([[0, 3, 'Ez egy kurva jó bor volt']], s); assert (m['at'], m['to'], m['bleep']) == (7, 12, False) and abs(m['start'] - .94) < .001 and abs(m['end'] - 1.46) < .001
    m, = subs.marks([[0, 3, 'Ez itt egy *kurva* jó\nbor, volt!']], s); assert m['bleep'] and abs(m['start'] - .94) < .001                       # corrected around it
    m, = subs.marks([[0, 3, 'Ez egy *kúrva* jó bor volt']], s); assert abs(m['start'] - .94) < .001                                              # the word itself was misheard
    a, b = subs.marks([[0, 3, 'Ez egy kurva *jó bor* volt']], s)[1:]; assert (a['text'], b['text']) == ('jó', 'bor') and a['bleep']
    m, = subs.marks([[10, 12, 'aa bb *cc* dd']], []); assert 10.9 < m['start'] < 11.05 and 11.4 < m['end'] < 11.6                               # typed by hand: shared out evenly

def test_bleeped_words_are_masked(tmp_path):
    assert subs.shown('Ez *kurva jó* bor, 2 * 3 * 4? *') .startswith('Ez k**** j* bor') and subs.shown('a * b') == 'a * b'
    subs.write_srt(tmp_path / 'x.srt', [[0, 1, '*Őrült*'], [1, 2, '  '], [2, 3, 'x']]); t = (tmp_path / 'x.srt').read_text(encoding='utf-8-sig'); assert 'Ő****' in t and t.count('-->') == 2

class Speech:
    said = 'Ez egy kurva jó bor volt.'
    def transcribe(self, x, **k): w = [N(start=2 + i * .5, end=2.4 + i * .5, word=' ' + t) for i, t in enumerate(self.said.split())]; return iter([N(words=w, end=16.)]), N(duration=22., language='hu')

def test_a_night_with_subtitles_and_a_finished_video(tmp_path, clip, monkeypatch):
    from fastapi.testclient import TestClient
    from machine import jobs, models, server
    import time
    heard = []; monkeypatch.setattr(words, 'ready', lambda n: None); monkeypatch.setattr(words, 'speech', lambda *a: heard.append(a) or Speech()); monkeypatch.setattr(models, 'installed', lambda: True); monkeypatch.setattr(models, 'here', lambda n: True); monkeypatch.setattr(words, 'card', lambda: False)
    j = shoot(jobs.create(tmp_path / 'r', 'x'), clip); c = TestClient(server.make(tmp_path / 'r', 'k'), base_url='http://127.0.0.1', headers={'X-Token': 'k'}); u = f'/api/jobs/{j.dir.name}'
    def cook(path='/start', **data):
        r = c.post(u + path, json=data or None); assert r.status_code == 200, r.text
        for _ in range(3000):
            s = c.get(u).json()
            if s['cook']['state'] not in ('run', 'pause'): break
            time.sleep(.1)
        assert s['cook']['state'] == 'done', s['cook']; return s
    assert c.put('/api/models', json={'ear': 'own', 'own': ''}).status_code == 400 and c.put('/api/models', json={'ear': 'medium', 'own': ''}).json()['name'] == 'medium'
    c.put(u + '/order', json={'subs': True, 'parts': 1, 'pauses': 'keep', 'lang': 'hu'}); s = cook(); assert heard == [('medium', False)] and s['versions'][0]['final'] == ''
    v = u + '/versions/1/subtitles/1'; d = c.get(v).json(); assert d['words'] and ' '.join(d['lines'][0][2].split()) == 'Ez egy kurva jó bor volt.' and [m['text'] for m in d['marks']] == ['kurva'] and c.get(u + '/versions/1/subtitles/2').status_code == 404
    L = d['lines']; L[0][2] = L[0][2].replace('kurva', '*kurva*'); d = c.put(v, json={'lines': L}).json(); m = d['marks'][0]; assert m['bleep'] and c.put(v, json={'lines': [['a', 1, 'x']]}).status_code == 400
    folder = s['versions'][0]['folder']; from pathlib import Path; folder = Path(folder); assert 'k****' in (folder / 'subtitles' / 'part_01.srt').read_text(encoding='utf-8-sig')
    s = cook('/versions/1/finish', burn=False); assert s['versions'][0]['final'] == 'ready' and [x['name'] for x in s['cook']['steps']] == ['Finished videos', 'Project with bleeps']
    a, b = sound(folder / 'parts/part_01.mp4'), sound(folder / 'final/part_01.mp4'); sec = lambda x, p, q: x[int(p * 48000):int(q * 48000)]
    tone = lambda x: np.abs(np.dot(x, np.exp(-2j * np.pi * 1000 * np.arange(len(x)) / 48000))) / len(x) * 2; mid = sec(b, m['start'] + .02, m['end'] - .02); assert .13 < tone(mid) < .18 and np.std(mid) < .125                   # only the tone; .11 on each side
    out = sec(b, m['end'] + .1, m['end'] + 1.5); assert np.corrcoef(out, sec(a, m['end'] + .1, m['end'] + 1.5))[0, 1] > .98 and abs(len(a) - len(b)) < 2100
    frames = lambda p: subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-vf', 'scale=320:180', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout; same = frames(folder / 'final/part_01.mp4'); assert same == frames(folder / 'parts/part_01.mp4')
    if subs.can_burn():
        s = cook('/versions/1/finish', burn=True); x = np.frombuffer(frames(folder / 'final/part_01.mp4'), np.uint8).reshape(-1, 180, 320); y = np.frombuffer(same, np.uint8).reshape(-1, 180, 320); at = int((m['start'] + .1) * 25); assert len(x) == len(y) and (np.abs(x[at].astype(int) - y[at])[120:] > 90).sum() > 40 and (np.abs(x[at].astype(int) - y[at])[:90] > 90).sum() == 0
    c.put(v, json={'lines': []}); assert c.get(u).json()['versions'][0]['final'] == 'old' and c.post(v + '/again').json()['lines'][0][2].startswith('Ez egy kurva')
    c.put(u + '/order', json={'pauses': 'calm'}); cook(); assert len(heard) == 1 and c.get(u + '/versions/2/subtitles/1').json()['words']                                                                                               # the speech is not heard again
    monkeypatch.setattr(models, 'sizes', lambda: {}); monkeypatch.setattr(Speech, 'said', 'We lost the whole harvest that night and nobody said a word until morning. Then the neighbours came with baskets full of their own shit for us. That wine won gold.')                     # with shorts, and a new name to listen for: it is heard again
    c.put('/api/teach', json={'words': ' Kékfrankos,Villány ,, Kékfrankos'}); s = c.put(u + '/order', json={'shorts': 1, 'len': 30}).json(); s = cook(); v3 = s['versions'][0]; assert len(heard) == 2 and v3['order']['known'] == 'Kékfrankos, Villány' and [x['by'] for x in v3['shorts']] == ['rules'] and any('swear word' in x['title'] for x in v3['look'])
    f = Path(v3['folder']); from machine import media, xmeml; m = media.probe(f / 'shorts/short_01.mp4'); assert (m.width, m.height) == (1080, 1920) and (f / 'subtitles/short_01.srt').exists() and xmeml.validate(f / 'premiere.xml') == [] and '<name>Short 1</name>' in (f / 'premiere.xml').read_text()
    q = u + '/versions/3/subtitles/101'; L = c.get(q).json()['lines']; L[0][2] = '*We* won the whole harvest'; c.put(q, json={'lines': L}); was = (f / 'premiere.xml').read_bytes(); s = cook('/versions/3/finish', burn=False); assert s['versions'][0]['final'] == 'ready' and (f / 'premiere.xml').read_bytes() == was               # the short: corrected, bleeped, made again
    import xml.etree.ElementTree as ET; x = f / 'final/premiere.xml'; assert xmeml.validate(x) == []; q = next(q for q in ET.parse(x).getroot().iter('sequence') if q.findtext('name') == 'Short 1'); T = [[c for c in t.findall('clipitem')] for t in q.find('media/audio').findall('track')]; b, = T[-1]; assert b.findtext('name') == 'bleep.wav'
    lo, hi = int(b.findtext('start')), int(b.findtext('end')); vol = lambda c: float(c.find('.//parameter[parameterid="level"]/value').text); assert all((vol(c) == 0) == (lo <= int(c.findtext('start')) < hi) for t in T[:-1] for c in t); m = media.probe(f / 'final/short_01.mp4'); assert (m.width, m.height) == (1080, 1920)
    assert c.get(u + '/versions/3/clean/1').status_code == 200 and c.get(u + '/versions/3/short/1').status_code == 200 and c.get(u + '/versions/3/short_picture/1').content[:2] == b'\xff\xd8'

def test_without_a_model_the_order_cannot_start(tmp_path, clip, monkeypatch):
    from fastapi.testclient import TestClient
    from machine import jobs, models, server
    monkeypatch.setattr(models, 'installed', lambda: False); j = shoot(jobs.create(tmp_path / 'r', 'x'), clip); c = TestClient(server.make(tmp_path / 'r', 'k'), base_url='http://127.0.0.1', headers={'X-Token': 'k'}); u = f'/api/jobs/{j.dir.name}'
    c.put(u + '/order', json={'subs': True}); r = c.post(u + '/start'); assert r.status_code == 409 and 'AI models' in r.json()['detail'] and not c.get('/api/models').json()['installed']

def test_a_card_that_fails_falls_back(job, clip, ctx, monkeypatch):
    class Broken:
        def transcribe(self, *a, **k): raise RuntimeError('Library cublas64_12.dll is not found')
    shoot(job, clip); job.order |= {'ear': 'auto'}; got = []; monkeypatch.setattr(words, 'card', lambda: True); monkeypatch.setattr(words, 'ready', lambda n: None); monkeypatch.setattr(words, 'speech', lambda n, gpu: got.append((n, gpu)) or (Broken() if gpu else Speech()))
    from machine import listen; e = Edit((25, 1), (320, 180), [], *listen.sync(job, ctx)); w = words.listen(e, job, [], [], ctx); assert len(w) == 6 and got[0] == ('large-v3', True) and got[1][1] is False and 'graphics card' in ctx.r.problems[0]['title']

def test_corrections_teach_names_and_make_training_pairs(tmp_path, clip):
    import csv, json, time, wave
    from pathlib import Path
    from fastapi.testclient import TestClient
    from machine import jobs, server
    from test_package import cook
    j = shoot(jobs.create(tmp_path / 'r', 'x'), clip); j.order |= {'parts': 1, 'pauses': 'keep'}; v, _ = cook(j); w = j.dir / 'work' / 'v1'; words.save(w / 'words.json', W('A villa nyári kék frankos jó bor.', 50)); subs.save(w, v, 1, subs.fresh(w, v, 1))
    c = TestClient(server.make(tmp_path / 'r', 'k'), base_url='http://127.0.0.1', headers={'X-Token': 'k'}); u = f'/api/jobs/{j.dir.name}/versions/1/subtitles/1'; assert c.get('/api/teach').json()['checked'] == 0 and c.post('/api/teach/lesson').status_code == 409
    L = c.get(u).json()['lines']; L[0][2] = 'A villányi *Kékfrankos* jó bor.'; c.put(u, json={'lines': L}); t = c.get('/api/teach').json(); assert t['checked'] == 0 and c.post('/api/teach/lesson').status_code == 409; assert c.put(u + '/right', json={'on': True}).json()['right']; t = c.get('/api/teach').json(); assert t['checked'] == 1 and set(t['suggested']) == {'villányi', 'Kékfrankos'}
    assert c.put('/api/teach', json={'words': 'kékfrankos'}).json()['suggested'] == ['villányi']; c.post('/api/teach/lesson')
    for _ in range(1000):
        t = c.get('/api/teach').json()
        if not t['busy']: break
        time.sleep(.05)
    assert t['made']['pairs'] == 1 and not t['error']; d = Path(t['made']['folder']); rows = list(csv.DictReader(open(d / 'metadata.csv', encoding='utf-8'))); assert rows == [{'file_name': 'audio/00001.wav', 'transcription': 'A villányi Kékfrankos jó bor.'}]
    with wave.open(str(d / rows[0]['file_name'])) as f: assert f.getframerate() == 16000 and abs(f.getnframes() / 16000 - (L[0][1] - L[0][0] + .2)) < .02
    c.post(u + '/again'); assert c.get('/api/teach').json()['checked'] == 0

def test_corrections_come_along_to_the_next_version(tmp_path, clip):
    from machine import jobs, steps
    from test_package import cook
    j = shoot(jobs.create(tmp_path / 'r', 'x'), clip); j.order |= {'parts': 1, 'pauses': 'keep'}; v, _ = cook(j); w = j.dir / 'work/v1'; said = W('Ez egy kurva jó bor volt. Aztán jött az eső.', 50); words.save(w / 'words.json', said); subs.save(w, v, 1, subs.fresh(w, v, 1))
    from machine import teach
    L = subs.load(w, 1); L[0][2] = 'Ez egy *kurva* jó\nKékfrankos volt.'; L[0][1] -= .1; subs.save(w, v, 1, L); teach.mark(w, 1); assert steps.plan(j)[8].name == 'Subtitles'
    v2, _ = cook(j); w2 = j.dir / 'work/v2'; assert subs.load(w2, 1) == subs.load(w, 1) and (w2 / 'kept_01').exists()                                            # the same cut: line for line
    words.save(w2 / 'words.json', said); j.order['parts'] = 2; v3, _ = cook(j); w3 = j.dir / 'work/v3'; t = ' '.join(' '.join(x[2].split()) for i in (1, 2) for x in subs.load(w3, i)); assert t == 'Ez egy *kurva* jó Kékfrankos volt. Aztán jött az eső.'       # another cut: the words, from the version that had them last
    (w3 / 'sync.json').write_text('{}'); assert subs.before(j, w3)[2] is False
def test_an_edited_line_becomes_words_again():
    s = spoken('Ez egy kurva jó bor volt'); assert [x[2] for x in subs.chunks([0, 3, 'Ez - egy *kurva jó* bor, volt!'], s)] == ['Ez -', 'egy', '*kurva*', '*jó*', 'bor,', 'volt!']

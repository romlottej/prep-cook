import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import numpy as np, pytest
from machine import edit, render
from machine import models, shorts, words
from machine.shorts import Pick, Sentence
from machine.edit import Angle, Cut, Edit, Part, Sound, Span
R = 25
def talk(n=40, sec=5): return [Sentence(i * sec * R, (i * sec + sec - 1) * R, f'Sentence number {i} tells a thing.', i % 2, i * 5, i * 5 + 4) for i in range(n)]
WHOLE = [Part('Part 1', [Span(0, 200 * R)], [])]

class Ctx:
    def __init__(self): self.problems = []
    def problem(self, t, x=''): self.problems.append(t)
    def progress(self, x): pass

@pytest.fixture
def ollama(monkeypatch):
    """stands in for the local language model; says what the test puts in"""
    box = {'say': {'shorts': []}, 'asked': []}
    class H(BaseHTTPRequestHandler):
        def out(self, d): b = json.dumps(d).encode(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self.out({'models': [{'name': 'small', 'size': 1}, {'name': 'big', 'size': 9}, {'name': 'embed-x', 'size': 99}]})
        def do_POST(self): box['asked'].append(json.loads(self.rfile.read(int(self.headers['Content-Length'])))); s = box['say']; self.out({'message': {'content': s if isinstance(s, str) else json.dumps(s)}})
        def log_message(self, *a): pass
    s = HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); monkeypatch.setattr(models, 'OLLAMA', f'http://127.0.0.1:{s.server_port}'); yield box; s.shutdown()
def moment(a, b, score=5): return dict(first=a, last=b, title='T', why='W', score=score)

def test_the_biggest_language_model_is_used(ollama): assert models.writer() == 'big'
def test_no_language_model_is_no_crash(monkeypatch): monkeypatch.setattr(models, 'OLLAMA', 'http://127.0.0.1:9'); assert models.writer() is None

def test_best_first_no_words_twice_and_whole_sentences(ollama):
    ollama['say'] = {'shorts': [moment(0, 5, 4), moment(3, 8, 9), moment(20, 25, 7)]}; c = Ctx(); got, sure = shorts.choose(WHOLE, talk(), R, 5, 60, c, 'big')
    assert [(p.first, p.last) for _, p in got] == [(3, 8), (20, 25)] and sure == .7 and c.problems == ['Only 2 of 5 shorts could be made']
def test_too_long_loses_sentences_at_the_end(ollama):
    ollama['say'] = {'shorts': [moment(2, 30)]}; got, _ = shorts.choose(WHOLE, talk(), R, 1, 30, Ctx(), 'big'); S = talk(); p = got[0][1]; assert p.first == 2 and (S[p.last].end - S[2].start) / R <= 30
@pytest.mark.parametrize('say', [{'shorts': [moment(-3, 4), moment(90, 95), moment(8, 2)]}, 'not json', {'shorts': [{'first': 1}]}, [1, 2], {'shorts': 'x'}, {'shorts': [moment('1', '4')]}, {'shorts': [moment(None, 4)]}])
def test_nonsense_from_the_model_never_stops_the_night(ollama, say):
    ollama['say'] = say; got, _ = shorts.choose(WHOLE, talk(), R, 2, 60, Ctx(), 'big'); assert all(0 <= p.first <= p.last < 40 for _, p in got)
def test_a_long_talk_is_asked_in_pieces_and_nothing_is_skipped(ollama):
    S = talk(400); shorts.choose([Part('P', [Span(0, 2000 * R)], [])], S, R, 2, 60, Ctx(), 'big'); seen = {int(l.split(' | ')[0]) for q in ollama['asked'] for l in q['messages'][0]['content'].splitlines() if l.count(' | ') == 3}; assert len(ollama['asked']) == 4 and seen == set(range(400))
def test_a_short_never_crosses_two_parts():
    parts = [Part('A', [Span(0, 100 * R)], []), Part('B', [Span(100 * R, 200 * R)], [])]; got, _ = shorts.choose(parts, talk(), R, 6, 30, Ctx()); assert got and all(talk()[p.first].start >= q.spans[0].start and talk()[p.last].end <= q.spans[-1].end for q, p in got)

def test_the_crop_centres_its_spot(job, clip, ctx, tmp_path):
    from test_render import np as _; import subprocess
    p = tmp_path / 'footage' / 'c.mp4'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=black:s=1280x720:r=25:d=1,drawbox=x=940:y=0:w=40:h=720:c=white:t=fill', '-f', 'lavfi', '-i', 'sine=440:d=1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(p)], check=True)
    job.add([p]); e = Edit((25, 1), (270, 480), [Part('S', [Span(0, 25)], [Cut(0, 'f1', '', 1, crop=.75)])], [Angle('f1', 0)], [Sound('f1', 0)]); render.part(e, job, 0, tmp_path / 'o.mp4', ctx)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(tmp_path / 'o.mp4'), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout; row = np.frombuffer(raw, np.uint8).reshape(480, 270)[240]; assert abs(np.flatnonzero(row > 128).mean() - 135) < 2

def test_a_cut_off_ending_is_reported_and_the_title_language_is_asked(ollama):
    ollama['say'] = {'shorts': [moment(2, 30), moment(33, 36)]}; got, _ = shorts.choose(WHOLE, talk(), R, 2, 30, Ctx(), 'big', 'hu'); assert [p.short_end for _, p in got] == [True, False] and 'title: at most 8 words, in Hungarian' in ollama['asked'][0]['messages'][0]['content']

def W(text, start=0, who=0, step=10): return [words.Word(start + i * step, start + i * step + 8, t, who) for i, t in enumerate(text.split())]
def test_sentences_end_at_a_stop_a_long_pause_or_another_voice():
    w = W('We lost it. Then came rain', 0) + W('and more', 400) + W('Really?', 430, 1); s = shorts.sentences(w, 25); assert [x.text for x in s] == ['We lost it.', 'Then came rain', 'and more', 'Really?'] and (s[1].first, s[1].last, s[3].who) == (3, 5, 1)
def test_a_word_cannot_break_the_caption_file(tmp_path):
    import re
    shorts.ass(tmp_path / 'a.ass', W(r'{\an8}hack \N ok'), 25, 100, (1080, 1920)); ev = [l for l in (tmp_path / 'a.ass').read_text().splitlines() if l.startswith('Dialogue')]; assert ev and not re.search(r'[{}\\]', ''.join(ev))
def test_the_chosen_language_model_is_used_and_cloud_models_never(ollama, monkeypatch):
    assert models.writer('small') == 'small' and models.writer('gone') == 'big' and models.writer('none') is None
    monkeypatch.setattr(models, 'pc', lambda: dict(memory=8, card_memory=0)); monkeypatch.setattr(models, 'ask', lambda p: {'models': [{'name': 'huge', 'size': 40e9}, {'name': 'fits', 'size': 4e9}]}); assert models.writer() == 'fits' and models.writer('huge') == 'huge'
    monkeypatch.setattr(models, 'ask', lambda p: {'models': [{'name': 'x:cloud', 'size': 5}]}); assert models.writers() == []

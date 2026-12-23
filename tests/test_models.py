"""Which models are suggested for which PC, and what happens after a yes."""
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import psutil, pytest
from machine import app, models, words

def pc(monkeypatch, memory, card=0, disk=500):
    monkeypatch.setattr(models, 'pc', lambda: dict(memory=memory, cores=8, card='RTX' if card else '', card_memory=card, disk=disk)); monkeypatch.setattr(psutil, 'virtual_memory', lambda: type('M', (), {'total': memory * .96e9})()); monkeypatch.setattr(models, 'installed', lambda: False); monkeypatch.setattr(models, 'sizes', lambda: {}); monkeypatch.setattr(models, 'OLLAMA', 'http://127.0.0.1:9')
@pytest.mark.parametrize('memory, card, disk, speech, writer', [(4, 0, 500, 'small', ''), (8, 0, 500, 'turbo', ''), (12, 0, 500, 'turbo', 'gemma4:e2b'), (16, 0, 500, 'turbo', 'gemma4:e4b'), (32, 0, 500, 'turbo', 'gemma4:26b'), (16, 4, 500, 'turbo', 'gemma4:e4b'), (16, 8, 500, 'large-v3', 'gemma4:e4b'), (16, 12, 500, 'large-v3', 'gemma4:12b'), (32, 24, 500, 'large-v3', 'gemma4:31b'), (32, 24, 20, 'large-v3', 'gemma4:12b'), (32, 24, 6, 'large-v3', '')])
def test_what_fits(monkeypatch, memory, card, disk, speech, writer): pc(monkeypatch, memory, card, disk); s = models.suggest(); assert (s['speech']['name'], s['writer']['name']) == (speech, writer) and s['speech']['room'] == (disk > 8) and not s['ollama']
def test_a_real_pc_is_read(): p = models.pc(); assert p['memory'] > 0 and p['cores'] > 0 and p['disk'] > 0

@pytest.fixture
def ollama(monkeypatch):
    box = {'have': [], 'asked': [], 'error': ''}
    class H(BaseHTTPRequestHandler):
        def out(self, *L): b = b''.join(json.dumps(d).encode() + b'\n' for d in L); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self.out({'version': '1'} if 'version' in self.path else {'models': [{'name': n, 'size': 5e9} for n in box['have']]})
        def do_POST(self):
            n = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['model']; box['asked'].append(n)
            if box['error']: return self.out({'status': 'pulling'}, {'error': box['error']})
            box['have'].append(n); self.out({'status': 'pulling', 'total': 10, 'completed': 5}, {'status': 'success'})
        def log_message(self, *a): pass
    s = HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); real = models.sizes; box['go'] = lambda: (monkeypatch.setattr(models, 'sizes', real), monkeypatch.setattr(models, 'OLLAMA', f'http://127.0.0.1:{s.server_port}')); yield box; s.shutdown()

def wait():
    for _ in range(1000):
        if not models.busy['text']: return
        time.sleep(.05)
def test_yes_installs_both(tmp_path, monkeypatch, ollama):
    pc(monkeypatch, 16); ollama['go'](); got = []; monkeypatch.setattr(models, 'installed', lambda: True); monkeypatch.setattr(models, 'here', lambda n: n in got); monkeypatch.setattr(words, 'ready', got.append); models.get(tmp_path, True); wait(); s = models.settings(tmp_path)
    assert got == ['turbo'] and ollama['asked'] == ['gemma4:e4b'] and (s['ear'], s['writer']) == ('turbo', 'gemma4:e4b') and not models.busy['error'] and models.suggest()['writer']['ready']
    ollama.update(have=[], error='no space'); models.get(tmp_path, True); wait(); assert 'no space' in models.busy['error']; models.busy['error'] = ''

def test_the_button(tmp_path, monkeypatch, ollama):
    pw = pytest.importorskip('playwright.sync_api'); pc(monkeypatch, 16); monkeypatch.setattr(models, 'here', lambda n: False); monkeypatch.setattr(models, 'get', lambda r, s=False: ollama['asked'].append(s)); a, url = app.serve(tmp_path / 'library'); err = []
    with pw.sync_playwright() as p:
        g = p.chromium.launch().new_page(viewport=dict(width=1440, height=900)); g.set_default_timeout(60000); g.on('pageerror', lambda e: err.append(str(e))); g.goto(url); g.click('text="AI models"'); g.click('text="Find suitable AI models"'); g.wait_for_selector('#dlg:has-text("Get Ollama")')
        ollama['go'](); g.click('text="Look again"'); g.wait_for_function("!document.querySelector('#dlg').textContent.includes('Get Ollama')"); assert 'gemma4:e4b' in g.inner_text('#dlg'); g.screenshot(path=Path(os.environ.get('SHOTS', tmp_path)) / 'm_1_find.png'); 
        with g.expect_response('**/api/models/suggested'): g.click('text="Yes, install"')
        assert not g.evaluate("document.querySelector('#dlg').open") and ollama['asked'] == [True] and not err

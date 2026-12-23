"""AI models are add-ons: the program works without them. They are installed and chosen here, for all jobs. All of them run on this PC."""
import importlib, importlib.util, json, os, shutil, subprocess, threading, urllib.request
from pathlib import Path
import psutil
from . import words
from .jobs import write_json
from .media import FLAGS
from .runner import Problem
OLLAMA = 'http://127.0.0.1:11434'; MODELS = ('auto', 'small', 'medium', 'turbo', 'large-v3', 'own'); busy = {'text': '', 'error': ''}; pen = threading.Lock()

def installed(): importlib.invalidate_caches(); return importlib.util.find_spec('faster_whisper') is not None
def settings(root):
    try: d = json.loads((root / 'settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): d = {}
    s = {'ear': 'auto', 'own': '', 'writer': 'auto', 'known': ''}; s |= {k: str(d[k]) for k in s if k in d}; return s | ({} if s['ear'] in MODELS else {'ear': 'auto'})
def choose(root, **k): write_json(root / 'settings.json', settings(root) | {a: b.strip() for a, b in k.items()})

def ask(path, data=None, timeout=3):
    q = urllib.request.Request(OLLAMA + path, json.dumps(data).encode() if data is not None else None, {'Content-Type': 'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=timeout) as r: return json.loads(r.read())
def sizes():
    """{language model: GB} that Ollama has on this PC, biggest first; its cloud models are left out, because they would upload the talk"""
    try: return {m['name']: m.get('size', 0) / 1e9 for m in sorted(ask('/api/tags').get('models', []), key=lambda m: -m.get('size', 0)) if 'embed' not in m['name'] and 'cloud' not in m['name']}
    except (OSError, ValueError, KeyError, AttributeError): return {}
def writers(): return list(sizes())
def writer(choice='auto'):
    """the chosen one, else the biggest this PC can carry"""
    if choice == 'none': return None
    L = sizes(); p = pc(); room = max(.85 * p['card_memory'], .6 * p['memory']); return choice if choice in L else next((n for n, s in L.items() if s <= room), None)

def pc():
    """what matters for a model. An NVIDIA card is seen before anything is installed."""
    try: o = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'], capture_output=True, stdin=subprocess.DEVNULL, timeout=10, **FLAGS).stdout.decode('utf-8', 'replace').strip().splitlines()
    except (OSError, subprocess.SubprocessError): o = []
    cards = []
    for l in o:
        try: n, m = l.rsplit(',', 1); cards.append((round(int(m) / 1024), n.strip()))
        except ValueError: pass
    m, n = max(cards, default=(0, '')); return dict(memory=round(psutil.virtual_memory().total / 1e9), cores=psutil.cpu_count(logical=False) or os.cpu_count() or 1, card=n, card_memory=m, disk=round(shutil.disk_usage(Path.home()).free / 1e9))
SPEECH = {'small': .5, 'turbo': 1.6, 'large-v3': 3}
# (name for Ollama, GB to download, GB the card needs, GB the PC needs without a card). One family, because it has a size for almost every PC. Sizes from ollama.com, December 2026.
WRITERS = (('gemma4:31b', 19, 24, 999), ('gemma4:26b', 16, 20, 30), ('gemma4:12b', 7.7, 12, 999), ('gemma4:e4b', 6.6, 8, 15), ('gemma4:e2b', 4.6, 6, 11))
def suggest():
    """[what fits this PC, and why]. Nothing is downloaded here."""
    p = pc(); L = sizes(); left = p['disk'] - 5
    try: ollama = bool(ask('/api/version'))
    except (OSError, ValueError): ollama = False
    fast = p['card_memory'] >= 5; name = words.chosen({'ear': 'auto'}, fast); have = installed() and here(name)
    s = dict(name=name, size=SPEECH[name], ready=have, room=have or SPEECH[name] < left, why=f"It runs on your {p['card']}. The most exact one." if fast else {'turbo': 'The best one for a PC without a strong NVIDIA card.', 'small': 'Your PC has little memory, so the quick one.'}[name]); left -= 0 if have else s['size']
    fit = [w for w in WRITERS if p['card_memory'] >= w[2] or p['memory'] >= w[3]]; w = next((w for w in fit if w[0] in L or w[1] < left), None); on_card = w and p['card_memory'] >= w[2]
    t = dict(name=w[0], size=w[1], ready=w[0] in L, why='It fits on your graphics card, so it is quick.' if on_card else 'It fits into your memory. Without a strong graphics card it is slow, but it works at night.') if w else dict(name='', size=0, ready=False, why='There is not enough free space on the disk.' if fit else 'Your PC has too little memory for one. The shorts are picked by fixed rules.')
    return dict(pc=p, speech=s, writer=t, ollama=ollama)
def pull(name):
    """Ollama downloads it and says how far it is"""
    q = urllib.request.Request(OLLAMA + '/api/pull', json.dumps({'model': name}).encode(), {'Content-Type': 'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=600) as r:
        for l in r:
            d = json.loads(l)
            if d.get('error'): raise Problem(f'Ollama could not download {name}: {d["error"]}')
            busy['text'] = f'Downloading {name}' + (f", {100 * d.get('completed', 0) // d['total']} %" if d.get('total') else '')

def here(name):
    if Path(name).is_absolute(): return (Path(name) / 'model.bin').is_file()
    try: from faster_whisper import download_model; download_model(name, local_files_only=True); return True
    except Exception: return False
def about(root):
    s = settings(root); L = sizes(); i = installed(); gpu = i and words.card(); name = words.chosen(s, gpu)
    return s | dict(writers=list(L), auto=writer(), installed=i, card=pc()['card'], memory=round(psutil.virtual_memory().total / 1e9), name=name, here=i and not busy['text'] and here(name), busy=busy['text'], error=busy['error'])

def get(root, suggested=False):
    """installs what is missing and downloads the chosen model, in the background; suggested: chooses first what fits this PC"""
    def work():
        try:
            tip = suggest() if suggested else None
            if tip:
                if not tip['speech']['room']: raise Problem('There is not enough free space on the disk.')
                choose(root, ear=tip['speech']['name'])
            if not installed():
                busy['text'] = 'Installing the add-on'; uv = os.environ.get('UV') or shutil.which('uv')
                if not uv: raise Problem('uv was not found. Close the program and start it with start.bat or start.command.')
                r = subprocess.run([uv, 'sync', '--frozen', '--inexact', '--no-dev', '--extra', 'ai'], cwd=Path(__file__).parents[1], capture_output=True, stdin=subprocess.DEVNULL, **FLAGS)
                if r.returncode or not installed(): raise Problem('The add-on could not be installed. ' + r.stderr.decode('utf-8', 'replace')[-300:])
            busy['text'] = 'Downloading the model'; words.ready(words.chosen(settings(root), words.card()))
            if tip and tip['writer']['name'] and tip['ollama']:
                if not tip['writer']['ready']: pull(tip['writer']['name'])
                choose(root, writer=tip['writer']['name'])
        except Problem as e: busy['error'] = str(e)
        except OSError as e: busy['error'] = f'The download was cut off ({type(e).__name__}). Press the button again, it goes on where it stopped.'
        except Exception as e: busy['error'] = f'That did not work ({type(e).__name__}).'
        finally: busy['text'] = ''
    with pen:
        if busy['text']: return
        busy.update(text='Getting ready', error=''); threading.Thread(target=work, daemon=True).start()

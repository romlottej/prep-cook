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
def writers():
    """the language models Ollama has on this PC, biggest first; its cloud models are left out, because they would upload the talk"""
    try: return [m['name'] for m in sorted(ask('/api/tags').get('models', []), key=lambda m: -m.get('size', 0)) if 'embed' not in m['name'] and 'cloud' not in m['name']]
    except (OSError, ValueError, KeyError, AttributeError): return []
def writer(choice='auto'):
    if choice == 'none': return None
    L = writers(); return choice if choice in L else L[0] if L else None

def here(name):
    if Path(name).is_absolute(): return (Path(name) / 'model.bin').is_file()
    try: from faster_whisper import download_model; download_model(name, local_files_only=True); return True
    except Exception: return False
def about(root):
    s = settings(root); i = installed(); gpu = i and words.card(); name = words.chosen(s, gpu)
    return s | dict(writers=writers(), installed=i, card=gpu, memory=round(psutil.virtual_memory().total / 1e9), name=name, here=i and not busy['text'] and here(name), busy=busy['text'], error=busy['error'])

def get(root):
    """installs what is missing and downloads the chosen model, in the background"""
    def work():
        try:
            if not installed():
                uv = os.environ.get('UV') or shutil.which('uv')
                if not uv: raise Problem('uv was not found. Close the program and start it with start.bat or start.command.')
                r = subprocess.run([uv, 'sync', '--frozen', '--inexact', '--no-dev', '--extra', 'ai'], cwd=Path(__file__).parents[1], capture_output=True, stdin=subprocess.DEVNULL, **FLAGS)
                if r.returncode or not installed(): raise Problem('The add-on could not be installed. ' + r.stderr.decode('utf-8', 'replace')[-300:])
            busy['text'] = 'Downloading the model'; words.ready(words.chosen(settings(root), words.card()))
        except Problem as e: busy['error'] = str(e)
        except Exception as e: busy['error'] = f'That did not work ({type(e).__name__}).'
        finally: busy['text'] = ''
    with pen:
        if busy['text']: return
        busy.update(text='Installing the add-on', error=''); threading.Thread(target=work, daemon=True).start()

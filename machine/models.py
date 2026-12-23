"""The speech model is an add-on: the program works without it. It is installed and chosen here, for all jobs."""
import importlib, importlib.util, json, os, shutil, subprocess, threading
from pathlib import Path
import psutil
from . import words
from .jobs import write_json
from .media import FLAGS
from .runner import Problem
MODELS = ('auto', 'small', 'medium', 'turbo', 'large-v3', 'own'); busy = {'text': '', 'error': ''}; pen = threading.Lock()

def installed(): importlib.invalidate_caches(); return importlib.util.find_spec('faster_whisper') is not None
def settings(root):
    try: d = json.loads((root / 'settings.json').read_text(encoding='utf-8')); return {'ear': d['ear'] if d['ear'] in MODELS else 'auto', 'own': str(d['own'])}
    except (OSError, ValueError, KeyError, TypeError): return {'ear': 'auto', 'own': ''}
def choose(root, ear, own): write_json(root / 'settings.json', {'ear': ear, 'own': own.strip()})

def here(name):
    if Path(name).is_absolute(): return (Path(name) / 'model.bin').is_file()
    try: from faster_whisper import download_model; download_model(name, local_files_only=True); return True
    except Exception: return False
def about(root):
    s = settings(root); i = installed(); gpu = i and words.card(); name = words.chosen(s, gpu)
    return s | dict(installed=i, card=gpu, memory=round(psutil.virtual_memory().total / 1e9), name=name, here=i and not busy['text'] and here(name), busy=busy['text'], error=busy['error'])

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

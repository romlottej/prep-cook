"""Every spoken word with its time. The speech model runs on this PC; only its first download uses the internet."""
import gc, importlib.util, json, os, re
from pathlib import Path
from dataclasses import dataclass
import numpy as np, psutil
from . import edit, media, render
from .edit import Part, Span
from .jobs import write_json
from .rules import fps
from .runner import Problem
SR = 16000

@dataclass
class Word: start: int; end: int; text: str; who: int                                 # clock frames; who = person number, -1 unknown

def card():
    try: import ctranslate2; return ctranslate2.get_cuda_device_count() > 0
    except Exception: return False
def chosen(order, gpu):
    """the model for this job; "auto" takes what the PC can carry"""
    m = order['ear']
    if m == 'own': return order['own'].strip().strip('"')
    return m if m != 'auto' else 'large-v3' if gpu else 'turbo' if psutil.virtual_memory().total > 7e9 else 'small'                 # turbo needs 2 GB while it works, small 0.8
def ready(name):
    """in the evening, while somebody is still there"""
    if not importlib.util.find_spec('faster_whisper'): raise Problem('There is no speech model yet. Add one under “AI models”, or switch the subtitles off.')
    from faster_whisper import download_model
    if Path(name).is_absolute():
        if not (Path(name) / 'model.bin').is_file(): raise Problem(f'There is no speech model in {name}. It must be a folder with a model.bin made for faster-whisper.')
        return
    try: download_model(name, local_files_only=True); return
    except Exception: pass
    try: download_model(name)
    except Exception as e: raise Problem(f'The speech model “{name}” is not on this PC and could not be downloaded ({type(e).__name__}). Connect to the internet once and start again, or switch the subtitles off in the order.')
def speech(name, gpu):
    from faster_whisper import WhisperModel
    return WhisperModel(name, device='cuda' if gpu else 'cpu', compute_type='int8_float16' if gpu else 'int8', cpu_threads=0 if gpu else max(2, (os.cpu_count() or 4) // 2))

def speaker(turns, a, b):
    best = max(((min(b, y) - max(a, x), -(y - x), p) for x, y, p in turns), default=(0, 0, -1)); return best[2] if best[0] > 0 else -1

def blocks(quiet, end, r, minutes=8):
    """cuts a long talk in its pauses, so that hours do not have to fit into the memory at once"""
    out, a = [], 0
    while end - a > minutes * 90 * r:
        want = a + minutes * 60 * r; b = min((round((x + y) / 2) for x, y in quiet if a + 60 * r < (x + y) / 2 < a + minutes * 90 * r), key=lambda t: abs(t - want), default=round(want)); out.append((a, b)); a = b
    return out + [(a, end)]

def listen(e, job, turns, quiet, ctx, model=None):
    """writes down all open microphones together, so nothing is heard twice"""
    if not e.source_sound: return []
    hi = max(edit.bounds(e, job, a)[1] for a in e.angles + e.source_sound); r = fps(e); mix = ctx.work_dir / 'words_mix.wav'; raw = ctx.work_dir / 'words_mix.s16'; out = []; lang = None if job.order['lang'] == 'auto' else job.order['lang']; gpu = card()
    try:
        render.mix(e, job, Part('all', [Span(0, hi)], []), mix, ctx, .15); ctx.run([media.tool('ffmpeg'), '-v', 'error', '-y', '-i', mix, '-af', 'volume=4', '-ar', SR, '-ac', '1', '-f', 's16le', raw])
        sound = np.memmap(raw, np.int16, 'r'); name = chosen(job.order, gpu); model = model or speech(name, gpu)
        for a, b in blocks(quiet, hi, r):
            x = np.asarray(sound[round(a / r * SR):round(b / r * SR)], np.float32) / 32768
            if not len(x): continue
            def block():
                got = []; seg, info = model.transcribe(x, language=lang, word_timestamps=True, vad_filter=True, beam_size=5 if gpu or name == 'small' else 2, condition_on_previous_text=False, hotwords=job.order['known'][:600] or None)
                for s in seg:
                    for w in s.words or []:
                        i, k = a + round(w.start * r), a + max(round(w.end * r), round(w.start * r) + 1)
                        if w.word.strip(): got.append(Word(i, k, w.word.strip(), speaker(turns, i, k)))
                    ctx.progress(.15 + .85 * min(1, (a + s.end * r) / hi))
                return got, info
            try: got, info = block()
            except RuntimeError as err:                                              # a card without its CUDA libraries, or with too little memory
                if not gpu: raise
                model = None; gc.collect(); gpu = False; name = chosen(job.order, gpu); ready(name); ctx.problem('The graphics card could not run the speech model', f'The processor did it with the model “{name}”. {str(err)[:200]}'); model = speech(name, gpu); got, info = block()
            out += got
            if out: lang = lang or info.language                                      # guessed once, not again for every block
        del sound
    finally: model = None; gc.collect(); render.remove(mix); render.remove(raw)
    for a, b in zip(out, out[1:]): a.end = max(a.start + 1, min(a.end, b.start))
    return out

def save(path, words): write_json(path, [[w.start, w.end, w.text, w.who] for w in words])
def load(path): return [Word(*w) for w in json.loads(path.read_text(encoding='utf-8'))]

def on_screen(part, words):
    """words of a part, times counted in its own frames"""
    out, pos = [], 0
    for s in part.spans:
        for w in words:
            if s.start <= (w.start + w.end) / 2 < s.end: out.append(Word(pos + max(0, w.start - s.start), pos + min(w.end, s.end) - s.start, w.text, w.who))
        pos += s.end - s.start
    return out

def lines(words, r, chars=42, seconds=6, rows=2):
    """groups of words that are shown together"""
    out = []
    for w in words:
        g = out[-1] if out else None; new = not g or len(' '.join(x.text for x in g)) + 1 + len(w.text) > chars * rows or (w.end - g[0].start) / r > seconds or (w.start - g[-1].end) / r > .7 or w.who != g[-1].who or re.search(r'[.!?…]["”’)]*$', g[-1].text)
        out.append([w]) if new else g.append(w)
    return out

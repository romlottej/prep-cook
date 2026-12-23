"""What people can teach with their own material: names from their corrections, and pairs of voice and right text to train a speech model with."""
import csv, time, wave
from collections import Counter
from difflib import SequenceMatcher
import numpy as np
from . import jobs, package, subs
from .media import tool
SR = 16000

def checked(root, sign='checked'):
    """[(job, work, version folder, part)] of parts that are right from start to end, as a person said; only the newest version of a job, or everything would be there twice"""
    out = []
    for p in sorted(root.glob('*/job.json')):
        if p.parent.name.startswith('.'): continue
        try: j = jobs.Job.load(p.parent); vs = package.versions(j)
        except (OSError, ValueError, KeyError, TypeError): continue
        for v in vs:
            w = j.dir / 'work' / f"v{v['n']}"; found = [int(x.stem.split('_')[1]) for x in sorted(w.glob(sign + '_*'))]
            found = [i for i in found if i <= subs.SHORT]
            if found: out += [(j, w, v['dir'], i) for i in found if (v['dir'] / 'parts' / f'part_{i:02d}.mp4').is_file()]; break
    return out
def mark(work, i, sign='touched', on=True): p = work / f'{sign}_{i:02d}'; p.touch() if on else p.unlink(missing_ok=True)

def suggested(root, known):
    """words that were typed in place of others, most often first"""
    n = Counter(); have = {x.strip().casefold() for x in known.split(',')}
    for _, w, d, i in checked(root, 'touched'):
        try: spoken, *_ = subs.part_words(w, d, i); lines = subs.load(w, i)
        except (OSError, ValueError, KeyError, IndexError): continue
        for a, b, t in lines:
            old = [x for s, e, x in spoken if a - .3 <= (s + e) / 2 <= b + .3]; heard = [y for x in old for y in subs.TOKEN.findall(x)]; new = subs.TOKEN.findall(t); fold = lambda L: [x.casefold() for x in L]
            for what, _, _, k, m in SequenceMatcher(None, fold(heard), fold(new), False).get_opcodes() if heard else ():
                if what == 'replace' and m - k <= 3: n.update(x for x in new[k:m] if len(x) > 3)
    return [x for x, _ in n.most_common(60) if x.casefold() not in have][:20]

def lesson(root, c):
    """a folder with short sound files and metadata.csv, the form most training scripts read"""
    todo = checked(root); d = root / 'training' / time.strftime('%Y-%m-%d_%H%M%S'); (d / 'audio').mkdir(parents=True); k = 0; total = 0.; rows = []
    for n, (j, w, v, i) in enumerate(todo):
        raw = c.work_dir / 'lesson.s16'
        try:
            c.run([tool('ffmpeg'), '-v', 'error', '-y', '-i', v / 'parts' / f'part_{i:02d}.mp4', '-map', '0:a:0', '-ac', 1, '-ar', SR, '-f', 's16le', raw]); x = np.fromfile(raw, np.int16)
        finally: subs.remove(raw)
        for a, b, t in subs.load(w, i):
            t = ' '.join(t.replace('*', '').split()); a, b = max(0, a - .1), b + .1
            if not t or not .5 < b - a < 30: continue
            k += 1; name = f'audio/{k:05d}.wav'; y = x[int(a * SR):int(b * SR)]; total += len(y) / SR; rows.append((name, t))
            with wave.open(str(d / name), 'wb') as f: f.setparams((1, 2, SR, 0, 'NONE', '')); f.writeframes(y.astype('<i2').tobytes())
        c.progress((n + 1) / len(todo))
    with open(d / 'metadata.csv', 'w', encoding='utf-8', newline='') as f: o = csv.writer(f); o.writerow(('file_name', 'transcription')); o.writerows(rows)
    return dict(folder=str(d), pairs=k, minutes=round(total / 60, 1))

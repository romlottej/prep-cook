"""The pages talk to this. It listens on this PC only, and every request needs the key made at program start."""
import json, re, secrets, shutil, threading, time
from pathlib import Path
from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from . import brand, jobs, media, models, package, steps, subs
from .runner import Runner
PAGES = Path(__file__).parents[1] / 'pages'
LIMITS = {'parts': range(1, 21), 'pauses': ('keep', 'calm', 'tight'), 'pace': ('calm', 'normal', 'lively'), 'premiere': (True, False), 'edius': (True, False), 'out': ('footage', 'jobs'), 'subs': (True, False), 'lang': ('auto', 'hu', 'en', 'de', 'fr', 'es', 'it', 'pt', 'nl', 'pl', 'cs', 'sk', 'ro', 'hr', 'sr', 'uk')}

def make(root, token):
    root = Path(root); root.mkdir(parents=True, exist_ok=True); app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None); live, turn, lock = {}, threading.Lock(), threading.RLock()

    def allowed(q: Request):
        if (q.headers.get('host') or '').rsplit(':', 1)[0] not in ('127.0.0.1', 'localhost') or not secrets.compare_digest(q.headers.get('x-token') or q.query_params.get('t') or '', token): raise HTTPException(403, 'This page is only for the program itself.')
    api = dict(dependencies=[Depends(allowed)])

    def load(id):
        if not re.fullmatch(r'[^/\\]+', id) or id.startswith('.') or not (root / id / 'job.json').is_file(): raise HTTPException(404, 'This job does not exist.')
        return live[id].job if id in live and live[id].state in ('run', 'pause') else jobs.Job.load(root / id)
    def edit(id):
        j = load(id)
        if id in live and live[id].state in ('run', 'pause'): raise HTTPException(409, 'The job is running. Stop it first.')
        return j
    def cook(j):
        idle = dict(state='idle', step=0, of=len(steps.plan(j)), name='', text='', progress=0, problems=[], message='', started=None, finished=None, version='', waiting=False)
        names = [dict(name=s.name, text=s.text) for s in steps.plan(j)]
        if j.dir.name in live: return live[j.dir.name].status() | {'steps': [dict(name=s.name, text=s.text) for s in live[j.dir.name].steps]}
        w = sorted((j.dir / 'work').glob('v*/state.json'), key=lambda p: int(p.parent.name[1:]))
        if not w: return idle | {'steps': names}
        try: s = json.loads(w[-1].read_text(encoding='utf-8'))
        except (OSError, ValueError): return idle | {'steps': names}
        return idle | s | {'steps': names, 'waiting': False} | ({'state': 'cut off'} if s['state'] in ('run', 'pause') else {})
    def final(j, d):
        """'' = not made, 'old' = the subtitles were changed since"""
        made = [p.stat().st_mtime for p in (d / 'final').glob('part_*.mp4') if '.partial' not in p.name]; texts = [p.stat().st_mtime for p in (j.dir / 'work' / d.name).glob('subtitles_*.json')]
        return '' if not made else 'old' if texts and max(texts) > min(made) else 'ready'
    def show(j):
        vs, c = [], cook(j)
        for v in package.versions(j):
            d = v['dir']
            try: r = json.loads((d / 'report.json').read_text(encoding='utf-8'))
            except (OSError, ValueError): continue                                       # not finished
            vs.append(dict(n=v['n'], note=v['note'], order=v['order'], made=v['made'], folder=str(d), look=r['look'], parts=r['parts'], projects=[x for x in ('premiere.xml', 'edius.xml') if (d / x).exists()], final=final(j, d)))
        return dict(id=j.dir.name, name=j.name, order=j.order, cook=c, versions=vs, shopping=[vars(i) for i in jobs.shopping(j)],
                    files=[dict(id=f.id, name=f.name, more=len(f.paths) - 1, size=f.size, kind=f.kind, label=f.label, sure=f.sure, accepted=f.accepted, error=f.error, seconds=float(sum(m.seconds for m in f.media))) for f in j.files])

    @app.get('/', response_class=HTMLResponse, **api)
    def page(): return (PAGES / 'index.html').read_text(encoding='utf-8').replace('{{NAME}}', brand.NAME)
    @app.get('/api/jobs', **api)
    def all_jobs():
        js = []
        for p in sorted(root.glob('*/job.json'), key=lambda p: -p.stat().st_mtime):
            if p.parent.name.startswith('.'): continue
            try: js.append(show(load(p.parent.name)))
            except (ValueError, KeyError, TypeError): pass                               # a damaged job must not hide the others
        return js
    @app.post('/api/jobs', **api)
    def create(name: str = Body(embed=True, min_length=1, max_length=60)):
        if not name.strip(): raise HTTPException(400, 'Give the job a name.')
        j = jobs.create(root, name)
        return show(j)
    @app.get('/api/jobs/{id}', **api)
    def one(id: str): return show(load(id))
    @app.delete('/api/jobs/{id}', **api)
    def remove(id: str):
        """moved aside, never deleted; footage and packages beside it are not touched"""
        j = edit(id); live.pop(id, None); to = root / '.removed'; to.mkdir(exist_ok=True); d, i = to / id, 2
        while d.exists(): d = to / f'{id} {i}'; i += 1
        shutil.move(j.dir, d); return {}
    @app.post('/api/jobs/{id}/files', **api)
    def add(id: str, paths: list[str] = Body(embed=True)):
        with lock:
            j = edit(id); ps = [Path(p.strip().strip('"')) for p in paths if p.strip()]; bad = [str(p) for p in ps if not p.is_absolute() or not p.exists()]
            if bad: raise HTTPException(400, f'Not found: {bad[0]}')
            new = j.add(ps); j.save(); return show(j) | {'added': len(new)}
    @app.patch('/api/jobs/{id}/files/{fid}', **api)
    def change(id: str, fid: str, d: dict = Body()):
        with lock:
            j = edit(id); f = j.file(fid)
            if not f: raise HTTPException(404, 'This file is not on the list.')
            if d.get('kind') in ('camera', 'sound', 'broll', 'music', 'logo', 'old', 'skip'): j.set_kind(f, d['kind'])
            if isinstance(d.get('label'), str): f.label = d['label'].strip()[:40]
            j.save(); return show(j)
    @app.delete('/api/jobs/{id}/files/{fid}', **api)
    def drop(id: str, fid: str):
        with lock: j = edit(id); j.files = [f for f in j.files if f.id != fid]; j.save(); return show(j)
    @app.post('/api/jobs/{id}/accept', **api)
    def accept(id: str):
        with lock:
            j = edit(id)
            for f in j.files: f.accepted = True
            j.save(); return show(j)
    @app.put('/api/jobs/{id}/order', **api)
    def order(id: str, d: dict = Body()):
        with lock:
            j = edit(id)
            for k, v in d.items():
                if k not in LIMITS: continue
                if isinstance(LIMITS[k], range):
                    if isinstance(v, int): j.order[k] = min(LIMITS[k][-1], max(LIMITS[k][0], v))
                elif v in LIMITS[k]: j.order[k] = v
            j.save(); return show(j)

    @app.post('/api/jobs/{id}/start', **api)
    def start(id: str):
        with lock:
            j = edit(id); stop = [i for i in jobs.shopping(j) if i.state == 'stop']
            if stop: raise HTTPException(409, f'{stop[0].title}. {stop[0].text}')
            if j.order['subs'] and not models.installed(): raise HTTPException(409, 'There is no speech model yet. Add one under “AI models”, or switch the subtitles off.')
            j.order |= models.settings(root); j.save(); d = package.new_version(j); old = j.dir / 'work' / f'v{int(d.name[1:]) - 1}'; w = j.dir / 'work' / d.name; w.mkdir(parents=True, exist_ok=True)
            for n in steps.REUSE:
                for p in ([old / f'{n}.json', *old.glob('*.done.json')] if (old / f'{n}.json').exists() else []):
                    if p.name.split('.')[0] in (*steps.REUSE, *steps.MARKS): shutil.copy(p, w / p.name)
            live[id] = Runner(j, steps.plan(j), d.name, turn=turn); live[id].start(); return show(j)
    def running(id):
        load(id)
        if id not in live:
            j = jobs.Job.load(root / id); s = cook(j)
            if not s['version']: raise HTTPException(409, 'Nothing is running.')
            j.order = next((v['order'] for v in package.versions(j) if f"v{v['n']}" == s['version']), j.order); live[id] = Runner(j, steps.plan(j), s['version'], turn=turn); live[id].state = 'stopped'
        return live[id]
    @app.post('/api/jobs/{id}/{what}', **api)
    def control(id: str, what: str):
        if what not in ('pause', 'resume', 'stop'): raise HTTPException(404)
        with lock: getattr(running(id), what)(); return show(load(id))

    def folder(id, n):
        v = next((v for v in package.versions(load(id)) if v['n'] == n), None)
        if not v: raise HTTPException(404, 'This version does not exist.')
        return v['dir']
    def subtitles_of(id, n, i):
        d = folder(id, n)
        if not (d / 'parts' / f'part_{i:02d}.mp4').is_file(): raise HTTPException(404, 'This part does not exist.')
        return root / id / 'work' / f'v{n}', d
    def told(w, d, i, lines): spoken, r, n = subs.part_words(w, d, i); return dict(lines=lines, marks=subs.marks(lines, spoken), end=n / r, words=bool(spoken))
    @app.get('/api/jobs/{id}/versions/{n}/subtitles/{i}', **api)
    def subtitles(id: str, n: int, i: int): w, d = subtitles_of(id, n, i); return told(w, d, i, subs.load(w, i))
    @app.put('/api/jobs/{id}/versions/{n}/subtitles/{i}', **api)
    def write_subtitles(id: str, n: int, i: int, lines: list = Body(embed=True, max_length=20000)):
        w, d = subtitles_of(id, n, i)
        try: lines = subs.clean(lines)
        except (TypeError, ValueError): raise HTTPException(400, 'A subtitle has no proper time.')
        with lock: subs.save(w, d, i, lines)
        return told(w, d, i, lines)
    @app.post('/api/jobs/{id}/versions/{n}/subtitles/{i}/again', **api)
    def again(id: str, n: int, i: int):
        w, d = subtitles_of(id, n, i)
        if not (w / 'words.json').exists(): raise HTTPException(409, 'No speech was written down for this version.')
        with lock: lines = subs.fresh(w, d, i); subs.save(w, d, i, lines)
        return told(w, d, i, lines)
    @app.post('/api/jobs/{id}/versions/{n}/finish', **api)
    def finish(id: str, n: int, burn: bool = Body(embed=True)):
        with lock: j = edit(id); d = folder(id, n); live[id] = Runner(j, steps.finishing(burn), d.name, turn=turn); live[id].start(); return show(j)

    @app.get('/api/models', **api)
    def about_models(): return models.about(root)
    @app.put('/api/models', **api)
    def choose_model(ear: str = Body(), own: str = Body('', max_length=300)):
        if ear not in models.MODELS or ear == 'own' and not own.strip(): raise HTTPException(400, 'Write the name or the folder of your model.')
        models.choose(root, ear, own); return models.about(root)
    @app.post('/api/models/get', **api)
    def get_model(): models.get(root); return models.about(root)

    @app.post('/api/jobs/{id}/versions/{n}/open', **api)
    def open_version(id: str, n: int): package.open_folder(folder(id, n)); return {}
    def send(p, kind):
        if not p.is_file(): raise HTTPException(404, 'This file is not there any more.')
        return FileResponse(p, media_type=kind)
    @app.get('/api/jobs/{id}/versions/{n}/part/{i}', **api)
    def part(id: str, n: int, i: int): return send(folder(id, n) / 'parts' / f'part_{i:02d}.mp4', 'video/mp4')
    @app.get('/api/jobs/{id}/versions/{n}/picture/{i}', **api)
    def picture(id: str, n: int, i: int): folder(id, n); return send(root / id / 'work' / f'v{n}' / f'picture_{i}.jpg', 'image/jpeg')
    @app.get('/api/jobs/{id}/versions/{n}/report', **api)
    def report(id: str, n: int): return send(folder(id, n) / 'report.html', 'text/html')
    app.mount('/', StaticFiles(directory=PAGES)) if PAGES.is_dir() else None
    app.state.live = live; return app

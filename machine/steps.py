"""What happens in the night, in order. Each step reads what the one before it wrote."""
import json, time
from . import check, edit, listen, media, package, render, rules, shorts, subs, words, xmeml
from .edit import Edit
from .jobs import many, write_json
from .runner import Problem, Step

def footage(job):
    """looks for every file each time, also when the step itself is skipped after a restart"""
    out = []
    for f in job.files:
        if f.kind in ('camera', 'sound'):
            gone = [p for p in f.paths if not p.is_file()]; f.error = f'{gone[0].name} is not there any more' if gone else '' if f.error.endswith('any more') else f.error
        out.append([f.id, f.kind, f.label, f.error, [(str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in f.paths if p.is_file()]])
    return out

def check_files(c):
    j = c.job; lost = [f for f in j.files if f.error.endswith('any more')]
    if not j.of('camera'): raise Problem(' '.join(f'{f.error}.' for f in lost) or 'There is no camera file.')
    for f in lost: c.problem(f.error, 'Worked without it. Plug the drive in and make a new version if you need it.')
    for i, f in enumerate(j.of('camera') + j.of('sound')):
        for p in f.paths:
            try: media.probe(p)
            except media.Unreadable as e: raise Problem(f'{p.name} cannot be read: {e.reason}.')
        c.progress(i / len(j.files))
    if j.order['subs'] or shorts.wanted(j.order): words.ready(words.chosen(j.order, words.card()))
    if any(m.hdr for f in j.of('camera') for m in f.media) and not render.hdr_works(): c.problem('Some footage is HDR and will look grey in the videos', 'This ffmpeg cannot convert it: it was built without zscale. The project is not affected.')

def save(c, name, e): e.save(c.work_dir / f'{name}.json')
def load(c, name): return Edit.load(c.work_dir / f'{name}.json')
def heard(c): d = json.loads((c.work_dir / 'voices.json').read_text()); return [tuple(t) for t in d['turns']], [tuple(q) for q in d['quiet']]

def sync(c):
    angles, sounds = listen.sync(c.job, c)
    if not angles: raise Problem('No camera could be lined up with the others.')
    save(c, 'sync', Edit(c.job.rate, c.job.size, [], angles, sounds))

def voices(c):
    e = load(c, 'sync'); t = listen.turns(e, c.job, c) if e.source_sound else []
    c.progress(.6); write_json(c.work_dir / 'voices.json', {'turns': t, 'quiet': listen.quiet(e, c.job, c) if e.source_sound else []})

def make_words(c):
    e = load(c, 'sync'); t, q = heard(c); rules.gains(e, t); words.ready(words.chosen(c.job.order, words.card())); W = words.listen(e, c.job, t, q, c); words.save(c.work_dir / 'words.json', W)
    if not W: c.problem('No words were understood', 'Check the spoken language in the order. You can still type the subtitles.')

def subtitles(c):
    subs.first(c)

def parts(c):
    e = load(c, 'sync'); e.parts = rules.parts(e, c.job, *heard(c))
    if len(e.parts) < c.job.order['parts']: c.problem(f'Only {many(len(e.parts), "part")} could be made', 'The recording is too short for more.')
    save(c, 'parts', e)

def pictures(c):
    e = load(c, 'parts'); rules.pictures(e, c.job, *heard(c), c.problem); bad = edit.validate(e, c.job)
    if bad: raise RuntimeError('; '.join(bad[:5]))
    save(c, 'pictures', e)

def sound(c):
    e = load(c, 'pictures'); t, _ = heard(c); rules.gains(e, t); listen.levels(e, c.job, t, c); save(c, 'sound', e)

def videos(c):
    e = load(c, 'sound'); level = []; real = c.progress; e.save(c.version_dir / 'edit.json')
    for i in range(len(e.parts)):
        c.progress = lambda x, i=i: real((i + x) / len(e.parts)); level.append(render.part(e, c.job, i, check.video(c.version_dir, i), c))
        c.run([media.tool('ffmpeg'), '-v', 'error', '-y', '-ss', f'{edit.length(e.parts[i]) / rules.fps(e) / 3:.2f}', '-i', check.video(c.version_dir, i), '-frames:v', '1', '-vf', 'scale=480:-2', c.work_dir / f'picture_{i + 1}.jpg'])
    write_json(c.work_dir / 'levels.json', level)

def projects(c, to=None, bleeps=None, tone=None):
    e = load(c, 'sound'); level = json.loads((c.work_dir / 'levels.json').read_text()); spots = {}
    for _, i, x in package.doubts(e): spots.setdefault(i, []).append((x.at, x.reason))
    for name in ('premiere', 'edius'):
        if c.job.order[name]: xmeml.write(e, c.job, (to or c.version_dir) / f'{name}.xml', level, shorts.for_project(c), spots, bleeps, tone)
def projects_again(c):
    """beside the finished videos; the first project stays as it was, somebody may be working in it"""
    b, tone = subs.bleeps(c); projects(c, c.version_dir / 'final', b, tone)

def self_check(c): write_json(c.work_dir / 'findings.json', [vars(f) for f in [*check.version(c.version_dir, load(c, 'sound'), c.job, c), *shorts.look_again(c)]])

def report(c): package.finish(c.version_dir, [check.Finding(**f) for f in json.loads((c.work_dir / 'findings.json').read_text())], load(c, 'sound'), c.r.problems, c.job, shorts.listed(c))

def pick(*keys): return lambda job: [job.order.get(k) for k in keys]
STEPS = [
    Step('Check files', 'Reads every file', check_files, footage),
    Step('Sync', 'Lines up cameras and sound, corrects clocks that drift', sync),
    Step('Who speaks', 'Marks each voice and every pause', voices),
    Step('Parts', 'Splits the talk in its pauses and shortens long ones', parts, pick('parts', 'pauses', 'numbers')),
    Step('Pictures', 'Switches cameras by who speaks', pictures, pick('pace', 'numbers')),
    Step('Sound', 'Evens out the voices and turns closed microphones down', sound),
    Step('Videos', 'Makes the finished videos', videos),
    Step('Projects', 'Writes the project files', projects, pick('premiere', 'edius')),
    Step('Self-check', 'Looks for missing files, black pictures, silence and wrong lengths', self_check),
    Step('Report', 'Writes down where to look first', report),
]
REUSE, MARKS = ('sync', 'voices', 'words'), ('check_files', 'sync', 'who_speaks', 'words')                                                   # a new version starts from these when the footage is the same

def plan(job):
    out = list(STEPS)
    o = job.order; add = lambda after, *s: out.insert(next(i for i, x in enumerate(out) if x.name == after) + 1, Step(*s))
    if o['subs'] or shorts.wanted(o): add('Who speaks', 'Words', 'Writes down every word with its time', make_words, pick('lang', 'ear', 'own', 'known'))
    if o['subs'] or any((job.dir / 'work').glob('v*/touched_*')): add('Projects', 'Subtitles', 'Puts the words into subtitles', subtitles)
    if shorts.wanted(o): add('Sound', 'Moments', 'Picks the shorts and finds where to crop', lambda c: shorts.moments(c, load(c, 'sound'), *heard(c)), pick('shorts', 'len', 'writer', 'upright')); add('Videos', 'Shorts', 'Makes the upright videos', shorts.videos, pick('caps'))
    return out

def finishing(burn): return [Step('Finished videos', 'Puts in the bleeps and subtitles', lambda c: subs.finish(c, burn), lambda job: time.time()), Step('Project with bleeps', 'Writes the project once more, with the bleeps in it', projects_again)]       # always done again

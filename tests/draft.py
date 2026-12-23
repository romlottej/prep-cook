"""The simplest valid edit: everything synced at zero, equal parts, a new angle every 8 seconds."""
from fractions import Fraction
from machine import edit
from machine.edit import Angle, Cut, Edit, Part, Sound, Span

def make(job):
    e = Edit(job.rate, job.size, [], [Angle(f.id, 0) for f in job.of('camera')], [])
    e.source_sound = [Sound(f.id, 0, f.label) for f in job.of('sound')] or [Sound(f.id, 0) for f in job.of('camera') if f.media[0].channels][:1]
    end = max(edit.bounds(e, job, a)[1] for a in e.angles); n = job.order['parts']; step = 8 * round(Fraction(*e.rate)); marks = [end * i // n for i in range(n + 1)]; k = 0
    for i, (a, b) in enumerate(zip(marks, marks[1:])):
        cuts = []
        for t in range(a, b, step):
            to = min(t + step, b); fits = [x.file_id for x in e.angles if edit.bounds(e, job, x)[0] <= t and to <= edit.bounds(e, job, x)[1]]
            pick = fits[k % len(fits)] if fits else max(e.angles, key=lambda x: edit.bounds(e, job, x)[1]).file_id
            k += 1
            if not cuts or cuts[-1].angle != pick: cuts.append(Cut(t - a, pick, 'stand-in', .5))
        e.parts.append(Part(f'Part {i + 1}', [Span(a, b)], cuts))
    return e

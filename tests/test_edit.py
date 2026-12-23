import pytest
import draft
from machine import edit
from machine.edit import Angle, Cut, Edit, Part, Sound, Span

def ready(job, clip, cams=2, seconds=20, **k):
    job.add([clip(f'cam{chr(65 + i)}.mp4', seconds=seconds, cam=i + 1, **k) for i in range(cams)]); return job

def simple(job):
    a, b = job.files
    return Edit((25, 1), (640, 360), [Part('Part 1', [Span(0, 100), Span(150, 300)], [Cut(0, a.id, 'start', 1.0), Cut(80, b.id, 'voice', .9)])],
                [Angle(a.id, 0), Angle(b.id, 10)], [Sound(a.id, 0, '')])

def test_round_trip(job, clip, tmp_path):
    e = simple(ready(job, clip)); e.save(tmp_path / 'edit.json')
    assert Edit.load(tmp_path / 'edit.json') == e

def test_a_good_edit_has_no_faults(job, clip): assert edit.validate(simple(ready(job, clip)), job) == []

@pytest.mark.parametrize('break_it,word', [
    (lambda e: e.parts[0].spans.__setitem__(1, Span(90, 300)), 'overlap'),
    (lambda e: e.parts[0].spans.reverse(), 'order'),
    (lambda e: e.parts[0].cuts.append(Cut(250, e.angles[0].file_id, 'x', 1)), 'outside'),
    (lambda e: e.parts[0].cuts.append(Cut(120, 'nobody', 'x', 1)), 'unknown'),
    (lambda e: e.parts[0].cuts.__setitem__(0, Cut(0, e.angles[1].file_id, 'x', 1)), 'no picture'),      # B starts at 10
    (lambda e: e.parts[0].cuts.__setitem__(0, Cut(5, e.angles[0].file_id, 'x', 1)), 'first'),
])
def test_validate_finds(job, clip, break_it, word):
    e = simple(ready(job, clip)); break_it(e)
    assert any(word in x for x in edit.validate(e, job)), edit.validate(e, job)

def test_pieces_cross_a_split_recording(job, clip):
    a, b = clip('C1.mp4', tc='10:00:00:00', cam=1), clip('C2.mp4', tc='10:00:04:00', cam=1)
    f, = job.add([a, b])
    e = Edit((25, 1), (640, 360), [], [Angle(f.id, 20)], [])
    assert [(p.at, p.path, p.start, p.length) for p in edit.pieces(e, job, e.angles[0], 90, 130)] == [(0, a, 70, 30), (30, b, 0, 10)]

def test_pieces_skip_where_nothing_was_recorded(job, clip):
    f, = job.add([clip('camA.mp4')]); e = Edit((25, 1), (640, 360), [], [Angle(f.id, 20)], [])
    assert [(p.at, p.start, p.length) for p in edit.pieces(e, job, e.angles[0], 0, 200)] == [(20, 0, 100)]

def test_drift_moves_the_source_by_whole_frames(job, clip):
    f, = job.add([clip('camA.mp4', seconds=20)]); e = Edit((25, 1), (640, 360), [], [Angle(f.id, 0, drift=.01)], [])
    ps = edit.pieces(e, job, e.angles[0], 0, 400)
    assert ps[0].start == 0 and ps[-1].start + ps[-1].length == 404 and all(x.at + x.length == y.at for x, y in zip(ps, ps[1:]))

@pytest.mark.parametrize('cams,parts', [(1, 1), (2, 3), (3, 5)])
def test_draft_is_valid(job, clip, cams, parts):
    ready(job, clip, cams); job.order['parts'] = parts; e = draft.make(job)
    assert edit.validate(e, job) == [] and len(e.parts) == parts and all(c.reason == 'stand-in' for p in e.parts for c in p.cuts)
    spans = [s for p in e.parts for s in p.spans]                      # everything exactly once
    assert spans[0].start == 0 and spans[-1].end == 500 and all(x.end == y.start for x, y in zip(spans, spans[1:]))
    assert len({c.angle for p in e.parts for c in p.cuts}) == cams

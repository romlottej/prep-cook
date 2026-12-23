import pytest
from machine import edit, rules
from machine.edit import Angle, Edit, Sound, Span
from test_xmeml import fake

def shoot(job, cams=('Guest', 'Host', 'Wide'), seconds=600):
    c = [fake(job, f'/x/{n}{i}.mp4', seconds, (25, 1)) for i, n in enumerate(cams)]
    for f, n in zip(c, cams): f.label = n
    m = [fake(job, f'/x/{n}.wav', seconds, (25, 1), 'sound') for n in ('Guest', 'Host')]
    return Edit((25, 1), (1920, 1080), [], [Angle(f.id, 0) for f in c], [Sound(f.id, 0, f.label) for f in m]), {n: f.id for f, n in zip(c, cams)}
def shown(e, i, f): return [c for c in e.parts[i].cuts if c.at <= f][-1].angle
def shots(e, i=0):
    c = e.parts[i].cuts; return [(x.angle, y - x.at, x.reason) for x, y in zip(c, [c.at for c in c[1:]] + [edit.length(e.parts[i])])]
def seen(e, f): return sum(n for a, n, _ in shots(e) if a == f)

TALK = [(0, 1500, 0), (1510, 3200, 1), (3205, 3220, 0), (3225, 5000, 1), (5010, 5100, 0), (5110, 9000, 1), (9010, 15000, 0)]

def make(job, turns=TALK, cams=('Guest', 'Host', 'Wide'), quiet=(), pauses='keep', parts=1, pace='normal', seconds=600):
    e, id = shoot(job, cams, seconds); job.order |= {'parts': parts, 'pauses': pauses, 'pace': pace}; note = []
    e.parts = rules.parts(e, job, turns, list(quiet)); rules.pictures(e, job, turns, list(quiet), lambda *a: note.append(a)); assert edit.validate(e, job) == []; return e, id, note

def test_speaker_is_shown_and_opening_is_wide(job):
    e, id, note = make(job); s = shots(e)
    assert s[0][0] == id['Wide'] and s[0][1] <= 200 and not note
    at = lambda f: shown(e, 0, f)
    good = sum(at(f) == id[('Guest', 'Host')[p]] for a, b, p in TALK for f in range(a, b, 25)); total = sum(len(range(a, b, 25)) for a, b, _ in TALK)
    assert .72 <= good / total <= .92                                                # measured: usually 75-88 %

def test_a_short_yes_gets_no_cut(job):
    e, id, _ = make(job); assert not any(3195 <= c.at <= 3235 and c.angle == id['Guest'] for c in e.parts[0].cuts)

def test_no_flicker_and_no_endless_shot(job):
    e, id, _ = make(job); s = shots(e)
    assert min(n for _, n, _ in s) >= 30 and max(n for a, n, _ in s) <= 45 * 25
    assert all(30 <= n <= 58 for a, n, r in s if r == 'listener')                     # 1.2 to 2.3 s
    assert all(a != b for (a, *_), (b, *_) in zip(s, s[1:]))

def test_cuts_do_not_always_sit_on_the_voice(job):
    turns = [(i * 200, i * 200 + 195, i % 2) for i in range(70)]; e, id, _ = make(job, turns); off = {c.at - round(c.at / 200) * 200 for c in e.parts[0].cuts if c.reason == 'voice'}
    assert len(off) >= 4 and min(off) >= -10 and max(off) <= 25

def test_the_same_job_gives_the_same_cut(job, tmp_path):
    from machine import jobs
    other = jobs.create(tmp_path, 'x'); assert make(job)[0].parts == make(other)[0].parts

def test_both_talking_is_wide(job):
    e, id, _ = make(job, [(0, 2000, 0), (1800, 4000, 1), (1800, 2000, 0)]); assert shown(e, 0, 1900) == id['Wide']

def test_pace(job, tmp_path):
    from machine import jobs
    n = {p: len(make(jobs.create(tmp_path, p), pace=p)[0].parts[0].cuts) for p in ('calm', 'normal', 'lively')}; assert n['calm'] < n['normal'] < n['lively']

def test_long_pauses_are_shortened(job):
    q = [(1000, 1100), (3000, 3030), (6000, 6250)]
    e, *_ = make(job, quiet=q, pauses='calm'); s = e.parts[0].spans
    gone = [(a.end, b.start) for a, b in zip(s, s[1:])]
    assert len(gone) == 2 and all(any(qa + 4 <= x and y <= qb - 4 and (qb - qa) - (y - x) == 18 for qa, qb in q) for x, y in gone)
    assert len(make(job, quiet=q, pauses='keep')[0].parts[0].spans) == 1

def test_quiet_start_and_end_go_away(job):
    t = [(1000, 5000, 0), (5010, 14000, 1)]; e, *_ = make(job, t, quiet=[(0, 1000), (14000, 15000)], pauses='calm'); s = e.parts[0].spans
    assert 980 <= s[0].start <= 995 and 14010 <= s[-1].end <= 14040

def test_a_removed_pause_is_hidden_by_another_angle(job):
    q = [(12000, 12100)]; e, id, _ = make(job, quiet=q, pauses='calm'); j = edit.length(e.parts[0]) - (15000 - e.parts[0].spans[-1].start)
    assert shown(e, 0, j - 1) != shown(e, 0, j)

def test_parts_split_in_a_pause(job):
    e, *_ = make(job, quiet=[(5000, 5040), (7300, 7400), (11000, 11060)], parts=2)
    assert len(e.parts) == 2 and 7300 <= e.parts[0].spans[-1].end <= 7400 and e.parts[0].spans[-1].end <= e.parts[1].spans[0].start

def test_more_parts_than_pauses(job): assert len(make(job, parts=5)[0].parts) == 5

def test_unknown_camera_names_are_reported(job):
    e, id, note = make(job, cams=('Camera A', 'Camera B', 'Wide')); assert note and shown(e, 0, 1000) in (id['Camera A'], id['Wide'], id['Camera B'])

def test_one_camera_cuts_in_closer(job):
    e, id, _ = make(job, cams=('Camera A',)); z = {c.zoom for c in e.parts[0].cuts}
    assert z == {1.0, 1.15} and max(b.at - a.at for a, b in zip(e.parts[0].cuts, e.parts[0].cuts[1:])) <= 45 * 25

def test_camera_that_stopped_is_not_used(job):
    e, id = shoot(job); job.order |= {'parts': 1, 'pauses': 'keep', 'pace': 'normal'}; f = job.file(id['Host']); f.media[0].frames = 5000
    e.parts = rules.parts(e, job, TALK, []); rules.pictures(e, job, TALK, [], lambda *a: None); assert edit.validate(e, job) == []

def test_nobody_detected_still_gives_an_edit(job): e, *_ = make(job, []); assert len(e.parts[0].cuts) > 5

def test_gains_open_the_right_microphone(job):
    e, _ = shoot(job); rules.gains(e, TALK); at = lambda t: [i for a, i in e.gains if a <= t][-1]
    assert at(0) == 0 and at(1510) == 1 and at(3210) in (0, -1) and at(8000) == 1 and e.gains == sorted(e.gains)

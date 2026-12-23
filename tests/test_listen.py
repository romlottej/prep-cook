import numpy as np, pytest
from machine import listen
from machine.edit import Edit, Sound, Angle
from made_up_talk import conversation, record

TURNS = [(1, 9, 0), (9.4, 15, 1), (15.3, 16, 0), (16.2, 30, 1), (33, 41, 0), (41.2, 50, 1), (50.4, 58, 0)]
@pytest.fixture(scope='module')
def talk(): return conversation(TURNS, 60)

def shoot(job, clip, talk, drift=0.):
    return job.add([clip('camA.mp4', seconds=50, size='320x180', audio=record(talk, (.3, .25), 3.0, drift, 50, .01, 1, 900)), clip('camB.mp4', seconds=40, size='320x180', audio=record(talk, (.2, .3), 12.52, 0, 40, .01, 2, 1500)),
                    clip('mic_guest.wav', video=False, seconds=60, audio=record(talk, (1, .08), 0, 0, 60, seed=3)), clip('mic_host.wav', video=False, seconds=60, audio=record(talk, (.05, .5), 0, 0, 60, seed=4))])

def test_sync_finds_each_offset(job, clip, ctx, talk):
    a, b, g, h = shoot(job, clip, talk); angles, sounds = listen.sync(job, ctx)
    assert {x.file_id: x.offset for x in angles} == {a.id: 75, b.id: 313} and {x.file_id: (x.offset, x.person, x.drift) for x in sounds} == {g.id: (0, 'Guest', 0), h.id: (0, 'Host', 0)}
    assert not ctx.r.problems

def test_drift_is_measured(job, clip, ctx, talk):      # 15 times worse than a bad recorder; must end up under half a frame
    a, *_ = shoot(job, clip, talk, drift=.0015); angles, _ = listen.sync(job, ctx); x = next(x for x in angles if x.file_id == a.id)
    assert abs(x.drift - .0015) * 50 < .02 and abs(x.offset - 75) <= 1

def test_a_file_from_another_day_is_not_forced_in(job, clip, ctx, talk):
    shoot(job, clip, talk); x, = job.add([clip('camC.mp4', seconds=30, size='320x180', audio=record(conversation([(1, 29, 1)], 30, seed=9), (.3, .3), 0, 0, 30, .01, 7))])
    angles, _ = listen.sync(job, ctx)
    assert x.id not in {a.file_id for a in angles} and any('camC.mp4' in p['title'] for p in ctx.r.problems)

def test_camera_without_sound_uses_time_code(job, clip, ctx, talk):
    a, = job.add([clip('camA.mp4', seconds=50, size='320x180', tc='10:00:00:00', audio=record(talk, (.3, .3), 0, 0, 50, seed=1))])
    b, = job.add([clip('camB.mp4', seconds=30, size='320x180', tc='10:00:08:00', audio=np.zeros(30 * 48000, np.float32))])
    angles, _ = listen.sync(job, ctx)
    assert {x.file_id: x.offset for x in angles} == {a.id: 0, b.id: 200}

def test_only_silent_cameras_stop_with_a_reason(job, clip, ctx):
    from machine.runner import Problem
    job.add([clip('camA.mp4', audio=np.zeros(4 * 48000, np.float32)), clip('camB.mp4', audio=np.zeros(4 * 48000, np.float32))])
    angles, _ = listen.sync(job, ctx); assert len(angles) == 1 and ctx.r.problems

def test_turns_from_one_microphone_each(job, clip, ctx, talk):
    *_, g, h = shoot(job, clip, talk); e = Edit((25, 1), (320, 180), [], *listen.sync(job, ctx)); t = listen.turns(e, job, ctx)
    at = np.full(1500, -1)
    for a, b, p in t: at[a:b] = p
    truth = np.full(1500, -1)
    for a, b, p in TURNS: truth[round(a * 25):round(b * 25)] = p
    m = truth >= 0
    assert (at[m] == truth[m]).mean() > .95 and (at[760:815] == -1).all()           # the 3 s pause at 30 stays empty

def test_quiet_places(job, clip, ctx, talk):
    shoot(job, clip, talk); e = Edit((25, 1), (320, 180), [], *listen.sync(job, ctx)); q = listen.quiet(e, job, ctx)
    long = [(a, b) for a, b in q if b - a > 50]
    assert len(long) == 1 and abs(long[0][0] - 750) < 8 and abs(long[0][1] - 825) < 8

def test_levels_make_voices_equal(job, clip, ctx, talk):
    shoot(job, clip, talk); e = Edit((25, 1), (320, 180), [], *listen.sync(job, ctx)); listen.levels(e, job, listen.turns(e, job, ctx), ctx)
    l = [s.level for s in e.source_sound]; assert 1.6 < l[1] / l[0] < 2.4

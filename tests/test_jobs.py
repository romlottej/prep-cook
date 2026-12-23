import json, os
import pytest
from machine import jobs, media

def test_guess_kinds():
    want = {'podcast_camA_0001.mp4': ('camera', 'Camera A', True), 'podcast_camB_0001.mp4': ('camera', 'Camera B', True), 'podcast_wide_0001.mp4': ('camera', 'Wide', True),
            'mic_guest.wav': ('sound', 'Guest', True), 'mic_host.wav': ('sound', 'Host', True), 'broll_cellar_01.mp4': ('broll', '', True), 'intro_music.wav': ('music', '', True),
            'C0042.mp4': ('camera', 'Camera C', False), 'logo.png': ('logo', '', True), 'notes.txt': ('skip', '', True), 'vendég.wav': ('sound', 'Guest', True), 'show_final.mp4': ('old', '', True)}
    taken = []
    for name, (kind, label, sure) in want.items():
        got = jobs.guess(name, taken)
        assert got == (kind, label, sure), name
        taken.append(got[1])

def test_hungarian_name(clip, job):
    p = clip('Bor & pince #1 őű.mp4')
    f, = job.add([p]); job.save()
    again = jobs.Job.load(job.dir)
    assert again.name == 'Bor & pince' and again.files[0].paths == [p]
    m = media.probe(again.files[0].paths[0])
    assert (m.frames, m.rate, m.width, m.height, m.channels, m.variable_rate) == (100, (25, 1), 640, 360, 1, False)

def test_folder_is_searched_and_repeat_ignored(clip, job):
    a = clip('camA.mp4'); (a.parent / '.hidden.mp4').write_bytes(b'x')
    assert len(job.add([a.parent])) == 1 and job.add([a]) == [] and len(job.files) == 1

def test_split_recording(clip, job):
    a, b, c = clip('C0001.mp4', tc='10:00:00:00'), clip('C0002.mp4', tc='10:00:04:00'), clip('C0003.mp4', tc='11:00:00:00')
    job.add([b, a, c])
    assert [f.paths for f in job.files] == [[a, b], [c]]

def test_no_time_code_stays_two_files(clip, job):
    job.add([clip('C0001.mp4'), clip('C0002.mp4')])
    assert len(job.files) == 2

def test_save_is_atomic(job, monkeypatch):
    job.save(); before = (job.dir / 'job.json').read_text()
    job.name = 'Changed'
    monkeypatch.setattr(os, 'replace', lambda *a: (_ for _ in ()).throw(RuntimeError('power cut')))
    with pytest.raises(RuntimeError): job.save()
    assert (job.dir / 'job.json').read_text() == before and json.loads(before)['name'] == 'Bor & pince'

def test_unreadable_file(tmp_path, job):
    p = tmp_path / 'camA.mp4'; p.write_text('hello')
    with pytest.raises(media.Unreadable) as e: media.probe(p)
    assert e.value.path == p
    job.add([p])
    assert any(i.state == 'stop' and 'camA.mp4' in i.title for i in jobs.shopping(job))

def test_no_camera_blocks(clip, job):
    job.add([clip('mic_guest.wav', video=False)])
    assert any(i.state == 'stop' and 'camera' in i.title.lower() for i in jobs.shopping(job))

def test_guesses_block_until_accepted(clip, job):
    job.add([clip('camA.mp4')])
    assert [i for i in jobs.shopping(job) if i.state == 'stop']
    for f in job.files: f.accepted = True
    assert not [i for i in jobs.shopping(job) if i.state == 'stop']

def test_two_jobs_with_the_same_name(tmp_path):
    a, b = jobs.create(tmp_path, 'Bor?'), jobs.create(tmp_path, 'Bor?')
    assert a.dir != b.dir and '?' not in a.dir.name and not jobs.create(tmp_path, 'con').dir.name.lower() == 'con'

def test_one_upright_phone_does_not_turn_the_video(job, clip):
    up = job.add([clip('phone.mp4', size='360x640')])[0]; assert job.size == (360, 640)
    up.media[0].width, up.media[0].height = 2160, 3840; assert job.size == (1080, 1920)
    job.add([clip('camA.mp4')]); assert job.size == (640, 360)

import hashlib, json, sys
import numpy as np, pytest
import draft
from machine import check, edit, package, render, steps
from machine.edit import Angle, Cut, Edit, Part, Sound, Span
from machine.runner import Runner
from made_up_talk import conversation, record
from test_runner import wait

TURNS = [(1, 5, 0), (5.3, 9, 1), (9.2, 12, 0), (14.6, 18, 1), (18.2, 21, 0)]
def shoot(job, clip):
    t = conversation(TURNS, 22)
    job.add([clip('guest_cam.mp4', seconds=20, size='320x180', cam=1, audio=record(t, (.3, .2), 1.0, 0, 20, .01, 1)), clip('host_cam.mp4', seconds=21, size='320x180', cam=2, audio=record(t, (.2, .3), 0, 0, 21, .01, 2)),
             clip('mic_guest.wav', video=False, seconds=22, audio=record(t, (1, .08), 0, 0, 22, seed=3)), clip('mic_host.wav', video=False, seconds=22, audio=record(t, (.08, 1), 0, 0, 22, seed=4))])
    for f, n in zip(job.files, ('Guest', 'Host', 'Guest', 'Host')): f.label, f.accepted = n, True
    job.save(); return job
def cook(job, limit=60):
    v = package.new_version(job); r = Runner(job, steps.STEPS, v.name); r.start(); s = wait(r, 'done', 'error', limit=limit); assert s['state'] == 'done', s; return v, s
def hashes(d): return {p.relative_to(d): hashlib.md5(p.read_bytes()).hexdigest() for p in d.rglob('*') if p.is_file()}

def test_whole_night_and_versions_never_change(job, clip):
    shoot(job, clip); job.order |= {'parts': 2, 'edius': True}; v1, s = cook(job)
    assert sorted(str(p.relative_to(v1)) for p in v1.rglob('*') if p.is_file()) == ['edit.json', 'edius.xml', 'parts/part_01.mp4', 'parts/part_02.mp4', 'premiere.xml', 'report.html', 'report.json', 'version.json']
    assert v1.parent.parent == job.files[0].paths[0].parent and s['of'] == len(steps.STEPS)
    e = Edit.load(v1 / 'edit.json'); assert edit.validate(e, job) == [] and {c.angle for p in e.parts for c in p.cuts} == {'f1', 'f2'} and sum(edit.length(p) for p in e.parts) < 21 * 25
    before = hashes(v1); job.order |= {'parts': 1, 'pauses': 'keep', 'edius': False}; v2, _ = cook(job)
    assert v2.name == 'v2' and hashes(v1) == before and len(list((v2 / 'parts').iterdir())) == 1 and not (v2 / 'edius.xml').exists()
    assert [v['n'] for v in package.versions(job)] == [2, 1] and package.versions(job)[1]['order']['parts'] == 2

def test_a_second_version_with_nothing_changed_is_complete(job, clip):
    shoot(job, clip); job.order['parts'] = 1; cook(job); v2, _ = cook(job); assert (v2 / 'parts' / 'part_01.mp4').exists() and (v2 / 'report.html').exists()

def bad_video(job, clip, ctx, black=None, hole=None, seconds=12):
    t = np.arange(seconds * 48000) / 48000; x = .2 * np.sin(2 * np.pi * 440 * t)
    if hole: x[(t >= hole[0]) & (t < hole[1])] = 0
    a, = job.add([clip('camA.mp4', seconds=seconds, size='320x180', black=black, audio=x)]); e = Edit((25, 1), (320, 180), [Part('Part 1', [Span(0, seconds * 25)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(a.id, 0)])
    d = ctx.version_dir; render.part(e, job, 0, d / 'parts' / 'part_01.mp4', ctx); return d, e

def test_check_finds_black(job, clip, ctx):
    f, = check.version(*bad_video(job, clip, ctx, black=(5, 7)), job); assert f.part == 'Part 1' and abs(f.at - 5) < .1 and 'black' in f.text.lower()
def test_check_finds_silence(job, clip, ctx):
    f, = check.version(*bad_video(job, clip, ctx, hole=(4, 8)), job); assert abs(f.at - 4) < .2 and 'sound' in f.text.lower()
def test_check_finds_a_wrong_length(job, clip, ctx):
    d, e = bad_video(job, clip, ctx); e.parts[0].spans[0].end = 250; f, = check.version(d, e, job); assert f.level == 'fail' and 'length' in f.text
def test_check_finds_a_missing_video(job, clip, ctx):
    d, e = bad_video(job, clip, ctx); (d / 'parts' / 'part_01.mp4').unlink(); assert check.version(d, e, job)[0].level == 'fail'
def test_a_good_video_has_no_findings(job, clip, ctx): d, e = bad_video(job, clip, ctx); assert check.version(d, e, job) == []

def test_vanished_file_is_named(job, clip):
    shoot(job, clip); gone = job.files[3].paths[0]; gone.unlink(); package.new_version(job); r = Runner(job, steps.STEPS, 'v1'); r.start(); s = wait(r, 'done', 'error', limit=60)
    assert s['state'] == 'done' and any('mic_host.wav' in p['title'] for p in s['problems']) and 'mic_host.wav' in (r.version_dir / 'report.html').read_text()

def test_all_cameras_gone_stops_at_once(job, clip):
    shoot(job, clip); [f.paths[0].unlink() for f in job.files[:2]]; package.new_version(job); r = Runner(job, steps.STEPS, 'v1'); r.start(); assert 'guest_cam.mp4' in wait(r, 'error', limit=5)['message']

def test_report_order(tmp_path, job):
    e = Edit((25, 1), (320, 180), [Part('Part <1>', [Span(0, 1000)], [Cut(0, 'a', 'start', .9), Cut(100, 'a', 'guess', .5), Cut(2 * 25, 'a', 'worse guess', .3)])], [], [])
    package.finish(tmp_path, [check.Finding('look', 'Part 1', 3, 'quiet'), check.Finding('fail', 'Part 1', 0, 'broken')], e, [{'title': 'mic.wav is silent', 'text': '', 'step': 'Sync'}], job)
    r = json.loads((tmp_path / 'report.json').read_text()); assert [x['title'].split(',')[0] for x in r['look']] == ['broken', 'mic.wav is silent', 'quiet', 'Worse guess', 'Guess'] and r['look'][3]['where'] == 'Part <1>, 0:02'
    h = (tmp_path / 'report.html').read_text(); assert 'Part &lt;1&gt;' in h and '—' not in h

@pytest.mark.parametrize('system,want', [('win32', None), ('darwin', 'open'), ('linux', 'xdg-open')])
def test_open_folder_command(tmp_path, monkeypatch, system, want):
    got = []; monkeypatch.setattr(sys, 'platform', system); monkeypatch.setattr(package.subprocess, 'Popen', lambda c, **k: got.append(c)); monkeypatch.setattr(package.os, 'startfile', lambda p: got.append([None, str(p)]), raising=False)
    package.open_folder(tmp_path); assert got == [[want, str(tmp_path)]]

def test_unwritable_footage_folder_falls_back(job, clip, monkeypatch):
    shoot(job, clip); job.files[0].paths[0].parent.chmod(0o555)
    try: assert package.new_version(job) == job.dir / 'versions' / 'v1'
    finally: job.files[0].paths[0].parent.chmod(0o755)

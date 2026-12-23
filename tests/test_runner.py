import errno, json, subprocess, sys, time
from pathlib import Path
from machine.runner import Context, Problem, Runner, Step
from machine import jobs

def wait(r, *states, limit=60):
    end = time.time() + limit
    while time.time() < end:
        if r.status()['state'] in states: return r.status()
        time.sleep(.02)
    raise AssertionError(r.status())

def steps(log, n=5, **fns):
    def make(i):
        def fn(ctx):
            with open(log, 'a') as f: f.write(f'{i}\n')
            if str(i) in fns: fns[str(i)](ctx)
        return fn
    return [Step(f's{i}', 'text', make(i), (lambda job: job.order['parts']) if i == 3 else (lambda job: 0)) for i in range(1, n + 1)]

def ran(log): return [int(x) for x in Path(log).read_text().split()]

def test_resume_after_kill(tmp_path, job):
    job.save(); log = tmp_path / 'log'
    code = f'''
import sys, time; sys.path.insert(0, {str(Path(__file__).parents[1])!r}); sys.path.insert(0, {str(Path(__file__).parent)!r})
from test_runner import *
r = Runner(jobs.Job.load(Path({str(job.dir)!r})), steps({str(log)!r}, **{{'3': lambda c: time.sleep(60)}}), 'v1'); r.start(); time.sleep(60)'''
    p = subprocess.Popen([sys.executable, '-c', code])
    while not log.exists() or len(ran(log)) < 3: time.sleep(.05); assert p.poll() is None
    p.kill(); p.wait(); log.unlink()
    r = Runner(job, steps(log), 'v1'); r.start(); s = wait(r, 'done')
    assert ran(log) == [3, 4, 5] and s['of'] == 5

def test_changed_order_reruns(tmp_path, job):
    log = tmp_path / 'log'
    r = Runner(job, steps(log), 'v1'); r.start(); wait(r, 'done')
    job.order['parts'] = 7; log.unlink()
    r = Runner(job, steps(log), 'v1'); r.start(); wait(r, 'done')
    assert ran(log) == [3, 4, 5]

def test_problem_does_not_stop(tmp_path, job):
    r = Runner(job, steps(tmp_path / 'log', **{'2': lambda c: c.problem('One microphone is silent', 'mic_guest.wav')}), 'v1'); r.start(); s = wait(r, 'done')
    assert s['problems'] == [{'title': 'One microphone is silent', 'text': 'mic_guest.wav', 'step': 's2'}]
    again = Runner(job, steps(tmp_path / 'log'), 'v1'); again.start()
    assert wait(again, 'done')['problems'] == s['problems']          # kept when the step is skipped

def test_exception_is_plain(tmp_path, job):
    r = Runner(job, steps(tmp_path / 'log', **{'2': lambda c: 1 / 0}), 'v1'); r.start(); s = wait(r, 'error')
    assert s['name'] == 's2' and s['message'] and 'Traceback' not in json.dumps(s)
    assert 'ZeroDivisionError' in (job.dir / 'work' / 'v1' / 'log.txt').read_text()

def test_disk_full(tmp_path, job):
    def full(ctx):
        with ctx.whole(ctx.version_dir / 'a.mp4') as p:
            p.write_bytes(b'half'); raise OSError(errno.ENOSPC, 'No space left on device')
    r = Runner(job, steps(tmp_path / 'log', **{'3': full}), 'v1'); r.start(); s = wait(r, 'error')
    assert s['message'] == 'The disk is full.'
    assert sorted(p.name for p in (job.dir / 'work' / 'v1').glob('*.done.json')) == ['s1.done.json', 's2.done.json']
    assert not list(r.version_dir.iterdir())

def test_problem_text_is_shown(tmp_path, job):
    def gone(ctx): raise Problem('camA.mp4 is not there any more.')
    r = Runner(job, steps(tmp_path / 'log', **{'1': gone}), 'v1'); r.start()
    assert wait(r, 'error')['message'] == 'camA.mp4 is not there any more.'

def test_pause_and_stop(tmp_path, job):
    seen = []
    def slow(ctx):
        for i in range(500): ctx.progress(i / 500); seen.append(i); time.sleep(.01)
    r = Runner(job, steps(tmp_path / 'log', **{'2': slow}), 'v1'); r.start()
    while len(seen) < 5: time.sleep(.01)
    r.pause(); time.sleep(.05); n = len(seen); time.sleep(.15)
    assert len(seen) == n and r.status()['state'] == 'pause'
    r.resume(); time.sleep(.1); assert len(seen) > n
    r.stop(); s = wait(r, 'stopped')
    assert not (job.dir / 'work' / 'v1' / 's2.done.json').exists() and 0 < s['progress'] < 1

def test_pause_holds_a_child_program(tmp_path, job):
    out = tmp_path / 'ticks'
    code = f"import time\nwhile True:\n open({str(out)!r}, 'a').write('x'); time.sleep(.01)"
    r = Runner(job, steps(tmp_path / 'log', **{'1': lambda c: c.run([sys.executable, '-c', code])}), 'v1'); r.start()
    while not out.exists() or out.stat().st_size < 3: time.sleep(.02)
    r.pause(); time.sleep(.3); n = out.stat().st_size; time.sleep(.3)
    assert out.stat().st_size == n
    r.stop(); wait(r, 'stopped')                                      # also ends the child
    n = out.stat().st_size; time.sleep(.2); assert out.stat().st_size == n

def test_two_writers_do_not_fight(tmp_path, job, monkeypatch):
    import threading
    monkeypatch.setattr(jobs.os, 'fsync', lambda f: None)            # the disk would only slow the race down
    r = Runner(job, steps(tmp_path / 'log'), 'v1'); r.work_dir.mkdir(parents=True); err = []
    def write():
        try: [r.note() for _ in range(150)]
        except Exception as e: err.append(e)
    ts = [threading.Thread(target=write) for _ in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]; assert not err, err[0]

def test_the_pc_stays_awake_only_while_a_job_runs(tmp_path, job, monkeypatch):
    from contextlib import contextmanager
    from machine import runner
    seen = []
    @contextmanager
    def fake(): seen.append('on'); yield; seen.append('off')
    monkeypatch.setattr(runner, 'awake', fake); r = Runner(job, steps(tmp_path / 'log', n=1, **{'1': lambda c: seen.append('step')}), 'v1'); r.start(); wait(r, 'done'); r.thread.join(5)
    assert seen == ['on', 'step', 'off']

def test_awake_leaves_nothing_behind():
    from machine import runner
    with runner.awake(): pass

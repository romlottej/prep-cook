"""Runs the steps of one version. A finished step leaves a done mark, so a crash or a power cut costs one step at most."""
import errno, hashlib, json, re, subprocess, sys, threading, time, traceback
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import psutil
from .jobs import write_json
from .media import FLAGS

class Problem(Exception): """stops the step; the text is shown to the user as it is"""
class Stopped(Exception): pass

def remove(path):
    """Windows holds a file for a moment after its program was ended. What is still left is removed at the next start."""
    for _ in range(50):
        try: return Path(path).unlink(missing_ok=True)
        except PermissionError: time.sleep(.1)

@contextmanager
def awake():
    """the PC must not fall asleep while a job runs. The screen may."""
    if sys.platform == 'win32':
        import ctypes; state = ctypes.windll.kernel32.SetThreadExecutionState; state(0x80000001)      # holds for this thread
        try: yield
        finally: state(0x80000000)
        return
    try: p = subprocess.Popen(['caffeinate', '-i', 'cat'] if sys.platform == 'darwin' else ['systemd-inhibit', '--what=idle:sleep', '--who=Long Form Video Drafter', '--why=A job is running', 'cat'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError: p = None                                             # no such tool on this system
    try: yield
    finally:
        if p: p.stdin.close(); p.wait()                                 # cat ends with its input, also when this program dies

@dataclass
class Step:
    name: str
    text: str
    fn: Callable
    inputs: Callable = lambda job: 0         # what this step depends on besides the steps before it

class Context:
    def __init__(self, runner): self.r = runner; self.job, self.version_dir, self.work_dir = runner.job, runner.version_dir, runner.work_dir
    def should_stop(self): return self.r.want == 'stop'
    def progress(self, part):
        """0..1. Waits here while paused, leaves the step when stopped."""
        self.r.part = float(part); self.wait()
    def wait(self):
        while self.r.want == 'pause': time.sleep(.05)
        if self.r.want == 'stop': raise Stopped
    def problem(self, title, text=''): self.r.problems.append({'title': title, 'text': text, 'step': self.r.now.name}); self.r.note()
    @contextmanager
    def whole(self, path):
        """gives a temporary name; the real file appears only when it is complete"""
        path = Path(path); tmp = path.with_name(path.stem + '.partial' + path.suffix); path.parent.mkdir(parents=True, exist_ok=True)
        try: yield tmp; tmp.replace(path)
        finally: remove(tmp)
    def popen(self, cmd, **k):
        """a child program that pauses and stops together with the job"""
        self.wait(); p = subprocess.Popen([str(c) for c in cmd], **({'stdin': subprocess.DEVNULL} | k), **FLAGS); self.r.children.append(p); return p
    def run(self, cmd, **k):
        p = self.popen(cmd, stdout=k.pop('stdout', subprocess.PIPE), stderr=subprocess.PIPE, **k); out, err = p.communicate(); self.done(p, err); return out, err
    def children_done(self, p):
        if p in self.r.children: self.r.children.remove(p)
    def done(self, p, err=b''):
        if p in self.r.children: self.r.children.remove(p)
        if self.should_stop(): raise Stopped
        if p.returncode:
            err = err.decode('utf-8', 'replace')
            if re.search('No space left|not enough space|disk full', err, re.I): raise OSError(errno.ENOSPC, 'disk')
            raise RuntimeError(f'{Path(str(p.args[0])).name} failed: {err[-1500:]}')

class Runner:
    def __init__(self, job, steps, version, turn=None):
        self.pen = threading.Lock()
        self.turn, self.waiting = turn or threading.Lock(), False           # one heavy job at a time; the others wait here
        self.job, self.steps, self.version = job, steps, version
        self.version_dir, self.work_dir = job.versions_dir / version, job.dir / 'work' / version
        self.state, self.want, self.i, self.part, self.message, self.now = 'idle', 'run', 0, 0.0, '', steps[0]
        self.problems, self.children, self.started, self.finished, self.thread = [], [], None, None, None

    def start(self):
        for d in (self.version_dir, self.work_dir): d.mkdir(parents=True, exist_ok=True)
        for d in (self.version_dir, self.work_dir):
            for p in d.rglob('*.partial*'): p.unlink(missing_ok=True)
        self.want, self.state, self.problems, self.started, self.finished = 'run', 'run', [], time.time(), None; self.message = ''
        self.thread = threading.Thread(target=self._go, daemon=True); self.thread.start()
    def pause(self):
        if self.state == 'run': self.want = self.state = 'pause'; self._each('suspend'); self.note()
    def resume(self):
        if self.state == 'pause': self.want = self.state = 'run'; self._each('resume'); self.note()
        elif self.state in ('stopped', 'error'): self.start()
    def stop(self):
        self.want = 'stop'; self._each('kill')
    def _each(self, what):
        for p in list(self.children):
            try: q = psutil.Process(p.pid); all_ = [q, *q.children(recursive=True)]        # on Windows ffmpeg is often started by a small launcher
            except psutil.Error: continue
            for q in all_:
                try: getattr(q, what)()
                except psutil.Error: pass

    def status(self):
        return {'state': self.state, 'step': self.i, 'of': len(self.steps), 'name': self.now.name, 'text': self.now.text, 'progress': self.part, 'problems': list(self.problems),
                'message': self.message, 'started': self.started, 'finished': self.finished, 'version': self.version, 'waiting': self.waiting, 'steps': [s.name for s in self.steps]}
    def note(self, **k):
        with self.pen: write_json(self.work_dir / 'state.json', self.status() | k)
    def mark(self, s): return self.work_dir / (re.sub(r'\W+', '_', s.name.lower()) + '.done.json')

    def _go(self):
        with awake(): self._steps()
    def _steps(self):
        key = ''; fresh = False; mine = False
        try:
            self.waiting = True; self.note()
            while not (mine := self.turn.acquire(timeout=.1)):
                if self.want == 'stop': raise Stopped
            self.waiting = False
            for self.i, self.now in enumerate(self.steps):
                s = self.now; self.part = 0.0
                key = hashlib.sha256((key + s.name + json.dumps(s.inputs(self.job), sort_keys=True, default=str)).encode()).hexdigest()
                try: old = json.loads(self.mark(s).read_text(encoding='utf-8'))
                except (OSError, ValueError): old = {}
                if old.get('key') == key and not fresh: self.problems += old['problems']; continue
                fresh = True; self.mark(s).unlink(missing_ok=True); self.note(); before = len(self.problems)
                c = Context(self); c.wait(); s.fn(c); c.wait()
                self.part = 1.0; write_json(self.mark(s), {'key': key, 'problems': self.problems[before:]})
            end = 'done'
        except Stopped: end = 'stopped'
        except Problem as e: end, self.message = 'error', str(e)
        except Exception as e:
            end = 'error'
            self.message = 'The disk is full.' if isinstance(e, OSError) and (e.errno == errno.ENOSPC or getattr(e, 'winerror', 0) in (39, 112)) else f'“{self.now.name}” failed ({type(e).__name__}). The details are in log.txt in the work folder of the job.'
            try:
                with open(self.work_dir / 'log.txt', 'a', encoding='utf-8') as f: f.write(f'{time.ctime()} {self.now.name}\n{traceback.format_exc()}\n')
            except OSError: pass
        self.waiting = False; self._each('kill'); self.children.clear();
        if mine: self.turn.release()
        self.finished = time.time()
        try: self.note(state=end)
        except OSError: pass
        self.state = end                                             # last, so nobody starts a new run while files are still written

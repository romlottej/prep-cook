"""A job is a folder: job.json, work/, versions/. Footage stays where it is and is only ever read."""
import json, os, re, unicodedata
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path
from . import media

VIDEO = {'.mp4', '.mov', '.mxf', '.mts', '.m2ts', '.m4v', '.avi', '.mkv', '.lrf'}
SOUND = {'.wav', '.mp3', '.aac', '.flac', '.m4a', '.aif', '.aiff'}
PICTURE = {'.png', '.svg', '.psd', '.ai', '.jpg', '.jpeg'}
ORDER = {'parts': 2, 'premiere': True, 'edius': False, 'out': 'footage', 'pauses': 'calm', 'pace': 'normal', 'subs': False, 'lang': 'auto', 'ear': 'auto', 'own': '', 'writer': 'auto', 'known': '', 'shorts': 0, 'len': 60, 'upright': False, 'caps': True, 'style': 'std', 'numbers': {}}
SURE = {'camera': r'cam|wide|total|close', 'sound': r'mic|lav|rec|zoom|guest|host|vend[eé]g', 'logo': 'logo'}

@dataclass
class Item: state: str; title: str; text: str

@dataclass
class File:
    id: str
    paths: list
    kind: str
    label: str
    sure: bool
    accepted: bool = False
    size: int = 0
    media: list = field(default_factory=list)       # one Media per path
    error: str = ''
    @property
    def name(self): return self.paths[0].name

def guess(name, taken=()):
    n = unicodedata.normalize('NFC', name).lower(); ext = Path(n).suffix
    if ext in PICTURE: kind = 'logo'
    elif ext in SOUND: kind = 'music' if re.search('music|zene|intro|song', n) else 'sound'
    elif ext not in VIDEO: kind = 'skip'
    elif re.search('final|kesz|kész|export|master', n): kind = 'old'
    elif re.search('b-?roll|vago|vágó|detail|insert', n): kind = 'broll'
    else: kind = 'camera'
    label = ''
    if kind == 'camera':
        label = 'Wide' if re.search('wide|total', n) and 'Wide' not in taken else next(x for i in range(702) if (x := 'Camera ' + (chr(64 + i // 26) if i >= 26 else '') + chr(65 + i % 26)) not in taken)
    if kind == 'sound': label = 'Guest' if re.search('guest|vend[eé]g', n) else 'Host' if re.search('host|m[uű]sorvezet', n) else ''
    return kind, label, bool(re.search(SURE.get(kind, ''), n))

def slug(name):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', ' ', unicodedata.normalize('NFC', name)); s = re.sub(r'\s+', ' ', s).strip(' .')[:60].strip(' .') or 'job'
    return s + ' job' if re.fullmatch(r'(con|prn|aux|nul|com\d|lpt\d)(\..*)?', s, re.I) else s

def write_json(path, data):
    """whole or not at all, also when the power goes"""
    tmp = Path(str(path) + '.partial')
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

@dataclass
class Job:
    dir: Path
    name: str
    files: list = field(default_factory=list)
    order: dict = field(default_factory=lambda: dict(ORDER))
    out: str = ''               # versions folder, fixed when the first version starts
    next_id: int = 1

    @classmethod
    def load(cls, dir):
        d = json.loads((Path(dir) / 'job.json').read_text(encoding='utf-8')); fs = []
        for f in d['files']:
            f['paths'] = [Path(p) for p in f['paths']]
            f['media'] = [media.Media(**(m | {'rate': tuple(m['rate'])})) for m in f['media']]; fs.append(File(**f))
        return cls(Path(dir), d['name'], fs, ORDER | d['order'], d.get('out', ''), d.get('next_id', len(fs) + 1))

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        fs = [asdict(f) | {'paths': [str(p) for p in f.paths]} for f in self.files]
        write_json(self.dir / 'job.json', {'name': self.name, 'files': fs, 'order': self.order, 'out': self.out, 'next_id': self.next_id})

    def file(self, id): return next((f for f in self.files if f.id == id), None)
    def of(self, kind): return [f for f in self.files if f.kind == kind and not f.error]

    @property
    def rate(self):
        """the rate most of the camera footage has"""
        n = {}
        for f in self.of('camera'):
            for m in f.media: n[m.rate] = n.get(m.rate, 0) + m.seconds
        return max(n, key=n.get) if n else (25, 1)

    @property
    def size(self):
        s = [(m.width, m.height) for f in self.of('camera') for m in f.media]
        w, h = max([x for x in s if x[0] >= x[1]] or s, key=lambda x: x[0] * x[1], default=(1920, 1080))         # one upright phone does not turn the whole talk upright
        return ((1920, 1080) if w >= h else (1080, 1920)) if w * h > 1920 * 1080 else (w // 2 * 2, h // 2 * 2)

    def add(self, paths):
        known = {p for f in self.files for p in f.paths}; found = []
        for p in map(Path, paths):
            inside = sorted(x for x in p.rglob('*') if x.is_file() and not any(q.startswith('.') for q in x.relative_to(p).parts)) if p.is_dir() else [p]
            found += [x for x in inside if x not in known and x not in found]
        new = []
        for p in sorted(found, key=lambda p: (str(p.parent), p.name)):
            kind, label, sure = guess(p.name, [f.label for f in self.files + new]); m, err = [], ''
            if kind not in ('logo', 'skip'):
                try: m = [media.probe(p)]
                except media.Unreadable as e: err = e.reason
            if m and kind in ('camera', 'broll', 'old') and not m[0].frames: kind, label, sure = 'sound', '', False
            last = new[-1] if new else None
            if last and m and self._goes_on(last, p, m[0]):
                last.paths.append(p); last.media += m; last.size += p.stat().st_size; continue
            new.append(File(f'f{self.next_id}', [p], kind, label, sure, False, p.stat().st_size if p.exists() else 0, m, err)); self.next_id += 1
        self.files += new; return new

    def set_kind(self, f, kind):
        f.kind, f.accepted, f.label = kind, True, ''
        if kind not in ('logo', 'skip') and not f.media:
            try: f.media, f.error = [media.probe(p) for p in f.paths], ''
            except media.Unreadable as e: f.error = e.reason
        if kind == 'camera': f.label = guess('x.mp4', [x.label for x in self.files])[1]

    @staticmethod
    def _goes_on(f, path, m):
        """the camera split one recording: same folder and picture, and the time code runs on"""
        if f.kind != 'camera' or not f.media: return False
        a = f.media[-1]
        if f.paths[-1].parent != path.parent or (a.rate, a.width, a.height) != (m.rate, m.width, m.height) or not a.start_tc or not m.start_tc: return False
        return abs(media.tc_frame(m.start_tc, m.rate) - media.tc_frame(a.start_tc, a.rate) - a.frames) <= 1

    @property
    def versions_dir(self): return Path(self.out) if self.out else self.dir / 'versions'

def create(root, name):
    root = Path(root); base = slug(name); d = root / base; i = 2
    while d.exists(): d = root / f'{base} {i}'; i += 1
    j = Job(d, name.strip()); j.save(); return j

def many(n, one, more=None): return f'{n} {one if n == 1 else more or one + "s"}'

def shopping(job):
    cam, snd, br = (len(job.of(k)) for k in ('camera', 'sound', 'broll')); L = []
    if not cam: L.append(Item('stop', 'No camera file', 'Nothing can be made without at least one.'))
    else: L.append(Item('ok', many(cam, 'camera'), 'With one angle it can only cut in closer. That needs a sharp 4K picture.' if cam == 1 else 'Enough to switch between angles.'))
    L.append(Item('ok', many(snd, 'sound file'), 'One microphone per person gives the best camera switching.') if snd else Item('miss', 'separate sound', 'It will use the camera sound.'))
    L.append(Item('ok', many(br, 'b-roll clip'), 'Put in a sorted bin in the project.') if br else Item('miss', 'b-roll', 'Cuts are hidden with other angles instead.'))
    for k, t in (('music', 'music'), ('logo', 'logo')):
        L.append(Item('ok', t.capitalize(), 'Put in a bin in the project.') if job.of(k) else Item('miss', t, 'You can add it in the project.'))
    for f in job.files:
        if f.error and f.kind != 'skip': L.append(Item('stop', f'{f.name} cannot be read', f'{f.error[0].upper()}{f.error[1:]}. Remove it or set it to “Leave out”.'))
    g = sum(not f.accepted for f in job.files)
    if g: L.append(Item('stop', many(g, 'guess', 'guesses') + ' to check', 'Accept them, or change the wrong ones.'))
    return L

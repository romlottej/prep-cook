"""edit.json -> FCP7 XML, which Premiere imports (and EDIUS says it does). One sequence per part, all cameras synced under the cut."""
import html, os, re, urllib.parse, uuid
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from . import edit
from .edit import CLOSED, Cut, Edit, Part, Span
from .jobs import File
from .media import probe, tc_frame

BINS = [('camera', 'Cameras'), ('sound', 'Sound'), ('broll', 'B-roll'), ('music', 'Music'), ('logo', 'Logo')]
esc = lambda s: html.escape(str(s), quote=False)

def url(p):
    """the way Premiere writes paths; D:\\x becomes D%3a/x"""
    p = str(p).replace('\\', '/')
    if len(p) > 1 and p[1] == ':': return 'file://localhost/' + p[0] + '%3a' + urllib.parse.quote(p[2:], safe='/')
    if p.startswith('//'): return 'file:' + urllib.parse.quote(p, safe='/')                    # Windows network drive
    return 'file://localhost' + urllib.parse.quote(p, safe='/')
def path_of(u):
    p = urllib.parse.unquote(u.removeprefix('file://localhost').removeprefix('file:'))
    return Path(p[1:] if re.match(r'/[A-Za-z]:', p) else p)

def rate_xml(rate):
    r = Fraction(*rate); return f'<rate><timebase>{round(r)}</timebase><ntsc>{"FALSE" if r.denominator == 1 else "TRUE"}</ntsc></rate>'
def tc_xml(rate, text='00:00:00:00'):
    return f'<timecode>{rate_xml(rate)}<string>{text}</string><frame>{tc_frame(text, rate)}</frame><displayformat>{"DF" if ";" in text else "NDF"}</displayformat></timecode>'

class Writer:
    def __init__(self, e, job): self.e, self.job, self.files, self.n, self.rate = e, job, {}, 0, rate_xml(e.rate); self.base = Fraction(*e.rate); self.fill = False

    def file(self, path, m):
        """the whole description the first time, only the id after that"""
        if path in self.files: return f'<file id="{self.files[path]}"/>'
        fid = self.files[path] = f'file-{len(self.files) + 1}'; name = re.split(r'[\\/]', str(path))[-1]
        if m is None: return f'<file id="{fid}"><name>{esc(name)}</name><pathurl>{esc(url(path))}</pathurl>{self.rate}<duration>1</duration>{tc_xml(self.e.rate)}<media><video/></media></file>'
        rate = m.rate if m.frames else self.e.rate; x = ''
        if m.frames: x += f'<video><samplecharacteristics>{rate_xml(rate)}<width>{m.width}</width><height>{m.height}</height><anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance></samplecharacteristics></video>'
        if m.channels: x += f'<audio><samplecharacteristics><depth>16</depth><samplerate>{m.sample_rate}</samplerate></samplecharacteristics><channelcount>{m.channels}</channelcount></audio>'
        n = m.frames or int(m.seconds * self.base)
        return f'<file id="{fid}"><name>{esc(name)}</name><pathurl>{esc(url(path))}</pathurl>{rate_xml(rate)}<duration>{n}</duration>{tc_xml(rate, m.start_tc if m.frames and m.start_tc else "00:00:00:00")}<media>{x}</media></file>'

    def scale(self, m, zoom=1.0, crop=None, piece=None, t=0.0):
        """Premiere shows a clip at its own size; this makes it fit the sequence, or fill it around one spot. A spot that moves becomes keyframes; t: seconds from the cut to this piece"""
        w, h = self.e.size; zoom *= edit.keys(crop)[0][3]; v = (min if crop is None else max)(w / m.width, h / m.height) * zoom if m.width else 1; move = ''
        if crop is not None:                                 # how far the clip is moved, counted in clip widths
            def at(s): x, y, _ = edit.spot(crop, s); f = lambda c, n, size: max(-(n * v - size) / 2, min((n * v - size) / 2, (.5 - c) * n * v)) / n; return f'<horiz>{f(x, m.width, w):.5f}</horiz><vert>{f(y, m.height, h):.5f}</vert>'
            r = float(self.base); K = edit.keys(crop); marks = sorted({0, piece.length - 1, *(round((k[0] - t) * r) for k in K if 0 < (k[0] - t) * r < piece.length - 1)}) if piece and len(K) > 1 else []
            frames = ''.join(f'<keyframe><when>{piece.start + n}</when><value>{at(t + n / r)}</value></keyframe>' for n in marks); move = f'<parameter authoringApp="PremierePro"><parameterid>center</parameterid><name>Center</name><value>{at(t)}</value>{frames}</parameter>'
        v *= 100
        if abs(v - 100) < .01 and not move: return ''
        return ('<filter><effect><name>Basic Motion</name><effectid>basic</effectid><effectcategory>motion</effectcategory><effecttype>motion</effecttype><mediatype>video</mediatype>'
                f'<parameter authoringApp="PremierePro"><parameterid>scale</parameterid><name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax><value>{v:.2f}</value></parameter>{move}</effect></filter>')

    def clip(self, id, f, piece, at, on=True, channel=0, extra='', attr=''):
        m = f.media[piece.index]; name = re.split(r'[\\/]', str(piece.path))[-1]
        kind = f'<sourcetrack><mediatype>audio</mediatype><trackindex>{channel}</trackindex></sourcetrack>' if channel else '<alphatype>none</alphatype><pixelaspectratio>square</pixelaspectratio><anamorphic>FALSE</anamorphic>'
        return (f'<clipitem id="{id}"{attr}><masterclipid>master-{f.id}-{piece.index}</masterclipid><name>{esc(name)}</name><enabled>{"TRUE" if on else "FALSE"}</enabled><duration>{max(int(m.seconds * self.base), piece.start + piece.length)}</duration>{self.rate}'
                f'<start>{at}</start><end>{at + piece.length}</end><in>{piece.start}</in><out>{piece.start + piece.length}</out>{kind}{self.file(piece.path, m)}{extra}</clipitem>')
    def id(self): self.n += 1; return f'clipitem-{self.n}'

    def picture_tracks(self, part):
        """the cut on top, every camera whole and synced below; the originals, so all of it can be moved and changed"""
        top = [(at + p.at, p, c) for c, nxt in zip(part.cuts, [c.at for c in part.cuts[1:]] + [edit.length(part)]) for at, a, b in edit.clock_ranges(part, c.at, nxt) for p in edit.pieces(self.e, self.job, self.e.angle(c.angle), a, b)]
        out = ''.join(self.clip(self.id(), self.job.file(c.angle), p, at, extra=self.scale(self.job.file(c.angle).media[p.index], c.zoom, c.crop, p, (at - c.at) / float(self.base)) + (f'<comments><mastercomment1>{esc(c.reason)}</mastercomment1></comments>' if c.reason else '')) for at, p, c in top)
        yield out
        for a in self.e.angles:
            yield ''.join(self.clip(self.id(), self.job.file(a.file_id), p, at + p.at, on=False, extra=self.scale(self.job.file(a.file_id).media[p.index], crop=.5 if self.e.size[0] < self.e.size[1] and self.fill else None)) for at, x, y in edit.clock_ranges(part, 0, edit.length(part)) for p in edit.pieces(self.e, self.job, a, x, y))

    def sound_tracks(self, part, level, mute=()):
        """mute: [(first, last)] frames of the part where every voice is silent, because a bleep sounds"""
        out, t = [], 0
        for i, s in enumerate(self.e.source_sound):
            f = self.job.file(s.file_id); ch = min(2, max((m.channels for m in f.media), default=1)); tracks = [[] for _ in range(ch)]; t += ch
            for at, x, y in edit.clock_ranges(part, 0, edit.length(part)):
                edges = [x + m - at for r in mute for m in r]
                for a, b, on in ((u, v, on) for a, b, on in edit.open_mics(self.e, i, x, y) for g in [sorted({a, b, *(m for m in edges if a < m < b)})] for u, v in zip(g, g[1:])):
                    for p in edit.pieces(self.e, self.job, s, a, b):
                        ids = [self.id() for _ in range(ch)]; k = len(tracks[0]) + 1
                        vol = 0 if any(m <= at + a - x < n for m, n in mute) else min(3.98, level * s.level * (1 if on else CLOSED))
                        fx = f'<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory><effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter authoringApp="PremierePro"><parameterid>level</parameterid><name>Level</name><valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{vol:.5f}</value></parameter></effect></filter>'
                        links = ''.join(f'<link><linkclipref>{x}</linkclipref><mediatype>audio</mediatype><trackindex>{t - ch + 1 + j}</trackindex><clipindex>{k}</clipindex></link>' for j, x in enumerate(ids)) if ch == 2 else ''
                        for j in range(ch): tracks[j].append(self.clip(ids[j], f, p, at + a - x + p.at, channel=j + 1, extra=fx + links, attr=' premiereChannelType="stereo"' if ch == 2 else ''))
            for j, items in enumerate(tracks):
                attr = f' currentExplodedTrackIndex="{j}" totalExplodedTrackCount="2" premiereTrackType="Stereo"' if ch == 2 else ''
                out.append(f'<track{attr}>{"".join(items)}<enabled>TRUE</enabled><locked>FALSE</locked><outputchannelindex>{j + 1}</outputchannelindex></track>')
        if mute: f = self.job.file('bleep'); out.append('<track>' + ''.join(self.clip(self.id(), f, edit.Piece(0, f.paths[0], 0, b - a), a, channel=1) for a, b in mute) + '<enabled>TRUE</enabled><locked>FALSE</locked><outputchannelindex>1</outputchannelindex></track>')
        return ''.join(out)

    def sequence(self, part, number, level, spots=(), mute=()):
        w, h = self.e.size; n = edit.length(part)
        v = ''.join(f'<track>{t}<enabled>TRUE</enabled><locked>FALSE</locked></track>' for t in self.picture_tracks(part))
        return (f'<sequence id="sequence-{number}"><uuid>{uuid.uuid4()}</uuid><duration>{n}</duration>{self.rate}<name>{esc(part.name)}</name><media><video><format><samplecharacteristics>{self.rate}<width>{w}</width><height>{h}</height><anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio><fielddominance>none</fielddominance><colordepth>24</colordepth></samplecharacteristics></format>{v}</video>'
                f'<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics></format><outputs><group><index>1</index><numchannels>2</numchannels><downmix>0</downmix><channel><index>1</index></channel><channel><index>2</index></channel></group></outputs>{self.sound_tracks(part, level, mute)}</audio></media>{tc_xml(self.e.rate)}'
                + ''.join(f'<marker><name>Look here</name><comment>{esc(why)}</comment><in>{at}</in><out>-1</out></marker>' for at, why in spots) + '</sequence>')

    def bins(self):
        out = ''
        for kind, name in BINS:
            clips = ''
            for f in self.job.of(kind):
                for i, p in enumerate(f.paths):
                    m = f.media[i] if f.media else None; mid = f'master-{f.id}-{i}'; n = max(1, int(m.seconds * self.base)) if m else 1; label = re.split(r'[\\/]', str(p))[-1]; tr = ''
                    item = lambda ch: f'<track><clipitem id="{self.id()}"><masterclipid>{mid}</masterclipid><name>{esc(label)}</name>{self.rate}{self.file(p, m)}' + (f'<sourcetrack><mediatype>audio</mediatype><trackindex>{ch}</trackindex></sourcetrack>' if ch else '') + '</clipitem></track>'
                    if not m or m.frames: tr += f'<video>{item(0)}</video>'
                    if m and m.channels: tr += '<audio>' + ''.join(item(c + 1) for c in range(min(2, m.channels))) + '</audio>'
                    clips += f'<clip id="{mid}"><uuid>{uuid.uuid4()}</uuid><masterclipid>{mid}</masterclipid><ismasterclip>TRUE</ismasterclip><duration>{n}</duration>{self.rate}<name>{esc(label)}</name><media>{tr}</media></clip>'
            if clips: out += f'<bin><name>{name}</name><children>{clips}</children></bin>'
        return out

def uncut(e, job):
    """everything on the clock where a camera ran, first camera on top"""
    b = [edit.bounds(e, job, a) for a in e.angles]; lo, hi = min(x for x, _ in b), max(y for _, y in b)
    return Part('Synced, uncut', [Span(lo, hi)], [Cut(0, e.angles[0].file_id, '', 1)])

def write(e, job, path, levels=None, more=(), spots=None, bleeps=None, tone=None):
    """more: [(Edit, levels)] with another picture size, put behind the parts. spots, bleeps: by the number of the video; shorts start at 101"""
    spots, bleeps = spots or {}, bleeps or {}
    if bleeps: job = type(job)(job.dir, job.name, [*job.files, File('bleep', [tone], 'sound', 'Bleep', True, True, 0, [probe(tone)])], job.order)
    w = Writer(e, job); levels = levels or [1.0] * len(e.parts); parts = [*zip(e.parts, levels), (uncut(e, job), 1.0)]
    body = w.bins() + ''.join(w.sequence(p, i + 1, l, spots.get(i + 1, ()), bleeps.get(i + 1, ()) if p in e.parts else ()) for i, (p, l) in enumerate(parts)); k = len(parts)
    for x, lv in more:
        w.e, w.fill = Edit(x.rate, x.size, x.parts, e.angles, x.source_sound, x.gains), True                 # also the wide shot, which the machine does not use
        for i, (p, l) in enumerate(zip(x.parts, lv)): k += 1; body += w.sequence(p, k, l, (), bleeps.get(101 + i, ()))
    text = f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4"><project><name>{esc(job.name)}</name><children>{body}</children></project></xmeml>\n'
    ET.fromstring(text.encode()); tmp = Path(str(path) + '.partial'); tmp.write_text(text, encoding='utf-8'); tmp.replace(path)

def validate(path, files=True):
    """hard checks for what Premiere refuses. files=False: do not look for the footage"""
    root = ET.parse(path).getroot(); err, defined = [], set()
    for f in root.iter('file'):
        if len(f):
            if f.get('id') in defined: err.append(f'file {f.get("id")} is described twice')
            defined.add(f.get('id')); u = f.findtext('pathurl') or ''
            if not u.isascii() or ' ' in u: err.append(f'path is not encoded: {u}')
            if [t for t in ('name', 'rate', 'duration', 'timecode', 'media') if f.find(t) is None]: err.append(f'file {u} is not fully described')
            if files and not path_of(u).exists(): err.append(f'{f.findtext("name")} is missing')
        elif f.get('id') not in defined: err.append(f'file {f.get("id")} is used before it is described')
    ids = [c.get('id') for c in root.iter('clipitem')]
    if len(ids) != len(set(ids)): err.append('a clip id is used twice')
    for s in root.iter('sequence'):
        n = int(s.findtext('duration')); want = ET.tostring(s.find('rate'))
        for t in s.iter('track'):
            end = 0
            for c in t.findall('clipitem'):
                a, b, i, o, d = (int(c.findtext(k)) for k in ('start', 'end', 'in', 'out', 'duration')); who = f'{s.findtext("name")}, {c.findtext("name")} at {a}'
                if ET.tostring(c.find('rate')) != want: err.append(f'{who}: wrong rate')
                if a < end: err.append(f'{who}: overlaps the clip before it')
                if o - i != b - a: err.append(f'{who}: length differs')
                if not 0 <= i < o <= d: err.append(f'{who}: in/out outside the file')
                if b > n: err.append(f'{who}: ends after the sequence')
                end = b
            if any(l.findtext('linkclipref') not in ids for l in t.iter('link')): err.append('a link points nowhere')
    return err

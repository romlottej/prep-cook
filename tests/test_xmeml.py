import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
import pytest
import draft
from machine import edit, jobs, media, xmeml
from machine.edit import Angle, Cut, Edit, Part, Sound, Span

def write(e, job, tmp_path, **k):
    p = tmp_path / 'premiere.xml'; xmeml.write(e, job, p, **k); return ET.parse(p).getroot(), p
def seqs(root): return {s.findtext('name'): s for s in root.iter('sequence')}
def items(track): return [(int(c.findtext('start')), int(c.findtext('end')), int(c.findtext('in')), int(c.findtext('out'))) for c in track.findall('clipitem')]
def fake(job, name, seconds, rate, kind='camera', channels=1):
    """a long recording that exists only on paper"""
    v = kind == 'camera'; m = media.Media(round(seconds * Fraction(*rate)) if v else 0, rate, 1920 * v, 1080 * v, channels, 48000, seconds * 48000, None, False)
    f = jobs.File(f'f{len(job.files) + 1}', [Path(name)], kind, Path(name).stem, True, True, 1, [m]); job.files.append(f); return f

@pytest.mark.parametrize('rate,tb,ntsc', [('25', '25', 'FALSE'), ('30000/1001', '30', 'TRUE'), ('50', '50', 'FALSE'), ('24000/1001', '24', 'TRUE')])
def test_valid_for_rates(job, clip, tmp_path, rate, tb, ntsc):
    job.add([clip('camA.mp4', rate=rate), clip('camB.mp4', rate=rate), clip('mic_guest.wav', video=False), clip('intro_music.wav', video=False)])
    root, p = write(draft.make(job), job, tmp_path)
    assert xmeml.validate(p) == []
    assert all((s.findtext('rate/timebase'), s.findtext('rate/ntsc')) == (tb, ntsc) for s in root.iter('sequence'))
    assert [b.findtext('name') for b in root.iter('bin')] == ['Cameras', 'Sound', 'Music']
    assert list(seqs(root)) == ['Part 1', 'Part 2', 'Synced, uncut']

def two(job, clip):
    a, b = job.add([clip('camA.mp4', seconds=20), clip('camB.mp4', seconds=20)])
    return Edit((25, 1), (640, 360), [Part('Part 1', [Span(20, 120), Span(150, 300)], [Cut(0, a.id, '', 1), Cut(80, b.id, '', 1), Cut(200, a.id, '', 1)])], [Angle(a.id, 0), Angle(b.id, 7)], [Sound(a.id, 0)])

def test_cut_frames_match(job, clip, tmp_path):
    root, _ = write(two(job, clip), job, tmp_path)
    v1 = seqs(root)['Part 1'].find('media/video/track')
    assert items(v1) == [(0, 80, 20, 100), (80, 100, 93, 113), (100, 200, 143, 243), (200, 250, 250, 300)]

def test_all_cameras_below(job, clip, tmp_path):
    root, _ = write(two(job, clip), job, tmp_path); v1, *rest = seqs(root)['Part 1'].findall('media/video/track')
    assert len(rest) == 2 and all(c.findtext('enabled') == 'FALSE' for t in rest for c in t.findall('clipitem'))
    at = lambda t, f: next((c.findtext('name'), f - int(c.findtext('start')) + int(c.findtext('in'))) for c in t.findall('clipitem') if int(c.findtext('start')) <= f < int(c.findtext('end')))
    for f in range(250): assert at(v1, f) in [at(t, f) for t in rest]

def test_mixed_rates(job, tmp_path):
    a, b = fake(job, '/x/a.mp4', 700, (25, 1)), fake(job, '/x/b.mp4', 700, (30000, 1001))
    e = Edit((25, 1), (1920, 1080), [Part('Part 1', [Span(0, 17500)], [Cut(0, a.id, '', 1), Cut(15000, b.id, '', 1)])], [Angle(a.id, 0), Angle(b.id, 0)], [Sound(a.id, 0)])
    root, p = write(e, job, tmp_path)
    assert xmeml.validate(p, files=False) == []
    f = next(f for f in root.iter('file') if f.findtext('name') == 'b.mp4')
    assert (f.findtext('rate/timebase'), f.findtext('rate/ntsc'), f.findtext('duration')) == ('30', 'TRUE', '20979')
    s, end, i, o = items(seqs(root)['Part 1'].find('media/video/track'))[1]
    assert abs(i / 25 - 600) <= 1 / 25

def test_paths(job, tmp_path):
    a = fake(job, '/x/Bor & pince #1 őű.mp4', 10, (25, 1)); b = fake(job, 'D:\\Munka\\Bor & pince.mp4', 10, (25, 1))
    e = Edit((25, 1), (1920, 1080), [Part('Part 1', [Span(0, 100)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0), Angle(b.id, 0)], [])
    root, _ = write(e, job, tmp_path)
    assert {f.findtext('pathurl') for f in root.iter('file') if len(f)} == {'file://localhost/x/Bor%20%26%20pince%20%231%20%C5%91%C5%B1.mp4', 'file://localhost/D%3a/Munka/Bor%20%26%20pince.mp4'}

def test_split_recording_order(job, clip, tmp_path):
    f, = job.add([clip('C1.mp4', tc='10:00:00:00'), clip('C2.mp4', tc='10:00:04:00')])
    root, p = write(Edit((25, 1), (640, 360), [Part('Part 1', [Span(50, 150)], [Cut(0, f.id, '', 1)])], [Angle(f.id, 0)], []), job, tmp_path)
    t = seqs(root)['Part 1'].find('media/video/track')
    assert items(t) == [(0, 50, 50, 100), (50, 100, 0, 50)] and [c.findtext('name') for c in t.findall('clipitem')] == ['C1.mp4', 'C2.mp4'] and xmeml.validate(p) == []

def test_stereo_is_two_linked_clips(job, clip, tmp_path):
    a, m = job.add([clip('camA.mp4'), clip('mic_guest.wav', video=False, channels=2)])
    root, p = write(Edit((25, 1), (640, 360), [Part('Part 1', [Span(0, 100)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(m.id, 0, 'Guest')]), job, tmp_path)
    l, r = seqs(root)['Part 1'].findall('media/audio/track')
    assert [c.findtext('sourcetrack/trackindex') for t in (l, r) for c in t.findall('clipitem')] == ['1', '2']
    ids = [t.find('clipitem').get('id') for t in (l, r)]
    assert all({k.findtext('linkclipref') for k in t.find('clipitem').findall('link')} == set(ids) for t in (l, r)) and xmeml.validate(p) == []

def test_closed_microphone_is_turned_down(job, clip, tmp_path):
    a, g, h = job.add([clip('camA.mp4'), clip('mic_guest.wav', video=False), clip('mic_host.wav', video=False)])
    e = Edit((25, 1), (640, 360), [Part('Part 1', [Span(0, 100)], [Cut(0, a.id, '', 1)])], [Angle(a.id, 0)], [Sound(g.id, 0, 'Guest'), Sound(h.id, 0, 'Host')], [[0, 0], [40, 1]])
    root, p = write(e, job, tmp_path, levels=[2.0]); tr = seqs(root)['Part 1'].findall('media/audio/track')
    level = lambda t: [(int(c.findtext('start')), round(float(c.findtext('filter/effect/parameter/value')), 2)) for c in t.findall('clipitem')]
    assert level(tr[0]) == [(0, 2.0), (40, .36)] and level(tr[1]) == [(0, .36), (40, 2.0)] and xmeml.validate(p) == []

def test_validate_notices_a_missing_file(job, clip, tmp_path):
    p = clip('camA.mp4'); job.add([p]); _, x = write(draft.make(job), job, tmp_path); p.unlink()
    assert any('camA.mp4' in s for s in xmeml.validate(x))

def test_a_4k_camera_is_scaled_to_the_sequence(job, tmp_path):
    a = fake(job, '/x/a.mp4', 10, (25, 1)); a.media[0].width, a.media[0].height = 3840, 2160
    e = Edit((25, 1), (1920, 1080), [Part('Part 1', [Span(0, 100)], [Cut(0, a.id, '', 1), Cut(50, a.id, '', 1, 1.2)])], [Angle(a.id, 0)], [])
    root, p = write(e, job, tmp_path); v1, v2 = seqs(root)['Part 1'].findall('media/video/track')
    scale = lambda t: [float(c.findtext('filter/effect/parameter/value')) for c in t.findall('clipitem')]
    assert scale(v1) == [50, 60] and scale(v2) == [50] and xmeml.validate(p, files=False) == []

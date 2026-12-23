"""One theme: colours and type are named in pages/brand.css and nowhere else."""
import re
from pathlib import Path
from machine import brand
PAGES = Path(__file__).parents[1] / 'pages'
def light(c): return sum(w * (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4) for w, x in zip((.2126, .7152, .0722), (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))))
def test_no_colour_outside_the_theme():
    css = (PAGES / 'app.css').read_text(encoding='utf-8'); assert set(re.findall(r'#[0-9a-fA-F]{3,8}\b', css)) <= {'#000', '#fff'}                # behind and on a video, and on the red of a failure; names of one letter are sizes
    assert not re.search(r'#[0-9a-fA-F]{6}\b|style="', (PAGES / 'app.js').read_text(encoding='utf-8')); named = set(re.findall(r'(--[\w-]+):', brand.look())); assert {v for v in re.findall(r'var\((--[\w-]+)', css) if len(v) > 3} <= named
def test_everything_can_be_read():
    c = dict(re.findall(r'--([\w-]+): (#[0-9a-f]{6})', brand.look())); c['white'] = '#ffffff'
    for front, back in [*((f, b) for f in ('strong', 'text', 'muted') for b in ('ground', 'surface', 'raised')), ('on-now', 'now'), ('on-now', 'now-hover'), ('on-done', 'done'), ('white', 'stop'), ('slip-text', 'slip'), ('slip-soft', 'slip')]:
        a, b = sorted((light(c[front]), light(c[back]))); assert (b + .05) / (a + .05) >= 4.5, (front, back, round((b + .05) / (a + .05), 2))

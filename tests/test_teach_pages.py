"""Adds a style, names and a training folder, then looks at a version with shorts, on the real pages."""
import json, os, shutil
from pathlib import Path
import pytest
pw = pytest.importorskip('playwright.sync_api')
from machine import app, jobs, models, subs
from machine.words import Word, save as save_words
from test_package import cook, shoot
from test_style import film

def test_teaching_and_shorts(tmp_path, clip, film, monkeypatch):
    monkeypatch.setattr(models, 'installed', lambda: True); monkeypatch.setattr(models, 'here', lambda n: True); monkeypatch.setattr(models, 'sizes', lambda: {'big': 2, 'small': 1}); j = shoot(jobs.create(tmp_path / 'library', 'Interview'), clip); j.order |= {'parts': 1, 'pauses': 'keep'}; v, _ = cook(j); w = j.dir / 'work' / 'v1'
    save_words(w / 'words.json', [Word(50 + i * 12, 60 + i * 12, t, 0) for i, t in enumerate('A kék frankos jó bor.'.split())]); subs.save(w, v, 1, subs.fresh(w, v, 1)); shots = Path(os.environ.get('SHOTS', tmp_path))
    r = json.loads((v / 'report.json').read_text(encoding='utf-8')); r['extras'] = [dict(name=f'Short {i}', title=t, why='It tells one story.', by=b, seconds=24.) for i, t, b in ((1, 'The night we lost <b>the harvest', 'model'), (2, 'Why we stayed', 'rules'))]; (v / 'report.json').write_text(json.dumps(r), encoding='utf-8'); (v / 'shorts').mkdir()
    for i in (1, 2): shutil.copy(v / 'parts/part_01.mp4', v / f'shorts/short_{i:02d}.mp4'); shutil.copy(w / 'picture_1.jpg', w / f'short_{i}.jpg'); shutil.copy(v / 'parts/part_01.mp4', w / f'clean_{i:02d}.mp4')
    a, url = app.serve(tmp_path / 'library'); err = []
    with pw.sync_playwright() as p:
        g = p.chromium.launch().new_page(viewport=dict(width=1440, height=900)); g.set_default_timeout(60000); g.on('pageerror', lambda e: err.append(str(e)))
        g.goto(url); g.click('text="Interview"'); g.click('text="Subtitles and bleeps"'); t = g.locator('#sl textarea').first; t.fill('A Kékfrankos jó bor.'); g.check('#right'); g.wait_for_selector('#live:has-text("used for training")')
        g.click('text="Teach it"'); g.wait_for_selector('h1:has-text("Teach it")'); g.click('text="Kékfrankos"'); g.wait_for_function("kn.value==='Kékfrankos'"); g.fill('#kn', 'Kékfrankos, Villány'); g.keyboard.press('Tab'); g.wait_for_selector('#live:has-text("Saved")')
        g.fill('#sn', 'Wine show'); g.click('text="Add the style"'); g.locator('.style input').fill(str(film[0])); g.click('text="Measure"'); g.wait_for_selector('.style:has-text("A face stays")', timeout=20000)
        g.click('text="Make the training folder"'); g.wait_for_selector('.tree:has-text("training")'); g.screenshot(path=shots / 't_1_teach.png', full_page=True)
        g.set_viewport_size(dict(width=800, height=900)); assert g.evaluate('document.documentElement.scrollWidth<=innerWidth'); g.set_viewport_size(dict(width=1440, height=900))
        g.goto(url); g.click('text="Interview"'); g.wait_for_selector('.frames.tall li:nth-child(2):has-text("picked by rules")'); assert g.locator('.frames.tall b b').count() == 0; g.screenshot(path=shots / 't_2_shorts.png', full_page=True)
        g.click('.frames.tall button >> nth=0'); g.wait_for_selector('video.up'); g.click('#dlg >> text="Close"'); g.click('text="Make version 2"'); g.select_option('#st', label='Wine show'); g.wait_for_selector('.slip:has-text("Style: Wine show")'); g.fill('#sh', '2'); g.keyboard.press('Tab'); g.wait_for_selector('.slip:has-text("2 shorts")'); g.screenshot(path=shots / 't_3_order.png', full_page=True)
        g.click('text="AI models"'); g.select_option('#wr', 'small'); g.wait_for_timeout(500); g.reload(); g.wait_for_selector('#wr'); g.wait_for_function("wr.value==='small'"); g.screenshot(path=shots / 't_4_models.png', full_page=True); assert not err, err

def test_a_slow_speech_library_does_not_hold_up_the_job_list(tmp_path, monkeypatch):
    import threading
    go = threading.Event(); real = models.about; monkeypatch.setattr(models, 'about', lambda r: go.wait(20) and real(r)); jobs.create(tmp_path / 'library', 'Interview'); a, url = app.serve(tmp_path / 'library'); err = []
    with pw.sync_playwright() as p:
        g = p.chromium.launch().new_page(); g.set_default_timeout(60000); g.on('pageerror', lambda e: err.append(str(e))); g.goto(url); g.wait_for_selector('text="Interview"'); g.click('text="AI models"'); g.wait_for_selector('text=One moment'); go.set(); g.wait_for_selector('#mf'); assert not err

"""Types, bleeps, splits and undoes on the real subtitle page."""
import os, time
from pathlib import Path
import pytest
pw = pytest.importorskip('playwright.sync_api')
from machine import app, jobs, models, steps, subs
from machine.words import Word, save as save_words
from test_package import cook, shoot

def test_the_subtitle_page(tmp_path, clip, monkeypatch):
    monkeypatch.setattr(models, 'installed', lambda: False); j = shoot(jobs.create(tmp_path / 'library', 'Interview'), clip); j.order['parts'] = 2; j.order['pauses'] = 'keep'; v, _ = cook(j); w = j.dir / 'work' / 'v1'; said = 'Ez egy kurva jó bor volt. Aztán jött az eső és minden szar lett. Nem baj.'.split()
    save_words(w / 'words.json', [Word(50 + i * 12, 60 + i * 12, t, 0) for i, t in enumerate(said)]); [subs.save(w, v, i, subs.fresh(w, v, i)) for i in (1, 2)]; shots = Path(os.environ.get('SHOTS', tmp_path)); err = []; a, url = app.serve(tmp_path / 'library'); srt = lambda i=1: (v / 'subtitles' / f'part_{i:02d}.srt').read_text(encoding='utf-8-sig')
    def soon(f):
        for _ in range(60):
            if f(): return
            time.sleep(.05)
        raise AssertionError(srt())
    with pw.sync_playwright() as p:
        g = p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']).new_page(viewport=dict(width=1440, height=900)); g.set_default_timeout(20000); g.on('pageerror', lambda e: err.append(str(e))); g.on('console', lambda m: err.append(m.text) if m.type == 'error' else None)
        g.goto(url); g.click('text="Interview"'); g.click('text="Subtitles and bleeps"'); g.wait_for_selector('#sl textarea'); n = g.locator('#sl li').count(); assert n >= 2 and g.locator('.lines .flag').count() == 2; g.screenshot(path=shots / 's_1_subtitles.png')
        g.click('text="Bleep all"'); soon(lambda: 'k****' in srt() and 's***' in srt()); g.wait_for_selector('#sw:has-text("2 bleeped")'); assert '*kurva*' in g.input_value('#sl li:first-child textarea')
        g.locator('#sw >> text="Take off"').first.click(); soon(lambda: 'kurva' in srt()); g.click('#un'); soon(lambda: 'k****' in srt())
        g.locator('#sw .jump').first.click(); g.wait_for_function('E.tone===true'); assert g.evaluate('snd.voice.gain.value') == 0 and g.evaluate("getComputedStyle(cap).display!=='none' && cap.textContent.includes('k****')"); g.wait_for_function('E.tone===false'); g.evaluate('sv.pause()')
        t = g.locator('#sl li:first-child textarea'); t.click(); t.press('Control+End'); t.type(' Őszintén <b>!'); soon(lambda: 'Őszintén <b>!' in srt()); assert g.locator('#cap b').count() == 0
        g.locator('#sl li:first-child >> text="Split"').click(); g.wait_for_function(f"document.querySelectorAll('#sl li').length==={n + 1}"); g.locator('#sl li:first-child >> text="Join with next"').click(); g.wait_for_function(f"document.querySelectorAll('#sl li').length==={n}")
        x = g.locator('#sl li:first-child [data-t="0"]'); x.fill('banana'); x.press('Tab'); g.wait_for_selector('#live:has-text("Write the time")'); x = g.locator('#sl li:first-child [data-t="0"]'); x.fill('0:00.5'); x.press('Tab'); soon(lambda: '00:00:00,500' in srt())
        t = g.locator('#sl li:nth-child(2) textarea'); t.click(); t.press('Home'); g.locator('#sl li:nth-child(2) >> text="Bleep the word"').click(); soon(lambda: 'A****' in srt())
        g.fill('#fi', 'BOR'); g.fill('#re', 'nektár'); g.click('text=Replace in all videos'); soon(lambda: 'nektár' in srt()); g.screenshot(path=shots / 's_2_edited.png')
        g.evaluate('sv.currentTime=8.5'); n = g.locator('#sl li').count(); g.click('text="New line here"'); g.wait_for_function(f"document.querySelectorAll('#sl li').length==={n + 1}"); assert g.evaluate("document.activeElement.tagName") == 'TEXTAREA'; g.keyboard.type('Typed by hand'); soon(lambda: 'Typed by hand' in srt())
        g.click('.tabs >> text="Part 2"'); g.wait_for_selector('#sl .none'); g.set_input_files('#srt', files=[dict(name='a.srt', mimeType='text/plain', buffer='1\r\n00:00:01,000 --> 00:00:02,500\r\n<i>Első</i> sor\r\nmásodik\r\n\r\n2\r\n00:00:03,000 --> 00:00:04,000\r\nVége\r\n'.encode())]); soon(lambda: 'Első sor\nmásodik' in srt(2) and 'Vége' in srt(2))
        g.reload(); g.wait_for_selector('#sl textarea'); assert g.locator('#sl li').count() == 2
        g.set_viewport_size(dict(width=800, height=900)); assert g.evaluate('document.documentElement.scrollWidth<=innerWidth'); g.set_viewport_size(dict(width=1440, height=900))
        g.click('text="Make the finished videos"'); g.click('text=Open the package', timeout=40000); g.wait_for_selector('text=in the folder “final”'); assert (v / 'final/part_02.mp4').exists()
        g.click('text="Make version 2"'); g.click('text=add a speech model'); g.wait_for_selector('#mf'); g.screenshot(path=shots / 's_3_models.png', full_page=True); g.check('[value=turbo]'); g.wait_for_selector('.slip:has-text("“turbo”")'); g.fill('#ow', '/my/model'); g.keyboard.press('Tab'); g.wait_for_selector('.slip:has-text("/my/model")'); assert g.is_checked('[value=own]') and not err, err

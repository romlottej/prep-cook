"""Clicks through the real pages with a real (small) job."""
import os, time
from pathlib import Path
import pytest
pw = pytest.importorskip('playwright.sync_api')
from machine import app
from test_package import shoot

def test_a_job_from_start_to_package(tmp_path, job, clip):
    shoot(job, clip); folder = job.files[0].paths[0].parent; (folder / 'broken.mp4').write_text('x'); shots = Path(os.environ.get('SHOTS', tmp_path)); err = []
    a, url = app.serve(tmp_path / 'library')
    with pw.sync_playwright() as p:
        g = p.chromium.launch().new_page(viewport=dict(width=1440, height=900)); g.set_default_timeout(60000); shot = lambda n: g.screenshot(path=shots / f'r_{n}.png', full_page=True)
        g.on('pageerror', lambda e: err.append(str(e))); g.on('console', lambda m: err.append(m.text) if m.type == 'error' and '400' not in m.text else None)
        g.goto(url); g.wait_for_selector('text=No jobs yet'); shot('1_jobs'); g.fill('#jn', 'Bor <b>& pince</b> őű'); g.keyboard.press('Enter'); g.wait_for_selector('#drop'); assert g.locator('main b b').count() == 0
        g.fill('#pt', '/no/such'); g.keyboard.press('Enter'); g.wait_for_selector('#live:has-text("Not found")')
        g.fill('#pt', str(folder)); g.click('text="Add"'); g.wait_for_selector('.file'); assert g.locator('.file').count() == 5 and g.locator('text=broken.mp4 cannot be read').count() == 1; shot('2_footage')
        for row, name in (('guest_cam', 'Guest'), ('host_cam', 'Host')): g.locator(f'.file:has([title^={row}]) input').fill(name); g.keyboard.press('Tab'); g.wait_for_timeout(150)
        g.locator('[aria-label="Remove broken.mp4"]').click(); g.click('text=Accept all guesses'); g.click('text=Set the order'); g.wait_for_selector('#of')
        g.fill('#pa', '99'); g.keyboard.press('Tab'); g.wait_for_function("document.querySelector('#pa').value==='20'"); g.fill('#pa', '2'); g.keyboard.press('Tab'); g.check('[value=lively]'); g.check('[name=edius]'); g.wait_for_selector('#slip:has-text("Premiere and EDIUS")'); shot('3_order')
        g.click('[data-do=start]'); g.wait_for_selector('.night'); g.click('[data-do=pause]'); g.wait_for_selector('h1:text-is("Paused")'); g.click('[data-do=resume]'); g.wait_for_selector('.steps li.done:nth-child(2)', timeout=30000); shot('4_cooking')
        g.click('[data-do=stop]'); g.keyboard.press('Escape'); assert g.locator('dialog[open]').count() == 0
        g.click('[data-do=stop]'); g.click('[data-do=stop2]'); g.wait_for_selector('h1:text-is("Stopped")'); g.click('[data-do=resume]')
        g.click('text=Open the package', timeout=60000); g.wait_for_selector('.ver'); g.wait_for_function("[...document.images].every(i=>i.naturalWidth>0)"); shot('5_package')
        g.locator('.frame').first.click(); g.wait_for_function("document.querySelector('video').readyState>=1 || document.querySelector('video').error"); shot('6_play'); g.click('dialog [data-do=close]')
        g.click('text=Take over v1'); g.wait_for_selector(f'.tree:has-text("package{chr(92) * 2 if os.name == "nt" else "/"}v1")'); g.screenshot(path=shots / 'r_7_take.png'); g.click('dialog [data-do=close]')
        g.click('text=Make version 2'); g.wait_for_selector('text=Cook version 2'); assert g.locator('#ou').count() == 0
        g.reload(); g.wait_for_selector('#of'); g.click('.name'); g.wait_for_selector('.jobs li:has-text("Ready, version 1")'); assert g.evaluate('document.documentElement.scrollWidth<=innerWidth')
        g.locator('.jobs .x').click(); g.click('text=Remove the job'); g.wait_for_selector('text=No jobs yet'); assert not err, err
    assert folder.exists() and len(list(folder.glob('*.mp4'))) == 3

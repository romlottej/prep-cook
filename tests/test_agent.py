"""An agent does a whole job through the MCP messages, without a window."""
import base64, json, os, re, subprocess, sys, time
from pathlib import Path
import pytest
from machine import agent, app, server

def test_every_button_is_a_tool(tmp_path):
    files = {'alive', 'page', 'part', 'picture', 'crop_picture', 'short', 'short_picture', 'clean', 'report', 'open_version'}                       # pictures, videos and the folder window: an agent has the path of the folder
    have = {r.name for r in server.make(tmp_path, 'k').routes if getattr(r, 'path', '').startswith('/api')} - files; assert have == set(agent.TOOLS)
    T = agent.tools(); assert T['set_order'][2] == {'id': 'path', 'd': 'whole'} and set(T['write_subtitles'][3]['inputSchema']['required']) == {'id', 'n', 'i', 'lines'} and 'shorts: 0 to 20' in T['set_order'][3]['description']

@pytest.fixture
def mcp(tmp_path):
    p = subprocess.Popen([sys.executable, '-m', 'machine.agent', '--jobs', str(tmp_path / 'library')], cwd=Path(__file__).parents[1], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf-8'); n = [0]
    def ask(method, **params): n[0] += 1; p.stdin.write(json.dumps(dict(jsonrpc='2.0', id=n[0], method=method, params=params), ensure_ascii=False) + '\n'); p.stdin.flush(); r = json.loads(p.stdout.readline()); assert r['id'] == n[0]; return r['result']
    yield ask
    p.stdin.close(); p.wait(20)

def test_an_agent_does_the_whole_job(mcp, tmp_path, clip):
    assert 'editable draft' in mcp('initialize', protocolVersion='2025-06-18')['instructions'] and {'create_job', 'wait', 'frame'} <= {t['name'] for t in mcp('tools/list')['tools']}
    def do(tool, **a): r = mcp('tools/call', name=tool, arguments=a); assert not r.get('isError'), r; return json.loads(r['content'][0]['text'])
    paths = [str(clip('host_cam.mp4', seconds=12)), str(clip('mic_host.wav', video=False, seconds=12))]; id = do('create_job', name='Bor ő')['id']
    try:
        r = mcp('tools/call', name='add_files', arguments=dict(id=id, paths=['/nowhere/x.mp4'])); assert r['isError'] and 'Not found' in r['content'][0]['text']; assert mcp('tools/call', name='set_order', arguments=dict(id=id))['isError']
        do('add_files', id=id, paths=paths); do('accept_files', id=id); o = do('set_order', id=id, d={'parts': 1, 'pauses': 'keep', 'out': 'jobs'}); assert o['order']['pauses'] == 'keep'; do('start_job', id=id)
        for _ in range(20):
            s = do('wait', id=id, seconds=10)
            if s['state'] != 'run': break
        assert s['state'] == 'done', s; v = do('job', id=id)['versions'][0]; assert (Path(v['folder']) / 'premiere.xml').exists()
        p = mcp('tools/call', name='frame', arguments=dict(id=id, n=1, i=1, at=2))['content'][0]; assert p['type'] == 'image' and base64.b64decode(p['data'])[:2] == b'\xff\xd8'
        do('write_subtitles', id=id, n=1, i=1, lines=[[1, 2, 'Ez *szar* ő']]); assert do('read_subtitles', id=id, n=1, i=1)['marks'][0]['bleep']
        url = app.running(tmp_path / 'library'); assert url and (os.name == 'nt' or (tmp_path / 'library/.open.json').stat().st_mode & 0o77 == 0)              # a window opened now shows the same program
        r = subprocess.run([sys.executable, '-m', 'machine.agent', '--jobs', str(tmp_path / 'library'), '--call', 'jobs'], cwd=Path(__file__).parents[1], capture_output=True, encoding='utf-8'); assert json.loads(r.stdout)[0]['name'] == 'Bor ő'
    finally:
        import psutil
        for q in psutil.process_iter(['cmdline']):
            c = q.info['cmdline'] or []
            if '--quiet' in c and str(tmp_path / 'library') in c: q.kill(); time.sleep(.3)

"""Starts the program: the local server and its window. --browser shows the pages in a normal browser instead."""
import argparse, json, os, secrets, socket, threading, time, urllib.request, webbrowser
from pathlib import Path
import platformdirs, uvicorn
from . import brand, server
HOME = Path(platformdirs.user_videos_dir()) / brand.NAME

def serve(root, port=0):
    token = secrets.token_urlsafe(24); s = socket.socket(); s.bind(('127.0.0.1', port)); app = server.make(root, token)
    srv = uvicorn.Server(uvicorn.Config(app, log_level='warning')); threading.Thread(target=srv.run, kwargs={'sockets': [s]}, daemon=True).start()
    while not srv.started: time.sleep(.02)
    url = f'http://127.0.0.1:{s.getsockname()[1]}/?t={token}'; p = Path(root) / '.open.json'; tmp = p.with_suffix('.partial'); tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f: json.dump({'url': url}, f)           # so that a second window or an agent finds it; only this user may read it
    tmp.replace(p); return app, url
def running(root):
    """address of the program that already works on these jobs. Two at once would not know of each other."""
    try:
        url = json.loads((Path(root) / '.open.json').read_text())['url']
        if not url.startswith('http://127.0.0.1:'): return None
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url.replace('/?', '/api/alive?'), timeout=5) as r: return url if json.loads(r.read()) == {'alive': True} else None
    except (OSError, ValueError, KeyError, TypeError): return None

class Pick:
    """the window's own file dialogs, because they give the full path"""
    def pick_files(self): import webview; return list(webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True) or [])
    def pick_folder(self): import webview; return list(webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER) or [])

def main():
    a = argparse.ArgumentParser(description=brand.NAME); a.add_argument('--browser', action='store_true'); a.add_argument('--jobs', type=Path, default=HOME, help='folder of the jobs'); a.add_argument('--port', type=int, default=0); a.add_argument('--quiet', action='store_true', help='no window; ends by itself after half an hour without work'); o = a.parse_args(); url = running(o.jobs); app = None
    if url and o.quiet: return
    if not url: app, url = serve(o.jobs, o.port)
    live = app.state.live if app else {}
    if o.quiet:
        while time.time() - app.state.asked < 1800 or any(r.state in ('run', 'pause') for r in live.values()): time.sleep(5)
        return
    def browser():
        print(url, flush=True); webbrowser.open(url)
        try:
            while True: time.sleep(3600)
        except KeyboardInterrupt: pass
        for r in live.values(): r.stop()
    if o.browser: return browser()
    import webview
    from webview.dom import DOMEventHandler
    w = webview.create_window(brand.NAME, url, js_api=Pick(), width=1360, height=900, min_size=(900, 600), background_color=brand.ground())
    def dropped(e):
        ps = [f.get('pywebviewFullPath') for f in e['dataTransfer']['files']]; w.evaluate_js(f'addPaths({json.dumps([p for p in ps if p])})')
    def closing(): return not any(r.state == 'run' for r in live.values()) or w.create_confirmation_dialog(brand.NAME, 'A job is cooking. Close anyway? Finished steps are kept and you can continue later.')
    w.events.closing += closing; w.events.loaded += lambda: w.dom.document.events.__getattr__('drop').__iadd__(DOMEventHandler(dropped, prevent_default=True))
    try: webview.start()
    except webview.errors.WebViewException as e: print(f'No program window on this system ({e}). It opens in the browser.', flush=True); return browser()
    for r in live.values(): r.stop()

if __name__ == '__main__': main()

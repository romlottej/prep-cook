"""Starts the program: the local server and its window. --browser shows the pages in a normal browser instead."""
import argparse, json, secrets, socket, threading, time, webbrowser
from pathlib import Path
import platformdirs, uvicorn
from . import brand, server

def serve(root, port=0):
    token = secrets.token_urlsafe(24); s = socket.socket(); s.bind(('127.0.0.1', port)); app = server.make(root, token)
    srv = uvicorn.Server(uvicorn.Config(app, log_level='warning')); threading.Thread(target=srv.run, kwargs={'sockets': [s]}, daemon=True).start()
    while not srv.started: time.sleep(.02)
    return app, f'http://127.0.0.1:{s.getsockname()[1]}/?t={token}'

class Pick:
    """the window's own file dialogs, because they give the full path"""
    def pick_files(self): import webview; return list(webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True) or [])
    def pick_folder(self): import webview; return list(webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER) or [])

def main():
    a = argparse.ArgumentParser(description=brand.NAME); a.add_argument('--browser', action='store_true'); a.add_argument('--jobs', type=Path, default=Path(platformdirs.user_videos_dir()) / brand.NAME, help='folder of the jobs'); a.add_argument('--port', type=int, default=0); o = a.parse_args(); app, url = serve(o.jobs, o.port)
    def browser():
        print(url, flush=True); webbrowser.open(url)
        try:
            while True: time.sleep(3600)
        except KeyboardInterrupt: pass
        for r in app.state.live.values(): r.stop()
    if o.browser: return browser()
    import webview
    from webview.dom import DOMEventHandler
    w = webview.create_window(brand.NAME, url, js_api=Pick(), width=1360, height=900, min_size=(900, 600), background_color='#111111')
    def dropped(e):
        ps = [f.get('pywebviewFullPath') for f in e['dataTransfer']['files']]; w.evaluate_js(f'addPaths({json.dumps([p for p in ps if p])})')
    def closing(): return not any(r.state == 'run' for r in app.state.live.values()) or w.create_confirmation_dialog(brand.NAME, 'A job is cooking. Close anyway? Finished steps are kept and you can continue later.')
    w.events.closing += closing; w.events.loaded += lambda: w.dom.document.events.__getattr__('drop').__iadd__(DOMEventHandler(dropped, prevent_default=True))
    try: webview.start()
    except webview.errors.WebViewException as e: print(f'No program window on this system ({e}). It opens in the browser.', flush=True); return browser()
    for r in app.state.live.values(): r.stop()

if __name__ == '__main__': main()

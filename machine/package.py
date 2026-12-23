"""Versions of a job and their morning report. A finished version is never touched again."""
import html, json, os, subprocess, sys, time
from fractions import Fraction
from pathlib import Path
from . import brand
from .jobs import slug, write_json

def writable(d):
    try: t = d / '.write_test.partial'; t.touch(); t.unlink(); return True
    except OSError: return False

def new_version(job, note=''):
    if not job.out:
        cams = job.of('camera')
        if job.order['out'] == 'footage' and cams and writable(cams[0].paths[0].parent):
            base = cams[0].paths[0].parent / (slug(job.name) + ' package'); d, i = base, 2
            while d.exists(): d = base.with_name(f'{base.name} {i}'); i += 1
            job.out = str(d)
        else: job.out = str(job.dir / 'versions')
        job.save()
    n = max([v['n'] for v in versions(job)], default=0) + 1; d = job.versions_dir / f'v{n}'; d.mkdir(parents=True)
    write_json(d / 'version.json', {'n': n, 'note': note, 'order': job.order, 'made': time.time()}); return d

def versions(job):
    out = []
    for p in job.versions_dir.glob('v*/version.json') if job.out else []:
        try: out.append(json.loads(p.read_text(encoding='utf-8')) | {'dir': p.parent})
        except (OSError, ValueError): pass
    return sorted(out, key=lambda v: -v['n'])

def clock(s): s = int(s); return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60}:{s % 60:02d}'

def doubts(e):
    """[(name, number of the part, cut)] the machine was least sure of; the same ones in the report and as markers in the project"""
    return [(p.name, i, c) for _, i, _, p, c in sorted(((c.sure, i, c.at, p, c) for i, p in enumerate(e.parts, 1) for c in p.cuts if c.sure <= .5 and c.at), key=lambda x: x[:3])][:8]

def finish(dir, findings, e, problems, job, extras=()):
    """report.json for the pages, report.html to keep: broken things first, then what the machine was least sure of"""
    r = float(Fraction(*e.rate)); item = lambda level, title, where='', text='', part='', at=0: dict(level=level, title=title, where=where, text=text, part=part, at=round(at, 2))
    line = lambda f: item(f.level, f.text, f'{f.part}, {clock(f.at)}' if f.level == 'look' else f.part, part=f.part, at=f.at)
    guessed = sum(1 for p in e.parts for c in p.cuts if c.sure <= .5 and c.at)
    look = [line(f) for f in findings if f.level == 'fail'] + [item('look', p['title'], text=p['text']) for p in problems] + [line(f) for f in findings if f.level != 'fail']
    look += [item('look', c.reason[:1].upper() + c.reason[1:], f'{name}, {clock(c.at / r)}', part=name, at=c.at / r) for name, _, c in doubts(e)]
    lengths = [dict(name=p.name, seconds=round(sum(s.end - s.start for s in p.spans) / r, 2), cuts=len(p.cuts) - 1) for p in e.parts]; write_json(dir / 'report.json', {'look': look, 'parts': lengths, 'unsure': guessed, **({'extras': extras} if extras else {})})
    x = html.escape; rows = ''.join(f'<li class="{i["level"]}"><b>{x(i["title"])}</b><span>{x(" ".join(t for t in (i["where"], i["text"]) if t))}</span></li>' for i in look) or '<li><b>Nothing stood out</b><span>Watch it once anyway.</span></li>'
    body = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{x(job.name)}, {dir.name}</title><style>{brand.look()}
body{{margin:0;padding:40px 20px;background:var(--ground);color:var(--text);font:16px/1.55 var(--font)}}main{{max-width:760px;margin:auto}}h1,h2{{color:var(--strong);line-height:1.15}}section{{background:var(--slip);color:var(--slip-text);padding:24px 22px}}section h2{{margin:0 0 14px;color:var(--slip-text);font-size:20px}}ul{{list-style:none;padding:0;margin:0}}li{{padding:11px 0;border-top:1px solid var(--slip-line)}}b,span{{display:block}}span{{font-size:14px;color:var(--slip-soft)}}.fail{{background:var(--stop);margin:0 -22px;padding:11px 22px}}.fail,.fail span{{color:#fff}}td,th{{text-align:left;padding:8px 24px 8px 0;border-top:1px solid var(--line);vertical-align:top}}</style></head>
<body><main><h1>{x(job.name)}, {dir.name}</h1><section><h2>Look here first</h2><ul>{rows}</ul></section><h2>What was made</h2><table><tr><th>Part</th><th>Length</th><th>Picture changes</th></tr>{"".join(f"<tr><td>{x(p['name'])}</td><td>{clock(p['seconds'])}</td><td>{p['cuts']}</td></tr>" for p in lengths)}{"".join(f"<tr><td>{x(s["name"] + ": " + s["title"])}</td><td>{clock(s["seconds"])}</td><td>{x(s["why"])}</td></tr>" for s in extras)}</table></main></body></html>'''
    tmp = dir / 'report.html.partial'; tmp.write_text(body, encoding='utf-8'); tmp.replace(dir / 'report.html')

def open_folder(dir):
    if sys.platform == 'win32': os.startfile(str(dir))
    else: subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

'use strict';
const APP = document.title, KEY = new URLSearchParams(location.search).get('t') || '';
const KINDS = {
  camera: ['Camera', 'Who is in the picture? Write a name, or Wide'], sound: ['Sound', 'Whose microphone is it?'], broll: ['B-roll', 'Pictures to cut to'],
  music: ['Music', 'Intro, ending'], logo: ['Logo', 'Logo, name cards'], old: ['Old finished video', 'Not part of this shoot'], skip: ['Leave out', 'Not used']
};
const PAUSES = { keep: ['Keep them', 'Nothing is taken out.'], calm: ['Shorten long ones', 'Over 1.5 seconds becomes 0.7.'], tight: ['Tight', 'Over 0.7 seconds becomes 0.35.'] };
const PACE = { calm: ['Calm', 'A face may stay 25 to 40 seconds.'], normal: ['Normal', 'Something changes after 14 to 26 seconds.'], lively: ['Lively', 'Something changes after 7 to 14 seconds.'] };
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const many = (n, one, more = one + 's') => `${n} ${n === 1 ? one : more}`;
const size = b => b > 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b > 1e6 ? Math.round(b / 1e6) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';
const long = s => { s = Math.round(s); const h = Math.floor(s / 3600), m = String(Math.floor(s / 60) % 60), x = String(s % 60).padStart(2, '0'); return h ? `${h}:${m.padStart(2, '0')}:${x}` : `${m}:${x}`; };
const clock = t => t ? new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '';
let sayT; function say(t) { clearTimeout(sayT); $('#live').textContent = t; sayT = setTimeout(() => { $('#live').textContent = ''; }, 6000); }

/* talking to the program */
let J = null;
async function ask(method, path, data) {
  let r; try { r = await fetch('/api/jobs' + path, { method, headers: { 'X-Token': KEY, 'Content-Type': 'application/json' }, body: data === undefined ? undefined : JSON.stringify(data) }); }
  catch { throw new Error('The program does not answer. Start it again, finished steps are kept.'); }
  const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'That did not work.'); return d;
}
const url = (j, rest) => `/api/jobs/${encodeURIComponent(j.id)}/${rest}?t=${encodeURIComponent(KEY)}`;
const at = j => '/' + encodeURIComponent(j.id), link = (j, p) => `#/${encodeURIComponent(j.id)}/${p}`;
const put = j => { const i = J.findIndex(x => x.id === j.id); if (i < 0) J.unshift(j); else J[i] = j; return j; };
async function change(method, rest, data) { const j = put(await ask(method, at(job) + rest, data)); render(); return j; }
const running = j => ['run', 'pause'].includes(j.cook.state);

const of = (job, k) => job.files.filter(f => f.kind === k);
const blocked = j => j.shopping.filter(x => x.state === 'stop');
const listHTML = L => `<ul>${L.map(x => `<li class="${x.state}"><b>${esc(x.title)}</b><span>${esc(x.text)}</span></li>`).join('')}</ul>`;
const item = (state, title, text) => ({ state, title, text });

/* pages */
const V = {};
const stateOf = j => j.cook.waiting ? 'Waiting for its turn' : j.cook.state === 'run' ? `${j.cook.name}, step ${j.cook.step + 1} of ${j.cook.of}` : j.cook.state === 'pause' ? 'Paused' : j.cook.state === 'error' ? 'Stopped with a problem' : ['cut off', 'stopped'].includes(j.cook.state) ? 'Not finished' : j.versions.length ? `Ready, version ${j.versions[0].n}` : j.files.length ? 'Collecting footage' : 'Empty';
const pageOf = j => ['idle', 'done'].includes(j.cook.state) ? (j.versions.length ? 'package' : 'footage') : 'cooking';
V.jobs = () => `<div class="split"><div><div class="intro"><h1>Load it in the evening, find the package in the morning</h1></div>
  ${J.length ? `<ul class="jobs">${J.map(j => `<li><a href="${link(j, pageOf(j))}">${esc(j.name)}</a><span>${esc(stateOf(j))}</span><button class="x" data-do="deljob" data-id="${esc(j.id)}" aria-label="Remove ${esc(j.name)}">×</button></li>`).join('')}</ul>` : '<p>No jobs yet. Name the first one.</p>'}
  <form class="row" data-form="newjob" style="margin-top:28px"><div class="fld mid"><label for="jn">Name of the job</label><input type="text" id="jn" name="n" required maxlength="60" placeholder="Client, topic" autocomplete="off"></div>
  <button class="btn main">Create the job</button></form></div>
  <aside class="side slip"><h2>What is in a package</h2>${listHTML([item('ok', 'Long parts', 'Cut, sound evened out.'),item('ok', 'A project for every version', 'Premiere or EDIUS, all cameras synced.'), item('ok', 'Morning report', 'The spots to check first.')])}${''}</aside></div>`;

V.footage = j => `<div class="intro"><h1>What did you shoot?</h1><p>Drop everything in. The program guesses what each file is, you correct it.</p></div>
  <div class="split"><div>
    <div class="drop" id="drop"><h2>${window.pywebview ? 'Drop files here' : 'Add the footage'}</h2>${window.pywebview ? '<div class="acts"><button class="btn" data-do="pickfiles">Choose files</button><button class="btn" data-do="pickfolder">Choose a folder</button></div>' : ''}
      <form class="row" data-form="path"><div class="fld path"><label for="pt">${window.pywebview ? 'Or paste' : 'Paste'} the path of a file or folder</label><input type="text" id="pt" name="n" required autocomplete="off" spellcheck="false"></div><button class="btn">Add</button></form>
      <p class="small muted">Your files stay where they are. They are only read.</p></div>
    ${j.files.length ? Object.entries(KINDS).filter(([k]) => ['camera', 'sound', 'broll'].includes(k) || of(j, k).length).map(([k, [t, d]]) => `<section class="lane" aria-label="${t}"><header><h2>${t}</h2><p>${d}</p></header><ul>${of(j, k).map(fileRow).join('') || '<li class="none">Nothing here</li>'}</ul></section>`).join('') : ''}
    <datalist id="names">${[...new Set(['Wide', ...of(j, 'sound').map(f => f.label).filter(Boolean)])].map(n => `<option value="${esc(n)}">`).join('')}</datalist>
  </div>
  <aside class="side slip" aria-label="Shopping list"><h2>Shopping list</h2>${listHTML(j.shopping)}
    ${j.files.some(f => !f.accepted) ? '<button class="btn main" data-do="accept">Accept all guesses</button>' : j.files.length ? `<a class="btn main" href="${link(j, 'order')}">Set the order</a>` : ''}
  </aside></div>`;
function fileRow(f) {
  const i = f.name.length > 14 ? f.name.length - 9 : f.name.length, who = f.kind === 'camera' ? ['Who is in the picture', 'Name or Wide'] : f.kind === 'sound' ? ['Whose microphone', 'Name'] : null;
  const facts = [f.seconds ? long(f.seconds) : '', size(f.size), f.more ? `${f.more + 1} files in a row` : ''].filter(Boolean).join(', ');
  return `<li class="file"><div><div class="fn" title="${esc(f.name)}"><span>${esc(f.name.slice(0, i))}</span><span>${esc(f.name.slice(i))}</span></div><div class="meta">${facts}${f.error ? ` <b>Cannot be read: ${esc(f.error)}</b>` : f.accepted || f.sure ? '' : ' <b>Not sure, please check</b>'}</div></div>
  <div><label class="sr" for="k${f.id}">Kind of ${esc(f.name)}</label><select id="k${f.id}" data-ch="kind" data-id="${f.id}">${Object.entries(KINDS).map(([k, v]) => `<option value="${k}"${k === f.kind ? ' selected' : ''}>${v[0]}</option>`).join('')}</select></div>
  <div class="who">${who ? `<label class="sr" for="w${f.id}">${who[0]}, ${esc(f.name)}</label><input type="text" id="w${f.id}" data-ch="label" data-id="${f.id}" value="${esc(f.label)}" placeholder="${who[1]}" maxlength="40"${f.kind === 'camera' ? ' list="names"' : ''} autocomplete="off">` : ''}</div>
  <button class="x" data-do="delfile" data-id="${f.id}" aria-label="Remove ${esc(f.name)}">×</button></li>`;
}

const radios = (name, L, now) => Object.entries(L).map(([k, [t, d]]) => `<label class="opt"><input type="radio" name="${name}" value="${k}"${k === now ? ' checked' : ''}><b>${t}</b><span>${d}</span></label>`).join('');
V.order = j => { const o = j.order; return `<div class="intro"><h1>What should come out?</h1><p>Every question is asked here, before the start.</p></div>
  <div class="split"><form data-form="order" id="of">${''}
    <fieldset class="set"><legend class="sr">Long videos</legend><h2>Long videos</h2><div class="fields"><div class="fld num"><label for="pa">Parts</label><input type="number" id="pa" name="parts" min="1" max="20" value="${o.parts}" inputmode="numeric"></div></div></fieldset>
    ${''}
    <fieldset class="set"><legend class="sr">Pauses in the talk</legend><h2>Pauses in the talk</h2><div class="fields"><div>${radios('pauses', PAUSES, o.pauses)}</div></div></fieldset>
    <fieldset class="set"><legend class="sr">Camera changes</legend><h2>Camera changes</h2><div class="fields"><div>${radios('pace', PACE, o.pace)}</div></div></fieldset>
    <fieldset class="set"><legend class="sr">Project files</legend><h2>Project files</h2><div class="fields"><div>
      <label class="opt"><input type="checkbox" name="premiere"${o.premiere ? ' checked' : ''}><b>Premiere project</b></label>
      <label class="opt"><input type="checkbox" name="edius"${o.edius ? ' checked' : ''}><b>EDIUS project</b><span>Not tested in EDIUS yet.</span></label></div>
      ${j.versions.length ? '' : `<div class="fld mid"><label for="ou">Put the package</label><select id="ou" name="out"><option value="footage"${o.out === 'footage' ? ' selected' : ''}>Next to the footage</option><option value="jobs"${o.out === 'jobs' ? ' selected' : ''}>In the folder of the job</option></select></div>`}</div></fieldset>
  </form><aside class="side slip" aria-label="Your order"><h2>Your order</h2><div id="slip">${slip(j)}</div></aside></div>`; };
function slip(j) {
  const o = j.order, b = blocked(j), proj = [o.premiere && 'Premiere', o.edius && 'EDIUS'].filter(Boolean), n = (j.versions[0]?.n || 0) + 1;
  const L = [item('ok', o.parts === 1 ? '1 long video' : `${o.parts} long parts`, o.parts === 1 ? '' : 'Split in the pauses.'), ...([item('ok', 'Pauses: ' + PAUSES[o.pauses][0].toLowerCase(), PAUSES[o.pauses][1])]), ...([item('ok', 'Cameras: ' + PACE[o.pace][0].toLowerCase(), PACE[o.pace][1])]),
    proj.length ? item('ok', proj.join(' and ') + ' project', 'All cameras lie synced under the cut.') : item('miss', 'project file', 'You get videos only, nobody can take over.'), ...b];
  return listHTML(L) + (b.length ? `<a class="btn" href="${link(j, 'footage')}">Fix it on the footage page</a>` : '') + `<button class="btn main" data-do="start"${b.length || running(j) ? ' disabled' : ''}>${n > 1 ? `Cook version ${n}` : 'Start cooking'}</button>`;
}

V.cooking = j => { const c = j.cook, done = c.state === 'done', off = ['cut off', 'stopped', 'error'].includes(c.state);
  if (c.state === 'idle') return `<div class="intro"><h1>Nothing is cooking</h1><p>${blocked(j).length ? 'The footage is not ready yet.' : 'The order is ready to start.'}</p></div><a class="btn main" href="${link(j, blocked(j).length ? 'footage' : 'order')}">${blocked(j).length ? 'Go to the footage' : 'Go to the order'}</a>`;
  const head = c.waiting ? 'Waiting for its turn' : done ? 'It is ready' : c.state === 'pause' ? 'Paused' : c.state === 'cut off' ? 'It was cut off' : c.state === 'error' ? 'It could not go on' : c.state === 'stopped' ? 'Stopped' : c.name;
  const text = c.waiting ? 'Another job is cooking. This one starts by itself.' : done ? `All ${c.of} steps are finished.` : c.state === 'error' ? c.message : c.state === 'cut off' ? `The program or the PC was closed during “${c.name}”. ${c.step ? many(c.step, 'finished step') + ' kept.' : ''}` : c.state === 'stopped' ? `${c.step ? many(c.step, 'finished step') + ' kept.' : 'No step was finished yet.'}` : `Step ${c.step + 1} of ${c.of}. ${c.text}.`;
  return `<div class="intro"><h1>${esc(head)}</h1><p>${esc(text)}</p></div>
  <ol class="night" aria-hidden="true">${c.steps.map((s, i) => `<li class="${i < c.step || done ? 'done' : i === c.step ? 'now' : ''}"><i></i><b>${i + 1}</b><em>${s.name}</em></li>`).join('')}</ol>
  <div class="acts">${done ? `<a class="btn main" href="${link(j, 'package')}">Open the package</a>` : c.state === 'run' ? '<button class="btn" id="b1" data-do="pause">Pause</button>' : '<button class="btn main" id="b1" data-do="resume">Continue</button>'}${done || off ? '' : '<button class="link" id="b2" data-do="stop">Stop the job</button>'}${off ? `<a class="link" href="${link(j, 'footage')}">Back to the footage</a>` : ''}</div>
  <div class="split" style="margin-top:36px"><ol class="steps">${c.steps.map((s, i) => { const d = i < c.step || done, n = i === c.step && !done; return `<li class="${d ? 'done' : n ? 'now' : ''}"${n ? ' aria-current="step"' : ''}><span>${i + 1}</span><div><b>${s.name}</b>${n ? `<small>${s.text}</small>` : ''}</div><span>${d ? 'Done' : n ? (c.state === 'run' && !c.waiting ? 'Working' : 'Waiting') : ''}</span></li>`; }).join('')}</ol>
  <aside class="side slip" aria-label="This run"><h2>This run</h2>${listHTML([item('ok', 'Started ' + clock(c.started), c.finished && !running(j) ? 'Ended ' + clock(c.finished) : 'The footage is worked on at this PC only.'), ...(c.problems.length ? c.problems.map(p => item('ok', p.title, p.text)) : [item('ok', 'No problems so far', 'You will see them here and in the report.')])])}</aside></div>`; };

V.package = j => { if (!j.versions.length) return `<div class="intro"><h1>No package yet</h1><p>It appears here when the job is finished.</p></div><a class="btn main" href="${link(j, j.cook.state === 'idle' ? 'order' : 'cooking')}">${j.cook.state === 'idle' ? 'Go to the order' : 'See the cooking'}</a>`;
  const top = j.versions[0];
  return `<div class="intro"><h1>Version ${top.n} is ready</h1><p>Watch the spots under “Look here first”. Then make another version, or take over.</p></div>
  <div class="split report"><div>${j.versions.map((v, i) => `<section class="ver${i ? ' old' : ''}" aria-label="Version ${v.n}"><div><b>v${v.n}</b><p class="small muted">${i ? 'Kept, still opens' : 'Newest'}</p></div><div>
    <h3>${many(v.order.parts, 'part')}, pauses: ${PAUSES[v.order.pauses][0].toLowerCase()}, cameras: ${PACE[v.order.pace][0].toLowerCase()}</h3>
    <ul class="frames">${v.parts.map((p, k) => `<li><button class="frame" data-do="play" data-n="${v.n}" data-i="${k + 1}"><img src="${url(j, `versions/${v.n}/picture/${k + 1}`)}" alt="" width="480" height="270" loading="lazy"><b>${esc(p.name)}</b><span>${long(p.seconds)}, ${many(p.cuts, 'picture change')}</span></button></li>`).join('')}</ul>
    ${''}
    <div class="acts"><button class="btn${i ? '' : ' main'}" data-do="take" data-n="${v.n}">Take over v${v.n}</button></div></div></section>`).join('')}</div>
  <aside class="side"><section class="slip"><h2>Look here first</h2><ul>${top.look.map(x => { const k = top.parts.findIndex(p => p.name === x.part); const t = `<b>${esc(x.title)}</b><span>${esc([x.where, x.text].filter(Boolean).join('. '))}</span>`; return `<li class="${x.level === 'fail' ? 'stop' : 'ok'}">${k < 0 ? t : `<button class="jump" data-do="play" data-n="${top.n}" data-i="${k + 1}" data-at="${x.at}">${t}</button>`}</li>`; }).join('') || '<li><b>Nothing stood out</b><span>Watch it once anyway.</span></li>'}</ul></section>
  <div class="fld" style="margin-top:28px"><h2>Not right yet?</h2><p>Change the names, the parts, the pauses or the pace. Version ${top.n} stays as it is.</p><a class="btn" href="${link(j, 'order')}">Make version ${top.n + 1}</a></div></aside></div>`; };

/* routing */
const PAGES = ['footage', 'order', 'cooking', 'package'];
let job = null, page = 'jobs', lastHash = null, lastHTML = '';
function render() {
  if (!J) return;
  const [a = 'jobs', b] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);
  job = J.find(j => j.id === a) || null; page = job ? (PAGES.includes(b) ? b : 'footage') : 'jobs';
  const act = document.activeElement?.id, typed = act && document.activeElement.matches('input[type=text]') ? document.activeElement.value : null, html = V[page](job);
  if (html !== lastHTML || lastHash !== location.hash) { $('#main').innerHTML = lastHTML = html; if (act && document.getElementById(act)) { const e = document.getElementById(act); if (typed !== null) e.value = typed; e.focus({ preventScroll: true }); } }
  const t = $('#track'); t.hidden = !job;
  if (job) { const d = { footage: job.files.length && !blocked(job).length, order: job.cook.state !== 'idle', cooking: job.cook.state === 'done', package: false };
    t.innerHTML = PAGES.map(p => `<a href="${link(job, p)}" class="${d[p] ? 'done' : ''}"${p === page ? ' aria-current="step"' : ''}>${p[0].toUpperCase() + p.slice(1)}</a>`).join('');
    $('.night .now')?.style.setProperty('--p', Math.max(.04, job.cook.progress)); }
  document.title = (job ? job.name + ', ' : '') + page + ' | ' + APP;
  if (lastHash !== location.hash) { if (lastHash !== null) { $('#main').focus({ preventScroll: true }); scrollTo(0, 0); } lastHash = location.hash; }
}
async function poll() {
  if (J?.some(running)) try { const was = J.filter(running).map(j => j.id); J = await ask('GET', ''); for (const j of J) if (was.includes(j.id) && !running(j)) say(j.cook.state === 'done' ? `“${j.name}” is ready.` : `“${j.name}”: ${j.cook.message || 'stopped'}`); render(); } catch (e) { say(e.message); }
  setTimeout(poll, 1000);
}
const go = h => { if (location.hash === h) render(); else location.hash = h; };
function dialog(html, cls = '') { const d = $('#dlg'); d.className = cls; d.innerHTML = html; d.showModal(); }
$('#dlg').addEventListener('close', () => { $('#dlg').innerHTML = ''; });

async function add(paths) { if (!paths?.length || !job) return; say('Reading the files.'); const j = await change('POST', '/files', { paths }); say(j.added ? `${many(j.added, 'recording')} added. Check the guesses.` : 'These files are already on the list.'); }
window.addPaths = p => add(p).catch(e => say(e.message));                          /* the program window calls this after a drop */
const DO = {
  async pickfiles() { await add(await window.pywebview.api.pick_files()); }, async pickfolder() { await add(await window.pywebview.api.pick_folder()); },
  async accept() { await change('POST', '/accept'); say('Guesses accepted.'); },
  delfile: e => change('DELETE', '/files/' + e.dataset.id),
  deljob(e) { const j = J.find(x => x.id === e.dataset.id); dialog(`<h2 id="dlg-t">Remove “${esc(j.name)}”?</h2><p>The job disappears from this list. Footage and packages beside it stay.</p><div class="acts"><button class="btn main" data-do="deljob2" data-id="${esc(j.id)}">Remove the job</button><button class="btn" data-do="close">Keep it</button></div>`); },
  async deljob2(e) { $('#dlg').close(); await ask('DELETE', '/' + encodeURIComponent(e.dataset.id)); J = J.filter(j => j.id !== e.dataset.id); render(); },
  async start() { await change('POST', '/start'); go(link(job, 'cooking')); },
  pause: () => change('POST', '/pause'), resume: () => change('POST', '/resume'),
  stop() { dialog('<h2 id="dlg-t">Stop the job?</h2><p>Finished steps are kept, you can continue later. Footage and earlier versions stay.</p><div class="acts"><button class="btn main" data-do="stop2">Stop the job</button><button class="btn" data-do="close">Keep cooking</button></div>'); },
  async stop2() { $('#dlg').close(); await change('POST', '/stop'); },
  close() { $('#dlg').close(); },
  play(e) { const v = job.versions.find(x => x.n === +e.dataset.n), p = v.parts[e.dataset.i - 1]; dialog(`<h2 id="dlg-t">${esc(p.name)}, version ${v.n}</h2><video controls autoplay src="${url(job, `versions/${v.n}/part/${e.dataset.i}`)}#t=${Math.max(0, (+e.dataset.at || 0) - 3)}"></video><div class="acts"><button class="btn" data-do="close">Close</button></div>`, 'wide'); },
  take(e) { const v = job.versions.find(x => x.n === +e.dataset.n);
    dialog(`<h2 id="dlg-t">Take over version ${v.n}</h2><p>${v.projects.length ? `Import ${v.projects.map(p => `<b>${p}</b>`).join(' or ')} in the editing program. It matches the videos cut for cut, and every camera lies synced under the picture, so you can swap an angle.` : 'No project was ordered for this version. The folder has the videos and the report.'}</p><div class="tree"><b>${esc(v.folder)}</b></div>
    <p class="muted">The footage is not copied, the project points to it.</p><div class="acts"><button class="btn main" data-do="open" data-n="${v.n}">Open the folder</button><button class="btn" data-do="copy" data-p="${esc(v.folder)}">Copy the path</button><button class="btn" data-do="close">Close</button></div>`); },
  async open(e) { await ask('POST', at(job) + `/versions/${e.dataset.n}/open`); },
  async copy(e) { let ok = false; try { await navigator.clipboard.writeText(e.dataset.p); ok = true; } catch { const t = document.createElement('textarea'); t.value = e.dataset.p; $('#dlg').append(t); t.select(); ok = document.execCommand('copy'); t.remove(); } e.textContent = ok ? 'Copied' : 'Copying is blocked, select it above'; }
};
const safe = async f => { try { await f(); } catch (e) { if ($('#dlg').open) $('#dlg').close(); say(e.message); } };
document.addEventListener('click', e => { const b = e.target.closest('[data-do]'); if (b && !b.disabled) safe(() => DO[b.dataset.do](b)); });
document.addEventListener('submit', e => { e.preventDefault(); const f = e.target, n = String(new FormData(f).get('n') || '').trim(); if (!n) return;
  if (f.dataset.form === 'newjob') safe(async () => { const j = put(await ask('POST', '', { name: n })); go(link(j, 'footage')); });
  if (f.dataset.form === 'path') safe(async () => { await add([n]); $('#pt').value = ''; }); });
document.addEventListener('change', e => { const t = e.target;
  if (t.dataset.ch) safe(() => change('PATCH', '/files/' + t.dataset.id, { [t.dataset.ch]: t.value.trim() }));
  else if (t.closest('#of')) safe(async () => { const d = new FormData($('#of')), o = { parts: Math.round(+d.get('parts')) || 1, pauses: d.get('pauses'), pace: d.get('pace'), premiere: d.has('premiere'), edius: d.has('edius') }; if (d.get('out')) o.out = d.get('out');
    put(await ask('PUT', at(job) + '/order', o)); job = J.find(j => j.id === job.id); $('#pa').value = job.order.parts; $('#slip').innerHTML = slip(job);}); });
const dz = e => page === 'footage' && e.dataTransfer?.types.includes('Files');
document.addEventListener('dragover', e => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); if (dz(e)) $('#drop').classList.add('over'); });
document.addEventListener('dragleave', e => { if (!e.relatedTarget) $('#drop')?.classList.remove('over'); });
document.addEventListener('drop', e => { e.preventDefault(); $('#drop')?.classList.remove('over'); if (dz(e) && !window.pywebview) say('A browser hides where dropped files are. Paste the path instead, or use the program window.'); });
addEventListener('hashchange', render); addEventListener('pywebviewready', () => { lastHTML = ''; render(); });
safe(async () => { J = await ask('GET', '');render(); poll(); });

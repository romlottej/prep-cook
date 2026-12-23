'use strict';
const APP = document.title, KEY = new URLSearchParams(location.search).get('t') || '';
const KINDS = {
  camera: ['Camera', 'Who is in the picture? Write a name, or Wide'], sound: ['Sound', 'Whose microphone is it?'], broll: ['B-roll', 'Pictures to cut to'],
  music: ['Music', 'Intro, ending'], logo: ['Logo', 'Logo, name cards'], old: ['Old finished video', 'Not part of this shoot'], skip: ['Leave out', 'Not used']
};
const PAUSES = { keep: ['Keep them', 'Nothing is taken out.'], calm: ['Shorten long ones', 'Over 1.5 seconds becomes 0.7.'], tight: ['Tight', 'Over 0.7 seconds becomes 0.35.'] };
const PACE = { calm: ['Calm', 'A face may stay 25 to 40 seconds.'], normal: ['Normal', 'Something changes after 14 to 26 seconds.'], lively: ['Lively', 'Something changes after 7 to 14 seconds.'] };
const LANG = { auto: 'Find out by itself', hu: 'Hungarian', en: 'English', de: 'German', fr: 'French', es: 'Spanish', it: 'Italian', pt: 'Portuguese', nl: 'Dutch', pl: 'Polish', cs: 'Czech', sk: 'Slovak', ro: 'Romanian', hr: 'Croatian', sr: 'Serbian', uk: 'Ukrainian' };
const EARS = { auto: ['Automatic', 'Takes the best one this PC can carry.'], small: ['Small', '0.5 GB. For older PCs. Quick, makes more mistakes.'], medium: ['Medium', '1.5 GB. Needs 8 GB of memory.'], turbo: ['Turbo', '1.6 GB. Needs 8 GB of memory. The best choice without a graphics card.'], 'large-v3': ['Large', '3 GB. For an NVIDIA card with 6 GB or more. Very slow without one.'], own: ['My own', 'Any model made for faster-whisper.'] };
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const many = (n, one, more = one + 's') => `${n} ${n === 1 ? one : more}`;
const size = b => b > 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b > 1e6 ? Math.round(b / 1e6) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';
const long = s => { s = Math.round(s); const h = Math.floor(s / 3600), m = String(Math.floor(s / 60) % 60), x = String(s % 60).padStart(2, '0'); return h ? `${h}:${m.padStart(2, '0')}:${x}` : `${m}:${x}`; };
const clock = t => t ? new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '';
let sayT; function say(t) { clearTimeout(sayT); $('#live').textContent = t; sayT = setTimeout(() => { $('#live').textContent = ''; }, 6000); }

/* talking to the program */
let J = null, M = null, T = null;
const styleOf = o => o.style === 'std' ? null : T.styles.find(s => s.id === o.style && s.numbers.pace);
async function ask(method, path, data) {
  let r; try { r = await fetch((path.startsWith('/api/') ? '' : '/api/jobs') + path, { method, headers: { 'X-Token': KEY, 'Content-Type': 'application/json' }, body: data === undefined ? undefined : JSON.stringify(data) }); }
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
V.jobs = () => `<div class="split"><div><div class="intro"><h1>Load it in the evening, find an editable draft in the morning</h1><p>It does the syncing, the camera changes and the pauses. The details and the creative work stay with you.</p></div>
  ${J.length ? `<ul class="jobs">${J.map(j => `<li><a href="${link(j, pageOf(j))}">${esc(j.name)}</a><span>${esc(stateOf(j))}</span><button class="x" data-do="deljob" data-id="${esc(j.id)}" aria-label="Remove ${esc(j.name)}">×</button></li>`).join('')}</ul>` : '<p>No jobs yet. Name the first one.</p>'}
  <form class="row gap" data-form="newjob"><div class="fld mid"><label for="jn">Name of the job</label><input type="text" id="jn" name="n" required maxlength="60" placeholder="Client, topic" autocomplete="off"></div>
  <button class="btn main">Create the job</button></form></div>
  <aside class="side slip"><h2>What is in a package</h2>${listHTML([item('ok', 'Long parts', 'Cut, sound evened out.'), item('ok', 'Subtitles', 'A field for every line. Swear words can be bleeped.'),item('ok', 'A project to go on with', 'Premiere or EDIUS. Every cut and angle can be changed.'), item('ok', 'Morning report', 'The spots to check first.')])}</aside></div>`;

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
  <div class="split"><form data-form="order" id="of">
    <fieldset class="set"><legend class="sr">Long videos</legend><h2>Long videos</h2><div class="fields"><div class="fld num"><label for="pa">Parts</label><input type="number" id="pa" name="parts" min="1" max="20" value="${o.parts}" inputmode="numeric"></div></div></fieldset>
    ${T.styles.length ? `<fieldset class="set"><legend class="sr">Style</legend><h2>Style</h2><div class="fields"><div class="fld mid"><label for="st">Cut it like</label><select id="st" name="style"><option value="std">My choice below</option>${T.styles.map(s => `<option value="${esc(s.id)}"${s.id === o.style ? ' selected' : ''}>${esc(s.name)}</option>`).join('')}</select></div></div></fieldset>` : ''}
    <fieldset class="set"><legend class="sr">Pauses in the talk</legend><h2>Pauses in the talk</h2><div class="fields"><div>${radios('pauses', PAUSES, o.pauses)}</div></div></fieldset>
    <fieldset class="set"><legend class="sr">Camera changes</legend><h2>Camera changes</h2><div class="fields"><div>${radios('pace', PACE, o.pace)}</div></div></fieldset>
    <fieldset class="set"><legend class="sr">Subtitles</legend><h2>Subtitles</h2><div class="fields">${M.installed ? `<div><label class="opt"><input type="checkbox" name="subs"${o.subs ? ' checked' : ''}><b>Write them from the speech</b><span>With the model “${esc(M.name)}”. You correct them afterwards.</span></label></div>
      <div class="fld mid"><label for="la">Spoken language</label><select id="la" name="lang">${Object.entries(LANG).map(([k, v]) => `<option value="${k}"${k === o.lang ? ' selected' : ''}>${v}</option>`).join('')}</select></div>` : '<p>You can type them or load an .srt file when the video is ready. To have them written from the speech, <a href="#/?models">add a speech model</a>.</p>'}</div></fieldset>
    ${M.installed ? `<fieldset class="set"><legend class="sr">Shorts</legend><h2>Shorts</h2><div class="fields"><div class="row"><div class="fld num"><label for="sh">How many</label><input type="number" id="sh" name="shorts" min="0" max="20" value="${o.shorts}" inputmode="numeric"></div>
      <div class="fld len"><label for="le">Longest</label><select id="le" name="len">${[30, 60, 90].map(x => `<option value="${x}"${x === o.len ? ' selected' : ''}>${x} seconds</option>`).join('')}</select></div></div>
      <label class="opt"><input type="checkbox" name="caps"${o.caps ? ' checked' : ''}><b>Captions in the picture</b><span>${M.writer !== 'none' && M.writers.length ? 'The moments are picked by a language model.' : 'The moments are picked by fixed rules. A language model picks better, see “AI models”.'}</span></label>
      <label class="opt"><input type="checkbox" name="upright"${o.upright ? ' checked' : ''}><b>The long parts upright too</b><span>The crop follows whoever speaks. You can move it afterwards.</span></label></div></fieldset>` : ''}
    <fieldset class="set"><legend class="sr">Project files</legend><h2>Project files</h2><div class="fields"><div>
      <label class="opt"><input type="checkbox" name="premiere"${o.premiere ? ' checked' : ''}><b>Premiere project</b></label>
      <label class="opt"><input type="checkbox" name="edius"${o.edius ? ' checked' : ''}><b>EDIUS project</b><span>Not tested in EDIUS yet.</span></label></div>
      ${j.versions.length ? '' : `<div class="fld mid"><label for="ou">Put the package</label><select id="ou" name="out"><option value="footage"${o.out === 'footage' ? ' selected' : ''}>Next to the footage</option><option value="jobs"${o.out === 'jobs' ? ' selected' : ''}>In the folder of the job</option></select></div>`}</div></fieldset>
  </form><aside class="side slip" aria-label="Your order"><h2>Your order</h2><div id="slip">${slip(j)}</div></aside></div>`; };
const mins = m => m < 1 ? 'less than a minute' : many(Math.round(m), 'minute');
const styleText = s => `A face stays ${s.numbers.pace.join(' to ')} seconds.${s.numbers.pauses ? ` Pauses over ${s.numbers.pauses[0]} seconds become ${s.numbers.pauses[1]}.` : ''}`;
function slip(j) {
  const o = j.order, st = styleOf(o), b = blocked(j), proj = [o.premiere && 'Premiere', o.edius && 'EDIUS'].filter(Boolean), n = (j.versions[0]?.n || 0) + 1;
  const L = [item('ok', o.parts === 1 ? '1 long video' : `${o.parts} long parts`, o.parts === 1 ? '' : 'Split in the pauses.'), ...(st ? [item('ok', 'Style: ' + st.name, styleText(st) + ' This replaces your choice below.')] : []), ...(st?.numbers.pauses ? [] : [item('ok', 'Pauses: ' + PAUSES[o.pauses][0].toLowerCase(), PAUSES[o.pauses][1])]), ...(st ? [] : [item('ok', 'Cameras: ' + PACE[o.pace][0].toLowerCase(), PACE[o.pace][1])]),
    ...(o.subs ? [item('ok', 'Subtitles', `From the speech. ${o.lang === 'auto' ? 'It finds out the language by itself' : 'Language: ' + LANG[o.lang]}.`)] : []),
    ...(o.upright ? [item('ok', 'Upright too', 'Every long part once more, 9:16.')] : []),
    ...(o.shorts ? [item('ok', many(o.shorts, 'short'), `Upright, up to ${o.len} seconds, ${o.caps ? 'with' : 'without'} captions.`)] : []),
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
  <div class="split"><ol class="steps">${c.steps.map((s, i) => { const d = i < c.step || done, n = i === c.step && !done; return `<li class="${d ? 'done' : n ? 'now' : ''}"${n ? ' aria-current="step"' : ''}><span>${i + 1}</span><div><b>${s.name}</b>${n ? `<small>${s.text}</small>` : ''}</div><span>${d ? 'Done' : n ? (c.state === 'run' && !c.waiting ? 'Working' : 'Waiting') : ''}</span></li>`; }).join('')}</ol>
  <aside class="side slip" aria-label="This run"><h2>This run</h2>${listHTML([item('ok', 'Started ' + clock(c.started), c.finished && !running(j) ? 'Ended ' + clock(c.finished) : 'The footage is worked on at this PC only.'), ...(c.problems.length ? c.problems.map(p => item('ok', p.title, p.text)) : [item('ok', 'No problems so far', 'You will see them here and in the report.')])])}</aside></div>`; };

V.package = j => { if (!j.versions.length) return `<div class="intro"><h1>No package yet</h1><p>It appears here when the job is finished.</p></div><a class="btn main" href="${link(j, j.cook.state === 'idle' ? 'order' : 'cooking')}">${j.cook.state === 'idle' ? 'Go to the order' : 'See the cooking'}</a>`;
  const top = j.versions[0];
  return `<div class="intro"><h1>Version ${top.n} is ready</h1><p>Watch the spots under “Look here first”. Then make another version, or take over.</p></div>
  <div class="split report"><div>${j.versions.map((v, i) => `<section class="ver${i ? ' old' : ''}" aria-label="Version ${v.n}"><div><b>v${v.n}</b><p class="small muted">${i ? 'Kept, still opens' : 'Newest'}</p></div><div>
    <h3>${many(v.order.parts, 'part')}, pauses: ${PAUSES[v.order.pauses][0].toLowerCase()}, cameras: ${PACE[v.order.pace][0].toLowerCase()}</h3>
    <ul class="frames">${v.parts.map((p, k) => `<li><button class="frame" data-do="play" data-n="${v.n}" data-i="${k + 1}"><img src="${url(j, `versions/${v.n}/picture/${k + 1}`)}" alt="" width="480" height="270" loading="lazy"><b>${esc(p.name)}</b><span>${long(p.seconds)}, ${many(p.cuts, 'picture change')}</span></button></li>`).join('')}</ul>
    ${v.shorts.length ? `<h3>${v.shorts.some(s => s.by === 'whole') ? many(v.shorts.length, 'upright video') : many(v.shorts.length, 'short')}</h3><ul class="frames tall">${v.shorts.map((s, k) => `<li><button class="frame" data-do="playshort" data-n="${v.n}" data-i="${k + 1}"><img src="${url(j, `versions/${v.n}/short_picture/${k + 1}`)}" alt="" width="270" height="480" loading="lazy"><b>${esc(s.title || s.name)}</b><span>${long(s.seconds)}${s.by === 'rules' ? ', picked by rules' : ''}</span></button></li>`).join('')}</ul>` : ''}
    ${v.final ? `<p class="small">${v.final === 'old' ? 'The subtitles were changed after the finished videos were made. Make them again.' : 'The videos and the project with your subtitles and bleeps are in the folder “final”.'}</p>` : ''}
    <div class="acts"><button class="btn${i ? '' : ' main'}" data-do="take" data-n="${v.n}">Take over v${v.n}</button><a class="btn" href="${link(j, `subtitles/${v.n}/1`)}">Subtitles and bleeps</a>${v.shorts.length ? `<a class="btn" href="${link(j, `crops/${v.n}/101`)}">Crops</a>` : ''}</div></div></section>`).join('')}</div>
  <aside class="side"><section class="slip"><h2>Look here first</h2><ul>${top.look.map(x => { const k = top.parts.findIndex(p => p.name === x.part); const t = `<b>${esc(x.title)}</b><span>${esc([x.where, x.text].filter(Boolean).join('. '))}</span>`; return `<li class="${x.level === 'fail' ? 'stop' : 'ok'}">${k < 0 ? t : `<button class="jump" data-do="play" data-n="${top.n}" data-i="${k + 1}" data-at="${x.at}">${t}</button>`}</li>`; }).join('') || '<li><b>Nothing stood out</b><span>Watch it once anyway.</span></li>'}</ul></section>
  <div class="fld gap"><h2>Not right yet?</h2><p>Change the names, the parts, the pauses or the pace. Version ${top.n} stays as it is, and your corrected subtitles come along.</p><a class="btn" href="${link(j, 'order')}">Make version ${top.n + 1}</a></div></aside></div>`; };

V.models = () => { const m = M, ready = m.installed && m.here; return `<div class="intro"><h1>AI models</h1><p>The program works without AI. Add a speech model and it writes the subtitles for you and can make shorts. All models run on this PC: nothing you shoot is uploaded.</p><div class="acts"><button class="btn${ready ? '' : ' main'}" data-do="findmodels"${m.busy ? ' disabled' : ''}>Find suitable AI models</button></div></div>
  <div class="split"><form id="mf"><fieldset class="set"><legend class="sr">Speech model</legend><h2>Speech model</h2><div class="fields"><div>${Object.entries(EARS).map(([k, [t, d]]) => `<label class="opt"><input type="radio" name="ear" value="${k}"${k === m.ear ? ' checked' : ''}><b>${t}</b><span>${d}</span></label>`).join('')}</div>
    <div class="fld path"><label for="ow">Name or folder of my own model</label><input type="text" id="ow" name="own" value="${esc(m.own)}" maxlength="300" autocomplete="off" spellcheck="false" placeholder="D:\\models\\my-whisper, or a name on Hugging Face"></div></div></fieldset>
    <fieldset class="set"><legend class="sr">Language model</legend><h2>Language model</h2><div class="fields"><p>It reads the talk and picks the moments for the shorts. It comes from <b>Ollama</b>, a free program. The button above finds one that fits; any other model you have in Ollama appears here too. A bigger one picks better.</p>
      <div class="fld mid"><label for="wr">Pick shorts with</label><select id="wr" name="writer"><option value="auto">${m.writers.length ? `The biggest this PC can carry (${m.auto ? esc(m.auto) : 'none fits'})` : 'The biggest this PC can carry (none found yet)'}</option>${m.writers.map(w => `<option${w === m.writer ? ' selected' : ''}>${esc(w)}</option>`).join('')}<option value="none"${m.writer === 'none' ? ' selected' : ''}>Fixed rules, no language model</option></select></div></div></fieldset></form>
  <aside class="side slip" aria-label="This PC"><h2>This PC</h2>${listHTML([item('ok', m.memory + ' GB of memory', m.card ? `Graphics card: ${m.card}.` : 'No NVIDIA card was found. The processor does the work.'), m.busy ? item('ok', m.busy, 'This can take minutes. You can go on working.') : item(ready ? 'ok' : 'miss', ready ? `“${m.name}” is ready` : `the model “${m.name}”`, ready ? 'Switch the subtitles on in the order.' : m.installed ? 'It has to be downloaded once.' : 'The add-on and the model are downloaded once. That needs the internet.'), ...(m.error ? [item('stop', 'That did not work', m.error)] : [])])}
    ${ready ? '' : `<button class="btn" data-do="getmodel"${m.busy ? ' disabled' : ''}>${m.installed ? 'Download it' : 'Install it'}</button>`}</aside></div>`; };

V.teach = () => `<div class="intro"><h1>Teach it with your own material</h1><p>Nothing is sent anywhere. What it learns stays on this PC.</p></div>
  <section class="teach" aria-labelledby="t1"><header><h2 id="t1">How you cut</h2><p class="muted">Give it finished videos of a client or a show. It measures how long a shot stays and how long a pause may be, and cuts that way. Works without AI.</p></header><div>
    ${T.styles.map(s => `<div class="style"><div class="acts"><h3>${esc(s.name)}</h3><button class="link" data-do="delstyle" data-id="${esc(s.id)}">Remove</button></div><p>${s.numbers.pace ? styleText(s) : 'Nothing measured yet.'} <span class="muted">${s.videos.length ? `From ${many(s.videos.length, 'video')}, ${mins(s.minutes)}.` : ''}${s.waiting ? ` Measuring, ${many(s.waiting, 'video')} left.` : ''}</span></p>${s.error ? `<p class="err">${esc(s.error)}</p>` : ''}
      <form class="row" data-form="measure" data-id="${esc(s.id)}"><div class="fld path"><label for="p-${esc(s.id)}">Path of a finished video or a folder</label><input type="text" id="p-${esc(s.id)}" name="n" required autocomplete="off" spellcheck="false"></div><button class="btn">Measure</button></form></div>`).join('')}
    <form data-form="style" class="row"><div class="fld mid"><label for="sn">New style: client or show</label><input type="text" id="sn" name="n" required maxlength="50" autocomplete="off"></div><button class="btn">Add the style</button></form></div></section>
  <section class="teach" aria-labelledby="t2"><header><h2 id="t2">Names and words</h2><p class="muted">The speech model listens for these: people, places, brands. Up to about 60 words.</p></header><div>
    <div class="fld"><label for="kn">With commas between them</label><textarea id="kn" maxlength="600" spellcheck="false">${esc(T.known)}</textarea></div>
    ${T.suggested.length ? `<p>From your corrections, press to add:</p><div class="acts">${T.suggested.map(w => `<button class="btn" data-do="know" data-w="${esc(w)}">${esc(w)}</button>`).join('')}</div>` : '<p class="muted small">Words you correct in the subtitles are offered here.</p>'}</div></section>
  <section class="teach" aria-labelledby="t3"><header><h2 id="t3">Train a speech model</h2><p class="muted">Your corrected subtitles are pairs of voice and right text. That is what a model learns from.</p></header><div>
    <ol class="how"><li>Correct a part to its end and tick “Every line is right” there. ${T.checked ? `${many(T.checked, 'part is', 'parts are')} ready.` : 'No part is ready yet.'} Wrong lines teach mistakes.</li><li>Make the training folder: short sound files and a list with their text.</li><li>Train with it on a strong PC or with a training service. The README shows how. The program itself does not train.</li><li>Put the new model under <a href="#/?models">AI models, My own</a>.</li></ol>
    <div class="acts"><button class="btn main" data-do="lesson"${T.checked && !T.busy ? '' : ' disabled'}>${T.busy ? 'Making it' : 'Make the training folder'}</button></div>
    ${T.error ? `<p class="err">${esc(T.error)}</p>` : ''}${T.made ? `<p>${many(T.made.pairs, 'pair')}, ${mins(T.made.minutes)} of speech.</p><div class="tree"><b>${esc(T.made.folder)}</b></div>` : ''}<p class="muted small">Use only voices of people who agreed to it.</p></div></section>`;

/* subtitles: E is what is open; its lines are [start, end, text], words between *stars* are bleeped */
let E = null;
const tm = s => { const ms = Math.round(s * 1000), h = Math.floor(ms / 3600000), p = (x, n = 2) => String(x).padStart(n, '0'); return (h ? h + ':' : '') + `${h ? p(Math.floor(ms / 60000) % 60) : Math.floor(ms / 60000)}:${p(Math.floor(ms / 1000) % 60)}.${p(ms % 1000, 3)}`; };
const secs = t => { const m = /^\s*(?:(\d+):)?(\d+):(\d{1,2})(?:[.,](\d{1,3}))?\s*$/.exec(t); return m ? (+m[1] || 0) * 3600 + +m[2] * 60 + +m[3] + +`0.${m[4] || 0}` : null; };
const masked = t => t.replace(/\*([^*]+)\*/g, (_, w) => w.replace(/[\p{L}\p{N}_]+/gu, x => x[0] + '*'.repeat(x.length - 1)));
const ids = v => [...v.parts.map((_, k) => k + 1), ...v.shorts.map((_, k) => 101 + k)];                 /* shorts are counted from 101 */
V.subtitles = j => { const [n, i] = sub, v = j.versions.find(x => x.n === n); return `<div class="intro"><h1>Subtitles</h1><p>Version ${n}. Everything is saved as you type. Words between *stars* are bleeped.</p></div>
  ${v.parts.length + v.shorts.length > 1 ? `<nav class="acts tabs" aria-label="Videos">${ids(v).map(k => `<a class="btn" href="${link(j, `subtitles/${n}/${k}`)}"${k === i ? ' aria-current="page"' : ''}>${esc((k > 100 ? v.shorts[k - 101] : v.parts[k - 1]).name)}</a>`).join('')}</nav>` : ''}
  <div class="subs"><div class="side"><div class="screen"><video id="sv"${i > 100 ? ' class="up"' : ''} controls preload="metadata" src="${url(j, `versions/${n}/${i > 100 ? 'clean/' + (i - 100) : 'part/' + i}`)}"></video><p id="cap" aria-hidden="true"></p></div>
    <div class="acts"><button class="btn" data-do="setstart">Starts here</button><button class="btn" data-do="setend">Ends here</button><button class="btn" data-do="addline">New line here</button><button class="btn" data-do="undo" id="un">Undo</button></div><p class="small muted">Ctrl + Space plays and stops.</p>
    <section class="slip" aria-label="Swear words"><h2>Swear words</h2><div id="sw"></div></section>
    <section class="slip" aria-label="Finished video"><h2>Finished video</h2><label class="opt"><input type="checkbox" id="burn" checked><b>Write the subtitles into the picture</b><span>Without this you get the bleeps only.${v.shorts.length ? ' Shorts always get theirs.' : ''}</span></label><p>You also get the project once more, with the bleeps in it.</p><button class="btn main" data-do="finish">Make the finished ${ids(v).length > 1 ? 'videos' : 'video'}</button></section>
    ${i > 100 ? '' : '<label class="opt"><input type="checkbox" id="right"><b>Every line is right</b><span>Tick it when you have checked this part to its end. Only then is it used to train a speech model.</span></label>'}</div>
  <div><form class="row" data-form="swap"><div class="fld path"><label for="fi">Find</label><input type="text" id="fi" name="n" required autocomplete="off"></div><div class="fld path"><label for="re">Replace with</label><input type="text" id="re" autocomplete="off"></div><button class="btn">Replace in ${ids(v).length > 1 ? 'all videos' : 'all lines'}</button></form>
    <div class="acts"><label class="btn file-b">Load an .srt file<input type="file" id="srt" accept=".srt" class="sr"></label><button class="link" data-do="again" id="ag" hidden>Start over from the speech</button></div><ol class="lines" id="sl"></ol></div></div>`; };
/* where the upright picture sits in every shot */
let C = null, allShots = false;
V.crops = j => { const [n, i] = sub, v = j.versions.find(x => x.n === n); return `<div class="intro"><h1>Crops</h1><p>The bright part of each picture is what the upright video shows. Drag it to where it should be.</p></div>
  ${v.shorts.length > 1 ? `<nav class="acts tabs" aria-label="Videos">${v.shorts.map((s, k) => `<a class="btn" href="${link(j, `crops/${n}/${101 + k}`)}"${101 + k === i ? ' aria-current="page"' : ''}>${esc(s.name)}</a>`).join('')}</nav>` : ''}
  <div class="split"><div id="cl"></div><aside class="side slip" aria-label="Finished video"><h2>When you are done</h2><p>The upright videos are made again with your crops, and the project too. In the project every original camera lies whole under the cut, so you can also arrange it there.</p><button class="btn main" data-do="finish">Make the finished videos</button></aside></div>`; };
const cropAt = () => at(job) + `/versions/${sub[0]}/crops/${sub[1]}`;
async function openCrops() { const key = sub.join('/') + job.id; if (C?.key === key) return; C = { key, shots: [] }; const mine = C, d = await ask('GET', cropAt()); if (C === mine) { C.shots = d.shots; allShots = !d.shots.some(s => s.check); drawCrops(); } }
const boxed = s => `--w:${s.wide};--h:${s.high};--l:${Math.min(1 - s.wide, Math.max(0, s.x - s.wide / 2))};--t:${Math.min(1 - s.high, Math.max(0, s.y - s.high / 2))}`;
function drawCrops() {
  const low = C.shots.filter(s => s.check), L = allShots ? C.shots : low;
  $('#cl').innerHTML = `<div class="acts"><button class="btn" data-do="lowshots" aria-pressed="${!allShots}">To check: ${low.length}</button><button class="btn" data-do="allshots" aria-pressed="${allShots}">All shots: ${C.shots.length}</button></div>
    <ol class="crops">${L.map(s => `<li id="shot${s.k}"><div class="pic" data-k="${s.k}"><img src="${url(job, `versions/${sub[0]}/crop_picture/${sub[1]}/${s.k}`)}" alt="" width="640" height="360" loading="lazy" draggable="false"><i></i></div>
      <div class="fld"><b>${long(s.at)}, ${s.seconds.toFixed(1)} seconds</b>${s.check ? `<span class="warn">Check this: ${esc(s.check)}.</span>` : ''}${s.moves ? '<span>The crop moves along here. If you move it, it stands still.</span>' : ''}
      <label for="cx${s.k}">Left or right</label><input type="range" id="cx${s.k}" data-k="${s.k}" min="0" max="1" step="0.005" value="${s.x}">
      <div class="acts">${s.people.length > 1 ? s.people.map((x, q) => `<button class="btn" data-do="person" data-k="${s.k}" data-x="${x}">Person ${q + 1}</button>`).join('') : ''}${s.check ? `<button class="btn" data-do="person" data-k="${s.k}" data-x="${s.x}">It is right</button>` : ''}</div>
      ${s.same ? `<label class="opt"><input type="checkbox" id="sa${s.k}"><b>Also in ${s.same === 1 ? 'the other shot' : `the ${s.same} other shots`} from this camera</b></label>` : ''}</div></li>`).join('') || '<li class="none">Nothing to check here.</li>'}</ol>`;
  for (const s of L) $(`#shot${s.k} .pic`).style.cssText = boxed(s);
}
function slide(k, x) { const s = C.shots.find(s => s.k === k); s.x = Math.min(1, Math.max(0, x)); $(`#cx${k}`).value = s.x; $(`#shot${k} .pic`).style.cssText = boxed(s); }
async function moveCrop(k, x) { const mine = C, d = await ask('PUT', `${cropAt()}/${k}`, { x, same: !!$(`#sa${k}`)?.checked }); if (C !== mine) return; C.shots = d.shots; const id = document.activeElement?.id; drawCrops(); (document.getElementById(id) || $('#cl button')).focus({ preventScroll: true }); say('Saved. Make the finished videos when you are done.'); }
addEventListener('pointerdown', e => { const p = e.target.closest?.('.pic'); if (!p || e.button) return; e.preventDefault(); const k = +p.dataset.k, r = p.getBoundingClientRect(), go = m => slide(k, (m.clientX - r.left) / r.width); p.setPointerCapture(e.pointerId); go(e); p.onpointermove = go; p.onpointercancel = () => { p.onpointermove = p.onpointerup = null; }; p.onpointerup = () => { p.onpointermove = p.onpointerup = null; safe(() => moveCrop(k, C.shots.find(s => s.k === k).x)); }; });
addEventListener('input', e => { if (e.target.matches('.crops input[type=range]')) slide(+e.target.dataset.k, +e.target.value); });
addEventListener('change', e => { if (e.target.matches('.crops input[type=range]')) safe(() => moveCrop(+e.target.dataset.k, +e.target.value)); });
const rest = (n, i) => at(job) + `/versions/${n}/subtitles/${i}`;
async function openSubs() {
  const key = sub.join('/') + job.id; if (E?.key === key) return; const mine = E = { key, path: rest(...sub), lines: [], marks: [], undo: [], cur: -1, ask: 0 };
  try { const d = await ask('GET', mine.path); if (E !== mine) return; Object.assign(mine, { lines: d.lines, marks: d.marks, words: d.words, end: d.end }); $('#ag').hidden = !d.words; if ($('#right')) $('#right').checked = d.right; draw(); watch(); } catch (e) { say(e.message); }
}
function draw() {
  $('#sl').innerHTML = E.lines.map((l, i) => `<li data-l="${i}"><div class="tm"><input type="text" aria-label="Start of line ${i + 1}" data-t="0" value="${tm(l[0])}"><input type="text" aria-label="End of line ${i + 1}" data-t="1" value="${tm(l[1])}"></div>
    <textarea rows="2" aria-label="Line ${i + 1}">${esc(l[2])}</textarea><div class="ra"><button data-do="bleep">Bleep the word</button><button data-do="split">Split</button>${i + 1 < E.lines.length ? '<button data-do="join">Join with next</button>' : ''}<button data-do="delline">Delete</button></div></li>`).join('') || '<li class="none">No subtitles yet. Load an .srt file, or play the video and press “New line here”.</li>';
  drawMarks(); $('#un').disabled = !E.undo.length;
}
function drawMarks() {
  const m = E.marks, open = m.filter(x => !x.bleep).length; document.querySelectorAll('#sl [data-l]').forEach(li => li.classList.toggle('flag', m.some(x => x.line === +li.dataset.l && !x.bleep)));
  $('#sw').innerHTML = `<p>${m.length ? `${many(m.length, 'word')}, ${m.length - open} bleeped.` : 'None found. Mark any word yourself: put the cursor in it and press “Bleep the word”.'}</p>${open ? '<button class="btn main" data-do="bleepall">Bleep all</button>' : ''}<ul>${m.map((x, k) => `<li><button class="jump" data-do="hear" data-k="${k}"><b>${esc(x.text)}</b><span>${long(x.start)}, ${x.bleep ? 'bleeped' : 'can be heard'}</span></button><button class="link" data-do="mark" data-k="${k}" aria-label="${x.bleep ? 'Take the bleep off' : 'Bleep'} ${esc(x.text)}">${x.bleep ? 'Take off' : 'Bleep'}</button></li>`).join('')}</ul>`;
}
/* lines that somebody else wrote while this page is open */
async function others() {
  const e = E, at = job.versions.find(v => v.n === sub[0])?.edited; if (e.edited === at || $('#sl').contains(document.activeElement)) return;
  const d = await ask('GET', e.path); if (E !== e || e.timer) return; e.edited = at; if (JSON.stringify(d.lines) !== JSON.stringify(e.lines)) { snap(); Object.assign(e, { lines: d.lines, marks: d.marks }); draw(); say('The subtitles were changed elsewhere and are shown again.'); }
}
const snap = () => { E.undo.push(JSON.stringify(E.lines)); if (E.undo.length > 100) E.undo.shift(); $('#un').disabled = false; };
function save(now) { const e = E; if (!e) return; clearTimeout(e.timer); e.timer = 0; const go = async () => { e.timer = 0; const k = ++e.ask; try { const d = await ask('PUT', e.path, { lines: e.lines }); if (k === e.ask && !e.timer && E === e) { if (d.lines.length === e.lines.length) d.lines.forEach((l, i) => { e.lines[i][0] = l[0]; e.lines[i][1] = l[1]; }); e.marks = d.marks; times(); drawMarks(); } } catch (x) { say('Not saved: ' + x.message); } }; if (now) return go(); e.timer = setTimeout(go, 500); }
const times = () => document.querySelectorAll('#sl [data-t]').forEach(x => { const l = E.lines[x.closest('li').dataset.l]; if (l && x !== document.activeElement) x.value = tm(l[x.dataset.t]); });
function edit(f, focus) { snap(); f(E.lines); E.lines.sort((a, b) => a[0] - b[0]); draw(); if (focus !== undefined) focusLine(focus); return save(true); }
function focusLine(i, seek = true) { const t = $(`#sl [data-l="${i}"] textarea`); if (!t) return; E.quiet = !seek; t.focus({ preventScroll: true }); t.scrollIntoView({ block: 'nearest' }); E.quiet = false; }
function star(l, a, b) { const t = E.lines[l][2], s = t.lastIndexOf('*', a), on = [...t.matchAll(/\*([^*]+)\*/g)].find(m => m.index < a + 1 && m.index + m[0].length > a); return on ? t.slice(0, on.index) + on[1] + t.slice(on.index + on[0].length) : t.slice(0, a) + '*' + t.slice(a, b) + '*' + t.slice(b); }
/* the picture shows the line; the bleep is a tone over the muted voice, as in the finished video */
let snd = null;
function watch() {
  const v = $('#sv'), e = E; v.addEventListener('play', () => { if (snd?.v !== v) { snd?.x.close(); const x = new AudioContext(), voice = x.createGain(), tone = x.createGain(), o = x.createOscillator(); x.createMediaElementSource(v).connect(voice).connect(x.destination); o.frequency.value = 1000; tone.gain.value = 0; o.connect(tone).connect(x.destination); o.start(); snd = { v, x, voice, tone }; } snd.x.resume(); });
  (function look() { if (E !== e || !v.isConnected) return; const t = v.currentTime, i = e.lines.findIndex(l => l[0] <= t && t < l[1]), c = $('#cap'), text = i < 0 ? '' : masked(e.lines[i][2]); if (c.textContent !== text) c.textContent = text;
    if (i !== e.at) { document.querySelectorAll('#sl .on').forEach(x => x.classList.remove('on')); $(`#sl [data-l="${i}"]`)?.classList.add('on'); if (i >= 0 && !v.paused && !$('#sl').contains(document.activeElement)) $(`#sl [data-l="${i}"]`).scrollIntoView({ block: 'nearest' }); e.at = i; }
    if (snd?.v === v) { const b = !v.paused && e.marks.some(m => m.bleep && m.start <= t && t < m.end); snd.voice.gain.value = b ? 0 : 1; snd.tone.gain.value = b && !v.muted ? .11 * v.volume : 0; e.tone = b; } requestAnimationFrame(look); })();
}
const lineOf = e => +e.closest('[data-l]').dataset.l, curLine = () => { if (E.cur < 0 || !E.lines[E.cur]) throw new Error('Click into a line first.'); return E.cur; };
const srtLines = t => t.replace(/\r/g, '').split(/\n\s*\n/).map(b => { const m = /(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)[^\n]*\n([\s\S]*)/.exec(b); return m && [+m[1] * 3600 + +m[2] * 60 + +m[3] + m[4] / 1000, +m[5] * 3600 + +m[6] * 60 + +m[7] + m[8] / 1000, m[9].replace(/<[^>]+>/g, '').trim()]; }).filter(Boolean);
document.addEventListener('focusin', e => { const li = e.target.closest('#sl [data-l]'); if (!li || !E) return; const i = +li.dataset.l; if (i !== E.cur) { E.cur = i; E.typed = false; if (!E.quiet && e.target.matches('textarea')) $('#sv').currentTime = E.lines[i][0] + .01; } });
document.addEventListener('input', e => { if (!E || !e.target.matches('#sl textarea')) return; if (!E.typed) { snap(); E.typed = true; } E.lines[lineOf(e.target)][2] = e.target.value; save(); });
document.addEventListener('keydown', e => { if (E && e.ctrlKey && e.code === 'Space') { e.preventDefault(); const v = $('#sv'); v.paused ? v.play() : v.pause(); } });

/* routing */
const PAGES = ['footage', 'order', 'cooking', 'package'];
let job = null, page = 'jobs', sub = [], lastHash = null, lastHTML = '';
function render() {
  if (!J) return;
  const [a = 'jobs', b, n, i] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);
  job = J.find(j => j.id === a) || null; page = a === '?models' ? 'models' : a === '?teach' ? 'teach' : !job ? 'jobs' : ['subtitles', 'crops'].includes(b) && job.versions.some(v => v.n === +n && ids(v).includes(+i) && (b === 'subtitles' || i > 100)) ? b : PAGES.includes(b) ? b : 'footage'; sub = [+n, +i];
  const act = document.activeElement?.id, typed = act && document.activeElement.matches('input[type=text]') ? document.activeElement.value : null, html = !(M && T) && ['order', 'models', 'teach'].includes(page) ? '<div class="intro"><h1>One moment</h1></div>' : V[page](job);
  if (html !== lastHTML || lastHash !== location.hash) { $('#main').innerHTML = lastHTML = html; if (act && document.getElementById(act)) { const e = document.getElementById(act); if (typed !== null) e.value = typed; e.focus({ preventScroll: true }); } }
  for (const [k, p] of [['m', 'models'], ['t', 'teach']]) $('#nav-' + k).toggleAttribute('aria-current', page === p); if (page === 'subtitles') openSubs(); else E = null; if (page === 'crops') safe(openCrops); else C = null;
  const t = $('#track'); t.hidden = !job;
  if (job) { const d = { footage: job.files.length && !blocked(job).length, order: job.cook.state !== 'idle', cooking: job.cook.state === 'done', package: false };
    t.innerHTML = PAGES.map(p => `<a href="${link(job, p)}" class="${d[p] ? 'done' : ''}"${p === page || p === 'package' && ['subtitles', 'crops'].includes(page) ? ' aria-current="step"' : ''}>${p[0].toUpperCase() + p.slice(1)}</a>`).join('');
    $('.night .now')?.style.setProperty('--p', Math.max(.04, job.cook.progress)); }
  document.title = (job ? job.name + ', ' : '') + page + ' | ' + APP;
  if (lastHash !== location.hash) { if (lastHash !== null) { $('#main').focus({ preventScroll: true }); scrollTo(0, 0); } lastHash = location.hash; }
}
let ticks = 0;
async function poll() {                                                       /* every second while something runs; else now and then, because an agent or a second window may have changed something */
  if (J?.some(running) || ++ticks % 4 === 0 && !document.hidden) try { const was = J.filter(running).map(j => j.id); J = await ask('GET', ''); for (const j of J) if (was.includes(j.id) && !running(j)) say(j.cook.state === 'done' ? `“${j.name}” is ready.` : `“${j.name}”: ${j.cook.message || 'stopped'}`); render(); if (E && !E.timer) await others(); } catch (e) { say(e.message); }
  if (M?.busy) try { const m = await ask('GET', '/api/models'), was = M.busy; M = m; if (was !== m.busy) { render(); if (!m.busy) say(m.error || 'The speech model is ready.'); } } catch (e) { say(e.message); }
  if (T && (T.busy || T.styles.some(s => s.waiting))) try { T = await ask('GET', '/api/teach'); render(); } catch (e) { say(e.message); }
  setTimeout(poll, 1000);
}
const go = h => { if (location.hash === h) render(); else location.hash = h; };
function dialog(html, cls = '') { const d = $('#dlg'); d.className = cls; d.innerHTML = html; if (!d.open) d.showModal(); }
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
  playshort(e) { const v = job.versions.find(x => x.n === +e.dataset.n), s = v.shorts[e.dataset.i - 1]; dialog(`<h2 id="dlg-t">${esc(s.title || s.name)}</h2><p>${esc(s.why)}</p><video class="up" controls autoplay src="${url(job, `versions/${v.n}/short/${e.dataset.i}`)}"></video><div class="acts"><button class="btn" data-do="close">Close</button></div>`); },
  delstyle(e) { const s = T.styles.find(x => x.id === e.dataset.id); dialog(`<h2 id="dlg-t">Remove “${esc(s.name)}”?</h2><p>What was measured is lost. The videos and finished versions stay.</p><div class="acts"><button class="btn main" data-do="delstyle2" data-id="${esc(s.id)}">Remove the style</button><button class="btn" data-do="close">Keep it</button></div>`); },
  async delstyle2(e) { $('#dlg').close(); T = await ask('DELETE', '/api/styles/' + encodeURIComponent(e.dataset.id)); render(); },
  async know(e) { T = await ask('PUT', '/api/teach', { words: [T.known, e.dataset.w].filter(Boolean).join(', ') }); render(); }, async lesson() { T = await ask('POST', '/api/teach/lesson'); render(); },
  async findmodels() { say('Looking at your PC.'); const s = await ask('GET', '/api/models/suggest'), p = s.pc, w = s.writer, row = (t, x, what) => `<li><b>${what}: ${x.name ? esc(x.name) : 'none'}</b><span>${esc(x.why)}${x.name ? (x.ready ? ' It is here already.' : ` ${x.size} GB to download.`) : ''}</span></li>`, need = !s.speech.ready || w.name && !w.ready;
    say(''); dialog(`<h2 id="dlg-t">What fits your PC</h2><p>${p.memory} GB of memory, ${many(p.cores, 'processor core')}, ${p.card ? `${esc(p.card)} with ${p.card_memory} GB` : 'no NVIDIA card'}, ${p.disk} GB free on the disk.</p><ul class="slip pick">${row('', s.speech, 'Speech model')}${row('', w, 'Language model')}</ul>
      ${w.name && !w.ready && !s.ollama ? '<p>The language model needs <b>Ollama</b>, a free program. <a href="https://ollama.com/download" target="_blank" rel="noopener">Get Ollama</a>, start it, then look again. Without it you get the speech model only.</p>' : ''}${s.speech.room ? '' : '<p class="err">There is not enough free space on the disk for the speech model.</p>'}
      <div class="acts">${need && s.speech.room ? '<button class="btn main" data-do="takemodels">Yes, install</button>' : ''}${w.name && !w.ready && !s.ollama ? '<button class="btn" data-do="findmodels">Look again</button>' : ''}<button class="btn" data-do="close">${need ? 'Not now' : 'Close'}</button></div>`); },
  async takemodels() { $('#dlg').close(); M = await ask('POST', '/api/models/suggested'); render(); },
  async getmodel() { M = await ask('POST', '/api/models/get'); render(); },
  undo() { if (!E.undo.length) return; E.lines = JSON.parse(E.undo.pop()); E.typed = false; draw(); return save(true); },
  setstart() { const i = curLine(), t = $('#sv').currentTime; return edit(L => { if (t >= L[i][1]) L[i][1] = t + 1; L[i][0] = t; }); }, setend() { const i = curLine(), t = $('#sv').currentTime; if (t <= E.lines[i][0]) throw new Error('The line starts after this point.'); return edit(L => { L[i][1] = t; }); },
  addline() { const t = $('#sv').currentTime, nl = [t, Math.min(t + 2, E.end), '']; const inside = E.lines.find(l => l[0] <= t && t < l[1]); if (inside) nl[1] = Math.max(inside[1], t + .5); const next = E.lines.find(l => l[0] > t); if (next) nl[1] = Math.min(nl[1], next[0]); const saved = edit(L => { if (inside) inside[1] = t; L.push(nl); }); focusLine(E.lines.indexOf(nl), false); return saved; },
  delline(e) { const i = lineOf(e); return edit(L => { L.splice(i, 1); }); },
  join(e) { const i = lineOf(e); return edit(L => { L[i][2] = [L[i][2], L[i + 1][2]].map(x => x.trim()).filter(Boolean).join(' '); L[i][1] = L[i + 1][1]; L.splice(i + 1, 1); }, i); },
  split(e) { const i = lineOf(e), b = e.closest('li').querySelector('textarea'), t = E.lines[i][2]; let c = b.selectionStart; if (c <= 0 || c >= t.length) { c = t.indexOf(' ', t.length / 2); if (c < 0) c = t.lastIndexOf(' '); } if (c <= 0) throw new Error('There is only one word in this line.');
    return edit(L => { const [a, z] = L[i], m = a + (z - a) * c / t.length; L.splice(i, 1, [a, m, t.slice(0, c).trim()], [m, z, t.slice(c).trim()]); }, i + 1); },
  bleep(e) { const i = lineOf(e), b = e.closest('li').querySelector('textarea'), t = E.lines[i][2], w = /[\p{L}\p{N}'’-]/u; let [a, z] = [b.selectionStart, b.selectionEnd]; if (a === z) { while (a > 0 && w.test(t[a - 1])) a--; while (z < t.length && w.test(t[z])) z++; } else { while (a < z && !w.test(t[a])) a++; while (z > a && !w.test(t[z - 1])) z--; } if (a >= z) throw new Error('Put the cursor into the word first.'); return edit(L => { L[i][2] = star(i, a, z); }, i); },
  mark(e) { const m = E.marks[e.dataset.k]; return edit(L => { L[m.line][2] = star(m.line, m.at, m.to); }); },
  bleepall() { const ms = E.marks.filter(m => !m.bleep).reverse(); return edit(L => { for (const m of ms) L[m.line][2] = star(m.line, m.at, m.to); }); },
  hear(e) { const v = $('#sv'); v.currentTime = Math.max(0, E.marks[e.dataset.k].start - 1.5); return v.play(); },
  again() { dialog('<h2 id="dlg-t">Start over from the speech?</h2><p>Your corrections in this part are replaced. “Undo” brings them back while this page is open.</p><div class="acts"><button class="btn main" data-do="again2">Start over</button><button class="btn" data-do="close">Keep my text</button></div>'); },
  async again2() { $('#dlg').close(); snap(); const d = await ask('POST', E.path + '/again'); E.lines = d.lines; E.marks = d.marks; draw(); },
  lowshots() { allShots = false; drawCrops(); }, allshots() { allShots = true; drawCrops(); }, async person(e) { await moveCrop(+e.dataset.k, +e.dataset.x); },
  async finish() { if (E) await save(true); const n = sub[0]; await change('POST', `/versions/${n}/finish`, { burn: $('#burn')?.checked ?? true }); go(link(job, 'cooking')); },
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
  if (f.dataset.form === 'style') safe(async () => { T = await ask('POST', '/api/styles', { name: n }); render(); });
  if (f.dataset.form === 'measure') safe(async () => { T = await ask('POST', `/api/styles/${encodeURIComponent(f.dataset.id)}/videos`, { paths: [n] }); render(); $('#p-' + CSS.escape(f.dataset.id)).value = ''; });
  if (f.dataset.form === 'swap') safe(async () => { const to = $('#re').value, rx = new RegExp(n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), all = ids(job.versions.find(v => v.n === sub[0])); let c = 0; const swap = L => { let k = 0; for (const l of L) l[2] = l[2].replace(rx, () => { k++; return to; }); c += k; return k; };
    if (E.lines.some(l => l[2].search(rx) >= 0)) await edit(swap); for (const i of all) if (i !== sub[1]) { const p = rest(sub[0], i), d = await ask('GET', p); if (swap(d.lines)) await ask('PUT', p, { lines: d.lines }); } say(c ? `Replaced ${c === 1 ? 'once' : c + ' times'}.` : 'Not found in the subtitles.'); });
  if (f.dataset.form === 'path') safe(async () => { await add([n]); $('#pt').value = ''; }); });
document.addEventListener('change', e => { const t = e.target;
  if (t.closest('#mf')) safe(async () => { const d = new FormData($('#mf')); if (t.name === 'own' && t.value.trim()) $('[name=ear][value=own]').checked = true; if (d.get('ear') === 'own' && !$('#ow').value.trim()) { $('#ow').focus(); return; } M = await ask('PUT', '/api/models', { ear: t.name === 'own' && t.value.trim() ? 'own' : d.get('ear'), own: d.get('own'), writer: d.get('writer') }); render(); });
  else if (t.id === 'right') safe(async () => { await save(true); await ask('PUT', E.path + '/right', { on: t.checked }); T = await ask('GET', '/api/teach'); say(t.checked ? 'This part is used for training.' : 'This part is not used for training.'); });
  else if (t.id === 'kn') safe(async () => { T = await ask('PUT', '/api/teach', { words: t.value }); render(); say('Saved.'); });
  else if (t.dataset.t) safe(async () => { const i = lineOf(t), s = secs(t.value); if (s === null) { t.value = tm(E.lines[i][t.dataset.t]); throw new Error('Write the time like 1:23.4'); } const l = E.lines[i]; await edit(() => { l[t.dataset.t] = s; if (l[1] <= l[0]) l[t.dataset.t === '0' ? 1 : 0] = t.dataset.t === '0' ? s + 1 : Math.max(0, s - 1); }); });
  else if (t.id === 'srt') safe(async () => { const L = srtLines(await t.files[0].text()); t.value = ''; if (!L.length) throw new Error('There are no subtitles in this file.'); await edit(X => { X.splice(0, X.length, ...L); }); say(`${many(L.length, 'line')} loaded.`); });
  else if (t.dataset.ch) safe(() => change('PATCH', '/files/' + t.dataset.id, { [t.dataset.ch]: t.value.trim() }));
  else if (t.closest('#of')) safe(async () => { const d = new FormData($('#of')), o = { parts: Math.round(+d.get('parts')) || 1, pauses: d.get('pauses'), pace: d.get('pace'), premiere: d.has('premiere'), edius: d.has('edius') }; if (M.installed) Object.assign(o, { subs: d.has('subs'), lang: d.get('lang'), shorts: Math.round(+d.get('shorts')) || 0, len: +d.get('len'), caps: d.has('caps'), upright: d.has('upright') }); if (d.get('style')) o.style = d.get('style'); if (d.get('out')) o.out = d.get('out');
    put(await ask('PUT', at(job) + '/order', o)); job = J.find(j => j.id === job.id); $('#pa').value = job.order.parts; if ($('#sh')) $('#sh').value = job.order.shorts; $('#slip').innerHTML = slip(job);}); });
const dz = e => page === 'footage' && e.dataTransfer?.types.includes('Files');
document.addEventListener('dragover', e => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); if (dz(e)) $('#drop').classList.add('over'); });
document.addEventListener('dragleave', e => { if (!e.relatedTarget) $('#drop')?.classList.remove('over'); });
document.addEventListener('drop', e => { e.preventDefault(); $('#drop')?.classList.remove('over'); if (dz(e) && !window.pywebview) say('A browser hides where dropped files are. Paste the path instead, or use the program window.'); });
addEventListener('hashchange', () => { if (E?.timer) save(true); render(); if (page === 'teach') safe(async () => { T = await ask('GET', '/api/teach'); render(); }); if (page === 'models') safe(async () => { M = await ask('GET', '/api/models'); render(); }); }); addEventListener('pagehide', () => { if (E?.timer) save(true); }); addEventListener('pywebviewready', () => { lastHTML = ''; render(); });
safe(async () => { J = await ask('GET', ''); render(); poll(); [M, T] = await Promise.all([ask('GET', '/api/models'), ask('GET', '/api/teach')]); render(); });

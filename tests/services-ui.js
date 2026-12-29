#!/usr/bin/env node
/* 서비스 상태가 첫 화면에 바르게 보이는지 실제 Chrome 으로 보는 시험.

     node tests/services-ui.js [그림을 둘 폴더]            # 묶음들을 나눠 동시에 돌린다
     node tests/services-ui.js [그림을 둘 폴더] shared     # 고른 묶음만 (state lost shared codes join plain many live)

   지어낸 서비스(찻집 · 책방 · 함께 쓰는 허브, 그리고 서비스 열둘)의 지도와 기록을 만들어 반출본으로 열고,
   어느 서비스의 어느 API 가 고장인지 누르지 않고 읽히는지, 고장이 아닌 것을 고장이라 하지 않는지, 글자가 겹치거나 잘리지 않는지 본다.
   분석에 쓸 파이썬은 ATLAS_PYTHON 으로 바꿀 수 있다. */
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path'), http = require('http');
const REPO = path.dirname(__dirname), PY = process.env.ATLAS_PYTHON || 'python3';
const CHROME = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(p => fs.existsSync(p));
if (!CHROME){ console.log('Chrome 을 찾지 못했습니다.'); process.exit(2); }
const GROUPS = ['state', 'lost', 'shared', 'codes', 'join', 'plain', 'many', 'live'], only = GROUPS.includes(process.argv[3]) ? process.argv[3] : '';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'atlas-svc-')), shots = process.argv[2] ? path.resolve(process.argv[2]) : path.join(tmp, 'shots');
fs.mkdirSync(shots, {recursive:true});
if (!only){          // 묶음마다 따로 띄워 셋씩 함께 돌린다
  const left = GROUPS.slice(), said = {}; let bad = 0, n = 0;
  const next = () => { const g = left.shift(); if (!g) return Promise.resolve(); return new Promise(r => { const c = spawn(process.execPath, [__filename, shots, g], {stdio:['ignore', 'pipe', 'inherit']}); let t = ''; c.stdout.on('data', d => { t += d; }); c.on('close', rc => { said[g] = t; if (rc) bad++; r(); }); }).then(next); };
  Promise.all([next(), next(), next()]).then(() => { for (const g of GROUPS){ process.stdout.write(said[g]); n += (said[g].match(/^ {2}통과/gm) || []).length; } console.log(bad ? `\n${bad}묶음 실패` : `\n모두 통과 (${n}건)`); try { fs.rmSync(tmp, {recursive:true, force:true}); } catch (e){} process.exit(bad ? 1 : 0); });
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const kids = [], out = [];
const ok = (name, cond, info='') => { out.push(`  ${cond ? '통과' : '실패'}  ${name}${info !== '' && !cond ? '  ← ' + (typeof info === 'string' ? info : JSON.stringify(info)) : ''}`); };
const done = code => { for (const k of kids){ try { k.kill('SIGKILL'); } catch (e){} } try { fs.rmSync(tmp, {recursive:true, force:true, maxRetries:5}); } catch (e){} process.exit(code); };

/* 지어낸 지도 하나. files: {경로: 글}, systems: [[id, 언어, 보일 이름]] */
class World {
  constructor(name, files, systems, extra={}){
    this.dir = path.join(tmp, name); this.ws = path.join(this.dir, 'ws'); this.site = path.join(this.dir, 'site'); this.cfg = path.join(this.ws, 'atlas.config.json'); fs.mkdirSync(this.ws, {recursive:true});
    for (const [f, text] of Object.entries(files)){ const p = path.join(this.dir, 'src', f); fs.mkdirSync(path.dirname(p), {recursive:true}); fs.writeFileSync(p, text); }
    this.doc = {name, sources:systems.map(s => ({name:s[0], path:path.join(this.dir, 'src', s[0])})), systems:systems.map(s => ({id:s[0], name:s[2] || s[0], lang:s[1], source:s[0], roots:['src'], ...(s[3] || {})})), ...extra};
    this.save(); this.run('sync', '--no-fetch');
  }
  save(){ fs.writeFileSync(this.cfg, JSON.stringify(this.doc)); }
  run(...a){ return execFileSync(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', this.cfg, ...a], {encoding:'utf8', stdio:['ignore', 'pipe', 'pipe']}); }
  /* 기록을 새로 읽히고 반출본을 만든다. results: 결과 코드 설정 */
  show(rows, {results=null, applog=null, applogOnly=false}={}){
    for (const f of ['atlas-runtime.json', 'atlas-applog.json', 'atlas-trend.json']) for (const d of [this.ws, this.site]) fs.rmSync(path.join(d, f), {force:true});
    this.doc.runtime = results ? {results} : {}; this.save();
    if (rows){ const p = path.join(this.ws, 'access.log'); fs.writeFileSync(p, rows.map(r => JSON.stringify(r)).join('\n') + '\n'); this.run('ingest', p); }
    if (applog){ const p = path.join(this.ws, 'app.log'); fs.writeFileSync(p, applog.join('\n') + '\n'); this.run('ingest', p, '--applog'); }
    this.run('site', path.join(REPO, 'code-atlas.html'), this.site);
  }
}
const spring = (cls, pkg, ...routes) => `package ${pkg};\n\n@RestController\npublic class ${cls} {\n` + routes.map((r, i) => { const [m, p] = r.split(' '); return `    @${m[0] + m.slice(1).toLowerCase()}Mapping("${p}")\n    public String m${i}() { return ""; }\n`; }).join('\n') + '}\n';
const fetches = (...routes) => routes.map((r, i) => { const [m, p] = r.split(' '); return `export const f${i} = () => fetch('${p}', { method: '${m}' });\n`; }).join('');
let clock = 0; const req = (route, status, n=1, more={}) => { const [method, p] = route.split(' '); return Array.from({length:n}, () => ({time:new Date(Date.UTC(2026, 11, 1, 1, 0, clock++ % 3000)).toISOString(), method, path:p, status, ...more})); };

async function main(){
  const two = {
    'tea-app/src/a.ts': fetches('GET /api/tea/list', 'POST /api/tea/order', 'POST /hub/tea/pay', 'GET /hub/notice', 'GET /hub/stamp'),
    'book-app/src/a.ts': fetches('GET /api/book/list', 'POST /api/book/lend', 'POST /hub/book/pay', 'GET /hub/notice'),
    'tea-server/src/TeaController.java': spring('TeaController', 'tea', 'GET /api/tea/list', 'POST /api/tea/order', 'GET /ping'),
    'book-server/src/BookController.java': spring('BookController', 'book', 'GET /api/book/list', 'POST /api/book/lend', 'GET /ping'),
    'hub/src/tea/TeaPayController.java': spring('TeaPayController', 'tea', 'POST /hub/tea/pay'),
    'hub/src/book/BookPayController.java': spring('BookPayController', 'book', 'POST /hub/book/pay'),
    'hub/src/common/NoticeController.java': spring('NoticeController', 'common', 'GET /hub/notice', 'GET /hub/stamp', 'GET /hub/alone')};
  const sys2 = [['tea-app', 'ts', '찻집 앱', {sub:'Android'}], ['tea-server', 'java', '찻집 서버'], ['book-app', 'ts', '책방 앱'], ['book-server', 'java', '책방 서버'], ['hub', 'java', '함께 쓰는 허브']];
  const SERVICES = [{id:'tea', name:'찻집', systems:['tea-app', 'tea-server', {id:'hub', paths:['/hub/tea/*']}]}, {id:'book', name:'책방', systems:['book-app', 'book-server', {id:'hub', paths:['/hub/book/*']}]}];
  const A = only === 'plain' ? null : new World('two', two, sys2, {services:SERVICES}), B = only === 'plain' ? new World('plain', two, sys2) : null;
  // 서비스 열둘. 이름이 긴 것과 주소가 긴 것을 섞는다
  const names = ['찻집', '책방', '꽃가게', '빵집', '자전거 대여', '동네 도서관 좌석 예약과 스터디룸 안내', '세탁소', '우산 나눔', '텃밭', '영화 모임', '반려동물 산책', '공구 빌리기'], many = {}, sysM = [], svcM = [];
  names.forEach((n, i) => { const k = 's' + (i + 1), R = [`GET /api/${k}/list`, `POST /api/${k}/reservations/seats/confirm-with-long-name`, `GET /api/${k}/detail`, `POST /api/${k}/cancel`];
    many[`${k}-app/src/a.ts`] = fetches(...R); many[`${k}-server/src/C${i}.java`] = spring('C' + i, k, ...R); sysM.push([k + '-app', 'ts', n + ' 앱'], [k + '-server', 'java', n + ' 서버']); svcM.push({id:k, name:n, systems:[k + '-app', k + '-server']}); });
  const M = only === 'many' ? new World('many', many, sysM, {services:svcM}) : null;

  let root = (A || B).site; const type = {'.html':'text/html; charset=utf-8', '.json':'application/json'};
  const web = http.createServer((q, s) => { const f = path.join(root, q.url.split('?')[0] === '/' ? 'index.html' : path.basename(q.url.split('?')[0])); if (!fs.existsSync(f)){ s.writeHead(404); return s.end(); } s.writeHead(200, {'content-type':type[path.extname(f)] || 'text/plain', 'cache-control':'no-store'}); s.end(fs.readFileSync(f)); });
  await new Promise(r => web.listen(0, '127.0.0.1', r)); const base = `http://127.0.0.1:${web.address().port}/`;
  const DP = await new Promise(r => { const s = http.createServer().listen(0, '127.0.0.1', () => { const n = s.address().port; s.close(() => r(n)); }); });
  kids.push(spawn(CHROME, ['--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--hide-scrollbars', `--user-data-dir=${path.join(tmp, 'profile')}`, `--remote-debugging-port=${DP}`, '--window-size=1440,900', '--force-device-scale-factor=1', 'about:blank'], {stdio:'ignore'}));
  let sock = null; for (let i = 0; i < 240 && !sock; i++){ await sleep(250); try { const t = (await (await fetch(`http://127.0.0.1:${DP}/json`)).json()).find(t => t.type === 'page'); if (t) sock = new WebSocket(t.webSocketDebuggerUrl); } catch (e){} }
  if (!sock) throw new Error('Chrome 에 붙지 못했습니다');
  await new Promise(r => sock.addEventListener('open', r));
  let id = 0; const wait = new Map(), errors = [];
  sock.addEventListener('message', m => { const d = JSON.parse(m.data); if (d.id && wait.has(d.id)){ wait.get(d.id)(d); wait.delete(d.id); } else if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception ? d.params.exceptionDetails.exception.description : d.params.exceptionDetails.text); });
  const send = (method, params={}) => new Promise(r => { const i = ++id; wait.set(i, r); sock.send(JSON.stringify({id:i, method, params})); });
  const ev = async expr => { const r = await send('Runtime.evaluate', {expression:expr, returnByValue:true, awaitPromise:true}); if (r.result.exceptionDetails) throw new Error('eval: ' + (r.result.exceptionDetails.exception || {}).description + '\n' + expr.slice(0, 200)); return r.result.result.value; };
  const tap = async sel => { const p = await ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; e.scrollIntoView({block:'nearest'}); const r = e.getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; })()`); if (!p) throw new Error('화면에 없는 것: ' + sel);
    for (const t of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', {type:t, x:p[0], y:p[1], button:t === 'mouseMoved' ? 'none' : 'left', clickCount:t === 'mouseMoved' ? 0 : 1}); await sleep(200); };
  const size = (w, h, mobile=false) => send('Emulation.setDeviceMetricsOverride', {width:w, height:h, deviceScaleFactor:1, mobile});
  const snap = async name => { const r = await send('Page.captureScreenshot', {format:'png'}); fs.writeFileSync(path.join(shots, name + '.png'), Buffer.from(r.result.data, 'base64')); };
  const wantRt = dir => fs.existsSync(path.join(dir, 'atlas-runtime.json')) || fs.existsSync(path.join(dir, 'atlas-applog.json')) && !!JSON.parse(fs.readFileSync(path.join(dir, 'atlas-applog.json'), 'utf8')).results;
  const open = async (w, url=base, dir=w.site) => { root = w.site; await send('Page.navigate', {url:url + '?debug&t=' + (++clock)}); const until = Date.now() + 90000; while (Date.now() < until){ await sleep(125); try { if (await ev(`!!window.__T && __T.SV !== undefined && !document.querySelector('#boot') && ${wantRt(dir)} === !!__T.RT`)){ await sleep(500); return; } } catch (e){} } throw new Error('지도가 90초 안에 열리지 않았습니다: ' + errors.join(' ')); };
  await send('Runtime.enable'); await send('Page.enable'); await size(1440, 900);
  /* 첫 화면에 적힌 것: 서비스마다 {이름: [상태, 글]} */
  const rows = () => ev(`Object.fromEntries([...document.querySelectorAll('#svc .sv')].map(e => [e.querySelector('.nm').firstChild.textContent, [e.querySelector('.st').innerText.trim(), e.innerText.replace(/\\s+/g, ' ')]]))`);
  const red = () => ev(`__T.SYSL.filter(s => s.fault).map(s => s.id).sort()`);
  const sum = () => ev(`document.querySelector('#svc .sum').innerText`);
  /* 글자가 겹치거나 잘리지 않았는가: 지도 이름표와 이름, 상태 판의 글, 판끼리 */
  const neat = () => ev(`(() => { const bad = [], hit = (a, b) => Math.min(a[0]+a[2], b[0]+b[2]) - Math.max(a[0], b[0]) > 1 && Math.min(a[1]+a[3], b[1]+b[3]) - Math.max(a[1], b[1]) > 1, L = __T.labels;
    L.forEach((a, i) => { L.forEach((b, j) => { if (j > i && hit(a, b)) bad.push('이름표끼리'); }); if (__T.names.some(n => hit(a, n))) bad.push('이름표가 이름을 가림'); if (a[0] < 0 || a[0]+a[2] > innerWidth) bad.push('이름표가 화면 밖'); });
    const N = __T.names.slice(4); N.forEach((a, i) => N.forEach((b, j) => { if (j > i && hit(a, b)) bad.push('이름끼리 ' + [a, b].map(x => x.map(Math.round)).join(' / ')); }));
    for (const e of document.querySelectorAll('#svc .nm, #svc .rt, #svc .cd, #svc .why, #svc .sum, #svc .ct')) if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') bad.push('잘림: ' + e.innerText);
    const P = [...document.querySelectorAll('.hud > .panel, .hud > header')].filter(e => !e.hidden && e.offsetWidth).map(e => [e.id || e.className, e.getBoundingClientRect()]);
    P.forEach(([n, a], i) => { P.forEach(([m, b], j) => { if (j > i && hit([a.x, a.y, a.width, a.height], [b.x, b.y, b.width, b.height])) bad.push('판 겹침: ' + n + ' × ' + m); }); if (a.right > innerWidth + 1 || a.bottom > innerHeight + 1) bad.push('판이 화면 밖: ' + n); });
    return bad; })()`);
  const fine = [...req('GET /api/tea/list', 200, 20), ...req('GET /api/book/list', 200, 12)], look = async name => { const n = await neat(); ok(`${name}: 글자가 겹치거나 잘리지 않는다`, !n.length, n); };
  const RC = {fields:['resultCode'], success:['0000'], failure:['E*']};
  let r;

  // 1) 첫 화면의 서비스 상태
  if (only === 'state'){
  A.show([...fine, ...req('POST /api/tea/order', 500, 7)]); await open(A); r = await rows();
  ok('하나만 고장: 누르지 않아도 서비스 이름 · 고장 난 API · 오류 수가 보인다', r['찻집'][0] === '✕ 고장' && /오류 7건/.test(r['찻집'][1]) && /POST \/api\/tea\/order 500 ×7/.test(r['찻집'][1]), r);
  ok('하나만 고장: 다른 서비스는 정상이고, 붉은 상자는 그 서버 하나다', r['책방'][0] === '✓ 정상' && (await red()).join() === 'tea-server', [r, await red()]);
  ok('하나만 고장: 고장이 맨 위에 온다', Object.keys(r)[0] === '찻집' && /고장 1/.test(await sum()), await sum());
  ok('하나만 고장: 지도 이름표가 놓인다', await ev('__T.labels.length') === 1, await ev('__T.labels'));
  await look('하나만 고장'); await snap('1-one');
  await tap('#svc .sva'); ok('고장 난 API 를 누르면 그곳으로 간다', await ev(`__T.state.sel && __T.UNITS[__T.state.sel.u].name === 'TeaController' && __T.UNITS[__T.state.sel.u].m[__T.state.sel.m].route === 'POST /api/tea/order'`), await ev('JSON.stringify(__T.state.sel)'));
  await sleep(700); ok('고른 뒤에도 판이 겹치지 않는다', !(await neat()).some(x => x.startsWith('판')), await neat()); await snap('1b-picked');
  A.show([...fine, ...req('POST /api/tea/order', 500, 7), ...req('GET /api/tea/list', 503, 2), ...req('POST /api/book/lend', 504, 3)]); await open(A); r = await rows();
  ok('둘 다 고장: 둘 다 제 API 와 함께 보인다', r['찻집'][0] === '✕ 고장' && r['책방'][0] === '✕ 고장' && /오류 9건/.test(r['찻집'][1]) && /POST \/api\/book\/lend 504 ×3/.test(r['책방'][1]) && (await red()).join() === 'book-server,tea-server', r);
  await look('둘 다 고장'); await snap('2-both');
  await tap('#svc .sv.bad .svh'); ok('고장 난 서비스를 누르면 그 서비스의 고장 목록이 열린다', /찻집/.test(await ev(`document.querySelector('#trace').innerText`)) && !/book/.test(await ev(`document.querySelector('#trace').innerText`)), await ev(`document.querySelector('#trace').innerText`));
  A.show(fine); await open(A); r = await rows();
  ok('고장 없음: 붉은 것이 없고 둘 다 정상이다', r['찻집'][0] === '✓ 정상' && r['책방'][0] === '✓ 정상' && !(await red()).length && !await ev('__T.labels.length'), r);
  await look('고장 없음'); await snap('3-none');
  A.show(req('GET /api/tea/list', 200, 5)); await open(A); r = await rows();
  ok('기록 없는 서비스: 정상이라 하지 않고 기록 없음이라 한다', r['책방'][0] === '– 기록 없음' && r['찻집'][0] === '✓ 정상', r); await snap('4-no-record');
  A.show(null); await open(A); r = await rows();
  ok('기록이 아예 없으면 모두 기록 없음이다', r['찻집'][0] === '– 기록 없음' && r['책방'][0] === '– 기록 없음', r); await look('기록이 아예 없음');
  A.show([...fine, ...req('GET /api/tea/list', 404, 4)]); await open(A); r = await rows();
  ok('4xx 뿐이면 고장이 아니라 확인 필요다', r['찻집'][0] === '! 확인 필요' && /요청 오류\(4xx\) 4건/.test(r['찻집'][1]) && !(await red()).length, r);
  }

  // 1b) 지도의 API 와 맞추지 못한 비정상 요청
  if (only === 'lost'){
  const note = () => ev(`document.querySelector('#svcnote').innerText`);
  A.show([...fine, ...req('POST /api/tea/unknown', 500, 30)]); await open(A); r = await rows();
  ok('지도에 없는 주소의 5xx: 앞 경로가 가리키는 서비스를 정상이라 하지 않고 건수와 주소를 알린다', r['찻집'][0] === '! 확인 필요' && /지도에 없는 주소의 오류 30건.*POST \/api\/tea\/\* 500×30/.test(r['찻집'][1]) && r['책방'][0] === '✓ 정상' && !(await red()).length, r);
  ok('지도에 없는 주소의 5xx: 전달용 글에도 나온다', /맞추지 못한 비정상 요청 30건/.test(await ev('__T.handoffAll()')) && /tea\/\* 500×30/.test(await ev('__T.handoffAll()')), await ev('__T.handoffAll()'));
  await look('지도에 없는 주소의 5xx'); await snap('11-lost');
  A.show([...fine, ...req('PUT /api/book/lend', 503, 4)]); await open(A); r = await rows();
  ok('메서드만 다른 5xx 도 알린다', r['책방'][0] === '! 확인 필요' && /오류 4건/.test(r['책방'][1]) && r['찻집'][0] === '✓ 정상', r);
  A.show([...fine, ...req('GET /ping', 500, 9)]); await open(A); r = await rows();
  ok('두 서버에 똑같이 맞는 5xx: 두 서비스 모두 정상이라 하지 않고, 어느 쪽 고장이라고도 하지 않는다', ['찻집', '책방'].every(k => r[k][0] === '! 확인 필요' && /고르지 못한 오류 9건\(다른 서비스의 것일 수도/.test(r[k][1])) && !(await red()).length, r);
  A.show([...fine, ...req('GET /elsewhere/x', 502, 6)]); await open(A); r = await rows();
  ok('누구의 것인지 모르는 5xx: 첫 줄에 건수가 나오고 비정상 없음이라 하지 않는다', /임자 모를 오류 6건/.test(await sum()) && !/· 비정상 없음/.test(await ev(`document.querySelector('#rtbox').innerText`)), await sum());
  ok('누구의 것인지 모르는 5xx: 모른다고 따로 보이고, 서비스들은 맞춘 것만 정상이라고 적는다', /임자 모름/.test(r['어느 서비스인지 모르는 오류'][0]) && /GET \/\*\/\* 502×6/.test(r['어느 서비스인지 모르는 오류'][1]) && ['찻집', '책방'].every(k => r[k][0] === '✓ 맞춘 것만 정상') && /맞춘 것만 정상 2/.test(await sum()), [r, await sum()]);
  await look('누구의 것인지 모르는 5xx'); await snap('12-lost-unknown');
  const bad = ['sk-' + 'live-' + 'Ab12Cd34Ef', 'kim.' + 'someone', 'kim' + '@' + 'mail.example', '010-' + '1234-' + '5678'], seen = () => ev(`document.documentElement.outerHTML + __T.handoffAll() + JSON.stringify([__T.RT.lost, __T.RT.steps, __T.RT.amb])`);
  A.show([...fine, ...bad.flatMap(b => [...req('GET /zz/' + b + '/x', 500, 2), ...req('GET /api/tea/' + b + '?tok=' + b, 500, 2)])]); await open(A); let t = await seen();
  ok('지도에 없는 주소 속의 토큰 · 이름 · 메일 · 전화는 화면과 전달용 글에 나오지 않는다', !bad.some(b => t.includes(b)) && t.includes('GET /api/tea/*'), bad.filter(b => t.includes(b)));
  { const p = path.join(A.ws, 'cap.har'), one = (u, s) => ({startedDateTime:'2026-12-01T10:00:00Z', time:5, request:{method:'GET', url:'https://x.example' + u, headers:[]}, response:{status:s, content:{text:'{}'}}}); fs.writeFileSync(p, JSON.stringify({log:{entries:[one('/api/tea/list', 200), ...bad.map(b => one('/zz/' + b, 500))]}})); A.run('ingest', p); A.run('site', path.join(REPO, 'code-atlas.html'), A.site); fs.copyFileSync(path.join(A.ws, 'atlas-runtime.json'), path.join(A.site, 'atlas-runtime.json')); }
  await open(A); await tap('[data-act="rt-steps"]'); t = await seen();          // 가리지 않은 결과 파일을 읽어도 화면이 다시 가린다
  ok('동작 따라가기에도 지도에 없는 주소의 마디는 가려서 나온다', !bad.some(b => t.includes(b)) && /GET \/\*\/\*/.test(await ev(`document.querySelector('#trace').innerText`)), bad.filter(b => t.includes(b)));
  const SR = {systems:['tea-server'], fields:['resultCode'], success:['0000'], failure:['E1']}, good = [...req('GET /api/tea/list', 200, 5, {resultCode:'0000'}), ...req('GET /api/book/list', 200, 5)];
  A.show([...good, ...req('GET /elsewhere/x', 200, 9, {resultCode:'E1'})], {results:SR}); await open(A); r = await rows();
  ok('시스템을 정해 둔 규칙: 서버를 모르는 요청의 실패 값을 알리고 정상으로 확정하지 않는다', /실패인지 모르는 요청 9건/.test(await sum()) && ['찻집', '책방'].every(k => r[k][0] === '✓ 맞춘 것만 정상') && /200·E1/.test(r['어느 서비스인지 모르는 요청'][1]), [r, await sum()]); await look('서버를 모르는 결과 코드'); await snap('16-unsure');
  A.show([...good, ...req('GET /api/tea/none', 200, 9, {resultCode:'E1'})], {results:SR}); await open(A); r = await rows();
  ok('시스템을 정해 둔 규칙: 앞 경로로 서버가 좁혀지면 그 서비스에 알린다', r['찻집'][0] === '! 확인 필요' && r['책방'][0] === '✓ 정상', r);
  A.show([...fine.map(x => ({...x, host:'h1'})), ...req('GET /elsewhere/x', 500, 4, {host:'h2'}), ...req('GET /api/tea/list', 200, 2, {host:'h2'})]); await open(A); await tap('[data-act="inst"]');
  const pickInst = async h => { await ev(`document.querySelector('[data-inst="' + __T.instRows().findIndex(r => r.key === '${h}') + '"]').click()`); await sleep(300); return rows(); };
  r = await pickInst('h1'); ok('인스턴스를 고르면 다른 주소가 받은 임자 모를 오류는 빠진다', !r['어느 서비스인지 모르는 오류'] && r['찻집'][0] === '✓ 정상', r);
  r = await pickInst('h2'); ok('오류를 받은 주소를 고르면 임자 모를 오류가 그대로 나온다', /오류 4건/.test((r['어느 서비스인지 모르는 오류'] || [])[1]), r);
  A.show([...fine, ...req('GET /wp-login', 404, 80), ...req('GET /api/tea/scan', 404, 5)]); await open(A); r = await rows();
  ok('지도 밖을 훑는 4xx: 서비스 상태를 바꾸지 않고 수만 알린다', r['찻집'][0] === '✓ 정상' && r['책방'][0] === '✓ 정상' && /요청 오류\(4xx\) 85건/.test(await note()), [r, await note()]);
  A.show([...fine, ...req('GET /old/menu', 404, 5, {client:'tea-app'})]); await open(A); r = await rows();
  ok('지도에 없는 주소의 4xx 라도 우리 앱이 불렀으면 그 서비스에 알린다', r['찻집'][0] === '! 확인 필요' && r['책방'][0] === '✓ 정상', r);
  A.show([...fine, ...req('POST /api/tea/unknown', 200, 3, {resultCode:'E1'})], {results:{fields:['resultCode'], success:['0000'], failure:['E*'], paths:['/api/tea/unknown']}}); await open(A); r = await rows();
  ok('지도에 없는 주소의 200 안의 실패도 알린다', r['찻집'][0] === '! 확인 필요' && /200·E1×3/.test(r['찻집'][1]), r);
  }

  // 2) 함께 쓰는 서버의 고장
  if (only === 'shared'){
  A.show([...fine, ...req('GET /hub/notice', 500, 6)]); await open(A); r = await rows();
  ok('공유 서버: 누가 부른 것인지 모르면 어느 서비스에도 몰지 않고 따로 고장으로 보인다', r['함께 쓰는 허브'][0] === '✕ 고장' && /찻집 · 책방/.test(r['함께 쓰는 허브'][1]) && r['찻집'][0] === '! 확인 필요' && r['책방'][0] === '! 확인 필요' && /기록에 없음/.test(r['책방'][1]), r);
  await look('공유 서버 고장'); await snap('5-shared');
  A.show([...fine, ...req('POST /hub/tea/pay', 500, 6)]); await open(A); r = await rows();
  ok('공유 서버: 설정에 경로로 나눠 적은 API 는 그 서비스의 고장이다', r['찻집'][0] === '✕ 고장' && r['책방'][0] === '✓ 정상' && !r['함께 쓰는 허브'], r);
  A.show([...fine, ...req('GET /hub/notice', 500, 4, {client:'book-app'}), ...req('GET /hub/notice', 500, 2)]); await open(A); r = await rows();
  ok('공유 서버: 부른 앱이 기록에 있으면 그만큼만 그 서비스의 고장이고, 나머지는 따로다', r['책방'][0] === '✕ 고장' && /오류 4건/.test(r['책방'][1]) && /오류 2건/.test(r['함께 쓰는 허브'][1]) && r['찻집'][0] === '! 확인 필요', r);
  A.show([...fine, ...req('GET /hub/stamp', 500, 3)]); await open(A); r = await rows();
  ok('공유 서버: 코드에서 한 서비스의 앱만 부르면 그 서비스로 보되 추정이라고 적는다', r['찻집'][0] === '✕ 고장' && /추정/.test(r['찻집'][1]) && r['책방'][0] === '✓ 정상', r);
  const okhttp = {user_agent:'okhttp/4.9.0'};
  A.show([...fine, ...req('GET /hub/alone', 500, 4, okhttp)]); await open(A); r = await rows();
  ok('User-Agent 로 어림한 앱: 코드에서 부르는 곳이 없으면 그 서비스의 고장으로 확정하지 않는다', r['함께 쓰는 허브'][0] === '✕ 고장' && /오류 4건/.test(r['함께 쓰는 허브'][1]) && r['찻집'][0] === '! 확인 필요' && r['책방'][0] === '! 확인 필요', r);
  A.show([...fine, ...req('GET /hub/notice', 500, 4, okhttp)]); await open(A); r = await rows();
  ok('User-Agent 로 어림한 앱: 코드에서도 부르면 그 서비스로 보되 추정이라고 적는다', r['찻집'][0] === '✕ 고장' && /추정/.test(r['찻집'][1]) && r['책방'][0] === '✓ 정상', r);
  A.show([...fine, ...req('GET /hub/notice', 500, 4, {...okhttp, client:'tea-app'})]); await open(A); r = await rows();
  ok('기록에 앱 이름이 적혀 있으면 추정이라고 적지 않는다', r['찻집'][0] === '✕ 고장' && !/추정/.test(r['찻집'][1]), r);
  A.show([...fine, ...req('GET /hub/stamp', 500, 3, {client:'someone-else'})]); await open(A); r = await rows();
  ok('모르는 앱 이름이 적혀 있으면, 기록에 없다고 하지 않고 가리지 못했다고 적는다', /부른 앱을 기록에서 가리지 못해.*추정/.test(r['찻집'][1]), r);
  }

  // 3) HTTP 200 안의 실패
  if (only === 'codes'){
  const biz = [...req('GET /api/tea/list', 200, 9, {resultCode:'0000'}), ...req('POST /api/tea/order', 200, 5, {resultCode:'E102'}), ...req('GET /api/book/list', 200, 4, {resultCode:'0000'})];
  A.show([...biz, ...req('POST /api/book/lend', 500, 2, {resultCode:'E9'})], {results:RC}); await open(A); r = await rows();
  ok('200 안의 실패: 고장으로 보이고 HTTP 오류와 다르게 적힌다', r['찻집'][0] === '✕ 고장' && /200 안의 실패 E102 ×5/.test(r['찻집'][1]) && /500 ×2/.test(r['책방'][1]) && !/200 안의 실패/.test(r['책방'][1]), r);
  await look('200 안의 실패'); await snap('6-in-200');
  A.show(biz); await open(A); r = await rows();
  ok('결과 코드 설정 없음: 추측해 세지 않고, 보지 않았다고 알린다', r['찻집'][0] === '✓ 정상' && /200 안의 실패는 결과 코드 설정이 있어야/.test(await ev(`document.querySelector('#svcnote').innerText`)), r);
  A.show([...biz.filter(x => x.resultCode === '0000'), ...req('POST /api/tea/order', 200, 3, {resultCode:'W7'})], {results:RC}); await open(A); r = await rows();
  ok('모르는 결과 코드: 정상도 고장도 아닌 확인 필요로 알린다', r['찻집'][0] === '! 확인 필요' && /모르는 결과 코드 3건/.test(r['찻집'][1]) && r['책방'][0] === '✓ 정상' && !(await red()).length, r);
  A.show([...req('GET /api/tea/list', 200, 20), ...req('GET /api/book/list', 200, 12)], {results:RC}); await open(A); r = await rows();
  ok('결과 코드를 하나도 읽지 못했으면 정상이라 하지 않는다', r['찻집'][0] === '! 확인 필요' && /결과 코드를 읽지 못한 요청 20건/.test(r['찻집'][1]) && r['책방'][0] === '! 확인 필요', r);
  A.show([...req('GET /api/tea/list', 200, 5, {resultCode:'0000'}), ...req('GET /api/tea/list', 304, 5), ...req('POST /api/tea/order', 204, 5)], {results:RC}); await open(A); r = await rows();
  ok('본문이 없는 응답(304 · 204)은 결과 코드가 없다고 알리지 않는다', r['찻집'][0] === '✓ 정상', r);
  const token = 'sk-' + 'live-' + 'Ab12Cd34Ef', who = 'kim.' + 'someone';
  A.show([...req('GET /api/tea/list', 200, 5, {resultCode:'0000'}), ...req('POST /api/tea/order', 200, 2, {resultCode:token}), ...req('POST /api/tea/order', 200, 2, {resultCode:who})], {results:{...RC, failure:['*']}}); await open(A); r = await rows();
  const all = await ev(`document.documentElement.innerText + document.querySelector('#rtbox').innerHTML + __T.handoffAll()`);
  ok('결과 코드 칸에 든 토큰과 ID: 실패로 세되 화면과 전달용 글에 값이 나오지 않는다', r['찻집'][0] === '✕ 고장' && /오류 4건/.test(r['찻집'][1]) && !all.includes(token) && !all.includes(who), r);
  }

  // 3b) 접속 로그와 앱 로그를 함께 읽었을 때
  if (only === 'join'){
  const AL = {applog:'path=(?P<path>\\S+) .*?rc=(?P<result>\\w+)', success:['0000'], failure:['E*']}, T = '/api/tea/order', O = 'POST ' + T, note = () => ev(`document.querySelector('#svcnote').innerText`);
  const line = (p, rc, i, day=1) => { const d = new Date(Date.UTC(2026, 11, day, 1, 0, clock % 3000 + i)), z = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}:${z(d.getSeconds())}.000 INFO  [main] tea.Filter - path=${p} rc=${rc}`; }, E77 = (n, day) => Array.from({length:n}, (_, i) => line(T, 'E77', i, day));
  A.show([...req('POST /api/tea/order', 200, 8), ...req('GET /api/book/list', 200, 2)], {results:AL, applog:[...Array(5)].map((_, i) => line('/api/tea/order', 'E77', i)).concat([...Array(3)].map((_, i) => line('/api/tea/order', '0000', i)))}); await open(A); r = await rows();
  ok('앱 로그의 결과 코드: 접속 로그 옆에 따로 보이고, 요청 수를 두 번 세지 않는다', r['찻집'][0] === '✕ 고장' && /오류 5건/.test(r['찻집'][1]) && /E77 ×5/.test(r['찻집'][1]) && await ev(`__T.RT.list.find(x => x.route === 'POST /api/tea/order').n`) === 8, r);
  A.show([...req(O, 200, 100), ...req(O, 401, 10)], {results:AL, applog:E77(8)}); await open(A); r = await rows();
  ok('접속 로그에 4xx 가 있어도 앱 로그의 실패가 사라지지 않는다', r['찻집'][0] === '✕ 고장' && /오류 8건/.test(r['찻집'][1]) && /앱 로그의 결과 코드 실패 E77 ×8/.test(r['찻집'][1]) && /따로 셉니다/.test(await note()) && !/HTTP 상태로만/.test(await note()), [r, await note()]);
  await look('접속 로그와 앱 로그'); await snap('13-join');
  A.show(req(O, 302, 20), {results:AL, applog:E77(8)}); await open(A); r = await rows();
  ok('접속 로그가 302 뿐이어도 앱 로그의 실패를 버리지 않는다', r['찻집'][0] === '✕ 고장' && /오류 8건/.test(r['찻집'][1]), r);
  A.show(req(O, 200, 3), {results:AL, applog:E77(8)}); await open(A); r = await rows();
  ok('접속 로그의 200 이 더 적어도 앱 로그의 실패를 모두 보인다', /오류 8건/.test(r['찻집'][1]) && /E77 ×8/.test(r['찻집'][1]), r);
  A.show([...req(O, 200, 20), ...req(O, 500, 2)], {results:AL, applog:E77(8)}); await open(A); r = await rows();
  ok('접속 로그에 5xx 가 있으면 더하지 않고, 앱 로그의 실패를 나란히 적고 그 까닭을 알린다', /오류 2건/.test(r['찻집'][1]) && /500 ×2/.test(r['찻집'][1]) && /E77 ×8/.test(r['찻집'][1]) && /앱 로그의 실패 8건은 같은 요청일 수 있어 더하지 않음/.test(r['찻집'][1]), r);
  A.show(req(O, 200, 9, {resultCode:'0000'}), {results:{...AL, fields:['resultCode']}, applog:E77(3)}); await open(A); r = await rows();
  ok('접속 로그에서도 결과 코드를 읽은 API 라도 앱 로그의 실패를 버리지 않는다', r['찻집'][0] === '✕ 고장' && /E77 ×3/.test(r['찻집'][1]), r);
  const late = req(O, 200, 50).map(x => ({...x, time:x.time.replace('-01T', '-05T')}));
  A.show(late, {results:AL, applog:E77(8)}); await open(A); r = await rows();
  ok('옛 앱 로그의 실패: 새 접속 로그의 고장으로 옮기지 않고, 옛 기록이라고 알린다', r['찻집'][0] === '! 확인 필요' && /옛 앱 로그의 실패 8건\(마지막 12\/01/.test(r['찻집'][1]) && !(await red()).length, r);
  await snap('14-old-applog');
  A.show(late, {results:AL, applog:[...E77(8), ...E77(2, 5)]}); await open(A); r = await rows();
  ok('앱 로그의 마지막 실패가 접속 로그와 같은 때면 고장이다', r['찻집'][0] === '✕ 고장', r);
  A.show(req(O, 200, 9), {results:AL, applog:[...Array(8)].map((_, i) => `INFO path=${T} rc=E77`)}); await open(A); r = await rows();
  ok('앱 로그에 시각이 없으면 버리지 않고, 같은 때인지 모른다고 알린다', r['찻집'][0] === '✕ 고장' && /같은 때의 기록인지도 확인하지 못했습니다/.test(await note()), [r, await note()]);
  const ID = {applog:'id=(?P<id>\\w+) st=(?P<status>\\d+) path=(?P<path>\\S+) rc=(?P<result>\\w+)', success:['0000'], failure:['E*']}, idl = (st, rc) => line(T, rc, 0).replace('path=', `id=a1 st=${st} path=`);
  A.show(null, {results:ID, applog:[idl(200, '0000'), idl(500, 'E9')]}); await open(A); r = await rows();
  ok('같은 요청 번호가 200 다음 500 으로 남으면 고장이다', r['찻집'][0] === '✕ 고장' && /500 ×1/.test(r['찻집'][1]), r);
  // 같은 실패가 두 로그에 다 있다
  const AH = {applog:'(?P<method>[A-Z]+) st=(?P<status>\\d+) path=(?P<path>\\S+) rc=(?P<result>\\w+)', success:['0000'], failure:['E*']}, al = (n, p, st, rc) => Array.from({length:n}, (_, i) => line(p, rc, 0).replace('path=', `GET st=${st} path=`)), hub = n => req('GET /hub/notice', 500, n, {client:'book-app'});
  A.show([...fine, ...hub(3)], {results:AH, applog:al(3, '/hub/notice', 500, '0000')}); await open(A); r = await rows();
  ok('같은 실패가 두 로그에 있으면 부른 앱을 아는 쪽으로만 세고, 상관없는 서비스를 끌어들이지 않는다', /오류 3건/.test(r['책방'][1]) && /같은 결과 3건이 있음/.test(r['책방'][1]) && !r['함께 쓰는 허브'] && r['찻집'][0] === '✓ 정상', r);
  A.show([...fine, ...hub(3)], {results:AH, applog:al(5, '/hub/notice', 500, '0000')}); await open(A); r = await rows();
  ok('앱 로그의 실패가 더 많으면 같은 것이라 하지 않고 따로 보인다', r['함께 쓰는 허브'][0] === '✕ 고장' && r['찻집'][0] === '! 확인 필요', r);
  A.show([...fine, ...hub(3)], {results:AH, applog:al(3, '/hub/notice', 200, 'E7')}); await open(A); r = await rows();
  ok('코드가 다른 실패는 같은 것이라 하지 않는다', r['함께 쓰는 허브'][0] === '✕ 고장' && /E7 ×3/.test(r['함께 쓰는 허브'][1]), r);
  A.show([...fine, ...req('GET /elsewhere/x', 500, 3)], {results:AH, applog:al(3, '/elsewhere/x', 500, '0000')}); await open(A); r = await rows();
  ok('임자 모를 오류가 두 로그에 있으면 한 번만 세고 알린다', /오류 3건/.test(r['어느 서비스인지 모르는 오류'][1]) && /3건은 접속 로그의 것과 같을 수 있어/.test(await note()), [r, await note()]);
  A.show(req('GET /api/tea/list', 200, 3, {resultCode:'Z9'}), {results:{...AH, fields:['resultCode']}, applog:al(3, '/api/tea/list', 200, 'Z9')}); await open(A); r = await rows();
  ok('모르는 결과 코드가 두 로그에 있으면 한 번만 센다', /모르는 결과 코드 3건/.test(r['찻집'][1]) && /같은 결과 3건이 있음/.test(r['찻집'][1]), r);
  A.show([...req(O, 200, 9, {host:'tea1.example'}), ...req(O, 200, 9, {host:'tea2.example'})], {results:AL, applog:E77(8)}); await open(A); await tap('[data-act="inst"]'); await tap('[data-inst="0"]'); r = await rows();
  ok('인스턴스 하나만 볼 때: 나누지 못한 앱 로그의 실패를 알리고 정상이라 하지 않는다', r['찻집'][0] === '! 확인 필요' && /실패 8건은 받은 주소가 없어/.test(r['찻집'][1]), r);
  A.show(null, {results:AL, applog:[line('/api/tea/order', 'E77', 1), line('/api/tea/order', '0000', 2)]}); await open(A); r = await rows();
  ok('접속 로그 없이 앱 로그만 있어도 200 안의 실패가 보인다', r['찻집'][0] === '✕ 고장' && /E77/.test(r['찻집'][1]), r);
  }

  // 4) 서비스 설정이 없는 작업 공간
  if (only === 'plain'){
  B.show([...fine, ...req('POST /api/tea/order', 500, 7)]); await open(B); r = await rows();
  ok('서비스 설정 없음: 그대로 열리고, 묶지 않은 채 서버마다 상태를 보인다', r['찻집 서버'][0] === '✕ 고장' && r['책방 서버'][0] === '✓ 정상' && r['함께 쓰는 허브'][0] === '– 기록 없음' && /묶음 설정이 없어/.test(await ev(`document.querySelector('#svcnote').innerText`)), r);
  await look('서비스 설정 없음'); await snap('7-no-services');
  }

  // 5) 서비스 열둘
  if (only === 'many'){
  const all = names.flatMap((_, i) => i === 7 ? [] : req(`GET /api/s${i + 1}/list`, 200, 3)), long = i => `POST /api/s${i}/reservations/seats/confirm-with-long-name`;
  M.show([...all, ...req(long(6), 500, 1234), ...req(long(11), 502, 3)]); await open(M); r = await rows();
  ok('서비스 열둘: 모두 목록에 있고, 고장이 앞에 온다', Object.keys(r).length === 12 && Object.keys(r).slice(0, 2).join() === names[5] + ',' + names[10] && r['우산 나눔'][0] === '– 기록 없음', Object.keys(r));
  const seen = () => ev(`(() => { const L = document.querySelector('#svc').getBoundingClientRect(), b = Math.min(L.bottom, innerHeight); return [...document.querySelectorAll('#svc .sv.bad .nm, #svc .sv.bad .sva .cd')].slice(0, 4).every(e => { const r = e.getBoundingClientRect(); return r.bottom <= b + 1 && r.top >= 0; }); })()`);
  ok('서비스 열둘: 고장 난 서비스와 API 는 굴리지 않아도 보인다', await seen()); ok('서비스 열둘: 고장 난 곳마다 지도에도 이름표가 있다', await ev('__T.labels.length') === 2, await ev('__T.labels')); await look('서비스 열둘'); await snap('8-many');
  await tap('#svc .sv.bad .svf'); ok('서비스 하나만 보기: 그 서비스만 또렷하고, 다시 누르면 풀린다', await ev(`__T.focus && [...__T.focus.units].every(i => /^s6-/.test(__T.UNITS[i].sys))`)); await tap('#svc .svf[aria-pressed="true"]'); ok('서비스 하나만 보기: 풀면 전체로 돌아온다', await ev('!__T.focus'));
  M.show(names.flatMap((_, i) => [1, 2].flatMap(k => req(k === 1 ? long(i + 1) : `GET /api/s${i + 1}/list`, 500, 40 + i)))); await open(M); ok('열둘이 모두 고장이어도 목록에 모두 있다', /고장 12/.test(await sum()), await sum()); await look('열둘이 모두 고장'); ok('열둘이 모두 고장이어도 지도 이름표가 모두 놓인다', await ev('__T.labels.length') === 12, await ev('__T.labels.length')); await snap('9-many-all');

  // 6) 창의 크기
  M.show([...all, ...req(long(6), 500, 1234), ...req(long(11), 502, 3)]); A.show([...fine, ...req('POST /api/tea/order', 500, 7), ...req('GET /hub/notice', 500, 6)]);
  for (const [w, h, mob, name] of [[2560, 1200, false, '넓은 창'], [1024, 700, false, '좁은 창'], [390, 844, true, '휴대폰 폭']]) for (const [W, tag] of [[A, 'two'], [M, 'many']]){
    await size(w, h, mob); await open(W); await look(`${name} (${tag})`); if (!mob) ok(`${name} (${tag}): 고장 난 곳마다 지도 이름표가 있다`, await ev('__T.labels.length') === 2, await ev('__T.labels.length')); ok(`${name} (${tag}): 고장 난 서비스와 API 가 굴리지 않아도 보인다`, await seen()); await snap(`10-${w}-${tag}`); }
  await size(1440, 900);
  }

  // 7) 실시간 보기와 반출본
  if (only === 'live'){
  A.show([...fine, ...req('POST /api/tea/order', 500, 7)]); await open(A); const still = JSON.stringify([await rows(), await red()]);
  const srv = spawn(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', A.cfg, 'open', '--no-browser'], {env:{...process.env, PYTHONUNBUFFERED:'1'}}); kids.push(srv); let url = '';
  srv.stdout.on('data', d => { const m = /(http:\/\/127\.0\.0\.1:\d+\/)/.exec(String(d)); if (m) url = m[1]; }); for (let i = 0; i < 600 && !url; i++) await sleep(100);
  await open(A, url, A.ws); ok('로컬 서버로 연 화면과 반출본이 같다', JSON.stringify([await rows(), await red()]) === still, [still, JSON.stringify(await rows())]);
  const p2 = path.join(A.ws, 'more.log'); fs.writeFileSync(p2, [...fine, ...req('POST /api/book/lend', 500, 2)].map(x => JSON.stringify(x)).join('\n') + '\n'); A.run('ingest', p2);
  for (let i = 0; i < 240; i++){ await sleep(250); r = await rows(); if (r['책방'][0] === '✕ 고장') break; }
  await ev(`document.querySelector('#svc .sv.bad .svf').focus()`); await send('Input.dispatchKeyEvent', {type:'keyDown', key:'Enter', code:'Enter', windowsVirtualKeyCode:13, text:'\r'}); await send('Input.dispatchKeyEvent', {type:'keyUp', key:'Enter', code:'Enter', windowsVirtualKeyCode:13}); await sleep(200);
  ok('키보드로 따로 보기를 눌러도 초점이 그 단추에 남는다', await ev(`document.activeElement.classList.contains('svf') && document.activeElement.getAttribute('aria-pressed') === 'true' && document.activeElement.closest('.sv').querySelector('.nm').innerText === '책방'`), await ev('document.activeElement.outerHTML.slice(0, 200)'));
  ok('열어 둔 채 기록이 바뀌면 상태와 붉은 상자도 바뀐다', r['책방'][0] === '✕ 고장' && r['찻집'][0] === '✓ 정상' && (await red()).join() === 'book-server', r);
  // 실시간이 멈춘 기록: 적힌 지 오래됐는데 켜져 있다고 남아 있다
  A.show([...fine, ...req('POST /api/book/lend', 500, 2)]); const f = path.join(A.site, 'atlas-runtime.json'), D = JSON.parse(fs.readFileSync(f, 'utf8'));
  const put = (on, ago) => fs.writeFileSync(f, JSON.stringify({...D, generated:new Date(Date.now() - ago - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 23), live:{on, sources:[{name:'접속', state:on ? 'up' : 'off', lines:3}]}}));
  for (const [w, h, mob] of [[1440, 900, false], [390, 844, true]]){ await size(w, h, mob); put(true, 120000); await open(A); r = await rows();
    ok(`실시간이 멈췄으면 정상이라 하지 않는다 (${w})`, r['찻집'][0] === '– 실시간 멈춤' && r['책방'][0] === '✕ 고장' && /실시간 멈춤/.test(await sum()) && !/정상/.test(await sum()), [r, await sum()]); await look(`실시간 멈춤 (${w})`); await snap(`15-stale-${w}`); }
  await size(1440, 900); put(true, 26000); await open(A); const was = (await rows())['찻집'][0]; for (let i = 0; i < 80 && (await rows())['찻집'][0] === '✓ 정상'; i++) await sleep(250);
  ok('열어 둔 채 실시간이 멈추면 새 기록이 없어도 상태가 바뀐다', was === '✓ 정상' && (await rows())['찻집'][0] === '– 실시간 멈춤', [was, await rows()]);
  // 원본 하나만 끊겼다: 프로세스는 살아 있어 계속 새로 적힌다
  const S = (name, state, sys, more={}) => ({name, state, lines:3, ...(sys ? {sys} : {}), ...more}), src = async (list, doc=D) => { fs.writeFileSync(f, JSON.stringify({...doc, generated:new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 23), live:{on:true, sources:list}})); await open(A); return rows(); };
  A.show(fine); const G2 = JSON.parse(fs.readFileSync(f, 'utf8'));
  r = await src([S('찻집 기록', 'retry', ['tea-server']), S('책방 기록', 'up', ['book-server'])], G2); ok('원본 하나가 끊기면 거기에 기대는 서비스만 정상이라 하지 않는다', r['찻집'][0] === '– 기록 끊김' && /'찻집 기록' 기록이 끊겨/.test(r['찻집'][1]) && r['책방'][0] === '✓ 정상' && /지금 모름 1 .*기록 끊김 1곳/.test(await sum()), [r, await sum()]); await look('원본 하나가 끊김'); await snap('17-cut');
  r = await src([S('허브 기록', 'retry', ['hub']), S('나머지', 'up', ['tea-server', 'book-server'])], G2); ok('함께 쓰는 서버의 원본이 끊기면 함께 쓰는 서비스 모두 정상이라 하지 않는다', r['찻집'][0] === '– 기록 끊김' && r['책방'][0] === '– 기록 끊김', r);
  r = await src([S('모르는 기록', 'retry'), S('나머지', 'up', ['tea-server', 'book-server'])], G2); ok('어느 서버의 기록인지 모르는 원본이 끊기면 모두 정상이라 하지 않는다', r['찻집'][0] === '– 기록 끊김' && r['책방'][0] === '– 기록 끊김', r);
  r = await src([S('값', 'retry', null, {values:1}), S('나머지', 'up', ['tea-server', 'book-server'])], G2); ok('값만 읽는 원본이 끊긴 것은 상태를 바꾸지 않는다', r['찻집'][0] === '✓ 정상' && r['책방'][0] === '✓ 정상', r);
  r = await src([S('책방 기록', 'retry', ['book-server'])]); ok('끊긴 원본의 고장은 고장 그대로이고, 끊겼다고 함께 적는다', r['책방'][0] === '✕ 고장' && /기록이 끊겨 다시 잇는 중/.test(r['책방'][1]), r);
  await size(390, 844, true); r = await src([S('기록', 'retry')], G2); ok('휴대폰 폭에서도 기록이 끊겼다고 나온다', /기록 끊김 1곳/.test(await sum()) && r['찻집'][0] === '– 기록 끊김', r); await look('기록 끊김 (390)'); await size(1440, 900);
  put(false, 1000); await open(A); r = await rows(); ok('실시간을 껐으면 지금의 상태라고 하지 않는다', r['찻집'][0] === '– 실시간 꺼짐', r);
  }

  ok(`화면 오류가 없다 (${only})`, !errors.length, errors.slice(0, 3).join(' | '));
  web.close(); console.log(out.join('\n')); const bad = out.filter(x => x.startsWith('  실패')).length; done(bad ? 1 : 0);
}
if (only) main().catch(e => { console.log(out.join('\n')); console.log('  실패  시험이 끝까지 돌지 못했습니다  ← ' + e.stack); done(1); });

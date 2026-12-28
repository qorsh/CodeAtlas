#!/usr/bin/env node
/* 서비스 상태가 첫 화면에 바르게 보이는지 실제 Chrome 으로 보는 시험.

     node tests/services-ui.js [그림을 둘 폴더]            # 묶음들을 나눠 동시에 돌린다
     node tests/services-ui.js [그림을 둘 폴더] shared     # 고른 묶음만 (state shared codes plain many live)

   지어낸 서비스(찻집 · 책방 · 함께 쓰는 허브, 그리고 서비스 열둘)의 지도와 기록을 만들어 반출본으로 열고,
   어느 서비스의 어느 API 가 고장인지 누르지 않고 읽히는지, 고장이 아닌 것을 고장이라 하지 않는지, 글자가 겹치거나 잘리지 않는지 본다.
   분석에 쓸 파이썬은 ATLAS_PYTHON 으로 바꿀 수 있다. */
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path'), http = require('http');
const REPO = path.dirname(__dirname), PY = process.env.ATLAS_PYTHON || 'python3';
const CHROME = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(p => fs.existsSync(p));
if (!CHROME){ console.log('Chrome 을 찾지 못했습니다.'); process.exit(2); }
const GROUPS = ['state', 'shared', 'codes', 'plain', 'many', 'live'], only = GROUPS.includes(process.argv[3]) ? process.argv[3] : '';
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
    this.doc = {name, sources:systems.map(s => ({name:s[0], path:path.join(this.dir, 'src', s[0])})), systems:systems.map(s => ({id:s[0], name:s[2] || s[0], lang:s[1], source:s[0], roots:['src']})), ...extra};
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
    'tea-server/src/TeaController.java': spring('TeaController', 'tea', 'GET /api/tea/list', 'POST /api/tea/order'),
    'book-server/src/BookController.java': spring('BookController', 'book', 'GET /api/book/list', 'POST /api/book/lend'),
    'hub/src/tea/TeaPayController.java': spring('TeaPayController', 'tea', 'POST /hub/tea/pay'),
    'hub/src/book/BookPayController.java': spring('BookPayController', 'book', 'POST /hub/book/pay'),
    'hub/src/common/NoticeController.java': spring('NoticeController', 'common', 'GET /hub/notice', 'GET /hub/stamp', 'GET /hub/alone')};
  const sys2 = [['tea-app', 'ts', '찻집 앱'], ['tea-server', 'java', '찻집 서버'], ['book-app', 'ts', '책방 앱'], ['book-server', 'java', '책방 서버'], ['hub', 'java', '함께 쓰는 허브']];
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
  let sock = null; for (let i = 0; i < 60 && !sock; i++){ await sleep(250); try { const t = (await (await fetch(`http://127.0.0.1:${DP}/json`)).json()).find(t => t.type === 'page'); if (t) sock = new WebSocket(t.webSocketDebuggerUrl); } catch (e){} }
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
  const wantRt = dir => fs.existsSync(path.join(dir, 'atlas-runtime.json'));
  const open = async (w, url=base, dir=w.site) => { root = w.site; await send('Page.navigate', {url:url + '?debug&t=' + (++clock)}); for (let i = 0; i < 80; i++){ await sleep(125); try { if (await ev(`!!window.__T && __T.SV !== undefined && !document.querySelector('#boot') && ${wantRt(dir)} === !!__T.RT`)){ await sleep(500); return; } } catch (e){} } throw new Error('지도가 열리지 않았습니다: ' + errors.join(' ')); };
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
  const AL = {applog:'path=(?P<path>\\S+) .*?rc=(?P<result>\\w+)', success:['0000'], failure:['E*']}, line = (p, rc, i) => `2026-12-01 10:00:${String(i % 60).padStart(2, '0')}.000 INFO  [main] tea.Filter - path=${p} rc=${rc}`;
  A.show([...req('POST /api/tea/order', 200, 8), ...req('GET /api/book/list', 200, 2)], {results:AL, applog:[...Array(5)].map((_, i) => line('/api/tea/order', 'E77', i)).concat([...Array(3)].map((_, i) => line('/api/tea/order', '0000', i)))}); await open(A); r = await rows();
  ok('앱 로그의 결과 코드: 접속 로그의 200 에서 옮겨 세고, 요청 수를 두 번 세지 않는다', r['찻집'][0] === '✕ 고장' && /오류 5건/.test(r['찻집'][1]) && /E77 ×5/.test(r['찻집'][1]) && await ev(`__T.RT.list.find(x => x.route === 'POST /api/tea/order').n`) === 8, r);
  A.show(null, {results:AL, applog:[line('/api/tea/order', 'E77', 1), line('/api/tea/order', '0000', 2)]}); root = A.site; await send('Page.navigate', {url:base + '?debug&t=' + (++clock)}); await sleep(2500); r = await rows();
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
  srv.stdout.on('data', d => { const m = /(http:\/\/127\.0\.0\.1:\d+\/)/.exec(String(d)); if (m) url = m[1]; }); for (let i = 0; i < 80 && !url; i++) await sleep(100);
  await open(A, url, A.ws); ok('로컬 서버로 연 화면과 반출본이 같다', JSON.stringify([await rows(), await red()]) === still, [still, JSON.stringify(await rows())]);
  const p2 = path.join(A.ws, 'more.log'); fs.writeFileSync(p2, [...fine, ...req('POST /api/book/lend', 500, 2)].map(x => JSON.stringify(x)).join('\n') + '\n'); A.run('ingest', p2);
  for (let i = 0; i < 60; i++){ await sleep(250); r = await rows(); if (r['책방'][0] === '✕ 고장') break; }
  ok('열어 둔 채 기록이 바뀌면 상태와 붉은 상자도 바뀐다', r['책방'][0] === '✕ 고장' && r['찻집'][0] === '✓ 정상' && (await red()).join() === 'book-server', r);
  }

  ok(`화면 오류가 없다 (${only})`, !errors.length, errors.slice(0, 3).join(' | '));
  web.close(); console.log(out.join('\n')); const bad = out.filter(x => x.startsWith('  실패')).length; done(bad ? 1 : 0);
}
if (only) main().catch(e => { console.log(out.join('\n')); console.log('  실패  시험이 끝까지 돌지 못했습니다  ← ' + e.stack); done(1); });

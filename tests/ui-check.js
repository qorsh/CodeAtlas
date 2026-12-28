#!/usr/bin/env node
/* 실제 Chrome 으로 화면을 눌러 보는 시험. 로컬 서버(atlas.py open)를 띄우고 진짜 마우스 입력을 넣는다.

     node tests/ui-check.js [그림을 둘 폴더]

   시험용 프로젝트 셋(shop · booking · backoffice)을 임시 작업 공간에 넣고 다음을 본다.
     · 시스템 목록에서 눌러 이동 · 배치 편집으로 시스템을 끌어 옮기고 저장 · 확인이 필요한 호출 목록
     · 설정 패널에서 레거시 등록, 부르는 서버 지정, 다시 분석, 폴더 추가
     · 서버 구성: 웹서버를 적어 넣고 주소를 한 서버로 묶기 · AI 연결(이 컴퓨터에 띄운 모의 엔드포인트로)과 TRACE 추적
     · 실측: 앱 쪽 캡처로 동작 따라가기 · 인스턴스별로 보기(주소 하나만 골라 보기) · 오류 현황과 전달용 글 · 추이(언제부터 달라졌는지)
   가짜 DOM 시험(viewer-smoke.js)이 못 보는 것(실제 클릭, 서버와 주고받기, 다시 그리기)을 여기서 확인한다.
   tree-sitter 가 없는 환경에서는 Go 서버를 건너뛰므로, 시스템·유닛 수는 그 경우에도 맞는 값으로 본다.
   분석에 쓸 파이썬은 ATLAS_PYTHON 으로 바꿀 수 있다. */
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');
const REPO = path.dirname(__dirname), PY = process.env.ATLAS_PYTHON || 'python3';
const CHROME = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(p => fs.existsSync(p));
if (!CHROME){ console.log('Chrome 을 찾지 못했습니다.'); process.exit(2); }
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'atlas-ui-')), ws = path.join(tmp, 'ws'), cfg = path.join(ws, 'atlas.config.json');
const shots = process.argv[2] ? path.resolve(process.argv[2]) : path.join(tmp, 'shots');
fs.mkdirSync(ws); fs.mkdirSync(shots, {recursive:true});
const atlas = (...a) => execFileSync(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, ...a], {encoding:'utf8'});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const kids = [], out = [];
const ok = (name, cond, info='') => { out.push(`  ${cond ? '통과' : '실패'}  ${name}${info !== '' && !cond ? '  ← ' + info : ''}`); };
const done = code => { for (const k of kids){ try { k.kill('SIGKILL'); } catch (e){} } try { fs.rmSync(tmp, {recursive:true, force:true}); } catch (e){} process.exit(code); };
setTimeout(() => { console.log(out.join('\n')); console.log('시간 초과'); done(2); }, 280000);

(async () => {
  atlas('init', 'ui-check');
  for (const n of ['shop', 'booking', 'backoffice']) atlas('add', path.join(REPO, 'fixtures', n));
  atlas('sync', '--no-fetch');
  // 나중에 화면에서 추가해 볼 폴더
  const extra = path.join(tmp, 'more', 'extra-web'); fs.mkdirSync(path.join(extra, 'src'), {recursive:true});
  fs.writeFileSync(path.join(extra, 'package.json'), '{"name": "extra-web", "dependencies": {"react": "18.3.1"}}');
  fs.copyFileSync(path.join(REPO, 'fixtures', 'booking', 'booking-web', 'src', 'api.ts'), path.join(extra, 'src', 'api.ts'));
  // 규칙이 없는 방식으로 API 를 정의한 서버: 읽지 못한 꼴로 잡혀야 하고, 화면에서 규칙으로 만들 수 있어야 한다
  const pushApi = path.join(tmp, 'more', 'push-api'); fs.mkdirSync(path.join(pushApi, 'src', 'main', 'java', 'demo'), {recursive:true});
  fs.writeFileSync(path.join(pushApi, 'pom.xml'), '<project/>');
  fs.writeFileSync(path.join(pushApi, 'src', 'main', 'java', 'demo', 'PushHandlers.java'), 'package demo;\n\npublic class PushHandlers {\n' + ['list', 'send', 'read'].map(n => `    @Endpoint("/push/${n}")\n    public String ${n}() { return ""; }\n`).join('\n') + '}\n');
  const extra2 = path.join(tmp, 'more', 'extra-two'); fs.mkdirSync(path.join(extra2, 'src'), {recursive:true});
  fs.writeFileSync(path.join(extra2, 'package.json'), '{"name": "extra-two", "dependencies": {"react": "18.3.1"}}');
  fs.copyFileSync(path.join(REPO, 'fixtures', 'backoffice', 'src', 'api.ts'), path.join(extra2, 'src', 'api.ts'));

  const server = spawn(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'open', '--no-browser'], {env:{...process.env, PYTHONUNBUFFERED:'1'}}); kids.push(server);
  let url = ''; server.stdout.on('data', d => { const m = /(http:\/\/127\.0\.0\.1:\d+\/)/.exec(String(d)); if (m) url = m[1]; });
  for (let i = 0; i < 80 && !url; i++) await sleep(100);
  if (!url) throw new Error('로컬 서버가 뜨지 않았습니다');
  const DP = 9300 + Math.floor(Math.random()*500);
  const chrome = spawn(CHROME, ['--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--hide-scrollbars', `--user-data-dir=${path.join(tmp, 'profile')}`,
    `--remote-debugging-port=${DP}`, '--window-size=1440,900', '--force-device-scale-factor=1', url + '?debug'], {stdio:'ignore'}); kids.push(chrome);
  let sock = null;
  for (let i = 0; i < 60 && !sock; i++){ await sleep(250); try { const tabs = await (await fetch(`http://127.0.0.1:${DP}/json`)).json(); const t = tabs.find(t => t.type === 'page' && t.url.startsWith(url)); if (t) sock = new WebSocket(t.webSocketDebuggerUrl); } catch (e){} }
  if (!sock) throw new Error('Chrome 에 붙지 못했습니다');
  await new Promise(r => sock.addEventListener('open', r));
  let id = 0; const wait = new Map(), errors = [];
  sock.addEventListener('message', m => { const d = JSON.parse(m.data); if (d.id && wait.has(d.id)){ wait.get(d.id)(d); wait.delete(d.id); } else if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception ? d.params.exceptionDetails.exception.description : d.params.exceptionDetails.text); });
  const send = (method, params={}) => new Promise(r => { const i = ++id; wait.set(i, r); sock.send(JSON.stringify({id:i, method, params})); });
  const ev = async expr => { const r = await send('Runtime.evaluate', {expression:expr, returnByValue:true, awaitPromise:true}); if (r.result.exceptionDetails) throw new Error('eval: ' + (r.result.exceptionDetails.exception ? r.result.exceptionDetails.exception.description : r.result.exceptionDetails.text) + '\n' + expr.slice(0, 200)); return r.result.result.value; };
  const mouse = (type, x, y, extra={}) => send('Input.dispatchMouseEvent', {type, x, y, button:type === 'mouseMoved' ? 'none' : 'left', buttons:type === 'mousePressed' ? 1 : 0, clickCount:type === 'mouseMoved' ? 0 : 1, ...extra});
  const click = async (x, y) => { await mouse('mouseMoved', x, y); await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); await sleep(140); };
  const drag = async (x0, y0, x1, y1) => { await mouse('mouseMoved', x0, y0); await mouse('mousePressed', x0, y0); for (let i = 1; i <= 8; i++) await mouse('mouseMoved', x0 + (x1-x0)*i/8, y0 + (y1-y0)*i/8, {button:'left', buttons:1}); await mouse('mouseReleased', x1, y1); await sleep(160); };
  const at = sel => ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; e.scrollIntoView({block:'center'}); const r = e.getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; })()`);
  const tap = async sel => { const p = await at(sel); if (!p) throw new Error('화면에 없는 것: ' + sel); await click(p[0], p[1]); };
  const text = sel => ev(`(document.querySelector(${JSON.stringify(sel)}) || {}).innerText || ''`);
  const snap = async name => { await sleep(350); const r = await send('Page.captureScreenshot', {format:'png'}); fs.writeFileSync(path.join(shots, name + '.png'), Buffer.from(r.result.data, 'base64')); };
  const ready = async (cond='true', ms=30000) => { for (let t = 0; t < ms; t += 250){ await sleep(250); try { if (await ev(`!!window.__T && __T.SYSL !== undefined && !document.querySelector('#boot') && (${cond})`)) return true; } catch (e){} } return false; };
  const S = 'const T = __T, sx = wx => (wx - T.cam.x)*T.cam.z + innerWidth/2, sy = wy => (wy - T.cam.y)*T.cam.z + innerHeight/2;';
  const spots = () => ev(`Object.fromEntries(__T.SYSL.filter(s => !s.base).map(s => [s.id, [s.x, s.y]]))`);       // 시스템 자리
  const same = (before, after) => Object.keys(before).filter(id => !after[id] || after[id][0] !== before[id][0] || after[id][1] !== before[id][1]);
  const apart = () => ev(`(() => { const L = __T.SYSL.filter(s => !s.base), bad = []; for (let i = 0; i < L.length; i++) for (let j = i+1; j < L.length; j++){ const a = L[i], b = L[j]; if (a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y) bad.push(a.id + '×' + b.id); } return bad; })()`);
  const readNotes = () => { try { return JSON.parse(fs.readFileSync(path.join(ws, 'atlas-notes.json'), 'utf8')); } catch (e){ return {}; } };
  await send('Runtime.enable'); await send('Page.enable');

  // 1) 열기
  ok('열린다: 유닛이 있고 카메라 값이 정상', await ready('__T.UNITS.length > 20 && isFinite(__T.cam.z) && isFinite(__T.cam.x)'), await ev('JSON.stringify(window.__T ? __T.cam : null)'));
  ok('로컬 서버로 열면 설정 기능이 켜진다', await ev('__T.API.ok'));
  const pb = await text('#pendbox');
  ok('확인이 필요한 호출과 지도에 없는 주소를 알린다', pb.includes('확인이 필요한 호출 1') && pb.includes('지도에 없는 주소'), pb);
  ok('설정 단추는 톱니바퀴이고 L1~L4 와 떨어져 있다', await ev(`(() => { const b = document.querySelector('#level .lvnav'), prev = b.previousElementSibling; return !!b.querySelector('svg') && b.innerText.trim() === '설정' && b.getBoundingClientRect().left - prev.getBoundingClientRect().right >= 6; })()`));
  await sleep(700);
  ok('처음 놓인 자리를 기억해 둔다', Object.keys(readNotes().positions || {}).length === await ev(`__T.SYSL.filter(s => !s.base).length`), JSON.stringify(readNotes()));
  await snap('1-overview');

  // 2) 시스템 목록에서 눌러 이동
  await tap('#level .lvnav');
  ok('설정 메뉴가 열리고 시스템 목록이 있다', (await text('#trace')).includes('시스템으로 이동') && (await text('#trace .eyebrow')).trim() === '설정' && await ev(`document.querySelectorAll('#navlist .srow').length`) >= 7, (await text('#trace')).slice(0, 120));
  const z0 = await ev('__T.cam.z');
  await tap('#navlist [data-sys="booking-server"]'); await sleep(1500);
  ok('목록에서 누르면 그 시스템으로 간다', await ev(`(() => { const T = __T, s = T.SYS['booking-server']; return T.cam.z > ${z0}*1.3 && T.cam.x > s.x && T.cam.x < s.x + s.w && T.cam.y > s.y && T.cam.y < s.y + s.h; })()`), await ev('JSON.stringify(__T.cam)'));
  await snap('2-system-list');

  // 3) 평소에는 끌어도 시스템이 움직이지 않는다 (지도가 움직인다)
  await tap('#level [data-lv="0"]'); await sleep(1300);
  let p = await ev(`(() => { ${S} const s = T.SYS.web; return [sx(s.x + s.w/2), sy(s.y + s.h/2), s.x, s.y, T.cam.x]; })()`);
  await drag(p[0], p[1], p[0] + 140, p[1] + 60);
  ok('평소에는 끌면 지도가 움직이고 시스템은 그대로', await ev(`__T.SYS.web.x === ${p[2]} && __T.cam.x !== ${p[4]}`));

  // 4) 배치 편집: 끌어 옮기고 저장
  await tap('#trace [data-act="arrange"]');
  ok('배치 편집이 켜진다', await ev('__T.state.arrange') && (await text('#walk')).includes('배치 편집'), await text('#walk'));
  await tap('#level [data-lv="0"]'); await sleep(1300);
  p = await ev(`(() => { ${S} const s = T.SYS.web; return [sx(s.x + s.w/2), sy(s.y + s.h/2), s.x, s.y, T.cam.x, T.UNITS.find(u => u.sys === 'web').x]; })()`);
  await drag(p[0], p[1], p[0] - 260, p[1] - 40);      // 왼쪽 빈 곳으로
  const moved = await ev(`(() => { const T = __T, s = T.SYS.web, u = T.UNITS.find(u => u.sys === 'web'); return [s.x, s.y, true, T.cam.x, u.x, u.x > s.x && u.x < s.x + s.w]; })()`);
  ok('배치 편집 중에는 끌면 시스템이 움직인다', moved[2] === true && (moved[0] !== p[2] || moved[1] !== p[3]) && moved[3] === p[4], JSON.stringify([p, moved]));
  ok('안에 든 유닛도 함께 움직인다', moved[4] !== p[5] && moved[5] === true);
  await snap('3-arrange');
  await tap('#walk [data-act="arrange"]'); await sleep(900);
  const notes = JSON.parse(fs.readFileSync(path.join(ws, 'atlas-notes.json'), 'utf8'));
  ok('옮긴 자리가 작업 공간에 저장된다', !!notes.positions && notes.positions.web && notes.positions.web[0] === moved[0] && notes.positions.web[1] === moved[1], JSON.stringify(notes));
  await send('Page.reload'); await ready('__T.UNITS.length > 20');
  ok('다시 열어도 옮긴 자리에 있다', await ev(`__T.SYS.web.x === ${moved[0]} && __T.SYS.web.y === ${moved[1]}`));

  // 5) 확인이 필요한 호출
  await tap('#pendbox [data-act="pending"]'); await sleep(900);
  ok('확인이 필요한 호출 목록', await ev('__T.state.hits && __T.state.hits.list.length === 1') && (await text('#trace')).includes('후보'), await text('#trace h2'));
  await tap('#trace .step'); await sleep(900);
  ok('유닛을 고르면 후보 서버가 나온다', (await text('#insp')).includes('확인이 필요한 호출') && await ev(`document.querySelectorAll('#insp .xrow[style*="FFB454"]').length`) === 2, (await text('#insp')).slice(0, 200));
  await snap('4-pending');

  // 6) 설정 패널: 레거시 등록, 부르는 서버 지정, 다시 분석
  await tap('#insp [data-act="cfg"]'); await sleep(500);
  const c0 = await text('#cfg');
  ok('설정 패널이 열리고 폴더·시스템이 보인다', await ev(`!document.querySelector('#cfg').hidden`) && c0.includes('fixtures/shop') && c0.includes('order-service'), c0.slice(0, 300));
  ok('지도에 없는 주소가 레거시 후보로 보인다', c0.includes('erp.legacy.example') && c0.includes('레거시로 등록'));
  ok('연결 진단이 보인다', c0.includes('연결 진단') && c0.includes('눈에 띄는 문제 없음') && /부르는 호출 \d+개 중 이어진 것 \d+개/.test(c0), c0.slice(0, 400));
  await tap('#cfg [data-c="ext-from"]'); await sleep(300);
  ok('레거시로 등록을 누르면 주소가 채워진다', await ev(`document.querySelector('#x-hosts').value`) === 'erp.legacy.example');
  await ev(`document.querySelector('#x-name').focus()`); await send('Input.insertText', {text:'레거시 ERP'});
  await tap('#cfg [data-c="ext-add"]'); await sleep(500);
  const c1 = await text('#cfg');
  ok('레거시가 등록되고 다시 분석하라고 알린다', c1.includes('레거시 ERP') && c1.includes('설정이 바뀌었습니다'), c1.slice(0, 300));
  await tap('#cfg [data-c="link"][data-to="booking-server"]'); await sleep(500);
  ok('부르는 서버를 정하면 목록에 남는다', (await text('#cfg')).includes('애매하면 이 서버로 본다'));
  await snap('5-settings');
  const before6 = await spots();
  await tap('#cfg-status [data-c="sync"]');
  ok('다시 분석이 끝나면 지도가 새로 열린다', await ready(`__T.META.systems.some(s => s.ext)`, 40000), await text('#cfg').catch(() => ''));
  ok('레거시가 지도에 시스템으로 나온다', await ev(`(() => { const s = __T.SYS.erp; return !!s && s.ext === true && s.w > 0 && isFinite(s.x) && s.units.length === 1 && s.units[0].m.length === 4; })()`));
  ok('두 시스템이 같은 레거시로 이어진다', await ev(`(() => { const T = __T, from = new Set(T.EDGES.filter(e => e.g === 'http' && T.UNITS[e.t].sys === 'erp').map(e => T.UNITS[e.s].sys)); return from.has('booking-server') && from.has('booking-web'); })()`));
  ok('확인이 필요한 호출이 없어지고 관리자 화면이 예약 서버로 이어진다', await ev(`!document.querySelector('#pendbox').innerText.includes('확인이 필요한 호출') && __T.EDGES.some(e => e.g === 'http' && __T.UNITS[e.s].sys === 'backoffice' && __T.UNITS[e.t].sys === 'booking-server')`), await text('#pendbox'));
  ok('레거시가 새로 생겨도 기존 시스템 자리는 그대로', same(before6, await spots()).length === 0 && (await spots()).web[0] === moved[0], same(before6, await spots()).join(', '));
  ok('새로 놓인 레거시는 다른 시스템과 겹치지 않는다', (await apart()).length === 0, (await apart()).join(', '));
  await send('Input.dispatchKeyEvent', {type:'keyDown', key:'Escape', code:'Escape', windowsVirtualKeyCode:27}); await send('Input.dispatchKeyEvent', {type:'keyUp', key:'Escape', code:'Escape', windowsVirtualKeyCode:27});
  await tap('#level [data-lv="0"]'); await sleep(1400);
  await snap('6-legacy');

  // 7) 설정 패널: 폴더를 이어서 추가 (첫 번째는 분석을 미루고, 두 번째에서 한 번에 분석)
  const before7 = await spots();
  await tap('#level .lvnav'); await tap('#trace [data-act="cfg"]'); await sleep(500);
  await tap('#cfg [data-c="remove"][data-v="backoffice"]'); await sleep(400);
  ok('빼기는 한 번 더 눌러야 실행된다', (await text('#cfg')).includes('한 번 더 누르면 뺍니다') && await ev('__T.API.st.sources.length') === 3);
  await tap('#cfg [data-c="open-add"]'); await sleep(500);
  await ev(`document.querySelector('#add-path').value = ${JSON.stringify(path.dirname(extra))}`);
  await tap('#cfg [data-c="ls-go"]'); await sleep(500);
  ok('폴더 목록이 나온다', (await text('#cfg .dirs')).includes('extra-web') && (await text('#cfg .dirs')).includes('extra-two'), await text('#cfg .dirs'));
  await tap('#cfg .dirs [data-v="extra-web"]'); await sleep(500);
  await tap('#cfg [data-c="preview"]'); await sleep(600);
  ok('미리보기가 시스템을 알아본다', (await text('#cfg')).includes('extra-web') && (await text('#cfg')).includes('추가하고 분석'), (await text('#cfg')).slice(0, 300));
  await tap('#cfg [data-c="add-more"]'); await sleep(700);
  const c7 = await text('#cfg');
  ok('추가만 하면 폴더 고르는 화면에 남고 넣은 폴더가 표시된다', c7.includes('extra-web 을(를) 추가했습니다') && (await text('#cfg .dirs')).includes('추가됨') && c7.includes('다시 분석'), c7.slice(0, 300));
  await tap('#cfg .dirs [data-v="push-api"]'); await sleep(500);
  await tap('#cfg [data-c="preview"]'); await sleep(600);
  await tap('#cfg [data-c="add-more"]'); await sleep(700);
  await tap('#cfg .dirs [data-v="extra-two"]'); await sleep(500);
  await tap('#cfg [data-c="preview"]'); await sleep(600);
  await tap('#cfg [data-c="add"]');
  ok('추가하고 분석하면 넣어 둔 폴더까지 함께 지도에 나온다', await ready(`!!__T.SYS['extra-web'] && __T.SYS['extra-web'].w > 0 && !!__T.SYS['extra-two'] && __T.SYS['extra-two'].w > 0`, 40000), await text('#cfg').catch(() => ''));
  ok('폴더를 추가해도 기존 시스템 자리는 그대로', same(before7, await spots()).length === 0, same(before7, await spots()).join(', '));
  ok('새 시스템은 다른 시스템과 겹치지 않는다', (await apart()).length === 0, (await apart()).join(', '));
  ok('경로가 같은 호출은 틀린 서버에 붙이지 않는다', await ev(`!__T.EDGES.some(e => e.g === 'http' && __T.UNITS[e.s].sys === 'extra-web' && __T.UNITS[e.t].sys === 'order-service')`));
  await tap('#level [data-lv="0"]'); await sleep(1400);
  await snap('6b-after-add');

  // 7b) 읽지 못한 꼴을 골라 규칙으로 만들기
  ok('규칙이 없는 방식을 왼쪽 위 상자가 알린다', (await text('#pendbox')).includes('읽지 못한 꼴 1가지'), await text('#pendbox'));
  await tap('#pendbox [data-act="cfg"]'); await sleep(600);
  const c8 = await text('#cfg');
  ok('설정 패널에 읽지 못한 꼴이 예와 함께 나온다', c8.includes('읽지 못한 꼴') && c8.includes('어노테이션 @Endpoint') && c8.includes('/push/list'), c8.slice(0, 400));
  await tap('#cfg [data-c="rule"][data-role="provide"]'); await sleep(600);
  ok('API 정의로 읽기를 누르면 규칙이 만들어진다', (await text('#cfg')).includes('API 정의로 읽게 했습니다') && fs.existsSync(path.join(ws, 'rules', 'custom.json')), (await text('#cfg')).slice(0, 400));
  await tap('#cfg-status [data-c="sync"]');
  ok('다시 분석하면 그 꼴이 API 로 읽힌다', await ready(`!!__T.SYS['push-api'] && __T.SYS['push-api'].routes === 3`, 40000), await ev(`JSON.stringify(__T.SYS['push-api'] ? __T.SYS['push-api'].routes : null)`));
  ok('읽지 못한 꼴 알림이 사라진다', !(await text('#pendbox')).includes('읽지 못한 꼴'), await text('#pendbox'));

  // 7c) 서버 구성: 웹서버를 적어 넣고, 주소(인스턴스)를 한 서버로 묶는다
  const before9 = await spots();
  await tap('#level .lvnav'); await sleep(300);
  ok('설정 메뉴에 웹서버 · WAS 추가와 주소 묶기가 있다', (t => ['웹서버 추가', 'WAS 추가', '서버 주소 묶기', 'AI 연결 설정'].every(w => t.includes(w)))(await text('#trace')), (await text('#trace')).slice(0, 300));
  await tap('#trace [data-act="cfg-web"]'); await sleep(600);
  ok('웹서버 추가를 누르면 입력 칸이 열리고 이름 칸에 커서가 간다', await ev(`!document.querySelector('#cfg').hidden && document.activeElement && document.activeElement.id === 'n-name' && document.querySelector('#n-kind').value === 'web'`), (await text('#cfg')).slice(0, 200));
  await ev(`(() => { const set = (sel, v) => { document.querySelector(sel).value = v; }; set('#n-name', '예약 웹서버'); set('#n-product', 'Nginx'); set('#n-rows .irow [data-f=host]', 'https://api.booking.example/v1'); set('#n-rows .irow [data-f=env]', '운영'); })()`);
  await tap('#cfg [data-c="n-row"]'); await sleep(300);
  ok('줄을 추가해도 적던 내용이 남는다', await ev(`document.querySelector('#n-name').value === '예약 웹서버' && document.querySelectorAll('#n-rows .irow').length === 2 && document.querySelector('#n-rows .irow [data-f=host]').value.includes('api.booking.example')`));
  await ev(`(() => { const r = document.querySelectorAll('#n-rows .irow')[1]; r.querySelector('[data-f=host]').value = '10.9.0.5:8443'; r.querySelector('[data-f=env]').value = '개발'; r.querySelector('[data-f=note]').value = '사내망'; })()`);
  await tap('#cfg input[data-to="booking-server"]'); await sleep(150);
  await snap('9a-webserver-form');
  await tap('#cfg [data-c="n-save"]'); await sleep(700);
  const c9 = await text('#cfg'), webId = await ev(`(__T.API.st.infra[0] || {}).id || ''`);
  ok('웹서버가 등록되고 다시 분석하라고 알린다', c9.includes('예약 웹서버 을(를) 저장했습니다') && c9.includes('다시 분석해야') && c9.includes('뒤: booking-server') && c9.includes('운영 api.booking.example'), c9.slice(0, 400));
  ok('설정 파일에 서버 구성이 적힌다', (() => { const n = (JSON.parse(fs.readFileSync(cfg, 'utf8')).infra || [])[0] || {}; return n.kind === 'web' && n.product === 'Nginx' && String(n.hosts) === 'api.booking.example,10.9.0.5:8443' && String(n.to) === 'booking-server' && n.host_info['10.9.0.5:8443'].note === '사내망'; })(), fs.readFileSync(cfg, 'utf8').slice(-500));
  ok('주소 묶기에 코드에서 본 주소가 주인과 함께 나온다', c9.includes('payment-service:8000') && c9.includes('어느 서버인지 정하지 않음') && c9.includes('지금: 예약 웹서버'), c9.slice(-900));
  await tap('#cfg input[data-pick="payment-service"]'); await tap('#cfg input[data-pick="payment-service:8000"]');
  await ev(`(() => { document.querySelector('#g-to').value = 'payment-service'; document.querySelector('select[data-env="payment-service:8000"]').value = '개발'; })()`);
  await snap('9b-group-hosts');
  await tap('#cfg [data-c="grp"]'); await sleep(700);
  ok('고른 주소가 한 서버로 묶인다', (await text('#cfg')).includes('주소 2개를 한 서버로 묶었습니다') && (() => { const y = JSON.parse(fs.readFileSync(cfg, 'utf8')).systems.find(y => y.id === 'payment-service'); return String(y.hosts) === 'payment-service,payment-service:8000' && y.host_info['payment-service:8000'].env === '개발'; })(), (await text('#cfg')).slice(0, 300));
  await tap('#cfg-status [data-c="sync"]');
  ok('다시 분석하면 웹서버가 지도에 오른다', await ready(`!!__T.SYS[${JSON.stringify(webId)}] && __T.SYS[${JSON.stringify(webId)}].w > 0`, 40000) && await ev(`__T.SYS[${JSON.stringify(webId)}].infra === 'web'`), webId);
  ok('웹서버 주소로 부르는 앱의 호출이 웹서버를 거쳐 서버로 이어진다', await ev(`(__T.META.chains || []).some(c => c.join('>') === ${JSON.stringify(webId + '>booking-server')}) && __T.EDGES.some(e => e.via && e.via[0] === ${JSON.stringify(webId)} && __T.UNITS[e.t].sys === 'booking-server')`), await ev(`JSON.stringify([__T.META.chains, __T.META.via])`));
  ok('웹서버가 생겨도 기존 시스템 자리는 그대로이고 겹치지 않는다', same(before9, await spots()).length === 0 && (await apart()).length === 0, same(before9, await spots()).join(', ') + ' / ' + (await apart()).join(', '));
  await tap('#level [data-lv="0"]'); await sleep(1400);
  await snap('9c-map-with-webserver');
  await ev(`location.hash = ${JSON.stringify('#' + webId + '-node')}`); await sleep(900);
  const i9 = await text('#insp');
  ok('웹서버를 고르면 적어 둔 정보와 앞뒤가 보인다', i9.includes('서버 구성') && i9.includes('Nginx') && i9.includes('운영 · api.booking.example') && i9.includes('개발 · 10.9.0.5:8443 · 사내망') && i9.includes('booking-web') && i9.includes('뒷단'), i9.slice(0, 500));
  await snap('9d-webserver-inspector');
  await ev(`(() => { const e = __T.EDGES.find(e => e.via); location.hash = ''; document.querySelector('#insp [data-act="close-insp"]').click(); return e.i; })()`);

  // 7d) AI 연결: 이 컴퓨터에 띄운 모의 엔드포인트(OpenAI 호환)로 붙여, TRACE 가 경로를 추적하는지 본다. 실제 AI 서비스로는 아무것도 보내지 않는다
  const prompts = [], heads = [];
  const mock = require('http').createServer((rq, rs) => { let b = ''; rq.on('data', d => { b += d; }); rq.on('end', () => {
    const body = JSON.parse(b || '{}'), prompt = ((body.messages || [])[0] || {}).content || ''; prompts.push(prompt); heads.push(rq.headers.authorization || '');
    const nums = re => [...new Set([...prompt.matchAll(re)].map(m => +m[1]))];
    const reply = prompt.includes('연결 시험') ? 'OK'
      : prompt.includes('모듈(폴더·패키지) 목록') ? JSON.stringify({modules:nums(/^(\d+)\|/gm).slice(0, 60)})
      : prompt.includes('코드 유닛 목록') ? '후보입니다.\n```json\n' + JSON.stringify({type:'q', units:nums(/^(\d+)\|/gm).slice(0, 14), keywords:['booking']}) + '\n```'
      : prompt.includes('분석가다') ? JSON.stringify({type:'q', summary:'모의 엔드포인트가 만든 요약입니다.', reply:'모의 답변 초안입니다. 확인 중입니다.', causes:[{title:'먼저 볼 곳', detail:'모의 응답', unit:nums(/^#(\d+) \[/gm)[0], member:null}], steps:nums(/^#(\d+) \[/gm).slice(0, 5).map(i => ({unit:i, member:null, note:'모의 단계'}))})
      : '{}';
    rs.writeHead(200, {'Content-Type':'application/json'}); rs.end(JSON.stringify({model:body.model, choices:[{message:{role:'assistant', content:reply}, finish_reason:'stop'}], usage:{prompt_tokens:1, completion_tokens:1}}));
  }); });
  await new Promise(r => mock.listen(0, '127.0.0.1', r));
  const mockUrl = `http://127.0.0.1:${mock.address().port}/v1`;
  ok('AI 가 꺼져 있을 때는 검색창이 키워드 검색이라고 알린다', !(await ev(`document.querySelector('#q').placeholder`)).includes('AI') && await ev(`__T.AI.state === 'off'`));
  const aiSt = () => ev(`(() => { const e = document.querySelector('#aist'), r = e.getBoundingClientRect(); return {text:e.textContent, on:e.classList.contains('on'), shown:!e.hidden && r.width > 0, tag:e.tagName, title:e.title, inBar:!!e.closest('#search')}; })()`);
  const st0 = await aiSt();
  ok('검색창 옆에 AI 가 꺼져 있다고 나온다 (설정에 들어가지 않아도 보인다)', st0.text === 'AI OFF' && !st0.on && st0.shown && st0.inBar && st0.title.includes('아직 연결을 정하지 않았습니다') && !st0.title.includes('..'), JSON.stringify(st0));
  ok('AI 표시는 상태만 보여 준다 (누르는 것이 아니다)', st0.tag === 'SPAN' && await ev(`(() => { const e = document.querySelector('#aist'); e.click(); return document.querySelector('#cfg').hidden && __T.AI.state === 'off' && getComputedStyle(e).cursor === 'default'; })()`));
  await tap('#level .lvnav'); await sleep(300);
  await tap('#trace [data-act="cfg-ai"]'); await sleep(600);
  ok('AI 연결 화면이 열리고 아직 정하지 않았다고 나온다', (await text('#cfg')).includes('AI 연결') && (await text('#cfg')).includes('아직 정하지 않았습니다'), (await text('#cfg')).slice(0, 300));
  await ev(`(() => { const s = document.querySelector('#ai-provider'); s.value = 'openai'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(300);
  ok('방식을 고르면 그 방식의 칸이 나온다', await ev(`!!document.querySelector('#ai-url') && !!document.querySelector('#ai-auth') && !!document.querySelector('#ai-key') && document.querySelector('#ai-key').type === 'password'`));
  await ev(`(() => { const set = (sel, v) => { document.querySelector(sel).value = v; }; set('#ai-url', ${JSON.stringify(mockUrl)}); set('#ai-model', 'house-model'); set('#ai-key', 'test-key-ui'); })()`);
  await snap('10a-ai-settings');
  await tap('#cfg [data-c="ai-test"]');
  let c10 = ''; for (let i = 0; i < 40; i++){ await sleep(250); c10 = await text('#cfg'); if (c10.includes('연결되었습니다') || c10.includes('aibar err')) break; }
  ok('저장하고 연결 시험을 누르면 엔드포인트에 닿는다', c10.includes('연결되었습니다 · 모델 house-model') && c10.includes('켜져 있습니다') && heads[0] === 'Bearer test-key-ui', c10.slice(0, 400));
  ok('키는 화면으로 돌아오지 않는다', await ev(`!JSON.stringify(__T.API.st).includes('test-key-ui') && document.querySelector('#ai-key').value === '' && __T.API.st.ai.has_key === true`));
  ok('AI 가 켜지면 검색창이 경로 추적을 알린다', await ev(`__T.AI.state === 'on' && __T.AI.local === true`) && (await ev(`document.querySelector('#q').placeholder`)).includes('AI가 경로를 추적'));
  const st1 = await aiSt();
  ok('연결을 붙이면 검색창 옆 표시가 AI ON 으로 바뀌고, 키는 드러나지 않는다', st1.text === 'AI ON' && st1.on && st1.shown && st1.title.includes('house-model') && !st1.title.includes('test-key-ui'), JSON.stringify(st1));
  await tap('#cfg [data-c="close"]'); await sleep(300);
  const ask = async q => { await ev(`(() => { const q = document.querySelector('#q'); q.focus(); q.value = ${JSON.stringify(q)}; q.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true})); })()`);
    for (let i = 0; i < 60; i++){ await sleep(250); if (await ev(`!!(__T.state.trace && __T.state.trace.sc.ai && __T.state.trace.sc.q === ${JSON.stringify(q)}) || !!(__T.state.hits && __T.state.hits.aiMsg)`)) break; } };
  let p0 = prompts.length;
  await ask('예약 취소가 안 된다는 문의');
  ok('TRACE 에 적은 문의를 AI 가 추적해 경로로 보여 준다', await ev(`!!(__T.state.trace && __T.state.trace.sc.ai) && __T.state.trace.steps.length >= 2`) && (await text('#trace')).includes('모의 엔드포인트가 만든 요약입니다') && prompts.length === p0 + 2,
     (await text('#trace')).slice(0, 300) + ' / 요청 ' + (prompts.length - p0));
  ok('보낸 글에 문의와 구조 정보가 들어 있고, 서버 구성에만 적은 주소는 없다', prompts.slice(p0).every(p => p.includes('예약 취소가 안 된다는 문의')) && prompts[p0].includes('코드 유닛 목록') && !prompts.some(p => p.includes('10.9.0.5')), prompts.slice(p0).map(p => p.length).join(','));
  await snap('10b-ai-trace');
  await ev(`__T.AI.max = 1500`);          // 지도가 한 번에 보낼 크기보다 큰 경우를 흉내 낸다
  p0 = prompts.length;
  ok('AI 가 문의한 사람에게 보낼 답변 초안을 함께 준다 (요청에는 그 형식이 들어 있다)', (t => t.includes('답변 초안') && t.includes('모의 답변 초안입니다. 확인 중입니다.') && t.includes('보내기 전에 확인'))(await text('#trace')) && prompts[prompts.length - 1].includes('"reply"'), (await text('#trace')).slice(0, 400));
  await ask('결제가 두 번 됐다는 문의');
  ok('지도가 크면 모듈 단계로 먼저 좁혀 나눠 보낸다', prompts.length === p0 + 3 && prompts[p0].includes('모듈(폴더·패키지) 목록') && prompts[p0 + 1].includes('코드 유닛 목록') && prompts.slice(p0).every(p => p.length < 6000) && await ev(`!!(__T.state.trace && __T.state.trace.sc.ai)`),
     prompts.slice(p0).map(p => p.length).join(',') + ' / ' + (await text('#trace')).slice(0, 200));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }       // 다음 단계가 설정 메뉴를 새로 열 수 있게 닫아 둔다
  mock.close();

  // 7e) 앱 쪽 캡처: 지어낸 HAR 을 읽혀, 부르는 쪽별로 선에 흐르는지와 '동작 따라가기'로 요청을 순서대로 짚는지 본다
  atlas('ingest', path.join(REPO, 'fixtures', 'shop', 'logs', 'capture-mobile.har'), '--from', 'mobile');
  await ev('__T.checkRuntime()'); await sleep(400);
  const rtbox = await text('#rtbox');
  ok('캡처를 읽으면 부르는 쪽과 동작 따라가기가 요약에 나온다', rtbox.includes('부르는 쪽 · ' + await ev('__T.SYS.mobile.name') + ' 6') && rtbox.includes('동작 따라가기 7단계'), rtbox);
  const flows = await ev(`__T.EDGES.filter(e => e.g === 'http' && __T.UNITS[e.t].id === 'order-service:OrderController').map(e => __T.UNITS[e.s].sys + ':' + (e.rt ? e.rt.n : 0))`);
  ok('보낸 시스템의 선에만 흐른다 (같은 API 를 부르는 다른 시스템의 선은 비어 있다)', flows.some(f => /^mobile:[1-9]/.test(f)) && flows.filter(f => f.startsWith('web:')).length > 0 && flows.filter(f => f.startsWith('web:')).every(f => f === 'web:0'), flows.join(' '));
  await tap('#rtbox [data-act="rt-steps"]'); await sleep(500);
  const capText = await text('#trace');
  ok('동작 따라가기: 요청이 순서대로 놓이고, 지도에 없는 요청과 뺀 주소도 보인다', await ev(`document.querySelectorAll('#trace .step[data-cap]').length`) === 7 && capText.includes('지도에 없는 요청') && capText.includes('GET /api/*') && !capText.includes('coupons')
     && capText.includes('metrics.vendor.example') && capText.includes('응답 없음') && !capText.includes('capture-secret'), capText.slice(0, 400));
  ok('단계를 고르기 전에는 기록에 나온 곳 전부를 강조한다', await ev(`!!__T.focus && !__T.focus.cap && __T.focus.units.size >= 2 && [...__T.focus.edges].every(i => __T.UNITS[__T.EDGES[i].s].sys === 'mobile')`));
  await tap('#trace .step[data-cap="3"]'); await sleep(900);
  const step = await ev(`(() => { const s = __T.state.sel, u = s && __T.UNITS[s.u], f = __T.focus; return {at:u ? u.id + '.' + u.m[s.m].n : '', cap:!!(f && f.cap), from:f ? [...new Set([...f.edges].map(i => __T.UNITS[__T.EDGES[i].s].sys))].join(',') : '', one:__T.state.cap.rt, no:document.querySelector('#stepno').textContent}; })()`);
  ok('단계를 고르면 그 요청을 받은 API 와 보낸 쪽의 선만 강조하고, 그 요청의 결과로 흐름을 그린다', step.at === 'order-service:OrderController.create' && step.cap && step.from === 'mobile' && step.one.bad === 1 && step.no === '4 / 7', JSON.stringify(step));
  const insp = await text('#insp');
  ok('API 설명에 누가 얼마나 불렀는지 나온다', insp.includes('부른 쪽') && insp.includes(await ev('__T.SYS.mobile.name')) && insp.includes('응답 없음'), insp.slice(0, 300));
  await snap('10c-capture-step');
  await send('Input.dispatchKeyEvent', {type:'keyDown', key:'ArrowRight', code:'ArrowRight', windowsVirtualKeyCode:39}); await send('Input.dispatchKeyEvent', {type:'keyUp', key:'ArrowRight', code:'ArrowRight', windowsVirtualKeyCode:39}); await sleep(700);
  ok('방향키로 다음 요청으로 간다', await ev(`__T.state.cap.cur`) === 4 && await ev(`(() => { const s = __T.state.sel; return __T.UNITS[s.u].m[s.m].n; })()`) === 'find');
  await tap('#trace .step[data-cap="5"]'); await sleep(500);
  ok('지도에 없는 요청을 고르면 아무것도 고르지 않은 상태가 된다', await ev(`__T.state.cap.cur === 5 && !__T.state.sel`));
  await tap('#trace .step[data-cap="0"]'); await sleep(300);
  await tap('#trace [data-act="cap-play"]'); await sleep(2600);
  const played = await ev(`[__T.state.cap.cur, !!__T.state.cap.timer]`);
  await tap('#trace [data-act="cap-play"]'); await sleep(300);
  ok('재생하면 스스로 다음 요청으로 넘어가고, 다시 누르면 멈춘다', played[0] >= 1 && played[1] && await ev(`!__T.state.cap.timer`), played.join(','));
  const mi = await ev(`(() => { const e = __T.EDGES.find(e => e.g === 'http' && __T.UNITS[e.t].id === 'order-service:OrderController' && __T.UNITS[e.s].sys === 'mobile'); return e.i; })()`);
  await ev(`__T.selectEdge(__T.EDGES[${mi}])`); await sleep(300);
  ok('연결 설명에 이 연결로 온 요청 수가 나온다', /이 연결로 온 요청 [1-9]/.test(await text('#insp')) && !(await text('#insp')).includes('가리지 못한 기록'), (await text('#insp')).slice(0, 300));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  ok('닫으면 따라가기가 끝난다', await ev(`!__T.state.cap && !__T.focus`));
  atlas('ingest', '--clear'); await ev('__T.checkRuntime()'); await sleep(300);
  ok('기록을 지우면 지도에 얹은 실측이 사라진다 (그동안 쌓인 추이는 남는다)', await ev(`!__T.RT && !!__T.TREND`) && (t => t.includes('지도에 얹은 실측 응답 없음') && !t.includes('비정상'))(await text('#rtbox')), await text('#rtbox'));
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }

  // 7f) 화면에서 오류가 나면 알리고 작업 공간의 오류 기록에 남긴다. 보고서는 분석 대상의 이름을 가린다 (오류는 지어낸 것을 흘려 넣는다)
  await ev(`window.dispatchEvent(new ErrorEvent('error', {message:'시험용 오류: order-service 의 OrderController 를 그리다 멈춤', error:Object.assign(new TypeError('시험용 오류: order-service 의 OrderController 를 그리다 멈춤'), {stack:'TypeError: 시험용\\n    at draw (http://127.0.0.1:1/index.html:10:5)'}), filename:'http://127.0.0.1:1/index.html', lineno:10}))`);
  await sleep(600);
  const errbar = await text('#errbar');
  ok('화면에서 오류가 나면 위쪽에 알린다', await ev(`!document.querySelector('#errbar').hidden`) && errbar.includes('오류가 났습니다 (1건)') && errbar.includes('기록에 남겼습니다'), errbar);
  const errlog = path.join(ws, 'atlas-errors.jsonl');
  const logged = fs.existsSync(errlog) ? fs.readFileSync(errlog, 'utf8').trim().split('\n').map(l => JSON.parse(l)) : [];
  ok('로컬 서버가 그 오류를 작업 공간의 기록에 남긴다', logged.length === 1 && logged[0].kind === 'viewer' && logged[0].type === 'TypeError' && logged[0].stack.includes('index.html:10:5') && !logged[0].stack.includes('127.0.0.1'), JSON.stringify(logged).slice(0, 300));
  const report = atlas('report');
  ok('보고서에 오류가 나오고, 분석 대상의 이름은 가려진다', report.includes('최근 오류 1건') && report.includes('화면') && report.includes('TypeError') && report.includes('index.html:10:5')
     && !/order-service|OrderController|booking|backoffice|mobile|api\.booking/.test(report) && /시스템 1 \(/.test(report), report.slice(0, 900));
  await tap('#errbar [data-err="close"]'); await sleep(200);
  ok('알림은 닫을 수 있다', await ev(`document.querySelector('#errbar').hidden`));

  // 7g) 인스턴스별로 보기: 한 서버에 묶은 주소마다 붙는 쪽과 받은 요청을 나누고, 주소 하나만 골라 본다 (7c 에서 적어 둔 예약 웹서버의 운영 · 개발 주소를 쓴다)
  const blog = n => path.join(REPO, 'fixtures', 'booking', 'logs', n);
  atlas('ingest', blog('access-prod.jsonl'), blog('access-dev.txt'), '--instance', 'access-dev*=10.9.0.5:8443');
  await ev('__T.checkRuntime()'); await sleep(400);
  ok('받은 주소가 적힌 기록을 읽으면 요약에 인스턴스별 보기가 나온다', (await text('#rtbox')).includes('인스턴스별로 보기 2곳'), await text('#rtbox'));
  await tap('#rtbox [data-act="inst"]'); await sleep(500);
  const ip = await text('#trace');
  ok('주소마다 코드에 적은 곳과 받은 요청이 나뉘어 나온다', ['인스턴스별로 보기', '예약 웹서버', 'api.booking.example', '10.9.0.5:8443', '요청 10', '요청 4', '코드에 적은 곳'].every(w => ip.includes(w)) && !ip.includes('log-secret'), ip.slice(0, 600));
  const irow = key => ev(`(__T.instRows().find(r => r.key === ${JSON.stringify(key)}) || {}).i`);
  const prodI = await irow('api.booking.example'), devI = await irow('10.9.0.5:8443');
  const said = await ev(`[__T.instRows()[${prodI}].said, __T.instRows()[${devI}].said]`);
  ok('운영 주소에는 그 주소를 코드에 적은 앱이 붙고, 코드에 없는 주소에는 붙지 않는다', said[0].includes('booking_app') && said[1].length === 0, JSON.stringify(said));
  const lensOf = () => ev(`(() => { const T = __T, f = T.focus; return {narrow:T.state.inst.narrow, matched:T.RT.matched, sys:f ? [...new Set([...f.units].map(i => T.UNITS[i].sys))] : [],
    app:T.EDGES.filter(e => e.g === 'http' && T.UNITS[e.s].sys === 'booking_app').reduce((a,e) => a + (e.rt ? e.rt.n : 0), 0)}; })()`);
  await tap(`#trace [data-inst="${prodI}"]`); await sleep(900);
  const lens = await lensOf();
  ok('주소를 고르면 실측이 그 주소가 받은 것만으로 좁혀지고, 그 주소에 붙는 쪽만 강조된다', lens.narrow && lens.matched === 10 && lens.sys.includes('booking_app') && lens.sys.includes('booking-server') && lens.app === 6
     && (await text('#rtbox')).includes('api.booking.example 만 보는 중'), JSON.stringify(lens));
  await snap('11a-instance-prod');
  await tap(`#trace [data-inst="${devI}"]`); await sleep(900);
  const lens2 = await lensOf();
  ok('다른 주소를 고르면 그 주소의 것으로 바뀐다 (운영 주소로만 붙는 앱은 빠진다)', lens2.matched === 4 && !lens2.sys.includes('booking_app') && lens2.app === 0 && (await text('#trace')).includes('코드에 적은 시스템은 찾지 못했습니다'), JSON.stringify(lens2));
  await snap('11b-instance-dev');
  await tap('#trace .xrow[data-u]'); await sleep(700);
  ok('고른 주소에서 비정상이 나온 API 로 바로 간다', await ev(`(() => { const s = __T.state.sel; return !!s && s.m != null && __T.UNITS[s.u].m[s.m].route === 'POST /api/bookings'; })()`) && (await text('#insp')).includes('500'), (await text('#insp')).slice(0, 200));
  await tap('#rtbox [data-act="inst-all"]'); await sleep(600);
  ok('전체 보기를 누르면 좁힌 것이 풀린다', await ev(`!!__T.state.inst && !__T.state.inst.row && __T.RT.matched === 14`) && !(await text('#rtbox')).includes('만 보는 중'), await text('#rtbox'));
  await tap('#rtbox [data-act="rt-list"]'); await sleep(400); await tap('#trace .step[data-u]'); await sleep(600);
  ok('API 설명에 받은 주소별 응답이 나온다', (t => t.includes('받은 주소') && t.includes('10.9.0.5:8443') && t.includes('api.booking.example'))(await text('#insp')), (await text('#insp')).slice(0, 500));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  ok('닫으면 인스턴스별 보기가 끝난다', await ev(`!__T.state.inst && !__T.focus && __T.RT.matched === 14`));
  await tap('#level .lvnav'); await sleep(300);
  await tap('#trace [data-act="inst"]'); await sleep(400);
  ok('설정 메뉴에서도 인스턴스별 보기로 들어간다', await ev(`!!__T.state.inst && !__T.state.nav`) && (await text('#trace')).includes('예약 웹서버'), (await text('#trace')).slice(0, 200));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  atlas('ingest', '--clear'); await ev('__T.checkRuntime()'); await sleep(300);

  // 7h) 운영: 기록 파일을 화면에서 골라 읽히고, 오류를 종류별로 나눠 보고, 담당자에게 넘길 전달용 글을 만든다
  await tap('#level .lvnav'); await sleep(300); await tap('#trace [data-act="cfg"]'); await sleep(600);
  ok('설정 패널에 기록 파일을 고르는 칸과 보낸 쪽 · 받은 주소가 있다', await ev(`!!document.querySelector('#log-file') && document.querySelectorAll('#log-from option').length > 3 && document.querySelectorAll('#log-inst-list option').length >= 2`));
  const dom = await send('DOM.getDocument'), fileNode = await send('DOM.querySelector', {nodeId:dom.result.root.nodeId, selector:'#log-file'});
  await send('DOM.setFileInputFiles', {nodeId:fileNode.result.nodeId, files:[blog('access-prod.jsonl')]});
  await tap('#cfg [data-c="ingest"]');
  let up = false; for (let i = 0; i < 60 && !up; i++){ await sleep(250); await ev('__T.checkRuntime()'); up = await ev(`!!__T.RT && __T.RT.source === 'access-prod.jsonl'`); }
  ok('고른 파일을 읽어 지도에 얹고, 받은 파일은 남기지 않는다', up && await ev(`__T.RT.matched === 10`) && !fs.readdirSync(path.join(ws, 'atlas-store')).some(n => n.startsWith('upload-')), (await text('#cfg')).slice(0, 300));
  await tap('#cfg [data-c="close"]'); await sleep(300);
  ok('요약에 오류가 종류별로 나온다', (await text('#rtbox')).includes('서버 오류 1 · 요청 오류 1'), await text('#rtbox'));
  await tap('#rtbox [data-act="rt-list"]'); await sleep(500);
  const board = await text('#trace');
  ok('오류 현황은 API 마다 한 줄이고, 서버 오류가 요청 오류보다 먼저 나온다', await ev(`__T.state.hits.list.length === 2`) && board.indexOf('서버 오류') >= 0 && board.indexOf('서버 오류') < board.indexOf('요청 오류')
     && board.includes('DELETE /api/bookings/{booking_id} → 500×1') && board.includes('GET /api/bookings/{booking_id} → 404×1'), board.slice(0, 600));
  await snap('12a-error-board');
  await tap('#trace .step[data-u]'); await sleep(600);
  await tap('#insp [data-act="handoff"]'); await sleep(300);
  const note = await ev(`(document.querySelector('#insp pre.copyable') || {}).textContent || ''`);
  ok('전달용 글에 무엇이 · 어디서 · 누가 · 어느 주소인지가 담긴다', note.startsWith('[오류 전달] DELETE /api/bookings/{booking_id}') && note.includes('booking-server/app/routes.py:') && note.includes('서버 오류 1')
     && note.includes('받은 주소: api.booking.example') && note.includes('이 API 를 부르는 곳(코드)') && note.includes('요청 · 응답의 내용은 들어 있지 않습니다') && !/log-secret|Mozilla|10\.0\.0\./.test(note), note);
  await snap('12b-handoff');
  await tap('#trace [data-act="handoff-all"]'); await sleep(300);
  const allNote = await ev(`(document.querySelector('#trace pre.copyable') || {}).textContent || ''`);
  ok('전체 오류를 종류별로 묶은 한 글로 만든다', allNote.startsWith('[오류 현황] access-prod.jsonl') && allNote.includes('■ 서버 오류') && allNote.indexOf('■ 서버 오류') < allNote.indexOf('■ 요청 오류') && allNote.includes('오류 2건'), allNote.slice(0, 400));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  atlas('ingest', '--clear'); await ev('__T.checkRuntime()'); await sleep(300);
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }

  // 7i) 추이: 읽을 때마다 시간대별로 쌓아, 언제부터 오류가 났는지와 평소와 달라졌는지를 본다
  //   첫날: 요청은 정상, 조회 404 는 늘 나고, 취소 500 은 오전에만 났다. 둘째 날: 11시부터 예약 등록이 500 을 낸다(그 전에는 정상).
  ok('지도에 얹은 실측을 지워도 그동안 쌓인 추이는 남는다', (t => t.includes('지도에 얹은 실측 응답 없음') && t.includes('추이 보기'))(await text('#rtbox')), await text('#rtbox'));
  await tap('#level .lvnav'); await sleep(300); await tap('#trace [data-act="cfg"]'); await sleep(600);
  await ev('window.confirm = () => true');
  await tap('#cfg [data-c="trend-clear"]'); await sleep(900);
  ok('설정 패널에서 쌓아 둔 추이를 지운다', await ev(`!__T.TREND && document.querySelector('#rtbox').hidden && !document.querySelector('#cfg [data-c="trend-clear"]')`) && !fs.existsSync(path.join(ws, 'atlas-trend.json')), await text('#rtbox'));
  await tap('#cfg [data-c="close"]'); await sleep(300);
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }
  const kst = (...a) => execFileSync(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, ...a], {encoding:'utf8', env:{...process.env, TZ:'Asia/Seoul'}});
  const tline = (day, hh, mm, req, code) => `192.0.2.9 - - [${day}/2026:${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}:00 +0900] "${req} HTTP/1.1" ${code} 120 "-" "Mozilla/5.0 (Macintosh) Chrome/130.0 Safari/537.36"`;
  const day1 = [], day2 = [];
  for (let hh = 8; hh < 20; hh++){ for (let mm = 0; mm < 60; mm += 10) day1.push(tline('29/Nov', hh, mm, 'GET /api/bookings', 200)); day1.push(tline('29/Nov', hh, 5, 'GET /api/bookings/31', 404), tline('29/Nov', hh, 7, 'POST /api/bookings', 201)); if (hh < 12) day1.push(tline('29/Nov', hh, 9, 'DELETE /api/bookings/3', 500)); }
  for (let hh = 8; hh < 15; hh++){ for (let mm = 0; mm < 60; mm += 10) day2.push(tline('30/Nov', hh, mm, 'GET /api/bookings', 200)); day2.push(tline('30/Nov', hh, 5, 'GET /api/bookings/31', 404), tline('30/Nov', hh, 9, 'DELETE /api/bookings/3', 200)); for (const mm of [7, 27, 47]) day2.push(tline('30/Nov', hh, mm, 'POST /api/bookings', hh >= 11 ? 500 : 201)); }
  const tlog = path.join(tmp, 'trend'); fs.mkdirSync(tlog);
  fs.writeFileSync(path.join(tlog, 'day1.log'), day1.join('\n') + '\n'); fs.writeFileSync(path.join(tlog, 'day2.log'), day2.join('\n') + '\n');
  kst('ingest', path.join(tlog, 'day1.log')); kst('ingest', path.join(tlog, 'day2.log'));
  await ev('__T.checkRuntime()'); await sleep(500);
  const rb = await text('#rtbox');
  ok('요약에 쌓인 기간과 새로 생긴 오류가 나온다 (지도에 얹은 것은 마지막에 읽은 기록)', rb.includes('day2.log') && rb.includes('추이 · 11/29 08시 ~ 11/30 14시') && rb.includes('새로 생긴 오류 1곳') && await ev('__T.RT.matched === 77'), rb);
  await tap('#rtbox [data-act="trend"]'); await sleep(600);
  const tp = await text('#trace');
  ok('추이를 열면 시간별 차트와 범례, 달라진 곳이 나온다', await ev(`document.querySelectorAll('#trace .tchart .tb').length === 19 && document.querySelectorAll('#trace .tlegend span').length === 4 && __T.state.trend.g === 'h'`)
     && ['언제부터 달라졌나', '새로 생긴 오류 1곳', '응답 없음', '서버 오류', '요청 오류', '달라진 곳', '쌓은 기록 2개'].every(w => tp.includes(w)), tp.slice(0, 400));
  ok('새로 생긴 오류가 맨 위에, 언제부터인지와 그 전의 정상 요청 수와 함께 나온다', tp.indexOf('새로 생김') >= 0 && tp.indexOf('새로 생김') < tp.indexOf('평소 수준') && tp.indexOf('평소 수준') < tp.indexOf('멎음')
     && tp.includes('POST /api/bookings · 서버 오류 · 11/30 11시부터 · 최근 12/26건 · 그 전 요청 21건 정상'), tp.slice(0, 900));
  ok('늘 나던 오류는 평소 수준으로, 그친 오류는 멎음으로 가린다', tp.includes('GET /api/bookings/{booking_id} · 요청 오류 · 최근 12/12건 · 그 전 7/7건') && tp.includes('DELETE /api/bookings/{booking_id} · 서버 오류 · 마지막 11/29 11시 · 최근 요청 7건 정상'), tp.slice(0, 1400));
  ok('지도에서는 달라진 곳이 강조된다', await ev(`(() => { const f = __T.focus; return !!f && f.units.size === 1 && __T.UNITS[[...f.units][0]].m.some(m => m.route === 'POST /api/bookings'); })()`));
  await snap('13a-trend-hours');
  const bar = await at('#trace .tb[data-tb="44"]');
  await mouse('mouseMoved', bar[0], bar[1]); await sleep(250);
  const tipText = await ev(`(() => { const e = document.querySelector('#trace .ttip'); return e && !e.hidden ? e.innerText.replace(/\\s+/g, ' ') : ''; })()`);
  ok('막대에 올리면 그 시각의 요청과 종류별 오류가 모두 나온다', tipText.startsWith('11/30 11시') && /요청\s*11/.test(tipText) && /서버 오류\s*3/.test(tipText) && /요청 오류\s*1/.test(tipText) && /응답 없음\s*0/.test(tipText), tipText);
  await click(bar[0], bar[1]); await sleep(500);
  const picked = await text('#trace');
  ok('막대를 고르면 그 시각에 오류가 난 곳만 나오고 지도에서 강조된다', picked.includes('11/30 11시 에 오류가 난 곳') && picked.includes('POST /api/bookings · 서버 오류 3 · 요청 3건') && picked.includes('GET /api/bookings/{booking_id} · 요청 오류 1 · 요청 1건')
     && await ev(`__T.state.trend.pick === 44 && !!__T.focus && __T.focus.units.size >= 1`), picked.slice(0, 500));
  await snap('13b-trend-picked');
  await tap('#trace [data-act="trend-unpick"]'); await sleep(300);
  await tap('#trace [data-act="trend-d"]'); await sleep(400);
  await ev(`document.querySelector('#trace details.tview').open = true`);
  const days = await ev(`[...document.querySelectorAll('#trace .ttable tbody tr')].map(r => [...r.children].map(c => c.textContent).join(' '))`);
  ok('일별로 바꾸면 날마다 한 막대가 되고, 같은 값을 표로도 볼 수 있다', await ev(`document.querySelectorAll('#trace .tchart .tb').length === 2 && __T.state.trend.pick == null`) && JSON.stringify(days) === JSON.stringify(['11/29 100 0 4 12', '11/30 77 0 12 7']), JSON.stringify(days));
  await snap('13c-trend-days');
  await ev(`document.querySelector('#trace .side-body').scrollTop = 150`); await snap('13d-trend-list');
  await tap('#trace .step[data-u]'); await sleep(600);
  const ti = await text('#insp');
  ok('달라진 곳을 고르면 그 API 설명에 추이가 나온다', await ev(`(() => { const s = __T.state.sel; return !!s && s.m != null && __T.UNITS[s.u].m[s.m].route === 'POST /api/bookings'; })()`) && ti.includes('추이') && ti.includes('새로 생김') && ti.includes('11/30 11시부터')
     && await ev(`!!document.querySelector('#insp svg.spark')`), ti.slice(0, 500));
  await ev(`(() => { const h = [...document.querySelectorAll('#insp h3')].find(e => e.textContent.startsWith('추이')); if (h) h.scrollIntoView({block:'center'}); })()`); await snap('13e-trend-inspector');
  await tap('#insp [data-act="handoff"]'); await sleep(300);
  const tnote = await ev(`(document.querySelector('#insp pre.copyable') || {}).textContent || ''`);
  ok('전달용 글에 언제부터인지가 들어간다', tnote.includes('추이 (쌓아 둔 기록 11/29 08시 ~ 11/30 14시') && tnote.includes('서버 오류 · 새로 생김 · 11/30 11시부터') && !/192\.0\.2\.|Mozilla/.test(tnote), tnote);
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  ok('닫으면 추이 보기가 끝나고 요약에 다시 들어가는 단추가 나온다', await ev(`!__T.state.trend && !__T.focus`) && (await text('#rtbox')).includes('추이 보기'));
  await tap('#rtbox [data-act="rt-list"]'); await sleep(500);
  ok('오류 현황의 줄마다 언제부터인지가 붙는다', (t => t.includes('추이 서버 오류 새로 생김(11/30 11시부터)') && t.includes('추이 요청 오류 평소 수준(11/29 08시부터)'))(await text('#trace')), (await text('#trace')).slice(0, 600));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  // 7j) 최근 변경: 새로 생긴 오류 옆에, 그 무렵 그 요청이 거치는 코드를 건드린 커밋이 붙는다
  //   커밋 목록은 지어낸 것을 작업 공간에 적어 넣는다(분석이 git 에서 모으는 꼴은 link_check 가 본다). 예약 등록이 11/30 11시부터 실패한다(7i).
  const sec = s => Math.floor(Date.parse(s) / 1000), chFile = path.join(ws, 'atlas-changes.json');
  const chDoc = (when, made) => ({generated:made, days:30, tz:'+0900', sources:{booking:{git:true, commits:3}},
    commits:[{t:sec(when), h:'a1b2c3d', s:'예약 등록: 금액 검증 변경', src:'booking', sys:['booking-server'], n:1},
             {t:sec('2026-11-27T15:00:00+09:00'), h:'d4e5f6a', s:'웹: 목록 화면 문구', src:'booking', sys:['booking-web'], n:2},
             {t:sec('2026-11-20T09:00:00+09:00'), h:'0a1b2c3', s:'예약 서버: 로그 정리', src:'booking', sys:['booking-server'], n:1}].sort((a, b) => b.t - a.t).map(c => c),
    files:{}});
  const putChanges = async (when, made) => { const d = chDoc(when, made), at = s => d.commits.findIndex(c => c.s === s);
    d.files = {booking:{'booking-server/app/routes.py':[at('예약 등록: 금액 검증 변경'), at('예약 서버: 로그 정리')].sort((a, b) => a - b), 'booking-web/src/api.ts':[at('웹: 목록 화면 문구')]}};
    fs.writeFileSync(chFile, JSON.stringify(d)); await ev('__T.checkChanges()'); await sleep(300); };
  await putChanges('2026-11-30T10:20:00+09:00', '2026-12-01T09:00:00');
  ok('커밋 목록을 읽어, 커밋이 건드린 파일의 유닛에 붙인다', await ev(`!!__T.CHG && __T.CHG.commits.length === 3 && __T.CHG.byUnit.size === 2`), await ev(`JSON.stringify(__T.CHG && [__T.CHG.commits.length, __T.CHG.byUnit.size])`));
  await tap('#rtbox [data-act="trend"]'); await sleep(600);
  const np = await text('#trace');
  ok('새로 생긴 오류에 그 무렵 바뀐 코드가 붙는다 (처음 나타나기 앞 48시간의 커밋)', np.includes('그 무렵 바뀐 코드 1건 · 11/30 10:20 예약 등록: 금액 검증 변경'), np.slice(0, 900));
  ok('늘 나던 오류와 멎은 오류에는 붙이지 않는다', (np.match(/그 무렵 바뀐 코드/g) || []).length === 1 && !np.includes('바뀌지 않았습니다'), np.slice(0, 1400));
  await snap('14a-changes-trend');
  await tap('#trace .step[data-u]'); await sleep(600);
  const ci = await text('#insp');
  ok('API 설명에 그 요청이 거치는 코드의 최근 변경이 나온다 (부르는 쪽의 커밋은 빼고)', ci.includes('거치는 코드의 최근 변경') && ci.includes('예약 등록: 금액 검증 변경') && ci.includes('예약 서버: 로그 정리') && !ci.includes('웹: 목록 화면 문구')
     && ci.includes('배포된 시각은 아닙니다'), ci.slice(0, 900));
  ok('유닛 설명에도 그 파일의 최근 변경이 나온다', await ev(`[...document.querySelectorAll('#insp h3')].some(h => /^최근 변경/.test(h.textContent) && /커밋 2건/.test(h.textContent))`), ci.slice(0, 400));
  await ev(`(() => { const h = [...document.querySelectorAll('#insp h3')].find(e => e.textContent.startsWith('거치는 코드')); if (h) h.scrollIntoView({block:'center'}); })()`); await snap('14b-changes-inspector');
  await tap('#insp [data-act="handoff"]'); await sleep(300);
  const cn = await ev(`(document.querySelector('#insp pre.copyable') || {}).textContent || ''`);
  ok('전달용 글에 그 무렵 바뀐 코드가 들어간다', cn.includes('그 무렵 바뀐 코드 (오류가 처음 나타나기 앞 48시간') && cn.includes('11/30 10:20  a1b2c3d  예약 등록: 금액 검증 변경') && !cn.includes('로그 정리'), cn);
  const card = await ev(`(() => { const u = __T.UNITS.find(u => u.sys === 'booking-server' && u.m.some(m => m.route === 'POST /api/bookings')); return __T.unitCard(u, 40, []); })()`);
  ok('AI 에 보내는 구조 정보에 언제부터인지가 들어가고, 커밋의 제목은 들어가지 않는다', card.includes('추이: 서버 오류 · 새로 생김 · 11/30 11시부터') && !card.includes('금액 검증') && !card.includes('a1b2c3d'), card);
  await putChanges('2026-11-25T10:20:00+09:00', '2026-12-01T09:00:00');
  ok('그 무렵의 커밋이 없으면 코드는 바뀌지 않았다고 알린다', (await text('#trace')).includes('그 앞 48시간 동안 이 길의 코드는 바뀌지 않았습니다(커밋 기준)'), (await text('#trace')).slice(0, 900));
  await putChanges('2026-11-25T10:20:00+09:00', '2026-11-30T09:00:00');
  ok('마지막 분석이 그 오류보다 앞이면 바뀌지 않았다고 하지 않고 모른다고 알린다', (t => t.includes('마지막 분석이 이 오류보다 앞이라') && !t.includes('바뀌지 않았습니다'))(await text('#trace')), (await text('#trace')).slice(0, 900));
  fs.rmSync(chFile); await ev('__T.checkChanges()'); await sleep(300);
  ok('커밋 목록이 없으면 붙이지 않는다', await ev('!__T.CHG') && !(await text('#trace')).includes('그 무렵') && !(await text('#insp')).includes('최근 변경'));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  kst('ingest', '--clear'); kst('ingest', '--clear-trend'); await ev('__T.checkRuntime()'); await sleep(300);
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }

  // 7k) 요청·응답 값: --values 로 읽은 기록에서, 비정상 응답의 실제 요청과 응답을 그 API 의 설명에서 본다 (지어낸 HAR 을 쓴다)
  const har = path.join(REPO, 'fixtures', 'shop', 'logs', 'capture-mobile.har');
  const pickApi = async () => { await tap('#rtbox [data-act="rt-list"]'); await sleep(500); await ev(`[...document.querySelectorAll('#trace .step[data-u]')].find(b => b.innerText.includes('POST /api/orders')).click()`); await sleep(600); };
  atlas('ingest', har, '--from', 'mobile'); await ev('__T.checkRuntime()'); await sleep(400);
  await pickApi();
  ok('옵션 없이 읽으면 값은 없고, 켜는 방법을 알려 준다', !fs.existsSync(path.join(ws, 'atlas-values.json')) && await ev(`!document.querySelector('#insp .val') && !document.querySelector('#trace .val') && document.querySelector('#insp').innerText.includes('--values') && document.querySelector('#valhint').innerText.includes('--values')`), (await text('#insp')).slice(0, 300));
  atlas('ingest', har, '--from', 'mobile', '--values'); await ev('__T.checkRuntime()'); await sleep(500);
  ok('--values 로 읽으면 그 API 의 비정상 응답이 새것부터 한 줄씩 나온다', await ev(`(() => { const v = [...document.querySelectorAll('#insp .val summary')].map(s => s.innerText); return v.length === 2 && v[0].includes('응답 없음') && v[1].includes('500') && v.every(t => t.includes('POST /api/orders')); })()`), await text('#insp .vals'));
  ok('오류 현황에서 API 줄 바로 아래에 그 API 의 비정상 응답이 한 줄씩 나오고, 요약의 단추가 건수를 알린다', await ev(`document.querySelectorAll('#trace .vals.in-list .val').length === 3`) && (await text('#rtbox')).includes('요청·응답 값 3건') && (await text('#valhint')).includes('누르면'),
     (await text('#rtbox')) + ' / ' + (await text('#valhint')));
  await ev(`[...document.querySelectorAll('#trace .val summary')].find(x => x.innerText.includes('/api/orders/9999')).click()`); await sleep(300);
  ok('오류 현황에서 줄을 누르면 그 자리에서 요청과 응답이 펴진다', (await text('#trace .val[open]')).includes('GET /api/orders/9999') && (await text('#trace .val[open]')).includes('not found'), await text('#trace .val[open]'));
  await snap('15a-values-in-list');
  await tap('#insp .val:nth-of-type(2) summary'); await sleep(300);
  const opened = await text('#insp .val[open]');
  ok('펴면 실제 요청과 응답이 보인다', opened.includes('"sku": "SKU-010"') && opened.includes('reserve failed') && opened.includes('응답 500'), opened);
  await snap('15b-values-in-inspector');
  atlas('ingest', har, '--from', 'mobile', '--values'); await ev('__T.checkRuntime()'); await sleep(500);
  ok('실측을 다시 읽어도 펴 둔 값은 접히지 않는다', await ev(`document.querySelectorAll('#insp .val[open]').length === 1`));
  ok('값은 정적 파일로 내주지 않고, 토큰이 없는 요청에도 내주지 않는다', await ev(`fetch('atlas-values.json').then(r => r.status)`) === 404 && await ev(`fetch('api/values', {method:'POST', body:'{}'}).then(r => r.status)`) === 403);
  await tap('#insp [data-act="handoff"]'); await sleep(300);
  const valNote = await ev(`(document.querySelector('#insp pre.copyable') || {}).textContent || ''`);
  ok('전달용 글과 그 복사 단추에는 값이 들어가지 않는다', valNote.startsWith('[오류 전달] POST /api/orders') && !/SKU-010|reserve failed/.test(valNote), valNote.slice(0, 200));
  atlas('ingest', har, '--from', 'mobile'); await ev('__T.checkRuntime()'); await sleep(500);
  ok('옵션 없이 다시 읽으면 남겨 둔 값이 지워지고 화면에서도 사라진다', !fs.existsSync(path.join(ws, 'atlas-values.json')) && await ev(`!document.querySelector('#insp .val') && __T.VALS === null`));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  atlas('ingest', '--clear'); atlas('ingest', '--clear-trend'); await ev('__T.checkRuntime()'); await sleep(300);
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }

  // 7l) 실시간: 설정 파일에 적어 둔 명령을 화면에서 켜고 끈다. 화면은 무엇이 도는지 보여 주기만 하고 명령을 고치지 못한다
  const liveCfg = JSON.parse(fs.readFileSync(cfg, 'utf8'));
  liveCfg.runtime = Object.assign(liveCfg.runtime || {}, {live:[{name:'쇼핑 서버', command:`cat '${path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt')}'; sleep 600`}]});
  fs.writeFileSync(cfg, JSON.stringify(liveCfg, null, 2));
  await tap('#level .lvnav'); await sleep(300); await tap('#trace [data-act="cfg"]'); await sleep(500);
  const l0 = await text('#live-sec');
  ok('실시간: 설정에 적은 명령이 보이고 켜는 단추가 있다', l0.includes('쇼핑 서버') && l0.includes('access-nginx.txt') && l0.includes('실시간 켜기') && await ev(`!document.querySelector('#live-sec input, #live-sec textarea')`), l0);
  await ev(`document.querySelector('#live-sec [data-c="live"]').click()`);
  ok('실시간: 켜면 지도에 얹히고 요약에 받는 중이라고 나온다', await ready(`document.querySelector('#rtbox').innerText.includes('실시간 · 쇼핑 서버 받는 중')`, 25000), await text('#rtbox'));
  ok('실시간: 켜져 있는 동안 패널에 상태와 끄는 단추가 나온다', await ready(`/켜져 있음/.test(document.querySelector('#live-sec').innerText) && /실시간 끄기/.test(document.querySelector('#live-sec').innerText)`, 8000), await text('#live-sec'));
  await snap('16-live');
  await ev(`document.querySelector('#live-sec [data-c="live"]').click()`);
  ok('실시간: 끄면 꺼졌다고 나오고 마지막으로 받은 내용은 남는다', await ready(`document.querySelector('#rtbox').innerText.includes('실시간 꺼짐') && /요청 [0-9]/.test(document.querySelector('#rtbox').innerText)`, 25000) && (await text('#live-sec')).includes('실시간 켜기'), await text('#rtbox'));
  await ev(`document.querySelector('#cfg [data-c="close"]').click()`); await sleep(300);
  atlas('ingest', '--clear'); atlas('ingest', '--clear-trend'); await ev('__T.checkRuntime()'); await sleep(300);
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }

  // 7m) 앱 로그: 접속 로그 없이, 앱 로그의 스택 추적과 클래스 이름으로 오류가 남은 자리를 지도에 얹는다
  const appLog = path.join(tmp, 'service.log');
  fs.writeFileSync(appLog, ['2026-12-01T10:00:01.200+09:00 ERROR 71 --- [order-service] [nio-8080-exec-1] c.shop.order.OrderController             : 주문 실패 ui-secret-9',
    'com.shop.order.OrderFailedException: payment failed', '\tat com.shop.order.OrderService.place(OrderService.java:26)', 'Caused by: java.net.SocketTimeoutException: Read timed out',
    '\tat com.shop.order.PaymentClient.requestPayment(PaymentClient.java:12)', '2026-12-01T10:00:03.400+09:00  WARN 71 --- [order-service] [nio-8080-exec-3] c.shop.order.InventoryClient             : 재고 응답이 늦습니다'].join('\n') + '\n');
  atlas('ingest', appLog, '--applog'); await ev('__T.checkRuntime()'); await sleep(500);
  const lg0 = await text('#rtbox');
  ok('앱 로그: 접속 로그의 실측이 없어도 요약에 오류와 경고의 건수가 나온다', lg0.includes('앱 로그 · service.log') && lg0.includes('오류 1건') && lg0.includes('경고 1건') && lg0.includes('2곳') && lg0.includes('앱 로그 오류 위치 보기'), lg0);
  await ev(`document.querySelector('#rtbox [data-act="lg-list"]').click()`); await sleep(600);
  const lg1 = await text('#trace');
  ok('앱 로그: 오류가 남은 유닛과 메서드, 예외의 종류와 줄 번호가 목록에 나온다', lg1.includes('PaymentClient.requestPayment') && lg1.includes('SocketTimeoutException×1') && lg1.includes('줄 12') && lg1.includes('InventoryClient') && !lg1.includes('ui-secret-9'), lg1.slice(0, 500));
  await snap('17-applog');
  await ev(`document.querySelector('#trace .step[data-um]').click()`); await sleep(600);
  const lg2 = await text('#insp');
  ok('앱 로그: 메서드를 고르면 설명에 앱 로그의 오류가 붙는다', await ev(`__T.state.sel && __T.UNITS[__T.state.sel.u].name === 'PaymentClient'`) && lg2.includes('앱 로그') && lg2.includes('SocketTimeoutException×1') && lg2.includes('메시지는 읽지 않습니다'), lg2.slice(0, 600));
  await ev(`document.querySelector('#insp [data-act="handoff"]').click()`); await sleep(300);
  const lgNote = await ev(`(document.querySelector('#insp pre.copyable') || {}).textContent || ''`);
  ok('앱 로그: 전달용 글에 앱 로그의 오류가 들어간다 (API 가 아닌 메서드도 글을 만든다)', lgNote.includes('PaymentClient.requestPayment') && lgNote.includes('앱 로그: service.log') && lgNote.includes('SocketTimeoutException×1') && !lgNote.includes('접속 기록은 없습니다'), lgNote.slice(0, 400));
  await ev(`document.querySelector('#trace [data-act="clear"]').click()`); await sleep(300);
  atlas('ingest', '--clear'); await ev('__T.checkRuntime()'); await sleep(400);
  ok('앱 로그: 지우면 화면에서도 사라진다', !(await text('#rtbox')).includes('앱 로그') && await ev(`__T.UNITS.every(u => !u.lg)`), await text('#rtbox'));
  if (await ev('__T.state.nav')){ await tap('#level .lvnav'); await sleep(300); }

  // 7n) 편집기로 열기: 유닛과 메서드를 이 컴퓨터의 편집기로 연다. 편집기가 실제로 뜨지 않게, 서버로 가는 요청만 화면에서 가로채 본다
  await ev(`(() => { const f = window.fetch; window.__opens = []; window.__openFail = '';
    window.fetch = (u, o) => String(u) !== 'api/open' ? f(u, o) : (window.__opens.push({body:JSON.parse(o.body), token:o.headers['X-Atlas-Token']}),
      Promise.resolve(new Response(JSON.stringify(window.__openFail ? {error:window.__openFail} : {editor:'시험 편집기', line:JSON.parse(o.body).line || 0, file:'x', project:'order-service', copy:false}), {status:window.__openFail ? 400 : 200}))); })()`);
  const pc = await ev(`(() => { const u = __T.UNITS.find(u => u.id === 'order-service:PaymentClient'), mi = u.m.findIndex(m => m.n === 'requestPayment'); return {i:u.i, id:u.id, line:u.line, mi, ml:u.m[mi].l, file:u.file.split('/').pop()}; })()`);
  await ev(`__T.selectUnit(${pc.i})`); await sleep(400);
  ok('편집기로 열기: 유닛의 파일 경로 옆에 여는 버튼이 나온다', await ev(`!!document.querySelector('#insp .path [data-act="open-src"]')`) && (await text('#insp .path')).includes('편집기로 열기'), await text('#insp .path'));
  await tap('#insp .path [data-act="open-src"]'); await sleep(400);
  const op1 = await ev('window.__opens[0]'), fl1 = await text('#walk');
  ok('편집기로 열기: 누르면 유닛의 이름과 시작 줄만 보내고, 무엇으로 어느 프로젝트와 함께 열었는지 알려 준다', op1 && JSON.stringify(op1.body) === JSON.stringify({id:pc.id, line:pc.line}) && op1.token === await ev('__T.API.token') && fl1.includes('시험 편집기') && fl1.includes('order-service 프로젝트') && fl1.includes(`${pc.file}:${pc.line}`), JSON.stringify(op1) + fl1);
  await ev(`__T.selectUnit(${pc.i}, ${pc.mi})`); await sleep(400);
  await tap('#insp .mdetail [data-act="open-src"]'); await sleep(400);
  const op2 = await ev('window.__opens[1]');
  ok('편집기로 열기: 메서드를 펼치면 그 메서드의 줄에서 여는 버튼이 나온다', op2 && op2.body.id === pc.id && op2.body.line === pc.ml && pc.ml > pc.line && (await text('#insp .mdetail [data-act="open-src"]')).includes('L' + pc.ml), JSON.stringify(op2));
  await ev(`window.__openFail = '파일을 찾지 못했습니다: 시험'`); await tap('#insp .path [data-act="open-src"]'); await sleep(400);
  ok('편집기로 열기: 열지 못하면 까닭을 알려 준다', (await text('#walk')).includes('파일을 찾지 못했습니다: 시험'), await text('#walk'));
  await ev(`__T.API.ok = false; __T.selectUnit(${pc.i}, ${pc.mi})`); await sleep(400);
  ok('편집기로 열기: 로컬 서버 없이 연 화면(공유용 사이트)에는 버튼이 없다', !(await ev(`!!document.querySelector('#insp [data-act="open-src"]')`)) && (await text('#insp .path')).includes(pc.file));
  await ev(`__T.API.ok = true; __T.state.sel = null`); await ev(`document.querySelector('#insp [data-act="close-insp"]') && document.querySelector('#insp [data-act="close-insp"]').click()`); await sleep(300);

  // 7o) 설명 패널의 배치와 글 다듬기
  //     긴 시그니처 · 긴 셀렉터 · 긴 주소 · 긴 컬럼 이름이 패널을 밀어 넓히지 않고, 이름은 구분자에서 줄이 바뀐다.
  //     화면에 올라온 메서드 하나를 지어낸 긴 이름으로 바꿔 놓고 본다(Objective-C 셀렉터 꼴, 밑줄로 이은 테이블 · 컬럼, 같은 코드를 여러 줄에서 내려주는 메서드).
  await ev(`(() => { const u = __T.UNITS[${pc.i}], m = u.m[${pc.mi}]; window.__keep = {n:m.n, s:m.s, d:m.d, st:m.st, send:m.send, sql:m.sql, ui:m.ui};
    m.n = 'requestParcelPickup:LOCKERCODE:PICKUPDATE:LATITUDE:LONGITUDE:COMPLETION:';
    m.s = '- (void)requestParcelPickup:(NSString*)memberCode LOCKERCODE:(NSString*)lockerCode PICKUPDATE:(NSString*)pickupDate LATITUDE:(NSString*)latitude LONGITUDE:(NSString*)longitude COMPLETION:(void (^)(NSDictionary *result, NSError *error))completion';
    m.d = 'http://‹IP›:18080/parcelLockerApplication/pickupReservation/manage/registerWithVeryLongPathSegmentName?memberCode=‹가림›&lockerCode=‹가림›';
    m.st = [[400, 31, '', 1], [400, 36, '', 1], [400, 41, '', 1], [404, 50, '보관함 없음', 0]];
    m.ui = [['button', '찾으러 가기', 'touchUpInside', 'Main.storyboard']];
    m.send = [{route:'POST /parcel/pickups', t:'ParcelPickupReservationRequest', rows:[['pickupReservationDate', 1, 1, 'requireText', [['TB_PARCEL_PICKUP_RESERVATION', 'PICKUP_RESERVATION_DATE', 'w', 0]]], ['lockerCode', 0, 1, 'requireText', [['TB_PARCEL_PICKUP_RESERVATION', 'LOCKER_CODE', 'w', 0]]]], srv:[]}];
    m.sql = [['demo.ParcelMapper.insertPickupReservation', 'x.xml', 3, 'insert', [['TB_PARCEL_PICKUP_RESERVATION', 'w']], [['PICKUP_RESERVATION_DATE', 'pickupReservationDate', 'w', 'TB_PARCEL_PICKUP_RESERVATION']]]];
    __T.selectUnit(${pc.i}, ${pc.mi}); })()`); await sleep(500);
  for (const [w, h] of [[1440, 900], [1000, 800]]){
    await send('Emulation.setDeviceMetricsOverride', {width:w, height:h, deviceScaleFactor:1, mobile:false}); await sleep(500);
    const lay = await ev(`(() => { const box = document.querySelector('#insp'), br = box.getBoundingClientRect(), wide = [];
      for (const e of box.querySelectorAll('*')){ const r = e.getBoundingClientRect(); if (r.width && (r.right > br.right + 1 || r.left < br.left - 1)) wide.push(e.className || e.tagName); }
      const scroll = [...box.querySelectorAll('.side-body, .mdetail, .mlist')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.className + ' ' + e.scrollWidth + '>' + e.clientWidth);
      const row = box.querySelector('.mrow.on'), ln = row.querySelector('.l').getBoundingClientRect(), rr = row.getBoundingClientRect();
      // 줄마다 끝 글자를 모은다: 표의 칸에서 줄이 바뀐 자리가 구분자 뒤이거나 낙타 혹 앞이어야 한다
      const breaks = []; for (const td of box.querySelectorAll('.ftab td')){ const tn = [...td.childNodes].filter(n => n.nodeType === 3); let prevTop = null, prevCh = '';
        for (const n of tn) for (let i = 0; i < n.length; i++){ const g = document.createRange(); g.setStart(n, i); g.setEnd(n, i + 1); const q = g.getClientRects()[0]; if (!q) continue; const ch = n.data[i];
          if (prevTop !== null && q.top > prevTop + 4 && prevCh.trim() && ch.trim() && !/[_.,:\/]/.test(prevCh) && !(/[a-z0-9]/.test(prevCh) && /[A-Z]/.test(ch))) breaks.push(prevCh + '|' + ch); prevTop = q.top; prevCh = ch; } }
      return {wide:[...new Set(wide)].slice(0, 5), scroll, lineIn: ln.right <= rr.right + 1 && ln.width > 0, breaks:breaks.slice(0, 5), bw:Math.round(br.width)}; })()`);
    ok(`설명 패널 (${w}px): 긴 시그니처 · 셀렉터 · 주소가 패널을 넘치지 않고 줄 번호가 보인다`, lay.wide.length === 0 && lay.scroll.length === 0 && lay.lineIn, JSON.stringify(lay));
    ok(`설명 패널 (${w}px): 컬럼 · 필드 이름은 낱말 중간이 아니라 구분자(_ . 낙타 혹)에서 줄이 바뀐다`, lay.breaks.length === 0, JSON.stringify(lay));
  }
  await send('Emulation.clearDeviceMetricsOverride'); await sleep(400);
  const ex = await ev(`[...document.querySelectorAll('#insp .mdetail .xrow')].map(e => e.innerText.replace(/\\s+/g, ' ')).filter(t => /^40[04]/.test(t))`);
  ok('내려주는 응답 코드: 같은 메서드가 같은 코드를 여러 줄에서 내려주면 한 줄로 묶고 줄 번호를 모은다', ex.filter(t => t.startsWith('400?')).length === 1 && /3곳 L31 · L36 · L41/.test(ex.find(t => t.startsWith('400?')) || '') && ex.some(t => t.startsWith('404') && t.includes('L50')), JSON.stringify(ex));
  ok('화면에서 부르는 곳: 화면 파일이 이어 둔 단추가 메서드 설명에 나온다', (await text('#insp .mdetail')).includes('화면에서 부르는 곳') && (await text('#insp .mdetail')).includes('찾으러 가기') && (await text('#insp .mdetail')).includes('touchUpInside'));
  ok('패널은 비치지 않는다: 지도 위에 뜬 패널의 바탕이 불투명하다', await ev(`[...document.querySelectorAll('.panel')].every(e => { const m = /rgba?\\(([^)]+)\\)/.exec(getComputedStyle(e).backgroundColor), p = m ? m[1].split(',') : []; return p.length === 3 || Number(p[3]) === 1; })`), await ev(`[...document.querySelectorAll('.panel')].map(e => getComputedStyle(e).backgroundColor).join(' | ')`));
  // 중간 축척: 시스템 제목이 모듈 이름표의 줄을 침범하지 않는다 (제목 · 부제의 아래 끝 < 첫 모듈 이름표의 위 끝)
  const fitT = await ev(`(() => { const T = __T, out = []; for (const z of [0.14, 0.18, 0.22, 0.27, 0.33]){ for (const s of T.SYSL){ const r = T.titleBox(s, z); if (r && r.bottom > r.limit + 0.5) out.push(s.id + '@' + z + ' ' + Math.round(r.bottom) + '>' + Math.round(r.limit)); } } return out; })()`);
  ok('중간 축척에서 시스템 제목이 모듈 이름표와 겹치지 않는다', fitT.length === 0, JSON.stringify(fitT.slice(0, 6)));
  await ev(`(() => { const m = __T.UNITS[${pc.i}].m[${pc.mi}]; Object.assign(m, window.__keep); for (const k of ['d', 'st', 'send', 'sql', 'ui']) if (window.__keep[k] === undefined) delete m[k]; __T.state.sel = null; })()`);
  await ev(`document.querySelector('#insp [data-act="close-insp"]') && document.querySelector('#insp [data-act="close-insp"]').click()`); await sleep(300);

  // 8) 자동 정렬로 되돌리기
  await tap('#level .lvnav'); await sleep(300);
  await tap('#trace [data-act="arrange-reset"]'); await sleep(400);
  ok('자동 정렬은 한 번 더 눌러야 실행된다', (await text('#trace')).includes('한 번 더 누르면') && (await spots()).web[0] === moved[0]);
  await tap('#trace [data-act="arrange-reset"]'); await sleep(1300);
  ok('자동 정렬을 하면 전체를 다시 놓고 그 자리를 기억한다', await ev(`__T.SYSL.filter(s => !s.base).every(s => s.x === s.ax && s.y === s.ay)`) && (readNotes().positions || {}).web[0] === await ev('Math.round(__T.SYS.web.ax)') && (await apart()).length === 0);

  // 9) 휴대폰 폭
  await send('Emulation.setDeviceMetricsOverride', {width:390, height:844, deviceScaleFactor:2, mobile:true});
  await send('Page.reload'); await ready('__T.UNITS.length > 20');
  await tap('#level .lvnav'); await sleep(400);
  ok('휴대폰 폭에서도 설정 메뉴가 열린다', (await text('#trace')).includes('시스템으로 이동') && await ev(`document.querySelector('#insp').hidden`));
  await snap('7-phone-list');
  await tap('#trace [data-act="cfg"]'); await sleep(500);
  ok('휴대폰 폭에서 설정 패널이 화면 안에 들어온다', await ev(`(() => { const r = document.querySelector('#cfgbox').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1; })()`));
  await snap('8-phone-settings');

  ok('부르는 곳이 없는 서버에만 끊김 표시가 붙는다', await ev(`__T.SYSL.filter(s => s.cut).map(s => s.id).join(',') === 'push-api' && __T.SYS['push-api'].cut.kind === 'no-callers'`), await ev(`__T.SYSL.filter(s => s.cut).map(s => s.id).join(',')`));
  ok('화면에서 난 오류가 없다', errors.length === 0, errors.slice(0, 3).join(' | '));
  console.log(out.join('\n'));
  const bad = out.filter(l => l.includes('실패')).length;
  console.log(bad ? `실패 ${bad}건` : '통과');
  console.log('그림: ' + shots);
  if (!process.argv[2]){ /* 그림 폴더를 따로 주지 않았으면 임시 폴더와 함께 지운다 */ }
  done(bad ? 1 : 0);
})().catch(e => { console.log(out.join('\n')); console.log('중단: ' + e.message); done(1); });

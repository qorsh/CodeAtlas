#!/usr/bin/env node
/* README 에 넣는 움직이는 화면(docs/demo.webp)을 만든다. 움직이는 WebP 이고, 그림의 압축은 Chrome 이 하므로 따로 깔 도구가 없다.

     node tests/demo-anim.js [만들 파일] [장면 그림을 둘 폴더]

   시험용 프로젝트(fixtures/shop)를 임시 작업 공간에 넣고, 지어낸 접속 로그와 앱 로그를 읽힌 뒤 실제 Chrome 으로 화면을 눌러 가며 찍는다.
   · 장면: 요청이 흐르는 지도 → 비정상 응답 목록 → API 를 골라 오류를 내려주는 자리 → 앱 로그로 본 안쪽 자리 → AI 가 문의를 경로로 추적
   · AI 장면은 실제 AI 를 부르지 않는다. 이 컴퓨터에 띄운 모의 엔드포인트가 아래에 적어 둔 답(MOCK)을 돌려준다. 화면이 그 답을 받아 그리는 과정은 실제 그대로다.
   · Chrome 이 화면을 그릴 때마다 내주는 그림(스크린캐스트)을 받는다. 하나씩 찍으면 사이가 벌어져 끊겨 보인다.
   · 그래도 1초에 14장쯤이 한계라서, 화면의 시계를 느리게 돌려 찍고 묶을 때 제 속도로 되돌린다(1초에 19장쯤).
   · 받은 그림은 다른 탭에서 앞 장면과 견줘 달라진 점만 남긴다(나머지는 투명). 그래서 장면이 많아도 파일이 작다.
   · 화면에 보이는 손가락 점과 아래 설명 글은 이 스크립트가 찍을 때만 얹는 것이다. 화면 자체에는 없다.
   화면이 바뀌면 다시 돌려 그림을 새로 만든다. 분석 대상의 내용이 찍히지 않게, 시험용 프로젝트로만 만든다. */
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');
const REPO = path.dirname(__dirname), PY = process.env.ATLAS_PYTHON || 'python3';
const CHROME = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(p => fs.existsSync(p));
if (!CHROME){ console.log('Chrome 을 찾지 못했습니다.'); process.exit(2); }
const OUT = path.resolve(process.argv[2] || path.join(REPO, 'docs', 'demo.webp')), KEEP = process.argv[3] ? path.resolve(process.argv[3]) : null;
const W = 1200, H = 720, OUT_W = 900, GAP = 42, TOL = 6, Q = 0.8;      // 화면 크기, 그림의 폭(README 에 보이는 폭이면 된다), 장면 사이 간격(ms), 이만큼까지의 색 차이는 같은 것으로 본다, 압축 품질
const SLOW = 2.5;      // Chrome 이 내주는 그림은 1초에 14장쯤이 한계다. 화면의 시계를 이만큼 느리게 돌려 찍고, 묶을 때 제 속도로 되돌린다
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'atlas-demo-')), ws = path.join(tmp, 'ws'), cfg = path.join(ws, 'atlas.config.json');
fs.mkdirSync(ws); fs.mkdirSync(path.dirname(OUT), {recursive:true}); if (KEEP) fs.mkdirSync(KEEP, {recursive:true});
const atlas = (...a) => execFileSync(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, ...a], {encoding:'utf8'});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const kids = [];
const done = code => { for (const k of kids){ try { k.kill('SIGKILL'); } catch (e){} } try { fs.rmSync(tmp, {recursive:true, force:true}); } catch (e){} process.exit(code); };
setTimeout(() => { console.log('시간 초과'); done(2); }, 240000);

/* 움직이는 WebP 로 묶기: 첫 장면은 통째로, 그 뒤는 달라진 네모만 앞 장면 위에 덧그린다. 장면 하나하나는 Chrome 이 만든 WebP 그림이고, 여기서는 상자에 담기만 한다 */
const u24 = n => Buffer.from([n & 255, (n >> 8) & 255, (n >> 16) & 255]);
const box = (type, data) => { const b = Buffer.alloc(8 + data.length + (data.length & 1)); b.write(type, 0, 'latin1'); b.writeUInt32LE(data.length, 4); data.copy(b, 8); return b; };
const boxesOf = webp => { const out = []; for (let i = 12; i + 8 <= webp.length;){ const n = webp.readUInt32LE(i + 4); out.push([webp.toString('latin1', i, i + 4), webp.subarray(i + 8, i + 8 + n)]); i += 8 + n + (n & 1); } return out; };
function animated(frames, w, h){
  const body = [box('VP8X', Buffer.concat([Buffer.from([0x02 | 0x10, 0, 0, 0]), u24(w - 1), u24(h - 1)])), box('ANIM', Buffer.alloc(6))];      // 움직이는 그림 · 투명 있음 · 끝없이 되풀이
  for (const f of frames){
    const pix = boxesOf(f.img).filter(c => c[0] === 'ALPH' || c[0] === 'VP8 ' || c[0] === 'VP8L').map(c => box(c[0], c[1]));
    if (!pix.length) throw new Error('장면의 그림을 읽지 못했습니다');
    body.push(box('ANMF', Buffer.concat([u24(f.x/2), u24(f.y/2), u24(f.w - 1), u24(f.h - 1), u24(Math.max(20, Math.round(f.ms))), Buffer.from([0]), ...pix])));      // 지우지 않고, 앞 장면 위에 덧그린다
  }
  const all = Buffer.concat(body), out = Buffer.alloc(12 + all.length);
  out.write('RIFF', 0, 'latin1'); out.writeUInt32LE(4 + all.length, 4); out.write('WEBP', 8, 'latin1'); all.copy(out, 12);
  return out;
}
/* 찍은 그림을 받아 앞 장면과 달라진 점만 남기는 쪽(빈 탭에서 돈다) */
const ENCODER = `(() => { const cv = document.createElement('canvas'), cx = cv.getContext('2d', {willReadFrequently:true}); let shown = null;
  window.enc = async (b64, tol, ow, q) => { const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
    const w = ow, h = Math.round(img.height*ow/img.width/2)*2; if (cv.width !== w){ cv.width = w; cv.height = h; } cx.imageSmoothingQuality = 'high'; cx.drawImage(img, 0, 0, w, h);
    const cur = cx.getImageData(0, 0, w, h), d = cur.data;
    if (!shown){ shown = cur; return {x:0, y:0, w, h, img:cv.toDataURL('image/webp', q).split(',')[1]}; }
    const p = shown.data, out = new ImageData(w, h), o = out.data; let x0 = w, y0 = h, x1 = -1, y1 = -1;
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i += 4){
      if (Math.abs(d[i]-p[i]) > tol || Math.abs(d[i+1]-p[i+1]) > tol || Math.abs(d[i+2]-p[i+2]) > tol){
        o[i] = p[i] = d[i]; o[i+1] = p[i+1] = d[i+1]; o[i+2] = p[i+2] = d[i+2]; o[i+3] = 255;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
    if (x1 < 0) return null;                              // 달라진 것이 없다: 앞 장면을 그만큼 더 보여 주면 된다
    x0 -= x0 & 1; y0 -= y0 & 1;                           // 덧그릴 자리는 짝수 칸에서 시작해야 한다
    const c2 = document.createElement('canvas'); c2.width = x1-x0+1; c2.height = y1-y0+1; c2.getContext('2d').putImageData(out, -x0, -y0);
    return {x:x0, y:y0, w:c2.width, h:c2.height, img:c2.toDataURL('image/webp', q).split(',')[1]}; }; })()`;
/* AI 장면에 쓰는 모의 답. 시험용 프로젝트(fixtures/shop)의 실제 유닛과 메서드 이름으로 적었다. 유닛 번호는 찍을 때 화면에서 받아 채운다 */
const ASK = '주문하면 결제에서 오류가 난다고 해요';
const MOCK = {
  units:['web:api', 'order-service:OrderController', 'order-service:OrderService', 'order-service:PaymentClient', 'payment-service:routes'],
  answer:{type:'err',
    summary:'웹의 주문 요청은 주문 서버의 create 로 들어와 place 를 거쳐 결제 서버를 부릅니다. 앱 로그에는 결제 서버를 부르는 requestPayment 에서 시간 초과(SocketTimeoutException)가 3건 남아 있습니다. 주문 서버 자체보다 결제 서버 쪽 응답 지연을 먼저 봅니다.',
    reply:'주문 과정 중 결제 단계에서 응답이 늦어 주문이 완료되지 않은 것으로 보입니다. 현재 결제 연동 구간을 확인하고 있으며, 결제가 실제로 이뤄졌는지는 확인한 뒤 다시 안내드리겠습니다.',
    causes:[{title:'결제 서버 응답 지연', detail:'requestPayment 에 SocketTimeoutException 이 남아 있습니다(앱 로그 오류 3건).', unit:'order-service:PaymentClient', member:'requestPayment'},
            {title:'결제 서버의 승인 처리', detail:'요청을 받는 create_payment 의 처리가 늦는지 봅니다.', unit:'payment-service:routes', member:'create_payment'},
            {title:'결제 실패 뒤의 주문 처리', detail:'place 가 결제 실패를 어떻게 돌려주는지 확인합니다.', unit:'order-service:OrderService', member:'place'}],
    steps:[{unit:'web:api', member:'createOrder', note:'화면에서 주문을 보낸다'}, {unit:'order-service:OrderController', member:'create', note:'주문 요청을 받는다'},
           {unit:'order-service:OrderService', member:'place', note:'주문을 만들고 결제를 요청한다'}, {unit:'order-service:PaymentClient', member:'requestPayment', note:'결제 서버를 부른다 · 여기서 시간 초과'},
           {unit:'payment-service:routes', member:'create_payment', note:'결제 서버가 승인을 처리한다'}]}};

/* 찍을 때만 화면에 얹는 것: 누르는 자리를 보여 주는 점, 아래 설명 글 */
const OVERLAY = `(() => { const st = document.createElement('style'); st.textContent = '#demo-cur{position:fixed;z-index:9999;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;border:2px solid #fff;background:rgba(255,255,255,.28);box-shadow:0 0 0 0 rgba(255,255,255,.7);left:50%;top:60%;transition:left .42s cubic-bezier(.3,.7,.3,1),top .42s cubic-bezier(.3,.7,.3,1);pointer-events:none}#demo-cur.hit{box-shadow:0 0 0 14px rgba(255,255,255,0);transition:left .42s,top .42s,box-shadow .45s}#demo-cap{position:fixed;z-index:9998;left:50%;bottom:58px;transform:translateX(-50%);max-width:80%;padding:9px 16px;font:600 15px/1.4 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;color:#fff;background:rgba(6,14,22,.92);border:1px solid #5AD7FF;border-radius:6px;white-space:nowrap;pointer-events:none}';
  document.head.appendChild(st); for (const id of ['demo-cur', 'demo-cap']){ const e = document.createElement('div'); e.id = id; document.body.appendChild(e); } })()`;

(async () => {
  atlas('init', 'shop');
  atlas('add', path.join(REPO, 'fixtures', 'shop'));
  atlas('sync', '--no-fetch');
  atlas('ingest', path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'));
  const appLog = path.join(tmp, 'service.log'), fail = ['com.shop.order.OrderFailedException: payment failed', '\tat com.shop.order.OrderService.place(OrderService.java:26)',
    'Caused by: java.net.SocketTimeoutException: Read timed out', '\tat com.shop.order.PaymentClient.requestPayment(PaymentClient.java:12)'];
  fs.writeFileSync(appLog, [0, 1, 2].flatMap(i => [`2026-12-01T10:0${i}:01.200+09:00 ERROR 71 --- [order-service] [nio-8080-exec-${i}] c.shop.order.OrderController             : 주문 실패`, ...fail])
    .concat(['2026-12-01T10:03:03.400+09:00  WARN 71 --- [order-service] [nio-8080-exec-3] c.shop.order.InventoryClient             : 재고 응답이 늦습니다']).join('\n') + '\n');
  atlas('ingest', appLog, '--applog');

  // 모의 AI 엔드포인트(OpenAI 호환). 후보를 묻는 글에는 유닛 번호를, 분석을 묻는 글에는 MOCK 의 답을 돌려준다. 생각하는 것처럼 보이게 조금 기다렸다가 답한다
  let idOf = {};
  const num = k => { if (!(k in idOf)) throw new Error('지도에 없는 유닛: ' + k); return idOf[k]; };
  const mock = require('http').createServer((rq, rs) => { let b = ''; rq.on('data', d => { b += d; }); rq.on('end', () => {
    const body = JSON.parse(b || '{}'), prompt = ((body.messages || [])[0] || {}).content || '';
    let reply = '{}';
    try {
      reply = prompt.includes('코드 유닛 목록') ? JSON.stringify({type:'err', units:MOCK.units.map(num), keywords:['결제', '주문']})
        : prompt.includes('분석가다') ? JSON.stringify({...MOCK.answer, causes:MOCK.answer.causes.map(c => ({...c, unit:num(c.unit)})), steps:MOCK.answer.steps.map(c => ({...c, unit:num(c.unit)}))}) : 'OK';
    } catch (e){ console.log('모의 응답을 만들지 못했습니다: ' + e.message); }
    setTimeout(() => { rs.writeHead(200, {'Content-Type':'application/json'}); rs.end(JSON.stringify({model:body.model, choices:[{message:{role:'assistant', content:reply}, finish_reason:'stop'}], usage:{prompt_tokens:1, completion_tokens:1}})); }, 800*SLOW);
  }); });
  await new Promise(r => mock.listen(0, '127.0.0.1', r));

  const server = spawn(PY, [path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'open', '--no-browser'], {env:{...process.env, PYTHONUNBUFFERED:'1'}}); kids.push(server);
  let url = ''; server.stdout.on('data', d => { const m = /(http:\/\/127\.0\.0\.1:\d+\/)/.exec(String(d)); if (m) url = m[1]; });
  for (let i = 0; i < 80 && !url; i++) await sleep(100);
  if (!url) throw new Error('로컬 서버가 뜨지 않았습니다');
  const token = (await (await fetch(url + 'api/state')).json()).token;
  const ai = await (await fetch(url + 'api/ai-config', {method:'POST', headers:{'Content-Type':'application/json', 'X-Atlas-Token':token}, body:JSON.stringify({provider:'openai', base_url:`http://127.0.0.1:${mock.address().port}/v1`, model:'demo-model', key:'demo-key', enabled:true})})).json();
  if (!ai.ai || !ai.ai.on) throw new Error('모의 AI 를 붙이지 못했습니다: ' + JSON.stringify(ai).slice(0, 200));
  const DP = 9300 + Math.floor(Math.random()*500);
  const chrome = spawn(CHROME, ['--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--hide-scrollbars', `--user-data-dir=${path.join(tmp, 'profile')}`,
    `--remote-debugging-port=${DP}`, `--window-size=${W},${H}`, '--force-device-scale-factor=1', url + '?debug'], {stdio:'ignore'}); kids.push(chrome);
  const attach = async find => {
    let sock = null;
    for (let i = 0; i < 60 && !sock; i++){ await sleep(250); try { const t = (await (await fetch(`http://127.0.0.1:${DP}/json`)).json()).find(find); if (t) sock = new WebSocket(t.webSocketDebuggerUrl); } catch (e){} }
    if (!sock) throw new Error('Chrome 에 붙지 못했습니다');
    await new Promise(r => sock.addEventListener('open', r));
    let id = 0; const wait = new Map(), on = {};
    sock.addEventListener('message', m => { const d = JSON.parse(m.data); if (d.id && wait.has(d.id)){ wait.get(d.id)(d); wait.delete(d.id); } else if (d.method && on[d.method]) on[d.method](d.params); });
    const send = (method, params={}) => new Promise(r => { const i = ++id; wait.set(i, r); sock.send(JSON.stringify({id:i, method, params})); });
    const ev = async expr => { const r = await send('Runtime.evaluate', {expression:expr, returnByValue:true, awaitPromise:true}); if (r.result.exceptionDetails) throw new Error('eval: ' + (r.result.exceptionDetails.exception ? r.result.exceptionDetails.exception.description : r.result.exceptionDetails.text) + '\n' + expr.slice(0, 160)); return r.result.result.value; };
    return {send, ev, on};
  };
  const page = await attach(t => t.type === 'page' && t.url.startsWith(url));
  await fetch(`http://127.0.0.1:${DP}/json/new?about:blank`, {method:'PUT'});
  const enc = await attach(t => t.type === 'page' && t.url === 'about:blank');
  await enc.ev(ENCODER);
  await page.send('Page.bringToFront');          // 새 탭을 만들면 지도 화면이 뒤로 간다. 뒤에 있는 탭은 그려지지 않는다
  await page.send('Emulation.setDeviceMetricsOverride', {width:W, height:H, deviceScaleFactor:1, mobile:false});
  // 화면의 시계를 느리게: 그리기에 쓰는 시각과 CSS 의 움직임을 함께 늦춘다. 화면이 뜨기 전에 심어야 하므로 심고 나서 다시 연다
  await page.send('Page.addScriptToEvaluateOnNewDocument', {source:`(() => { const k = ${1/SLOW}, raf = window.requestAnimationFrame.bind(window), now = performance.now.bind(performance); window.requestAnimationFrame = cb => raf(t => cb(t*k)); performance.now = () => now()*k; })()`});
  await page.send('Page.reload');
  await page.send('Animation.enable'); await page.send('Animation.setPlaybackRate', {playbackRate:1/SLOW});
  await sleep(600);
  let up = false;
  for (let t = 0; t < 30000 && !up; t += 250){ await sleep(250); try { up = await page.ev(`!!window.__T && __T.SYSL !== undefined && !document.querySelector('#boot') && !!document.querySelector('#rtbox [data-act="lg-list"]')`); } catch (e){} }
  if (!up) throw new Error('지도 화면이 뜨지 않았습니다: ' + await page.ev(`JSON.stringify([!!window.__T, !!document.querySelector('#boot'), (document.querySelector('#rtbox') || {}).innerText, location.href])`).catch(e => e.message));
  await page.ev(OVERLAY);
  idOf = Object.fromEntries(await page.ev(`__T.UNITS.map(u => [u.sys + ':' + u.name, u.i])`));
  if (await page.ev(`__T.AI.state`) !== 'on') throw new Error('화면에서 AI 가 켜지지 않았습니다');

  // Chrome 이 화면을 그릴 때마다 내주는 그림을 받아 둔다. 달라진 점을 가리는 일은 다 받은 뒤에 한다
  const shots = []; let kept = 0;
  page.on['Page.screencastFrame'] = p => { page.send('Page.screencastFrameAck', {sessionId:p.sessionId}); const at = p.metadata.timestamp*1000/SLOW; if (at - kept >= GAP){ shots.push([at, p.data]); kept = at; } };
  const rec = ms => sleep(ms*SLOW);
  const say = text => page.ev(`document.querySelector('#demo-cap').textContent = ${JSON.stringify(text)}`);
  const point = async sel => {          // 점을 그 자리로 옮기고, 누르는 것처럼 번지게 한 뒤 누른다
    const ok = await page.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return false; e.scrollIntoView({block:'nearest'}); const r = e.getBoundingClientRect(), c = document.querySelector('#demo-cur'); c.classList.remove('hit'); c.style.left = (r.left + Math.min(r.width/2, 90)) + 'px'; c.style.top = (r.top + r.height/2) + 'px'; return true; })()`);
    if (!ok) throw new Error('화면에 없는 것: ' + sel);
    await rec(560);
    await page.ev(`document.querySelector('#demo-cur').classList.add('hit'); document.querySelector(${JSON.stringify(sel)}).click()`);
  };

  await page.ev(`document.dispatchEvent(new KeyboardEvent('keydown', {key:'0'}))`); await sleep(900);
  await page.send('Page.startScreencast', {format:'png', everyNthFrame:1, maxWidth:OUT_W, maxHeight:Math.round(H*OUT_W/W)});      // 그림의 폭으로 줄여서 받는다: 그림이 작아야 더 자주 받는다
  await say('코드에서 그린 지도 위로 실제 요청이 흐르고, 오류가 난 곳은 붉게 깜박입니다');
  await rec(1700);
  await say('오류가 난 API 를 모아 봅니다');
  await point('#rtbox [data-act="rt-list"]'); await rec(1300);
  await say('API 를 고르면 그 오류를 내려주는 코드 자리까지 나옵니다');
  await point('#trace .step[data-um]'); await rec(2000);
  await say('앱 로그의 스택 추적으로, 안쪽 어디에서 실패했는지도 짚습니다');
  await point('#rtbox [data-act="lg-list"]'); await rec(900);
  await point('#trace .step[data-um]'); await rec(1800);
  await page.ev(`document.querySelector('#trace [data-act="clear"]').click(); document.querySelector('#demo-cur').classList.remove('hit')`);
  await say('AI 를 붙이면 문의를 그대로 적어 분석을 맡깁니다');
  await page.ev(`(() => { const q = document.querySelector('#q'), r = q.getBoundingClientRect(), c = document.querySelector('#demo-cur'); c.style.left = (r.left + 60) + 'px'; c.style.top = (r.top + r.height/2) + 'px'; q.focus(); })()`);
  await rec(500);
  for (const ch of ASK){ await page.send('Input.insertText', {text:ch}); await rec(70); }
  await page.send('Input.dispatchKeyEvent', {type:'keyDown', key:'Enter', code:'Enter', windowsVirtualKeyCode:13}); await page.send('Input.dispatchKeyEvent', {type:'keyUp', key:'Enter', code:'Enter', windowsVirtualKeyCode:13});
  let traced = false;
  for (let t = 0; t < 30000 && !traced; t += 200){ await sleep(200); traced = await page.ev(`!!(__T.state.trace && __T.state.trace.sc.ai)`); }
  if (!traced) throw new Error('AI 추적이 끝나지 않았습니다: ' + await page.ev(`(document.querySelector('#trace') || {}).innerText || ''`).then(t => t.slice(0, 200)));
  await say('AI 가 요청이 지나가는 길과 먼저 볼 곳, 답변 초안을 내놓습니다');
  await rec(2600);
  await page.ev(`(() => { const b = document.querySelector('#trace .side-body'), h = [...document.querySelectorAll('#trace h3')].find(x => x.textContent.includes('답변 초안')); if (b && h) b.scrollTo({top:h.offsetTop - b.offsetTop - 8, behavior:'smooth'}); })()`);
  await rec(2600);
  await page.send('Page.stopScreencast');
  const frames = []; let size = null;
  for (const [k, [at, data]] of shots.entries()){
    const f = await enc.ev(`enc(${JSON.stringify(data)}, ${k ? TOL : 0}, ${OUT_W}, ${Q})`), ms = k + 1 < shots.length ? shots[k + 1][0] - at : 1600;      // 마지막 장면은 처음으로 돌아가기 전에 잠깐 멈춘다
    if (!f){ frames[frames.length - 1].ms += ms; continue; }
    size = size || [f.w, f.h];
    frames.push({x:f.x, y:f.y, w:f.w, h:f.h, img:Buffer.from(f.img, 'base64'), ms});
    if (KEEP && k % 30 === 0) fs.writeFileSync(path.join(KEEP, `scene-${String(k).padStart(3, '0')}.png`), Buffer.from(data, 'base64'));
  }

  const file = animated(frames, size[0], size[1]);
  fs.writeFileSync(OUT, file);
  const secs = frames.reduce((a, f) => a + f.ms, 0)/1000;
  console.log(`${OUT} · 받은 그림 ${shots.length}장 · 장면 ${frames.length}개 · ${secs.toFixed(1)}초 · 1초에 ${(frames.length/secs).toFixed(1)}장 · ${(file.length/1e6).toFixed(2)}MB`);
  done(0);
})().catch(e => { console.log('중단: ' + e.message); done(1); });

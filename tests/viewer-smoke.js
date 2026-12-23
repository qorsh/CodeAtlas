// 뷰어 연기 시험. 브라우저 없이 가짜 DOM·캔버스로 code-atlas.html 을 띄워, 데이터 폴더 하나를 끝까지 그려 본다.
//   node tests/viewer-smoke.js code-atlas.html <atlas-data.json 이 있는 폴더>
// 예외가 나면 0 이 아닌 코드로 끝난다. 화면 모양은 보지 않는다(그건 실제 브라우저에서 확인한다).
const _si = setInterval; global.setInterval = (f, ms) => { const t = _si(f, ms); t.unref(); return t; };
const fs = require('fs'), path = require('path');
const [htmlPath, dataDir] = process.argv.slice(2);
if (!htmlPath || !dataDir){ console.error('사용법: node tests/viewer-smoke.js code-atlas.html <데이터 폴더>'); process.exit(2); }
let js = fs.readFileSync(htmlPath, 'utf8').match(/<script>\n([\s\S]*)<\/script>/)[1];
js = js.replace(/\n\}\)\(\);\s*$/, `\nglobalThis.__T = {cam, state, load, runScenario, runFreeSearch, selectUnit, runImpact, fitAll, search, draw, clearAll, showAbnormal, showTrend, trendPick, trendGrid, responseExits, mergeExits, brk, titleBox, show, checkChanges, get RT(){return RT}, get TREND(){return TREND}, get CHG(){return CHG},
  get SCENARIOS(){return SCENARIOS}, get NOTES(){return NOTES}, get UNITS(){return UNITS}, get EDGES(){return EDGES}, get SYSL(){return SYSL}, get MODS(){return MODS},
  get WORLD(){return WORLD}, get fitZ(){return fitZ}, get vis(){return vis}, get SYSE(){return SYSE}, trunkLabel, bez, rowsOf, pick, get tallUnits(){return tallUnits}};\n})();`);
const ctxStub = () => new Proxy({}, { get(t, k){ if (k in t) return t[k]; if (k === 'measureText') return s => ({width: String(s).length*6});
  if (k === 'createRadialGradient' || k === 'createLinearGradient') return () => ({addColorStop(){}}); return () => {}; }, set(t, k, v){ t[k] = v; return true; } });
const els = {};
const mkEl = sel => { const h = {}; return { sel, hidden:false, innerHTML:'', value:'', textContent:'', dataset:{}, style:{}, width:408, height:256,
  classList:{toggle(){},add(){},remove(){}}, addEventListener(t,f){ (h[t]=h[t]||[]).push(f); }, getContext: () => ctxStub(), setPointerCapture(){},
  getBoundingClientRect: () => ({left:0,top:0,width:204,height:128}), remove(){}, querySelectorAll: () => [], querySelector: () => null, scrollIntoView(){}, focus(){}, blur(){}, select(){}, setAttribute(){}, closest: () => null }; };
global.document = { querySelector: s => els[s] || (els[s] = mkEl(s)), querySelectorAll: () => [], addEventListener(){}, fonts:{ready:Promise.resolve()}, title:'' };
global.innerWidth = 1440; global.innerHeight = 900; global.devicePixelRatio = 2;
global.matchMedia = () => ({matches:false}); global.addEventListener = () => {};
global.location = {hash:''}; global.localStorage = {getItem: () => null, setItem(){}};
const raf = []; global.requestAnimationFrame = f => { raf.push(f); };
global.fetch = async url => { const f = path.join(dataDir, String(url).split('?')[0]);
  if (!fs.existsSync(f)) return {ok:false, status:404, text: async () => '', json: async () => { throw new Error('404'); }};
  const body = fs.readFileSync(f, 'utf8'); return {ok:true, status:200, text: async () => body, json: async () => JSON.parse(body)}; };
let clock = 0; const step = (n=1) => { for (let i = 0; i < n; i++){ clock += 16; const q = raf.splice(0); for (const f of q) f(clock); } };
eval(js);
(async () => {
  await new Promise(r => setTimeout(r, 200));
  const T = globalThis.__T; if (!T || !T.UNITS.length) throw new Error('시작 실패: ' + (els['#boot'] ? els['#boot'].textContent : ''));
  step(3);
  console.log(`제목 "${document.title}" · 표지 ${els['#brand-name'].textContent} · 시스템 ${T.SYSL.length} · 모듈 ${T.MODS.length} · 유닛 ${T.UNITS.length} · 연결 ${T.EDGES.length}`);
  console.log('시스템 색 ' + T.SYSL.map(s => `${s.id}=${s.color}`).join(' '));
  if (T.SYSL.some(s => !/^#[0-9A-Fa-f]{6}$/.test(s.color))) throw new Error('색이 정해지지 않은 시스템이 있다');
  const fin = Number.isFinite, W = T.WORLD;
  if (![W.x0, W.y0, W.x1, W.y1, T.cam.x, T.cam.y, T.cam.z, T.fitZ].every(fin)) throw new Error('지도 좌표가 숫자가 아니다(빈 화면이 된다): ' + JSON.stringify({W, cam:T.cam}));
  const lost = T.UNITS.filter(u => ![u.x, u.y, u.w, u.h].every(fin)); if (lost.length) throw new Error('자리가 정해지지 않은 유닛 ' + lost.length + '개: ' + lost.slice(0,3).map(u => u.id).join(', '));
  if (T.SYSL.length !== new Set(T.UNITS.map(u => u.sys)).size) throw new Error('지도에 놓이지 않은 시스템이 있다');
  T.fitAll(true); T.draw(clock += 16); if (!T.vis.length && T.fitZ*260 >= 1.5) throw new Error('전체 보기에 유닛이 하나도 들어오지 않는다');
  console.log('배치 ' + [...new Set(T.SYSL.map(s => Math.round(s.x)))].sort((a,b) => a-b).map(x => T.SYSL.filter(s => Math.round(s.x) === x).map(s => s.id).join('+')).join(' → '));
  // 시스템 사이 선: 이름표의 숫자(고유 API 수 등)와, 선이 두 끝이 아닌 다른 시스템 상자를 가로지르는지
  const inBox = (p, s) => p[0] > s.x && p[0] < s.x + s.w && p[1] > s.y && p[1] < s.y + s.h;
  const crossing = T.SYSE.filter(e => e.geo && T.SYSL.some(s => s !== e.a && s !== e.b && Array.from({length:41}, (_, k) => T.bez(e.geo, k/40)).some(p => inBox(p, s))));
  console.log('시스템 사이 선 ' + T.SYSE.filter(e => e.g !== 'use').map(e => `${e.a.id}→${e.b.id} ${T.trunkLabel(e)}`).join(' · ') + ` · 다른 상자를 가로지르는 선 ${crossing.length}개${crossing.length ? ' (' + crossing.map(e => e.a.id + '→' + e.b.id).join(', ') + ')' : ''}`);
  for (const s of T.SYSL) for (const z of [T.fitZ*0.6, T.fitZ, 0.12, 0.33, 0.85, 3]){ T.cam.z = z; T.cam.x = s.x + s.w*0.4; T.cam.y = s.y + s.h*0.4; T.draw(clock += 16); }
  console.log(`예시 문의 ${T.SCENARIOS.length}건 · 사람이 쓴 설명 ${Object.keys(T.NOTES).length}건`);
  for (const sc of T.SCENARIOS){ T.runScenario(sc); step(70); const tr = T.state.trace;
    if (!tr || !tr.steps.length) throw new Error('예시 문의가 풀리지 않는다: ' + sc.id);
    console.log(`  ${sc.id}: ${tr.steps.length}/${sc.steps.length} 단계가 데이터의 유닛과 맞음`);
    for (const st of tr.steps){ T.selectUnit(st.ui, st.mi, true); step(2); } T.draw(clock += 16); }
  T.clearAll(); step(2);
  let maxHtml = 0;
  for (const u of T.UNITS){ T.selectUnit(u.i, u.m.length ? 0 : null, false); maxHtml = Math.max(maxHtml, els['#insp'].innerHTML.length); if (u.i % 40 === 0) T.draw(clock += 16); }
  const top = T.UNITS.slice().sort((a,b) => (b.in.length + b.out.length) - (a.in.length + a.out.length))[0];
  T.selectUnit(top.i, null, true); T.runImpact(top.i); step(40); T.draw(clock += 16);
  console.log(`유닛 ${T.UNITS.length}개 선택·설명 패널 통과 (가장 긴 패널 ${maxHtml}자) · 영향 범위: ${top.name}`);
  T.clearAll();
  // 상자의 상한: 뒤에 있는 메서드도 고르거나 흐름에 걸리면 상자에 적힌다. 놓으면 길어진 상자가 돌아온다
  { const big = T.UNITS.filter(u => u.m.length > 12), h0 = big.map(u => u.h), y0 = T.UNITS.map(u => u.y); let most = 0, tall = 0;
    if (big.some(u => T.rowsOf(u).length !== 12)) throw new Error('평소의 상자가 열두 줄이 아니다');
    for (const u of big.slice(0, 80)) for (const mi of [12, u.m.length - 1]){ T.selectUnit(u.i, mi, false); T.draw(clock += 16);
      const m = u.m[mi], lost = [[u.i, mi], ...(m.c || []), ...(m.h || []), ...m.callers].filter(([t, tm]) => tm != null && T.UNITS[t].m[tm] && !T.rowsOf(T.UNITS[t]).includes(tm));
      if (lost.length) throw new Error('고른 메서드나 그 상대가 상자에 없다: ' + u.name + '.' + m.n + ' → ' + lost.map(([t, tm]) => T.UNITS[t].name + '.' + T.UNITS[t].m[tm].n).slice(0, 3).join(', ')); }
    for (const u of T.UNITS) u.m.forEach((m, mi) => { if ((m.c || []).length > 12){ T.selectUnit(u.i, mi, false); T.draw(clock += 16); most = Math.max(most, ...T.UNITS.map(x => x.rows ? x.rows.length : 0)); } });
    // 길어진 상자는 고른 상자 · 그 상대 · 다른 길어진 상자를 덮지 않는다. 고른 상자의 한가운데를 누르면 그 상자다
    const over = (a, b) => a !== b && a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
    for (const u of T.UNITS) u.m.forEach((m, mi) => { const to = [...(m.c || []), ...(m.h || []), ...m.callers]; if (to.length <= 12) return;
      T.selectUnit(u.i, mi, false); T.cam.z = 1; T.cam.x = u.x + u.w/2; T.cam.y = u.y + u.h/2; T.draw(clock += 16); if (T.tallUnits.length) tall = Math.max(tall, T.tallUnits.length);
      const near = new Set([u, ...to.map(([t]) => T.UNITS[t]), ...T.tallUnits]);
      for (const a of T.tallUnits) for (const b of near) if (over(a, b)) throw new Error(`길어진 상자가 다른 상자를 덮는다: ${a.name} → ${b.name}`);
      const p = T.pick(innerWidth/2, innerHeight/2); if (!p || p.u !== u) throw new Error('고른 상자를 눌렀는데 다른 것이 잡힌다: ' + u.name + ' → ' + (p && p.u && p.u.name)); });
    T.clearAll(); if (big.some((u, i) => u.h !== h0[i])) throw new Error('선택을 놓았는데 상자의 길이가 돌아오지 않았다');
    if (T.UNITS.some((u, i) => Math.abs(u.y - y0[i]) > 0.01)) throw new Error('선택을 놓았는데 비켜 둔 상자가 제자리로 돌아오지 않았다');
    console.log(`길어진 상자: 한 번에 ${tall}개까지 겹치지 않게 놓음`);
    console.log(`상한 뒤의 메서드: 유닛 ${big.length}개에서 확인 · 한 번에 ${most}개까지 적음`); }
  { const nav = []; for (const u of T.UNITS){ if (u.nav) nav.push([u, null]); u.m.forEach((m, mi) => { if (m.nav) nav.push([u, mi]); }); }
    for (const [u, mi] of nav){ T.selectUnit(u.i, mi, false); if (!/화면 전환/.test(els['#insp'].innerHTML)) throw new Error('설명 패널에 화면 전환이 없다: ' + u.name); T.draw(clock += 16); }
    if (nav.length) console.log(`화면 전환: ${nav.length}곳의 설명 확인`); T.clearAll(); }
  // 고른 유닛 · 메서드로 화면이 옮겨 가는가 (지도의 위쪽은 좌표가 음수다)
  { const far = [T.UNITS.reduce((a, u) => u.y < a.y ? u : a), T.UNITS.reduce((a, u) => u.y > a.y ? u : a)];
    for (const u of far) for (const mi of u.m.length ? [null, u.m.length - 1] : [null]){ T.cam.x = T.cam.y = 0; T.selectUnit(u.i, mi, true); step(150);
      const top = (u.y - T.cam.y)*T.cam.z + innerHeight/2, bottom = top + u.h*T.cam.z; if (bottom < 60 || top > innerHeight - 60) throw new Error('고른 유닛이 화면 밖에 있다: ' + u.name + ' ' + Math.round(top)); }
    T.clearAll(); step(2); }
  // 응답 코드: 코드에서 찾은 자리(정적)와 접속 로그에서 온 실측
  const sites = T.UNITS.reduce((a,u) => a + u.m.reduce((b,m) => b + (m.st ? m.st.length : 0), 0), 0);
  const routes = []; for (const u of T.UNITS) u.m.forEach((m,mi) => { if (m.route) routes.push([u, mi]); });
  // 화면 글 다듬기: 같은 응답 코드 줄 묶기 · 줄 바꿀 자리 · 시스템 제목이 모듈 이름표 위에 들어가는가 (어느 데이터로 돌려도 같은 답이 나와야 하는 순수 함수들)
  { const mg = T.mergeExits([{u:0, mi:0, code:400, line:31, guess:1, msg:'', via:''}, {u:0, mi:0, code:400, line:36, guess:1, msg:'', via:''}, {u:0, mi:0, code:400, line:36, guess:1, msg:'', via:''},
      {u:0, mi:0, code:400, line:40, guess:1, msg:'다른 문구', via:''}, {u:0, mi:1, code:400, line:9, guess:1, msg:'', via:''}, {u:0, mi:0, code:404, line:50, guess:0, msg:'', via:''}]);
    if (mg.length !== 4 || mg[0].lines.join() !== '31,36') throw new Error('응답 코드 묶기가 틀렸다: ' + JSON.stringify(mg.map(x => [x.mi, x.code, x.lines])));
    const b = T.brk('TB_PARCEL_PICKUP.LOCKER_CODE'), c = T.brk('pickupDate <b>&amp;'), sel = T.brk('load:done:');
    if (b !== 'TB_<wbr>PARCEL_<wbr>PICKUP.<wbr>LOCKER_<wbr>CODE' || c !== 'pickup<wbr>Date &lt;b&gt;&amp;amp;' || sel !== 'load:<wbr>done:') throw new Error('줄 바꿀 자리가 틀렸다: ' + [b, c, sel].join(' | '));
    const over = []; for (let z = 0.02; z < 1.2; z *= 1.07) for (const s of T.SYSL){ const r = T.titleBox(s, z); if (r && r.bottom > r.limit + 0.5) over.push(s.id + '@' + z.toFixed(3)); }
    if (over.length) throw new Error('시스템 제목이 모듈 이름표의 줄을 넘는다: ' + over.slice(0, 5).join(', '));
    console.log('글 다듬기: 응답 코드 묶기 · 줄 바꿀 자리 · 제목 자리 확인'); }
  const withExit = routes.filter(([u,mi]) => T.responseExits(u.i, mi).some(x => x.code >= 400));
  console.log(`응답 코드 자리 ${sites}곳 · API ${routes.length}개 중 오류 응답 경로가 잡힌 것 ${withExit.length}개`);
  for (const [u,mi] of withExit.slice(0, 40)){ T.selectUnit(u.i, mi, false); for (const z of [0.1, 0.5, 1.2]){ T.cam.z = z; T.cam.x = u.x; T.cam.y = u.y; T.draw(clock += 16); } }
  T.clearAll();
  if (T.RT){
    const bad = T.RT.list.reduce((a,x) => a + x.bad, 0);
    console.log(`실측 응답: ${T.RT.source} · 요청 ${T.RT.matched} · 비정상 ${bad}건 ${T.RT.badUnits.length}곳 (${T.RT.badUnits.map(u => u.name).join(', ')}) · 흐름이 얹힌 연결 ${T.EDGES.filter(e => e.rt).length}개`);
    if (!/비정상|없음/.test(els['#rtbox'].innerHTML)) throw new Error('실측 요약이 그려지지 않았다');
    for (const u of T.RT.badUnits) for (const z of [T.fitZ, 0.12, 0.33, 0.85, 1.6]){ T.cam.z = z; T.cam.x = u.x + u.w/2; T.cam.y = u.y + u.h/2; T.draw(clock += 16); }
    T.showAbnormal(); step(40); if (T.RT.badUnits.length && (!T.state.hits || T.state.hits.list.length !== Math.min(60, T.RT.list.filter(x => x.bad).length))) throw new Error('비정상 응답 목록이 맞지 않는다');
    for (const u of T.RT.badUnits){ T.selectUnit(u.i, u.rt.routes[0].mi, false); if (!/실측 응답/.test(els['#insp'].innerHTML)) throw new Error('설명 패널에 실측 응답이 없다: ' + u.name); }
    T.show.rt = false; T.draw(clock += 16); T.show.rt = true; T.clearAll();
  } else console.log('실측 응답 파일 없음 (atlas-runtime.json)');
  // 데이터 흐름: 매퍼 SQL · 보내는 값 → 받는 필드 → 컬럼 · 400 가능
  const df = []; for (const u of T.UNITS) u.m.forEach((m, mi) => { if (m.sql || m.send || m.flow || m.warn || m.risk) df.push([u, mi, m]); });
  if (df.length){
    for (const [u, mi, m] of df){ T.selectUnit(u.i, mi, false); const h = els['#insp'].innerHTML;
      if ((m.sql && !/SQL 문장/.test(h)) || (m.send && !/보내는 값 → 받는 필드 → 컬럼/.test(h)) || (m.flow && !/받는 값 → 컬럼/.test(h)) || ((m.warn || m.risk) && !/400 가능/.test(h))) throw new Error('설명 패널에 데이터 흐름이 없다: ' + u.name + '.' + m.n); }
    for (const u of T.UNITS.filter(u => u.kind === 'table')) T.selectUnit(u.i, u.m.length ? 0 : null, false);
    T.draw(clock += 16);
    console.log(`데이터 흐름: 테이블 ${T.UNITS.filter(u => u.kind === 'table').length}개 · SQL 을 쓰는 메서드 ${df.filter(x => x[2].sql).length}개 · 필드를 맞춘 호출 ${df.filter(x => x[2].send).length}개 · 400 가능 ${df.filter(x => x[2].warn).length}곳`);
    T.clearAll();
  }
  if (T.TREND){          // 추이: 요약, 패널(시간별 · 일별 · 막대 고르기), API 설명에 붙는 추이
    const R = T.TREND, count = g => [...g.all.values()].reduce((a,v) => a + v.n, 0);
    console.log(`추이: ${R.first} ~ ${R.last} · 쌓은 기록 ${R.sources} · 시간별 ${R.H.all.size}묶음 · 일별 ${R.D.all.size}묶음(요청 ${count(R.D)}) · 견준 것 ${R.changes.length}건 (${[...new Set(R.changes.map(c => c.st))].join(', ')})`);
    if (!/추이 보기/.test(els['#rtbox'].innerHTML)) throw new Error('요약에 추이로 들어가는 단추가 없다');
    T.showTrend(); step(20);
    if (!T.state.trend || !/달라진 곳/.test(els['#trace'].innerHTML) || (R.H.all.size + R.D.all.size && !/<svg/.test(els['#trace'].innerHTML))) throw new Error('추이 패널이 그려지지 않았다');
    for (const g of ['d', 'h']){ T.trendGrid(g); const G = g === 'd' ? R.D : R.H; for (const i of [...G.all.keys()].slice(0, 6)){ T.trendPick(i); if (!/오류가 난 곳/.test(els['#trace'].innerHTML)) throw new Error('고른 시각의 목록이 없다'); T.trendPick(i); } T.draw(clock += 16); }
    for (const c of R.changes.slice(0, 20)){ T.selectUnit(c.u, c.mi, false); if (!/추이 <em>/.test(els['#insp'].innerHTML)) throw new Error('설명 패널에 추이가 없다: ' + c.route); }
    T.clearAll(); if (T.state.trend) throw new Error('추이 보기가 닫히지 않았다');
  } else console.log('추이 파일 없음 (atlas-trend.json)');
  await T.checkChanges();
  if (T.CHG && T.CHG.byUnit.size){          // 최근 변경: 커밋이 건드린 유닛의 설명에 그 커밋이 나온다
    console.log(`최근 변경: 커밋 ${T.CHG.commits.length}개 · 커밋이 붙은 유닛 ${T.CHG.byUnit.size}개`);
    for (const ui of [...T.CHG.byUnit.keys()].slice(0, 20)){ T.selectUnit(ui, null, false); if (!/최근 변경 <em>/.test(els['#insp'].innerHTML)) throw new Error('설명 패널에 최근 변경이 없다: ' + T.UNITS[ui].name); }
    T.clearAll();
  } else console.log('최근 변경 없음 (atlas-changes.json 이 없거나 지도 안 파일을 건드린 커밋이 없다)');
  const words = [...new Set(T.UNITS.filter(u => u.file).slice(0, 400).map(u => u.name))].filter((_, i) => i % 97 === 0).slice(0, 5);
  for (const w of words){ const h = T.search(w, 8); if (!h.some(x => T.UNITS[x.u].name === w)) throw new Error('이름으로 찾지 못했다: ' + w + ' → ' + h.map(x => T.UNITS[x.u].name).join(', ')); }
  T.runFreeSearch('로그인 오류'); step(40); T.draw(clock += 16); T.clearAll();
  console.log('이름 검색 ' + words.length + '건 일치 · 자유 검색 통과');
  const t0 = Date.now(); T.load(10); step(3); T.cam.z = T.fitZ; T.draw(clock += 16);
  console.log(`규모 시험 ×10: 유닛 ${T.UNITS.length} · 연결 ${T.EDGES.length} · ${Date.now() - t0}ms`);
  T.load(1); step(2);
  console.log('통과');
})().catch(e => { console.error('실패:', e.stack || e); process.exit(1); });

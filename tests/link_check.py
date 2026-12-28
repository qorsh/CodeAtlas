#!/usr/bin/env python3
"""여러 제품을 한 지도에 넣었을 때 호출이 맞는 서버에 붙는지 본다.

  python3 tests/link_check.py

시험용 프로젝트 셋(fixtures/shop · fixtures/booking · fixtures/backoffice)을 임시 작업 공간에 넣고 분석한다.
  · 쇼핑 주문 서버와 예약 서버에는 같은 경로(GET /api/orders/{id})가 있다. 각 제품의 웹은 자기 서버에 붙어야 한다.
  · 관리자 화면은 그 경로만 부른다. 근거가 없으니 선을 긋지 않고 '확인이 필요한 호출'로 남아야 한다. 설정에 적으면 풀린다.
  · 결제 서버는 두 제품이 함께 쓴다. 지도에는 하나만 있어야 한다.
  · 레거시 ERP 는 소스가 없다. 등록하기 전에는 '지도에 없는 주소'로, 등록한 뒤에는 시스템 하나로 나와야 한다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(name, ok, detail=''):
    print(('  통과  ' if ok else '  실패  ') + name + (f'  ← {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


def atlas(cfg, *args):
    r = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"atlas.py {' '.join(args)} 실패\n{r.stdout}\n{r.stderr}")
    return r.stdout


def load(ws):
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    units = [r for r in recs if r['rt'] == 'unit']
    http = {}
    for e in recs:
        if e['rt'] == 'edge' and e['k'] == 'http':
            http.setdefault((units[e['s']]['sys'], units[e['t']]['sys']), []).extend(e['routes'])
    return recs[0], units, http


def edit(cfg, fn):
    doc = json.load(open(cfg, encoding='utf-8'))
    fn(doc)
    json.dump(doc, open(cfg, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)


with tempfile.TemporaryDirectory() as ws:
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check')
    for name in ('shop', 'booking', 'backoffice'):
        atlas(cfg, 'add', os.path.join(REPO, 'fixtures', name))
    dup = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'add', os.path.join(REPO, 'fixtures', 'shop'), '--name', 'again'], capture_output=True, text=True)
    check('같은 폴더를 두 번 넣으면 막는다', dup.returncode != 0 and '이미 추가된' in dup.stderr + dup.stdout)

    print('1) 설정 없이')
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    check('쇼핑 웹 → 주문 서버 (겹치는 경로 포함)', 'GET /api/orders/{id}' in http.get(('web', 'order-service'), []), http.get(('web', 'order-service')))
    check('쇼핑 웹은 예약 서버에 붙지 않는다', ('web', 'booking-server') not in http)
    check('예약 웹 → 예약 서버 (겹치는 경로 포함)', 'GET /api/orders/{order_id}' in http.get(('booking-web', 'booking-server'), []), http.get(('booking-web', 'booking-server')))
    check('예약 웹은 주문 서버에 붙지 않는다', ('booking-web', 'order-service') not in http)
    check('주소를 고르는 식으로 시작하는 호출도 잡는다 (`${base()}/…`)', 'DELETE /api/bookings/{booking_id}' in http.get(('booking-web', 'booking-server'), []), http.get(('booking-web', 'booking-server')))
    check('관리자 화면은 어느 서버에도 붙지 않는다', not any(a == 'backoffice' for a, _ in http), [k for k in http if k[0] == 'backoffice'])
    pend = [p for p in meta.get('pending', []) if units[p['u']]['sys'] == 'backoffice']
    check('관리자 화면의 호출이 확인 필요로 남는다', len(pend) == 1 and sorted(c[0] for c in pend[0]['cands']) == ['booking-server', 'order-service'], meta.get('pending'))
    by1 = {x['id']: x for x in json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']['diag']['systems']}
    check('Retrofit 인터페이스(앱)를 API 를 내주는 쪽으로 잘못 읽지 않는다', by1['mobile']['routes'] == 0 and by1['mobile']['linked'] >= 2, by1.get('mobile'))
    app = [s for s in meta['systems'] if s['id'] == 'booking_app']
    check('Flutter 앱이 시스템 하나로 잡히고 앱 이름으로 표시된다 (안의 android·ios 껍데기는 따로 잡지 않는다)', len(app) == 1 and app[0]['name'] == '예약' and app[0]['sub'] == 'Flutter · Dart'
          and not any(s['id'] in ('android', 'ios', 'booking-android', 'booking-ios') for s in meta['systems']), [s['id'] for s in meta['systems']])
    dart = {u['name']: u for u in units if u['sys'] == 'booking_app'}
    check('Dart: 클래스·위젯·최상위 함수와 메서드(화살표 함수, 게터, 본문 없는 선언)를 읽는다', {'BookingApp', 'BookingApi', 'BookingClient', 'Booking', 'BookingListPage', '_BookingListPageState', 'main'} <= set(dart)
          and {'fetchBookings', 'fetchBooking', 'cancel'} <= {m['n'] for m in dart['BookingApi'].get('m', [])} and 'title' in {m['n'] for m in dart['_BookingListPageState'].get('m', [])}
          and [m['n'] for m in dart['BookingClient'].get('m', [])] == ['create'] and dart['BookingListPage']['kind'] == 'view', {k: [m['n'] for m in v.get('m', [])] for k, v in dart.items()})
    calls = {u['name']: sorted(r for m in u.get('m', []) for _, _, r in m.get('h', [])) for u in units if u['sys'] == 'booking_app'}
    check('Flutter: dio · http(Uri.parse) · Retrofit 방식 호출이 서버 API 에 이어진다', calls.get('BookingApi') == ['DELETE /api/bookings/{booking_id}', 'GET /api/bookings', 'GET /api/bookings/{booking_id}']
          and calls.get('BookingClient') == ['POST /api/bookings'], calls)
    check('결제 서버는 하나이고 두 제품이 부른다', ('order-service', 'payment-service') in http and ('booking-server', 'payment-service') in http
          and sum(1 for s in meta['systems'] if s['id'].endswith('payment-service')) == 1)
    off = {o['host']: o for o in meta.get('offmap', [])}
    check('레거시 주소가 지도에 없는 주소로 잡힌다', 'erp.legacy.example' in off and sorted(off['erp.legacy.example']['systems']) == ['booking-server', 'booking-web'], meta.get('offmap'))

    print('2) 레거시 등록 + 관리자 화면이 부르는 서버 지정')
    edit(cfg, lambda d: (d.update(external=[dict(id='erp', name='레거시 ERP', hosts=['erp.legacy.example'])]), d['link'].update(calls={'backoffice': ['booking-server']})))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    erp = [u for u in units if u['sys'] == 'erp']
    check('레거시가 시스템 하나, 유닛 하나로 나온다', len(erp) == 1 and any(s['id'] == 'erp' and s.get('ext') for s in meta['systems']))
    apis = sorted(m['route'] for m in (erp[0].get('m', []) if erp else []))
    check('레거시 유닛에 우리가 부르는 API 가 모인다', apis == ['GET /erp/notices', 'GET /erp/rooms', 'GET /erp/rooms/{room_id}', 'POST /erp/reservations'], apis)
    check('예약 서버와 예약 웹이 같은 레거시로 이어진다', ('booking-server', 'erp') in http and ('booking-web', 'erp') in http, [k for k in http if k[1] == 'erp'])
    check('등록한 주소는 지도에 없는 주소에서 빠진다', 'erp.legacy.example' not in [o['host'] for o in meta.get('offmap', [])], meta.get('offmap'))    # tree-sitter 가 없으면 건너뛴 Go 서버의 주소가 남는 것은 맞는 동작이다
    check('관리자 화면 → 예약 서버 (설정)', http.get(('backoffice', 'booking-server')) == ['GET /api/orders/{order_id}'] and not meta.get('pending'), (http.get(('backoffice', 'booking-server')), meta.get('pending')))
    check('실행 결과에 레거시 호출 수가 나온다', '레거시 레거시 ERP: 이쪽으로 보내는 호출 4개' in out, out[-400:])

    print('3) 잇지 않을 서버 지정')
    edit(cfg, lambda d: d['link'].update(calls={}, never={'backoffice': ['booking-server']}))
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    check('관리자 화면 → 주문 서버 (예약 서버를 뺐으므로)', ('backoffice', 'order-service') in http and ('backoffice', 'booking-server') not in http, [k for k in http if k[0] == 'backoffice'])

    print('4) 서버 주소 지정: 개발·운영 서버는 코드가 같고 주소만 다르다')
    edit(cfg, lambda d: (d['link'].update(never={}), [s.update(hosts=['payment-service']) for s in d['systems'] if s['id'] == 'payment-service'],
                         [s.update(hosts=['api.booking.example', 'dev-api.booking.example']) for s in d['systems'] if s['id'] == 'booking-server']))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    seen = {h['host']: h for h in meta.get('hosts_seen', [])}
    check('주소의 주인이 표시된다 (포트가 달라도)', seen.get('payment-service:8000', {}).get('owner') == 'payment-service', seen)
    check('개발 주소와 운영 주소가 같은 서버 하나를 가리킨다', seen.get('dev-api.booking.example', {}).get('owner') == 'booking-server' and seen.get('api.booking.example', {}).get('owner') == 'booking-server'
          and sum(1 for s in meta['systems'] if s['id'] == 'booking-server') == 1, seen)

with tempfile.TemporaryDirectory() as ws:
    print('5) 웹과 서버가 저마다 다른 폴더(저장소)일 때')
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-split')
    for path in ('shop/web', 'shop/order-service', 'booking/booking-web', 'booking/booking-server'):
        atlas(cfg, 'add', os.path.join(REPO, 'fixtures', path))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    check('쇼핑 웹 → 주문 서버 (주로 부르는 서버로 판단)', 'GET /api/orders/{id}' in http.get(('web', 'order-service'), []) and ('web', 'booking-server') not in http, sorted(http))
    check('예약 웹 → 예약 서버 (주로 부르는 서버로 판단)', 'GET /api/orders/{order_id}' in http.get(('booking-web', 'booking-server'), []) and ('booking-web', 'order-service') not in http, sorted(http))
    check('판단 근거가 실행 결과에 나온다', '코드에 적힌 주소 1 · 주로 부르는 서버(추정) 1' in out, out[-1500:])      # 예약 웹은 주소를 골라 쓰는 호출에서 자기 서버의 주소를 알 수 있다

def web(folder, name, body):
    os.makedirs(os.path.join(folder, name, 'src'))
    open(os.path.join(folder, name, 'package.json'), 'w').write('{"name": "%s", "dependencies": {"react": "18.3.1"}}' % name)
    open(os.path.join(folder, name, 'src', 'api.ts'), 'w', encoding='utf-8').write(body)


with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('6) 연결 진단과 접두어 맞춤')
    # 게이트웨이가 경로 앞에 /gw 를 붙인다: 호출이 API 보다 길다
    web(src, 'gw-web', """
export const a = (id: number) => fetch(`/gw/api/orders/${id}`);
export const b = () => fetch('/gw/api/orders', { method: 'POST' });
export const c = (id: number) => fetch(`/gw/api/orders/${id}/cancel`, { method: 'POST' });
""")
    # 기준 주소에 /api 가 들어 있다: 호출이 API 보다 짧다
    web(src, 'short-web', """
import axios from 'axios';
const api = axios.create({ baseURL: process.env.API });
export const a = (id: number) => api.get(`/orders/${id}`);
export const b = () => api.post('/orders');
export const c = (id: number) => api.post(`/orders/${id}/cancel`);
""")
    # 어느 API 와도 맞지 않는다
    web(src, 'lost-web', """
import axios from 'axios';
export const a = () => axios.get('/v9/alpha/list');
export const b = () => axios.get('/v9/beta/list');
export const c = () => axios.post('/v9/gamma/save');
""")
    # 조각 하나짜리 경로들: /payments/{id} 처럼 무엇이든 받는 라우트에 접두어를 붙여 맞춰서는 안 된다
    web(src, 'junk-web', """
import axios from 'axios';
export const a = () => axios.get('/aaa');
export const b = () => axios.get('/bbb');
export const c = () => axios.get('/ccc');
""")
    # 서버 주소는 적혀 있는데 호출 방식을 읽지 못하는 앱(quiet) · 요청을 보내는 꼴은 알지만 주소를 읽지 못하는 앱(vague)
    for name, call in (('quiet', 'Courier.dispatch(base, path())'), ('vague', 'Request.Builder().url(base + path()).build()')):
        os.makedirs(os.path.join(src, f'{name}-app', 'src', 'main', 'kotlin', name))
        open(os.path.join(src, f'{name}-app', 'build.gradle.kts'), 'w').write('')
        open(os.path.join(src, f'{name}-app', 'src', 'main', 'kotlin', name, 'Net.kt'), 'w', encoding='utf-8').write(
            'package %s\n\nclass Net {\n    val base = "https://api.shop.example"\n    fun orders() = %s\n    fun path() = listOf("orders").joinToString("/")\n}\n' % (name, call))
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-diag')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'shop', 'order-service'))
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'shop', 'payment-service'))
    for name in ('gw-web', 'short-web', 'lost-web', 'junk-web', 'quiet-app', 'vague-app'):
        atlas(cfg, 'add', os.path.join(src, name))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    diag = json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']['diag']
    by = {x['id']: x for x in diag['systems']}
    pf = {(p['frm'], p['kind'], p['prefix']): p['n'] for p in diag['prefixes']}
    check('호출 앞에 붙은 접두어를 떼고 잇는다 (/gw)', len(http.get(('gw-web', 'order-service'), [])) == 3 and pf.get(('gw-web', 'strip', '/gw')) == 3, (http.get(('gw-web', 'order-service')), pf))
    check('호출에 빠진 접두어를 붙여 잇는다 (/api)', len(http.get(('short-web', 'order-service'), [])) == 3 and pf.get(('short-web', 'add', '/api')) == 3, (http.get(('short-web', 'order-service')), pf))
    check('맞지 않는 호출은 잇지 않고 진단에 남긴다', not any(a == 'lost-web' for a, _ in http) and by['lost-web']['calls'] == 3 and by['lost-web']['linked'] == 0 and by['lost-web']['unmatched'] == 3
          and 'GET /v9/alpha/list' in by['lost-web']['call_ex'], by.get('lost-web'))
    check('무엇이든 받는 라우트에는 접두어를 붙여 맞추지 않는다', not any(a == 'junk-web' for a, _ in http) and not any(p['frm'] == 'junk-web' for p in diag['prefixes']), ([k for k in http if k[0] == 'junk-web'], diag['prefixes']))
    check('주소는 적혀 있는데 호출이 안 잡힌 앱을 알린다', by['quiet-app']['calls'] == 0 and by['quiet-app']['hosts'] == 1 and '호출 방식을 아직 읽지 못하는 것으로 보입니다' in out, (by.get('quiet-app'), out[-600:]))
    check('요청을 보내는데 주소를 읽지 못한 호출은 개수와 자리를 알린다', by['vague-app']['calls'] == 0 and by['vague-app']['unread_calls'] == 1 and by['vague-app']['unread_ex'][0]['line'] == 5 and '읽지 못한 호출 1' in out, (by.get('vague-app'), out[-600:]))
    check('시스템별 집계가 맞다', by['order-service']['routes'] == 3 and by['gw-web']['linked'] == 3 and by['short-web']['linked'] == 3, by)
    check('실행 결과에 진단이 나온다', '연결 진단' in out and '어느 API 와도 경로가 맞지 않습니다' in out and '/gw 를 떼면' in out, out[-700:])
    full = atlas(cfg, 'diagnose')
    check('diagnose 명령이 같은 내용을 보여 준다', '못 이은 호출 예' in full and 'API 예' in full, full[-400:])

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    web(src, 'only-web', """
import axios from 'axios';
export const a = () => axios.get('/api/one');
export const b = () => axios.get('/api/two');
export const c = () => axios.get('/api/three');
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-noroutes')
    atlas(cfg, 'add', os.path.join(src, 'only-web'))
    out = atlas(cfg, 'sync')
    check('서버 API 를 하나도 못 읽으면 그렇게 알린다', '서버가 내주는 API 를 하나도 읽지 못했습니다' in out, out[-500:])

def put(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write(text)


with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('7) 한 폴더에 서버·Android·iOS 가 함께 있고, 앱이 경로를 문자열로 들고 있는 경우')
    put(os.path.join(src, 'Server', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'Server', 'src', 'main', 'java', 'demo', 'board', 'BoardController.java'), """package demo.board;

import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RequestMapping;

@Controller
public class BoardController {
    @RequestMapping("/board/listData.do")
    public String listData() { return "jsonView"; }

    @RequestMapping(value = "/board/viewData.do")
    public String viewData() { return "jsonView"; }

    @RequestMapping("/board/saveAction.do")
    public String saveAction() { return "jsonView"; }

    @RequestMapping("/user/loginAction.do")
    public String loginAction() { return "jsonView"; }
}
""")
    put(os.path.join(src, 'Android', 'build.gradle'))
    put(os.path.join(src, 'Android', 'app', 'src', 'main', 'AndroidManifest.xml'), '<manifest/>')
    put(os.path.join(src, 'Android', 'app', 'src', 'main', 'java', 'demo', 'app', 'BoardApi.java'), """package demo.app;

import java.util.Map;

public class BoardApi {
    static final String SERVER_URL = "https://m.demo.example";
    static final String URL_LOGIN = "/user/loginAction.do";

    String listUrl(Map<String, String> params) {
        String page = params.get("page");
        String size = params.get("size");
        String keyword = params.get("keyword");
        return SERVER_URL + "/board/listData.do?page=" + page + "&size=" + size + "&keyword=" + keyword;
    }

    String viewUrl(Map<String, String> params) {
        return SERVER_URL + "/board/viewData.do" + "?id=" + params.get("id");
    }

    String loginUrl() { return SERVER_URL + URL_LOGIN; }
}
""")
    put(os.path.join(src, 'iOS', 'Demo.xcodeproj', 'project.pbxproj'))
    put(os.path.join(src, 'iOS', 'Demo', 'BoardAPI.swift'), """import Foundation

struct ServerInfo {
    static let baseURL = "https://m.demo.example"
}

enum BoardPath {
    static let list = "board/listData.do"
    static let save = "/board/saveAction.do"
}

final class BoardAPI {
    func loadList(completion: @escaping (Data?) -> Void) {
        let url = URL(string: "\\(ServerInfo.baseURL)/\\(BoardPath.list)")!
        URLSession.shared.dataTask(with: url) { data, _, _ in completion(data) }.resume()
    }

    func login() {
        var request = URLRequest(url: URL(string: ServerInfo.baseURL + "/user/loginAction.do")!)
        request.httpMethod = "POST"
        URLSession.shared.dataTask(with: request).resume()
    }
}
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-mobile')
    atlas(cfg, 'add', src, '--name', 'mono')
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    by = {x['id']: x for x in json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']['diag']['systems']}
    check('Android: 주소에 더해 쓰는 경로와 상수에 둔 경로가 서버 API 에 이어진다', sorted(http.get(('android', 'server'), [])) == ['ALL /board/listData.do', 'ALL /board/viewData.do', 'ALL /user/loginAction.do'], http.get(('android', 'server')))
    check('Android: map.get("page") 같은 것은 호출로 세지 않는다', by['android']['calls'] == 3 and by['android']['unmatched'] == 0, by.get('android'))
    check('iOS: 상수에 모아 둔 경로(슬래시 없이 시작하는 것 포함)가 서버 API 에 이어진다', sorted(http.get(('ios', 'server'), [])) == ['ALL /board/listData.do', 'ALL /board/saveAction.do', 'ALL /user/loginAction.do'], http.get(('ios', 'server')))
    check('진단에 문제가 없다고 나온다', '연결 진단' not in out, out[-500:])
    # 예전에 등록된 앱(그물이 꺼져 있던 설정)도 다음 분석 때 켜진다
    edit(cfg, lambda d: [s.update(rules=[r for r in s['rules'] if r != 'client-slash-literal']) for s in d['systems'] if s.get('rules')])
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    check('예전에 등록된 앱에도 다음 분석 때 적용된다', '경로 문자열도 호출 후보로 읽게 했습니다' in out and ('ios', 'server') in http and ('android', 'server') in http, out[-500:])

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    # 앱이 부르는 경로가 서버에 없는 경우: 경로처럼 생긴 문자열을 예로 보여 줘야 한다
    put(os.path.join(src, 'Server', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'Server', 'src', 'main', 'java', 'demo', 'A.java'), 'package demo;\nimport org.springframework.web.bind.annotation.*;\n@RestController\npublic class A {\n    @GetMapping("/admin/list.do")\n    public String list() { return ""; }\n'
        '    @GetMapping("/admin/view.do")\n    public String view() { return ""; }\n    @PostMapping("/admin/save.do")\n    public String save() { return ""; }\n}\n')
    put(os.path.join(src, 'iOS', 'Demo.xcodeproj', 'project.pbxproj'))
    put(os.path.join(src, 'iOS', 'Demo', 'Paths.swift'), 'enum Paths {\n    static let base = "https://m.demo.example"\n    static let a = "/mobile/main.do"\n    static let b = "/mobile/login.do"\n    static let c = "/mobile/notice/list.do"\n}\n')
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-mobile-miss')
    atlas(cfg, 'add', src, '--name', 'mono')
    out = atlas(cfg, 'sync')
    check('앱의 경로가 서버에 없으면 경로 문자열의 예를 보여 준다', '경로로 보이는 문자열이 3개 있지만 어느 API 와도 맞지 않습니다' in out and '/mobile/main.do' in out, out[-700:])
    finds = {f['id']: f['kind'] for f in json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']['findings']}
    check('요청을 처리하는 곳은 있는데 부르는 곳이 없는 서버를 알린다', finds.get('server') == 'no-callers' and finds.get('ios') == 'maybe' and 'API 3개를 내주는데 부르는 곳을 하나도 찾지 못했습니다' in out, (finds, out[-500:]))

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('8) JAX-RS 서버, 그리고 규칙이 없는 방식으로 쓴 서버')
    put(os.path.join(src, 'main-api', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'main-api', 'src', 'main', 'java', 'demo', 'MainResource.java'), """package demo;

import javax.ws.rs.GET;
import javax.ws.rs.POST;
import javax.ws.rs.Path;

@Path("/main")
public class MainResource {
    @POST
    @Path("/items")
    public String items() { return ""; }

    @GET
    @Path("/logout")
    public String logout() { return ""; }

    @GET
    public String index() { return ""; }
}
""")
    # 클래스에 @Path 가 없고 메서드에만 있는 꼴 (기준 경로를 설정 파일에서 정하는 서버)
    put(os.path.join(src, 'main-api', 'src', 'main', 'java', 'demo', 'NoticeResource.java'), """package demo;

import javax.ws.rs.POST;
import javax.ws.rs.Path;
import javax.ws.rs.Produces;
import javax.ws.rs.core.MediaType;

public class NoticeResource {
    @POST
    @Path("/notice/list")
    @Produces({ MediaType.APPLICATION_JSON })
    public String list() { return ""; }
}
""")
    # HTTP 메서드 어노테이션 없이 @Path 만 쓴 꼴: 기본 규칙은 읽지 않고, 읽지 못한 꼴로 알려야 한다
    put(os.path.join(src, 'main-api', 'src', 'main', 'java', 'demo', 'ReportResource.java'), """package demo;

import javax.ws.rs.Path;
import javax.ws.rs.Produces;

@Path("/report")
public class ReportResource {
    @Path("/daily")
    @Produces("application/json")
    public String daily() { return ""; }

    @Path("/weekly")
    @Produces("application/json")
    public String weekly() { return ""; }

    @Path("/monthly")
    @Produces("application/json")
    public String monthly() { return ""; }
}
""")
    # 경로가 아닌데 슬래시가 든 문자열: 읽지 못한 꼴에 올라오면 안 된다
    put(os.path.join(src, 'main-api', 'src', 'main', 'java', 'demo', 'Misc.java'), """package demo;

import java.net.URL;

public class Misc {
    @Headers("Content-Type:application/json")
    public void a() throws Exception { new URL("file:/C:/work/tmp/a.wsdl"); Text.bind("txt:가/나"); }

    @Headers("Content-Type:application/json")
    public void b() throws Exception { new URL("file:/C:/work/tmp/b.wsdl"); Text.bind("txt:다/라"); }

    @Headers("Content-Type:application/json")
    public void c() throws Exception { new URL("file:/C:/work/tmp/c.wsdl"); Text.bind("txt:A/B"); }
}
""")
    put(os.path.join(src, 'push-api', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'push-api', 'src', 'main', 'java', 'demo', 'PushHandlers.java'), """package demo;

public class PushHandlers {
    @Endpoint("/push/list")
    public String list() { return ""; }

    @Endpoint("/push/send")
    public String send() { return ""; }

    @Endpoint("/push/read")
    public String read() { return ""; }
}
""")
    web(src, 'portal', """
export const a = () => fetch('/ctx/main/items', { method: 'POST' });
export const b = () => fetch('/ctx/main/logout');
export const c = () => fetch('/ctx/main');
export const d = () => fetch('/push/list');
export const e = () => fetch('/push/send', { method: 'POST' });
export const f = () => fetch('/push/read');
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-unread')
    for name in ('main-api', 'push-api', 'portal'):
        atlas(cfg, 'add', os.path.join(src, name))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    summary = json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']
    check('JAX-RS: 클래스의 @Path 와 메서드의 @GET·@POST·@Path 를 읽는다', sorted(http.get(('portal', 'main-api'), [])) == ['GET /main', 'GET /main/logout', 'POST /main/items'], http.get(('portal', 'main-api')))
    un = {(x['sys'], x['kind'], x['name']): x for x in summary.get('unread', [])}
    auto = {a['id']: a for a in summary.get('auto', [])}
    a = auto.get('push-api|ann|Endpoint|0')
    check('자가 수리: 규칙이 없는 어노테이션을 API 로 보니 호출이 이어져서 스스로 읽는다', bool(a) and a['role'] == 'provide' and a['n'] == 3 and a['gain'] == 3 and len(http.get(('portal', 'push-api'), [])) == 3
          and ('push-api', 'ann', 'Endpoint') not in un and '스스로 읽은 꼴' in out, (summary.get('auto'), http.get(('portal', 'push-api'))))
    # 스스로 읽지 않게 끄면 읽지 못한 꼴로 돌아간다
    edit(cfg, lambda d: d['link'].update(auto_off=['push-api|ann|Endpoint|0']))
    atlas(cfg, 'sync')
    s2 = json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']
    x = next((x for x in s2.get('unread', []) if (x['sys'], x['name']) == ('push-api', 'Endpoint')), None)
    check('끄면 스스로 읽지 않고 읽지 못한 꼴로 남는다', bool(x) and x['n'] == 3 and x['hint'] == 'provide' and not s2.get('auto') and ('portal', 'push-api') not in load(ws)[2], (s2.get('unread'), s2.get('auto')))
    edit(cfg, lambda d: d['link'].update(auto_off=[], ignore_patterns=['push-api|ann|Endpoint|0']))
    atlas(cfg, 'sync')
    s3 = json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']
    check('무시한 꼴은 읽지도, 목록에 올리지도 않는다', not s3.get('auto') and not any(x['name'] == 'Endpoint' for x in s3.get('unread', [])), (s3.get('unread'), s3.get('auto')))
    edit(cfg, lambda d: d['link'].update(ignore_patterns=[]))
    atlas(cfg, 'sync')
    routes = sorted(m['route'] for u in units if u['sys'] == 'main-api' for m in u.get('m', []) if m.get('route'))
    check('JAX-RS: 클래스에 @Path 가 없어도 메서드의 @POST·@Path 로 읽는다', 'POST /notice/list' in routes, routes)
    rp = un.get(('main-api', 'ann', 'Path'))
    check('@Path 만 있고 HTTP 메서드 어노테이션이 없는 꼴은 읽지 못한 꼴로 알린다', bool(rp) and rp['n'] == 3 and dict(rp['beside']).get('Produces') == 3 and not any('/report' in r for r in routes), (rp, routes))
    check('이미 읽은 것은 읽지 못한 꼴에 넣지 않는다', not any(k[2] in ('GET', 'POST', 'fetch') for k in un), list(un))
    check('경로가 아닌 문자열(헤더, 파일 주소, 한글 문구)은 읽지 못한 꼴에 넣지 않는다', not any(k[2] in ('Headers', 'URL', 'Text.bind') for k in un), list(un))
    check('diagnose 가 읽지 못한 꼴을 보여 준다', '읽지 못한 꼴' in atlas(cfg, 'diagnose') and '어노테이션 @Path' in atlas(cfg, 'diagnose'))

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('9) 클래스에 기준 경로가 없고 같은 경로가 여러 클래스에 있는 서버')

    def resource(name, paths):
        body = ''.join(f'    @POST\n    @Path("/{p}")\n    public String {p}() {{ return ""; }}\n\n' for p in paths)
        put(os.path.join(src, 'hub', 'src', 'main', 'java', 'demo', name + '.java'), f'package demo;\n\nimport javax.ws.rs.POST;\nimport javax.ws.rs.Path;\n\npublic class {name} {{\n{body}}}\n')

    put(os.path.join(src, 'hub', 'pom.xml'), '<project/>')
    resource('OrderResource', ['list', 'detail', 'approve'])          # approve 는 여기에만 있다
    resource('StockResource', ['list', 'detail', 'adjust', 'save'])   # adjust 는 여기에만 있다
    resource('FleetResource', ['list', 'detail', 'save'])             # 여기에만 있는 경로가 없다: 이름으로 골라야 한다
    web(src, 'console', """
const post = (p: string) => fetch(p, { method: 'POST' });
export const a1 = () => post('/ctx/order/list');
export const a2 = () => post('/ctx/order/detail');
export const a3 = () => post('/ctx/order/approve');
export const b1 = () => post('/ctx/stock/list');
export const b2 = () => post('/ctx/stock/detail');
export const b3 = () => post('/ctx/stock/adjust');
export const c1 = () => post('/ctx/fleet/list');
export const c2 = () => post('/ctx/fleet/detail');
export const c3 = () => post('/ctx/fleet/save');
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-classes')
    atlas(cfg, 'add', os.path.join(src, 'hub'))
    atlas(cfg, 'add', os.path.join(src, 'console'))
    out = atlas(cfg, 'sync')
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    us = [r for r in recs if r['rt'] == 'unit']
    to = {us[e['t']]['name']: sorted(e['routes']) for e in recs if e['rt'] == 'edge' and e['k'] == 'http'}
    check('다른 호출이 하나뿐인 후보로 간 클래스를 고른다', to.get('OrderResource') == ['POST /approve', 'POST /detail', 'POST /list'] and to.get('StockResource') == ['POST /adjust', 'POST /detail', 'POST /list'], to)
    check('그런 근거가 없으면 접두어가 이름에 든 클래스를 고른다', to.get('FleetResource') == ['POST /detail', 'POST /list', 'POST /save'], to)
    check('근거가 있으면 추정으로 표시하지 않는다', '추정했습니다' not in out and not any(e.get('guess') for e in recs if e['rt'] == 'edge'), out[-600:])

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('10) 자가 수리: 서버 쪽을 읽고 나면 그것을 부르는 쪽도 읽는다')
    put(os.path.join(src, 'push-api', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'push-api', 'src', 'main', 'java', 'demo', 'PushHandlers.java'),
        'package demo;\n\npublic class PushHandlers {\n' + ''.join(f'    @Endpoint("/push/{n}")\n    public String {n}() {{ return ""; }}\n\n' for n in ('list', 'send', 'read', 'devices')) + '}\n')
    put(os.path.join(src, 'caller', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'caller', 'src', 'main', 'java', 'demo', 'PushGateway.java'),
        'package demo;\n\npublic class PushGateway {\n    private final Remote remote = new Remote();\n\n' + ''.join(f'    public String {n}() {{ return remote.send("push/{n}", null); }}\n' for n in ('list', 'send', 'read')) + '}\n')
    web(src, 'portal', """
export const a = () => fetch('/push/list');
export const b = () => fetch('/push/devices');
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-selfrepair')
    for name in ('push-api', 'caller', 'portal'):
        atlas(cfg, 'add', os.path.join(src, name))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    auto = {a['id']: a for a in json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary'].get('auto', [])}
    check('어노테이션 꼴을 API 정의로, 그다음 호출 꼴을 API 호출로 받아들인다', auto.get('push-api|ann|Endpoint|0', {}).get('role') == 'provide' and auto.get('caller|call|remote.send|0', {}).get('role') == 'consume'
          and len(http.get(('caller', 'push-api'), [])) == 3 and len(http.get(('portal', 'push-api'), [])) == 2, (auto, sorted(http)))
    edit(cfg, lambda d: d.update(self_repair=False))
    atlas(cfg, 'sync')
    check('설정에서 자가 수리를 끄면 받아들이지 않는다', not load(ws)[2] and not json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary'].get('auto'))

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('11) 서버 구성: 웹서버 · WAS 를 거쳐 들어가는 호출')
    # 앱은 웹서버의 주소로 부르고, 경로 앞에는 WAS 의 컨텍스트 경로(/shop)가 붙는다. 서버 코드는 주소도 /shop 도 모른다
    web(src, 'front-web', """
export const a = (id: number) => fetch(`https://m.front.example/shop/api/orders/${id}`);
export const b = () => fetch('https://m.front.example/shop/api/orders', { method: 'POST' });
export const c = (id: number) => fetch(`https://m.front.example/shop/api/orders/${id}/cancel`, { method: 'POST' });
export const logo = () => fetch('https://static.front.example/assets/logo');
""")
    # 같은 웹서버의 개발 주소로 부르는 앱
    web(src, 'stage-web', """
export const a = (id: number) => fetch(`https://dev-m.front.example:8443/shop/api/orders/${id}`);
""")
    # 서버 둘 앞에 있는 게이트웨이로 부르는 앱
    web(src, 'gate-web', """
export const drop = (id: number) => fetch(`https://gw.corp.example/api/bookings/${id}`, { method: 'DELETE' });
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-infra')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'shop', 'order-service'))
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'booking', 'booking-server'))
    for name in ('front-web', 'stage-web', 'gate-web'):
        atlas(cfg, 'add', os.path.join(src, name))
    edit(cfg, lambda d: d.update(infra=[
        dict(id='web-front', kind='web', name='앞단 웹서버', product='Nginx', hosts=['m.front.example', 'dev-m.front.example:8443'],
             host_info={'m.front.example': {'env': '운영'}, 'dev-m.front.example:8443': {'env': '개발', 'note': '사내망'}}, to=['was-front']),
        dict(id='was-front', kind='was', name='주문 WAS', product='Tomcat', hosts=['10.20.0.5:8080'], path=['/shop'], to=['order-service']),
        dict(id='static-web', kind='web', name='정적 파일 서버', hosts=['static.front.example']),
        dict(id='gate', kind='gw', name='사내 게이트웨이', hosts=['gw.corp.example'], to=['order-service', 'booking-server', 'no-such-system'])]))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    sysd = {s['id']: s for s in meta['systems']}
    check('웹서버 주소로 부른 호출이 그 뒤의 서버에 붙는다 (WAS 의 경로 /shop 을 떼고)', len(http.get(('front-web', 'order-service'), [])) == 3 and ('front-web', 'booking-server') not in http, sorted(http))
    check('같은 웹서버의 개발 주소로 부른 호출도 같은 서버에 붙는다', 'GET /api/orders/{id}' in http.get(('stage-web', 'order-service'), []) and ('stage-web', 'booking-server') not in http, sorted(http))
    check('서버 둘 앞의 게이트웨이: 그 둘 가운데 경로가 맞는 서버에 붙는다', http.get(('gate-web', 'booking-server')) == ['DELETE /api/bookings/{booking_id}'], http.get(('gate-web', 'booking-server')))
    check('웹서버 · WAS 가 지도에 시스템으로 올라온다', sysd.get('web-front', {}).get('infra') == 'web' and sysd.get('was-front', {}).get('infra') == 'was' and sysd['web-front']['sub'] == '웹서버 · Nginx · 주소 2', sysd.get('web-front'))
    node = {u['sys']: u for u in units if u.get('decl') == 'infra'}
    check('인스턴스(환경 · 주소)가 멤버로 든다', [m['s'] for m in node['web-front'].get('m', [])] == ['운영 · m.front.example', '개발 · dev-m.front.example:8443 · 사내망'] and all(m.get('k') == 'inst' for m in node['web-front']['m']), node['web-front'].get('m'))
    check('없는 시스템을 가리키는 설정은 버린다', node['gate']['infra']['to'] == ['order-service', 'booking-server'], node['gate']['infra'])
    check('들어가는 길이 기록된다', ['web-front', 'was-front', 'order-service'] in meta.get('chains', []) and ['gate', 'booking-server'] in meta['chains'], meta.get('chains'))
    via = {(a, b): w for a, b, w in meta.get('via', [])}
    check('어느 앱이 어느 길로 들어가는지 기록된다', via.get(('front-web', 'order-service')) == ['web-front', 'was-front'] and via.get(('gate-web', 'booking-server')) == ['gate'], meta.get('via'))
    check('뒤가 비어 있는 웹서버는 레거시처럼 받은 요청을 보여 준다', ('front-web', 'static-web') in http and any(m.get('route') == 'GET /assets/logo' for m in node['static-web'].get('m', [])), (sorted(http), node['static-web'].get('m')))
    seen = {h['host']: h['owner'] for h in meta.get('hosts_seen', [])}
    check('등록한 주소는 지도에 없는 주소로 남지 않는다', not any('front.example' in o['host'] or 'corp.example' in o['host'] for o in meta.get('offmap', []))
          and seen.get('m.front.example') == 'web-front' and seen.get('gw.corp.example') == 'gate' and seen.get('static.front.example') == 'static-web', (meta.get('offmap'), seen))
    summ = json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']
    check('요약에 서버 구성이 나온다', summ.get('infra', {}).get('static-web', {}).get('calls') == 1 and summ['infra']['static-web']['end'] and not summ['infra']['web-front']['end'], summ.get('infra'))
    # 서버 자신의 주소를 적어 둔 시스템은 웹서버를 거치지 않고 바로 부르는 것으로 본다
    web(src, 'batch-web', """
export const a = (id: number) => fetch(`http://10.20.0.9:9000/api/orders/${id}`);
""")
    atlas(cfg, 'add', os.path.join(src, 'batch-web'))
    edit(cfg, lambda d: [y for y in d['systems'] if y['id'] == 'order-service'][0].update(hosts=['10.20.0.9:9000']))
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    via = {(a, b): w for a, b, w in meta.get('via', [])}
    check('서버 주소로 바로 부르는 시스템은 길을 거치지 않는 것으로 본다', 'GET /api/orders/{id}' in http.get(('batch-web', 'order-service'), []) and ('batch-web', 'order-service') not in via and ('front-web', 'order-service') in via, (sorted(http), meta.get('via')))

# Objective-C 앱: 주소는 #define · 문자열 상수 · stringWithFormat 으로 조립하고, AFNetworking · NSURLSession · NSURLRequest 로 보낸다
#   · 주석 처리한 개발 주소(#define)는 쓰지 않는다. 같은 문자열을 경로 문자열 그물이 한 번 더 세지 않는다.
print('Objective-C: iOS 앱의 메시지 호출을 서버 API 에 잇는다')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    put(os.path.join(src, 'Server', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'Server', 'src', 'main', 'java', 'demo', 'ItemController.java'), """package demo;
import org.springframework.web.bind.annotation.*;
@RestController
@RequestMapping("/api")
public class ItemController {
    @GetMapping("/items")
    public String list() { return ""; }
    @GetMapping("/items/{id}")
    public String one(@PathVariable String id) { return ""; }
    @PostMapping("/items/save.do")
    public String save() { return ""; }
    @DeleteMapping("/items/{id}")
    public String remove(@PathVariable String id) { return ""; }
    @PostMapping("/login")
    public String login() { return ""; }
    @GetMapping("/notice/list")
    public String notices() { return ""; }
    @PostMapping("/items/create")
    public String create() { return ""; }
    @PostMapping("/items/update")
    public String update() { return ""; }
}
""")
    put(os.path.join(src, 'iOS', 'Demo.xcodeproj', 'project.pbxproj'))
    put(os.path.join(src, 'iOS', 'DemoTests', 'ItemAPITests.mm'), '#import "ItemAPI.h"\n@implementation ItemAPITests\n- (void)testLoad { [[ItemAPI new] loadItems]; }\n@end\n')
    put(os.path.join(src, 'iOS', 'Demo', 'Net', 'ItemAPI+Paging.m'), """#import "ItemAPI.h"

static NSString * const kCreatePath = @"/api/items/create";
static NSString * const kUpdatePath = @"/api/items/update";

@implementation ItemAPI (Paging)
- (void)store:(BOOL)isNew {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    [manager POST:isNew ? kCreatePath : kUpdatePath parameters:nil progress:nil success:nil failure:nil];
}
@end
""")
    put(os.path.join(src, 'iOS', 'Demo', 'Net', 'Paths.h'), """#ifndef Paths_h
#define Paths_h

// #define SERVER_ADDR @"http://dev.demo.example"
#define SERVER_ADDR @"https://m.demo.example"   // 운영
#define PATH_ITEMS  @"/api/items"
#define PATH_SAVE   @"/api/items/save.do"

#endif
""")
    put(os.path.join(src, 'iOS', 'Demo', 'Net', 'ItemAPI.h'), """#import <Foundation/Foundation.h>

@protocol ItemAPIDelegate <NSObject>
- (void)itemsDidLoad:(NSArray *)items;
@end

@interface ItemAPI : NSObject <NSURLSessionDelegate>
- (void)loadItems;
@end
""")
    put(os.path.join(src, 'iOS', 'Demo', 'Net', 'ItemAPI.m'), """#import "ItemAPI.h"
#import "Paths.h"
#import <AFNetworking/AFNetworking.h>

static NSString * const kLoginPath = @"/api/login";

@implementation ItemAPI

/// 목록을 읽는다
- (void)loadItems {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    NSString * url = [NSString stringWithFormat:@"%@%@", SERVER_ADDR, PATH_ITEMS];
    [manager GET:url parameters:nil progress:nil success:^(NSURLSessionTask *task, id res) {
        NSLog(@"ok");
    } failure:nil];
}

- (void)loadItem:(NSString *)itemId completion:(void (^)(NSData *))done;
{
    NSString *url = [[SERVER_ADDR stringByAppendingString:PATH_ITEMS] stringByAppendingFormat:@"/%@", itemId];
    [[[NSURLSession sharedSession] dataTaskWithURL:[NSURL URLWithString:url] completionHandler:^(NSData *d, NSURLResponse *r, NSError *e) {
        done(d);
    }] resume];
}

- (void)save:(NSDictionary *)body {
    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:[SERVER_ADDR stringByAppendingString:PATH_SAVE]]];
    [req setHTTPMethod:@"POST"];
    [[[NSURLSession sharedSession] dataTaskWithRequest:req] resume];
}

- (void)removeItem:(NSString *)itemId {
    NSMutableURLRequest *req = [[NSMutableURLRequest alloc] initWithURL:[NSURL URLWithString:[NSString stringWithFormat:@"%@/api/items/%@", SERVER_ADDR, itemId]]];
    req.HTTPMethod = @"DELETE";
    [NSURLConnection sendAsynchronousRequest:req queue:[NSOperationQueue mainQueue] completionHandler:nil];
}

- (void)login {
    [[AFHTTPSessionManager manager] POST:[SERVER_ADDR stringByAppendingString:kLoginPath] parameters:@{} progress:nil success:nil failure:nil];
}
@end

@implementation ItemAPI (Notice)
- (void)loadNotices {
    NSURLRequest *r = [NSURLRequest requestWithURL:[NSURL URLWithString:@"https://m.demo.example/api/notice/list?page=1"]];
    self.pending = r;
}
@end
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-objc')
    atlas(cfg, 'add', src, '--name', 'mono')
    doc = json.load(open(cfg, encoding='utf-8'))
    ios = [s for s in doc['systems'] if s['id'] == 'ios']
    check('Objective-C 앱이 시스템 하나로 잡힌다 (.m 만 있는 Xcode 프로젝트)', len(ios) == 1 and ios[0]['lang'] == 'objc' and ios[0]['sub'] == 'Objective-C' and 'client-slash-literal' in ios[0]['rules'], ios)
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    oc = {u['name']: u for u in units if u['sys'] == 'ios'}
    check('Objective-C: @implementation · 카테고리 · @protocol 을 유닛으로, 메서드를 셀렉터 이름으로 읽는다',
          sorted(oc) == ['ItemAPI', 'ItemAPI+Notice', 'ItemAPI+Paging', 'ItemAPIDelegate'] and [m['n'] for m in oc['ItemAPI']['m']] == ['loadItems', 'loadItem:completion:', 'save:', 'removeItem:', 'login']
          and [m['n'] for m in oc['ItemAPIDelegate']['m']] == ['itemsDidLoad:'], {k: [m['n'] for m in u.get('m', [])] for k, u in oc.items()})
    check('Objective-C: @interface 의 상속·채택 이름을 헤더에서 가져온다 (카테고리 파일은 본 클래스의 헤더에서)', oc['ItemAPI'].get('conf') == ['NSObject', 'NSURLSessionDelegate'] and oc['ItemAPI+Paging'].get('conf') == ['NSObject', 'NSURLSessionDelegate'], (oc['ItemAPI'].get('conf'), oc['ItemAPI+Paging'].get('conf')))
    check('Objective-C: 괄호 없는 삼항식으로 고른 주소는 두 갈래 모두 호출로 읽는다', sorted(r for m in oc['ItemAPI+Paging'].get('m', []) for _, _, r in m.get('h', [])) == ['POST /api/items/create', 'POST /api/items/update'], oc['ItemAPI+Paging'].get('m'))
    check('Objective-C: .m · .mm 테스트 파일을 모두 찾는다', ios[0]['tests'] == [['iOS/DemoTests', '.m'], ['iOS/DemoTests', '.mm']] and 'ItemAPITests.mm' in oc['ItemAPI'].get('tests', []), (ios[0]['tests'], oc['ItemAPI'].get('tests')))
    check('Objective-C: AFNetworking · NSURLSession · NSURLRequest 호출이 #define · 상수 · stringWithFormat 을 풀어 서버 API 에 이어진다',
          sorted(set(http.get(('ios', 'server'), []))) == ['DELETE /api/items/{id}', 'GET /api/items', 'GET /api/items/{id}', 'GET /api/notice/list', 'POST /api/items/create', 'POST /api/items/save.do', 'POST /api/items/update', 'POST /api/login'], http.get(('ios', 'server')))
    by = {x['id']: x for x in json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']['diag']['systems']}
    check('Objective-C: 같은 호출을 경로 문자열 그물이 한 번 더 세지 않는다', by['ios']['calls'] == 8 and by['ios']['linked'] == 8, by.get('ios'))
    # 작업 공간에서 같은 id 의 팩으로 그물을 덮어쓰면 팩이 도는 순서가 바뀐다. 그래도 한 번만 세야 한다
    put(os.path.join(ws, 'rules', 'client-slash-literal.json'), open(os.path.join(REPO, 'atlas', 'rules', 'client-slash-literal.json'), encoding='utf-8').read())
    atlas(cfg, 'sync')
    by = {x['id']: x for x in json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']['diag']['systems']}
    check('Objective-C: 그물 팩을 작업 공간에서 덮어써도(도는 순서가 바뀌어도) 한 번만 센다', by['ios']['calls'] == 8 and by['ios']['linked'] == 8, by.get('ios'))
    check('Objective-C: 주석 처리한 주소는 쓰지 않는다', [h['host'] for h in meta.get('hosts_seen', [])] == ['m.demo.example'], meta.get('hosts_seen'))

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    # Swift 앱 옆에 받아 온 의존성(Carthage/Checkouts)이 Objective-C 로 더 많아도 앱은 Swift 로 읽는다
    put(os.path.join(src, 'iOS', 'Demo.xcodeproj', 'project.pbxproj'))
    for k in range(3):
        put(os.path.join(src, 'iOS', 'Demo', f'Screen{k}.swift'), f'struct Screen{k} {{}}\n')
    for k in range(10):
        put(os.path.join(src, 'iOS', 'Carthage', 'Checkouts', 'Lib', f'Lib{k}.m'), f'@implementation Lib{k}\n@end\n')
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-carthage')
    atlas(cfg, 'add', src, '--name', 'mono')
    ios = [s for s in json.load(open(cfg, encoding='utf-8'))['systems'] if s['id'] == 'ios']
    check('Objective-C: Swift 앱 옆의 의존성 폴더(Carthage)는 언어를 정할 때 세지 않는다', len(ios) == 1 and ios[0]['lang'] == 'swift' and ios[0]['roots'] == ['iOS/Demo'], ios)

# 12) 실측: 앱 쪽 캡처(HAR · 앱이 남긴 기록) 읽기와 부르는 쪽 구분
#   · 캡처에는 남의 서버로 간 요청, 헤더와 본문의 값이 섞여 있다. 우리 서버로 간 요청의 메서드·경로·상태 코드·걸린 시간만 남아야 한다.
#   · 같은 경로(GET /api/orders/{id})가 두 서버에 있다. 예약 쪽을 먼저 넣어 두어, 근거 없이 고르면 틀리게 해 두었다.
print('실측: 앱 쪽 캡처 읽기와 부르는 쪽 구분')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-capture')
    for name in ('booking', 'shop'):
        atlas(cfg, 'add', os.path.join(REPO, 'fixtures', name))
    atlas(cfg, 'sync', '--no-fetch')
    rpath = os.path.join(ws, 'atlas-runtime.json')
    rt = lambda: json.load(open(rpath, encoding='utf-8'))
    har = os.path.join(REPO, 'fixtures', 'shop', 'logs', 'capture-mobile.har')

    out = atlas(cfg, 'ingest', har)
    d = rt()
    check('캡처: 우리 서버로 간 요청만 세고 남의 서버로 간 것은 뺀다', d['total'] == 7 and d['matched'] == 6 and [h for h, _ in d['off_hosts']] == ['metrics.vendor.example', 'cdn.vendor.example'],
          (d['total'], d['matched'], d.get('off_hosts')))
    check('캡처: 같은 경로가 두 서버에 있으면, 같은 주소로 간 다른 요청이 닿은 서버의 것으로 본다', {r['id'].split(':')[0] for r in d['routes']} == {'order-service'}, [r['id'] for r in d['routes']])
    check('캡처: 요청이 일어난 순서를 남긴다(지도에 없는 요청 포함)', [s['code'] for s in d['steps']] == [200, 200, 200, 500, 404, 200, 0] and [s['t'] for s in d['steps']][:3] == [0, 420, 2100]
          and d['steps'][5].get('shape') == 'GET /api/coupons' and d['steps'][3]['route'] == 'POST /api/orders', d['steps'])
    check('캡처: 응답을 받지 못한 요청은 비정상으로 센다', '응답 없음×1' in out and {r['route']: r['codes'] for r in d['routes']}['POST /api/orders'] == {'0': 1, '200': 1, '500': 1}, out)
    raw = open(rpath, encoding='utf-8').read()
    check('캡처: 헤더 · 본문 · 쿼리 문자열 · User-Agent 의 값은 남기지 않는다', not [w for w in ('capture-secret', 'expand=', 'okhttp', 'shop-app', 'SKU-', 'banner') if w in raw])
    check('부르는 쪽을 모르면 나누지 않고, 가리는 방법을 알려 준다', 'callers' not in d and not any('by' in r for r in d['routes']) and '--from' in out, out)

    out = atlas(cfg, 'ingest', har, '--from', 'mobile')
    d = rt()
    check('--from: 그 시스템이 보낸 것으로 나눠 적는다', d['callers'] == {'mobile': 6} and all(list(r['by']) == ['mobile'] for r in d['routes']) and all(s.get('by') == 'mobile' for s in d['steps']), d.get('callers'))
    bad = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'ingest', har, '--from', 'nope'], capture_output=True, text=True)
    check('--from: 없는 시스템이면 있는 이름을 알려 준다', bad.returncode != 0 and 'booking_app(예약)' in bad.stderr, bad.stderr)

    # 앱이 직접 남긴 기록(JSON 한 줄씩). 줄 순서가 뒤섞여 있어도 시각 순으로 놓는다. 시스템은 화면에 보이는 이름으로도 고를 수 있다.
    rec = os.path.join(src, 'app-records.jsonl')
    open(rec, 'w', encoding='utf-8').write('\n'.join(json.dumps(x) for x in [
        dict(ts='2026-11-30T09:00:02.500+09:00', method='GET', url='https://api.booking.example/api/bookings/31?lang=ko', status=404, duration_ms=18),
        dict(ts='2026-11-30T09:00:00.000+09:00', method='GET', url='https://api.booking.example/api/bookings', status=200, duration_ms=40),
        dict(ts='2026-11-30T09:00:01.000+09:00', method='POST', url='https://api.booking.example/api/bookings', status=200, duration_ms=95)]) + '\n')
    atlas(cfg, 'ingest', rec, '--capture', '--from', '예약')
    d = rt()
    check('앱이 남긴 기록: 시각 순으로 놓고, 이름으로 고른 시스템의 것으로 적는다', [(s['t'], s['route'], s['code']) for s in d['steps']] ==
          [(0, 'GET /api/bookings', 200), (1000, 'POST /api/bookings', 200), (2500, 'GET /api/bookings/{booking_id}', 404)] and d['callers'] == {'booking_app': 3}, d.get('steps'))
    # 서버가 죽어 응답을 받지 못한 요청은 앱이 상태 코드 0 으로 남긴다. 그 줄을 버리면 서버가 죽은 동안이 통째로 빠진다.
    open(rec, 'w', encoding='utf-8').write('\n'.join(json.dumps(x) for x in [
        dict(ts='2026-11-30T09:00:00.000+09:00', method='GET', url='https://api.booking.example/api/bookings', status=200, duration_ms=40),
        dict(ts='2026-11-30T09:00:01.000+09:00', method='POST', url='https://api.booking.example/api/bookings', status=0, duration_ms=2),
        dict(ts='2026-11-30T09:00:02.000+09:00', method='GET', url='https://api.booking.example/api/bookings', status='000', duration_ms=1),
        dict(ts='2026-11-30T09:00:03.000+09:00', method='GET', url='https://api.booking.example/api/bookings', status=False, duration_ms=1),
        dict(ts='2026-11-30T09:00:04.000+09:00', method='GET', url='https://api.booking.example/api/bookings', duration_ms=1)]) + '\n')
    out = atlas(cfg, 'ingest', rec, '--capture', '--from', '예약')
    d = rt()
    check('앱이 남긴 기록: 응답을 받지 못한 요청(상태 코드 0)은 버리지 않고 응답 없음으로 센다', [s['code'] for s in d['steps']] == [200, 0, 0]
          and {r['route']: r['codes'] for r in d['routes']} == {'GET /api/bookings': {'0': 1, '200': 1}, 'POST /api/bookings': {'0': 1}} and '응답 없음 2건' in out, (d.get('steps'), out))
    check('앱이 남긴 기록: 상태 코드가 없거나 숫자가 아닌 줄은 읽지 않는다', d['total'] == 3 and '알아보지 못한 줄 2' in out, (d['total'], out))

    # 서버 접속 로그: User-Agent 로 부르는 쪽을 가린다. 앱이 붙인 이름은 규칙으로 알려 준다.
    log = os.path.join(src, 'access.log')
    line = lambda req, code, ua: f'10.0.0.9 - - [30/Nov/2026:10:00:00 +0900] "{req} HTTP/1.1" {code} 120 "-" "{ua}"'
    chrome = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
    open(log, 'w', encoding='utf-8').write('\n'.join([
        line('POST /api/orders', 200, 'shop-app/1.4 okhttp/4.12.0'), line('GET /api/orders/7', 200, chrome), line('POST /api/orders/7/cancel', 409, chrome),
        line('GET /api/bookings', 200, 'Dart/3.5 (dart:io)'), line('POST /payments', 500, 'Java/17.0.9'), line('POST /inventory/reserve', 204, 'Java/17.0.9'),
        line('GET /healthz', 200, 'kube-probe/1.29')]) + '\n')
    out = atlas(cfg, 'ingest', log, '--caller', 'shop-app/=mobile')
    d = rt(); by = {r['route']: r for r in d['routes']}
    go = any(u['sys'] == 'inventory-service' for u in load(ws)[1])       # Go 서버는 tree-sitter 를 깔았을 때만 읽힌다. 없으면 그 서버로 간 줄은 맞는 API 가 없다
    check('로그: 규칙과 User-Agent 로 부르는 쪽을 가린다', d['callers'] == dict(web=2, mobile=1, booking_app=1, **({'order-service': 1} if go else {}), **{'?': 1}), d.get('callers'))
    check('로그: 같은 경로가 두 서버에 있으면 이 로그의 다른 요청이 닿은 서버의 것으로 본다', by['GET /api/orders/{id}']['id'].startswith('order-service:') and by['GET /api/orders/{id}']['by'] == {'web': {'200': 1}}, by.get('GET /api/orders/{id}'))
    check('로그: 부르는 쪽이 둘로 갈리면 가리지 않는다', 'by' not in by['POST /payments'], by.get('POST /payments'))
    if go:
        check('로그: 코드에서 그 API 를 부르는 서버가 하나면 그 서버로 본다', by['POST /inventory/reserve']['by'] == {'order-service': {'204': 1}}, by.get('POST /inventory/reserve'))
    check('로그: 순서는 남기지 않는다(한 기기의 기록이 아니다)', 'steps' not in d)
    edit(cfg, lambda c: c.update(runtime=dict(callers=[dict(match='shop-app/', system='mobile')])))
    atlas(cfg, 'ingest', log)
    check('부르는 쪽 규칙은 설정(runtime.callers)에 적어 둘 수 있다', rt()['callers'].get('mobile') == 1, rt().get('callers'))

    # 서버 구성에 적은 주소와 붙는 경로: 그 주소로 온 요청은 뒤에 있는 서버의 API 에만 맞추고, 앞에 붙은 경로는 떼고 맞춘다
    edit(cfg, lambda c: c.update(infra=[dict(id='web-front', kind='web', name='쇼핑 웹서버', hosts=['api.shop.example'], path=['/shop'], to=['order-service'])]))
    atlas(cfg, 'sync', '--no-fetch')
    open(rec, 'w', encoding='utf-8').write('\n'.join(json.dumps(x) for x in [
        dict(ts=1764464400.0, method='GET', url='https://api.shop.example/shop/api/orders/5', status=200, duration_ms=30),
        dict(ts=1764464401.0, method='GET', url='https://api.shop.example/shop/api/bookings', status=404, duration_ms=9)]) + '\n')
    atlas(cfg, 'ingest', rec, '--capture', '--from', 'mobile')
    d = rt()
    check('서버 구성: 웹서버 주소로 온 요청은 붙는 경로를 떼고, 뒤에 있는 서버의 API 에만 맞춘다', [(r['id'].split(':')[0], r['route']) for r in d['routes']] == [('order-service', 'GET /api/orders/{id}')]
          and d['unmatched'] == [['GET /shop/api/bookings', 1]], (d['routes'], d['unmatched']))
    atlas(cfg, 'ingest', '--clear')
    check('지우기', not os.path.exists(rpath))

# 13) 인스턴스별: 코드가 같은 서버라도 주소(인스턴스)마다 붙는 앱이 다를 수 있다
#   · 분석: 주소마다 그 주소를 코드에 적은 시스템을 적는다. 예약 앱은 운영 주소만, 예약 웹은 개발 · 운영 주소를 둘 다 코드에 들고 있다.
#   · 실측: 받은 주소가 적힌 기록은 그대로, 주소가 없는 기록(서버 한 대가 남긴 접속 로그)은 --instance 로 알려 준 주소로 나눈다.
print('인스턴스별: 주소마다 붙는 쪽과 받은 요청')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-instances')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'booking'))
    atlas(cfg, 'sync', '--no-fetch')
    inst = lambda: {i['host']: i for i in load(ws)[0].get('instances', [])}
    rpath = os.path.join(ws, 'atlas-runtime.json')
    rt = lambda: json.load(open(rpath, encoding='utf-8'))
    prod, dev = (os.path.join(REPO, 'fixtures', 'booking', 'logs', n) for n in ('access-prod.jsonl', 'access-dev.txt'))
    run = lambda *a: subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *a], capture_output=True, text=True)

    i = inst()
    check('등록하지 않은 주소도, 그 주소로 보낸 호출이 한 서버로만 갔으면 그 서버의 주소로 적는다(등록 전)',
          sorted(i) == ['api.booking.example', 'dev-api.booking.example'] and all(x.get('loose') == 1 and x['sys'] == 'booking-server' for x in i.values())
          and i['api.booking.example']['said'] == ['booking-web', 'booking_app'] and i['dev-api.booking.example']['said'] == ['booking-web'], i)      # 개발 · 운영 주소를 골라 쓰는 호출이면 두 주소 모두 그 서버의 것이다
    edit(cfg, lambda c: [y.update(hosts=['api.booking.example', 'dev-api.booking.example'], host_info={'api.booking.example': {'env': '운영'}, 'dev-api.booking.example': {'env': '개발', 'note': '사내망'}})
                         for y in c['systems'] if y['id'] == 'booking-server'])
    atlas(cfg, 'sync', '--no-fetch')
    i = inst()
    check('주소마다 그 주소를 코드에 적은 시스템을 나눠 적는다', i['api.booking.example']['said'] == ['booking-web', 'booking_app'] and i['dev-api.booking.example']['said'] == ['booking-web']
          and i['api.booking.example'].get('env') == '운영' and i['dev-api.booking.example'].get('note') == '사내망' and not any(x.get('loose') for x in i.values()), i)

    out = atlas(cfg, 'ingest', dev)
    check('받은 주소가 없는 기록은 나누지 않고, 알려 주는 방법을 안내한다', 'instances' not in rt() and not any('at' in r for r in rt()['routes']) and '--instance' in out, out)
    out = atlas(cfg, 'ingest', prod, dev)
    d = rt()
    check('기록에 적힌 주소로 나눈다. 주소가 없는 줄은 따로 센다', d['instances'] == {'api.booking.example': 10, '?': 4} and '주소 모름 4건' in out, (d.get('instances'), out))
    out = atlas(cfg, 'ingest', prod, dev, '--instance', 'access-dev*=dev-api.booking.example')
    d = rt(); by = {r['route']: r for r in d['routes']}
    check("--instance '파일 이름꼴=주소': 그 파일의 줄을 그 주소가 받은 것으로 적는다", d['instances'] == {'api.booking.example': 10, 'dev-api.booking.example': 4}
          and 'dev-api.booking.example 4건' in out, (d.get('instances'), out))
    check('API 마다 주소별로, 그 안에서 다시 부르는 쪽별로 나눠 적는다',
          by['DELETE /api/bookings/{booking_id}']['at'] == {'api.booking.example': {'by': {'booking-web': {'500': 1}, 'booking_app': {'200': 1}}, 'p95': 240.0}, 'dev-api.booking.example': {'by': {'booking-web': {'200': 1}}}}
          and by['POST /api/bookings']['at'] == {'dev-api.booking.example': {'by': {'booking-web': {'201': 1, '500': 1}}}}
          and by['DELETE /api/bookings/{booking_id}']['codes'] == {'200': 2, '500': 1}, by['DELETE /api/bookings/{booking_id}'])
    raw = open(rpath, encoding='utf-8').read()
    check('받은 쪽 주소만 남긴다: 보낸 쪽 주소(IP) · 쿼리 문자열 · User-Agent 는 남기지 않는다', not [w for w in ('10.0.', 'log-secret', 'token', 'Mozilla', 'Dart/', 'remote_addr') if w in raw])
    atlas(cfg, 'ingest', dev, '--instance', 'https://dev-api.booking.example/')
    check('--instance 주소: 주소가 없는 줄을 모두 그 주소가 받은 것으로 본다', rt()['instances'] == {'dev-api.booking.example': 4}, rt().get('instances'))
    bad = run('ingest', dev, '--instance', 'access-dev*=')
    check('--instance 를 잘못 적으면 적는 법을 알려 준다', bad.returncode != 0 and '파일 이름꼴=주소' in bad.stderr, bad.stderr)

    # 묶어 둔 주소 꼴(dev-*.…)에 맞는 주소는 그 꼴 하나로 모은다. 포트가 붙어도 같다. 캡처에서는 단계마다 받은 주소가 남는다.
    edit(cfg, lambda c: [y.update(hosts=['api.booking.example', 'dev-*.booking.example'], host_info={}) for y in c['systems'] if y['id'] == 'booking-server'])
    atlas(cfg, 'sync', '--no-fetch')
    rec = os.path.join(src, 'app-records.jsonl')
    open(rec, 'w', encoding='utf-8').write('\n'.join(json.dumps(x) for x in [
        dict(ts=1764550800.0, method='GET', url='https://dev-api.booking.example:8443/api/bookings', status=200, duration_ms=20),
        dict(ts=1764550801.0, method='GET', url='https://dev-qa.booking.example/api/bookings/3', status=500, duration_ms=30),
        dict(ts=1764550802.0, method='GET', url='https://api.booking.example/api/bookings', status=200, duration_ms=25)]) + '\n')
    atlas(cfg, 'ingest', rec, '--capture', '--from', '예약')
    d = rt()
    check('묶어 둔 주소 꼴에 맞는 주소는 한 인스턴스로 모으고, 캡처의 단계마다 받은 주소를 남긴다', d['instances'] == {'dev-*.booking.example': 2, 'api.booking.example': 1}
          and [s.get('at') for s in d['steps']] == ['dev-*.booking.example', 'dev-*.booking.example', 'api.booking.example'], (d.get('instances'), d.get('steps')))
    check('주소 꼴로 묶은 인스턴스에도 그 꼴에 맞는 주소를 코드에 적은 시스템이 붙는다', inst()['dev-*.booking.example']['said'] == ['booking-web'], inst())

    # 웹서버의 주소는 그 뒤에 있는 서버로 이어지는 인스턴스다
    edit(cfg, lambda c: c.update(infra=[dict(id='web-front', kind='web', name='예약 웹서버', hosts=['m.booking.example'], host_info={'m.booking.example': {'env': '운영'}}, to=['booking-server'])]))
    atlas(cfg, 'sync', '--no-fetch')
    check('웹서버 · WAS 의 주소는 그 뒤에 있는 서버로 닿는 것으로 적는다', (lambda x: x and x['sys'] == 'web-front' and x['to'] == ['booking-server'] and x.get('env') == '운영')(inst().get('m.booking.example')), inst())

    # 주소마다 다른 값을 쓰는 서비스: 요청이 많은 주소 몇 곳만 따로 적고 나머지는 한데 모은다
    many = os.path.join(src, 'tenants.jsonl')
    open(many, 'w', encoding='utf-8').write('\n'.join(json.dumps(dict(host=f't{n}.tenant.example', method='GET', path='/api/bookings', status=200)) for n in list(range(45)) + [7, 7]) + '\n')
    atlas(cfg, 'ingest', many)
    d = rt()
    check('주소가 아주 많으면 요청이 많은 곳만 따로 적고 나머지는 모은다', len(d['instances']) == 41 and d['instances'].get('*') == 5 and list(d['instances'])[0] == 't7.tenant.example'
          and list(d['instances'])[-1] == '*' and sum(d['instances'].values()) == 47, (len(d['instances']), d['instances'].get('*')))

# 14) 오류의 종류: 운영에서 대응이 갈리는 셋(응답 없음 · 서버 오류 · 요청 오류)으로 나눠 센다
print('오류의 종류: 응답 없음 · 서버 오류 · 요청 오류')
with tempfile.TemporaryDirectory() as ws:
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-kinds')
    for name in ('booking', 'shop'):
        atlas(cfg, 'add', os.path.join(REPO, 'fixtures', name))
    atlas(cfg, 'sync', '--no-fetch')
    out = atlas(cfg, 'ingest', os.path.join(REPO, 'fixtures', 'shop', 'logs', 'capture-mobile.har'))
    check('읽은 결과에 오류를 종류별로 센 줄이 나온다 (급한 것부터)', '종류: 응답 없음 1건 · 서버 오류 1건 · 요청 오류 1건' in out, out)
    prod = os.path.join(REPO, 'fixtures', 'booking', 'logs', 'access-prod.jsonl')
    out = atlas(cfg, 'ingest', prod)
    check('5xx 는 서버 오류, 4xx 는 요청 오류로 센다', '종류: 서버 오류 1건 · 요청 오류 1건' in out, out)
    out = atlas(cfg, 'ingest', prod, '--abnormal', '500')
    check('비정상 기준을 500 으로 올리면 요청 오류는 세지 않는다', '종류: 서버 오류 1건' in out and '요청 오류' not in out, out)

# 15) 추이: 읽을 때마다 시간대별 횟수를 쌓아, 언제부터 오류가 났는지와 평소와 달라졌는지를 가린다
#   · 첫날: 조회 404 는 늘 나고, 취소 500 은 오전에만 났다. 주문 조회는 한 번 실패하고 그 뒤로 요청이 없다.
#   · 둘째 날: 11시부터 예약 등록이 500 을 낸다(그 전에는 정상). 셋째 날: 취소가 다시, 전보다 훨씬 자주 실패한다.
#   · 시각은 읽는 컴퓨터의 시간대로 맞추므로, 시험에서는 시간대를 정해 두고 읽는다.
print('추이: 언제부터 달라졌는지')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-trend')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'booking'))
    atlas(cfg, 'sync', '--no-fetch')
    run = lambda *a, **k: subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *a], capture_output=True, text=True, env={**os.environ, 'TZ': 'Asia/Seoul'}, **k)

    def ingest(*a, **k):
        r = run('ingest', *a, **k)
        if r.returncode:
            raise SystemExit(f"ingest {' '.join(a)} 실패\n{r.stdout}\n{r.stderr}")
        return r.stdout
    tpath, spath = os.path.join(ws, 'atlas-trend.json'), os.path.join(ws, 'atlas-store', 'trend.json')
    tr = lambda: json.load(open(tpath, encoding='utf-8'))
    states = lambda: {(c['route'], c['k']): c for c in tr()['changes']}
    line = lambda day, hh, mm, req, code: f'192.0.2.9 - - [{day}/2026:{hh:02d}:{mm:02d}:00 +0900] "{req} HTTP/1.1" {code} 120 "-" "Mozilla/5.0 (Macintosh) Chrome/130.0 Safari/537.36"'
    LIST, ONE, NEW, DEL = 'GET /api/bookings', 'GET /api/bookings/31?token=trend-secret', 'POST /api/bookings', 'DELETE /api/bookings/3'
    R_ONE, R_DEL = 'GET /api/bookings/{booking_id}', 'DELETE /api/bookings/{booking_id}'
    d1, d2, d3 = [], [], []
    for hh in range(8, 20):
        d1 += [line('29/Nov', hh, mm, LIST, 200) for mm in range(0, 60, 10)] + [line('29/Nov', hh, 5, ONE, 404), line('29/Nov', hh, 7, NEW, 201), line('29/Nov', hh, 9, DEL, 500 if hh < 12 else 200)]
    d1.append(line('29/Nov', 9, 11, 'GET /api/orders/9', 502))
    for hh in range(8, 15):
        d2 += [line('30/Nov', hh, mm, LIST, 200) for mm in range(0, 60, 10)] + [line('30/Nov', hh, 5, ONE, 404), line('30/Nov', hh, 9, DEL, 200)] + [line('30/Nov', hh, mm, NEW, 500 if hh >= 11 else 201) for mm in (7, 27, 47)]
    for hh in range(8, 11):
        d3 += [line('01/Dec', hh, mm, LIST, 200) for mm in range(0, 60, 10)] + [line('01/Dec', hh, 5, ONE, 404), line('01/Dec', hh, 7, NEW, 201)] + [line('01/Dec', hh, mm, DEL, 500) for mm in (9, 29, 49)]
    logs = [os.path.join(src, f'day{i}.log') for i in (1, 2, 3)]
    for path, lines in zip(logs, (d1, d2, d3)):
        open(path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')

    out = ingest(logs[0])
    t = tr()
    check('읽으면 시간대별 횟수가 쌓이고, 읽은 결과에 쌓인 기간이 나온다', t['sources'] == 1 and (t['first'], t['last']) == ('2026-11-29T08', '2026-11-29T19') and t['days']['all'] == [[29, 109, 0, 5, 12]]
          and '추이: 11/29 08시 ~ 11/29 19시 · 쌓은 기록 1개' in out, (t['first'], t['last'], t['days'], out))
    check('처음 읽은 기록만으로는 견줄 것이 없어 이전 기록 없음으로 적는다', {c['st'] for c in t['changes']} == {'first'} and len(t['changes']) == 3, t['changes'])

    out = ingest(logs[1])
    t, st = tr(), states()
    rt = json.load(open(os.path.join(ws, 'atlas-runtime.json'), encoding='utf-8'))
    check('지도에 얹는 실측은 마지막에 읽은 기록, 추이는 그동안 읽은 것 전부다', rt['total'] == 77 and t['sources'] == 2 and t['days'] == dict(start='2026-11-01', n=30, all=[[28, 109, 0, 5, 12], [29, 77, 0, 12, 7]])
          and t['hours']['start'] == '2026-11-28T15' and t['hours']['all'][-1] == [47, 11, 0, 3, 1], (rt['total'], t['days'], t['hours']['all'][-2:]))
    check('새로 생긴 오류: 언제부터인지와, 그 전에 정상으로 지나간 요청 수를 적는다', st[(NEW, 'srv')] == dict(id=st[(NEW, 'srv')]['id'], m='create_booking', route=NEW, k='srv', st='new', first='2026-11-30T11', last='2026-11-30T14',
          recent=[12, 26], before=[0, 7], clean=21) and '새로 생긴 오류 1곳' in out and '서버 오류 · 11/30 11시부터 · 그 전 요청 21건 정상' in out, (st.get((NEW, 'srv')), out))
    check('늘 나던 오류는 평소 수준으로 가린다 (건수가 아니라 비율로 견준다)', st[(R_ONE, 'req')]['st'] == 'same' and st[(R_ONE, 'req')]['recent'] == [12, 12] and st[(R_ONE, 'req')]['before'] == [7, 7], st.get((R_ONE, 'req')))
    check('전에는 났는데 최근 요청이 모두 정상이면 멎음, 최근에 요청이 없으면 최근 요청 없음으로 적는다', st[(R_DEL, 'srv')]['st'] == 'gone' and st[(R_DEL, 'srv')]['last'] == '2026-11-29T11' and st[(R_DEL, 'srv')]['recent'] == [0, 12]
          and [c['st'] for c in t['changes']] == ['new', 'same', 'gone', 'idle'] and t['changes'][-1]['recent'] == [0, 0], [(c['route'], c['st'], c['recent']) for c in t['changes']])
    check('오류가 난 적이 있는 API 마다 시간별 · 일별 횟수를 적는다', {r['route']: r['d'] for r in t['routes']}[NEW] == [[28, 12, 0, 0, 0], [29, 21, 0, 12, 0]] and LIST not in {r['route'] for r in t['routes']}, t['routes'])

    ingest(logs[1])
    check('같은 기록을 다시 읽어도 두 번 세지 않는다', tr()['sources'] == 2 and tr()['days']['all'] == t['days']['all'], tr()['days'])
    ingest('-', input=open(logs[1], encoding='utf-8').read())
    check('표준 입력으로 읽어도 같은 기록이면 같은 것으로 본다', tr()['sources'] == 2 and tr()['days']['all'] == t['days']['all'], tr()['days'])
    open(logs[1], 'a', encoding='utf-8').write('\n'.join(line('30/Nov', 15, mm, LIST, 200) for mm in range(0, 60, 10)) + '\n')
    ingest(logs[1])
    check('자라는 로그를 다시 읽으면 늘어난 만큼만 더해진다', tr()['sources'] == 2 and tr()['days']['all'] == [[28, 109, 0, 5, 12], [29, 83, 0, 12, 7]] and tr()['last'] == '2026-11-30T15', (tr()['sources'], tr()['days']['all']))

    out = ingest(logs[2])
    st = states()
    check('전에도 나던 오류의 비율이 두 배 이상이 되면 늘어남으로 적는다', st[(R_DEL, 'srv')]['st'] == 'up' and st[(R_DEL, 'srv')]['recent'] == [9, 13] and st[(R_DEL, 'srv')]['before'] == [4, 15] and '늘어난 오류 1곳' in out
          and st[(NEW, 'srv')]['st'] == 'new' and st[(R_ONE, 'req')]['st'] == 'same', ([(c['route'], c['k'], c['st'], c['recent'], c['before']) for c in tr()['changes']], out))
    raw = open(tpath, encoding='utf-8').read() + open(spath, encoding='utf-8').read()
    check('쌓는 것은 시각과 횟수뿐이다: 보낸 쪽 주소(IP) · 쿼리 문자열 · User-Agent · 파일 이름은 남기지 않는다', not [w for w in ('192.0.2', 'trend-secret', 'token', 'Mozilla', 'day1', 'day2', '.log') if w in raw])
    rep = run('report').stdout
    check('보고서에는 추이의 개수만 들어간다', '추이 (개수만)' in rep and '쌓은 기록 3' in rep and '/api/bookings' not in rep and 'create_booking' not in rep, rep[-600:])
    site = os.path.join(src, 'site')
    atlas(cfg, 'site', os.path.join(REPO, 'code-atlas.html'), site)
    check('공유용 폴더를 만들 때 추이도 함께 내보낸다', os.path.exists(os.path.join(site, 'atlas-trend.json')))

    out = ingest('--clear')
    check('지도에 얹은 실측을 지워도 쌓아 둔 추이는 남고, 지우는 방법을 알려 준다', os.path.exists(tpath) and not os.path.exists(os.path.join(ws, 'atlas-runtime.json')) and '--clear-trend' in out, out)
    out = ingest('--clear-trend')
    check('--clear-trend: 쌓아 둔 추이를 지운다', not os.path.exists(tpath) and not os.path.exists(spath) and '추이를 지웠습니다' in out, out)
    loose = os.path.join(src, 'no-time.jsonl')
    open(loose, 'w', encoding='utf-8').write('\n'.join(json.dumps(x) for x in [
        dict(method='GET', path='/api/bookings', status=200), dict(method='GET', path='/api/bookings/31', status=404),
        dict(ts='2031-01-01T00:00:00+09:00', method='GET', path='/api/bookings', status=200)]) + '\n')
    out = ingest(loose)
    t = tr()
    check('시각이 없거나 시계가 어긋난 줄은 읽은 때의 것으로 넣고, 그렇게 했다고 알려 준다', t['undated'] == 3 and t['first'] == t['last'] and not t['last'].startswith('2031') and t['days']['all'][0][1:] == [3, 0, 0, 1]
          and '시각이 없는 요청 3건' in out, (t['undated'], t['first'], t['last'], t['days']['all'], out))
    out = ingest('-', '--follow', '--every', '0.2', input='\n'.join(d3[:22]) + '\n')
    t = tr()
    check('따라 읽는 동안 들어온 줄도 쌓인다 (따라 읽은 한 번이 기록 하나)', t['sources'] == 2 and [r[1:] for r in t['days']['all'] if r[1] == 22] == [[22, 0, 6, 2]] and '쌓은 기록 2개' in out, (t['sources'], t['days']['all'], out))

# 16) 집계본과 표(CSV): 인프라를 맡은 쪽이 낱줄 로그 대신 '시각 × API × 상태 코드 × 건수' 표만 넘겨줄 때
#   · 시각은 UTC 로 적혀 있다(열 이름에 UTC). 읽는 컴퓨터의 시간대로 옮겨 쌓아야 한다.
#   · 기간을 겹쳐 뽑는 것이 보통이다. 겹친 시간은 두 번 세지 않아야 한다.
# 17) 기록 폴더: 받은 기록을 한 폴더에 넣어 두면 새로 들어온 것만 알아서 읽는다
print('집계본: 건수로 받은 기록')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    import shutil
    import time
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-agg')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'booking'))
    atlas(cfg, 'sync', '--no-fetch')
    cmd = lambda *a: [sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *a]
    zone = {**os.environ, 'TZ': 'Asia/Seoul'}

    def ingest(*a):
        r = subprocess.run(cmd('ingest', *a), capture_output=True, text=True, env=zone)
        if r.returncode:
            raise SystemExit(f"ingest {' '.join(a)} 실패\n{r.stdout}\n{r.stderr}")
        return r.stdout
    rpath, tpath, spath = os.path.join(ws, 'atlas-runtime.json'), os.path.join(ws, 'atlas-trend.json'), os.path.join(ws, 'atlas-store', 'trend.json')
    rt, tr = lambda: json.load(open(rpath, encoding='utf-8')), lambda: json.load(open(tpath, encoding='utf-8'))
    codes = lambda: {r['route']: r['codes'] for r in rt()['routes']}
    HEAD, LIST, ONE, NEW = 'HourUtc,Method,Path,Status,Host,Count', 'GET /api/bookings', 'GET /api/bookings/{booking_id}', 'POST /api/bookings'

    def rows(day, hours, bad_from=None):
        out = []
        for hh in hours:
            t = f'2026-11-{day:02d} {hh:02d}:00:00'
            out += [f'{t},GET,/api/bookings,200,api.booking.example,60', f'{t},GET,/api/bookings/31?token=agg-secret,404,api.booking.example,2']
            out += [f'{t},POST,/api/bookings,500,api.booking.example,9', f'{t},POST,/api/bookings,201,api.booking.example,3'] if bad_from is not None and hh >= bad_from else [f'{t},POST,/api/bookings,201,api.booking.example,12']
        return out
    a1, a2 = os.path.join(src, 'agg-1129.csv'), os.path.join(src, 'agg-1130.csv')
    open(a1, 'w', encoding='utf-8').write('﻿' + '\n'.join([HEAD] + rows(29, range(0, 10))) + '\n')
    open(a2, 'w', encoding='utf-8').write('\n'.join([HEAD] + rows(29, range(6, 10)) + rows(30, range(0, 6), bad_from=2)) + '\n')      # 첫째 날의 뒤쪽 4시간과 겹친다
    out = ingest(a1)
    d, t = rt(), tr()
    check('건수 열이 있는 표는 한 줄을 그 건수만큼 센다', d['total'] == 740 and d['matched'] == 740 and codes() == {LIST: {'200': 600}, ONE: {'404': 20}, NEW: {'201': 120}}
          and d.get('aggregated') is True and '집계본' in out, (d['total'], codes(), out))
    check('열 이름에 UTC 라고 적힌 시각은 읽는 컴퓨터의 시간대로 옮겨 쌓는다', (t['first'], t['last']) == ('2026-11-29T09', '2026-11-29T18'), (t['first'], t['last']))
    check('받은 주소 열이 있으면 주소별로 나뉜다', d.get('instances') == {'api.booking.example': 740}, d.get('instances'))
    out = ingest(a2)
    t = tr()
    both = [[28, 740, 0, 0, 20], [29, 444, 0, 36, 12]]
    check('기간이 겹치는 집계본을 이어 읽어도 겹친 시간을 두 번 세지 않는다', t['days']['all'] == both and t['sources'] == 2, t['days']['all'])
    new = {(c['route'], c['k']): c for c in t['changes']}.get((NEW, 'srv')) or {}
    check('집계본만으로도 언제부터 났는지를 가린다', new.get('st') == 'new' and new.get('first') == '2026-11-30T11' and new.get('clean') == 144 and '새로 생김' in out, (new, out))
    ingest(a2)
    check('같은 집계본을 다시 읽어도 그대로다', tr()['days']['all'] == both, tr()['days']['all'])
    blob = open(rpath, encoding='utf-8').read() + open(tpath, encoding='utf-8').read() + open(spath, encoding='utf-8').read()
    check('표에 적힌 쿼리 문자열은 결과에 남지 않는다', 'agg-secret' not in blob and 'token' not in blob)

    one = os.path.join(src, 'rows.csv')
    open(one, 'w', encoding='utf-8').write('\n'.join(['TimeGenerated [UTC];CsMethod;CsUriStem;ScStatus;TimeTaken', '2026-12-01 01:00:05;GET;/api/bookings;200;31', '2026-12-01 01:00:09;POST;/api/bookings;500;120',
                                                      'not a row', '2026-12-01 01:00:11;GET;/api/bookings/7;404;12']) + '\n')
    out = ingest(one)
    d = rt()
    check('건수 열이 없는 표는 한 줄을 요청 하나로 읽고 걸린 시간도 읽는다', d['total'] == 3 and not d.get('aggregated') and '한 줄이 요청 하나' in out and '알아보지 못한 줄 1' in out
          and {r['route']: r.get('p95') for r in d['routes']} == {NEW: 120.0, ONE: 12.0, LIST: 31.0} and tr()['last'] == '2026-12-01T10', (d['total'], d['routes'], out))
    dep = os.path.join(src, 'calls.csv')
    T = '2026-12-01 03:00:00'
    open(dep, 'w', encoding='utf-8').write('\n'.join(['HourUtc,Caller,Request,ResultCode,Count', f'{T},booking-web,GET /api/bookings,200,40', f'{T},booking-web,POST /api/bookings,0,4', f'{T},booking-web,TRACE /api/bookings,200,4',
                                                      f'{T},booking-web,GET /api/bookings,abc,4', f'not-a-time,booking-web,GET /api/bookings,200,4', f'{T},booking-web,GET /api/bookings,200,0']) + '\n')
    out = ingest(dep)
    d = rt()
    check("'메서드 경로'가 한 칸에 든 열을 읽고, 부른 쪽 열의 이름이 시스템 이름과 같으면 그 시스템으로 적는다", d.get('callers') == {'booking-web': 44} and codes().get(LIST) == {'200': 40}, (d.get('callers'), codes()))
    check('상태 코드 0 은 응답 없음으로 센다', codes().get(NEW) == {'0': 4} and '응답 없음 4건' in out, (codes(), out))
    check('메서드 · 상태 코드 · 시각 · 건수를 읽지 못한 줄은 버리고 몇 줄인지 알려 준다', d['total'] == 44 and '알아보지 못한 줄 4' in out, (d['total'], out))

    print('기록 폴더: 새 파일만 알아서 읽기')
    ingest('--clear-trend')
    box, now = os.path.join(src, 'inbox'), time.time()
    os.makedirs(box)

    def drop(name, text, age):
        """폴더에 파일을 넣는다. age 초 전에 들어온 것으로 해 둔다."""
        p = os.path.join(box, name)
        open(p, 'w', encoding='utf-8').write(text)
        os.utime(p, (now - age, now - age))
        return p
    drop('agg-1129.csv', open(a1, encoding='utf-8').read(), 300)
    drop('broken.har', '{"log": 읽을 수 없는 파일', 200)
    late = drop('agg-1130.csv', open(a2, encoding='utf-8').read(), 100)
    drop('.hidden', HEAD + '\n', 50)
    drop('receiving.csv.part', open(a1, encoding='utf-8').read(), 50)
    out = ingest(box)
    check('폴더를 주면 안의 파일을 들어온 순서대로 하나씩 읽는다', 0 <= out.find('agg-1129.csv') < out.find('agg-1130.csv') and '새로 읽은 파일 3개' in out, out)
    check('지도에 얹는 실측은 가장 나중 파일의 것이고, 추이에는 모두 쌓인다', rt()['source'] == 'agg-1130.csv' and tr()['days']['all'] == both, (rt()['source'], tr()['days']['all']))
    check('읽지 못하는 파일이 섞여 있어도 나머지를 읽는다', '읽지 못했습니다' in out and 'broken.har' in out, out)
    check('숨김 파일과 받는 중인 파일은 읽지 않는다', '.hidden' not in out and 'receiving' not in out, out)
    out = ingest(box)
    check('다시 돌리면 이미 읽은 파일은 건너뛴다', '새로 읽을 파일이 없습니다 (이미 읽은 파일 3개)' in out and 'agg-' not in out, out)
    drop('rows.csv', open(one, encoding='utf-8').read(), 20)
    out = ingest(box)
    check('새로 들어온 파일만 읽는다', '새로 읽은 파일 1개 · 이미 읽은 파일 3개' in out and 'rows.csv' in out and 'agg-' not in out, out)
    open(late, 'a', encoding='utf-8').write('2026-11-30 06:00:00,POST,/api/bookings,500,api.booking.example,5\n')      # 같은 파일이 자랐다
    os.utime(late, (now - 10, now - 10))
    out = ingest(box)
    check('읽은 뒤 바뀐 파일은 다시 읽고, 추이에는 더하지 않고 바꿔 넣는다', '새로 읽은 파일 1개' in out and 'agg-1130.csv' in out and [449, 0, 41, 12] in [r[1:] for r in tr()['days']['all']] and [444, 0, 36, 12] not in [r[1:] for r in tr()['days']['all']], (tr()['days']['all'], out))
    memo = open(os.path.join(ws, 'atlas-store', 'inbox.json'), encoding='utf-8').read()
    check('읽은 파일은 지문으로만 기억한다 (파일 이름과 내용을 적지 않는다)', 'agg' not in memo and 'csv' not in memo and 'booking' not in memo and len(json.loads(memo)['seen']) == 4, memo)
    bad = subprocess.run(cmd('ingest', box, a1), capture_output=True, text=True, env=zone)
    check('폴더와 파일을 섞어 주면 받지 않는다', bad.returncode != 0 and '기록 폴더는 하나만' in bad.stdout + bad.stderr, bad.stdout + bad.stderr)
    watch = subprocess.Popen(cmd('ingest', box, '--watch', '--every', '2'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=zone)
    try:
        time.sleep(1.5)
        open(os.path.join(box, 'agg-1202.csv'), 'w', encoding='utf-8').write(HEAD + '\n2026-12-02 05:00:00,POST,/api/bookings,500,api.booking.example,7\n')
        seen = False
        for _ in range(60):
            time.sleep(0.5)
            if tr()['last'] == '2026-12-02T14':
                seen = True
                break
        check('--watch 는 끝내지 않고 기다리다가 새로 들어온 파일을 읽는다', seen and watch.poll() is None, (tr()['last'], watch.poll()))
    finally:
        watch.terminate()
        watch.wait(10)

# 18) 최근 변경: 오류가 새로 생겼을 때 "그 무렵 무엇이 바뀌었나"를 보려고, 분석할 때 소스의 최근 커밋을 모아 둔다
#   · 시험용 프로젝트를 임시 폴더에 복사해 git 저장소로 만들고, 시각을 정해 커밋한다.
#   · 가져오는 것은 시각 · 해시 · 제목 · 건드린 파일뿐이다. 작성자와 바뀐 내용은 담지 않는다.
print('최근 변경: 그 무렵 바뀐 코드')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    import re
    repo, now = os.path.join(src, 'booking'), int(time.time())
    shutil.copytree(os.path.join(REPO, 'fixtures', 'booking'), repo)

    def g(*a, when=None):
        env = {**os.environ, **({'GIT_AUTHOR_DATE': f'{when} +0900', 'GIT_COMMITTER_DATE': f'{when} +0900'} if when else {})}
        r = subprocess.run(['git', '-C', repo, '-c', 'user.name=Atlas Tester', '-c', 'user.email=tester@example.invalid', '-c', 'commit.gpgsign=false', *a], capture_output=True, text=True, env=env)
        if r.returncode:
            raise SystemExit(f"git {' '.join(a)} 실패\n{r.stdout}\n{r.stderr}")
    g('init', '-q')
    g('add', '-A')
    g('commit', '-q', '-m', '처음 올림', when=now - 40 * 86400)
    open(os.path.join(repo, 'booking-web', 'src', 'api.ts'), 'a', encoding='utf-8').write('\n// 목록 화면의 문구를 고쳤다\n')
    open(os.path.join(repo, 'notes.txt'), 'w', encoding='utf-8').write('지도에 올라오지 않는 파일\n')
    g('add', '-A')
    g('commit', '-q', '-m', '웹: 목록 화면 문구', when=now - 26 * 3600)
    open(os.path.join(repo, 'booking-server', 'app', 'routes.py'), 'a', encoding='utf-8').write('\n# 예약 금액 검증을 바꿨다\n')
    g('commit', '-q', '-am', '예약 등록: 금액 검증 변경', when=now - 3 * 3600)
    cfg = os.path.join(ws, 'atlas.config.json')
    cpath = os.path.join(ws, 'atlas-changes.json')
    atlas(cfg, 'init', 'link-check-changes')
    atlas(cfg, 'add', repo)
    out = atlas(cfg, 'sync', '--no-fetch')
    ch = json.load(open(cpath, encoding='utf-8'))
    subj = [c['s'] for c in ch['commits']]
    check('분석할 때 소스의 최근 커밋을 모은다 (새것부터: 시각 · 해시 · 제목)', subj == ['예약 등록: 금액 검증 변경', '웹: 목록 화면 문구'] and ch['commits'][0]['t'] == now - 3 * 3600
          and all(re.fullmatch(r'[0-9a-f]{7,12}', c['h']) for c in ch['commits']) and '최근 변경: 지난 30일의 커밋 2개' in out, (ch['commits'], out))
    check('30일이 넘은 커밋은 담지 않는다', '처음 올림' not in subj and ch['days'] == 30, subj)
    check('커밋이 건드린 파일 가운데 지도에 있는 것만 유닛에 붙인다', ch['files'] == {'booking': {'booking-server/app/routes.py': [0], 'booking-web/src/api.ts': [1]}}, ch['files'])
    check('커밋이 어느 시스템을 건드렸는지와 파일 수를 적는다', [(c['sys'], c['n']) for c in ch['commits']] == [(['booking-server'], 1), (['booking-web'], 2)], ch['commits'])
    blob = open(cpath, encoding='utf-8').read()
    check('작성자와 바뀐 내용은 담지 않는다', 'Atlas Tester' not in blob and 'example.invalid' not in blob and '금액 검증을 바꿨다' not in blob and '문구를 고쳤다' not in blob)
    plain = os.path.join(src, 'backoffice')
    shutil.copytree(os.path.join(REPO, 'fixtures', 'backoffice'), plain)
    atlas(cfg, 'add', plain)
    atlas(cfg, 'sync', '--no-fetch')
    ch = json.load(open(cpath, encoding='utf-8'))
    check('git 저장소가 아닌 소스는 그렇다고 적어 둔다 (바뀌지 않았다고 말하지 않게)', ch['sources'].get('backoffice') == dict(git=False, commits=0) and ch['sources'].get('booking') == dict(git=True, commits=2), ch['sources'])
    rep = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'report'], capture_output=True, text=True).stdout
    check('보고서에는 커밋의 개수만 나온다', '최근 변경 (개수만)' in rep and '커밋 2' in rep and '금액 검증' not in rep and '목록 화면' not in rep, rep[-600:])
    atlas(cfg, 'site')
    check('사이트로 내보낼 때 최근 변경도 함께 나간다', os.path.exists(os.path.join(ws, 'site', 'atlas-changes.json')))
    edit(cfg, lambda d: d.__setitem__('changes', False))
    atlas(cfg, 'sync', '--no-fetch')
    check('설정에서 끄면 모으지 않고, 모아 둔 것도 지운다', not os.path.exists(cpath))

# 19) 더해 이은 경로: base + "/a/" + id + "/b" 처럼 한 식에서 더해 만든 주소를 한 경로로 읽는다
#   조각을 따로 읽으면 뒤 조각("/cancel")은 못 이은 호출로 남고, 앞 조각("/pay/approvals/")은 엉뚱한 API(승인)에 붙는다.
print('더해 이은 경로: 한 식에서 더해 만든 주소')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    put(os.path.join(src, 'pay', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'pay', 'src', 'main', 'java', 'demo', 'PayApi.java'), 'package demo;\nimport org.springframework.web.bind.annotation.*;\n@RestController\n@RequestMapping("/pay/approvals")\npublic class PayApi {\n'
        '    @PostMapping\n    public String approve() { return ""; }\n    @PostMapping("/{id}/cancel")\n    public String cancel(@PathVariable String id) { return ""; }\n    @GetMapping("/{id}")\n    public String one(@PathVariable String id) { return ""; }\n}\n')
    put(os.path.join(src, 'front', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'front', 'src', 'main', 'java', 'demo', 'PayClient.java'), 'package demo;\nimport org.springframework.web.client.RestTemplate;\npublic class PayClient {\n    private RestTemplate restTemplate;\n    private String baseUrl;\n'
        '    public void approve(Object body) { restTemplate.postForObject(baseUrl + "/pay/approvals", body, String.class); }\n'
        '    public void cancel(String id) { restTemplate.postForObject(baseUrl + "/pay/approvals/" + id + "/cancel", null, String.class); }\n'
        '    public String one(Order order) { return restTemplate.getForObject(baseUrl + "/pay/approvals/" + order.getPaymentId(), String.class); }\n}\n')
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-concat')
    atlas(cfg, 'add', src, '--name', 'mono')
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    calls = {m['n']: [units[h[0]]['m'][h[1]]['n'] for h in m.get('h', [])] for u in units if u['name'] == 'PayClient' for m in u['m']}
    check('"/a/" + 값 + "/b" 는 한 경로로 읽어 맞는 API 에 잇는다', calls.get('cancel') == ['cancel'] and calls.get('approve') == ['approve'], calls)
    check('"/a/" + 값 으로 끝나는 주소는 값 자리가 있는 API 에 잇는다', calls.get('one') == ['one'], calls)
    check('조각을 따로 읽어 생기던 못 이은 호출이 없다', '호출 후보 3개' in out and '맞는 서버가 하나 3' in out and '못 이은' not in out and '호출자 없는 것 0개' in out, out[-600:])

# 14) 요청·응답 값: 비정상 응답의 실제 요청과 응답 (ingest --values)
#   · 기본은 값을 읽지 않는다. --values 를 줄 때만, 비정상 응답의 값을 API 마다 몇 건씩 남긴다(정상 응답의 값은 그때도 남기지 않는다).
#   · 비밀 값으로 보이는 칸과 토큰처럼 생긴 글자는 가린다. JSON 도 폼도 아닌 본문은 어디를 가릴지 몰라 길이만 적는다.
#   · --values-from 으로 준 기록(서버가 비정상 응답만 따로 남긴 상세 로그)은 값만 읽는다. 건수와 추이에는 더하지 않는다.
#   · 값은 작업 공간의 atlas-values.json 에만 둔다. 실측 요약(atlas-runtime.json)과 site 폴더에는 들어가지 않는다.
print('요청·응답 값: 비정상 응답의 실제 요청과 응답')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as logs:
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-values')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'shop'))
    atlas(cfg, 'sync', '--no-fetch')
    rpath, vpath = os.path.join(ws, 'atlas-runtime.json'), os.path.join(ws, 'atlas-values.json')
    vals = lambda: {r['route']: r for r in json.load(open(vpath, encoding='utf-8'))['routes']}
    har = os.path.join(REPO, 'fixtures', 'shop', 'logs', 'capture-mobile.har')

    atlas(cfg, 'ingest', har)
    check('옵션을 주지 않으면 값을 남기지 않는다', not os.path.exists(vpath))
    out = atlas(cfg, 'ingest', har, '--values')
    d = vals()
    post = d['POST /api/orders']['samples']
    check('--values: 비정상 응답만, API 마다 새것부터 남긴다', sorted(d) == ['GET /api/orders/{id}', 'POST /api/orders'] and [x['code'] for x in post] == [0, 500]
          and d['GET /api/orders/{id}']['samples'][0]['path'] == '/api/orders/9999' and '비정상 응답 3건을 API 2곳' in out, (sorted(d), post, out[-400:]))
    check('--values: 요청 본문과 응답 본문을 남긴다(응답을 받지 못했으면 요청만)', post[1].get('req') == {'v': {'sku': 'SKU-010', 'qty': 3}} and post[1].get('res') == {'v': {'error': 'reserve failed'}}
          and post[0].get('req') == {'v': {'sku': 'SKU-003', 'qty': 1}} and 'res' not in post[0], post)
    raw, vraw = open(rpath, encoding='utf-8').read(), open(vpath, encoding='utf-8').read()
    check('--values: 실측 요약에는 여전히 값이 들어가지 않는다', not [w for w in ('SKU-', 'reserve failed', 'not found', 'capture-secret') if w in raw])
    check('--values: 정상 응답의 값 · 헤더 · 쿠키는 그때도 남기지 않는다', 'capture-secret' not in vraw and 'okhttp' not in vraw and '1041' not in vraw, vraw[:300])

    # 서버가 남긴 JSON 한 줄 로그: 건수를 세는 접속 로그와, 비정상 응답만 값과 함께 적은 상세 로그
    jwt = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyIn0.c2lnbmF0dXJlLXZhbHVl'
    access = os.path.join(logs, 'access.log')
    open(access, 'w', encoding='utf-8').write(''.join(f'10.0.0.{i} - - [30/Nov/2026:10:0{i}:00 +0900] "{verb} {path} HTTP/1.1" {code} 12 "-" "shop-app/3.1"\n' for i, (verb, path, code) in enumerate([
        ('POST', '/api/orders', 200), ('POST', '/api/orders', 500), ('GET', '/api/orders/77?token=values-secret-query&page=2', 404), ('POST', '/api/orders/31/cancel', 409), ('GET', '/api/orders/5', 200)])))
    line = lambda **kw: json.dumps(dict(dict(ts='2026-11-30T10:01:00+09:00', method='POST', path='/api/orders', status=500), **kw), ensure_ascii=False) + '\n'
    detail = os.path.join(logs, 'detail.jsonl')
    open(detail, 'w', encoding='utf-8').write(
        line(request_body=dict(sku='SKU-777', qty=2, pin='values-secret-pin', accessToken='values-secret-access', card=dict(number='values-secret-card'), memo='문 앞에 두세요', ref=jwt, items=[dict(password='values-secret-pw', name='컵')]),
             response_body='{"error":"reserve failed","session_id":"values-secret-session"}')
        + line(ts='2026-11-30T10:02:00+09:00', method='GET', path='/api/orders/77', query='token=values-secret-query&page=2', status=404, response=dict(body=dict(error='not found')))
        + line(ts='2026-11-30T10:03:00+09:00', path='/api/orders/31/cancel', status=409, request_body='reason=values-plain-reason&otp=values-secret-otp', response_body='<html>values-secret-html</html>')
        + line(ts='2026-11-30T10:04:00+09:00', status=200, request_body=dict(sku='values-ok-request'), response_body=dict(id='values-ok-response')))

    base = atlas(cfg, 'ingest', access)
    n0 = json.load(open(rpath, encoding='utf-8'))['total']
    out = atlas(cfg, 'ingest', access, '--values-from', detail)
    rt = json.load(open(rpath, encoding='utf-8'))
    d, vraw = vals(), open(vpath, encoding='utf-8').read()
    check('--values-from: 값만 읽고 건수에는 더하지 않는다', rt['total'] == n0 == 5 and sum(r['n'] for r in rt['routes']) == 5 and '비정상 응답 3건을 API 3곳' in out, (n0, rt['total'], out[-300:]))
    req = d['POST /api/orders']['samples'][0]['req']['v']
    check('가리기: 이름이 비밀을 뜻하는 칸은 안쪽까지 가린다', req['pin'] == req['accessToken'] == req['card'] == req['items'][0]['password'] == '‹가림›'
          and d['POST /api/orders']['samples'][0]['res']['v'] == {'error': 'reserve failed', 'session_id': '‹가림›'}, (req, d['POST /api/orders']['samples'][0].get('res')))
    check('가리기: 토큰처럼 생긴 글자는 칸 이름과 상관없이 가리고, 그 밖의 값은 그대로 둔다', req['ref'] == '‹가림›' and req['sku'] == 'SKU-777' and req['qty'] == 2 and req['memo'] == '문 앞에 두세요' and req['items'][0]['name'] == '컵', req)
    one = d['GET /api/orders/{id}']['samples'][0]
    check('가리기: 쿼리 문자열도 같은 방식으로 가린다', one['path'] == '/api/orders/77' and one['query'] == 'token=‹가림›&page=2' and one['res'] == {'v': {'error': 'not found'}}, one)
    form = d['POST /api/orders/{id}/cancel']['samples'][0]
    check('폼 본문은 칸별로 가리고, JSON 도 폼도 아닌 본문은 길이만 적는다', form['req'] == {'v': {'reason': 'values-plain-reason', 'otp': '‹가림›'}} and list(form['res']) == ['note'] and 'values-secret-html' not in vraw, form)
    check('가린 값과 정상 응답의 값은 파일 어디에도 없다', not [w for w in ('values-secret', 'values-ok', jwt) if w in vraw], [w for w in ('values-secret', 'values-ok', jwt) if w in vraw])
    check('값을 읽어도 실측 요약은 그대로다', not [w for w in ('SKU-777', 'values-', 'reserve failed', '문 앞') if w in open(rpath, encoding='utf-8').read()])

    out = atlas(cfg, 'ingest', access, '--values')
    d = vals()
    check('본문이 없는 접속 로그는 실제 경로와 쿼리만 남기고, 그 사실을 알려 준다', d['GET /api/orders/{id}']['samples'][0] == dict(code=404, path='/api/orders/77', t=d['GET /api/orders/{id}']['samples'][0]['t'], query='token=‹가림›&page=2')
          and '본문이 없어' in out and 'values-secret-query' not in open(vpath, encoding='utf-8').read(), (d.get('GET /api/orders/{id}'), out[-300:]))

    many = os.path.join(logs, 'many.jsonl')
    open(many, 'w', encoding='utf-8').write(''.join(line(ts=f'2026-11-30T10:{i:02d}:00+09:00', request_body=dict(sku=f'SKU-{i:03d}')) for i in range(9)))
    atlas(cfg, 'ingest', many, '--values')
    box = vals()['POST /api/orders']
    check('API 하나에 남기는 것은 마지막 5건까지다(전체 건수는 따로 적는다)', box['n'] == 9 and [x['req']['v']['sku'] for x in box['samples']] == ['SKU-008', 'SKU-007', 'SKU-006', 'SKU-005', 'SKU-004'], box)

    edit(cfg, lambda doc: doc.setdefault('runtime', {}).update(mask=['sku']))
    atlas(cfg, 'ingest', many, '--values')
    check('설정(runtime.mask)에 적은 칸은 더 가린다', {x['req']['v']['sku'] for x in vals()['POST /api/orders']['samples']} == {'‹가림›'})
    edit(cfg, lambda doc: doc['runtime'].pop('mask'))

    atlas(cfg, 'site')
    check('site 폴더에는 값을 넣지 않는다', os.path.exists(vpath) and 'atlas-values.json' not in os.listdir(os.path.join(ws, 'site')) and 'SKU-00' not in ''.join(open(os.path.join(ws, 'site', f), encoding='utf-8').read() for f in os.listdir(os.path.join(ws, 'site')) if f.endswith('.json')))
    atlas(cfg, 'ingest', access)
    check('옵션 없이 다시 읽으면 남겨 둔 값을 지운다(지도의 실측과 다른 기록의 값이 남지 않게)', not os.path.exists(vpath))
    atlas(cfg, 'ingest', many, '--values')
    atlas(cfg, 'ingest', '--clear')
    check('--clear 는 값도 함께 지운다', not os.path.exists(vpath) and not os.path.exists(rpath))

# 18) 실시간: 기록을 어디서 끌어오는지는 환경마다 다르므로, 설정에 적은 명령을 돌려 그 출력을 따라 읽는다
#   · 명령은 기록을 한 줄씩 내놓기만 하면 된다. 여기서는 파일을 내놓고 기다리는(또는 끝나 버리는) 작은 스크립트를 쓴다.
#   · 명령이 끝나면 다시 돌려야 하고, 끄면 명령이 띄운 것까지 함께 끝나야 한다.
print('실시간: 설정에 적은 명령을 돌려 읽기')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    import shlex
    import signal
    import time
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-live')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'booking'))
    atlas(cfg, 'sync', '--no-fetch')
    me = [sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg]
    rpath, vpath = os.path.join(ws, 'atlas-runtime.json'), os.path.join(ws, 'atlas-values.json')
    feed, access, detail, marks = (os.path.join(src, n) for n in ('feed.py', 'access.log', 'detail.jsonl', 'marks.txt'))
    open(feed, 'w', encoding='utf-8').write(
        "import os, sys, time\n"
        "lines, marks, mode = sys.argv[1:4]\n"
        "open(marks, 'a').write(str(os.getpid()) + '\\n')\n"
        "sys.stdout.write(open(lines, encoding='utf-8').read())\n"
        "sys.stdout.flush()\n"
        "if mode == 'exit':\n"
        "    sys.stderr.write('feed: 연결이 끊겼습니다\\n')\n"
        "    sys.exit(3)\n"
        "while True:\n"
        "    time.sleep(1)\n")
    row = lambda req, code: f'192.0.2.9 - - [02/Dec/2026:10:00:00 +0900] "{req} HTTP/1.1" {code} 120 "-" "curl/8"'
    open(access, 'w', encoding='utf-8').write('\n'.join([row('GET /api/bookings', 200)] * 5 + [row('POST /api/bookings', 500)] * 2) + '\n')
    open(detail, 'w', encoding='utf-8').write(json.dumps(dict(ts='2026-12-02T10:00:00+09:00', method='POST', path='/api/bookings', status=500,
                                                              request_body=dict(room='live-room-7'), response_body=dict(code='E_LIVE'))) + '\n')
    command = lambda lines, mode: ' '.join(shlex.quote(x) for x in (sys.executable, feed, lines, marks, mode))
    doc = lambda path: json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    alive = lambda pid: not subprocess.run(['kill', '-0', str(pid)], capture_output=True).returncode

    def until(ok, secs=20):
        for _ in range(int(secs / 0.2)):
            try:
                if ok():
                    return True
            except (ValueError, KeyError, IndexError, OSError):
                pass                                    # 쓰는 도중의 파일을 읽었을 수 있다
            time.sleep(0.2)
        return False

    r = subprocess.run(me + ['ingest', '--live'], capture_output=True, text=True)
    check('실시간: 설정에 명령이 없으면 어떻게 적는지 알려 준다', r.returncode != 0 and 'runtime.live' in r.stdout + r.stderr and 'command' in r.stdout + r.stderr, r.stdout + r.stderr)
    edit(cfg, lambda d: d.setdefault('runtime', {}).update(live=[dict(name='예약 서버', command=command(access, 'stay'), instance='https://api.booking.example/'),
                                                                  dict(name='예약 서버 상세', command=command(detail, 'stay'), values=True)]))
    r = subprocess.run(me + ['ingest', '--live', '없는 이름'], capture_output=True, text=True)
    check('실시간: 없는 이름을 고르면 있는 이름을 알려 준다', r.returncode != 0 and '예약 서버' in r.stdout + r.stderr, r.stdout + r.stderr)
    live = subprocess.Popen(me + ['ingest', '--live', '--every', '0.3', '--window', '120'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        got = until(lambda: doc(rpath)['total'] == 7 and all(x['state'] == 'up' for x in doc(rpath)['live']['sources']) and doc(vpath)['routes'])
        d, v = doc(rpath), doc(vpath)
        check('실시간: 명령이 내놓는 줄을 읽어 지도에 얹는다', got and d['source'] == '예약 서버' and {x['route']: x['codes'] for x in d['routes']} == {'GET /api/bookings': {'200': 5}, 'POST /api/bookings': {'500': 2}}, d)
        check('실시간: 명령마다 받고 있는지를 적는다', d.get('live', {}).get('on') is True and [(x['name'], x['state'], x['lines']) for x in d['live']['sources']] == [('예약 서버', 'up', 7), ('예약 서버 상세', 'up', 1)], d.get('live'))
        check('실시간: 명령에 적어 둔 주소를 받은 주소로 쓴다', d.get('instances') == {'api.booking.example': 7}, d.get('instances'))
        check('실시간: 값만 읽는 명령은 건수에 더하지 않고 값만 남긴다', d['total'] == 7 and v.get('source') == '예약 서버 상세' and 'live-room-7' in json.dumps(v, ensure_ascii=False), (d['total'], v))
        check('실시간: 실측에는 명령을 적지 않는다', 'feed.py' not in open(rpath, encoding='utf-8').read() and 'command' not in d.get('live', {}))
        pids = [int(x) for x in open(marks).read().split()]
        live.send_signal(signal.SIGTERM)
        out = live.communicate(timeout=15)[0]
        d = doc(rpath)
        check('실시간: 끄면 정리하고 끝내며, 꺼졌다고 적어 둔다', live.returncode == 0 and '끝냈습니다' in out and d['live']['on'] is False and {x['state'] for x in d['live']['sources']} == {'off'} and d['total'] == 7, (live.returncode, out, d.get('live')))
        check('실시간: 끄면 명령이 띄운 것도 함께 끝난다', len(pids) == 2 and until(lambda: not any(alive(p) for p in pids), 8), pids)
        check('실시간: 읽은 것은 추이에도 쌓인다', doc(os.path.join(ws, 'atlas-trend.json')).get('sources') == 1, doc(os.path.join(ws, 'atlas-trend.json')).get('sources'))
    finally:
        if live.poll() is None:
            live.kill()
    os.remove(marks)
    edit(cfg, lambda d: d['runtime'].update(live=[dict(name='끊기는 서버', command=command(access, 'exit'))]))
    live = subprocess.Popen(me + ['ingest', '--live', '--every', '0.3', '--window', '120'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        again = until(lambda: len(open(marks).read().split()) >= 2 and doc(rpath)['total'] >= 14)
        live.send_signal(signal.SIGTERM)
        out = live.communicate(timeout=15)[0]
        check('실시간: 명령이 끝나면 다시 돌려 이어 읽는다', again, (os.path.exists(marks) and open(marks).read(), doc(rpath).get('total'), out))
        check('실시간: 명령이 끝난 까닭(종료 코드와 마지막 오류 줄)을 알려 준다', "'끊기는 서버' 명령이 끝났습니다(종료 코드 3): feed: 연결이 끊겼습니다" in out and '다시 잇습니다' in out, out)
    finally:
        if live.poll() is None:
            live.kill()
    edit(cfg, lambda d: d['runtime'].update(live=[dict(name='죽는 서버', command='kill -TERM $$'), dict(name='죽은 것을 알리는 서버', command='exit 143')]))
    live = subprocess.Popen(me + ['ingest', '--live', '--every', '0.3'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(2.5)
        live.send_signal(signal.SIGTERM)
        out = live.communicate(timeout=15)[0]
        check('실시간: 신호로 끝난 명령은 종료 코드 대신 어느 신호인지 알려 준다', "'죽는 서버' 명령이 끝났습니다(신호로 끝남: SIGTERM)" in out and "'죽은 것을 알리는 서버' 명령이 끝났습니다(종료 코드 143 · 신호로 끝난 듯함: SIGTERM)" in out and '-15' not in out, out)
    finally:
        if live.poll() is None:
            live.kill()
    r = subprocess.run(me + ['ingest', '--live', '--watch'], capture_output=True, text=True)
    check('실시간: 폴더 지켜보기(--watch)와는 함께 쓰지 않는다', r.returncode != 0 and '--watch' in r.stdout + r.stderr, r.stdout + r.stderr)
    edit(cfg, lambda d: d['runtime'].update(live=[dict(name='값만', command='true', values=True)]))
    r = subprocess.run(me + ['ingest', '--live'], capture_output=True, text=True)
    check('실시간: 값만 읽는 명령뿐이면 받지 않는다', r.returncode != 0 and '값만 읽는 명령' in r.stdout + r.stderr, r.stdout + r.stderr)
    edit(cfg, lambda d: d['runtime'].update(live=[dict(name='x')]))
    r = subprocess.run(me + ['ingest', '--live'], capture_output=True, text=True)
    check('실시간: 명령이 빠진 줄은 몇 번째인지 알려 준다', r.returncode != 0 and '1번째' in r.stdout + r.stderr, r.stdout + r.stderr)

# 19) 앱 로그: 접속 로그가 없는 서버도 앱 로그는 남긴다. 오류 줄의 스택 추적과 로그를 남긴 클래스로 지도의 유닛 · 메서드를 찾는다
#   · 스택 추적은 가장 안쪽 원인(Caused by 의 마지막)에서 우리 코드의 첫 프레임이 자리다. 이름만 같은 남의 클래스는 잡지 않는다.
#   · 남기는 것은 횟수 · 예외의 종류 · 줄 번호 · 시각뿐이다. 접속 로그의 실측과는 따로 둔다.
print('앱 로그: 클래스 · 메서드로 지도에 얹기')
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    import signal
    import time
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-applog')
    for name in ('shop', 'booking', 'backoffice'):
        atlas(cfg, 'add', os.path.join(REPO, 'fixtures', name))
    atlas(cfg, 'sync', '--no-fetch')
    me = [sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg]
    run = lambda *a, **k: subprocess.run(me + list(a), capture_output=True, text=True, env={**os.environ, 'TZ': 'Asia/Seoul'}, **k)
    apath, rpath = os.path.join(ws, 'atlas-applog.json'), os.path.join(ws, 'atlas-runtime.json')
    adoc = lambda: json.load(open(apath, encoding='utf-8'))
    place = lambda d=None: {(x['id'], x['m']): x for x in (d or adoc())['places']}

    def write(name, text):
        path = os.path.join(src, name)
        open(path, 'w', encoding='utf-8').write(text)
        return path

    java = write('service.log', "\n".join([
        '2026-12-01T10:00:00.100+09:00  INFO 71 --- [order-service] [nio-8080-exec-1] c.shop.order.OrderController             : 주문 접수 applog-secret-7',
        '2026-12-01T10:00:01.200+09:00 ERROR 71 --- [order-service] [nio-8080-exec-1] c.shop.order.OrderController             : 주문 실패 card=applog-secret-7',
        'com.shop.order.OrderFailedException: payment failed for applog-secret-7',
        '\tat com.shop.order.OrderService.place(OrderService.java:26)',
        '\tat com.shop.order.OrderController.create(OrderController.java:21)',
        '\tat org.springframework.web.servlet.FrameworkServlet.service(FrameworkServlet.java:897)',
        'Caused by: java.net.SocketTimeoutException: Read timed out',
        '\tat java.base/sun.nio.ch.NioSocketImpl.timedRead(NioSocketImpl.java:288)',
        '\tat org.other.PaymentClient.requestPayment(PaymentClient.java:12)',
        '\tat com.shop.order.PaymentClient.requestPayment(PaymentClient.java:12)',
        '\tat com.shop.order.OrderService.lambda$place$0(OrderService.java:25)',
        '\t... 31 common frames omitted',
        '2026-12-01T10:00:02.300+09:00 ERROR 71 --- [order-service] [nio-8080-exec-2] c.shop.order.OrderController             : 주문 실패',
        'com.shop.order.OrderFailedException: payment failed',
        '\tat com.shop.order.OrderService.place(OrderService.java:26)',
        'Caused by: java.net.SocketTimeoutException: Read timed out',
        '\tat com.shop.order.PaymentClient.requestPayment(PaymentClient.java:13)',
        '2026-12-01T10:00:03.400+09:00  WARN 71 --- [order-service] [nio-8080-exec-3] c.shop.order.InventoryClient             : 재고 응답이 늦습니다',
        '2026-12-01T10:00:04.500+09:00  WARN 71 --- [order-service] [   scheduling-1] com.zaxxer.hikari.pool.HikariPool        : clock leap detected',
        '2026-12-01T10:00:05.600+09:00 ERROR 71 --- [order-service] [nio-8080-exec-4] o.s.web.servlet.DispatcherServlet        : 처리 실패',
        'java.lang.IllegalStateException: boom',
        '\tat org.other.OrderService.place(OrderService.java:26)',
        '\tat org.springframework.web.servlet.DispatcherServlet.doDispatch(DispatcherServlet.java:1089)']) + '\n')
    out = run('ingest', java, '--applog').stdout
    d, p = adoc(), place()
    pay = p.get(('order-service:PaymentClient', 'requestPayment'), {})
    check('앱 로그: 스택 추적의 가장 안쪽 원인에서 우리 코드의 첫 프레임을 자리로 본다', pay.get('err') == 2 and pay.get('ex') == [['SocketTimeoutException', 2]] and pay.get('lines') == [[12, 1], [13, 1]]
          and ('order-service:OrderService', 'place') not in p and ('order-service:OrderController', 'create') not in p, d['places'])
    check('앱 로그: 스택 추적이 없으면 로그를 남긴 클래스가 자리다 (줄여 적힌 패키지도 알아본다)', p.get(('order-service:InventoryClient', ''), {}).get('warn') == 1 and '경고 1' in out, (d['places'], out))
    check('앱 로그: 이름만 같은 남의 클래스와 라이브러리는 우리 것으로 잡지 않는다', d['matched'] == 3 and d['levels'] == dict(ERROR=3, WARN=2) and sorted(k for k, _ in d['unmatched']) == ['DispatcherServlet', 'HikariPool']
          and '지도에서 찾지 못한 곳' in out, (d['matched'], d['levels'], d['unmatched'], out))
    check('앱 로그: 오류와 경고만 세고, 처음과 마지막 시각을 적는다', d['events'] == 5 and d['lines'] == 23 and pay.get('first') == '2026-12-01T10:00:01' and pay.get('last') == '2026-12-01T10:00:02', (d['events'], d['lines'], pay))
    check('앱 로그: 메시지는 남기지 않는다', 'applog-secret-7' not in open(apath, encoding='utf-8').read() and 'payment failed' not in open(apath, encoding='utf-8').read() and 'applog-secret-7' not in out)

    plain = write('service.log.2026-11-30-10-0.log', "\n".join([
        '10:15:00.001 INFO OrderController [create 21] [http-nio-8080-exec-1] 주문 접수',
        '10:15:00.120 ERROR OrderService [place 26] [http-nio-8080-exec-1] 결제 실패',
        '10:15:01.300 ERROR OrderService [nosuch 27] [http-nio-8080-exec-2] 결제 실패',
        '10:15:02.300 WARN PaymentClient [requestPayment 12] [http-nio-8080-exec-2] 응답 지연',
        '10:15:02.400 WARN PaymentClient [send 8] [http-nio-8080-exec-2] 응답 지연',
        '10:15:03.000 ERROR Unknown [x 1] [main] 모르는 클래스']) + '\n')
    out = run('ingest', plain, '--applog').stdout
    d, p = adoc(), place()
    check('앱 로그: "클래스 [메서드 줄]" 꼴의 로그에서 메서드와 줄을 읽는다 (메서드 이름이 틀려도 줄로 찾는다)', p.get(('order-service:OrderService', 'place'), {}).get('err') == 2
          and p[('order-service:OrderService', 'place')]['lines'] == [[26, 1], [27, 1]], d['places'])
    check('앱 로그: 시각만 찍힌 줄의 날짜는 파일 이름에서 읽는다', p.get(('order-service:OrderService', 'place'), {}).get('first') == '2026-11-30T10:15:00', p.get(('order-service:OrderService', 'place')))
    check('앱 로그: 같은 이름의 클래스가 여러 시스템에 있으면 그 메서드를 가진 쪽을 고른다', p.get(('order-service:PaymentClient', 'requestPayment'), {}).get('warn') == 1, d['places'])
    check('앱 로그: 메서드와 줄로도 가리지 못하면 고르지 않고 알려 준다', ('order-service:PaymentClient', '') not in p and ('booking-server:PaymentClient', '') not in p and ['PaymentClient', 1] in d['unmatched'] and '--system' in out, (d['places'], d['unmatched'], out))
    run('ingest', plain, '--applog', '--system', 'order-service')
    p = place()
    check('앱 로그: --system 으로 그 로그를 남긴 시스템을 알려 주면 고른다', p.get(('order-service:PaymentClient', ''), {}).get('warn') == 1 and adoc()['matched'] == 4, adoc()['places'])
    r = run('ingest', plain, '--applog', '--system', '없는 시스템')
    check('앱 로그: 모르는 시스템을 주면 있는 시스템을 알려 준다', r.returncode != 0 and 'order-service' in r.stdout + r.stderr, r.stdout + r.stderr)

    py = write('booking.log', "\n".join([
        '2026-12-01 09:00:00,120 ERROR [app.routes] 예약 실패',
        'Traceback (most recent call last):',
        '  File "/srv/booking/booking-server/app/routes.py", line 27, in create_booking',
        '    PaymentClient().charge(body)',
        '  File "/srv/booking/booking-server/app/payment_client.py", line 10, in charge',
        '    raise TimeoutError("payment timeout")',
        'TimeoutError: payment timeout',
        '2026-12-01 09:00:01,000 ERROR [web] 화면 오류',
        'TypeError: Cannot read properties of undefined',
        '    at createBooking (/app/booking-web/src/api.ts:12:9)',
        '    at processTicksAndRejections (node:internal/process/task_queues:95:5)',
        '2026-12-01 09:00:02,000 ERROR [web] 화면 오류',
        'TypeError: x is undefined',
        '    at fetchOrder (src/api.ts:3:1)']) + '\n')
    run('ingest', py, '--applog')
    d, p = adoc(), place()
    check('앱 로그: 파이썬의 스택 추적은 맨 끝 프레임이 가장 안쪽이다', p.get(('booking-server:PaymentClient', 'charge'), {}).get('ex') == [['TimeoutError', 1]] and ('booking-server:routes', 'create_booking') not in p, d['places'])
    check('앱 로그: 자바스크립트의 프레임은 파일 경로의 끝이 맞는 유닛으로 찾는다', p.get(('booking-web:api', 'createBooking'), {}).get('lines') == [[12, 1]], d['places'])
    check('앱 로그: 경로의 끝이 여러 시스템의 파일과 똑같이 맞으면 고르지 않는다', d['matched'] == 2 and ['api.ts', 1] in d['unmatched'], (d['matched'], d['unmatched']))

    js = write('app.jsonl', "\n".join(json.dumps(x) for x in [
        {'@timestamp': '2026-12-01T11:00:00.000+09:00', 'level': 'ERROR', 'logger_name': 'com.shop.order.OrderController', 'message': 'applog-secret-7',
         'stack_trace': 'java.lang.IllegalArgumentException: bad sku\n\tat com.shop.order.OrderService.find(OrderService.java:18)\n\tat com.shop.order.OrderController.find(OrderController.java:16)'},
        {'@timestamp': '2026-12-01T11:00:01.000+09:00', 'level': 'WARN', 'logger_name': 'com.shop.order.InventoryClient', 'message': 'slow', 'caller_method_name': 'reserve', 'caller_line_number': 12},
        {'@timestamp': '2026-12-01T11:00:02.000+09:00', 'level': 'INFO', 'logger_name': 'com.shop.order.OrderController', 'message': 'ok'}]) + '\n')
    run('ingest', js, '--applog')
    p = place()
    check('앱 로그: JSON 한 줄로 남긴 로그도 읽는다 (스택 추적 · 남긴 곳의 메서드와 줄)', p.get(('order-service:OrderService', 'find'), {}).get('ex') == [['IllegalArgumentException', 1]]
          and p.get(('order-service:InventoryClient', 'reserve'), {}).get('lines') == [[12, 1]] and adoc()['events'] == 2, adoc()['places'])
    odd = write('odd.log', '[E] 2026-12-01 12:00:00 |OrderService|place|26| 실패\n[I] 2026-12-01 12:00:01 |OrderService|find|18| 조회\n')
    run('ingest', odd, '--applog', '--regex', r'^\[(?P<lv>[EWI])\] (?P<time>\S+ \S+) \|(?P<cls>\w+)\|(?P<method>\w+)\|(?P<line>\d+)\|')
    bad = run('ingest', odd, '--applog', '--regex', r'^\[E\] (?P<time>\S+ \S+) \|(?P<cls>\w+)\|(?P<method>\w+)\|(?P<line>\d+)\|(?P<level>)')
    run('ingest', odd, '--applog', '--regex', r'^\[(?:E(?P<level>)|[WI])\] (?P<time>\S+ \S+) \|(?P<cls>\w+)\|(?P<method>\w+)\|(?P<line>\d+)\|')
    check('앱 로그: 알아보지 못하는 꼴은 글자꼴(--regex)로 알려 준다 (level 이 있어야 사건의 첫 줄이다)', bad.returncode == 0 and adoc()['events'] == 0, (bad.stdout, adoc()))
    run('ingest', odd, '--applog', '--regex', r'^\[(?P<level>E)RROR\]|^\[E\] (?P<time>\S+ \S+) \|(?P<cls>\w+)\|(?P<method>\w+)\|(?P<line>\d+)\|')
    odd2 = write('odd2.log', 'ERROR|2026-12-01 12:00:00|OrderService|place|26|실패\nINFO|2026-12-01 12:00:01|OrderService|find|18|조회\n')
    run('ingest', odd2, '--applog', '--regex', r'^(?P<level>\w+)\|(?P<time>[^|]+)\|(?P<cls>\w+)\|(?P<method>\w+)\|(?P<line>\d+)\|')
    p = place()
    check('앱 로그: 글자꼴로 알려 준 칸(level · time · cls · method · line)을 읽는다', p.get(('order-service:OrderService', 'place'), {}).get('err') == 1 and p[('order-service:OrderService', 'place')]['first'] == '2026-12-01T12:00:00' and adoc()['events'] == 1, adoc()['places'])

    atlas(cfg, 'ingest', os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'))
    before = open(rpath, encoding='utf-8').read()
    run('ingest', java, '--applog')
    check('앱 로그: 접속 로그의 실측과 따로 둔다 (한쪽을 읽어도 다른 쪽은 그대로다)', open(rpath, encoding='utf-8').read() == before and adoc()['matched'] == 3)
    atlas(cfg, 'ingest', os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'))
    check('앱 로그: 접속 로그를 다시 읽어도 앱 로그의 오류는 남는다', os.path.exists(apath) and adoc()['matched'] == 3)
    atlas(cfg, 'site')
    check('앱 로그: 공유용 폴더에 함께 내보낸다', os.path.exists(os.path.join(ws, 'site', 'atlas-applog.json')))
    before = open(rpath, encoding='utf-8').read()
    r = run('ingest', '-', '--applog', '--follow', '--every', '0.2', input=open(java, encoding='utf-8').read())
    check('앱 로그: 따라 읽을 때도 사건으로 묶어 자리를 찾고, 접속 로그의 실측은 건드리지 않는다', r.returncode == 0 and '지도에 맞은 것 3건' in r.stdout and adoc()['source'] == '표준 입력' and adoc()['window'].startswith('최근')
          and place().get(('order-service:PaymentClient', 'requestPayment'), {}).get('err') == 2 and open(rpath, encoding='utf-8').read() == before, (r.stdout, r.stderr))
    r = run('ingest', src, '--applog')
    check('앱 로그: 기록 폴더와는 함께 쓰지 않는다', r.returncode != 0 and '--applog' in r.stdout + r.stderr, r.stdout + r.stderr)

    import shlex
    feed = write('feed.py', "import sys, time\nsys.stdout.write(open(sys.argv[1], encoding='utf-8').read())\nsys.stdout.flush()\nwhile True:\n    time.sleep(1)\n")
    command = lambda path: ' '.join(shlex.quote(x) for x in (sys.executable, feed, path))
    edit(cfg, lambda c: c.setdefault('runtime', {}).update(live=[dict(name='주문 서버', command=command(os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'))),
                                                                  dict(name='주문 서버 앱 로그', command=command(plain), applog=True, system='order-service')]))
    atlas(cfg, 'ingest', '--clear')
    check('앱 로그: --clear 는 앱 로그의 오류도 함께 지운다', not os.path.exists(apath) and not os.path.exists(rpath))
    live = subprocess.Popen(me + ['ingest', '--live', '--every', '0.3', '--window', '120'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        ok = False
        for _ in range(100):
            time.sleep(0.2)
            try:
                ok = adoc()['matched'] == 4 and json.load(open(rpath, encoding='utf-8'))['total'] > 100
            except (OSError, ValueError, KeyError):
                ok = False
            if ok:
                break
        d, rd = adoc() if ok else {}, json.load(open(rpath, encoding='utf-8')) if ok else {}
        check('앱 로그: 실시간에서는 applog 를 켠 명령만 앱 로그로 읽고 나머지는 접속 로그로 읽는다', ok and d['source'] == '주문 서버 앱 로그' and rd['source'] == '주문 서버'
              and place(d).get(('order-service:PaymentClient', 'requestPayment'), {}).get('warn') == 1 and [x['name'] for x in d['live']['sources']] == ['주문 서버', '주문 서버 앱 로그'] and d['live']['on'], (d, rd.get('source')))
        live.send_signal(signal.SIGTERM)
        live.communicate(timeout=15)
        check('앱 로그: 실시간을 끄면 앱 로그 쪽에도 꺼졌다고 적어 둔다', adoc()['live']['on'] is False and adoc()['matched'] == 4, adoc().get('live'))
    finally:
        if live.poll() is None:
            live.kill()
    edit(cfg, lambda c: c['runtime'].update(live=[dict(name='x', command='true', applog=True, values=True)]))
    r = run('ingest', '--live')
    check('앱 로그: 값만 읽기와 앱 로그를 한 명령에 함께 켜면 받지 않는다', r.returncode != 0 and 'applog' in r.stdout + r.stderr, r.stdout + r.stderr)

# 데이터 흐름: 앱 → API → 서버 코드 → DB 테이블 · 컬럼 (fixtures/library)
#   · 새 서버는 MyBatis 매퍼 인터페이스(namespace)로, 옛 서버는 문자열 id(NAMESPACE + "id", "ns.id")로 SQL 을 부른다. 두 서버 모두 LOAN_RECORD 가 나와야 한다.
#   · 함수 안의 FROM(EXTRACT(YEAR FROM …))은 테이블이 아니다. 매퍼에 없는 id 를 담은 문자열은 잇지 않는다.
#   · 바로 빌리기 화면은 서버가 필수로 보는 branchCode 를 채우지 않고 보낸다: '400 가능'. 지점 화면은 채워 보내므로 표시하지 않는다.
with tempfile.TemporaryDirectory() as ws:
    print('데이터 흐름: MyBatis 매퍼 · 컬럼 ↔ 필드 · 보내는 값 · 400 가능')
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-dataflow')
    atlas(cfg, 'add', os.path.join(REPO, 'fixtures', 'library'))
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    tables = {(u['sys'], u['name']): u for u in units if u['kind'] == 'table'}
    db = {}
    for e in recs:
        if e['rt'] == 'edge' and e['k'] == 'db':
            db[(units[e['s']]['sys'], units[e['s']]['name'], units[e['t']]['name'])] = (e['ops'], e['by'], units[e['t']]['sys'])
    mem = {(u['name'], m['n']): m for u in units for m in u.get('m', [])}
    check('데이터 흐름: 두 서버 모두 같은 이름의 테이블이 지도에 나온다 (매퍼 XML 에서)', {('library-server', 'LOAN_RECORD'), ('legacy-server', 'LOAN_RECORD'), ('library-server', 'BOOK'), ('legacy-server', 'MEMBER')} <= set(tables), sorted(tables))
    check('데이터 흐름: 매퍼 인터페이스(namespace) → 테이블, 읽기와 쓰기를 가린다', db.get(('library-server', 'LoanMapper', 'LOAN_RECORD'), ('',))[0] == 'rw' and db.get(('library-server', 'LoanMapper', 'BOOK'), ('',))[0] == 'r'
          and db[('library-server', 'LoanMapper', 'LOAN_RECORD')][1] == ['mybatis#mapper'], db)
    check('데이터 흐름: 이름이 같은 테이블이 두 서버에 있으면 저마다 자기 서버의 것에 잇는다', db.get(('library-server', 'LoanMapper', 'LOAN_RECORD'), (0, 0, ''))[2] == 'library-server'
          and db.get(('legacy-server', 'OldLoanService', 'LOAN_RECORD'), (0, 0, ''))[2] == 'legacy-server', db)
    check('데이터 흐름: 문자열 id 로 부르는 자리(상수 + "id", "ns.id")도 테이블에 잇는다', db.get(('legacy-server', 'OldLoanService', 'LOAN_RECORD'), ('',))[0] == 'rw' and db.get(('legacy-server', 'OldLoanService', 'BOOK'), ('',))[0] == 'w'
          and db.get(('legacy-server', 'OldLoanService', 'MEMBER'), ('',))[0] == 'r' and [x[0].split('.')[-1] for x in mem[('OldLoanService', 'borrow')]['sql']] == ['insertLoan', 'markBook']
          and 'sql' not in mem[('OldLoanService', 'label')], (db, mem.get(('OldLoanService', 'label'))))
    check('데이터 흐름: 매퍼 인터페이스의 어노테이션 SQL(@Select)도 읽는다', db.get(('library-server', 'LoanMapper', 'BRANCH'), ('', ['']))[1] == ['mybatis#annotation'], db)
    check('데이터 흐름: 함수 안의 FROM 은 테이블로 읽지 않는다', not any(n in ('L', 'LOANED_AT', 'YEAR') for _, n in tables) and len([t for t in tables if t[0] == 'library-server']) == 3, sorted(tables))
    ins = {c[0]: c[1] for c in mem[('LoanMapper', 'insertLoan')]['sql'][0][5]}
    sel = {c[1]: c[0] for c in mem[('LoanMapper', 'selectMonthly')]['sql'][0][5] if c[2] == 'r'}
    check('데이터 흐름: INSERT 의 컬럼과 #{필드}를 자리로 맞춘다 (jdbcType 이 붙어도, 식으로 채운 컬럼은 비운다)', ins.get('MEMBER_ID') == 'memberId' and ins.get('BRANCH_CODE') == 'branchCode' and ins.get('LOANED_AT') == '', ins)
    check('데이터 흐름: SELECT 의 별칭과 밑줄 → 낙타 이름 설정을 반영한다 (include 조각 포함)', sel.get('bookTitle') == 'TITLE' and sel.get('loanedAt') == 'LOANED_AT' and sel.get('loanId') == 'LOAN_ID' and 'loanYear' in sel, sel)
    old_cols = {c[1]: c[0] for x in mem[('OldLoanService', 'history')]['sql'] for c in x[5] if c[2] == 'r'}
    check('데이터 흐름: 낙타 이름 설정이 없는 서버는 컬럼 이름 그대로 둔다', old_cols.get('LOAN_ID') == 'LOAN_ID' and old_cols.get('MEMBER_NAME') == 'NAME', old_cols)
    lr = {m['n']: m['s'] for m in tables[('library-server', 'LOAN_RECORD')].get('m', [])}
    check('데이터 흐름: 테이블의 필드로 SQL 에 나온 컬럼과 맞는 필드가 보인다', 'BRANCH_CODE' in lr and 'branchCode' in lr['BRANCH_CODE'] and '쓰기' in lr['BRANCH_CODE'], lr)
    fl = mem[('LoanController', 'borrow')].get('flow', {})
    check('데이터 흐름: 서버가 받는 VO 의 필드와 필수로 보는 필드(검사 메서드가 4xx 를 낸다)를 찾는다', fl.get('t') == 'LoanForm' and fl.get('how') == 'body' and sorted(r[0] for r in fl.get('req', [])) == ['bookId', 'branchCode', 'memberId']
          and all(r[1] == 'requireText' for r in fl['req']), fl)
    cols = {(r[0], r[2]) for r in fl.get('cols', [])}
    check('데이터 흐름: 받은 필드가 닿는 컬럼 (서비스가 옮겨 담은 것 포함), 서버가 채우는 필드', {('branchCode', 'BRANCH_CODE'), ('branchCode', 'SHELF'), ('memo', 'MEMO')} <= cols and fl.get('srv') == ['status'], (cols, fl.get('srv')))
    send = mem[('LibraryApi', 'borrow')].get('send', [{}])[0]
    rows = {r[0]: r for r in send.get('rows', [])}
    check('데이터 흐름: 앱의 보내는 값 → 서버의 받는 필드 → 컬럼 (보낼 때 이름 @SerializedName 으로 맞춘다)', send.get('route') == 'POST /library/loans' and rows.get('memo', [0, 0, 0])[1:3] == [1, 1]
          and rows['branchCode'][3] == 'requireText' and ['LOAN_RECORD', 'BRANCH_CODE', 'w', 0] in rows['branchCode'][4] and rows.get('status', [0, 1])[1] == 0, send)
    q = mem[('LibraryApi', 'monthly')].get('send', [{}])[0]
    check('데이터 흐름: 쿼리 이름(@Query)도 @ModelAttribute 로 받는 필드와 맞춘다', {r[0]: r[4] for r in q.get('rows', [])}.get('month') == [['LOAN_RECORD', 'LOAN_MONTH', 'k', 0]], q)
    warn = mem[('QuickBorrowScreen', 'quickBorrow')].get('warn', [])
    check('데이터 흐름: 필수 값을 채우지 않고 보내는 자리를 400 가능으로 표시한다 (주석 처리한 채우기는 채운 것이 아니다)', len(warn) == 1 and warn[0]['miss'] == ['branchCode'] and warn[0]['code'] == 400
          and warn[0]['route'] == 'POST /library/loans' and warn[0]['by'] == ['requireText'], warn)
    check('데이터 흐름: 다 채워 보내는 자리는 표시하지 않는다', 'warn' not in mem[('BorrowScreen', 'borrow')] and mem[('LoanController', 'borrow')].get('risk', [[0, 0, 0]])[0][2] == ['branchCode'], mem[('BorrowScreen', 'borrow')])
    check('데이터 흐름: 실행 결과에 테이블 수와 400 가능 호출 수가 나온다', '데이터 흐름: 테이블 6개' in out and '400 가능 호출 1곳' in out, out[-600:])
    if subprocess.run(['node', '--version'], capture_output=True).returncode == 0:
        r = subprocess.run(['node', os.path.join(REPO, 'tests', 'viewer-smoke.js'), os.path.join(REPO, 'code-atlas.html'), ws], capture_output=True, text=True)
        check('데이터 흐름: 화면의 설명 패널에 SQL · 보내는 값 · 400 가능이 그려진다', r.returncode == 0 and '데이터 흐름: 테이블 6개' in r.stdout and '400 가능 1곳' in r.stdout, (r.stdout + r.stderr)[-600:])
    seen = set()
    for seed in ('1', '2', '3'):
        r = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'sync', '--force'], capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED=seed))
        recs2 = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
        seen.add(json.dumps([x for x in recs2 if x['rt'] != 'meta'], sort_keys=True))
    check('데이터 흐름: 해시 씨앗을 바꿔 다시 분석해도 결과가 같다', len(seen) == 1, len(seen))


# 데이터 흐름 · Objective-C: 호출하는 메서드가 parameters: 로 넘길 사전을 직접 만든다. 그 키가 보내는 값이고, 키를 다 알면 그 메서드에 '400 가능'을 붙인다.
#   · fixtures/library 를 복사하고 지어낸 iOS 키오스크 앱(Objective-C)을 더한다. 대출 등록 API 는 memberId · bookId · branchCode 를 필수로 본다.
#   · 같은 이름의 테이블(LOAN_RECORD)이 두 서버 아래에 따로 생기면 '같은 테이블'로 잇는다. 시스템 사이 선의 숫자는 고유 API 수이고, 선이 다른 상자를 가로지르지 않는다.
OBJC_KIOSK = """#import "KioskLoanClient.h"

#define KIOSK_SERVER @"https://kiosk.demo.example"
static NSString * const kLoanPath = @"/library/loans";
static NSString * const kBranchKey = @"branchCode";

@implementation KioskLoanClient
// 지점 화면: 필수 값을 다 채워 보낸다 (키 하나는 상수)
- (void)borrowBook:(NSString *)bookId member:(NSString *)memberId branch:(NSString *)branch {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    NSString *url = [NSString stringWithFormat:@"%@%@", KIOSK_SERVER, kLoanPath];
    NSDictionary *params = @{@"memberId": memberId,
                             @"bookId": bookId,
                             kBranchKey: branch};
    [manager POST:url parameters:params progress:nil success:nil failure:nil];
}
// 바로 빌리기: 지점 코드를 주석으로 막아 두고 보낸다
- (void)quickBorrow:(NSString *)bookId member:(NSString *)memberId {
    NSDictionary *params = @{@"memberId" : memberId,
                             @"bookId" : bookId,
                             // @"branchCode" : @"MAIN",
                             };
    [[AFHTTPSessionManager manager] POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:params progress:nil success:nil failure:nil];
}
// 메모와 함께: 사전을 채워 가며 만든다
- (void)borrowWithMemo:(NSString *)memo book:(NSString *)bookId member:(NSString *)memberId {
    NSMutableDictionary *body = [NSMutableDictionary dictionary];
    [body setObject:memberId forKey:@"memberId"];
    [body setValue:bookId forKey:@"bookId"];
    body[@"memo"] = memo;
    [[AFHTTPSessionManager manager] POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:body progress:nil success:nil failure:nil];
}
// 받은 사전을 그대로 보낸다: 무엇이 들었는지 모른다
- (void)borrowWith:(NSDictionary *)given {
    [[AFHTTPSessionManager manager] POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:given progress:nil success:nil failure:nil];
}
// 다른 메서드가 더 채울 수 있다
- (void)borrowCommon:(NSString *)bookId {
    NSMutableDictionary *p = [@{@"bookId": bookId} mutableCopy];
    [self addSession:p];
    [[AFHTTPSessionManager manager] POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:p progress:nil success:nil failure:nil];
}
// 빌리고 나서 목록: 한 메서드가 두 API 에 서로 다른 사전을 보낸다
- (void)borrowAndList:(NSString *)bookId member:(NSString *)memberId branch:(NSString *)branch month:(NSString *)month {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    [manager POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:@{@"memberId": memberId, @"bookId": bookId, @"branchCode": branch} progress:nil success:nil failure:nil];
    [manager GET:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:@{@"month": month} progress:nil success:nil failure:nil];
}
// 지점 코드는 주소의 쿼리로 보낸다
- (void)borrowByQuery:(NSString *)bookId member:(NSString *)memberId branch:(NSString *)branch {
    NSString *url = [NSString stringWithFormat:@"%@%@?branchCode=%@", KIOSK_SERVER, kLoanPath, branch];
    [[AFHTTPSessionManager manager] POST:url parameters:@{@"memberId": memberId, @"bookId": bookId} progress:nil success:nil failure:nil];
}
// 월별 목록: 달은 주소의 쿼리로 보낸다 (서버가 @ModelAttribute 로 받으므로 보낸 값이다)
- (void)monthlyByQuery:(NSString *)memberId month:(NSString *)month {
    NSString *url = [NSString stringWithFormat:@"%@%@?month=%@", KIOSK_SERVER, kLoanPath, month];
    [[AFHTTPSessionManager manager] GET:url parameters:@{@"memberId": memberId} progress:nil success:nil failure:nil];
}
// 같은 POST 로 서로 다른 사전을 두 번 보내고 GET 도 부른다
- (void)borrowTwice:(NSString *)bookId member:(NSString *)memberId month:(NSString *)month {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    [manager POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:@{@"memberId": memberId, @"bookId": bookId} progress:nil success:nil failure:nil];
    [manager POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:@{@"memo": month} progress:nil success:nil failure:nil];
    [manager GET:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:@{@"month": month} progress:nil success:nil failure:nil];
}
// alloc · initWithObjectsAndKeys 로 만든 사전: 책 번호와 지점 코드가 빠졌다
- (void)borrowAlloc:(NSString *)memberId {
    NSDictionary *params = [[NSDictionary alloc] initWithObjectsAndKeys:memberId, @"memberId", nil];
    [[AFHTTPSessionManager manager] POST:[KIOSK_SERVER stringByAppendingString:kLoanPath] parameters:params progress:nil success:nil failure:nil];
}
// 한 달 대출 목록: 쿼리 이름
- (void)monthly:(NSString *)memberId month:(NSString *)month {
    [[AFHTTPSessionManager manager] GET:[KIOSK_SERVER stringByAppendingString:kLoanPath]
                             parameters:[NSDictionary dictionaryWithObjectsAndKeys:memberId, @"memberId", month, @"month", nil]
                               progress:nil success:nil failure:nil];
}
@end
"""
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as tmp:
    print('데이터 흐름 · Objective-C: parameters: 사전의 키 · 400 가능 · 같은 테이블 · 시스템 사이 선')
    src = os.path.join(tmp, 'library')
    shutil.copytree(os.path.join(REPO, 'fixtures', 'library'), src)
    put(os.path.join(src, 'library-kiosk', 'Kiosk.xcodeproj', 'project.pbxproj'))
    put(os.path.join(src, 'library-kiosk', 'Kiosk', 'Net', 'KioskLoanClient.h'), '@interface KioskLoanClient : NSObject\n@end\n')
    put(os.path.join(src, 'library-kiosk', 'Kiosk', 'Net', 'KioskLoanClient.m'), OBJC_KIOSK)
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-dataflow-objc')
    atlas(cfg, 'add', src)
    kiosk = [s['id'] for s in json.load(open(cfg, encoding='utf-8'))['systems'] if s['lang'] == 'objc']
    out = atlas(cfg, 'sync')
    meta, units, http = load(ws)
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    km = {m['n'].split(':')[0]: m for u in units if u['name'] == 'KioskLoanClient' for m in u.get('m', [])}
    check('Objective-C 데이터 흐름: 키오스크 앱이 Objective-C 시스템으로 잡히고 대출 API 에 이어진다', len(kiosk) == 1 and all(km.get(n, {}).get('h') for n in ('borrowBook', 'quickBorrow', 'borrowWithMemo', 'monthly')), (kiosk, {n: m.get('h') for n, m in km.items()}))
    body = {n: m.get('body') for n, m in km.items()}
    check('Objective-C 데이터 흐름: @{…} 사전의 키가 보내는 값이 된다 (상수 키를 풀고, 주석 처리한 키는 빼고)', body['borrowBook'] == dict(t='', how='body', f=['memberId', 'bookId', 'branchCode'], own=1)
          and body['quickBorrow'] == dict(t='', how='body', f=['memberId', 'bookId'], own=1), body)
    check('Objective-C 데이터 흐름: setObject:forKey: · setValue:forKey: · d[@"k"] = … 로 채운 사전, dictionaryWithObjectsAndKeys (GET 은 쿼리)', body['borrowWithMemo'] == dict(t='', how='body', f=['memberId', 'bookId', 'memo'], own=1)
          and body['monthly'] == dict(t='', how='query', f=['memberId', 'month'], own=1), body)
    check('Objective-C 데이터 흐름: 받은 사전 · 다른 메서드에 넘긴 사전은 다 안다고 하지 않는다', body['borrowWith'] is None and body['borrowCommon'] == dict(t='', how='body', f=['bookId']), body)
    rows = {r[0]: r for r in km['borrowWithMemo'].get('send', [{}])[0].get('rows', [])}
    check('Objective-C 데이터 흐름: 보내는 값 → 서버의 받는 필드 → 컬럼', rows.get('memo', [0, 0, 0])[1:3] == [1, 1] and ['LOAN_RECORD', 'MEMO', 'w', 0] in rows['memo'][4]
          and rows.get('branchCode', [0, 1])[1] == 0 and rows['branchCode'][3] == 'requireText', rows)
    q = {r[0]: r[4] for r in km['monthly'].get('send', [{}])[0].get('rows', [])}
    check('Objective-C 데이터 흐름: 쿼리로 보낸 키도 @ModelAttribute 로 받는 필드 · 컬럼과 맞춘다', q.get('month') == [['LOAN_RECORD', 'LOAN_MONTH', 'k', 0]], q)
    warn = {n: m.get('warn') for n, m in km.items() if m.get('warn')}
    check('Objective-C 데이터 흐름: 필수 값을 빼고 보내는 메서드 자신에 400 가능 (빠진 것만, 모르는 사전은 표시하지 않는다)', sorted(warn) == ['borrowAlloc', 'borrowByQuery', 'borrowWithMemo', 'quickBorrow']
          and all(w[0]['miss'] == ['branchCode'] and w[0]['route'] == 'POST /library/loans' and w[0]['by'] == ['requireText'] for n, w in warn.items() if n != 'borrowAlloc'), warn)
    check('Objective-C 데이터 흐름: [[NSDictionary alloc] initWithObjectsAndKeys:…] 도 읽는다', body['borrowAlloc'] == dict(t='', how='body', f=['memberId'], own=1)
          and sorted(warn.get('borrowAlloc', [{}])[0].get('miss', [])) == ['bookId', 'branchCode'], (body['borrowAlloc'], warn.get('borrowAlloc')))
    bq = {r[0]: r for r in km['borrowByQuery'].get('send', [{}])[0].get('rows', [])}
    check('Objective-C 데이터 흐름: 주소에 붙인 쿼리(?branchCode=%@)는 본문(@RequestBody)으로 받는 API 에는 보낸 값이 아니다 (400 가능)', body['borrowByQuery'].get('q') == ['branchCode']
          and bq.get('branchCode', [0, 1])[1] == 0 and warn.get('borrowByQuery', [{}])[0].get('miss') == ['branchCode'], (body['borrowByQuery'], bq.get('branchCode'), warn.get('borrowByQuery')))
    mq = {r[0]: r for r in km['monthlyByQuery'].get('send', [{}])[0].get('rows', [])}
    check('Objective-C 데이터 흐름: 주소의 쿼리는 쿼리 · 폼(@ModelAttribute)으로 받는 API 에는 보낸 값이다', mq.get('month', [0, 0])[1] == 1 and ['LOAN_RECORD', 'LOAN_MONTH', 'k', 0] in mq['month'][4], mq)
    tw = {x['route']: {r[0] for r in x['rows'] if r[1]} for x in km['borrowTwice'].get('send', [])}
    check('Objective-C 데이터 흐름: 같은 POST 로 다른 사전을 두 번 보내면 그 키를 합쳐 보이고 400 가능은 따지지 않는다 (GET 은 따로)', tw == {'POST /library/loans': {'memberId', 'bookId', 'memo'}, 'GET /library/loans': {'month'}}
          and 'borrowTwice' not in warn, (tw, warn.get('borrowTwice')))
    two = {x['route']: {r[0] for r in x['rows'] if r[1]} for x in km['borrowAndList'].get('send', [])}
    check('Objective-C 데이터 흐름: 한 메서드가 두 API 에 다른 사전을 보내면 API 마다 그 사전의 키만 보낸 값으로 본다', two == {'POST /library/loans': {'memberId', 'bookId', 'branchCode'}, 'GET /library/loans': {'month'}}
          and 'borrowAndList' not in warn, (two, warn.get('borrowAndList')))
    risk = {(units[c]['name'], units[c]['m'][cm]['n'].split(':')[0]) for c, cm, _ in next(m for u in units if u['name'] == 'LoanController' for m in u.get('m', []) if m['n'] == 'borrow').get('risk', [])}
    check('Objective-C 데이터 흐름: 서버 쪽에도 필수 값 없이 부르는 곳으로 iOS 메서드가 나온다', {('KioskLoanClient', 'quickBorrow'), ('KioskLoanClient', 'borrowWithMemo'), ('KioskLoanClient', 'borrowAlloc'), ('KioskLoanClient', 'borrowByQuery'), ('QuickBorrowScreen', 'quickBorrow')} <= risk, risk)
    check('Objective-C 데이터 흐름: 실행 결과의 400 가능 호출 수에 iOS 가 더해진다', '400 가능 호출 5곳' in out, out[-600:])
    same = [(units[e['s']]['sys'], units[e['s']]['name'], units[e['t']]['sys'], units[e['t']]['name']) for e in recs if e['rt'] == 'edge' and e['k'] == 'mirror' and e.get('how') == 'table']
    check('같은 테이블: 두 서버 아래 따로 생긴 같은 이름의 테이블을 하나로 합치지 않고 서로 잇는다', len(same) == 2 and {(a[1], a[0] != a[2]) for a in same} == {('LOAN_RECORD', True), ('BOOK', True)}
          and all(s[1] == s[3] for s in same) and len([u for u in units if u['kind'] == 'table' and u['name'] == 'LOAN_RECORD']) == 2, same)
    if subprocess.run(['node', '--version'], capture_output=True).returncode == 0:
        r = subprocess.run(['node', os.path.join(REPO, 'tests', 'viewer-smoke.js'), os.path.join(REPO, 'code-atlas.html'), ws], capture_output=True, text=True)
        line = next((x for x in r.stdout.splitlines() if x.startswith('시스템 사이 선')), '')
        app = next(s['id'] for s in meta['systems'] if s['id'] not in kiosk and 'server' not in s['id'] and not s.get('ext') and s['id'] not in ('device', 'cloud'))
        check('시스템 사이 선: 숫자는 고유 API 수다 (앱 인터페이스 하나가 API 둘을 불러도 2, 키오스크 메서드 열하나가 API 둘을 불러도 2)', r.returncode == 0 and f'{app}→library-server API 2개' in line and f'{kiosk[0]}→library-server API 2개' in line, (line, (r.stdout + r.stderr)[-400:]))
        check('시스템 사이 선: 부르는 곳이 없는 옛 서버를 서버 열에 두어, 앱 → 서버 선이 다른 상자를 가로지르지 않는다', '다른 상자를 가로지르는 선 0개' in line, line)
        check('시스템 사이 선: 같은 테이블로 이어진 두 서버 사이에 그 수가 나온다', '같은 테이블 2개' in line, line)
    doc = json.load(open(cfg, encoding='utf-8'))
    doc['link']['mirror_systems'] = [x['id'] for x in doc['systems'] if x['id'] != 'legacy-server']
    json.dump(doc, open(cfg, 'w', encoding='utf-8'), ensure_ascii=False)
    atlas(cfg, 'sync')
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    check('같은 테이블: 대응 관계를 볼 시스템(link.mirror_systems)에서 뺀 서버의 테이블은 잇지 않는다', not any(e['rt'] == 'edge' and e['k'] == 'mirror' and e.get('how') == 'table' for e in recs), [e for e in recs if e.get('how') == 'table'])
    doc['link'].pop('mirror_systems')
    doc['link']['same_tables'] = False
    json.dump(doc, open(cfg, 'w', encoding='utf-8'), ensure_ascii=False)
    atlas(cfg, 'sync')
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    check('같은 테이블: link.same_tables 가 false 면 잇지 않는다', not any(e['rt'] == 'edge' and e['k'] == 'mirror' and e.get('how') == 'table' for e in recs), [e for e in recs if e.get('how') == 'table'])

# 같은 테이블 잇기는 매퍼 SQL 에서 만든 테이블만: 서비스마다 자기 DB 를 밝힌 Prisma 모델은 이름이 같아도 다른 DB 다
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('데이터 흐름 · 같은 테이블: Prisma 스키마를 가진 두 서비스의 같은 이름 모델은 잇지 않는다')
    for svc in ('ticket-svc', 'review-svc'):
        put(os.path.join(src, svc, 'package.json'), '{"name": "%s", "dependencies": {"express": "4"}}' % svc)
        put(os.path.join(src, svc, 'src', 'app.ts'), "import express from 'express';\nconst app = express();\napp.get('/%s/users', (req, res) => res.json([]));\n" % svc.split('-')[0])
        put(os.path.join(src, svc, 'prisma', 'schema.prisma'), 'model Account {\n  id   Int    @id\n  name String\n}\n')
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-prisma-same')
    atlas(cfg, 'add', src)
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    acc = sorted(u['sys'] for u in units if u['name'] == 'Account')
    check('같은 테이블: 두 서비스의 Prisma 모델 Account 는 저마다 자기 DB 에 있고 서로 잇지 않는다', acc == ['review-svc-db', 'ticket-svc-db']
          and not any(e['rt'] == 'edge' and e['k'] == 'mirror' for e in recs), (acc, [e for e in recs if e.get('k') == 'mirror']))

# 데이터 흐름의 까다로운 꼴: SQL 주석 · CDATA 안의 < · 동적 SQL(<set> · <trim>) · 다른 객체의 같은 이름 getter · 기본값과 생성자 ·
# 맵이나 다른 VO 로 넘기는 SQL · WITH · FROM 없는 DELETE · MERGE · 따옴표 식별자 · IN 여러 값
EDGE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<mapper namespace="edge.server.EdgeMapper">
    <insert id="insertEdge" parameterType="EdgeForm">
        /* 예전: FROM ARCHIVE_LOAN */
        INSERT INTO EDGE_LOAN (MEMBER_ID, BOOK_ID) VALUES (#{memberId}, #{bookId})
        -- LEFT JOIN OLD_BRANCH OB
    </insert>
    <select id="selectEdge" parameterType="EdgeForm" resultType="map">
        SELECT L.LOAN_ID FROM EDGE_LOAN L
        WHERE <![CDATA[ L.LOANED_AT < #{memo} ]]> AND L.BOOK_ID IN (SELECT S.BOOK_ID FROM SHELF_BOOK S) <if test="memberId != null"> AND L.MEMBER_ID = #{memberId} </if>
    </select>
    <update id="updateEdge" parameterType="EdgeForm">
        UPDATE EDGE_LOAN <set><if test="memo != null">MEMO = #{memo},</if> STATUS = #{status},</set> WHERE LOAN_ID = #{loanId}
    </update>
    <update id="trimEdge" parameterType="EdgeForm">
        UPDATE EDGE_LOAN <trim prefix="SET" suffixOverrides=",">NOTE = #{note},</trim> WHERE LOAN_ID = #{loanId}
    </update>
    <insert id="saveMap" parameterType="hashmap">INSERT INTO EDGE_MAP (BOOK_KEY) VALUES (#{bookKey})</insert>
    <insert id="saveOther" parameterType="otherVO">INSERT INTO EDGE_OTHER (BRANCH_CODE) VALUES (#{branchCode})</insert>
    <select id="withEdge" resultType="map">WITH recent AS (SELECT LOAN_ID FROM EDGE_LOAN) SELECT r.LOAN_ID FROM recent r</select>
    <delete id="deleteEdge">DELETE EDGE_TRASH WHERE LOAN_ID = #{loanId}</delete>
    <update id="mergeEdge">MERGE INTO EDGE_STAT T USING EDGE_SRC S ON (T.ID = S.ID)
        WHEN MATCHED THEN UPDATE SET T.CNT = #{cnt} WHEN NOT MATCHED THEN INSERT (ID, CNT) VALUES (#{id}, #{cnt})</update>
    <select id="quotedEdge" resultType="map">SELECT "NAME" FROM "EDGE_QUOTED"</select>
    <select id="inEdge" resultType="map">SELECT LOAN_ID FROM EDGE_LOAN WHERE STATUS IN (#{s1}, #{s2})</select>
    <insert id="saveName" parameterType="hashmap">INSERT INTO EDGE_NAME (NAME) VALUES (#{name})</insert>
    <insert id="saveShelf" parameterType="otherVO">INSERT INTO EDGE_SHELF (SHELF) VALUES (#{shelf})</insert>
    <select id="notInEdge" resultType="map">SELECT LOAN_ID FROM EDGE_LOAN WHERE STATUS NOT IN (#{n1}, #{n2})</select>
    <delete id="deleteJoin">DELETE a FROM EDGE_DEL a JOIN EDGE_REF r ON r.ID = a.ID WHERE r.X = #{x}</delete>
    <select id="withSame" resultType="map">WITH EDGE_ORD AS (SELECT ID FROM EDGE_ORD WHERE X = 1) SELECT ID FROM EDGE_ORD</select>
    <select id="dquoteEdge" resultType="map">SELECT LOAN_ID FROM EDGE_LOAN WHERE NOTE = "a -- b" AND LOAN_ID = #{dq}</select>
    <insert id="insertSelective" parameterType="EdgeForm">INSERT INTO EDGE_SEL
        <trim prefix="(" suffix=")" suffixOverrides=","><if test="memberId != null">MEMBER_ID,</if><if test="bookId != null">BOOK_ID,</if></trim>
        <trim prefix="values (" suffix=")" suffixOverrides=","><if test="memberId != null">#{memberId},</if><if test="bookId != null">#{bookId},</if></trim>
    </insert>
</mapper>
"""

with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as src:
    print('데이터 흐름: 주석 · CDATA · 동적 SQL · 오탐 막기 · 여러 SQL 꼴')
    sv, ap = os.path.join(src, 'edge', 'edge-server'), os.path.join(src, 'edge', 'edge-app')
    put(os.path.join(sv, 'build.gradle'))
    put(os.path.join(sv, 'src', 'main', 'resources', 'mapper', 'EdgeMapper.xml'), EDGE_XML)
    J = os.path.join(sv, 'src', 'main', 'java', 'edge', 'server')
    put(os.path.join(J, 'EdgeController.java'), """package edge.server;

@RestController
@RequestMapping("/edge")
public class EdgeController {
    private EdgeService edgeService;
    @PostMapping("/loans")
    public String save(@RequestBody EdgeForm form) { return edgeService.save(form); }
}
""")
    put(os.path.join(J, 'EdgeService.java'), """package edge.server;

import java.util.*;

public class EdgeService {
    private EdgeMapper edgeMapper;

    public static class EdgeInvalidException extends RuntimeException {
        public EdgeInvalidException(String m) { super(m); }
    }

    public String save(EdgeForm form) {
        requireText(form.getMemberId(), "memberId");
        requireText(form.getBranchCode(), "branchCode");
        requireText(form.getChannel(), "channel");
        Member who = new Member();
        requireText(who.getStatus(), "who");
        var f = form;
        requireText(f.getBookId(), "bookId");
        Map<String, Object> p = new HashMap<>();
        p.put("bookKey", form.getBookId());
        edgeMapper.saveMap(p);
        edgeMapper.saveOther(build(form));
        edgeMapper.insertEdge(form);
        Resp resp = new Resp();
        resp.setName(form.getMemberId());
        Map<String, Object> q = new HashMap<>();
        q.put("name", who.getStatus());
        edgeMapper.saveName(q);
        OtherVO o = new OtherVO();
        o.setShelf(form.getBranchCode());
        edgeMapper.saveShelf(o);
        return "ok";
    }

    private void requireText(String value, String name) {
        if (value == null) {
            throw new EdgeInvalidException(name + " is required.");
        }
    }
}
""")
    put(os.path.join(J, 'EdgeMapper.java'), """package edge.server;

import java.util.Map;

public interface EdgeMapper {
    int insertEdge(EdgeForm form);
    int saveMap(Map<String, Object> p);
    int saveOther(EdgeForm form);
    Object selectEdge(EdgeForm form);
    int updateEdge(EdgeForm form);
    int trimEdge(EdgeForm form);
    Object withEdge();
    int deleteEdge(long loanId);
    int mergeEdge(Map<String, Object> p);
    Object quotedEdge();
    Object inEdge(Map<String, Object> p);
    int saveName(Map<String, Object> p);
    int saveShelf(Object o);
    Object notInEdge(Map<String, Object> p);
    int deleteJoin(Map<String, Object> p);
    Object withSame();
    Object dquoteEdge(Map<String, Object> p);
    int insertSelective(EdgeForm form);
}
""")
    put(os.path.join(J, 'EdgeForm.java'), """package edge.server;

public class EdgeForm {
    private String memberId;
    private String bookId;
    private String branchCode;
    private String channel;
    private String status;
    public String getMemberId() { return memberId; }
    public String getBookId() { return bookId; }
    public String getBranchCode() { return branchCode; }
    public String getChannel() { return channel; }
    public String getStatus() { return status; }
}
""")
    put(os.path.join(J, 'Member.java'), """package edge.server;

public class Member {
    private String status;
    public String getStatus() { return status; }
}
""")
    put(os.path.join(ap, 'build.gradle'))
    put(os.path.join(ap, 'app', 'src', 'main', 'AndroidManifest.xml'), '<manifest package="edge.app"><application android:label="Edge" /></manifest>')
    A = os.path.join(ap, 'app', 'src', 'main', 'java', 'edge', 'app')
    put(os.path.join(A, 'EdgeApi.java'), """package edge.app;

public interface EdgeApi {
    @POST("/edge/loans")
    Call<Void> save(@Body EdgeRequest request);
}
""")
    put(os.path.join(A, 'EdgeRequest.java'), """package edge.app;

public class EdgeRequest {
    private String memberId;
    private String bookId;
    private String branchCode = "MAIN";
    private String channel;
    private String status = null;

    public EdgeRequest() {
        this.channel = "app";
    }
    public void setMemberId(String v) { memberId = v; }
    public void setBookId(String v) { bookId = v; }
}
""")
    put(os.path.join(A, 'FullScreen.java'), """package edge.app;

public class FullScreen {
    private EdgeApi api;
    public void send(String member, String book) {
        EdgeRequest r = new EdgeRequest();
        r.setMemberId(member);
        r.setBookId(book);
        api.save(r);
    }
}
""")
    put(os.path.join(A, 'EmptyScreen.java'), """package edge.app;

public class EmptyScreen {
    private EdgeApi api;
    public void send(String book) {
        EdgeRequest r = new EdgeRequest();
        r.setBookId(book);
        api.save(r);
    }
}
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-edge')
    atlas(cfg, 'add', os.path.join(src, 'edge'))
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    tables = {u['name'] for u in units if u['kind'] == 'table'}
    mem = {(u['name'], m['n']): m for u in units for m in u.get('m', [])}
    check('데이터 흐름: SQL 주석(/* */ · --) 안의 FROM · JOIN 은 테이블이 아니다', not tables & {'ARCHIVE_LOAN', 'OLD_BRANCH'}, sorted(tables))
    tcols = {u['name']: {m['n']: m['s'] for m in u.get('m', [])} for u in units if u['kind'] == 'table'}
    check('데이터 흐름: <set> · <trim prefix="SET"> 안의 컬럼은 쓰기다', '쓰기' in tcols.get('EDGE_LOAN', {}).get('MEMO', '') and '쓰기' in tcols.get('EDGE_LOAN', {}).get('NOTE', '')
          and '조건' not in tcols.get('EDGE_LOAN', {}).get('MEMO', ''), tcols.get('EDGE_LOAN'))
    check('데이터 흐름: CDATA 안의 < 가 뒤의 SQL 을 지우지 않는다 (하위 질의의 테이블 · 조건 컬럼이 남는다)', 'SHELF_BOOK' in tables and 'memo' in tcols.get('EDGE_LOAN', {}).get('LOANED_AT', '')
          and 'memberId' in tcols.get('EDGE_LOAN', {}).get('MEMBER_ID', ''), (tcols.get('EDGE_LOAN'), sorted(tables)))
    check('데이터 흐름: WITH 로 만든 이름은 테이블이 아니다', 'recent' not in tables and 'RECENT' not in {t.upper() for t in tables}, sorted(tables))
    check('데이터 흐름: FROM 없는 DELETE 의 테이블을 쓰기로 읽는다', 'EDGE_TRASH' in tables and 'LOAN_ID' in tcols.get('EDGE_TRASH', {}), sorted(tables))
    check('데이터 흐름: MERGE 의 대상 · USING 테이블과 UPDATE SET · INSERT 컬럼', {'EDGE_STAT', 'EDGE_SRC'} <= tables and '쓰기' in tcols.get('EDGE_STAT', {}).get('CNT', '')
          and 'cnt' in tcols.get('EDGE_STAT', {}).get('CNT', '') and 'id' in tcols.get('EDGE_STAT', {}).get('ID', ''), tcols.get('EDGE_STAT'))
    check('데이터 흐름: 따옴표 친 식별자도 테이블로 읽는다', 'EDGE_QUOTED' in tables, sorted(tables))
    check('데이터 흐름: IN (#{a}, #{b}) 의 값을 모두 조건으로 읽는다', all(x in tcols.get('EDGE_LOAN', {}).get('STATUS', '') for x in ('s1', 's2')), tcols.get('EDGE_LOAN', {}).get('STATUS'))
    fl = mem[('EdgeController', 'save')].get('flow', {})
    check('데이터 흐름: 다른 객체의 같은 이름 getter 는 필수로 치지 않는다', 'status' not in [r[0] for r in fl.get('req', [])], fl.get('req'))
    check('데이터 흐름: 다른 이름으로 받아 둔 요청 VO(var f = form)의 검사도 필수로 친다', sorted(r[0] for r in fl.get('req', [])) == ['bookId', 'branchCode', 'channel', 'memberId'], fl.get('req'))
    check('데이터 흐름: 다 채워 보내는 호출(기본값 · 생성자 포함)에는 400 가능이 붙지 않는다', 'warn' not in mem[('FullScreen', 'send')], mem[('FullScreen', 'send')].get('warn'))
    warn = mem[('EmptyScreen', 'send')].get('warn', [])
    check('데이터 흐름: 빠진 값만 400 가능으로 알린다 (기본값 있는 필드 · 생성자가 채운 필드는 빼고)', len(warn) == 1 and warn[0]['miss'] == ['memberId'], warn)
    cols = {(r[0], r[1], r[2]): r for r in fl.get('cols', [])}
    check('데이터 흐름: 맵에 담아 넘긴 값도 컬럼까지 잇는다 (put("키", vo.getX()))', ('bookId', 'EDGE_MAP', 'BOOK_KEY') in cols and not cols[('bookId', 'EDGE_MAP', 'BOOK_KEY')][6], sorted(cols))
    check('데이터 흐름: 다른 객체에 옮긴 값(resp.setName(form.getX()))이 그 객체를 넘기지 않는 SQL 의 같은 이름 칸에 이어지지 않는다',
          not any(k[1] == 'EDGE_NAME' for k in cols), sorted(cols))
    check('데이터 흐름: 다른 VO 에 옮겨 그 VO 를 넘긴 SQL 은 확실하게 잇는다', cols.get(('branchCode', 'EDGE_SHELF', 'SHELF'), [0] * 7)[6] == 0 and ('branchCode', 'EDGE_SHELF', 'SHELF') in cols, sorted(cols))
    send = mem[('EdgeApi', 'save')].get('send', [{}])[0]
    bc = {r[0]: r[4] for r in send.get('rows', [])}.get('branchCode', [])
    check('데이터 흐름: 보내는 값 표에도 이름만 같은 컬럼의 추정 표시가 남는다', ['EDGE_OTHER', 'BRANCH_CODE', 'w', 1] in bc and ['EDGE_SHELF', 'SHELF', 'w', 0] in bc, bc)
    check('데이터 흐름: NOT IN 의 컬럼 이름을 NOT 으로 읽지 않는다', 'NOT' not in tcols.get('EDGE_LOAN', {}) and all(x in tcols.get('EDGE_LOAN', {}).get('STATUS', '') for x in ('n1', 'n2')), tcols.get('EDGE_LOAN'))
    dbops = {units[e['t']]['name']: e['ops'] for e in json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8')) if e['rt'] == 'edge' and e['k'] == 'db'}
    check('데이터 흐름: DELETE a FROM t a JOIN … 의 t 는 쓰기다', dbops.get('EDGE_DEL') == 'w' and dbops.get('EDGE_REF') == 'r', dbops)
    check('데이터 흐름: WITH 이름과 같은 실제 테이블을 그 정의 안에서 부르면 테이블로 읽는다', 'EDGE_ORD' in tables, sorted(tables))
    check('데이터 흐름: 큰따옴표 문자열 안의 -- 는 주석이 아니다', 'dq' in tcols.get('EDGE_LOAN', {}).get('LOAN_ID', ''), tcols.get('EDGE_LOAN', {}).get('LOAN_ID'))
    check('데이터 흐름: <trim prefix="(" suffix=")"> 로 만든 INSERT 컬럼을 읽는다', 'memberId' in tcols.get('EDGE_SEL', {}).get('MEMBER_ID', '') and 'bookId' in tcols.get('EDGE_SEL', {}).get('BOOK_ID', ''), tcols.get('EDGE_SEL'))
    check('데이터 흐름: 받는 VO 와 다른 꼴의 SQL 은 이름이 같은 필드를 추정으로 잇는다', cols.get(('branchCode', 'EDGE_OTHER', 'BRANCH_CODE'), [0] * 7)[6] == 1
          and ('memberId', 'EDGE_LOAN', 'MEMBER_ID') in cols and cols[('memberId', 'EDGE_LOAN', 'MEMBER_ID')][6] == 0, sorted(cols))


# 접두어 동점: 서로 다른 서버 둘이 같은 접두어 근거로 맞으면 아무것이나 고르지 않는다
#   · 두 서버가 같은 API(/api/items …)를 갖고, 웹은 게이트웨이 접두어 /gw 를 붙여 부른다. /gw 를 떼면 두 서버 모두에 똑같이 맞는다.
#   · 예전에는 집합 순서로 하나를 골라, PYTHONHASHSEED 에 따라 선이 이 서버로 갔다 저 서버로 갔다 했다.
def spring_server(folder, name, extra):
    base = os.path.join(folder, name)
    put(os.path.join(base, 'pom.xml'), '<project><artifactId>%s</artifactId></project>' % name)
    put(os.path.join(base, 'src', 'main', 'java', 'tie', name.replace('-', ''), 'ItemController.java'), """package tie;

@RestController
@RequestMapping("/api/items")
public class ItemController {
    @GetMapping("") public Object list() { return null; }
    @GetMapping("/{id}") public Object one(@PathVariable("id") long id) { return null; }
    @PostMapping("/{id}/hold") public Object hold(@PathVariable("id") long id) { return null; }
    @GetMapping("/%s") public Object only() { return null; }
}
""" % extra)


with tempfile.TemporaryDirectory() as src:
    print('접두어 동점: 서로 다른 서버가 같은 근거로 맞으면 확인이 필요한 호출로 둔다')
    spring_server(src, 'alpha-api', 'alpha')
    spring_server(src, 'beta-api', 'beta')
    web(src, 'gw-web', """
export const a = () => fetch('/gw/api/items');
export const b = (id: number) => fetch(`/gw/api/items/${id}`);
export const c = (id: number) => fetch(`/gw/api/items/${id}/hold`, { method: 'POST' });
""")
    results = []
    for seed in ('0', '1', '2', '3', '4', '5'):
        with tempfile.TemporaryDirectory() as ws:
            cfg = os.path.join(ws, 'atlas.config.json')
            env = dict(os.environ, PYTHONHASHSEED=seed)
            for args in (['init', 'tie'], ['add', os.path.join(src, 'alpha-api')], ['add', os.path.join(src, 'beta-api')], ['add', os.path.join(src, 'gw-web')], ['sync']):
                r = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *args], capture_output=True, text=True, env=env)
            meta, units, http = load(ws)
            results.append((sorted(k for k in http if k[0] == 'gw-web'), sorted((p['call'], tuple(c[0] for c in p['cands'])) for p in meta.get('pending', []))))
            if seed == '0':
                edit(cfg, lambda d: d['link'].update(calls={'gw-web': ['beta-api']}))
                subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, 'sync'], capture_output=True, text=True, env=env)
                after = load(ws)[2]
    check('접두어 동점: 어느 서버로도 선을 긋지 않고 두 서버를 후보로 남긴다', results[0][0] == [] and len(results[0][1]) == 3 and all(c == ('alpha-api', 'beta-api') for _, c in results[0][1]), results[0])
    check('접두어 동점: PYTHONHASHSEED 를 바꿔 여섯 번 돌려도 결과가 같다', all(r == results[0] for r in results), results)
    check('접두어 동점: 설정(link.calls)에 적은 서버가 있으면 그리로 잇는다', len(after.get(('gw-web', 'beta-api'), [])) == 3 and ('gw-web', 'alpha-api') not in after, sorted(after))


# Objective-C 메서드 간 호출 · 화면 파일의 동작 연결 · 민감값 가리기 (지어낸 보관함 키오스크 앱)
#   · 메시지 보내기 [받는 쪽 이름:값] 의 여러 꼴: self · super · 블록 안의 weakSelf/strongSelf · 프로퍼티 · ivar · 지역 변수 · 클래스 메서드 · [[X alloc] init…] · [X shared] 사슬
#     · id<프로토콜> 델리게이트 · 타입 없는 id · @selector(addTarget · 알림) · 카테고리. 첨자 · @[…] · 프레임워크 타입 · respondsToSelector: 는 호출이 아니다.
#   · .storyboard / .xib 의 <action> 이 메서드에 붙는다.
#   · 주석과 문자열에 적힌 사설 IP · 계정 · 비밀번호 · 작성자는 결과 파일 어디에도 남지 않는다. 설정의 mask 로 끈다.
LOCKER = {
    'Locker/Net/LockerApi.h': """@interface LockerApi : NSObject
+ (instancetype)shared;
+ (void)logEvent:(NSString *)name;
- (void)list:(NSInteger)page done:(void (^)(NSArray *rows))done;
- (void)fetch:(void (^)(NSArray *rows))done;
- (void)reserve:(NSString *)code done:(void (^)(BOOL ok))done;
@end
""",
    'Locker/Net/LockerApi.m': """#import "LockerApi.h"
/**
 * 보관함 서버 호출
 * @author parkdev01
 */
@implementation LockerApi
+ (instancetype)shared { static LockerApi *one; return one; }
+ (void)logEvent:(NSString *)name { }
- (void)list:(NSInteger)page done:(void (^)(NSArray *rows))done { }
- (void)fetch:(void (^)(NSArray *rows))done { }
// 시험 서버: http://10.20.30.40:18080/locker/open?memberCode=kim7788&door=3
- (void)reserve:(NSString *)code done:(void (^)(BOOL ok))done {
    NSString *note = @"관리자 비밀번호=locker!234 로 열기";
    [[AFHTTPSessionManager manager] POST:@"http://192.168.7.21:9090/locker/reserve" parameters:@{@"code": code} progress:nil success:nil failure:nil];
}
@end
""",
    'Locker/Store/LockerStore.m': """@interface LockerStore : NSObject
@end
@implementation LockerStore
- (instancetype)initWithName:(NSString *)name { return self; }
- (void)save:(NSString *)value { }
- (void)addObject:(id)value { }
@end
""",
    'Locker/Screens/BaseViewController.h': "@interface BaseViewController : UIViewController\n- (void)showBusy;\n- (void)hideBusy;\n@end\n",
    'Locker/Screens/BaseViewController.m': """#import "BaseViewController.h"
@implementation BaseViewController
- (void)viewDidLoad { [super viewDidLoad]; }
- (void)showBusy { }
- (void)hideBusy { }
@end
""",
    'Locker/Screens/PickupPopupViewController.h': """@protocol PickupPopupDelegate <NSObject>
- (void)pickupPopup:(id)popup didConfirm:(NSString *)code;
@end
@interface PickupPopupViewController : UIViewController
@property (nonatomic, weak) id<PickupPopupDelegate> delegate;
@property (nonatomic, copy) NSString *code;
@end
""",
    'Locker/Screens/PickupPopupViewController.m': """#import "PickupPopupViewController.h"
@implementation PickupPopupViewController
- (IBAction)confirmTapped:(id)sender {
    [self.delegate pickupPopup:self didConfirm:self.code];
}
@end
""",
    'Locker/Screens/HomeObserver.m': """@interface HomeObserver : NSObject
@end
@implementation HomeObserver
- (void)homeDidRender:(NSInteger)count { }
- (void)homeWillClose { }
@end
""",
    'Locker/Screens/HomeViewController.h': '#import "BaseViewController.h"\n#import "PickupPopupViewController.h"\n@interface HomeViewController : BaseViewController <PickupPopupDelegate>\n@end\n',
    'Locker/Screens/HomeViewController.m': """#import "HomeViewController.h"
@interface HomeViewController ()
@property (nonatomic, strong) LockerApi *api;
@property (nonatomic, weak) id listener;
@end
@implementation HomeViewController {
    LockerStore *_store;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    [self.reloadButton addTarget:self action:@selector(reloadTapped:) forControlEvents:UIControlEventTouchUpInside];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(onRefresh) name:@"refresh" object:nil];
    [self loadLockers:0];
    [self applyTheme];
}
- (IBAction)reloadTapped:(id)sender {
    [self showBusy];
    __weak typeof(self) weakSelf = self;
    [self.api fetch:^(NSArray *rows) {
        __strong typeof(weakSelf) strongSelf = weakSelf;
        [strongSelf render:rows first:rows[0]];
        [weakSelf hideBusy];
    }];
}
- (void)onRefresh {
    NSArray *names = @[@"a", @"b"];
    NSString *first = names[0];
    [_store save:first];
}
- (void)loadLockers:(NSInteger)page {
    [[LockerApi shared] list:page done:^(NSArray *rows) { }];
    LockerStore *local = [[LockerStore alloc] initWithName:@"main"];
    [local save:page > 0 ? @"next" : @"first"];
}
- (void)render:(NSArray *)rows first:(id)first {
    [self.listener homeDidRender:rows.count];
    if ([self.listener respondsToSelector:@selector(homeWillClose)]) { }
}
- (void)pickupPopup:(id)popup didConfirm:(NSString *)code {
    [self.api reserve:code done:nil];
    [LockerApi logEvent:@"confirm"];
}
- (void)helper {
    NSMutableArray *list = [NSMutableArray array];
    [list addObject:@"x"];
    [self.view setNeedsLayout];
}
@end
""",
    'Locker/Screens/HomeViewController+Layout.m': '#import "HomeViewController.h"\n@implementation HomeViewController (Layout)\n- (void)applyTheme { }\n@end\n',
    'Locker/Screens/Main.storyboard': """<?xml version="1.0" encoding="UTF-8"?>
<document type="com.apple.InterfaceBuilder3.CocoaTouch.Storyboard.XIB" version="3.0">
  <scenes><scene sceneID="s1"><objects>
    <viewController id="vc-1" customClass="PickupPopupViewController" sceneMemberID="viewController">
      <view key="view" id="v-1"><subviews>
        <button opaque="NO" id="b-1" buttonType="system">
          <state key="normal" title="찾기"/>
          <connections><action selector="confirmTapped:" destination="vc-1" eventType="touchUpInside" id="a-1"/></connections>
        </button>
      </subviews></view>
    </viewController>
  </objects></scene></scenes>
</document>
""",
    'Locker/Screens/HomeView.xib': """<?xml version="1.0" encoding="UTF-8"?>
<document type="com.apple.InterfaceBuilder3.CocoaTouch.XIB" version="3.0">
  <objects>
    <placeholder placeholderIdentifier="IBFilesOwner" id="-1" userLabel="File's Owner" customClass="HomeViewController"/>
    <view id="v-9"><subviews>
      <button id="b-9"><state key="normal" title="새로 고침"/>
        <connections><action selector="reloadTapped:" destination="-1" eventType="touchUpInside" id="a-9"/></connections>
      </button>
    </subviews></view>
  </objects>
</document>
""",
}
SECRETS = ['10.20.30.40', '192.168.7.21', 'kim7788', 'parkdev01', 'locker!234']
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as tmp:
    print('Objective-C 메서드 간 호출 · 화면 파일의 동작 연결 · 민감값 가리기')
    src = os.path.join(tmp, 'locker-kiosk')
    put(os.path.join(src, 'Locker.xcodeproj', 'project.pbxproj'))
    for rel, text in LOCKER.items():
        put(os.path.join(src, rel), text)
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-objc-calls')
    atlas(cfg, 'add', src)
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    name = lambda t, tm: units[t]['name'] + '.' + units[t]['m'][tm]['n']
    calls = {u['name'] + '.' + m['n']: sorted(name(t, tm) for t, tm in m.get('c', [])) for u in units for m in u.get('m', [])}
    mem = {u['name'] + '.' + m['n']: m for u in units for m in u.get('m', [])}
    H = 'HomeViewController.'
    check('Objective-C 호출: [self …] 은 자기 메서드로, 카테고리(Foo+Layout)의 메서드로도 이어진다', {H + 'loadLockers:', 'HomeViewController+Layout.applyTheme'} <= set(calls[H + 'viewDidLoad']), calls[H + 'viewDidLoad'])
    check('Objective-C 호출: [super …] 은 부모 클래스의 구현으로, 부모에 있는 메서드를 [self …] 로 불러도 부모로 이어진다', 'BaseViewController.viewDidLoad' in calls[H + 'viewDidLoad'] and 'BaseViewController.showBusy' in calls[H + 'reloadTapped:']
          and calls['BaseViewController.viewDidLoad'] == [], (calls[H + 'viewDidLoad'], calls[H + 'reloadTapped:'], calls['BaseViewController.viewDidLoad']))
    check('Objective-C 호출: @selector(…) 로 넘긴 메서드(addTarget:action: · 알림)도 부르는 것으로 읽는다', {H + 'reloadTapped:', H + 'onRefresh'} <= set(calls[H + 'viewDidLoad']), calls[H + 'viewDidLoad'])
    check('Objective-C 호출: 블록 안의 [weakSelf …] · [strongSelf …] 과 프로퍼티([self.api …])의 타입을 따라간다', calls[H + 'reloadTapped:'] == sorted(['BaseViewController.showBusy', 'BaseViewController.hideBusy', 'LockerApi.fetch:', H + 'render:first:']), calls[H + 'reloadTapped:'])
    check('Objective-C 호출: ivar([_store …])의 타입을 따라가고, 첨자(names[0])와 배열(@[…])은 메시지로 읽지 않는다', calls[H + 'onRefresh'] == ['LockerStore.save:'], calls[H + 'onRefresh'])
    check('Objective-C 호출: 클래스 메서드 · [[X shared] …] · [[X alloc] init…] 사슬 · 지역 변수 · 인자 안의 a ? b : c', calls[H + 'loadLockers:'] == sorted(['LockerApi.shared', 'LockerApi.list:done:', 'LockerStore.initWithName:', 'LockerStore.save:']), calls[H + 'loadLockers:'])
    check('Objective-C 호출: id<프로토콜> 델리게이트에 보낸 메시지는 그 프로토콜을 채택한 클래스의 구현으로 이어진다', calls['PickupPopupViewController.confirmTapped:'] == [H + 'pickupPopup:didConfirm:'], calls['PickupPopupViewController.confirmTapped:'])
    check('Objective-C 호출: 타입 없는 id 는 그 메서드를 가진 클래스가 하나뿐일 때만 잇고, respondsToSelector: 로 묻기만 한 것은 호출이 아니다', calls[H + 'render:first:'] == ['HomeObserver.homeDidRender:'], calls[H + 'render:first:'])
    check('Objective-C 호출: 프레임워크 타입(NSMutableArray)에 보낸 메시지는 이름이 같은 내 메서드에 잇지 않는다', calls[H + 'helper'] == [] and calls[H + 'pickupPopup:didConfirm:'] == sorted(['LockerApi.reserve:done:', 'LockerApi.logEvent:']), (calls[H + 'helper'], calls[H + 'pickupPopup:didConfirm:']))
    check('화면 파일: .storyboard 와 .xib(File\'s Owner)의 <action> 이 그 클래스의 메서드에 단추 글 · 이벤트와 함께 붙는다', mem['PickupPopupViewController.confirmTapped:'].get('ui') == [['button', '찾기', 'touchUpInside', 'Main.storyboard']]
          and mem[H + 'reloadTapped:'].get('ui') == [['button', '새로 고침', 'touchUpInside', 'HomeView.xib']] and 'ui' not in mem[H + 'onRefresh'], (mem['PickupPopupViewController.confirmTapped:'].get('ui'), mem[H + 'reloadTapped:'].get('ui')))
    if subprocess.run(['node', '--version'], capture_output=True).returncode == 0:
        r = subprocess.run(['node', os.path.join(REPO, 'tests', 'viewer-smoke.js'), os.path.join(REPO, 'code-atlas.html'), ws], capture_output=True, text=True)
        check('Objective-C 호출: 화면이 이 지도를 끝까지 그린다', r.returncode == 0, (r.stdout + r.stderr)[-400:])

    def leaks(*paths):
        out = []
        for p in paths:
            for d, _, fs in os.walk(p) if os.path.isdir(p) else [(os.path.dirname(p), [], [os.path.basename(p)])]:
                for f in fs:
                    text = open(os.path.join(d, f), encoding='utf-8', errors='replace').read()
                    out += [(f, x) for x in SECRETS if x in text]
        return sorted(set(out))
    atlas(cfg, 'site')
    out_files = [os.path.join(ws, f) for f in ('atlas-data.json', 'atlas-manifest.json', 'atlas-changes.json', 'site')]
    body = open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8').read()
    check('민감값 가리기: 주석 · 문자열의 사설 IP · 쿼리 값 · 계정 · 비밀번호 · 작성자가 지도 데이터 · 목록표 · 공유용 사이트 어디에도 없다', leaks(*out_files) == [], leaks(*out_files))
    doc = mem['LockerApi.reserve:done:']
    check('민감값 가리기: 값만 가리고 이름과 주소의 모양은 남긴다 (http://‹IP›:포트/경로?이름=‹가림›)', 'http://‹IP›:18080/locker/open?memberCode=‹가림›&door=‹가림›' in doc.get('d', '') and any('비밀번호=‹가림›' in t for t in doc.get('lit', []))
          and '@author ‹가림›' in next(u for u in units if u['name'] == 'LockerApi').get('doc', ''), (doc.get('d'), doc.get('lit')))
    off = meta.get('offmap', [])
    check('민감값 가리기: 코드에 숫자로 적힌 서버 주소는 가리고 표시해 둔다 (설정에 옮겨 적을 후보로 내놓지 않는다)', [(o['host'], o.get('masked')) for o in off] == [('‹IP›:9090', 1)] and '/locker/reserve' in off[0]['paths'][0], off)
    store_leak = [x for x in leaks(os.path.join(ws, 'atlas-store')) if x[1] in ('kim7788', 'parkdev01', 'locker!234', '10.20.30.40')]
    check('민감값 가리기: 설명으로 싣는 글은 캐시(atlas-store)에도 가린 채로 남는다', store_leak == [], store_leak)
    edit(cfg, lambda d: d.update(mask={'off': ['ip']}))
    atlas(cfg, 'sync')
    body2 = open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8').read()
    check('민감값 가리기: 규칙 하나만 끌 수 있다 (mask.off = ["ip"] → 주소는 보이고 계정 · 비밀번호는 가린 채)', '10.20.30.40' in body2 and '192.168.7.21:9090' in body2 and 'kim7788' not in body2 and 'locker!234' not in body2 and '"masked"' not in body2, [x for x in SECRETS if x in body2])
    edit(cfg, lambda d: d.update(mask=False))
    atlas(cfg, 'sync')
    body3 = open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8').read()
    check('민감값 가리기: 설정의 "mask": false 로 전부 끌 수 있다', all(x in body3 for x in SECRETS) and '‹가림›' not in body3 and '‹IP›' not in body3, [x for x in SECRETS if x not in body3])
    edit(cfg, lambda d: d.update(mask={'extra': [r'LK-\d{4}'], 'keys': ['doorPin']}))
    put(os.path.join(src, 'Locker', 'Store', 'LockerStore.m'), LOCKER['Locker/Store/LockerStore.m'].replace('- (void)save:', '// 보관함 LK-2041 · doorPin: "9917"\n- (void)save:'))
    atlas(cfg, 'sync')
    d4 = next(m for u in load(ws)[1] if u['name'] == 'LockerStore' for m in u.get('m', []) if m['n'] == 'save:').get('d', '')
    check('민감값 가리기: 설정에 더 적은 꼴(mask.extra 정규식)과 칸 이름(mask.keys)도 가린다', 'LK-2041' not in d4 and '9917' not in d4 and d4.count('‹가림›') == 2, d4)

# Objective-C 호출: 잘못 잇지 않는 것 · 큰 파일의 시간
#   · 부모(프레임워크)에게서 물려받은 프로퍼티는 이 파일에 선언이 없어 타입을 모른다. 그 메서드를 가진 내 유닛이 하나뿐이라는 것만으로 잇지 않는다.
#   · 한 파일에 클래스가 여럿이면 같은 이름의 프로퍼티가 클래스마다 다른 타입일 수 있다.
#   · 메서드가 수백 개인 파일도 줄 수에 비례하는 시간에 끝난다.
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as tmp:
    print('Objective-C 호출: 잘못 잇지 않는 것 · 큰 파일의 시간')
    src = os.path.join(tmp, 'shelf-app')
    put(os.path.join(src, 'Shelf.xcodeproj', 'project.pbxproj'))
    put(os.path.join(src, 'Shelf', 'TileView.m'), """@interface TileView : UIView
@end
@implementation TileView
- (void)reloadData { }
- (void)show { }
- (void)dismissAnimated:(BOOL)animated { }
- (void)setTitle:(NSString *)title { }
@end
""")
    put(os.path.join(src, 'Shelf', 'ShelfListViewController.m'), """@interface ShelfListViewController : UITableViewController
@property (nonatomic, strong) TileView *tileView;
@end
@implementation ShelfListViewController
- (void)refresh {
    [self.tableView reloadData];
    [self.navigationController show];
    [self.presentedViewController dismissAnimated:YES];
    [self.navigationItem setTitle:@"x"];
    [self.view show];
}
- (void)refreshTiles {
    [self.tileView reloadData];
    [tileView show];
}
@end
""")
    put(os.path.join(src, 'Shelf', 'Cells.m'), """@interface PumpDevice : NSObject
@end
@implementation PumpDevice
- (void)run { }
@end
@interface LampDevice : NSObject
@end
@implementation LampDevice
- (void)run { }
- (void)glow { }
@end
@interface PumpCell : UITableViewCell
@property (nonatomic, strong) PumpDevice *dev;
@end
@implementation PumpCell
- (void)go { [self.dev run]; }
@end
@interface LampCell : UITableViewCell
@property (nonatomic, strong) LampDevice *dev;
@end
@implementation LampCell
- (void)go { [self.dev run]; [self.dev glow]; }
@end
""")
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-objc-safe')
    atlas(cfg, 'add', src)
    atlas(cfg, 'sync')
    meta, units, http = load(ws)
    calls = {u['name'] + '.' + m['n']: sorted(units[t]['name'] + '.' + units[t]['m'][tm]['n'] for t, tm in m.get('c', [])) for u in units for m in u.get('m', [])}
    check('Objective-C 호출: 물려받은 프레임워크 프로퍼티(self.tableView · self.view …)에 보낸 메시지는, 셀렉터가 같은 내 뷰가 하나뿐이어도 잇지 않는다', calls['ShelfListViewController.refresh'] == [], calls['ShelfListViewController.refresh'])
    check('Objective-C 호출: 선언한 프로퍼티는 타입으로, 선언이 없어도 받는 쪽 이름이 유닛 이름을 담고 있으면 잇는다', calls['ShelfListViewController.refreshTiles'] == ['TileView.reloadData', 'TileView.show'], calls['ShelfListViewController.refreshTiles'])
    check('Objective-C 호출: 한 파일의 두 클래스가 같은 이름의 프로퍼티를 다른 타입으로 가지면 저마다 자기 타입으로 잇는다', calls['PumpCell.go'] == ['PumpDevice.run'] and calls['LampCell.go'] == ['LampDevice.glow', 'LampDevice.run'], (calls['PumpCell.go'], calls['LampCell.go']))

    def big(methods, lines):
        """메서드 methods 개 × lines 줄짜리 .m 하나와 그것이 부르는 작은 클래스. 줄마다 메시지가 겹쳐 있고 블록 · 배열 · 첨자가 섞여 있다."""
        d = os.path.join(tmp, 'big-%d' % methods)
        put(os.path.join(d, 'Big.xcodeproj', 'project.pbxproj'))
        body = ['@interface BigScreen : NSObject\n@property (nonatomic, strong) BigHelper *helper;\n@property (weak) id<BigDelegate> delegate;\n@end\n@implementation BigScreen\n']
        for i in range(methods):
            rows = ['    [self.helper run%d:[NSString stringWithFormat:@"%%@", [self step%d:@[@1, @2, [self.helper value]] with:@{@"k": [self.delegate big:self did:%d]}]] done:^(id r){ [weakSelf step%d:nil with:nil]; grid[i][j] = [[BigHelper alloc] initWith:[r objectForKey:@"x"]]; }];'
                    % (j % 7, (i * 7 + j) % methods, j, (i * 13 + j) % methods) for j in range(lines)]
            body.append('- (id)step%d:(NSArray *)a with:(NSDictionary *)d {\n    __weak typeof(self) weakSelf = self;\n%s\n    return nil;\n}\n' % (i, '\n'.join(rows)))
        put(os.path.join(d, 'Big', 'BigScreen.m'), ''.join(body) + '@end\n')
        put(os.path.join(d, 'Big', 'BigHelper.m'), '@protocol BigDelegate\n- (id)big:(id)b did:(int)n;\n@end\n@interface BigHelper : NSObject\n@end\n@implementation BigHelper\n- (id)value { return nil; }\n- (id)initWith:(id)x { return self; }\n'
            + ''.join('- (void)run%d:(id)a done:(id)b { }\n' % k for k in range(7)) + '@end\n')
        put(os.path.join(d, 'Big', 'BigOwner.m'), '@interface BigOwner : NSObject <BigDelegate>\n@end\n@implementation BigOwner\n- (id)big:(id)b did:(int)n { return nil; }\n@end\n')
        w = os.path.join(tmp, 'ws-%d' % methods)
        os.makedirs(w)
        c = os.path.join(w, 'atlas.config.json')
        atlas(c, 'init', 'big')
        atlas(c, 'add', d)
        t0 = time.time()
        atlas(c, 'sync')
        took = time.time() - t0
        us = load(w)[1]
        m0 = next(m for u in us if u['name'] == 'BigScreen' for m in u.get('m', []) if m['n'] == 'step0:with:')
        return took, sum(len(open(os.path.join(d, 'Big', 'BigScreen.m')).read().split('\n')) for _ in [0]), sorted({us[t]['name'] for t, _ in m0.get('c', [])})
    import time
    t1, n1, to1 = big(100, 30)
    t2, n2, to2 = big(320, 30)
    check('Objective-C 호출: 큰 파일에서도 호출을 읽는다 (자기 · 프로퍼티의 타입 · 델리게이트를 채택한 클래스)', to1 == ['BigHelper', 'BigOwner', 'BigScreen'] and to2 == to1, (to1, to2))
    check('Objective-C 호출: 3,000줄짜리 .m 하나를 20초 안에, 10,000줄짜리를 60초 안에 분석한다 (줄 수의 제곱으로 늘지 않는다)', n1 > 3000 and n2 > 10000 and t1 < 20 and t2 < 60 and t2 < max(8.0, t1 * 8), (n1, round(t1, 1), n2, round(t2, 1)))

# 민감값 가리기: 내보내는 파일 전체를 훑는다 (지어낸 택배함 서버와 웹)
#   · 웹이 지도 안의 서버를 숫자 주소 · 내부 호스트로 부른다: 선은 이어지되, 그 주소가 결과 어디에도 남지 않아야 한다('등록 전' 주소 포함).
#   · 비밀을 뜻하는 이름에 놓인 문자열(상수 · 사전의 키 · 헤더)은 문자열 단서로 싣지 않는다.
with tempfile.TemporaryDirectory() as ws, tempfile.TemporaryDirectory() as tmp:
    print('민감값 가리기: 내보내는 파일 전체')
    KEYN, SEC, TOK, PWW = 'MERCHANT' + '_KEY', 'sec' + 'ret', 'access' + 'Token', '비밀' + '번호'
    V = dict(ip1='10.61.2.21', ip2='10.61.2.30', ip3='10.61.2.20', host='box.depot.corp', mkey='MK' + '2024' + 'DEPOT7781', akey='AK-' + 'live-7f3d9a1c', sval='s3cr3t-' + 'Value9', tval='tk_' + 'live_99aa',
             dbuser='boxadmin', dbpw='Box#' + '2024', basic='Ym94OmJveDEyMw' + '==', mid='M7781')
    src = os.path.join(tmp, 'depot')
    put(os.path.join(src, 'box-api', 'pom.xml'), '<project/>')
    put(os.path.join(src, 'box-api', 'src', 'main', 'java', 'demo', 'box', 'BoxController.java'), """package demo.box;

/**
 * 택배함 API
 * 운영 DB: jdbc:oracle:thin:%(dbuser)s/%(dbpw)s@%(ip3)s:1521:BOXDB
 */
@RestController
@RequestMapping("/api/box")
public class BoxController {
    private static final String %(keyn)s = "%(mkey)s";
    private static final String CACHE_KEY = "box-list";

    /** 열기. 예: curl -H "Authorization: Basic %(basic)s" http://%(ip1)s/api/box/open?boxId=A1&pin=5000 */
    @PostMapping("/open")
    public String open(@RequestParam String boxId) {
        restTemplate.getForObject("http://%(ip2)s:8081/ledger/entries?merchantId=%(mid)s", String.class);
        return "ok";
    }

    /** 펌웨어 조회: returns version 4.10.2.1 */
    @GetMapping("/users/{id}/token")
    public String token(@PathVariable Long id) { throw new IllegalStateException("서버 %(ip3)s 접속 실패, %(pww)s=%(dbpw)s"); }
}
""" % dict(V, keyn=KEYN, pww=PWW))
    put(os.path.join(src, 'box-web', 'package.json'), '{"name": "box-web", "dependencies": {"react": "18.3.1", "axios": "1.7.0"}}')
    put(os.path.join(src, 'box-web', 'src', 'api.ts'), """import axios from 'axios';

const API_KEY = '%(akey)s';
const settings = { %(tok)s: '%(tval)s', label: '택배함 열기' };

export const open = (boxId: string) => axios.post('/api/box/open?boxId=' + boxId, { %(sec)s: '%(sval)s' }, { headers: { 'X-Api-Key': API_KEY } });
export const tok = (userId: string) => axios.get(`http://%(ip1)s/api/box/users/${userId}/token`);
export const tok2 = () => axios.get('http://%(host)s/api/box/users/u1/token');
""" % dict(V, sec=SEC, tok=TOK))
    cfg = os.path.join(ws, 'atlas.config.json')
    atlas(cfg, 'init', 'link-check-mask-export')
    atlas(cfg, 'add', src)
    atlas(cfg, 'sync')
    atlas(cfg, 'site')
    meta, units, http = load(ws)
    check('민감값 가리기: 숫자 주소 · 내부 호스트로 부른 호출도 지도 안의 서버로 이어진다 (가리기는 잇고 난 뒤의 일이다)', len(http.get(('box-web', 'box-api'), [])) >= 2, http)
    found = []
    for d, dirs, fs in os.walk(ws):
        dirs[:] = [x for x in dirs if x != 'atlas-store']
        for f in fs:
            if f == 'atlas.config.json':
                continue
            text = open(os.path.join(d, f), encoding='utf-8', errors='replace').read()
            found += [(os.path.relpath(os.path.join(d, f), ws), k) for k, v in V.items() if v in text]
    check('민감값 가리기: 작업 공간이 내보내는 모든 파일(데이터 · 목록표 · 변경 · 사이트)에 주소 · 계정 · 키 · 비밀 문자열이 없다', found == [], found)
    inst = meta.get('instances', [])
    check("민감값 가리기: 코드에서 배운 '등록 전' 주소도 가리고 표시한다 (지도 안 서버로 이어진 숫자 주소 · 내부 호스트)", sorted((i['host'], i.get('masked'), i.get('loose')) for i in inst) == [('‹IP›', 1, 1), ('‹가림›', 1, 1)], inst)
    lits = sorted({t for u in units for t in u.get('lit', []) + [x for m in u.get('m', []) for x in m.get('lit', [])]})
    check('민감값 가리기: 비밀을 뜻하는 이름에 놓인 문자열은 단서로 싣지 않고, 다른 문자열은 그대로 싣는다 (상수 · 사전의 키 · 헤더 이름)', 'box-list' in lits and 'X-Api-Key' in lits and '택배함 열기' in lits
          and not any(V[k] in t for t in lits for k in ('mkey', 'akey', 'sval', 'tval')), lits)
    doc = next(m for u in units if u['name'] == 'BoxController' for m in u.get('m', []) if m['n'] == 'token')
    check('민감값 가리기: 버전이라고 적힌 네 자리는 주소가 아니다 (주석의 version 4.10.2.1 은 남는다)', '4.10.2.1' in doc.get('d', ''), doc.get('d'))
    edit(cfg, lambda d: d['systems'][0].update(hosts=[V['ip1']]) if d['systems'][0]['id'] == 'box-api' else d['systems'][1].update(hosts=[V['ip1']]))
    atlas(cfg, 'sync')
    inst2 = load(ws)[0].get('instances', [])
    check('민감값 가리기: 설정에 사람이 적은 서버 주소는 가리지 않는다', any(i['host'] == V['ip1'] and not i.get('masked') for i in inst2), inst2)

# 민감값 가리기 규칙: 값의 모양만 본다. 이름 · 타입 · 경로 · 자리표는 건드리지 않는다
sys.path.insert(0, os.path.join(REPO, 'atlas'))
import mask as masking      # noqa: E402
print('민감값 가리기 규칙')
mk = masking.Masker()
PW, PWD, PWS = 'pass' + 'word', 'p' + 'wd', 'p' + 'w'      # 칸 이름을 나눠 적는다: 지어낸 값이 저장소의 비밀 검사에 걸리지 않게
for name, given, want in [
    ('사설 · 공인 IPv4 와 포트', 'http://172.16.4.9:8080/a · 203.0.113.9 · ws://10.0.0.7/x', 'http://‹IP›:8080/a · ‹IP› · ws://‹IP›/x'),
    ('버전을 뜻하는 낱말 바로 뒤의 네 자리는 주소가 아니다 (0.0.0.0 · 넷마스크도)', 'v3.2.3.4 · version 1.2.3.4 · ver. 2.0.0.1 · SDK 12.1.0.3 · APP_VERSION = "5.4.3.2" · /api/v1.2.3.4/items · @scope/pkg@1.2.3.4 · core-2.3.4.5-SNAPSHOT · 0.0.0.0 · 255.255.255.0',
     'v3.2.3.4 · version 1.2.3.4 · ver. 2.0.0.1 · SDK 12.1.0.3 · APP_VERSION = "5.4.3.2" · /api/v1.2.3.4/items · @scope/pkg@1.2.3.4 · core-2.3.4.5-SNAPSHOT · 0.0.0.0 · 255.255.255.0'),
    ('주소의 쿼리 값 (자리표는 둔다)', 'GET /orders/{id}?page={page}&size=%@&q=hello', 'GET /orders/{id}?page={page}&size=%@&q=‹가림›'),
    ('주소에 적힌 계정', 'jdbc:mysql://admin:pw123@db.example.com:3306/x', 'jdbc:mysql://‹가림›@db.example.com:3306/x'),
    ('밖에서 풀리지 않는 내부 이름', 'https://build.corp/x · http://wiki.team.internal:8080', 'https://‹가림›/x · http://‹가림›:8080'),
    ('이름=값: 비밀을 뜻하는 칸', 'apiKey = "Zx81kd92KKa"; password=hunter; secret: "s3"', 'apiKey = "‹가림›"; password=‹가림›; secret: "‹가림›"'),
    ('이름=값: 사람을 뜻하는 칸은 값처럼 생겼을 때만', 'userId: "kim77" · empNo=20417 · loginId=guest · id: String', 'userId: "‹가림›" · empNo=‹가림› · loginId=guest · id: String'),
    ('JSON 꼴', '{"%s":"p@ss","loginId":"u1234","name":"가나"}' % PW, '{"%s":"‹가림›","loginId":"‹가림›","name":"가나"}' % PW),
    ('토큰: Bearer · JWT · 키 머리글 · 긴 덩어리', 'Bearer abc.def-123 · eyJhbGciOiJIUzI1.eyJzdWIiOiIx.sig · AKIAABCDEFGHIJKLMNOP · 9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c',
     'Bearer ‹가림› · ‹가림› · ‹가림› · ‹가림›'),
    ('작성자 표시', '@author parkdev01 @since 2.1 · Created by Jane Roe on 2020. 1. 2. · 작성자: 홍길동', '@author ‹가림› @since 2.1 · Created by ‹가림› on 2020. 1. 2. · 작성자: ‹가림›'),
    ('메일 주소의 계정', 'ask dev.kim@example.com', 'ask ‹가림›@example.com'),
    ('시그니처의 타입 · 인자 이름은 값이 아니다', '- (void)login:(NSString*)userId PASSWORD:(NSString*)pwd · func login(id: String, password: String) · void set(String userId, String password)',
     '- (void)login:(NSString*)userId PASSWORD:(NSString*)pwd · func login(id: String, password: String) · void set(String userId, String password)'),
    ('기본값으로 적힌 비밀', 'func login(%s: String = "hunter2") · def f(token=None, %s="a1b2")' % (PW, PWD), 'func login(%s: String = "‹가림›") · def f(token=None, %s="‹가림›")' % (PW, PWD)),
    ('긴 이름 · 경로 · 낱말은 토큰이 아니다', 'AbstractOrderPaymentReconciliationServiceFactory2 · com/example/orders/payment/reconcile/v2/handler · Basic implementation of the interface · the next token: the first',
     'AbstractOrderPaymentReconciliationServiceFactory2 · com/example/orders/payment/reconcile/v2/handler · Basic implementation of the interface · the next token: the first'),
    ('SQL 의 자리표', 'ORDER_ID = #{orderId} AND USER_ID = :userId', 'ORDER_ID = #{orderId} AND USER_ID = :userId'),
    ('작성자라는 이름의 인자 · 필드는 작성자 표시가 아니다', 'func rename(author: String, title: String) · var author: Author · author = models.ForeignKey(User)', 'func rename(author: String, title: String) · var author: Author · author = models.ForeignKey(User)'),
    ('작성자 표시 뒤의 설명은 남긴다 (@author 는 줄 끝까지가 이름이다)', '@author kim (결제팀)\n로그인 처리를 담당한다 · Created by John to handle payments · is updated by the scheduler', '@author ‹가림›\n로그인 처리를 담당한다 · Created by ‹가림› to handle payments · is updated by the scheduler'),
    ('네 자리 버전은 주소가 아니다 (버전 낱말이 바로 앞에 있을 때)', '"minVersion": "3.2.0.1" · build "4.1.0.2" · compileSdk 33.0.1.0 · jar 2.11.0.3 · libfoo-1.2.3.4.so · section 3.1.4.2 · kVersion = @"1.2.3.4"',
     '"minVersion": "3.2.0.1" · build "4.1.0.2" · compileSdk 33.0.1.0 · jar 2.11.0.3 · libfoo-1.2.3.4.so · section 3.1.4.2 · kVersion = @"1.2.3.4"'),
    ('공인 주소: 숫자가 모두 작아도, 주소 자리가 아니어도 가린다', '52.78.12.34 · ssh 52.78.12.34 · 운영: 52.78.12.34 · DB 3.34.56.78 · @"13.24.35.46" · DEV 52.78.12.34 / PRD 52.78.12.35 · resolver 8.8.4.4 · http://203.0.113.9:13080/a',
     '‹IP› · ssh ‹IP› · 운영: ‹IP› · DB ‹IP› · @"‹IP›" · DEV ‹IP› / PRD ‹IP› · resolver ‹IP› · http://‹IP›:13080/a'),
    ('낱말 안의 ver · build 는 버전 단서가 아니다 (server · driver · build server)', 'server 211.45.12.3 · Android 서버: 211.45.12.3 · driver 3.4.5.6 · build server 52.78.12.34 · mailServer: 3.34.56.78',
     'server ‹IP› · Android 서버: ‹IP› · driver ‹IP› · build server ‹IP› · mailServer: ‹IP›'),
    ('사설 · 루프백 · 링크 로컬 대역은 버전 낱말 뒤여도 가린다', 'server 10.1.2.3 · SERVER_IP = "192.168.0.10" · upstream { server 10.1.2.3:8080; } · nodes: 10.1.2.3,10.1.2.4 · static let serverAddress = "172.16.5.4" · v10.2.3.4 · version 10.0.0.1 · build 192.168.1.1 · 127.0.0.1 · 169.254.1.1',
     'server ‹IP› · SERVER_IP = "‹IP›" · upstream { server ‹IP›:8080; } · nodes: ‹IP›,‹IP› · static let serverAddress = "‹IP›" · v‹IP› · version ‹IP› · build ‹IP› · ‹IP› · ‹IP›'),
    ('코드의 .local · .internal 은 호스트가 아니다', 'func cache(in store: Store = Store.local) · threading.local() · DateTime.local · self.internal · this.local = x · db.internal:3306 · host: nas.lan · server=db01.corp;',
     'func cache(in store: Store = Store.local) · threading.local() · DateTime.local · self.internal · this.local = x · ‹가림›:3306 · host: ‹가림› · server=‹가림›;'),
    ('…Id 가 모두 사람은 아니다', 'func find(id: Int = 0, pageId: Int = 12) · orderId = 5 · productId: 3 · VALID=1 · GRID=12 · ANDROID=1', 'func find(id: Int = 0, pageId: Int = 12) · orderId = 5 · productId: 3 · VALID=1 · GRID=12 · ANDROID=1'),
    ('낱말의 일부로 든 token · pass 는 비밀이 아니다', 'maxTokens: Int = 4096 · tokenCount = 15 · compass = "n1" · bypass = "x1" · cacheKey = "user-list"', 'maxTokens: Int = 4096 · tokenCount = 15 · compass = "n1" · bypass = "x1" · cacheKey = "user-list"'),
    ('== 는 값을 적는 자리가 아니다', 'if (%s == null) return 400 · a::b' % PW, 'if (%s == null) return 400 · a::b' % PW),
    ('짧은 칸 이름 pw · 이름이 id 뿐인 칸', 'id: tester9 / %s: qwer1234! · %s=abcd1 · id=5' % (PWS, PWS), 'id: ‹가림› / %s: ‹가림› · %s=‹가림› · id=5' % (PWS, PWS)),
    (':// 없이 적힌 DB 계정', 'jdbc:oracle:thin:boxadmin/Box#2024@10.61.2.20:1521:BOXDB · path:a/b', 'jdbc:oracle:thin:‹가림›@‹IP›:1521:BOXDB · path:a/b'),
    ('주소에서 떨어져 적힌 쿼리', '/ ?day=20190208&who=kim7 · x ? y=1 : 2', '/ ?day=‹가림›&who=‹가림› · x ? y=1 : 2'),
]:
    got = mk.text(given)
    check('가리기 규칙: ' + name, got == want and mk.text(got) == got, got)
check('가리기 규칙: 경로처럼 지도를 잇는 글에서는 쿼리 값을 그대로 둔다 (값이 곧 API 이름인 경로가 있다). 비밀 칸은 여기서도 가린다',
      mk.struct('/do?cmd=list&token=abc123def') == '/do?cmd=list&token=‹가림›' and mk.text('/do?cmd=list') == '/do?cmd=‹가림›' and mk.struct('/api.do?serviceId=getUser1') == '/api.do?serviceId=getUser1', mk.struct('/do?cmd=list&token=abc123def'))
check('가리기 규칙: 끄면 아무것도 바꾸지 않는다', masking.Masker(False).text('http://10.0.0.7/x?a=1 password=zz') == 'http://10.0.0.7/x?a=1 password=zz')

print('실패 %d건: %s' % (len(fails), ', '.join(fails)) if fails else '통과')
sys.exit(1 if fails else 0)

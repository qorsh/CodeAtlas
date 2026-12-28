#!/usr/bin/env python3
"""연결 정확도 시험: 이어져야 하는 것은 이어지고, 근거가 없는 것은 이어지지 않는지 본다.

  python3 tests/calls_check.py              # 묶음들을 나눠 동시에 돌린다
  python3 tests/calls_check.py nav wrap     # 고른 묶음만 (nav wrap alts doubt grow host logs impl proc samedb table navapi)

이름은 모두 지어낸 것이다(찻집 · 책방 · 화분 가게). 임시 폴더에 여러 언어의 작은 앱과 서버를 만들고, 실제 명령(sync · ingest)을 돌려 결과 파일을 본다.
"""
import concurrent.futures
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATLAS = os.path.join(REPO, 'atlas', 'atlas.py')
fails = []


def check(name, ok, detail=''):
    print(('  통과  ' if ok else '  실패  ') + name + (f'  ← {detail}' if detail != '' and not ok else ''))
    if not ok:
        fails.append(name)


class Map:
    """지어낸 소스로 만든 지도 하나. files: {경로: 글}, systems: [(id, 언어, 루트, 더할 설정)]."""

    def __init__(self, tmp, files, systems, **cfg):
        self.ws, self.src = os.path.join(tmp, 'ws'), os.path.join(tmp, 'src')
        os.makedirs(self.ws)
        for rel, text in files.items():
            p = os.path.join(self.src, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as f:
                f.write(text)
        self.cfg = os.path.join(self.ws, 'atlas.config.json')
        self.doc = dict(name='calls-check', sources=[dict(name=s[0], path=os.path.join(self.src, s[0])) for s in systems],
                        systems=[dict(dict(id=i, name=i, lang=lang, source=i, roots=[root]), **(more[0] if more else {})) for i, lang, root, *more in systems], **cfg)
        self.sync()

    def run(self, *args):
        r = subprocess.run([sys.executable, ATLAS, '--config', self.cfg, *args], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"atlas.py {' '.join(args)} 실패\n{r.stdout}\n{r.stderr}")
        return r.stdout

    def sync(self):
        json.dump(self.doc, open(self.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
        self.out = self.run('sync', '--no-fetch')
        self.raw = open(os.path.join(self.ws, 'atlas-data.json'), encoding='utf-8').read()
        recs = json.loads(self.raw)
        self.meta, self.units, self.edges = recs[0], [r for r in recs if r['rt'] == 'unit'], [r for r in recs if r['rt'] == 'edge']
        self.summary = json.load(open(os.path.join(self.ws, 'atlas-manifest.json'), encoding='utf-8'))['summary']
        self.diag = {x['id']: x for x in self.summary['diag']['systems']}
        self.http = {}
        for u in self.units:
            for m in u.get('m', []):
                for t, tm, label in m.get('h', []):
                    self.http.setdefault((u['sys'], self.units[t]['sys']), set()).add((u['name'].split('/')[-1], m['n'].split('.')[-1], label))

    def api(self, a, b):
        """a 가 부르는 b 의 API 들."""
        return {x[2] for x in self.http.get((a, b), ())} | {r for e in self.edges if e['k'] == 'http' and (self.units[e['s']]['sys'], self.units[e['t']]['sys']) == (a, b) for r in e['routes']}

    def edge(self, a, b, k='http'):
        return [e for e in self.edges if e['k'] == k and (self.units[e['s']]['sys'], self.units[e['t']]['sys']) == (a, b)]

    def calls(self, unit, member):
        """메서드가 부르는 곳: {유닛.메서드: 후보인가}."""
        u = next(u for u in self.units if u['name'] == unit)
        out = {}
        for m in u['m']:
            if m['n'].split('.')[-1] == member:
                maybe = {tuple(c) for c in m.get('cc', [])}
                for t, tm in m.get('c', []):
                    out[self.units[t]['name'] + '.' + self.units[t]['m'][tm]['n'].split('.')[-1]] = (t, tm) in maybe
        return out

    def db(self, unit, member):
        """메서드가 닿는 DB 대상: {(종류, 이름, 동작)}."""
        u = next(u for u in self.units if u['name'] == unit)
        return {(self.units[t]['kind'], self.units[t]['name'], op) for m in u['m'] if m['n'] == member for t, op in m.get('db', [])}


def spring(name, *routes, base='', pkg='shop'):
    """컨트롤러 하나. routes: 'GET /a/b' 꼴."""
    body = ''.join(f'    @{m.capitalize()}Mapping("{p}")\n    public String r{i}() {{ return ""; }}\n' for i, (m, p) in enumerate(r.split(' ') for r in routes))
    return f'package {pkg};\n\n@RestController\n' + (f'@RequestMapping("{base}")\n' if base else '') + f'public class {name} {{\n{body}}}\n'


NET = {'rules': ['client-slash-literal']}


def nav():
    print('화면 이동: 화면을 옮기는 경로는 API 호출이 아니고, 진짜 호출은 그대로 이어진다')
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {
            'tea-server/src/TeaController.java': spring('TeaController', 'GET /menu', 'GET /stock', 'GET /orders', 'GET /cart', 'GET /brew/list', 'POST /brew/start'),
            'tea-web/src/App.tsx': '''import { Routes, Route, Link, useNavigate } from 'react-router-dom';
import axios from 'axios';
export function App() {
  const navigate = useNavigate();
  const go = () => navigate('/menu');
  const later = () => { history.push('/orders'); router.replace({ pathname: '/cart' }); };
  return <Routes><Route path="/menu" element={<Menu />} /><Route path="/orders" element={<Orders />} /></Routes>;
}
export function Menu() { return <Link to="/cart">담은 것</Link>; }
export const routes = [{ path: '/stock', component: Stock }];
export async function loadBrew() { return axios.get('/brew/list'); }
export async function startBrew(body) { return axios.post('/brew/start', body); }
export async function loadStock() { return axios.get('/stock'); }
''',
            'tea-android/src/Home.kt': '''package tea
class Home(private val navController: NavController) {
    fun open() { navController.navigate("/menu") }
    fun back(path: String): Boolean = path == "/orders"
}
''',
            'tea-ios/src/Home.swift': '''import Foundation
final class Home {
    let router = Router()
    func open() { router.push("/menu") }
    func isCart(_ path: String) -> Bool { path == "/cart" }
}
''',
            'tea-old-ios/src/Home.m': '''#import "Home.h"
@implementation Home
- (void)open { [self.router pushPath:@"/menu"]; }
- (BOOL)isCart:(NSString *)path { return [path isEqualToString:@"/cart"]; }
@end
''',
            'memo-web/src/words.ts': "export const title = '/menu';\nexport function label() { return '/orders'; }\n",
            'kiosk-web/src/board.ts': "export async function board() { const r = await fetch('/menu'); return r.json(); }\n",
        }, [('tea-server', 'java', 'src'), ('tea-web', 'ts', 'src', NET), ('tea-android', 'kotlin', 'src', NET), ('tea-ios', 'swift', 'src', NET), ('tea-old-ios', 'objc', 'src', NET),
            ('memo-web', 'ts', 'src', NET), ('kiosk-web', 'ts', 'src', NET)])
        web = m.api('tea-web', 'tea-server')
        check('화면 이동: navigate · history.push · router.replace · Link · Route · 화면 표의 경로는 API 호출로 보지 않는다', not web & {'GET /menu', 'GET /orders', 'GET /cart'}, web)
        check('화면 이동: 같은 앱의 진짜 호출은 이어진다', {'GET /brew/list', 'POST /brew/start'} <= web, web)
        check('화면 이동: 화면으로도 쓰는 한 조각 경로라도 axios 로 부른 것은 이어진다', 'GET /stock' in web and {x[1] for x in m.http[('tea-web', 'tea-server')] if x[2] == 'GET /stock'} == {'loadStock'}, m.http)
        check('화면 이동: Kotlin navController · Swift router · Objective-C router 와 경로 비교도 호출이 아니다', not any(m.api(a, 'tea-server') for a in ('tea-android', 'tea-ios', 'tea-old-ios')), m.http)
        check('한 조각 경로: 다른 근거 없이 문자열만 같은 것은 잇지 않고 개수를 진단에 남긴다', not m.api('memo-web', 'tea-server') and m.diag['memo-web']['weak'] == 2 and '/menu' in m.diag['memo-web']['weak_ex'], m.diag['memo-web'])
        e = m.edge('kiosk-web', 'tea-server')
        check('한 조각 경로: fetch 로 부른 진짜 호출은 잇고, 다른 근거가 없으면 추정으로 표시한다', len(e) == 1 and e[0]['routes'] == ['GET /menu'] and e[0].get('guess') == 1 and e[0].get('why') == 'one-word', e)
        check('한 조각 경로: 다른 호출로 그 서버를 부르는 것이 확인되면 추정이 아니다', all(not e.get('guess') for e in m.edge('tea-web', 'tea-server')), m.edge('tea-web', 'tea-server'))


def wrap():
    print('감싼 호출: 통신 함수와 설정 객체 · 상수에 담긴 주소를 따라간다')
    routes = [f'POST /v1/{x}/{y}' for x in ('ts', 'kt', 'jv', 'sw', 'oc') for y in ('login', 'list', 'save')] + ['GET /v1/ts/find', 'GET /v1/ts/{id}/detail', 'PUT /v1/ts/name', 'DELETE /v1/ts/gone', 'GET /v1/kt/find', 'GET /v1/jv/find', 'GET /v1/sw/find', 'GET /v1/oc/find', 'GET /v1/ts/never']
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {
            'srv/src/BookController.java': spring('BookController', *routes),
            'web/src/config.ts': '''const HOSTS = { dev: 'https://dev.books.example', prod: 'https://api.books.example' };
const flavor = import.meta.env.VITE_FLAVOR === 'dev' ? 'dev' : 'prod';
const ORIGIN = HOSTS[flavor];
export const Config = {
  loginUrl: `${ORIGIN}/v1/ts/login`,
  book: { list: ORIGIN + '/v1/ts/list' },
};
export const SAVE_PATH = '/v1/ts/save';
''',
            'web/src/http.ts': '''import axios from 'axios';
export const OPTIONS = { method: 'POST', headers: { Accept: 'application/json' } };
export async function request(url: string, body?: unknown, method = 'POST') {
  const res = await fetch(url, { method, body: JSON.stringify(body) });
  return res.json();
}
export const post = (path: string, body: unknown) => request(path, body);
export const books = axios.create({ baseURL: '/v1/ts' });
export class Api {
  constructor(private base: string) {}
  async put(path: string, body: unknown) { return fetch(this.base + path, { method: 'PUT', body: JSON.stringify(body) }); }
}
''',
            'web/src/book.ts': '''import { Config, SAVE_PATH } from './config';
import { request, post, books, Api, OPTIONS } from './http';
import { CapacitorHttp } from '@capacitor/core';
const api = new Api('/v1/ts');
export const login = (id: string) => CapacitorHttp.request({ url: Config.loginUrl, ...OPTIONS, data: { id } });
export async function list() { return request(Config.book.list, {}); }
export async function save(b: unknown) { return post(SAVE_PATH, b); }
export async function find() { return books.get('/find'); }
export async function detail(id: string) { return request(`/v1/ts/${id}/detail`, undefined, 'GET'); }
export async function rename(b: unknown) { return api.put('/name', b); }
export async function gone() { return books.delete('gone'); }
''',
            'web/src/dyn.ts': '''export async function openLink(item: { link: string }) { return fetch(item.link); }
export async function fromServer() { const c = await loadConfig(); return fetch(c.endpoint, { method: 'POST' }); }
// export async function old() { return fetch('/v1/ts/never'); }
''',
            'android/src/Urls.kt': '''package books
object Urls {
    const val BASE = "https://api.books.example"
    const val LOGIN = "$BASE/v1/kt/login"
}
''',
            'android/src/Http.kt': '''package books
class Http(private val client: OkHttpClient) {
    fun post(url: String, body: RequestBody): String {
        val req = Request.Builder().url(url).post(body).build()
        return client.newCall(req).execute().body.string()
    }
    fun get(path: String): String {
        val req = Request.Builder().url(Urls.BASE + path).get().build()
        return client.newCall(req).execute().body.string()
    }
}
class BookApi(private val http: Http) {
    fun login(b: RequestBody) = http.post(Urls.LOGIN, b)
    fun list(b: RequestBody) = http.post(Urls.BASE + "/v1/kt/list", b)
    fun find() = http.get("/v1/kt/find")
    fun custom(remote: Remote) = Request.Builder().url(remote.address).get().build()
}
''',
            'batch/src/BookPorter.java': '''package books;
import java.net.*;
public class BookPorter {
    private static final String BASE = "https://api.books.example";
    static final String LOGIN = BASE + "/v1/jv/login";
    @Value("${partner.url}")
    private String partnerUrl;
    private String call(String address, String method) throws Exception {
        URL url = new URL(address);
        HttpURLConnection con = (HttpURLConnection) url.openConnection();
        con.setRequestMethod(method);
        return read(con);
    }
    public String login() throws Exception { return call(LOGIN, "POST"); }
    public String find() throws Exception { return call(BASE + "/v1/jv/find", "GET"); }
    public String list(RestTemplate rest) { return rest.postForObject(BASE + "/v1/jv/list", null, String.class); }
    public String partner(RestTemplate rest) { return rest.getForObject(partnerUrl, String.class); }
}
''',
            'ios/src/Client.swift': '''import Foundation
enum Endpoint { static let base = "https://api.books.example"; static let login = "/v1/sw/login" }
final class Client {
    static let shared = Client()
    func send(path: String, method: String = "POST") async throws -> Data {
        var req = URLRequest(url: URL(string: Endpoint.base + path)!)
        req.httpMethod = method
        return try await URLSession.shared.data(for: req).0
    }
    func bundled() async throws -> Data {
        let url = Bundle.main.url(forResource: "help", withExtension: "json")!
        return try await URLSession.shared.data(from: url).0
    }
}
final class Books {
    func login() async throws -> Data { try await Client.shared.send(path: Endpoint.login) }
    func list() async throws -> Data { try await Client.shared.send(path: "/v1/sw/list") }
    func find() async throws -> Data { try await Client.shared.send(path: "/v1/sw/find", method: "GET") }
    func remote(_ link: URL) async throws -> Data { try await URLSession.shared.data(from: link).0 }
}
''',
            'oldios/src/Net.m': '''#import "Net.h"
#define kHost @"https://api.books.example"
static NSString * const kLogin = @"/v1/oc/login";
@implementation Net
- (void)sendPath:(NSString *)path params:(NSDictionary *)params {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    NSString *url = [NSString stringWithFormat:@"%@%@", kHost, path];
    [manager POST:url parameters:params progress:nil success:nil failure:nil];
}
- (void)login { [self sendPath:kLogin params:nil]; }
- (void)list { [self sendPath:@"/v1/oc/list" params:nil]; }
- (void)openLink:(NSDictionary *)item {
    AFHTTPSessionManager *manager = [AFHTTPSessionManager manager];
    [manager GET:item[@"link"] parameters:nil progress:nil success:nil failure:nil];
}
@end
''',
        }, [('srv', 'java', 'src'), ('web', 'ts', 'src'), ('android', 'kotlin', 'src'), ('batch', 'java', 'src'), ('ios', 'swift', 'src'), ('oldios', 'objc', 'src')])
        by = lambda s: {(x[1], x[2]) for x in m.http.get((s, 'srv'), ())}
        web = by('web')
        check('감싼 호출(TS): 설정 객체에 담은 주소와 펼친 옵션(...OPTIONS)', 'POST /v1/ts/login' in m.api('web', 'srv'), m.api('web', 'srv'))      # 괄호 없는 화살표 함수는 메서드로 나누지 않으므로 파일의 연결로 나온다
        check('감싼 호출(TS): request(url, body) · 그것을 다시 감싼 post(path, body) · 다른 파일의 상수', {('list', 'POST /v1/ts/list'), ('save', 'POST /v1/ts/save')} <= web, web)
        check('감싼 호출(TS): axios.create 의 기준 주소 · 클래스 필드의 기준 주소', {('find', 'GET /v1/ts/find'), ('gone', 'DELETE /v1/ts/gone'), ('rename', 'PUT /v1/ts/name')} <= web, web)
        check('감싼 호출(TS): 넘긴 HTTP 메서드와 경로 속의 값', ('detail', 'GET /v1/ts/{id}/detail') in web, web)
        check('감싼 호출: 선은 감싼 함수가 아니라 부르는 메서드에서 나간다', not {x[0] for x in web} & {'request', 'post', 'put'}, web)
        check('감싼 호출: 주석 처리한 호출은 읽지 않는다', not any('never' in x[1] for x in web), web)
        check('감싼 호출(Kotlin): OkHttp 를 감싼 클래스와 object 의 상수', by('android') == {('login', 'POST /v1/kt/login'), ('list', 'POST /v1/kt/list'), ('find', 'GET /v1/kt/find')}, by('android'))
        check('감싼 호출(Java): HttpURLConnection 을 감싼 메서드와 RestTemplate', by('batch') == {('login', 'POST /v1/jv/login'), ('find', 'GET /v1/jv/find'), ('list', 'POST /v1/jv/list')}, by('batch'))
        check('감싼 호출(Swift): URLRequest 를 감싼 메서드, 적지 않은 인자의 기본값', by('ios') == {('login', 'POST /v1/sw/login'), ('list', 'POST /v1/sw/list'), ('find', 'GET /v1/sw/find')}, by('ios'))
        check('감싼 호출(Objective-C): 경로를 받아 붙이는 메서드', by('oldios') == {('login', 'POST /v1/oc/login'), ('list', 'POST /v1/oc/list')}, by('oldios'))
        miss = {s: {(e['m'].split('.')[-1], e['why']) for e in m.diag[s]['unread_ex']} for s in m.diag}
        check('읽지 못한 호출: 서버가 내려준 주소 · 인자로 받은 링크를 TS 에서 알린다', miss['web'] == {('openLink', 'caller'), ('fromServer', 'value')}, miss['web'])
        check('읽지 못한 호출: Kotlin · Java · Swift · Objective-C 도 자리와 까닭을 알린다', miss['android'] == {('custom', 'caller')} and miss['batch'] == {('partner', 'value')} and {x[0] for x in miss['ios']} == {'remote'} and {x[0].split(':')[0] for x in miss['oldios']} == {'openLink'}, miss)
        check('읽지 못한 호출: 파일과 줄이 맞다', any(e['file'].endswith('dyn.ts') and e['line'] == 1 for e in m.diag['web']['unread_ex']), m.diag['web']['unread_ex'])
        check('읽지 못한 호출: 실행 결과 앞쪽에 개수가 나오고 진단에 자리가 나온다', '읽지 못한 호출 6개' in m.out and 'dyn.ts:1 fetch(…)' in m.out and any(f['kind'] == 'unread-calls' and f['id'] == 'web' for f in m.summary['findings']), m.out[-1500:])
        check('읽지 못한 호출: 그 메서드에도 표시한다', any(x.get('ur') for u in m.units if u['sys'] == 'web' for x in u.get('m', []) if x['n'] == 'openLink'))


def alts():
    print('갈래: 주소나 메서드를 골라 쓰는 호출은 갈래마다 이어지고, 못 읽은 갈래는 알린다')
    R = [f'GET /kiln/p{i}' for i in range(40)] + ['GET /clay/list', 'GET /clay/find', 'POST /clay/save', 'PUT /clay/save', 'GET /api/glaze', 'POST /api/glaze', 'PUT /api/glaze']
    two = {'GET /clay/list', 'GET /clay/find'}
    # 이름: (언어, 소스, 이어져야 하는 API, 읽지 못한 호출의 까닭들)
    many = ' : '.join(f"k === {i} ? '/kiln/p{i}'" for i in range(11)) + " : '/kiln/p11'"
    huge = ' : '.join(f"k === {i} ? '/kiln/p{i}'" for i in range(39)) + " : '/kiln/p39'"
    T = {
        'axget': ('ts', "export function f(k) { return axios.get(k ? '/clay/list' : '/clay/find'); }", two, []),
        'inst': ('ts', "const http = axios.create({ baseURL: '/clay' });\nexport function f(k) { return http.get(k ? '/list' : '/find'); }", two, []),
        'based': ('ts', "export function f(k) { return axios.get(BASE + (k ? '/clay/list' : '/clay/find')); }", two, []),
        'tpl': ('ts', "export function f(k) { return fetch(`${BASE}${k ? '/clay/list' : '/clay/find'}`); }", two, []),
        'post': ('ts', "export function f(k, b) { return axios.post(k ? '/clay/save' : '/api/glaze', b); }", {'POST /clay/save', 'POST /api/glaze'}, []),
        'opt': ('ts', "export function f(k) { return axios({ url: k ? '/clay/list' : '/clay/find' }); }", two, []),
        'local': ('ts', "export function f(k) { let u = '/clay/list'; if (k) { u = '/clay/find'; } return fetch(u); }", two, []),
        'orelse': ('ts', "export function f(u) { return fetch(u || '/clay/list'); }", {'GET /clay/list'}, []),
        'twelve': ('ts', f'export function f(k) {{ return fetch({many}); }}', {f'GET /kiln/p{i}' for i in range(12)}, []),
        'verb': ('ts', "export function f(b) { return axios({ url: '/api/glaze', method: b ? 'POST' : 'PUT' }); }", {'POST /api/glaze', 'PUT /api/glaze'}, []),
        'late': ('ts', "export function f() { const init: RequestInit = {}; init.method = 'PUT'; return fetch('/api/glaze', init); }", {'PUT /api/glaze'}, []),
        'half': ('ts', "export function f(k, o) { return fetch(k ? '/clay/list' : o.link.href2()); }", {'GET /clay/list'}, ['part']),
        'req': ('ts', "export function f() { return fetch(new Request('/api/glaze', { method: 'POST' })); }", {'POST /api/glaze'}, []),
        'reqput': ('ts', "export function f(b) { const r = new Request('/clay/save', { method: 'PUT', body: b }); return fetch(r); }", {'PUT /clay/save'}, []),
        'reqget': ('ts', "export function f() { return fetch(new Request('/api/glaze')); }", {'GET /api/glaze'}, []),
        'reqwrap': ('ts', "function send(r: Request) { return fetch(r); }\nexport function f() { return send(new Request('/api/glaze', { method: 'PUT' })); }", {'PUT /api/glaze'}, None),
        'java': ('java', 'package k;\nclass K { RestTemplate restTemplate; void f(boolean k) { restTemplate.getForObject(k ? "/clay/list" : "/clay/find", String.class); } }', two, []),
        'javasw': ('java', 'package k;\nclass K { RestTemplate restTemplate; String base;\n String url(int k) { switch (k) { case 0: return base + "/clay/list"; default: return base + "/clay/find"; } }\n void f(int k) { restTemplate.getForObject(url(k), String.class); } }', two, []),
        'when': ('kotlin', 'package k\nclass K(val c: OkHttpClient) {\n fun f(k: Int) { val u = when (k) {\n  0 -> "/clay/list"\n  else -> { log("x")\n "/clay/find" } }\n  c.newCall(Request.Builder().url(BASE + u).build()).execute() }\n}', two, []),
        'ifelse': ('kotlin', 'package k\nclass K(val c: OkHttpClient) { fun f(k: Int) { c.newCall(Request.Builder().url(BASE + (if (k == 0) "/clay/list" else "/clay/find")).build()).execute() } }', two, []),
        'swift': ('swift', 'import Foundation\nclass K { func f(_ k: Int) { let p = k == 0 ? "/clay/list" : "/clay/find"; URLSession.shared.dataTask(with: URL(string: base + p)!).resume() } }', two, []),
        # 알려야 하는 것: 이름이 흔한 함수(api.get), 옵션을 밖에서 받는 것, 메서드로 묶이지 않는 자리
        'quiet': ('ts', "import { api } from 'net-kit';\nexport function f(kind) { return api.get(endpointOf(kind)); }", set(), ['maybe']),
        'spread': ('ts', "export function f(o) { return axios({ ...o, timeout: 3 }); }", set(), ['caller']),
        'nokey': ('ts', "export function f() { return axios({ method: 'POST', ...window.conf }); }", set(), ['value']),
        'top': ('ts', "fetch('/api/glaze');\nfetch(window.where);", {'GET /api/glaze'}, ['value']),
        'topcls': ('ts', "import axios from 'axios';\naxios.get('/clay/list');\nexport default class A extends React.Component { state = { p: axios.get('/clay/find') }; render() { return null; } }\naxios.get(window.where);", two, ['value']),
        'topkt': ('kotlin', 'package k\nfun list(c: OkHttpClient) { c.newCall(Request.Builder().url(BASE + "/clay/list").build()).execute() }\nval z = Request.Builder().url(BASE + "/clay/find").build()\nval w = Request.Builder().url(remote.link).build()', two, ['value']),
        'topsw': ('swift', 'import Foundation\nfunc list() { URLSession.shared.dataTask(with: URL(string: base + "/clay/list")!).resume() }\nlet t = URLSession.shared.dataTask(with: URL(string: base + "/clay/find")!)', two, []),
        'newrest': ('java', 'package k;\nclass K { static { new RestTemplate().getForObject(X.u(), String.class); } void f(String b) { new RestTemplate().getForObject(b + "/clay/list", String.class); new RestTemplate().exchange(b + "/clay/save", HttpMethod.PUT, null, String.class); } }', {'GET /clay/list', 'PUT /clay/save'}, ['value']),
        'given': ('ts', "export function send(r: Request) { return fetch(r); }", set(), ['value']),
        'base': ('ts', "export function a(base, b) { return fetch(base + '/clay/save', { method: 'PUT', body: b }); }\nexport function b(base, path) { return fetch(base + path); }\nexport function c(path) { return fetch('/clay' + path); }", {'PUT /clay/save'}, ['caller', 'caller']),
        'store': ('ts', "const client = new Map();\nexport function f(k) { return client.get(k); }", set(), []),
        # 함수를 값으로 넘긴 것은 읽은 것이다
        'swr': ('ts', "import useSWR from 'swr';\nconst fetcher = (url: string) => fetch(url).then(r => r.json());\nexport function A() { return useSWR('/clay/list', fetcher); }", {'GET /clay/list'}, []),
        'each': ('ts', "export function f() { return ['/clay/list', '/clay/find'].map(p => fetch(p)); }", two, []),
        'eachfn': ('ts', "const load = (p: string) => fetch(p);\nexport function f() { return ['/clay/list', '/clay/find'].map(load); }", two, []),
        'huge': ('ts', f'export function f(k) {{ return fetch({huge}); }}', None, ['many']),
        'torn': ('ts', "import { api } from './one';\nexport function f() { return api.send('/clay/save'); }\n", {'POST /clay/save'}, None),
    }
    ext = dict(ts='t.ts', java='K.java', kotlin='K.kt', swift='K.swift')
    files = {f'{k}/src/{ext[lang]}': src + '\n' for k, (lang, src, _, _) in T.items()}
    files['torn/src/one.ts'] = "export const api = { send(u: string) { return fetch(BASE + u, { method: 'POST' }); } };\n"
    bad, wide = {}, []
    for net in (True, False):                         # 넓은 그물 규칙을 켠 앱과 켜지 않은 앱: 결과가 같아야 한다
        with tempfile.TemporaryDirectory() as tmp:
            m = Map(tmp, {'srv/src/KilnController.java': spring('KilnController', *R), **files}, [('srv', 'java', 'src')] + [(k, t[0], 'src', *([NET] if net else [])) for k, t in T.items()])
        got = {k: (m.api(k, 'srv'), [e['why'] for e in m.diag[k]['unread_ex']]) for k in T}
        bad.update({(k, net): got[k] for k, (_, _, want, why) in T.items() if want is not None and got[k][0] != want or why is not None and got[k][1] != why})
        wide.append(len(got['huge'][0]))
    pick = lambda *ks: {k: v for k, v in bad.items() if k[0] in ks}
    ks = ('axget', 'inst', 'based', 'tpl', 'post', 'opt', 'local', 'orelse', 'twelve')
    check('갈래: 삼항식 · if 로 고른 주소(TS)는 갈래마다 이어지고, 하나도 말없이 사라지지 않는다', not pick(*ks), pick(*ks))
    ks = ('verb', 'late')
    check('갈래: 갈래마다 다른 메서드, 나중에 넣은 메서드(init.method = …)를 읽는다', not pick(*ks), pick(*ks))
    ks = ('java', 'javasw', 'when', 'ifelse', 'swift')
    check('갈래: Java 삼항식 · switch, Kotlin when · if, Swift 삼항식', not pick(*ks), pick(*ks))
    ks = ('req', 'reqput', 'reqget', 'reqwrap')
    check('갈래: new Request(주소, { method }) 의 메서드를 읽는다. 만들어 넘긴 것도 같다', not pick(*ks), pick(*ks))
    ks = ('half', 'huge')
    check('갈래: 일부 갈래만 읽었거나 갈래가 너무 많으면 읽지 못한 호출로도 알린다', not pick(*ks), pick(*ks))
    ks = ('quiet', 'spread', 'nokey', 'top', 'topcls', 'topkt', 'topsw', 'newrest', 'given', 'base')
    check('갈래: 흔한 이름의 함수 · 밖에서 받은 옵션 · 함수 밖의 호출도 못 읽으면 알린다', not pick(*ks), pick(*ks))
    ks = ('store',)
    check('갈래: 저장소(Map)의 get 은 요청으로 보지 않는다', not pick(*ks), pick(*ks))
    ks = ('swr', 'each', 'eachfn', 'torn')
    check('갈래: 함수를 값으로 넘기거나(useSWR) 목록을 돌며 부른 것은 읽고, 못 읽었다고 하지 않는다', not pick(*ks), pick(*ks))
    check('갈래: 갈래가 너무 많은 호출도 읽은 만큼은 잇는다', min(wide) >= 30, wide)


def doubt():
    print('화면인지 요청인지: 화면 경로와 같은 글을 요청하면 추정으로 잇고, 잇지 않은 것은 알린다')
    R = ['GET /shelf/list', 'GET /shelf/find', 'POST /shelf/save', 'GET /shelf/one', 'GET /shelf/two', 'GET /report/daily', 'GET /export/file']
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {
            'srv/src/ShelfController.java': spring('ShelfController', *R),
            'req/src/App.tsx': '''import { callServer } from 'net-kit';
export const App = () => <Routes><Route path="/shelf/list" element={<L />} /><Route path="/shelf/find" element={<F />} /><Route path="/shelf/save" element={<S />} /></Routes>;
export function L() { return callServer('/shelf/list'); }
export function F() { return useQuery({ queryKey: ['x'], url: '/shelf/find' }); }
export function S() { return axios.post('/shelf/save', {}); }
''',
            'lit/src/App.tsx': '''import { Btn, show } from 'ui-kit';
export const App = () => <Routes><Route path="/shelf/list" element={<L />} /></Routes>;
export function L() { return show('/shelf/list'); }
export function M() { return <Btn to="/shelf/find" />; }
''',
            'hook/src/App.tsx': '''import { useNavigate, useRouter, useHistory, useLocation, A, redirect as away } from 'react-router-dom';
import { goto } from '$app/navigation';
export function P1() { const nav = useNavigate(); return nav('/report/daily'); }
export function P2() { const { push } = useRouter(); push('/report/daily'); }
export function P3() { const h = useHistory(); h.push('/report/daily'); }
export function P4() { const { replace: swap } = useRouter(); swap(`/report/daily`); }
export function P5() { const [, setPlace] = useLocation(); setPlace('/report/daily'); }
export function P6() { goto('/report/daily'); }
export function P7() { return away('/report/daily'); }
export function P8() { return <A href="/report/daily">x</A>; }
export function P9(props: { nav: NavigateFunction }) { const { nav } = props; const go = useNavigation(); go.navigate('/report/daily'); }
''',
            'push/src/net.ts': '''import { send } from './send';
export const push = (path: string, b: unknown) => send(path, b);
export function save(b) { return push('/shelf/save', b); }
export function useRouterList() { return fetch('/shelf/list'); }
''',
            'push/src/send.ts': "export function send(path: string, b: unknown) { return fetch(BASE + path, { method: 'POST', body: JSON.stringify(b) }); }\n",
            'page/src/App.tsx': '''export function D() { window.location.href = '/export/file'; }
export function E() { window.open('/report/daily'); }
export function G() { return <a href="/shelf/one">x</a>; }
''',
            'any/src/t.ts': "export function f(m) { return fetch('/both/way', { method: m.kind }); }\nexport function g(m) { return fetch('/only/way', { method: m.kind }); }\n",
            'srv2/src/BothController.java': spring('BothController', 'GET /both/way', 'POST /both/way', 'GET /only/way'),
        }, [('srv', 'java', 'src'), ('srv2', 'java', 'src')] + [(k, 'ts', 'src', NET) for k in ('req', 'lit', 'hook', 'push', 'page', 'any')])
        why = lambda a, b='srv': {(r, e.get('why')) for e in m.edge(a, b) for r in e['routes']}
        by = {(x[1], x[2]) for x in m.http.get(('req', 'srv'), ())}
        check('화면인지 요청인지: 화면 경로와 같은 이름의 요청이 사라지지 않는다', by == {('L', 'GET /shelf/list'), ('F', 'GET /shelf/find'), ('S', 'POST /shelf/save')}, by)
        check('화면인지 요청인지: 모르는 함수에 넘긴 것은 추정으로 표시하고, 요약에 개수가 나온다', '화면 경로와 같은 글(추정) 1' in m.out, m.out[-2500:])
        check('화면인지 요청인지: 잇지 않은 것은 파일과 줄로 알린다', not m.api('lit', 'srv') and {(e['line'], e['path']) for e in m.diag['lit']['screen_ex']} == {(3, '/shelf/list'), (4, '/shelf/find')} and '화면 경로와 같은 글이라 잇지 않음: ' in m.out
              and any(f['kind'] == 'screen-lits' and f['id'] == 'lit' for f in m.summary['findings']), (m.api('lit', 'srv'), m.diag['lit']))
        check('화면인지 요청인지: 훅에서 받은 이름(useNavigate · useRouter · useHistory · useLocation) · goto · 라우터의 태그는 화면 이동이다', not m.api('hook', 'srv'), m.http.get(('hook', 'srv')))
        check('화면인지 요청인지: push 라는 이름의 통신 함수와 useRouter 로 시작하는 내 함수는 그대로 이어진다', m.api('push', 'srv') == {'POST /shelf/save', 'GET /shelf/list'} and all(w is None for _, w in why('push')), why('push'))
        check('화면인지 요청인지: 브라우저가 옮겨 가는 주소(location.href · window.open · <a href>)는 추정으로 잇는다', why('page') == {('GET /export/file', 'page'), ('GET /report/daily', 'page'), ('GET /shelf/one', 'page')}, why('page'))
        check('메서드를 모르는 호출: 같은 경로에 메서드가 여럿이면 추정, 하나뿐이면 추정이 아니다', '메서드를 모르는 호출(추정) 1' in m.out, m.out[-2500:])
    pw = 'zz' + 'secret' + '9'
    who = 'https://bob:' + pw + '@'
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {'srv/src/ShelfController.java': spring('ShelfController', *R), 'web/src/t.ts': f'''const conf = {{ dev: '{who}d.shelf.example', prod: '{who}p.shelf.example' }};
export function a(e) {{ return fetch(conf[e] + '/shelf/list'); }}
export function b() {{ return axios.get('{who}d.shelf.example/shelf/find'); }}
export function c() {{ return kit.go('{who}d.shelf.example/none/x'); }}
export function d() {{ return fetch('{who}d.shelf.example/none/y'); }}
''', 'app/src/K.kt': f'package k\nclass K {{ val base = "{who}d.shelf.example"\n fun f() {{ c.newCall(Request.Builder().url("$base/shelf/one").build()) }} }}\n'},
                [('srv', 'java', 'src'), ('web', 'ts', 'src', NET), ('app', 'kotlin', 'src', NET)])
        left = [os.path.relpath(os.path.join(r, f), m.ws) for r, _, fs in os.walk(m.ws) for f in fs if pw in open(os.path.join(r, f), encoding='utf-8', errors='replace').read()]
        check('주소 안의 계정: 결과 · 캐시 · 출력 어디에도 남지 않고, 호출은 이어진다', not left and pw not in m.out and m.api('web', 'srv') == {'GET /shelf/list', 'GET /shelf/find'} and m.api('app', 'srv') == {'GET /shelf/one'}, (left, m.http))


def grow():
    print('분석 시간: 파일이 네 배가 되면 시간도 네 배쯤이다')
    def one(kind, n):
        if kind == 'fn':                              # 파일 하나에 요청이 몰린 꼴
            files = {'web/src/a.ts': 'export async function all(b) {\n' + ''.join(f"  let u{i} = '/pot/r{i}'; if (b) u{i} = '/pot/s{i}'; await fetch(u{i}, {{ method: 'POST', body: b }});\n" for i in range(n)) + '}\n'}
        elif kind == 'miss':                          # 주소를 읽지 못하는 함수가 몰린 꼴
            files = {'web/src/a.ts': ''.join(f'export function f{i}(o) {{ return axios({{ ...o }}); }}\nexport function g{i}() {{ return api.get(u{i}); }}\n' for i in range(n))}
        elif kind in ('table', 'default'):            # 주소를 한 객체에 모으고 요청마다 그 이름을 쓰는 꼴
            head = 'export const P = {\n' if kind == 'table' else 'export default {\n'
            files = {'web/src/paths.ts': head + ''.join(f"  k{i}: '/pot/t{i}',\n" for i in range(n)) + '};\n',
                     'web/src/a.ts': ("import { P } from './paths';\n" if kind == 'table' else "import P from './paths';\n") + ''.join(f'export function f{i}() {{ return fetch(P.k{i}); }}\n' for i in range(n))}
        else:                                         # 같은 이름의 함수가 파일마다 있는 꼴
            files = {f'web/src/p{i}.ts': f"const get = (u: string) => fetch(BASE + u);\nexport async function load() {{ return get('/pot/r{i}'); }}\nexport async function save(b) {{ const x = await load(); return fetch('/pot/w{i}', {{ method: 'POST', body: b }}); }}\n" for i in range(n)}
        with tempfile.TemporaryDirectory() as tmp:
            for rel, text in {**files, 'srv/src/PotController.java': spring('PotController', 'GET /pot/{id}')}.items():
                os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
                open(os.path.join(tmp, rel), 'w', encoding='utf-8').write(text)
            os.makedirs(os.path.join(tmp, 'ws'))
            cfg = os.path.join(tmp, 'ws', 'atlas.config.json')
            json.dump(dict(name='grow', sources=[dict(name=x, path=os.path.join(tmp, x)) for x in ('web', 'srv')], systems=[dict(id='web', name='web', lang='ts', source='web', roots=['src']), dict(id='srv', name='srv', lang='java', source='srv', roots=['src'])]), open(cfg, 'w', encoding='utf-8'))
            t = time.time()
            r = subprocess.run([sys.executable, ATLAS, '--config', cfg, 'sync', '--no-fetch'], capture_output=True, text=True)
            return time.time() - t if not r.returncode else 999
    def ratio(kind, a):
        small, big = min(one(kind, a) for _ in range(2)), one(kind, a * 4)
        return big < max(3.0, small * 8), f'{a}개 {small:.1f}초 · {a * 4}개 {big:.1f}초'
    check('분석 시간: 같은 이름의 함수가 파일마다 있어도 제곱으로 늘지 않는다', *ratio('files', 100))
    check('분석 시간: 한 함수에 변수와 요청이 몰려 있어도 제곱으로 늘지 않는다', *ratio('fn', 400))
    check('분석 시간: 주소를 읽지 못하는 함수가 많아도 제곱으로 늘지 않는다', *ratio('miss', 400))
    check('분석 시간: 주소를 한 객체에 모은 큰 표도 제곱으로 늘지 않는다', *ratio('table', 400))
    check('분석 시간: export default 로 내보낸 큰 표도 제곱으로 늘지 않는다', *ratio('default', 400))


def table():
    print('주소표: 한 객체에 모은 주소를 꼴마다 그대로 읽는다')
    n = 60
    rows = ''.join(f"  k{i}: '/pot/t{i}',\n" for i in range(n))
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {
            'srv/src/PotController.java': spring('PotController', *[f'GET /pot/t{i}' for i in range(n)]),
            'one/src/paths.ts': f'export const P = {{\n{rows}}};\n',
            'one/src/a.ts': "import { P } from './paths';\n" + ''.join(f'export function f{i}() {{ return fetch(P.k{i}); }}\n' for i in range(n)) + 'export function none() { return fetch(P.missing); }\n',
            'dflt/src/paths.ts': f'export default {{\n{rows}}};\n',
            'dflt/src/a.ts': "import P from './paths';\n" + ''.join(f'export function f{i}() {{ return fetch(P.k{i}); }}\n' for i in range(n)),
            'deep/src/a.ts': f'const P = {{ tea: {{\n{rows}}}, cup: {{ k0: "/pot/t1" }} }} as const;\n' + ''.join(f'export function f{i}() {{ return fetch(P.tea.k{i}); }}\n' for i in range(n)) + 'export function c() { return fetch(P.cup.k0); }\n',
        }, [('srv', 'java', 'src'), ('one', 'ts', 'src'), ('dflt', 'ts', 'src'), ('deep', 'ts', 'src')])
        want = {(f'f{i}', f'GET /pot/t{i}') for i in range(n)}
        got = lambda a: {(x[1], x[2]) for x in m.http.get((a, 'srv'), ())}
        check('주소표: 이름으로 가져온 표의 주소가 저마다 제 API 로 이어지고, 없는 이름은 읽지 못했다고 남는다', got('one') == want and m.diag['one']['unread_calls'] == 1, (len(got('one')), m.diag['one']))
        check('주소표: export default 로 내보낸 표도 같다', got('dflt') == want, len(got('dflt')))
        check('주소표: 겹친 표는 가지마다 다른 값이다', got('deep') == want | {('c', 'GET /pot/t1')}, len(got('deep')))


def navapi():
    print('이름만 화면 이동 같은 통신 호출: 억지로 잇지 않고 위치와 함께 알린다')
    with tempfile.TemporaryDirectory() as tmp:
        web = '''import { navigationApi } from './net';
import { useCupRouter } from '@teahouse/kit';
import { useRouter } from 'next/navigation';
import { useNavigate } from 'react-router-dom';
export function one() { return navigationApi.push('/api/tea/save', { a: 1 }); }
export function two() { const h = useCupRouter(); return h.push('/api/cup/put', { b: 1 }); }
export function three() { const h = useCupRouter(); return h.push('/shelf/list'); }
export function four() { const h = useCupRouter(); return h.push('/my/page'); }
export function five() { const r = useRouter(); r.push('/shelf/list'); r.push('/api/docs'); }
export function six() { const go = useNavigate(); go('/shelf/list'); }
export function seven() { router.push('/shelf/list'); history.replace('/my/page'); }
export function send(p) { const h = useCupRouter(); return h.push(p); }
export function eight() { return send('/api/cup/more'); }
export function nine() { return fetch('/api/tea/save', { method: 'POST' }); }
'''
        m = Map(tmp, {'srv/src/TeaController.java': spring('TeaController', 'POST /api/tea/save', 'POST /api/cup/put', 'GET /shelf/list'), 'web/src/a.ts': web, 'net/src/a.ts': web,
                      'app/src/K.kt': 'package k\nclass K(private val navigationApi: NavigationApi, private val navController: NavController) {\n    fun a() { navigationApi.push("/api/tea/save") }\n    fun b() { navController.navigate("/shelf/list") }\n}\n'},
                [('srv', 'java', 'src'), ('web', 'ts', 'src'), ('net', 'ts', 'src', NET), ('app', 'kotlin', 'src')])
        for a in ('web', 'net'):
            seen = {(e['line'], e['call'], e['why']) for e in m.diag[a]['unread_ex']}
            check(f'화면 이동 같은 통신({a}): 이름이나 경로가 통신 같으면 파일과 줄로 알린다', {(5, 'navigationApi.push', 'nav'), (6, 'h.push', 'nav'), (13, 'send', 'nav')} == seen, seen)
            check(f'화면 이동 같은 통신({a}): 모르는 패키지의 훅이고 경로가 API 와 같으면 확인하라고 알린다', {(e['line'], e['path']) for e in m.diag[a]['screen_ex']} == {(7, '/shelf/list')}, m.diag[a]['screen_ex'])
            check(f'화면 이동 같은 통신({a}): 억지로 잇지 않고, 진짜 요청만 잇는다', {x[1] for x in m.http.get((a, 'srv'), ())} == {'nine'}, m.http.get((a, 'srv')))
        check('화면 이동 같은 통신: Kotlin 도 알리고, NavController 는 알리지 않는다', [(e['line'], e['why']) for e in m.diag['app']['unread_ex']] == [(3, 'nav')] and not m.diag['app']['screens'], m.diag['app'])
        quiet = {'this.$router': "export default { methods: { go(){ this.$router.push('/api/docs/view'); } } }", 'expo-router': "import { router } from 'expo-router';\nexport const f = () => router.push('/api/docs/view');",
                 'expo-router 를 다른 이름으로': "import { router as r } from 'expo-router';\nexport const f = () => r.push('/api/docs/view');", '넘겨받은 router': "export function A({ router }: any){ return () => router.push('/api/docs/view'); }",
                 'props.history': "export function A(props: any){ return () => props.history.push('/api/docs/view'); }", '감싼 useRouter': "import { useRouter } from '@/i18n/routing';\nexport function A(){ const router = useRouter(); return () => router.push('/v2/pricing'); }",
                 '감싼 useRouter 의 push': "import { useRouter } from '@/i18n/routing';\nexport function A(){ const { push } = useRouter(); return () => push('/api/docs/view'); }", 'navigationRef.current': "export const f = () => navigationRef.current?.navigate('/api/docs/view');"}
        loud = {'모르는 훅을 router 로 받음': "import { useCupRouter } from 'cup-kit';\nexport function A(){ const router = useCupRouter(); return () => router.push('/api/tea/save'); }", 'navigationApi': "import { navigationApi } from './n';\nexport const f = () => navigationApi.push('/api/tea/save');"}
        names = list(quiet) + list(loud)
        q = Map(os.path.join(tmp, 'q'), dict({'srv/src/TeaController.java': spring('TeaController', 'POST /api/tea/save')}, **{f'w{i}/src/a.tsx': {**quiet, **loud}[n] + '\n' for i, n in enumerate(names)}), [('srv', 'java', 'src')] + [(f'w{i}', 'ts', 'src') for i in range(len(names))])
        said = {n for i, n in enumerate(names) if q.diag[f'w{i}'].get('unread_ex') or q.diag[f'w{i}'].get('screen_ex')}
        check('화면 이동: 라우터 그 자체의 이름이면 경로가 /api 로 시작해도 알리지 않고, 이름만 비슷한 통신은 계속 알린다', said == set(loud), said)
        check('화면 이동 같은 통신: 터미널에도 자리와 까닭이 나온다', 'a.ts:5 navigationApi.push(…) · 이름은 화면 이동 같은데' in m.out, m.out[-2000:])


def host():
    print('같은 주소: 한 주소를 여러 서비스가 함께 쓸 때 앞 경로로 가른다')
    sys.path.insert(0, os.path.join(REPO, 'atlas'))
    import atlas
    rnd = random.Random(1)
    seg, rows = (lambda: rnd.choice(['a', 'b', 'c', ':x', ':y'])), []
    for _ in range(3000):
        rs = [dict(segs=[seg() for _ in range(rnd.randint(0, 3))], method=rnd.choice(['GET', 'POST', 'ALL'])) for _ in range(rnd.randint(0, 12))]
        ask = (rnd.choice([None, 'GET', 'POST']), [seg() for _ in range(rnd.randint(0, 3))])
        if atlas.RouteIndex(rs).match(*ask) is not atlas.match_route(rs, *ask):
            rows.append((rs, ask))
    check('같은 주소: 라우트를 모아 두고 찾아도 하나하나 견준 것과 같은 것을 고른다', not rows, rows[:1])
    app = '''import axios from 'axios';
const H = 'https://gate.plants.example';
export const a = () => axios.get(H + '/pots/items/list');
export const b = () => axios.get(H + '/soil/items/list');
export const c = () => axios.get(H + '/soil/bags/count');
export const d = () => axios.get(H + '/seed/kinds/all');
'''
    files = {'pots/src/PotController.java': spring('PotController', 'GET /items/list', 'GET /items/one'), 'soil/src/SoilController.java': spring('SoilController', 'GET /items/list', 'GET /bags/count'),
             'seed/src/SeedController.java': spring('SeedController', 'GET /seed/kinds/all'), 'app/src/api.ts': app}
    H = ['gate.plants.example']
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, files, [('pots', 'java', 'src', dict(hosts=H, prefix=['/pots'])), ('soil', 'java', 'src', dict(hosts=H, prefix=['/soil'])), ('seed', 'java', 'src'), ('app', 'ts', 'src')])
        check('같은 주소: 주소와 앞 경로를 함께 보고 가른다', m.api('app', 'pots') == {'GET /items/list'} and m.api('app', 'soil') == {'GET /items/list', 'GET /bags/count'}, m.http)
        check('같은 주소: 앞 경로로 가른 것은 추정이 아니다', not any(e.get('guess') for e in m.edge('app', 'pots') + m.edge('app', 'soil')))
        e = m.edge('app', 'seed')
        check('같은 주소: 등록하지 않은 서비스도 경로가 그대로 맞으면 사라지지 않고 추정으로 이어진다', len(e) == 1 and e[0].get('guess') == 1 and e[0].get('why') == 'elsewhere', e)
        check('같은 주소: 함께 쓰는 것으로 보이면 까닭을 진단에 적는다', any(f['kind'] == 'shared-host' and 'seed' in f['text'] and 'prefix' in f['text'] for f in m.summary['findings']), m.summary['findings'])
        m.doc['systems'][2]['hosts'] = ['seed.plants.example']
        m.sync()
        check('같은 주소: 자기 주소를 따로 적어 둔 서비스에는 다른 주소의 호출을 붙이지 않는다', not m.edge('app', 'seed'), m.edge('app', 'seed'))
    with tempfile.TemporaryDirectory() as tmp:
        same = {'left/src/LeftController.java': spring('LeftController', 'GET /items/list'), 'right/src/RightController.java': spring('RightController', 'GET /items/list'),
                'app/src/api.ts': "import axios from 'axios';\nexport const a = () => axios.get('https://gate.plants.example/items/list');\n"}
        m = Map(tmp, same, [('left', 'java', 'src', dict(hosts=H)), ('right', 'java', 'src', dict(hosts=H)), ('app', 'ts', 'src')])
        p = m.meta.get('pending', [])
        check('같은 주소: 가를 근거가 없으면 잇지 않고 확인이 필요한 호출로 남기며 까닭을 적는다', not m.edge('app', 'left') and not m.edge('app', 'right') and len(p) == 1 and p[0].get('why') == 'shared-host'
              and any(f['kind'] == 'shared-host' for f in m.summary['findings']), (p, m.summary['findings']))
        m.doc['external'] = [dict(id='old', name='옛 서버', hosts=H, paths=['/legacy/**'])]
        m.doc['systems'][1].pop('hosts')
        with open(os.path.join(m.src, 'app', 'src', 'api.ts'), 'a', encoding='utf-8') as f:
            f.write("export const b = () => axios.get('https://gate.plants.example/legacy/items/list');\n")
        m.sync()
        old = [e for e in m.edges if e['k'] == 'http' and m.units[e['t']]['sys'] == 'old']
        check('같은 주소: 레거시와 주소를 나눠 쓰면 경로 꼴로 가른다', m.api('app', 'left') == {'GET /items/list'} and len(old) == 1 and old[0]['routes'] == ['GET /legacy/items/list'], (m.http, old))


def logs():
    print('접속 로그: 코드 연결에서 추정한 앞 경로로 맞춘다')
    calls = lambda *ps: "import axios from 'axios';\n" + ''.join(f"export const f{i} = () => axios.get('{p}');\n" for i, p in enumerate(ps))
    line = lambda path, ua='-': f'10.0.0.9 - - [01/Mar/2026:10:00:00 +0900] "GET {path} HTTP/1.1" 200 10 "-" "{ua}"\n'

    def ingest(m, text, *more):
        p = os.path.join(m.ws, 'access.log')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(text)
        out = m.run('ingest', p, *more)
        return json.load(open(os.path.join(m.ws, 'atlas-runtime.json'), encoding='utf-8')), out
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {'tea/src/TeaController.java': spring('TeaController', 'GET /brew/list', 'GET /brew/one', 'GET /leaf/all', 'GET /cup/{id}'), 'app/src/api.ts': calls('/gw/tea/brew/list', '/gw/tea/brew/one', '/gw/tea/leaf/all')},
                [('tea', 'java', 'src'), ('app', 'ts', 'src')])
        check('접속 로그: 추정한 앞 경로가 분석 결과에 실린다', m.meta.get('prefixes') and m.meta['prefixes'][0]['prefix'] == '/gw/tea' and m.meta['prefixes'][0]['to'] == 'tea', m.meta.get('prefixes'))
        doc, out = ingest(m, line('/gw/tea/brew/list') * 3 + line('/gw/tea/cup/7') + line('/other/brew/list') + line('/leaf/all'))
        got = {r['route']: r['n'] for r in doc['routes']}
        check('접속 로그: 설정에 적지 않은 앞 경로도 떼고 맞춘다', got == {'GET /brew/list': 3, 'GET /cup/{id}': 1, 'GET /leaf/all': 1} and doc.get('inferred') == 4, (got, doc.get('inferred')))
        check('접속 로그: 추정하지 않은 앞 경로는 맞추지 않는다', any('/other/brew/list' in k for k, _ in doc['unmatched']), doc['unmatched'])
    with tempfile.TemporaryDirectory() as tmp:
        own = {'tea': ('GET /brew/list', 'GET /brew/one', 'GET /leaf/all'), 'coffee': ('GET /brew/list', 'GET /brew/one', 'GET /bean/all')}
        files = {f'{k}/src/{k.capitalize()}Controller.java': spring(k.capitalize() + 'Controller', *v) for k, v in own.items()}
        files.update({'tea-app/src/api.ts': calls('https://tea.example/gw/brew/list', 'https://tea.example/gw/brew/one', 'https://tea.example/gw/leaf/all'), 'coffee-app/src/api.ts': calls('https://coffee.example/gw/brew/list', 'https://coffee.example/gw/brew/one', 'https://coffee.example/gw/bean/all')})
        m = Map(tmp, files, [('tea', 'java', 'src', dict(hosts=['tea.example'])), ('coffee', 'java', 'src', dict(hosts=['coffee.example'])), ('tea-app', 'ts', 'src'), ('coffee-app', 'ts', 'src')])
        doc, out = ingest(m, line('/gw/brew/list') * 2)
        check('접속 로그: 두 서버에 똑같이 맞으면 고르지 않고 따로 알린다', not doc['routes'] and doc.get('ambiguous', {}).get('n') == 2 and '고르지 않은 요청 2건' in out, (doc['routes'], doc.get('ambiguous')))
        doc, out = ingest(m, line('/gw/brew/list') * 2, '--from', 'coffee-app')
        check('접속 로그: 부른 앱을 알면 그 앱이 부르는 서버의 것으로 맞춘다', [(r['id'].split(':')[0], r['n']) for r in doc['routes']] == [('coffee', 2)], doc['routes'])
        doc, out = ingest(m, line('/gw/brew/list') * 2, '--instance', 'tea.example')
        check('접속 로그: 받은 주소를 알면 그 서버의 것으로 맞춘다', [(r['id'].split(':')[0], r['n']) for r in doc['routes']] == [('tea', 2)], doc['routes'])
        doc, out = ingest(m, line('/gw/brew/list') * 2 + line('/gw/leaf/all'))
        check('접속 로그: 같은 기록의 다른 요청이 한 서버로만 갔으면 그 서버의 것으로 본다', {r['id'].split(':')[0]: r['n'] for r in doc['routes'] if 'brew' in r['route']} == {'tea': 2}, doc['routes'])


def impl():
    print('인터페이스: 부르는 곳에서 구현 클래스까지 잇는다')
    J = 'shop/src/main/java/shop/'
    iface = lambda n, *ms: f'package shop;\npublic interface {n} {{\n' + ''.join(f'    {x};\n' for x in ms) + '}\n'
    cls = lambda n, face, ann, *ms: f'package shop;\n{ann}\npublic class {n} implements {face} {{\n' + ''.join(f'    @Override public {x} {{ return null; }}\n' for x in ms) + '}\n'
    with tempfile.TemporaryDirectory() as tmp:
        files = {
            J + 'OrderService.java': iface('OrderService', 'String place(String id)', 'String place(String id, int count)'),
            J + 'OrderServiceImpl.java': cls('OrderServiceImpl', 'OrderService', '@Service', 'String place(String id)', 'String place(String id, int count)'),
            J + 'PayService.java': iface('PayService', 'String pay(String id)'),
            J + 'CardPay.java': cls('CardPay', 'PayService', '@Service("card")', 'String pay(String id)'),
            J + 'CashPay.java': cls('CashPay', 'PayService', '@Service("cash")', 'String pay(String id)'),
            J + 'MailSender.java': iface('MailSender', 'String mail(String to)'),
            J + 'FastMail.java': cls('FastMail', 'MailSender', '@Primary\n@Component', 'String mail(String to)'),
            J + 'SlowMail.java': cls('SlowMail', 'MailSender', '@Component', 'String mail(String to)'),
            J + 'StockRepo.java': iface('StockRepo', 'String stock(String id)'),
            J + 'DbStock.java': cls('DbStock', 'StockRepo', '', 'String stock(String id)'),
            J + 'FileStock.java': cls('FileStock', 'StockRepo', '', 'String stock(String id)'),
            'shop/src/main/resources/beans.xml': '<beans>\n<bean id="dbStock" class="shop.DbStock"/>\n<bean id="mainStock" class="shop.FileStock"/>\n<bean id="stockDesk" class="shop.StockDesk"><property name="repo" ref="mainStock"/></bean>\n</beans>\n',
            J + 'StockDesk.java': 'package shop;\npublic class StockDesk {\n    private StockRepo repo;\n    public void setRepo(StockRepo repo) { this.repo = repo; }\n    public String look() { return repo.stock("1"); }\n}\n',
            J + 'Counter.java': '''package shop;
@RestController
public class Counter {
    static final String CASH = "cash";
    @Autowired private OrderService orderService;
    @Autowired @Qualifier("card") private PayService payService;
    @Resource(name = "cash") private PayService second;
    @Autowired private PayService anyPay;
    @Autowired private MailSender mailSender;
    @Autowired private ApplicationContext ctx;
    private final PayService third;
    public Counter(@Qualifier(CASH) PayService p) { this.third = p; }
    @PostMapping("/orders/place") public String one() { return orderService.place("1"); }
    public String two() { return orderService.place("1", 2); }
    public String byQualifier() { return payService.pay("1"); }
    public String byResource() { return second.pay("1"); }
    public String byConstructor() { return third.pay("1"); }
    public String unknown() { return anyPay.pay("1"); }
    public String primary() { return mailSender.mail("a"); }
    public String made() { PayService p = new CashPay(); return p.pay("1"); }
    public String beanName() { PayService p = (PayService) ctx.getBean("card"); return p.pay("1"); }
    public String beanConst() { return ((PayService) ctx.getBean(CASH)).pay("1"); }
    public String beanType() { return ctx.getBean(OrderService.class).place("1"); }
    public String beanBoth() { MailSender m = ctx.getBean("slowMail", MailSender.class); return m.mail("a"); }
    public String beanDynamic(String kind) { PayService p = (PayService) ctx.getBean(kind + "Pay"); return p.pay("1"); }
}
''',
            'android/src/Repo.kt': '''package shop
interface CartRepo { fun load(id: String): String }
class LiveCart : CartRepo { override fun load(id: String): String { return id } }
class CartModel(private val repo: CartRepo) { fun open() { repo.load("1") } }
interface Clock { fun tick(): Long }
class RealClock : Clock { override fun tick(): Long { return 1 } }
class TestClock : Clock { override fun tick(): Long { return 0 } }
class Timer(@Named("RealClock") private val clock: Clock) { fun run() { clock.tick() } }
class Lost(private val clock: Clock) { fun run() { clock.tick() } }
class Picker(private val ctx: ApplicationContext) { fun run() { ctx.getBean<CartRepo>().load("1") } }
''',
            'ios/src/Cart.swift': '''protocol CartStore { func fetch(id: String) -> String }
final class LiveStore: CartStore { func fetch(id: String) -> String { return id } }
final class MemoryStore: CartStore { func fetch(id: String) -> String { return "" } }
final class CartScreen {
    let store: CartStore
    init(store: CartStore) { self.store = store }
    func open() { _ = store.fetch(id: "1") }
}
final class AppBuilder { func build() -> CartScreen { return CartScreen(store: LiveStore()) } }
final class Preview {
    let store: CartStore
    init(_ s: CartStore) { store = s }
    func show() { _ = store.fetch(id: "2") }
}
''',
        }
        m = Map(tmp, files, [('shop', 'java', 'src/main/java'), ('android', 'kotlin', 'src'), ('ios', 'swift', 'src')])
        impls = lambda c, u='Counter': {k: v for k, v in m.calls(u, c).items() if not k.startswith(('OrderService.', 'PayService.', 'MailSender.', 'StockRepo.', 'CartRepo.', 'Clock.', 'CartStore.'))}
        check('인터페이스: 구현이 하나면 그 구현으로 잇는다', impls('one') == {'OrderServiceImpl.place': False}, m.calls('Counter', 'one'))
        ou = next(i for i, u in enumerate(m.units) if u['name'] == 'OrderServiceImpl')
        two = [c for u in m.units if u['name'] == 'Counter' for x in u['m'] if x['n'] == 'two' for c in x['c'] if c[0] == ou]
        check('인터페이스: 이름이 같은 메서드가 여럿이면 인자 수가 맞는 것으로 잇는다', len(two) == 1 and 'int count' in m.units[ou]['m'][two[0][1]]['s'], two)
        check('인터페이스: 인터페이스로 가는 호출도 남는다', 'OrderService.place' in m.calls('Counter', 'one'))
        check('인터페이스: @Qualifier 로 가른다', impls('byQualifier') == {'CardPay.pay': False}, impls('byQualifier'))
        check('인터페이스: @Resource(name) 로 가른다', impls('byResource') == {'CashPay.pay': False}, impls('byResource'))
        check('인터페이스: 생성자 매개변수의 @Qualifier 와 상수 이름으로 가른다', impls('byConstructor') == {'CashPay.pay': False}, impls('byConstructor'))
        check('인터페이스: 가를 근거가 없으면 모두 후보로 표시한다', impls('unknown') == {'CardPay.pay': True, 'CashPay.pay': True}, impls('unknown'))
        check('인터페이스: @Primary 를 고른다', impls('primary') == {'FastMail.mail': False}, impls('primary'))
        check('인터페이스: 그 자리에서 만든 구현을 고른다', impls('made') == {'CashPay.pay': False}, impls('made'))
        check('인터페이스: XML 의 property ref 로 가른다', impls('look', 'StockDesk') == {'FileStock.stock': False}, impls('look', 'StockDesk'))
        check('getBean: 이름으로 꺼낸 빈', impls('beanName') == {'CardPay.pay': False}, impls('beanName'))
        check('getBean: 상수 이름과 캐스트로 바로 부르는 꼴', impls('beanConst') == {'CashPay.pay': False}, impls('beanConst'))
        check('getBean: 타입으로 꺼낸 빈', impls('beanType') == {'OrderServiceImpl.place': False}, impls('beanType'))
        check('getBean: 이름과 타입을 함께 준 꼴은 @Primary 보다 이름이 먼저다', impls('beanBoth') == {'SlowMail.mail': False}, impls('beanBoth'))
        check('getBean: 이름을 실행할 때 만들면 고르지 않고 후보로 둔다', impls('beanDynamic') == {'CardPay.pay': True, 'CashPay.pay': True}, impls('beanDynamic'))
        check('인터페이스(Kotlin): 하나뿐인 구현 · @Named · getBean<T>()', impls('open', 'CartModel') == {'LiveCart.load': False} and impls('run', 'Timer') == {'RealClock.tick': False} and impls('run', 'Picker') == {'LiveCart.load': False}, (impls('open', 'CartModel'), impls('run', 'Timer'), impls('run', 'Picker')))
        check('인터페이스(Kotlin): 가르지 못하면 후보', impls('run', 'Lost') == {'RealClock.tick': True, 'TestClock.tick': True}, impls('run', 'Lost'))
        check('인터페이스(Swift): 만드는 곳에서 넘긴 구현을 고르고, 모르면 후보', impls('open', 'CartScreen') == {'LiveStore.fetch': False} and impls('show', 'Preview') == {'LiveStore.fetch': True, 'MemoryStore.fetch': True}, (impls('open', 'CartScreen'), impls('show', 'Preview')))
        cu = next(i for i, u in enumerate(m.units) if u['name'] == 'Counter')
        g = {m.units[e['t']]['name']: e.get('guess', 0) for e in m.edges if e['s'] == cu and e['k'] == 'use'}
        check('인터페이스: 확실한 구현으로는 보통 선이 생긴다', g.get('OrderServiceImpl') == 0 and g.get('CashPay') == 0, g)


def proc():
    print('저장 프로시저: 테이블과 다른 DB 대상으로 잇고, SQL 의 별칭을 테이블로 읽지 않는다')
    J, R = 'shop/src/main/java/shop/', 'shop/src/main/resources/mapper/'
    st = {
        'callOne': '<select id="callOne" statementType="CALLABLE">{call USP_POT_LIST(#{id, mode=IN}, #{out, mode=OUT, jdbcType=VARCHAR})}</select>',
        'callRet': '<update id="callRet" statementType="CALLABLE">{ #{ret, mode=OUT, jdbcType=INTEGER} = call dbo.USP_POT_SAVE(#{id}) }</update>',
        'execTwo': '<select id="execTwo">EXEC @r = [dbo].[USP_POT_COUNT] @id = #{id}</select>',
        'pack': '<update id="pack" statementType="CALLABLE">BEGIN PKG_POT.CLOSE_DAY(#{day}); END;</update>',
        'dyn': '<update id="dyn" statementType="CALLABLE">{call ${name}(#{id})}</update>',
        'dynSql': '<select id="dynSql">EXEC sp_executesql #{sql}</select>',
        'tree': '<select id="tree">WITH A AS (SELECT ID FROM POT_NODE WHERE UP IS NULL UNION ALL SELECT N.ID FROM POT_NODE N JOIN A ON N.UP = A.ID) SELECT * FROM A</select>',
        'same': '<select id="same">WITH POT_LOG AS (SELECT * FROM POT_LOG WHERE DAY = #{day}) SELECT * FROM POT_LOG</select>',
        'alias': '<update id="alias">UPDATE P SET P.NAME = #{name} FROM POT_ITEM P JOIN POT_KIND K ON K.ID = P.KIND</update>',
        'temp': '<insert id="temp">CREATE TEMPORARY TABLE TMP_POT AS SELECT * FROM POT_ITEM; INSERT INTO POT_SUM SELECT * FROM TMP_POT</insert>',
        'func': '<select id="func">SELECT * FROM FN_POTS(#{id}) F JOIN SHOPDB.dbo.POT_KIND K ON K.ID = F.ID, #TMP T</select>',
        'hint': '<select id="hint">SELECT * FROM POT_ITEM (NOLOCK) WHERE ID = #{id}</select>',
        'gone': '<delete id="gone">DELETE P FROM POT_ITEM P WHERE P.ID = #{id}</delete>',
        'hint2': '<select id="hint2">SELECT * FROM POT_ITEM(NOLOCK) LEFT JOIN POT_KIND(FORCESEEK) ON 1=1 JOIN POT_SUM WITH (NOEXPAND) ON 1=1</select>',
        'union': '<select id="union">WITH POT_LOG AS (SELECT * FROM POT_ITEM UNION SELECT * FROM POT_LOG) SELECT * FROM POT_LOG</select>',
        'unionAll': '<select id="unionAll">WITH POT_LOG AS (SELECT * FROM POT_ITEM UNION ALL SELECT * FROM POT_LOG) SELECT * FROM POT_LOG</select>',
        'recur': '<select id="recur">WITH RECURSIVE B AS (SELECT ID FROM POT_NODE UNION SELECT N.ID FROM POT_NODE N JOIN B ON N.UP = B.ID) SELECT * FROM B</select>',
        'pack2': '<update id="pack2" statementType="CALLABLE">DECLARE V NUMBER; BEGIN PKG_POT.OPEN_DAY(#{day}); IF #{x} = 1 THEN PKG_POT.FILL(#{day}, NVL(#{n}, 0)); END IF; DBMS_OUTPUT.PUT_LINE(1); #{r, mode=OUT} := PKG_POT.COUNT_ALL(#{day}); COMMIT; END;</update>',
        'word': "<select id=\"word\">SELECT 'exec USP_NOT_THIS' AS T FROM POT_ITEM</select>",
    }
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {
            R + 'PotMapper.xml': '<mapper namespace="shop.PotMapper">\n' + '\n'.join(st.values()) + '\n</mapper>\n',
            J + 'PotMapper.java': 'package shop;\npublic interface PotMapper {\n' + ''.join(f'    Object {k}(Object p);\n' for k in st) + '    @Select("{call USP_POT_NOTE(#{id})}") @Options(statementType = StatementType.CALLABLE) Object noted(String id);\n}\n',
            J + 'PotDao.java': '''package shop;
public class PotDao {
    public void jdbc(Connection c) throws Exception { CallableStatement s = c.prepareCall("{? = call USP_POT_JDBC(?, ?)}"); }
    public void exec(JdbcTemplate t) { t.execute("EXEC USP_POT_EXEC"); }
    public void simple(DataSource d) { new SimpleJdbcCall(d).withProcedureName("USP_POT_SIMPLE").execute(); }
    public void text() { log.info("Call support for USP_POT_HELP"); show("exec summary is ready"); }
}
''',
            J + 'PotRepository.java': 'package shop;\npublic interface PotRepository {\n    @Procedure(procedureName = "USP_POT_JPA")\n    void close(String day);\n}\n',
            'node/src/pots.ts': "export async function closeDay(db) { return db.query('CALL usp_pot_node($1)', [1]); }\n",
        }, [('shop', 'java', 'src/main/java'), ('node', 'ts', 'src')])
        db = lambda k, u='PotMapper': m.db(u, k)
        check('프로시저: 매퍼의 {call …} (CALLABLE)', db('callOne') == {('proc', 'USP_POT_LIST', 'x')}, db('callOne'))
        check('프로시저: 돌려받는 값이 있는 꼴과 dbo 를 뗀 이름', db('callRet') == {('proc', 'USP_POT_SAVE', 'x')}, db('callRet'))
        check('프로시저: EXEC @r = [dbo].[이름]', db('execTwo') == {('proc', 'USP_POT_COUNT', 'x')}, db('execTwo'))
        check('프로시저: 오라클 블록은 패키지 이름을 남긴다', db('pack') == {('proc', 'PKG_POT.CLOSE_DAY', 'x')}, db('pack'))
        check('프로시저: 오라클 블록 안의 여러 프로시저를 모두 읽고, 내장 패키지와 함수는 뺀다', db('pack2') == {('proc', f'PKG_POT.{x}', 'x') for x in ('OPEN_DAY', 'FILL', 'COUNT_ALL')}, db('pack2'))
        check('프로시저: 이름을 실행할 때 붙이는 것 · sp_executesql 은 지어내지 않는다', not db('dyn') and not db('dynSql'), (db('dyn'), db('dynSql')))
        check('프로시저: 어노테이션 SQL', db('noted') == {('proc', 'USP_POT_NOTE', 'x')}, db('noted'))
        check('프로시저: prepareCall · execute · withProcedureName · @Procedure', [db(k, 'PotDao') for k in ('jdbc', 'exec', 'simple')] == [{('proc', f'USP_POT_{k}', 'x')} for k in ('JDBC', 'EXEC', 'SIMPLE')] and db('close', 'PotRepository') == {('proc', 'USP_POT_JPA', 'x')},
              [db(k, 'PotDao') for k in ('jdbc', 'exec', 'simple')] + [db('close', 'PotRepository')])
        check('프로시저: 안내 문구에 든 call · exec 는 프로시저가 아니다', not db('text', 'PotDao') and not db('word') - {('table', 'POT_ITEM', 'r')}, (db('text', 'PotDao'), db('word')))
        nu = [u for u in m.units if u['sys'] == 'node' and u['kind'] == 'proc']
        check('프로시저(TS): db.query 의 CALL', [u['name'] for u in nu] == ['usp_pot_node'], nu)
        check('프로시저: 선에 실행으로 표시하고 요약에 개수가 나온다', any(e['k'] == 'db' and e.get('ops') == 'x' for e in m.edges) and m.summary['procs'] == sum(u['kind'] == 'proc' for u in m.units) and '저장 프로시저' in m.out)
        names = {u['name'] for u in m.units if u['kind'] == 'table'}
        check('SQL 별칭: 자기를 다시 부르는 WITH 이름은 테이블이 아니다', db('tree') == {('table', 'POT_NODE', 'r')}, db('tree'))
        check('SQL 별칭: WITH 이름과 같은 실제 테이블은 남는다', db('same') == {('table', 'POT_LOG', 'r')}, db('same'))
        check('SQL 별칭: WITH 이름과 같은 실제 테이블을 UNION 뒤에서 읽어도 남는다. UNION ALL 이면 다른 문장이 테이블로 쓸 때만 남긴다', db('union') == db('unionAll') == {('table', 'POT_ITEM', 'r'), ('table', 'POT_LOG', 'r')} and db('recur') == {('table', 'POT_NODE', 'r')}, (db('union'), db('unionAll'), db('recur')))
        check('SQL 별칭: 괄호로 붙은 다른 힌트(FORCESEEK · NOEXPAND)도 테이블을 가리지 않는다', db('hint2') == {('table', x, 'r') for x in ('POT_ITEM', 'POT_KIND', 'POT_SUM')}, db('hint2'))
        check('SQL 별칭: UPDATE 별칭 … FROM 은 실제 테이블의 쓰기다', ('table', 'POT_ITEM', 'w') in db('alias') and 'P' not in names, db('alias'))
        check('SQL 별칭: DELETE 별칭 FROM', ('table', 'POT_ITEM', 'w') in db('gone'), db('gone'))
        check('SQL 별칭: 임시 테이블 · 테이블 함수 · #TMP 는 테이블이 아니다', db('temp') == {('table', 'POT_ITEM', 'r'), ('table', 'POT_SUM', 'w')} and db('func') == {('table', 'POT_KIND', 'r')}, (db('temp'), db('func')))
        check('SQL 별칭: DB.소유자.테이블 은 테이블 이름으로, 잠금 힌트는 무시한다', db('hint') == {('table', 'POT_ITEM', 'r')} and names == {'POT_NODE', 'POT_LOG', 'POT_ITEM', 'POT_KIND', 'POT_SUM'}, names)


def samedb():
    print('같은 테이블: 어느 DB 인지 견줘 다르면 잇지 않고 모르면 추정으로 표시한다')
    SECRET = 'swor' + 'dfish-77'
    word = 'pass' + 'word'

    def server(sid, conf, tables=('POT_ITEM',), extra=None):
        out = {f'{sid}/src/main/java/{sid}/ItemMapper.java': f'package {sid};\npublic interface ItemMapper {{\n' + ''.join(f'    Object q{i}();\n' for i, _ in enumerate(tables)) + '}\n',
               f'{sid}/src/main/resources/mapper/ItemMapper.xml': f'<mapper namespace="{sid}.ItemMapper">' + ''.join(f'<select id="q{i}">SELECT ID FROM {t}</select>' for i, t in enumerate(tables)) + '</mapper>'}
        for name, text in conf.items():
            out[f'{sid}/src/main/resources/{name}'] = text
        out.update({f'{sid}/{k}': v for k, v in (extra or {}).items()})
        return out
    yml = lambda url: f'spring:\n  datasource:\n    url: {url}\n    username: keeper\n    {word}: {SECRET}\n'
    J = 'java', 'src/main/java'

    def verdict(a, b, more=None, cfg=None):
        with tempfile.TemporaryDirectory() as tmp:
            m = Map(tmp, {**server('left', a), **server('right', b), **(more or {})}, [('left', *J, (cfg or {}).get('left', {})), ('right', *J, (cfg or {}).get('right', {}))])
            e = [e for e in m.edges if e['k'] == 'mirror' and e.get('how') == 'table']
            blob = m.raw + open(os.path.join(m.ws, 'atlas-manifest.json'), encoding='utf-8').read() + ''.join(open(os.path.join(d, f), encoding='utf-8').read() for d, _, fs in os.walk(os.path.join(m.ws, 'atlas-store')) for f in fs)
            leak.extend(w for w in (SECRET, 'db1.plants.example', 'db2.plants.example', 'potdb', 'keeper') if w in blob)
            return 'none' if not e else 'guess' if e[0].get('guess') else 'same'
    leak = []
    A, B = 'jdbc:mysql://db1.plants.example:3306/potdb?useSSL=false', 'jdbc:mariadb://db1.plants.example/potdb'
    other, far, copy = 'jdbc:mysql://db1.plants.example:3306/soildb', 'jdbc:mysql://db2.plants.example:3306/soildb', 'jdbc:mysql://db2.plants.example:3306/potdb'
    app = 'application.yml'
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        go = lambda *a, **k: ex.submit(verdict, *a, **k)
        same = go({app: yml(A)}, {'application.properties': f'spring.datasource.url={B}\n'})
        diff = go({app: yml(A)}, {app: yml(other)})
        diff2 = go({app: yml(A)}, {app: yml(far)})
        maybe = go({app: yml(A)}, {app: yml(copy)})
        env = go({app: yml(A)}, {app: yml('${DB_URL}')})
        none = go({app: yml(A)}, {})
        local = go({app: yml('jdbc:mysql://localhost:3306/potdb')}, {app: yml('jdbc:mysql://localhost:3306/potdb')})
        prod = go({'application-dev.yml': yml(A), 'application-prod.yml': yml(A)}, {'application-dev.yml': yml(A), 'application-prod.yml': yml(other)})
        docs = go({app: yml('jdbc:mysql://localhost/x') + '---\nspring:\n  config:\n    activate:\n      on-profile: prod\n  datasource:\n    url: ' + A + '\n'}, {'application-prod.yml': yml(A)})
        xml = go({'context.xml': f'<beans><bean id="ds" class="x.Pool"><property name="url" value="{other}"/></bean></beans>'}, {'jdbc.properties': f'jdbc.url={A}\n', 'context.xml': '<beans><bean id="ds" class="x.Pool"><property name="url" value="${jdbc.url}"/></bean></beans>'})
        two = {'src/main/java/left/PotDb.java': 'package left;\n@Configuration\n@MapperScan(basePackages = "left", sqlSessionFactoryRef = "potFactory")\npublic class PotDb {\n    @Bean @ConfigurationProperties(prefix = "app.pot") public DataSource pot() { return null; }\n}\n'}
        multi = f'app:\n  pot:\n    jdbc-url: {A}\n  soil:\n    jdbc-url: {far}\n'
        scan = go({app: multi}, {app: yml(far)}, more={'left/' + k: v for k, v in two.items()})
        open2 = go({app: multi}, {app: yml(far)})
        only = lambda prof, url: f'spring:\n  config:\n    activate:\n      on-profile: "{prof}"\n  datasource:\n    url: {url}\n'
        notprod = go({app: only('!prod', other)}, {app: yml(A)})
        notprod2 = go({app: only('!prod', far) + '---\n' + only('prod', A)}, {app: yml(A)})
        notlocal = go({app: only('!local', A)}, {app: yml(A)})
        regions = go({'application-prod-kr.yml': yml(A), 'application-prod-us.yml': yml(other)}, {'application-prod.yml': yml(A)})
        regions2 = go({'application-prod-kr.yml': yml(A), 'application-prod-us.yml': yml(B)}, {'application-prod.yml': yml(A)})
        schema = go({app: yml('jdbc:postgresql://db1.plants.example/potdb?currentSchema=pots')}, {app: yml('jdbc:postgresql://db1.plants.example/potdb')})
        said = go({app: yml('${DB_URL}')}, {}, cfg={'left': {'database': '화분'}, 'right': {'database': '화분'}})
        said2 = go({app: yml(A)}, {app: yml(A)}, cfg={'left': {'database': '화분'}, 'right': {'database': '흙'}})
    check('같은 테이블: 같은 서버의 같은 DB 로 확인되면 잇고 추정이 아니다 (yml · properties, 드라이버와 포트 표기가 달라도)', same.result() == 'same', same.result())
    check('같은 테이블: 서버가 같고 DB 가 다르면 잇지 않는다', diff.result() == 'none', diff.result())
    check('같은 테이블: 서버도 DB 도 다르면 잇지 않는다', diff2.result() == 'none', diff2.result())
    check('같은 테이블: DB 이름은 같고 서버가 다르면 추정으로 표시한다 (복제본일 수 있다)', maybe.result() == 'guess', maybe.result())
    check('같은 테이블: 주소가 환경 변수로 들어오거나 설정이 없으면 추정으로 표시한다', env.result() == 'guess' and none.result() == 'guess', (env.result(), none.result()))
    check('같은 테이블: localhost 끼리는 같은 DB 로 보지 않는다', local.result() == 'guess', local.result())
    check('같은 테이블: 운영 환경의 설정을 먼저 견준다', prod.result() == 'none' and docs.result() == 'same', (prod.result(), docs.result()))
    check('같은 테이블: "!prod" 는 운영 설정이 아니다. 운영 주소를 모르면 추정이다', notprod.result() == 'guess' and notprod2.result() == 'same' and notlocal.result() == 'same', (notprod.result(), notprod2.result(), notlocal.result()))
    check('같은 테이블: 운영 설정이 여럿이고(prod-kr · prod-us) 가리키는 DB 가 다르면 추정, 모두 같으면 같은 DB 다', regions.result() == 'guess' and regions2.result() == 'same', (regions.result(), regions2.result()))
    check('같은 테이블: 한쪽만 스키마를 적었으면 추정이다', schema.result() == 'guess', schema.result())
    check('같은 테이블: XML 데이터소스와 properties 의 값', xml.result() == 'none', xml.result())
    check('같은 테이블: 데이터소스가 여럿이면 @MapperScan 으로 짝짓고, 짝을 모르면 추정으로 표시한다', scan.result() == 'none' and open2.result() == 'guess', (scan.result(), open2.result()))
    check('같은 테이블: 설정에 적은 database 이름이 먼저다', said.result() == 'same' and said2.result() == 'none', (said.result(), said2.result()))
    check('같은 테이블: 접속 주소 · DB 이름 · 계정 · 비밀값은 지도 데이터와 캐시에 남지 않는다', not leak, leak)
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, {**server('left', {app: yml(A)}), **server('right', {app: yml(other)}), **server('third', {})}, [(s, *J) for s in ('left', 'right', 'third')])
        got = {(m.units[e['s']]['sys'], m.units[e['t']]['sys'], e.get('guess', 0)) for e in m.edges if e['k'] == 'mirror'}
        check('같은 테이블: 셋 이상이면 쌍마다 본다. 다른 것끼리는 잇지 않는다', ('left', 'right', 0) not in got and ('left', 'right', 1) not in got and got and all(g[2] == 1 for g in got), got)
        check('같은 테이블: 판정 개수가 요약에 나온다', m.summary['same_tables'] == dict(same=0, other=1, unknown=2) and '다른 DB 라 잇지 않음 1' in m.out, m.summary['same_tables'])


GROUPS = dict(nav=nav, wrap=wrap, alts=alts, doubt=doubt, grow=grow, host=host, logs=logs, impl=impl, proc=proc, samedb=samedb, table=table, navapi=navapi)

if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        GROUPS[sys.argv[2]]()
        raise SystemExit(1 if fails else 0)
    names = [n for n in sys.argv[1:] if n in GROUPS] or list(GROUPS)
    with concurrent.futures.ThreadPoolExecutor(max(2, min(4, (os.cpu_count() or 2) // 2))) as pool:       # 묶음끼리는 서로 쓰는 것이 없다: 나눠 동시에 돌린다
        runs = [(n, pool.submit(subprocess.run, [sys.executable, os.path.abspath(__file__), '--one', n], capture_output=True, text=True)) for n in names]
        bad = []
        for n, f in runs:
            r = f.result()
            print(r.stdout, end='')
            bad += [re.sub(r'  ← .*', '', x)[6:].strip() for x in r.stdout.splitlines() if x.startswith('  실패')]
            if r.returncode and not any(x.startswith('  실패') for x in r.stdout.splitlines()):
                print(r.stderr[-3000:])
                bad.append(f'{n} 묶음이 끝까지 돌지 못했습니다')
    print('\n' + (f'실패 {len(bad)}건: ' + ', '.join(bad) if bad else '모두 통과'))
    raise SystemExit(1 if bad else 0)

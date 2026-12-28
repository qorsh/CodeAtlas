#!/usr/bin/env python3
"""서비스 묶음 · 결과 코드 시험: 서비스 설정이 지도 데이터에 바르게 풀리고, HTTP 200 안의 실패를 설정대로만 세는지 본다.

  python3 tests/services_check.py            # 묶음들을 나눠 동시에 돌린다
  python3 tests/services_check.py codes      # 고른 묶음만 (group codes applog secret lines same lost live)

이름과 기록은 모두 지어낸 것이다(찻집 · 책방 · 함께 쓰는 허브). 화면에 어떻게 보이는지는 tests/ui-check.js 가 본다.
"""
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calls_check as base  # noqa: E402  (지도를 만드는 도구를 함께 쓴다)
from calls_check import Map, check, spring  # noqa: E402

FILES = {
    'tea-server/src/TeaController.java': spring('TeaController', 'GET /api/tea/list', 'POST /api/tea/order', 'GET /api/tea/stock'),
    'book-server/src/BookController.java': spring('BookController', 'GET /api/book/list', 'POST /api/book/lend'),
    'hub/src/tea/TeaPayController.java': spring('TeaPayController', 'POST /hub/tea/pay', pkg='tea'),
    'hub/src/book/BookPayController.java': spring('BookPayController', 'POST /hub/book/pay', pkg='book'),
    'hub/src/common/NoticeController.java': spring('NoticeController', 'GET /hub/notice', pkg='common'),
    'tea-app/src/a.ts': "export const l = () => fetch('/api/tea/list');\nexport const o = () => fetch('/api/tea/order', { method: 'POST' });\nexport const p = () => fetch('/hub/tea/pay', { method: 'POST' });\nexport const n = () => fetch('/hub/notice');\n",
    'book-app/src/a.ts': "export const l = () => fetch('/api/book/list');\nexport const p = () => fetch('/hub/book/pay', { method: 'POST' });\nexport const n = () => fetch('/hub/notice');\n",
}
SYSTEMS = [('tea-server', 'java', 'src'), ('book-server', 'java', 'src'), ('hub', 'java', 'src'), ('tea-app', 'ts', 'src'), ('book-app', 'ts', 'src')]
SERVICES = [dict(id='tea', name='찻집', systems=['tea-app', 'tea-server', dict(id='hub', paths=['/hub/tea/*'])]),
            dict(id='book', name='책방', systems=['book-app', 'book-server', dict(id='hub', modules=['book'])], color='#88AAFF')]


def fails_with(m, *args):
    r = subprocess.run([sys.executable, base.ATLAS, '--config', m.cfg, *args], capture_output=True, text=True)
    return r.returncode != 0 and 'Traceback' not in r.stderr and r.stderr.strip()


def group():
    print('서비스 묶음: 설정에 적은 대로만 묶는다')
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS)
        before = m.raw
        check('서비스 묶음: 설정이 없으면 지도 데이터에 아무것도 더하지 않는다', 'services' not in m.meta, m.meta.keys())
        m.doc['services'] = SERVICES
        m.sync()
        got = {s['id']: s for s in m.meta['services']}
        name = lambda s: {(m.units[o[0]]['name'], *[m.units[o[0]]['m'][k]['route'] for k in o[1:]]) for o in got[s].get('own', [])}
        check('서비스 묶음: 경로로 나눈 것은 그 API 만, 모듈로 나눈 것은 그 모듈의 유닛이다', name('tea') == {('TeaPayController', 'POST /hub/tea/pay')} and name('book') == {('BookPayController',)}, (name('tea'), name('book')))
        check('서비스 묶음: 함께 쓰는 서버는 두 서비스에 모두 들어 있고, 일부만 쓴다는 표시가 있다', all('hub' in got[s]['systems'] and got[s]['part'] == ['hub'] for s in got), got)
        check('서비스 묶음: 유닛과 선은 그대로다', before.split('\n', 2)[2] == m.raw.split('\n', 2)[2])
        m.doc['services'] = [dict(name='찻집', systems=['tea-app', 'nowhere', dict(id='hub', paths=['/none/*'])])]
        m.sync()
        check('서비스 묶음: 지도에 없는 시스템과 아무 데도 맞지 않는 꼴은 멈추지 않고 알린다', 'nowhere 이(가) 지도에 없습니다' in m.out and '/none/*' in m.out and m.meta['services'][0]['systems'] == ['tea-app', 'hub'], m.out[-800:])
        for bad, word in (([dict(systems=['hub'])], '이름(name)'), ([dict(name='x')], 'systems'), ('x', '목록'), ([dict(name='x', systems=['hub']), dict(name='x', systems=['hub'])], '두 번'), ([dict(name='x', systems=['hub'], color='red')], '#RRGGBB')):
            json.dump(dict(m.doc, services=bad), open(m.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
            err = fails_with(m, 'sync', '--no-fetch')
            check(f'서비스 묶음: 잘못 적으면 까닭을 말하고 멈춘다 ({word})', err and word in err, err)


def ingest(m, lines, results=None, *args, name='access.log'):
    m.doc.setdefault('runtime', {}).pop('results', None)
    if results is not None:
        m.doc['runtime']['results'] = results
    json.dump(m.doc, open(m.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
    p = os.path.join(m.ws, name)
    open(p, 'w', encoding='utf-8').write('\n'.join(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in lines) + '\n')
    m.out = m.run('ingest', p, *args)
    f = 'atlas-applog.json' if '--applog' in args else 'atlas-runtime.json'
    d = json.load(open(os.path.join(m.ws, f), encoding='utf-8'))
    m.text = json.dumps(d, ensure_ascii=False)
    return d


codes = lambda d, route: next((r['codes'] for r in d['routes'] if r['route'] == route), None)


def codes_():
    print('200 안의 실패: 설정에 적은 결과 코드로만 가른다')
    T = '/api/tea/order'
    row = lambda code=200, path=T, method='POST', **k: dict(time='2026-12-01T10:00:00+0900', method=method, path=path, status=code, **k)
    R = 'POST ' + T
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS, services=SERVICES)
        log = [row(resultCode='0000')] * 5 + [row(resultCode='E102')] * 3 + [row(500, resultCode='E999')] * 2 + [row(resultCode='W7')] + [row()]
        d = ingest(m, log)
        check('결과 코드: 설정이 없으면 칸이 있어도 세지 않는다', codes(d, R) == {'200': 10, '500': 2} and 'results' not in d and 'E102' not in m.text, d['routes'])
        d = ingest(m, log, dict(fields=['resultCode'], success=['0000'], failure=['E*']))
        check('결과 코드: 200 안의 실패를 HTTP 오류와 따로 센다', codes(d, R) == {'200': 5, '200!E102': 3, '200?*': 1, '200~': 1, '500': 2}, codes(d, R))
        check('결과 코드: 500 응답에 적힌 결과 코드는 다시 세지 않는다', d['routes'][0]['n'] == 12 and 'E999' not in m.text, m.text)
        check('결과 코드: 모르는 값과 값이 없는 요청은 정상으로도 오류로도 세지 않고 알린다', (d['results']['ok'], d['results']['fail'], d['results']['unknown'], d['results']['missing']) == (5, 3, 1, 1) and '모르는 값 1건' in m.out and 'W7' not in m.out + m.text and '비정상(400 이상 · 응답 없음) 5건' in m.out, m.out)
        tr = json.load(open(os.path.join(m.ws, 'atlas-trend.json'), encoding='utf-8'))
        check('결과 코드: 추이에도 종류가 따로 쌓인다', any(c['k'] == 'biz' and c['recent'][0] == 3 for c in tr['changes']) and any(c['k'] == 'srv' and c['recent'][0] == 2 for c in tr['changes']), tr['changes'])
        d = ingest(m, log, dict(fields=['resultCode'], success=['0000', 'W7']))
        check('결과 코드: 성공값만 적으면 나머지는 모르는 값이다(실패로 몰지 않는다)', codes(d, R) == {'200': 6, '200?*': 3, '200~': 1, '500': 2}, codes(d, R))
        d = ingest(m, log, dict(fields=['resultCode'], success=['0000', 'W7'], others='failure', show=['E*']))
        check('결과 코드: 성공값만 적고 나머지는 실패라고 적을 수 있다', codes(d, R) == {'200': 6, '200!E102': 3, '200~': 1, '500': 2}, codes(d, R))
        d = ingest(m, log, dict(fields=['resultCode'], failure=['E102'], others='success'))
        check('결과 코드: 실패값만 적고 나머지는 성공이라고 적을 수 있다', codes(d, R) == {'200': 6, '200!E102': 3, '200~': 1, '500': 2}, codes(d, R))
        two = [dict(systems=['tea-server'], fields=['resultCode'], success=['0000'], failure=['E1'], others='failure'), dict(paths=['/api/book/*'], fields=['head.rc'], success=[1], failure=[0])]
        d = ingest(m, [row(resultCode='0000'), row(resultCode='E1'), row(path='/api/book/list', method='GET', head=dict(rc=1)), row(path='/api/book/list', method='GET', head=dict(rc=0)), row(path='/hub/notice', method='GET', resultCode='E1')], two)
        check('결과 코드: 서비스마다 칸과 값이 다르면 규칙을 나눠 적는다. 숫자 값과 안쪽 칸도 읽고, 규칙 밖의 API 는 보지 않는다',
              codes(d, R) == {'200': 1, '200!E1': 1} and codes(d, 'GET /api/book/list') == {'200': 1, '200!0': 1} and codes(d, 'GET /hub/notice') == {'200': 1}, d['routes'])
        who, tel = 'kim.' + 'someone', '0101234' + '5678'
        body = json.dumps(dict(code='E5', user=who, phone=tel))
        d = ingest(m, [row(response_body=body), row(response_body=json.dumps(dict(code='OK', user=who)))], dict(fields=['code'], success=['OK'], failure=['E5']))
        check('결과 코드: 함께 적힌 응답 본문 안에서도 찾고, 본문의 다른 값은 남기지 않는다', codes(d, R) == {'200': 1, '200!E5': 1} and who not in m.text and tel not in m.text, codes(d, R))
        d = ingest(m, [row(user=f'user{i}') for i in range(3)], dict(fields=['user'], success=['0000']))
        check('결과 코드: 칸을 잘못 적으면 그 값을 남기지 않고, 칸을 확인하라고 알린다', codes(d, R) == {'200?*': 3} and 'user1' not in m.text and 'user1' not in m.out and '바르게 적었는지' in m.out, (d['routes'], m.out))
        d = ingest(m, [row(resultCode='0000')] + [row(resultCode=tel)], dict(fields=['resultCode'], success=['0000'], others='failure'))
        check('결과 코드: 코드처럼 생기지 않은 값(긴 숫자)은 실패로 세되 값은 적지 않는다', codes(d, R) == {'200': 1, '200!*': 1} and tel not in m.text, codes(d, R))
        d = ingest(m, ['time,method,path,status,ResultCode,count', f'2026-12-01T10:00:00+0900,POST,{T},200,0000,40', f'2026-12-01T10:00:00+0900,POST,{T},200,E102,7'], dict(fields=['resultcode'], success=['0000'], failure=['E*']), name='a.csv')
        check('결과 코드: 표(집계본)는 열 이름으로 찾고 건수대로 센다', codes(d, R) == {'200': 40, '200!E102': 7}, codes(d, R))
        d = ingest(m, [f'10.0.0.9 - - [01/Dec/2026:10:00:00 +0900] "POST {T} HTTP/1.1" 200 12 "-" "x" rc=0000', f'10.0.0.9 - - [01/Dec/2026:10:00:01 +0900] "POST {T} HTTP/1.1" 200 12 "-" "x" rc=E102'], dict(regex=r'rc=(?P<result>\w+)', failure=['E*'], success=['0000']))
        check('결과 코드: 글 한 줄이면 글자꼴로 찾는다', codes(d, R) == {'200': 1, '200!E102': 1}, codes(d, R))
        har = dict(log=dict(entries=[dict(startedDateTime='2026-12-01T10:00:00Z', time=5, request=dict(method='POST', url='https://x.example' + T, headers=[]), response=dict(status=200, content=dict(text=json.dumps(dict(result=dict(code='E9'))))))]))
        d = ingest(m, [json.dumps(har)], dict(fields=['result.code'], failure=['E9']), name='c.har')
        check('결과 코드: HAR 은 응답 본문에서 찾는다', codes(d, R) == {'200!E9': 1} and d['steps'][0]['code'] == '200!E9', d['routes'])
        p = os.path.join(m.ws, 'atlas-values.json')
        ingest(m, [row(resultCode='0000'), row(resultCode='E102')], dict(fields=['resultCode'], success=['0000'], failure=['E102']), '--values')
        check('결과 코드: --values 를 주면 200 안의 실패도 값을 남길 응답에 든다', [s['code'] for r in json.load(open(p, encoding='utf-8'))['routes'] for s in r['samples']] == ['200!E102'])
        for bad, word in ((dict(fields=['a']), '성공값'), (dict(success=['0']), '찾는 곳'), (dict(fields=['a'], success=['0'], failures=['E1']), 'failure 을(를) 적으려던'), (dict(fields=['a'], success=['0'], failure=['0']), '모두'), (dict(fields=['a'], success=['0'], others='x'), 'others'), (dict(regex='rc=(', success=['0']), '글자꼴'), (dict(regex='rc=x', success=['0']), 'result'), (dict(fields=['a'], success=['0'], systems=['no']), '시스템')):
            m.doc['runtime']['results'] = bad
            json.dump(m.doc, open(m.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
            err = fails_with(m, 'ingest', os.path.join(m.ws, 'access.log'))
            check(f'결과 코드: 잘못 적으면 까닭을 말하고 멈춘다 ({word})', err and word in err, err)


def applog():
    print('앱 로그의 결과 코드: 접속 로그에 더하지 않고 따로 둔다')
    T = '/api/tea/order'
    R = 'POST ' + T
    rx = dict(applog=r'(?P<method>[A-Z]+) (?P<path>/\S+) (?:st=(?P<status>\d+) )?rc=(?P<result>\w+)(?: id=(?P<id>\w+))?', success=['0000'], failure=['E*'])
    line = lambda rc, more='', head='': f'2026-12-01 10:00:00.000 INFO  [main] c.t.ApiFilter - POST {T} {head}rc={rc}{more}'
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS)
        d = ingest(m, [line('E1')], None, '--applog', name='app.log')
        check('앱 로그의 결과 코드: 설정이 없으면 읽지 않는다', 'results' not in d)
        d = ingest(m, [line('0000'), line('E1'), line('E1'), line('Z9'), '2026-12-01 10:00:01.000 ERROR [main] tea.TeaController - boom'], rx, '--applog', name='app.log')
        x = d['results']
        check('앱 로그의 결과 코드: API 마다 세고, 상태 코드를 모르면 모른다고 적는다', codes(x, R) == {'ok': 1, '!E1': 2, '?*': 1} and (x['ok'], x['fail'], x['unknown']) == (1, 2, 1) and d['levels']['ERROR'] == 1, x)
        check('앱 로그의 결과 코드: 접속 로그의 실측은 만들지도 고치지도 않는다', not os.path.exists(os.path.join(m.ws, 'atlas-runtime.json')) and '앱 로그의 결과 코드: 요청 4건 · 실패 2건' in m.out, m.out)
        d = ingest(m, [line('0000', ' id=a1'), line('E1', ' id=a1'), line('E1', ' id=a1'), line('E1', ' id=b2')], rx, '--applog', name='app.log')
        check('앱 로그의 결과 코드: 요청 번호가 같으면 여러 줄에 남아도 한 번만 세고, 실패가 있으면 실패다', codes(d['results'], R) == {'!E1': 2}, d['results'])
        d = ingest(m, [line('E1', head='st=200 '), line('E1', head='st=500 ')], rx, '--applog', name='app.log')
        check('앱 로그의 결과 코드: 상태 코드가 오류인 요청은 200 안의 실패가 아니다', codes(d['results'], R) == {'200!E1': 1, '500': 1}, d['results'])
        js = [dict(timestamp='2026-12-01T10:00:00Z', level='INFO', logger='tea.ApiFilter', method='doFilter', uri=T, resultCode='E1')]
        d = ingest(m, js, dict(fields=['resultCode'], success=['0000'], failure=['E*']), '--applog', name='app.log')
        check('앱 로그의 결과 코드: JSON 한 줄이면 경로와 결과 코드 칸으로 읽고, HTTP 메서드가 없어도 그 경로의 API 가 하나면 맞춘다', codes(d['results'], R) == {'!E1': 1}, d['results'])
        # 실시간: 따라 읽을 때도 같은 자리에 같은 꼴로 적힌다
        acc, app = os.path.join(m.ws, 'acc.live'), os.path.join(m.ws, 'app.live')
        rows = [json.dumps(dict(method='POST', path=T, status=200, resultCode=c)) for c in ('0000', 'E1', 'Q')]
        open(acc, 'w').write('\n'.join(rows) + '\n')
        open(app, 'w').write(line('E1') + '\n')
        m.doc['runtime'] = dict(results=dict(rx, fields=['resultCode']), live=[dict(name='접속', command=f'cat {acc}; sleep 30'), dict(name='앱', command=f'cat {app}; sleep 30', applog=True)])
        json.dump(m.doc, open(m.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
        for f in ('atlas-runtime.json', 'atlas-applog.json'):
            if os.path.exists(os.path.join(m.ws, f)):
                os.remove(os.path.join(m.ws, f))
        pr = subprocess.Popen([sys.executable, base.ATLAS, '--config', m.cfg, 'ingest', '--live', '--every', '0.5'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        a = b = None
        try:
            for _ in range(60):
                time.sleep(0.25)
                try:
                    a = codes(json.load(open(os.path.join(m.ws, 'atlas-runtime.json'), encoding='utf-8')), R)
                    b = codes(json.load(open(os.path.join(m.ws, 'atlas-applog.json'), encoding='utf-8')).get('results', dict(routes=[])), R)
                except (OSError, ValueError):
                    continue
                if a and b:
                    break
        finally:
            pr.terminate()
            pr.communicate(timeout=10)
        check('실시간: 접속 로그와 앱 로그의 결과 코드가 같은 꼴로 적힌다', a == {'200': 1, '200!E1': 1, '200?*': 1} and b == {'!E1': 1}, (a, b))


def every_file(m):
    """작업 공간과 반출본에 남은 글 전부(읽힌 로그와 설정은 빼고)."""
    site = os.path.join(m.ws, 'site')
    m.run('site', os.path.join(base.REPO, 'code-atlas.html'), site)
    out = [m.out]
    for top, _, names in os.walk(m.ws):
        out += [open(os.path.join(top, n), encoding='utf-8', errors='replace').read() for n in names if n.startswith('atlas') and n != 'atlas.config.json' or n.endswith('.html')]
    return '\n'.join(out)


def secret():
    print('결과 코드 칸에 든 토큰과 ID: 설정에 적은 값이 아니면 어디에도 남기지 않는다')
    T = '/api/tea/order'
    R = 'POST ' + T
    row = lambda rc: dict(time='2026-12-01T10:00:00+0900', method='POST', path=T, status=200, resultCode=rc)
    token, ids = 'sk-' + 'live-' + 'Ab12Cd34Ef', ['1234' + '56', 'kim.' + 'someone', 'AB' + '1234', 'EUN' + 'JI', 'E' + 'x9' * 8]
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS, services=SERVICES)
        for name, rule in (('모르는 값', dict(success=['0000'])), ('나머지는 실패', dict(success=['0000'], others='failure')), ('나머지는 성공', dict(failure=['X1'], others='success')), ('* 하나', dict(success=['0000'], failure=['*'])), ('E*', dict(success=['0000'], failure=['E*'], show=['*']))):
            rule = dict(rule, fields=['resultCode'], applog=r'path=(?P<path>\S+) rc=(?P<result>\S+)')
            for args, file in (((), 'access.log'), (('--applog',), 'app.log')):
                vals = ['0000', 'E102', token] + ids
                ingest(m, [row(v) if not args else f'2026-12-01 10:00:00.000 INFO  [main] tea.Filter - path={T} rc={v}' for v in vals], rule, *args, name=file)
                left = [v for v in [token] + ids if v in every_file(m)]
                check(f'토큰과 ID ({name} · {file}): 결과 파일 · 반출본 · 터미널에 남지 않는다', not left, left)
        d = ingest(m, [row('E102'), row('E' + token)], dict(fields=['resultCode'], success=['0000'], failure=['E*']))
        check('토큰과 ID: 꼴에 맞는 짧은 숫자 코드만 값을 적고, 같은 꼴에 걸린 토큰은 세기만 한다', codes(d, R) == {'200!E102': 1, '200!*': 1}, d['routes'])
        many = [f'E{1000 + i}' for i in range(40)]
        d = ingest(m, [row(v) for v in many], dict(fields=['resultCode'], success=['0000'], failure=['E*']))
        check('토큰과 ID: 꼴에 맞아도 가짓수가 많으면 값을 적지 않고 칸을 확인하라고 알린다', codes(d, R) == {'200!*': 40} and '바르게 적었는지' in m.out and not any(v in m.text for v in many), d['routes'])
        d = ingest(m, [row('W7'), row('w7')], dict(fields=['resultCode'], success=['0000'], failure=['W7']))
        check('결과 코드: 값의 대소문자를 가린다', codes(d, R) == {'200!W7': 1, '200?*': 1}, d['routes'])


def lines():
    print('결과 코드를 읽는 자리: 주소 속의 글자, 본문이 없는 응답')
    T = '/api/tea/order'
    R = 'POST ' + T
    ng = lambda path, tail, st=200, verb='POST', ref='-', ua='x': f'10.0.0.9 - - [01/Dec/2026:10:00:00 +0900] "{verb} {path} HTTP/1.1" {st} 12 "{ref}" "{ua}"{tail}'
    rule = dict(regex=r'rc=(?P<result>\w+)', success=['0000'], failure=['E*'])
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS)
        for name, line, want in (('주소의 쿼리', ng(T + '?rc=E1', ' rc=0000'), {'200': 1}), ('쿼리의 뒤쪽', ng(T + '?a=1,rc=E1&b=2', ' rc=0000'), {'200': 1}), ('앞 화면의 주소', ng(T, ' rc=0000', ref='https://x.example/a?rc=E1'), {'200': 1}),
                                 ('주소에만 있음', ng(T + '?rc=E1', ''), {'200~': 1}), ('주소는 성공, 끝은 실패', ng(T + '?rc=0000', ' rc=E5'), {'200!E5': 1}), ('부른 쪽이 적은 다른 글자', ng(T, ' rc=0000', ua='x rc=E1'), {'200~': 1})):
            d = ingest(m, [line], rule)
            check(f'주소 속의 값: 결과 코드로 읽지 않는다 ({name})', codes(d, R) == want, codes(d, R))
        d = ingest(m, [f'2026-12-01 10:00:00.000 INFO  [main] tea.Filter - path={T}?rc=E1 took=3 rc=0000'], dict(applog=r'path=(?P<path>/[^\s?]+).*?rc=(?P<result>\w+)', success=['0000'], failure=['E*']), '--applog', name='app.log')
        check('주소 속의 값: 앱 로그에서도 결과 코드로 읽지 않는다', codes(d['results'], R) == {'~': 1}, d['results']['routes'])
        d = ingest(m, [ng(T, '', st) for st in (204, 304, 302)] + [ng(T, ' rc=0000')], rule)
        check('본문이 없는 응답(204 · 304 · 302)은 결과 코드가 없다고 세지 않는다', codes(d, R) == {'200': 1, '204': 1, '302': 1, '304': 1} and d['results']['missing'] == 0, d['routes'])


def same():
    print('앱 로그의 요청 번호: 한 요청의 여러 줄 가운데 가장 무거운 것')
    T = '/api/tea/order'
    R = 'POST ' + T
    rx = dict(applog=r'id=(?P<id>\w+) (?P<method>[A-Z]+) (?P<path>/\S+)(?: st=(?P<status>\d+))? rc=(?P<result>\w+)', success=['0000'], failure=['E*'])
    line = lambda i, st, rc, at='10:00:00': f'2026-12-01 {at}.000 INFO  [main] tea.Filter - id={i} POST {T}' + (f' st={st}' if st else '') + f' rc={rc}'
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS)
        for name, rows, want in (('성공 뒤 500', [(200, '0000'), (500, 'E9')], {'500': 1}), ('500 뒤 성공', [(500, 'E9'), (200, '0000')], {'500': 1}), ('200 안의 실패 뒤 500', [(200, 'E1'), (503, '0000')], {'503': 1}), ('성공 뒤 404', [(200, '0000'), (404, '0000')], {'404': 1}),
                                 ('성공 뒤 모르는 값', [(200, '0000'), (200, 'Z')], {'200?*': 1}), ('모두 성공', [(200, '0000'), (200, '0000')], {'200': 1})):
            d = ingest(m, [line('a1', *x) for x in rows], rx, '--applog', name='app.log')
            check(f'같은 요청 번호: 무거운 줄을 그 요청의 것으로 본다 ({name})', codes(d['results'], R) == want and d['results']['total'] == 1, d['results'])
        d = ingest(m, [line('a1', 200, 'E1', '09:00:00'), line('b1', 200, '0000', '11:00:00')], rx, '--applog', name='app.log')['results']
        check('앱 로그의 결과 코드: 기록의 기간과 마지막 실패의 시각을 남긴다', d['span'][1] - d['span'][0] == 7200 and d['routes'][0]['bad_at'] == d['span'][0], d)
        # 따라 읽기: 첫 줄이 창을 벗어난 뒤에 같은 번호의 실패가 와도 센다
        json.dump(dict(m.doc, runtime=dict(results=rx, live=[dict(name='앱', applog=True, command=f"echo '{line('a1', 200, '0000')}'; sleep 3; echo '{line('a1', 200, 'E7')}'; sleep 30")])), open(m.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
        os.remove(os.path.join(m.ws, 'atlas-applog.json'))
        pr, got = subprocess.Popen([sys.executable, base.ATLAS, '--config', m.cfg, 'ingest', '--live', '--every', '0.3', '--window', '2'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), []
        try:
            for _ in range(120):
                time.sleep(0.1)
                try:
                    c = codes(json.load(open(os.path.join(m.ws, 'atlas-applog.json'), encoding='utf-8')).get('results', dict(routes=[])), R)
                except (OSError, ValueError):
                    continue
                if c and c not in got:
                    got.append(c)
                if {'200!E7': 1} in got:
                    break
        finally:
            pr.terminate()
            pr.communicate(timeout=10)
        check('같은 요청 번호: 실시간에서 첫 줄이 창을 벗어난 뒤의 실패도 센다', got == [{'200': 1}, {'200!E7': 1}], got)


def lost():
    print('지도의 API 와 맞추지 못한 비정상 요청: 종류와 함께 알리고, 근거가 있는 만큼만 임자를 좁힌다')
    row = lambda method, path, code, n=1, **k: [dict(time='2026-12-01T10:00:00+0900', method=method, path=path, status=code, **k)] * n
    with tempfile.TemporaryDirectory() as tmp:
        files = dict(FILES, **{'hub/src/common/PingController.java': spring('PingController', 'GET /ping', pkg='common'), 'book-server/src/PingController.java': spring('PingController', 'GET /ping')})
        m = Map(tmp, files, SYSTEMS, services=SERVICES)
        fine = row('GET', '/api/tea/list', 200, 30)
        d = ingest(m, fine)
        check('맞추지 못한 요청: 비정상이 없으면 아무것도 더하지 않는다', 'lost' not in d and 'ug' not in m.text, d)
        d = ingest(m, fine + row('GET', '/wp-login', 200, 3))
        check('맞추지 못한 요청: 지도에 없는 주소라도 정상 응답이면 적지 않는다', 'lost' not in d, d)
        one = lambda *rows: next(iter(ingest(m, fine + list(rows))['lost']['rows']))
        x = one(*row('POST', '/api/tea/unknown', 500, 30))
        check('맞추지 못한 요청: 앞 경로가 한 서버의 것이면 그 서버와 서비스를 적는다', (x['codes'], x.get('sys'), x.get('svc')) == ({'500': 30}, ['tea-server'], ['tea']), x)
        check('맞추지 못한 요청: 터미널에 종류와 건수가 나온다', '맞추지 못한 비정상 요청 30건 (서버 오류 30건)' in m.out and 'POST /api/tea/* 500×30' in m.out, m.out)
        x = one(*row('PUT', '/api/book/lend', 502, 4))
        check('맞추지 못한 요청: 메서드만 다른 것도 적는다', (x['codes'], x['svc']) == ({'502': 4}, ['book']), x)
        x = one(*row('GET', '/ping', 500, 2))
        check('맞추지 못한 요청: 두 서버에 똑같이 맞으면 두 서버를 모두 적는다', x.get('same') and x['sys'] == ['book-server', 'hub'] and x['svc'] == ['book', 'tea'], x)
        x = one(*row('GET', '/hub/tea/none', 500, 2))
        check('맞추지 못한 요청: 함께 쓰는 서버면 설정의 경로로 서비스를 가린다', x['svc'] == ['tea'], x)
        x = one(*row('GET', '/elsewhere/x', 503, 2))
        check('맞추지 못한 요청: 근거가 없으면 임자를 적지 않는다', 'sys' not in x and 'svc' not in x, x)
        x = one(*row('GET', '/elsewhere/x', 0, 2, client='book-app'))
        check('맞추지 못한 요청: 부른 앱이 기록에 있으면 적는다(응답 없음도 센다)', x.get('by') == 'book-app' and x['codes'] == {'0': 2}, x)
        d = ingest(m, fine + [z for i in range(30) for z in row('GET', f'/scan{"x" * i}', 404)] + row('GET', '/api/tea/none', 500, 5))['lost']
        check('맞추지 못한 요청: 가짓수가 많아도 건수는 모두 남고 5xx 가 먼저다', (d['n'], d['hard'], sum(r['n'] for r in d['rows'])) == (35, 5, 35) and d['rows'][0]['codes'] == {'500': 5} and len(d['rows']) <= 14, d)
        # 주소의 마디에 든 토큰 · 이름 · 메일 · 전화: 지도에 있는 앞 경로까지만 내보낸다
        bad = ['sk-' + 'live-' + 'Ab12Cd34Ef', 'kim.' + 'someone', 'kim' + '@' + 'mail.example', '010-' + '1234-' + '5678', '홍' + '길동', 'AB' + '12']
        rows = [r for i, b in enumerate(bad) for code in (500, 404, 200) for r in row('GET', f'/zz/{b}/x', code) + row('GET', f'/api/tea/{b}?tok={b}', code) + row(b, f'/api/tea/{b}/list', code) + row('GET', f'/hub/tea/pay/{b}', code)]
        har = lambda rows: [json.dumps(dict(log=dict(entries=[dict(startedDateTime='2026-12-01T10:00:00Z', time=5, request=dict(method=r['method'], url='https://x.example' + r['path'], headers=[]), response=dict(status=r['status'], content=dict(text='{}'))) for r in rows])))]
        site = os.path.join(m.ws, 'site')
        for name, text in (('b.log', fine + rows), ('b.har', har(fine[:2] + rows))):
            d = ingest(m, text, name=name)
            m.run('site', os.path.join(base.REPO, 'code-atlas.html'), site)
            away = m.out + ''.join(open(os.path.join(site, f), encoding='utf-8').read() for f in os.listdir(site))
            left = [b for b in bad if b in away or b in json.dumps(d['lost'], ensure_ascii=False)]
            check(f'맞추지 못한 요청: 주소 속의 토큰과 이름이 터미널 · 반출본에 나가지 않는다 ({name})', not left and 'GET /*/*/*' in away and 'GET /api/tea/*' in away, left)
        x = dict(runtime=dict(results=dict(applog=r'(?P<method>[A-Z]+) (?P<path>/\S+) st=(?P<status>\d+) rc=(?P<result>\w+)', success=['0000'])))
        ingest(m, [f'2026-12-01 10:00:00.000 INFO  [main] tea.Filter - GET /zz/{b} st=500 rc=0000' for b in bad], x['runtime']['results'], '--applog', name='b2.log')
        away = m.out + open(os.path.join(m.ws, 'atlas-applog.json'), encoding='utf-8').read()
        m.run('site', os.path.join(base.REPO, 'code-atlas.html'), site)
        away += m.out + open(os.path.join(site, 'atlas-applog.json'), encoding='utf-8').read()
        check('맞추지 못한 요청: 앱 로그에서 온 주소는 결과 파일에서부터 가린다', 'GET /*/*' in away and not any(b in away for b in bad), away[:600])
        os.remove(os.path.join(m.ws, 'atlas-applog.json'))
        # 시스템을 정해 둔 규칙: 어느 서버의 요청인지 모르면 쓸 수 있는지도 모른다
        rc = lambda v, path='/elsewhere/x': row('GET', path, 200, 9, resultCode=v)
        R = dict(systems=['tea-server'], fields=['resultCode'], success=['0000'], failure=['E1'])
        for name, rows, rule, want in (('실패 값', rc('E1'), R, {'200?E1': 9}), ('모르는 값', rc('Z'), R, {'200?*': 9}), ('성공 값', rc('0000'), R, None), ('앞 경로가 규칙의 서버', rc('E1', '/api/tea/none'), R, {'200!E1': 9}), ('앞 경로가 다른 서버', rc('E1', '/api/book/none'), R, {'200?E1': 9}),
                                       ('규칙이 여럿이고 뒤의 것에만 실패', rc('E1'), [dict(R, failure=[], success=['E1', '0000']), dict(R, systems=['book-server'])], {'200?E1': 9}), ('나머지는 실패', rc('Q'), dict(R, others='failure'), {'200?*': 9})):
            d = ingest(m, row('GET', '/api/tea/list', 200, 3, resultCode='0000') + rows, rule)
            got = d['lost']['rows'][0]['codes'] if 'lost' in d else None
            check(f'시스템을 정해 둔 규칙: 서버를 모르는 요청을 말없이 버리지 않는다 ({name})', got == want and (want is None or '맞추지 못한' in m.out), (got, m.out))
        d = ingest(m, [z for h, n in (('h1', 2), ('h2', 4)) for z in row('GET', '/api/tea/list', 200, 3, host=h) + row('GET', '/elsewhere/x', 500, n, host=h)] + row('GET', '/elsewhere/x', 500, 1))['lost']
        check('맞추지 못한 요청: 받은 주소를 알면 주소별로 나눠 적고, 터미널에는 한데 적는다', {r.get('at'): r['n'] for r in d['rows']} == {'h1': 2, 'h2': 4, None: 1} and 'GET /*/* 500×7' in m.out, (d, m.out))
        ua = row('GET', '/hub/notice', 500, 4, user_agent='okhttp/4.9') + row('GET', '/hub/notice', 500, 2, client='book-app')
        m.doc['systems'][3]['sub'] = 'Android'
        m.sync()
        x = next(r for r in ingest(m, ua)['routes'] if r['route'] == 'GET /hub/notice')
        check('부른 앱: User-Agent 로 어림한 것은 기록에 적힌 것과 구별해 적는다', x['by'] == {'book-app': {'500': 2}, 'tea-app': {'500': 4}} and x['ug'] == {'tea-app': {'500': 4}}, x)
        m.doc.pop('services')
        m.sync()
        check('부른 앱: 서비스 설정이 없으면 결과 파일에 아무것도 더하지 않는다', '"ug"' not in json.dumps(ingest(m, ua)))


def live():
    print('실시간의 원본: 명령마다 이어져 있는지와 어느 서버의 기록인지 적는다')
    with tempfile.TemporaryDirectory() as tmp:
        m = Map(tmp, FILES, SYSTEMS, services=SERVICES)
        one = lambda path: json.dumps(dict(method='GET', path=path, status=200))
        for n, p in (('a', '/api/tea/list'), ('b', '/api/book/list')):
            open(os.path.join(m.ws, n), 'w').write(one(p) + '\n')
        m.doc['runtime'] = dict(live=[dict(name='찻집 기록', command=f"cat {os.path.join(m.ws, 'a')}"), dict(name='책방 기록', command=f"cat {os.path.join(m.ws, 'b')}; sleep 60"), dict(name='못 붙는 기록', command='sleep 0.2; exit 255')])
        json.dump(m.doc, open(m.cfg, 'w', encoding='utf-8'), ensure_ascii=False)
        pr, seen = subprocess.Popen([sys.executable, base.ATLAS, '--config', m.cfg, 'ingest', '--live', '--every', '0.2'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), []
        try:
            end = time.time() + 30
            while time.time() < end and len(seen) < 25:
                time.sleep(0.2)
                try:
                    d = json.load(open(os.path.join(m.ws, 'atlas-runtime.json'), encoding='utf-8'))
                except (OSError, ValueError):
                    continue
                s = {x['name']: x for x in d['live']['sources']}
                if s['찻집 기록'].get('sys') and s['책방 기록'].get('sys') and (seen or s['못 붙는 기록']['state'] == 'retry'):
                    seen.append(s)
        finally:
            pr.terminate()
            pr.communicate(timeout=10)
        check('실시간의 원본: 끝난 명령은 다시 잇는 중, 이어진 명령은 받는 중이다', seen and sum(s['찻집 기록']['state'] == 'retry' for s in seen) > len(seen) * 0.6 and all(s['책방 기록']['state'] == 'up' for s in seen), [(s['찻집 기록']['state'], s['책방 기록']['state']) for s in seen])
        check('실시간의 원본: 줄을 받지 못한 채 되풀이해 끝나면 이어졌다고 하지 않는다', seen and all(s['못 붙는 기록']['state'] == 'retry' and 'sys' not in s['못 붙는 기록'] for s in seen), [s['못 붙는 기록'] for s in seen][:4])
        check('실시간의 원본: 그 기록에 나온 서버를 적는다', seen and seen[-1]['찻집 기록']['sys'] == ['tea-server'] and seen[-1]['책방 기록']['sys'] == ['book-server'], seen[-1:])


GROUPS = dict(live=live, group=group, codes=codes_, applog=applog, secret=secret, lines=lines, same=same, lost=lost)

if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        GROUPS[sys.argv[2]]()
        raise SystemExit(1 if base.fails else 0)
    names = [n for n in sys.argv[1:] if n in GROUPS] or list(GROUPS)
    bad = []
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for n, r in zip(names, pool.map(lambda n: subprocess.run([sys.executable, os.path.abspath(__file__), '--one', n], capture_output=True, text=True), names)):
            print(r.stdout, end='')
            bad += [re.sub(r'  ← .*', '', x)[6:].strip() for x in r.stdout.splitlines() if x.startswith('  실패')]
            if r.returncode and not any(x.startswith('  실패') for x in r.stdout.splitlines()):
                print(r.stderr[-3000:])
                bad.append(f'{n} 묶음이 끝까지 돌지 못했습니다')
    print('\n' + (f'실패 {len(bad)}건: ' + ', '.join(bad) if bad else '모두 통과'))
    raise SystemExit(1 if bad else 0)

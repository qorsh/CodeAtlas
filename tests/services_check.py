#!/usr/bin/env python3
"""서비스 묶음 · 결과 코드 시험: 서비스 설정이 지도 데이터에 바르게 풀리고, HTTP 200 안의 실패를 설정대로만 세는지 본다.

  python3 tests/services_check.py            # 묶음들을 나눠 동시에 돌린다
  python3 tests/services_check.py codes      # 고른 묶음만 (group codes applog)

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
        check('결과 코드: 200 안의 실패를 HTTP 오류와 따로 센다', codes(d, R) == {'200': 5, '200!E102': 3, '200?W7': 1, '200~': 1, '500': 2}, codes(d, R))
        check('결과 코드: 500 응답에 적힌 결과 코드는 다시 세지 않는다', d['routes'][0]['n'] == 12 and 'E999' not in m.text, m.text)
        check('결과 코드: 모르는 값과 값이 없는 요청은 정상으로도 오류로도 세지 않고 알린다', (d['results']['ok'], d['results']['fail'], d['results']['unknown'], d['results']['missing']) == (5, 3, 1, 1) and '모르는 값 1건' in m.out and 'W7' in m.out and '비정상(400 이상 · 응답 없음) 5건' in m.out, m.out)
        tr = json.load(open(os.path.join(m.ws, 'atlas-trend.json'), encoding='utf-8'))
        check('결과 코드: 추이에도 종류가 따로 쌓인다', any(c['k'] == 'biz' and c['recent'][0] == 3 for c in tr['changes']) and any(c['k'] == 'srv' and c['recent'][0] == 2 for c in tr['changes']), tr['changes'])
        d = ingest(m, log, dict(fields=['resultCode'], success=['0000', 'W7']))
        check('결과 코드: 성공값만 적으면 나머지는 모르는 값이다(실패로 몰지 않는다)', codes(d, R) == {'200': 6, '200?E102': 3, '200~': 1, '500': 2}, codes(d, R))
        d = ingest(m, log, dict(fields=['resultCode'], success=['0000', 'W7'], others='failure'))
        check('결과 코드: 성공값만 적고 나머지는 실패라고 적을 수 있다', codes(d, R) == {'200': 6, '200!E102': 3, '200~': 1, '500': 2}, codes(d, R))
        d = ingest(m, log, dict(fields=['resultCode'], failure=['E102'], others='success'))
        check('결과 코드: 실패값만 적고 나머지는 성공이라고 적을 수 있다', codes(d, R) == {'200': 6, '200!E102': 3, '200~': 1, '500': 2}, codes(d, R))
        two = [dict(systems=['tea-server'], fields=['resultCode'], success=['0000'], others='failure'), dict(paths=['/api/book/*'], fields=['head.rc'], success=[1], others='failure')]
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
        d = ingest(m, ['time,method,path,status,ResultCode,count', f'2026-12-01T10:00:00+0900,POST,{T},200,0000,40', f'2026-12-01T10:00:00+0900,POST,{T},200,E102,7'], dict(fields=['resultcode'], success=['0000'], others='failure'), name='a.csv')
        check('결과 코드: 표(집계본)는 열 이름으로 찾고 건수대로 센다', codes(d, R) == {'200': 40, '200!E102': 7}, codes(d, R))
        d = ingest(m, [f'10.0.0.9 - - [01/Dec/2026:10:00:00 +0900] "POST {T} HTTP/1.1" 200 12 "-" "x" rc=0000', f'10.0.0.9 - - [01/Dec/2026:10:00:01 +0900] "POST {T} HTTP/1.1" 200 12 "-" "x" rc=E102'], dict(regex=r'rc=(?P<result>\w+)', failure=['E*'], success=['0000']))
        check('결과 코드: 글 한 줄이면 글자꼴로 찾는다', codes(d, R) == {'200': 1, '200!E102': 1}, codes(d, R))
        har = dict(log=dict(entries=[dict(startedDateTime='2026-12-01T10:00:00Z', time=5, request=dict(method='POST', url='https://x.example' + T, headers=[]), response=dict(status=200, content=dict(text=json.dumps(dict(result=dict(code='E9'))))))]))
        d = ingest(m, [json.dumps(har)], dict(fields=['result.code'], failure=['E9']), name='c.har')
        check('결과 코드: HAR 은 응답 본문에서 찾는다', codes(d, R) == {'200!E9': 1} and d['steps'][0]['code'] == '200!E9', d['routes'])
        p = os.path.join(m.ws, 'atlas-values.json')
        ingest(m, [row(resultCode='0000'), row(resultCode='E102')], dict(fields=['resultCode'], success=['0000'], failure=['E102']), '--values')
        check('결과 코드: --values 를 주면 200 안의 실패도 값을 남길 응답에 든다', [s['code'] for r in json.load(open(p, encoding='utf-8'))['routes'] for s in r['samples']] == ['200!E102'])
        for bad, word in ((dict(fields=['a']), '성공값'), (dict(success=['0']), '찾는 곳'), (dict(fields=['a'], success=['0'], failure=['0']), '모두'), (dict(fields=['a'], success=['0'], others='x'), 'others'), (dict(regex='rc=(', success=['0']), '글자꼴'), (dict(regex='rc=x', success=['0']), 'result'), (dict(fields=['a'], success=['0'], systems=['no']), '시스템')):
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
        check('앱 로그의 결과 코드: API 마다 세고, 상태 코드를 모르면 모른다고 적는다', codes(x, R) == {'ok': 1, '!E1': 2, '?Z9': 1} and (x['ok'], x['fail'], x['unknown']) == (1, 2, 1) and d['levels']['ERROR'] == 1, x)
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
        check('실시간: 접속 로그와 앱 로그의 결과 코드가 같은 꼴로 적힌다', a == {'200': 1, '200!E1': 1, '200?Q': 1} and b == {'!E1': 1}, (a, b))


GROUPS = dict(group=group, codes=codes_, applog=applog)

if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        GROUPS[sys.argv[2]]()
        raise SystemExit(1 if base.fails else 0)
    names = [n for n in sys.argv[1:] if n in GROUPS] or list(GROUPS)
    bad = []
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for n, r in zip(names, pool.map(lambda n: subprocess.run([sys.executable, os.path.abspath(__file__), '--one', n], capture_output=True, text=True), names)):
            print(r.stdout, end='')
            bad += [re.sub(r'  ← .*', '', x)[6:].strip() for x in r.stdout.splitlines() if x.startswith('  실패')]
            if r.returncode and not any(x.startswith('  실패') for x in r.stdout.splitlines()):
                print(r.stderr[-3000:])
                bad.append(f'{n} 묶음이 끝까지 돌지 못했습니다')
    print('\n' + (f'실패 {len(bad)}건: ' + ', '.join(bad) if bad else '모두 통과'))
    raise SystemExit(1 if bad else 0)

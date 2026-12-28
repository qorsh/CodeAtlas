#!/usr/bin/env python3
"""로컬 서버의 설정용 주소(/api/…)를 본다: 토큰·Host 확인, 폴더 추가, 레거시 등록, 부르는 서버 지정, 배치 저장, 다시 분석.

  python3 tests/server_check.py

임시 작업 공간에 시험용 프로젝트를 넣고 서버를 이 프로세스 안에서 띄워 요청을 보낸다. 화면은 띄우지 않는다.
"""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('atlas_main', os.path.join(REPO, 'atlas', 'atlas.py'))
atlas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(atlas)
fails = []


def check(name, ok, detail=''):
    print(('  통과  ' if ok else '  실패  ') + name + (f'  ← {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


def put(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write(text)


print('모바일 앱 이름')
with tempfile.TemporaryDirectory() as top:
    # iOS: 표시 이름이 프로젝트 설정에 있다
    put(os.path.join(top, 'a', 'MyShop.xcodeproj', 'project.pbxproj'), 'INFOPLIST_KEY_CFBundleDisplayName = "마이숍";\n')
    put(os.path.join(top, 'a', 'MyShop', 'App.swift'), 'struct App {}\n')
    # iOS: 표시 이름이 다른 값을 가리키면 프로젝트 이름을 쓴다
    put(os.path.join(top, 'b', 'Rider.xcodeproj', 'project.pbxproj'), 'INFOPLIST_KEY_CFBundleDisplayName = "$(PRODUCT_NAME)";\n')
    put(os.path.join(top, 'b', 'Rider', 'App.swift'), 'struct App {}\n')
    # Android: strings.xml 의 app_name
    put(os.path.join(top, 'c', 'build.gradle.kts'))
    put(os.path.join(top, 'c', 'settings.gradle.kts'), 'rootProject.name = "shop-android"\n')
    put(os.path.join(top, 'c', 'app', 'src', 'main', 'AndroidManifest.xml'), '<manifest/>')
    put(os.path.join(top, 'c', 'app', 'src', 'main', 'kotlin', 'shop', 'Main.kt'), 'class Main\n')
    put(os.path.join(top, 'c', 'app', 'src', 'main', 'res', 'values', 'strings.xml'), '<resources><string name="app_name">마이숍</string></resources>')
    # Android: app_name 이 없으면 프로젝트 이름
    put(os.path.join(top, 'd', 'build.gradle'))
    put(os.path.join(top, 'd', 'settings.gradle'), "rootProject.name = 'Courier'\n")
    put(os.path.join(top, 'd', 'app', 'src', 'main', 'AndroidManifest.xml'), '<manifest/>')
    put(os.path.join(top, 'd', 'app', 'src', 'main', 'java', 'x', 'Main.kt'), 'class Main\n')
    names = {k: [y['name'] for y in atlas.detect(os.path.join(top, k), k)] for k in 'abcd'}
    check('iOS: 화면에 보이는 이름 + 플랫폼', names['a'] == ['마이숍 iOS'], names['a'])
    check('iOS: 표시 이름이 변수면 프로젝트 이름', names['b'] == ['Rider iOS'], names['b'])
    check('Android: app_name + 플랫폼', names['c'] == ['마이숍 Android'], names['c'])
    check('Android: app_name 이 없으면 프로젝트 이름', names['d'] == ['Courier Android'], names['d'])
    old = dict(_path=os.path.join(top, 'cfg.json'), _dir=top, sources=[dict(name='a', path=os.path.join(top, 'a')), dict(name='c', path=os.path.join(top, 'c'))],
               systems=[dict(id='ios', name='iOS 앱', source='a', roots=['MyShop']), dict(id='android', name='Android 앱', source='c', roots=['app/src/main/kotlin']),
                        dict(id='a-ios', name='내가 고친 이름', source='a', roots=['MyShop'])])
    check('예전 이름으로 등록된 것은 앱 이름으로 바뀌고, 사람이 고친 이름은 그대로', [x[2] for x in atlas.upgrade_names(old)] == ['마이숍 iOS', '마이숍 Android'] and old['systems'][2]['name'] == '내가 고친 이름', old['systems'])

print('로컬 서버')
with tempfile.TemporaryDirectory() as ws:
    cfg_path = os.path.join(ws, 'atlas.config.json')
    json.dump(dict(name='server-check', out='.', store='atlas-store', api_hosts=[], sources=[], systems=[], link={}), open(cfg_path, 'w', encoding='utf-8'))
    os.makedirs(os.path.join(ws, 'site'))
    open(os.path.join(ws, 'site', 'index.html'), 'w').write('<!doctype html><title>t</title>')
    httpd, url = atlas.make_server(atlas.load_config(cfg_path))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def req(path, body=None, token=None, host=None):
        r = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(), method='GET' if body is None else 'POST')
        r.add_header('Content-Type', 'application/json')
        if token:
            r.add_header('X-Atlas-Token', token)
        if host:
            r.add_header('Host', host)
        try:
            with urllib.request.urlopen(r, timeout=20) as f:
                return f.status, json.loads(f.read() or b'{}')
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'{}')

    code, st = req('api/state')
    token = st.get('token', '')
    check('상태를 내주고 토큰이 들어 있다', code == 200 and len(token) > 16)
    check('토큰 없이 보낸 요청은 막는다', req('api/ls', {})[0] == 403)
    check('틀린 토큰은 막는다', req('api/ls', {}, token='x' * 24)[0] == 403)
    check('다른 Host 로 온 요청은 막는다 (DNS 리바인딩)', req('api/state', host='evil.example')[0] == 403 and req('api/ls', {}, token=token, host='evil.example:80')[0] == 403)
    post = lambda name, body=None: req('api/' + name, body or {}, token=token)

    code, ls = post('ls', dict(path=os.path.join(REPO, 'fixtures')))
    check('폴더 목록: 이름만 내준다', code == 200 and ls['dirs'] == ['backoffice', 'booking', 'library', 'shop'] and 'files' not in ls, ls)
    check('폴더 목록: 하위 폴더로 들어간다', post('ls', dict(path=os.path.join(REPO, 'fixtures'), child='shop'))[1].get('path', '').endswith('fixtures/shop'))
    check('없는 폴더는 이유를 알려 준다', post('ls', dict(path='/no/such/folder'))[0] == 400)

    code, pre = post('add', dict(path=os.path.join(REPO, 'fixtures', 'booking'), dry_run=True))
    check('미리보기: 시스템을 알아보고 설정은 그대로 둔다', code == 200 and [y['id'] for y in pre['systems']] == ['booking-server', 'booking-web', 'booking_app'] and not atlas.load_config(cfg_path)['sources'], pre)
    for name in ('shop', 'booking', 'backoffice'):
        code, out = post('add', dict(path=os.path.join(REPO, 'fixtures', name)))
        check(f'폴더 추가: {name}', code == 200 and out.get('added'), out)
    ls = post('ls', dict(path=os.path.join(REPO, 'fixtures')))[1]
    check('폴더 목록: 이미 추가한 폴더를 표시한다', ls.get('added') == ['backoffice', 'booking', 'shop'] and post('ls', dict(path=os.path.join(REPO, 'fixtures', 'shop')))[1].get('here') == 'shop', ls)
    check('폴더 목록: 윗폴더로 간다', post('ls', dict(path=os.path.join(REPO, 'fixtures', 'shop'), parent=True))[1].get('path', '').endswith('fixtures'))
    code, out = post('add', dict(path=os.path.join(REPO, 'fixtures', 'shop')))
    check('같은 폴더를 두 번 넣으면 막는다', code == 400 and '이미 추가된' in out.get('error', ''), out)

    code, out = post('external', dict(name='레거시 ERP', hosts='erp.legacy.example'))
    check('레거시 등록', code == 200 and out.get('id') == 'erp', out)
    code, out = post('external', dict(name='옛 회원 시스템', paths='/members/**'))
    check('레거시: 한글뿐인 이름이면 id 를 만들어 준다', code == 200 and out.get('id') == 'legacy' and post('external', dict(remove='legacy'))[0] == 200, out)
    check('레거시: 아무 단서도 없으면 막는다', post('external', dict(name='빈 것'))[0] == 400)
    check('레거시: 읽을 수 없는 정규식은 막는다', post('external', dict(name='x', clients='(['))[0] == 400)
    check('부르는 서버 지정', post('link', dict(**{'from': 'backoffice'}, to='booking-server', mode='calls'))[0] == 200
          and atlas.load_config(cfg_path)['link']['calls'] == {'backoffice': ['booking-server']})
    check('없는 시스템은 막는다', post('link', dict(**{'from': 'nope'}, to='booking-server', mode='calls'))[0] == 400)
    check('서버 주소 저장', post('system', dict(id='payment-service', hosts='payment-service, pay.example.com'))[0] == 200
          and next(y for y in atlas.load_config(cfg_path)['systems'] if y['id'] == 'payment-service')['hosts'] == ['payment-service', 'pay.example.com'])
    check('시스템 이름 고치기', post('system', dict(id='mobile', name='쇼핑 앱'))[0] == 200 and next(y for y in atlas.load_config(cfg_path)['systems'] if y['id'] == 'mobile')['name'] == '쇼핑 앱')
    check('배치 저장: 작업 공간 메모에 적힌다', post('layout', dict(positions={'web': [100, -200]}))[1].get('saved') == 1
          and json.load(open(os.path.join(ws, 'atlas-notes.json'), encoding='utf-8'))['positions'] == {'web': [100.0, -200.0]})
    check('배치 지우기', post('layout', dict(positions={}))[1].get('saved') == 0 and 'positions' not in json.load(open(os.path.join(ws, 'atlas-notes.json'), encoding='utf-8')))

    check('다시 분석을 시작한다', post('sync')[1].get('started') is True)
    check('실행 중에는 또 시작하지 않는다', post('sync')[0] == 400 or not post('job')[1]['running'])
    for _ in range(200):
        job = post('job')[1]
        if not job['running']:
            break
        time.sleep(0.1)
    check('분석이 끝난다', job['rc'] == 0, job['log'][-6:])
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    meta, units = recs[0], [r for r in recs if r['rt'] == 'unit']
    http = {(units[e['s']]['sys'], units[e['t']]['sys']) for e in recs if e['rt'] == 'edge' and e['k'] == 'http'}
    check('결과: 레거시가 지도에 있고 관리자 화면이 예약 서버로 이어진다', any(s.get('ext') for s in meta['systems']) and ('backoffice', 'booking-server') in http and not meta.get('pending'), sorted(http))
    st = req('api/state')[1]
    check('상태에 요약과 레거시 호출 수가 나온다', st['summary'].get('external', {}).get('erp', {}).get('calls') == 4 and len(st['sources']) == 3, st.get('summary'))

    # 읽지 못한 꼴을 규칙으로 만들기
    more = os.path.join(ws, 'more')
    put(os.path.join(more, 'push-api', 'pom.xml'), '<project/>')
    put(os.path.join(more, 'push-api', 'src', 'main', 'java', 'demo', 'PushHandlers.java'),
        'package demo;\n\npublic class PushHandlers {\n' + ''.join(f'    @Endpoint("/push/{n}")\n    public String {n}() {{ return ""; }}\n\n' for n in ('list', 'send', 'read')) + '}\n')
    put(os.path.join(more, 'push-web', 'package.json'), '{"name": "push-web", "dependencies": {"react": "18.3.1"}}')
    put(os.path.join(more, 'push-web', 'src', 'api.ts'), "export const a = () => fetch('/push/list');\nexport const b = () => fetch('/push/send');\nexport const c = () => fetch('/push/read');\n")
    for name in ('push-api', 'push-web'):
        post('add', dict(path=os.path.join(more, name)))

    def resync():
        post('sync')
        for _ in range(300):
            if not post('job')[1]['running']:
                break
            time.sleep(0.1)
        recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
        us = [r for r in recs if r['rt'] == 'unit']
        return {(us[e['s']]['sys'], us[e['t']]['sys']) for e in recs if e['rt'] == 'edge' and e['k'] == 'http'}

    http = resync()
    st = req('api/state')[1]
    auto = [a for a in st['summary'].get('auto', []) if a['sys'] == 'push-api']
    check('자가 수리: 맞아떨어지는 꼴은 스스로 읽어 잇는다', len(auto) == 1 and auto[0]['name'] == 'Endpoint' and auto[0]['role'] == 'provide' and ('push-web', 'push-api') in http, (st['summary'].get('auto'), sorted(http)))
    check('스스로 읽은 꼴을 끈다', post('auto', dict(id=auto[0]['id'], act='off'))[0] == 200 and req('api/state')[1]['link']['auto_off'] == [auto[0]['id']] and post('auto', dict(id='x', act='off'))[0] == 400)
    http = resync()
    st = req('api/state')[1]
    un = [x for x in st['summary'].get('unread', []) if x['sys'] == 'push-api']
    check('끄면 읽지 못한 꼴로 상태에 나온다', len(un) == 1 and un[0]['kind'] == 'ann' and un[0]['name'] == 'Endpoint' and ('push-web', 'push-api') not in http, st['summary'].get('unread'))
    check('틀린 요청으로는 규칙을 만들지 않는다', post('rule', dict(sys='nope', kind='ann', name='Endpoint', role='provide'))[0] == 400 and post('rule', dict(sys='push-api', kind='ann', name='a b', role='provide'))[0] == 400)
    code, out = post('rule', dict(sys='push-api', kind='ann', name='Endpoint', argi=0, role='provide'))
    made = req('api/state')[1]['custom']
    check('꼴을 골라 규칙을 만든다 (작업 공간의 rules/custom.json)', code == 200 and len(made) == 1 and made[0]['name'] == 'Endpoint' and made[0]['role'] == 'provide' and os.path.exists(os.path.join(ws, 'rules', 'custom.json')), (out, made))
    http = resync()
    st = req('api/state')[1]
    check('다시 분석하면 그 꼴이 API 로 읽혀 이어지고, 읽지 못한 꼴에서 빠진다', ('push-web', 'push-api') in http and not [x for x in st['summary'].get('unread', []) if x['sys'] == 'push-api'], (sorted(http), st['summary'].get('unread')))
    check('만든 규칙을 지운다', post('rule', dict(remove=made[0]['id']))[0] == 200 and not req('api/state')[1]['custom'] and not os.path.exists(os.path.join(ws, 'rules', 'custom.json')))
    post('remove', dict(source='push-api'))
    post('remove', dict(source='push-web'))

    code, out = post('remove', dict(source='backoffice'))
    c = atlas.load_config(cfg_path)
    check('소스 빼기: 설정에서만 빠지고 딸린 연결 지정도 정리된다', code == 200 and out['removed'] == ['backoffice'] and 'backoffice' not in c['link'].get('calls', {})
          and os.path.isdir(os.path.join(REPO, 'fixtures', 'backoffice')), (out, c['link']))
    check('레거시 빼기', post('external', dict(remove='erp'))[0] == 200 and not atlas.load_config(cfg_path)['external'])

    print('서버 구성: 웹서버 · WAS · 주소 묶기')
    conf = lambda: atlas.load_config(cfg_path)
    code, out = post('infra', dict(kind='web', name='앞단 웹서버', product='Nginx', to=['order-service'], path='shop',
                                   instances=[dict(env='운영', host='https://M.Shop.Example/api'), dict(env='개발', host='dev-m.shop.example:8443', note='사내망'), dict(host='')]))
    web_id = out.get('id')
    n = conf()['infra'][0]
    check('웹서버 등록: 붙여 넣은 주소를 정리해 담고 환경·메모를 함께 둔다', code == 200 and n['kind'] == 'web' and n['hosts'] == ['m.shop.example', 'dev-m.shop.example:8443']
          and n['host_info'] == {'m.shop.example': {'env': '운영'}, 'dev-m.shop.example:8443': {'env': '개발', 'note': '사내망'}} and n['path'] == ['/shop'] and n['to'] == ['order-service'], (out, n))
    check('종류가 틀리거나 이름이 없으면 받지 않는다', post('infra', dict(kind='x', name='a'))[0] == 400 and post('infra', dict(kind='web', name=''))[0] == 400 and len(conf()['infra']) == 1)
    check('주소로 읽을 수 없는 글자는 받지 않는다', post('infra', dict(kind='web', name='나쁜 주소', instances=[dict(host='a b<c>')]))[0] == 400 and len(conf()['infra']) == 1)
    code, out = post('infra', dict(kind='was', name='주문 WAS', product='Tomcat', instances=[dict(host='10.0.0.5:8080', note='1호기'), dict(host='10.0.0.6:8080', note='2호기')], to=[web_id, 'no-such-id']))
    was_id = out.get('id')
    check('WAS 등록: 없는 id 는 뒤에 있는 것에서 버린다', code == 200 and was_id and was_id != web_id and conf()['infra'][1]['to'] == [web_id], (out, conf()['infra']))
    code, out = post('infra', dict(id=web_id, kind='web', name='앞단 웹서버', to=[was_id]))
    check('돌고 도는 구성은 받지 않고 그대로 둔다', code == 400 and '돌아옵니다' in out.get('error', '') and conf()['infra'][0]['to'] == ['order-service'], (out, conf()['infra'][0]))
    post('infra', dict(id=was_id, kind='was', name='주문 WAS', product='Tomcat', instances=[dict(host='10.0.0.5:8080', note='1호기'), dict(host='10.0.0.6:8080', note='2호기')], to=['order-service']))
    code, out = post('infra', dict(id=web_id, kind='web', name='앞단 웹서버', product='Nginx', to=[was_id], path='/shop',
                                   instances=[dict(env='운영', host='m.shop.example'), dict(env='개발', host='dev-m.shop.example:8443', note='사내망')]))
    st = req('api/state')[1]
    check('고치기: 웹서버 → WAS → 서버로 잇고, 상태에 서버 구성이 나온다', code == 200 and [x['id'] for x in st['infra']] == [web_id, was_id] and st['infra'][0]['to'] == [was_id] and st['infra_kinds'].get('was') == 'WAS', st.get('infra'))

    code, a1 = post('group', dict(hosts=['pay-a.legacy.example'], name='정산 시스템'))
    code2, a2 = post('group', dict(hosts='pay-b.legacy.example', name='정산 개발'))
    check('주소 묶기: 새 서버(레거시)로 등록한다', code == 200 and code2 == 200 and a1['id'] != a2['id'] and [x['name'] for x in conf()['external']] == ['정산 시스템', '정산 개발'], (a1, a2))
    post('link', {'from': 'web', 'to': a2['id'], 'mode': 'calls'})
    code, out = post('group', dict(instances=[dict(host='pay-b.legacy.example', env='개발'), dict(host='PAY-A.legacy.example', env='운영')], to=a1['id']))
    c = conf()
    check('주소 묶기: 인스턴스를 한 서버로 묶으면 주소가 옮겨 가고, 비게 된 레거시는 합쳐진다', code == 200 and out['merged'] == [a2['id']] and len(c['external']) == 1
          and c['external'][0]['hosts'] == ['pay-a.legacy.example', 'pay-b.legacy.example'] and c['external'][0]['host_info'] == {'pay-a.legacy.example': {'env': '운영'}, 'pay-b.legacy.example': {'env': '개발'}}, (out, c['external']))
    check('합쳐진 레거시를 가리키던 설정은 묶인 서버로 바뀐다', c['link'].get('calls', {}).get('web') == [a1['id']], c['link'])
    code, out = post('group', dict(hosts=['m.shop.example', 'api.shop.example'], to='order-service', env='운영'))
    c = conf()
    osv = [y for y in c['systems'] if y['id'] == 'order-service'][0]
    check('주소 묶기: 지도 안 서버로 묶으면 다른 곳(웹서버)에 있던 주소는 옮겨 온다', code == 200 and out['moved'] == 1 and osv['hosts'] == ['m.shop.example', 'api.shop.example']
          and c['infra'][0]['hosts'] == ['dev-m.shop.example:8443'] and 'm.shop.example' not in c['infra'][0].get('host_info', {}), (out, osv, c['infra'][0]))
    check('주소 묶기: 고른 주소가 없거나 대상이 틀리면 받지 않는다', post('group', dict(hosts=[], to='order-service'))[0] == 400 and post('group', dict(hosts=['x.example'], to='no-such'))[0] == 400
          and post('group', dict(hosts=['x.example']))[0] == 400)
    code, out = post('system', dict(id='order-service', name='주문 서버', instances=[dict(host='api.shop.example', env='운영', note='L4 뒤')]))
    osv = [y for y in conf()['systems'] if y['id'] == 'order-service'][0]
    check('시스템 주소를 인스턴스 줄로 고친다 (환경·메모 포함)', code == 200 and osv['hosts'] == ['api.shop.example'] and osv['host_info'] == {'api.shop.example': {'env': '운영', 'note': 'L4 뒤'}}, osv)
    post('system', dict(id='order-service', name='주문 서버', hosts=''))
    post('infra', dict(id=web_id, kind='web', name='앞단 웹서버', product='Nginx', to=[was_id], path='/shop', instances=[dict(env='운영', host='api.shop.example'), dict(env='개발', host='dev-m.shop.example:8443')]))
    http = resync()
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    meta = recs[0]
    check('다시 분석하면 웹서버 · WAS 가 지도에 오르고, 들어가는 길이 기록된다', [s['id'] for s in meta['systems'] if s.get('infra')] == [web_id, was_id] and [web_id, was_id, 'order-service'] in meta.get('chains', [])
          and any(v[1] == 'order-service' and v[2] == [web_id, was_id] for v in meta.get('via', [])), (meta.get('chains'), meta.get('via')))
    code, out = post('infra', dict(remove=was_id))
    check('WAS 를 빼면 그것을 가리키던 웹서버의 설정도 정리된다', code == 200 and [x['id'] for x in conf()['infra']] == [web_id] and not conf()['infra'][0].get('to'), conf()['infra'])
    post('external', dict(remove=a1['id']))
    check('레거시를 빼면 그것을 가리키던 설정도 정리된다', not conf().get('external') and 'web' not in conf()['link'].get('calls', {}), conf()['link'])
    post('infra', dict(remove=web_id))

    print('AI 연결')
    import http.server
    import importlib.util
    import stat
    os.environ.pop('ATLAS_AI_KEY', None)
    seen = []

    class Mock(http.server.BaseHTTPRequestHandler):
        """사내 엔드포인트 흉내. /v1/chat/completions (OpenAI 호환) 와 /v1/messages (Claude 형식, 스트리밍) 를 받는다."""

        def log_message(self, *a):
            pass

        def send(self, code, body, kind='application/json'):
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            seen.append(dict(path=self.path, bearer=self.headers.get('Authorization'), apikey=self.headers.get('api-key'), body=body))
            model = body.get('model')
            if model == 'deny':
                return self.send(401, json.dumps(dict(error=dict(message='bad key'))).encode())
            if self.path.endswith('/messages'):
                if 'thinking' in body and model == 'plain-only':
                    return self.send(400, json.dumps(dict(type='error', error=dict(type='invalid_request_error', message='thinking: Extra inputs are not permitted'))).encode())
                ev = [dict(type='message_start', message=dict(id='msg_1', type='message', role='assistant', model=model, content=[], stop_reason=None, stop_sequence=None, usage=dict(input_tokens=9, output_tokens=0))),
                      dict(type='content_block_start', index=0, content_block=dict(type='text', text='')),
                      dict(type='content_block_delta', index=0, delta=dict(type='text_delta', text='{"units":')), dict(type='content_block_delta', index=0, delta=dict(type='text_delta', text='[1,2]}')),
                      dict(type='content_block_stop', index=0), dict(type='message_delta', delta=dict(stop_reason='refusal' if model == 'filter' else 'end_turn', stop_sequence=None), usage=dict(output_tokens=4)),
                      dict(type='message_stop')]
                return self.send(200, ''.join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev).encode(), 'text/event-stream')
            if model == 'filter':
                return self.send(200, json.dumps(dict(choices=[dict(message=dict(content=''), finish_reason='content_filter')])).encode())
            self.send(200, json.dumps(dict(model=model, choices=[dict(message=dict(role='assistant', content='{"units":[1,2]}'), finish_reason='stop')], usage=dict(prompt_tokens=5, completion_tokens=3))).encode())

    mock = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Mock)
    threading.Thread(target=mock.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{mock.server_address[1]}'
    st = req('api/state')[1]
    check('처음에는 꺼져 있고, 요청을 보내면 설정하라고 알린다', st['ai']['provider'] == '' and not st['ai']['on'] and post('ai', dict(prompt='hi'))[0] == 409 and post('ai', dict(prompt='hi'))[1].get('code') == 'off', st.get('ai'))
    check('모르는 방식·틀린 주소는 받지 않는다', post('ai-config', dict(provider='nope'))[0] == 400 and post('ai-config', dict(provider='openai', base_url='ftp://x'))[0] == 400)
    code, out = post('ai-config', dict(provider='openai', base_url=base + '/v1', model='house-large', quick_model='house-small', key='test-key-abc'))
    st = req('api/state')[1]
    check('사내 엔드포인트 설정: 켜지고, 키는 있다는 것만 알려 준다', code == 200 and out['ai']['on'] and st['ai']['has_key'] and st['ai']['key_from'] == 'file' and 'test-key-abc' not in json.dumps(st) + json.dumps(out), out)
    ai_file = os.path.join(ws, 'atlas-ai.json')
    check('키는 작업 공간 파일에만, 이 사용자만 읽게 둔다', json.load(open(ai_file))['key'] == 'test-key-abc' and (os.name == 'nt' or stat.S_IMODE(os.stat(ai_file).st_mode) == 0o600), oct(os.stat(ai_file).st_mode))
    try:
        urllib.request.urlopen(url + 'atlas-ai.json', timeout=10)
        leaked = True
    except urllib.error.HTTPError as e:
        leaked = e.code != 404
    check('키가 든 설정 파일은 화면 쪽 주소로 내주지 않는다', not leaked)
    code, out = post('ai', dict(prompt='구조 정보와 문의', tier='quick'))
    check('요청을 엔드포인트로 넘기고 답을 돌려준다 (빠른 모델, Bearer 키)', code == 200 and out['text'] == '{"units":[1,2]}' and seen[-1]['path'] == '/v1/chat/completions' and seen[-1]['bearer'] == 'Bearer test-key-abc'
          and seen[-1]['body']['model'] == 'house-small' and seen[-1]['body']['messages'] == [dict(role='user', content='구조 정보와 문의')], (out, seen[-1:]))
    post('ai', dict(prompt='x'))
    check('기본 요청은 기본 모델로 간다', seen[-1]['body']['model'] == 'house-large', seen[-1])
    post('ai-config', dict(auth='api-key'))
    post('ai', dict(prompt='x'))
    check('키를 api-key 헤더로 보내게 바꿀 수 있다', seen[-1]['apikey'] == 'test-key-abc' and not seen[-1]['bearer'], seen[-1])
    code, out = post('ai-test')
    check('연결 시험', code == 200 and out.get('ok') and out.get('model') == 'house-small', out)
    post('ai-config', dict(model='deny'))
    code, out = post('ai', dict(prompt='x'))
    check('키가 틀리면 그렇게 알린다', code == 401 and out.get('code') == 'auth', (code, out))
    post('ai-config', dict(model='filter'))
    code, out = post('ai', dict(prompt='x'))
    check('거절된 답은 거절로 알린다', code == 422 and out.get('code') == 'refused', (code, out))
    check('빈 요청은 보내지 않는다', post('ai', dict(prompt='  '))[0] == 400 and seen[-1]['body']['model'] == 'filter')
    check('토큰 없이는 AI 요청을 받지 않는다', req('api/ai', dict(prompt='x'))[0] == 403)
    post('ai-config', dict(model='house-large', enabled=False))
    n_before = len(seen)
    check('끄면 요청을 보내지 않는다', post('ai', dict(prompt='x'))[1].get('code') == 'off' and len(seen) == n_before and not req('api/state')[1]['ai']['on'])
    post('ai-config', dict(enabled=True, clear_key=True))
    post('ai', dict(prompt='x'))
    check('키를 지우면 키 없이 보낸다', not req('api/state')[1]['ai']['has_key'] and 'key' not in json.load(open(ai_file)) and not seen[-1]['bearer'] and not seen[-1]['apikey'], seen[-1])
    if importlib.util.find_spec('anthropic'):
        post('ai-config', dict(provider='claude', base_url=base, model='claude-opus-5-5', quick_model='', key='test-key-abc'))
        code, out = post('ai', dict(prompt='구조 정보와 문의'))
        b = seen[-1]['body']
        check('Claude 형식(공식 SDK): 스트리밍으로 받고 생각 깊이를 정해 보낸다', code == 200 and out['text'] == '{"units":[1,2]}' and seen[-1]['path'] == '/v1/messages' and b.get('stream') is True
              and b.get('thinking') == {'type': 'adaptive'} and b.get('output_config') == {'effort': 'medium'} and b['max_tokens'] == 64000, (code, out, b))
        post('ai', dict(prompt='x', tier='quick'))
        check('Claude 형식: 빠른 요청은 생각을 얕게', seen[-1]['body'].get('output_config') == {'effort': 'low'}, seen[-1]['body'])
        post('ai-config', dict(model='plain-only'))
        n_before = len(seen)
        code, out = post('ai', dict(prompt='x'))
        check('Claude 형식: 선택 항목을 거절하는 게이트웨이에는 빼고 다시 보낸다', code == 200 and len(seen) == n_before + 2 and 'thinking' not in seen[-1]['body'], (code, out, len(seen) - n_before))
        post('ai-config', dict(model='filter'))
        check('Claude 형식: 거절(refusal)로 끝난 답은 쓰지 않는다', post('ai', dict(prompt='x'))[1].get('code') == 'refused')
    else:
        code, out = post('ai-config', dict(provider='claude', base_url='', model=''))
        code2, out2 = post('ai', dict(prompt='x'))
        check('Claude 방식인데 SDK 가 없으면 설치 방법을 알린다', code == 200 and not out['ai']['on'] and 'requirements-ai.txt' in out['ai']['why'] and code2 == 409 and out2.get('code') == 'no_sdk', (out, out2))
        print('  (anthropic 패키지가 없어 Claude 형식 요청 시험은 건너뜀)')
    print('기록 올리기: 화면에서 고른 파일 읽기')
    import glob
    import urllib.parse

    def upload(name, data, frm='', inst='', tok=None, length=None):
        r = urllib.request.Request(url + 'api/ingest-file', data=data, method='POST')
        for k, v in (('Content-Type', 'application/octet-stream'), ('X-Atlas-Token', token if tok is None else tok), ('X-Atlas-Name', urllib.parse.quote(name)),
                     ('X-Atlas-From', urllib.parse.quote(frm)), ('X-Atlas-Instance', urllib.parse.quote(inst))):
            r.add_header(k, v)
        if length:
            r.add_header('Content-Length', str(length))
        try:
            with urllib.request.urlopen(r, timeout=20) as f:
                return f.status, json.loads(f.read() or b'{}')
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'{}')

    def finished():
        for _ in range(200):
            j = post('job')[1]
            if not j['running']:
                return j
            time.sleep(0.1)
        return j

    rtp = os.path.join(ws, 'atlas-runtime.json')
    code, out = upload('앱 캡처 (1).har', open(os.path.join(REPO, 'fixtures', 'shop', 'logs', 'capture-mobile.har'), 'rb').read(), frm='mobile')
    job = finished()
    rt = json.load(open(rtp, encoding='utf-8')) if os.path.exists(rtp) else {}
    check('고른 파일의 내용을 받아 읽는다 (한글 · 공백이 든 이름도)', code == 200 and out.get('started') is True and job['rc'] == 0 and rt.get('matched') == 6 and rt.get('source') == '앱 캡처 (1).har', (code, out, job['log'][-4:]))
    check('보낸 쪽을 함께 알려 주면 그 시스템의 것으로 적는다', rt.get('callers') == {'mobile': 6}, rt.get('callers'))
    check('받은 파일은 읽고 나서 지운다 (캡처에는 헤더와 본문의 값이 들어 있다)', not glob.glob(os.path.join(ws, 'atlas-store', 'upload-*')) and 'capture-secret' not in open(rtp, encoding='utf-8').read())
    code, out = upload('was1.log', b'10.0.0.9 - - [01/Dec/2026:10:00:00 +0900] "POST /api/orders/7/cancel HTTP/1.1" 500 120 "-" "-"\n', inst='was-1.shop.example')
    job = finished()
    check('받은 주소를 함께 알려 주면 그 인스턴스의 것으로 적는다', code == 200 and job['rc'] == 0 and json.load(open(rtp, encoding='utf-8')).get('instances') == {'was-1.shop.example': 1}, (code, out, job['log'][-4:]))
    check('토큰 없이는 올릴 수 없다', upload('x.log', b'GET /x 200\n', tok='')[0] == 403)
    check('빈 파일은 받지 않는다', (lambda c, o: c == 400 and '비어' in o.get('error', ''))(*upload('x.log', b'')))
    check('너무 큰 파일은 읽지 않고 터미널 명령을 안내한다', (lambda c, o: c == 400 and '너무 큽니다' in o.get('error', '') and 'ingest' in o.get('error', ''))(*upload('big.har', b'x', length=atlas.UPLOAD_MAX + 1)))
    check('읽기에 실패해도 받은 파일은 남지 않는다', (upload('broken.har', b'{"log": {"entries": "x"')[0], finished()['rc'] is not None, glob.glob(os.path.join(ws, 'atlas-store', 'upload-*'))) == (200, True, []))

    print('추이: 화면에서 올린 기록 쌓기와 지우기')
    tp, sp = os.path.join(ws, 'atlas-trend.json'), os.path.join(ws, 'atlas-store', 'trend.json')

    def status(path):
        try:
            with urllib.request.urlopen(url + path, timeout=10) as f:
                return f.status
        except urllib.error.HTTPError as e:
            return e.code

    code, served = req('atlas-trend.json')
    check('화면에서 올린 기록도 추이에 쌓이고, 화면 쪽 주소로 내준다', code == 200 and served.get('sources') == 2 and served == json.load(open(tp, encoding='utf-8')), (code, served.get('sources')))
    raw = open(tp, encoding='utf-8').read() + open(sp, encoding='utf-8').read()
    check('올린 파일의 이름 · 주소 · 값은 추이에 남지 않는다', not [w for w in ('capture-secret', '앱 캡처', 'was1', 'was-1.shop.example', '10.0.0.9', 'upload-') if w in raw])
    check('쌓아 둔 것 자체(저장소)는 화면 쪽 주소로 내주지 않는다', status('atlas-store/trend.json') == 404 and status('trend.json') == 404)
    check('토큰 없이는 추이를 지울 수 없다', req('api/trend-clear', {})[0] == 403 and os.path.exists(tp))
    code, out = post('trend-clear')
    check('추이 지우기: 쌓아 둔 것과 요약을 지우고, 지도에 얹은 실측은 그대로 둔다', code == 200 and out.get('ok') is True and not os.path.exists(tp) and not os.path.exists(sp) and os.path.exists(rtp) and status('atlas-trend.json') == 404, (code, out))

    print('집계본: 화면에서 올린 표')
    code, out = upload('집계본.csv', 'HourUtc,Method,Path,Status,Count\n2026-12-01 01:00:00,POST,/api/orders/7/cancel,200,30\n2026-12-01 01:00:00,POST,/api/orders/7/cancel,500,6\n'.encode())
    job = finished()
    rt = json.load(open(rtp, encoding='utf-8')) if os.path.exists(rtp) else {}
    check('화면에서 올린 집계본도 한 줄을 그 건수만큼 센다', code == 200 and job['rc'] == 0 and rt.get('total') == 36 and rt.get('aggregated') is True and any(r['codes'] == {'200': 30, '500': 6} for r in rt.get('routes', []))
          and os.path.exists(tp), (code, job['log'][-4:], rt.get('total')))
    code, out = upload('was2.log', b'10.0.0.9 - - [01/Dec/2026:10:00:00 +0900] "GET /api/orders/7 HTTP/1.1" 500 120 "-" "-"\n')
    job = finished()
    rt = json.load(open(rtp, encoding='utf-8'))
    check('두 서버에 똑같이 맞는 경로는 어느 쪽 것인지 고르지 않고, 고르지 않았다고 알린다', job['rc'] == 0 and not rt['routes'] and rt.get('ambiguous', {}).get('n') == 1 and any('고르지 않은 요청 1건' in x for x in job['log']), (rt.get('routes'), rt.get('ambiguous'), job['log'][-5:]))

    print('최근 변경: 화면에 내주기')
    code, served = req('atlas-changes.json')
    check('분석할 때 모은 최근 변경을 화면 쪽 주소로 내준다', code == 200 and isinstance(served.get('commits'), list) and set(served.get('sources', {})) == {s['name'] for s in json.load(open(cfg_path, encoding='utf-8'))['sources']}, (code, served.get('sources')))
    check('기록 폴더에서 읽은 파일을 기억해 두는 곳은 내주지 않는다', status('atlas-store/inbox.json') == 404 and status('inbox.json') == 404)

    print('요청·응답 값: 화면에 내주기')
    vfile = os.path.join(ws, 'atlas-values.json')
    check('값을 남기지 않았으면 빈 목록을 내준다', post('values') == (200, dict(routes=[])), post('values'))
    json.dump(dict(generated='2026-12-01T10:00:00.000', source='detail.jsonl', routes=[dict(id='a:B', m='c', route='POST /x', n=1, samples=[dict(code=500, path='/x', req=dict(v=dict(sku='values-served')))])]),
              open(vfile, 'w', encoding='utf-8'), ensure_ascii=False)
    code, served = post('values')
    check('남겨 둔 값은 토큰을 확인한 요청에 내준다', code == 200 and served['routes'][0]['samples'][0]['req'] == dict(v=dict(sku='values-served')), (code, served))
    check('토큰이 없거나 다른 Host 로 온 요청에는 값을 내주지 않는다', req('api/values', {})[0] == 403 and req('api/values', {}, token=token, host='evil.example')[0] == 403)
    check('값 파일은 정적 파일로 내주지 않는다', status('atlas-values.json') == 404)
    os.remove(vfile)

    print('실시간: 화면에서 켜고 끄기')
    import shlex
    import subprocess
    rfile, mark = os.path.join(ws, 'atlas-runtime.json'), os.path.join(ws, 'live-pid.txt')
    rdoc = lambda: json.load(open(rfile, encoding='utf-8')) if os.path.exists(rfile) else {}
    alive = lambda pid: not subprocess.run(['kill', '-0', str(pid)], capture_output=True).returncode

    def until(ok, secs=20):
        for _ in range(int(secs / 0.2)):
            try:
                if ok():
                    return True
            except (ValueError, KeyError, IndexError, OSError):
                pass
            time.sleep(0.2)
        return False

    def set_live(rows):
        doc = json.load(open(cfg_path, encoding='utf-8'))
        doc.setdefault('runtime', {})['live'] = rows
        json.dump(doc, open(cfg_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    code, out = post('live', dict(on=True))
    check('실시간: 설정에 명령이 없으면 켜지지 않고 어디에 적는지 알려 준다', code == 400 and 'runtime.live' in out.get('error', '') and req('api/state')[1]['live'] == dict(running=False, rc=None, log=[], error='', sources=[]), (code, out))
    line = shlex.quote(os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'))
    command = f'cat {line}; sleep 600 & echo $! > {shlex.quote(mark)}; wait'
    set_live([dict(name='쇼핑 서버', command=command)])
    lv = req('api/state')[1]['live']
    check('실시간: 설정에 적어 둔 명령을 무엇이 돌지 알 수 있게 보여 준다', lv['sources'] == [dict(name='쇼핑 서버', command=command, instance='', values=False, applog=False, system='')] and not lv['running'], lv)
    check('실시간: 토큰이 없으면 켜지 못한다', req('api/live', dict(on=True))[0] == 403 and not req('api/state')[1]['live']['running'])
    code, out = post('live', dict(on=True, command='touch ' + shlex.quote(os.path.join(ws, 'pwned')), sources=[dict(name='x', command='touch ' + shlex.quote(os.path.join(ws, 'pwned')))]))
    on = until(lambda: rdoc()['live']['on'] and rdoc()['total'] > 100 and os.path.getsize(mark) > 0)
    check('실시간: 켜면 설정의 명령을 돌려 지도에 얹는다', code == 200 and out['live']['running'] and on and rdoc()['source'] == '쇼핑 서버' and rdoc()['live']['sources'][0]['state'] == 'up', (code, out, rdoc().get('live')))
    check('실시간: 화면에서 보낸 명령은 받지 않는다 (명령은 설정 파일에만 적는다)', not os.path.exists(os.path.join(ws, 'pwned')) and json.load(open(cfg_path, encoding='utf-8'))['runtime']['live'] == [dict(name='쇼핑 서버', command=command)])
    code, out = post('live', dict(on=True))
    check('실시간: 켜져 있을 때 다시 켜도 하나만 돈다', code == 200 and out['live']['running'] and len(open(mark).read().split()) == 1, (code, out))
    code, out = upload('one.log', b'203.0.113.1 - - [02/Dec/2026:10:00:00 +0900] "GET /api/products HTTP/1.1" 200 1\n')
    code2, out2 = post('ingest', dict(path=os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt')))
    check('실시간: 켜져 있는 동안에는 파일 읽기를 받지 않는다 (읽은 것이 곧바로 덮이지 않게)', code == 400 and code2 == 400 and '실시간' in out.get('error', '') and '실시간' in out2.get('error', ''), (out, out2))
    pid = int(open(mark).read().split()[0])
    code, out = post('live', dict(on=False))
    check('실시간: 끄면 멈추고, 명령이 띄운 것도 함께 끝난다', code == 200 and not out['live']['running'] and out['live']['rc'] == 0 and until(lambda: not alive(pid), 8) and rdoc()['live']['on'] is False, (code, out, rdoc().get('live')))
    check('실시간: 끈 뒤에는 파일 읽기를 다시 받는다', post('ingest', dict(path=os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt')))[0] == 200 and finished())
    post('live', dict(on=True))
    until(lambda: os.path.getsize(mark) > 0 and int(open(mark).read().split()[-1]) != pid and rdoc()['live']['on'])
    pid2 = int(open(mark).read().split()[-1])
    httpd.stop_live()
    check('실시간: 서버를 내릴 때 켜 둔 실시간도 함께 끈다', pid2 != pid and until(lambda: not alive(pid2), 8) and not req('api/state')[1]['live']['running'], pid2)
    set_live([])

    print('앱 로그: 화면에 내주기')
    afile = os.path.join(ws, 'atlas-applog.json')
    check('앱 로그: 읽힌 적이 없으면 내줄 것이 없다', status('atlas-applog.json') == 404)
    json.dump(dict(generated='2026-12-01T10:00:00.000', source='service.log', window='3건', lines=9, events=3, levels=dict(ERROR=2, WARN=1), matched=3, unmatched=[],
                   places=[dict(id='order-service:PaymentClient', m='requestPayment', n=2, err=2, warn=0, ex=[['SocketTimeoutException', 2]], lines=[[12, 2]], first='', last='')]), open(afile, 'w', encoding='utf-8'), ensure_ascii=False)
    code, served = req('atlas-applog.json')
    check('앱 로그: 오류가 남은 자리를 화면 쪽 주소로 내준다', code == 200 and served['places'][0]['id'] == 'order-service:PaymentClient', (code, served))
    set_live([dict(name='주문 서버 앱 로그', command='true', applog=True, system='order-service')])
    lv = req('api/state')[1]['live']
    check('앱 로그: 실시간 명령이 앱 로그인지와 어느 시스템의 것인지를 화면에 알려 준다', lv['sources'] == [dict(name='주문 서버 앱 로그', command='true', instance='', values=False, applog=True, system='order-service')], lv)
    set_live([])
    os.remove(afile)

    print('편집기로 열기: 파일 종류에 맞는 편집기 고르기')
    with tempfile.TemporaryDirectory() as proj:
        proj = os.path.realpath(proj)
        for rel in ('mobile/app/src/main/AndroidManifest.xml', 'mobile/app/src/main/java/com/shop/Main.kt', 'server/src/main/java/com/shop/Api.java', 'ios/App/Main.swift', 'web/src/app.ts', 'notes/readme.txt',
                    'mobile/settings.gradle.kts', 'mobile/app/build.gradle.kts', 'server/pom.xml', 'ios/Shop.xcworkspace/contents.xcworkspacedata', 'ios/Shop.xcodeproj/project.pbxproj', 'pkg/Package.swift', 'pkg/Sources/Lib.swift', 'web/package.json'):
            os.makedirs(os.path.dirname(os.path.join(proj, rel)), exist_ok=True)
            open(os.path.join(proj, rel), 'w').write('x\n')
        at = lambda rel: os.path.join(proj, rel)
        first = lambda rel: atlas.editor_order(at(rel), proj)[:2]
        check('편집기 고르기: Android 프로젝트 안의 Kotlin 은 Android Studio 를 먼저 찾는다', first('mobile/app/src/main/java/com/shop/Main.kt') == ['studio', 'idea'], first('mobile/app/src/main/java/com/shop/Main.kt'))
        check('편집기 고르기: 서버의 Java 는 IntelliJ 를 먼저, 없으면 아무 코드나 여는 편집기를 찾는다', first('server/src/main/java/com/shop/Api.java') == ['idea', 'vscode'], first('server/src/main/java/com/shop/Api.java'))
        check('편집기 고르기: Swift 는 Xcode 를, 웹 코드는 VS Code 계열을 먼저 찾는다', first('ios/App/Main.swift')[0] == 'xcode' and first('web/src/app.ts')[0] == 'vscode', (first('ios/App/Main.swift'), first('web/src/app.ts')))
        order = atlas.editor_order(at('notes/readme.txt'), proj)
        check('편집기 고르기: 모르는 종류는 아무 코드나 여는 편집기부터 찾고, 같은 편집기를 두 번 찾지 않는다', order == list(atlas.EDITOR_ANY) and all(len(set(atlas.editor_order(at(r), proj))) == len(atlas.editor_order(at(r), proj)) for r in ('ios/App/Main.swift', 'web/src/app.ts')), order)
        proj_of = lambda rel, **k: atlas.editor_project(at(rel), proj, **k)
        check('프로젝트 찾기: 모듈의 빌드 파일보다 프로젝트 맨 위의 표시(settings.gradle 등)가 있는 폴더를 고른다', proj_of('mobile/app/src/main/java/com/shop/Main.kt') == at('mobile') and proj_of('server/src/main/java/com/shop/Api.java') == at('server') and proj_of('web/src/app.ts') == at('web'), proj_of('mobile/app/src/main/java/com/shop/Main.kt'))
        check('프로젝트 찾기: 표시가 없으면 저장소 폴더를 연다 (저장소 밖으로는 올라가지 않는다)', proj_of('notes/readme.txt') == proj)
        check('프로젝트 찾기: Xcode 는 .xcworkspace 를 .xcodeproj 보다 먼저, 둘 다 없으면 Package.swift 가 있는 폴더를 연다', proj_of('ios/App/Main.swift', xcode=True) == at('ios/Shop.xcworkspace') and proj_of('pkg/Sources/Lib.swift', xcode=True) == at('pkg') and proj_of('notes/readme.txt', xcode=True) is None, proj_of('ios/App/Main.swift', xcode=True))
        xed = '/Applications/Xcode-9.app/Contents/Developer/usr/bin/xed'
        have = lambda *keys: (lambda k: f'/apps/{k}/bin' if k in keys else None)
        java = at('server/src/main/java/com/shop/Api.java')
        how = atlas.editor_command(java, 12, proj, find=have('vscode', 'studio'))
        check('편집기 고르기: 권할 편집기가 없으면 깔려 있는 다음 것을 쓰고, 프로젝트와 함께 그 줄로 가는 꼴로 부른다', how['editor'] == 'VS Code' and how['cmds'] == [['/apps/vscode/bin', at('server'), '-g', java + ':12']] and how['line'] is True, how)
        how = atlas.editor_command(at('mobile/app/src/main/java/com/shop/Main.kt'), 7, proj, find=have('vscode', 'studio'))
        check('편집기 고르기: JetBrains 계열은 프로젝트 폴더와 함께 --line 으로 줄을 넘긴다 (파일만 넘기면 임시 프로젝트가 생긴다)', how['editor'] == 'Android Studio' and how['cmds'] == [['/apps/studio/bin', at('mobile'), '--line', '7', at('mobile/app/src/main/java/com/shop/Main.kt')]] and how['project'] == at('mobile'), how)
        how = atlas.editor_command(at('ios/App/Main.swift'), 3, proj, find=lambda k: xed if k == 'xcode' else None)
        check('편집기 고르기: Xcode 는 프로젝트를 먼저 열고 이어서 파일을 열며, 찾은 그 Xcode 로 열리게 한다 (xcode-select 가 다른 곳을 가리켜도)', how['cmds'] == [[xed, at('ios/Shop.xcworkspace')], [xed, '-l', '3', at('ios/App/Main.swift')]] and how['env'] == dict(DEVELOPER_DIR='/Applications/Xcode-9.app/Contents/Developer'), how)
        how = atlas.editor_command(java, 0, proj, find=have('idea'))
        check('편집기 고르기: 줄 번호가 없으면 프로젝트와 파일만 넘긴다', how['cmds'] == [['/apps/idea/bin', at('server'), java]] and how['line'] is False, how)
        how = atlas.editor_command(java, 12, proj, find=have())
        base = [['open', '-t', java]] if sys.platform == 'darwin' else None if os.name == 'nt' else [['xdg-open', java]]
        check('편집기 고르기: 아는 편집기가 하나도 없으면 OS 의 기본 편집기로 파일만 연다 (실행이 아니라 편집으로)', how == dict(editor='기본 편집기', cmds=base, line=False, project='', env={}), how)
        quiet = lambda *codes: dict(editor='시험 편집기', cmds=[[sys.executable, '-c', f'import sys; sys.exit({c})'] for c in codes], line=False, project='', env={})

        def launched(how):
            try:
                atlas.editor_launch(how, java)
                return ''
            except SystemExit as e:
                return str(e)
        check('편집기 띄우기: 띄우는 명령이 실패로 끝나면 알린다', launched(quiet(0)) == '' and '종료 코드 3' in launched(quiet(3)) and '띄우지 못했습니다' in launched(dict(quiet(0), cmds=[[os.path.join(proj, '없는-편집기'), java]])) and '종료 코드 4' in launched(quiet(4, 0)) and launched(quiet(0, 0)) == '', (launched(quiet(3)), launched(quiet(4, 0))))

    print('편집기로 열기: 화면에서 고른 유닛 열기')
    opened, real_launch, real_find = [], atlas.editor_launch, atlas.editor_find
    atlas.editor_launch, atlas.editor_find = (lambda how, path: opened.append((how, path))), (lambda k: '/apps/vscode/bin' if k == 'vscode' else None)
    dfile = os.path.join(ws, 'atlas-data.json')
    recs = json.load(open(dfile, encoding='utf-8'))
    pick = next(r for r in recs if r.get('rt') == 'unit' and r['id'] == 'order-service:PaymentClient')
    pfile = os.path.realpath(os.path.join(REPO, 'fixtures', 'shop', pick['file']))
    pdir = atlas.editor_project(pfile, os.path.realpath(os.path.join(REPO, 'fixtures', 'shop')))
    code, out = post('open', dict(id=pick['id']))
    check('열기: 유닛의 이름만 받아 그 파일을 프로젝트와 함께, 유닛이 시작하는 줄에서 연다', code == 200 and out == dict(editor='VS Code', line=pick['line'], file=pick['file'], project=os.path.basename(pdir), copy=False) and pdir.startswith(os.path.realpath(os.path.join(REPO, 'fixtures', 'shop')))
          and opened[-1] == (dict(editor='VS Code', cmds=[['/apps/vscode/bin', pdir, '-g', f'{pfile}:{pick["line"]}']], line=True, project=pdir, env={}), pfile), (code, out, opened))
    code, out = post('open', dict(id=pick['id'], line=12))
    check('열기: 줄 번호를 주면 그 줄에서 연다', code == 200 and out['line'] == 12 and opened[-1][0]['cmds'][-1][-1] == f'{pfile}:12', (code, out))
    code, out = post('open', dict(id=pick['id'], line='12; rm -rf', path='/etc/hosts', file='../../../etc/hosts'))
    check('열기: 화면이 보낸 경로는 받지 않고, 숫자가 아닌 줄 번호는 버린다', code == 200 and opened[-1][1] == pfile and opened[-1][0]['cmds'] == [['/apps/vscode/bin', pdir, '-g', f'{pfile}:{pick["line"]}']], (code, out, opened[-1]))
    n = len(opened)
    check('열기: 토큰이 없으면 열지 않는다', req('api/open', dict(id=pick['id']))[0] == 403 and len(opened) == n)
    code, out = post('open', dict(id='erp:legacy'))
    code2, out2 = post('open', dict(id='no:such'))
    check('열기: 소스 파일이 없는 유닛(레거시 · 모르는 이름)은 이유를 알려 준다', code == 400 and code2 == 400 and '소스 파일이 없는' in out2.get('error', '') and len(opened) == n, (code, out, code2, out2))
    outside = os.path.join(REPO, 'README.md')              # 저장소 폴더(fixtures/shop) 밖에 실제로 있는 파일
    json.dump(recs + [dict(pick, id='order-service:Escape', file='../../README.md'), dict(pick, id='order-service:Gone', file='order-service/없는-파일.java')], open(dfile, 'w', encoding='utf-8'), ensure_ascii=False)
    code, out = post('open', dict(id='order-service:Escape'))
    code2, out2 = post('open', dict(id='order-service:Gone'))
    check('열기: 저장소 폴더 밖을 가리키거나 지워진 파일은 열지 않고, 다시 분석하라고 알려 준다', os.path.isfile(outside) and code == 400 and code2 == 400 and '다시 분석' in out2.get('error', '') and len(opened) == n, (code, out, code2, out2))
    json.dump(recs, open(dfile, 'w', encoding='utf-8'), ensure_ascii=False)
    atlas.editor_find = lambda k: None
    code, out = post('open', dict(id=pick['id'], line=12))
    check('열기: 아는 편집기가 없으면 기본 편집기로 열고, 줄까지는 가지 못했다고 알려 준다', code == 200 and out['editor'] == '기본 편집기' and out['line'] == 0 and out['project'] == '' and opened[-1][0]['line'] is False, (code, out))
    atlas.editor_launch, atlas.editor_find = real_launch, real_find

    mock.shutdown()
    httpd.shutdown()

print('오류 기록 · 보고서 · 자가 점검')
import re
import subprocess
with tempfile.TemporaryDirectory() as ws:
    cfg_path = os.path.join(ws, 'atlas.config.json')
    run = lambda *a, **k: subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg_path, *a], capture_output=True, text=True, **k)
    for step in (['init', 'report-check'], ['add', os.path.join(REPO, 'fixtures', 'booking')], ['sync', '--no-fetch']):
        run(*step)
    names = atlas.known_names(atlas.load_config(cfg_path), ws)
    masked = atlas.redact("FileNotFoundError: [Errno 2] No such file: '/Users/someone/work/secret-app/src/BookingScreen.dart' while reading booking-server at https://api.booking.example/api/bookings (list_bookings) in /Users/someone/work/secret-app/app/routes.py", names)
    check('가리기: 경로 · 주소 · 따옴표 안의 값 · 아는 이름을 가리고, 오류의 종류와 확장자는 남긴다', not re.search(r'someone|secret-app|BookingScreen|booking|api\.|list_bookings|routes', masked) and 'FileNotFoundError' in masked and masked.endswith('.py'), masked)
    rep = run('report')
    check('보고서: 오류가 없으면 없다고 적는다', rep.returncode == 0 and '최근 오류 없음' in rep.stdout and '시스템 1 (' in rep.stdout, rep.stdout + rep.stderr)

    data = os.path.join(ws, 'atlas-data.json')
    good = open(data, encoding='utf-8').read()
    open(data, 'w', encoding='utf-8').write('{깨진 파일')
    log_of = lambda: [json.loads(x) for x in open(os.path.join(ws, 'atlas-errors.jsonl'), encoding='utf-8').read().splitlines()]
    r = run('ingest', os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'))
    log = log_of() if os.path.exists(os.path.join(ws, 'atlas-errors.jsonl')) else []
    check('예상하지 못한 오류: 멈춘 이유와 알리는 방법을 말하고, 기록에 남긴다', r.returncode == 2 and 'JSONDecodeError' in r.stderr and ' report ' in r.stderr and 'Traceback' not in r.stderr and len(log) == 1
          and log[0]['kind'] == 'cli' and log[0]['where'] == 'ingest' and log[0]['type'] == 'JSONDecodeError' and any(f[0] == os.path.join('atlas', 'atlas.py') for f in log[0]['frames']), r.stderr + str(log))
    r = run('ingest', os.path.join(REPO, 'fixtures', 'shop', 'logs', 'access-nginx.txt'), env={**os.environ, 'ATLAS_DEBUG': '1'})
    check('ATLAS_DEBUG=1 이면 자세한 내역도 보여 준다', 'Traceback' in r.stderr and len(log_of()) == 2, r.stderr)
    open(data, 'w', encoding='utf-8').write(good)
    r = run('ingest', os.path.join(ws, '없는-파일.log'))
    check('알려진 실수(없는 파일 등)는 이유만 알리고 오류 기록에 남기지 않는다', r.returncode != 0 and '파일이 없습니다' in r.stderr and len(log_of()) == 2, r.stderr)
    try:
        raise KeyError('booking-server:routes.list_bookings in /Users/someone/work/secret-app/app/routes.py')
    except KeyError as e:
        atlas.log_error(ws, 'cli', 'sync', e)
    rep = run('report')
    check('보고서: 환경 · 지도의 크기 · 최근 오류를 적고, 분석 대상의 이름은 가린다', rep.returncode == 0 and all(w in rep.stdout for w in ('도구 버전', '파이썬', '시스템 1 (', '최근 오류 3건', 'KeyError', 'JSONDecodeError', os.path.join('atlas', 'atlas.py') + ':'))
          and not re.search(r'booking|secret-app|someone|list_bookings|routes\.py|예약|api\.booking', rep.stdout) and open(os.path.join(ws, 'atlas-report.txt'), encoding='utf-8').read() == rep.stdout, rep.stdout)
    check('보고서: 붙이기 전에 읽어 보라고 알린다', '읽어 보세요' in rep.stderr, rep.stderr)
    for i in range(230):
        atlas.log_error(ws, 'cli', 'sync', None, type='Flood', message=str(i))
    check('오류 기록은 최근 200건만 남긴다', len(log_of()) == 200 and log_of()[-1]['message'] == '229')
r = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), 'doctor', '--env'], capture_output=True, text=True)
check('자가 점검: 작업 공간 없이 환경을 알려 준다(사용자 폴더 이름은 넣지 않는다)', r.returncode == 0 and all(w in r.stdout for w in ('도구 버전', '운영체제', '파이썬', '정식 파서', 'Node', 'Chrome')) and os.path.expanduser('~') not in r.stdout, r.stdout + r.stderr)

print('실패 %d건: %s' % (len(fails), ', '.join(fails)) if fails else '통과')
sys.exit(1 if fails else 0)

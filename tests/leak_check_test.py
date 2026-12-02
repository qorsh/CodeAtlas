#!/usr/bin/env python3
"""반출 검사(tests/leak_check.py)가 가릴 것을 가리는지 본다.

  python3 tests/leak_check_test.py

임시 폴더에 작은 git 저장소를 만들어 이 저장소처럼 꾸민다(반출 검사, 샘플 samples/lunch, 도구 문서). 그 안에 작업 공간 둘을 둔다.
  · tangerine: 지어낸 분석 대상. 여기에만 있는 이름(TangerineSettlementFacade …)과, 샘플 · 도구에도 있는 흔한 이름(MenuItem · ExceptionHandler …)이 섞여 있다.
  · lunch: 샘플을 저장소 밖에 복사해 실제로 분석한 것 (samples/lunch/README.md 의 순서 그대로).
흔한 이름과 샘플의 복사본 때문에 실패하지 않아야 하고, 분석 대상에만 있는 이름이 저장소 파일에 들어오면 실패해야 한다.
이름은 모두 지어낸 것이고, 이 컴퓨터의 작업 공간(workspaces/)은 읽지 않는다.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
if not shutil.which('git'):
    print('건너뜀: git 이 없습니다 (반출 검사는 git 이 아는 파일을 본다)')
    sys.exit(0)
# 이 컴퓨터의 git 설정(서명, 훅)과 이 시험을 부른 쪽의 git 환경 변수가 끼어들지 않게 한다
ENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)


def check(name, ok, detail=''):
    print(('  통과  ' if ok else '  실패  ') + name + (f'  ← {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


def put(path, text=''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write(text)


def read(path):
    try:
        return open(path, encoding='utf-8').read()
    except (UnicodeDecodeError, OSError):
        return None


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, env=ENV)
    if r.returncode:
        raise SystemExit(f"{' '.join(cmd[:6])} … 실패\n{r.stdout}\n{r.stderr}")
    return r.stdout


with tempfile.TemporaryDirectory() as top:
    top = os.path.realpath(top)
    repo = os.path.join(top, 'repo')
    in_repo = lambda *parts: os.path.join(repo, *parts)
    git = lambda *args: run('git', '-C', repo, '-c', 'user.name=시험', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false', *args)
    atlas = lambda cfg, *args: run(sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *args)

    def leak(*args):
        r = subprocess.run([sys.executable, in_repo('tests', 'leak_check.py'), *args], capture_output=True, text=True, env=ENV)
        return r.returncode, r.stdout + r.stderr

    # 이 저장소처럼 꾸민 작은 저장소: 반출 검사, 샘플, 흔한 이름을 원래 갖고 있는 도구 문서
    shutil.copytree(os.path.join(REPO, 'samples', 'lunch'), in_repo('samples', 'lunch'), ignore=shutil.ignore_patterns('build', '.gradle', 'logs', '*.jar', '*.png'))
    os.makedirs(in_repo('tests'))
    shutil.copy(os.path.join(REPO, 'tests', 'leak_check.py'), in_repo('tests', 'leak_check.py'))
    put(in_repo('.gitignore'), '/workspaces/\n')
    put(in_repo('README.md'), '# 도구\n')
    put(in_repo('atlas', 'README.md'), 'Spring 의 `@ExceptionHandler` 가 붙은 메서드는 오류를 받는 곳으로 읽는다.\n')
    run('git', 'init', '-q', repo)
    git('add', '-A')
    git('commit', '-q', '-m', '처음')

    # 지어낸 분석 대상. 소스는 저장소 밖에 있다
    unit = lambda name, pkg, **more: dict(rt='unit', name=name, mod='kr / tangerine / ' + pkg, file=f'src/main/java/kr/tangerine/{pkg}/{name}.java', **more)
    target = [
        unit('TangerineSettlementFacade', 'settlement', nested=['SettlementWindow'],
             m=[dict(n='closeMonthlySettlement', route='POST /internal/settlements/{id}/close', lit=['정산 마감 시각이 지났습니다'])]),
        unit('MenuItem', 'menu', m=[dict(n='getDescription')]),
        unit('ExceptionHandler', 'common'),
        unit('LoginService', 'auth'),
    ]
    put(in_repo('workspaces', 'tangerine', 'atlas-data.json'), json.dumps(target, ensure_ascii=False))
    put(in_repo('workspaces', 'tangerine', 'atlas.config.json'), json.dumps(dict(
        name='Tangerine', sources=[dict(name='tangerine-backend', path=os.path.join(top, 'tangerine-backend'))], api_hosts=['api.tangerine-pay.example'])))

    print('반출 검사 · 원래 있던 이름: 저장소가 처음부터 갖고 있던 것')
    rc, out = leak()
    check('분석 대상에도 있는 흔한 이름이 샘플 · 도구 파일에 원래 있었으면 실패하지 않는다', rc == 0 and '통과' in out and '확실:' not in out, out)
    check('반출로 보지 않은 이름과, 무엇과 견줬는지를 적어 준다', all(w in out for w in ('원래 있던 이름', 'MenuItem [유닛]', 'ExceptionHandler [유닛]', 'LoginService [유닛]', 'HEAD ')), out)
    put(in_repo('README.md'), '# 도구\n\n메뉴 한 줄은 `MenuItem` 이다.\n')
    rc, out = leak()
    check('원래 있던 이름은 다른 파일에 더 적어도 실패하지 않는다', rc == 0 and '확실:' not in out, out)
    rc, out = leak('--all')
    check('--all 은 원래 있던 이름까지 보고 실패로 알린다', rc == 1 and 'atlas/README.md: ExceptionHandler [유닛]' in out and '\n    README.md: MenuItem [유닛]' in out and '원래 있던 이름' not in out, out)
    git('checkout', '-q', '--', 'README.md')

    print('반출 검사 · 새로 들어온 이름: 분석 대상에만 있는 것')
    put(in_repo('README.md'), '# 도구\n\n정산은 `TangerineSettlementFacade` 가 닫는다.\n')
    rc, out = leak()
    check('분석 대상에만 있는 이름을 문서에 적으면 실패한다', rc == 1 and '\n    README.md: TangerineSettlementFacade [유닛]' in out and '실패' in out, out)
    git('checkout', '-q', '--', 'README.md')
    put(in_repo('fixtures', 'shop', 'server', 'TangerineSettlementFacade.java'), 'class TangerineSettlementFacade {\n  void closeMonthlySettlement() {}\n}\n')
    rc, out = leak()
    check('분석 대상의 파일을 시험용 프로젝트(fixtures)에 넣어도 실패한다', rc == 1 and 'fixtures/shop/server/TangerineSettlementFacade.java: TangerineSettlementFacade [유닛]' in out, out)
    shutil.rmtree(in_repo('fixtures'))
    put(in_repo('tests', 'extra.py'), "# Tangerine 정산 서버(tangerine-backend)\nURL = 'https://api.tangerine-pay.example'\nCLOSE = 'POST /internal/settlements/{id}/close'\n")
    rc, out = leak()
    check('제품 · 소스 이름, API 호스트, API 경로도 새로 들어오면 실패한다', rc == 1 and all(w in out for w in (
        'tests/extra.py: ', 'Tangerine [제품·소스 이름]', 'tangerine-backend [제품·소스 이름]', 'api.tangerine-pay.example [API 호스트]', '/internal/settlements/{id}/close [API 경로]')), out)
    put(in_repo('tests', 'extra.py'), "# closeMonthlySettlement 는 '정산 마감 시각이 지났습니다' 를 낸다\n")
    rc, out = leak()
    check('메서드 이름 · 문자열만 겹치면 참고로 알리고 실패하지 않는다', rc == 0 and '확실:' not in out and '참고:' in out
          and 'tests/extra.py: closeMonthlySettlement [메서드], 정산 마감 시각이 지났습니다 [문자열]' in out, out)
    os.remove(in_repo('tests', 'extra.py'))
    git('update-ref', 'refs/remotes/origin/main', 'HEAD')          # 여기까지가 원격에 올라간 것이라고 해 둔다
    put(in_repo('README.md'), '# 도구\n\n정산은 `TangerineSettlementFacade` 가 닫는다.\n')
    git('commit', '-q', '-am', '문서')
    rc, out = leak()
    check('커밋해도 원격에 올라가기 전이면 계속 실패한다', rc == 1 and '\n    README.md: TangerineSettlementFacade [유닛]' in out and 'origin/main ' in out, out)
    rc, out = leak('--base', 'HEAD')
    check('--base 로 견줄 커밋을 바꿀 수 있다', rc == 0 and 'TangerineSettlementFacade [유닛]' in out and 'HEAD ' in out and '확실:' not in out, out)
    rc, out = leak('--base', 'no-such-commit')
    check('--base 의 커밋이 없으면 검사하지 않고 알린다', rc == 2 and 'no-such-commit' in out, out)
    git('reset', '-q', '--hard', 'origin/main')

    print('반출 검사 · 샘플 복사본: 샘플을 저장소 밖에 복사해 분석한 작업 공간')
    poc = os.path.join(top, 'lunch-poc')
    shutil.copytree(in_repo('samples', 'lunch'), poc)
    cfg = in_repo('workspaces', 'lunch', 'atlas.config.json')
    os.makedirs(os.path.dirname(cfg))
    atlas(cfg, 'init', 'lunch')
    atlas(cfg, 'add', poc)
    atlas(cfg, 'sync', '--no-fetch')
    units = lambda: {r['name'] for r in json.load(open(in_repo('workspaces', 'lunch', 'atlas-data.json'), encoding='utf-8')) if r.get('rt') == 'unit' and r.get('file')}
    spec = importlib.util.spec_from_file_location('leak_check', os.path.join(REPO, 'tests', 'leak_check.py'))
    lc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lc)
    strong, weak, why = lc.collect(in_repo('workspaces', 'lunch'), repo)
    now = lc.Texts({f: read(in_repo(f)) for f in lc.tracked_files(repo)})
    found = sum(1 for n in strong if now.files(n))
    check('복사본인지 가리지 않으면 샘플의 이름 수백 개가 저장소 파일에서 걸린다', why is None and len(units()) > 100 and found > 100, (why, len(units()), found))
    rc, out = leak(in_repo('workspaces', 'lunch'))
    check('샘플을 저장소 밖에 복사해 분석한 작업 공간은 기준에서 뺀다', rc == 0 and '기준에서 뺀 작업 공간: lunch' in out and '기준으로 삼을 작업 공간이 없습니다' in out, out)
    rc, out = leak()
    check('분석 대상의 작업 공간과 함께 있어도 통과한다', rc == 0 and '기준이 된 작업 공간 1곳' in out and '기준에서 뺀 작업 공간: lunch' in out and '확실:' not in out, out)
    review = os.path.join('server', 'order-server', 'src', 'main', 'java', 'com', 'example', 'lunch', 'order', 'review', 'ReviewBoardService.java')
    for base in (poc, in_repo('samples', 'lunch')):
        put(os.path.join(base, review), 'package com.example.lunch.order.review;\n\npublic class ReviewBoardService {\n    public String latestReviewSummary() {\n        return "";\n    }\n}\n')
    atlas(cfg, 'sync', '--no-fetch')
    rc, out = leak()
    check('샘플에 파일을 더하는 중이어도(저장소와 복사본 양쪽에 있고 아직 올리지 않았다) 복사본으로 본다',
          'ReviewBoardService' in units() and rc == 0 and '기준에서 뺀 작업 공간: lunch' in out and '확실:' not in out, out)
    for r in target:                                               # 거꾸로: 분석 대상을 통째로 시험용 프로젝트로 넣었다
        put(in_repo('fixtures', 'tangerine', r['file']), f"package kr.tangerine;\n\npublic class {r['name']} {{\n}}\n")
    rc, out = leak()
    check('분석 대상을 통째로 fixtures 에 넣은 것은 복사본으로 보지 않고 실패한다', rc == 1 and '기준에서 뺀 작업 공간: lunch (' in out
          and 'fixtures/tangerine/src/main/java/kr/tangerine/settlement/TangerineSettlementFacade.java: TangerineSettlementFacade [유닛]' in out, out)
    shutil.rmtree(in_repo('fixtures'))

    print('반출 검사 · 빨리 찾기: 하나씩 찾은 것과 같은 결과')
    texts = {f: read(in_repo(f)) for f in lc.tracked_files(repo)}
    texts.update({'t1': 'xzfoo-zbar zfoo-zbar2\n', 't2': 'a zfoo-zbar b /zapi/orders/{id} c\n', 't3': 'host/zapi/orders/{id}\n', 't4': '새귤주문이 닫혔습니다. zfoo zbar\n',
                  't5': 'zfoo_zbar zfoo\n', 't6': '.zenv x.zenv\n', 't7': None})
    wanted = list(strong) + list(weak) + [r['name'] for r in target] + [
        'zfoo-zbar', '/zapi/orders/{id}', 'orders/{id}', '{id}', '귤주문이 닫혔습니다', '닫혔습니다.', 'zfoo zbar', 'zfoo', 'zbar2', 'zfoo_zbar', '.zenv', 'x.zenv', 'a zfoo-zbar b', '없는 문구', 'nothere']
    fast = lc.Texts(texts)
    slow = {n: sorted(f for f, t in texts.items() if t and lc.whole(n).search(t)) for n in wanted}
    quick = {n: sorted(fast.files(n)) for n in wanted}
    diff = {n: (slow[n], quick[n]) for n in wanted if slow[n] != quick[n]}
    check('낱말을 모아 두고 찾은 결과가 이름마다 파일마다 정규식으로 찾은 것과 같다', not diff and len(wanted) > 300 and sum(map(len, slow.values())) > 500, (len(wanted), sum(map(len, slow.values())), list(diff.items())[:3]))
    check('더 긴 낱말의 일부이거나 주소 뒤에 바로 붙은 것은 같은 이름으로 치지 않는다 (예전과 같다)',
          quick['zfoo-zbar'] == ['t2'] and quick['/zapi/orders/{id}'] == ['t2'] and quick['귤주문이 닫혔습니다'] == ['t4'] and quick['.zenv'] == ['t6'] and quick['zfoo'] == ['t1', 't2', 't4', 't5'],
          {n: quick[n] for n in ('zfoo-zbar', '/zapi/orders/{id}', '귤주문이 닫혔습니다', '.zenv', 'zfoo')})

print('실패 %d건: %s' % (len(fails), ', '.join(fails)) if fails else '통과')
sys.exit(1 if fails else 0)

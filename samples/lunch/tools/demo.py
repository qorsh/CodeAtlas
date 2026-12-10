#!/usr/bin/env python3
"""시연 전환기: 서버 셋을 띄우고 내리고, 오류 상황을 하나씩 만든다.

  python3 tools/demo.py up                  # 서버 셋을 정상 상태로 띄운다 (이미 떠 있으면 그대로 둔다)
  python3 tools/demo.py status              # 무엇이 떠 있고 지금 어느 상황인지
  python3 tools/demo.py case card-limit     # 상황을 바꾼다. 달라지는 서버만 다시 띄운다
  python3 tools/demo.py case normal         # 정상으로 되돌린다
  python3 tools/demo.py restart             # 지금 상황 그대로 모두 다시 띄운다 (DB 가 처음 상태로: 품절 · 주문 내역이 지워진다)
  python3 tools/demo.py down                # 모두 내린다

상황은 한 번에 하나다. 다른 상황으로 바꾸면 앞의 것은 정상으로 되돌린 뒤에 바꾼다.

저장소 밖으로 복사한 자리(README 의 "시연할 자리 만들기")에서 돌린다. 'bug' 는 그 자리의 git 에 커밋을 만들기 때문이다.
서버가 띄워 둔 것은 터미널을 닫아도 남는다. 끝나면 down 으로 내린다. macOS · Linux 에서 돈다(lsof 를 쓴다).
"""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, 'server')
STATE = os.path.join(SERVER, 'logs', 'demo-state.json')          # logs/ 는 git 에서 제외된다
PATCH = os.path.join('tools', 'demo', 'coupon-zero.patch')
BUG_TITLE = '주문: 쿠폰 번호 0 은 쿠폰 없음으로 본다'
PORTS = dict(payroll=8082, payment=8081, order=8080)
NAMES = dict(payroll='급여공제 흉내', payment='결제 서버', order='주문 서버')
LOGS = dict(payroll=os.path.join(SERVER, 'payment-server', 'logs', 'payroll-stub.out'),
            payment=os.path.join(SERVER, 'payment-server', 'logs', 'console.out'),
            order=os.path.join(SERVER, 'order-server', 'logs', 'console.out'))

# 상황마다 달라지는 것: 급여공제가 거절하는 비율, 카드 하루 한도, 버그 커밋, 결제 서버를 띄울지
NORMAL = dict(fail=0.0, limit=None, bug=False, payment=True)
CASES = {
    'normal': (dict(), '정상', '모든 주문이 된다. 평소에도 나는 오류(틀린 PIN 401 등)만 보인다', ''),
    'bug': (dict(bug=True), '코드를 고쳐서 생긴 오류',
            '쿠폰 없이 주문하면 500 이 난다',
            'CodeAtlas 에서 sync 를 한 번 돌리면 "새로 생김" 옆에 방금 커밋이 "그 무렵 바뀐 코드"로 붙는다'),
    'card-limit': (dict(limit=9000), '설정을 바꿔서 생긴 오류',
                   '사원증 카드로 주문하면 하루 9,000원을 넘는 순간부터 502 가 난다',
                   '코드는 그대로다. 추이에 "그 앞 48시간 동안 이 길의 코드는 바뀌지 않았습니다"가 붙는다'),
    'payroll': (dict(fail=0.5), '레거시가 불안정할 때',
                '급여공제로 결제한 주문만 절반쯤 502 가 난다',
                '결제 서버의 로그도 함께 읽히면 결제 서버 → 급여공제 구간에서도 보인다'),
    'payment-down': (dict(payment=False), '뒤쪽 서버가 죽었을 때',
                     '결제가 필요한 주문이 모두 502 로 끝난다',
                     '주문 서버의 앱 로그에 결제 서버를 부르는 클라이언트(PaymentClient)의 경고가 남는다'),
}


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', port)) == 0


def pids(port):
    try:
        out = subprocess.run(['lsof', '-nP', '-t', f'-iTCP:{port}', '-sTCP:LISTEN'], capture_output=True, text=True).stdout
    except OSError:
        raise SystemExit('lsof 가 없어 떠 있는 서버를 찾지 못합니다. 서버를 손으로 내리고 띄워 주세요.')
    return [int(p) for p in out.split()]


def wait(port, up, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if listening(port) == up:
            return True
        time.sleep(0.5)
    return False


def stop(key):
    port = PORTS[key]
    if not listening(port):
        return
    for p in pids(port):
        os.kill(p, signal.SIGTERM)
    if not wait(port, False, 15):
        for p in pids(port):
            os.kill(p, signal.SIGKILL)
        wait(port, False, 5)
    print(f'  내림  {NAMES[key]} ({port})')


def start(key, cfg):
    port = PORTS[key]
    if key == 'payroll':
        cmd, cwd = [sys.executable, os.path.join('tools', 'payroll_stub.py')] + (['--fail', str(cfg['fail'])] if cfg['fail'] else []), ROOT
    elif key == 'payment':
        cmd, cwd = ['./gradlew', ':payment-server:bootRun'] + ([f"--args=--lunch.payment.card-daily-limit={cfg['limit']}"] if cfg['limit'] else []), SERVER
    else:
        cmd, cwd = ['./gradlew', ':order-server:bootRun'], SERVER
    os.makedirs(os.path.dirname(LOGS[key]), exist_ok=True)
    with open(LOGS[key], 'ab') as out:          # 이어 적는다: 이 파일을 따라 읽는 쪽(tail -F)이 끊기지 않는다
        subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    if not wait(port, True, 180):
        raise SystemExit(f'{NAMES[key]} 가 뜨지 않았습니다. 로그를 보세요: {LOGS[key]}')
    print(f'  띄움  {NAMES[key]} ({port})')


def git(*args, check=True):
    r = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} 실패: {(r.stderr or r.stdout).strip()}")
    return r


def bug_applied():
    return git('apply', '-R', '--check', PATCH, check=False).returncode == 0


def set_bug(on):
    top = git('rev-parse', '--show-toplevel', check=False)
    if top.returncode or os.path.realpath(top.stdout.strip()) != os.path.realpath(ROOT):
        if not on:
            return False          # 따로 만든 저장소가 아니면 버그 커밋을 넣은 적도 없다
        raise SystemExit("'bug' 는 커밋을 만듭니다. 이 폴더를 저장소 밖으로 복사해 따로 git 저장소로 만든 자리에서 돌려 주세요 (README 의 \"시연할 자리 만들기\").")
    if on == bug_applied():
        return False
    files = [line.split('\t')[2] for line in git('apply', '--numstat', PATCH).stdout.splitlines() if line.count('\t') == 2]
    git('apply', *([] if on else ['-R']), PATCH)
    git('commit', '-q', '-m', BUG_TITLE if on else f'되돌림: {BUG_TITLE}', '--', *files)          # 패치가 건드린 파일만. 시연 자리에 있던 다른 변경은 건드리지 않는다
    print(f"  커밋  {'버그가 든 변경을 넣었습니다' if on else '버그가 든 변경을 되돌렸습니다'}")
    return True


def load():
    try:
        return {**NORMAL, **json.load(open(STATE, encoding='utf-8'))}
    except (OSError, ValueError):
        return dict(NORMAL)


def save(cfg, case):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({**cfg, 'case': case}, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False)


def apply(case):
    want, was = {**NORMAL, **CASES[case][0]}, load()
    code_changed = set_bug(want['bug'])
    if was['fail'] != want['fail'] or not listening(PORTS['payroll']):
        stop('payroll'); start('payroll', want)
    if not want['payment']:
        stop('payment')
    elif was['limit'] != want['limit'] or not listening(PORTS['payment']):
        stop('payment'); start('payment', want)
    if code_changed or not listening(PORTS['order']):
        stop('order'); start('order', want)
    save(want, case)
    _, title, see, hint = CASES[case]
    print(f'지금 상황: {case} · {title}')
    print(f'  앱에서: {see}')
    if hint:
        print(f'  지도에서: {hint}')
    if code_changed:
        print('  코드가 바뀌었습니다. 주문 서버를 다시 띄웠으니 DB 는 처음 상태이고, 앱은 다시 로그인해야 합니다.')


def status():
    st = load()
    for key in ('payroll', 'payment', 'order'):
        print(f"  {'떠 있음' if listening(PORTS[key]) else '내려감':<5} {NAMES[key]} ({PORTS[key]})")
    case = st.get('case', 'normal')
    print(f'지금 상황: {case} · {CASES.get(case, CASES["normal"])[1]}')


def main():
    ap = argparse.ArgumentParser(description='런치 시연 전환기')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('up', help='서버 셋을 정상 상태로 띄운다')
    sub.add_parser('down', help='모두 내린다')
    sub.add_parser('status', help='무엇이 떠 있고 지금 어느 상황인지')
    sub.add_parser('restart', help='지금 상황 그대로 모두 다시 띄운다 (DB 가 처음 상태로 돌아간다)')
    c = sub.add_parser('case', help='상황을 바꾼다: ' + ' · '.join(CASES))
    c.add_argument('name', choices=list(CASES))
    a = ap.parse_args()
    if a.cmd == 'up':
        apply('normal')
    elif a.cmd == 'case':
        apply(a.name)
    elif a.cmd == 'restart':
        for key in ('order', 'payment', 'payroll'):
            stop(key)
        apply(load().get('case', 'normal'))
        print('  DB 가 처음 상태로 돌아갔습니다. 앱은 다시 로그인해야 합니다.')
    elif a.cmd == 'down':
        for key in ('order', 'payment', 'payroll'):
            stop(key)
        print('모두 내렸습니다. 버그 커밋을 넣어 둔 상태였다면 다음에 case normal 로 되돌립니다.')
    else:
        status()


if __name__ == '__main__':
    main()

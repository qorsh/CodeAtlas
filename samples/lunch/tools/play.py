#!/usr/bin/env python3
"""런치 요청 재생기: 앱(iOS · Android)과 주방 화면이 보내는 요청을 주문 서버에 그대로 보낸다.

  python3 tools/play.py                         # 2분 동안, 손님 6명이 번갈아 주문한다
  python3 tools/play.py --minutes 10 --users 12
  python3 tools/play.py --capture app.jsonl     # 앱 쪽에서 본 기록도 남긴다 (서버가 죽어 있으면 상태 코드 0 으로 남는다)
  python3 tools/play.py --history 2 --out server/order-server/logs
                                                # 서버를 부르지 않고, 지난 이틀 치 접속 로그를 같은 형식으로 지어낸다 (추이를 견줄 '평소'를 만들 때)

앱을 시뮬레이터에서 돌리지 않고도 서버에 실제 요청이 흐르게 하려는 도구다. 앱마다 User-Agent 가 다르다:
  iOS      Lunch/1.4.0 CFNetwork/…        Android  okhttp/4.12.0        주방 화면  LunchKitchen/1.0
손님이 하는 일: 로그인 → 매장 · 메뉴 보기 → 담기 → (쿠폰) → 주문 → 주문 확인 → 알림 확인 → 수령. 가끔 취소하고, 가끔 틀린 요청을 보낸다.
파이썬 표준 라이브러리만 쓴다.
"""
import argparse
import datetime
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request

UA = dict(ios='Lunch/1.4.0 CFNetwork/1568.200.51 Darwin/24.1.0', android='okhttp/4.12.0', kitchen='LunchKitchen/1.0')
CODES = ('WELCOME1000', 'SALAD500', 'RAINYDAY', 'NOSUCHCODE')
MEMBERS = [f'E{1001 + i}' for i in range(40)]          # 서버의 처음 데이터에 있는 사번 (PIN 은 모두 1234)
lock = threading.Lock()
counts, ready = {}, []          # 상태 코드별 횟수, 주방이 처리할 주문 번호


class App:
    """요청을 보내는 쪽 하나(앱 하나 또는 주방 화면)."""

    def __init__(self, args, kind):
        self.base, self.kind, self.capture, self.token = args.base.rstrip('/'), kind, args.capture, None

    def call(self, method, path, body=None, token='', headers=None):
        data = json.dumps(body).encode() if body is not None else (b'' if method == 'POST' else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header('User-Agent', UA[self.kind])
        req.add_header('Accept', 'application/json')
        if data is not None:
            req.add_header('Content-Type', 'application/json')
        if token is not None and (token or self.token):
            req.add_header('Authorization', 'Bearer ' + (token or self.token))
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        t0, status, out = time.time(), 0, None
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except OSError:                                    # 연결 실패 · 시간 초과: 응답을 받지 못했다
            raw = b''
        try:
            out = json.loads(raw) if raw else None
        except ValueError:
            out = None
        with lock:
            counts[status] = counts.get(status, 0) + 1
            if self.capture:
                line = dict(ts=datetime.datetime.now().astimezone().isoformat(timespec='milliseconds'), method=method, url=self.base + path, status=status,
                            duration_ms=round((time.time() - t0) * 1000, 1), user_agent=UA[self.kind])
                with open(self.capture, 'a', encoding='utf-8') as fh:
                    fh.write(json.dumps(line) + '\n')
        return status, out


def visit(args, pause, members):
    """손님 한 명이 앱을 켜서 점심을 주문하고 받아 가기까지. members 는 이 손님 자리가 쓰는 사번들이다."""
    app = App(args, random.choice(('ios', 'ios', 'android')))
    no = random.choice(members)
    status, out = app.call('POST', '/api/auth/login', dict(employeeNo=no, pin='0000' if random.random() < 0.04 else '1234'), token=None)
    if status != 200:
        return
    app.token = out['token']
    app.call('GET', '/api/me')
    pause()
    if random.random() < 0.05:                             # 오래 켜 둔 앱: 만료된 토큰으로 한 번 부른다
        app.call('GET', '/api/orders', token='expired-' + no)
    status, stores = app.call('GET', '/api/stores')
    if status != 200 or not stores:
        return
    store = random.choices(stores, weights=[5, 3, 3, 2][:len(stores)] or None)[0]
    status, menus = app.call('GET', f"/api/stores/{store['id']}/menus")
    if status != 200 or not menus:
        return
    pause()
    for menu in random.sample(menus, k=min(len(menus), random.choice((1, 1, 2)))):
        if random.random() < 0.5:
            app.call('GET', f"/api/menus/{menu['id']}")
        app.call('POST', '/api/cart/items', dict(menuId=menu['id'], quantity=random.choice((1, 1, 1, 2))))
    if random.random() < 0.03:
        app.call('GET', '/api/menus/9999')                 # 지워진 메뉴의 링크를 눌렀다
    status, cart = app.call('GET', '/api/cart')
    if status != 200 or not cart['items']:
        return
    if len(cart['items']) > 1 and random.random() < 0.2:
        app.call('DELETE', f"/api/cart/items/{cart['items'][-1]['id']}")
    coupon = None
    if random.random() < 0.4:
        if random.random() < 0.3:
            app.call('POST', '/api/coupons/redeem', dict(code=random.choice(CODES)))
        status, coupons = app.call('GET', '/api/coupons')
        usable = [c for c in coupons or [] if not c['used']] if status == 200 else []
        coupon = random.choice(usable)['id'] if usable and random.random() < 0.7 else None
    pause()
    at = (datetime.datetime.now() + datetime.timedelta(minutes=random.choice((10, 15, 20, 30)))).strftime('%H:%M')
    status, order = app.call('POST', '/api/orders', dict(payMethod=random.choice(('CARD', 'CARD', 'PAYROLL')), couponId=coupon, pickupTime=at))
    if status != 201:
        return
    oid = order['id']
    if random.random() < 0.06:
        app.call('POST', f'/api/orders/{oid}/cancel')      # 마음이 바뀌었다
        return
    with lock:
        ready.append(oid)
    app.call('GET', '/api/orders')
    if random.random() < 0.08:
        app.call('POST', f'/api/orders/{oid}/pickup')      # 준비되기 전에 수령을 눌렀다 (409)
    if random.random() < 0.03:
        app.call('GET', f'/api/orders/{oid + 5000}')       # 없는 주문
    for _ in range(12):                                    # 준비됐다는 알림을 기다린다
        pause()
        status, order = app.call('GET', f'/api/orders/{oid}')
        if status != 200 or order['status'] == 'READY':
            break
    status, notes = app.call('GET', '/api/notifications')
    for n in (notes or [])[:2] if status == 200 else []:
        if not n['read']:
            app.call('POST', f"/api/notifications/{n['id']}/read")
    if order and order.get('status') == 'READY':
        app.call('POST', f'/api/orders/{oid}/pickup')
    elif random.random() < 0.3:
        app.call('POST', f'/api/orders/{oid}/cancel')      # 기다리다 취소를 눌렀다. 조리가 시작됐으면 409


def kitchen(args, stop, pause):
    """주방 화면: 들어온 주문을 조리 중 → 수령 대기로 넘긴다."""
    app = App(args, 'kitchen')
    while not stop.is_set():
        with lock:
            batch = ready[:4]
            del ready[:4]
        for oid in batch:
            app.call('POST', f'/api/staff/orders/{oid}/status', dict(status='PREPARING'), token=None, headers={'X-Staff-Key': args.staff_key})
        pause()
        for oid in batch:
            app.call('POST', f'/api/staff/orders/{oid}/status', dict(status='READY'), token=None, headers={'X-Staff-Key': args.staff_key})
        pause()


def play(args):
    stop, end = threading.Event(), time.time() + args.minutes * 60
    pause = lambda: time.sleep(random.uniform(0.3, 1.2) / args.speed)

    args.users = max(1, min(args.users, len(MEMBERS)))
    seats = [MEMBERS[i::args.users] for i in range(args.users)]          # 같은 사번으로 두 곳에서 동시에 주문하지 않게 자리마다 사번을 나눈다

    def guest(members):
        while time.time() < end:
            try:
                visit(args, pause, members)
            except (KeyError, TypeError):                  # 서버가 응답 꼴을 바꿨거나 죽었다: 이 손님은 그만두고 다음 손님
                pass
            time.sleep(random.uniform(0.5, 2.5) / args.speed)

    cook = threading.Thread(target=kitchen, args=(args, stop, pause), daemon=True)
    cook.start()
    guests = [threading.Thread(target=guest, args=(seats[i],), daemon=True) for i in range(args.users)]
    print(f'{args.base} 로 {args.minutes:g}분 동안 손님 {args.users}명이 주문합니다. 끝내려면 Ctrl+C.')
    for g in guests:
        g.start()
    try:
        while any(g.is_alive() for g in guests):
            time.sleep(5)
            with lock:
                print('  지금까지  ' + '  '.join(f"{'응답 없음' if c == 0 else c}×{n}" for c, n in sorted(counts.items())))
    except KeyboardInterrupt:
        pass
    stop.set()
    with lock:
        total = sum(counts.values())
        print(f'보낸 요청 {total}건: ' + '  '.join(f"{'응답 없음' if c == 0 else c}×{n}" for c, n in sorted(counts.items())))
    if args.capture:
        print(f'앱 쪽 기록: {args.capture}')


def usual_visit(oid, hour):
    """평소의 손님 한 명이 남기는 요청들: [(요청, 상태 코드)]. visit() 이 보내는 것과 같은 순서 · 같은 비율로 지어낸다."""
    r, store = random.random, random.choices((1, 2, 3, 4), weights=(5, 3, 3, 2))[0]
    steps = [('POST /api/auth/login', 401 if r() < 0.04 else 200)]
    if steps[0][1] != 200:
        return steps, False
    steps.append(('GET /api/me', 200))
    if r() < 0.05:
        steps.append(('GET /api/orders', 401))                      # 만료된 토큰
    steps += [('GET /api/stores', 200), (f'GET /api/stores/{store}/menus', 200)]
    sold_out = store == 3 and hour >= 13 and r() < 0.5              # 샐러드 바는 오후에 동난다
    for _ in range(random.choice((1, 1, 2))):
        if r() < 0.5:
            steps.append((f'GET /api/menus/{store * 3 + random.randint(-2, 1)}', 200))
        steps.append(('POST /api/cart/items', 409 if sold_out else 201))
    if r() < 0.03:
        steps.append(('GET /api/menus/9999', 404))
    steps.append(('GET /api/cart', 200))
    if sold_out:
        return steps, False
    if r() < 0.4:
        if r() < 0.3:
            steps.append(('POST /api/coupons/redeem', random.choice((201, 201, 409, 404))))
        steps.append(('GET /api/coupons', 200))
    steps.append(('POST /api/orders', 422 if r() < 0.015 else 409 if r() < 0.01 else 201))
    if steps[-1][1] != 201:
        return steps, False
    if r() < 0.06:
        return steps + [(f'POST /api/orders/{oid}/cancel', 200)], False
    steps.append(('GET /api/orders', 200))
    if r() < 0.08:
        steps.append((f'POST /api/orders/{oid}/pickup', 409))       # 준비되기 전에 수령을 눌렀다
    if r() < 0.03:
        steps.append((f'GET /api/orders/{oid + 5000}', 404))
    steps += [(f'GET /api/orders/{oid}', 200)] * random.randint(2, 5) + [('GET /api/notifications', 200)]
    steps += [(f'POST /api/notifications/{oid * 2 + i}/read', 204) for i in range(random.randint(0, 2))]
    steps.append((f'POST /api/orders/{oid}/pickup', 200) if r() < 0.9 else (f'POST /api/orders/{oid}/cancel', 409))
    return steps, True


def history(args):
    """지난 며칠 치 접속 로그를 지어낸다. 서버가 남기는 것과 같은 형식(Tomcat combined)이고, 내용은 '평소'의 모습이다:
    대부분 정상이고, 틀린 PIN · 만료된 토큰 · 없는 주문 · 품절 · 준비 전 수령 같은 늘 나는 오류가 조금 섞여 있다."""
    os.makedirs(args.out, exist_ok=True)
    tz = time.strftime('%z')
    today = datetime.date.today()
    for back in range(args.history, 0, -1):
        day, lines, oid = today - datetime.timedelta(days=back), [], 100 + back * 1000
        for hour, n in ((8, 6), (9, 12), (10, 24), (11, 70), (12, 60), (13, 24), (14, 10), (15, 8), (16, 5), (17, 4)):
            for _ in range(int(n * random.uniform(0.8, 1.2))):
                t = datetime.datetime.combine(day, datetime.time(hour, random.randint(0, 54), random.randint(0, 59)))
                ua, oid = UA[random.choice(('ios', 'ios', 'android'))], oid + 1
                steps, cooked = usual_visit(oid, hour)
                for i, (req, code) in enumerate(steps):
                    lines.append((t + datetime.timedelta(seconds=i * 4), req, code, ua))
                if cooked:                                           # 주방 화면이 조리 중 · 수령 대기로 넘긴다
                    lines.append((t + datetime.timedelta(seconds=40), f'POST /api/staff/orders/{oid}/status', 200, UA['kitchen']))
                    lines.append((t + datetime.timedelta(seconds=70), f'POST /api/staff/orders/{oid}/status', 200, UA['kitchen']))
        path = os.path.join(args.out, f'access_log.{day.isoformat()}.log')
        with open(path, 'w', encoding='utf-8') as fh:
            for t, req, code, ua in sorted(lines):
                fh.write(f'127.0.0.1 - - [{t.strftime("%d/%b/%Y:%H:%M:%S")} {tz}] "{req} HTTP/1.1" {code} {random.randint(40, 900)} "-" "{ua}"\n')
        stamp = time.mktime((day + datetime.timedelta(days=1)).timetuple()) - 60          # 그날 밤에 닫힌 파일처럼 보이게
        os.utime(path, (stamp, stamp))
        print(f'지어낸 접속 로그: {path}  ({len(lines)}줄)')


ap = argparse.ArgumentParser()
ap.add_argument('--base', default='http://localhost:8080')
ap.add_argument('--minutes', type=float, default=2)
ap.add_argument('--users', type=int, default=6)
ap.add_argument('--speed', type=float, default=1.0, help='손님이 움직이는 빠르기 (2 면 두 배 빨리)')
ap.add_argument('--capture', help='앱 쪽에서 본 기록을 남길 파일 (한 줄에 JSON 하나)')
ap.add_argument('--staff-key', default='local-demo')
ap.add_argument('--history', type=int, default=0, help='서버를 부르지 않고 지난 N일 치 접속 로그를 지어낸다')
ap.add_argument('--out', default='server/order-server/logs')
ap.add_argument('--seed', type=int)
args = ap.parse_args()
if args.seed is not None:
    random.seed(args.seed)
history(args) if args.history else play(args)

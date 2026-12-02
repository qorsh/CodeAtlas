#!/usr/bin/env python3
"""급여공제 시스템(레거시)을 흉내 낸다. 결제 서버가 급여공제로 결제할 때 부르는 곳이다.

  python3 tools/payroll_stub.py                  # 8082 번에서 받는다
  python3 tools/payroll_stub.py --fail 0.3       # 공제 요청 열 번에 세 번은 503 으로 거절한다 (레거시가 불안정한 상황)

실제 급여공제 시스템은 소스가 없는 남의 시스템이라는 설정이다. 그래서 이 파일은 지도에 올리지 않는다
(CodeAtlas 에는 server · lunch-ios · lunch-android 만 넣고, 급여공제는 '레거시'로 등록한다).
"""
import argparse
import itertools
import json
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ap = argparse.ArgumentParser()
ap.add_argument('--port', type=int, default=8082)
ap.add_argument('--fail', type=float, default=0.0, help='공제 요청을 거절할 비율 (0 ~ 1)')
args = ap.parse_args()
numbers = itertools.count(1)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body=None):
        data = json.dumps(body, ensure_ascii=False).encode() if body is not None else b''
        self.send_response(code)
        if data:
            self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.path != '/payroll/deductions':
            return self.reply(404)
        if random.random() < args.fail:
            return self.reply(503, dict(accepted=False))
        self.reply(201, dict(deductionId=f'D-{next(numbers):05d}', accepted=True))

    def do_DELETE(self):
        self.reply(204 if self.path.startswith('/payroll/deductions/') else 404)

    def log_message(self, fmt, *a):
        print('급여공제  ' + fmt % a)


print(f'급여공제 흉내: http://localhost:{args.port}  (거절 비율 {args.fail:g})  끝내려면 Ctrl+C')
try:
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
except KeyboardInterrupt:
    pass

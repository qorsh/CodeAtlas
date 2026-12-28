"""HTTP 200 안의 실패: 기록에 적힌 결과 코드를 읽어 성공 · 실패 · 모름으로 가른다(atlas.config.json 의 runtime.results).

  "runtime": {"results": {"fields": ["resultCode", "header.code"], "success": ["0000"], "others": "failure"}}

  fields    결과 코드가 든 칸. JSON 한 줄이면 점으로 이은 길(응답 본문을 함께 적은 기록이면 본문 안에서도 찾는다), 표(CSV)면 열 이름
  regex     JSON 도 표도 아닌 줄에서 찾는 글자꼴. (?P<result>…) 가 결과 코드다
  applog    앱 로그에서 찾는 글자꼴. (?P<path>…) 와 (?P<result>…) 가 있어야 하고, (?P<method>…) · (?P<status>…) · (?P<id>…) 는 있으면 쓴다
  success · failure   성공값 · 실패값의 목록. 한쪽만 적어도 된다. * 를 쓸 수 있다("E*"). 대소문자를 가린다
  others    적지 않은 값을 어떻게 볼지: "unknown"(기본. 세지 않고 알린다) · "failure" · "success"
  show      값을 그대로 적어도 되는 꼴("W*"). 아래의 까닭으로 가려진 값을 보고 싶을 때 적는다
  systems · paths     이 규칙을 쓸 시스템과 API 경로. 서비스마다 결과 코드가 다르면 규칙을 목록으로 여러 개 적는다. 먼저 맞는 것을 쓴다

설정이 없으면 아무것도 읽지 않는다. 칸 이름이 그럴듯하다고 짐작해서 세지 않는다.
남기는 것은 결과 코드의 값과 횟수뿐이고, 값은 설정에 적은 것만 남긴다. 칸을 잘못 적으면 그 칸에 토큰이나 사용자 ID 가 들어 있을 수 있어서다.
  · 글자 그대로 적은 값("E102")은 그대로 남긴다
  · 꼴로 적은 것("E*")은 * 자리가 네 자리까지의 숫자이고 가짓수가 많지 않을 때만 남긴다
  · 나머지(적지 않은 값, * 하나로 적은 것)는 세기만 하고 값 자리에 '*' 를 적는다
"""
import difflib
import fnmatch
import json
import re

CODE_SHAPE = re.compile(r'[A-Za-z0-9_.\-]{1,24}')
KINDS_MAX = 12               # 글자 그대로 적지 않은 값이 이보다 여러 가지면 결과 코드 칸이 아닐 수 있다고 보고 값을 적지 않는다
KEYS = ('fields', 'regex', 'applog', 'success', 'failure', 'others', 'show', 'systems', 'paths')
URLISH = re.compile(r'(?:https?:/|(?<![^\s"\'=\[(:,;|]))/[^\s"\'|,;?]*(?:\?[^\s"\'|]*)?')      # 글 한 줄에서 주소로 보이는 자리. 그 안의 값(?rc=E1)은 부른 쪽이 적은 것이다
NO_BODY = (204, 205)         # 본문이 없는 응답. 결과 코드가 없는 것이 당연하다
VERBS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS')
HELP = '예: "runtime": {"results": {"fields": ["resultCode"], "success": ["0000"], "others": "failure"}}'


def as_text(v):
    """칸의 값 → 견줄 글. 묶음(사전 · 목록)과 빈 값은 None."""
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (int, float)):
        return str(v)
    return v.strip() or None if isinstance(v, str) else None


def dig(o, path):
    """점으로 이은 길을 따라간 값. 칸 이름의 대소문자는 가리지 않는다. 글로 적힌 JSON 은 풀어서 들어간다."""
    if isinstance(o, dict) and as_text(next((v for k, v in o.items() if str(k).lower() == path), None)) is not None:      # 이름 자체에 점이 든 칸
        return next(v for k, v in o.items() if str(k).lower() == path)
    for step in path.split('.'):
        if isinstance(o, str) and o.lstrip()[:1] in '{[':
            try:
                o = json.loads(o)
            except ValueError:
                return None
        if isinstance(o, list) and step.isdigit():
            o = o[int(step)] if int(step) < len(o) else None
        elif isinstance(o, dict):
            o = next((v for k, v in o.items() if str(k).lower() == step), None)
        else:
            return None
    return o


class Results:
    def __init__(self, cfg, path_match):
        rows = (cfg.get('runtime') or {}).get('results')
        rows = [rows] if isinstance(rows, dict) else rows or []
        if not isinstance(rows, list):
            raise SystemExit('runtime.results 는 규칙 하나나 규칙의 목록으로 적습니다. ' + HELP)
        self.sure, self.kinds, self.unsure = set(), {}, []      # 따라 읽는 동안 창이 바뀌어도 이미 본 것은 기억한다
        self.rules, self.path_match, ids = [], path_match, {s['id'] for s in cfg.get('systems', [])} | {x['id'] for x in cfg.get('external', [])}
        for i, r in enumerate(rows):
            where = f'runtime.results 의 {i + 1}번째 규칙'
            if not isinstance(r, dict):
                raise SystemExit(f'{where}이 {{…}} 꼴이 아닙니다. ' + HELP)
            for k in r:
                if k not in KEYS and not str(k).startswith('_'):
                    near = difflib.get_close_matches(str(k).lower(), KEYS, 1, 0.6)
                    raise SystemExit(f"{where}에 모르는 칸이 있습니다: {k}" + (f" ({near[0]} 을(를) 적으려던 것인가요?)" if near else '') + f". 쓸 수 있는 칸: {' · '.join(KEYS)}")
            many = lambda k: [x for x in (as_text(v) for v in (r.get(k) if isinstance(r.get(k), list) else [] if r.get(k) is None else [r[k]])) if x is not None]
            rule = dict(fields=[f.lower() for f in many('fields')], success=many('success'), failure=many('failure'), show=many('show'), others=r.get('others', 'unknown'), systems=set(many('systems')), paths=many('paths'))
            if not rule['success'] and not rule['failure']:
                raise SystemExit(f'{where}에 성공값(success)이나 실패값(failure)의 목록이 없습니다. ' + HELP)
            both = set(rule['success']) & set(rule['failure'])
            if both:
                raise SystemExit(f"{where}: 같은 값이 성공과 실패에 모두 적혀 있습니다: {', '.join(sorted(both))}")
            if rule['others'] not in ('unknown', 'failure', 'success'):
                raise SystemExit(f'{where}의 others 는 unknown · failure · success 가운데 하나입니다.')
            if rule['systems'] - ids:
                raise SystemExit(f"{where}에 적힌 시스템이 없습니다: {', '.join(sorted(rule['systems'] - ids))}")
            for key, need in (('regex', ('result',)), ('applog', ('path', 'result'))):
                word = r.get(key)
                try:
                    rule[key] = re.compile(word) if word else None
                except (re.error, TypeError) as e:
                    raise SystemExit(f'{where}의 {key} 글자꼴을 읽지 못했습니다: {e}')
                if rule[key] and not set(need) <= set(rule[key].groupindex):
                    raise SystemExit(f"{where}의 {key} 에는 " + ' · '.join(f'(?P<{n}>…)' for n in need) + ' 가 있어야 합니다.')
            if not (rule['fields'] or rule['regex'] or rule['applog']):
                raise SystemExit(f'{where}에 결과 코드를 찾는 곳(fields · regex · applog)이 없습니다. ' + HELP)
            self.rules.append(rule)

    def __bool__(self):
        return bool(self.rules)

    # ── 기록 한 줄에서 꺼내기: 규칙마다 하나씩 [값|None, …] ──
    def of_json(self, o, body=None, line=None):
        """JSON 한 줄. body 는 그 줄에 적힌 응답 본문이다(읽기만 하고 남기지 않는다)."""
        out = []
        for r in self.rules:
            v = next((t for box in (o, body) if box is not None for f in r['fields'] for t in [as_text(dig(box, f))] if t is not None), None)
            out.append(v if v is not None or line is None else self.of_line(r, line))
        return out

    @staticmethod
    def find(rx, line):
        """글 한 줄에서 결과 코드의 짝을 고른다. 요청 주소 안에 든 것(?rc=E1)은 부른 쪽이 적은 글자라 보지 않고, 남은 짝의 값이 서로 다르면 고르지 않는다."""
        hits = [m for m in rx.finditer(line) if m.group('result') is not None]
        if hits:
            urls = [u.span() for u in URLISH.finditer(line)]
            hits = [m for m in hits if not any(a <= m.start('result') < b for a, b in urls)]
        return hits[0] if len({m.group('result').strip() for m in hits}) == 1 else None

    def of_line(self, rule, line):
        m = self.find(rule['regex'], line) if rule['regex'] else None
        return as_text(m.group('result')) if m else None

    def of_text(self, line, given=None):
        """글 한 줄. given 은 접속 로그의 글자꼴(--regex)에 result 이름이 있을 때 그 값이다."""
        return [as_text(given) if given else self.of_line(r, line) for r in self.rules]

    def columns(self, cells):
        """표의 머리줄 → 규칙마다 몇 번째 칸인가."""
        low = [c.strip().lower() for c in cells]
        return [next((low.index(f) for f in r['fields'] if f in low), None) for r in self.rules]

    def of_applog(self, line, keys=None):
        """앱 로그 한 줄 → dict(method, path, status, id, rv). 규칙의 applog 글자꼴에 맞거나, JSON 한 줄에 경로와 결과 코드 칸이 함께 있을 때만. 아니면 None.
        keys 는 JSON 한 줄에서 경로 · 메서드 · 상태 코드가 든 칸의 이름들이다(접속 로그와 같다)."""
        rv, got, o = [None] * len(self.rules), {}, None
        if keys and line.lstrip().startswith('{') and any(r['fields'] for r in self.rules):
            try:
                o = json.loads(line)
            except ValueError:
                o = None
        for i, r in enumerate(self.rules):
            m = r['applog'].search(line) if r['applog'] else None
            if m:
                sure = self.find(r['applog'], line)
                m = sure or m
                rv[i] = as_text(m.group('result')) if sure else None
                got = got or {k: v for k, v in m.groupdict().items() if v}
            elif isinstance(o, dict):
                rv[i] = next((t for f in r['fields'] for t in [as_text(dig(o, f))] if t is not None), None)
        if not got and isinstance(o, dict) and any(v is not None for v in rv):
            low = {}
            for k, v in o.items():
                for k2, v2 in (v.items() if isinstance(v, dict) else [(k, v)]):
                    low.setdefault(str(k2).lower(), v2)
            verb = next((str(low[k]).upper() for k in keys['method'] if str(low.get(k)).upper() in VERBS), '')      # 앱 로그의 method 는 자바 메서드 이름일 때가 많다
            got = dict(path=next((low[k] for k in keys['path'] if isinstance(low.get(k), str) and '/' in low[k]), None), method=verb, status=next((as_text(low[k]) for k in keys['status'] if low.get(k) is not None), None))
        if not got.get('path'):
            return None
        st = str(got.get('status') or '')
        verb = str(got.get('method') or '').upper()
        return dict(method=verb if verb in VERBS else '', path=str(got['path']), code=int(st) if re.fullmatch(r'0|[1-5]\d{2}', st) else None, id=got.get('id') or '', rv=rv)

    # ── 가르기 ──
    def judge(self, values, route, path, code=None, verb='', app=False, near=None):
        """(규칙 번호, 'ok' · 'fail' · 'unknown' · 'missing', 값, 맞은 꼴). 이 요청에 쓸 규칙이 없으면 None.
        near: 지도의 API 와 짝을 맺지 못한 요청이 닿았을 만한 시스템들을 묻는 함수. 시스템을 정해 둔 규칙은 그 시스템들이 모두 규칙 안에 있을 때만 쓰고,
        그렇지 않으면 쓸 수 있는지 모른다. 그 규칙들로 보아 성공이 아닌 값은 버리지 않고 모르는 값으로 둔다."""
        maybe = None
        for i, r in enumerate(self.rules):
            loose = False
            if r['systems'] and route:
                if route['sys'] not in r['systems']:
                    continue
            elif r['systems']:
                ids = near() if near else []
                loose = not ids or not set(ids) <= r['systems']
            if r['paths'] and not (self.path_match(path, r['paths']) or route and self.path_match(route['route'].split(' ', 1)[-1], r['paths'])):
                continue
            v = (values or [None] * len(self.rules))[i]
            if loose:
                st, pat = self.sort(r, v) if v is not None else ('ok', '')
                maybe = maybe or (None if st == 'ok' else (i, 'unknown', v, pat))
                continue
            if maybe:
                break                                     # 앞의 규칙이 맞는 것인지 모르므로 뒤의 규칙으로 정하지 않는다
            if v is None:
                if code is not None and (code in NO_BODY or not 200 <= code < 300) or verb == 'HEAD':
                    return None                           # 본문이 없는 응답(204 · 304)과 다른 주소로 보내는 응답(302)에는 결과 코드가 없다
                if not app and r['applog'] and not r['fields'] and not r['regex']:
                    continue                              # 앱 로그에서만 찾는 규칙이다. 접속 로그에 값이 없다고 알리지 않는다
                return i, 'missing', '', ''
            st, pat = self.sort(r, v)
            return i, st, v, pat
        return maybe

    @staticmethod
    def sort(r, v):
        """규칙 하나로 값을 가른다: ('ok' · 'fail' · 'unknown', 맞은 꼴)."""
        for st, pats in (('fail', r['failure']), ('ok', r['success'])):
            if v in pats:
                return st, v
        for st, pats in (('fail', r['failure']), ('ok', r['success'])):
            hit = next((p for p in pats if '*' in p and fnmatch.fnmatchcase(v, p)), None)
            if hit:
                return st, hit
        return dict(failure='fail', success='ok', unknown='unknown')[r['others']], ''

    def shown(self, i, v, pat):
        """이 값을 그대로 적어도 되는가. 설정에 글자 그대로 적은 값이거나, 적은 꼴(E*)의 * 자리가 짧은 숫자뿐이고 그런 값의 가짓수가 많지 않을 때만."""
        r = self.rules[i]
        if not v or not CODE_SHAPE.fullmatch(v):
            return False
        if v in r['success'] or v in r['failure'] or v in r['show']:
            return True
        if len(self.kinds.get(i, ())) > KINDS_MAX:
            return False
        return any(re.search(r'[A-Za-z0-9]', p) and re.fullmatch(r'\d{1,4}'.join(re.escape(x) for x in p.split('*')), v) for p in ([pat] if '*' in pat else []) + [p for p in r['show'] if '*' in p])

    def mark(self, events):
        """사건마다 화면에 줄 코드(ck)를 정한다. 200 안의 실패는 '200!값', 모르는 값은 '200?값', 값이 없으면 '200~'. 그대로 적지 않는 값은 '*' 다(shown)."""
        for e in events:
            if e.get('res'):
                i, st, v, pat = e['res']
                if pat:
                    self.sure.add(i)
                if v and v != pat and len(self.kinds.setdefault(i, set())) <= KINDS_MAX:
                    self.kinds[i].add(v)
        for e in events:
            if not e.get('res'):
                e.pop('ck', None)
                continue
            i, st, v, pat = e['res']
            http = '' if e['code'] is None else str(e['code'])
            e['ck'] = (e['code'] if e['code'] is not None else 'ok') if st == 'ok' else http + ('~' if st == 'missing' else ('!' if st == 'fail' else '?') + (v if self.shown(i, v, pat) else '*'))
        self.unsure = [i for i in self.kinds if i not in self.sure or len(self.kinds[i]) > KINDS_MAX]
        return events

    def note(self, events):
        """요약에 적을 수: 결과 코드를 본 요청 가운데 성공 · 실패 · 모름 · 없음."""
        out, ex = dict(ok=0, fail=0, unknown=0, missing=0), {}
        for e in events:
            if e.get('res') and e['r'] is not None:
                st, n = e['res'][1], e.get('n', 1)
                out[st] += n
                if st == 'unknown':
                    k = str(e['ck']).split('?', 1)[-1]
                    ex[k] = ex.get(k, 0) + n
        if ex:
            out['unknown_ex'] = sorted(ex.items(), key=lambda x: (-x[1], x[0]))[:KINDS_MAX]
        if any(e.get('res') for e in events) and self.unsure:
            out['unsure'] = 1                             # 설정에 적은 값이 하나도 안 나왔거나 값이 너무 여러 가지다: 칸을 잘못 적었을 수 있다
        return out


def failed(e):
    return bool(e.get('res')) and e['res'][1] == 'fail'


def weight(e, abnormal):
    """한 요청이 여러 줄에 남았을 때 어느 줄을 그 요청의 것으로 볼지: 무거운 쪽. 응답 없음 · 5xx > 200 안의 실패 > 4xx > 모르는 값 > 성공 > 결과 코드 없음."""
    c, st = e['code'], (e.get('res') or (0, ''))[1]
    if c is not None and (c == 0 or c >= max(abnormal, 500)):
        return 6
    return 5 if st == 'fail' else 4 if c is not None and c >= abnormal else dict(unknown=3, ok=2, missing=1).get(st, 0)

"""분석 엔진 · 규칙 팩 실행. 프레임워크 지식은 rules/*.json 에 데이터로 있고, 여기는 그것을 사실(facts)에 적용해 접점을 낼 뿐이다.

규칙 종류
  annotation       멤버에 붙은 어노테이션 → API 제공/호출 (Spring, NestJS, FastAPI, Retrofit, JAX-RS …)
  call             문자열을 인자로 받는 호출 → API 제공/호출, 메시지 발행/구독 (Express, axios, fetch, requests, Kafka …)
                   lit_method: "POST /x" 처럼 문자열에 메서드가 함께 적힌 꼴 · handler: 마지막 인자로 넘긴 처리 메서드에 라우트를 붙인다
  code / text      정규식. code 는 주석·문자열을 지운 코드에, text 는 주석만 지운 글에 적용 → DB 접근 등
  unit-annotation  유닛에 붙은 어노테이션 → 테이블 제공 (JPA @Entity/@Table …)
  unit-text        유닛 원문 정규식 → 테이블 제공 (SQLAlchemy __tablename__ …)
  service          외부·기기 서비스 사용 흔적
  status           응답 상태 코드를 내려주는 자리 (http.Error, HTTPException, res.status …). 정규식의 첫 묶음이 코드 숫자나 이름이다.
                   map: 묶음 값 → 코드 표 · unit: 타입 선언에 붙은 것이면 그 타입(예외 클래스)의 코드로 삼는다
  heuristic        이름으로 부르는 내장 휴리스틱 (프레임워크 없이 경로 문자열을 직접 쓰는 클라이언트용)
모든 접점에는 만든 규칙 이름이 남는다.
"""
http_cands = []    # 호출하는 API 후보: [unit, member|None, method, path, rule, 코드 위치]
db_access = []     # DB 접근: [unit, member|None, 'prisma'|'sql'|'name', 테이블 이름, 'r'|'w', rule]
table_ports = []   # 테이블 제공: [unit, 테이블 이름, rule]
other_ports = []   # 그 밖의 접점(메시지 토픽 등): [kind, 'provide'|'consume', key, unit, member|None, rule]
svc_hits = {}      # 서비스 id -> {unit: 횟수}
rule_hits = Counter()
_hosts = '|'.join(re.escape(h) for h in OPTS.get('api_hosts', []))


# ── 응답 상태 코드: 이름 ↔ 숫자 ──
STATUS_NAMES = {
    'OK': 200, 'CREATED': 201, 'ACCEPTED': 202, 'NOCONTENT': 204, 'MOVEDPERMANENTLY': 301, 'FOUND': 302, 'SEEOTHER': 303, 'NOTMODIFIED': 304,
    'TEMPORARYREDIRECT': 307, 'PERMANENTREDIRECT': 308, 'BADREQUEST': 400, 'UNAUTHORIZED': 401, 'PAYMENTREQUIRED': 402, 'FORBIDDEN': 403,
    'NOTFOUND': 404, 'METHODNOTALLOWED': 405, 'NOTACCEPTABLE': 406, 'REQUESTTIMEOUT': 408, 'CONFLICT': 409, 'GONE': 410, 'PRECONDITIONFAILED': 412,
    'PAYLOADTOOLARGE': 413, 'REQUESTENTITYTOOLARGE': 413, 'UNSUPPORTEDMEDIATYPE': 415, 'IMATEAPOT': 418, 'UNPROCESSABLEENTITY': 422,
    'UNPROCESSABLECONTENT': 422, 'LOCKED': 423, 'TOOMANYREQUESTS': 429, 'INTERNALSERVERERROR': 500, 'INTERNALSERVER': 500, 'NOTIMPLEMENTED': 501,
    'BADGATEWAY': 502, 'SERVICEUNAVAILABLE': 503, 'GATEWAYTIMEOUT': 504, 'HTTPVERSIONNOTSUPPORTED': 505,
}
# 이름으로 어림할 때 쓰는 낱말. 위에서부터 먼저 맞는 것을 쓴다.
STATUS_GUESS = [(r'NotFound|NoSuch|Missing', 404), (r'Unauthori[sz]ed|Unauthenticated|InvalidToken|TokenExpired|SessionExpired', 401),
                (r'Forbidden|AccessDenied|PermissionDenied|NotAllowed', 403), (r'Conflict|Duplicate|AlreadyExists?|AlreadyUsed', 409),
                (r'TooManyRequests|RateLimit|Throttl', 429), (r'Unprocessable', 422), (r'BadRequest|Invalid|Validation|Illegal(Argument|State)?|Malformed', 400),
                (r'Timeout|TimedOut', 504), (r'Unavailable|Overloaded', 503)]


def status_of(name):
    """HttpStatus.NOT_FOUND · StatusNotFound · NotFoundException · HTTP_404_NOT_FOUND · 404 → 404. 모르면 None."""
    name = (name or '').split('.')[-1]
    m = re.fullmatch(r'(?:HTTP_|SC_|Status)?(\d{3})(?:_\w+)?', name)
    if m:
        return int(m.group(1)) if 100 <= int(m.group(1)) <= 599 else None
    key = re.sub(r'^(HTTP_|SC_|Status|Http)', '', name)
    key = re.sub(r'(Exception|Error)$', '', key)
    return STATUS_NAMES.get(re.sub(r'[^A-Za-z]', '', key).upper())


def status_guess(name):
    for pat, code in STATUS_GUESS:
        if re.search(pat, name):
            return code
    return None


def _sub(tpl, m):
    return re.sub(r'\$(\d)', lambda g: m.group(int(g.group(1))) or '', tpl)


def _op(spec, m, before=''):
    if isinstance(spec, str):
        return spec
    word = m.group(spec['group'])
    if 'write_prefix' in spec:
        return 'w' if word.startswith(tuple(spec['write_prefix'])) else 'r'
    if 'read' in spec:
        return 'r' if word in spec['read'] and not (spec.get('unless_before') and spec['unless_before'] in before) else 'w'
    return 'r'


def _ann_values(an, spec):
    """어노테이션에서 경로 값들을 꺼낸다. spec: 'pos0' 또는 이름 인자 목록."""
    if spec in (None, 'pos0'):
        vals = an['pos'][:] or [v for k in ('value', 'path') for v in an['kw'].get(k, [])]
        return vals
    return [v for k in spec for v in an['kw'].get(k, [])] or an['pos'][:]


def _join(prefix, path):
    return '/' + '/'.join(x for x in (prefix.strip('/'), path.strip('/')) if x)


def rule_annotation(R, rid, i, u, fi, items):
    names, rx = R.get('names', {}), re.compile(R['match']) if R.get('match') else None
    prefix, P, hit = '', R.get('prefix'), []
    if P:
        hit = [an for an in u.get('anns', []) if an['name'].split('.')[-1] in P['names']]
        if not hit and P.get('required'):
            return
        if hit:
            prefix = (_ann_values(hit[0], P.get('path')) or [''])[0]
            hit[0]['_used'] = 1
            if R.get('unit_kind'):
                u['kind'] = R['unit_kind']
    if R.get('prefix_call'):       # router = APIRouter(prefix="/payments") 처럼 호출 인자로 주어지는 접두 경로
        C = R['prefix_call']
        for sc in u.get('scalls', []):
            if sc['chain'] and sc['kw'] == C['kw'] and re.search(C['match'], sc['chain']):
                prefix = sc['lit']
    for mi, m in enumerate(u['members']):
        for an in m.get('anns', []):
            short, method = an['name'].split('.')[-1], None
            if short in names:
                method = names[short]
            elif rx:
                mm = rx.search(an['name'])
                method = _sub(R.get('method', '$1'), mm).upper() if mm else None
            if not method or (R.get('unread_only') and an.get('_used')):       # unread_only: 다른 규칙이 이미 읽은 자리는 건드리지 않는다(화면에서 만든 규칙)
                continue
            methods = [method]
            if method == '*':      # 메서드가 인자로 주어지는 꼴: methods=["POST"], method = RequestMethod.POST
                named = [v.upper() for k in ('methods', 'method') for v in an['kw'].get(k, [])]
                mm = re.findall(r'\b(GET|POST|PUT|PATCH|DELETE)\b', an['raw'])
                methods = named or mm or ['ALL']
            paths = _ann_values(an, R.get('path'))
            if R.get('path_from'):
                paths = [v for o in m['anns'] if o['name'].split('.')[-1] in R['path_from'] for v in _ann_values(o, None)]
                for o in m['anns']:
                    if o['name'].split('.')[-1] in R['path_from']:
                        o['_used'] = 1
            if R.get('require_path') and not paths:
                continue
            if R.get('require') == 'path-or-prefix' and not paths and not hit:       # 경로가 메서드에도 클래스에도 없으면 이 규칙이 읽을 것이 아니다 (같은 이름의 어노테이션을 쓰는 다른 라이브러리)
                continue
            an['_used'] = 1
            for method in methods:
                for path in paths or ['']:
                    rule_hits[rid] += 1
                    if R.get('kind', 'http') != 'http':
                        other_ports.append([R['kind'], R['role'], path, i, mi, rid])
                        continue
                    full = _join(prefix, path)
                    if R['role'] == 'provide':
                        routes.append(dict(method=method, path=full, unit=i, member=mi, rule=rid))
                        m.setdefault('route', f'{method} {full}')
                    else:
                        items.append((an['a'], 'http', [i, mi, method, full, rid]))
                    if R.get('unit_kind'):
                        u['kind'] = R['unit_kind']


_HANDLER = re.compile(r'^((?:[A-Za-z_$][\w$]*\s*\.\s*)*)([A-Za-z_$][\w$]*)$')


def handler_ref(i, u, fi, sc):
    """라우트를 등록하는 곳과 처리하는 곳이 다를 때(mux.HandleFunc("/x", server.Reserve), router.get('/x', auth, ctrl.list)):
    호출의 마지막 인자가 이름이면 그 이름의 메서드를 가진 유닛을 찾아 (유닛, 멤버)를 돌려준다. 못 찾거나 여럿이면 None."""
    code, j, depth, last = fi['code'], sc['end'], 0, sc['end']
    while j < len(code) and j < sc['end'] + 400:
        c = code[j]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            if depth == 0:
                break
            depth -= 1
        elif c == ',' and depth == 0:
            last = j + 1
        j += 1
    m = _HANDLER.match(code[last:j].strip()) if j < len(code) and code[j] == ')' and last > sc['end'] else None
    if not m:
        return None
    recv, name = re.sub(r'[\s.]+$', '', m.group(1)).split('.')[-1].strip(), m.group(2)
    if not recv or recv in ('this', 'self'):
        if name in member_names[i]:
            return i, member_names[i][name][0]
    pool = set()
    for t in u['refs']:
        if isinstance(t, int):
            pool.update(family_of(t))
    if not recv:
        pool.update(kt_funcs.get(name, ()))
    having = sorted((t, member_names[t][name][0]) for t in pool if t != i and name in member_names[t])
    if len(having) > 1 and recv:
        r = norm(recv)
        having = [h for h in having if r and (r in norm(units[h[0]]['name']) or norm(units[h[0]]['name'].split('+')[0]) in r)] or having
    return having[0] if len(having) == 1 else None


# ── 기준 주소 상수: BASE_URL = "https://api.example.com" 처럼 이름에 주소를 담아 둔 것 ──
_URL_CONST = re.compile(r'(?<![\w.])([A-Za-z_]\w*)\s*(?::\s*[\w.<>?\[\] ]+?)?\s*[:=]\s*(?:URL\(\s*string:\s*)?[frb]?["\'`](https?://[A-Za-z0-9.\-]+(?::\d{2,5})?)(/[^"\'`\s{}$]*)?["\'`]')
URL_CONSTS = {}        # 이름공간 → {이름: {주소}}
_const_files = set()
for _u in units:
    if _u['file'] and _u['file'] not in _const_files:
        _const_files.add(_u['file'])
        for _m in _URL_CONST.finditer(file_info[_u['file']]['live']):
            URL_CONSTS.setdefault(NS[_u['sys']], {}).setdefault(_m.group(1), set()).add((_m.group(2) + (_m.group(3) or '')).rstrip('/'))
_LEAD = re.compile(r'^(?:\$\{([^{}]*)\}|\{([^{}]*)\}|\$([A-Za-z_]\w*)|\\\(([^()]*(?:\([^()]*\))?[^()]*)\))(?=/)')       # 맨 앞의 ${…} · {…} · $이름 · \\(…). 안에는 이름뿐 아니라 base() 같은 식도 온다


def const_url(name, ns):
    urls = URL_CONSTS.get(ns, {}).get(name.split('.')[-1], ())
    return next(iter(urls)) if len(urls) == 1 else ''


def lead_base(lit, ns):
    """문자열 맨 앞이 기준 주소 변수(`${API}/x` · `{ERP_BASE}/x` · `$BASE_URL/x`)이면, 그 이름의 주소 상수가 하나일 때 주소로 바꾸고 아니면 떼어 낸다.
    `${base()}/x` 처럼 환경에 따라 주소를 고르는 식이 와도 떼어 내고 경로를 살린다(개발·운영 주소가 따로 있는 코드에서 흔한 꼴).
    주소가 붙으면 어느 서버로 가는 호출인지 연결 단계에서 가릴 수 있다."""
    m = _LEAD.match(lit)
    if not m:
        return lit
    name = re.match(r'\s*((?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*)\s*$', next((g for g in m.groups() if g), ''))      # 이름 하나일 때만 상수로 본다. base() 같은 식이면 떼어 내기만 한다
    return (const_url(name.group(1), ns) if name else '') + lit[m.end():]


def rule_call(R, rid, i, u, fi, items):
    rx = re.compile(R['match'])
    http = R.get('kind', 'http') == 'http'
    for sc in u.get('scalls', []):
        if not sc['chain'] or (sc['argi'] or 0) != R.get('arg', 0) or (sc['kw'] and not R.get('allow_kw')):
            continue
        mm = rx.search(sc['chain'])
        lit = lead_base(sc['lit'], NS[u['sys']]) if http and mm else sc['lit']
        if not mm or (R.get('lit') and not re.search(R['lit'], lit)) or (R.get('unread_only') and sc.get('_used')):
            continue
        if sc.get('wrap') and not R.get('allow_wrap', True):
            continue
        lit_method = None
        if R.get('lit_method'):          # "POST /orders" 처럼 문자열 안에 메서드가 함께 적힌 꼴
            lm = re.match(R['lit_method'], lit)
            if lm:
                lit_method, lit = lm.group(1).upper(), lm.group(2)
        key = template_to_path(printf_to_path(lit) if sc.get('wrap') else lit, 'js')
        if R.get('kind', 'http') != 'http':
            other_ports.append([R['kind'], R['role'], key, i, sc['mi'], rid])
            rule_hits[rid] += 1
            sc['_used'] = 1
            continue
        method = R['method_map'].get(mm.group(R.get('method_group', 1))) if R.get('method_map') else _sub(R['method'], mm).upper() if R.get('method') else None
        if not method and R.get('method_near'):
            near = re.search(R['method_near'], fi['live'][sc['end']:sc['end'] + 220].split(');')[0])
            method = near.group(1).upper() if near else None
        method = lit_method or method or R.get('default_method', 'GET')
        sc['_used'] = 1
        if R['role'] == 'provide':
            tu, tm = (handler_ref(i, u, fi, sc) or (i, sc['mi'])) if R.get('handler') else (i, sc['mi'])
            routes.append(dict(method=method, path=_join('', key), unit=tu, member=tm, rule=rid))
            if tm is not None:
                units[tu]['members'][tm].setdefault('route', f"{method} {_join('', key)}")
            if R.get('unit_kind'):
                units[tu]['kind'] = R['unit_kind']
        else:
            items.append((sc['q'], 'http', [i, sc['mi'], method, key, rid]))
        rule_hits[rid] += 1


def rule_regex(R, rid, i, u, fi, items):
    rx, which = re.compile(R['regex']), 'code' if R['type'] == 'code' else 'live'
    for a, b in u['ranges']:
        for m in rx.finditer(fi[which][a:b + 1]):
            pos = a + m.start()
            mi = member_at(u, pos)
            key = _sub(R['key'], m)
            if R.get('kind', 'db') == 'db':
                items.append((pos, 'db', [i, mi, R.get('style', 'name'), key, _op(R.get('op', 'r'), m, fi['live'][max(a, pos - 8):pos]), rid]))
            else:
                other_ports.append([R['kind'], R['role'], key, i, mi, rid])
            rule_hits[rid] += 1


def rule_unit(R, rid, i, u, fi, items):
    if R['type'] == 'unit-annotation':
        hit = [an for an in u.get('anns', []) if an['name'].split('.')[-1] in R['names']]
        if not hit:
            return
        named = [v for an in u['anns'] if an['name'].split('.')[-1] in R.get('name_from', []) for v in an['kw'].get('name', []) + an['pos']]
        table_ports.append([i, named[0] if named else u['name'], rid])
    else:
        m = re.search(R['regex'], unit_text(u, 'live'))
        if not m:
            return
        table_ports.append([i, m.group(1), rid])
    if R.get('unit_kind'):
        u['kind'] = R['unit_kind']
    rule_hits[rid] += 1


def rule_status(R, rid, i, u, fi, items):
    """상태 코드가 적힌 자리를 멤버에 모아 둔다. 문구 붙이기와 예외 클래스 풀기는 engine/status.py 가 한다."""
    rx, which = re.compile(R['regex']), 'live' if R.get('on') == 'src' else 'code'
    for a, b in u['ranges']:
        for m in rx.finditer(fi[which][a:b + 1]):
            raw = next((g for g in m.groups() if g), '')
            code = R['map'].get(raw) if R.get('map') else status_of(raw)
            if not code:
                continue
            pos = a + m.start()
            mi = member_at(u, pos)
            if R.get('unit'):
                if mi is None:
                    u['status'] = code
                continue
            if mi is not None:
                u['members'][mi].setdefault('_st', []).append((code, pos, a + m.end(), 0))
                rule_hits[rid] += 1


def rule_service(R, rid, i, u, fi, items):
    lang = fi['lang']
    key = 'ts' if lang == 'js' else lang
    n = 0
    if key in R.get('code', {}):
        n += len(re.findall(R['code'][key], unit_text(u)))
    if R.get('text') and (not R.get('text_langs') or key in R['text_langs'] or lang in R['text_langs']):
        n += len(re.findall(R['text'], unit_text(u, 'live')))
    if n:
        svc_hits.setdefault(R['id'], {})[i] = n
        rule_hits[rid] += 1


# ── 내장 휴리스틱: 프레임워크 없이 경로 문자열을 직접 쓰는 클라이언트 ──
_SWIFT_PATH = re.compile(r'(?:\b(get|post|request|put|patch|delete)\(\s*|(appendingPathComponent)\(\s*)"([a-z][A-Za-z0-9\-/:._]*)"')
_KOTLIN_URL = re.compile(r'(?:\b(?P<fn>fetch|get|post|request)\(\s*"(?P<arg>[a-z][A-Za-z0-9\-/]*)"|"(?:' + (r'(?P<host>https?://(?:' + _hosts + r'))|' if _hosts else '')
                         + r'\$\{?[A-Za-z_.]*BASE_URL\}?)(?P<path>/[A-Za-z0-9\-/_:.{}$]*))')


_CLIENTISH = re.compile(r'(?i)(api|client|http|rest|remote|network|service|server|request|retrofit|session|gateway)')
_MIME = re.compile(r'^(application|text|image|audio|video|multipart|font|message|model)/')
_REL_PATH = re.compile(r'^[A-Za-z][\w\-]*(?:/[\w\-.{}$()\\:]+)+/?$', re.ASCII)  # api/orders/{id} · am/menu/list.do 처럼 슬래시 없이 시작하는 경로 (영문만)
_URL_PATH = re.compile(r'^https?://[A-Za-z0-9.\-]+(?::\d{2,5})?/[^\s]+$')


def heur_path_arg(R, rid, i, u, fi, items):
    """get("orders/recent") · appendingPathComponent("x") 처럼 경로 조각을 인자로 넘기는 호출."""
    src = fi['live']
    for a, b in u['ranges']:
        seg = src[a:b + 1]
        for m in _SWIFT_PATH.finditer(seg):
            pos = a + m.start()
            if in_comment(fi, pos):
                continue
            after = seg[m.end():m.end() + 420]
            stmt, fn, method = after.split('\n')[0], m.group(1), None
            mm = re.search(r'method:\s*"(\w+)"', stmt) or (re.search(r'httpMethod\s*=\s*"(\w+)"', after) if m.group(2) else None)
            if mm:
                method = mm.group(1).upper()
            elif fn in ('post', 'put', 'patch', 'delete'):
                method = fn.upper()
            elif fn == 'request' and 'body:' in stmt:
                method = 'POST'
            elif fn in ('get', 'request'):
                method = 'GET'
            items.append((pos, 'http', [i, member_at(u, pos), method, m.group(3), rid]))


def heur_base_url(R, rid, i, u, fi, items):
    """"$BASE_URL/path" · "https://알려진-호스트/path" 처럼 기준 주소에 경로를 붙인 문자열."""
    src = fi['live']
    for a, b in u['ranges']:
        seg = src[a:b + 1]
        for m in _KOTLIN_URL.finditer(seg):
            pos = a + m.start()
            if in_comment(fi, pos):
                continue
            if m.group('arg') and '/' not in m.group('arg'):
                # get("name") 처럼 조각 하나짜리 인자: 맵·JSON 에서 값을 꺼내는 호출이 대부분이다. 받는 쪽 이름이 통신 객체로 보일 때만 호출로 친다
                recv = re.search(r'([A-Za-z_]\w*)\s*(?:\?|!!)?\.\s*$', seg[max(0, m.start() - 60):m.start()])
                if recv and not _CLIENTISH.search(recv.group(1)):
                    continue
            path = m.group('arg') or template_to_path(m.group('path'), 'kotlin')
            if m.groupdict().get('host'):          # 주소가 적혀 있으면 함께 넘긴다. 어느 서버로 가는 호출인지 연결 단계에서 가린다
                path = m.group('host') + path
            elif m.group('path'):
                lead = re.match(r'"\$\{?([A-Za-z_.]*BASE_URL)', m.group(0))
                path = (const_url(lead.group(1), NS[u['sys']]) if lead else '') + path
            mm = re.search(r'\.(post|delete|put|patch)\(', seg[m.end():m.end() + 260])
            items.append((pos, 'http', [i, member_at(u, pos), mm.group(1).upper() if mm else 'GET', path, rid]))


def heur_slash_literal(R, rid, i, u, fi, items):
    """'/api/orders' 처럼 슬래시로 시작하는 문자열 전부를 후보로 본다. 실제 라우트와 맞는 것만 연결 단계에서 남는다.
    모바일 앱(Swift·Objective-C·Kotlin·Java)은 경로를 상수에 모아 두거나 주소에 더해 쓰는 일이 많아, 통신 라이브러리의 호출 꼴을 몰라도 이 그물로 잡는다.
    그래서 그쪽에서는 슬래시 없이 시작하는 경로("am/menu/list.do")와 주소가 통째로 적힌 문자열("https://host/x/y")도 함께 건진다."""
    src, app = fi['live'], fi['lang'] in ('swift', 'kotlin', 'java', 'dart', 'objc')
    spans = [an['span'] for m in u['members'] for an in m.get('anns', [])] + [an['span'] for an in u.get('anns', [])]      # 어노테이션 인자 안의 문자열은 어노테이션 규칙이 읽는다(@POST("/x") 를 GET 호출로 한 번 더 세지 않게)
    for a, b in u['ranges']:
        for q, end in fi['strings']:
            if not (a <= q <= b) or src[q] not in '\'"`' or any(lo <= q < hi for lo, hi in spans) or in_header_value(fi, q):
                continue
            raw = src[q + 1:end - 1]
            if '.html' in raw or ' ' in raw.split('${')[0]:
                continue
            if not re.match(r'/[A-Za-z]' if app else r'/[a-z]', raw) and not (app and (_URL_PATH.match(raw) or (_REL_PATH.match(raw) and not _MIME.match(raw)))):
                continue
            path = template_to_path(raw, 'kotlin' if fi['lang'] in ('kotlin', 'java', 'dart') else 'js')
            near = src[end:end + 220]
            if path.endswith('/') and near.lstrip().startswith('+'):
                path += ':p'
            mm = re.search(r'method:\s*[\'"](\w+)[\'"]', near.split(');')[0])
            items.append((q, 'http', [i, member_at(u, q), mm.group(1).upper() if mm else 'GET', path, rid]))


# ── Objective-C: [manager POST:url …] · [session dataTaskWithRequest:req …] 처럼 메시지를 보내는 꼴의 네트워크 호출 ──
# 주소는 대개 #define · 문자열 상수 · stringWithFormat 으로 조립한 지역 변수로 넘어온다. 그 식을 한 겹씩 풀어 문자열로 만든다.
# 무엇을 호출로 볼지(셀렉터와 메서드)는 rules/objc-clients.json 에 데이터로 있다.
_OC_UNK = '\x01'            # 값을 모르는 조각. 경로가 되면 세그먼트 하나(:p)로 바뀐다
_OC_STRS = re.compile(r'\s*(?:@?"((?:[^"\\\n]|\\.)*)"\s*)+')
_OC_STR1 = re.compile(r'@?"((?:[^"\\\n]|\\.)*)"')
_OC_FMT = re.compile(r'%(?:%|[-+ #0-9.*]*(?:hh|h|ll|l|q|z|t|j|L)?[@dDiuUxXoOfFeEgGcCsSp])')
_OC_DEFINE = re.compile(r'(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)(?![\w(])[ \t]*(.*)$')
_OC_CONST = re.compile(r'(?<![\w*])(?:(?:static|extern|FOUNDATION_EXPORT|const)\s+)*NSString\s*\*\s*(?:const\s+)?([A-Za-z_]\w*)\s*=([^;]+);')
_OC_CONSTS = {}             # 이름 → 식 원문 (#define · 파일 맨 위의 NSString 상수). 먼저 적힌 것을 쓴다


def _oc_consts():
    if _OC_CONSTS or not any(f['lang'] == 'objc' for f in file_info.values()):
        return _OC_CONSTS
    _OC_CONSTS['\x00'] = ''           # 한 번만 모은다
    for rel in sorted(file_info):
        f = file_info[rel]
        if f['lang'] != 'objc':
            continue
        src = f['live']
        for m in _OC_DEFINE.finditer(src):
            if in_comment(f, m.start()):
                continue
            val, end = m.group(2), m.end()
            while val.rstrip().endswith('\\'):        # 여러 줄로 이은 매크로
                nxt = src.find('\n', end + 1)
                nxt = len(src) if nxt < 0 else nxt
                val, end = val.rstrip()[:-1] + ' ' + src[end + 1:nxt], nxt
            _OC_CONSTS.setdefault(m.group(1), val)
        for m in _OC_CONST.finditer(f['code']):
            if not any(b['open'] < m.start() < b['close'] for b in f['blocks']):      # 메서드 안의 지역 변수가 아니라 파일의 상수만
                _OC_CONSTS.setdefault(m.group(1), src[m.start(2):m.end(2)])
    return _OC_CONSTS


def _oc_clean(s):
    """식 원문에서 주석을 지우고 앞뒤 공백을 걷는다. 돌려주는 것은 (원문, 짝 맞춤용 사본: 문자열까지 공백으로 바꾼 것)."""
    code, comments, _ = strip_code(s, 'c')
    if comments:
        s = list(s)
        for a, b in comments:
            for k in range(a, b):
                s[k] = ' '
        s = ''.join(s)
    lead = len(s) - len(s.lstrip())
    n = len(s.rstrip())
    return s[lead:n], code[lead:n]


def _oc_close(code, i):
    """code[i] 가 ( 또는 [ 일 때 짝이 맞는 닫는 괄호 위치. 없으면 -1."""
    depth = 0
    for k in range(i, len(code)):
        if code[k] in '([{':
            depth += 1
        elif code[k] in ')]}':
            depth -= 1
            if depth == 0:
                return k
    return -1


def _oc_split(s, code, sep=','):
    out, depth, last = [], 0, 0
    for k, c in enumerate(code):
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif c == sep and depth == 0:
            out.append((s[last:k], code[last:k]))
            last = k + 1
    out.append((s[last:], code[last:]))
    return out


def _oc_message(s, code):
    """'[' 와 ']' 사이의 원문 → (받는 쪽 원문, [(셀렉터 조각, 인자 원문)]) 또는 None. 인자가 없는 메시지는 조각 하나에 인자 None."""
    k = len(code) - len(code.lstrip())
    if k >= len(code):
        return None
    if code[k] in '[(':
        e = _oc_close(code, k)
        if e < 0:
            return None
        if code[k] == '(':                          # (NSString *)x 같은 형 변환
            m = re.match(r'\s*[A-Za-z_][\w.]*', code[e + 1:])
            e = e + (m.end() if m else 0)
        k = e + 1
    else:
        m = re.match(r'(?:@?"(?:[^"\\\n]|\\.)*"|[A-Za-z_]\w*)(?:\s*\.\s*[A-Za-z_]\w*)*', s[k:])
        if not m:
            return None
        k += m.end()
    recv, rest, rc = s[:k], s[k:], code[k:]
    keys, depth, open_q = [], 0, 0
    for j, c in enumerate(rc):
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif c == '?' and depth == 0:
            open_q += 1                             # 괄호 없는 삼항식: 짝이 되는 ':' 는 셀렉터 조각이 아니다
        elif depth == 0 and (c.isalpha() or c == '_') and (j == 0 or not (rc[j - 1].isalnum() or rc[j - 1] == '_')):
            m = re.match(r'([A-Za-z_]\w*)\s*:', rc[j:])
            if m and not rc[j + m.end():j + m.end() + 1] == ':':
                if open_q:
                    open_q -= 1
                    continue
                keys.append((j, m.group(1), j + m.end()))
        elif c == ':' and depth == 0 and open_q:
            open_q -= 1
    if not keys:
        m = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*', rc)
        return (recv, [(m.group(1), None)]) if m else None
    if rest[:keys[0][0]].strip():
        return None
    parts = []
    for n, (j, name, a) in enumerate(keys):
        b = keys[n + 1][0] if n + 1 < len(keys) else len(rest)
        parts.append((name, rest[a:b]))
    return recv, parts


def _oc_join(a, b, sep=''):
    if a is None and b is None:
        return None
    a, b = _OC_UNK if a is None else a, _OC_UNK if b is None else b
    return a.rstrip('/') + '/' + b.lstrip('/') if sep else a + b


def _oc_branches(s):
    """'c ? a : b' (괄호 없는 삼항식) → [a, b]. 갈래 안의 삼항식도 편다. 삼항식이 아니면 [s]."""
    if s is None:
        return [None]
    code, depth, q = strip_code(s, 'c')[0], 0, -1
    for k, c in enumerate(code):
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif depth == 0 and c == '?' and q < 0:
            q, nest = k, 0
        elif depth == 0 and q >= 0 and c == '?':
            nest += 1
        elif depth == 0 and q >= 0 and c == ':':
            if nest:
                nest -= 1
            else:
                return _oc_branches(s[q + 1:k]) + _oc_branches(s[k + 1:])
    return [s]


def oc_eval(s, look, depth=0):
    """Objective-C 식 하나를 문자열 값으로 푼다. 모르는 조각은 _OC_UNK, 아예 모르면 None.
    look(이름) → (그 이름의 식 원문, 그 식을 풀 때 쓸 look) 또는 None."""
    if depth > 10 or s is None:
        return None
    s, code = _oc_clean(s)
    if not s:
        return None
    if _OC_STRS.fullmatch(s):
        return ''.join(re.sub(r'\\(.)', r'\1', x) for x in _OC_STR1.findall(s))
    if re.fullmatch(r'[A-Za-z_]\w*', s):
        hit = look(s)
        return oc_eval(hit[0], hit[1], depth + 1) if hit else None
    if code[0] == '(':
        e = _oc_close(code, 0)
        if e == len(code) - 1:
            return oc_eval(s[1:-1], look, depth + 1)
        if e > 0 and re.fullmatch(r'\(\s*[A-Za-z_]\w*\s*\*?\s*\)', code[:e + 1]):     # 형 변환
            return oc_eval(s[e + 1:], look, depth + 1)
        return None
    if code[0] == '[' and _oc_close(code, 0) == len(code) - 1:
        msg = _oc_message(s[1:-1], code[1:-1])
        return _oc_send(msg, look, depth) if msg else None
    return None


def _oc_send(msg, look, depth):
    recv, parts = msg
    sel = ''.join(n + ':' for n, _ in parts) if parts[0][1] is not None else parts[0][0]
    ev = lambda x: oc_eval(x, look, depth + 1)
    first = parts[0][1]
    if sel in ('stringWithFormat:', 'initWithFormat:', 'stringByAppendingFormat:'):
        items = _oc_split(first, strip_code(first, 'c')[0])
        fmt = ev(items[0][0])
        if fmt is None:
            return None
        vals = [ev(x) for x, _ in items[1:]]
        k = [0]

        def sub(m):
            if m.group(0) == '%%':
                return '%'
            v = vals[k[0]] if k[0] < len(vals) else None
            k[0] += 1
            return _OC_UNK if v is None else v
        out = _OC_FMT.sub(sub, fmt)
        return _oc_join(ev(recv), out) if sel == 'stringByAppendingFormat:' else out
    if sel == 'stringByAppendingString:':
        return _oc_join(ev(recv), ev(first))
    if sel in ('stringByAppendingPathComponent:', 'URLByAppendingPathComponent:'):
        return _oc_join(ev(recv), ev(first), '/')
    if sel == 'URLWithString:relativeToURL:':
        return _oc_join(ev(parts[1][1]), ev(first), '/')
    if sel.startswith(('URLWithString:', 'initWithString:', 'stringWithString:', 'requestWithURL:', 'initWithURL:')):
        return ev(first)
    if parts[0][1] is None and sel in ('absoluteString', 'copy', 'mutableCopy', 'URL', 'description') or sel.startswith(('stringByAddingPercent', 'stringByReplacingPercent', 'stringByTrimming')):
        return ev(recv)
    return None


def oc_path(v):
    """푼 값 → 경로 후보. 경로로 볼 수 없으면 None."""
    if not v or '/' not in v:
        return None
    v = v.split('?')[0].split('#')[0]
    if v.startswith(_OC_UNK):                       # 맨 앞의 모르는 조각은 기준 주소다: 떼어 내고 경로만 쓴다
        v = v.lstrip(_OC_UNK)
        if not v.startswith('/'):
            return None
    host = re.match(r'https?://[^/]*', v)
    head, rest = (host.group(0), v[host.end():]) if host else ('', v)
    if _OC_UNK in head:
        head = ''
    segs = [':p' if g.strip(_OC_UNK) == '' and g else g.replace(_OC_UNK, '') for g in rest.split('/')]
    path = head + '/'.join(segs)
    if not re.search(r'[A-Za-z]', '/'.join(segs)) or ' ' in path or re.search(r'\.(html?|png|jpe?g|gif|css|js)$', path, re.I):
        return None
    return path


def _oc_keys_of(s, look, depth=0):
    """사전을 만드는 식 → (키 목록, 다 아는가) 또는 None(무엇인지 모름).
    @{@"a": x, kB: y} · [NSDictionary dictionaryWithObjectsAndKeys:x, @"a", nil] · …WithObjects:@[…] forKeys:@[…]
    · [NSMutableDictionary dictionary] (빈 사전) · [X mutableCopy] · dictionaryWithDictionary:X · nil"""
    if depth > 6 or s is None:
        return None
    s, code = _oc_clean(s)
    if not s:
        return None
    if s in ('nil', 'NULL', 'Nil'):
        return [], True
    if re.fullmatch(r'[A-Za-z_]\w*', s):
        hit = look(s)
        return _oc_keys_of(hit[0], hit[1], depth + 1) if hit else None
    keys, exact = [], True

    def key(k):
        nonlocal exact
        v = oc_eval(k, look)
        if v and _OC_UNK not in v and re.fullmatch(r'[\w.\-\[\]]+', v):
            if v not in keys:
                keys.append(v)
        else:
            exact = False

    def items(inner, icode):
        return [(a, b) for a, b in _oc_split(inner, icode) if b.strip()]
    if code.startswith('@{') and _oc_close(code, 1) == len(code) - 1:
        for a, b in items(s[2:-1], code[2:-1]):
            depth_, cut = 0, -1
            for k, c in enumerate(b):
                depth_ += c in '([{'
                depth_ -= c in ')]}'
                if c == ':' and depth_ == 0:
                    cut = k
                    break
            if cut < 0:
                exact = False
                continue
            key(a[:cut])
        return keys, exact
    if code.startswith('[@{') and _oc_close(code, 0) == len(code) - 1:            # [@{…} mutableCopy]
        e = _oc_close(code, 2)
        if e > 0 and re.fullmatch(r'\s*(?:mutableCopy|copy)\s*\]', code[e + 1:]):
            return _oc_keys_of(s[1:e + 1], look, depth + 1)
        return None
    if code.startswith('[') and _oc_close(code, 0) == len(code) - 1:
        msg = _oc_message(s[1:-1], code[1:-1])
        if not msg:
            return None
        recv, parts = msg
        sel = parts[0][0]
        if sel in ('dictionaryWithObjectsAndKeys', 'initWithObjectsAndKeys') and parts[0][1] is not None:
            a = _oc_clean(parts[0][1])
            vals = items(*a)
            if vals and vals[-1][0].strip() in ('nil', 'NULL'):
                vals = vals[:-1]
            for k in range(1, len(vals), 2):
                key(vals[k][0])
            return keys, exact
        if sel in ('dictionaryWithObjects', 'initWithObjects') and len(parts) > 1 and parts[1][0] == 'forKeys':
            a, b = _oc_clean(parts[1][1])
            if not (b.startswith('@[') and _oc_close(b, 1) == len(b) - 1):
                return None
            for k, _ in items(a[2:-1], b[2:-1]):
                key(k)
            return keys, exact
        if sel in ('dictionaryWithDictionary', 'initWithDictionary') and parts[0][1] is not None:
            return _oc_keys_of(parts[0][1], look, depth + 1)
        if parts[0][1] is None and sel in ('mutableCopy', 'copy'):
            return _oc_keys_of(recv, look, depth + 1)
        if parts[0][1] is None and sel in ('dictionary', 'new', 'init') or sel == 'dictionaryWithCapacity' or sel == 'initWithCapacity':
            if re.search(r'Dictionary\b', recv) or (sel in ('init', 'initWithCapacity') and re.search(r'Dictionary\s+alloc\s*\]', recv)):
                return [], True
    return None


def oc_param_keys(expr, look, src, code, pos):
    """[m POST:url parameters:EXPR …] 의 EXPR → (보내는 키, 다 아는가) 또는 None.
    EXPR 이 지역 변수면 그 변수에 넣은 사전과, 그 뒤 pos 앞까지 [d setObject:x forKey:@"k"] · [d setValue:x forKey:@"k"] · d[@"k"] = x ·
    [d addEntriesFromDictionary:@{…}] 로 더한 키를 합친다. 그 변수를 다른 메서드에 넘겼으면 거기서 더 넣을 수 있으므로 '다 안다'고 하지 않는다."""
    ex, ec = _oc_clean(expr or '')
    if not re.fullmatch(r'[A-Za-z_]\w*', ex):
        return _oc_keys_of(expr, look)
    hit = look(ex)
    if not hit or hit[2] is None:
        return None                                     # 매개변수로 받은 사전: 무엇이 들었는지 모른다
    got = _oc_keys_of(hit[0], hit[1])
    if got is None:
        return None
    keys, exact = list(got[0]), got[1]
    a = hit[2] + len(hit[0])
    v = re.escape(ex)
    for m in re.finditer(r'\[\s*' + v + r'\s+(setObject|setValue|addEntriesFromDictionary|removeObjectForKey|removeAllObjects)\b', code[a:pos]):
        b = a + m.start()
        e = _oc_close(code, b)
        msg = _oc_message(src[b + 1:e], code[b + 1:e]) if e > 0 else None
        parts = dict(msg[1]) if msg else {}
        if m.group(1) in ('setObject', 'setValue') and 'forKey' in parts:
            kv = oc_eval(parts['forKey'], look)
            if kv and _OC_UNK not in kv:
                keys += [kv] if kv not in keys else []
            else:
                exact = False
        elif m.group(1) == 'addEntriesFromDictionary' and parts.get('addEntriesFromDictionary') is not None:
            more = _oc_keys_of(parts['addEntriesFromDictionary'], look)
            if more is None:
                exact = False
            else:
                keys += [k for k in more[0] if k not in keys]
                exact = exact and more[1]
        else:
            exact = False                               # 지우는 것은 갈래에 따라 다를 수 있다
    for m in re.finditer(r'(?<![\w.])' + v + r'\s*\[', code[a:pos]):
        b = a + m.end() - 1
        e = _oc_close(code, b)
        if e > 0 and re.match(r'\s*=(?!=)', code[e + 1:pos]):
            kv = oc_eval(src[b + 1:e], look)
            if kv and _OC_UNK not in kv:
                keys += [kv] if kv not in keys else []
            else:
                exact = False
    if re.search(r':\s*' + v + r'\s*[\]\s,)]', code[a:pos]) or re.search(r'\(\s*' + v + r'\s*[,)]', code[a:pos]):
        exact = False                                   # 다른 메서드·함수에 넘겼다
    return keys, exact


def heur_objc_message(R, rid, i, u, fi, items):
    """[manager POST:url …] · [session dataTaskWithURL:url …] · [session dataTaskWithRequest:req …] · [NSMutableURLRequest requestWithURL:url] 를 호출로 읽는다."""
    if fi['lang'] != 'objc':
        return
    src, code = fi['live'], fi['code']
    consts = _oc_consts()
    by_sel = {c['sel']: c for c in R['calls']}
    rx = re.compile(r'(?<![\w.])(' + '|'.join(re.escape(k) for k in by_sel) + r')\s*:')

    def look_at(ma, pos):
        """pos 앞에서 이름에 마지막으로 넣은 식을 찾는다(같은 메서드 안). 없으면 파일의 상수."""
        def look(name):
            last = None
            for m in re.finditer(r'(?<![\w.>])' + re.escape(name) + r'\s*=(?!=)', code[ma:pos]):
                last = m
            if last:
                a = ma + last.end()
                e, depth = a, 0
                while e < len(code) and not (code[e] == ';' and depth == 0):
                    depth += code[e] in '([{'
                    depth -= code[e] in ')]}'
                    e += 1
                return src[a:e], look_at(ma, ma + last.start()), a
            if name in consts:
                return consts[name], look_at(0, 0), None
            return None
        return look

    def method_of(var, a, b):
        """[req setHTTPMethod:@"POST"] · req.HTTPMethod = @"POST" 를 a..b 에서 찾는다."""
        if not var:
            return None
        m = re.search(r'\[\s*' + re.escape(var) + r'\s+setHTTPMethod\s*:\s*@"(\w+)"|(?<![\w.])' + re.escape(var) + r'\s*\.\s*HTTPMethod\s*=\s*@"(\w+)"', src[a:b])
        return (m.group(1) or m.group(2)).upper() if m else None

    def message_at(p):
        """p 를 감싼 [ … ] 의 (여는 위치, 닫는 위치)."""
        depth, k = 0, p
        while k > 0:
            k -= 1
            c = code[k]
            if c in ')]':
                depth += 1
            elif c in '([':
                if depth == 0:
                    break
                depth -= 1
            elif c in ';{}' and depth == 0:
                return None
        if code[k] != '[':
            return None
        e = _oc_close(code, k)
        return (k, e) if e > 0 else None

    found, used_builds = [], set()
    for a, b in u['ranges']:
        for m in rx.finditer(code, a, b + 1):
            span = message_at(m.start())
            if not span:
                continue
            msg = _oc_message(src[span[0] + 1:span[1]], code[span[0] + 1:span[1]])
            if not msg or msg[1][0][0] != m.group(1) or msg[1][0][1] is None:
                continue
            C = by_sel[m.group(1)]
            if C.get('recv') and not re.search(C['recv'], msg[0]):
                continue
            mi = member_at(u, span[0])
            found.append((span[0], span[1], mi, C, msg))
    read_spans = []
    for q, qe, mi, C, msg in sorted(found, key=lambda t: bool(t[3].get('build'))):
        ma, mb = (u['members'][mi]['a'], u['members'][mi]['b']) if mi is not None else (u['ranges'][0][0], u['ranges'][0][1])
        if C.get('build') and q in used_builds:
            continue
        look = look_at(ma, q)
        parts = dict(msg[1])
        method, var = C.get('method'), None
        if C.get('method_from'):
            mv = oc_eval(parts.get(C['method_from']), look)
            method = mv.upper() if mv and re.fullmatch(r'[A-Za-z]+', mv) else None
        url_expr = parts.get(C.get('url_from') or C['sel'])
        if C.get('request'):                        # 요청 객체를 받는 꼴: 그 객체를 만든 식까지 거슬러 간다
            ex, lk, at = url_expr, look, None
            var = ex.strip() if re.fullmatch(r'\s*[A-Za-z_]\w*\s*', ex or '') else None
            if var:
                hit = look(var)
                if not hit:
                    continue
                ex, lk, at = hit
            ex_clean, ex_code = _oc_clean(ex or '')
            if not ex_code.startswith('[') or _oc_close(ex_code, 0) != len(ex_code) - 1:
                continue
            inner = _oc_message(ex_clean[1:-1], ex_code[1:-1])
            if not inner or inner[1][0][1] is None or inner[1][0][0] not in by_sel or not by_sel[inner[1][0][0]].get('build'):
                continue
            B = by_sel[inner[1][0][0]]
            if at is not None:
                used_builds.add(at + (len(ex) - len(ex.lstrip())))
            bparts = dict(inner[1])
            value = oc_eval(bparts.get(B.get('url_from') or B['sel']), lk)
            if B.get('method_from'):
                mv = oc_eval(bparts.get(B['method_from']), lk)
                method = mv.upper() if mv and re.fullmatch(r'[A-Za-z]+', mv) else None
            method = method_of(var, ma, q) or method
        else:
            value = [oc_eval(x, look) for x in _oc_branches(url_expr)]      # [m GET:isNew ? kCreate : kUpdate …] 는 두 갈래 모두 부를 수 있는 곳이다
            if C.get('build'):                      # 만든 요청을 아는 꼴로 보내지 않았다: 만든 자리를 호출로 본다
                lhs = re.search(r'([A-Za-z_]\w*)\s*=\s*$', code[ma:q])
                method = method_of(lhs.group(1) if lhs else None, q, mb + 1) or method
        paths = list(dict.fromkeys(p for p in map(oc_path, value if isinstance(value, list) else [value]) if p))
        if paths and mi is not None and C.get('params') and C['params'] in parts:      # 보내는 값: parameters: 로 넘긴 사전의 키
            got = oc_param_keys(parts[C['params']], look, src, code, q)
            # 주소에 붙인 쿼리(?a=%@&b=%@)의 이름은 따로 둔다. 서버가 쿼리 · 폼으로 받을 때만(@RequestParam · @ModelAttribute) 보낸 값이다
            qkeys = list(dict.fromkeys(k for v in (value if isinstance(value, list) else [value]) if v for k in re.findall(r'[?&]([A-Za-z_][\w.\-]*)=', v)))
            u['members'][mi].setdefault('_oc_send', []).append(dict(method=method or C.get('default_method', 'GET'), keys=list(dict.fromkeys(got[0])) if got else None,
                                                                    q=qkeys, exact=bool(got and got[1])))
        for n, path in enumerate(paths):        # 갈래마다 다른 자리로 남긴다(연결 단계는 같은 자리를 한 번만 센다). q + n 은 같은 [ … ] 안이다
            items.append((q + n, 'http', [i, mi, method or C.get('default_method', 'GET'), path, rid]))
        if paths:
            read_spans.append((q, qe))
            if C.get('request') and at is not None:
                read_spans.append((at, at + len(ex)))
    u.setdefault('_read_spans', []).extend(read_spans)      # 이 호출 안의 문자열은 여기서 읽었다. 팩이 도는 순서와 상관없이 유닛을 다 돈 뒤에 걸러 낸다


SLASH_NETS = {pid for pid, p in ((p['id'], p) for p in OPTS.get('rules', [])) if any(r.get('type') == 'heuristic' and r.get('name') == 'slash-literal' for r in p['rules'])} | {'client-slash-literal'}
HEURISTICS = {'path-arg': heur_path_arg, 'base-url': heur_base_url, 'slash-literal': heur_slash_literal, 'objc-message': heur_objc_message}
RULE_FN = {'annotation': rule_annotation, 'call': rule_call, 'code': rule_regex, 'text': rule_regex,
           'unit-annotation': rule_unit, 'unit-text': rule_unit, 'service': rule_service, 'status': rule_status}

PACKS = {p['id']: p for p in OPTS.get('rules', [])}
for i, u in enumerate(units):
    if not u['file'] or is_schema(u):
        continue
    fi = file_info[u['file']]
    lang = fi['lang']
    extra, off = SYS[u['sys']].get('rules') or [], SYS[u['sys']].get('rules_off') or []
    items = []
    for pid, pack in PACKS.items():
        if lang not in pack.get('langs', [lang]):
            continue
        if not ((pack.get('auto', True) and pid not in off) or pid in extra):
            continue
        for k, R in enumerate(pack['rules']):
            if (R.get('langs') and lang not in R['langs']) or (R.get('systems') and u['sys'] not in R['systems']):
                continue
            rid = f"{pid}#{R.get('id', k)}"
            if R['type'] == 'heuristic':
                HEURISTICS[R['name']](R, rid, i, u, fi, items)
            else:
                RULE_FN[R['type']](R, rid, i, u, fi, items)
    spans = u.pop('_read_spans', None)
    if spans:               # 메시지 호출로 이미 읽은 자리의 문자열은 경로 문자열 그물이 한 번 더 세지 않는다
        items = [t for t in items if not (t[1] == 'http' and t[2][4].split('#')[0] in SLASH_NETS and any(a <= t[0] <= b for a, b in spans))]
    # 한 유닛 안에서는 코드에 적힌 순서대로 내보낸다
    for pos, kind, rec in sorted(items, key=lambda t: (t[0], t[2][4].startswith('client-') if t[1] == 'http' else False)):
        if kind == 'http':
            http_cands.append(rec + [pos])
            rule_hits[rec[4]] += 1
        else:
            db_access.append(rec)


# ───────────────────────────── 읽지 못한 꼴 ─────────────────────────────
# 경로처럼 생긴 문자열이 어노테이션 인자나 호출 인자로 놓여 있는데 어느 규칙도 읽지 않은 자리를 꼴별로 센다.
# 규칙이 없는 프레임워크를 쓴 코드가 어디에 어떤 모양으로 있는지 드러내려는 것이고, 화면에서 그 꼴을 골라 규칙으로 만들 수 있다.
_PATHY = re.compile(r'^(?:/[A-Za-z_{:][\w\-{}:.$*]*(?:/[\w\-{}:.$*]*)*|[A-Za-z_{][\w\-{}.$*]*(?:/[\w\-{}:.$*]+)+)/?$', re.ASCII)     # 영문 경로만. 첫 조각에 ':' 가 있으면(Content-Type:… · file:/… · txt:…) 경로가 아니다
_NOT_API = re.compile(r'\.(jsp|html?|png|jpe?g|gif|svg|ico|css|js|xml|properties|txt|ya?ml|sql|jar|class|ttf|woff2?|mp[34]|pdf|xlsx?|zip|wsdl|xsd|tmp|log|dat|db|so|dll|exe)$', re.I)
_NOISE_CALL = re.compile(r'(?i)^(equals\w*|contains|startsWith|endsWith|replace\w*|split|matches|indexOf|lastIndexOf|format|append|compile|print\w*|log|debug|info|warn|error|trace|[deiwv]|'
                         r'File|Paths?|getResource\w*|FileInputStream|FileReader|FileWriter|readFile\w*|require|loadLibrary|ModelAndView|forward|sendRedirect|getRequestDispatcher|include|'
                         r'Intent|valueOf|join|trim|asList|assert\w*|expect|describe|it|test|getString|getProperty|getenv|getParameter|getHeader|getAttribute|setAttribute|addObject|addAttribute|'
                         r'import|from|package|use|if|elif|for|while|switch|case|when|return|catch|throw|new|typeof|await|yield|and|or|not|in|is)$')


def _pathy(v):
    return 2 <= len(v) <= 120 and _PATHY.match(v) and not _MIME.match(v) and not _NOT_API.search(v)


unread = {}        # (시스템, 'ann'|'call', 이름, 인자 번호) → [개수, 문자열 표본, {함께 붙은 어노테이션: 횟수}]


def _unread(sys_id, kind, name, argi, value, beside=()):
    t = unread.setdefault((sys_id, kind, name, argi), [0, [], {}])
    t[0] += 1
    if value not in t[1] and len(t[1]) < 40:        # 표본: 연결 단계가 '이미 다른 방법으로 이어진 꼴인가'를 가릴 때 쓴다
        t[1].append(value)
    for b in set(beside):                           # 같은 선언에 함께 붙은 어노테이션 이름: 어떤 방식인지 짐작하는 단서 (@POST 가 같이 있는가 등)
        t[2][b] = t[2].get(b, 0) + 1


unread_sites = []   # 읽지 못한 자리 하나하나: [종류, 이름, 인자 번호, 유닛, 멤버|None, 문자열, 클래스에 붙은 같은 어노테이션의 경로(접두)]
_vals = lambda an: an['pos'] + [x for k in ('value', 'path', 'url', 'uri') for x in an['kw'].get(k, [])]
for i, u in enumerate(units):
    if not u['file'] or is_schema(u):
        continue
    all_anns = [x for m in u['members'] for x in m.get('anns', [])] + list(u.get('anns', []))
    in_ann = lambda q: any(an['span'][0] <= q < an['span'][1] for an in all_anns)       # 어노테이션 인자 안의 문자열은 어노테이션 꼴로만 센다
    for mi, group in [(k, m.get('anns', [])) for k, m in enumerate(u['members'])] + [(None, u.get('anns', []))]:
        for an in group:
            if an.get('_used'):
                continue
            short = an['name'].split('.')[-1]
            for v in _vals(an):
                if _pathy(v):
                    _unread(u['sys'], 'ann', short, 0, v, [o['name'].split('.')[-1] for o in group if o is not an])
                    if mi is not None:
                        above = next((x for o in u.get('anns', []) if o['name'].split('.')[-1] == short for x in _vals(o)), '')
                        unread_sites.append(['ann', short, 0, i, mi, v, above])
    for sc in u.get('scalls', []):
        if sc.get('_used') or not sc['chain'] or sc['kw'] or not _pathy(sc['lit']) or in_ann(sc['q']):
            continue
        parts = [p for p in re.split(r'\s*\.\s*', sc['chain']) if p]
        if not parts or _NOISE_CALL.match(parts[-1]) or not re.match(r'[A-Za-z_]\w*$', parts[-1]):
            continue
        _unread(u['sys'], 'call', '.'.join(parts[-2:]), sc['argi'] or 0, sc['lit'])
        unread_sites.append(['call', '.'.join(parts[-2:]), sc['argi'] or 0, i, sc['mi'], sc['lit'], ''])

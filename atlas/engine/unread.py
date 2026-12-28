"""분석 엔진 · 읽지 못한 꼴. 규칙(rules.py)과 호출 따라가기(trace.py)가 읽고 남은 자리를 모은다."""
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

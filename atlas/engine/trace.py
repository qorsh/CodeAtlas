"""분석 엔진 · 호출 따라가기. 요청을 실제로 내보내는 자리(fetch · axios · openConnection · URLRequest …)에서 거꾸로 올라가 주소를 읽는다.

규칙 팩의 call 규칙은 호출 인자에 경로 문자열이 바로 적힌 것만 읽는다. 실제 앱은 대개 통신을 함수로 감싸고(request(url, body)), 주소를
설정 객체나 상수(Config.orderUrl)에 모아 둔다. 여기서는
  1) 내보내는 자리(rules/call-sinks.json 의 sink)마다 주소 인자의 식을 푼다: 지역 변수, 파일의 상수, import 한 설정 객체, 클래스의 상수,
     더하기 · 템플릿 · 삼항식, 값을 돌려주는 함수(url(path) => BASE + path).
  2) 식이 감싼 함수의 매개변수에서 시작하면 그 함수를 부르는 자리로 올라가 인자를 푼다. 몇 겹이든(TRACE_DEPTH 까지) 되풀이한다.
  3) 경로가 나오면 부르는 자리의 API 호출 후보로 낸다. 끝내 모르면 '읽지 못한 호출'(unread_calls)로 자리와 까닭을 남긴다. 짐작해서 잇지 않는다.
화면 이동(router.push · navigate · <Link to>)도 같은 방법으로 풀되, 그 문자열은 API 호출 후보에서 뺀다(sink 의 kind: 'nav').
근사 분석이다. 실행해야 정해지는 값(환경 변수, 서버가 내려준 주소)은 모르는 조각으로 두고, 맨 앞의 모르는 조각은 기준 주소로 본다.
"""
TR_LANGS = {'ts', 'js', 'java', 'kotlin', 'swift'}
TR_SYNTAX = {'java': 'c'}
TR_DEPTH, TR_ALTS, TR_STEPS = 14, 32, 6
TR_TABLE = 8             # 열쇠를 모르는 표에 든 것이 이보다 많으면 환경별 주소표가 아니라 목록으로 본다
tr_over = [False]        # 갈래가 TR_ALTS 를 넘어 일부를 버렸는가. 버렸으면 그 호출을 '읽지 못한 호출'로도 알린다


def tr_cap(vals):
    if len(vals) > TR_ALTS:
        tr_over[0] = True
    return vals[:TR_ALTS]


UNK = _OC_UNK
TR_KEYWORDS = TS_KEYWORDS | {'guard', 'when', 'catch', 'func', 'fun', 'synchronized', 'constructor', 'assert', 'sizeof', 'in', 'is', 'as', 'of'}
unread_calls = []        # [유닛, 멤버|None, 위치, 부른 꼴, 까닭]
http_alts = {}           # (유닛, 위치) → 그 호출에 적힌 다른 주소들 (개발 · 운영 주소를 골라 쓰는 코드)
trace_stats = Counter()
_SINKS = [(p['id'], k, R) for p in OPTS.get('rules', []) for k, R in enumerate(p['rules']) if R['type'] == 'sink']
_TRL = lambda lang: 'ts' if lang == 'js' else lang


class TrDoc:
    """식을 푸는 글 하나: 파일 전체, 또는 템플릿 안의 식 조각."""
    __slots__ = ('live', 'code', 'strs', 'memo')

    def __init__(self, live, code, strs):
        self.live, self.code, self.strs, self.memo = live, code, strs, {}


class TrCtx:
    """식이 놓인 자리. bind 는 함수를 펼쳐 풀 때 매개변수에 넣은 인자(함수 번호 → {매개변수 번호: (글, a, b, 자리)}), used 는 값에 쓰인 문자열의 자리."""
    __slots__ = ('rel', 'pos', 'bind', 'depth', 'used')

    def __init__(self, rel, pos, bind=None, depth=0, used=None):
        self.rel, self.pos, self.bind, self.depth, self.used = rel, pos, bind or {}, depth, used if used is not None else []

    def at(self, rel=None, pos=None, bind=None):
        return TrCtx(self.rel if rel is None else rel, self.pos if pos is None else pos, self.bind if bind is None else bind, self.depth + 1, self.used)


_tr_docs = {}


def tr_doc(rel):
    if rel not in _tr_docs:
        fi = file_info[rel]
        _tr_docs[rel] = TrDoc(fi['live'], fi['code'], dict(fi['strings']))
    return _tr_docs[rel]


# ── 글자 도구 ──
def tr_once(fn):
    """같은 글의 같은 범위를 두 번 훑지 않게 답을 글에 적어 둔다. 주소 수천 개를 담은 객체를 부르는 자리마다 처음부터 다시 읽으면 시간이 제곱으로 는다.
    돌려준 것은 여럿이 함께 쓰므로 고치지 않는다."""
    def look(d, *key):
        key = (fn, *key)
        if key not in d.memo:
            d.memo[key] = fn(d, *key[1:])
        return d.memo[key]
    look.__doc__ = fn.__doc__
    return look


def tr_trim(d, a, b):
    while a < b and d.live[a].isspace():
        a += 1
    while b > a and d.live[b - 1].isspace():
        b -= 1
    return a, b


def tr_close(code, i, end=None):
    depth, n = 0, len(code) if end is None else end
    for k in range(i, n):
        if code[k] in '([{':
            depth += 1
        elif code[k] in ')]}':
            depth -= 1
            if depth == 0:
                return k
    return -1


def tr_split(d, a, b, sep=','):
    """a..b 를 맨 바깥의 sep 에서 나눈 범위들."""
    out, depth, last, code = [], 0, a, d.code
    for k in range(a, b):
        c = code[k]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif c == sep and depth == 0:
            out.append(tr_trim(d, last, k))
            last = k + 1
    out.append(tr_trim(d, last, b))
    return [x for x in out if x[0] < x[1]]


_TR_CONT = re.compile(r'\s*(?:\.(?!\.)|\?\.|\?:|\?\?|&&|\|\||\+(?!\+)|\?|:|=(?!=)|else\b)')


@tr_once
def tr_expr_end(d, i, lang):
    """i 에서 시작하는 식의 끝. ; · , · 닫는 괄호, 그리고 줄로 문장을 끝내는 언어에서는 이어지지 않는 줄바꿈."""
    code, live, depth, n = d.code, d.live, 0, len(d.code)
    while i < n:
        c = code[i]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            if depth == 0:
                return i
            depth -= 1
        elif depth == 0 and c in ';,':
            return i
        elif c == '\n' and depth == 0 and lang != 'java' and i not in d.strs:
            head = live[max(0, i - 200):i].rstrip()
            if not re.search(r'(?:[=+\-*/&|(:?,.]|\belse)$', head) and not _TR_CONT.match(live, i + 1):
                return i
        i += 1
    return n


# ── 함수 찾기: 유닛 · 멤버보다 잘게 본다(객체 안의 메서드, 함수 안의 함수) ──
TR_FUNCS = []            # dict(id, rel, name, owner, params, a, b, start, expr)
_tr_file_funcs = {}
_T1 = re.compile(r'\bfunction\s*\*?\s*([\w$]*)\s*(?:<[^>(]*>)?\s*\(')
_T2 = re.compile(r'(?<![\w$.])([\w$]+)\s*\??\s*(?::[^=;(){}\n]{1,120}?)?\s*[=:]\s*(?:async\s*)?(?:function\s*\*?\s*[\w$]*\s*)?(?:<[^>(]{0,80}>\s*)?\(')
_T3 = re.compile(r'(?:(?<=[{};,\n])|^)[ \t\r\n]*(?:(?:public|private|protected|static|async|readonly|override|get|set)\s+)*\*?\s*([A-Za-z_$][\w$]*)\s*(?:<[^>(]{0,80}>)?\s*\(')
_T4 = re.compile(r'(?<![\w$.])([\w$]+)\s*[=:]\s*(?:async\s+)?([A-Za-z_$][\w$]*)\s*=>\s*')
_T_ARROW = re.compile(r'\s*(?::\s*[^=;{}]*(?:\{[^{}]*\}[^=;{}]*)?)?=>\s*')
_T_BODY = re.compile(r'\s*(?::\s*[^=;{}()]*(?:\{[^{}]*\}[^=;{}]*)?)?\{')


def tr_params(d, a, b, lang):
    """매개변수 목록 → [dict(name, label, keys={지역 이름: 객체의 키}, dflt=(a, b)|None)]."""
    out = []
    for x, y in tr_split(d, a, b):
        code = d.code[x:y]
        eq = next((k for k in range(len(code)) if code[k] == '=' and code[k + 1:k + 2] not in ('=', '>') and code[k - 1:k] not in ('=', '!', '<', '>')
                   and code[:k].count('{') == code[:k].count('}') and code[:k].count('(') == code[:k].count(')')), -1)
        dflt = tr_trim(d, x + eq + 1, y) if eq >= 0 else None
        head = code[:eq] if eq >= 0 else code
        p = dict(name='', label=None, keys=None, dflt=dflt)
        if lang == 'ts':
            head = re.sub(r'^\s*(?:@[\w.]+(?:\([^()]*\))?\s*)*(?:(?:public|private|protected|readonly)\s+)*', '', head)
            if head.lstrip().startswith('{'):
                close = tr_close(d.code, x + code.index('{'), y)
                p['keys'] = {}
                for ka, kb in tr_split(d, x + code.index('{') + 1, close if close > 0 else y):
                    m = re.match(r'([\w$]+)\s*(?::\s*([\w$]+))?', d.code[ka:kb])
                    if m:
                        p['keys'][m.group(2) or m.group(1)] = m.group(1)
            else:
                m = re.match(r'\s*([\w$]+)', head)
                p['name'] = m.group(1) if m else ''
        elif lang == 'java':
            m = re.search(r'([A-Za-z_]\w*)\s*(?:\[\s*\])*\s*$', head)
            p['name'] = m.group(1) if m else ''
        else:
            m = re.match(r'\s*(?:@[\w.]+(?:\([^()]*\))?\s*)*(?:(?:vararg|crossinline|noinline|private|val|var|override)\s+)*([\w`]+)(?:\s+(\w+))?\s*:', head)
            if m:
                p['label'], p['name'] = (m.group(1), m.group(2) or m.group(1)) if lang == 'swift' else (m.group(1), m.group(1))
        out.append(p)
    return out


def _tr_owner(fi, pos):
    """TS: pos 를 담은 객체 · 클래스의 이름. 함수가 돌려주는 객체처럼 이름이 없으면 '*', 파일 바로 아래면 ''."""
    if 'opens' not in fi:
        fi['opens'] = [b['open'] for b in fi['blocks']]
    k = enclosing(fi['blocks'], fi['opens'], pos)
    if k < 0:
        return ''
    b = fi['blocks'][k]
    head = fi['code'][max(0, b['open'] - 240):b['open']]
    m = re.search(r'\bclass\s+([\w$]+)[^{};]*$', head)
    if m:
        return m.group(1)
    m = re.search(r'([\w$]+)\s*(?::[^={};]+)?=\s*(?:[\w$.]+\s*\(\s*)?$', head)
    if m:
        return m.group(1)
    if re.search(r'\bexport\s+default\s*(?:[\w$.]+\s*\(\s*)?$', head):
        return 'default'
    if re.search(r'(?:\breturn|=>)\s*\(?\s*$', head):
        return '*'
    m = re.search(r'([\w$]+)\s*:\s*$', head)
    return m.group(1) if m else None


def tr_file_funcs(rel):
    if rel in _tr_file_funcs:
        return _tr_file_funcs[rel]
    fi, out = file_info[rel], []
    _tr_file_funcs[rel] = out
    lang, code, d, seen = _TRL(fi['lang']), fi['code'], tr_doc(rel), set()

    def add(name, owner, params, a, b, start, expr, unit=None):
        if start in seen:
            return
        seen.add(start)
        f = dict(id=len(TR_FUNCS), rel=rel, name=name, owner=owner, params=params, a=a, b=b, start=start, expr=expr, unit=unit)
        TR_FUNCS.append(f)
        out.append(f)
    if lang == 'ts':
        for rx in (_T1, _T2, _T3):
            for m in rx.finditer(code):
                name, p = m.group(1), m.end() - 1
                if name in TR_KEYWORDS and name != 'constructor':
                    continue
                q = tr_close(code, p)
                if q < 0:
                    continue
                fn_word = rx is _T1 or (rx is _T2 and 'function' in m.group(0))
                am = None if fn_word or rx is _T3 else _T_ARROW.match(code, q + 1)
                bm = _T_BODY.match(code, q + 1) if fn_word or rx is _T3 else None
                if not am and not bm:
                    continue
                at = am.end() if am else bm.end() - 1
                block = code[at:at + 1] == '{'
                e = tr_close(code, at) + 1 if block else tr_expr_end(d, at, 'ts')
                start = m.start(1) if name else m.start()
                if rx is _T1 and not name:
                    continue
                add(name, _tr_owner(fi, start), tr_params(d, p + 1, q, 'ts'), at, max(e, at), start, not block)
        for m in _T4.finditer(code):
            at = m.end()
            block = code[at:at + 1] == '{'
            e = tr_close(code, at) + 1 if block else tr_expr_end(d, at, 'ts')
            add(m.group(1), _tr_owner(fi, m.start(1)), [dict(name=m.group(2), label=None, keys=None, dflt=None)], at, max(e, at), m.start(1), not block)
    else:
        for ui in fi['units']:
            u = units[ui]
            for m in u['members']:
                if m.get('k') not in (None, 'func'):
                    continue
                name = m['n'].split('.')[-1]
                pm = re.search(r'\b' + re.escape(name) + r'\s*(?:<[^>(]*>)?\s*\(', code[m['a']:m['b'] + 1])
                if not pm:
                    continue
                p = m['a'] + pm.end() - 1
                q = tr_close(code, p, m['b'] + 1)
                if q < 0:
                    continue
                k = q + 1
                while k <= m['b'] and code[k] not in '{=;':
                    k += 1
                if k > m['b'] or code[k] == ';':
                    continue
                expr = code[k] == '='
                add(name, '.'.join([u.get('base') or u['name'].split('+')[0]] + m['n'].split('.')[:-1]), tr_params(d, p + 1, q, lang), k + 1 if expr else k, m['b'] + 1, m['a'] + pm.start(), expr, ui)
    out.sort(key=lambda f: f['start'])
    return out


_tr_by_name, _tr_starts, _tr_words, _tr_types, _tr_decl, _tr_makes = {}, {}, {}, {}, {}, {}


def tr_named(rel, name):
    """파일에서 그 이름을 가진 함수들. 함수가 수천 개인 파일에서 매번 훑지 않게 이름으로 모아 둔다."""
    if rel not in _tr_by_name:
        by = {}
        for f in tr_file_funcs(rel):
            by.setdefault(f['name'], []).append(f)
        _tr_by_name[rel] = by
    return _tr_by_name[rel].get(name, [])


def tr_declares(rel, name):
    """파일에 이 이름의 타입 선언이 있는가: 선언에 쓴 낱말들(class · enum …)."""
    if rel not in _tr_decl:
        by = {}
        for m in re.finditer(r'\b(class|enum|namespace|object|struct|interface)\s+(?=([\w$]+))', file_info[rel]['code']):
            by.setdefault(m.group(2), set()).add(m.group(1))
        _tr_decl[rel] = by
    return _tr_decl[rel].get(name, set())


def tr_starts(rel):
    if rel not in _tr_starts:
        _tr_starts[rel] = {f['start'] for f in tr_file_funcs(rel)}
    return _tr_starts[rel]


def tr_inner(f):
    """함수 안에 든 함수들."""
    if 'inner' not in f:
        fs = tr_file_funcs(f['rel'])              # 시작 자리 차례
        k, out = bisect_right(tr_order(f['rel']), f['start']), []
        while k < len(fs) and fs[k]['start'] < f['b']:
            if fs[k]['a'] > f['a']:
                out.append(fs[k])
            k += 1
        f['inner'] = out
    return f['inner']


def tr_order(rel):
    if (rel, 0) not in _tr_starts:
        _tr_starts[(rel, 0)] = [f['start'] for f in tr_file_funcs(rel)]
    return _tr_starts[(rel, 0)]


def tr_words(rel):
    """이름 뒤에 괄호가 오는 자리: {이름: [위치]}. 부르는 자리를 함수마다 파일 전체에서 찾지 않게 한 번만 모은다."""
    if rel not in _tr_words:
        by = {}
        for m in re.compile(r'[\w$]+(?=\s*[(<])').finditer(file_info[rel]['code']):
            by.setdefault(m.group(0), []).append(m.start())
        _tr_words[rel] = by
    return _tr_words[rel]


def tr_enclosing(rel, pos):
    """pos 를 담은 함수들. 안쪽부터."""
    fs, out = tr_file_funcs(rel), []
    if (rel, 1) not in _tr_starts:                 # 여기까지의 함수들이 끝나는 가장 뒤 자리: 이보다 뒤의 위치면 더 거슬러 볼 것이 없다
        top, ends = 0, []
        for f in fs:
            top = max(top, f['b'])
            ends.append(top)
        _tr_starts[(rel, 1)] = ends
    ends, k = _tr_starts[(rel, 1)], bisect_right(tr_order(rel), pos) - 1
    while k >= 0 and ends[k] > pos:
        if fs[k]['a'] <= pos < fs[k]['b']:
            out.append(fs[k])
        k -= 1
    return sorted(out, key=lambda f: -f['a'])


# ── 이름 풀기 ──
_TR_IMPORT = re.compile(r'\b(?:const|let|var)\s+(?:([\w$]+)|\{([^{}]*)\})\s*=\s*require\(\s*[\'"]([^\'"]+)[\'"]\s*\)')
_TR_REEXPORT = re.compile(r'\bexport\s+(?:\*|\{([^{}]*)\})\s*from\s*[\'"]([^\'"]+)[\'"]')
_tr_imports, _tr_consts, _tr_global = {}, {}, {}


def tr_resolve_file(rel, spec):
    root = SYS[units[file_info[rel]['units'][0]]['sys']].get('alias_root') if file_info[rel]['units'] else None
    if spec.startswith('.'):
        base = os.path.normpath(os.path.join(os.path.dirname(rel), spec))
    elif spec.startswith(('@/', '~/')) and root:
        base = os.path.join(root, spec[2:])
    else:
        return None
    stem = re.sub(r'\.(?:js|jsx|mjs)$', '', base)
    return next((c for s in dict.fromkeys((base, stem)) for c in [s] + [s + e for e in ('.ts', '.tsx', '.js', '.jsx', '.mjs')] + [os.path.join(s, 'index' + e) for e in ('.ts', '.tsx', '.js', '.jsx')] if c in file_info), None)


def tr_imports(rel):
    """{지역 이름: (파일, 원래 이름 | 'default' | '*')}"""
    if rel in _tr_imports:
        return _tr_imports[rel]
    out = _tr_imports[rel] = {}
    if _TRL(file_info[rel]['lang']) != 'ts':
        return out
    live = file_info[rel]['live']

    def names(text, target, sep):
        for part in (text or '').split(','):
            part = re.sub(r'^\s*type\s+', '', part.strip())
            if part:
                orig, _, alias = part.partition(sep)
                out[(alias or orig).strip()] = (target, orig.strip())
    for m in IMPORT_RE.finditer(live):
        t = tr_resolve_file(rel, m.group(4))
        if t:
            if m.group(1):
                out[m.group(1)] = (t, 'default')
            if m.group(3):
                out[m.group(3)] = (t, '*')
            names(m.group(2), t, ' as ')
    for m in _TR_IMPORT.finditer(live):
        t = tr_resolve_file(rel, m.group(3))
        if t:
            if m.group(1):
                out[m.group(1)] = (t, '*')
            names(m.group(2), t, ':')
    return out


@tr_once
def tr_default_name(d):
    """export default 가 내보내는 것의 이름. 이름이 없으면 'default'."""
    m = re.search(r'\bexport\s+default\s+(?:async\s+)?(?:function\s*\*?\s*|class\s+)?([\w$]+)\s*(?=[;\n(<{]|$)', d.code)
    return m.group(1) if m and m.group(1) not in ('function', 'class', 'async', 'new') else 'default'


def tr_exported(rel, name, depth=0):
    """그 파일이 name 으로 내보내는 것이 실제로 적힌 (파일, 이름). 다른 파일의 것을 되내보내면 따라간다."""
    fi = file_info[rel]
    if name == 'default':
        return rel, tr_default_name(tr_doc(rel))
    if name in tr_consts(rel) or tr_named(rel, name) or tr_declares(rel, name) & {'class', 'enum', 'namespace'}:
        return rel, name
    if name in tr_imports(rel) and depth < 4:
        return tr_exported(*tr_imports(rel)[name], depth + 1)
    for m in _TR_REEXPORT.finditer(fi['live']) if depth < 4 else ():
        t = tr_resolve_file(rel, m.group(2))
        if not t:
            continue
        if m.group(1) is None:
            hit = tr_exported(t, name, depth + 1)
            if hit:
                return hit
        else:
            for part in m.group(1).split(','):
                orig, _, alias = part.strip().partition(' as ')
                if (alias or orig).strip() == name:
                    return tr_exported(t, orig.strip(), depth + 1)
    return None


_TR_CONST = re.compile(r'(?<![\w$.])((?:this|self)\s*\.\s*)?([A-Za-z_$][\w$]*)\s*[?!]?\s*(?::[^=;(){}\n]{1,80}?)?\s*=(?![=>])\s*')


def tr_consts(rel):
    """함수 밖에 적힌 이름의 식: {이름: [(담은 타입 이름, a, b)]}. 클래스의 필드, 파일의 상수, enum 의 값을 함께 본다.
    함수 안에서 this.x = … 로 넣은 것은 'this' 로 따로 둔다."""
    if rel in _tr_consts:
        return _tr_consts[rel]
    fi, out = file_info[rel], {}
    _tr_consts[rel] = out
    d, lang, funcs = tr_doc(rel), _TRL(fi['lang']), tr_file_funcs(rel)
    spans = sorted((f['start'], f['b']) for f in funcs)
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    starts = [a for a, _ in merged]
    for m in _TR_CONST.finditer(fi['code']):
        k = bisect_right(starts, m.start()) - 1
        inside = k >= 0 and m.start() < merged[k][1]
        if inside and not m.group(1) and not m.start(2) in tr_starts(rel):
            continue
        a = m.end()
        while a > m.start() and fi['code'][a - 1] != '=':     # 문자열은 code 에서 공백이라 \s* 가 삼킨다: = 바로 뒤로 돌아온다
            a -= 1
        out.setdefault(m.group(2), []).append(('this' if inside else tr_type_at(fi, m.start()), a, tr_expr_end(d, a, lang)))
    return out


_TR_TYPE = re.compile(r'\b(?:class|interface|object|enum(?:\s+class)?|struct|extension|namespace|actor)\s+([A-Za-z_$][\w$]*)[^{};]*$')


def tr_type_at(fi, pos):
    if 'opens' not in fi:
        fi['opens'] = [b['open'] for b in fi['blocks']]
    k = enclosing(fi['blocks'], fi['opens'], pos)
    while k >= 0:
        b = fi['blocks'][k]
        m = _TR_TYPE.search(fi['code'][max(b['hstart'], b['open'] - 300):b['open']])
        if m:
            return m.group(1)
        k = b['parent']
    return ''


def tr_type_file(ns, name):
    """그 이름의 타입이 적힌 파일들. 안쪽 타입(Config.Api)이면 바깥 타입의 파일."""
    return list(dict.fromkeys(units[t]['file'] for t in by_name[ns].get(name, []) if units[t]['file'] and _TRL(file_info[units[t]['file']]['lang']) in TR_LANGS | {'ts'}))


def tr_ns(rel):
    fi = file_info[rel]
    return NS[units[fi['units'][0]]['sys']] if fi['units'] else next(iter(NS.values()), '')


def tr_global_const(ns, name):
    """다른 파일의 맨 위에 적힌 상수(코틀린의 const val · Swift 의 let). 이름공간에 하나뿐일 때만."""
    if ns not in _tr_global:
        g = _tr_global[ns] = {}
        for rel, fi in file_info.items():
            if fi['lang'] in ('kotlin', 'swift') and fi['units'] and tr_ns(rel) == ns:
                for n, rows in tr_consts(rel).items():
                    for owner, a, b in rows:
                        if owner == '':
                            g.setdefault(n, []).append((rel, a, b))
    hits = _tr_global[ns].get(name, [])
    return hits[0] if len(hits) == 1 else None


_TR_EACH = re.compile(r'\.\s*(?:map|forEach|flatMap)\s*\(\s*(?:async\s+)?(?:\(\s*([\w$]+)[^()=]*\)|([\w$]+))\s*(?::[^=()]*)?=>|\bfor\s*(?:await\s*)?\(\s*(?:const|let|var)\s+([\w$]+)\s+of\b')
_tr_each = {}


def tr_each(rel):
    """목록을 도는 변수: [(이름, 시작, 끝, 목록 식의 범위)]."""
    if rel in _tr_each:
        return _tr_each[rel]
    out, code = [], file_info[rel]['code']
    _tr_each[rel] = out
    for m in _TR_EACH.finditer(code) if _TRL(file_info[rel]['lang']) == 'ts' else ():
        if m.group(3):
            e = tr_close(code, code.index('(', m.start()))
            k = e + 1
            while k < len(code) and code[k].isspace():
                k += 1
            end = tr_close(code, k) if code[k:k + 1] == '{' else tr_expr_end(tr_doc(rel), k, 'ts')
            if e > 0:
                out.append((m.group(3), m.end(), max(end, e), (m.end(), e)))
            continue
        b = m.start()
        while b > 0 and code[b - 1].isspace():
            b -= 1
        a = b
        if code[b - 1:b] == ']':
            depth = 0
            while a > 0:
                a -= 1
                depth += (code[a] in ')]}') - (code[a] in '([{')
                if depth == 0:
                    break
        else:
            while a > 0 and (code[a - 1].isalnum() or code[a - 1] in '_$.'):
                a -= 1
        out.append((m.group(1) or m.group(2), m.end(), tr_close(code, code.index('(', m.start())), (a, b)))
    return out


def tr_items(d, a, b, ctx):
    """목록 식에 든 것들의 식. 목록이 글로 적혀 있지 않으면 None."""
    a, b = tr_shell(d, a, b)
    if d.code[a:a + 1] == '[' and tr_close(d.code, a, b) == b - 1:
        return [('expr', d, x, y, ctx) for x, y in tr_split(d, a + 1, b - 1)]
    rows = tr_ref(d, a, b, ctx) if a < b and ctx.depth < TR_DEPTH and d.code[a] not in '[{(' else []
    out = []
    for r in rows:
        got = tr_items(r[1], r[2], r[3], r[4].at()) if r[0] in ('expr', 'field') else None
        if got is None:
            return None
        out += got
    return out or None


def tr_name(name, ctx):
    """이름이 가리키는 식들: [('expr', 글, a, b, 자리)] · [('param', 함수, 번호, 키)] · [('type', 파일, 이름)]. 모르면 []."""
    fi = file_info[ctx.rel]
    lang, code, d = _TRL(fi['lang']), fi['code'], tr_doc(ctx.rel)
    loop = max((x for x in tr_each(ctx.rel) if x[0] == name and x[1] <= ctx.pos < x[2]), default=None, key=lambda x: x[1])
    if loop and ctx.depth < TR_DEPTH:
        got = tr_items(d, *loop[3], ctx.at(pos=loop[3][0]))
        return tr_cap(got) if got else [('unk',)]
    for f in tr_enclosing(ctx.rel, ctx.pos):
        got = tr_locals(name, f, ctx, d, code, lang)
        if got:
            return got
        for k, p in enumerate(f['params']):
            key = p['keys'].get(name) if p['keys'] else None
            if p['name'] == name or key:
                if f['id'] in ctx.bind:
                    arg = ctx.bind[f['id']].get(k)
                    if arg is None:
                        return [('expr', d, *p['dflt'], ctx.at(pos=f['start']))] if p['dflt'] else []
                    return [('expr', arg[0], arg[1], arg[2], arg[3])] if not key else tr_member([('expr', arg[0], arg[1], arg[2], arg[3])], key, ctx)
                return [('param', f, k, key)]
    rows = tr_consts(ctx.rel).get(name, [])
    if rows:
        here = tr_type_at(fi, ctx.pos)
        pick = [r for r in rows if r[0] == here] or [r for r in rows if r[0] == ''] or [r for r in rows if r[0] != 'this'] or []
        if pick:
            return [('expr', d, a, b, ctx.at(pos=a)) for _, a, b in tr_cap(pick)]
    if name in tr_imports(ctx.rel):
        rel, orig = tr_imports(ctx.rel)[name]
        if orig == '*':
            return [('type', rel, '*')]
        hit = tr_exported(rel, orig)
        return tr_top(hit, ctx) if hit else []
    if tr_declares(ctx.rel, name) & {'class', 'enum', 'namespace', 'object', 'struct'}:
        return [('type', ctx.rel, name)]
    if lang != 'ts':
        files = tr_type_file(tr_ns(ctx.rel), name)
        if files:
            return [('type', r, name) for r in files[:1]] if len(files) == 1 else []
        hit = tr_global_const(tr_ns(ctx.rel), name)
        if hit:
            return [('expr', tr_doc(hit[0]), hit[1], hit[2], ctx.at(hit[0], hit[1]))]
        for t in [x for ui in fi['units'] for x in ancestors_of(ui)]:         # 부모에게서 물려받은 상수
            for owner, a, b in tr_consts(units[t]['file']).get(name, []):
                if owner == units[t]['name']:
                    return [('expr', tr_doc(units[t]['file']), a, b, ctx.at(units[t]['file'], a))]
    return []


@tr_once
def tr_default_at(d):
    """export default 뒤의 식이 시작하는 자리. 없으면 -1."""
    m = re.search(r'\bexport\s+default\s+', d.code)
    return m.end() if m else -1


def tr_top(hit, ctx):
    """(파일, 이름)의 맨 위 선언."""
    rel, name = hit
    rows = [r for r in tr_consts(rel).get(name, []) if r[0] == ''] if name != 'default' else []
    if rows:
        return [('expr', tr_doc(rel), rows[0][1], rows[0][2], ctx.at(rel, rows[0][1]))]
    if name == 'default':
        at = tr_default_at(tr_doc(rel))
        return [('expr', tr_doc(rel), at, tr_expr_end(tr_doc(rel), at, 'ts'), ctx.at(rel, at))] if at >= 0 else []
    return [('type', rel, name)]


_tr_sets, _tr_opened = {}, {}
_TR_SET = re.compile(r'(?<![\w$.])([\w$]+)\s*[!?]?\s*(?::[^=;(){}\n]{1,80}?)?\s*(\+?=)(?![=>])')
_TR_OPENED = re.compile(r'\{([^{}]*)\}\s*(?::[^=;]{1,80})?=(?![=>])\s*')


def tr_sets(rel, name):
    """파일에서 name 에 값을 넣는 자리들: [맞은 것], 차례대로. 요청이 수천 개 몰린 함수에서 변수마다 함수 전체를 다시 훑지 않게 이름으로 모아 둔다."""
    if rel not in _tr_sets:
        code, by = file_info[rel]['code'], {}
        for m in re.compile(r'(?<![\w$.])[\w$]+(?=\s*[!?]?\s*(?:[:=]|\+=))').finditer(code):
            hit = _TR_SET.match(code, m.start())
            if hit:
                by.setdefault(m.group(0), []).append(hit)
        _tr_sets[rel] = {n: ([m.start() for m in ms], ms) for n, ms in by.items()}
    return _tr_sets[rel].get(name, ([], []))


def tr_opened(rel):
    """const { url } = config 처럼 풀어 받는 자리들."""
    if rel not in _tr_opened:
        ms = list(_TR_OPENED.finditer(file_info[rel]['code']))
        _tr_opened[rel] = ([m.start() for m in ms], ms)
    return _tr_opened[rel]


def tr_locals(name, f, ctx, d, code, lang):
    """함수 안에서 name 에 넣은 식들. 쓰는 자리 앞의 마지막 것부터 거슬러, 그 자리를 반드시 지나는 대입을 만나면 멈춘다(갈래마다 다른 값이면 모두 본다)."""
    fi = file_info[f['rel']]
    if 'opens' not in fi:
        fi['opens'] = [b['open'] for b in fi['blocks']]
    out, found, stop = [], False, min(ctx.pos, f['b'])
    at, ms = tr_sets(f['rel'], name)
    for m in reversed(ms[bisect_left(at, f['a']):bisect_left(at, stop)]):
        if m.end() > stop or any(g['a'] <= m.start() < g['b'] and not g['a'] <= ctx.pos < g['b'] for g in tr_inner(f)):
            continue
        found = True
        a = m.end()
        e = tr_expr_end(d, a, lang)
        if e > ctx.pos >= a:                          # 자기 식 안에서 자기를 부른다 (url = url + "/x")
            continue
        row = ('expr', d, a, e, ctx.at(pos=m.start()))
        if m.group(2) == '+=':
            row = ('concat', name, row, ctx.at(pos=m.start()))
        out.append(row)
        k = enclosing(fi['blocks'], fi['opens'], m.start())
        if m.group(2) == '+=' or k < 0 or fi['blocks'][k]['open'] < ctx.pos <= fi['blocks'][k]['close']:
            break
        if len(out) >= TR_ALTS:
            tr_over[0] = True
            break
    if not found:                                     # const { url } = config
        at, ms = tr_opened(f['rel'])
        for m in ms[bisect_left(at, f['a']):bisect_left(at, stop)]:
            if m.end() > stop or name not in m.group(1):
                continue
            hit = re.search(r'(?<![\w$:.])(?:([\w$]+)\s*:\s*)?' + re.escape(name) + r'(?![\w$]|\s*:)', m.group(1))
            if hit and lang == 'ts':
                return tr_member([('expr', d, m.end(), tr_expr_end(d, m.end(), lang), ctx.at(pos=m.start()))], hit.group(1) or name, ctx) or [('unk',)]
    return out


@tr_once
def tr_braced(d, a, b):
    """a..b 가 통째로 객체 리터럴 하나인가."""
    return d.code[a:a + 1] == '{' and tr_close(d.code, a, b) == b - 1


@tr_once
def tr_props(d, a, b):
    """객체 리터럴 a..b → ({키: (a, b)}, [펼친 것 …x 의 범위])."""
    props, spreads = {}, []
    for x, y in tr_split(d, a + 1, b - 1):
        if d.code.startswith('...', x):
            spreads.append(tr_trim(d, x + 3, y))
            continue
        if x in d.strs:
            key, k = d.live[x + 1:d.strs[x] - 1], d.strs[x]
        else:
            m = re.match(r'(?:readonly\s+)?\[?([\w$.]+)\]?', d.code[x:y])
            if not m:
                continue
            key, k = m.group(1).split('.')[-1], x + m.end()
        m = re.match(r'\s*:', d.code[k:y])
        props[key] = tr_trim(d, k + m.end(), y) if m else (x, y)       # { url } 은 url: url 과 같다
    return props, spreads


_TR_AS = re.compile(r'\s+(?:as[?!]?|satisfies)\s+[\w$.<>\[\], |\'"?]+$')


@tr_once
def tr_shell(d, a, b):
    """식을 감싼 것을 벗긴다: 괄호, as const, Object.freeze(…), 뒤의 !, await · try."""
    for _ in range(6):
        a, b = tr_trim(d, a, b)
        m = _TR_AS.search(d.code[a:b])
        if m and d.live[a:b][m.start():].strip().startswith(('as', 'satisfies')):
            b = a + m.start()
            continue
        m = re.match(r'(?:await\b|try\b[!?]?|Object\.freeze(?=\s*\()|\(\s*[A-Z]\w*\s*\)(?=\s*[\w"]))\s*', d.code[a:b])
        if m and m.end() and not (a + m.end() >= b):
            if m.group(0)[0] != '(' or a + m.end() < b and d.code[a:b].strip():
                a += len(m.group(0).rstrip())
                continue
        if d.code[a:a + 1] == '(' and tr_close(d.code, a, b) == b - 1:
            a, b = a + 1, b - 1
            continue
        if b - 1 > a and d.code[b - 1] == '!':
            b -= 1
            continue
        break
    return a, b


def tr_member(rows, key, ctx):
    """rows 가 가리키는 객체 · 타입에서 key 를 꺼낸다."""
    if ctx.depth > TR_DEPTH:
        return []
    out = []
    for r in rows:
        if r[0] == 'param':
            out.append(('param', r[1], r[2], key) if not r[3] else ('unk',))
        elif r[0] == 'type':
            _, rel, name = r
            d = tr_doc(rel)
            if name == '*':
                hit = tr_exported(rel, key)
                out += tr_top(hit, ctx) if hit else []
                continue
            rows_ = [x for x in tr_consts(rel).get(key, []) if x[0] == name] or [x for x in tr_consts(rel).get(key, []) if x[0] not in ('this', '')]
            if len(rows_) >= 1:
                out += [('expr', d, a, b, ctx.at(rel, a)) for _, a, b in rows_[:1]]
            elif tr_declares(rel, key) & {'class', 'object', 'enum', 'struct', 'interface'}:
                out.append(('type', rel, key))
        elif r[0] in ('expr', 'field'):
            _, d, a, b, c = r
            a, b = tr_shell(d, a, b)
            if tr_braced(d, a, b):
                props, spreads = tr_props(d, a, b)
                if key in props:
                    out.append(('expr', d, *props[key], c))
                else:
                    for x, y in reversed(spreads):
                        got = tr_member([('expr', d, x, y, c)], key, c.at())
                        if got:
                            out += got
                            break
            elif a < b and a not in d.strs:
                got = tr_ref(d, a, b, c.at())
                if got:
                    out += tr_member(got, key, c.at())
    return tr_cap(out)


_TR_CHAIN = re.compile(r'[A-Za-z_$`][\w$`]*')


def tr_suffixes(d, a, b):
    """식 → (맨 앞 이름, 뒤에 붙은 것들 [('.', 이름) · ('(', a, b) · ('[', a, b)]). 이 꼴이 아니면 None."""
    m = re.compile(r'(?:new\s+)?').match(d.code, a)
    k = m.end()
    m = _TR_CHAIN.match(d.code, k, b)
    if not m:
        return None
    head, k, out = m.group(0).strip('`'), m.end(), []
    while k < b:
        m = re.compile(r'\s*(?:<[^<>()]*(?:<[^<>()]*>[^<>()]*)?>(?=\s*\())?\s*').match(d.code, k, b)
        k = m.end()
        if k >= b:
            break
        c = d.code[k]
        if c in '([':
            e = tr_close(d.code, k, b)
            if e < 0:
                return None
            out.append((c, k + 1, e))
            k = e + 1
            continue
        m = re.compile(r'(?:\?\.|!!\s*\.|!\s*\.|\.)\s*(?=[(\[])|(?:\?\.|!!\s*\.|!\s*\.|\.|::)\s*([A-Za-z_$][\w$]*)|!!?').match(d.code, k, b)
        if not m:
            return None
        if m.group(1):
            out.append(('.', m.group(1)))
        k = m.end()
    return head, out


def tr_ref(d, a, b, ctx):
    """이름 사슬이 가리키는 것(객체 리터럴 · 타입 · 매개변수 · 식). 호출이 끼면 []."""
    if ctx.depth > TR_DEPTH:
        return []
    got = tr_suffixes(d, a, b)
    if not got:
        return []
    head, suf = got
    if head in ('this', 'self', 'super', 'Self') and suf and suf[0][0] == '.':
        rows = tr_field(suf[0][1], ctx)
        suf = suf[1:]
    else:
        rows = tr_name(head, ctx)
    for s in suf:
        if s[0] == '.':
            rows = tr_member(rows, s[1], ctx.at())
        elif s[0] == '[':
            rows = tr_index(rows, d, s[1], s[2], ctx.at())
        else:
            return []
        if not rows:
            return []
    return rows


def tr_field(name, ctx):
    """this.name: 이 클래스의 필드에 적힌 식. 생성자에서 넣은 것은 그 식이 상수로 풀릴 때만 쓴다."""
    fi = file_info[ctx.rel]
    here = tr_type_at(fi, ctx.pos)
    rows = tr_consts(ctx.rel).get(name, [])
    pick = [r for r in rows if r[0] == here] or [r for r in rows if r[0] == 'this' and tr_type_at(fi, r[1]) == here]
    if pick:
        got = tr_made_with(ctx.rel, here, code_of(ctx.rel, pick[0][1], pick[0][2])) if len(pick) == 1 else None       # this.base = base
        return got or [('field', tr_doc(ctx.rel), a, b, ctx.at(pos=a)) for _, a, b in tr_cap(pick)]
    return tr_made_with(ctx.rel, here, name) or []


code_of = lambda rel, a, b: file_info[rel]['code'][a:b].strip()
_tr_made = {}


def tr_made_with(rel, cls, pname):
    """생성자 매개변수로 받은 값: 만드는 곳(new Api('/v1') · Api("/v1"))이 하나이면 거기서 넘긴 식, 여러 곳이면 모른다. 매개변수가 아니면 None."""
    if not cls or not re.fullmatch(r'[\w$]+', pname):
        return None
    cls = cls.split('.')[-1]
    if (rel, cls, pname) in _tr_made:
        return _tr_made[(rel, cls, pname)]
    _tr_made[(rel, cls, pname)] = None
    fi, d, lang = file_info[rel], tr_doc(rel), _TRL(file_info[rel]['lang'])
    params = next((f['params'] for f in tr_file_funcs(rel) if f['name'] in ('constructor', 'init', cls) and (f['owner'] or '').split('.')[-1] == cls and any(p['name'] == pname for p in f['params'])), None)
    m = re.search(r'\bclass\s+' + re.escape(cls) + r'\s*(?:<[^>(]*>)?\s*(?:@?\w+\s+)*\(', fi['code']) if not params and lang == 'kotlin' else None
    if m:
        params = tr_params(d, m.end(), tr_close(fi['code'], m.end() - 1), lang)
    k = next((k for k, p in enumerate(params or []) if p['name'] == pname), None)
    if k is None:
        return None
    rows = []
    for r2, f2 in file_info.items():
        if _TRL(f2['lang']) != lang or not f2['units'] or tr_ns(r2) != tr_ns(rel) or cls not in f2['code']:
            continue
        for x in re.finditer((r'\bnew\s+' if lang in ('ts', 'java') else r'(?<![\w.])') + re.escape(cls) + r'\s*(?:<[^<>()]*>)?\s*\(', f2['code']):
            if re.search(r'\b(?:class|struct|constructor)\s+$', f2['code'][max(0, x.start() - 12):x.start()]):
                continue
            e = tr_close(f2['code'], x.end() - 1)
            arg = tr_args(dict(rel=rel, params=params), tr_split(tr_doc(r2), x.end(), e), tr_doc(r2), TrCtx(r2, x.start())).get(k) if e > 0 else None
            rows.append(('expr', *arg) if arg else None)
    out = [rows[0]] if len(rows) == 1 and rows[0] else [('unk',)]
    _tr_made[(rel, cls, pname)] = out
    return out


def tr_index(rows, d, a, b, ctx):
    """X[식]: 식이 글로 풀리면 그 키, 아니면 X 에 든 것 모두(환경마다 다른 주소를 담은 표)."""
    vals = tr_eval(d, a, b, ctx.at())
    keys = [v[0] for v in vals if len(v) == 1 and isinstance(v[0], str) and v[0] != UNK]
    if keys and len(keys) == len(vals):
        got = [x for k in keys for x in tr_member(rows, k, ctx)]
        if got:
            return got
    out = []
    for r in rows:
        if r[0] in ('expr', 'field'):
            x, y = tr_shell(r[1], r[2], r[3])
            if r[1].code[x:x + 1] == '{':
                props = tr_props(r[1], x, y)[0]
                if len(props) > TR_TABLE:             # 어차피 버릴 것을 부를 때마다 다 꺼내지 않는다
                    return [('unk',)]
                out += [('expr', r[1], *v, r[4]) for v in props.values()]
        elif r[0] == 'param':
            out.append(('unk',))
    return out if len(out) <= TR_TABLE else [('unk',)]          # 환경마다 다른 주소를 담은 표가 아니라 목록이다. 앞의 몇 개만 고르지 않는다


# ── 식 풀기 ──  값은 조각의 목록: 글 · UNK · ('P', 함수, 매개변수 번호, 키). 갈래마다 하나씩 여러 값이 나온다
def tr_product(lists):
    out = [[]]
    for vals in lists:
        out = [x + y for x in out for y in (vals or [[UNK]])]
        out = tr_cap(out)
    return [tr_merge(x) for x in out]


def tr_merge(parts):
    out = []
    for p in parts:
        if isinstance(p, str) and out and isinstance(out[-1], str) and p != UNK and out[-1] != UNK:
            out[-1] += p
        elif not (p == UNK and out and out[-1] == UNK):
            out.append(p)
    return out or ['']


def tr_rows_eval(rows, ctx):
    out = []
    for r in rows:
        if r[0] in ('expr', 'field'):
            vals = tr_eval(r[1], r[2], r[3], r[4])
            if r[0] == 'field':                       # 생성자에서 받은 값은 어디서 만들었는지 모른다
                vals = [[UNK if isinstance(p, tuple) else p for p in v] for v in vals]
            out += vals
        elif r[0] == 'param':
            out.append([('P', r[1]['id'], r[2], r[3])])
        elif r[0] == 'concat':
            out += tr_product([tr_rows_eval(tr_name(r[1], r[3]), r[3].at()), tr_rows_eval([r[2]], r[3].at())])
        else:
            out.append([UNK])
    uniq = []
    for v in out:
        if v not in uniq:
            uniq.append(v)
    return tr_cap(uniq) or [[UNK]]


def tr_string(d, q, end, ctx, lang):
    """문자열 리터럴 하나. 끼워 넣은 식(${…} · $x · \\(…))도 푼다."""
    raw = d.live[q:end]
    for t in _TRIPLE:
        if raw.startswith(t) and raw.endswith(t) and len(raw) >= 6:
            raw = raw[3:-3]
            break
    else:
        raw = raw[1:-1]
    if d is tr_doc(ctx.rel):
        ctx.used.append((ctx.rel, q))
    if lang == 'java' or lang == 'ts' and d.live[q] != '`':
        return [[re.sub(r'\\(.)', r'\1', raw)]]
    parts, i, n, cur = [], 0, len(raw), ''
    while i < n:
        a = b = None
        if lang == 'swift' and raw.startswith('\\(', i):
            depth, b = 1, i + 2
            while b < n and depth:
                depth += (raw[b] == '(') - (raw[b] == ')')
                b += 1
            a, b, step = i + 2, b - 1, b
        elif lang in ('ts', 'kotlin') and raw.startswith('${', i):
            step = skip_brace_expr(raw, i + 2, lang)
            a, b = i + 2, step - 1
        elif lang == 'kotlin' and raw[i] == '$' and re.match(r'[A-Za-z_]\w*', raw[i + 1:]):
            m = re.match(r'[A-Za-z_]\w*', raw[i + 1:])
            a, b = i + 1, i + 1 + m.end()
            step = b
        if a is None:
            cur += raw[i + 1:i + 2] if raw[i] == '\\' else raw[i]
            i += 2 if raw[i] == '\\' else 1
            continue
        if cur:
            parts.append([[cur]])
            cur = ''
        text = raw[a:b]
        code, _, strs = strip_code(text, TR_SYNTAX.get(lang, lang))
        parts.append(tr_eval(TrDoc(text, code, dict(strs)), 0, len(text), ctx.at()))
        i = step
    if cur or not parts:
        parts.append([[cur]])
    return tr_product(parts)


def tr_when(d, a, b):
    """값으로 쓰는 when · switch 의 갈래마다 마지막 식의 범위. 갈래를 하나도 못 읽으면 None."""
    code, depth, heads = d.code, 0, []
    for k in range(a, b):
        c = code[k]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif depth == 0 and code.startswith('->', k):
            heads.append((max(code.rfind('\n', a, k), code.rfind(';', a, k), a), k + 2))
        elif depth == 0 and c == ':' and re.search(r'(?:\bcase\b[^:\n]*|\bdefault\s*)$', code[max(a, k - 200):k]):
            heads.append((max(code.rfind('case', a, k), code.rfind('default', a, k)), k + 1))
    out = []
    for n, (_, x) in enumerate(heads):
        x, y = tr_trim(d, x, heads[n + 1][0] if n + 1 < len(heads) else b)
        if code[x:x + 1] == '{' and tr_close(code, x, y) == y - 1:
            x, y = tr_trim(d, x + 1, y - 1)
            cut = max([k for k in range(x, y) if code[k] in ';\n' and code[x:k].count('(') == code[x:k].count(')') and code[x:k].count('{') == code[x:k].count('}')], default=x - 1)
            x, y = tr_trim(d, cut + 1, y)
        while y > x and code[y - 1] in ';,':
            y -= 1
        out.append((x, y))
    return out or None


def tr_cut(d, a, b, lang):
    """맨 바깥의 갈래: 'c ? a : b' · 'x ?? y' · 'x || y' · 'x ?: y' · 'if (c) a else b' → 갈래의 범위들. 갈래가 없으면 None."""
    code, depth, q, nest = d.code, 0, -1, 0
    m = re.compile(r'if\s*\(').match(code, a, b)
    if m and lang == 'kotlin':
        e = tr_close(code, m.end() - 1, b)
        dep = 0
        for k in range(e + 1, b):
            dep += (code[k] in '([{') - (code[k] in ')]}')
            if dep == 0 and code.startswith('else', k) and not (code[k - 1].isalnum() or code[k + 4:k + 5].isalnum()):
                unwrap = lambda x, y: (x + 1, y - 1) if code[x:x + 1] == '{' and tr_close(code, x, y) == y - 1 else (x, y)
                return [unwrap(*tr_trim(d, e + 1, k)), unwrap(*tr_trim(d, k + 4, b))]
        return None
    m = re.compile(r'(?:when|switch)\s*(?:\([^{}]*\)|[^{}()]*)\s*\{').match(code, a, b)
    if m and tr_close(code, m.end() - 1, b) == b - 1:                 # when (k) { A -> x; else -> y } · switch k { case .a: x }
        return tr_when(d, m.end(), b - 1)
    k = a
    while k < b:
        c, two = code[k], code[k:k + 2]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif depth == 0:
            if two in ('??', '||', '?:') and q < 0:
                return [tr_trim(d, a, k), tr_trim(d, k + 2, b)]
            if two == '?.':
                k += 2
                continue
            if c == '?' and lang != 'kotlin':
                if q < 0:
                    q = k
                else:
                    nest += 1
            elif c == ':' and q >= 0:
                if nest:
                    nest -= 1
                else:
                    return [tr_trim(d, q + 1, k), tr_trim(d, k + 1, b)]
        k += 1
    return None


TR_FIRST = {'URL', 'URI', 'Uri', 'NSURL', 'Request', 'String', 'encodeURI', 'parse', 'create', 'get', 'stringLiteral', 'unref', 'StringBuilder', 'StringBuffer', 'URLRequest', 'URLComponents', 'fromUriString', 'fromHttpUrl', 'valueOf'}
TR_SAME = {'toString', 'trim', 'toURL', 'toUri', 'toURI', 'toHttpUrl', 'toHttpUrlOrNull', 'absoluteString', 'rawValue', 'href', 'build', 'newBuilder', 'replace', 'replaceAll', 'normalize', 'asString', 'orEmpty',
           'addingPercentEncoding', 'toUriString', 'buildAndExpand', 'encode', 'queryParam', 'url', 'intern', 'trimEnd', 'trimIndent', 'removeSuffix', 'addQueryParameter', 'path', 'string', 'description', 'unwrapped', 'let', 'also'}
TR_JOIN = {'concat', 'append', 'plus', 'appendingPathComponent', 'appending', 'resolve', 'appendPath', 'appendEncodedPath', 'addPathSegments', 'addPathSegment', 'withAppendedPath', 'path'}


_TR_FILE_ARG = re.compile(r'(?:fileURLWithPath|forResource|filePath|fileReferenceLiteralResourceName)\s*:')
_OC_FILE_URL = re.compile(r'\b(?:fileURLWithPath|pathForResource|URLForResource|mainBundle)\b')


def tr_eval(d, a, b, ctx):
    """식 a..b 의 값들."""
    if ctx.depth > TR_DEPTH:
        return [[UNK]]
    lang = _TRL(file_info[ctx.rel]['lang'])
    a, b = tr_shell(d, a, b)
    if a >= b:
        return [[UNK]]
    if a in d.strs and d.strs[a] == b:
        return tr_string(d, a, b, ctx, lang)
    if re.fullmatch(r'\d+', d.live[a:b]):
        return [[d.live[a:b]]]
    if d.code[a:b] in ('null', 'undefined', 'nil'):
        return [['']]
    arms = tr_cut(d, a, b, lang)
    if arms:
        out, either = [], len(arms) == 2 and re.match(r'\s*\)*\s*(?:\?\?|\|\||\?:)', d.code[arms[0][1]:arms[1][0]])
        while not either and len(arms) <= TR_ALTS:     # c1 ? a : c2 ? b : … 처럼 길게 이은 갈래는 한 번에 편다
            x, y = tr_shell(d, *arms[-1])
            more = tr_cut(d, x, y, lang) if x < y and x not in d.strs else None
            if not more or re.match(r'\s*\)*\s*(?:\?\?|\|\||\?:)', d.code[more[0][1]:more[1][0]] if len(more) == 2 else ''):
                break
            arms = arms[:-1] + more
        for x, y in tr_cap(arms):
            out += [v for v in tr_eval(d, x, y, ctx.at()) if v not in out]
        if either and any(v != [UNK] for v in out):
            out = [v for v in out if v != [UNK]]
        return tr_cap(out)
    plus = tr_split(d, a, b, '+')
    if len(plus) > 1:
        return tr_product([tr_eval(d, x, y, ctx.at()) for x, y in plus])
    if d.code[a] == '[':
        return tr_array(d, a, b, ctx)
    if a in d.strs:                                    # "…".format(x) · "…".toHttpUrl() · "%s/x".formatted(…)
        k = d.strs[a]
        m = re.compile(r'\s*(?:\?|!!?)?\.\s*([A-Za-z_]\w*)\s*').match(d.code, k, b)
        base = tr_string(d, a, k, ctx, lang)
        if not m:
            return [[UNK]]
        args = tr_split(d, m.end() + 1, tr_close(d.code, m.end(), b)) if d.code[m.end():m.end() + 1] == '(' else []
        return tr_apply(m.group(1), base, args, d, ctx, True)
    got = tr_suffixes(d, a, b)
    if not got:
        return [[UNK]]
    head, suf = got
    calls = [k for k, s in enumerate(suf) if s[0] == '(']
    if not calls:
        if suf and suf[-1] in (('.', 'rawValue'), ('.', 'absoluteString'), ('.', 'href')):
            cut = d.code.rfind('.', a, b)
            return tr_eval(d, a, cut, ctx.at())
        rows = tr_ref(d, a, b, ctx.at())
        return tr_rows_eval(rows, ctx) if rows else [[UNK]]
    # 호출이 든 사슬: 마지막 호출부터 벗긴다
    k = calls[-1]
    if k < len(suf) - 1:                               # f(x).prop · url(…).toString
        tail = suf[-1]
        if tail[0] == '.' and tail[1] in TR_SAME:
            return tr_eval(d, a, d.code.rfind('.', a, b), ctx.at())
        return [[UNK]]
    args = tr_split(d, suf[k][1], suf[k][2])
    if args and _TR_FILE_ARG.match(d.code[args[0][0]:args[0][1]]):       # 앱에 든 파일을 여는 주소: 서버로 가지 않는다
        return [['file:']]
    names = [head] + [s[1] for s in suf[:k] if s[0] == '.']
    fn = tr_find_func(d, a, b, head, suf[:k], ctx)
    if fn:
        return tr_inline(fn, args, d, ctx)
    last = names[-1]
    if k == 0 or not any(s[0] == '(' for s in suf[:k]) and last in ('format', 'join', 'parse', 'create', 'get', 'fromUriString', 'fromHttpUrl', 'valueOf') and head[:1].isupper():
        if last in ('format', 'join') and head == 'String' and args:
            if last == 'format':
                return tr_format(tr_eval(d, *tr_value(d, args[0]), ctx.at()), args[1:], d, ctx)
            return [[UNK]]
        if last == 'String' and args and re.match(r'format\s*:', d.code[args[0][0]:args[0][1]]):
            return tr_format(tr_eval(d, *tr_value(d, args[0]), ctx.at()), args[1:], d, ctx)
        if last in TR_FIRST and args:
            if last in ('URL', 'URI', 'NSURL') and len(args) > 1:
                rel_to = next((x for x in args[1:] if re.match(r'relativeTo\s*:', d.code[x[0]:x[1]])), args[1] if lang == 'ts' else None)
                if rel_to:
                    first, base = tr_eval(d, *tr_value(d, args[0]), ctx.at()), tr_eval(d, *tr_value(d, rel_to), ctx.at())
                    whole = [v for v in first if isinstance(v[0], str) and re.match(r'https?://', v[0])]
                    return whole or tr_product([[tr_rstrip(v) for v in base], [tr_slash(v) for v in first]])
                if lang == 'java' and last == 'URL' and len(args) == 2:
                    return tr_product([[tr_rstrip(v) for v in tr_eval(d, *args[0], ctx.at())], [tr_slash(v) for v in tr_eval(d, *args[1], ctx.at())]])
            return tr_eval(d, *tr_value(d, args[0]), ctx.at())
        if not suf[:k]:
            return [[UNK]]
    # 받는 쪽.메서드(…)
    dot = d.code.rfind('.', a, suf[k][1])
    if dot > a and suf[k - 1][0] == '.':
        x = dot
        while x > a and d.code[x - 1] in '?!':
            x -= 1
        if last in TR_SAME or last in TR_JOIN or last in ('format', 'formatted', 'getOrDefault'):
            return tr_apply(last, tr_eval(d, a, x, ctx.at()), args, d, ctx, False)
    return [[UNK]]


def tr_rstrip(v):
    return v[:-1] + [v[-1].rstrip('/')] if isinstance(v[-1], str) and v[-1] != UNK else v


def tr_slash(v):
    return ['/' + v[0].lstrip('/')] + v[1:] if isinstance(v[0], str) and v[0] != UNK and v[0] else v


def tr_apply(name, base, args, d, ctx, literal):
    if name in ('format', 'formatted'):
        return tr_format(base, args, d, ctx)
    if name in TR_JOIN and args:
        got = tr_eval(d, *tr_value(d, args[0]), ctx.at())
        if name in ('appendingPathComponent', 'appending', 'appendPath', 'appendEncodedPath', 'addPathSegments', 'addPathSegment', 'resolve', 'withAppendedPath'):
            base, got = [tr_rstrip(v) for v in base], [tr_slash(v) if isinstance(v[0], str) and v[0] != UNK else ['/'] + v for v in got]
        return tr_product([base, got])
    return base if name in TR_SAME else [[UNK]]


def tr_format(fmt, args, d, ctx):
    vals = [tr_eval(d, *tr_value(d, x), ctx.at()) for x in args]
    out = []
    for f in fmt:
        parts, k = [], 0
        for p in f:
            if not isinstance(p, str) or p == UNK:
                parts.append([[p]])
                continue
            i = 0
            for m in _OC_FMT.finditer(p):
                if m.start() > i:
                    parts.append([[p[i:m.start()]]])
                if m.group(0) != '%%':
                    parts.append(vals[k] if k < len(vals) else [[UNK]])
                    k += 1
                i = m.end()
            if i < len(p):
                parts.append([[p[i:]]])
        out += tr_product(parts)
    return tr_cap(out)


def tr_array(d, a, b, ctx):
    """[base, 'orders', id].join('/')"""
    e = tr_close(d.code, a, b)
    m = re.compile(r'\s*\.\s*join\s*\(\s*').match(d.code, e + 1, b) if e > 0 else None
    sep = next((d.live[q + 1:x - 1] for q, x in d.strs.items() if m and e < q < b), None)
    if sep is None:
        return [[UNK]]
    lists = []
    for k, (x, y) in enumerate(tr_split(d, a + 1, e)):
        lists += ([[[sep]]] if k else []) + [tr_eval(d, x, y, ctx.at())]
    return tr_product(lists)


def tr_value(d, r):
    """이름 붙은 인자(path: x · path = x)의 값 부분."""
    m = re.compile(r'[A-Za-z_]\w*\s*(?::(?!:)|=(?![=>]))\s*').match(d.code, r[0], r[1])
    if not m:
        return r
    k = m.end()
    while d.code[k - 1].isspace():
        k -= 1
    return tr_trim(d, k, r[1])


def tr_args(fn, args, d, ctx):
    """부르는 자리의 인자를 매개변수에 맞춘다: {번호: (글, a, b, 자리)}."""
    out, lang = {}, _TRL(file_info[fn['rel']]['lang'])
    labels = {p['label'] or p['name']: k for k, p in enumerate(fn['params'])}
    pos = 0
    for r in args:
        m = re.compile(r'([A-Za-z_]\w*)\s*(?::(?!:)|=(?![=>]))').match(d.code, r[0], r[1]) if lang in ('swift', 'kotlin') else None
        if m and m.group(1) in labels:
            pos = labels[m.group(1)]
            r = tr_value(d, r)
        if pos < len(fn['params']):
            out[pos] = (d, r[0], r[1], ctx)
        pos += 1
    return out


def tr_returns(fn):
    if fn['expr']:
        return [(fn['a'], fn['b'])]
    code, d, out = file_info[fn['rel']]['code'], tr_doc(fn['rel']), []
    inner = [(g['a'], g['b']) for g in tr_inner(fn) if g['b'] <= fn['b']]
    for m in re.compile(r'\breturn\b').finditer(code, fn['a'], fn['b']):
        if not any(x <= m.start() < y for x, y in inner):
            out.append((m.end(), tr_expr_end(d, m.end(), _TRL(file_info[fn['rel']]['lang']))))
    if not out and _TRL(file_info[fn['rel']]['lang']) == 'swift':       # return 을 생략한 한 줄 본문
        a, b = tr_trim(d, fn['a'] + 1, fn['b'] - 1)
        if '\n' not in d.live[a:b]:
            out.append((a, b))
    return tr_cap(out)


def tr_inline(fn, args, d, ctx):
    """값을 돌려주는 함수를 부른 자리에서 펼친다."""
    if fn['id'] in ctx.bind or ctx.depth > TR_DEPTH - 2:
        return [[UNK]]
    rets = tr_returns(fn)
    if not rets:
        return [[UNK]]
    bind = dict(ctx.bind)
    bind[fn['id']] = tr_args(fn, args, d, ctx)
    out = []
    for a, b in rets:
        out += [v for v in tr_eval(tr_doc(fn['rel']), a, b, TrCtx(fn['rel'], a, bind, ctx.depth + 1, ctx.used)) if v not in out]
    return tr_cap(out)


_tr_spots = {}
_TR_TYPED = re.compile(r'\s*[?!]?\s*:\s*(?:any\s+|some\s+)?([A-Z]\w*)')
_TR_TYPED_C = re.compile(r'\b([A-Z]\w*)(?:<[^<>;=]*>)?\s+$')
_TR_TYPED_END = re.compile(r'\s*[;=,)]')
_TR_TYPED_NEW = re.compile(r'\s*=\s*(?:new\s+)?([A-Z]\w*)\s*(?:<[^<>]*>)?\s*(?:[(.]|$)')


def tr_spots(rel):
    """파일의 낱말마다 나온 자리: {낱말: [위치]}. 변수마다 파일 전체를 다시 훑지 않게 한 번만 모은다."""
    if rel not in _tr_spots:
        by = _tr_spots[rel] = {}
        for m in re.compile(r'[\w$]+').finditer(file_info[rel]['code']):
            by.setdefault(m.group(0), []).append(m.start())
    return _tr_spots[rel]


def tr_var_type(name, rel, pos):
    """변수 이름 → 선언에 적힌 타입 이름. 이 파일의 선언만 본다(가장 가까운 앞의 것부터)."""
    got = _tr_types.get((rel, name))
    if got is None:
        code, rows, late = file_info[rel]['code'], {}, []
        for q in tr_spots(rel).get(name, ()):
            m = _TR_TYPED.match(code, q + len(name)) if code[q - 1:q] != '.' else None
            if m:                                     # name: Type
                rows[q] = m.group(1)
            m = _TR_TYPED_C.search(code, max(0, q - 200), q) if _TR_TYPED_END.match(code, q + len(name)) else None
            if m:                                     # Type name
                rows.setdefault(m.start(), m.group(1))
            m = _TR_TYPED_NEW.match(code, q + len(name))
            if m:                                     # name = new Type(…)
                late.append((q, m.group(1)))
        for q, t in late:
            rows.setdefault(q, t)
        at = sorted(rows)
        got = _tr_types[(rel, name)] = (at, [rows[x] for x in at])
    at, types = got
    if not at:
        return None
    k = bisect_right(at, pos)
    return types[k - 1] if k else types[0]


def tr_is_kind(ns, owner, typ):
    """owner(함수를 담은 타입)가 typ 자신이거나 typ 을 상속 · 채택했거나, typ 이 owner 를 상속했는가."""
    owner = owner.split('.')[0]
    if owner == typ:
        return True
    names = lambda t: {units[x]['name'].split('+')[0] for x in ancestors_of(t)}
    return any(typ in names(t) or typ in units[t]['conforms'] for t in by_name[ns].get(owner, []) if units[t]['file']) \
        or any(owner in names(t) for t in by_name[ns].get(typ, []) if units[t]['file'])


def tr_pick(funcs, nargs=None):
    if nargs is not None and len(funcs) > 1:
        funcs = [f for f in funcs if len(f['params']) == nargs] or [f for f in funcs if len(f['params']) >= nargs] or funcs
    if len(funcs) > 1:
        tr_torn_now[:] = funcs
    return funcs[0] if len(funcs) == 1 else None


tr_torn_now = []         # 방금 tr_pick 이 하나로 정하지 못한 함수들


def tr_callee(rel, name, recv, pos, nargs, chain=''):
    """rel 의 pos 에서 recv.name(…) 으로 부른 함수. recv 는 바로 앞 이름('' 이면 그냥 부른 것), chain 은 그 앞 글. 하나로 정하지 못하면 None."""
    fi, ns = file_info[rel], tr_ns(rel)
    lang = _TRL(fi['lang'])
    mine = [f for f in tr_named(rel, name)]
    if lang == 'ts':
        if not recv:
            top = [f for f in mine if f['owner'] in ('', None) or any(g['a'] <= f['start'] < g['b'] for g in tr_enclosing(rel, pos))]
            if top:
                return tr_pick(top, nargs)
            if name in tr_imports(rel):
                t, orig = tr_imports(rel)[name]
                hit = tr_exported(t, orig) if orig != '*' else None
                return tr_pick([f for f in tr_named(hit[0], hit[1]) if f['owner'] == ''], nargs) if hit else None
            return tr_pick([f for g in [tr_destructured(rel, name)] if g for f in tr_named(g, name)], nargs)
        if recv in ('this', 'super'):
            here = tr_type_at(fi, pos) or _tr_owner(fi, next((f['start'] for f in tr_enclosing(rel, pos)[::-1]), pos))
            hit = [f for f in mine if f['owner'] == here]
            if hit:
                return tr_pick(hit, nargs)
            m = re.search(r'\bclass\s+' + re.escape(here or '?') + r'\b[^{]*?\bextends\s+([\w$]+)', fi['code'])
            return tr_owned(rel, m.group(1), name, nargs) if m else None
        return tr_owned(rel, recv, name, nargs, pos, chain)
    if not recv and by_name[ns].get(name):              # new HttpCaller(url): 생성자
        return tr_pick([f for t in by_name[ns][name] if units[t]['file'] for f in tr_named(units[t]['file'], name) if f['unit'] == t], nargs)
    if not recv or recv in ('this', 'self', 'super', 'Self'):
        here = [ui for ui in fi['units'] if any(a <= pos <= b for a, b in units[ui]['ranges'])]
        for ui in here:
            pool = [ui] + [x for x in family_of(ui) if x != ui] + ancestors_of(ui)
            for t in pool:
                hit = [f for f in tr_named(units[t]['file'], name) if f['unit'] == t]
                if hit:
                    return tr_pick(hit, nargs)
        if not recv and lang in ('kotlin', 'swift'):
            hit = [f for r in file_info if file_info[r]['units'] and file_info[r]['lang'] == fi['lang'] and tr_ns(r) == ns
                   for f in tr_named(r, name) if units[f['unit']].get('decl') == 'file' and re.search(r'\bfunc?\s+(?:<[^>]*>\s*)?$', file_info[r]['code'][max(0, f['start'] - 120):f['start']])]
            return tr_pick(hit, nargs)
        return None
    typ = recv if by_name[ns].get(recv) else tr_var_type(recv, rel, pos)
    if not typ:
        m = re.search(r'\b([A-Z]\w*)\s*(?:\(\s*\)\s*)?\.\s*' + re.escape(recv) + r'\s*(?:\(\s*\)\s*)?$', chain)        # ApiClient.shared.post(…) · ApiClient.getInstance().post(…)
        typ = m.group(1) if m else None
    if not typ:
        return None
    pool = [t for t in by_name[ns].get(typ, []) if units[t]['file']]
    pool += [x for t in list(pool) for x in family_of(t) + ancestors_of(t) if x not in pool]
    hit = [f for t in dict.fromkeys(pool) for f in tr_named(units[t]['file'], name) if f['unit'] == t]
    if not hit:              # 인터페이스 · 프로토콜로 받았다: 그것을 구현한 타입의 함수
        hit = [f for t, x in enumerate(units) if x['file'] and NS[x['sys']] == ns and typ in x['conforms'] and _TRL(file_info[x['file']]['lang']) == lang
               for f in tr_named(x['file'], name) if f['unit'] == t]
    return tr_pick(hit, nargs)


_tr_used = {}


def tr_destructured(rel, name):
    """const { get } = useApi() · useApi 를 가져온 파일."""
    if rel not in _tr_used:
        by = _tr_used[rel] = {}
        for m in re.finditer(r'\{([^{}]*)\}\s*=\s*(?:await\s+)?([\w$]+)\s*\(', file_info[rel]['code']):
            if m.group(2) in tr_imports(rel):
                for w in re.findall(r'[\w$]+', m.group(1)):
                    by.setdefault(w, m.group(2))
    src = tr_imports(rel).get(_tr_used[rel].get(name))
    hit = tr_exported(*src) if src and src[1] != '*' else None
    return hit[0] if hit else None


def tr_owned(rel, recv, name, nargs, pos=0, chain='', depth=0):
    """TS: recv 객체 · 클래스 · 모듈의 함수 name."""
    fi = file_info[rel]
    hit = [f for f in tr_named(rel, name) if f['owner'] == recv]
    if hit:
        return tr_pick(hit, nargs)
    if depth > 3:
        return None
    if recv in tr_imports(rel):
        t, orig = tr_imports(rel)[recv]
        if orig == '*':
            x = tr_exported(t, name)
            return tr_pick([f for f in tr_named(x[0], x[1]) if f['owner'] in ('', 'default', 'exports')], nargs) if x else None
        x = tr_exported(t, orig)
        if not x:
            return None
        return tr_owned(x[0], x[1], name, nargs, 0, '', depth + 1)
    if (rel, recv) not in _tr_makes:
        _tr_makes[(rel, recv)] = re.search(r'(?<![\w$.])' + re.escape(recv) + r'\s*(?::[^=;\n]+)?=\s*(?:await\s+)?(new\s+)?([\w$]+)\s*(?:<[^<>]*>)?\s*(\.\s*\w+\s*)?\(', fi['code'])
    m = _tr_makes[(rel, recv)]
    if m:                    # const api = new ApiClient(…) · const api = createApi(…) · ApiClient.getInstance()
        made = m.group(2)
        if m.group(1) or m.group(3) or made[:1].isupper():
            return tr_owned(rel, made, name, nargs, 0, '', depth + 1) if made != recv else None
        src = (rel, made) if tr_named(rel, made) else tr_exported(*tr_imports(rel)[made]) if made in tr_imports(rel) and tr_imports(rel)[made][1] != '*' else None
        if src:
            maker = [f for f in tr_named(src[0], src[1])]
            return tr_pick([f for f in tr_named(src[0], name) if any(g['a'] <= f['start'] < g['b'] for g in maker)], nargs)
        return None
    typ = tr_var_type(recv, rel, pos)
    return tr_owned(rel, typ, name, nargs, 0, '', depth + 1) if typ and typ != recv else None


def tr_find_func(d, a, b, head, suf, ctx):
    """식 안의 호출 head.….last( 이 가리키는 함수."""
    if any(s[0] != '.' for s in suf) or len(suf) > 2:
        return None
    names = [head] + [s[1] for s in suf]
    return tr_callee(ctx.rel, names[-1], names[-2] if len(names) > 1 else '', ctx.pos, None, '.'.join(names[:-1]))


# ── 내보내는 자리 찾기 ──
_TR_CALL = re.compile(r'((?:[A-Za-z_$][\w$]*\s*(?:\?|!!?)?\s*\.\s*)*[A-Za-z_$][\w$]*)\s*(?:<[^<>()]*(?:<[^<>()]*>[^<>()]*)?>)?\s*\(')
_tr_where = {}


def tr_place(rel, pos):
    """(유닛, 멤버|None). 클래스나 함수 밖(파일 맨 바깥)에 적힌 것은 그 파일에서 가장 가까운 유닛의 것으로 본다. 파일에 유닛이 없으면 None."""
    best, near = None, None
    for ui in file_info[rel]['units']:
        u = units[ui]
        if any(a <= pos <= b for a, b in u['ranges']):
            mi = member_at(u, pos)
            if mi is not None:
                return ui, mi
            best = best or (ui, None)
        elif not best:
            far = min(min(abs(a - pos), abs(b - pos)) for a, b in u['ranges']) if u['ranges'] else len(file_info[rel]['code'])
            near = min(near or (far, ui), (far, ui))
    return best or (near and (near[1], None))


def tr_text(v):
    """값 → 글. 매개변수 조각은 모르는 조각으로 바꾼다."""
    return ''.join(UNK if isinstance(p, tuple) else p for p in v)


_TR_STATIC = re.compile(r'\.(?:html?|png|jpe?g|gif|svg|webp|css|js|mjs|ico|woff2?|ttf|map|wasm)$', re.I)


def tr_path(v):
    """푼 값 → (경로 후보, 주소) · 'static'(정적 파일) · None(경로를 모른다)."""
    t = re.split(r'[?#]', tr_text(v))[0]
    if re.match(r'(?:data|blob|file|content|tel|mailto|sms|market|about|javascript|intent|wss?|chrome-extension):', t):
        return 'static'
    host, m = '', re.match(r'https?://([^/]*)', t)
    if m:
        host, t = ('' if UNK in m.group(1) else re.sub(r'//[^/]*@', '//', m.group(0))), t[m.end():]      # 주소에 적힌 계정(//아이디:비밀번호@)은 떼고 다룬다
    elif t.startswith(UNK):
        t = t.lstrip(UNK)
        if t and not t.startswith('/'):
            if not re.match(r'[A-Za-z][\w\-]*(?:/|\.\w+$|$)', t):      # base + "orders/list" 는 경로, url + "&a=b" 는 아니다
                return None
            t = '/' + t
    elif t and not t.startswith('/'):
        if not re.match(r'[A-Za-z][\w\-.]*(?:/|$)', t) or '/' not in t and not re.fullmatch(r'[A-Za-z][\w\-]*(?:\.\w+)?', t):
            return None
        t = '/' + t
    if host and t in ('', '/'):
        return host + '/', host                       # 주소만 적힌 호출: 그 서버의 맨 앞(/)을 부른다
    if not re.search(r'[A-Za-z]', t.replace(UNK, '')) or re.search(r'\s', t):
        return None                                   # 주소는 알아도 경로를 모르면 모르는 것이다
    if _TR_STATIC.search(t):
        return 'static'
    segs = [':p' if g and not g.strip(UNK) else g.replace(UNK, '') for g in t.split('/')]
    return host + '/'.join(segs), host


_TR_PATHISH = re.compile(r'(?i)(path|url|uri|endpoint|route|resource|href|api|link|target)')


def tr_open_param(v):
    """값이 어느 매개변수에서 정해지는가. 맨 앞(모르는 조각과 주소는 빼고)이 매개변수면 (조각 번호, True), 뒤쪽이면 (번호, False), 없으면 None."""
    lead = True
    for k, p in enumerate(v):
        if isinstance(p, tuple):
            return k, lead
        if p != UNK and not re.fullmatch(r'https?://[^/]*/?|/', p):
            lead = False
    return None


_TR_LATE = re.compile(r'\s*\.\s*method\s*=(?!=)\s*')


def tr_method_vals(R, m, args, d, ctx, fn, end):
    """HTTP 메서드: 정해진 것 · 정규식 묶음 · 인자 · 옵션 객체의 키 · 가까이 적힌 글. 값의 목록(매개변수일 수 있다) 또는 None."""
    if R.get('method_group') and m.group(R['method_group']):
        w = m.group(R['method_group'])
        return [[(R.get('method_map') or {}).get(w, re.sub(r'(?i)^(get|post|put|patch|delete|head).*', r'\1', w).upper())]]
    if R.get('method'):
        return [[R['method']]]
    lang = _TRL(file_info[ctx.rel]['lang'])
    if R.get('method_arg') is not None and R['method_arg'] < len(args):
        return tr_verb(d, *tr_value(d, args[R['method_arg']]), ctx)
    for label in R.get('method_label', []):
        for r in args:
            if re.match(re.escape(label) + r'\s*[:=]', d.code[r[0]:r[1]]):
                return tr_verb(d, *tr_value(d, r), ctx)
    for k in R.get('method_in', []):
        if k < len(args):
            rows = tr_member([('expr', d, *args[k], ctx)], 'method', ctx) or tr_member([('expr', d, *args[k], ctx)], 'type', ctx)
            x, y = tr_shell(d, *args[k])
            late, w = None, d.code[x:y]
            if re.fullmatch(r'[\w$]+', w) and d is tr_doc(ctx.rel):
                sets, spots = tr_sets(ctx.rel, w)[0], tr_spots(ctx.rel).get(w, [])
                k0 = bisect_left(sets, x)
                lo = max(fn['a'] if fn else 0, sets[k0 - 1] if k0 else 0)      # 이 이름을 만든 자리 뒤에서만, 가까운 것부터
                for q in reversed(spots[bisect_left(spots, lo):bisect_left(spots, x)][-40:]):
                    late = _TR_LATE.match(d.code, q + len(w)) if d.code[q - 1:q] != '.' else None
                    if late:
                        break
            if late:                                  # const init = {…}; init.method = 'PUT'
                at = late.end()
                while d.code[at - 1] != '=':
                    at -= 1
                at, _ = tr_trim(d, at, x)
                return (tr_verb_rows(rows, ctx) if rows and re.search(r'\bif\b[^;{}]*$|\bif\s*\([^;{}]*\)\s*\{\s*$', d.code[max(0, late.start() - 200):late.start()]) else []) + (tr_verb(d, at, tr_expr_end(d, at, lang), ctx) or [[UNK]])
            if rows:
                return tr_verb_rows(rows, ctx)
            if (d.code[x:x + 1] != '{' or tr_props(d, x, y)[1]) and not (k == 0 and k == R.get('url')):
                return [[UNK]]                        # 옵션을 다른 곳에서 만들었다: 메서드를 모른다
    if R.get('method_near'):
        lo = d.code.rfind(';', 0, end - 1) if lang == 'java' else fn['a'] if fn else max(0, end - 300)
        hi = fn['b'] if fn else min(len(d.code), end + 400)
        text = d.live[end:hi]
        if R.get('near_before'):
            text = d.live[max(lo, end - 400, 0):end] + '\x00' + text
        stop = re.search(R['near_stop'], text) if R.get('near_stop') else None
        nm = re.search(R['method_near'], text[:stop.start()] if stop else text)
        if nm:
            g = next((x for x in nm.groups() if x), None)
            if g and re.fullmatch(r'(?i)get|post|put|patch|delete|head', g):
                return [[g.upper()]]
            if g:
                at = d.live.find(nm.group(0), max(0, end - 400 if R.get('near_before') else end))
                return tr_verb(None, 0, 0, ctx, g) if at < 0 else tr_verb(d, at + nm.start(nm.lastindex) - nm.start(), at + nm.end(nm.lastindex) - nm.start(), ctx)
    return None


def tr_verb(d, a, b, ctx, text=None):
    raw = text if text is not None else d.live[a:b].strip()
    m = re.fullmatch(r'(?:[\w.]*\.)?(get|post|put|patch|delete|head)', raw, re.I)      # .post · HttpMethod.POST · Request.Method.POST
    if m and (raw.startswith('.') or '.' in raw or raw.isupper()):
        return [[m.group(1).upper()]]
    return tr_eval(d, a, b, ctx) if d else None


def tr_verb_rows(rows, ctx):
    out = []
    for r in rows:
        out += tr_verb(r[1], *tr_trim(r[1], r[2], r[3]), r[4]) or [[UNK]] if r[0] == 'expr' else tr_rows_eval([r], ctx)
    return out


def tr_verbs(vals):
    """메서드 값 → ['POST'] · 갈래마다 다르면 ['POST', 'PUT']. 하나라도 모르면 []."""
    got = [v[0].upper() if len(v) == 1 and isinstance(v[0], str) and v[0] != UNK else '' for v in vals or []]
    got = list(dict.fromkeys(got))
    return got if got and all(v in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD') for v in got) else []


def tr_url_of(R, m, args, d, ctx, chain):
    """주소 인자의 값들과 그 자리 (값, 위치). 이 꼴이 아니면 None."""
    if R.get('url') == 'recv':
        dot = d.code.rfind('.', 0, d.code.find('(', ctx.pos))
        a = dot
        depth = 0
        while a > 0:                                 # 받는 쪽 식의 처음까지
            c = d.code[a - 1]
            if c in ')]':
                depth += 1
            elif c in '([':
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and c in '=;{},&|!?:\n':
                break
            a -= 1
        a, b = tr_trim(d, a, dot)
        w = re.match(r'(?:return|await|val|var|let)\s+', d.code[a:b])
        a += w.end() if w else 0
        return tr_eval(d, a, b, ctx), a
    for label in R.get('url_label', []):
        for r in args:
            if re.match(re.escape(label) + r'\s*[:=]', d.code[r[0]:r[1]]):
                x = tr_value(d, r)
                return tr_eval(d, *x, ctx), x[0]
    k = R.get('url')
    if not isinstance(k, int) or k >= len(args):
        return None
    a, b = tr_value(d, args[k]) if _TRL(file_info[ctx.rel]['lang']) in ('kotlin', 'swift') else args[k]
    x, y = tr_shell(d, a, b)
    keys = R.get('url_key')
    obj = d.code[x:x + 1] == '{'
    if keys and not obj and x not in d.strs:         # 옵션 객체를 변수로 만들어 넘긴 꼴: request(options)
        rows = tr_ref(d, x, y, ctx)
        obj = bool(rows) and all(r[0] == 'expr' and r[1].code[slice(*tr_shell(r[1], r[2], r[3]))][:1] == '{' for r in rows) or R.get('url_key_only')
    if keys and obj:
        rows = next((r for r in (tr_member([('expr', d, a, b, ctx)], k_, ctx) for k_ in keys) if r), [])
        if not rows:
            return [[UNK]], a                         # axios({ ...opts }) · 주소 열쇠가 없는 객체: 요청은 맞는데 주소를 모른다
        vals = tr_rows_eval(rows, ctx)
        base = tr_member([('expr', d, a, b, ctx)], 'baseURL', ctx)
        return (tr_product([[tr_rstrip(v) for v in tr_rows_eval(base, ctx)], [tr_slash(v) for v in vals]]) if base else vals), a
    if R.get('url_key_only') and not obj:
        return None
    return tr_eval(d, a, b, ctx), a


def tr_instance_base(rel, recv, depth=0):
    """recv 가 axios.create({baseURL}) 로 만든 것인가: 기준 주소의 값들, 기준 주소를 적지 않았으면 [], 아니면 None."""
    fi = file_info[rel]
    if depth > 3:
        return None
    if recv in tr_imports(rel) and tr_imports(rel)[recv][1] != '*':
        hit = tr_exported(*tr_imports(rel)[recv])
        return tr_instance_base(hit[0], hit[1], depth + 1) if hit else None
    for m in re.finditer(r'(?<![\w$.])(?:this\s*\.\s*)?' + re.escape(recv) + r'\s*(?::[^=;\n]+)?=\s*(?:axios|ky|got)(?:\.default)?\s*\.\s*(?:create|extend)\s*\(', fi['code']) if recv != 'default' else re.finditer(r'\bexport\s+default\s+(?:axios|ky|got)\s*\.\s*(?:create|extend)\s*\(', fi['code']):
        d, e = tr_doc(rel), tr_close(fi['code'], m.end() - 1)
        args, ctx = tr_split(d, m.end(), e), TrCtx(rel, m.start())
        rows = next((r for r in (tr_member([('expr', d, *args[0], ctx)], k, ctx) for k in ('baseURL', 'prefixUrl')) if r), []) if args else []
        return tr_rows_eval(rows, ctx) if rows else []
    return None


_TR_MAKER = re.compile(r'\b(?:axios|ky|got)(?:\s*\.\s*default)?\s*\.\s*(?:create|extend)\s*\(')
tr_has_maker = any(_TR_MAKER.search(f['code']) for f in file_info.values() if f['lang'] in ('ts', 'js'))


def tr_instances(rel):
    """이 파일에서 쓰는 이름 가운데 axios.create(…) 로 만든 것: {이름: 기준 주소의 값들}."""
    if not tr_has_maker:
        return {}
    names = {m.group(1) for m in re.finditer(r'([\w$]+)\s*(?::[^=;\n]+)?=\s*(?:axios|ky|got)\b', file_info[rel]['code'])} | set(tr_imports(rel))
    return {n: b for n in names for b in [tr_instance_base(rel, n)] if b is not None}


tr_nav_lits, tr_screens = set(), defaultdict(set)     # 화면 이동에 쓰인 문자열 · 시스템이 화면으로 정의한 경로
tr_sure = set()          # 그 가운데 태그 · 비교 · 화면 정의에 바로 적힌 글. 상수에 담은 글은 요청에도 쓰일 수 있어 가른다
tr_nav_spans = []        # 화면을 옮기는 호출의 범위: 그 안에 바로 적힌 글은 틀림없이 화면 경로다
_tr_emitted = []         # (유닛, 멤버, 메서드, 경로, 규칙, 위치, 쓰인 문자열들, 다른 주소들, 부른 자리의 범위)
tr_partial = set()       # 갈래의 일부만 읽은 자리: 이어진 선이 있어도 '읽지 못한 호출'로 남긴다


def tr_emit(rel, pos, vals, method, rid, used):
    """푼 값들을 호출 후보로. 돌려주는 것은 (읽은 것이 있는가, 읽지 못한 갈래가 있는가)."""
    where, by, dead, miss = tr_place(rel, pos), {}, False, False
    for v in vals:
        got = tr_path(v)
        if got == 'static':
            dead = True                              # 정적 파일이나 주소가 아닌 것: API 호출이 아니다
        elif got:
            path, host = got
            by.setdefault(path[len(host):], []).append(host)
        elif UNK in tr_text(v):
            miss = True
    if not where:                                    # 어느 유닛에도 들지 않는 자리
        trace_stats['outside'] += 1
        return bool(by) or dead, miss
    end = max(pos, tr_close(file_info[rel]['code'], file_info[rel]['code'].find('(', pos)))
    for path, hosts in by.items():
        known = [h for h in dict.fromkeys(hosts) if h]
        for verb in method or ['ANY']:
            _tr_emitted.append((where[0], where[1], verb, (known[0] if known else '') + path, rid, pos, set(used), known, (rel, pos, end)))
    return bool(by) or dead, miss


def tr_miss(rel, pos, call, why, partial=False):
    where = tr_place(rel, pos)
    if where:
        unread_calls.append([where[0], where[1], pos, call, why])
        if partial:
            tr_partial.add((where[0], pos))


tr_wraps = []            # 감싼 함수: dict(fn, vals, method, rid, kind, call, step, quiet)
_tr_seen_wrap = set()
tr_settled = defaultdict(list)     # 파일마다 매듭지은 자리들


def tr_settle(rel, pos, vals, method, rid, kind, call, used, step, quiet, origin):
    """내보내는 자리(또는 감싼 함수를 부른 자리) 하나를 매듭짓는다: 후보로 내거나, 감싼 함수로 올려 보내거나, 읽지 못했다고 남긴다."""
    up, done = {}, []
    tr_settled[rel].append(pos)
    for v in vals:
        o = tr_open_param(v)
        if o is None:
            done.append(v)
            continue
        k, lead = o
        fid, idx, key = v[k][1:]
        fn = TR_FUNCS[fid]
        p = fn['params'][idx]
        name = key or p['name']
        before = tr_text(v[:k])
        # 앞에 경로가 적혀 있고 뒤에 매개변수가 온다('/orders/' + id · '/api' + path). 이름이 경로를 뜻하거나 부르는 자리에서 경로를 넘길 때만 감싼 함수로 본다
        if lead or _TR_PATHISH.search(name) or tr_passes_path(fn, idx, key):
            up.setdefault(fid, []).append(v)
        else:
            done.append(v)
    sure = lambda why: 'maybe' if quiet else why      # 흔한 이름(api.get)이라 요청인지 확실하지 않은 자리도 빠뜨리지 않고, 확실하지 않다고 적는다
    if kind == 'nav':
        tr_nav_lits.update(used)
        g = tr_nav_guess.get(tr_nav_from.get(origin)) if step else None
        if g:                                         # 감싼 함수를 부른 자리: 근거는 감싼 함수 안의 호출과 같다
            tr_nav_guess.setdefault((rel, file_info[rel]['code'].find('(', pos)), [call, g[1], g[2], []])[3].extend(tr_text(v) for v in done)
        tr_nav_spans.append((rel, pos, tr_close(file_info[rel]['code'], file_info[rel]['code'].find('(', pos))))
    elif done:
        read, miss = tr_emit(rel, pos, done, tr_verbs(method), rid, used)
        if not read and not up:
            tr_miss(rel, pos, call, sure('value'))
        elif miss:
            tr_miss(rel, pos, call, 'part', True)
    if tr_over[0] and kind != 'nav':
        tr_miss(rel, pos, call, 'many', True)
    tr_over[0] = False
    for fid, vs in up.items():
        key = (fid, repr(vs), repr(method), rid)       # 한 함수가 같은 주소로 GET 과 POST 를 둘 다 보낼 수 있다
        if key in _tr_seen_wrap or step >= TR_STEPS:
            if step >= TR_STEPS and kind != 'nav':
                tr_miss(rel, pos, call, sure('deep'))
            continue
        _tr_seen_wrap.add(key)
        tr_wraps.append(dict(fn=TR_FUNCS[fid], vals=vs, method=method, rid=rid, kind=kind, call=call, used=list(used), step=step, quiet=quiet, at=(rel, pos), origin=origin))


_tr_sites, _tr_named_sites, _tr_torn_sites = {}, {}, {}
_tr_alias, _tr_word_files = None, {}


def tr_aliases():
    """다른 이름으로 가져온 함수: {(파일, 이름): {지역 이름}}."""
    global _tr_alias
    if _tr_alias is None:
        _tr_alias, memo = {}, {}
        for rel, fi in file_info.items():
            if _TRL(fi['lang']) == 'ts' and fi['units']:
                for n, hit in tr_imports(rel).items():
                    if hit[1] != '*':
                        if hit not in memo:
                            memo[hit] = tr_exported(*hit)
                        if memo[hit] and memo[hit][1] != n:
                            _tr_alias.setdefault(memo[hit], set()).add(n)
    return _tr_alias


def tr_sites_named(ns, lang, name):
    """name(…) 이라고 부르는 자리를 모두 한 번만 풀어, 가리키는 함수마다 나눠 담는다: {함수 번호: [(파일, 위치, 인자 범위들, new 인가)]}.
    같은 이름의 함수가 파일마다 있어도(load · save) 부르는 자리를 함수 수만큼 되풀이해 풀지 않는다."""
    if (ns, lang, name) in _tr_named_sites:
        return _tr_named_sites[(ns, lang, name)]
    out = _tr_named_sites[(ns, lang, name)] = {}
    if not _tr_word_files:
        for rel, fi in file_info.items():
            if fi['units'] and 'live' in fi and _TRL(fi['lang']) in TR_LANGS:
                for w in tr_words(rel):
                    _tr_word_files.setdefault((tr_ns(rel), _TRL(fi['lang']), w), []).append(rel)
    rx = re.compile(re.escape(name) + r'\s*(?:<[^<>()]*(?:<[^<>()]*>[^<>()]*)?>)?\s*\(')
    for rel in _tr_word_files.get((ns, lang, name), ()):
        d, code, defs = tr_doc(rel), file_info[rel]['code'], tr_starts(rel)
        for q in tr_words(rel).get(name, ()):
            m = rx.match(code, q)
            lead = re.search(r'\b(function|fun|func|void|new)\s+$', code[max(0, q - 12):q]) if m else None
            if not m or q in defs or lead and lead.group(1) != 'new':
                continue
            e = tr_close(code, m.end() - 1)
            if e < 0:
                continue
            head = code[max(0, q - 160):q]
            rm = re.search(r'([A-Za-z_$][\w$]*)\s*(?:\(\s*\)\s*)?(?:\?|!!?)?\s*\.\s*$', head)
            if not rm and head.rstrip().endswith('.'):
                continue
            args = tr_split(d, m.end(), e)
            tr_torn_now.clear()
            got = tr_callee(rel, name, rm.group(1) if rm else '', q, len(args), head[:rm.end(1)] if rm else '')
            if got:
                out.setdefault(got['id'], []).append((rel, q, args, bool(lead)))
            else:
                if tr_torn_now:                       # 이름이 같은 함수가 여럿이라 정하지 못한 자리
                    _tr_torn_sites[(rel, q)] = list(tr_torn_now)
    return out


def tr_call_sites(fn):
    """fn 을 부르는 자리: [(파일, 위치, 인자 범위들)]."""
    if fn['id'] not in _tr_sites:
        name = fn['name']
        made = name == (fn['owner'] or '').split('.')[-1]          # 생성자
        ns, lang = tr_ns(fn['rel']), _TRL(file_info[fn['rel']]['lang'])
        names = [name] + (sorted(tr_aliases().get((fn['rel'], name), ())) if lang == 'ts' else [])
        _tr_sites[fn['id']] = [(rel, q, args) for n in names for rel, q, args, new in tr_sites_named(ns, lang, n).get(fn['id'], ()) if made or not new]
    return _tr_sites[fn['id']]


_tr_given = {}


def tr_handed(fn):
    """함수를 값으로 넘긴 자리: useSWR('/a', fetcher) 는 앞 인자를, ['/a', '/b'].map(load) 는 목록의 것을 넘겨 부른다. [(파일, 위치, [(a, b)])]."""
    out, name = [], fn['name']
    if _TRL(file_info[fn['rel']]['lang']) != 'ts' or not name:
        return out
    if not _tr_given:                                 # (이름) · (…, 이름) 처럼 이름만 인자로 넘긴 자리를 이름으로 모아 둔다
        _tr_given[''] = []
        for rel, fi in file_info.items():
            if _TRL(fi['lang']) == 'ts' and fi['units']:
                for m in re.finditer(r'[(,]\s*([A-Za-z_$][\w$]*)\s*(?=[,)])', fi['code']):
                    _tr_given.setdefault(m.group(1), []).append((rel, m))
    mine = {}
    for n in sorted({name, *tr_aliases().get((fn['rel'], name), ())}):
        for rel, m in _tr_given.get(n, ()):
            if (rel, n) not in mine:
                src = tr_imports(rel).get(n)
                mine[(rel, n)] = n == name if rel == fn['rel'] else bool(src) and src[1] != '*' and tr_exported(*src) == (fn['rel'], name)
            if mine[(rel, n)]:
                d, code = tr_doc(rel), file_info[rel]['code']
                depth, k = 0, m.start(1) - 1
                while k >= 0 and not (code[k] == '(' and depth == 0):       # 이 이름을 인자로 받는 호출의 여는 괄호
                    depth += (code[k] in ')]}') - (code[k] in '([{')
                    if depth < 0:
                        break
                    k -= 1
                w = re.search(r'([\w$]+)\s*(?:<[^()]*>)?\s*$', code[max(0, k - 120):k]) if k >= 0 and code[k] == '(' else None
                if not w or w.group(1) in TR_KEYWORDS or w.group(1) in ('function', 'constructor'):
                    continue
                at = max(0, k - 120) + w.start(1)
                if at in tr_starts(rel) or re.match(r'\s*(?::[^=;{}()]*)?(?:=>|\{)', code[tr_close(code, k) + 1:tr_close(code, k) + 200]) or any(p['name'] == n or n in (p['keys'] or ()) for g in tr_enclosing(rel, m.start(1)) for p in g['params']):
                    continue                          # 함수를 정의하는 자리의 매개변수이거나, 이름이 같은 매개변수를 넘긴 것이다
                before = tr_split(d, k + 1, m.start(1))
                if w.group(1) in ('map', 'forEach', 'flatMap') and not before:
                    b = code.rfind('.', 0, at)
                    a = b
                    while a > 0 and (code[a - 1].isalnum() or code[a - 1] in '_$.'):
                        a -= 1
                    if code[b - 1:b] == ']':
                        a, depth = b, 0
                        while a > 0:
                            a -= 1
                            depth += (code[a] in ')]}') - (code[a] in '([{')
                            if depth == 0:
                                break
                    rows = tr_items(d, a, b, TrCtx(rel, at)) if a < b else None
                    out += [(rel, at, r) for r in rows or ()]
                elif before:
                    out.append((rel, at, ('expr', d, *before[0], TrCtx(rel, at))))
    return out


def tr_passes_path(fn, idx, key):
    """부르는 자리에서 이 매개변수에 슬래시가 든 글을 넘기는가."""
    for rel, pos, args in tr_call_sites(fn)[:12]:
        arg = tr_args(fn, args, tr_doc(rel), TrCtx(rel, pos)).get(idx)
        if arg:
            vals = tr_eval(*arg[:3], arg[3].at()) if not key else tr_rows_eval(tr_member([('expr', *arg)], key, arg[3]), arg[3])
            if any(isinstance(p, str) and '/' in p for v in vals for p in v):
                return True
    return False


def tr_subst(v, bound, ctx):
    """감싼 함수의 값에 부르는 자리의 인자를 넣는다."""
    lists = []
    for p in v:
        if isinstance(p, tuple) and p[1] in bound:
            fn, args = bound[p[1]]
            arg = args.get(p[2])
            if arg is None:
                x = fn['params'][p[2]]['dflt'] if p[2] < len(fn['params']) else None
                lists.append(tr_eval(tr_doc(fn['rel']), *x, TrCtx(fn['rel'], fn['start'], None, 1, ctx.used)) if x and not p[3] else [[UNK]])
            elif p[3]:
                rows = tr_member([('expr', *arg)], p[3], ctx)
                lists.append(tr_rows_eval(rows, ctx) if rows else [[UNK]])
            else:
                lists.append(tr_eval(*arg[:3], arg[3].at()))
        else:
            lists.append([[p]])
    return tr_product(lists)


_TR_NAV_PKG = re.compile(r'^(?:react-router(?:-dom|-native)?|next/(?:navigation|router)|\$app/navigation|wouter(?:/.*)?|vue-router|@tanstack/\w+-router|expo-router|@remix-run/\w+|@reach/router|gatsby|@solidjs/router|solid-app-router|@angular/router|@react-navigation/.+|react-navigation|preact-router|page)$')
_TR_NAV_HOOK = re.compile(r'(?:^|\.)use\w*(?:Navigat\w*|Router|History|LinkTo)$')
_TR_NAV_WORDS = {'push', 'replace', 'navigate', 'prefetch', 'jumpTo', 'dismissTo', 'pushRoute', 'replaceRoute', 'navigateTo', 'navigateByUrl', 'linkTo'}
_TR_NAV_TYPES = {'Router', 'NavigateFunction', 'NavController', 'NavHostController', 'AppRouterInstance', 'NavigationProp', 'NativeStackNavigationProp', 'BrowserHistory', 'GoRouter'}
_TR_BIND = re.compile(r'\b(?:const|let|var)\s+(?:([\w$]+)|\{([^{}]*)\}|\[([^\[\]]*)\])\s*(?::[^=;\n]+)?=\s*(?:await\s+)?([\w$.]+)\s*(?:<[^()]*?>)?\s*(\(|;|\n|$)')


# 이름만 화면 이동 같은 호출. 화면 이동이라고 확인된 것(화면 이동 라이브러리의 훅 · 타입)이 아닌데 통신으로 보이면 잇지는 않고 자리를 알린다
_TR_NAV_BARE = re.compile(r'(?i)^[_$]*(?:app|web|root|main|nav)?_?(?:router|history|navigation|navigator|nav|navctrl|navcontroller|navigationcontroller|navigationref|coordinator|arouter\w*|context|location|window)$')
_TR_API_PATH = re.compile(r'(?i)^(?:https?://[^/]+)?/(?:[\w\-]+/)?(?:api|apis|openapi|rest|rpc|graphql|v\d+)(?:/|$)')
_TR_NAV_STD = re.compile(r'^use(?:Navigate|Navigation|Router|History|Location|LinkTo)$')      # 화면 이동 라이브러리들이 함께 쓰는 훅 이름. 감싸서 다시 내보낸 것(@/i18n/routing)도 화면 이동이다
tr_nav_sure = set()      # (파일, 여는 괄호 자리): 화면 이동 라이브러리에서 온 것으로 확인된 호출
tr_nav_guess = {}        # (파일, 여는 괄호 자리) → [부른 꼴, 이름이 통신 같은가, 모르는 패키지에서 온 것인가, 경로들]
tr_nav_from = {}         # (파일, 호출이 시작하는 자리) → tr_nav_guess 의 열쇠


def tr_nav_doubt(rel, open_, chain, foreign, paths, src=''):
    """화면 이동으로 본 호출 가운데 이름만 보고 그렇게 본 것을 적어 둔다. src: 훅에서 받은 이름이면 그 훅."""
    way = [x for x in chain.split('.')[:-1] if x != 'current']          # navigationRef.current.navigate
    recv = way[-1] if way else ''
    if (rel, open_) in tr_nav_sure or (_TR_NAV_STD.match(src) if src else not recv or _TR_NAV_BARE.match(recv)):
        return                                            # 화면 이동 그 자체의 이름이다(this.$router · 넘겨받은 router · useRouter 로 받은 것). 경로가 /api 로 시작하는 화면도 있다
    asks = any(x and not _TR_NAV_BARE.match(x) and _TR_ASKS.search(x) for x in (recv, src))
    g = tr_nav_guess.setdefault((rel, open_), [chain, False, False, []])
    g[1], g[2] = g[1] or asks, g[2] or foreign or bool(recv) and not _TR_NAV_BARE.match(recv)
    g[3] += [p for p in paths if p not in g[3]]


def tr_note_nav():
    """적어 둔 것을 알린다. 경로나 이름이 통신 같으면 읽지 못한 호출로, 모르는 것이면 API 와도 맞을 때만 알리도록 연결 단계에 넘긴다."""
    for (rel, open_), (chain, asks, foreign, paths) in tr_nav_guess.items():
        last = chain.split('.')[-1]
        pos = max(file_info[rel]['code'].rfind(last, 0, open_), 0)
        where = tr_place(rel, pos)
        if not where:
            continue
        if any(_TR_API_PATH.match(p) for p in paths) or asks and any(p.startswith(('/', 'http')) for p in paths):
            tr_miss(rel, pos, chain, 'nav')
        elif foreign:
            screen_lits.extend([where[0], where[1], '*', p, 'nav', pos] for p in paths if p.startswith('/'))


def tr_nav_names(rel):
    """화면을 옮기는 것으로 묶인 이름: [(이름, 'fn' 그대로 부른다 | 'obj' 그것의 push 등을 부른다, 시작, 끝, 근거)].
    근거: '' 화면 이동 라이브러리에서 왔거나 내 코드에서 확인했다 | 훅 이름(어디서 왔는지 모르거나 화면 이동 라이브러리가 아닌 패키지에서 왔다).
    훅에서 받은 것(const nav = useNavigate() · const { push } = useRouter() · const [, go] = useLocation())과 화면 이동 라이브러리에서 가져온 함수."""
    fi, out = file_info[rel], []
    code, live = fi['code'], fi['live']
    for m in re.finditer(r'\bimport\s+(?:type\s+)?(?:([\w$]+)\s*,?\s*)?(?:\{([^{}]*)\}\s*)?from\s*[\'"]([^\'"]+)[\'"]', live):
        if _TR_NAV_PKG.match(m.group(3)):
            names = [x.strip().partition(' as ')[::2] for x in (m.group(2) or '').split(',') if x.strip()] + ([(m.group(1), '')] if m.group(1) else [])
            for orig, alias in names:
                if re.fullmatch(r'(?:navigate|redirect|permanentRedirect|replace|push|goto|pushState|replaceState|prefetch|preloadData|route|page|linkTo)\w*', orig.strip()):
                    out.append(((alias or orig).strip(), 'fn', 0, len(code), ''))
                elif orig.strip() in ('router', 'history', 'Router', 'navigation'):
                    out.append(((alias or orig).strip(), 'obj', 0, len(code), ''))
    origin = {}
    for m in re.finditer(r'\bimport\s+(?:type\s+)?(?:([\w$]+)\s*,?\s*)?(?:\{([^{}]*)\}\s*)?from\s*[\'"]([^\'"]+)[\'"]', live):
        for x in [m.group(1) or ''] + (m.group(2) or '').split(','):
            origin[x.split(' as ')[-1].strip()] = bool(_TR_NAV_PKG.match(m.group(3)))
    if 'opens' not in fi:
        fi['opens'] = [b['open'] for b in fi['blocks']]
    for m in _TR_BIND.finditer(code):
        src, call = m.group(4), m.group(5) == '('
        last = src.split('.')[-1]
        if call and not (_TR_NAV_HOOK.search(src) or last == 'useLocation' and m.group(3) is not None):
            continue
        if not call and not re.search(r'(?i)(?:^|\.)(?:router|history|navigation)(?:\.(?:push|replace|navigate))?$', src) and not any(n == last and k == 'obj' for n, k, *_ in out):
            continue
        own = tr_callee(rel, last, '', m.start(), 0) if call else None
        if own and not re.search(r'(?i)navigat|router|history|location', file_info[own['rel']]['code'][own['a']:own['b']]):
            continue                                  # 이름만 같은 내 함수다
        why = '' if own or origin.get(src.split('.')[0]) else ('?' if src.split('.')[0] in origin else '') + last
        k = enclosing(fi['blocks'], fi['opens'], m.start())
        a, b = (fi['blocks'][k]['open'], fi['blocks'][k]['close']) if k >= 0 else (0, len(code))
        if m.group(1):
            whole = last in _TR_NAV_WORDS if not call else re.search(r'Navigat|LinkTo', last)
            out.append((m.group(1), 'fn' if whole else 'obj', a, b, why))
            if whole and call:
                out.append((m.group(1), 'obj', a, b, why))          # const navigation = useNavigation()
        elif m.group(2) is not None:
            for x in m.group(2).split(','):
                orig, _, alias = x.partition(':')
                if orig.strip() in _TR_NAV_WORDS:
                    out.append((re.sub(r'\s*=.*', '', (alias or orig)).strip(), 'fn', a, b, why))
                elif orig.strip() in ('router', 'history', 'navigation'):
                    out.append(((alias or orig).strip(), 'obj', a, b, why))
        elif m.group(3).count(',') == 1 and last == 'useLocation':
            out.append((m.group(3).split(',')[1].strip(), 'fn', a, b, why))
    return [x for x in out if x[0]]


_TR_STORE = re.compile(r'=\s*(?:new\s+)?(?:Map|WeakMap|Set|URLSearchParams|Headers|FormData|Redis|IORedis|LRU\w*|\w*Cache|\w*Storage)\b|=\s*(?:redis|memcached|caches)\b')


_tr_stores, _TR_GIVEN = {}, re.compile(r'\s*(?::[^=;\n]+)?(?==)')


def tr_not_http(rel, recv, pos):
    """client.get(key) 의 client 가 저장소이거나(Map · Redis), request.get('헤더') 처럼 서버가 받은 요청인가."""
    if (rel, recv) not in _tr_stores:
        code = file_info[rel]['code']
        m = next((m for q in tr_spots(rel).get(recv, ()) if code[q - 1:q] != '.' for m in [_TR_GIVEN.match(code, q + len(recv))] if m), None)
        _tr_stores[(rel, recv)] = bool(m and _TR_STORE.match(code, m.end()))
    if _tr_stores[(rel, recv)] or tr_var_type(recv, rel, pos) in ('Map', 'Set', 'Headers', 'Redis', 'RedisClient', 'RedisClientType', 'Cache', 'HttpServletRequest', 'ServerRequest', 'NextRequest'):
        return True
    return any(p['name'] == recv and any(re.fullmatch(r'res|response|reply|next', q['name']) for q in f['params']) for f in tr_enclosing(rel, pos) for p in f['params'])


def tr_run():
    by_lang = defaultdict(list)
    for pid, k, R in _SINKS:
        for lang in R['langs']:
            by_lang[lang].append((f"{pid}#{R.get('id', k)}", R, re.compile(R['match']), re.compile(R['recv']) if R.get('recv') else None))
    off_of = {s: set(SYS[s].get('rules_off') or []) for s in SYS}
    makes, handed = set(), []      # (이름공간, 내보내는 자리의 이름) · 이미 만든 요청 객체를 넘긴 자리
    owned = []           # (내 함수, 파일, 위치): 통신 라이브러리와 이름이 같은 내 함수를 부른 자리

    def sweep(only=None):
        for rel, fi in file_info.items():
            lang = fi['lang']
            if lang not in by_lang or 'live' not in fi or not fi['units'] or lang == 'objc' or only is not None and rel not in only:
                continue
            code, d = fi['code'], tr_doc(rel)
            off = off_of[units[fi['units'][0]]['sys']]
            inst = tr_instances(rel) if lang in ('ts', 'js') else {}
            words = [s for s in by_lang[lang] if s[0].split('#')[0] not in off and (inst or not s[1].get('instance'))]
            navs = tr_nav_names(rel) if lang in ('ts', 'js') else []
            nav_rule = next((x for x in words if x[1].get('kind') == 'nav'), None)
            if not words:
                continue
            quick = re.compile('|'.join([s[1]['quick'] for s in words if not s[1].get('instance')] + [r'(?<![\w$])' + re.escape(n) + r'(?![\w$])' for n in list(inst) + [x[0] for x in navs]]))
            if not quick.search(code):
                continue
            for m in _TR_CALL.finditer(code):
                if only is not None and m.start() not in only[rel]:
                    continue
                if not quick.search(m.group(1)):
                    continue
                chain = re.sub(r'[\s?!]', '', m.group(1))
                if chain.split('.')[-1] in TR_KEYWORDS:
                    continue
                open_ = m.end() - 1
                parts = chain.split('.')
                bound = [w for n, kind, a, b, w in navs if a <= m.start() < b and (kind == 'fn' and chain == n or kind == 'obj' and parts[-1] in _TR_NAV_WORDS and len(parts) > 1 and parts[-2] == n)] if nav_rule else []
                typed = nav_rule and len(parts) > 1 and parts[-1] in _TR_NAV_WORDS and tr_var_type(parts[-2], rel, m.start()) in _TR_NAV_TYPES
                goes = bool(bound) or typed
                for rid, R, rx, recv in ([nav_rule] if goes else words):
                    sm = goes or rx.search(chain)
                    if not sm:
                        continue
                    if R.get('new') and not re.search(r'\bnew\s+$', code[max(0, m.start() - 12):m.start()]):
                        continue
                    before = code[max(0, m.start() - 300):m.start(1) + len(m.group(1)) - len(chain.split('.')[-1])]
                    if recv and not recv.search(before + ' '):
                        continue
                    if re.search(r'\b(?:fun|func|function|void|class|extends|implements)\s+$', code[max(0, m.start() - 14):m.start()]) or m.start() in tr_starts(rel):
                        continue                          # 부르는 것이 아니라 그 이름의 함수를 정의하는 자리
                    nargs_end = tr_close(code, open_)
                    if nargs_end < 0:
                        break
                    args = tr_split(d, open_ + 1, nargs_end)
                    base = None
                    if inst:
                        base = inst.get(parts[-1] if len(parts) == 1 else parts[-2])
                        if base is None and R.get('instance'):
                            continue
                    if R.get('own_first') and base is None and only is None:
                        own = tr_callee(rel, parts[-1], parts[-2] if len(parts) > 1 else '', m.start(), len(args), '.'.join(parts[:-1]))
                        if own:                           # 이 코드에 정의된 함수다: 그 안의 진짜 내보내는 자리에서 거슬러 올라온다
                            if R.get('kind', 'http') == 'http':
                                owned.append((own, rel, m.start(), chain))
                            break
                    ctx = TrCtx(rel, m.start())
                    tr_over[0] = False
                    got = tr_url_of(R, sm, args, d, ctx, chain)
                    if got is None:
                        continue
                    vals, _ = got
                    if R.get('skip_built') and args:      # 이미 만든 요청 객체를 넘긴 것: 만든 자리에서 읽는다
                        ax, bx = tr_shell(d, *tr_value(d, args[0]))
                        word = d.code[ax:bx].strip()
                        typ = tr_var_type(word, rel, m.start()) if re.fullmatch(r'\w+', word) else None
                        if typ in R['skip_built'] and not tr_callee(rel, typ, '', m.start(), None) or re.match(r'(?:new\s+)?(?:' + '|'.join(R['skip_built']) + r')\b', word):
                            if not re.match(r'(?:new\s+)?(?:' + '|'.join(R['skip_built']) + r')\s*\(', word):
                                handed.append((rel, m.start(), chain, R['skip_built']))
                            break
                    if base:
                        vals = tr_product([[tr_rstrip(v) for v in base], [tr_slash(v) if isinstance(v[0], str) and v[0] != UNK and not v[0].startswith('http') else v for v in vals]])
                    if R.get('quiet') and not goes and len(parts) > 1 and not any(tr_path(v) for v in vals) and tr_not_http(rel, parts[-2], m.start()):
                        break
                    makes.add((tr_ns(rel), parts[-1]))
                    fn = next(iter(tr_enclosing(rel, m.start())), None)
                    meth = tr_method_vals(R, sm, args, d, ctx, fn, nargs_end + 1)
                    if R.get('kind') == 'nav':
                        if '' in bound or typed:
                            tr_nav_guess.pop((rel, open_), None)      # 화면 이동이 맞다
                            tr_nav_sure.add((rel, open_))
                        else:
                            tr_nav_from[(rel, m.start())] = (rel, open_)
                            tr_nav_doubt(rel, open_, chain, any(w.startswith('?') for w in bound), [tr_text(v) for v in vals if tr_open_param(v) is None], bound[0].lstrip('?') if bound else '')
                    tr_settle(rel, m.start(), vals, meth if meth is not None else [[R.get('default_method', 'GET')]], rid, R.get('kind', 'http'), chain, ctx.used, 0, bool(R.get('quiet')), (rel, m.start()))
                    break
    sweep()
    def climb(w, sites=None):
        """감싼 함수를 부르는 자리로 한 겹 올라간다."""
        sites = sites or [(rel, pos, args, None) for rel, pos, args in tr_call_sites(w['fn'])] + [(rel, pos, None, row) for rel, pos, row in tr_handed(w['fn'])]
        if not sites and w['kind'] == 'http' and not any(w['fn'] in fs for fs in _tr_torn_sites.values()):
            # 기준 주소만 넘겨받고 경로는 여기에 적혀 있으면(base + "/orders") 부르는 곳을 몰라도 읽은 것이다
            known = [[UNK if isinstance(p, tuple) else p for p in v] for v in w['vals'] for k, lead in [tr_open_param(v) or (0, False)]
                     if lead and k + 1 < len(v) and isinstance(v[k + 1], str) and re.match(r'/[A-Za-z]', v[k + 1])]
            if known and tr_emit(*w['at'], known, tr_verbs(w['method']), w['rid'], w['used'])[0] and len(known) == len(w['vals']):
                return
            cut = any(not (tr_open_param(v) or (0, True))[1] for v in w['vals'])      # '/api' + path: 규칙이 앞 글만 보고 읽은 경로는 잘린 것이다
            tr_miss(*w['at'], w['call'], 'maybe' if w['quiet'] else 'caller', cut)
        ways = {p[2] for v in w['vals'] for p in v if isinstance(p, tuple) and p[1] == w['fn']['id']}
        for rel, pos, args, row in sites:
            tr_over[0] = False
            ctx = TrCtx(rel, pos, None, 0, list(w['used']))
            bound = {w['fn']['id']: (w['fn'], tr_args(w['fn'], args, tr_doc(rel), ctx) if row is None else {0: (row[1], row[2], row[3], row[4].at())})}
            if any(tr_is_built(bound[w['fn']['id']][1].get(k), rel, pos) for k in ways):
                continue                              # 이미 만든 요청 객체를 넘긴 것: 만든 자리에서 읽는다
            if row is not None:
                row[4].used = bound[w['fn']['id']][1][0][3].used = ctx.used
            vals = [x for v in w['vals'] for x in tr_subst(v, bound, ctx)]
            vals = tr_cap(vals)
            meth = [x for v in w['method'] or [] for x in (tr_subst(v, bound, ctx) if any(isinstance(p, tuple) for p in v) else [v])]
            meth = [[_tr_verb_word(x[0])] if len(x) == 1 and isinstance(x[0], str) else x for x in meth]
            if not tr_verbs(meth):                  # 메서드를 .post 처럼 넘긴 인자
                for v in w['method'] or []:
                    if len(v) == 1 and isinstance(v[0], tuple) and v[0][1] in bound:
                        arg = bound[v[0][1]][1].get(v[0][2])
                        meth = (tr_verb(arg[0], arg[1], arg[2], arg[3]) if arg and not v[0][3] else None) or meth
                        if arg is None and w['fn']['params'][v[0][2]]['dflt']:
                            meth = tr_verb(tr_doc(w['fn']['rel']), *w['fn']['params'][v[0][2]]['dflt'], TrCtx(w['fn']['rel'], w['fn']['start'])) or meth
            tr_settle(rel, pos, vals, meth, w['rid'], w['kind'], w['fn']['name'], ctx.used, w['step'] + 1, w['quiet'], w['origin'])

    def drain():
        nonlocal done
        while done < len(tr_wraps):
            done += 1
            climb(tr_wraps[done - 1])
    done, settled = 0, set()
    drain()
    # 통신 라이브러리와 이름이 같은 내 함수인데 그 안에서 내보내는 자리를 찾지 못했다(모르는 라이브러리를 감쌌다): 부른 자리를 요청으로 본다
    inner = {w['fn']['id'] for w in tr_wraps}
    again = defaultdict(set)
    for own, rel, pos, chain in owned:
        if own['id'] not in inner and not any(own['a'] <= p < own['b'] for p in tr_settled.get(own['rel'], ())):
            again[rel].add(pos)
    if again:
        sweep(again)
        drain()
    for rel, pos, chain, built in handed:             # 요청 객체를 만드는 자리가 소스에 없다: 어디서 읽을 것도 없으므로 여기서 알린다
        if not any((tr_ns(rel), b) in makes for b in built):
            tr_miss(rel, pos, chain, 'value')
    # 이름이 같은 함수가 여럿이라 정하지 못한 자리: 요청을 보내는 것이 그 가운데 하나뿐이거나 모두 같은 요청이면 그것으로 읽고, 아니면 알린다
    plain = lambda vals: repr([[p if isinstance(p, str) else p[2:] for p in v] for v in vals or []])
    for _ in range(TR_STEPS):
        before = len(tr_wraps)
        for (rel, pos), funcs in list(_tr_torn_sites.items()):
            ws = [w for w in tr_wraps for f in funcs if w['fn'] is f and w['kind'] == 'http']
            if not ws or (rel, pos) in settled:
                continue
            settled.add((rel, pos))
            if len({w['fn']['id'] for w in ws}) > 1 and len({plain(w['vals']) + plain(w['method']) for w in ws}) > 1:
                tr_miss(rel, pos, ws[0]['fn']['name'], 'which')
                continue
            args = tr_split(tr_doc(rel), file_info[rel]['code'].index('(', pos) + 1, tr_close(file_info[rel]['code'], file_info[rel]['code'].index('(', pos)))
            for w in [w for w in ws if w['fn'] is ws[0]['fn']]:
                climb(w, [(rel, pos, args, None)])
        drain()
        if len(tr_wraps) == before:
            break


def tr_is_built(arg, rel, pos):
    """인자가 다른 자리에서 이미 읽은 요청 객체인가: new Request(…) · URLRequest(…) 또는 그 타입의 변수."""
    if not arg:
        return False
    a, b = tr_shell(arg[0], arg[1], arg[2])
    word, built = arg[0].code[a:b].strip(), ('Request', 'URLRequest', 'NSMutableURLRequest')
    lang = _TRL(file_info[rel]['lang'])
    if lang not in ('ts', 'swift'):
        return False
    if re.match(r'(?:new\s+)?(?:' + '|'.join(built[:1] if lang == 'ts' else built[1:]) + r')\s*\(', word):
        return True
    return bool(re.fullmatch(r'[\w$]+', word)) and tr_var_type(word, rel, pos) in (built[:1] if lang == 'ts' else built[1:])


def _tr_verb_word(t):
    return t.strip('.').split('.')[-1].upper() if re.fullmatch(r'\.?[\w.]+', t) else t


# ── 화면 이동: <Link to="…"> · <Route path="…"> · { path: '…', component: … } ──
_TR_TAG = re.compile(r'<([A-Za-z][\w.\-]*)(?=\s)')
_TR_NAV_TAG = re.compile(r'(?:Link|NavLink|Navigate|Redirect|Route|RouterLink|router-link|LinkContainer|NextLink|Switch\.Route)$')
_TR_ATTR = re.compile(r'\b(to|href|path|from|pathname|as)\s*=\s*')
_TR_SCREEN_KEYS = {'component', 'components', 'element', 'Component', 'loadComponent', 'loadChildren', 'redirect', 'redirectTo', 'lazy', 'children', 'loader', 'errorElement', 'builder', 'pageBuilder'}
_TR_NAV_KEY = re.compile(r'\b(to|pathname|redirectTo|returnTo|linkTo|navigateTo)\s*:\s*$')
_TR_NAV_CHAIN = re.compile(r'(?i)(?:^|\.)(?:navigate|navigateTo|navigateByUrl|navigateUp|pushNamed\w*|popAndPushNamed|pushReplacementNamed|redirect|permanentRedirect|useRouteMatch|useMatch|matchPath|goNamed|pushNamedAndRemoveUntil|composable|deepLink)$'
                           r'|(?:router|history|navigat\w*|navcontroller|coordinator|arouter\S*|navigationref|context)\.(?:push|replace|go|open|build|prefetch|reset|goTo|present|dispatch)$')
_TR_CMP = re.compile(r'(?:^|\.)(?:startsWith|endsWith|equals|equalsIgnoreCase|hasPrefix|hasSuffix|contains|includes|indexOf|matches|antMatchers|mvcMatchers|requestMatchers|addPathPatterns|excludePathPatterns|addUrlPatterns)$')


def tr_navigation():
    """화면 이동과 비교에만 쓰인 문자열, 화면으로 정의한 경로를 모은다."""
    shape = lambda v: tuple(':' if g.startswith((':', '{', '$', '*')) else g for g in v.strip('/').split('/') if g)
    for rel, fi in file_info.items():
        if 'live' not in fi or not fi['units'] or is_schema(units[fi['units'][0]]):
            continue
        sid, d = units[fi['units'][0]]['sys'], tr_doc(rel)

        def screens(vals):
            for v in vals:
                t = tr_text(v)
                if t.startswith('/') and UNK not in t:
                    tr_screens[sid].add(shape(t))
        if _TRL(fi['lang']) == 'ts':
            linked = {x for im in re.finditer(r'\bimport\s+(?:([\w$]+)\s*,?\s*)?(?:\{([^{}]*)\}\s*)?from\s*[\'"]([^\'"]+)[\'"]', fi['live']) if _TR_NAV_PKG.match(im.group(3)) or im.group(3) == 'next/link'
                      for x in [im.group(1) or ''] + [y.split(' as ')[-1].strip() for y in (im.group(2) or '').split(',')] if x}      # 화면 이동 라이브러리에서 가져온 태그
            for m in _TR_TAG.finditer(fi['code']):
                tag = bool(_TR_NAV_TAG.match(m.group(1))) or m.group(1) in linked
                e, depth = m.end(), 0
                if not tag and not re.compile(r'[^<;]{0,600}?\bto\s*=').match(fi['code'], e):
                    continue
                while e < len(fi['code']) and not (depth == 0 and fi['code'][e] == '>' and fi['code'][e - 1] != '='):
                    depth += (fi['code'][e] in '({[') - (fi['code'][e] in ')}]')
                    e += 1
                for am in _TR_ATTR.finditer(fi['code'], m.end(), e):
                    if not tag and am.group(1) != 'to':
                        continue
                    k = am.end()
                    while k > am.start() and fi['code'][k - 1] != '=':
                        k -= 1
                    k, _ = tr_trim(d, k, e)
                    ctx = TrCtx(rel, m.start())
                    if k in d.strs:
                        vals = tr_eval(d, k, d.strs[k], ctx)
                    elif d.code[k] == '{':
                        x, y = tr_trim(d, k + 1, tr_close(d.code, k))
                        rows = tr_member([('expr', d, x, y, ctx)], 'pathname', ctx) if d.code[x:x + 1] == '{' else None
                        vals = tr_rows_eval(rows, ctx) if rows else tr_eval(d, x, y, ctx) if rows is None else []
                    else:
                        continue
                    tr_nav_lits.update(ctx.used)
                    tr_sure.update(x for x in ctx.used if tag and x[0] == rel and m.start() <= x[1] <= e)      # 모르는 태그의 to 는 화면 이동으로 보되 알린다
                    if m.group(1).endswith('Route') and am.group(1) == 'path':
                        screens(vals)
            for m in re.finditer(r'\bpath\s*:', fi['code']):
                k = enclosing(fi['blocks'], fi.setdefault('opens', [b['open'] for b in fi['blocks']]), m.start())
                if k < 0:
                    continue
                b = fi['blocks'][k]
                props, _ = tr_props(d, b['open'], b['close'] + 1)
                if 'path' in props and _TR_SCREEN_KEYS & set(props):
                    ctx = TrCtx(rel, m.start())
                    vals = tr_eval(d, *props['path'], ctx)
                    tr_nav_lits.update(ctx.used)
                    tr_sure.update(x for x in ctx.used if x[0] == rel and b['open'] <= x[1] <= b['close'])
                    screens(vals)
        for ui in fi['units']:
            for sc in units[ui].get('scalls', []):
                if sc['chain'] and (_TR_NAV_CHAIN.search(sc['chain']) or _TR_CMP.search(sc['chain'])) or _TR_NAV_KEY.search(fi['code'], max(0, sc['q'] - 40), sc['q']) \
                        or re.search(r'[=!]==?\s*$', fi['code'][max(0, sc['q'] - 6):sc['q']]) or re.match(r'\s*[=!]==?', fi['code'][sc['end']:sc['end'] + 6]):
                    tr_nav_lits.add((rel, sc['q']))
                    tr_sure.add((rel, sc['q']))
                    if sc['chain'] and _TR_NAV_CHAIN.search(sc['chain']) and not _TR_CMP.search(sc['chain']):
                        tr_nav_doubt(rel, fi['code'].rfind('(', 0, sc['q']), re.sub(r'[\s?!]', '', sc['chain']), False, [sc['lit']])
        if fi['lang'] == 'objc':
            for m in re.finditer(r'(?i)\[[^\[\];]*(?:rout|navigat|coordinat)[^;]*?\b(?:navigate|open|push|route|go|show|present)\w*\s*:\s*@"', fi['live']):
                tr_nav_lits.add((rel, m.end() - 1))
                tr_nav_lits.add((rel, m.end() - 2))
            for m in re.finditer(r'\b(?:isEqualToString|hasPrefix|hasSuffix|containsString|rangeOfString)\s*:\s*@"', fi['live']):
                tr_nav_lits.add((rel, m.end() - 1))
                tr_nav_lits.add((rel, m.end() - 2))


def tr_arg_of(code, a, p):
    """a 에서 시작하는 호출의 인자 안에 있는 자리 p: (몇 번째 인자인가, 그 안의 다른 호출에 들어 있는가)."""
    k = code.find('(', a)
    n, stack = 0, []
    for x in range(k + 1, p):
        c = code[x]
        if c in '([{':
            w = re.search(r'([\w$]+)\s*$', code[max(0, x - 60):x]) if c == '(' else None
            stack.append(bool(w) and w.group(1) not in TR_FIRST | TR_JOIN | TR_KEYWORDS)
        elif c in ')]}':
            if stack:
                stack.pop()
        elif c == ',' and not stack:
            n += 1
    return n, any(stack)


_TR_ASKS = re.compile(r'(?i)(?:fetch|request|quer(?:y|ies)|mutat|http|ajax|api|server|rest|rpc|sdk|gql|graphql|client|call|send|submit|upload|download|load|save|post|put|patch|delete|invoke|subscribe)')
_TR_PAGE = re.compile(r'(?:\b(?:location(?:\s*\.\s*(?:href|pathname))?|\.\s*href)\s*=\s*|\blocation\s*\.\s*(?:assign|replace)\s*\(\s*|\bwindow\s*\.\s*open\s*\(\s*|\b(?:href|action|src)\s*=\s*\{?\s*)$')
http_doubt = {}          # (유닛, 위치) → 'screen'(화면 경로와 같은 글을 요청하는 듯한 함수에 넘겼다) · 'page'(브라우저가 그 주소로 옮겨 간다): 잇되 추정이다
screen_lits = []         # [유닛, 멤버, 메서드, 경로, 규칙, 위치]: 화면 경로와 같은 글이라 호출로 보지 않은 것. API 와도 맞으면 연결 단계가 알린다


def tr_finish():
    """따라가 읽은 호출을 후보에 더하고, 같은 문자열을 넓은 그물이 따로 잡은 것과 화면 이동에 쓰인 것을 후보에서 뺀다.
    빼는 것은 셋뿐이다: 따라가 읽은 호출과 같은 자리의 것, 화면을 옮기는 호출에 바로 적힌 것, 화면 경로와 같은 글(이것은 screen_lits 로 알린다)."""
    shape = lambda p: tuple(':' if g.startswith((':', '{')) else g for g in p.split('?')[0].strip('/').split('/') if g)
    bare = lambda p: shape(re.sub(r'^https?://[^/]+', '', p))
    net = {x for e in _tr_emitted for x in e[6]}
    loose = lambda rule: rule.split('#')[0] in SLASH_NETS or rule.split('#')[0] in ('client-base-url', 'client-path-arg')
    chain_of = {(u['file'], sc['q']): sc['chain'] for u in units for sc in u.get('scalls', []) if u['file']}
    have, near, strict = {}, {}, {}
    for c in http_cands:
        have.setdefault((units[c[0]]['file'], c[5]), []).append(c)
        if loose(c[4]):
            near.setdefault((c[0], c[1], bare(c[3])), []).append(c)
        else:
            strict.setdefault(units[c[0]]['file'], []).append(c)
    where = {f: sorted(c[5] for c in cs) for f, cs in strict.items()}
    for f in strict:
        strict[f].sort(key=lambda c: c[5])
    drop, keeps, new, done = set(), set(), [], set()
    taken = {(c[0], c[5]) for c in http_cands}
    for u, mi, method, path, rid, pos, used, alts, span in _tr_emitted:
        if (u, pos, method, path) in done:
            continue
        done.add((u, pos, method, path))
        rel, code = span[0], file_info[span[0]]['code']
        objc = file_info[rel]['lang'] == 'objc'
        same = [c for x in used for c in have.get(x, ())]
        for k in range(bisect_right(where.get(rel, []), span[1] - 1), len(where.get(rel, []))):      # 다른 규칙이 같은 호출을 읽은 것. 인자 안에 든 다른 호출은 아니다
            c = strict[rel][k]
            if c[5] > span[2]:
                break
            if c not in same and (objc or c[5] == pos or not tr_arg_of(code, pos, c[5])[1]):
                same.append(c)
        for c in near.get((u, mi, bare(path)), ()):      # 같은 메서드의 같은 경로를 그물이 또 잡은 것. 다른 호출에 넘긴 글이면 다른 호출이다
            if c not in same and (objc or span[1] <= c[5] <= span[2] or not chain_of.get((rel, c[5]))):
                same.append(c)
        keep = next((c for c in same if not loose(c[4]) and c[0] == u and c[1] == mi and c[3] == path and c[2] in (method, '*', 'ANY')), None)
        drop.update(id(c) for c in same)
        if keep is None:
            at = pos
            while (u, at) in taken:                   # 한 자리에서 나온 호출이 여럿이면 자리를 하나씩 비켜 적는다: 연결 단계는 같은 자리를 한 번만 센다
                at += 1
            taken.add((u, at))
            new.append([u, mi, method, path, rid, at])
            if len(alts) > 1:
                http_alts[(u, at)] = alts
            rule_hits[rid] += 1
        else:
            keeps.add(id(keep))
            if len(alts) > 1:
                http_alts[(u, keep[5])] = alts
    drop -= keeps                                     # 갈래마다 주소가 다른 호출: 한 갈래를 처리하며 다른 갈래의 것을 버리지 않는다
    spans = defaultdict(list)
    for rel, a, b in tr_nav_spans:
        spans[rel].append((a, b))
    for v in spans.values():
        v.sort()
    for c in http_cands:
        f, q = units[c[0]]['file'], c[5]
        if id(c) in drop or not loose(c[4]):
            continue
        fi, chain = file_info[f], chain_of.get((f, q)) or ''
        asks = bool(re.search(r'\b(?:url|uri|endpoint|api|apiUrl)\s*:\s*$', fi['code'][max(0, q - 24):q])) or bool(_TR_ASKS.search(chain)) and not _TR_NAV_CHAIN.search(chain)
        screen = bare(c[3]) in tr_screens.get(units[c[0]]['sys'], ())
        k = bisect_right(spans[f], (q, len(fi['code']))) - 1
        direct = (f, q) in tr_sure or any(a <= q <= b for a, b in spans[f][max(0, k - 3):k + 1])
        if (f, q) in tr_nav_lits and (f, q) not in net:
            if not direct and asks:                   # 비교에도 쓰이고 요청에도 넘긴 글
                http_doubt[(c[0], q)] = 'screen'
                continue
        elif screen and asks:
            http_doubt[(c[0], q)] = 'screen'
            continue
        elif not screen:
            if _TR_PAGE.search(fi['code'], max(0, q - 60), q):
                http_doubt[(c[0], q)] = 'page'
            continue
        drop.add(id(c))
        trace_stats['navigation'] += 1
        if not direct:                                # 화면으로 정의한 경로를 모르는 함수에 넘겼거나, 상수에 담아 여러 곳에서 쓰는 글이다
            screen_lits.append(c)
    http_cands[:] = [c for c in http_cands if id(c) not in drop] + new
    seen = net | tr_nav_lits
    for u in units:
        for sc in u.get('scalls', []):
            if (u['file'], sc['q']) in seen:
                sc['_used'] = 1
    tr_note_nav()
    # 규칙이 이미 읽은 자리는 읽지 못한 것이 아니다. 인자 안에 든 다른 호출을 읽은 것은 이 호출을 읽은 것이 아니다
    got = defaultdict(list)
    for c in http_cands:
        got[c[0]].append(c[5])
    for v in got.values():
        v.sort()
    kept, keys = [], {}
    for r in unread_calls:
        fi = file_info[units[r[0]]['file']]
        e = tr_close(fi['code'], fi['code'].find('(', r[2])) if fi['lang'] != 'objc' else r[2]
        key = (r[0], r[2])
        if key in keys:
            continue
        if key not in tr_partial:
            ps = got[r[0]][bisect_right(got[r[0]], r[2] - 1):bisect_right(got[r[0]], e)]
            if r[4] != 'nav' and any(p == r[2] or (lambda n, deep: n == 0 or not deep)(*tr_arg_of(fi['code'], r[2], p)) for p in ps):
                continue
        keys[key] = 1
        kept.append(r)
    unread_calls[:] = sorted(kept, key=lambda r: (r[0], r[2]))
    trace_stats.update(traced=len(new), unread=len(unread_calls), wrappers=len({w['fn']['id'] for w in tr_wraps if w['kind'] == 'http'}))


# ── Objective-C: [self postPath:kLogin params:…] 처럼 감싼 메서드 ──
# 식을 푸는 일은 rules.py 의 oc_eval 이 한다. 매개변수는 표시(\x02번호\x03)로 풀고, 그 메서드를 부르는 메시지로 올라가 인자를 넣는다.
_OC_P = re.compile('\x02(\\d+)\x03')
_OC_SIG = re.compile(r'(\w*)\s*:\s*\((?:[^()]|\([^()]*\))*\)\s*(\w+)')


def oc_param_names(u, m):
    fi = file_info[u['file']]
    head = fi['code'][m['a']:m['b'] + 1].split('{')[0]
    return [x.group(2) for x in _OC_SIG.finditer(head)]


def oc_value(i, mi, expr, at):
    """그 메서드 안의 식 → 글. 매개변수 조각은 \\x02번호\\x03 으로 남는다."""
    u = units[i]
    m, fi = u['members'][mi], file_info[u['file']]
    names = oc_param_names(u, m)

    def wrap(look):
        def lk(name):
            hit = look(name)
            if hit:
                return hit[0], wrap(hit[1]), hit[2]
            return ('@"\x02%d\x03"' % names.index(name), lk, None) if name in names else None
        return lk
    return [oc_eval(x, wrap(oc_look_at(fi, m['a'], at))) for x in _oc_branches(expr)]


def oc_parts(v):
    out, k = [], 0
    for m in _OC_P.finditer(v):
        out += ([v[k:m.start()]] if m.start() > k else []) + [('P', -1, int(m.group(1)), None)]
        k = m.end()
    return out + ([v[k:]] if k < len(v) else [])


def oc_sites(i, mi):
    """이 메서드를 부르는 메시지: [(유닛, 멤버, 자리, 끝, [인자 원문])]."""
    sel, out = units[i]['members'][mi]['n'].split('.')[-1], []
    first = sel.split(':')[0]
    rx = re.compile(r'(?<![\w.])' + re.escape(first) + r'\s*:')
    for t, u in enumerate(units):
        if not u['file'] or file_info[u['file']]['lang'] != 'objc':
            continue
        fi = file_info[u['file']]
        for tm, m in enumerate(u['members']):
            if [i, mi] not in m.get('c', []) and (i, mi) not in m.get('c', []):
                continue
            for x in rx.finditer(fi['code'], m['a'], m['b'] + 1):
                span = oc_message_at(fi['code'], x.start())
                msg = _oc_message(fi['live'][span[0] + 1:span[1]], fi['code'][span[0] + 1:span[1]]) if span else None
                if msg and msg[1][0][1] is not None and ''.join(n + ':' for n, _ in msg[1]) == sel:
                    out.append((t, tm, span[0], span[1], [a for _, a in msg[1]]))
    return out


def oc_run():
    todo = [(i, mi, q, call, rid, expr, at, method, mx, 0, None) for i, mi, q, call, rid, expr, at, method, mx in oc_open]
    seen = set()
    while todo:
        i, mi, q, call, rid, expr, at, method, mx, step, tpl = todo.pop(0)
        vals = oc_value(i, mi, expr, at) if expr is not None else [None]
        if tpl:                                       # 감싼 메서드의 값에 이 인자를 끼운다
            vals = [None if v is None and tpl.strip(UNK) == '\x02' else tpl.replace('\x02', v if v is not None else UNK) for v in vals]
        if mx is not None:
            mv = [x for x in oc_value(i, mi, mx, at) if x]
            p = _OC_P.fullmatch(mv[0]) if len(mv) == 1 else None
            method, mx = (None, int(p.group(1))) if p else (mv[0].upper() if len(mv) == 1 and re.fullmatch(r'[A-Za-z]+', mv[0]) else None, None)
        rel, done = units[i]['file'], False
        fi = file_info[rel]
        for v in vals:
            parts = oc_parts(v) if v else []
            o = tr_open_param(parts) if parts else None
            name = oc_param_names(units[i], units[i]['members'][mi])[parts[o[0]][2]] if o else ''
            if o and (o[1] or _TR_PATHISH.search(name)):
                k = parts[o[0]][2]
                done = True
                sites = oc_sites(i, mi) if (i, mi, k, v) not in seen and step < TR_STEPS else []
                if not sites and (i, mi, k, v) not in seen:
                    unread_calls.append([i, mi, q, call, 'caller' if step < TR_STEPS else 'deep'])
                seen.add((i, mi, k, v))
                for t, tm, a, e, args in sites:
                    if k < len(args):
                        up = args[mx] if isinstance(mx, int) and mx < len(args) else None
                        todo.append((t, tm, a, units[i]['members'][mi]['n'].split('.')[-1], rid, args[k], a, method, up, step + 1, _OC_P.sub(lambda m: '\x02' if int(m.group(1)) == k else UNK, v)))
                continue
            got = tr_path([_OC_P.sub(UNK, v)]) if v else None
            if got in ('static',):
                done = True
            elif got:
                done = True
                e = _oc_close(fi['code'], q)
                used = {(rel, s) for s, _ in fi['strings'] if q <= s <= e}
                _tr_emitted.append((i, mi, method or 'ANY', got[1] + got[0][len(got[1]):], rid, q, used, [], (rel, q, e)))
        if not done:
            hit = oc_look_at(fi, units[i]['members'][mi]['a'], at)(expr.strip()) if expr and re.fullmatch(r'\s*\w+\s*', expr) else None
            if not _OC_FILE_URL.search((expr or '') + ' ' + (hit[0] if hit else '')):        # 앱에 든 파일을 여는 것은 호출이 아니다
                unread_calls.append([i, mi, q, call, 'value'])


tr_navigation()
tr_run()
oc_run()
tr_finish()

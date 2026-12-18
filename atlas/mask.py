"""민감값 가리기 — 소스의 주석 · 문자열 · 시그니처에서 나온 글이 지도 데이터에 그대로 실리지 않게 한다.

분석은 코드 본문을 결과에 넣지 않지만, 설명으로 싣는 글(문서 주석, 화면 문구로 고른 문자열, 시그니처, 예외 문구, 커밋 제목, 코드에 적힌 주소)에는
사람이 적어 둔 값이 섞여 있을 수 있다: 시험하던 주소와 계정, 내부 서버의 IP, 키. 여기서는 그런 "값"만 모양으로 찾아 ‹가림› 으로 바꾼다.
이름(클래스 · 메서드 · 필드 · 경로)은 건드리지 않는다. 어느 제품의 이름이나 주소도 알지 못한다: 규칙은 모두 값의 모양과 흔한 칸 이름만 본다.

규칙 (이름은 설정의 "mask": {"off": [...]} 에 적어 하나씩 끌 수 있다. "mask": false 는 전부 끈다)
  pem         -----BEGIN … PRIVATE KEY----- 덩어리
  userinfo    scheme://아이디:비밀번호@호스트 의 계정
  token       토큰처럼 생긴 글: Bearer · Basic 뒤의 값, JWT, 잘 알려진 키 머리글(AKIA… · ghp_… · sk-… · xox?-… · AIza…), 숫자와 글자가 섞인 32자 이상의 덩어리
  credential  칸 이름이 비밀(password · token · secret · key …)이나 사람(…Id · account · 사번 · 전화번호 …)을 뜻하고 뒤에 값이 적힌 꼴: 이름=값 · 이름: "값"
  query       주소의 쿼리 값: ?a=1&b=2 → ?a=‹가림›&b=‹가림› (이름은 남긴다. {id} · %@ · ${x} 같은 자리표는 값이 아니다)
  ip          IPv4 주소. 사설 · 공인을 가리지 않는다(코드에 숫자로 적힌 주소는 대개 내부 서버다). 127.0.0.1 · 0.0.0.0 과 버전 번호(v1.2.3.4)는 둔다
  host        밖에서 풀리지 않는 내부 이름: *.local · *.internal · *.corp · *.lan · *.intranet · *.home.arpa
  email       메일 주소의 계정 부분
  author      주석의 작성자 표시 뒤의 이름 · 계정: @author … · Created by … · 작성자: …
"extra" 에 정규식을 적으면 맞는 자리를 더 가리고, "keys" 에 칸 이름을 적으면 credential 이 그 이름도 본다.

두 가지 세기
  text    설명으로 싣는 글. 규칙을 모두 쓴다.
  struct  지도를 잇는 데 쓰는 글(API 경로, 코드에 적힌 호스트, 읽지 못한 꼴의 예). query 는 쓰지 않는다: ?cmd=list 처럼 값이 곧 API 의 이름인 경로가 있다.
가린 글을 다시 가려도 그대로다. 같은 글은 언제나 같은 글로 바뀌므로, 글을 열쇠로 맞추는 자리(경로 ↔ 선의 이름표)는 가린 뒤에도 맞는다.
"""
import re

MASK = '‹가림›'
MASK_IP = '‹IP›'
RULES = ('pem', 'userinfo', 'token', 'credential', 'query', 'ip', 'host', 'email', 'author')
STRUCT_RULES = ('pem', 'userinfo', 'token', 'credential', 'ip', 'host', 'email')

PEM = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)', re.S)
USERINFO = re.compile(r'(?<=://)[^\s/@:"\'<>]+(?::[^\s/@"\'<>]*)?(?=@[\w\[])')
TOKEN = re.compile(r'''(?x)
    (?P<scheme>\b(?:Bearer|Basic)\s+)(?P<cred>(?=[A-Za-z0-9._~+/\-]*(?:[\d=]|[a-z][A-Z][A-Za-z]*[a-z][A-Z]))[A-Za-z0-9._~+/=\-]{8,})
  | \beyJ[\w\-]{8,}\.[\w\-]{4,}\.[\w\-]*
  | \b(?:AKIA|ASIA)[0-9A-Z]{16}\b
  | \b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_\-]{20,}|xox[abposr]-[A-Za-z0-9\-]{10,}|AIza[\w\-]{30,}|glpat-[\w\-]{16,})
  | (?P<blob>(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/=_\-]{32,}(?![A-Za-z0-9+/=_\-]))
''')
SECRET_KEY = re.compile(r'(?i)pass(?:word|wd|phrase|code)?$|pwd$|passwd|password|secret|token|api[-_ ]?key|access[-_ ]?key|private[-_ ]?key|auth(?:orization)?(?:[-_ ]?(?:key|code))?$|credential|signature$|비밀번호|암호|인증키|인증코드|인증번호')
PERSON_KEY = re.compile(r'(?:(?:^|[a-z0-9_.\-])I[dD]|(?:^|[_.\-])id|ID)$|(?i:account|acct|login(?:[-_ ]?(?:id|name))?|user[-_ ]?(?:name|no)|emp(?:loyee)?[-_ ]?(?:no|num|number)|ssn|phone|mobile|msisdn|e?mail)$|사번|아이디|계정|주민(?:등록)?번호|전화번호|휴대폰')
PAIR_KEY = re.compile(r'''(?P<q>["']?)(?P<key>[A-Za-z_가-힣][\w가-힣.\-]{0,48})(?P=q)(?:\s*:\s*[A-Z]\w*[?!]?(?=\s*=[^=]))?\s*(?P<sep>:=|=>|=|:)\s*''')
PAIR_VAL = re.compile(r'''@?"(?P<dq>[^"\n]{1,200})"|'(?P<sq>[^'\n]{1,200})'|(?P<bare>[^\s"'&,;()\[\]{}<>‹›|]{1,200})''')
NOT_VALUE = re.compile(r'^(?i:null|nil|none|undefined|true|false|yes|no|void|string|nsstring|int|integer|long|bool|boolean|any|object|str|char|\*+|x+|\.+|…+|-+|\?+)$|^[%$:@#\\]|^[A-Z][A-Za-z]*$')      # 없음 · 참거짓 · 타입 이름 · 자리표 · 대문자로 시작하는 이름(상수 · 타입)
QUERY = re.compile(r'''(?<=[\w/}%@.\])])\?(?=[\w.\-\[\]%]+=)[^\s"'<>\\)]*''')
QUERY_PAIR = re.compile(r'''([\w.\-\[\]%]+)=([^&#]*)''')
PLACEHOLDER = re.compile(r'^(?:|\{\{?[^{}]*\}?\}|\$\{?[\w.]*\}?|%(?:\d+\$)?[@sdifuxXcld]+|:[A-Za-z_]\w*|<[^<>]*>|\[[^\[\]]*\]|…|\*+|‹[^‹›]*›)$')
IPV4 = re.compile(r'(?<![\w.])(?<![vV])(25[0-5]|2[0-4]\d|1?\d?\d)\.(25[0-5]|2[0-4]\d|1?\d?\d)\.(25[0-5]|2[0-4]\d|1?\d?\d)\.(25[0-5]|2[0-4]\d|1?\d?\d)(?![\w]|\.\d)')
VERSION_BEFORE = re.compile(r'(?i)(?:\bv|\bver(?:sion)?\.?|버전|\bsdk|\bios|\bandroid|\bbuild|\brelease)\s*[:=]?\s*$')
INNER_HOST = re.compile(r'(?i)(?<![\w.\-])(?:[a-z0-9](?:[a-z0-9\-]*[a-z0-9])?\.)+(?:local|internal|corp|lan|intranet|home\.arpa)(?![\w\-]|\.[a-z])')
AUTHOR = re.compile(r'(?i)(?P<tag>@author\b[ \t]*:?[ \t]*|\b(?:created|modified|updated|written|edited)[ \t]+by[ \t]*:?[ \t]*|\bauthors?[ \t]*[:=][ \t]*|(?:작성자|수정자|담당자)[ \t]*[:=][ \t]*)(?P<who>[^\s@<>*/,;()‹›]+(?:[ \t]+(?!on\b|at\b|in\b)[A-Z가-힣][^\s@<>*/,;()‹›]*){0,2})')
EMAIL = re.compile(r'(?<![\w.+\-])[A-Za-z0-9][\w.+\-]*(?=@[A-Za-z0-9][A-Za-z0-9\-]*(?:\.[A-Za-z0-9\-]+)+)')


def _token(m):
    blob = m.group('blob')
    if blob is None:
        return (m.group('scheme') or '') + MASK
    # 긴 덩어리: 이름(SomeVeryLongClassName2) · 경로(a/b/c) · 밑줄 상수와 가리기 위해, 숫자와 글자가 여러 번 번갈아 나올 때만 값으로 본다
    digits = sum(c.isdigit() for c in blob)
    turns = sum(1 for a, b in zip(blob, blob[1:]) if a.isdigit() != b.isdigit())
    words = [w for w in re.split(r'[_\-]', blob) if w]
    if digits < 4 or turns < 6 or blob.count('/') > 2 or sum(w.isalpha() for w in words) * 2 > len(words):
        return blob
    return MASK


def _ip(m, s):
    a, b = int(m.group(1)), int(m.group(2))
    if a in (0, 127, 255) or (a, b) == (255, 255) or VERSION_BEFORE.search(s[max(0, m.start() - 16):m.start()]):
        return m.group(0)
    return MASK_IP


def _pairs(s, keys):
    """이름=값 · 이름: "값" 에서 이름이 비밀이나 사람을 뜻하면 값을 가린다. 맞지 않은 자리는 이름만 지나가 값 안의 다음 쌍을 놓치지 않는다."""
    out, pos = [], 0
    while True:
        m = PAIR_KEY.search(s, pos)
        if not m:
            break
        key = m.group('key')
        secret = bool(SECRET_KEY.search(key)) or key.lower() in keys
        person = bool(PERSON_KEY.search(key))
        v = PAIR_VAL.match(s, m.end()) if (secret or person) else None
        if not v:
            out.append(s[pos:m.end()])
            pos = m.end()
            continue
        bare = v.group('bare')
        val = bare if bare is not None else v.group('dq') if v.group('dq') is not None else v.group('sq')
        after = s[v.end():v.end() + 1]
        keep = (PLACEHOLDER.match(val) or NOT_VALUE.match(val) or (bare is not None and after in ('(', '.', '['))      # 타입 · 호출 · 자리표는 값이 아니다
                or (bare is not None and (m.group('sep') == ':' or not secret) and not re.search(r'\d', val))         # 따옴표 없는 낱말: 비밀 칸의 = 뒤가 아니면 숫자가 섞였을 때만
                or (bare is None and not secret and not re.search(r'[\d@]', val) and len(val) < 4))
        if keep:
            out.append(s[pos:m.end()])
            pos = m.end()
            continue
        a, b = (v.start('bare'), v.end('bare')) if bare is not None else (v.start('dq'), v.end('dq')) if v.group('dq') is not None else (v.start('sq'), v.end('sq'))
        out.append(s[pos:a] + MASK)
        pos = b
    out.append(s[pos:])
    return ''.join(out)


def _query(m):
    return '?' + QUERY_PAIR.sub(lambda p: p.group(0) if PLACEHOLDER.match(p.group(2)) else p.group(1) + '=' + MASK, m.group(0)[1:])


class Masker:
    """설정의 "mask" 값으로 만든다. text(글) · struct(글) · deep(값, 세기) 를 쓴다."""

    def __init__(self, conf=True):
        conf = {} if conf in (True, None) else conf
        self.on = conf is not False
        conf = conf if isinstance(conf, dict) else {}
        off = set(conf.get('off', []))
        self.rules = [r for r in RULES if r not in off and conf.get(r, True) is not False] if self.on else []
        self.keys = {str(k).lower() for k in conf.get('keys', [])}
        self.extra = []
        for pat in conf.get('extra', []) if self.on else []:
            try:
                self.extra.append(re.compile(pat))
            except re.error:
                pass

    def _apply(self, s, rules):
        if not s or not isinstance(s, str) or not (rules or self.extra):
            return s
        if 'pem' in rules and '-----BEGIN' in s:
            s = PEM.sub(MASK, s)
        if 'userinfo' in rules and '://' in s:
            s = USERINFO.sub(MASK, s)
        if 'token' in rules:
            s = TOKEN.sub(_token, s)
        if 'query' in rules and '?' in s:
            s = QUERY.sub(_query, s)
        if 'credential' in rules and ('=' in s or ':' in s):
            s = _pairs(s, self.keys)
        if 'ip' in rules and '.' in s:
            s = IPV4.sub(lambda m: _ip(m, s), s)
        if 'host' in rules and '.' in s:
            s = INNER_HOST.sub(MASK, s)
        if 'email' in rules and '@' in s:
            s = EMAIL.sub(MASK, s)
        if 'author' in rules:
            s = AUTHOR.sub(lambda m: m.group('tag') + MASK, s)
        for rx in self.extra:
            s = rx.sub(MASK, s)
        return s

    def text(self, s):
        return self._apply(s, self.rules)

    def struct(self, s):
        return self._apply(s, [r for r in self.rules if r in STRUCT_RULES])

    def deep(self, v, how='struct', keep=()):
        """dict · list 안의 모든 글을 가린다(사전의 열쇠는 두고 값만). keep 에 적은 칸은 이름이라 건드리지 않는다."""
        if not self.on:
            return v
        if isinstance(v, str):
            return self.text(v) if how == 'text' else self.struct(v)
        if isinstance(v, list):
            return [self.deep(x, how, keep) for x in v]
        if isinstance(v, tuple):
            return tuple(self.deep(x, how, keep) for x in v)
        if isinstance(v, dict):
            return {k: x if k in keep else self.deep(x, how, keep) for k, x in v.items()}
        return v

    def hidden(self, before, after):
        """가리면서 주소가 바뀌었는가(가린 주소는 설정에 그대로 옮겨 적을 수 없다)."""
        return before != after

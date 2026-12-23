"""민감값 가리기 — 소스의 주석 · 문자열 · 시그니처에서 나온 글이 지도 데이터에 그대로 실리지 않게 한다.

분석은 코드 본문을 결과에 넣지 않지만, 설명으로 싣는 글(문서 주석, 화면 문구로 고른 문자열, 시그니처, 예외 문구, 커밋 제목, 코드에 적힌 주소)에는
사람이 적어 둔 값이 섞여 있을 수 있다: 시험하던 주소와 계정, 내부 서버의 IP, 키. 여기서는 그런 "값"만 모양으로 찾아 ‹가림› 으로 바꾼다.
이름(클래스 · 메서드 · 필드 · 경로)은 건드리지 않는다. 어느 제품의 이름이나 주소도 알지 못한다: 규칙은 모두 값의 모양과 흔한 칸 이름만 본다.

규칙 (이름은 설정의 "mask": {"off": [...]} 에 적어 하나씩 끌 수 있다. "mask": false 는 전부 끈다)
  pem         -----BEGIN … PRIVATE KEY----- 덩어리
  userinfo    scheme://아이디:비밀번호@호스트 의 계정
  token       토큰처럼 생긴 글: Bearer · Basic 뒤의 값, JWT, 잘 알려진 키 머리글(AKIA… · ghp_… · sk-… · xox?-… · AIza…), 숫자와 글자가 섞인 32자 이상의 덩어리.
              인증을 나르는 HTTP 헤더(Authorization · Cookie · X-Api-Key · X-…-Token …)에 넣는 문자열은 모양과 상관없이 값으로 본다:
              setValue:"값" forHTTPHeaderField:"Authorization" · addHeader("Authorization", "값") · headers["Cookie"] = "값" · "Authorization: 값"
              "이름, 값" 두 인자는 헤더나 사전에 넣는 호출일 때만 그렇게 본다: call(ACCESS_TOKEN, "/soup/list") 의 경로는 값이 아니다
  credential  칸 이름이 비밀(password · token · secret · key …)이나 사람(…Id · account · 사번 · 전화번호 …)을 뜻하고 뒤에 값이 적힌 꼴: 이름=값 · 이름: "값"
  query       주소의 쿼리 값: ?a=1&b=2 → ?a=‹가림›&b=‹가림› (이름은 남긴다. {id} · %@ · ${x} 같은 자리표는 값이 아니다)
  ip          IPv4 주소. 유효한 점 넷 숫자는 주소로 본다. 사설 · 루프백 · 링크 로컬 대역은 언제나 가리고, 공인 대역은 바로 앞에 버전을 뜻하는 낱말
              (version · ver · v · sdk · build …)이 있을 때만 버전으로 보고 둔다. 0.0.0.0 과 넷마스크(255.…)는 둔다.
              서버 라우트에 적힌 점 넷 숫자(/api/1.2.3.4/items)는 경로의 이름이라 그 라우트와 그 라우트에 맞은 경로에서만 둔다(가리면 접속 기록과 맞지 않는다)
  host        밖에서 풀리지 않는 내부 이름: *.local · *.internal · *.corp · *.lan · *.intra · *.intranet · *.home.arpa. 주소로 쓰인 자리이거나 소문자 낱말 셋 이상일 때만.
              공개 도메인 아래의 내부 구역(x.corp.example.com · x.internal.example.com)도 가린다. 회사 도메인은 모양으로 알 수 없으므로 "hosts" 에 적는다
  email       메일 주소의 계정 부분
  author      주석의 작성자 표시 뒤의 이름 · 계정: @author … (줄 끝까지) · Created by … · 작성자: …
"extra" 에 정규식을 적으면 맞는 자리를 더 가리고, "keys" 에 칸 이름을 적으면 credential 이 그 이름도 본다.
"hosts" 에 도메인을 적으면 그 도메인과 그 아래의 이름을 모두 가린다: ["example.co.kr", "build01"] → api.example.co.kr · build01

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
USERINFO = re.compile(r'(?<=://)[^\s/@:"\'<>]+(?::[^\s/@"\'<>]*)?(?=@[\w\[])|(?<=thin:)[\w.$#\-]+/[^\s@/:"\'<>]+(?=@[\w\[‹/])')      # scheme://계정:비밀번호@ · jdbc:oracle:thin:계정/비밀번호@
TOKEN = re.compile(r'''(?x)
    (?P<scheme>\b(?:Bearer|Basic)\s+)(?P<cred>(?=[A-Za-z0-9._~+/\-]*(?:[\d=]|[a-z][A-Z][A-Za-z]*[a-z][A-Z]))[A-Za-z0-9._~+/=\-]{8,})
  | \beyJ[\w\-]{8,}\.[\w\-]{4,}\.[\w\-]*
  | \b(?:AKIA|ASIA)[0-9A-Z]{16}\b
  | \b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_\-]{20,}|xox[abposr]-[A-Za-z0-9\-]{10,}|AIza[\w\-]{30,}|glpat-[\w\-]{16,})
  | (?P<blob>(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/=_\-]{32,}(?![A-Za-z0-9+/=_\-]))
''')
# 칸 이름은 낱말로 나눠 본다(accessToken → access · token). 뜻을 정하는 것은 마지막 낱말이다: tokenCount · maxTokens · compass 는 비밀이 아니다.
KEY_WORDS = re.compile(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+')
SECRET_LAST = {'password', 'passwd', 'pwd', 'pw', 'pass', 'passphrase', 'passcode', 'secret', 'token', 'credential', 'credentials', 'signature', 'authorization', 'auth', 'apikey'}
KEY_OWNERS = {'api', 'access', 'private', 'secret', 'client', 'auth', 'app', 'merchant', 'license', 'encryption', 'signing', 'master', 'service', 'consumer', 'shared'}      # …Key 앞에 오면 열쇠가 곧 비밀이다
SECRET_HANGUL = ('비밀번호', '암호', '인증키', '인증코드', '인증번호')
PERSON_LAST = {'account', 'acct', 'login', 'ssn', 'phone', 'mobile', 'msisdn', 'email', 'tel', 'userid', 'loginid', 'memberid', 'username', 'empno'}
PERSON_OWNERS = {'user', 'login', 'member', 'emp', 'employee', 'account', 'customer', 'staff', 'admin', 'owner', 'person'}        # …Id · …No · …Name 앞에 오면 사람을 가리킨다
PERSON_HANGUL = ('사번', '아이디', '계정', '주민번호', '주민등록번호', '전화번호', '휴대폰')
MIXED = re.compile(r'(?=.*[A-Za-z])(?=.*\d)')


def key_kind(key, extra=()):
    """칸 이름의 뜻: 'secret'(비밀) · 'key'(…Key: 값이 값처럼 생겼을 때만 비밀) · 'person'(사람) · 'id'(이름이 id 뿐: 글자와 숫자가 섞인 값일 때만) · ''."""
    if key.lower() in extra or any(h in key for h in SECRET_HANGUL):
        return 'secret'
    if any(h in key for h in PERSON_HANGUL):
        return 'person'
    words = [w.lower() for w in KEY_WORDS.findall(key) if not w.isdigit()]
    if not words:
        return ''
    last, prev = words[-1], words[-2] if len(words) > 1 else ''
    if last in SECRET_LAST:
        return 'secret'
    if last == 'key':
        return 'secret' if prev in KEY_OWNERS else 'key'
    if last in PERSON_LAST or (last in ('id', 'no', 'num', 'number', 'name') and prev in PERSON_OWNERS):
        return 'person'
    return 'id' if words == ['id'] else ''


PAIR_KEY = re.compile(r'''(?P<q>["']?)(?P<key>[A-Za-z_가-힣][\w가-힣.\-]{0,48})(?P=q)(?:\s*:\s*[A-Z]\w*[?!]?(?=\s*=[^=]))?\s*(?P<sep>:=|=>|=(?!=)|:(?!:))\s*''')      # == 와 :: 는 값을 적는 자리가 아니다
PAIR_VAL = re.compile(r'''@?"(?P<dq>[^"\n]{1,200})"|'(?P<sq>[^'\n]{1,200})'|(?P<bare>[^\s"'&,;()\[\]{}<>‹›|]{1,200})''')
NOT_VALUE = re.compile(r'^(?i:null|nil|none|undefined|true|false|yes|no|void|string|nsstring|int|integer|long|bool|boolean|any|object|str|char|\*+|x+|\.+|…+|-+|\?+)$|^[%$:@#\\]|^[A-Z][A-Za-z]*$')      # 없음 · 참거짓 · 타입 이름 · 자리표 · 대문자로 시작하는 이름(상수 · 타입)
QUERY = re.compile(r'''(?:(?<=[\w/}%@.\])])|(?<![^\s"'(]))\?(?=[\w.\-\[\]%]+=)[^\s"'<>\\)]*''')
QUERY_PAIR = re.compile(r'''([\w.\-\[\]%]+)=([^&#]*)''')
PLACEHOLDER = re.compile(r'^(?:|\{\{?[^{}]*\}?\}|\$\{?[\w.]*\}?|%(?:\d+\$)?[@sdifuxXcld]+|:[A-Za-z_]\w*|<[^<>]*>|\[[^\[\]]*\]|…|\*+|‹[^‹›]*›)$')
IPV4 = re.compile(r'(?a)(?:(?<![\w.])|(?<![\w.][vV])(?<=[vV]))(25[0-5]|2[0-4]\d|1?\d?\d)\.(25[0-5]|2[0-4]\d|1?\d?\d)\.(25[0-5]|2[0-4]\d|1?\d?\d)\.(25[0-5]|2[0-4]\d|1?\d?\d)(?![\w]|\.\d)')
# 버전을 뜻하는 낱말. 낱말의 첫머리에서만 본다(글자 뒤가 아니거나 낙타 혹): server · driver 안의 ver 는 버전이 아니다.
# 낱말과 숫자 사이에는 점 · 따옴표 · 콜론 · 등호 · 공백만 올 수 있다: "build server 10.…" 의 build 는 그 숫자의 단서가 아니다.
VERSION_WORD = r'(?:(?<![A-Za-z])(?:[Vv]ersion|VERSION|[Vv]er|VER|[Vv]|[Ss]dk|SDK|[Bb]uild|BUILD|[Rr]elease|RELEASE|[Rr]evision|[Rr]ev|[Ff]irmware|[Ss]ection|jar|lib[\w\-]*)|(?<=[a-z])(?:Version|Ver|Sdk|Build|Release|Revision)|(?<=[A-Z]_)(?:VERSION|VER|SDK|BUILD|RELEASE)|버전)'
VERSION_BEFORE = re.compile(VERSION_WORD + r'''\.?["']?\s*[:=]?\s*@?["']?[-_]?$|[\w.\-]*/[\w.\-]+@$''')      # 뒤의 것은 @범위/이름@1.2.3.4 꼴의 패키지 판 표기
VERSION_AFTER = re.compile(r'(?i)\.(?:so|jar|aar|dylib|dll|zip|tgz|tar|gz|framework|xcframework)\b|-(?:snapshot|release|beta|alpha|rc)')
HOST_BEFORE = re.compile(r'(?i)(?:://|@|(?:host|server|서버|주소)\w{0,8}\W{1,4})$')
# (?a): 뒤에 붙는 우리말 조사(gate.shop.internal에)는 이름의 일부가 아니다
INNER_HOST = re.compile(r'(?a)(?<![\w.\-])(?:[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?\.)+(?:local|internal|corp|lan|intra|intranet|home\.arpa)(?![\w\-]|\.[A-Za-z])')
# 공개 도메인 아래의 내부 구역. com.example.internal.Foo 같은 패키지 이름은 거꾸로 적혀 끝이 도메인 꼬리가 아니다
INNER_ZONE = re.compile(r'(?a)(?<![\w.\-])(?!(?:com|org|net|io|kr|co|jp|dev|android|java|javax)\.)(?:[a-z0-9][a-z0-9\-]*\.){0,8}(?:corp|internal|intra|intranet)\.(?:[a-z0-9][a-z0-9\-]*\.){1,8}(?:com|net|org|io|kr|jp|cn|de|uk|eu|biz|dev|app|cloud)(?![\w\-(]|\.[A-Za-z])')
# 주소로 쓰인 자리(:// 뒤)에서는 대문자도, 어느 나라 꼬리든 본다
INNER_ZONE_URL = re.compile(r'(?ai)(?<=://)(?:[a-z0-9][a-z0-9\-]*\.){0,8}(?:corp|internal|intra|intranet)\.(?:[a-z0-9][a-z0-9\-]*\.){1,8}[a-z]{2,}(?![\w\-])')
PACKAGE_BEFORE = re.compile(r'\b(?:import|package)\s+(?:static\s+)?$')
AUTHOR_TAG = re.compile(r'(?P<tag>@[Aa]uthors?\b[ \t]*[:=]?[ \t]*)(?=[^\s‹])(?P<who>[^\n]*?)(?=\s+@[A-Za-z]|\s*\*/|[ \t]*(?:\n|$))')
AUTHOR_DATED = re.compile(r'(?P<tag>\b(?i:created|written|authored|modified)[ \t]+(?i:by)[ \t]*:?[ \t]*)(?=[^\s‹])(?P<who>[^\n‹]{1,60}?)(?=[ \t]+(?:on|at)[ \t]+\d|[ \t]*[,(]?[ \t]*(?:19|20)\d\d[ \t]*[.\-/년])')      # Created by 이름 on 2019. 1. 1.
AUTHOR = re.compile(r'(?P<tag>\b(?i:created|written|authored)[ \t]+(?i:by)[ \t]*:?[ \t]*(?=[A-Z가-힣]|[^\s,;()]*\d)|(?:작성자|수정자|담당자)[ \t]*[:=][ \t]*)(?P<who>[^\s@<>*/,;()‹›]+(?:[ \t]+[A-Z][a-z]+){0,2})')
AUTHOR_LINE = re.compile(r'(?P<tag>^[\s*/#\-]*(?:\d+\.\s*)?(?:@?(?:최초[ ]?)?(?:작성자|수정자|담당자)|[Aa]uthors?|(?i:created|written)[ ]by)[ \t]*[:=][ \t]*)(?=[^\s‹])(?P<who>.*?)(?=\s*(?:\*/)?\s*$)')
EMAIL = re.compile(r'(?a)(?<![\w.+\-])[A-Za-z0-9][\w.+\-]*(?=@[A-Za-z0-9][A-Za-z0-9\-]*(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,})')      # 숫자뿐인 꼬리(이름@1.2.3.4)는 메일이 아니다


# ── 인증을 나르는 HTTP 헤더 ──
# 헤더의 이름이 비밀을 뜻하면 거기에 넣는 문자열은 모양과 상관없이 값이다(짧은 키, 자체 서식의 토큰). 언어마다 넣는 꼴이 다르다:
#   값이 먼저   [r setValue:@"v" forHTTPHeaderField:@"Authorization"] · r.setValue("v", forHTTPHeaderField: "Authorization") · …ObjectsAndKeys:@"v", @"Authorization"
#   이름이 먼저 addHeader("Authorization", "v") · headers.put(HttpHeaders.AUTHORIZATION, "v") · h["Cookie"] = "v" · {"X-Api-Key": "v"} · "Cookie" to "v"
#   한 문자열   "Authorization: v"
HEADER_NAMES = {'authorization', 'proxyauthorization', 'cookie', 'cookie2', 'setcookie'}
HEADER_LAST = {'cookie', 'session', 'sessionid', 'jwt', 'sid'}
_LIT = r"""(?:"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\\n]|\\.)*`)"""
_EXPR = r"""(?:[^;{}"'`\n,()\[\]]|""" + _LIT + r"""|[(\[](?:[^;{}"'`()\[\]]|""" + _LIT + r"""|[(\[](?:[^;{}"'`()\[\]]|""" + _LIT + r""")*[)\]])*[)\]])"""      # 인자 하나: 쉼표나 줄 끝까지. 괄호는 두 겹까지
_HNAME = r"""(?:@?["'](?P<name>[A-Za-z][\w\-]{1,60})["']|(?P<ident>(?:[A-Za-z_]\w*\s*\.\s*)*[A-Za-z_]\w*))"""
HEADER_FOR = re.compile(r"""\bfor(?P<what>HTTPHeaderField|Key)\s*:\s*""" + _HNAME)
HEADER_PUT = re.compile(r'(?:set|add|update)(?:Value|Object)\s*[:(]')
HEADER_NAME_FIRST = re.compile(r"""(?<![\w"'])@?["'](?P<name>[A-Za-z][\w\-]{1,60})["']\s*(?P<sep>\]\s*=(?!=)|,|=>|:|=(?!=)|\bto\b)\s*(?P<expr>""" + _EXPR + r"""*)""")
HEADER_IDENT_FIRST = re.compile(r"""(?<![\w.])(?P<ident>(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*)\s*(?P<sep>\]\s*[:=](?!=)|,)\s*(?P<expr>""" + _EXPR + r"""*)""")
HEADER_PAIR_OC = re.compile(r"""(?P<expr>@"(?:[^"\\\n]|\\.)*")\s*,\s*@"(?P<name>[A-Za-z][\w\-]{1,60})\"""")
HEADER_DEFAULT = re.compile(r"""@Header\s*\(\s*(?:value\s*=\s*)?["'](?P<name>[A-Za-z][\w\-]{1,60})["']\s*\)\s*\w+\s*:\s*[\w.?]+\s*=\s*(?P<expr>""" + _LIT + ')')
HEADER_AUTH = re.compile(r"""\b(?:setAuthorizationHeaderFieldWith\w+\s*:|(?:Credentials\s*\.\s*basic|setBasicAuth|setBearerAuth|basicAuth(?:entication)?|bearerAuth|(?<=\.)authorization)\s*\()(?P<expr>(?:[^;{}()\]\n"'`]|""" + _LIT + ')*)')      # 이름이 곧 인증인 호출: 문자열 인자는 모두 값이다
HEADER_LINE = re.compile(r"""(?:(?<=["'])|(?<![\w\-]))(?P<name>[A-Za-z][A-Za-z\-]{3,60})[ \t]*:[ \t]*(?P<val>(?:[A-Za-z]+[ \t]+)?[^\s"'<>‹›]+(?:(?<=;)[^"'\n‹›]*)?)""")
HEADER_JOIN = re.compile(r"""["'](?P<name>[A-Za-z][\w\-]{3,60})[ \t]*:[ \t]*(?:[A-Za-z]+[ \t]+)?["']\s*\+\s*(?P<expr>""" + _EXPR + '*)')      # "Authorization: " + "값"
HEADER_SCHEME = re.compile(r'(?i)^(?:bearer|basic|digest|token|negotiate|apikey|oauth)?\s*$')
# "이름, 값" 을 받는 호출. 이름에 header 가 든 것과 setRequestProperty 는 헤더를 넣는 것이 분명하다. 사전에 넣는 것(put · of …)은 값이 경로나 다른 헤더의 이름이면 값으로 보지 않는다
HEADER_CALL = re.compile(r'(?i)(?!allow|expos|get|remov|has|contain|find|read|delet|is|requir|vary|list|cors|accept|check|equal)\w*header\w*|(?:add|set)RequestProperty')
PAIR_CALL = re.compile(r'(?i)put|putIfAbsent|set|add|append|insert|of|pair|with|\w*NameValuePair|\w*MapOf|setValue|setdefault')
NAME_LIST = re.compile(r'(?:List|Set|Stream|Arrays|EnumSet|Sequence)\s*\.\s*$')
HEADER_ALIAS = re.compile(r"""(?:\b(?P<id>[A-Za-z_]\w*)\s*(?::\s*[\w.]+\??\s*)?=\s*|#[ \t]*define[ \t]+(?P<def>[A-Za-z_]\w*)[ \t(]+)@?["'](?P<name>[A-Za-z][\w\-]{1,60})["']""")
PLAIN_KEY = {'idempotency', 'cache', 'sort', 'routing', 'partition', 'public', 'primary', 'foreign'}      # …-Key 여도 비밀이 아닌 것
_LIT_RX = re.compile(_LIT)


def secret_header(name):
    """HTTP 헤더의 이름이 인증 값을 나르는 것인가: Authorization · Cookie · X-Api-Key · X-Auth-Token · X-Session …"""
    flat = re.sub(r'[^a-z0-9]', '', name.lower())
    if flat in HEADER_NAMES:
        return True
    return '-' in name and (key_kind(name) == 'secret' or name.lower().split('-')[-1] in HEADER_LAST)


def header_kind(name, strong):
    """이 이름의 칸에 넣는 문자열을 어떻게 볼 것인가: 'all'(모양과 상관없이 값) · 'mixed'(글자와 숫자가 섞였을 때만) · ''.
    strong 은 헤더를 넣는 것이 분명한 자리다: 거기서는 token · apikey · X-Lunch-Key 처럼 흔한 칸 이름도 헤더의 이름이다."""
    if secret_header(name):
        return 'all'
    kind = key_kind(name)
    words = [w.lower() for w in KEY_WORDS.findall(name)]
    if strong:
        return 'all' if kind == 'secret' or words[-1:] and words[-1] in HEADER_LAST or (kind == 'key' and not PLAIN_KEY & set(words)) else ''
    return 'mixed' if kind == 'key' and '-' in name and not PLAIN_KEY & set(words) else ''


def secret_header_ident(ident):
    """HttpHeaders.AUTHORIZATION · kAuthorizationHeader · HEADER_API_KEY 처럼 헤더 이름을 담은 상수인가."""
    last = ident.split('.')[-1].strip()
    if not re.match(r'[A-Z]|k[A-Z]', last):             # 상수로 보이는 것만. cookie 같은 변수는 헤더의 이름이 아니다
        return False
    words = [w.lower() for w in KEY_WORDS.findall(last)]
    words = [w for w in words if w not in ('k', 'http', 'header', 'headers', 'field', 'name', 'x')]
    return ''.join(words) in HEADER_NAMES or words in (['api', 'key'], ['auth', 'token'], ['access', 'token'])


def _header_value(v):
    """헤더에 넣는 글이 값인가. "Bearer " · "SID=" 같은 머리말, 자리표, 화면 문구는 값이 아니다."""
    if HEADER_SCHEME.match(v) or v.endswith((' ', '=')) or re.search(r'[가-힣‹]', v):
        return False
    rest = re.sub(r'^[A-Za-z]+\s+', '', v)
    return not (PLACEHOLDER.match(rest) or re.fullmatch(r'\\\(.*\)', rest))


def path_like(v):
    """경로나 주소로 시작하는 글. 인증 값이 아니라 부르는 API 일 수 있다(요청마다 경로를 서명해 헤더에 넣는 앱). 슬래시로 시작해도 한 덩어리로 긴 글(base64)은 경로가 아니다."""
    if not re.match(r'(?:\$?\{[^{}/]*\})?/(?:[A-Za-z_{:$]|\d[\w.\-]*/)|https?://', v):
        return False
    return not re.fullmatch(r'/(?=[^/]*\d)(?=[^/]*[a-z])(?=[^/]*[A-Z])[A-Za-z0-9+]{16,}=*|[A-Za-z0-9+/]+={1,2}', v)


def header_call(chain):
    """이 호출(b.addHeader · headers.put)이 헤더나 사전에 값을 넣는 것인가. 그 안에서 부른 다른 호출(sign("…"))과 가르는 데 쓴다."""
    fn = chain.split('.')[-1]
    return bool(HEADER_CALL.fullmatch(fn) or PAIR_CALL.fullmatch(fn))


def header_aliases(s):
    """헤더의 이름을 담은 상수 · 변수: {이름: 헤더 이름}. static final String H = "Authorization" · #define kAuth @"Authorization" """
    out = {}
    for m in HEADER_ALIAS.finditer(s):
        if header_kind(m.group('name'), True) and not (m.group('id') or '').islower():
            out[m.group('id') or m.group('def')] = m.group('name')
        elif secret_header(m.group('name')):
            out[m.group('id') or m.group('def')] = m.group('name')
    return out


class _Args:
    """어느 호출의 몇째 인자인가. 문자열을 지운 글에서 거꾸로 훑는다(찾은 자리에서만, 600자까지)."""
    def __init__(self, s):
        self.s, self.blank = s, None

    def owner(self, pos):
        if self.blank is None:
            self.blank = _LIT_RX.sub(lambda m: '"' + 'x' * (len(m.group(0)) - 2) + '"', self.s)
        b, depth, idx = self.blank, 0, 0
        for k in range(pos - 1, max(-1, pos - 600), -1):
            c = b[k]
            if c in ')]}':
                depth += 1
            elif c in '([{':
                if depth:
                    depth -= 1
                    continue
                m = re.search(r'([A-Za-z_]\w*)\s*(?:<[^<>()]*>)?\s*$', b[max(0, k - 80):k]) if c == '(' else None
                return (m.group(1), idx, b[max(0, k - 80):k][:m.start()]) if m else ('', idx, '')
            elif not depth and c == ',':
                idx += 1
            elif not depth and c == ';':
                break
        return '', idx, ''


def header_spans(s, alias=None):
    """인증 헤더에 넣는 문자열 리터럴의 안쪽 구간들과, 리터럴 대신 놓인 이름들(그 이름에 담긴 문자열도 값이다): ([(a, b)], {이름}, {(소유자, 이름)}).
    alias 는 다른 파일에 적힌 '헤더 이름을 담은 상수'다."""
    spans, names, quals, calls = set(), set(), set(), set()
    if not re.search(r'(?i)auth|cookie|key|token|secret|session|jwt|sid|sign|pass|credential', s) and not (alias and 'eader' in s):
        return [], names, quals
    known, args = dict(alias or {}, **header_aliases(s)), _Args(s)

    def kind_of(g, strong):
        if g.get('name'):
            return header_kind(g['name'], strong)
        ident = re.sub(r'\s', '', g.get('ident') or '')
        if ident.split('.')[-1] in known:
            return header_kind(known[ident.split('.')[-1]], strong)
        return 'all' if secret_header_ident(ident) else ''

    def take(a, b, kind, strong):
        for x in _LIT_RX.finditer(s, a, b):
            v = x.group(0)[1:-1]
            if not _header_value(v) or (kind == 'mixed' and not (MIXED.match(v) and len(v) >= 6)):
                continue
            if path_like(v) or not strong and re.fullmatch(r'(?:[A-Z][a-z]*-)+[A-Z][A-Za-z]*', v):      # 경로는 어디에 있든 값이 아니다. 다른 헤더의 이름(Content-Type)
                continue
            spans.add((x.start() + 1, x.end() - 1))
        code = _LIT_RX.sub(' ', s[a:b])
        quals.update(re.findall(r'(?<![\w.])([A-Z]\w*)\s*\.\s*([A-Za-z_]\w*)(?!\s*[\w(.])', code))
        calls.update(re.findall(r'(?<![\w.])(?:(?:this|self)\s*\.\s*)?([a-z_]\w*)\s*\(', code))
        names.update(n for n in re.findall(r'(?<![\w])([A-Za-z_]\w*)(?!\s*[\w(:=\[])', code) if n not in ('nil', 'null', 'true', 'false', 'value', 'self', 'this'))
    # 값이 먼저: 이름이 놓인 자리에서 앞으로 되짚는다
    last = 0
    for m in HEADER_FOR.finditer(s):
        strong = m.group('what') != 'Key'
        kind = kind_of(m.groupdict(), strong)
        lo = max(last, m.start() - 800)
        last = m.end()
        if not kind:
            continue
        put = None
        for put in HEADER_PUT.finditer(s, lo, m.start()):
            pass
        if put and ';' not in _LIT_RX.sub('', s[put.end():m.start()]):
            take(put.end(), m.start(), kind, strong)
    for rx in (HEADER_NAME_FIRST, HEADER_IDENT_FIRST, HEADER_PAIR_OC, HEADER_DEFAULT):
        pos = 0
        while True:
            m = rx.search(s, pos)
            if not m:
                break
            g, strong, ok = m.groupdict(), rx is HEADER_DEFAULT, True
            if not kind_of(g, True):
                # 맞지 않은 자리는 이름만 지나간다: 값 자리 안에 다음 쌍이 들어 있을 수 있다
                pos = max(m.start() + 1, m.start('expr') if m.start('expr') > m.start() else 0)
                continue
            if rx is HEADER_PAIR_OC:
                ok = 'ObjectsAndKeys' in s[max(s.rfind(';', 0, m.start()), m.start() - 2000, 0):m.start()]
            elif g.get('sep') == ',':
                fn, idx, before = args.owner(m.start())
                strong = bool(HEADER_CALL.fullmatch(fn))
                ok = strong and (idx % 2 == 0 or not re.search(r'(?i)headers', fn)) or bool(PAIR_CALL.fullmatch(fn)) and idx % 2 == 0 and not NAME_LIST.search(before)
            kind = kind_of(g, strong) if ok else ''
            if not kind:
                pos = max(m.start() + 1, m.start('expr') if m.start('expr') > m.start() else 0)
                continue
            take(*m.span('expr'), kind, strong)
            pos = max(m.end('expr'), m.start() + 1)
    for m in HEADER_AUTH.finditer(s):
        take(*m.span('expr'), 'all', True)
    for m in HEADER_JOIN.finditer(s):
        if secret_header(m.group('name')):
            take(*m.span('expr'), 'all', True)
    for fn in calls:                    # addHeader("Authorization", tok()) 의 tok(): 같은 글에 적힌 메서드가 돌려주는 문자열도 값이다
        for d in re.finditer(r'(?:^|[\w>\]?])\s+' + re.escape(fn) + r'\s*\([^()]*\)[^;{}=()]{0,60}(\{|=)', s):
            if re.search(r'\b(?:return|new|else|throw)\s+$', s[max(0, d.start() - 8):s.index(fn, d.start())]):
                continue
            depth, k = 0, d.end() - 1
            end = s.find('\n', k) if s[k] == '=' else -1
            while end < 0 and k < min(len(s), d.end() + 3000):
                depth += (s[k] == '{') - (s[k] == '}')
                if not depth:
                    end = k
                k += 1
            for r in re.finditer(r'\breturn\b([^;\n}]*)' if s[d.end() - 1] == '{' else r'=([^\n]*)', s[d.end() - 1:end if end > 0 else d.end() + 3000]):
                for x in _LIT_RX.finditer(r.group(1)):
                    if _header_value(x.group(0)[1:-1]) and not path_like(x.group(0)[1:-1]):
                        a = d.end() - 1 + r.start(1) + x.start()
                        spans.add((a + 1, a + len(x.group(0)) - 1))
    for m in HEADER_LINE.finditer(s):
        curl = re.search(r'''-H\s*["']$''', s[max(0, m.start() - 6):m.start()])      # curl -H "token: …"
        if header_kind(m.group('name'), bool(curl)) == 'all' and _header_value(m.group('val')) and (s[m.start() - 1:m.start()] in ('"', "'") or re.search(r'\d', m.group('val')) or m.start() == 0 and ' ' not in s.strip()[m.end('name') + 1:].strip()):
            a, b = m.span('val')
            if s[m.start() - 1:m.start()] in ('"', "'"):            # 따옴표 안에서 시작한 헤더는 따옴표가 닫힐 때까지가 값이다
                e = re.compile(r"""[^"'\n]*""").match(s, a).end()
                b = max(b, e)
            spans.add((a, b))
    out = []
    for a, b in sorted(spans):
        if not out or a >= out[-1][1]:
            out.append((a, b))
    return out, names, quals


def _headers(s):
    out, pos = [], 0
    for a, b in header_spans(s)[0]:
        out += [s[pos:a], MASK]
        pos = b
    return ''.join(out) + s[pos:]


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


def _private(m):
    a, b = int(m.group(1)), int(m.group(2))
    return a in (10, 127) or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a == 169 and b == 254) or (a == 100 and 64 <= b <= 127)


def _ip(m, s):
    """유효한 점 넷 숫자는 주소로 보고 가린다. 사설 · 루프백 · 링크 로컬 대역은 언제나, 그 밖(공인 대역)은 바로 앞에 버전을 뜻하는 낱말이 있거나
    바로 뒤가 파일 · 판 꼬리(.so · -SNAPSHOT)일 때만 버전으로 보고 둔다. 0.0.0.0 과 넷마스크(255.…)는 주소가 아니다."""
    a = int(m.group(1))
    if a in (0, 255):
        return m.group(0)
    if _private(m):
        return MASK_IP
    if VERSION_BEFORE.search(s[max(0, m.start() - 40):m.start()]) or VERSION_AFTER.match(s[m.end():m.end() + 14]):
        return m.group(0)
    return MASK_IP


def _inner(m, s):
    """*.local · *.internal … 이 호스트인가. Store.local · threading.local() 같은 코드와 가리기 위해, 주소로 쓰인 자리(:// · @ · host/server/서버 같은 낱말 뒤 · 포트나 경로가 붙은 것)이거나 소문자 낱말 셋 이상일 때만."""
    name, before, after = m.group(0), s[max(0, m.start() - 20):m.start()], s[m.end():m.end() + 2]
    if HOST_BEFORE.search(before) or re.match(r':\d|/', after):
        return MASK
    return MASK if name == name.lower() and name.count('.') >= 2 and not after.startswith('(') else name


def _pairs(s, keys):
    """이름=값 · 이름: "값" 에서 이름이 비밀이나 사람을 뜻하면 값을 가린다. 맞지 않은 자리는 이름만 지나가 값 안의 다음 쌍을 놓치지 않는다."""
    out, pos = [], 0
    while True:
        m = PAIR_KEY.search(s, pos)
        if not m:
            break
        kind = key_kind(m.group('key'), keys)
        v = PAIR_VAL.match(s, m.end()) if kind else None
        if not v:
            out.append(s[pos:m.end()])
            pos = m.end()
            continue
        bare = v.group('bare')
        val = bare if bare is not None else v.group('dq') if v.group('dq') is not None else v.group('sq')
        after = s[v.end():v.end() + 1]
        if kind == 'secret':
            keep = bare is not None and m.group('sep') == ':' and not re.search(r'\d', val)            # 따옴표 없는 낱말은 = 뒤이거나 숫자가 섞였을 때만 (password: String 은 타입이다)
        elif kind == 'person':
            keep = not re.search(r'\d', val) if bare is not None else (not re.search(r'[\d@]', val) and len(val) < 4)
        else:                                                                                           # …Key · id: 글자와 숫자가 섞인 값일 때만 (cacheKey = "list" · id = 5 는 둔다)
            keep = not MIXED.match(val) or len(val) < (6 if kind == 'key' else 4)
        keep = keep or PLACEHOLDER.match(val) or NOT_VALUE.match(val) or (bare is not None and after in ('(', '.', '['))      # 타입 · 호출 · 자리표는 값이 아니다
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
    MASK = MASK

    def __init__(self, conf=True):
        conf = {} if conf in (True, None) else conf
        self.on = conf is not False
        conf = conf if isinstance(conf, dict) else {}
        off = set(conf.get('off', []))
        self.rules = [r for r in RULES if r not in off and conf.get(r, True) is not False] if self.on else []
        self.keys = {str(k).lower() for k in conf.get('keys', [])}
        # 설정의 hosts: 도메인을 적으면 그 도메인과 그 아래의 이름. 앞에 붙인 *. 이나 . 은 떼고 본다
        tails = sorted({re.sub(r'^(?:\*?\.)+', '', str(h).strip().lower()) for h in conf.get('hosts', [])} - {''}, key=len, reverse=True) if self.on else []
        self.hosts = re.compile(r'(?ai)(?:(?<![\w.\-])|(?<=%2f))(?:[a-z0-9_][\w\-]*\.)*(?:' + '|'.join(map(re.escape, tails)) + r')(?![\w\-]|\.[a-z0-9])') if tails else None
        self.routes = None
        self.extra = []
        for pat in conf.get('extra', []) if self.on else []:
            try:
                self.extra.append(re.compile(pat))
            except re.error:
                pass

    def _apply(self, s, rules, struct=False):
        if not s or not isinstance(s, str) or not (rules or self.extra or self.hosts):
            return s
        if 'author' in rules:            # 이름 안의 메일 · 괄호까지 한 번에 가리도록 가장 먼저 본다
            for rx in (AUTHOR_TAG, AUTHOR_DATED, AUTHOR):
                s = rx.sub(lambda m: m.group('tag') + MASK, s)
        if 'pem' in rules and '-----BEGIN' in s:
            s = PEM.sub(MASK, s)
        if 'userinfo' in rules and '@' in s:
            s = USERINFO.sub(MASK, s)
        if 'token' in rules:
            s = _headers(s)
            s = TOKEN.sub(_token, s)
        if 'query' in rules and '?' in s:
            s = QUERY.sub(_query, s)
        if 'credential' in rules and ('=' in s or ':' in s):
            s = _pairs(s, self.keys)
        if 'ip' in rules and '.' in s:
            keep = self._kept(s) if struct else ()
            s = IPV4.sub(lambda m: m.group(0) if any(a <= m.start() < b for a, b in keep) else _ip(m, s), s)
        if 'host' in rules and '.' in s:
            s = INNER_ZONE_URL.sub(MASK, s)
            s = INNER_ZONE.sub(lambda m: m.group(0) if PACKAGE_BEFORE.search(s[max(0, m.start() - 20):m.start()]) else MASK, s)
            s = INNER_HOST.sub(lambda m: _inner(m, s), s)
        if self.hosts:
            keep = self._kept(s) if struct else ()
            s = self.hosts.sub(lambda m: m.group(0) if any(a <= m.start() < b for a, b in keep) else MASK, s)
        if 'email' in rules and '@' in s:
            s = EMAIL.sub(MASK, s)
        for rx in self.extra:
            s = rx.sub(MASK, s)
        return s

    def keep_routes(self, paths):
        """지도 안 서버의 라우트를 알려 준다. 라우트에 글자 그대로 적힌 점 넷 숫자나 hosts 의 이름은 주소가 아니라 경로의 이름이므로, struct 는 그 라우트에 맞은 자리에서만 둔다."""
        odd = sorted({p for p in paths if IPV4.search(p) or (self.hosts and self.hosts.search(p))}, key=len, reverse=True)
        one = lambda p: ''.join(r'[^/\s?#]+' if x.startswith('{') else re.escape(x) for x in re.split(r'(\{[^{}]*\})', p.rstrip('/')))
        self.routes = re.compile(r'(?<![/:])(?:' + '|'.join(map(one, odd)) + r')(?![\w.\-:])') if odd else None

    def _kept(self, s):
        return [m.span() for m in self.routes.finditer(s)] if self.routes else ()

    def text(self, s):
        return self._apply(s, self.rules)

    def struct(self, s):
        return self._apply(s, [r for r in self.rules if r in STRUCT_RULES], True)

    def doc_lines(self, lines):
        """줄이 살아 있는 문서 주석에서 작성자를 줄 끝까지 가린다(여러 낱말의 이름, 괄호 안의 부서 · 메일). 한 줄로 이어 붙인 뒤에는 이름이 어디서 끝나는지 알 수 없다."""
        if 'author' not in self.rules:
            return lines
        out, more = [], False
        for ln in lines:
            if more and ln.strip() and not re.match(r'\s*@', ln):      # 쉼표로 끝난 이름은 다음 줄로 이어진다
                more = ln.rstrip().endswith(',')
                out.append(MASK)
                continue
            m = AUTHOR_TAG.search(ln) or AUTHOR_LINE.search(ln)
            more = bool(m) and ln.rstrip().endswith(',')
            for rx in (AUTHOR_TAG, AUTHOR_LINE, AUTHOR_DATED):
                ln = rx.sub(lambda x: x.group('tag') + MASK, ln)
            out.append(ln)
        return out

    def headers(self, s, alias=None):
        """소스 원문에서 인증 헤더에 넣는 문자열의 구간들과 그 자리에 놓인 이름들. 값만 떼어 낸 글로는 알 수 없어 원문의 자리로 본다."""
        return header_spans(s, alias) if 'token' in self.rules else ([], set(), set())

    def header_aliases(self, s):
        return header_aliases(s) if 'token' in self.rules else {}

    path_like, header_call = staticmethod(path_like), staticmethod(header_call)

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

    def host(self, s):
        """글 전체가 주소인 칸(코드에서 모은 호스트)을 가린다. 주소인지 따질 것이 없으므로 숫자 주소와 내부 이름을 자리와 상관없이 가린다."""
        if not s or not isinstance(s, str):
            return s
        if 'ip' in self.rules:
            s = IPV4.sub(lambda m: m.group(0) if int(m.group(1)) in (0, 255) else MASK_IP, s)
        if 'host' in self.rules:
            s = INNER_HOST.sub(MASK, INNER_ZONE.sub(MASK, INNER_ZONE_URL.sub(MASK, s if '://' in s else '://' + s)))[0 if '://' in s else 3:]
        if self.hosts:
            s = self.hosts.sub(MASK, s)
        for rx in self.extra:
            s = rx.sub(MASK, s)
        return s

    def secret_name(self, name, value=''):
        """이 이름(대입의 왼쪽 · 사전의 키 · 인자 이름 · 호출한 함수)에 놓인 문자열이 비밀인가. 값만 떼어 낸 글은 모양으로 알 수 없어 놓인 자리로 본다."""
        if not self.on or 'credential' not in self.rules:
            return False
        kind = key_kind(name, self.keys)
        return kind == 'secret' or (kind == 'key' and bool(MIXED.match(value)) and len(value) >= 6)

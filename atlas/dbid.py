"""시스템이 어느 데이터베이스에 붙는지 알아보고, 두 시스템의 같은 이름 테이블이 같은 DB 의 것인지 판정한다.

읽는 것    application*.yml · .properties 의 JDBC 주소, 데이터소스를 만드는 XML, 자바 · 코틀린 코드의 setUrl("jdbc:…")
           데이터소스가 여럿이면 @MapperScan · mapperLocations 로 매퍼와 데이터소스를 짝짓는다
판정       same  서버와 DB 가 같다                      other  서버가 같은데 DB 가 다르다, 또는 둘 다 다르다
           None  알 수 없다: 주소가 환경 변수로 들어온다 · localhost · 컨테이너 이름 · DB 이름은 같은데 서버가 다르다(복제본이거나 별칭일 수 있다)
운영 환경의 설정을 먼저 견주고, 없으면 환경을 가리지 않은 설정, 그다음 두 쪽에 다 있는 환경을 본다.

접속 정보는 이 파일 밖으로 나가지 않는다. 파일이나 캐시에 적지 않고 판정(같다 · 다르다 · 모른다)만 돌려준다. 계정은 오라클에서 스키마가 같은지 볼 때만 견주고, 비밀번호는 읽지 않는다.
"""
import os
import re

SKIP = {'node_modules', '.git', 'build', 'target', 'dist', 'out', '.gradle', '.idea', 'test', 'androidTest', 'static', 'public'}
PROD = {'prod', 'prd', 'production', 'real', 'live', 'oper', 'operation', 'release'}
OTHER = {'dev', 'develop', 'development', 'local', 'test', 'stg', 'stage', 'staging', 'qa', 'qas', 'uat', 'sandbox', 'beta', 'alpha', 'ci', 'docker', 'default'}
PORTS = {'mysql': '3306', 'mariadb': '3306', 'postgresql': '5432', 'sqlserver': '1433', 'oracle': '1521', 'tibero': '8629', 'db2': '50000'}
URL_KEY = re.compile(r'(?i)(?:^|[._-])(?:jdbc[-_]?|db[-_]?)?url$')


def env_of(rel, text=''):
    """환경: 'prod' · 그 밖의 환경 이름 · ''(가리지 않음). 프로필 이름(text)이 있으면 그것, 없으면 파일 이름과 바로 위 두 폴더에서
    찾는다(application-prod.yml · config/real/jdbc.properties · resources-prod/…). 프로젝트 이름에 든 낱말에 속지 않게 그보다 위는 보지 않는다."""
    if text:
        no = re.findall(r'!\s*\(?\s*([\w.\-]+)', text.lower())
        text = re.sub(r'!\s*(?:\([^()]*\)|[\w.\-]+)', ' ', text)                # "!prod" 는 운영이 아닌 모든 환경, "!local" 은 가리지 않은 것에 가깝다
        words = [w for w in re.split(r'[^a-z0-9]+', text.lower()) if w]
        if no and not words:
            return 'not-prod' if any(w in PROD for n in no for w in re.split(r'[^a-z0-9]+', n)) else ''
        return 'prod' if any(w in PROD for w in words) else words[0] if words else ''
    parts = rel.replace('\\', '/').split('/')
    words = re.split(r'[^a-z]+', parts[-1].rsplit('.', 1)[0].lower())
    for d in parts[-3:-1]:
        words += [w for w in re.split(r'[^a-z]+', d.lower())] if re.match(r'(?i)(?:resources?|config|conf|env|profiles?)(?:[-_.]|$)', d) else [d.lower()]
    return 'prod' if any(w in PROD for w in words) else next((w for w in words if w in OTHER), '')


def merge(props, origin, env, rel, d):
    """같은 환경의 설정을 합친다. 다른 파일이 같은 이름에 다른 값을 적었으면(application-prod-kr.yml 과 -prod-us.yml, 모듈마다 둔 설정)
    어느 것이 쓰이는지 알 수 없으므로 풀 수 없는 값으로 바꾼다. 접속 주소는 가리키는 DB 가 같으면 같은 값이다."""
    have = props.setdefault(env, {})
    for k, v in d.items():
        old = have.get(k)
        if old is not None and old != v and origin.get((env, k)) != rel and not (old.startswith('jdbc:') and parse_jdbc(old) and parse_jdbc(old) == parse_jdbc(v)):
            v = '${?}'
        have[k] = v
        origin[(env, k)] = rel if v != '${?}' else None


def flat_yaml(text):
    """YAML 을 (환경, {점으로 이은 키: 값}) 문서들로. 들여쓰기로만 읽는 간단한 것이다(목록 · 여러 줄 글은 버린다)."""
    for part in re.split(r'(?m)^---.*$', text):
        out, stack = {}, []
        for line in part.split('\n'):
            m = re.match(r'^(\s*)([\w.\-\[\]"\']+)\s*:(?:\s+(.*?))?\s*$', line)
            if not m or line.lstrip().startswith('#'):
                continue
            n = len(m.group(1).expandtabs(2))
            while stack and stack[-1][0] >= n:
                stack.pop()
            key = '.'.join([k for _, k in stack] + [m.group(2).strip('"\'')])
            val = re.sub(r'\s+#.*$', '', m.group(3) or '').strip().strip('"\'')
            if val:
                out[key] = val
            else:
                stack.append((n, m.group(2).strip('"\'')))
        prof = out.get('spring.config.activate.on-profile') or out.get('spring.profiles')
        yield prof, out


def flat_properties(text):
    out = {}
    for line in re.sub(r'\\\r?\n\s*', '', text).split('\n'):
        m = re.match(r'^\s*([\w.\-]+)\s*[=:]\s*(.*?)\s*$', line)
        if m and not line.lstrip().startswith(('#', '!')):
            out[m.group(1)] = m.group(2)
    return out


def parse_jdbc(url, user=''):
    """JDBC 주소 → (종류, 서버, DB 이름, 스키마 주인 | ''). 환경 변수가 섞였거나 자기 컴퓨터 · 컨테이너 이름이면 None."""
    u = re.sub(r'^jdbc:(?:log4jdbc:|p6spy:)?', '', url.strip(), flags=re.I)
    m = re.match(r'(\w+)', u)
    if not m or re.search(r'\$\{|#\{|@[\w.]+@|\{\{|%\w+%', u):
        return None
    kind, host, port, db = m.group(1).lower(), '', '', ''
    if kind in ('oracle', 'tibero'):
        x = re.search(r'@(?:\w+:)?(?://)?([\w.\-]+)(?::(\d+))?[:/]([\w.$\-]+)', u)
        if x and '(' not in u.split('@', 1)[-1][:2]:
            host, port, db = x.group(1), x.group(2) or '', x.group(3)
        else:
            h, p, s = (re.search(k + r'\s*=\s*([\w.\-]+)', u, re.I) for k in ('HOST', 'PORT', r'(?:SERVICE_NAME|SID)'))
            host, port, db = (h.group(1) if h else ''), (p.group(1) if p else ''), (s.group(1) if s else '')
    elif kind == 'sqlserver':
        x = re.search(r'//([\w.\-]+)(\\\w+)?(?::(\d+))?', u)
        d = re.search(r';\s*database(?:Name)?\s*=\s*([^;]+)', u, re.I)
        host, port, db = (x.group(1) + (x.group(2) or '').lower() if x else ''), (x.group(3) or '' if x else ''), (d.group(1).strip() if d else '')
    else:
        x = re.search(r'//([\w.\-]+)(?::(\d+))?(?:,[^/]*)?/([\w.$\-]+)', u)
        if x:
            host, port, db = x.group(1), x.group(2) or '', x.group(3)
        s = re.search(r'[?&]currentSchema=([\w,]+)', u)
        if s and kind == 'postgresql':
            db += '/' + s.group(1)
    kind = 'mysql' if kind == 'mariadb' else kind
    bare = host.split('\\')[0]
    if not host or not db or bare in ('localhost', 'host') or bare.startswith('127.') or bare == '0.0.0.0' or '.' not in bare:      # 점이 없는 이름은 컨테이너 · hosts 파일의 이름이다: 시스템마다 다른 곳일 수 있다
        return None
    return kind, f"{host.lower()}:{port or PORTS.get(kind, '')}", db.lower(), user.lower() if kind in ('oracle', 'tibero') else ''


def compare(a, b):
    """두 접속의 판정: 'same' · 'other' · None."""
    if not a or not b:
        return None
    if a[0] != b[0]:
        return 'other'
    if a[1] == b[1] and a[2] != b[2] and a[2].split('/')[0] == b[2].split('/')[0] and ('/' in a[2]) != ('/' in b[2]):
        return None                                       # 한쪽만 스키마를 적었다: 기본 스키마가 무엇인지 모른다
    if a[1] == b[1]:
        return ('same' if a[3] == b[3] else None) if a[2] == b[2] else 'other'
    return None if a[2] == b[2] else 'other'


def _files(root, s):
    """설정과 데이터소스 코드가 있을 만한 파일."""
    dirs = []
    for r in s.get('roots', []):
        r = r.rstrip('/')
        up = os.path.dirname(r)
        dirs += [r] + ([os.path.join(up, 'resources'), os.path.join(up, 'webapp'), os.path.join(os.path.dirname(os.path.dirname(up)), 'config')] if os.path.basename(r) in ('java', 'kotlin') else [])
        if os.path.isdir(os.path.join(root, up)) and os.path.basename(r) in ('java', 'kotlin'):       # resources-prod 처럼 환경마다 나눈 폴더
            dirs += [os.path.join(up, d) for d in sorted(os.listdir(os.path.join(root, up))) if d.startswith('resources') and d != 'resources']
    dirs += s.get('mapper_roots', [])
    seen = set()
    for d in dirs:
        for cur, sub, names in os.walk(os.path.join(root, d)):
            sub[:] = sorted(x for x in sub if x not in SKIP and not x.startswith('.'))
            for n in sorted(names):
                p = os.path.join(cur, n)
                if p not in seen and n.lower().endswith(('.yml', '.yaml', '.properties', '.xml', '.java', '.kt')):
                    seen.add(p)
                    yield p, os.path.relpath(p, root)


def _read(p):
    try:
        if os.path.getsize(p) > 2_000_000:
            return ''
        return open(p, encoding='utf-8', errors='replace').read()
    except OSError:
        return ''


def _glob(pattern):
    """classpath*:mapper/second/**/*.xml → 파일 경로에 맞춰 볼 정규식."""
    p = re.sub(r'^(?:classpath\*?:|file:)', '', pattern).strip('/')
    out = re.escape(p).replace(r'\*\*/', '(?:.*/)?').replace(r'\*\*', '.*').replace(r'\*', '[^/]*')
    return re.compile(r'(?:^|/)' + out + '$')


class Sources:
    """시스템 하나의 데이터소스들: envs[환경][이름] = 접속 | None, scopes = [(이름, 패키지들, 매퍼 경로 정규식들)]."""

    def __init__(self, root, s):
        self.envs, self.scopes = {}, []
        base, props, beans, code, scans, origin = {}, {}, [], [], [], {}
        for p, rel in _files(root, s):
            low = rel.lower()
            text = _read(p)
            if low.endswith(('.yml', '.yaml')):
                for prof, d in flat_yaml(text):
                    merge(props, origin, env_of(rel, prof) if prof else env_of(rel), rel, d)
            elif low.endswith('.properties'):
                merge(props, origin, env_of(rel), rel, flat_properties(text))
            elif low.endswith('.xml'):
                if '<bean' in text and re.search(r'jdbc|[dD]ataSource|MapperScanner', text):
                    beans.append((env_of(rel), re.sub(r'<!--.*?-->', '', text, flags=re.S)))
            elif re.search(r'jdbc:|DataSource|MapperScan', text):
                code.append(re.sub(r'/\*.*?\*/|(?m:^\s*//.*$)', '', text, flags=re.S))
        base = props.get('', {})

        def put(env, name, url, user, own):
            def fill(v):                                  # ${jdbc.url} 은 같은 환경의 설정에서 푼다. 기본값(${X:값})은 실제로 쓰이는지 알 수 없어 쓰지 않는다
                for _ in range(4):
                    v = re.sub(r'\$\{([\w.\-]+)\}', lambda m: own.get(m.group(1), base.get(m.group(1), m.group(0))), v)
                return v
            self.envs.setdefault(env, {})[name] = parse_jdbc(fill(url), fill(user))
        for env, d in props.items():
            for k, v in d.items():
                if URL_KEY.search(k) and re.match(r'jdbc:|\$\{', v) and (v.startswith('jdbc:') or re.search(r'(?i)datasource|jdbc|db', k)):
                    name = URL_KEY.sub('', k)
                    near = lambda w: next((d[x] for x in d if x.lower().startswith(name.lower()) and re.search(r'(?i)(?:^|[._-])' + w + '$', x)), '')
                    put(env, name, v, near('user(?:-?name)?'), d)
        names = lambda: {n for e in self.envs.values() for n in e}
        for env, text in beans:
            src = {}
            for m in re.finditer(r'<bean\b([^>]*)>(.*?)</bean\s*>', text, re.S):
                at = lambda k, t=m.group(1): (re.search(r'\b' + k + r'\s*=\s*"([^"]*)"', t) or [None, ''])[1]
                val = {x.group(1).lower(): x.group(2) for x in re.finditer(r'<property\b[^>]*\bname\s*=\s*"(\w+)"[^>]*\b(?:value|ref)\s*=\s*"([^"]*)"', m.group(2))}
                val.update({x.group(1).lower(): x.group(2) for x in re.finditer(r'<property\b[^>]*\bname\s*=\s*"(\w+)"[^>]*>\s*<(?:value>|ref\b[^>]*\bbean\s*=\s*")([^<"]*)', m.group(2))})
                url = val.get('url') or val.get('jdbcurl')
                if url:
                    ref = re.fullmatch(r'\$\{([\w.\-]+)\}', url)
                    nm = 'bean:' + (at('id') or at('name'))
                    src[at('id') or at('name')] = nm
                    if ref and any(ref.group(1) in d for d in props.values()):
                        for e, d in props.items():
                            if ref.group(1) in d:
                                put(e, nm, d[ref.group(1)], val.get('username', ''), d)
                                self.envs[e].pop(URL_KEY.sub('', ref.group(1)), None)        # 같은 주소를 두 이름으로 세지 않는다
                    else:
                        put(env, nm, url, val.get('username', ''), {})
                elif 'datasource' in val:
                    locs = re.findall(r'classpath\*?:[^<"\s,]+\.xml', m.group(2))
                    scans.append((at('id') or at('name'), val['datasource'], locs))
                elif 'basepackage' in val:
                    self.scopes.append((('factory', val.get('sqlsessionfactorybeanname') or val.get('sqlsessionfactory', '')), re.split(r'[,;\s]+', val['basepackage']), []))
            fac = {f: src.get(ds) for f, ds, _ in scans}
            self.scopes = [(fac.get(n[1]) if isinstance(n, tuple) else n, pk, lo) for n, pk, lo in self.scopes]
            self.scopes += [(src[ds], [], [_glob(x) for x in locs]) for _, ds, locs in scans if ds in src]
            scans = []
        for text in code:
            for m in re.finditer(r'(?:setUrl|setJdbcUrl|\.url|jdbcUrl\s*=|url\s*=)\s*\(?\s*"(jdbc:[^"]+)"', text):
                put('', 'code:' + str(len(names())), m.group(1), '', {})
            pre = {x for x in re.findall(r'ConfigurationProperties\s*\(\s*(?:prefix\s*=\s*|value\s*=\s*)?"([\w.\-]+)"', text)} | {URL_KEY.sub('', x) for x in re.findall(r'"\\?\$\{([\w.\-]+)\}"', text) if URL_KEY.search(x)}
            mine = {n for n in names() for p in pre if n == p or n.startswith(p + '.') and n.count('.') == p.count('.') + 1}
            scan = re.search(r'@MapperScan\s*\(([^)]*)\)', text)
            pk = [x for x in re.findall(r'"([\w.*]+)"', re.sub(r'\b(?:sqlSession\w*|annotationClass|nameGenerator|lazy\w*)\s*=\s*"[^"]*"', '', scan.group(1)))] if scan else []
            locs = re.findall(r'"((?:classpath\*?:)[^"]+\.xml)"', text)
            if (pk or locs) and len(mine) == 1:
                self.scopes.append((next(iter(mine)), pk, [_glob(x) for x in locs]))
            elif (pk or locs) and len(pre) >= 1:
                self.scopes.append((None, pk, [_glob(x) for x in locs]))        # 어느 데이터소스인지 모른다

    def at(self, env, where):
        """그 환경에서 이 테이블이 있을 수 있는 접속들. where: [(이름공간, 매퍼 파일)]. 모르면 [None]."""
        have = dict(self.envs.get('', {}), **self.envs.get(env, {})) if env else self.envs.get('', {})
        if len(have) <= 1:
            return list(have.values()) or [None]
        got = set()
        for ns, rel in where:
            hit = {n for n, pks, globs in self.scopes if any((ns + '.').startswith(re.sub(r'\.?\*+$', '', p) + '.') for p in pks if p) or any(g.search(rel) for g in globs)}
            if len(hit) != 1 or None in hit or not hit <= set(have):
                got |= set(have)
            else:
                got |= hit
        return [have[n] for n in sorted(got)] or [None]


def verdict(a, wa, b, wb):
    """같은 이름의 테이블이 같은 DB 의 것인가. a · b: Sources, wa · wb: 그 테이블을 쓰는 (이름공간, 매퍼 파일)들."""
    ea, eb = set(a.envs), set(b.envs)
    if 'prod' in ea and ('prod' in eb or '' in eb) or 'prod' in eb and '' in ea:
        both = ['prod']                                   # 한쪽에만 운영 설정이 따로 있으면 다른 쪽은 환경을 가리지 않은 설정이 곧 운영 설정이다
    else:
        both = [''] if '' in ea and '' in eb else sorted(ea & eb)
    seen = set()
    for env in both:
        xs, ys = a.at(env, wa), b.at(env, wb)
        got = {compare(x, y) for x in xs for y in ys}
        seen.add('other' if got == {'other'} else 'same' if got == {'same'} else None)
    return next(iter(seen)) if len(seen) == 1 else None

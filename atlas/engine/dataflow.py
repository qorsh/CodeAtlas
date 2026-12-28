"""분석 엔진 · 데이터 흐름. 서버 코드에서 DB 테이블·컬럼까지, 그리고 요청 값이 어느 필드로 들어가는지를 읽는다.

  1) MyBatis · iBatis 매퍼 XML
       namespace + 문장 id → 매퍼 인터페이스의 메서드 (namespace 가 인터페이스의 전체 이름)
       문자열로 부르는 꼴 → 부르는 메서드: dao.insertBySqlId(NAMESPACE + "id", vo) · sqlSession.selectList("ns.id")
         (상수는 같은 파일에 적힌 문자열이면 풀고, 매퍼에 있는 문장 id 와 맞을 때만 잇는다)
       SQL 의 FROM · JOIN · INTO · UPDATE · DELETE FROM 테이블 → 읽기 / 쓰기
       저장 프로시저를 부르는 문장({call X(…)} · CALL X · EXEC X · BEGIN X(…); END;)은 테이블이 아니라 프로시저 유닛으로 잇는다.
         코드에 문자열로 적은 것(prepareCall("{call X}") · withProcedureName("X") · @Procedure)도 같다
       매퍼 인터페이스의 @Select("…") 같은 어노테이션 SQL 도 같은 방법으로 읽는다
  2) 컬럼 ↔ 필드 표
       INSERT (컬럼) VALUES (#{필드}) · UPDATE SET 컬럼 = #{필드} · WHERE 컬럼 = #{필드} · SELECT 컬럼 AS 별칭 · resultMap
       mapUnderscoreToCamelCase(map-underscore-to-camel-case) 설정이 켜져 있으면 REG_DATE → regDate 로 맞춘다
  3) 요청 값
       서버: @RequestBody · @ModelAttribute 로 받는 VO 의 필드, @RequestParam 이름
             그 요청에서 부르는 메서드들이 4xx 를 내며 필수로 보는 필드 (validate(vo.getX()) · if (vo.getX() == null) throw · @NotNull + @Valid)
             요청 VO 를 넘겨받아 쓰는 SQL 의 컬럼 (setY(getX()) 로 옮겨 담은 것 포함)
       앱:   Retrofit @Body 의 VO 필드(@SerializedName 이름), @Query 이름
             new VO() 를 만들어 setX(…) 로 채우는 자리마다 채운 필드
             Objective-C: [m POST:url parameters:사전 …] 의 사전 키(@{…} · dictionaryWithObjectsAndKeys · setObject:forKey: · d[@"k"] = …)
  어느 앱 호출이 어느 서버 API 로 가는지는 연결 단계가 정한다. 거기서 이 정보를 맞춰 '보내는 값 → 받는 필드 → 컬럼'과 '400 가능'을 만든다.
결과에는 이름(테이블·컬럼·필드·문장 id)과 줄 번호만 담는다. SQL 본문은 담지 않는다.
"""
import html as _html

register_language('mybatis', exts=[], schema=True, parse=None)       # 매퍼 XML 은 코드 분석에서 빼고, 테이블 유닛의 자리로만 쓴다

DF_SQL_KW = {'SELECT', 'WHERE', 'SET', 'VALUES', 'DUAL', 'LATERAL', 'ONLY', 'TABLE', 'AS', 'ON', 'AND', 'OR', 'NOT', 'NULL', 'GROUP', 'ORDER', 'BY',
             'LIMIT', 'UNION', 'INNER', 'LEFT', 'RIGHT', 'OUTER', 'CROSS', 'FULL', 'NATURAL', 'IGNORE', 'LOW_PRIORITY', 'DELAYED', 'HIGH_PRIORITY', 'QUICK',
             'IF', 'EXISTS', 'WITH', 'JOIN', 'STRAIGHT_JOIN', 'FOR', 'HAVING', 'WINDOW', 'NOWAIT', 'SKIP', 'LOCKED', 'OF', 'UNNEST', 'IN', 'INTO', 'USING', 'WHEN', 'THEN', 'ELSE', 'END', 'CASE', 'DISTINCT', 'INSERTED', 'DELETED', 'SYSDUMMY1', 'ROWNUM'}      # INSERTED · DELETED: SQL Server 가 바뀐 줄을 담아 주는 임시 이름
DF_TABLE_AT = re.compile(r'\b(DELETE\s+FROM|DELETE|MERGE\s+INTO|INSERT\s+(?:IGNORE\s+)?INTO|REPLACE\s+INTO|FROM|JOIN|UPDATE|INTO|USING)\s+([A-Za-z_][\w$]*(?:\.{1,2}[A-Za-z_][\w$]*){0,3})', re.I)
DF_HINT = re.compile(r'\s*\(\s*(?:NOLOCK|ROWLOCK|UPDLOCK|HOLDLOCK|READPAST|TABLOCKX?|XLOCK|READUNCOMMITTED|READCOMMITTED|INDEX|FORCESEEK|FORCESCAN|NOEXPAND|NOWAIT|PAGLOCK|SNAPSHOT|SERIALIZABLE|REPEATABLEREAD|READCOMMITTEDLOCK|KEEPIDENTITY|KEEPDEFAULTS|IGNORE_CONSTRAINTS|IGNORE_TRIGGERS)\b', re.I)      # FROM T (NOLOCK): 함수가 아니라 잠금 힌트
DF_TEMP = re.compile(r'\b(?:CREATE|DECLARE)\s+(?:OR\s+REPLACE\s+)?(?:(?:GLOBAL|LOCAL|PRIVATE)\s+)?TEMP(?:ORARY)?\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][\w$.]*)', re.I)
DF_QUALIFIED = set()        # DB · 스키마를 앞에 적어 부른 테이블(OTHER.T): 접속 설정의 DB 와 다른 곳의 것일 수 있다
DF_PROC_NAME = r'((?:\$\{[^}]*\}\s*\.\s*)?[A-Za-z_][\w$]*(?:\.{1,2}[A-Za-z_][\w$]*){0,3})(?![\w$]*\{)'
DF_PROC = [re.compile(p + DF_PROC_NAME, re.I) for p in (
    r'\{\s*(?:(?:\?|#\{[^}]*\}|:\w+)\s*=\s*)?call\s+',                       # {call X(…)} · {? = call X(…)}
    r'(?:^|;|\bBEGIN\b|\bTHEN\b|\bELSE\b)\s*CALL\s+',                     # CALL X(…)
    r'(?:^|;|\)|\s)EXEC(?:UTE)?\s+(?:PROCEDURE\s+)?(?:@\w+\s*=\s*)?')]      # EXEC X @a = … · EXECUTE X
DF_BLOCK = re.compile(r'\bBEGIN\b(.*)\bEND\b', re.I | re.S)      # 오라클의 BEGIN PKG.X(…); PKG.Y(…); END; 블록 안의 문장마다 본다
DF_BLOCK_LEAD = re.compile(r'\s*(?:(?:IF|ELSIF|WHEN)\b.*?\bTHEN\b|(?:FOR|WHILE)\b.*?\bLOOP\b|ELSE\b|BEGIN\b|LOOP\b)\s*', re.I | re.S)
DF_BLOCK_CALL = re.compile(r'\s*(?:(?:#\{[^}]*\}|:\w+|\?)\s*:=\s*)?' + DF_PROC_NAME + r'\s*(\(.*\))?\s*', re.I | re.S)
DF_BUILTIN = re.compile(r'(?:DBMS_\w+|UTL_\w+|OWA\w*|HTP|APEX_\w+)\.|RAISE_APPLICATION_ERROR$|(?:COMMIT|ROLLBACK|NULL|RETURN|EXIT|CONTINUE|OPEN|CLOSE|FETCH|RAISE|SAVEPOINT|VALUES|END|TRY|CATCH|TRAN|TRANSACTION)$', re.I)
DF_SELF = []                # 방금 읽은 문장에서, 재귀인지 같은 이름의 실제 테이블인지 문장만 보고는 가를 수 없던 이름
DF_NOT_PROC = {'IMMEDIATE', 'SP_EXECUTESQL', 'FUNCTION', 'PROCEDURE', 'AS', 'FOR', 'ON', 'TO', 'IF', 'SELECT', 'INSERT', 'UPDATE', 'DELETE', 'WITH', 'SET', 'BEGIN'}
DF_PARAM = re.compile(r'#\{\s*([A-Za-z_][\w.]*)[^}]*\}|\$\{\s*([A-Za-z_][\w.]*)[^}]*\}|#([A-Za-z_][\w.]*)(?::\w+)?#')
DF_STMT = re.compile(r'<(select|insert|update|delete|statement|procedure)\b([^>]*)>(.*?)</\1\s*>', re.S | re.I)
DF_SQL_CALL = re.compile(r'(?:^|\.)(select\w*|insert\w*|update\w*|delete\w*|query\w*|queryFor\w*|\w*BySqlId|execute\w*)$', re.I)
DF_REQ_FAIL = lambda st: any(400 <= c[0] < 500 for c in st or [])


def df_attr(attrs, *names):
    for n in names:
        m = re.search(r'\b' + n + r'\s*=\s*"([^"]*)"', attrs)
        if m:
            return m.group(1).strip()
    return ''


def df_camel(name):
    """REG_DATE → regDate. 밑줄이 없으면 그대로 둔다(MyBatis 도 그렇다)."""
    if '_' not in name:
        return name
    parts = [p for p in name.lower().split('_') if p]
    return parts[0] + ''.join(p[:1].upper() + p[1:] for p in parts[1:]) if parts else name


def df_split_top(text, sep=','):
    out, depth, cur = [], 0, ''
    for c in text:
        if c in '({':
            depth += 1
        elif c in ')}':
            depth -= 1
        if c == sep and depth == 0:
            out.append(cur)
            cur = ''
        else:
            cur += c
    out.append(cur)
    return [x.strip() for x in out]


def df_param_name(text):
    m = DF_PARAM.fullmatch(text.strip())
    if not m:
        return ''
    name = next(g for g in m.groups() if g)
    return name.split('.')[-1]


def df_strip_comments(sql):
    """SQL 주석(/* … */, -- …)을 같은 길이의 공백으로. 따옴표(작은 · 큰) 안의 것은 그대로 둔다(MySQL 은 큰따옴표도 문자열이다)."""
    out, i, n = list(sql), 0, len(sql)
    while i < n:
        c = sql[i]
        if c in '\'"':
            j = i + 1
            while j < n and not (sql[j] == c and sql[j + 1:j + 2] != c):
                j += 2 if sql[j:j + 2] == c * 2 else 1
            i = j + 1
            continue
        if sql.startswith('/*', i):
            j = sql.find('*/', i + 2)
            j = n if j < 0 else j + 2
        elif sql.startswith('--', i):
            j = sql.find('\n', i)
            j = n if j < 0 else j
        else:
            i += 1
            continue
        for k in range(i, j):
            if out[k] != '\n':
                out[k] = ' '
        i = j
    return ''.join(out)


def df_unquote_ids(sql):
    """따옴표 친 식별자("T" · `t` · [t])의 따옴표를 뗀다."""
    return re.sub(r'"([A-Za-z_][\w$]*)"|`([A-Za-z_][\w$]*)`|\[([A-Za-z_][\w$]*)\]', lambda m: next(g for g in m.groups() if g), sql)


def df_trim(m):
    attrs, inner = m.group(1), re.sub(r'<[^>]+>', ' ', m.group(2)).strip()
    for o in [x for x in df_attr(attrs, 'prefixOverrides').split('|') if x.strip()]:
        if inner.upper().startswith(o.strip().upper()):
            inner = inner[len(o.strip()):].strip()
    for o in [x for x in df_attr(attrs, 'suffixOverrides').split('|') if x.strip()]:
        if inner.upper().endswith(o.strip().upper()):
            inner = inner[:len(inner) - len(o.strip())].strip()
    return f" {df_attr(attrs, 'prefix')} {inner} {df_attr(attrs, 'suffix')} " if inner else ' '


def df_mapper_sql(body):
    """매퍼 문장 본문 → SQL 글. 동적 SQL 태그를 먼저 지우고(<set> · <where> · <trim prefix> 는 그 낱말을 남긴다) 그 뒤에 CDATA 를 푼다.
    CDATA 안의 < · > 는 태그가 아니므로 태그를 지울 때 건드리지 않는다. 그다음 SQL 주석을 지우고 식별자 따옴표를 뗀다."""
    parts = re.split(r'(<!\[CDATA\[.*?\]\]>)', body, flags=re.S)
    out = []
    for k, part in enumerate(parts):
        if k % 2:
            out.append(part[9:-3])
            continue
        part = re.sub(r'<selectKey\b.*?</selectKey\s*>', ' ', part, flags=re.S)
        part = re.sub(r'<(set|where)\b[^>]*>', lambda m: ' ' + m.group(1).upper() + ' ', part, flags=re.I)
        for _ in range(3):              # 안쪽 <trim> 부터: prefix · suffix 를 붙이고 prefixOverrides · suffixOverrides 를 뗀다
            part = re.sub(r'<trim\b([^>]*)>((?:(?!<trim\b).)*?)</trim\s*>', df_trim, part, flags=re.S | re.I)
        part = re.sub(r'<foreach\b([^>]*)>(.*?)</foreach\s*>', lambda m: f" {df_attr(m.group(1), 'open')} {m.group(2)} {df_attr(m.group(1), 'close')} ", part, flags=re.S | re.I)
        part = _html.unescape(re.sub(r'<[^>]+>', ' ', part))
        out.append(part)
    return df_unquote_ids(df_strip_comments(' '.join(out)))


def df_blank_quotes(sql):
    """'출근' 같은 문자열 값 안의 낱말을 테이블로 읽지 않게 같은 길이의 공백으로 바꾼다."""
    return re.sub(r"'(?:[^']|'')*'", lambda m: "'" + ' ' * (len(m.group(0)) - 2) + "'", sql)


def df_paren_owner(sql, pos):
    """pos 를 감싼 가장 안쪽 괄호의 여는 자리. 없으면 -1."""
    depth = 0
    for k in range(pos - 1, -1, -1):
        c = sql[k]
        if c == ')':
            depth += 1
        elif c == '(':
            if depth == 0:
                return k
            depth -= 1
    return -1


def df_tables(sql, tag):
    """SQL 한 문장의 (테이블, 'r'|'w', 위치) 목록과 별칭 표. 함수 안의 FROM(EXTRACT(YEAR FROM x), TRIM(… FROM …))은 테이블이 아니다."""
    s = df_blank_quotes(sql)
    found, alias, del_alias, target = [], {}, '', set()
    DF_SELF.clear()
    for m in DF_TABLE_AT.finditer(s):
        word, name = re.sub(r'\s+', ' ', m.group(1).upper()), m.group(2)
        if name.upper() in DF_SQL_KW or name.split('.')[-1].upper() in DF_SQL_KW:
            continue
        if word in ('FROM', 'JOIN', 'USING') and re.match(r'\s*\(', s[m.end():]) and not DF_HINT.match(s[m.end():]):
            continue                                    # FROM fn_list(…) · TABLE(…): 테이블을 돌려주는 함수
        if word == 'DELETE' and re.match(r'\s+FROM\b', s[m.end():], re.I):
            del_alias = name.upper()
            continue                                    # DELETE a FROM … (MySQL 여러 테이블 꼴): a 는 별칭이다
        if word == 'UPDATE' and re.search(r'\b(KEY|FOR)\s+$', s[max(0, m.start() - 12):m.start()].upper()):
            continue                                    # ON DUPLICATE KEY UPDATE · FOR UPDATE
        if word in ('FROM', 'JOIN'):
            p = df_paren_owner(s, m.start())
            if p >= 0 and not re.search(r'\bSELECT\b', s[p:m.start()], re.I):
                continue                                # 함수 인자 안의 FROM
            if word == 'FROM' and re.search(r'\bDELETE\s+$', s[max(0, m.start() - 10):m.start()], re.I):
                continue                                # DELETE FROM 은 위에서 잡았다
        op = 'r' if word in ('FROM', 'JOIN', 'USING') else 'w'
        if word == 'INTO' and tag == 'select':
            continue                                    # SELECT … INTO 변수
        short = name.split('.')[-1]
        found.append((short, op, m.start()))
        if '.' in name and name.split('.')[0].lower() != 'dbo':
            DF_QUALIFIED.add(short.upper())
        if word in ('UPDATE', 'DELETE', 'DELETE FROM'):
            target.add(m.start())
        am = re.match(r'\s+(?:AS\s+)?([A-Za-z_]\w*)', s[m.end():], re.I)
        if word != 'FROM' and am and am.group(1).upper() not in DF_SQL_KW:
            alias[am.group(1).upper()] = short
        if word == 'FROM':                              # FROM A a, B b
            k, cur = m.end(), short
            while True:
                am2 = re.match(r'\s+(?:AS\s+)?([A-Za-z_]\w*)', s[k:], re.I)
                if am2 and am2.group(1).upper() not in DF_SQL_KW:
                    alias[am2.group(1).upper()] = cur
                    k += am2.end()
                cm = re.match(r'\s*,\s*([A-Za-z_][\w$]*(?:\.{1,2}[A-Za-z_][\w$]*){0,3})(?!\s*\()', s[k:])
                if not cm or cm.group(1).upper() in DF_SQL_KW:
                    break
                cur = cm.group(1).split('.')[-1]
                found.append((cur, 'r', k + cm.start(1)))
                k += cm.end()
    cte = {}                    # WITH 로 만든 이름 → 그 정의 본문의 범위. 본문 안에서 같은 이름을 부르면 실제 테이블이다(WITH orders AS (… FROM orders))
    if re.search(r'\bWITH\b', s, re.I):
        for x in re.finditer(r'(?:\bWITH\s+(?:RECURSIVE\s+)?|,\s*)([A-Za-z_]\w*)\s*(?:\([^()]*\)\s*)?AS\s*\(', s, re.I):
            cte.setdefault(x.group(1).upper(), []).append((x.end() - 1, close_paren(s, x.end() - 1)))
        told = re.search(r'\bWITH\s+RECURSIVE\b', s, re.I)
        for name, spans in cte.items():                 # 재귀: 본문에서 UNION ALL 뒤에 자기를 부르는 것은 WITH 로 만든 이름이다. 그 밖에는 같은 이름의 실제 테이블이다
            for k, (a, b) in enumerate(spans):          # RECURSIVE 를 적지 않는 SQL Server · 오라클의 재귀는 UNION ALL 만 된다
                un = re.search(r'\bUNION\b' if told else r'\bUNION\s+ALL\b', s[a:b], re.I)
                spans[k] = (a, a + un.start() if un else b)
                if un and not told and any(f[0].upper() == name and a + un.start() < f[2] < b for f in found):
                    DF_SELF.append(name)
    found = [f for f in found if f[0].upper() not in cte or any(a < f[2] < b for a, b in cte[f[0].upper()])]
    temp = {x.group(1).split('.')[-1].upper() for x in DF_TEMP.finditer(s)}
    found = [f for f in found if f[0].upper() not in temp]
    # UPDATE a SET … FROM T a (SQL Server · PostgreSQL): a 는 별칭이다
    found = [(alias[f[0].upper()], f[1], f[2]) if f[2] in target and alias.get(f[0].upper(), f[0]).upper() != f[0].upper() else f for f in found]
    if del_alias:               # DELETE a FROM t a …: 별칭 a 의 테이블은 쓰기다
        for k, f in enumerate(found):
            if alias.get(del_alias) == f[0] or (f[0].upper() == del_alias):
                found[k] = (f[0], 'w', f[2])
    for t, _, _ in found:
        alias.setdefault(t.upper(), t)
    return found, alias


def df_proc_name(name):
    """보일 이름. DB · 소유자를 적은 것(DB.dbo.X · dbo.X)은 떼고, 오라클 패키지(PKG.X)는 남긴다."""
    parts = [p for p in re.sub(r'^\$\{[^}]*\}\s*\.\s*', '', name).split('.') if p]
    if len(parts) > 1 and parts[-2].lower() == 'dbo' or '..' in name or len(parts) > 2:
        return parts[-1]
    return '.'.join(parts)


def df_procs(sql):
    """SQL 글이 부르는 저장 프로시저 이름들. 이름을 실행할 때 붙이는 것(EXEC (@sql) · sp_executesql · call ${name})은 모르는 것으로 둔다."""
    s, out = df_blank_quotes(sql), []
    names = [m.group(1) for rx in DF_PROC for m in rx.finditer(s)]
    for b in DF_BLOCK.finditer(s):
        for part in b.group(1).split(';'):
            while DF_BLOCK_LEAD.match(part):
                part = part[DF_BLOCK_LEAD.match(part).end():]
            m = DF_BLOCK_CALL.fullmatch(part)
            if m and (m.group(2) or '.' in m.group(1)) and not DF_BUILTIN.match(m.group(1)):
                names.append(m.group(1))
    for n in map(df_proc_name, names):
        if n.split('.')[-1].upper() not in DF_NOT_PROC and n not in out:
            out.append(n)
    return out


def df_columns(sql, tag, tables, alias, camel, rmap):
    """컬럼 ↔ 필드 표: [[컬럼, 필드, 'w'|'r'|'k', 테이블], …]. 'k' 는 WHERE 조건에 쓰인 값이다. 필드가 '' 이면 식(NOW() 등)으로 채운다."""
    s = df_blank_quotes(sql)
    rows = []
    first_w = next((t for t, op, _ in tables if op == 'w'), '')
    first_r = next((t for t, op, _ in tables if op == 'r'), '')
    tab_of = lambda col, default: alias.get(col.split('.')[0].upper(), default) if '.' in col else default
    bare = lambda col: col.split('.')[-1]
    ins = re.search(r'\bINTO\s+[\w$.]+\s*(?:[A-Za-z_]\w*\s*)?\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*VALUES\s*\(', s, re.I) \
        or re.search(r'\bINSERT\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*VALUES\s*\(', s, re.I)       # MERGE … WHEN NOT MATCHED THEN INSERT (…) VALUES (…)
    if ins:
        cols = df_split_top(ins.group(1))
        q = close_paren(s, ins.end() - 1)
        vals = df_split_top(s[ins.end():q]) if q > ins.end() else []
        for k, c in enumerate(cols):
            if re.fullmatch(r'[A-Za-z_][\w.$]*', c):
                rows.append([bare(c), df_param_name(vals[k]) if k < len(vals) else '', 'w', first_w])
    up = re.search(r'\bUPDATE\s+(?:[\w$.]+(?:\s+[A-Za-z_]\w*)?\s+)?SET\b', s, re.I)      # MERGE 의 UPDATE SET 은 테이블 이름이 없다
    if up:
        end = re.search(r'\b(WHERE|WHEN)\b', s[up.end():], re.I)
        body = s[up.end(): up.end() + end.start() if end else len(s)]
        for raw in df_split_top(body):
            pm = re.match(r'([A-Za-z_][\w.$]*)\s*=\s*(.+)$', raw, re.S)
            if pm:
                rows.append([bare(pm.group(1)), df_param_name(pm.group(2)), 'w', tab_of(pm.group(1), first_w)])
    for m in re.finditer(r'(?<![\w.$])(?!NOT\b)([A-Za-z_][\w.$]*)\s*(?:=|<>|!=|<=|>=|<|>|(?:\bNOT\s+)?\bLIKE\b|(?:\bNOT\s+)?\bIN\b)\s*\(?\s*(#\{[^}]*\}|\$\{[^}]*\}|#[A-Za-z_][\w.]*#)', s, re.I):
        if up and up.end() <= m.start() < up.end() + len(body):
            continue                                    # SET 안의 것은 위에서 썼다
        if ins and m.start() < (close_paren(s, ins.end() - 1) if ins else 0):
            continue
        rows.append([bare(m.group(1)), df_param_name(m.group(2)), 'k', tab_of(m.group(1), first_w or first_r)])
    for m in re.finditer(r'(?<![\w.$])(?!NOT\b)([A-Za-z_][\w.$]*)\s+(?:NOT\s+)?IN\s*\(([^()]*)\)', s, re.I):      # IN (#{a}, #{b}) 여러 값
        for v in df_split_top(m.group(2)):
            if df_param_name(v):
                rows.append([bare(m.group(1)), df_param_name(v), 'k', tab_of(m.group(1), first_w or first_r)])
    if tag == 'select':
        sm = re.search(r'\bSELECT\b', s, re.I)
        if sm:
            depth, k, stop = 0, sm.end(), -1
            while k < len(s):
                c = s[k]
                if c == '(':
                    depth += 1
                elif c == ')':
                    depth -= 1
                elif depth == 0 and re.match(r'FROM\b', s[k:k + 5], re.I) and not s[k - 1].isalnum():
                    stop = k
                    break
                k += 1
            if stop > 0:
                for item in df_split_top(s[sm.end():stop]):
                    item = re.sub(r'^DISTINCT\s+', '', item.strip(), flags=re.I)
                    am = re.match(r'(.+?)\s+(?:AS\s+)?([A-Za-z_]\w*)$', item, re.I | re.S)
                    expr, prop = item, ''
                    if am and am.group(2).upper() != 'END':
                        expr, prop = am.group(1).strip(), am.group(2)
                    col = expr if re.fullmatch(r'[A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)?', expr) else ''
                    if col == '*' or (not col and not prop):
                        continue
                    name = prop or bare(col)
                    field = rmap.get(name.upper()) or (df_camel(name) if camel else name)
                    if not prop and '_' not in field and field.isupper():
                        field = field.lower()          # 자동 매핑은 대소문자를 가리지 않는다: LATITUDE → latitude
                    rows.append([bare(col) if col else '', field, 'r', tab_of(col, first_r) if col else first_r])
    seen, out = set(), []
    for r in rows:
        key = (r[0].upper(), r[1], r[2])
        if key not in seen and (r[0] or r[1]):
            seen.add(key)
            out.append(r)
    return out[:80]


# ── 1) 매퍼 XML 찾기 ──
def df_dirs(s):
    """매퍼 XML 과 설정 파일을 찾을 폴더: 소스 루트, 그 옆의 resources, 설정의 mapper_roots."""
    out = []
    for r in s.get('roots', []):
        out.append(r)
        if os.path.basename(r.rstrip('/')) in ('java', 'kotlin'):
            out.append(os.path.join(os.path.dirname(r.rstrip('/')), 'resources'))
    out += s.get('mapper_roots', [])
    return [d for d in dict.fromkeys(out) if os.path.isdir(os.path.join(ROOT, d))]


DF_STATEMENTS = {}          # 전체 id(ns.id) → 문장
DF_BY_ID = defaultdict(list)  # 짧은 id → [전체 id]
DF_CAMEL = {}               # 시스템 → mapUnderscoreToCamelCase
df_table_units = {}         # (시스템, 테이블 이름 대문자) → 유닛 번호
df_col_rows = defaultdict(dict)   # 테이블 유닛 → {컬럼 대문자: [이름, {필드}, {r/w/k}, 처음 나온 자리]}
df_stats = Counter()


def df_table_unit(sys_id, name, rel, pos):
    key = (sys_id, name.upper())
    if key not in df_table_units:
        df_table_units[key] = add_unit(sys_id, name, 'table', rel, [(pos, pos)], 'DB 테이블', decl='table', doc='매퍼 SQL 에서 찾은 테이블. 스키마가 아니라 SQL 에 나온 컬럼만 보인다.')
    return df_table_units[key]


df_proc_units = {}          # (시스템, 프로시저 이름 대문자) → 유닛 번호


def df_proc(i, mi, name, rel, pos, rule):
    """유닛 i 의 멤버가 프로시저 name 을 부른다."""
    key = (units[i]['sys'], name.upper())
    if key not in df_proc_units:
        df_proc_units[key] = add_unit(units[i]['sys'], name, 'proc', rel, [(pos, pos)], 'DB 프로시저', decl='procedure', doc='코드가 부르는 저장 프로시저. 본문은 DB 에 있어 어떤 테이블을 쓰는지는 보이지 않는다.')
        df_stats['procedures'] += 1
    db_access.append([i, mi, 'proc', name, 'x', rule])
    rule_hits[rule] += 1


for s in SYSTEMS:
    if s['lang'] not in ('java', 'kotlin'):
        continue
    dirs = df_dirs(s)
    camel = s.get('mybatis_camel')
    xmls = [rel for d in dirs for rel in walk(d, ['.xml'])]
    if camel is None:
        camel = False
        for rel in [r for d in dirs for r in walk(d, ['.xml', '.yml', '.yaml', '.properties'])]:
            t = read(rel)
            if re.search(r'mapUnderscoreToCamelCase"\s+value="true"|map-underscore-to-camel-case\s*[:=]\s*true|mapUnderscoreToCamelCase\s*[:=]\s*true', t):
                camel = True
                break
    DF_CAMEL[s['id']] = camel
    for rel in dict.fromkeys(xmls):
        src = read(rel)
        head = re.search(r'<(mapper|sqlMap)\b([^>]*)>', src)
        if not head:
            continue
        ns = df_attr(head.group(2), 'namespace')
        clean = re.sub(r'<!--.*?-->', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), src, flags=re.S)
        frags = {df_attr(m.group(1), 'id'): m.group(2) for m in re.finditer(r'<sql\b([^>]*)>(.*?)</sql\s*>', clean, re.S)}
        rmaps = {}
        for m in re.finditer(r'<resultMap\b([^>]*)>(.*?)</resultMap\s*>', clean, re.S):
            rmaps[df_attr(m.group(1), 'id')] = {df_attr(x.group(1), 'column').upper(): df_attr(x.group(1), 'property') for x in re.finditer(r'<(?:id|result)\b([^>]*)/?>', m.group(2)) if df_attr(x.group(1), 'column')}
        file_info[rel] = dict(src=src, code=src, live=src, comments=[], strings=[], lines=Lines(src), units=[], blocks=[], lang='mybatis')
        lines = file_info[rel]['lines']
        for m in DF_STMT.finditer(clean):
            tag, attrs, body = m.group(1).lower(), m.group(2), m.group(3)
            sid = df_attr(attrs, 'id')
            if not sid:
                continue
            for _ in range(3):
                body = re.sub(r'<include\b[^>]*refid="([^"]+)"[^>]*/>', lambda x: frags.get(x.group(1).split('.')[-1], ' '), body)
            sql = df_mapper_sql(body)
            procs = df_procs(sql)
            if not procs and (tag == 'procedure' or df_attr(attrs, 'statementType').upper() == 'CALLABLE'):
                df_stats['dynamic_procs'] += 1            # 프로시저 이름을 실행할 때 붙인다
            if procs:
                tag = 'call'
            elif tag in ('statement', 'procedure'):
                w = re.match(r'\s*(\w+)', sql)
                tag = w.group(1).lower() if w and w.group(1).lower() in ('select', 'insert', 'update', 'delete') else 'select'
            tables, alias = df_tables(sql, tag)
            rmap = rmaps.get(df_attr(attrs, 'resultMap'), {})
            cols = df_columns(sql, tag, tables, alias, camel, rmap) if tag != 'call' or tables else []
            full = f'{ns}.{sid}' if ns else sid
            st = dict(id=full, short=sid, ns=ns, file=rel, pos=m.start(), line=lines.line(m.start()), tag=tag, sys=s['id'],
                      ptype=df_attr(attrs, 'parameterType', 'parameterClass').split('.')[-1], rtype=(df_attr(attrs, 'resultType', 'resultClass') or '').split('.')[-1],
                      tables=[], cols=cols, procs=procs, selfs=list(DF_SELF))
            seen_t = set()
            for t, op, p in tables:
                if (t.upper(), op) not in seen_t:
                    seen_t.add((t.upper(), op))
                    st['tables'].append([t, op])
            if full in DF_STATEMENTS:
                continue
            DF_STATEMENTS[full] = st
            DF_BY_ID[sid].append(full)
            df_stats['statements'] += 1


# ── 매퍼 인터페이스의 어노테이션 SQL (@Select("…")) ──
DF_ANN_SQL = {'Select': 'select', 'Insert': 'insert', 'Update': 'update', 'Delete': 'delete', 'SelectProvider': '', 'InsertProvider': '', 'UpdateProvider': '', 'DeleteProvider': ''}
df_ann_stmts = []           # (유닛, 멤버, 문장)
for i, u in enumerate(units):
    if not u['file'] or is_schema(u) or file_info[u['file']]['lang'] not in ('java', 'kotlin'):
        continue
    for mi, m in enumerate(u['members']):
        for an in m.get('anns', []):
            tag = DF_ANN_SQL.get(an['name'].split('.')[-1])
            if not tag or not an['pos']:
                continue
            sql = df_unquote_ids(df_strip_comments(' '.join(an['pos'])))
            procs = df_procs(sql)
            tag = 'call' if procs else tag
            tables, alias = df_tables(sql, tag)
            fi = file_info[u['file']]
            st = dict(id=f"{u['name']}.{m['n']}", short=m['n'], ns='', file=u['file'], pos=m['a'], line=fi['lines'].line(m['a']), tag=tag, sys=u['sys'],
                      ptype='', rtype='', tables=[], cols=df_columns(sql, tag, tables, alias, DF_CAMEL.get(u['sys'], False), {}) if tag != 'call' or tables else [], procs=procs, selfs=list(DF_SELF))
            for t, op, p in tables:
                if [t, op] not in st['tables']:
                    st['tables'].append([t, op])
            df_ann_stmts.append((i, mi, st))
            df_stats['annotation_sql'] += 1


# WITH T AS (… UNION ALL … FROM T): 재귀로 두되, 다른 문장이 T 를 테이블로 쓰면 실제 테이블이다
_all = list(DF_STATEMENTS.values()) + [st for _, _, st in df_ann_stmts]
_real = {(st['sys'], t.upper()) for st in _all for t, _ in st['tables']}
for st in _all:
    st['tables'] += [[n, 'r'] for n in dict.fromkeys(st.pop('selfs')) if (st['sys'], n) in _real and not any(t.upper() == n for t, _ in st['tables'])]


# ── 2) 문장 → 부르는 메서드 ──
def df_attach(i, mi, st, rule):
    """멤버에 문장을 붙인다: DB 접근(연결 단계가 테이블 유닛과 잇는다)과 컬럼 표."""
    m = units[i]['members'][mi]
    lst = m.setdefault('sql', [])
    if any(x['id'] == st['id'] for x in lst):
        return
    lst.append(st)
    for p in st.get('procs', ()):
        df_proc(i, mi, p, st['file'], st['pos'], rule)
    for t, op in st['tables']:
        tu = df_table_unit(st['sys'] if st['sys'] == units[i]['sys'] else units[i]['sys'], t, st['file'], st['pos'])
        db_access.append([i, mi, 'sql', t, op, rule])
        rule_hits[rule] += 1
    for col, field, how, t in st['cols']:
        if not col or not t:
            continue
        tu = df_table_unit(units[i]['sys'], t, st['file'], st['pos'])
        row = df_col_rows[tu].setdefault(col.upper(), [col, set(), set(), st['pos'], st['file']])
        if field:
            row[1].add(field)
        row[2].add(how)


# 매퍼 인터페이스: namespace 의 끝 이름과 같은 인터페이스. 같은 이름이 여럿이면 파일 경로가 namespace 와 맞는 것
df_iface = {}
for full, st in DF_STATEMENTS.items():
    if not st['ns']:
        continue
    key = (st['sys'], st['ns'])
    if key not in df_iface:
        name = st['ns'].split('.')[-1]
        cands = [t for t in by_name[NS[st['sys']]].get(name, []) if units[t]['file'] and not is_schema(units[t])]
        exact = [t for t in cands if st['ns'].replace('.', '/') in units[t]['file'].replace('\\', '/')]
        df_iface[key] = (exact or cands)[0] if len(exact or cands) == 1 else None
    t = df_iface[key]
    if t is None:
        continue
    for mi, m in enumerate(units[t]['members']):
        if m['n'].split('.')[-1] == st['short']:
            df_attach(t, mi, st, 'mybatis#mapper')
            df_stats['mapper_methods'] += 1
            break
for i, mi, st in df_ann_stmts:
    df_attach(i, mi, st, 'mybatis#annotation')

# 문자열 id 로 부르는 자리: 앞에 붙은 상수(NAMESPACE + "id")는 같은 파일의 문자열 상수로 푼다
df_consts = {}
df_missing_ns = {}          # 매퍼를 찾지 못한 이름공간 → 부르는 자리 수
for i, u in enumerate(units):
    if not DF_STATEMENTS or not u['file'] or is_schema(u) or file_info[u['file']]['lang'] not in ('java', 'kotlin'):
        continue
    fi = file_info[u['file']]
    if u['file'] not in df_consts:
        df_consts[u['file']] = {}
        for cm in re.finditer(r'\b([A-Za-z_]\w*)\s*(?::\s*String\s*)?=\s*"([\w.$\-]*)"', fi['live']):
            df_consts[u['file']].setdefault(cm.group(1), set()).add(cm.group(2))
    for sc in u.get('scalls', []):
        if not sc['chain'] or (sc['argi'] or 0) != 0 or sc['mi'] is None:
            continue
        last = sc['chain'].split('.')[-1]
        if not DF_SQL_CALL.search(last):
            continue
        lit = sc['lit']
        pre = re.search(r'([A-Za-z_][\w.]*)\s*\+\s*$', fi['code'][max(0, sc['q'] - 80):sc['q']])
        fulls = []
        if pre:
            vals = df_consts[u['file']].get(pre.group(1).split('.')[-1], set())
            fulls = [v + lit for v in vals if v + lit in DF_STATEMENTS]
        elif lit in DF_STATEMENTS:
            fulls = [lit]
        elif '.' not in lit and len(DF_BY_ID.get(lit, [])) == 1:
            fulls = DF_BY_ID[lit]
        if pre and not fulls and any(v.endswith('.') for v in df_consts[u['file']].get(pre.group(1).split('.')[-1], ())):
            df_stats['unmatched_sql_ids'] += 1           # 이름공간 상수 + id 꼴인데 그 매퍼 XML 이 분석 범위에 없다 (라이브러리 jar 안 등)
            ns_ = sorted(df_consts[u['file']][pre.group(1).split('.')[-1]])[0].rstrip('.')
            df_missing_ns[ns_] = df_missing_ns.get(ns_, 0) + 1
        for full in fulls[:1]:
            df_attach(i, sc['mi'], DF_STATEMENTS[full], 'mybatis#sql-id')
            sc['_used'] = 1
            df_stats['string_calls'] += 1

# 코드에 문자열로 적은 프로시저 호출: prepareCall("{call X(?)}") · execute("EXEC X") · withProcedureName("X") · @Procedure("X") · callproc("X")
DF_PROC_API = re.compile(r'(?:^|\.)(withProcedureName|createStoredProcedureQuery|callproc|callProcedure|execProcedure|executeProcedure)$')
DF_DB_API = re.compile(r'(?i)(?:query|execute|exec|prepare|call|sql|raw|statement|update)\w*$')
for i, u in enumerate(list(units)):
    if not u['file'] or is_schema(u) or file_info[u['file']]['lang'] in ('swift', 'objc', 'dart', 'mybatis'):
        continue
    fi = file_info[u['file']]
    for sc in u.get('scalls', []):
        lit, last = sc['lit'].strip(), (sc['chain'] or '').split('.')[-1]
        names = []
        if re.match(r'\{\s*(?:\?\s*=\s*)?call\b', lit, re.I):
            names = df_procs(df_unquote_ids(lit))
        elif re.match(r'(?:CALL|EXEC(?:UTE)?|BEGIN)\s', lit, re.I) and (DF_DB_API.search(last) or re.match(r'(?:CALL|EXEC(?:UTE)?|BEGIN)\b', lit) and re.search(r'[(@?_]', lit)):
            names = df_procs(df_unquote_ids(lit))
        elif DF_PROC_API.search(sc['chain'] or '') and re.fullmatch(r'[A-Za-z_][\w$.]*', lit) and (sc['argi'] or 0) == 0:
            names = [df_proc_name(lit)]
            pk = re.search(r'withCatalogName\s*\(\s*"(\w+)"', fi['live'][max(0, sc['q'] - 300):sc['end'] + 200])
            if pk and '.' not in names[0]:
                names = [pk.group(1) + '.' + names[0]]
        for n in names:
            df_proc(i, sc['mi'], n, u['file'], sc['q'], 'sql#procedure')
            sc['_used'] = 1
    for mi, m in enumerate(u['members']):
        for an in m.get('anns', []):
            if an['name'].split('.')[-1] == 'Procedure' and fi['lang'] in ('java', 'kotlin'):
                for n in (an['kw'].get('procedureName') or an['kw'].get('value') or an['pos'])[:1]:
                    df_proc(i, mi, df_proc_name(n), u['file'], m['a'], 'sql#procedure')

# 테이블 유닛의 멤버: SQL 에 나온 컬럼. 줄은 처음 나온 매퍼의 자리
for tu, cols in df_col_rows.items():
    for key, (name, fields, hows, pos, rel) in sorted(cols.items(), key=lambda kv: kv[1][3]):
        what = ' · '.join(x for x, c in (('쓰기', 'w'), ('읽기', 'r'), ('조건', 'k')) if c in hows)
        s_ = f"{name}  ↔ {', '.join(sorted(fields))}" if fields else name
        units[tu]['members'].append(dict(n=name, s=squeeze(f'{s_}  ({what})', 110), a=pos, b=pos, k='field', d=''))
for (sid, key), tu in df_table_units.items():
    if not units[tu]['members']:
        units[tu]['members'] = []


# ── 3) 요청 값: VO 필드, 서버가 받는 꼴, 앱이 채우는 필드 ──
DF_FIELD = re.compile(r'^[ \t]*((?:@[\w.]+(?:\([^()]*\))?\s*)*)(?:(?:private|protected|public)\s+)(?!static\b)(?:final\s+|transient\s+|volatile\s+)*([\w.<>\[\], ?]+?)\s+([A-Za-z_]\w*)\s*(=[^;]*)?;', re.M)
DF_KT_FIELD = re.compile(r'((?:@[\w.:]+(?:\([^()]*\))?\s*)*)\b(?:val|var)\s+([A-Za-z_]\w*)\s*:[^=,)\n]*(=\s*[^,)\n}]+)?')
df_fields_cache = {}
DF_PRIMITIVE = {'int', 'long', 'short', 'byte', 'float', 'double', 'boolean', 'char'}      # 채우지 않아도 0 · false 로 나간다


def df_type_unit(sys_id, name):
    cands = [t for t in by_name[NS[sys_id]].get(name.split('.')[-1], []) if units[t]['file'] and not is_schema(units[t])]
    same = [t for t in cands if units[t]['sys'] == sys_id]
    return (same or cands or [None])[0]


def df_has_value(init):
    return int(bool(init) and not re.fullmatch(r'=\s*null\s*', init.strip()))


def df_fields(t, depth=0):
    """VO 의 필드: [[이름, 보낼 때 이름(JSON), 필수 표시, 기본값 있음]]. 상위 클래스의 필드도 한 겹 더한다.
    기본값: 선언에 = 값이 있거나(null 은 빼고), 인자 없는 생성자가 채우는 필드."""
    if t in df_fields_cache:
        return df_fields_cache[t]
    df_fields_cache[t] = []
    u = units[t]
    fi = file_info[u['file']]
    a, b = u['ranges'][0]
    # 중첩 블록(메서드 본문·안쪽 클래스)은 지우고 타입 본문 바로 아래의 선언만 본다
    body = list(fi['code'][a:b + 1])
    depth_, start = 0, None
    for k, c in enumerate(body):
        if c == '{':
            depth_ += 1
            if depth_ == 2:
                start = k
        elif c == '}':
            if depth_ == 2 and start is not None:
                for x in range(start + 1, k):
                    if body[x] != '\n':
                        body[x] = ' '
            depth_ -= 1
    text = ''.join(body)
    src_text = fi['live'][a:b + 1]
    out = []
    if fi['lang'] == 'kotlin':
        for m in DF_KT_FIELD.finditer(text):
            anns = src_text[m.start(1):m.end(1)]
            key = re.search(r'(?:SerializedName|JsonProperty|SerialName|Json)\(\s*(?:name\s*=\s*|value\s*=\s*)?"([^"]+)"', anns)
            out.append([m.group(2), key.group(1) if key else m.group(2), 1 if re.search(r'@(NotNull|NotBlank|NotEmpty)\b', anns) else 0, df_has_value(m.group(3))])
    else:
        for m in DF_FIELD.finditer(text):
            anns = src_text[m.start(1):m.end(1)]
            if 'static' in m.group(0).split('=')[0].split():
                continue
            key = re.search(r'(?:SerializedName|JsonProperty|JsonAlias)\(\s*(?:value\s*=\s*)?"([^"]+)"', anns)
            out.append([m.group(3), key.group(1) if key else m.group(3), 1 if re.search(r'@(NotNull|NotBlank|NotEmpty)\b', anns) else 0,
                        int(df_has_value(m.group(4)) or m.group(2).strip() in DF_PRIMITIVE)])
        names = {f[0] for f in out}
        for mm in u['members']:           # 인자 없는 생성자가 채우는 필드
            if mm['n'] != u['name'] or df_param_text(u, mm)[0].strip():
                continue
            ctext = fi['code'][mm['a']:mm['b'] + 1]
            got = {x for x in re.findall(r'(?:\bthis\s*\.\s*|[;{]\s*)([a-z_]\w*)\s*=(?!=)', ctext)} | {x[:1].lower() + x[1:] for x in re.findall(r'\bset([A-Z]\w*)\s*\(', ctext)}
            for f in out:
                if f[0] in got & names:
                    f[3] = 1
    if depth < 2 and u.get('conforms'):
        base = df_type_unit(u['sys'], re.sub(r'<.*', '', u['conforms'][0]))
        if base is not None and base != t:
            have = {f[0] for f in out}
            out += [f for f in df_fields(base, depth + 1) if f[0] not in have]
    df_fields_cache[t] = out[:60]
    return df_fields_cache[t]


def df_param_text(u, m):
    """메서드 선언의 매개변수 부분(문자열은 살아 있고 주석은 지운 글)."""
    fi = file_info[u['file']]
    code = fi['code']
    k = code.find('(', m['a'], m['b'] + 1)
    while k >= 0:
        q = close_paren(code, k)
        head = code[m['a']:k]
        if re.search(r'\b' + re.escape(m['n'].split('.')[-1]) + r'\s*$', head):
            return fi['live'][k + 1:q], k + 1
        k = code.find('(', q + 1, m['b'] + 1)
    return '', 0


DF_SERVER_IN = re.compile(r'@(RequestBody|ModelAttribute|Valid|Validated)\b(?:\([^()]*\))?\s*(?:@\w+(?:\([^()]*\))?\s*)*(?:final\s+)?([A-Z][\w.]*)(?:<[^<>]*>)?\s+([a-z_]\w*)')
DF_SERVER_PARAM = re.compile(r'@RequestParam\b(?:\(\s*(?:(?:value|name)\s*=\s*)?"([^"]+)"[^()]*\))?\s*(?:final\s+)?[\w.<>\[\]]+\s+(\w+)')
DF_CLIENT_BODY = re.compile(r'@Body\b\s*(?:final\s+)?([A-Z][\w.]*)(?:<[^<>]*>)?\s+\w+|@Body\s+\w+\s*:\s*([A-Z][\w.]*)')
DF_CLIENT_QUERY = re.compile(r'@(Query|Field|Path)\(\s*(?:value\s*=\s*)?"([^"]+)"')
df_body_types = set()       # 이 묶음에서 요청 VO 로 쓰이는 타입 이름

for i, u in enumerate(units):
    if not u['file'] or is_schema(u) or file_info[u['file']]['lang'] not in ('java', 'kotlin'):
        continue
    for mi, m in enumerate(u['members']):
        anns = {an['name'].split('.')[-1] for an in m.get('anns', [])}
        params, _ = df_param_text(u, m) if (m.get('route') or anns & {'GET', 'POST', 'PUT', 'DELETE', 'PATCH'}) else ('', 0)
        if not params:
            continue
        if m.get('route'):
            body = None
            for pm in DF_SERVER_IN.finditer(params):
                how = 'body' if pm.group(1) == 'RequestBody' or 'RequestBody' in params[max(0, pm.start() - 40):pm.end()] else 'model'
                t = df_type_unit(u['sys'], pm.group(2))
                if t is not None and pm.group(2).split('.')[-1] not in ('String', 'Integer', 'Long', 'Map', 'List', 'HttpServletRequest'):
                    fs = df_fields(t)
                    valid = bool(re.search(r'@(Valid|Validated)\b', params[max(0, pm.start() - 60):pm.end()]))
                    body = dict(t=pm.group(2).split('.')[-1], how=how, var=pm.group(3), f=[f[1] for f in fs], names={f[0]: f[1] for f in fs},
                                req=[[f[1], '@' + 'NotNull', 0] for f in fs if f[2] and valid])
                    df_body_types.add(body['t'])
                    break
            if not body and anns & {'POST', 'PUT', 'PATCH', 'DELETE', 'Consumes'}:      # JAX-RS: 어노테이션 없는 매개변수 하나가 본문이다
                for part in df_split_top(params):
                    pm = re.fullmatch(r'(?:final\s+)?([A-Z][\w.]*)(?:<[^<>]*>)?\s+([a-z_]\w*)', part.strip())
                    t = df_type_unit(u['sys'], pm.group(1)) if pm and pm.group(1).split('.')[-1] not in ('String', 'Integer', 'Long', 'Map', 'List') else None
                    if t is not None and df_fields(t):
                        fs = df_fields(t)
                        body = dict(t=pm.group(1).split('.')[-1], how='body', var=pm.group(2), f=[f[1] for f in fs], names={f[0]: f[1] for f in fs}, req=[])
                        df_body_types.add(body['t'])
                        break
            qs = [pm.group(1) or pm.group(2) for pm in DF_SERVER_PARAM.finditer(params)] + re.findall(r'@(?:QueryParam|FormParam)\(\s*"([^"]+)"', params)
            if not body and qs:
                body = dict(t='', how='param', var='', f=qs, names={q: q for q in qs}, req=[])
            if body:
                m['_body'] = body
        else:
            bm = DF_CLIENT_BODY.search(params)
            if bm:
                name = (bm.group(1) or bm.group(2)).split('.')[-1]
                t = df_type_unit(u['sys'], name)
                if t is not None:
                    m['body'] = dict(t=name, how='body', f=[f[1] for f in df_fields(t)], names={f[0]: f[1] for f in df_fields(t)})
                    df_body_types.add(name)
            else:
                qs = [q for k, q in DF_CLIENT_QUERY.findall(params) if k != 'Path']
                if qs:
                    m['body'] = dict(t='', how='query', f=qs, names={})

# 앱 쪽 · Objective-C: [m POST:url parameters:@{@"a": x} …] 처럼 호출하는 메서드가 사전을 만들어 곧바로 보낸다(rules.py 의 objc-message 가 읽어 둔 _oc_send).
# 호출 선언과 값을 채우는 자리가 한 메서드라, 키를 다 알면(own) 연결 단계가 이 메서드 자신에 '400 가능'을 붙인다.
# 한 메서드가 여러 번 보내면 키를 합치고 '다 안다'고 하지 않는다(어느 호출이 어느 API 인지 이 단계에서는 가리지 않는다).
for i, u in enumerate(units):
    for m in u['members']:
        sends = m.pop('_oc_send', None)
        if not sends or any(x['keys'] is None for x in sends):
            continue
        keys = list(dict.fromkeys(k for x in sends for k in x['keys']))
        qs = list(dict.fromkeys(k for x in sends for k in x.get('q', [])))
        same = all(x['keys'] == sends[0]['keys'] and x.get('q') == sends[0].get('q') and x['method'] == sends[0]['method'] for x in sends)
        how = 'body' if sends[0]['method'] in ('POST', 'PUT', 'PATCH') else 'query'
        m['body'] = dict(t='', how=how, f=keys, names={}, own=int(same and all(x['exact'] for x in sends)), **({'q': qs} if qs else {}))
        if not same:            # 여러 번 보낸다: 연결 단계가 API 의 HTTP 메서드로 그 사전을 골라 쓴다.
            per = {}            # 같은 HTTP 메서드로 서로 다른 사전을 보내면 그 메서드의 키를 합쳐 보이고 400 가능은 따지지 않는다(own 0)
            for x in sends:
                per.setdefault(x['method'], []).append(x)
            m['body']['per'] = {}
            for k, v in per.items():
                one = all(y['keys'] == v[0]['keys'] and y.get('q') == v[0].get('q') for y in v)
                e = dict(f=list(dict.fromkeys(f for y in v for f in y['keys'])), how='body' if k in ('POST', 'PUT', 'PATCH') else 'query', own=int(one and all(y['exact'] for y in v)))
                q = list(dict.fromkeys(f for y in v for f in y.get('q', [])))
                if q:
                    e['q'] = q
                m['body']['per'][k] = e
        df_stats['objc_params'] += 1

# 앱 쪽: new VO() 를 만들고 setX(…) 로 채운 자리
DF_NEW = re.compile(r'\b([A-Za-z_]\w*)\s*=\s*new\s+([A-Z]\w*)\s*\(\s*\)|\bva[lr]\s+([A-Za-z_]\w*)\s*(?::\s*\w+\s*)?=\s*([A-Z]\w*)\s*\(\s*\)')
for i, u in enumerate(units):
    if not df_body_types or not u['file'] or is_schema(u) or file_info[u['file']]['lang'] not in ('java', 'kotlin'):
        continue
    fi = file_info[u['file']]
    for mi, m in enumerate(u['members']):
        text = fi['code'][m['a']:m['b'] + 1]
        sets = {}
        for nm in DF_NEW.finditer(text):
            var, typ = (nm.group(1), nm.group(2)) if nm.group(1) else (nm.group(3), nm.group(4))
            if typ not in df_body_types:
                continue
            t = df_type_unit(u['sys'], typ)
            names = {f[0]: f[1] for f in df_fields(t)} if t is not None else {}
            got = sets.setdefault(typ, [f[1] for f in (df_fields(t) if t is not None else []) if f[3]])     # 기본값 · 생성자가 채운 필드는 채운 것이다
            for sm in re.finditer(r'\b' + re.escape(var) + r'\s*\.\s*(?:set([A-Z]\w*)\s*\(|([a-z_]\w*)\s*=(?!=))', text):
                f = sm.group(1)[:1].lower() + sm.group(1)[1:] if sm.group(1) else sm.group(2)
                key = names.get(f, f)
                if key not in got:
                    got.append(key)
        if sets:
            m['sets'] = [[t, f] for t, f in sets.items()]


# "선언만 있고 채우는 곳이 없는 필드"는 VO 를 만들고 채우는 자리를 모두 읽었을 때만 말할 수 있다. 아래를 하나라도 벗어나면 판단하지 않고 선언대로 보인다:
#   · 그 타입이 나오는 곳은 import, 자기 자신, 호출 선언의 @Body, 그리고 new VO() 로 만들어 곧바로 채우고 보내는 메서드뿐이다
#   · 그 메서드 안에서 변수는 r.setX(…); · r.x = … · r.getX() · null 과 견주기 · 호출 선언에 넘기기로만 쓰인다 (사슬 · 블록 · 위임 · 다른 변수에 옮기기는 모른다)
#   · VO 와 상위 클래스에서 필드에 값을 넣는 자리는 선언 · 생성자 · 제 필드만 채우는 setX 뿐이다 (df_plain_vo)
def df_plain_vo(t):
    """이 VO(와 상위 클래스)의 필드는 setX 와 기본값으로만 채워지는가. 모르는 꼴이 하나라도 있으면 아니라고 본다:
    필드에 값을 넣는 자리는 선언, 생성자, 자기 필드 하나만 넣는 setX 뿐이고, 클래스 안에서 setX 를 부르거나 자기 자신을 남에게 넘기지 않으며, 생성자와 setX 는 자기 메서드를 부르지 않고, 게터는 필드를 그대로 돌려준다."""
    fields = {f[0] for x in [t] + ancestors_of(t) for f in df_fields(x)}
    if not fields:
        return False
    one = '(?:' + '|'.join(map(re.escape, sorted(fields, key=len, reverse=True))) + r')\b'
    put = re.compile(r'(?<!\w)(' + one + r')\s*(?:\[[^\]]*\]\s*)?(?:(?:[-+*/%&|^]|<<|>>>?|\?\?)?=(?!=)|\+\+|--)|(?:\+\+|--)\s*(?:this\s*\.\s*)?(' + one + ')')
    for x in [t] + ancestors_of(t):
        u, fi = units[x], file_info[units[x]['file']]
        code = fi['code']
        room = []            # room: 필드에 값을 넣어도 되는 자리 (시작, 끝, 넣어도 되는 필드 | None = 아무거나)
        for m in u['members']:
            n, body = m['n'].split('.')[-1], code[m['a']:m['b'] + 1]
            ctor = m['n'] == u['name'] or n in (u['name'].split('+')[0], 'constructor')
            if m.get('k') == 'field' or '(' not in body:
                continue
            args = df_param_text(u, m)
            k = close_paren(code, args[1] - 1) + 1 if args[1] else m['a']
            inner = code[k:m['b'] + 1]
            f = n[3:4].lower() + n[4:] if re.match(r'set[A-Z]', n) else ''
            if ctor or f:
                room.append((m['a'], m['b'], None if ctor else {f} if f in fields else fields))
                # 생성자 · setter 가 부르는 자기 메서드는 무엇을 채우는지 모른다(물려받은 것까지). 인자 없는 super() 는 상위 클래스를 따로 본다
                if any(c.group(1) not in ('if', 'for', 'while', 'switch', 'catch', 'synchronized', 'return', 'when') and not (c.group(1) == 'super' and re.match(r'\s*\)', inner[c.end():]))
                       for c in re.finditer(r'(?<![\w.])(?<!\bnew )(?:(?:this|super)\s*\.\s*)?([A-Za-z_]\w*)\s*\(', inner)):
                    return False
            g = re.fullmatch(r'(?:get|is)([A-Z]\w*)', n)
            if g and g.group(1)[:1].lower() + g.group(1)[1:] in fields and not args[0].strip() and not re.fullmatch(r'[^{=]*(?:\{\s*return\s+|=\s*)(?:this\s*\.\s*)?[a-z_]\w*\s*;?\s*\}?\s*', inner):
                return False
        for a, b in u['ranges']:
            text = code[a:b + 1]
            if re.search(r'(?<![\w])(?<!void )set[A-Z]\w*\s*\((?![^()]*\)\s*(?:throws\s+[\w., ]+)?[{:])', text) or re.search(r'[(,]\s*this\s*[,)]', text) or re.search(r'\b(?:this|super)\s*\(\s*[^)\s]', text):
                return False
            if fi['lang'] == 'kotlin' and re.search(r'(?m)(?:^|;)\s*(?:(?:private|protected|internal)\s+)?[gs]et\s*\(|\bby\s+[a-z]\w*', text):
                return False                            # 프로퍼티의 get() · set(v) · 위임
            depth, prev, at = 0, '', []                 # at: 글자마다의 중괄호 깊이
            for k, c in enumerate(text):
                if c == '{':
                    if depth == 1 and (prev in ';{}' or re.search(r'\b(?:static|init)\s*$', text[max(0, k - 10):k])):
                        return False                    # 초기화 블록
                    depth += 1
                elif c == '}':
                    depth -= 1
                if not c.isspace():
                    prev = c
                at.append(depth)
            for p in put.finditer(text):
                f, k = p.group(1) or p.group(2), a + p.start()
                if at[p.start()] < 2 and not any(lo <= k <= hi for lo, hi, _ in room):
                    continue                            # 선언의 기본값
                if not any(lo <= k <= hi and (ok is None or f in ok) for lo, hi, ok in room):
                    return False
    return True


def df_plain_use(text, typ, names, senders):
    """메서드 본문 하나가 typ 을 만들고 채우고 보내는 것뿐인가. names 는 그 VO 의 필드, senders 는 typ 을 @Body 로 받는 호출 선언의 이름들."""
    made = 0
    for nm in DF_NEW.finditer(text):
        var, got = (nm.group(1), nm.group(2)) if nm.group(1) else (nm.group(3), nm.group(4))
        if got != typ:
            continue
        made += 1
        tail = re.match(r'\s*', text[nm.end():]).group(0)
        nxt = text[nm.end() + len(tail):nm.end() + len(tail) + 1]
        if nxt != ';' and ('\n' not in tail or nxt in '.?{'):
            return False
        decl = re.search(r'\b' + typ + r'\s+' + var + r'\s*[;=]|\bva[lr]\s+' + var + r'\b', text)
        if not decl:                                    # 멤버 변수: 다른 메서드가 채울 수 있다
            return False
        for vm in re.finditer(r'(?<![\w.])' + var + r'\b', text):
            at, rest, before = vm.start(), text[vm.end():], text[:vm.start()]
            if nm.start() <= at < nm.end() or decl.start() <= at < decl.end():
                continue
            sm = re.match(r'\s*\.\s*(set|get|is)([A-Z]\w*)\s*\(', rest)
            if sm:
                f = sm.group(2)[:1].lower() + sm.group(2)[1:]
                q = close_paren(text, vm.end() + sm.end() - 1)
                if sm.group(1) != 'set' or (f in names and not re.match(r'\s*[.?]', text[q + 1:])):
                    continue
                return False
            if re.match(r'\s*\.\s*[a-z_]\w*\s*(?:=(?!=)|[;,)+]|[=!]=)', rest) or re.match(r'\s*[!=]=\s*null\b', rest) or re.search(r'\bnull\s*[!=]=\s*$', before):
                continue
            p = df_paren_owner(text, at)
            fn = re.search(r'([A-Za-z_]\w*)\s*$', text[max(0, p - 80):p]) if p >= 0 else None
            if fn and fn.group(1) in senders and re.match(r'\s*[,)]', rest):
                continue
            return False
    # 변수에 담지 않고 만든 것(send(new VO(…)) · VO.builder())이 섞여 있으면 모른다. 선언의 타입 이름은 뺀다
    return made > 0 and made == len(re.findall(r'\b' + typ + r'\s*(?=[(.]|::|<)', text))


def df_sure_types():
    senders, where = defaultdict(set), defaultdict(set)
    for i, u in enumerate(units):
        for mi, m in enumerate(u['members']):
            if m.get('body') and m['body']['how'] == 'body' and m['body']['t']:
                senders[m['body']['t']].add(m['n'].split('.')[-1])
                where[m['body']['t']].add((i, mi))
    if not senders:
        return
    rx, spots = re.compile(r'\b(' + '|'.join(map(re.escape, senders)) + r')\b'), defaultdict(set)
    bad, plain = set(), {}
    owners = defaultdict(list)
    for i, u in enumerate(units):
        if u['file'] and file_info[u['file']]['lang'] in ('java', 'kotlin'):
            owners[u['file']].append(i)
    for rel, idx in owners.items():
        code = file_info[rel]['code']
        for m in rx.finditer(code):
            typ, at = m.group(1), m.start()
            if typ in bad or re.search(r'(?:^|\n)[ \t]*import\b[^\n]*$', code[max(0, at - 200):at]):
                continue
            here = [i for i in idx if any(a <= at <= b for a, b in units[i]['ranges'])]
            if any(units[i]['name'].split('+')[0] == typ for i in here):
                continue
            spot = next(((i, mi) for i in here for mi in [member_at(units[i], at)] if mi is not None), None)
            if spot is None or (spot not in where[typ] and not any(t == typ for t, _ in units[spot[0]]['members'][spot[1]].get('sets', []))):
                bad.add(typ)                            # 멤버 변수, 매개변수로 받는 메서드, 돌려주는 메서드 …
            elif spot not in where[typ]:
                spots[typ].add(spot)
    for typ in senders:
        found = {df_type_unit(units[i]['sys'], typ) for i, _ in where[typ]}
        t = next(iter(found)) if len(found) == 1 else None
        if typ in bad or t is None or not df_plain_vo(t):
            continue
        names = {f[0] for f in df_fields(t)}
        if all(df_plain_use(file_info[units[i]['file']]['code'][units[i]['members'][mi]['a']:units[i]['members'][mi]['b'] + 1], typ, names, senders[typ]) for i, mi in spots[typ]):
            for i, mi in where[typ]:
                units[i]['members'][mi]['body']['sure'] = 1


df_sure_types()

# 서버 쪽: 요청을 받은 메서드에서 부르는 메서드들을 따라가며 필수 검사, 옮겨 담기, SQL 을 모은다
def fi_src(fi, mm):
    """메서드 본문(문자열 리터럴이 살아 있고 주석은 지운 글)."""
    return fi['live'][mm['a']:mm['b'] + 1]


def df_getter_calls(text):
    """vo.getX() 가 놓인 자리와 그것을 인자로 받는 가장 안쪽 호출 이름: [(필드, 호출 이름|'', 위치)]."""
    out = []
    for gm in re.finditer(r'\b([a-z_]\w*)\s*\.\s*get([A-Z]\w*)\s*\(\s*\)', text):
        f = gm.group(2)[:1].lower() + gm.group(2)[1:]
        p = df_paren_owner(text, gm.start())
        callee = ''
        if p >= 0:
            cm = re.search(r'([A-Za-z_]\w*)\s*$', text[max(0, p - 60):p])
            if cm and cm.group(1) not in ('if', 'while', 'for', 'switch', 'return'):
                callee = cm.group(1)
        out.append((gm.group(1), f, callee, gm.start()))
    return out


def df_vars(u, mm, typ, extra=()):
    """이 메서드 안에서 요청 VO(타입 typ)를 가리키는 변수 이름: 그 타입의 매개변수와 지역 변수."""
    out = set(extra)
    if not typ or not u['file']:
        return out
    fi = file_info[u['file']]
    params, _ = df_param_text(u, mm)
    pat = r'\b' + re.escape(typ) + r'(?:<[^<>]*>)?\s+([a-z_]\w*)\b'
    out |= set(re.findall(pat, params))
    body = fi['code'][mm['a']:mm['b'] + 1]
    out |= set(re.findall(pat + r'\s*=', body))
    for _ in range(3):          # 다른 이름으로 받아 둔 것: var f = form; · final Type f = form; · val f = form (Kotlin)
        more = {a for a, b in re.findall(r'\b(?:(?:final\s+)?var|val|' + re.escape(typ) + r')\s+([a-z_]\w*)\s*(?::\s*[\w.<>?]+\s*)?=\s*([a-z_]\w*)\s*[;\n]', body) if b in out}
        if more <= out:
            break
        out |= more
    return out


df_impls = defaultdict(list)        # 인터페이스 이름 → 그것을 구현한 유닛 (서비스 인터페이스 → …Impl 로 따라간다)
for i, u in enumerate(units):
    for c in u.get('conforms') or []:
        df_impls[(NS[u['sys']], re.sub(r'<.*', '', c).split('.')[-1])].append(i)
for i, u in enumerate(units):
    for mi, m in enumerate(u['members']):
        body = m.pop('_body', None)
        if not body:
            continue
        fi = file_info[u['file']]
        # moved: 요청 VO 자신 안에서 옮겨 담은 것(vo.setB(vo.getA())). 요청 객체가 그대로 SQL 로 가므로 어디서든 쓴다.
        # 다른 객체(맵 · 다른 VO)에 옮긴 것은 그 메서드 안에서 그 객체를 SQL 에 넘길 때만 쓴다(ctx).
        req, flow, moved, filled, seen, todo = list(body['req']), [], {}, set(), set(), [(i, mi, 0, 'req', 0)]
        fields = set(body['f']) | set(body['names'])
        to_key = lambda f: body['names'].get(f, f)
        low = lambda x: x[:1].lower() + x[1:]
        while todo:
            t, tm, d, ctx, maybe = todo.pop(0)            # maybe: 구현 후보 가운데 하나로 들어왔다. 거기서 읽은 것은 추정이다
            if (t, tm, str(ctx)) in seen or d > 4:
                continue
            seen.add((t, tm, str(ctx)))
            mm = units[t]['members'][tm]
            tf = file_info[units[t]['file']] if units[t]['file'] else None
            vs = df_vars(units[t], mm, body['t'], [body['var']] if (t, tm) == (i, mi) and body.get('var') else [])
            local, args, own = defaultdict(dict), {}, {}
            if tf and not is_schema(units[t]):
                text = tf['code'][mm['a']:mm['b'] + 1]
                src = fi_src(tf, mm)
                calls = {units[c]['members'][cm_]['n'].split('.')[-1]: (c, cm_) for c, cm_ in mm.get('c', [])}
                for var, f, callee, pos in df_getter_calls(text):
                    if f not in fields or not callee or var not in vs:          # 다른 객체의 같은 이름 getter 는 요청 값이 아니다
                        continue
                    tgt = calls.get(callee)
                    if tgt and not maybe and list(tgt) not in mm.get('_cand', ()) and DF_REQ_FAIL(units[tgt[0]]['members'][tgt[1]].get('st')):
                        if not any(r[0] == to_key(f) for r in req):
                            req.append([to_key(f), callee, tf['lines'].line(mm['a'] + pos)])
                for cm in re.finditer(r'\bif\s*\(([^{};]*?)\)\s*\{?\s*throw\b', text):
                    if maybe or not DF_REQ_FAIL(mm.get('st')):
                        continue
                    for var, f, callee, pos in df_getter_calls(cm.group(1)):
                        if f in fields and var in vs and re.search(r'==\s*null|isEmpty|isBlank|hasText|null\s*==', cm.group(1)) and not any(r[0] == to_key(f) for r in req):
                            req.append([to_key(f), mm['n'].split('.')[-1], tf['lines'].line(mm['a'] + cm.start())])
                for sm in re.finditer(r'\b([a-z_]\w*)\s*\.\s*set([A-Z]\w*)\s*\(\s*(?:([a-z_]\w*)\s*\.\s*get([A-Z]\w*)\s*\(\s*\))?', text):
                    dst = low(sm.group(2))
                    if sm.group(4) and sm.group(3) in vs and re.match(r'\s*\)', text[sm.end():]) and low(sm.group(4)) in fields:
                        if sm.group(1) in vs:
                            moved.setdefault(dst, low(sm.group(4)))     # 요청 VO 안에서 옮겨 담았다
                        else:
                            local[sm.group(1)].setdefault(dst, low(sm.group(4)))     # 다른 객체에 옮겨 담았다: 이 객체를 넘기는 SQL 에서만
                    elif sm.group(1) in vs and dst in fields:
                        filled.add(dst)
                for pm in re.finditer(r'\b([a-z_]\w*)\s*\.\s*put\s*\(\s*"(\w+)"\s*,\s*([a-z_]\w*)\s*\.\s*get([A-Z]\w*)\s*\(\s*\)\s*\)', src):
                    if pm.group(3) in vs and low(pm.group(4)) in fields:
                        local[pm.group(1)].setdefault(pm.group(2), low(pm.group(4)))   # 맵에 담아 SQL 로 넘긴다
                for am in re.finditer(r'\b([A-Za-z_]\w*)\s*\(([^()]*)\)', text):          # 부르는 메서드마다 넘긴 변수
                    args.setdefault(am.group(1), set()).update(x.strip() for x in am.group(2).split(',') if re.fullmatch(r'\s*[a-z_]\w*\s*', x))
                for st in mm.get('sql', []):         # 문자열 id 로 부른 SQL: 그 호출들에 넘긴 변수 (같은 id 를 여러 번 부르면 모두)
                    got = re.findall(r'"' + re.escape(st['short']) + r'"\s*,\s*([a-z_]\w*)', src) + re.findall(re.escape(st['id']) + r'"\s*,\s*([a-z_]\w*)', src)
                    if got:
                        own[st['id']] = got

            def ctx_of(names):
                names = set(names or ())
                if names & vs:
                    return 'req'
                for v in sorted(names):
                    if v in local:
                        return dict(local[v])
                return 'none' if names else None       # 'none': 요청과 상관없는 것을 넘겼다 · None: 무엇을 넘겼는지 모른다
            for st in mm.get('sql', []):
                c_ = ctx_of(own[st['id']]) if st['id'] in own else ctx
                other = bool(body['t'] and st['ptype'] and st['ptype'].lower() != body['t'].lower())     # 받는 VO 와 다른 꼴(맵 · 다른 VO · 별칭)
                for col, field, how, tab in st['cols']:
                    if how not in ('w', 'k'):
                        continue
                    if isinstance(c_, dict):           # 맵 · 다른 VO: 그 객체에 옮겨 담은 것만
                        if field in c_:
                            flow.append([to_key(c_[field]), tab, col, how, field if c_[field] != field else '', st['short'], maybe])
                        continue
                    if c_ == 'none':
                        continue
                    src_f = moved.get(field, field)
                    if src_f in fields:
                        guess = int(maybe or c_ != 'req' and other and field not in moved)       # 무엇을 넘겼는지 모르고, 이름만 같다
                        flow.append([to_key(src_f), tab, col, how, field if src_f != field else '', st['short'], guess])
            for c, cm_ in mm.get('c', []):
                if (c, cm_) not in mm.get('_via', ()):        # 구현으로 이은 인터페이스 호출은 그 구현만 따라간다
                    todo.append((c, cm_, d + 1, ctx_of(args.get(units[c]['members'][cm_]['n'].split('.')[-1])) if tf and not is_schema(units[t]) else None, int(maybe or [c, cm_] in mm.get('_cand', []))))
            if units[t].get('decl') == 'interface' and not mm.get('sql'):
                for x in df_impls.get((NS[units[t]['sys']], units[t]['name']), []):
                    for xm, mem in enumerate(units[x]['members']):
                        if mem['n'] == mm['n']:
                            todo.append((x, xm, d + 1, ctx, int(maybe or len(df_impls[(NS[units[t]['sys']], units[t]['name'])]) > 1)))
        seen_f, rows = set(), []
        for r in sorted(flow, key=lambda r: r[6]):          # 같은 칸이면 확실한 것을 남긴다
            if tuple(r[:4]) not in seen_f:
                seen_f.add(tuple(r[:4]))
                rows.append(r)
        m['flow'] = dict(t=body['t'], how=body['how'], f=body['f'], req=req[:20], cols=rows[:60],
                         srv=sorted(to_key(f) for f in filled - set(moved) if f in fields)[:20])
        df_stats['request_flows'] += 1
for u in units:
    for m in u['members']:
        m.pop('_body', None)

"""분석 엔진 · 인터페이스에서 구현으로. 코드는 인터페이스(프로토콜 · 추상 클래스)를 부르고, 실제로 도는 것은 그것을 구현한 클래스다.

호출 목록(m['c'])에 구현의 메서드를 더한다. 인터페이스로 가는 호출은 그대로 둔다. 구현이 여럿이면 무엇을 주입하는지로 가른다:
  꺼내는 글      getBean("이름") · getBean(타입.class) · getBean<T>()
  만드는 글      r = new Impl(…) · r: T = Impl() · 부르는 곳의 Owner(r: Impl())
  주입 이름      @Qualifier · @Named · @Resource(name) · 직접 만든 한정자 어노테이션 · XML 의 <property name ref>
  기본으로 쓸 것  @Primary · primary="true"
  묶는 선언      @Binds · bind(T).to(Impl) · single<T> { Impl() }
  필드 이름      스프링은 이름이 같은 빈을 고른다
빈 이름은 @Service("이름") · @Bean 메서드 · XML 의 <bean id class> 에서 읽고, 적지 않았으면 클래스 이름의 첫 글자를 소문자로 한 것이다.
그래도 여럿이면 고르지 않고 모두 후보(m['_cand'])로 적는다. 화면은 '후보'로 보이고, 데이터 흐름은 추정으로 표시한다."""
IM_LANGS = {'java', 'kotlin', 'swift'}
IM_BEAN_ANN = {'Service', 'Component', 'Repository', 'Controller', 'RestController', 'Configuration', 'Named', 'Singleton', 'ManagedBean', 'Stateless', 'Mapper'}
IM_PLAIN_ANN = IM_BEAN_ANN | {'Autowired', 'Inject', 'Resource', 'Qualifier', 'Primary', 'Lazy', 'Override', 'Transactional', 'Slf4j', 'Data', 'Getter', 'Setter', 'RequiredArgsConstructor', 'AllArgsConstructor',
                              'NoArgsConstructor', 'Value', 'SuppressWarnings', 'Scope', 'Profile', 'Order', 'Validated', 'Valid', 'NonNull', 'NotNull', 'Nullable', 'Deprecated', 'Builder', 'Published', 'State', 'MockBean', 'Mock', 'Mocked'}
IM_MAX = 8
im_stats = Counter()
_IM_SITE = re.compile(r'(?:([A-Za-z_]\w*)\s*(?:\(\s*\))?\s*[?!]{0,2}\s*\.\s*)?([A-Za-z_]\w*)\s*(?:<[^<>()]{0,60}>\s*)?\(')
_IM_GETBEAN = re.compile(r'\bgetBean\s*(?:<\s*([\w.]+)[^>()]*>\s*)?\(')


def im_bodyless(t, tm):
    m, fi = units[t]['members'][tm], file_info[units[t]['file']]
    text = fi['code'][m['a']:m['b'] + 1]
    return '{' not in text and not re.search(r'\)[^={]*=(?!=)', text)


_im_abs = {}


def im_open_type(t):
    """구현을 따로 두는 타입인가: 인터페이스 · 프로토콜 · 추상 클래스."""
    if t not in _im_abs:
        u = units[t]
        fi = file_info.get(u['file'])
        _im_abs[t] = bool(fi) and fi['lang'] in IM_LANGS and (u.get('decl') in ('interface', 'protocol') or bool(re.search(r'\b(?:abstract|sealed)\s+(?:\w+\s+)*class\b|\binterface\b', fi['code'][u['ranges'][0][0]:u['ranges'][0][0] + 400].split('{')[0])))
    return _im_abs[t]


im_impls = defaultdict(list)          # 인터페이스 유닛 → 그것을 구현한(직접이든 거쳐서든) 유닛
for i, u in enumerate(units):
    if u['file'] and file_info[u['file']]['lang'] in IM_LANGS and u['conforms'] and not u.get('ext_of') and not im_open_type(i):
        for t in ancestors_of(i):
            if im_open_type(t):
                im_impls[t].append(i)


def im_sig(t, tm):
    """매개변수의 타입 이름들."""
    m, fi = units[t]['members'][tm], file_info[units[t]['file']]
    name = m['n'].split('.')[-1]
    pm = re.search(r'\b' + re.escape(name) + r'\s*(?:<[^>(]*>)?\s*\(', fi['code'][m['a']:m['b'] + 1])
    if not pm:
        return []
    p = m['a'] + pm.end() - 1
    q = tr_close(fi['code'], p, m['b'] + 1)
    out = []
    for x, y in tr_split(tr_doc(units[t]['file']), p + 1, q if q > 0 else p + 1):
        text = re.sub(r'@\w+(?:\s*\([^()]*\))?', ' ', fi['code'][x:y]).split('=')[0]
        text = text.split(':', 1)[1] if ':' in text and fi['lang'] != 'java' else re.sub(r'\bfinal\b', ' ', text).strip().rsplit(None, 1)[0] if fi['lang'] == 'java' and ' ' in text.strip() else text
        out.append(re.sub(r'<.*|[?!\s]|\.\.\.', '', text).split('.')[-1])
    return out


def im_overload(t, name, nargs, types=()):
    """t(와 그 조상)의 name 가운데 인자에 맞는 것들."""
    for x in [t] + ancestors_of(t):
        rows = [(x, tm) for tm in member_names[x].get(name, [])]
        if rows:
            if nargs is not None and len(rows) > 1:
                rows = [r for r in rows if len(im_sig(*r)) == nargs] or rows
                if len(rows) > 1 and any(types):
                    rows = [r for r in rows if all(not a or a == b for a, b in zip(types, im_sig(*r)))] or rows
            return rows
    return []


def im_member(x, sig, name):
    """구현 x 에서 그 메서드. 자기에게 없으면(추상 클래스가 대신 구현한 것) 조상의 본문 있는 것."""
    for y in list(dict.fromkeys([x] + family_of(x))) + ancestors_of(x):
        rows = [tm for tm in member_names[y].get(name, []) if not im_bodyless(y, tm)]
        rows = [tm for tm in rows if len(im_sig(y, tm)) == len(sig)] or ([] if len(rows) > 1 else rows)
        if len(rows) > 1:
            rows = [tm for tm in rows if im_sig(y, tm) == sig] or rows
        if rows:
            return (y, rows[0]) if not (im_open_type(y) and units[y].get('decl') == 'interface') else None
    return None


# ── 빈 이름 ──
def im_default_name(n):
    return n if n[:2].isupper() and len(n) > 1 else n[:1].lower() + n[1:]


def im_text(d, a, b, rel):
    """글이나 상수 → 글 하나. 모르면 None."""
    v = tr_eval(d, a, b, TrCtx(rel, a))
    return tr_text(v[0]) if len(v) == 1 and UNK not in tr_text(v[0]) and tr_text(v[0]) else None


im_beans, im_primary, im_bound, im_props = defaultdict(lambda: defaultdict(list)), set(), defaultdict(set), defaultdict(dict)
_im_ready = set()


def im_load(ns):
    """이 이름공간의 빈 이름 · 기본 빈 · 묶는 선언 · XML 빈. 필요할 때 한 번만 읽는다."""
    if ns in _im_ready:
        return
    _im_ready.add(ns)
    B = im_beans[ns]
    named = lambda n: [t for t in by_name[ns].get(n.split('.')[-1], []) if units[t]['file']]
    for i, u in enumerate(units):
        if not u['file'] or NS[u['sys']] != ns or file_info[u['file']]['lang'] not in IM_LANGS:
            continue
        anns = u.get('anns', [])
        words = {a['name'].split('.')[-1]: a for a in anns}
        for w, a in words.items():
            if w in IM_BEAN_ANN or w == 'Qualifier':
                for n in (a['pos'][:1] or a['kw'].get('value') or a['kw'].get('name') or ([] if w == 'Qualifier' else [im_default_name(u['name'])])):
                    B[n].append(i)
        if 'Primary' in words:
            im_primary.add(i)
        d = tr_doc(u['file'])
        for m in u['members']:
            bw = {a['name'].split('.')[-1]: a for a in m.get('anns', [])}
            text = d.code[m['a']:m['b'] + 1]
            if 'Bean' in bw or 'Produces' in bw:
                a = bw.get('Bean') or bw['Produces']
                made = re.findall(r'(?:\bnew\s+|(?:\breturn|=|\{)\s*)([A-Z]\w*)\s*(?:<[^<>()]*>)?\s*\(', text)
                for t in [t for x in made for t in named(x)][:1]:
                    for n in a['pos'][:1] or a['kw'].get('name') or a['kw'].get('value') or [m['n'].split('.')[-1]]:
                        B[n].append(t)
                    if 'Primary' in bw:
                        im_primary.add(t)
            elif 'Binds' in bw:
                sig = [t for x in im_sig(i, u['members'].index(m)) for t in named(x)]
                for t in sig:
                    for p in ancestors_of(t):
                        if im_open_type(p) and re.search(r'\b' + re.escape(units[p]['name']) + r'\b', text):
                            im_bound[p].add(t)
        if re.search(r'\bbind\w*\s*(?:<|\()|\b(?:single|factory|scoped|viewModel)\w*\s*<', d.code[u['ranges'][0][0]:u['ranges'][0][1] + 1]):
            for m in re.finditer(r'\bbind\s*\(\s*([A-Z]\w*)\s*(?:\.class|::class(?:\.java)?)?\s*\)\s*\.\s*to\s*\(\s*([A-Z]\w*)|\b(?:single|factory|scoped|bind)\w*\s*<\s*([A-Z]\w*)\s*>\s*(?:\([^()]*\)\s*)?\{\s*([A-Z]\w*)\s*\(', d.code):
                for p in named(m.group(1) or m.group(3)):
                    im_bound[p] |= set(named(m.group(2) or m.group(4)))
    for s in SYSTEMS:
        if NS[s['id']] != ns or s['lang'] not in ('java', 'kotlin'):
            continue
        roots = list(dict.fromkeys(x for r in s.get('roots', []) for x in [r] + ([os.path.join(os.path.dirname(r.rstrip('/')), 'resources')] if os.path.basename(r.rstrip('/')) in ('java', 'kotlin') else [])))
        for rel in dict.fromkeys(f for r in roots if os.path.isdir(os.path.join(ROOT, r)) for f in walk(r, ['.xml'])):
            src = read(rel)
            if '<bean' not in src:
                continue
            for m in re.finditer(r'<bean\b([^>]*?)(?:/>|>(.*?)</bean\s*>)', re.sub(r'<!--.*?-->', '', src, flags=re.S), re.S):
                at = lambda k: (re.search(r'\b' + k + r'\s*=\s*"([^"]*)"', m.group(1)) or [None, ''])[1]
                full = at('class')
                hit = [t for t in named(full) if full.replace('.', '/') in units[t]['file'].replace('\\', '/')] or named(full) if full else []
                for t in hit[:1]:
                    for n in [at('id')] + re.split(r'[,;\s]+', at('name')):
                        if n:
                            B[n].append(t)
                    if at('primary') == 'true':
                        im_primary.add(t)
                    for p in re.finditer(r'<property\b[^>]*\bname\s*=\s*"(\w+)"[^>]*?(?:\bref\s*=\s*"([^"]+)"|/?>\s*<ref\b[^>]*\b(?:bean|local)\s*=\s*"([^"]+)")', m.group(2) or ''):
                        im_props[t][p.group(1)] = p.group(2) or p.group(3)
                    for p in re.finditer(r'\bp:(\w+)-ref\s*=\s*"([^"]+)"', m.group(1)):
                        im_props[t][p.group(1)] = p.group(2)


# ── 이름 → 선언 ──
_im_decls = {}
_IM_NAMES = defaultdict(set)
for t in im_impls:
    _IM_NAMES[NS[units[t]['sys']]].add(units[t]['name'])


def im_decls(rel):
    """이 파일에서 구현이 따로 있는 타입으로 선언한 이름: {이름: [(자리, 타입 이름)]}."""
    if rel not in _im_decls:
        out, code, names = defaultdict(list), file_info[rel]['code'], _IM_NAMES[tr_ns(rel)]
        for m in re.finditer(r'\b([A-Z]\w*)(?:<[^;(){}=]*?>)?\s+(\w+)\s*(?=[;=,):])', code) if file_info[rel]['lang'] == 'java' else re.finditer(r'(?<![\w.])(\w+)\s*:\s*(?:any\s+|some\s+)?([A-Z]\w*)', code):
            typ, name = m.groups() if file_info[rel]['lang'] == 'java' else m.groups()[::-1]
            if typ in names:
                out[name].append((m.start(), typ))
        for m in _IM_GETBEAN.finditer(code):          # var r = ctx.getBean(T.class) · val r = ctx.getBean<T>()
            am = re.search(r'\b(?:var|val|let)\s+(\w+)\s*=\s*[\w.\s()]*$', code[max(0, m.start() - 120):m.start()])
            _, typ = im_bean_ref(rel, m)
            if am and typ in names:
                out[am.group(1)].append((m.start(), typ))
        _im_decls[rel] = out
    return _im_decls[rel]


def im_bean_ref(rel, m):
    """getBean(…) 의 (이름, 타입). 타입은 인자의 T.class, <T>, 앞의 캐스트, 뒤의 as T 에서."""
    d, name, typ = tr_doc(rel), None, m.group(1)
    e = tr_close(d.code, m.end() - 1)
    if e < 0:
        return None, None
    for x, y in tr_split(d, m.end(), e):
        cm = re.fullmatch(r'\s*([\w.]+?)\s*(?:\.class|::class(?:\.java(?:ObjectType)?)?)\s*', d.code[x:y])
        if cm:
            typ = typ or cm.group(1)
        elif name is None:
            name = im_text(d, x, y, rel)
    if not typ:
        cm = re.search(r'\(\s*([A-Z][\w.]*)(?:<[^()]*>)?\s*\)\s*[\w.\s()]*$', d.code[max(0, m.start() - 120):m.start()]) or re.match(r'\)?\s*as[?!]?\s+([A-Z][\w.]*)', d.code[e + 1:e + 80])
        typ = cm.group(1) if cm else None
    return name, typ.split('.')[-1] if typ else None


def im_decl_anns(rel, pos):
    """선언 앞의 어노테이션 글 [(이름, 인자의 자리 | None)]. 매개변수면 그 메서드에 붙은 것도 본다."""
    code, k, depth, out = file_info[rel]['code'], pos - 1, 0, []
    while k >= 0:
        c = code[k]
        if c == ')':
            depth += 1
        elif c == '(':
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and c in ';{},':
            break
        k -= 1
    lo, spans = k + 1, [(k + 1, pos)]
    if k >= 0 and code[k] in '(,':                    # 매개변수
        for f in tr_file_funcs(rel):
            if f['start'] < pos < f['a']:
                a = max(code.rfind(c, 0, f['start']) for c in ';{}') + 1
                spans.append((a, f['start']))
    for a, b in spans:
        for m in re.finditer(r'@(?:\w+:)?([\w.]+)\s*(\()?', code[a:b]):
            e = tr_close(code, a + m.end() - 1) if m.group(2) else -1
            out.append((m.group(1).split('.')[-1], (a + m.end(), e) if e > 0 else None))
    return out


def im_choose(i, mi, recv, pos, t):
    """t 를 부르는 recv 가 실제로 무엇인가: (구현 유닛들, 확실한가)."""
    pool = im_impls[t]
    if len(pool) <= 1:
        return pool, True
    ns, rel, u = NS[units[i]['sys']], units[i]['file'], units[i]
    im_load(ns)
    d, code = tr_doc(rel), file_info[rel]['code']
    fit = lambda ts: list(dict.fromkeys(x for x in ts if x in pool))
    named = lambda n: fit(by_name[ns].get(n, []))
    bean = lambda n: fit(im_beans[ns].get(n, [])) if n else []
    if recv:
        a, b = u['ranges'][0][0], u['ranges'][-1][1]
        names, where = [recv], []
        m_ = u['members'][mi]
        inside = lambda p, k: k['k'] == 'func' and '{' in code[k['a']:p] and k['a'] <= p <= k['b']      # 메서드 본문 안에서 선언한 것
        local = [k for k in u['members'] if any(inside(p, k) for p, _ in im_decls(rel).get(recv, []))]
        if m_ in local:                               # 이 메서드에서 선언한 변수
            a, b = m_['a'], m_['b']
        elsewhere = lambda p: m_ not in local and any(k['a'] <= p <= k['b'] for k in local)              # 다른 메서드의 같은 이름 변수
        for m in re.finditer(r'\bthis\s*\.\s*' + re.escape(recv) + r'\s*=\s*(\w+)\s*;?', code[a:b + 1]):       # 생성자 · 세터의 매개변수로 받은 것
            if m.group(1) not in names and m.group(1) != 'new':
                names.append(m.group(1))
        got = []
        for m in re.finditer(r'(?<![\w$])(?:this\s*\.\s*|self\s*\.\s*)?' + re.escape(recv) + r'\s*(?::\s*(?:any\s+|some\s+)?[\w.<>?]+\s*)?=(?!=)\s*', code[a:b + 1]):
            x = a + m.end()
            if elsewhere(x):
                continue
            y = tr_expr_end(d, x, _TRL(file_info[rel]['lang']))
            cm = re.match(r'(?:new\s+)?([A-Z]\w*)\s*(?:<[^<>()]*>)?\s*(?:\(|\.\s*(?:shared|instance|getInstance|INSTANCE))', code[x:y])
            gm = _IM_GETBEAN.search(code, x, y)
            if gm:
                n, typ = im_bean_ref(rel, gm)
                got += bean(n) or (named(typ) if typ else [])
            elif cm:
                got += named(cm.group(1))
        if got:
            return fit(got), len(set(got)) == 1
        for n in names:
            where += [p for p, typ in im_decls(rel).get(n, []) if typ == units[t]['name'] and a <= p <= b and not elsewhere(p) and not (n != recv and any(inside(p, k) for k in u['members']))]
        for p in where:
            anns = im_decl_anns(rel, p)
            for w, span in anns:
                if w in ('Qualifier', 'Named', 'Resource', 'EJB') and span:
                    args = tr_split(d, *span)
                    arg = next((r for r in args if re.match(r'(?:name|value|beanName)\s*=', code[r[0]:r[1]])), None if w in ('Resource', 'EJB') else args[0] if args else None)
                    word = im_text(d, *tr_value(d, arg), rel) if arg else None
                    hit = bean(word) or (named(word[:1].upper() + word[1:]) if word else [])
                    if hit:
                        return hit, len(hit) == 1
            for w, span in anns:
                if w not in IM_PLAIN_ANN:             # 직접 만든 한정자: 구현에도 같은 것이 붙어 있다
                    hit = [x for x in pool if any(a_['name'].split('.')[-1] == w for a_ in units[x].get('anns', []))]
                    if len(hit) == 1:
                        return hit, True
            if any(w in ('Resource', 'EJB') for w, _ in anns) and bean(recv):
                return bean(recv), len(bean(recv)) == 1
        if im_props.get(i, {}).get(recv) and bean(im_props[i][recv]):
            return bean(im_props[i][recv]), True
    top = [x for x in pool if x in im_primary]
    if len(top) == 1:
        return top, True
    if len(im_bound.get(t, set()) & set(pool)) == 1:
        return fit(im_bound[t]), True
    if recv:
        hit = bean(recv)
        if len(hit) == 1:
            return hit, True
        made = set()                                   # 만드는 곳에서 무엇을 넘기는가: OrderViewModel(repo: LiveRepo())
        for r2, f2 in file_info.items():
            if f2['lang'] in ('swift', 'kotlin') and f2['lang'] == file_info[rel]['lang'] and tr_ns(r2) == ns and u['name'] in f2['code']:
                for m in re.finditer(r'\b' + re.escape(u['name'].split('+')[0]) + r'\s*\([^;{}]*?\b' + re.escape(recv) + r'\s*[:=]\s*([A-Z]\w*)\s*[(.]', f2['code']):
                    made |= set(named(m.group(1)))
        if made:
            return fit(made), len(made) == 1
    return pool, False


def im_add(i, mi, target, sure):
    m = units[i]['members'][mi]
    if target == (i, mi):
        return
    new = list(target) not in m['c']
    if new:
        m['c'].append(list(target))
        if target[0] != i:
            units[i]['refs'][target[0]] += 1
            if not sure:
                units[i].setdefault('_cand_refs', Counter())[target[0]] += 1
    cand = m.setdefault('_cand', [])
    if sure:
        if list(target) in cand:
            cand.remove(list(target))
    elif new:
        cand.append(list(target))


def im_link(i, mi, recv, pos, t, name, nargs, types=()):
    """인터페이스 t 의 name 을 부르는 자리 하나 → 구현들."""
    rows = im_overload(t, name, nargs, types)
    m = units[i]['members'][mi]
    if not rows:                                      # 인터페이스의 선언을 멤버로 읽지 않는 언어(Swift 의 프로토콜): 구현에서 바로 찾는다
        impls, sure = im_choose(i, mi, recv, pos, t)
        hits = list(dict.fromkeys(h for x in impls[:IM_MAX] for h in im_overload(x, name, nargs, types)[:1]))
        for h in hits:
            im_add(i, mi, h, len(hits) == 1 and sure)
        if hits:
            im_stats['linked' if len(hits) == 1 and sure else 'candidates'] += 1
        return bool(hits)
    if not any(list(r) in m['c'] for r in rows):
        m['c'].append(list(rows[0]))
        if rows[0][0] != i:
            units[i]['refs'][rows[0][0]] += 1
    impls, sure = im_choose(i, mi, recv, pos, t)
    found = [im_member(x, im_sig(*r), name) for x in impls[:IM_MAX] for r in rows]
    hits = list(dict.fromkeys(h for h in found if h))
    sure = len(hits) == 1 and (sure or all(found) and len(impls) <= IM_MAX)          # 구현이 여럿이어도 모두 한 곳(공통 부모)의 메서드를 쓰면 그것이다
    for h in hits:
        im_add(i, mi, h, sure)
    if hits:
        m.setdefault('_via', set()).update(rows)
        im_stats['linked' if sure else 'candidates'] += 1
    return bool(hits)


for i, u in enumerate(units):
    if not u['file'] or is_schema(u) or file_info[u['file']]['lang'] not in IM_LANGS or not _IM_NAMES.get(NS[u['sys']]) and 'getBean' not in file_info[u['file']]['code']:
        continue
    rel, ns = u['file'], NS[u['sys']]
    d, code, decls = tr_doc(rel), file_info[rel]['code'], im_decls(rel)
    opened = lambda n: [t for t in by_name[ns].get(n, []) if t in im_impls]
    fields = {}

    def field(recv, rows):
        """메서드 밖에 적힌 선언(필드)만."""
        if recv not in fields:
            fields[recv] = [(p, x) for p, x in rows if not any(k['a'] <= p <= k['b'] and k['k'] == 'func' and '{' in code[k['a']:p] for k in u['members'])]
        return fields[recv]
    for mi, m in enumerate(u['members']):
        before = [tuple(c) for c in m.get('c', [])]
        waiting = {(t, tm) for t, tm in before if t in im_impls and im_bodyless(t, tm)}
        gets = [g for g in _IM_GETBEAN.finditer(code, m['a'], m['b'] + 1)]
        if not waiting and not decls and not gets or m['k'] != 'func' or im_bodyless(i, mi):
            continue
        for s in _IM_SITE.finditer(code, m['a'], m['b'] + 1):
            recv, name = s.group(1), s.group(2)
            rows = decls.get(recv) if recv else None
            typ = None
            if rows:
                here = [(p, x) for p, x in rows if m['a'] <= p < s.start()] or field(recv, rows) or rows
                typ = here[-1][1]
            elif not recv or recv in ('this', 'self'):      # 추상 클래스가 자기의 추상 메서드를 부른다
                own = next((w for w in waiting if units[w[0]]['members'][w[1]]['n'].split('.')[-1] == name), None)
                if own and code[s.start() - 1:s.start()] != '.' and own[0] in [i] + ancestors_of(i) and i in im_impls:
                    im_link(i, mi, None, s.start(), i if name in member_names[i] else own[0], name, None)
                    waiting.discard(own)
                continue
            if not typ or not opened(typ):
                continue
            e = tr_close(code, s.end() - 1)
            args = tr_split(d, s.end(), e) if e > 0 else []
            types = [('String' if x in d.strs and d.strs[x] == y else tr_var_type(code[x:y], rel, x) if re.fullmatch(r'[a-z_]\w*', code[x:y]) else None) for x, y in args]
            for t in opened(typ)[:1]:
                if im_link(i, mi, recv, s.start(), t, name, len(args), types):
                    waiting -= {w for w in waiting if units[w[0]]['members'][w[1]]['n'].split('.')[-1] == name}
        for g in gets:                                      # getBean(…).method(…) · ((T) getBean("x")).method(…)
            e = tr_close(code, g.end() - 1)
            after = re.compile(r'\s*(?:as[?!]?\s+[\w.<>]+\s*)?\)?\s*[?!]{0,2}\s*\.\s*(\w+)\s*\(').match(code, e + 1, m['b'] + 1) if e > 0 else None
            if not after:
                am = re.search(r'\b(?:(?:final\s+)?([A-Z]\w*)(?:<[^;=]*>)?|var|val)\s+(\w+)\s*=\s*[^;=]*$', code[max(m['a'], g.start() - 160):g.start()])
                n, typ = im_bean_ref(rel, g)
                if am and not opened(am.group(1) or typ or '') and not by_name[ns].get(am.group(1) or typ or ''):       # Object 로 받아 둔 것: 어떤 타입인지 모른다
                    im_stats['bean_unknown'] += 1
                continue
            n, typ = im_bean_ref(rel, g)
            im_load(ns)
            tgt = im_beans[ns].get(n, []) if n else []
            face = [t for t in by_name[ns].get(typ or '', []) if units[t]['file']]
            q = tr_close(code, after.end() - 1)
            nargs = len(tr_split(d, after.end(), q)) if q > 0 else None
            if len(set(tgt)) == 1:
                for r in im_overload(tgt[0], after.group(1), nargs)[:1]:
                    im_add(i, mi, r, True)
            elif face and face[0] in im_impls:
                im_link(i, mi, None, g.start(), face[0], after.group(1), nargs)
            elif face:
                for r in im_overload(face[0], after.group(1), nargs)[:1]:
                    im_add(i, mi, r, True)
        for t, tm in sorted(waiting):                       # 받는 쪽의 선언을 찾지 못한 호출 (getRepo().find())
            im_link(i, mi, None, m['a'], t, units[t]['members'][tm]['n'].split('.')[-1], len(im_sig(t, tm)))

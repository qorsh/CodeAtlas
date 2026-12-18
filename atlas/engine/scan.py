"""분석 엔진 · 파싱 실행과 이름 풀기. 어댑터가 만든 유닛·멤버 사이의 참조와 메서드 호출을 언어와 무관한 규칙으로 잇는다."""
# ───────────────────────────── 모듈 이름 ─────────────────────────────

def module_of(sys_id, rel):
    """파일이 든 폴더 경로에 시스템 설정의 module 규칙(정규식 치환)을 차례로 적용해 모듈 이름을 만든다."""
    d = os.path.dirname(rel)
    cfg = SYS[sys_id]
    rules = cfg.get('module')
    if rules is None:
        for root in sorted(cfg['roots'], key=len, reverse=True):
            if d == root or d.startswith(root.rstrip('/') + '/'):
                d = d[len(root):].strip('/')
                break
        return d.replace('/', ' / ') or cfg.get('module_default', '(root)')
    for pat, repl in rules:
        d = re.sub(pat, repl, d)
    return d or cfg.get('module_default', '(root)')


# ───────────────────────────── 1) 파싱 ─────────────────────────────
for s in SYSTEMS:
    if s['lang'] not in LANGUAGES:
        raise SystemExit(f"언어 어댑터가 없습니다: {s['lang']} (시스템 {s['id']}). langs/ 에 어댑터를 추가하세요.")
    L = LANGUAGES[s['lang']]
    for root in s['roots']:
        for rel in walk(root, s.get('exts') or L['exts']):
            L['parse'](s['id'], rel, module_of(s['id'], rel))

for i, u in enumerate(units):
    by_name[NS[u['sys']]][u['name']].append(i)
    if u['file']:
        ln = file_info[u['file']]['lines']
        u['loc'] = sum(ln.line(b) - ln.line(a) + 1 for a, b in u['ranges'])

# 최상위 함수 이름 → 유닛 (Kotlin·Python 처럼 다른 파일에서 함수 이름만으로 부르는 언어)
kt_funcs = defaultdict(set)
for i, u in enumerate(units):
    if u['file'] and LANGUAGES[file_info[u['file']]['lang']].get('toplevel_calls'):
        for m in u['members']:
            if m.get('top'):
                kt_funcs[m['n']].add(i)

# ───────────────────────────── 2) 참조 · 호출 ─────────────────────────────
IDENT = re.compile(r'[A-Za-z_$][\w$]*')
CALL = re.compile(r'(?:([A-Za-z_$][\w$]*)\s*[?!]?\.\s*)?([A-Za-z_$][\w$]*)\s*(?:<[^<>()]{0,60}>)?\(')
STOP = set('''map filter forEach reduce contains append insert remove first last count sorted sort join split replace trim push pop get set has add delete
keys values entries find findMany findUnique findFirst create update upsert then catch send json status log error warn encode decode data init description hash
isEmpty min max toString parse stringify test match slice substring includes startsWith endsWith some every flatMap compactMap removeAll write read close open
start stop cancel resume perform fetch run launch collect emit copy equals let also apply with use require check toList toSet joinToString async await sleep
store body sink receive assign print debug info fatalError precondition guard string int double date url bool array dict object value key index item text title
onAppear onChange task sheet padding frame font foregroundColor background overlay clipShape accessibilityLabel remember mutableStateOf LaunchedEffect Text Column Row Box
Button Image Spacer Modifier next call bind listen register resolve reject of from all race any assign defineProperty toISOString getTime now floor ceil round abs
isNotEmpty isBlank isNotBlank orEmpty firstOrNull lastOrNull filterNot mapNotNull associate groupBy sortedBy sortedByDescending take drop plus minus toInt toLong
trimmingCharacters components lowercased uppercased hasPrefix hasSuffix addingPercentEncoding appendingPathComponent setValue removeValue object bool integer
'''.split())


def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def unit_text(u, which='code'):
    fi = file_info[u['file']]
    return '\n'.join(fi[which][a:b + 1] for a, b in u['ranges'])


member_names = [defaultdict(list) for _ in units]
for i, u in enumerate(units):
    for mi, m in enumerate(u['members']):
        member_names[i][m['n'].split('.')[-1]].append(mi)

ts_import_cache = {}
for i, u in enumerate(units):
    if is_schema(u):
        continue
    fi = file_info[u['file']]
    ns = NS[u['sys']]
    lang = fi['lang']
    if LANGUAGES[lang].get('imports'):
        if u['file'] not in ts_import_cache:
            imp = LANGUAGES[lang]['imports'](u['file'], SYS[u['sys']].get('alias_root'))
            for other in fi['units']:
                imp.setdefault(units[other]['name'], other)
            ts_import_cache[u['file']] = imp
        scope = ts_import_cache[u['file']]
    else:
        scope = None

    def lookup(tok):
        if scope is not None:
            t = scope.get(tok)
            return [t] if t is not None else []
        return by_name[ns].get(tok, [])

    def refs_in(text):
        c = Counter()
        for tok, n in Counter(IDENT.findall(text)).items():
            for t in lookup(tok):
                if t != i:
                    c[t] += n
            if LANGUAGES[lang].get('toplevel_calls') and tok in kt_funcs and len(kt_funcs[tok]) == 1 and len(tok) > 3:
                t = next(iter(kt_funcs[tok]))
                if t != i and re.search(r'\b' + re.escape(tok) + r'\s*\(', text):
                    c[t] += 1
        return c

    text = unit_text(u)
    u['refs'].update(refs_in(text))
    if u.get('base'):
        for t in by_name[ns].get(u['base'], []):
            u['ext_of'] = t
    for m in u['members']:
        mtext = fi['code'][m['a']:m['b'] + 1]
        m['r'] = sorted(refs_in(mtext))
        m['_text'] = mtext


def family_of(t):
    u = units[t]
    base = u.get('base') or u['name']
    return families.get((NS.get(u['sys'], ''), base), [t]) if LANGUAGES[file_info[u['file']]['lang']].get('extensions') else [t]


def ancestors_of(t):
    """상속·채택한 이름을 따라 올라가며 만나는 유닛을 가까운 것부터 돌려준다 (같은 이름공간 안에서)."""
    out, seen, queue = [], {t}, [t]
    while queue:
        x = queue.pop(0)
        for name in units[x]['conforms']:
            for p in by_name[NS[units[x]['sys']]].get(name, []):
                for q in ([p] if not units[p]['file'] else family_of(p)):
                    if q not in seen and units[q]['file']:
                        seen.add(q)
                        out.append(q)
                        queue.append(q)
    return out


definers = {}      # (이름공간, 멤버 이름) → 그 멤버를 가진 유닛들. 받는 쪽의 타입을 모르는 호출에서 "하나뿐인 구현"을 찾을 때 쓴다


def definers_of(ns, callee):
    if not definers:
        for t, u in enumerate(units):
            if u['file'] and not is_schema(u):
                for name in member_names[t]:
                    definers.setdefault((NS[u['sys']], name), []).append(t)
    return definers.get((ns, callee), [])


def first_member(cands, callee, skip=None):
    for t in cands:
        for tm in member_names[t].get(callee, []):
            if (t, tm) != skip:
                return (t, tm)
    return None


def hinted_targets(i, mi, h):
    """어댑터가 준 단서(LANGUAGES[…]['calls'])로 호출 대상을 고른다. 못 고르면 [] 이고, 이름만 아는 받는 쪽은 None 을 돌려 공통 규칙에 맡긴다.

      self    자기 → 같은 가족(확장·카테고리) → 조상        sup     조상만
      type    그 이름의 타입과 가족 → 그 조상                protos  그 프로토콜을 채택한 타입들의 구현 (없으면 프로토콜의 선언)
      any     타입 없이 받는 쪽(id): 그 멤버를 가진 타입이 이름공간에 하나뿐일 때
    """
    ns, callee, me = NS[units[i]['sys']], h['callee'], (i, mi)
    if h.get('self') or h.get('sup'):
        own = [] if h.get('sup') else [i] + [x for x in family_of(i) if x != i]
        t = first_member(own + ancestors_of(i), callee, me)
        if t or not h.get('any'):
            return [t] if t else []
    if h.get('type'):
        named = [x for t in by_name[ns].get(h['type'], []) if units[t]['file'] and not is_schema(units[t]) for x in family_of(t)]
        if not named:
            return []                                   # 프레임워크나 라이브러리의 타입: 이 지도에 대상이 없다
        t = first_member(named, callee, me) or next((x for a in named for x in [first_member(ancestors_of(a), callee, me)] if x), None)
        return [t] if t else []
    if h.get('protos'):
        impl = [t for t, x in enumerate(units) if x['file'] and NS[x['sys']] == ns and x.get('decl') != 'protocol' and set(h['protos']) & set(x.get('adopts') or x['conforms'])]
        impl = list(dict.fromkeys(x for t in impl for x in family_of(t)))
        hits = [x for x in (first_member([t], callee, me) for t in impl) if x]
        if hits:
            return hits[:4] if len({units[t].get('base') or units[t]['name'] for t, _ in hits}) <= 4 else []
        decl = [t for p in h['protos'] for t in by_name[ns].get(p, []) if units[t]['file']]
        t = first_member(decl, callee, me)
        return [t] if t else []
    if h.get('any'):
        owners = [t for t in definers_of(ns, callee) if t != i or len(member_names[t][callee]) > 1 or h.get('later')]
        kinds = {units[t].get('base') or units[t]['name'] for t in owners if units[t].get('decl') != 'protocol'}
        if len(kinds) == 1 and (callee.count(':') or len(callee) > 3) and callee.rstrip(':') not in STOP:
            t = first_member([t for t in owners if units[t].get('decl') != 'protocol'], callee, me)
            return [t] if t else []
        return []
    return None


for i, u in enumerate(units):
    if is_schema(u):
        continue
    lang = file_info[u['file']]['lang']
    unit_refs = set(t for t in u['refs'] if isinstance(t, int))
    fam = [t for t in family_of(i)]
    for mi, m in enumerate(u['members']):
        calls = []
        seen = set()
        found = [(cm.group(1), cm.group(2), None) for cm in CALL.finditer(m.pop('_text'))]
        if LANGUAGES[lang].get('calls'):                # 호출을 a.b(…) 로 쓰지 않는 언어: 어댑터가 찾은 호출과 받는 쪽의 단서
            found += [(h.get('recv') or '', h['callee'], h) for h in LANGUAGES[lang]['calls'](i, u, m)]
        for recv, callee, hint in found:
            if callee in TS_KEYWORDS or callee in ('guard', 'when', 'catch', 'func', 'fun'):
                continue
            target = None
            if hint is not None:
                picked = hinted_targets(i, mi, hint)
                if picked is not None:
                    for target in picked:
                        if target not in seen:
                            seen.add(target)
                            calls.append(list(target))
                    continue
            if recv is None or recv in ('self', 'this', 'Self'):
                for t in [i] + [x for x in fam if x != i]:
                    for tm in member_names[t].get(callee, []):
                        if not (t == i and tm == mi):
                            target = (t, tm)
                            break
                    if target:
                        break
                if not target and LANGUAGES[lang].get('toplevel_calls') and callee in kt_funcs and len(kt_funcs[callee]) == 1:
                    t = next(iter(kt_funcs[callee]))
                    if t != i and member_names[t].get(callee):
                        target = (t, member_names[t][callee][0])
            if not target and recv and recv not in ('self', 'this', 'Self'):
                cands = set(m['r']) | unit_refs
                expanded = set()
                for t in cands:
                    expanded.update(family_of(t))
                expanded.discard(i)
                named = [t for t in expanded if units[t]['name'].split('+')[0] == recv or (units[t].get('base') == recv)]
                pool = named if named else expanded
                having = [(t, member_names[t][callee][0]) for t in pool if callee in member_names[t]]
                if having:
                    if named:
                        target = having[0]
                    else:
                        r = norm(recv)
                        weak = bool(hint and hint.get('weak'))      # 어댑터가 '타입을 모른다'고 한 받는 쪽: 받는 쪽 이름이 유닛 이름을 담고 있을 때만 잇는다 (gridView → GridView. view → GridView 는 아니다)
                        aff = [h for h in having if len(r) > 3 and ((not weak and r in norm(units[h[0]]['name'])) or norm(units[h[0]]['name'].split('+')[0]) in r)]
                        if aff:
                            target = aff[0]
                        elif len(having) == 1 and callee not in STOP and len(callee) > 3 and not weak:
                            target = having[0]
            if target and target not in seen:
                seen.add(target)
                calls.append(list(target))
        m['c'] = calls
        for t, _ in calls:
            if t != i:
                u['refs'][t] += 1

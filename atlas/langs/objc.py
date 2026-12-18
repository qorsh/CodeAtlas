"""언어 어댑터 · Objective-C. @implementation(카테고리 포함)과 @protocol 을 유닛으로, 그 안의 메서드를 멤버로 만든다.

  · @interface 는 유닛으로 만들지 않는다. 같은 클래스의 @implementation 이 유닛이고, @interface 에서는 상속·채택한 이름만 가져온다
    (같은 파일의 클래스 확장, 같은 폴더의 같은 이름 헤더).
  · 카테고리(@implementation Foo (Net))는 'Foo+Net' 이라는 확장 유닛이 되고 Foo 와 한 가족으로 묶인다.
  · 메서드 이름은 셀렉터 전체다: - (void)load:(id)a completion:(id)b → load:completion:
  · .h 도 읽는다. #define · 문자열 상수가 헤더에 모여 있는 일이 많아서다. 헤더만 있는 파일은 유닛을 만들지 않는다.
네트워크 호출(AFNetworking · NSURLSession · NSURLRequest)을 읽는 것은 rules/objc-clients.json 과 engine/rules.py 의 objc-message 휴리스틱이다.
tree-sitter-objc 가 깔려 있으면 langs/treesitter.py 가 같은 약속으로 이 어댑터를 대신한다(구조를 정식 문법으로 읽는다).
"""
OC_DECL = re.compile(r'@(implementation|protocol)\s+([A-Za-z_]\w*)(?:\s*\(\s*([A-Za-z_]\w*)?\s*\))?')
OC_END = re.compile(r'@end\b')
OC_METHOD = re.compile(r'(?m)^[ \t]*([-+])[ \t]*\(')
OC_IFACE = re.compile(r'@interface\s+([A-Za-z_]\w*)\s*(?:\(\s*\w*\s*\))?\s*(?::\s*([A-Za-z_]\w*))?\s*(?:<([^>]*)>)?')     # 카테고리·클래스 확장의 (…) 도 건너뛴다


def objc_drop_parens(s):
    """균형 맞은 (…) 를 모두 지운다. 셀렉터 머리에서 타입((NSString *) · (void (^)(id)))을 걷어 낼 때 쓴다."""
    out, depth = [], 0
    for c in s:
        if c == '(':
            depth += 1
        elif c == ')':
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(c)
    return ''.join(out)


def objc_selector(header):
    """'- (void)load:(NSString *)a completion:(id)b' → 'load:completion:' · '- (void)viewDidLoad' → 'viewDidLoad'."""
    s = objc_drop_parens(re.sub(r'^\s*[-+]', '', header))
    parts = re.findall(r'([A-Za-z_]\w*)\s*:', s)
    if parts:
        return ':'.join(parts) + ':'
    m = re.search(r'[A-Za-z_]\w*', s)
    return m.group(0) if m else None


def objc_kind(name, decl, conf=(), rel=''):
    if decl == 'protocol':
        return 'protocol'
    if re.search(r'(ViewController|Controller|View|Cell|Popup|Picker|Alert|HUD)$', name) or any(c.startswith(('UIViewController', 'UIView', 'UITableView', 'UICollectionView', 'UINavigationController')) for c in conf):
        return 'view'
    if re.search(r'(Client|API|Api|Network\w*|Http\w*|Request\w*)$', name):
        return 'client'
    if re.search(r'(Store|Repository|Storage|Cache|DAO|Dao|Database|DB)$', name):
        return 'store'
    if re.search(r'(Util|Utils|Utility|Helper|Helpers|Bridge|Extension)$', name) or '/Util' in rel:
        return 'util'
    if decl == 'extension':
        return 'ext'
    if re.search(r'(Model|Item|Info|Entity|Response|Data|Dto|DTO)$', name):
        return 'model'
    return 'logic'


def objc_finish(rel):
    """파일의 유닛에 @interface 의 상속·채택 이름을 붙이고 종류를 정한다. 내장 파서와 tree-sitter 앞단이 함께 쓴다."""
    fi = file_info[rel]
    texts = [fi['src']]
    stem, ext = os.path.splitext(rel)
    heads = [stem + '.h'] if ext != '.h' else []
    heads += [os.path.join(os.path.dirname(rel), units[ui]['base'] + '.h') for ui in fi['units'] if units[ui].get('base')]     # 카테고리(API+Extra.m)는 본 클래스의 헤더(API.h)에 상속이 있다
    for h in dict.fromkeys(heads):
        if os.path.exists(os.path.join(ROOT, h)):
            texts.append(read(h))
    ifaces = {}
    for t in texts:
        _, comments, _ = strip_code(t, 'c')
        for m in OC_IFACE.finditer(t):
            if any(a <= m.start() < b for a, b in comments):
                continue
            conf = ifaces.setdefault(m.group(1), [])
            for c in [m.group(2)] + (m.group(3) or '').split(','):
                c = (c or '').strip()
                if c and c not in conf:
                    conf.append(c)
    for ui in fi['units']:
        u = units[ui]
        u['adopts'] = u['conforms'] or ifaces.get(u.get('base') or u['name'], [])     # 프로토콜을 채택한 타입을 찾을 때는 전부 본다
        u['conforms'] = u['adopts'][:5]
        u['kind'] = objc_kind(u['name'], u.get('decl'), u['conforms'], '/' + rel)


def parse_objc(sys_id, rel, module):
    fi = load_file(rel, 'objc')
    src, code, blocks, lines = fi['src'], fi['code'], fi['blocks'], fi['lines']
    for m in OC_DECL.finditer(code):
        what, name, cat = m.group(1), m.group(2), m.group(3)
        if what == 'protocol' and re.match(r'\s*[;,]', code[m.end():]):     # @protocol Foo; 앞선 선언
            continue
        e = OC_END.search(code, m.end())
        end = e.end() - 1 if e else len(code) - 1
        a = m.start()
        if what == 'protocol':
            ui = add_unit(sys_id, name, 'tbd', rel, [(a, end)], module, decl='protocol')
            families[(NS[sys_id], name)].append(ui)
            for d in re.finditer(r'(?m)^[ \t]*[-+][ \t]*\([^;{]*;', code[m.end():end]):
                da = m.end() + d.start() + (len(d.group(0)) - len(d.group(0).lstrip()))
                db = m.end() + d.end() - 1
                units[ui]['members'].append(dict(n=objc_selector(code[da:db]), s=squeeze(src[da:db]), a=da, b=db, k='req', d=doc_before(src, fi['comments'], da, lines)))
        elif cat:
            ui = add_unit(sys_id, f'{name}+{cat}' if cat else name, 'tbd', rel, [(a, end)], module, decl='extension', base=name)
            families[(NS[sys_id], name)].append(ui)
        else:
            ui = add_unit(sys_id, name, 'tbd', rel, [(a, end)], module, decl='class')
            families[(NS[sys_id], name)].append(ui)
        units[ui]['doc'] = doc_before(src, fi['comments'], a, lines)
        if what == 'protocol':
            continue
        prev = m.end()
        for b in blocks:
            if b['parent'] >= 0 or not (m.end() <= b['open'] <= end):
                continue
            hs, prev = prev, b['close'] + 1          # 머리는 앞 블록이 끝난 곳부터 본다: '- (void)a:(id)x;' 처럼 ; 를 붙이고 { 를 여는 꼴도 있다
            header = code[hs:b['open']]
            mh = None
            for mh in OC_METHOD.finditer(header):
                pass
            if mh is None or '@' in header[mh.start():] or ';' in re.sub(r';\s*$', '', header[mh.start():]):
                continue
            ha = hs + mh.start() + (len(mh.group(0)) - len(mh.group(0).lstrip()))
            sel = objc_selector(re.sub(r';\s*$', '', code[ha:b['open']]))
            if not sel:
                continue
            he = ha + len(code[ha:b['open']].rstrip().rstrip(';').rstrip())      # 머리 끝에 붙은 주석·; 는 시그니처에서 뺀다
            units[ui]['members'].append(dict(n=sel, s=squeeze(src[ha:he]), a=ha, b=b['close'], k='func', d=doc_before(src, fi['comments'], ha, lines)))
    objc_finish(rel)


# ───────────────────────────── 메서드 간 호출 ─────────────────────────────
# Objective-C 는 메서드를 a.b(…) 가 아니라 [받는 쪽 이름:값 이름:값] 으로 부른다. 공통 엔진의 호출 정규식은 이 꼴을 모르므로
# 어댑터가 메시지 보내기를 찾아 "받는 쪽이 누구인지"의 단서와 함께 넘기고, 대상을 고르는 일은 엔진(scan.py)이 한다.
#   [self load:x done:y] · [super viewDidLoad]             자기 · 부모
#   [weakSelf reload] (블록 안. X = self 로 받은 이름)       자기
#   [self.client fetch] · [_client fetch] · [client fetch]  선언(@property · ivar · 인자 · 지역 변수)에서 타입을 찾는다
#   [Foo shared] · [[Foo alloc] initWith:x] · [[Foo shared] run]   클래스 이름이 받는 쪽이면 그 클래스
#   [self.delegate popup:self didPick:x]  (id<P>)            프로토콜 P 를 채택한 클래스의 구현
#   @selector(tapped:)  (addTarget:action: · 타이머 · 알림)   나중에 불릴 자기 메서드
OC_STMT_WORDS = {'return', 'in', 'else', 'case', 'do', 'throw', 'await', 'co_return', 'co_await', 'default'}
OC_QUAL = r'(?:(?:const|__\w+|_Nullable|_Nonnull|_Null_unspecified|nullable|nonnull)\s+)*'
# 공백을 받는 묶음이 둘 이어지지 않게 적는다: 이어져 있으면 긴 공백에서 그 길이의 제곱만큼 되짚는다
OC_PTR_DECL = re.compile(r'\b([A-Z]\w*)(?:\s*<([^<>;(){}]*)>)?\s*\*[\s*]*' + OC_QUAL + r'([A-Za-z_]\w*)\b(?=\s*[;=,)]|\s+in\b)')
OC_ID_DECL = re.compile(r'\b(?:id|Class)(?:\s*<([^<>;(){}]*)>)?\s+' + OC_QUAL + r'([A-Za-z_]\w*)\b(?=\s*[;=,)]|\s+in\b)')
OC_PARAM = re.compile(r'\(\s*' + OC_QUAL + r'([A-Za-z_]\w*)(?:\s*<([^<>;(){}]*)>)?[\s*]*(?:(?:const|__\w+|_Nullable|_Nonnull|_Null_unspecified)[\s*]*)*\)\s*([A-Za-z_]\w*)')
OC_SELF_ALIAS = re.compile(r'\b([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\s*;')
OC_SELECTOR = re.compile(r'@selector\s*\(\s*([A-Za-z_][\w:\s]*?)\s*\)')
OC_SEL_CHECK = re.compile(r'(?:respondsToSelector|instancesRespondToSelector|conformsToProtocol|methodSignatureForSelector|instanceMethodSignatureForSelector)\s*:\s*$')
OC_IDENT = re.compile(r'[A-Za-z_]\w*')
OC_OPEN, OC_CLOSE = '([{', ')]}'


def objc_close(s, i, end=None):
    """s[i] 가 여는 괄호일 때 짝이 맞는 닫는 괄호의 위치. 없으면 -1."""
    depth, n = 0, len(s) if end is None else end
    for j in range(i, n):
        c = s[j]
        if c in OC_OPEN:
            depth += 1
        elif c in OC_CLOSE:
            depth -= 1
            if depth == 0:
                return j
    return -1


def objc_split_send(s):
    """대괄호 안의 글이 메시지 보내기면 (받는 쪽 글, 셀렉터). 첨자(a[i]) · 배열 선언처럼 메시지가 아니면 None."""
    n, p = len(s), 0
    while p < n and s[p].isspace():
        p += 1
    start = p
    while p < n and s[p] == '(':                       # (Foo *)x · (id)[…] 의 타입 바꾸기, 괄호로 싼 식
        e = objc_close(s, p)
        if e < 0:
            return None
        p = e + 1
        while p < n and s[p].isspace():
            p += 1
        if p < n and s[p] not in '[(' and not (s[p].isalpha() or s[p] == '_'):
            break
    if p < n and s[p] == '[':
        e = objc_close(s, p)
        if e < 0:
            return None
        p = e + 1
    elif p < n and (s[p].isalpha() or s[p] == '_'):
        p = OC_IDENT.match(s, p).end()
    elif p == start:
        return None
    while p < n:                                       # 뒤에 붙는 것: .이름 · ->이름 · 함수 호출의 (…) · 첨자 […]
        if s[p] == '.' or s.startswith('->', p):
            m = OC_IDENT.match(s, p + (1 if s[p] == '.' else 2))
            if not m:
                return None
            p = m.end()
        elif s[p] in '([':
            e = objc_close(s, p)
            if e < 0:
                return None
            p = e + 1
        else:
            break
    recv = s[start:p]
    m = re.compile(r'\s*([A-Za-z_]\w*)\s*(:(?!:))?').match(s, p)
    if not m or not recv or (m.start(1) == p and recv[-1] not in ')]'):
        return None
    if not m.group(2):
        return (recv, m.group(1)) if not s[m.end():].strip() else None
    parts, depth, tern, j = [m.group(1)], 0, 0, m.end()
    while j < n:
        c = s[j]
        if c in OC_OPEN:
            depth += 1
        elif c in OC_CLOSE:
            depth -= 1
        elif depth == 0:
            if c == '?':
                tern += 1
            elif c == ':':
                tern = max(0, tern - 1)
            elif (c.isalpha() or c == '_') and not (s[j - 1].isalnum() or s[j - 1] in '_.>@'):
                e = OC_IDENT.match(s, j).end()
                if s[e:e + 1] == ':' and s[e:e + 2] != '::' and not tern:      # a ? b : c 의 : 는 이름표가 아니다
                    parts.append(s[j:e])
                    j = e + 1
                    continue
                j = e
                continue
        j += 1
    return recv, ':'.join(parts) + ':'


def objc_sends(code, a, b):
    """code[a:b] 안의 메시지 보내기를 안쪽 것까지 모두 찾는다: [(위치, 받는 쪽 글, 셀렉터)]."""
    out, i = [], a
    while True:
        i = code.find('[', i, b)
        if i < 0:
            return out
        k = i - 1
        while k >= a and code[k].isspace():
            k -= 1
        pc = code[k] if k >= a else ';'
        word = re.search(r'[A-Za-z_]\w*$', code[max(a, k - 24):k + 1]) if (pc.isalnum() or pc == '_') else None
        if pc != '@' and pc != ']' and not (word and word.group(0) not in OC_STMT_WORDS):      # @[…] 배열 · a[i] 첨자 · int a[3] 선언은 건너뛴다
            e = objc_close(code, i, b)
            r = objc_split_send(code[i + 1:e]) if e > 0 else None
            if r:
                out.append((i, r[0], r[1]))
        i += 1


def objc_type(cls, protos):
    """선언에 적힌 타입 → ('class', 이름) 또는 ('id', [프로토콜 …])."""
    if cls in (None, 'id', 'Class', 'instancetype'):
        return ('id', [p for p in OC_IDENT.findall(protos or '')])
    return ('class', cls)


def objc_decl_types(text):
    out = {}
    for m in OC_PTR_DECL.finditer(text):
        out.setdefault(m.group(3), objc_type(m.group(1), m.group(2)))
    for m in OC_ID_DECL.finditer(text):
        out.setdefault(m.group(2), objc_type(None, m.group(1)))
    return out


oc_unit_types = {}      # 유닛 → {이름: 타입}. 메서드 밖에 적힌 선언(@property · ivar · 파일의 변수)과 헤더에서 모은다
oc_file_decls = {}      # 파일 → ({클래스 이름: 그 클래스의 @interface · @implementation 에 적힌 글}, 클래스 밖의 글)
OC_CLASS_BLOCK = re.compile(r'@(?:interface|implementation)\s+([A-Za-z_]\w*)')


def objc_file_decls(rel, code=None, spans=()):
    """파일의 선언 글을 클래스별로 나눈다. 메서드 본문(spans)은 뺀다: 지역 변수는 그 메서드에서만 보고, 남기면 글만 길어진다.
    한 파일에 클래스가 여럿이면 같은 이름의 프로퍼티가 서로 다른 타입일 수 있으므로 클래스마다 따로 모은다."""
    if rel not in oc_file_decls:
        if code is None:
            code = file_info[rel]['code'] if rel in file_info else strip_code(read(rel), 'c')[0]
            spans = sorted((m['a'], m['b'] + 1) for ui in file_info[rel]['units'] for m in units[ui]['members'] if m.get('k', 'func') == 'func') if rel in file_info else ()
        by_class, outside, pos = {}, [], 0
        marks = [(m.start(), m.group(1)) for m in OC_CLASS_BLOCK.finditer(code)]
        ends = [m.end() for m in OC_END.finditer(code)]
        blocks = []
        for start, name in marks:
            end = next((e for e in ends if e > start), len(code))
            blocks.append((start, end, name))
        for start, end, name in blocks:
            if start < pos:
                continue
            outside.append(code[pos:start])
            parts, q = [], start
            for a, b in spans:
                if a >= q and b <= end:
                    parts.append(code[q:a])
                    q = b
            parts.append(code[q:end])
            by_class.setdefault(name, []).append(';'.join(parts))
            pos = end
        outside.append(code[pos:])
        oc_file_decls[rel] = ({k: '\n'.join(v) for k, v in by_class.items()}, '\n'.join(outside))
    return oc_file_decls[rel]


def objc_unit_types(i, u):
    if i not in oc_unit_types:
        cls = u.get('base') or u['name']
        stem, ext = os.path.splitext(u['file'])
        files = [u['file']] + ([stem + '.h'] if ext != '.h' else []) + ([os.path.join(os.path.dirname(u['file']), u['base'] + '.h')] if u.get('base') else [])
        own, shared = [], []
        for f in dict.fromkeys(files):
            if f in file_info or os.path.exists(os.path.join(ROOT, f)):
                by_class, outside = objc_file_decls(f)
                own.append(by_class.get(cls, ''))
                shared.append(outside)
        types = {}
        for t in own + shared:                         # 자기 클래스에 적힌 것이 먼저, 그다음 클래스 밖(파일의 변수)
            for k, v in objc_decl_types(t).items():
                types.setdefault(k, v)
        oc_unit_types[i] = types
    return oc_unit_types[i]


OC_SAME = re.compile(r'(?:class|self|copy|mutableCopy|retain|autorelease|strongSelf)$')      # 받는 쪽을 그대로 돌려주는 메시지
OC_MAKES = re.compile(r'(?:alloc|new|init\w*|shared\w*|default\w*|instance|current\w*|main\w*)(?::|$)')      # 자기 클래스의 인스턴스를 돌려주는 흔한 이름


def objc_returns(i, owner, sel):
    """owner 타입(None 이면 유닛 i 자신)의 메서드 sel 이 돌려주는 타입. 이 지도에 그 메서드가 없으면 None, 같은 타입이면 ''."""
    ns = NS[units[i]['sys']]
    start = [i] if owner is None else [t for t in by_name[ns].get(owner, []) if units[t]['file']]
    cands = list(dict.fromkeys(x for t in start for x in family_of(t)))
    for t in cands + [x for t in cands for x in ancestors_of(t)]:
        for mi in member_names[t].get(sel, []):
            m = re.match(r'[-+]\s*\(\s*' + OC_QUAL + r'([A-Za-z_]\w*)\s*(?:<([^<>]*)>)?', units[t]['members'][mi]['s'])
            if m:
                return '' if m.group(1) in ('instancetype', 'id') and not m.group(2) else objc_type(m.group(1), m.group(2))
    return None


def objc_recv(recv, types, selfs, i):
    """받는 쪽 글 → 대상을 고를 단서. self · sup · type(클래스 이름) · protos(프로토콜) · any(타입 없이 id) · recv(이름만 안다)."""
    r = recv.strip()
    cast = None
    while r.startswith('('):
        e = objc_close(r, 0)
        if e == len(r) - 1:                            # 괄호로 싼 식
            r = r[1:e].strip()
            continue
        if e < 0:
            break
        m = re.match(r'\(\s*' + OC_QUAL + r'([A-Za-z_]\w*)\s*(?:<([^<>]*)>)?[\s*]*\)$', r[:e + 1])
        cast = objc_type(m.group(1), m.group(2)) if m else cast
        r = r[e + 1:].strip()
    if cast and cast[0] == 'class':
        return dict(type=cast[1], recv='')
    if cast and cast[1]:
        return dict(protos=cast[1], recv='')
    if r.startswith('['):
        inner = objc_split_send(r[1:-1]) if r.endswith(']') and objc_close(r, 0) == len(r) - 1 else None
        h = objc_recv(inner[0], types, selfs, i) if inner else None
        if not h or not (h.get('self') or h.get('type')):
            return dict(recv='')
        if OC_SAME.match(inner[1]):
            return h
        ret = objc_returns(i, h.get('type'), inner[1])
        if ret == '' or (ret is None and (h.get('cls') or h.get('self')) and OC_MAKES.match(inner[1])):      # [[Foo alloc] init] · [Foo shared]
            return dict(h, cls=False)
        if ret and ret[0] == 'class':
            return dict(type=ret[1], recv='')
        if ret and ret[1]:
            return dict(protos=ret[1], recv='')
        return dict(recv='')
    if r in selfs:
        return dict(self=True)
    if r == 'super':
        return dict(sup=True)
    names = OC_IDENT.findall(re.sub(r'\([^()]*\)|\[[^\[\]]*\]', '', r))
    if not names:
        return None
    if len(names) == 2 and names[0] in selfs and names[1] == 'class':      # self.class
        return dict(self=True)
    name = names[-1]
    own = len(names) == 1 or (len(names) == 2 and names[0] in selfs)        # x · _x · self.x · self->_x
    t = (types.get(name) or types.get(name.lstrip('_')) or types.get('_' + name)) if own else None
    if t is None and len(names) == 1 and re.match(r'[A-Z]', name):
        return dict(type=name, recv=name, cls=True)    # 클래스 메서드: [Foo make]
    if t is None:
        return dict(recv=name, weak=True)           # 선언을 못 찾았다(물려받은 프레임워크 프로퍼티 등): 이름이 닮은 유닛에만 잇는다
    if t[0] == 'class':
        return dict(type=t[1], recv=name)
    return dict(protos=t[1], recv=name) if t[1] else dict(any=True, recv=name)


def objc_calls(i, u, m):
    """멤버 하나가 보내는 메시지와 @selector 를 엔진이 풀 수 있는 단서로 돌려준다."""
    fi = file_info[u['file']]
    code, a, b = fi['code'], m['a'], m['b'] + 1
    body = code.find('{', a, b)
    if body < 0:
        return []
    text = code[body:b]
    selfs = {'self'}
    for _ in range(2):                                 # weakSelf = self; strongSelf = weakSelf;
        for am in OC_SELF_ALIAS.finditer(text):
            if am.group(2) in selfs:
                selfs.add(am.group(1))
    types = dict(objc_unit_types(i, u))
    for pm in OC_PARAM.finditer(code[a:body]):
        types[pm.group(3)] = objc_type(pm.group(1), pm.group(2))
    types.update(objc_decl_types(text))
    out = []
    for pos, recv, sel in objc_sends(code, body, b):
        hint = objc_recv(recv, types, selfs, i)
        if hint is not None:
            out.append(dict(hint, callee=sel, pos=pos))
    for sm in OC_SELECTOR.finditer(text):
        if not OC_SEL_CHECK.search(text[:sm.start()]):          # 있는지 묻기만 하는 자리는 부르는 것이 아니다
            out.append(dict(self=True, any=True, callee=re.sub(r'\s+', '', sm.group(1)), pos=body + sm.start(), later=True))
    return sorted(out, key=lambda h: h['pos'])


register_language('objc', exts=['.m', '.mm', '.h'], parse=parse_objc, syntax='c', extensions=True, calls=objc_calls)

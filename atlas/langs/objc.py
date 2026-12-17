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
        u['conforms'] = (u['conforms'] or ifaces.get(u.get('base') or u['name'], []))[:5]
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


register_language('objc', exts=['.m', '.mm', '.h'], parse=parse_objc, syntax='c', extensions=True)

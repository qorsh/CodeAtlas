"""분석 엔진 · 화면 잇기. 코드와 화면 파일에 나뉘어 적힌 두 가지를 읽는다.

  1) Android 단추 → 메서드
       레이아웃(res/layout*/*.xml)의 요소와 코드의 뷰 변수를 R.id 로 맞춘다: findViewById · @BindView · 뷰 바인딩 · Kotlin synthetic
       리스너를 다는 꼴: setOnClickListener(this) · (v -> …) · { … } · new View.OnClickListener(){…} · this::save · 리스너를 담은 변수 · 리스너를 돌려주는 메서드
       · 레이아웃의 android:onClick · @OnClick(R.id.x)
       한 onClick 이 여러 단추를 받으면 분기(switch(v.getId()) · when(v.id) · if (v.getId() == R.id.x) · if (v == mSave))를 따라 그 단추의 갈래가 부르는 메서드를 찾는다.
     결과: 메서드에 ui: [[종류, 글, 이벤트, 파일]] (.xib · .storyboard 와 같은 꼴. engine/extras.py)
  2) iOS 화면 전환
       스토리보드의 <segue> 와 코드의 performSegueWithIdentifier: · instantiateViewControllerWithIdentifier:
     결과: 메서드(코드로 넘긴 것)나 유닛(단추에 바로 이은 것)에 nav: [[넘어갈 유닛, 식별자, 방식, 파일]], 그리고 유닛 사이의 'nav' 선

주석 처리한 코드는 읽지 않는다(code · live 는 주석을 지운 글이다). 못 찾은 것은 잇지 않는다: 짐작으로 선을 긋지 않는다.
"""
import xml.etree.ElementTree as _ET

# ───────────────────────────── 1) Android ─────────────────────────────
AU_EVENTS = {'Click': 'onClick', 'LongClick': 'onLongClick', 'CheckedChange': 'onCheckedChanged', 'ItemClick': 'onItemClick', 'MenuItemClick': 'onMenuItemClick'}
AU_SET = re.compile(r'(?:([\w.\])!?]*[\w\])!?])\s*\??\.\s*)?\bsetOn(' + '|'.join(AU_EVENTS) + r')Listener\s*([({])')
AU_NS = '{http://schemas.android.com/apk/res/android}'
AU_ROW_MAX = 40
n_android_ui = 0
au_seen = set()             # 이은 단추: (시스템, 파일, 아이디나 변수 이름, 이벤트)


def au_res_dirs(s):
    """시스템의 res 폴더들: 소스 루트 옆(src/main/java ↔ src/main/res)과 루트 안."""
    out = []
    for r in s.get('roots', []):
        r = r.rstrip('/')
        side = os.path.join(os.path.dirname(r), 'res')
        if os.path.basename(r) in ('java', 'kotlin') and os.path.isdir(os.path.join(ROOT, side)):
            out.append(side)
        for d, dirs, _ in os.walk(os.path.join(ROOT, r)):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            if 'res' in dirs:
                out.append(os.path.relpath(os.path.join(d, 'res'), ROOT))
                dirs.remove('res')
    return list(dict.fromkeys(out))


def au_layouts(s):
    """레이아웃 → ({아이디: (종류, 글, 파일)}, [(레이아웃 이름, 메서드 이름, 종류, 글, 파일)]). 같은 아이디가 여러 파일에 있으면 [(…)] 로 모두 둔다."""
    strings, ids, clicks = {}, defaultdict(list), []
    dirs = au_res_dirs(s)
    files = [(d, rel) for d in dirs for rel in walk(d, ['.xml'])]
    for d, rel in files:
        if os.path.basename(os.path.dirname(rel)) == 'values':
            for m in re.finditer(r'<string\s+name="(\w+)"[^>]*>(.*?)</string>', re.sub(r'<!--.*?-->', '', read(rel), flags=re.S), re.S):
                strings.setdefault(m.group(1), re.sub(r'\s+', ' ', re.sub(r'<[^>]+>|\\n', ' ', m.group(2))).replace("\\'", "'").strip())
    for d, rel in files:
        if not re.match(r'layout|menu', os.path.basename(os.path.dirname(rel))):
            continue
        try:
            root = _ET.parse(os.path.join(ROOT, rel)).getroot()
        except Exception:
            continue
        name = os.path.splitext(os.path.basename(rel))[0]

        def label(node):
            for key in ('text', 'title', 'contentDescription', 'hint'):
                v = node.get(AU_NS + key) or ''
                ref = re.fullmatch(r'@string/(\w+)', v)
                v = strings.get(ref.group(1), '') if ref else '' if v.startswith(('@', '?')) else v
                v = re.sub(r'\s+', ' ', v).strip().strip('"').strip()          # 공백을 살리려고 글 전체를 따옴표로 싼 꼴("  저장")
                if v:
                    return v[:40]
            return ''
        for node in root.iter():
            if not isinstance(node.tag, str):
                continue
            tag = node.tag.split('.')[-1]
            vid = re.fullmatch(r'@\+?id/(\w+)', node.get(AU_NS + 'id') or '')
            # 단추 노릇을 하는 묶음(누를 수 있는 LinearLayout 등)은 글이 안쪽에 있다
            text = label(node) or next((label(x) for x in node.iter() if x is not node and isinstance(x.tag, str) and label(x)), '')
            row = (tag, text, os.path.basename(rel))
            if vid and row not in ids[vid.group(1)]:
                ids[vid.group(1)].append(row)
            fn = node.get(AU_NS + 'onClick') or ''
            fn = re.fullmatch(r'(\w+)|@\{\s*(?:\([^)]*\)\s*->\s*)?(?:[\w.]+(?:\.|::))?(\w+)\s*(?:\(.*\))?\s*\}', fn)
            if fn:
                clicks.append((name, fn.group(1) or fn.group(2), vid.group(1) if vid else '', row))
    return ids, clicks


def au_views(code):
    """파일의 뷰 변수 → R.id 이름. mSave = findViewById(R.id.btn_save) · val save: Button by lazy { findViewById(R.id.save) } · @BindView(R.id.save) Button save"""
    return {k: v[0] for k, v in au_view_info(code).items()}


au_info_memo = {}


def au_view_info(code):
    """뷰 변수 → (R.id 이름, findViewById 를 부른 자리). 자리는 어느 레이아웃의 것인지 가릴 때 쓴다(없으면 -1)."""
    if code in au_info_memo:
        return au_info_memo[code]
    out = {}
    for m in re.finditer(r'\b([A-Za-z_]\w*)\s*(?::\s*[\w.<>?]+\s*)?(?:=|\bby\s+lazy\s*(?:\([^)]*\)\s*)?\{)\s*(?:\(\s*[\w.<>]+\s*\)\s*)?[^;\n={]{0,80}?\bfindViewById\s*(?:<[^<>]*>)?\s*\(\s*(?:[\w.]+\.)?R\.id\.(\w+)', code):
        out.setdefault(m.group(1), {}).setdefault(m.group(2), []).append(code.rfind('findViewById', m.start(), m.end()))
    for m in re.finditer(r'@(?:BindView|ViewById|InjectView)\s*\(\s*(?:[\w.]+\.)?R2?\.id\.(\w+)\s*\)\s*(?:(?:public|protected|private|internal|lateinit|final)\s+)*(?:va[lr]\s+(\w+)|[\w.<>]+\s+(\w+))', code):
        out.setdefault(m.group(2) or m.group(3), {}).setdefault(m.group(1), []).append(-1)
    got = {k: (next(iter(v)), next(iter(v.values()))) for k, v in out.items() if len(v) == 1}       # 한 이름이 여러 아이디를 받으면 어느 것인지 모른다
    if len(au_info_memo) > 64:
        au_info_memo.clear()
    au_info_memo[code] = got
    return got


def au_layout_at(code, at):
    """findViewById 를 부른 자리(at) → 그 뷰가 든 레이아웃의 이름. d.findViewById(…) 면 d 를 만든 레이아웃, 받는 쪽이 없으면 setContentView 의 레이아웃. 모르면 ''."""
    rm = re.search(r'([A-Za-z_]\w*)\s*(?:!!|\?)?\s*\.\s*$', code[max(0, at - 80):at])
    recv = rm.group(1) if rm and rm.group(1) not in ('this', 'super') else ''
    if recv:
        near = [m.group(1) for m in re.finditer(r'(?<![\w.])' + recv + r'\s*(?::\s*[\w.<>?]+\s*)?=(?!=)[^;\n]*?\bR\.layout\.(\w+)', code[:at])]
        near += [m.group(1) for m in re.finditer(r'(?<![\w.])' + recv + r'\s*\.\s*setContentView\s*\(\s*(?:[\w.]+\.)?R\.layout\.(\w+)', code[:at])]
        return near[-1] if near else ''
    got = set(re.findall(r'(?<![\w.])(?:(?:this|super)\s*\.\s*)?setContentView\s*\(\s*(?:[\w.]+\.)?R\.layout\.(\w+)', code))
    return got.pop() if len(got) == 1 else ''


def au_snake(name):
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', name).lower()


def au_close(code, i, end):
    """code[i] 가 여는 괄호일 때 짝이 맞는 닫는 괄호의 자리. ( [ { 를 함께 센다."""
    depth = 0
    for k in range(i, end):
        if code[k] in '([{':
            depth += 1
        elif code[k] in ')]}':
            depth -= 1
            if depth == 0:
                return k
    return end - 1


def au_branches(code, a, b, views):
    """code[a:b] 안의 분기 → {아이디: [(시작, 끝)]}. 조건은 R.id.x 이거나 뷰 변수(v == mSave)다."""
    out = defaultdict(list)
    id_of = lambda txt: [x for x in re.findall(r'\bR2?\.id\.(\w+)', txt)]
    # switch: case R.id.a: case R.id.b: …  (새 문법 case R.id.a, R.id.b -> … 도)
    for sm in re.finditer(r'\bswitch\s*\(', code[a:b]):
        p = au_close(code, a + sm.end() - 1, b)
        o = code.find('{', p, b)
        if o < 0 or code[p + 1:o].strip():
            continue
        e, k, marks = au_close(code, o, b), o + 1, []
        depth = 0
        while k < e:                                  # 이 switch 바로 아래의 case · default 자리만 모은다(안쪽 switch 의 것은 빼고)
            c = code[k]
            if c in '([{':
                depth += 1
            elif c in ')]}':
                depth -= 1
            elif depth == 0 and c in 'cd' and not (code[k - 1].isalnum() or code[k - 1] in '_.'):
                m = re.compile(r'(?:case\s+([^:;{}]*?)|default)\s*(:(?!:)|->)').match(code, k, e)
                if m:
                    marks.append((k, m.end(), id_of(m.group(1) or ''), m.group(2)))
                    k = m.end()
                    continue
            k += 1
        for n, (_, bs, ids, sep) in enumerate(marks):
            stop = n + 1
            be = marks[stop][0] if stop < len(marks) else e
            while sep == ':' and stop < len(marks) and not re.search(r'\b(?:break|return|throw|continue)\b', code[bs:be]):      # 멈추지 않고 다음 갈래로 흘러내린다
                stop += 1
                be = marks[stop][0] if stop < len(marks) else e
            for x in ids:
                out[x].append((bs, be))
    # when (Kotlin)
    for wm in re.finditer(r'\bwhen\s*(\([^{}]*?\))?\s*\{', code[a:b]):
        o = a + wm.end() - 1
        e = au_close(code, o, b)
        k = o + 1
        while k < e:
            m = re.compile(r'\s*([^{}\n]*?(?:,\s*[^{}\n]*?)*)\s*->\s*').match(code, k, e)
            if not m:
                nl = code.find('\n', k, e)
                k = e if nl < 0 else nl + 1
                continue
            bs = m.end()
            be = au_close(code, bs, e) + 1 if code[bs:bs + 1] == '{' else min(statement_end(code, bs), e)
            for x in id_of(m.group(1)) + [views[t] for t in re.findall(r'[A-Za-z_]\w*', re.sub(r'\bR2?\.id\.\w+', '', m.group(1))) if t in views and wm.group(1)]:
                out[x].append((bs, be))
            k = max(be, k + 1)
    # if (v.getId() == R.id.a || …) · if (v == mSave) · if (v.equals(mSave))
    for im in re.finditer(r'\bif\s*\(', code[a:b]):
        o = a + im.end() - 1
        p = au_close(code, o, b)
        cond = code[o + 1:p]
        ids = [] if re.search(r'!=|!\s*[\w.]+equals', cond) else re.findall(r'(?:==\s*(?:[\w.]+\.)?R2?\.id\.|\bR2?\.id\.(?=\w+\s*==))(\w+)', cond)
        if not re.search(r'!=|!\s*[\w.]+equals', cond):
            ids += [views[t] for x, y in re.findall(r'\b(\w+)\s*={2,3}\s*(\w+)\b(?!\s*[.(])', cond) for t in (x, y) if t in views]
            ids += [views[t] for t in re.findall(r'\.equals\(\s*(\w+)\s*\)', cond) if t in views]
        if not ids:
            continue
        bs = p + 1
        while bs < b and code[bs].isspace():
            bs += 1
        semi = code.find(';', bs, b)
        be = au_close(code, bs, b) + 1 if code[bs:bs + 1] == '{' else semi + 1 if semi >= 0 else min(statement_end(code, bs), b)
        for x in ids:
            out[x].append((bs, be))
    return out


AU_CALL = re.compile(r'(?<![\w.])(?:((?:\w+\s*\.\s*)*\w+)\s*(?:\?|!!)?\s*(?:\.|::)\s*)?([A-Za-z_]\w*)\s*(?=\()|(?:([A-Za-z_][\w.]*)\s*)?::\s*([A-Za-z_]\w*)')
AU_SKIP = {'if', 'for', 'while', 'switch', 'when', 'catch', 'return', 'super', 'this', 'synchronized', 'new', 'findViewById', 'getId', 'onClick'}


def au_arity(t, tm):
    """메서드 선언의 매개변수 수. 읽지 못하면 None."""
    text = units[t]['members'][tm].get('s') or ''
    p = text.find('(')
    if p < 0:
        return None
    inner = text[p + 1:close_paren(text, p)].strip()
    return au_count(inner) if inner else 0


def au_count(inner):
    depth = n = 0
    for c in inner:
        depth += (c in '([{<') - (c in ')]}>')
        n += c == ',' and depth <= 0
    return n + 1


def au_overload(hit, name, code, p):
    """이름이 같은 메서드가 여럿이면 넘기는 인자의 수로 고른다. code[p] 는 여는 괄호다. 가려지지 않으면 처음 것을 그대로 쓴다."""
    same = member_names[hit[0]].get(name, [])
    if len(same) < 2 or code[p:p + 1] != '(':
        return hit
    inner = code[p + 1:au_close(code, p, min(len(code), p + 2000))].strip()
    n = au_count(inner.replace('->', '')) if inner else 0
    fit = [tm for tm in same if au_arity(hit[0], tm) == n]
    return (hit[0], fit[0]) if len(fit) == 1 or fit and hit[1] not in fit else hit


def au_targets(i, mi, code, a, b):
    """code[a:b] 가 부르는, 이 지도에 있는 메서드들. 자기 유닛 · 조상의 메서드와, 엔진이 이미 이어 둔 호출(m['c'])의 이름으로 찾는다."""
    known = {}
    if mi is not None:
        for t, tm in units[i]['members'][mi].get('c', []):
            known.setdefault(units[t]['members'][tm]['n'].split('.')[-1], (t, tm))
    out = []
    for m in AU_CALL.finditer(code, a, b):
        recv, name = (m.group(1) or '', m.group(2)) if m.group(2) else (m.group(3) or '', m.group(4))
        if name in AU_SKIP or re.search(r'\bnew\s+$', code[max(a, m.start() - 8):m.start()]) or re.search(r'\bfun\s+$|\bvoid\s+$', code[max(a, m.start() - 8):m.start()]):
            continue
        last = recv.replace(' ', '').split('.')[-1]
        hit = None
        if last in ('', 'this', 'super', units[i]['name'].split('+')[0]):
            hit = first_member([i] + [x for x in family_of(i) if x != i] + ancestors_of(i), name, (i, mi))
        hit = hit or (known.get(name) if last or name in known else None)
        if hit is None and last and mi is None:       # 필드에 둔 리스너 안: 엔진이 호출을 이어 두지 않은 자리다. 받는 쪽 이름이 유닛 이름을 담고 있을 때만
            r = norm(last)
            cands = [t for t in units[i]['refs'] if isinstance(t, int) and units[t]['file'] and name in member_names[t] and len(r) > 3 and (r in norm(units[t]['name']) or norm(units[t]['name']) in r)]
            hit = (cands[0], member_names[cands[0]][name][0]) if len(cands) == 1 else None
        if hit:
            hit = au_overload(hit, name, code, m.end()) if m.group(2) else hit
            if hit not in out:
                out.append(hit)
    # 자기 화면의 메서드를 부르면 그것이 단추가 하는 일이다. 곁에서 부르는 날짜 · 저장 도구에는 단추를 적지 않는다. 자기 것이 없으면(뷰모델 · 프레젠터) 남의 것을 쓴다
    kin = {i} | set(family_of(i)) | set(ancestors_of(i))
    return [h for h in out if h[0] in kin] or [h for h in out if units[h[0]]['kind'] not in ('util', 'model', 'config')]


def au_put(t, tm, row):
    ui = units[t]['members'][tm].setdefault('ui', [])
    if row not in ui and len(ui) < AU_ROW_MAX:
        ui.append(row)


def au_wire(s, i, vid, name, event, rows, holder, spans, code, mi):
    """단추 하나를 잇는다. holder: 이벤트를 받는 메서드(onClick 등) 또는 None, spans: 이 단추를 눌렀을 때 도는 코드의 구간(그 코드가 든 유닛 · 멤버와 함께).
    구간이 부르는 메서드가 있으면 거기에, 그리고 이벤트를 받는 메서드에 단추를 적는다."""
    global n_android_ui
    hits = [h for a, b in spans for h in au_targets(i, mi, code, a, b)]
    if holder and holder not in hits:
        hits.append(holder)
    if not hits:
        return False
    row = list(rows[0]) if rows else ['', '', '']
    row = [row[0] or 'view', row[1] or (vid or name), event, row[2]]
    for t, tm in hits:
        au_put(t, tm, row)
    key = (s['id'], units[i]['file'], vid or name, event)
    if key not in au_seen:
        au_seen.add(key)
        n_android_ui += 1
    return True


def au_handler(i, prefix, method):
    """유닛 i 에서 이벤트를 받는 메서드: 같은 안쪽 클래스의 것 → 그 유닛의 것 → 조상의 것."""
    for mi in member_names[i].get(method, []):
        if units[i]['members'][mi]['n'] == prefix + method:
            return i, mi
    own = [mi for mi in member_names[i].get(method, []) if units[i]['members'][mi]['n'] == method]
    return (i, own[0]) if own else first_member([x for x in family_of(i) if x != i] + ancestors_of(i), method)


def au_system(s):
    ids, clicks = au_layouts(s)
    mine = [i for i, u in enumerate(units) if u['sys'] == s['id'] and u['file'] and not is_schema(u) and u['ranges']]

    used_memo, branch_memo = {}, {}
    flat = lambda x: (x if isinstance(x, str) else x[0] or x[1]).replace('_', '').lower()      # activity_soup = ActivitySoup(Binding)
    in_layout = {}                                                  # 아이디 → {레이아웃: [요소]}. 여러 레이아웃에 있는 아이디만
    for vid, rows in ids.items():
        by = {}
        for r in rows:
            by.setdefault(flat(r[2][:-4]), []).append(r)
        if len(by) > 1:
            in_layout[vid] = by

    def layouts_used(code):
        """이 파일이 쓰는 레이아웃의 이름들: R.layout.x 와 XBinding. 파일마다 한 번만 모은다."""
        if code not in used_memo:
            used_memo[code] = set(map(flat, re.findall(r'\bR\.layout\.(\w+)|\b([A-Z]\w*)Binding\b', code)))
        return used_memo[code]

    def rows_of(vid, code, ats=()):
        """아이디의 레이아웃 요소. 같은 아이디가 여러 레이아웃에 있으면 그 뷰를 찾은 자리(ats)의 레이아웃 → 이 파일이 쓰는 레이아웃의 것. 그래도 여럿이면 글과 파일을 비운다."""
        rows = ids.get(vid, [])
        by = in_layout.get(vid)
        if not by:
            return rows
        at = {au_layout_at(code, x) for x in ats if x >= 0}
        used = set(map(flat, at)) if len(at) == 1 and '' not in at else layouts_used(code)
        near = [x for x in used if x in by]
        if len(near) == 1:
            return by[near[0]]
        rows = [r for x in near for r in by[x]] or rows
        same = {(r[0], r[1]) for r in rows}
        return [(*same.pop(), '')] if len(same) == 1 else [(rows[0][0] if len({r[0] for r in rows}) == 1 else '', '', '')]

    def branches_in(t, tm, code):
        if (t, tm) not in branch_memo:
            m = units[t]['members'][tm]
            branch_memo[(t, tm)] = au_branches(code, m['a'], m['b'] + 1, au_views(code))
        return branch_memo[(t, tm)]

    def follow(i, holder, vid, code):
        """이벤트를 받는 메서드 안에서 이 아이디의 갈래. 없으면 그 뷰를 그대로 넘겨받는 메서드(handle(v))까지 한 겹 더 본다."""
        t, tm = holder
        for depth in range(2):
            m, fi = units[t]['members'][tm], file_info[units[t]['file']]
            got = branches_in(t, tm, fi['code']).get(vid)
            if got:
                return t, tm, fi['code'], got
            pm = re.search(r'\(\s*(?:final\s+)?(?:\w+\s+(\w+)|(\w+)\s*:\s*\w+\??)\s*[,)]', fi['code'][m['a']:m['b'] + 1])
            var = pm and (pm.group(1) or pm.group(2))
            nxt = next((x for x in m.get('c', []) if var and x[0] == t and re.search(r'\b' + re.escape(units[t]['members'][x[1]]['n'].split('.')[-1]) + r'\s*\(\s*' + var + r'\s*[,)]', fi['code'][m['a']:m['b'] + 1])), None)
            if not nxt:
                break
            t, tm = nxt
        return None
    for i in mine:
        u, fi = units[i], file_info[units[i]['file']]
        code = fi['code']
        if 'Listener' not in code and '@OnClick' not in code:
            continue
        views, seen_at, wired, loose = au_views(code), au_view_info(code), set(), False
        for ra, rb in u['ranges']:
            for m in AU_SET.finditer(code, ra, rb + 1):
                recv, event = re.sub(r'[!?\s]', '', m.group(1) or ''), AU_EVENTS[m.group(2)]
                # findViewById(R.id.x).setOnClickListener(…) 는 받는 쪽이 호출이다: 바로 앞 식에서 아이디를 읽는다
                direct = re.search(r'findViewById\s*(?:<[^<>]*>)?\s*\(\s*(?:[\w.]+\.)?R\.id\.(\w+)\s*\)\s*(?:!!|\?)?\s*\.\s*$', code[max(ra, m.start() - 160):m.start(2) - 5])
                if not recv:                                        # b.save.apply { setOnClickListener { … } }: 블록을 연 뷰가 받는 쪽이다
                    ap = re.search(r'([\w.]+)\s*(?:!!|\?)?\s*\.\s*(?:apply|run)\s*\{[^{}]*$|\bwith\s*\(\s*([\w.]+)\s*\)\s*\{[^{}]*$', code[max(ra, m.start() - 300):m.start()])
                    recv = ap and (ap.group(1) or ap.group(2)) or ''
                last = recv.split('.')[-1] if re.fullmatch(r'[\w.]+', recv) else ''
                vid = direct.group(1) if direct else views.get(last) or next((x for x in (last, au_snake(last)) if x in ids), '')
                if not vid and not last:
                    loose = True
                    continue
                if last and not vid and last in ('builder', 'this', 'dialog'):
                    continue
                o = m.end() - 1
                e = au_close(code, o, rb + 1)
                a, arg = o + 1, code[o + 1:e].strip()
                mi = member_at(u, m.start())
                own = units[i]['members'][mi]['n'] if mi is not None else ''
                prefix = own.rsplit('.', 1)[0] + '.' if '.' in own else ''
                ats = [code.rfind('findViewById', ra, m.start(2))] if direct else seen_at[last][1] if last in seen_at else ()
                rows = rows_of(vid, code, ats) if vid else []
                holder, spans, where = None, [], (i, mi, code)
                if m.group(3) == '{' or re.match(r'\{|(?:\(\s*\w*(?:\s*,\s*\w+)*\s*\)|\w+)\s*->|new\s+[\w.]+\s*\([^()]*\)\s*\{|object\s*:', arg):       # 람다 · 익명 클래스: 그 안이 곧 할 일이다
                    spans = au_branches(code, a, e, views).get(vid) or [(a, e)]
                    holder = (i, mi) if mi is not None and not au_targets(i, mi, code, a, e) else None      # 부르는 메서드가 없으면(finish() 뿐인 단추) 리스너를 단 메서드에 적는다
                elif '::' in arg:
                    spans = [(a, e)]
                elif arg == 'this' or re.fullmatch(r'this@\w+|\w+\.this', arg):
                    holder = au_handler(i, prefix if arg == 'this' else '', event)
                elif re.fullmatch(r'(?:this\.)?\w+', arg):          # 리스너를 담은 변수: 만든 자리의 블록을 본다. 뷰모델 같은 다른 객체면 그 타입의 onClick
                    v = arg.split('.')[-1]
                    d = re.search(r'\b' + re.escape(v) + r'\s*(?::\s*[\w.]+\s*)?=\s*(?:new\s+[\w.]+\s*\([^()]*\)\s*\{|object\s*:[^{]*\{|(?:[\w.]*OnClickListener\s*)?\{|\(?\s*\w+\s*\)?\s*->)', code)
                    if d:
                        q = d.end() - 1
                        z = au_close(code, q, len(code)) if code[q] == '{' else statement_end(code, d.end())
                        dm = member_at(u, d.start())
                        where = (i, dm, code)
                        spans = au_branches(code, q, z, views).get(vid) or ([] if re.search(r'\bR2?\.id\.', code[q:z]) else [(q, z)])
                        holder = (i, mi) if mi is not None and not [x for p in spans for x in au_targets(i, dm, code, *p)] else None
                    else:
                        td = re.search(r'\b([A-Z]\w*)\s+' + re.escape(v) + r'\b|\b' + re.escape(v) + r'\s*(?::\s*|=\s*(?:new\s+)?)([A-Z]\w*)', code)
                        typ = td and (td.group(1) or td.group(2))
                        holder = next((h for t in by_name[NS[s['id']]].get(typ or '', []) if units[t]['file'] for h in [au_handler(t, '', event)] if h), None)
                elif re.match(r'(?:new\s+)?[A-Z]\w*\s*\(', arg):    # 따로 만든 리스너 클래스: new SaveListener(this)
                    typ = re.match(r'(?:new\s+)?(\w+)', arg).group(1)
                    inner = next(((i, k) for k in member_names[i].get(event, []) if units[i]['members'][k]['n'].endswith(typ + '.' + event)), None)
                    holder = inner or next((h for t in by_name[NS[s['id']]].get(typ, []) if units[t]['file'] for h in [au_handler(t, '', event)] if h), None)
                else:                                               # 리스너를 돌려주는 메서드: builder.saveListener()
                    spans = [(a, e)]
                if holder and not spans and vid:
                    got = follow(i, holder, vid, code)
                    if got:
                        where, spans = (got[0], got[1], got[2]), got[3]
                if au_wire(s, i, vid, last, event, rows, holder, spans, where[2], where[1]) if where[0] == i else au_wire(s, where[0], vid, last, event, rows, holder, spans, where[2], where[1]):
                    wired.add(vid or last)
        for mi, m in enumerate(u['members']):
            for an in m.get('anns', []):                            # ButterKnife @OnClick({R.id.a, R.id.b})
                ev = re.fullmatch(r'On(Click|LongClick|CheckedChanged|ItemClick)', an['name'].split('.')[-1])
                for vid in re.findall(r'\bR2?\.id\.(\w+)', an['raw']) if ev else []:
                    got = au_branches(code, m['a'], m['b'] + 1, views).get(vid, [])
                    au_wire(s, i, vid, '', 'on' + ev.group(1), rows_of(vid, code), (i, mi), got, code, mi)
        if loose:                                                   # 아이디를 배열로 돌며 단 것: 어느 단추인지는 onClick 의 갈래가 알려 준다
            h = au_handler(i, '', 'onClick')
            if h and h[0] == i:
                m = u['members'][h[1]]
                for vid, spans in au_branches(code, m['a'], m['b'] + 1, views).items():
                    if vid not in wired:
                        au_wire(s, i, vid, '', 'onClick', rows_of(vid, code), h, spans, code, h[1])
    by_fn = defaultdict(list)
    for i in mine if clicks else ():
        for fn in member_names[i]:
            by_fn[fn].append(i)
    for layout, fn, vid, row in clicks:                             # 레이아웃의 android:onClick: 그 레이아웃을 쓰는 화면의 메서드
        having = by_fn.get(fn, [])
        users = [i for i in having if flat(layout) in layouts_used(file_info[units[i]['file']]['code'])]
        pick = users or (having if len(having) == 1 else [])
        for i in pick:
            mi = member_names[i][fn][0]
            m, code = units[i]['members'][mi], file_info[units[i]['file']]['code']
            got = branches_in(i, mi, code).get(vid, []) if vid else []
            au_wire(s, i, vid, fn, 'onClick', [row], (i, mi), got, code, mi)


for s in SYSTEMS:
    if s['lang'] in ('java', 'kotlin') and au_res_dirs(s):
        au_system(s)

# ───────────────────────────── 2) iOS 화면 전환 ─────────────────────────────
nav_edges = Counter()       # (유닛, 유닛) → 넘어가는 길의 수
n_segue = Counter()         # code: 코드가 이름으로 부른 segue · board: 단추에 바로 이은 segue · open: 스토리보드에서 화면을 만들어 여는 것


def sb_read(path):
    """스토리보드 하나 → (화면 id → 정보, 첫 화면 id, [segue]). 읽지 못하면 빈 것."""
    try:
        root = _ET.parse(path).getroot()
    except Exception:
        return {}, '', []
    scenes, segues = {}, []
    for sc in root.iter('scene'):
        objs = sc.find('objects')
        vc = next((x for x in (objs if objs is not None else []) if x.get('sceneMemberID') == 'viewController'), None)
        if vc is None:
            continue
        info = dict(id=vc.get('id'), cls=vc.get('customClass') or '', tag=vc.tag, name=vc.get('storyboardIdentifier') or '', kids=[],
                    ref=(vc.get('storyboardName') or '', vc.get('referencedIdentifier') or '') if vc.tag == 'viewControllerPlaceholder' else None)
        scenes[info['id']] = info
        for node in objs.iter():
            for seg in (node.find('connections').findall('segue') if node.find('connections') is not None else []):
                if seg.get('kind') == 'relationship':
                    info['kids'].append(seg.get('destination'))
                elif seg.get('kind') != 'unwind':
                    segues.append(dict(src=vc.get('id'), dst=seg.get('destination'), id=seg.get('identifier') or '', kind=seg.get('kind') or '',
                                       by='' if node is vc else node.tag, label='' if node is vc else ib_label(node)))
    return scenes, root.get('initialViewController') or '', segues


def sb_units(sid, cls):
    return [t for t in by_name[NS[sid]].get(cls, []) if units[t]['file'] and units[t]['sys'] == sid and units[t].get('decl') != 'extension'][:1] if cls else []


def nav_add(u, mi, t, label, kind, rel):
    row = [t, label, kind, os.path.basename(rel)]
    lst = (units[u] if mi is None else units[u]['members'][mi]).setdefault('nav', [])
    if row in lst:
        return False
    lst.append(row)
    if t != u:
        nav_edges[(u, t)] += 1
    return True


def nav_system(s):
    boards = {}
    for root in s['roots']:
        for rel in walk(root, ['.storyboard']):
            boards[rel] = (rel, *sb_read(os.path.join(ROOT, rel)))
    if not boards:
        return
    called = defaultdict(list)                                     # 스토리보드 이름 → 파일들. 폴더가 다른 같은 이름의 파일도, 언어마다 둔 사본(ko.lproj)도 있다
    for rel in boards:
        called[os.path.splitext(os.path.basename(rel))[0]].append(rel)

    def screens(board, vid, depth=0):
        """화면 id → 실제로 보이는 화면의 클래스 유닛들. 내비게이션 · 탭 컨트롤러면 그 안의 첫 화면으로, 다른 스토리보드를 가리키면 거기로 따라간다."""
        rel, scenes, first, _ = boards[board]
        x = scenes.get(vid)
        if not x or depth > 5:
            return []
        if x['ref']:
            outs = []
            for other in called.get(x['ref'][0], []) if x['ref'][0] else [board]:
                named = next((k for k, v in boards[other][1].items() if v['name'] == x['ref'][1]), '') if x['ref'][1] else boards[other][2]
                outs.append(screens(other, named, depth + 1))
            outs = [o for o in outs if o]
            return outs[0] if outs and all(set(o) == set(outs[0]) for o in outs) else []      # 같은 이름의 스토리보드들이 서로 다른 화면을 가리키면 모른다
        own = sb_units(s['id'], x['cls'])
        inner = [t for k in x['kids'] for t in screens(board, k, depth + 1)]
        return inner or own if x['tag'] in ('navigationController', 'tabBarController', 'splitViewController') else own
    named, opens, homes = defaultdict(list), defaultdict(list), defaultdict(set)      # (유닛, segue 이름) → [(대상, 방식, 파일)] · 화면 이름 → [(대상, 파일)] · 유닛 → 그 화면이 든 파일들
    for b, (rel, scenes, first, segues) in boards.items():
        for vid, x in scenes.items():
            for t in sb_units(s['id'], x['cls']):
                homes[t].add(rel)
            if x['name']:
                opens[x['name']] += [(t, rel) for t in screens(b, vid)]
        for g in segues:
            src = sb_units(s['id'], scenes[g['src']]['cls'])
            for t in screens(b, g['dst']):
                for a in src:
                    if g['id']:
                        named[(a, g['id'])].append((t, g['kind'], rel, bool(g['by'])))
                    if g['by'] or not g['id']:                     # 단추나 셀에 바로 이은 segue: 코드를 거치지 않는다
                        n_segue['board'] += nav_add(a, None, t, g['label'] or g['id'], g['kind'], rel)

    def lit_arg(fi, a, e):
        """식별자 인자: 문자열이거나, 문자열 하나를 담은 상수 이름."""
        txt = fi['live'][a:e].strip()
        m = re.fullmatch(r'@?"([^"\\]+)"', txt)
        if m:
            return m.group(1)
        if fi['lang'] == 'objc':
            v = oc_eval(txt, lambda n: (_oc_consts()[n], lambda _: None) if n in _oc_consts() else None)
            return v if v and _OC_UNK not in v else ''
        name = txt.split('.')[-1] if re.fullmatch(r'[\w.]+', txt) else ''
        if name not in swift_const and name:
            swift_const[name] = {x for text in swift_text for x in re.findall(r'\b(?:let|case)\s+' + re.escape(name) + r'\s*(?::\s*String\s*)?=\s*"([^"\\]+)"', text)}
        got = swift_const.get(name, ())
        return next(iter(got)) if len(got) == 1 else ''

    def only(hits):
        """대상이 하나로 모이면 그것들, 여럿이면 모르는 것이다."""
        return hits if len({h[0] for h in hits}) == 1 else []

    def board_of(fi, u, mi, p, objc):
        """instantiate… 를 부른 스토리보드의 파일들. 이름을 적어 만든 것은 그 이름의 것, self.storyboard 는 자기 화면이 든 것. 모르면 None."""
        code, live = fi['code'], fi['live']
        start = max(code.rfind(c, 0, p) for c in ';{}')
        made = r'\bstoryboardWithName\s*:\s*' if objc else r'\bUIStoryboard\s*(?:\.\s*init\s*)?\(\s*name\s*:\s*'

        def named_in(a, b):
            ms = list(re.finditer(made, live[a:b]))          # code 에서는 문자열이 공백이라 이름까지 지나친다
            if not ms:
                return None
            x = a + ms[-1].end()
            q = re.compile(r'@?"[^"\n]*"|[\w.]+').match(live, x)
            return set(called.get(lit_arg(fi, x, q.end()), [])) if q else set()
        got = named_in(start + 1, p)
        if got is not None:
            return got
        var = re.search(r'\[\s*(?:self\s*\.\s*)?(\w+)\s*$' if objc else r'(\w+)\s*[?!]?\s*\.\s*$', code[start + 1:p])
        var = var.group(1) if var else ''
        if var in ('storyboard', '_storyboard') or re.search(r'\[\s*self\s+storyboard\s*\]\s*$', code[start + 1:p]):
            return set().union(*(homes[x] for x in [u] + list(family_of(u)))) or None
        if var:
            sets = [m for m in re.finditer(r'\b' + var + r'\s*(?::\s*\w+\s*)?=(?!=)[^;\n]*', code)]
            lo = units[u]['members'][mi]['a']
            mine = [m for m in sets if lo <= m.start() < p][-1:]
            if not mine and len(sets) == 1 and not (member_at(units[u], sets[0].start()) is not None and re.search(r'(?:\b(?:let|var)|\*)\s*$', code[:sets[0].start()][-12:])):
                mine = sets                                        # 멤버 변수에 담아 둔 것. 다른 메서드의 지역 변수는 이름이 같아도 남이다
            if mine:
                got = named_in(*mine[0].span())
                if got is None and re.search(r'\bself\s*[. ]\s*storyboard\b|=\s*storyboard\b', mine[0].group(0)):
                    got = homes[u] or None
                return got
        return None
    swift_text = [f['live'] for f in file_info.values() if f['lang'] == 'swift']
    swift_const = {}
    below = defaultdict(set)                                       # 조상 → 자손: 부모 화면에서 자식 화면의 segue 를 부르는 것도 잇는다
    for t in {a for a, _ in named}:
        for x in ancestors_of(t):
            below[x].add(t)
    for i, u in enumerate(units):
        if u['sys'] != s['id'] or not u['file'] or is_schema(u):
            continue
        fi = file_info[u['file']]
        if 'WithIdentifier' not in fi['code'] and 'withIdentifier' not in fi['code'] and 'identifier' not in fi['code']:
            continue
        ends = dict(fi['strings'])
        me = list(family_of(i)) + ancestors_of(i)
        kin = set(me) | below[i]
        for a, b in u['ranges']:
            for m in re.finditer(r'\bperformSegueWithIdentifier\s*:|\bperformSegue\s*\(\s*withIdentifier\s*:|\binstantiateViewControllerWithIdentifier\s*:|\binstantiateViewController\s*\(\s*(?:withIdentifier|identifier)\s*:', fi['code'][a:b + 1]):
                p, e, depth = a + m.end(), a + m.end(), 0
                while e < b:
                    if e in ends:                                 # 문자열은 통째로 건너뛴다
                        e = ends[e]
                        continue
                    if depth == 0 and (fi['code'][e] in ',)]' or re.match(r'\s+\w+\s*:', fi['code'][e:e + 40])):
                        break
                    depth += (fi['code'][e] in '([{') - (fi['code'][e] in ')]}')
                    e += 1
                name, mi = lit_arg(fi, p, e), member_at(u, p)
                if not name or mi is None:
                    continue
                if 'Segue' in m.group(0):
                    hits = [h for x in sorted(kin, key=lambda x: (x not in me, x)) for h in only(named.get((x, name), []))]
                    if not hits and not any((x, name) in named for x in kin):      # 다른 화면의 segue 를 대신 부르는 것: 그 이름이 하나뿐일 때만
                        every = {(h[0], h[1], h[2]) for (x, n), v in named.items() if n == name for h in v}
                        hits = [(*h, False) for h in every] if len({h[0] for h in every}) == 1 else []
                    for t, kind, rel, _ in dict.fromkeys(hits):
                        nav_add(i, mi, t, name, kind, rel)
                    n_segue['code'] += bool(hits)
                else:
                    here, hits = board_of(fi, i, mi, a + m.start(), fi['lang'] == 'objc'), opens.get(name, [])
                    hits = only([h for h in hits if here is None or h[1] in here])      # 어느 스토리보드인지 모르면 그 이름이 가리키는 화면이 하나뿐일 때만
                    for t, rel in dict.fromkeys(hits):
                        nav_add(i, mi, t, name, 'open', rel)
                    n_segue['open'] += bool(hits)


for s in SYSTEMS:
    if s['lang'] in IB_LANGS:
        nav_system(s)

"""분석 엔진 · 부가 정보: 주석 속 타 플랫폼 이름, 관련 테스트, 문자열 단서(화면 문구·오류 코드)."""
# 3-4) 주석에 `이름` 꼴로 적힌 식별자. 다른 플랫폼의 대응 구현을 가리키는지는 연결 단계에서 가린다.
mirror_toks = {}
for i, u in enumerate(units):
    if not u['file'] or is_schema(u):
        continue
    fi = file_info[u['file']]
    text = u['doc'] + ' ' + ' '.join(fi['src'][a:b] for a, b in fi['comments'] if any(ra <= a <= rb for ra, rb in u['ranges']))
    toks = sorted(set(re.findall(r'`([A-Za-z_][\w.\-+]*)', text)))
    if toks:
        mirror_toks[i] = toks

# ───────────────────────────── 4) 테스트 연결 ─────────────────────────────
for sys_id, root, ext in TEST_ROOTS:
    for rel in walk(root, [ext]):
        text = read(rel)
        toks = set(IDENT.findall(text))
        base = os.path.basename(rel)
        for i, u in enumerate(units):
            if not u['file'] or is_schema(u):
                continue
            hit = u['name'].split('+')[0] in toks if ext != '.js' else (
                u['name'] in toks or re.search(r'/' + re.escape(re.sub(r'\.ts$', '', os.path.basename(u['file']))) + r"['\"]", text) is not None)
            if hit and len(u['name']) > 4:
                u['tests'].append(base)

# ───────────────────────────── 4-1) 화면 파일의 동작 연결 ─────────────────────────────
# Interface Builder 파일(.xib · .storyboard)은 "어느 단추가 어느 메서드를 부르는가"를 코드 밖에 적어 둔다.
#   <button …><state key="normal" title="확인"/><connections><action selector="confirm:" destination="ID" eventType="touchUpInside"/></connections></button>
# destination 은 같은 파일 안의 id 이고, 그 id 를 가진 요소의 customClass 가 메서드의 주인이다. 그 메서드에 ui: [[종류, 글, 이벤트, 파일]] 를 붙인다.
# 코드에서 연결한 것(addTarget:action: · @selector)은 호출로 읽는다(langs/objc.py).
IB_LANGS = {'objc', 'swift'}
IB_TITLE_TAGS = ('state', 'buttonConfiguration', 'attributedString')


def ib_label(node):
    """요소에 적힌 글: title · text · 평소 상태의 title."""
    for key in ('title', 'text', 'placeholder'):
        if node.get(key):
            return node.get(key)
    for ch in node:
        if ch.tag in IB_TITLE_TAGS and ch.get('title'):
            return ch.get('title')
    for ch in node.iter('segment'):
        if ch.get('title'):
            return ch.get('title')
    return ''


def ib_actions(path):
    """화면 파일 하나 → [(주인 클래스, 셀렉터, 요소 종류, 글, 이벤트)]. 읽지 못하는 파일은 건너뛴다."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return []
    owner, out = {}, []
    for node in root.iter():
        if node.get('id') and node.get('customClass'):
            owner[node.get('id')] = node.get('customClass')
    for node in root.iter():
        con = node.find('connections')
        if con is None:
            continue
        for act in con.findall('action'):
            cls = owner.get(act.get('destination') or '')
            if cls and act.get('selector'):
                out.append((cls, act.get('selector'), node.tag, re.sub(r'\s+', ' ', ib_label(node)).strip()[:40], act.get('eventType') or ''))
    return out


n_ui = 0
for s in SYSTEMS:
    if s['lang'] not in IB_LANGS:
        continue
    for root in s['roots']:
        for rel in walk(root, ['.xib', '.storyboard']):
            for cls, sel, tag, label, event in ib_actions(os.path.join(ROOT, rel)):
                done = False
                for t in by_name[NS[s['id']]].get(cls, []):
                    if not units[t]['file'] or units[t]['sys'] != s['id']:
                        continue
                    for x in family_of(t):
                        # Objective-C 는 셀렉터가 곧 메서드 이름이고, Swift 는 첫 낱말이 함수 이름이다 (confirm: ↔ func confirm(_ sender:))
                        first = sel.split(':')[0]       # Swift: didTapWithSender: ↔ func didTap(sender:) · confirm: ↔ func confirm(_:)
                        for mi in member_names[x].get(sel, []) or ((member_names[x].get(first, []) or member_names[x].get(re.sub(r'With[A-Z]\w*$', '', first), [])) if s['lang'] == 'swift' else []):
                            ui = units[x]['members'][mi].setdefault('ui', [])
                            row = [tag, label, event, os.path.basename(rel)]
                            if row not in ui and len(ui) < 6:
                                ui.append(row)
                                n_ui += 1
                            done = True
                        if done:
                            break
                    if done:
                        break

# ───────────────────────────── 5) 문자열 단서 ─────────────────────────────
# 화면 문구(한글), 오류 코드, 설정 키처럼 문의 내용과 바로 맞닿는 문자열만 골라 담는다. 코드 본문은 담지 않는다.
HANGUL = re.compile(r'[가-힣]')
IDENT_LIT = re.compile(r'^[A-Za-z][A-Za-z0-9]*(?:[_.\-:/][A-Za-z0-9]+)+$')
CONST_LIT = re.compile(r'^[A-Z][A-Z0-9_]{5,}$')
NOISE_LIT = re.compile(r'^(application|text|image|multipart|audio|video)/|^(Content|Accept|Cache|User|X-Forwarded|If)-|^(utf-8|UTF-8|en_US_POSIX|no-store|no-cache|no-referrer|keep-alive)$|yyyy|^[a-z]+\.[a-z]{2,4}$')
SECRETISH = re.compile(r'[A-Za-z0-9+/=_\-]{28,}|@[\w-]+\.|://[^/]*:[^/]*@')


# 문자열이 놓인 자리의 이름: 대입의 왼쪽(API_KEY = "…") · 사전의 키("secret": "…" · secret: '…') · 인자 이름(token: "…") · 부른 함수(setApiKey("…")).
# 값만 떼어 낸 글은 모양으로는 비밀인지 알 수 없으므로, 이름이 비밀을 뜻하면 단서로 싣지 않는다.
LIT_SLOT = re.compile(r'''(?:["'`]?([A-Za-z_가-힣][\w가-힣.\-]*)["'`]?(?:\s*\))?(?:\s*:\s*[A-Za-z_][\w<>\[\]?.]*)?\s*(?::=|=>|(?<![=!<>])=|:)|\b([A-Za-z_]\w*)\s*\(|#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t(]+)\s*@?$''')


def secret_slot(src, a, text):
    m = LIT_SLOT.search(src, max(0, a - 120), a)
    return bool(m) and MASKER.secret_name((m.group(1) or m.group(2) or m.group(3)).split('.')[-1], text)


def header_slot(fi, a, text=''):
    """이 문자열이 인증 헤더에 들어가는 값인가: 헤더를 넣는 자리에 있거나, 그 자리에 놓인 이름에 담겨 있다."""
    if in_header_value(fi, a):
        return True
    if not (HDR_NAMES or fi.get('hdr_names')) or MASKER.path_like(text):
        return False
    m = LIT_SLOT.search(fi['live'], max(0, a - 120), a)
    name = (m.group(1) or m.group(3) or '').split('.')[-1] if m else ''
    return name in HDR_NAMES or name in fi.get('hdr_names', ())


def clean_literal(raw):
    t = raw
    for q in ('"""', '"', "'", '`'):
        if t.startswith(q) and t.endswith(q) and len(t) >= 2 * len(q):
            t = t[len(q):-len(q)]
            break
    t = re.sub(r'\\\((?:[^()]|\([^()]*\))*\)|\$\{[^}]*\}|\$[A-Za-z_]\w*|%(?:\d+\$)?[@dsf]', '…', t)
    t = re.sub(r'\\[nt"]', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    if not t or SECRETISH.search(t) or NOISE_LIT.match(t):
        return None
    if HANGUL.search(t):
        return t[:70] if 2 <= len(t) else None
    if len(t) <= 44 and (IDENT_LIT.match(t) or CONST_LIT.match(t)):
        return t
    return None


android_strings = {}
for rel_xml in OPTS.get('strings_xml', []):
    px = os.path.join(ROOT, rel_xml)
    if os.path.exists(px):
        for m in re.finditer(r'<string name="(\w+)"[^>]*>(.*?)</string>', open(px, encoding='utf-8').read(), re.S):
            android_strings.setdefault(m.group(1), re.sub(r'\s+', ' ', re.sub(r'\\[n\'"]|%(?:\d+\$)?[sd]', ' ', m.group(2))).strip()[:70])

n_lit = 0
for i, u in enumerate(units):
    if not u['file'] or is_schema(u):
        continue
    fi = file_info[u['file']]
    src = fi['src']
    starts = [a for a, _ in fi['strings']]
    seen, unit_lits = set(), []
    budget = 60
    for ra, rb in u['ranges']:
        k = bisect_right(starts, ra) - 1
        k = max(k, 0)
        while k < len(fi['strings']) and fi['strings'][k][0] <= rb:
            a, b = fi['strings'][k]
            k += 1
            if a < ra:
                continue
            if header_slot(fi, a, src[a + 1:b - 1]):            # 인증 헤더의 값: 모양과 상관없이 싣지 않고, 값이 적혀 있다는 것만 남긴다
                t = MASKER.MASK
            else:
                t = clean_literal(src[a:b])
            if not t or t in seen or budget <= 0 or (t != MASKER.MASK and secret_slot(fi['live'], a, t)):
                continue
            seen.add(t)
            budget -= 1
            mi = member_at(u, a)
            if mi is not None:
                lst = u['members'][mi].setdefault('x', [])
                if len(lst) < 8:
                    lst.append(t)
            elif len(unit_lits) < 10:
                unit_lits.append(t)
            n_lit += 1
        if android_strings:
            for m in re.finditer(r'R\.string\.(\w+)', fi['code'][ra:rb + 1]):
                t = android_strings.get(m.group(1))
                if not t or t in seen or budget <= 0:
                    continue
                seen.add(t)
                budget -= 1
                mi = member_at(u, ra + m.start())
                if mi is not None:
                    lst = u['members'][mi].setdefault('x', [])
                    if len(lst) < 8:
                        lst.append(t)
                elif len(unit_lits) < 10:
                    unit_lits.append(t)
                n_lit += 1
    if unit_lits:
        u['x'] = unit_lits

# ───────────────────────────── 6) 코드에 적힌 서버 주소 ─────────────────────────────
# "https://api.example.com" 처럼 문자열에 적힌 주소에서 호스트만 모은다. 경로만 쓰는 호출이 어느 서버로 가는지 가릴 때 단서가 된다.
URL_HOST = re.compile(r'https?://([A-Za-z0-9](?:[A-Za-z0-9.\-]*[A-Za-z0-9])?(?::\d{2,5})?)(?![A-Za-z0-9.\-]*[{$%])')
host_mentions = []     # [unit, host]
for i, u in enumerate(units):
    if not u['file'] or is_schema(u):
        continue
    fi = file_info[u['file']]
    seen_hosts = set()
    for a, b in u['ranges']:
        for m in URL_HOST.finditer(fi['src'], a, b + 1):
            h = m.group(1).lower()
            if h not in seen_hosts and not in_comment(fi, m.start()):
                seen_hosts.add(h)
                host_mentions.append([i, h])

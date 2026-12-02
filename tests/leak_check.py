#!/usr/bin/env python3
"""반출 검사. 저장소에 올라갈 파일에 분석 대상 코드의 내용이 섞였는지 본다. 커밋·푸시 전에 돌린다.

  python3 tests/leak_check.py            # workspaces/*/ 의 분석 결과를 기준으로, git 이 추적하거나 추적하게 될 파일을 검사
  python3 tests/leak_check.py <atlas-data.json 또는 작업 공간 폴더> ...
  python3 tests/leak_check.py --all            # 원래 있던 이름도 빼지 않고 전부 본다
  python3 tests/leak_check.py --base <커밋>    # '원래 있던 것'을 가릴 커밋을 직접 고른다

기준이 되는 것: 작업 공간 설정의 제품 이름·소스 이름·API 호스트, 분석 결과의 유닛·모듈·파일 이름과 API 경로(이상 '확실'),
안에 든 타입 이름, 메서드 이름, 코드 속 문자열(이상 '참고'). 한 낱말짜리 흔한 이름(Request, index 등)은 우연히 겹치므로 보지 않는다.
'확실'이 하나라도 걸리면 1 로 끝난다. '참고'는 사람이 읽고 판단한다.

이 저장소가 원래 갖고 있던 이름은 반출로 보지 않는다. 도구와 샘플에는 ExceptionHandler · MenuItem 같은 흔한 이름이 원래 들어 있고,
분석 대상에도 같은 이름이 있기 마련이다. '원래 있던 것'은 원격에 이미 올라간 커밋(origin 의 기본 브랜치, 원격이 없으면 마지막 커밋)으로 가린다.
  · 그 커밋의 어느 파일에든 들어 있던 이름은 뺀다. 그래서 걸리는 것은 아직 올리지 않은 변경에 새로 들어온 이름이다. 뺀 이름은 결과에 적는다.
  · samples/ · fixtures/ 의 프로젝트를 저장소 밖에 복사해 분석한 작업 공간은 분석 대상이 아니므로 기준에서 뺀다.
    유닛의 대부분이 그 커밋의 samples/ · fixtures/ 에 같은 경로, 같은 이름으로 있으면 복사본으로 본다.
지금 작업 폴더의 파일이 아니라 올라간 커밋과 견주는 까닭: 분석 대상의 파일을 fixtures/ 에 넣는 것이 바로 잡아야 할 반출이기 때문이다.
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMON_FILES = {'index', 'main', 'route', 'page', 'layout', 'schema', 'app', 'settings', 'config', 'utils', 'types', 'models', 'routes', 'service', 'api', 'db', 'consumer'}
plain = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
OURS = ('fixtures', 'samples')                            # 이 저장소가 지어내 넣어 둔 프로젝트가 있는 폴더
COPY = 0.9                                                # 유닛의 이만큼이 OURS 에 그대로 있으면 그 프로젝트의 복사본으로 본다
WORD = re.compile(r'[A-Za-z0-9_]+')
# 빌드 도구가 만들어 넣는 래퍼 스크립트. 우리가 쓴 글이 아니고 어느 프로젝트에나 똑같이 들어 있어, 그 안의 흔한 낱말(link 등)이 제품 이름과 겹쳐도 반출이 아니다
VENDORED = {'gradlew', 'gradlew.bat', 'mvnw', 'mvnw.cmd'}


def own_names(root):
    """이 저장소 자신의 이름과 시험용·샘플 프로젝트의 이름. 문서와 시험에 나올 수밖에 없으니, 작업 공간에 같은 이름을 붙였더라도 반출로 보지 않는다."""
    dirs = [d for top in OURS if os.path.isdir(os.path.join(root, top)) for d in os.listdir(os.path.join(root, top))]
    return {plain(os.path.basename(root)), 'codeatlas'} | {plain(d) for d in dirs}


def in_repo(path, root=ROOT):
    p = os.path.abspath(os.path.expanduser(path))
    return p == root or p.startswith(root + os.sep)


def compound(name):
    """우연히 겹치기 어려운 이름인가: 낱말이 둘 이상 붙었거나(camelCase, 구분자), 한글 등 영문이 아닌 글자가 들어 있다."""
    if len(name) < 8:
        return False
    return bool(re.search(r'[a-z0-9][A-Z]|[A-Z]{2,}[a-z]|[_\-/. ]|[^\x00-\x7f]', name))


def whole(name):
    """이름이 더 긴 낱말의 일부가 아니라 그 자체로 들어 있는 곳을 찾는 식."""
    return re.compile(r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])')


class Texts:
    """글 파일 묶음에서 이름을 찾는다. 이름마다 파일마다 정규식을 돌리면 몇 분이 걸려서, 파일에 든 영문 낱말을 먼저 모아 둔다.
    한 낱말짜리 이름은 그 낱말이 든 파일이 곧 답이고, 나머지는 이름 속 낱말이 든 파일만 추려 정규식으로 확인한다. 결과는 하나씩 찾은 것과 같다."""

    def __init__(self, texts):
        self.texts = {f: t for f, t in texts.items() if t}
        self.words = collections.defaultdict(list)
        for f, t in self.texts.items():
            for w in set(WORD.findall(t)):
                self.words[w].append(f)
        self.joined = None

    def files(self, name):
        words = WORD.findall(name)
        if words == [name]:
            return self.words.get(name, [])
        if words:
            cand = min((self.words.get(w, []) for w in words), key=len)   # 이름이 들어 있으면 그 안의 낱말도 낱말째로 들어 있다
        else:                                                              # 영문 낱말이 없는 이름(한글 문구 등)
            if self.joined is None:
                self.joined = '\0'.join(self.texts.values())
            cand = self.texts if name in self.joined else []
        pat = whole(name)
        return [f for f in cand if name in self.texts[f] and pat.search(self.texts[f])]


def is_ours(unit, ours):
    """이 유닛이 올라간 커밋의 samples/ · fixtures/ 에 같은 경로, 같은 이름으로 들어 있는가.
    이름의 낱말이 모두 그 파일에 있어야 한다. 파일 이름에서 따온 낱말(파일 단위 유닛, Swift 확장의 `타입+파일`)은 파일 이름과 견준다."""
    f = unit['file'].replace('\\', '/')
    stem, parts = os.path.splitext(os.path.basename(f))[0], WORD.findall(unit['name'])
    return any(p.endswith('/' + f) and all(w == stem or w in words for w in parts) for p, words in ours.get(os.path.basename(f), ()))


def collect(workspace, root=ROOT, ours=None):
    """작업 공간 하나에서 기준이 될 이름을 모은다 → (확실, 참고, 뺀 까닭). 분석 대상이 아닌 작업 공간이면 이름 대신 뺀 까닭을 돌려준다.
    ours: 올라간 커밋의 samples/ · fixtures/ 파일 {파일 이름: [(경로, 그 안의 낱말들)]}. 없으면 복사본인지 보지 않는다."""
    strong, weak = {}, {}
    data = workspace if workspace.endswith('.json') else os.path.join(workspace, 'atlas-data.json')
    cfg_path = os.path.join(os.path.dirname(data), 'atlas.config.json')
    recs = json.load(open(data, encoding='utf-8')) if os.path.exists(data) else []
    units = [r for r in recs if r.get('rt') == 'unit' and r.get('file')]
    if ours and units and sum(1 for r in units if is_ours(r, ours)) >= COPY * len(units):
        return None, None, '복사본'                        # samples/ · fixtures/ 의 프로젝트를 밖에 복사해 분석했다. 그 이름은 이 저장소의 것이다
    if os.path.exists(cfg_path):
        cfg = json.load(open(cfg_path, encoding='utf-8'))
        srcs = cfg.get('sources', [])
        if srcs and all(s.get('path') and in_repo(s['path'], root) for s in srcs):
            return None, None, '저장소 안의 소스'           # 이 저장소 안의 시험용 소스(fixtures)나 이 저장소 자신을 분석한 작업 공간은 기준이 아니다
        own = own_names(root)
        for v in [cfg.get('name')] + [s.get('name') for s in cfg.get('sources', [])]:
            if v and len(v) >= 4 and plain(v) not in own:
                strong[v] = '제품·소스 이름'
        for h in cfg.get('api_hosts', []):
            strong[h] = 'API 호스트'
            strong['.'.join(h.split('.')[-2:])] = 'API 호스트'
    for r in units:
        stem = os.path.splitext(os.path.basename(r['file']))[0]
        for v, kind in ((r['name'], '유닛'), (r.get('mod'), '모듈'), (os.path.basename(r['file']), '파일')):
            if v and compound(v) and not (kind == '파일' and stem.lower() in COMMON_FILES):
                strong.setdefault(v, kind)
        for v in r.get('nested') or []:                  # 안에 든 타입 이름(State, ImportError …)은 흔한 이름이 많아 참고로만 본다
            if compound(v):
                weak.setdefault(v, '중첩 타입')
        for m in r.get('m', []):
            if compound(m['n']) and len(m['n']) >= 12:
                weak.setdefault(m['n'], '메서드')
            if m.get('route'):
                strong.setdefault(str(m['route']).split(' ')[-1], 'API 경로')
            for v in m.get('lit') or []:
                if len(v) >= 12:
                    weak.setdefault(v, '문자열')
        for v in r.get('lit') or []:
            if len(v) >= 12:
                weak.setdefault(v, '문자열')
    for k in list(weak):
        if k in strong:
            del weak[k]
    for k in [k for k, kind in strong.items() if kind == 'API 경로' and k.count('/') < 2]:
        del strong[k]                                     # /health 같은 한 토막 경로는 어디에나 있다
    return strong, weak, None


def git(root, *args, data=None):
    return subprocess.run(['git', '-C', root, *args], input=data, capture_output=True)


def tracked_files(root=ROOT):
    out = git(root, 'ls-files', '--cached', '--others', '--exclude-standard').stdout.decode('utf-8', 'replace')
    return [f for f in out.splitlines() if f and os.path.isfile(os.path.join(root, f)) and os.path.basename(f) not in VENDORED]


def base_commit(root, want=None):
    """'원래 있던 것'을 가릴 커밋 → (부르는 이름, 해시). 원격에 이미 올라간 것이 기준이다. 마지막 커밋을 기준으로 삼으면 커밋만 해도 통과해 버린다."""
    for ref in [want] if want else ['origin/HEAD', 'origin/main', 'origin/master', 'HEAD']:
        r = git(root, 'rev-parse', '--verify', '--quiet', ref + '^{commit}')
        if r.returncode == 0:
            label = git(root, 'rev-parse', '--abbrev-ref', ref).stdout.decode().strip() if ref == 'origin/HEAD' else ref
            return label or ref, r.stdout.decode().strip()
    return None, None


def texts_at(root, commit):
    """그 커밋에 들어 있던 글 파일 → {경로: 내용}."""
    listed = git(root, 'ls-tree', '-r', '-z', '--name-only', commit).stdout.decode('utf-8', 'replace').split('\0')
    names = [n for n in listed if n and '\n' not in n and os.path.basename(n) not in VENDORED]
    out = git(root, 'cat-file', '--batch', data=''.join(f'{commit}:{n}\n' for n in names).encode('utf-8')).stdout
    texts, at = {}, 0
    for n in names:                                       # 답은 물은 차례대로 "<해시> <종류> <크기>\n<내용>\n", 없는 것은 "<물은 것> missing\n"
        end = out.find(b'\n', at)
        if end < 0:
            break
        head, at = out[at:end].split(), end + 1
        if head[-1] == b'missing':
            continue
        size = int(head[-1])
        body, at = out[at:at + size], at + size + 1
        try:
            texts[n] = body.decode('utf-8')
        except UnicodeDecodeError:
            pass
    return texts


def some(items, n=12):
    return ', '.join(items[:n]) + (f' 외 {len(items) - n}' if len(items) > n else '')


def main(argv=None, root=ROOT):
    args = list(sys.argv[1:] if argv is None else argv)
    audit, want = '--all' in args, None
    if '--base' in args:
        i = args.index('--base')
        if i + 1 >= len(args):
            print('--base 뒤에 커밋을 적어 주세요 (예: --base HEAD).')
            return 2
        want = args[i + 1]
        del args[i:i + 2]
    spaces = [a for a in args if a != '--all'] or sorted(glob.glob(os.path.join(root, 'workspaces', '*')))
    label, commit = base_commit(root, want)
    if want and not commit:
        print(f'--base 로 준 커밋을 찾지 못했습니다: {want}')
        return 2
    before = texts_at(root, commit) if commit else {}
    ours = collections.defaultdict(list)
    for f, t in before.items():
        if f.split('/')[0] in OURS:
            ours[os.path.basename(f)].append((f, set(WORD.findall(t))))
    strong, weak = {}, {}
    used, copies = [], []
    for w in spaces:
        s, k, why = collect(w, root, ours)
        if why == '복사본':
            copies.append(os.path.basename(w.rstrip('/')))
        if s is None or not (s or k):                      # 기준이 아니거나, 아직 아무것도 넣지 않은 빈 작업 공간
            continue
        used.append(os.path.basename(w.rstrip('/')))
        strong.update(s)
        weak.update(k)
    skipped = f"  기준에서 뺀 작업 공간: {', '.join(copies)} ({' · '.join(t + '/' for t in OURS[::-1])} 에 든 프로젝트의 복사본)" if copies else ''
    if not strong and not weak:
        print('기준으로 삼을 작업 공간이 없습니다 (workspaces/*/atlas-data.json).' + ('\n' + skipped if skipped else ''))
        return 0
    files, texts = tracked_files(root), {}
    for f in files:
        try:
            texts[f] = open(os.path.join(root, f), encoding='utf-8').read()
        except (UnicodeDecodeError, OSError):
            texts[f] = None                                # 이미지 같은 바이너리는 내용을 볼 수 없으니 이름만 알린다
    binaries = [f for f, t in texts.items() if t is None]
    now, was = Texts(texts), Texts({} if audit else before)
    hits = {True: collections.defaultdict(list), False: collections.defaultdict(list)}
    ours_too = {True: [], False: []}
    for is_strong, names in ((True, strong), (False, weak)):
        for n, kind in names.items():
            found = now.files(n)
            if found and was.files(n):                     # 원격에 올라간 커밋에 이미 있던 이름. 분석 대상에서 온 것이 아니다
                ours_too[is_strong].append(f'{n} [{kind}]')
                continue
            for f in found:
                hits[is_strong][f].append(f'{n} [{kind}]')
    print(f'기준이 된 작업 공간 {len(used)}곳 · 이름 {len(strong)}개(확실) + {len(weak)}개(참고) · 검사한 파일 {len(files)}개')
    if skipped:
        print(skipped)
    if ours_too[True] or ours_too[False]:
        print(f'  원래 있던 이름이라 반출로 보지 않은 것: 확실 {len(ours_too[True])}개 · 참고 {len(ours_too[False])}개 ({label} {commit[:7]} 에 이미 있다. 이것까지 보려면 --all)')
        if ours_too[True]:
            print('    ' + some(ours_too[True]))
    for is_strong, title in ((True, '확실: 분석 대상의 이름이 들어 있다'), (False, '참고: 겹치는 메서드 이름·문자열 (우연일 수 있다)')):
        for f in sorted(hits[is_strong]):
            print(f'  {title}\n    {f}: ' + some(hits[is_strong][f]))
    if binaries:
        print('  내용을 볼 수 없는 파일 (화면 캡처라면 분석 대상이 찍혔는지 직접 확인): ' + ', '.join(binaries))
    if hits[True]:
        print('실패: 위 파일에서 분석 대상의 내용을 빼거나 작업 공간(workspaces/)으로 옮기세요.')
        return 1
    print('통과: 분석 대상의 이름이 들어 있는 파일이 없습니다.' if audit or not commit else '통과: 분석 대상의 이름이 새로 들어온 파일이 없습니다.')
    return 0


if __name__ == '__main__':
    sys.exit(main())

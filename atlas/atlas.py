#!/usr/bin/env python3
"""코드 아틀라스 — 여러 저장소의 코드를 분석해 하나의 구성도 데이터로 만든다.

  python3 atlas/atlas.py -w <이름> init                       작업 공간(workspaces/<이름>/) 만들기
  python3 atlas/atlas.py -w <이름> add <폴더 | git 주소> [--name N] [--branch B] [--dry-run]
  python3 atlas/atlas.py -w <이름> sync [--no-fetch] [--pull] [--force]   바뀐 묶음만 다시 분석하고 결과를 교체
  python3 atlas/atlas.py -w <이름> status                     소스별 기준 커밋과 마지막 결과
  python3 atlas/atlas.py -w <이름> diagnose                   연결 진단: 시스템마다 내주는 API·부르는 호출이 얼마나 읽히고 이어졌는지
  python3 atlas/atlas.py -w <이름> open                       이 컴퓨터에서 지도 열기 (로컬 서버 + 브라우저)
  python3 atlas/atlas.py -w <이름> site [뷰어 html] [출력 폴더]   사내 웹 서버에 올릴 정적 파일 묶음 만들기
  python3 atlas/atlas.py -w <이름> ingest <접속 로그 | -> [--follow]   실제 요청·응답을 지도에 얹기 (비정상 응답은 붉게 깜박인다)
  python3 atlas/atlas.py -w <이름> ingest <폴더> [--watch]     기록 폴더: 새로 들어온 파일만 읽기 (접속 로그 · HAR · 건수만 센 표)
  python3 atlas/atlas.py -w <이름> ingest <기록> --values      비정상 응답의 요청·응답 값도 남기기 (가려서, 이 컴퓨터에만. 주지 않으면 값은 읽지 않는다)
  python3 atlas/atlas.py doctor [--quick]                     자가 점검: 환경 확인 + 시험용 프로젝트로 전체 시험. 결과를 그대로 알려도 된다
  python3 atlas/atlas.py -w <이름> report                     알릴 때 붙여 넣을 보고서: 환경 · 지도의 크기 · 최근 오류 (분석 대상의 이름은 가린다)
-w 대신 --config <설정 파일> 로 다른 위치의 작업 공간을 가리킬 수 있다.

구조 (층마다 따로 늘릴 수 있다)
  langs/*.py     언어 어댑터: 문법만 안다. 유닛(클래스·파일)과 멤버(메서드)의 범위를 낸다.
  engine/*.py    공통 엔진: 이름 풀기, 사실(어노테이션·문자열 인자 호출) 추출, 규칙 적용.
  rules/*.json   규칙 팩: 프레임워크 지식. 사실 → 접점(제공/사용하는 API·테이블·토픽).
  이 파일          설정·소스 관리, 묶음별 캐시, 접점끼리 잇는 연결기, 결과 게시.
  ai.py          AI 연결: open 으로 띄운 화면의 TRACE 요청을 정해 둔 곳(Claude API, Azure 의 Claude, 사내 엔드포인트)으로 넘긴다. 분석은 AI 없이 돈다.
묶음(같은 이름공간을 쓰는 시스템들)마다 파일 내용 해시를 기록해, 바뀐 묶음만 다시 분석한다.
연결 단계는 저장된 접점만 보고 다시 맞추므로 소스 코드를 읽지 않는다.
"""
import argparse
import datetime
import fnmatch
import glob
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_PRE = ['engine/prelude.py', 'engine/text.py', 'engine/store.py']
ENGINE_POST = ['engine/scan.py', 'engine/facts.py', 'engine/rules.py', 'engine/trace.py', 'engine/impls.py', 'engine/unread.py', 'engine/extras.py', 'engine/screens.py', 'engine/status.py', 'engine/dataflow.py', 'engine/export.py']
SKIP_DIRS = {'node_modules', '.git', 'build', '.build', 'dist', '.next', '.spm', 'vendor', '.vinext', '.wrangler', '.sites-runtime',
             'outputs', '.local', '.openai', '.gradle', '.kotlin', 'DerivedData', 'Pods', 'Carthage', '.claude', '__pycache__', '.venv', 'venv', 'target', '.idea'}
PSEUDO = [dict(id='device', name='기기 저장소 · OS', sub='단말 안의 저장소와 시스템 서비스'), dict(id='cloud', name='외부 서비스', sub='서드파티 API · 클라우드')]


# ───────────────────────────── 엔진 실행 ─────────────────────────────
def load_part(name):
    """옆에 둔 파일을 모듈로 읽는다. mask: 민감값 가리기. 엔진(설명 글)과 연결 단계(경로 · 주소)가 같은 규칙을 쓴다. dbid: 두 시스템이 같은 DB 에 붙는지의 판정.
    services: 서비스 묶음. results: 기록에 적힌 결과 코드."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('atlas_' + name, os.path.join(HERE, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MASKING, DBID, SERVICES, RESULTS = load_part('mask'), load_part('dbid'), load_part('services'), load_part('results')


def engine_files():
    return ENGINE_PRE + sorted(os.path.relpath(p, HERE) for p in glob.glob(os.path.join(HERE, 'langs', '*.py'))) + ENGINE_POST


def rule_files(cfg=None):
    """내장 규칙 팩 뒤에 작업 공간 규칙 팩(설정 파일 옆 rules/*.json, 또는 설정의 rules_dir)을 붙인다."""
    files = sorted(glob.glob(os.path.join(HERE, 'rules', '*.json')))
    if cfg:
        d = os.path.join(cfg['_dir'], cfg.get('rules_dir', 'rules'))
        if os.path.abspath(d) != os.path.join(HERE, 'rules'):
            files += sorted(glob.glob(os.path.join(d, '*.json')))
    return files


def load_rules(cfg=None):
    """규칙 팩을 읽는다. 팩 id 가 같으면 작업 공간 팩이 내장 팩을 대신하고, 서비스 규칙은 id 가 같으면 나중 것이 이긴다."""
    packs = {}
    for p in rule_files(cfg):
        pack = json.load(open(p, encoding='utf-8'))
        packs.pop(pack['id'], None)
        packs[pack['id']] = pack
    seen = set()
    for pack in reversed(list(packs.values())):
        keep = []
        for R in reversed(pack.get('rules', [])):
            if R.get('type') == 'service':
                if R['id'] in seen:
                    continue
                seen.add(R['id'])
            keep.append(R)
        pack['rules'] = keep[::-1]
    return list(packs.values())


def parser_signature():
    """설치된 tree-sitter 와 문법 패키지의 판. 파서가 바뀌면 결과도 달라질 수 있으므로 캐시 지문에 넣는다."""
    try:
        from importlib import metadata
        found = sorted({f"{d.metadata['Name'].lower().replace('_', '-')}=={d.version}" for d in metadata.distributions()
                        if (d.metadata['Name'] or '').lower().replace('_', '-').startswith('tree-sitter')})
        return ' '.join(found) if any(x.startswith('tree-sitter==') for x in found) else ''
    except Exception:
        return ''


def engine_version(cfg=None):
    h = hashlib.sha1(parser_signature().encode())
    for path in [os.path.join(HERE, rel) for rel in engine_files() + ['mask.py']] + rule_files(cfg):
        h.update(open(path, 'rb').read())
    return h.hexdigest()[:10]


def run_group(root, systems, opts):
    """묶음 하나를 분석한다. 엔진·어댑터 파일들을 새 이름공간에서 차례로 실행하고 RESULT 를 돌려준다."""
    ns = {'__name__': 'atlas_group', 'ROOT': root, 'SYSTEMS': systems, 'OPTS': opts, 'MASKER': MASKING.Masker(opts.get('mask', True))}
    for rel in engine_files():
        path = os.path.join(HERE, rel)
        exec(compile(open(path, encoding='utf-8').read(), path, 'exec'), ns)
    return ns['RESULT']


def language_table(parser='auto'):
    """등록된 언어와 그것을 읽는 파서: {'java': 'tree-sitter', 'swift': '내장', 'go': '문법 없음: tree-sitter-go'}.
    엔진 머리말과 어댑터 파일만 실행해 보고 알아낸다(소스는 읽지 않는다)."""
    ns = {'__name__': 'atlas_probe', 'ROOT': '.', 'SYSTEMS': [], 'OPTS': dict(ns='probe', parser=parser)}
    for rel in [f for f in engine_files() if f not in ENGINE_POST]:
        path = os.path.join(HERE, rel)
        exec(compile(open(path, encoding='utf-8').read(), path, 'exec'), ns)
    used, missing = ns.get('SITTER_USED', {}), ns.get('SITTER_MISSING', {})
    return {name: 'tree-sitter' if name in used else f'문법 없음: {missing[name]}' if name in missing else '내장' for name in ns['LANGUAGES']}


def use_project_venv():
    """저장소의 .venv 에 선택 설치(tree-sitter, AI 연결용 anthropic)가 깔려 있으면 그 파이썬으로 다시 실행한다.
    어떤 파이썬으로 부르든 같은 파서로 분석돼야 결과와 캐시가 흔들리지 않는다. ATLAS_NO_VENV=1 이면 하지 않는다."""
    import importlib.util
    venv = os.path.join(os.path.dirname(HERE), '.venv')
    py = next((p for p in (os.path.join(venv, 'bin', 'python'), os.path.join(venv, 'Scripts', 'python.exe')) if os.path.exists(p)), None)
    if not py or os.environ.get('ATLAS_NO_VENV') or os.path.realpath(sys.prefix) == os.path.realpath(venv):
        return
    in_venv = lambda name: bool(glob.glob(os.path.join(venv, 'lib', 'python*', 'site-packages', name)) or glob.glob(os.path.join(venv, 'Lib', 'site-packages', name)))
    if importlib.util.find_spec('tree_sitter') and (importlib.util.find_spec('anthropic') or not in_venv('anthropic')):
        return                            # 지금 파이썬에 이미 다 있다
    os.execv(py, [py] + sys.argv)


def load_ai():
    """AI 연결 모듈(atlas/ai.py). 로컬 서버를 띄울 때만 읽는다: 분석은 AI 없이 돈다."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('atlas_ai', os.path.join(HERE, 'ai.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ───────────────────────────── 설정 · 소스 ─────────────────────────────
def load_config(path):
    cfg = json.load(open(path, encoding='utf-8'))
    cfg['_path'] = os.path.abspath(path)
    cfg['_dir'] = os.path.dirname(cfg['_path'])
    cfg.setdefault('sources', [])
    cfg.setdefault('systems', [])
    cfg.setdefault('link', {})
    return cfg


def save_config(cfg):
    out = {k: v for k, v in cfg.items() if not k.startswith('_')}
    tmp = cfg['_path'] + '.tmp'
    json.dump(out, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    os.replace(tmp, cfg['_path'])


def store_dir(cfg):
    d = os.path.join(cfg['_dir'], cfg.get('store', 'atlas-store'))
    os.makedirs(os.path.join(d, 'groups'), exist_ok=True)
    return d


def git(root, *args, check=False):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')     # 서버 작업에서 비밀번호 입력을 기다리며 멈추지 않게 한다
    r = subprocess.run(['git', '-C', root, *args], capture_output=True, text=True, timeout=600, env=env)
    if check and r.returncode:
        raise SystemExit(f'git {" ".join(args)} 실패 ({root}): {r.stderr.strip()[:300]}')
    return r.stdout.strip()


def source_root(cfg, src):
    if src.get('git'):
        return os.path.join(store_dir(cfg), 'sources', src['name'])
    return os.path.abspath(os.path.expanduser(src['path']))


def prepare_source(cfg, src, fetch=True, pull=False):
    """소스를 분석할 수 있는 상태로 만들고 기준 커밋을 돌려준다. git 주소 소스는 아틀라스 전용 복제본을 쓴다."""
    root, branch = source_root(cfg, src), src.get('branch')
    if src.get('git'):
        if not os.path.isdir(os.path.join(root, '.git')):
            os.makedirs(os.path.dirname(root), exist_ok=True)
            cmd = ['git', 'clone', '--quiet'] + (['--branch', branch] if branch else []) + [src['git'], root]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
            if r.returncode:
                raise SystemExit(f'복제 실패 ({src["git"]}): {r.stderr.strip()[:300]}')
        elif fetch:
            git(root, 'fetch', '--quiet', '--prune', 'origin', check=True)
            target = 'origin/' + (branch or git(root, 'rev-parse', '--abbrev-ref', 'origin/HEAD').replace('origin/', '') or 'main')
            git(root, 'checkout', '--quiet', '--detach', target, check=True)      # 전용 복제본이라 원격 끝으로 그대로 옮긴다
    elif pull:
        git(root, 'pull', '--ff-only', '--quiet', check=True)                      # 개인 작업 폴더는 --pull 을 줬을 때만 건드린다
    if not os.path.isdir(root):
        raise SystemExit(f'소스 폴더가 없습니다: {root}')
    is_repo = bool(git(root, 'rev-parse', '--git-dir'))
    return dict(name=src['name'], kind='git' if src.get('git') else 'path',
                branch=(branch or git(root, 'rev-parse', '--abbrev-ref', 'HEAD')) if is_repo else '',
                commit=git(root, 'rev-parse', '--short', 'HEAD') if is_repo else '',
                commit_date=git(root, 'log', '-1', '--format=%cs') if is_repo else '',
                dirty=bool(git(root, 'status', '--porcelain', '--untracked-files=no')) if is_repo else False)


def groups_of(cfg):
    """시스템을 (소스, 이름공간) 묶음으로 나눈다. 같은 묶음은 이름을 서로 풀 수 있어 함께 분석해야 한다."""
    out, index = [], {}
    for s in cfg['systems']:
        key = (s['source'], s.get('ns', s['id']))
        if key not in index:
            index[key] = dict(id=f'{key[0]}--{key[1]}', source=key[0], ns=key[1], systems=[])
            out.append(index[key])
        index[key]['systems'].append(s)
    return out


def group_key(root, group, opts, version):
    """묶음의 지문. 엔진·규칙 버전, 설정, 묶음에 속한 파일들의 내용이 하나라도 바뀌면 달라진다."""
    h = hashlib.sha1((version + json.dumps([group['systems'], {k: v for k, v in opts.items() if k != 'rules'}], sort_keys=True, ensure_ascii=False)).encode())
    paths = set()
    for s in group['systems']:
        for r in list(s['roots']) + [t[0] for t in s.get('tests', [])]:
            paths.add(r)
        for r in s['roots']:              # 소스 폴더 옆의 리소스(레이아웃 · 매퍼 XML)도 읽으므로 함께 본다
            if os.path.basename(r.rstrip('/')) in ('java', 'kotlin'):
                paths |= {p for p in (os.path.join(os.path.dirname(r.rstrip('/')), d) for d in ('res', 'resources')) if os.path.isdir(os.path.join(root, p))}
    for r in opts.get('strings_xml', []):
        paths.add(r)
    n = 0
    for r in sorted(paths):
        p = os.path.join(root, r)
        files = [p] if os.path.isfile(p) else []
        for d, dirs, fs in os.walk(p):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            files += [os.path.join(d, f) for f in sorted(fs)]
        for f in files:
            try:
                if os.path.getsize(f) > 3_000_000:
                    continue
                h.update(os.path.relpath(f, root).encode() + b'\0' + hashlib.sha1(open(f, 'rb').read()).digest())
                n += 1
            except OSError:
                pass
    return h.hexdigest(), n


class Lock:
    """현행화가 두 번 겹치지 않게 하는 잠금 파일. 30분 넘게 남아 있으면 죽은 작업으로 보고 넘겨받는다."""

    def __init__(self, store):
        self.path = os.path.join(store, '.lock')

    def __enter__(self):
        for attempt in (1, 2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f'{socket.gethostname()} pid {os.getpid()} {datetime.datetime.now().isoformat(timespec="seconds")}'.encode())
                os.close(fd)
                return self
            except FileExistsError:
                age = time.time() - os.path.getmtime(self.path)
                who = open(self.path, encoding='utf-8', errors='replace').read()
                if age < 1800 or attempt == 2:
                    raise SystemExit(f'다른 현행화가 진행 중입니다 ({who}, {int(age)}초 전 시작). 끝난 뒤 다시 실행하세요.')
                print(f'오래된 잠금을 넘겨받습니다: {who}')
                os.remove(self.path)

    def __exit__(self, *exc):
        try:
            os.remove(self.path)
        except OSError:
            pass


# ───────────────────────────── 연결기 ─────────────────────────────
# 접점(port)끼리 맞춘다. 어느 언어·프레임워크에서 나온 접점인지는 보지 않는다.
def norm_path(p):
    p = re.sub(r'^https?://[^/]+', '', p.split('?')[0].strip())
    return [':' + s.strip('{}<>:$') if re.match(r'[:{<$]', s) else s for s in p.strip('/').split('/') if s != '']


def match_route(routes, method, segs):
    best, best_score = None, -1
    for r in routes:
        rs = r['segs']
        if len(rs) != len(segs):
            continue
        score, ok = 0, True
        for a, b in zip(rs, segs):
            if a.startswith(':'):
                score += 1 if b.startswith(':') else 0
            elif b.startswith(':') or a != b:
                ok = False
                break
            else:
                score += 2
        if not ok:
            continue
        score += 3 if (method and r['method'] in (method, 'ALL')) else 0
        if score > best_score:
            best, best_score = r, score
    return best


class RouteIndex:
    """한 서버의 라우트들. API 가 수천 개인 서버에 호출이 수천 개면 하나하나 견주는 데 오래 걸리므로, 조각마다 글자로 모아 두고 견줄 것을 먼저 좁힌다.
    고르는 것은 match_route 이고 결과도 같다."""

    def __init__(self, routes):
        self.routes, self.at = routes, {}
        for i, r in enumerate(routes):
            for k, g in enumerate(r['segs']):
                self.at.setdefault((len(r['segs']), k, ':' if g.startswith(':') else g), []).append(i)
        self.bare = [r for r in routes if not r['segs']]

    def verbs(self, segs):
        """이 경로를 받는 API 들의 메서드가 몇 가지인가. 무엇이든 받는 것(ALL)이 있으면 가를 것이 없다."""
        got = {r['method'] for r in self.near(segs) if match_route([r], None, segs)}
        return 1 if 'ALL' in got else len(got)

    def near(self, segs):
        """맞을 수 있는 라우트들만."""
        if not segs:
            return self.bare
        n, best = len(segs), None
        for k, g in enumerate(segs):
            var, lit = self.at.get((n, k, ':'), []), [] if g.startswith(':') else self.at.get((n, k, g), [])
            if best is None or len(var) + len(lit) < len(best[0]) + len(best[1]):
                best = (var, lit)
        return [self.routes[i] for i in sorted(best[0] + best[1])]

    def match(self, method, segs):
        return match_route(self.near(segs), method, segs)


def norm_table(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


_URL = re.compile(r'^\s*https?://([^/?#\s]+)', re.I)
_NOISE_HOST = re.compile(r'^(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|www\.w3\.org|schemas\..*|xmlns\..*|json-schema\.org|.*\.apache\.org|github\.com|.*\.githubusercontent\.com)(:\d+)?$')


def norm_host(h):
    h = h.lower().rstrip('.')
    return re.sub(r':(80|443)$', '', h.split('@')[-1])


def host_match(host, patterns):
    """설정에 적은 주소와 코드에 적힌 주소가 같은가. 포트를 안 적었으면 어느 포트든 맞고, *.example.com 같은 꼴도 받는다."""
    bare = host.split(':')[0]
    return any(fnmatch.fnmatchcase(host, p) or fnmatch.fnmatchcase(bare, p) for p in (norm_host(x) for x in patterns))


def glob_segs(pattern, segs):
    """/erp/** 같은 경로 꼴이 경로 조각들과 맞는가. * 는 조각 하나, ** 는 나머지 전부."""
    ps = [g for g in pattern.strip('/').split('/') if g != '']
    for i, g in enumerate(ps):
        if g == '**':
            return True
        if i >= len(segs) or (g != '*' and not fnmatch.fnmatchcase(segs[i], g)):
            return False
    return len(ps) == len(segs)


INFRA_KINDS = {'web': '웹서버', 'was': 'WAS', 'gw': '게이트웨이·L4'}


def infra_view(cfg):
    """서버 구성(설정의 infra: 웹서버·WAS·게이트웨이)을 연결기가 쓰기 좋게 풀어 둔다.

    앱은 웹서버의 주소로 요청을 보내고 서버 코드는 그 주소를 모른다. 그 사이를 사람이 적어 둔 것이 infra 다:
    각 항목은 주소(hosts), 뒤에 있는 것(to: 다른 infra·시스템·레거시의 id), 앞에서 붙는 경로(path: 프록시 경로·컨텍스트 경로)를 가진다.
      reach[nid]  그 항목 뒤로 따라가면 닿는 끝(시스템·레거시, 그리고 뒤가 비어 있는 항목 자신)들
      ends        뒤가 비어 있는 항목. 그 주소로 가는 호출은 레거시처럼 그 항목에서 끝난다
      prefix[sid] 그 시스템으로 들어오는 길에서 경로 앞에 붙는 것들 (길마다 하나씩, 그리고 이어 붙인 것)
      chains      맨 앞 항목에서 끝까지의 길 [nid, …, 끝 id]
      paths[끝]   그 끝으로 들어오는 길들. 중간 항목에서 시작하는 것도 든다(주소가 중간 항목의 것일 수 있다)"""
    nodes = {n['id']: n for n in cfg.get('infra', []) if n.get('id')}
    terminals = {s['id'] for s in cfg['systems']} | {x['id'] for x in cfg.get('external', [])}
    nxt = {nid: [t for t in n.get('to', []) if t != nid and (t in nodes or t in terminals)] for nid, n in nodes.items()}
    ends = {nid for nid, ts in nxt.items() if not ts}
    walks = {}                    # nid → 그 항목에서 시작하는 길들 [nid, …, 끝]

    def walk(nid, trail):
        if nid in walks and not trail:
            return walks[nid]
        out = []
        for t in nxt[nid]:
            if t in trail or t == nid:
                continue              # 돌고 도는 설정은 거기서 끊는다
            if t in nodes and t not in ends:
                out += [[nid] + w for w in walk(t, trail | {nid})]
            else:
                out.append([nid, t])
        if not trail:
            walks[nid] = out
        return out
    for nid in nodes:
        walk(nid, frozenset())
    reach = {nid: ({w[-1] for w in ws} or {nid}) for nid, ws in walks.items()}
    pointed = {t for ts in nxt.values() for t in ts}
    chains = [w for nid in nodes if nid not in pointed for w in walks[nid]]
    paths, prefix = {}, {}
    for ws in walks.values():
        for w in ws:
            paths.setdefault(w[-1], []).append(w[:-1])
            pres = [p for nid in w[:-1] for p in nodes[nid].get('path', [])[:1]]
            for cand in [''.join(pres)] + [p for nid in w[:-1] for p in nodes[nid].get('path', [])]:
                if cand and cand != '/' and cand not in prefix.setdefault(w[-1], []):
                    prefix[w[-1]].append(cand)
    return dict(nodes=nodes, reach=reach, ends=ends, chains=chains, paths=paths, prefix=prefix)


GUESS_HOW = ('affinity', 'prefix-guess', 'one-word', 'elsewhere', 'screen', 'page', 'verb')      # 이은 근거가 추정인 것. 화면에 '추정'으로 보인다


def host_claims(cfg, iv):
    """주소의 주인을 찾는 함수. claim(주소, 경로 조각들 | None) → dict(ids=받을 수 있는 시스템들, oid=설정에 그 주소를 적은 항목들, strict=서버 구성에 적은 것) | None.

    한 주소를 여러 서비스가 함께 쓰면(앞단 하나가 경로로 나눠 주는 구성) 주소만으로는 가를 수 없다. 앞 경로(prefix)를 적어 둔 시스템은 그 경로로 시작하는 요청만
    자기 것으로 보고, 앞 경로가 맞는 시스템이 있으면 가장 길게 맞는 것만 남긴다. 그래도 여럿이면 여럿을 모두 돌려준다: 고르는 일은 부르는 쪽이 한다."""
    pre = lambda ps: [norm_path(p) for p in ps if norm_path(p)]
    rows = [(frozenset([s['id']]), s.get('hosts', []), s['id'], pre(s.get('prefix', []) + iv['prefix'].get(s['id'], [])), False) for s in cfg['systems'] if s.get('hosts')]
    rows += [(frozenset(iv['reach'][nid]), n.get('hosts', []), nid, pre(n.get('path', [])), True) for nid, n in iv['nodes'].items() if n.get('hosts') and nid not in iv['ends']]
    memo = {}

    def claim(host, segs=None):
        if host not in memo:
            memo[host] = [x for x in rows if host_match(host, x[1])]
        hit = memo[host]
        if len(hit) > 1 and segs is not None:
            fit = [(max([len(p) for p in x[3] if segs[:len(p)] == p] or [0]), x) for x in hit]
            top = max(n for n, _ in fit)
            hit = [x for n, x in fit if n == top] if top else [x for x in hit if not x[3]] or hit
        return dict(ids=frozenset().union(*(x[0] for x in hit)), oid=[x[2] for x in hit], strict=any(x[4] for x in hit), told=len(memo[host]) > 1 and len(hit) == 1) if hit else None
    return claim


def resolve_calls(cfg, units, routes, http, hosts, alts=None, doubt=None):
    """API 호출 후보마다 대상을 정한다. 근거가 강한 순서:

      레거시 선언   설정의 external 에 적은 주소·경로 꼴·클라이언트 이름에 맞으면 그 시스템으로 (지도 안 서버와 경로가 겹쳐도 선언이 이긴다)
      주소          호출에 적힌 주소가 어느 서버의 hosts 에 있으면 그 서버 안에서만 찾는다.
                    서버 구성(infra)에 적은 웹서버·WAS 의 주소면 그 뒤에 있는 서버 안에서만 찾는다.
                    여러 서버가 같은 주소를 쓰면 앞 경로까지 함께 본다(host_claims). 주소의 주인이 받을 수 없는 경로면, 다른 주소를 적어 두지 않은
                    서버 가운데 그 경로를 그대로 내주는 곳이 하나일 때 추정으로 잇는다(한 주소를 함께 쓰는데 하나만 등록한 경우)
      하나뿐        경로가 맞는 서버가 하나뿐이다
      설정          link.calls[부르는 시스템] 에 적힌 순서로 고른다 · link.never[부르는 시스템] 은 후보에서 뺀다
      자기 자신     경로만 쓴 호출이고 자기 시스템에 그 라우트가 있다
      언급한 주소   부르는 시스템의 코드에 적힌 주소(기준 주소 상수 등)의 주인이 후보 가운데 하나뿐이다
      같은 저장소   후보 가운데 같은 소스에 든 서버가 하나뿐이다
      주로 부르는 서버   이 시스템의 다른 호출이 몰리는 서버 (추정으로 표시)
    여기까지 와도 못 정하면 선을 긋지 않고 '확인이 필요한 호출'로 남긴다.
    /main 처럼 한 조각뿐인 경로는 어디에나 있다. 넓은 그물(경로 문자열 그물)이 잡은 것이면 그 서버를 부른다는 다른 근거가 있을 때만 잇고,
    진짜 호출이면 잇되 다른 근거가 없으면 추정으로 표시한다. alts 는 한 호출에 적힌 다른 주소들(개발 · 운영)이다: {(유닛, 자리): [주소, …]}.
    경로가 그대로는 어느 서버와도 맞지 않는 호출은, 같은 접두어를 떼거나 붙였을 때 맞는 호출이 여럿이면 그 접두어로 맞춘다(접두어 추정).
    doubt 는 요청인지 확실하지 않은 자리다: {(유닛, 자리): 'screen'(화면 경로와 같은 글) · 'page'(브라우저가 옮겨 가는 주소)}. 이으면 추정으로 표시한다.
    메서드를 모르는데 같은 경로에 메서드가 다른 API 가 여럿이면, 하나로 잇되 추정('verb')이다.
    돌려주는 diag 는 시스템별 집계와 추정한 접두어다(연결 진단)."""
    L = cfg.get('link', {})
    iv = infra_view(cfg)
    # 뒤가 비어 있는 웹서버·WAS 는 레거시처럼 호출이 거기서 끝난다
    ext_cfg = cfg.get('external', []) + [dict(id=nid, name=iv['nodes'][nid].get('name', nid), hosts=iv['nodes'][nid].get('hosts', [])) for nid in sorted(iv['ends'])]
    ext_by = {x['id']: x for x in ext_cfg}
    src_of = {s['id']: s['source'] for s in cfg['systems']}
    claim, own_hosts, alts = host_claims(cfg, iv), {s['id']: s.get('hosts', []) for s in cfg['systems']}, alts or {}
    by_sys = {}
    for r in routes:
        by_sys.setdefault(units[r['unit']]['sys'], []).append(r)
    for s in cfg['systems']:                 # 게이트웨이·WAS 가 경로 앞에 붙이는 접두어: 붙은 꼴로도 맞춰 본다 (서버 구성에 적은 경로 포함)
        base = by_sys.get(s['id'], [])
        pres = list(dict.fromkeys(s.get('prefix', []) + iv['prefix'].get(s['id'], [])))
        extra = [dict(r, segs=norm_path(pre) + r['segs'], pfx=1) for pre in pres for r in base]
        if extra:
            by_sys[s['id']] = base + extra
    index = {sid: RouteIndex(rs) for sid, rs in by_sys.items()}
    owner_of = lambda h: (claim(h) or {}).get('ids')
    owner_id = lambda h: ((claim(h) or {}).get('oid') or [None])[0]
    away = lambda sid, h: bool(own_hosts.get(sid)) and not host_match(h, own_hosts[sid])      # 자기 주소를 따로 적어 둔 서버: 이 주소의 요청은 받지 않는다

    file_hosts = {}                # (시스템, 파일) → 그 파일에 적힌 주소들. 클라이언트 클래스가 기준 주소를 필드로 들고 경로만 붙여 쓰는 꼴을 위해
    for u, h in hosts:
        file_hosts.setdefault((units[u]['sys'], units[u]['file']), set()).add(norm_host(h))

    def off(host, cs, segs):
        o = offmap.setdefault(host, dict(host=host, n=0, systems=[], paths=[]))
        o['n'] += 1
        if cs not in o['systems']:
            o['systems'].append(cs)
        shown = '/' + '/'.join('{' + g[1:] + '}' if g.startswith(':') else g for g in segs)
        if shown not in o['paths'] and len(o['paths']) < 5:
            o['paths'].append(shown)

    resolved, pending, external, offmap, how_n, seen = [], [], {}, {}, {}, set()
    spot, late, doubt = {}, {}, doubt or {}
    first, learned, unmatched, stat, shared = [], {}, [], {}, {}
    loose = lambda rule, segs=(0, 0): rule.startswith('client-slash-literal') or (rule.startswith('client-') and len(segs) < 2)      # 넓은 그물, 그리고 get("id") 같은 조각 하나짜리: 안 맞은 것은 대부분 호출이 아니다

    def tally(cs, what):
        t = stat.setdefault(cs, dict(calls=0, linked=0, pending=0, external=0, unmatched=0, ex=[]))
        t['calls'] += 1
        t[what] += 1
        return t
    for u, mi, method, path, rule, pos in http:
        if (u, pos) in seen:          # 같은 자리를 여러 규칙이 잡았으면 한 번만 센다
            continue
        seen.add((u, pos))
        cs, tries = units[u]['sys'], []
        for path_ in [path] + [a + _URL.sub('', path) for a in alts.get((u, pos), ()) if _URL.match(path) and not path.startswith(a)]:      # 개발 · 운영 주소를 골라 쓰는 호출: 주인을 아는 주소를 먼저 쓴다
            mh = _URL.match(path_)
            host, segs = (norm_host(mh.group(1)) if mh else None), norm_path(path_)
            if host and re.search(r'[{}$%:]', host.split(':')[0]):       # 주소 자리가 변수로 채워진 꼴은 주소로 보지 않는다
                host = None
            cl = claim(host, segs) if host else None
            never, fits = L.get('never', {}).get(cs, []), {}
            for sid, rs in index.items():
                r = rs.match(method, segs) if sid not in never else None
                if r and r['unit'] != u:
                    fits[sid] = r
            per = {sid: r for sid, r in fits.items() if not cl or sid in cl['ids']}
            at = [x for x in ext_cfg if host and host_match(host, x.get('hosts', []))]
            by_path = lambda x: any(glob_segs(p, segs) for p in x.get('paths', []))
            x = next((x for x in at if by_path(x)), None) or next((x for x in at if not cl or not per and not x.get('paths')), None)
            tries.append((bool(x) or bool(cl and per), bool(per), path_, host, segs, cl, fits, per, x))
        _, _, path, host, segs, cl, fits, per, x = max(tries, key=lambda t: t[:2])
        owner = cl['ids'] if cl and not x else None
        if not x and not owner:
            x = next((x for x in ext_cfg if (x.get('clients') and re.search(x['clients'], units[u]['name'])) or any(glob_segs(p, segs) for p in x.get('paths', []))), None)
        if x:
            external.setdefault(x['id'], []).append((u, mi, method, segs, rule))
            how_n['external'] = how_n.get('external', 0) + 1
            tally(cs, 'external')
            continue
        lent = False
        if not per and owner and not cl['strict'] and not cl['told'] and not (loose(rule, segs) and len(segs) < 2):      # 등록된 주인이 받을 수 없는 경로다: 같은 주소를 쓰면서 등록하지 않은 서버를 찾는다
            per = {sid: r for sid, r in fits.items() if not away(sid, host)}
            lent = bool(per)
            if lent:
                shared.setdefault(host, dict(host=host, owners=cl['oid'], also=set(), n=0, open=0))
        if not per:
            behind = [ext_by[t] for t in sorted(owner or ()) if t in ext_by]      # 웹서버 뒤에 소스 없는 것이 하나 있고, 지도 안 서버에는 맞는 API 가 없다: 그리로 간다
            if len(behind) == 1:
                external.setdefault(behind[0]['id'], []).append((u, mi, method, segs, rule))
                how_n['external'] = how_n.get('external', 0) + 1
                tally(cs, 'external')
                continue
            if not host and not rule.startswith('client-'):      # 경로만 쓴 호출인데 지도 안에 맞는 서버가 없다: 같은 파일에 적힌 주소가 등록한 레거시 하나의 것이면 그리로 간다
                fh = [h for h in file_hosts.get((cs, units[u]['file']), ()) if not _NOISE_HOST.match(h) and not owner_of(h)]
                xs = [x for x in ext_cfg if any(host_match(h, x.get('hosts', [])) for h in fh)]
                if len(xs) == 1:
                    external.setdefault(xs[0]['id'], []).append((u, mi, method, segs, rule))
                    how_n['external'] = how_n.get('external', 0) + 1
                    tally(cs, 'external')
                    continue
            late[len(unmatched)] = doubt.get((u, pos))
            unmatched.append((u, mi, method, path, rule, host, cl if owner else None, segs))      # 접두어 추정에서 한 번 더 본다
            continue
        first.append((u, mi, method, path, rule, host, owner, per, lent, segs))
        spot[len(first) - 1] = pos
        if len(per) == 1 and host and not owner:
            learned.setdefault(host, set()).add(next(iter(per)))
    learned = {h: next(iter(v)) for h, v in learned.items() if len(v) == 1}       # 주소가 적힌 호출이 한 서버로만 간 주소
    mentioned, seen_hosts = {}, {}
    for u, h in hosts:
        h = norm_host(h)
        for sid in owner_of(h) or ([learned[h]] if h in learned else []):
            mentioned.setdefault(units[u]['sys'], set()).add(sid)
        ext = next((x['id'] for x in ext_cfg if host_match(h, x.get('hosts', []))), None)
        if not _NOISE_HOST.match(h):
            e = seen_hosts.setdefault(h, dict(host=h, systems=[], owner=owner_id(h) or ext or ''))
            if units[u]['sys'] not in e['systems']:
                e['systems'].append(units[u]['sys'])
    aff = {}
    firm = set()                             # 한 조각 경로가 아닌 호출로 이어진 (부르는 시스템, 서버)
    for u, mi, method, path, rule, host, owner, per, lent, segs in first:
        if len(per) == 1:
            k = (units[u]['sys'], next(iter(per)))
            aff[k] = aff.get(k, 0) + 1
            if len(segs) > 1 or owner and not lent:
                firm.add(k)
    for n_, (u, mi, method, path, rule, host, owner, per, lent, segs) in enumerate(first):
        cs, pick, how = units[u]['sys'], None, None
        backed = lambda sid: sid == cs or (host and owner and sid in owner) or (cs, sid) in firm or src_of.get(sid) == src_of.get(cs) or sid in L.get('calls', {}).get(cs, []) or sid in mentioned.get(cs, ())
        if len(segs) < 2 and loose(rule):          # 넓은 그물이 잡은 한 조각 경로: 그 서버를 부른다는 다른 근거가 없으면 잇지 않는다
            per = {sid: r for sid, r in per.items() if backed(sid)}
            if not per:
                t = stat.setdefault(cs, dict(calls=0, linked=0, pending=0, external=0, unmatched=0, ex=[]))
                t['weak'] = t.get('weak', 0) + 1
                if '/' + '/'.join(segs) not in t.setdefault('weak_ex', []) and len(t['weak_ex']) < 6:
                    t['weak_ex'].append('/' + '/'.join(segs))
                continue
        if len(per) == 1:
            pick = next(iter(per))
            how = 'elsewhere' if lent else 'host' if owner else 'one-word' if len(segs) < 2 and not backed(pick) else 'unique'
        if not pick:
            pick, how = next(((sid, 'calls') for sid in L.get('calls', {}).get(cs, []) if sid in per), (None, None))
        if not pick and not host and cs in per:
            pick, how = cs, 'self'
        if not pick and host and learned.get(host) in per:
            pick, how = learned[host], 'host'
        if not pick:
            m = [sid for sid in per if sid in mentioned.get(cs, ())]
            if len(m) == 1:
                pick, how = m[0], 'mention'
        if not pick:
            m = [sid for sid in per if src_of.get(sid) == src_of.get(cs)]
            if len(m) == 1:
                pick, how = m[0], 'source'
        if not pick:
            rank = sorted(per, key=lambda sid: -aff.get((cs, sid), 0))
            top, second = aff.get((cs, rank[0]), 0), aff.get((cs, rank[1]), 0)
            if top and top >= 3 * second:
                pick, how = rank[0], 'affinity'
        if lent:                                # 이 주소는 다른 서버의 것으로 등록돼 있다: 무엇으로 골랐든 추정이다
            how = 'elsewhere' if pick else None
        if pick and how not in GUESS_HOW:
            how = doubt.get((u, spot[n_])) or ('verb' if method in ('ANY', '*', None) and index[pick].verbs(segs) > 1 else how)
        both = shared.get(host) if lent else None
        if not both and owner and len(per) > 1:
            both = shared.setdefault(host, dict(host=host, owners=claim(host)['oid'], also=set(), n=0, open=0))
        if both:
            both['n'] += 1
            both['open'] += not pick
            both['also'] |= {pick} if pick else set(per)
        if pick:
            resolved.append((u, mi, rule, per[pick], how))
            how_n[how] = how_n.get(how, 0) + 1
            tally(cs, 'linked')
        else:
            pending.append((u, mi, method, path, rule, per, 'shared-host' if both else ''))
            tally(cs, 'pending')

    # 접두어 추정. 경로가 그대로는 어느 서버와도 맞지 않는 호출 가운데, 앞에 무언가 더 붙었거나(게이트웨이·WAS 가 붙이는 컨텍스트 경로)
    # 앞부분이 빠진(기준 주소에 경로가 들어 있는) 꼴을 찾는다. 우연히 맞는 것을 막으려고, 같은 접두어로 맞는 호출이 여럿일 때에만 받아들인다.
    shape = lambda method, segs: (method, tuple(':' if g.startswith(':') else g for g in segs))
    last_lit, last_any = {}, []
    for sid, rs in by_sys.items():
        for r in rs:
            if not r.get('pfx') and r['segs']:
                (last_any if r['segs'][-1].startswith(':') else last_lit.setdefault(r['segs'][-1], [])).append((sid, r))
    votes, real_n = {}, {}
    for i, (u, mi, method, path, rule, host, cl, segs) in enumerate(unmatched):
        cs = units[u]['sys']
        if not loose(rule, segs):
            real_n.setdefault(cs, set()).add(shape(method, segs))
        if not segs or (loose(rule, segs) and len(segs) < 2):
            continue
        for sid, r in last_any + ([] if segs[-1].startswith(':') else last_lit.get(segs[-1], [])):
            if sid == cs or (cl and sid not in cl['ids'] and (cl['strict'] or cl['told'] or away(sid, host))) or sid in L.get('never', {}).get(cs, []) or r['unit'] == u:
                continue
            rsegs, n, m = r['segs'], len(segs), len(r['segs'])
            same = lambda a, b: any(x == y and not x.startswith(':') for x, y in zip(a, b))      # 글자 그대로 같은 조각이 하나는 있어야 한다. /c/{slug} 같은 라우트는 무엇이든 받아 주므로 근거가 못 된다
            if n > m and not any(g.startswith(':') for g in segs[:n - m]) and same(rsegs, segs[n - m:]) and match_route([dict(r, segs=rsegs)], method, segs[n - m:]):
                key = (cs, sid, 'strip', tuple(segs[:n - m]))          # 호출 앞에 접두어가 붙어 있다
            elif m > n and not any(g.startswith(':') for g in rsegs[:m - n]) and same(rsegs[m - n:], segs) and match_route([dict(r, segs=rsegs[m - n:])], method, segs):
                key = (cs, sid, 'add', tuple(rsegs[:m - n]))           # 호출에 접두어가 빠져 있다
            else:
                continue
            votes.setdefault(key, {}).setdefault(i, []).append(r)      # 같은 경로가 여러 클래스에 있으면 후보가 여럿이다
    support = {k: min(len({shape(unmatched[i][2], unmatched[i][7]) for i in v}), len({id(r) for rs in v.values() for r in rs}) + 1) for k, v in votes.items()}     # 서로 다른 호출이 서로 다른 API 에 맞아야 근거가 된다
    accepted = {k for k, n in support.items() if n >= 3 or (n >= 2 and n * 2 >= len(real_n.get(k[0], ())))}
    # 접두어를 뗀 경로가 여러 클래스에 있을 때(클래스에 기준 경로가 없고 설정 파일에서 정하는 서버에서 흔하다) 어느 클래스인지 고른다.
    #   1) 같은 접두어의 다른 호출이 하나뿐인 후보로 간 클래스 (그 접두어를 맡은 클래스로 본다)
    #   2) 접두어의 마지막 조각이 이름·모듈·파일 경로에 든 클래스 (/order → OrderResource)
    # 둘 다 없으면 먼저 나온 것을 고르고 추정으로 표시한다.
    home = {k: {} for k in accepted}
    for k in accepted:
        for rs in votes[k].values():
            if len({r['unit'] for r in rs}) == 1:
                home[k][rs[0]['unit']] = home[k].get(rs[0]['unit'], 0) + 1
    flat = lambda t: re.sub(r'[^a-z0-9]', '', t.lower())

    def named(r, k):
        tag = flat(k[3][-1]) if k[3] else ''
        x = units[r['unit']]
        return 0 if len(tag) < 2 else 2 if tag in flat(x['name']) else 1 if tag in flat(x.get('mod') or '') or tag in flat(x.get('file') or '') else 0

    used, unsure, taken = {}, {}, set()
    for i, (u, mi, method, path, rule, host, cl, segs) in enumerate(unmatched):
        keys = sorted(k for k in accepted if i in votes[k])          # 정렬: 집합 순서(실행마다 다르다)에 결과가 기대지 않게
        mine = [k for k in keys if cl and k[1] in cl['ids']]         # 주소의 주인이 받을 수 있으면 주인의 것이다
        lent, keys = bool(cl and keys and not mine), mine or keys
        if keys:
            score = lambda k: (support[k], -len(k[3]))
            top = [k for k in keys if score(k) == max(map(score, keys))]
            pref = next((sid for sid in L.get('calls', {}).get(units[u]['sys'], []) if sid in {k[1] for k in top}), None)
            top = [k for k in top if k[1] == pref] if pref else top          # 설정(link.calls)에 적은 서버가 있으면 그것
            if len({k[1] for k in top}) > 1:        # 서로 다른 서버가 같은 근거로 맞는다: 고르지 않고 '확인이 필요한 호출'로 둔다
                per = {}
                for k in top:
                    per.setdefault(k[1], max(votes[k][i], key=lambda r: (home[k].get(r['unit'], 0), named(r, k), -r['unit'])))
                pending.append((u, mi, method, path, rule, dict(sorted(per.items())), 'prefix'))
                tally(units[u]['sys'], 'pending')
                taken.add(i)
                continue
            k = top[0]
            rs = votes[k][i]
            best = max(rs, key=lambda r: (home[k].get(r['unit'], 0), named(r, k)))
            sure = len({r['unit'] for r in rs}) == 1 or home[k].get(best['unit'], 0) > 0 or named(best, k) > 0
            resolved.append((u, mi, rule, best, late.get(i) or ('elsewhere' if lent else 'prefix' if sure else 'prefix-guess')))
            how_n['prefix'] = how_n.get('prefix', 0) + 1
            if lent:
                o = shared.setdefault(host, dict(host=host, owners=cl['oid'], also=set(), n=0, open=0))
                o['n'] += 1
                o['also'].add(k[1])
            used[k] = used.get(k, 0) + 1
            unsure[k] = unsure.get(k, 0) + (not sure)
            taken.add(i)
            tally(units[u]['sys'], 'linked')
    prefixes = [dict(frm=k[0], to=k[1], kind=k[2], prefix='/' + '/'.join(k[3]), n=n, unsure=unsure.get(k, 0)) for k, n in sorted(used.items(), key=lambda kv: -kv[1])]
    for i, (u, mi, method, path, rule, host, cl, segs) in enumerate(unmatched):       # 끝내 못 맞춘 호출
        if i in taken:
            continue
        cs = units[u]['sys']
        if host and not cl and not _NOISE_HOST.match(host):
            off(host, cs, segs)
        elif not host and not rule.startswith('client-'):
            fh = [h for h in file_hosts.get((cs, units[u]['file']), ()) if not _NOISE_HOST.match(h) and not owner_of(h)]
            if len(fh) == 1 and not any(host_match(fh[0], x.get('hosts', [])) for x in ext_cfg):
                off(fh[0], cs, segs)
        shown = f"{method} /" + '/'.join('{' + g[1:] + '}' if g.startswith(':') else g for g in segs)
        if not loose(rule, segs):
            t = tally(cs, 'unmatched')
            if shown not in t['ex'] and len(t['ex']) < 6:
                t['ex'].append(shown)
        elif len(segs) >= 2:                  # 넓은 그물에 걸렸지만 어느 API 와도 안 맞은, 경로처럼 생긴 문자열. 호출일 수도 아닐 수도 있어 따로 센다
            t = stat.setdefault(cs, dict(calls=0, linked=0, pending=0, external=0, unmatched=0, ex=[]))
            t['maybe'] = t.get('maybe', 0) + 1
            if shown not in t.setdefault('maybe_ex', []) and len(t['maybe_ex']) < 6:
                t['maybe_ex'].append(shown[shown.index(' ') + 1:])
    # 연결 진단: 시스템마다 내주는 API 와 부르는 호출이 얼마나 읽혔고 얼마나 이어졌는지. 선이 없을 때 어느 쪽이 빠졌는지 가리는 근거다
    n_units, n_hosts = {}, {}
    for x in units:
        n_units[x['sys']] = n_units.get(x['sys'], 0) + 1
    for u, h in hosts:                       # 코드에 서버 주소가 적혀 있는가: 호출을 못 읽은 앱을 가려내는 단서
        if not _NOISE_HOST.match(norm_host(h)):
            n_hosts.setdefault(units[u]['sys'], set()).add(norm_host(h))
    diag, called = [], {(r['unit'], r['member'], r['method'], r['path']) for _, _, _, r, _ in resolved}
    for y in cfg['systems']:
        rs, t = [r for r in by_sys.get(y['id'], []) if not r.get('pfx')], stat.get(y['id'], {})
        diag.append(dict(id=y['id'], lang=y.get('lang', ''), units=n_units.get(y['id'], 0), hosts=len(n_hosts.get(y['id'], ())), routes=len(rs),
                         open=sum(1 for r in rs if (r['unit'], r['member'], r['method'], r['path']) not in called), route_ex=[f"{r['method']} {r['path']}" for r in rs[:5]],
                         calls=t.get('calls', 0), linked=t.get('linked', 0), pending=t.get('pending', 0), external=t.get('external', 0), unmatched=t.get('unmatched', 0), call_ex=t.get('ex', []), maybe=t.get('maybe', 0), maybe_ex=t.get('maybe_ex', []), weak=t.get('weak', 0), weak_ex=t.get('weak_ex', [])))
    # 같은 서버를 두 번 넣은 것으로 보이는 쌍: 라우트 목록이 통째로 같다
    sets = {sid: frozenset((r['method'], tuple(':' if g.startswith(':') else g for g in r['segs'])) for r in rs if not r.get('pfx')) for sid, rs in by_sys.items()}
    ids = sorted(sid for sid, v in sets.items() if len(v) >= 3)
    twins = [[a, b] for i, a in enumerate(ids) for b in ids[i + 1:] if sets[a] == sets[b]]
    return dict(resolved=resolved, pending=pending, external=external, how=how_n, twins=twins, diag=dict(systems=diag, prefixes=prefixes, shared=[dict(o, also=sorted(o['also'])) for _, o in sorted(shared.items())]), learned=learned,
                offmap=sorted(offmap.values(), key=lambda o: -o['n']), hosts_seen=sorted(seen_hosts.values(), key=lambda e: (not e['owner'], e['host'])))


def pattern_id(sid, kind, name, argi):
    return f'{sid}|{kind}|{name}|{argi}'


def self_repair(cfg, units, routes, http, hosts, sites, api, alts=None, doubt=None):
    """자가 수리: 읽지 못한 꼴을 스스로 채택한다.

    규칙이 없는 방식으로 쓴 코드는 읽히지 않는다. 그런 자리(경로처럼 생긴 문자열이 어노테이션·호출 인자로 놓인 곳)를 꼴별로 묶어,
    '이 꼴을 API 정의로 본다면' · '이 꼴을 API 호출로 본다면' 을 실제로 해 보고, 지금까지 못 이은 호출이 여럿 이어지는 쪽이 있으면 그 가정을 받아들인다.
    양쪽이 맞아떨어질 때만 받아들이므로 근거 없이 선이 늘지 않는다. 매번 분석할 때 다시 판단하고, 규칙 파일은 만들지 않는다.
    설정의 self_repair: false 로 끄고, link.auto_off 로 꼴 하나를 끌 수 있다. 사람이 화면에서 만든 규칙(rules/custom.json)이 있으면 그쪽이 먼저 읽는다."""
    L = cfg.get('link', {})
    if cfg.get('self_repair') is False or not sites:
        return api, [], routes, http
    off, groups = set(L.get('auto_off', [])) | set(L.get('ignore_patterns', [])), {}
    have = {(u, tuple(norm_path(path))) for u, mi, method, path, rule, pos in http}       # 이미 다른 방법(경로 문자열 그물 등)으로 후보가 된 자리: 다시 세면 근거가 부풀려진다
    for kind, name, argi, u, mi, v, above in sites:
        if (u, tuple(norm_path(v))) not in have:
            groups.setdefault((units[u]['sys'], kind, name, argi), []).append((u, mi, v, above))
    join = lambda a, b: '/' + '/'.join(x for x in (a.strip('/'), b.strip('/')) if x)
    seq = [0]

    def as_routes(pid, S):
        return [dict(method='ALL', path=join(above, v), segs=norm_path(join(above, v)), unit=u, member=mi, rule='auto#' + pid) for u, mi, v, above in S]

    def as_calls(pid, name, S):
        last = name.split('.')[-1].upper()
        out = []
        for u, mi, v, above in S:
            seq[0] += 1
            out.append([u, mi, last if last in ('GET', 'POST', 'PUT', 'DELETE', 'PATCH') else 'GET', v, 'auto#' + pid, -seq[0]])     # 자리 번호는 음수로: 엔진이 낸 후보와 겹치지 않게
        return out

    adopted, done = [], set()
    for _ in range(3):              # 하나를 받아들이면 다른 꼴이 맞아떨어질 수 있다(서버 쪽을 읽고 나면 그것을 부르는 쪽이 보인다): 몇 번 되풀이한다
        base, picked = len(api['resolved']), []
        for key, S in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:12]:
            pid = pattern_id(*key)
            if len(S) < 3 or pid in off or pid in done:
                continue
            gain_p = len(resolve_calls(cfg, units, routes + as_routes(pid, S), http, hosts, alts, doubt)['resolved']) - base
            gain_c = len(resolve_calls(cfg, units, routes, http + as_calls(pid, key[2], S), hosts, alts, doubt)['resolved']) - base if routes else 0
            role, gain = ('provide', gain_p) if gain_p > gain_c or (gain_p == gain_c and key[1] == 'ann') else ('consume', gain_c)
            if gain >= 3 or (gain >= 2 and gain * 2 >= len(S)):
                picked.append((key, pid, S, role, gain))
        if not picked:
            break
        for key, pid, S, role, gain in picked:
            done.add(pid)
            if role == 'provide':
                new = as_routes(pid, S)
                routes = routes + new
                for r in new:
                    x = units[r['unit']]
                    if r['member'] is not None and r['member'] < len(x.get('m', [])):
                        x['m'][r['member']].setdefault('route', f"ALL {r['path']}")
                    if x.get('kind') not in ('table', 'enum', 'proc'):
                        x['kind'] = 'controller'
            else:
                http = http + as_calls(pid, key[2], S)
            adopted.append(dict(id=pid, sys=key[0], kind=key[1], name=key[2], argi=key[3], role=role, n=len(S), gain=gain))
        api = resolve_calls(cfg, units, routes, http, hosts, alts, doubt)
    return api, adopted, routes, http


UNREAD_WHY = dict(value='주소를 실행할 때 정해지는 값에서 받습니다', caller='주소를 넘겨받는 함수인데 부르는 곳을 찾지 못했습니다', deep='함수를 너무 여러 겹 거칩니다',
                  part='갈래에 따라 주소가 다른데 일부 갈래의 주소를 읽지 못했습니다', many='고를 수 있는 주소가 너무 많아 일부만 읽었습니다', which='이름이 같은 함수가 여럿이라 어느 것을 부르는지 정하지 못했습니다',
                  maybe='주소를 읽지 못했습니다. 이름이 흔해 요청인지도 확실하지 않습니다', nav='이름은 화면 이동 같은데 경로나 이름이 통신 같습니다. 어느 쪽인지 몰라 잇지 않았습니다')


def note_unread_calls(units, diag, missed):
    """요청을 내보내는 것은 분명한데 주소를 읽지 못한 호출(engine/trace.py)을 시스템마다 세고, 그 메서드에 표시한다(u: [[줄, 부른 꼴, 까닭]]).
    이어진 것만 세면 못 읽은 앱이 다 이어진 것처럼 보인다."""
    by = {}
    for u, mi, line, call, why in missed:
        by.setdefault(units[u]['sys'], []).append((u, mi, line, call, why))
        if mi is not None:
            units[u]['m'][mi].setdefault('ur', []).append([line, call, why])
    for x in diag['systems']:
        rows = by.get(x['id'], [])
        x['unread_calls'] = len(rows)
        x['unread_ex'] = [dict(u=units[u]['id'], m=units[u]['m'][mi]['n'] if mi is not None else '', file=units[u]['file'], line=line, call=call, why=why) for u, mi, line, call, why in rows[:40]]


def note_screens(cfg, units, routes, api, screens):
    """화면 경로와 같은 글이라 호출로 보지 않은 것(engine/trace.py 의 screen_lits) 가운데 다른 시스템의 API 와도 맞는 것을 시스템마다 센다.
    요청이었다면 선이 빠진 것이므로, 개수와 자리를 알려 사람이 가릴 수 있게 한다. 같은 경로가 이미 이어졌으면 세지 않는다."""
    by_sys, tied, by = {}, {(units[u]['sys'], r['unit'], r['member'], r['path']) for u, _, _, r, _ in api['resolved']}, {}
    for r in routes:
        by_sys.setdefault(units[r['unit']]['sys'], []).append(r)
    index, never = {sid: RouteIndex(rs) for sid, rs in by_sys.items()}, cfg.get('link', {}).get('never', {})
    for u, mi, method, path, rule, pos, line in screens:
        cs, segs = units[u]['sys'], norm_path(path)
        hits = [r for sid, ix in index.items() if sid != cs and sid not in never.get(cs, []) for r in [ix.match(method, segs)] if r]
        if len(segs) > 1 and hits and not any((cs, r['unit'], r['member'], r['path']) in tied for r in hits):      # 한 조각 경로는 어디에나 있다
            by.setdefault(cs, []).append(dict(u=units[u]['id'], m=units[u]['m'][mi]['n'] if mi is not None else '', file=units[u]['file'], line=line, path='/' + '/'.join('{' + g[1:] + '}' if g.startswith(':') else g for g in segs)))
    for x in api['diag']['systems']:
        x['screens'], x['screen_ex'] = len(by.get(x['id'], [])), by.get(x['id'], [])[:12]


def data_flow(units, n_code, resolved):
    """보내는 값 → 받는 필드 → 컬럼. 앱의 호출 선언(body: 보내는 VO 의 필드 또는 쿼리 이름)과 그 호출이 닿는 서버 메서드(flow: 받는 VO 의 필드,
    필수로 보는 필드, 필드가 닿는 컬럼)를 보낼 때 이름으로 맞춰 호출 선언에 send 로 붙인다.
    그 호출 선언을 부르는 앱 메서드가 new VO() 로 값을 채워 보내는데 서버가 필수로 보는 필드를 채우지 않으면 그 메서드에 warn('400 가능')을,
    (Objective-C 처럼 호출하는 메서드가 보낼 사전을 직접 만들어 키를 다 아는 경우(body.own)는 그 메서드 자신에)
    서버 메서드에 risk 를 붙인다. 값을 어디서 넘겨받아 보내는 자리(VO 를 만들지 않는 곳)는 모르는 것으로 두고 표시하지 않는다."""
    callers = {}
    for ui in range(n_code):
        for mi, m in enumerate(units[ui].get('m', [])):
            for t, tm in m.get('c', []):
                callers.setdefault((t, tm), []).append((ui, mi))
    n = dict(apis=0, risky=0, fields=0)
    for u, mi, rule, r, how in resolved:
        if mi is None or r['member'] is None:
            continue
        cm, rm = units[u]['m'][mi], units[r['unit']]['m'][r['member']]
        body, fl = cm.get('body'), rm.get('flow')
        if not body or not fl:
            continue
        if body.get('per'):           # 한 메서드가 여러 API 에 다른 사전을 보낸다: 이 API 의 메서드로 보낸 사전만 쓴다
            if r['method'] not in body['per']:
                continue
            body = dict(body, q=[], **body['per'][r['method']])
        if body.get('q'):             # 주소에 붙인 쿼리의 이름: 서버가 본문(@RequestBody)으로 받으면 본문에 담기지 않으므로 보낸 값이 아니다
            body = dict(body, f=body['f'] + ([k for k in body['q'] if k not in body['f']] if fl['how'] != 'body' else []))
        label = f"{r['method']} {r['path']}"
        if any(x['route'] == label for x in cm.get('send', [])):
            continue
        cols, req = {}, {x[0]: x for x in fl['req']}
        for f, tab, col, op, via, sid, *guess in fl['cols']:      # [테이블, 컬럼, r|w|k, 추정(이름만 같음)]. 같은 칸이면 확실한 쪽을 남긴다
            g = int(bool(guess and guess[0]))
            have = next((x for x in cols.setdefault(f, []) if x[:3] == [tab, col, op]), None)
            if have is None:
                cols[f].append([tab, col, op, g])
            elif not g:
                have[3] = 0
        unset = []                    # VO 에 선언은 있지만 부르는 곳이 하나같이 채우지 않는 필드: 나가지 않는 값이다(주석 처리한 setX 는 채운 것이 아니다)
        if body.get('sure'):          # 만들고 채우는 자리를 모두 읽은 VO 일 때만(engine/dataflow.py 의 df_sure_types). 아니면 선언대로 보인다
            fills = [next((f for t, f in units[cu]['m'][cmi].get('sets', []) if t == body['t']), None) for cu, cmi in callers.get((u, mi), [])]
            if fills and None not in fills:            # 값을 어디서 넘겨받아 보내는 곳이 하나라도 있으면 모르는 것으로 두고 선언대로 보인다
                unset = [f for f in body['f'] if not any(f in x for x in fills)]
        sent = [f for f in body['f'] if f not in unset]
        rows = [[f, int(f in sent), int(f in fl['f']), req[f][1] if f in req else '', cols.get(f, [])]
                for f in dict.fromkeys(sent + [x for x in fl['f'] if x in req or x in cols])]
        cm.setdefault('send', []).append(dict(route=label, to=[r['unit'], r['member']], t=fl['t'], rows=rows, srv=fl.get('srv', []), **({'unset': unset} if unset else {})))
        n['apis'] += 1
        n['fields'] += sum(1 for x in rows if x[1] and x[2])
        if body.get('own'):           # 호출하는 자리가 곧 값을 채우는 자리(Objective-C 의 parameters: 사전): 이 메서드 자신을 본다
            miss = [f for f in req if f not in body['f']]
            if miss:
                cm.setdefault('warn', []).append(dict(code=400, route=label, to=[r['unit'], r['member']], miss=miss, by=sorted({req[f][1] for f in miss}),
                                                      lines=sorted({req[f][2] for f in miss if req[f][2]})))
                rm.setdefault('risk', []).append([u, mi, miss])
                n['risky'] += 1
            continue
        if body['how'] != 'body':
            continue
        for cu, cmi in sorted(callers.get((u, mi), [])):
            caller = units[cu]['m'][cmi]
            filled = next((f for t, f in caller.get('sets', []) if t == body['t']), None)
            if filled is None:
                continue
            miss = [f for f in req if f not in filled]
            if miss:
                caller.setdefault('warn', []).append(dict(code=400, route=label, to=[r['unit'], r['member']], miss=miss, by=sorted({req[f][1] for f in miss}),
                                                          lines=sorted({req[f][2] for f in miss if req[f][2]})))
                rm.setdefault('risk', []).append([cu, cmi, miss])
                n['risky'] += 1
    return n


def same_table_pairs(cfg, units, groups, qualified, roots):
    """시스템마다 따로 생긴 같은 이름의 테이블(groups: [[유닛, …]])을 어떻게 이을지: ([(a, b, 'same' | None)], 셈).
    같은 DB 로 확인되면 잇고, 다른 DB 로 확인되면 잇지 않고, 모르면 이어 두되 추정으로 표시한다(None). 판정은 atlas/dbid.py 가 하고 접속 정보는 받아 오지 않는다.
    설정의 시스템에 database 를 적었으면(사람이 붙인 이름) 그것끼리는 이름이 같은지로 정한다."""
    by_id, memo, used = {s['id']: s for s in cfg['systems']}, {}, {}
    for u in units:
        for m in u.get('m', []) if groups else ():
            for x in m.get('sql', []):
                for t, _ in x[4]:
                    used.setdefault((u['sys'], t.upper()), set()).add((x[0].rsplit('.', 1)[0] if x[0].count('.') > 1 else os.path.dirname(x[1]).replace('/', '.').split('java.')[-1].split('kotlin.')[-1], x[1]))

    def source(sid):
        if sid not in memo:
            s, root = by_id[sid], (roots or {}).get(by_id[sid]['source'])
            try:
                memo[sid] = DBID.Sources(root, s) if root else None
            except Exception as e:                        # 설정 파일 하나를 읽지 못했다고 분석이 멈추지 않게 한다. 모르는 것으로 둔다
                log_error(cfg['_dir'], 'cli', 'sync:dbid', e) if cfg.get('_dir') else None
                memo[sid] = None
        return memo[sid]

    def verdict(a, b):
        sa, sb = units[a]['sys'], units[b]['sys']
        da, db = by_id[sa].get('database'), by_id[sb].get('database')
        if da and db:
            return 'same' if da == db else 'other'
        A, B = source(sa), source(sb)
        if not A or not B:
            return None
        got = DBID.verdict(A, sorted(used.get((sa, units[a]['name'].upper()), ())), B, sorted(used.get((sb, units[b]['name'].upper()), ())))
        return None if got == 'other' and (a in qualified or b in qualified) else got
    out, n = [], dict(same=0, other=0, unknown=0)
    for tabs in groups:
        said = {(a, b): verdict(a, b) for i, a in enumerate(tabs) for b in tabs[i + 1:]}
        root = {t: t for t in tabs}

        def top(t):
            while root[t] != t:
                t = root[t]
            return t
        for want in ('same', None):                       # 확인된 것부터 잇고, 모르는 것은 아직 이어지지 않은 것끼리만 잇는다
            for (a, b), v in said.items():
                if v == want and top(a) != top(b) and not any(w == 'other' and {top(x), top(y)} == {top(a), top(b)} for (x, y), w in said.items()):
                    root[top(b)] = top(a)
                    out.append((a, b, v))
        n['same'] += sum(v == 'same' for v in said.values())
        n['other'] += sum(v == 'other' for v in said.values())
        n['unknown'] += sum(v is None for v in said.values())
    return out, n


def link(cfg, results, sources, rules, roots=None):
    """묶음 결과들을 하나로 합치고 시스템 사이의 선을 만든다. results: [(묶음, 결과)] (설정 순서). roots: 소스 이름 → 폴더(같은 테이블이 같은 DB 의 것인지 볼 때 설정 파일을 읽는다)."""
    L = cfg.get('link', {})
    sysmap = {s['id']: s for s in cfg['systems']}
    lang_of = lambda u: sysmap[u['sys']]['lang'] if u['sys'] in sysmap else '-'
    ns_of = lambda u: sysmap[u['sys']].get('ns', u['sys']) if u['sys'] in sysmap else u['sys']
    units, edges, routes, http, dbacc, tables, others, svc, mtok, hosts, unread, sites, alts, missed, qualified = [], [], [], [], [], [], [], {}, {}, [], [], [], {}, [], set()
    doubt, screens = {}, []
    for group, res in results:
        off = len(units)
        for u in res['units']:
            r = dict(rt='unit', i=len(units), **u)
            r['src'] = group['source']
            for m in r.get('m', []):
                if m.get('c'):
                    m['c'] = [[t + off, tm] for t, tm in m['c']]
                if m.get('cc'):
                    m['cc'] = [[t + off, tm] for t, tm in m['cc']]
                if m.get('nav'):
                    m['nav'] = [[x[0] + off, *x[1:]] for x in m['nav']]
            if r.get('nav'):
                r['nav'] = [[x[0] + off, *x[1:]] for x in r['nav']]
            units.append(r)
        edges += [dict(e, s=e['s'] + off, t=e['t'] + off) for e in res['edges']]
        P = res['ports']
        routes += [dict(method=m, path=p, segs=norm_path(p), unit=u + off, member=mi, rule=rule) for m, p, u, mi, rule in P['routes']]
        http += [[u + off, mi, m, p, rule, pos] for u, mi, m, p, rule, pos in P['http']]
        dbacc += [[u + off, mi, style, name, op, rule] for u, mi, style, name, op, rule in P['db']]
        tables += [[u + off, name, rule] for u, name, rule in P.get('tables', [])]
        others += [[k, role, key, u + off, mi, rule] for k, role, key, u, mi, rule in P.get('other', [])]
        for sid, hits in P['svc'].items():
            svc.setdefault(sid, {}).update({u + off: n for u, n in hits})
        mtok.update({int(u) + off: t for u, t in P['mtok'].items()})
        hosts += [[u + off, h] for u, h in P.get('hosts', [])]
        unread += P.get('unread', [])
        qualified |= {t + off for t in P.get('qualified', [])}
        alts.update({(u + off, pos): hs for u, pos, hs in P.get('alts', [])})
        doubt.update({(u + off, pos): why for u, pos, why in P.get('doubt', [])})
        screens += [[u + off, *x] for u, *x in P.get('screens', [])]
        missed += [[u + off, mi, *x] for u, mi, *x in P.get('unread_calls', [])]
        sites += [[kind, name, argi, u + off, mi, v, above] for kind, name, argi, u, mi, v, above in P.get('unread_sites', [])]
    n_code = len(units)

    # API: 호출 후보 ↔ 제공 라우트. 한 지도에 서버가 여럿이면 경로만으로는 대상을 정할 수 없어, 근거가 강한 순서로 가린다 (resolve_calls 설명 참고)
    ext_cfg = cfg.get('external', [])
    api = resolve_calls(cfg, units, routes, http, hosts, alts, doubt)
    api, adopted, routes, http = self_repair(cfg, units, routes, http, hosts, sites, api, alts, doubt)
    note_unread_calls(units, api['diag'], missed)
    note_screens(cfg, units, routes, api, screens)
    agg = {}
    for u, mi, rule, r, how in api['resolved']:
        a = agg.setdefault((u, r['unit']), dict(w=0, routes=[], rules=[], sure=0, how=how))
        a['w'] += 1
        a['sure'] += how not in GUESS_HOW
        label = f"{r['method']} {r['path']}"
        if label not in a['routes']:
            a['routes'].append(label)
        if rule not in a['rules']:
            a['rules'].append(rule)
        if mi is not None:
            lst = units[u]['m'][mi].setdefault('h', [])
            if [r['unit'], r['member'], label] not in lst and r['member'] is not None:
                lst.append([r['unit'], r['member'], label])
    flow_n = data_flow(units, n_code, api['resolved'])
    # DB: 접근 ↔ 테이블 (스키마 어댑터가 만든 테이블 유닛 + 규칙이 낸 테이블 제공 접점)
    table_idx, proc_idx = {}, {}
    for i, u in enumerate(units):
        if u['kind'] == 'table':
            table_idx.setdefault((u['sys'], norm_table(u['name'])), i)
        elif u['kind'] == 'proc':
            proc_idx.setdefault((u['sys'], u['name'].upper()), i)
    for i, name, rule in tables:
        table_idx.setdefault((units[i]['sys'], norm_table(name)), i)
    db_edges = {}
    for u, mi, style, name, op, rule in dbacc:
        want = sysmap.get(units[u]['sys'], {}).get('db')
        key = norm_table(name)
        cand = [t for (sid, k), t in table_idx.items() if (k == key or k == key.rstrip('s') or k.rstrip('s') == key) and (not want or sid == want)]
        if style == 'proc':           # 저장 프로시저: 테이블과 이름이 같아도 다른 것이다
            cand = [t for t in [proc_idx.get((units[u]['sys'], name.upper()))] if t is not None]
        cand.sort(key=lambda t: units[t]['sys'] != units[u]['sys'])        # 이름이 같은 테이블이 여러 서버에 있으면 자기 서버의 것 (매퍼 SQL 에서 만든 테이블)
        if not cand or cand[0] == u:
            continue
        t = cand[0]
        d = db_edges.setdefault((u, t), dict(r=0, w=0, x=0, rules=[]))
        if rule not in d['rules']:
            d['rules'].append(rule)
        for ch in op:                 # 'rw' 는 읽기와 쓰기 둘 다
            d[ch] += 1
            if mi is not None:
                lst = units[u]['m'][mi].setdefault('db', [])
                if [t, ch] not in lst:
                    lst.append([t, ch])
    # 메시지 토픽 등: 같은 종류·같은 키의 제공 ↔ 사용
    msg = {}
    prov = {}
    for kind, role, key, u, mi, rule in others:
        if role == 'provide':
            prov.setdefault((kind, key), []).append((u, mi, rule))
    for kind, role, key, u, mi, rule in others:
        if role != 'consume':
            continue
        for pu, pmi, prule in prov.get((kind, key), []):
            if pu != u:
                d = msg.setdefault((pu, u), dict(w=0, keys=[], kind=kind, rules=[prule, rule]))     # 방향: 발행 → 구독
                d['w'] += 1
                if key not in d['keys']:
                    d['keys'].append(key)
    # 외부·기기 서비스
    catalog = [R for p in rules for R in p['rules'] if R['type'] == 'service']
    name_rules = L.get('service_units', {})
    svc_edges = {}
    for S in catalog:
        hits = []
        for i in range(n_code):
            u = units[i]
            if not u['file'] or u['kind'] in ('table', 'enum', 'proc'):
                continue
            n = svc.get(S['id'], {}).get(i, 0) + (1 if S['id'] in name_rules and re.search(name_rules[S['id']], u['name']) else 0)
            if n:
                hits.append((i, n))
        if hits:
            ui = len(units)
            units.append(dict(rt='unit', i=ui, id=f"{S['sys']}:{S['name']}", sys=S['sys'], mod='서비스', name=S['name'], kind='service', decl='external',
                              file='', line=0, loc=0, doc=S.get('desc', ''), src=''))
            for i, n in hits:
                svc_edges[(i, ui)] = n
    # 소스 없는 시스템(레거시 등): 시스템마다 유닛 하나. 우리 코드가 부르는 API 가 멤버가 되고, 부르는 쪽에서 선이 온다
    ext_edges = {}

    def received(xid, ui, members):
        """소스 없는 쪽으로 간 호출을 그 유닛의 멤버로 만들고, 부르는 쪽에서 오는 선을 모은다."""
        seen = {}
        for u, mi, method, segs, rule in api['external'].get(xid, []):
            shown = f"{method} /" + '/'.join('{' + g[1:] + '}' if g.startswith(':') else g for g in segs)
            key = (method, tuple(':' if g.startswith(':') else g for g in segs))
            if key not in seen:
                seen[key] = len(members)
                members.append(dict(n=shown, s=shown, l=0, e=0, route=shown))
            label = members[seen[key]]['route']
            d = ext_edges.setdefault((u, ui), dict(w=0, routes=[], rules=[]))
            d['w'] += 1
            if label not in d['routes']:
                d['routes'].append(label)
            if rule not in d['rules']:
                d['rules'].append(rule)
            if mi is not None:
                lst = units[u]['m'][mi].setdefault('h', [])
                if [ui, seen[key], label] not in lst:
                    lst.append([ui, seen[key], label])
    for x in ext_cfg:
        ui, members = len(units), []
        received(x['id'], ui, members)
        rec = dict(rt='unit', i=ui, id=f"{x['id']}:api", sys=x['id'], mod='외부 API', name=x.get('name', x['id']), kind='service', decl='external', file='', line=0, loc=0,
                   doc=x.get('desc') or '소스가 없는 시스템. 우리 코드가 이쪽으로 보내는 요청만 보인다.', src='')
        if members:
            rec['m'] = members[:120]
        units.append(rec)
    # 서버 구성(웹서버·WAS·게이트웨이): 항목마다 유닛 하나. 멤버는 인스턴스(환경·주소)이고, 뒤가 비어 있는 항목은 레거시처럼 받은 호출도 멤버로 든다.
    # 코드가 아니라 사람이 적은 정보다. 요청이 서버 코드에 닿기 전에 거치는 곳을 지도에 올려, 앱과 서버 사이가 어떻게 이어지는지 보이게 한다.
    iv = infra_view(cfg)
    known = {s['id']: s['name'] for s in cfg['systems']}
    known.update({x['id']: x.get('name', x['id']) for x in ext_cfg})
    known.update({nid: n.get('name', nid) for nid, n in iv['nodes'].items()})
    for nid, n in iv['nodes'].items():
        ui, members, info = len(units), [], n.get('host_info', {})
        for h in n.get('hosts', []):
            hi = info.get(h, {})
            members.append(dict(n=h, s=' · '.join(v for v in (hi.get('env'), h, hi.get('note')) if v), l=0, e=0, k='inst'))
        if nid in iv['ends']:
            received(nid, ui, members)
        rec = dict(rt='unit', i=ui, id=f"{nid}:node", sys=nid, mod='서버 구성', name=n.get('name', nid), kind='service', decl='infra', file='', line=0, loc=0, doc=n.get('note', ''), src='',
                   infra=dict(kind=n.get('kind', 'web'), product=n.get('product', ''), path=n.get('path', []), to=[t for t in n.get('to', []) if t in known and t != nid]))
        if members:
            rec['m'] = members[:160]
        units.append(rec)
    # 플랫폼 간 대응 구현: 주석이 다른 묶음의 이름을 가리키거나, 지정한 시스템 쌍에서 타입 이름이 같을 때
    MS = set(L.get('mirror_systems') or [s['id'] for s in cfg['systems'] if s['lang'] not in ('prisma',)])
    mirror, all_names = {}, {}
    for i in range(n_code):
        u = units[i]
        if u['sys'] in MS:
            all_names.setdefault(u['name'], []).append(i)
            if u.get('decl') == 'file' and lang_of(u) == 'ts':
                all_names.setdefault(u['name'] + '.ts', []).append(i)
    for i in range(n_code):
        u = units[i]
        if u['sys'] not in MS or not u['file']:
            continue
        for tok in mtok.get(i, []):
            for cand in dict.fromkeys((tok, tok.split('.')[0], re.sub(r'\.ts$', '', tok))):
                found = all_names.get(cand, [])
                if any(ns_of(units[t]) == ns_of(u) for t in found):
                    continue
                for t in found:
                    if (t, i) not in mirror:
                        mirror[(i, t)] = 'doc'
    for a_sys, b_sys in L.get('twins', []):
        b_names = {}
        for i in range(n_code):
            if units[i]['sys'] == b_sys:
                b_names.setdefault(units[i]['name'], []).append(i)
        for i in range(n_code):
            u = units[i]
            if u['sys'] == a_sys and len(u['name']) >= 9:
                for t in b_names.get(u['name'], []):
                    if (i, t) not in mirror and (t, i) not in mirror:
                        mirror[(i, t)] = 'name'
    # 같은 이름의 테이블이 여러 시스템 아래에 따로 생긴 것(두 서버의 SQL 이 같은 테이블 이름을 쓴다): 합치지 않고 대응 관계로 잇는다.
    # 접속 설정을 견줘 다른 DB 로 확인되면 잇지 않고, 알 수 없으면(설정이 환경마다 다르거나 밖에서 들어온다) 추정으로 표시한다(same_table_pairs).
    # 같은 DB 여도 서버마다 SQL 에 나온 컬럼이 달라 합치지 않고 따로 보인다.
    # 매퍼 SQL 에서 만든 테이블(decl 'table')만 잇는다. Prisma 모델처럼 스키마가 자기 DB 를 따로 밝힌 것은 서비스마다 다른 DB 라 잇지 않는다.
    # 이름은 대소문자만 가리지 않고 그대로 견준다(LOAN_RECORD 와 LOANRECORD 는 다른 테이블). 대응 관계를 보는 시스템(link.mirror_systems)만,
    # link.same_tables 가 false 면 잇지 않는다.
    same_tab = {}
    for i in range(n_code):
        if units[i]['kind'] == 'table' and units[i].get('decl') == 'table' and units[i]['sys'] in MS and L.get('same_tables', True) is not False:
            same_tab.setdefault(units[i]['name'].upper(), []).append(i)
    tab_groups = []
    for key, idx in same_tab.items():
        first = {}
        for i in idx:
            first.setdefault(units[i]['sys'], i)
        if len(first) > 1:
            tab_groups.append(list(first.values()))
    pairs, same_n = same_table_pairs(cfg, units, tab_groups, qualified, roots)
    unsure_tab = {(a, b) for a, b, v in pairs if v is None}
    for a, b, _ in pairs:
        mirror.setdefault((a, b), 'table')

    for (s, t), a in agg.items():
        edges.append(dict(s=s, t=t, k='http', w=a['w'], routes=a['routes'], by=a['rules'], **({} if a['sure'] else {'guess': 1, 'why': a['how']})))
    for (s, t), d in ext_edges.items():
        edges.append(dict(s=s, t=t, k='http', w=d['w'], routes=d['routes'], by=d['rules']))
    for (s, t), d in db_edges.items():
        edges.append(dict(s=s, t=t, k='db', w=d['r'] + d['w'] + d['x'], ops=''.join(ch for ch in 'rwx' if d[ch]), by=d['rules']))
    for (s, t), d in msg.items():
        edges.append(dict(s=s, t=t, k='msg', w=d['w'], keys=d['keys'], topic=d['kind'], by=d['rules']))
    for (s, t), w in svc_edges.items():
        edges.append(dict(s=s, t=t, k='svc', w=w))
    for (s, t), how in mirror.items():
        edges.append(dict(s=s, t=t, k='mirror', w=1, how=how, **({'guess': 1} if how == 'table' and (s, t) in unsure_tab else {})))

    # 요청이 어느 길(웹서버 → WAS → …)로 들어가는가. 부르는 시스템의 코드에 그 길 위 항목의 주소가 적혀 있으면 그 길이고,
    # 적힌 것이 없으면 그 서버로 들어가는 길이 하나뿐일 때만 그 길로 본다. 서버 자신의 주소를 적어 둔 시스템은 거치지 않고 바로 부르는 것으로 본다.
    said = {}
    for u, h in hosts:
        said.setdefault(units[u]['sys'], set()).add(norm_host(h))
    own_hosts = {s['id']: s.get('hosts', []) for s in cfg['systems']}
    via = []
    for cs, ts in sorted({(units[a]['sys'], units[b]['sys']) for a, b in list(agg) + list(ext_edges)}):
        ways = iv['paths'].get(ts, [])
        if cs == ts or not ways or any(host_match(h, own_hosts.get(ts, [])) for h in said.get(cs, ())):
            continue
        named = [w for w in ways if any(host_match(h, iv['nodes'][w[0]].get('hosts', [])) for h in said.get(cs, ()))]
        whole = [c[:-1] for c in iv['chains'] if c[-1] == ts]
        pick = max(named, key=len) if named else whole[0] if len(whole) == 1 else None
        if pick:
            via.append([cs, ts, pick])

    # 인스턴스: 한 서버(또는 웹서버·WAS·레거시)에 묶어 둔 주소 하나하나. 코드가 같아도 주소가 다르면 붙는 앱이 다를 수 있으므로,
    # 주소마다 그 주소를 코드에 적어 둔 시스템(said)을 함께 적는다. to 는 그 주소로 온 요청이 닿는 곳(웹서버·WAS 면 그 뒤에 있는 것들)이다.
    # 등록하지 않은 주소라도, 그 주소를 적은 호출이 한 서버로만 갔으면 그 서버의 주소로 보고 '등록 전'(loose)으로 적는다.
    instances = []
    for oid, to, o in ([(s['id'], [s['id']], s) for s in cfg['systems']] + [(x['id'], [x['id']], x) for x in ext_cfg]
                       + [(nid, sorted(iv['reach'][nid]), n) for nid, n in iv['nodes'].items()]):
        for h in o.get('hosts', []):
            hi = o.get('host_info', {}).get(h, {})
            who = sorted(cs for cs, hs in said.items() if cs != oid and cs not in to and any(host_match(x, [h]) for x in hs))
            instances.append(dict(host=norm_host(h), sys=oid, to=to, said=who, **{k: str(hi[k]) for k in ('env', 'note') if hi.get(k)}))
    claimed = [i['host'] for i in instances]
    for h, sid in sorted(api.get('learned', {}).items()):
        if not host_match(h, claimed) and not _NOISE_HOST.match(h):
            instances.append(dict(host=h, sys=sid, to=[sid], said=sorted(cs for cs, hs in said.items() if cs != sid and h in hs), loose=1))

    used = set(u['sys'] for u in units)
    sub_of = lambda n: ' · '.join(v for v in (INFRA_KINDS.get(n.get('kind'), '서버 구성'), n.get('product'), f"주소 {len(n['hosts'])}" if n.get('hosts') else '') if v)
    systems = ([dict(id=s['id'], name=s['name'], sub=s.get('sub', ''), source=s['source']) for s in cfg['systems']]
               + [dict(id=x['id'], name=x.get('name', x['id']), sub=x.get('sub') or '소스 없음 · 보내는 요청만 표시', source='', ext=True) for x in ext_cfg]
               + [dict(id=nid, name=n.get('name', nid), sub=sub_of(n), source='', infra=n.get('kind', 'web')) for nid, n in iv['nodes'].items()] + [p for p in PSEUDO])
    sys_name = {s['id']: s['name'] for s in systems}
    pending = [dict(u=u, m=mi, call=f"{method} /" + '/'.join('{' + g[1:] + '}' if g.startswith(':') else g for g in norm_path(path)),
                    cands=[[sid, r['unit'], r['member'], f"{r['method']} {r['path']}"] for sid, r in per.items()], **(dict(why=why) if why else {})) for u, mi, method, path, rule, per, why in api['pending']]
    first = sources[0] if sources else {}
    meta = dict(rt='meta', repo=cfg.get('name', ''), systems=systems, sources=sources, analyzed=datetime.date.today().isoformat(),
                commit=first.get('commit', ''), branch=first.get('branch', ''), commit_date=first.get('commit_date', ''), dirty=first.get('dirty', False))
    if pending:
        meta['pending'] = pending[:300]          # 대상을 정하지 못한 호출. 틀린 선을 긋지 않고 사람이 고르게 둔다
    if api['diag']['prefixes']:
        meta['prefixes'] = api['diag']['prefixes'][:60]      # 코드 연결에서 추정한 앞 경로. 접속 로그의 경로를 맞출 때도 쓴다(ingest)
    if api['offmap']:
        meta['offmap'] = api['offmap'][:60]      # 지도에 없는 주소로 가는 호출. 레거시로 등록할 후보
    if api['hosts_seen']:
        meta['hosts_seen'] = api['hosts_seen'][:120]
    if instances:
        meta['instances'] = instances[:240]      # 주소(인스턴스)별: 어느 서버의 것이고, 어느 시스템의 코드에 적혀 있는가
    if iv['chains']:
        meta['chains'] = iv['chains']            # 서버 구성: 맨 앞 항목에서 서버까지의 길 [웹서버, WAS, …, 서버]
    services, svc_notes = SERVICES.resolve(cfg, units, {s['id'] for s in systems if s['id'] not in ('device', 'cloud')})
    if services:
        meta['services'] = services              # 서비스 묶음. 설정에 적었을 때만 있다
    if via:
        meta['via'] = via                        # [부르는 시스템, 불리는 시스템, 거치는 항목들]
    open_routes = [r for r in routes if not any(e['k'] == 'http' and e['t'] == r['unit'] and f"{r['method']} {r['path']}" in e['routes'] for e in edges)]
    summary = dict(units=len(units), members=sum(len(u.get('m', [])) for u in units), edges=len(edges),
                   by_kind={k: sum(1 for e in edges if e['k'] == k) for k in sorted(set(e['k'] for e in edges))},
                   routes=len(routes), open_routes=len(open_routes), http_candidates=len(http),
                   resolved=api['how'], pending=len(pending), offmap=len(api['offmap']), twins=api['twins'], diag=api['diag'],
                   unread=unread_patterns(cfg, unread, api['diag'], routes), auto=adopted,
                   findings=[dict(kind=k, id=sid, text=t) for k, sid, t in diag_findings(dict(diag=api['diag']), {s['id']: s['name'] for s in cfg['systems']})] + [dict(kind='services', id='', text=t) for t in svc_notes],
                   external={x['id']: dict(calls=len(api['external'].get(x['id'], [])), name=x.get('name', x['id'])) for x in ext_cfg},
                   infra={nid: dict(name=n.get('name', nid), calls=len(api['external'].get(nid, [])), end=nid in iv['ends']) for nid, n in iv['nodes'].items()},
                   flow=dict(flow_n, sql_missing=sum(res.get('stats', {}).get('dataflow', {}).get('unmatched_sql_ids', 0) for _, res in results),
                             missing_ns=sorted({ns for _, res in results for ns, _ in res.get('stats', {}).get('dataflow', {}).get('missing_ns', [])})[:6]),
                   tables=sum(1 for u in units if u['kind'] == 'table'),
                   same_tables=same_n,
                   procs=sum(1 for u in units if u['kind'] == 'proc'),
                   unmatched_db=sum(1 for x in dbacc if x[2] != 'proc' and not any(k[1] == norm_table(x[3]) for k in table_idx)))
    # 민감값 가리기: 코드에서 나온 경로 · 주소 · 예시에 섞인 값(IP, 계정, 키)을 결과에 싣기 전에 가린다. 맞추는 일은 위에서 원래 글로 끝났다.
    # 설정에 사람이 적은 것(시스템 이름, 서버 구성의 주소)은 가리지 않는다.
    mk = MASKING.Masker(cfg.get('mask', True))
    if mk.on:
        mk.keep_routes({r['path'] for r in routes} | {m['route'].split(' ', 1)[-1] for u in units for m in u.get('m', []) if m.get('route')})
        code_sys = {s['id'] for s in cfg['systems']}
        for key in ('offmap', 'hosts_seen', 'instances'):
            kept, seen = [], {}
            for o in meta.get(key, []):
                if o.get('owner') or (key == 'instances' and not o.get('loose')):      # 설정에 사람이 적은 주소는 그대로. 코드에서 배운 주소('등록 전' 포함)만 가린다
                    kept.append(o)
                    continue
                shown = mk.host(o['host'])
                if shown != o['host']:
                    o.update(host=shown, masked=1)          # 가린 주소는 설정에 옮겨 적을 수 없다: 화면이 등록 단추를 내지 않는다
                if o.get('paths'):
                    o['paths'] = mk.deep(o['paths'])
                if key == 'instances':                       # 가리면 같은 글이 되는 주소들은 한 줄로 합친다
                    k = (o['host'], o['sys'])
                    if k in seen:
                        seen[k]['said'] = sorted(set(seen[k]['said']) | set(o['said']))
                        continue
                    seen[k] = o
                kept.append(o)
            if key in meta:
                meta[key] = kept
        if meta.get('prefixes'):
            meta['prefixes'] = mk.deep(meta['prefixes'])
        if meta.get('pending'):
            meta['pending'] = mk.deep(meta['pending'])
        names = ('id', 'sys', 'mod', 'name', 'kind', 'decl', 'file', 'src', 'n', 'conf', 'nested', 'exports', 'tests')      # 이름 · 경로는 값이 아니다
        units = [mk.deep(u, keep=names) if u.get('sys') in code_sys and u.get('kind') != 'infra' else u for u in units]
        for e in edges:
            if e.get('routes'):
                e['routes'] = mk.deep(e['routes'])
        for key in ('diag', 'unread', 'findings'):
            summary[key] = mk.deep(summary[key])
    return [meta] + units + [dict(rt='edge', **e) for e in edges], summary


def fingerprints(records):
    """유닛별 지문. 번호나 줄 위치가 밀린 것은 변경으로 치지 않고, 내용·멤버·나가는 연결이 달라졌을 때만 바뀐다."""
    units = [r for r in records if r['rt'] == 'unit']
    out_edges = {}
    for e in records:
        if e['rt'] == 'edge':
            out_edges.setdefault(e['s'], []).append((e['k'], units[e['t']]['id'], e.get('routes'), e.get('ops')))
    fp = {}
    for u in units:
        body = [u['sys'], u['mod'], u['name'], u['kind'], u.get('file'), u.get('loc'), u.get('doc'), u.get('conf'), u.get('lit'),
                [[m['n'], m['s'], m['e'] - m['l'], m.get('d'), m.get('route'), m.get('lit'),
                  sorted([units[t]['id'], units[t]['m'][tm]['n']] for t, tm in m.get('c', []))] for m in u.get('m', [])],
                sorted(out_edges.get(u['i'], []), key=str)]
        fp[u['id']] = hashlib.sha1(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]
    return fp


def write_atomic(path, text):
    tmp = f'{path}.tmp-{os.getpid()}'
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write(text)
    os.replace(tmp, path)        # 같은 폴더 안 이름 바꾸기라 읽는 쪽은 옛 파일이나 새 파일 중 하나만 본다


# ───────────────────────────── 명령 ─────────────────────────────
# ───────────────────────────── 최근 변경: 소스의 커밋을 지도에 붙인다 ─────────────────────────────
# 오류가 새로 생겼을 때 먼저 묻는 것은 "그 무렵 무엇이 바뀌었나"다. 분석할 때마다 소스의 최근 커밋이 건드린 파일을 모아 둔다(atlas-changes.json).
# 커밋에서 가져오는 것은 시각, 짧은 해시, 제목 한 줄, 건드린 파일 경로뿐이다. 작성자와 바뀐 내용(diff)은 읽지 않는다.
# 읽기만 한다(git log). 설정에 "changes": false 를 적으면 모으지 않는다.
CHANGES_FILE = 'atlas-changes.json'
CHANGE_DAYS = 30
CHANGE_MAX = 3000


def recent_changes(cfg, roots, records):
    """소스마다 최근 CHANGE_DAYS 일의 커밋을 읽어 화면이 읽는 꼴로 만든다.
      commits  [{t: 커밋 시각(epoch 초), h: 짧은 해시, s: 제목, src: 소스, sys: 건드린 시스템들, n: 건드린 파일 수}]  새것부터
      files    {소스: {파일: [commits 의 자리…]}}  지도에 유닛으로 올라온 파일만
    git 저장소가 아닌 소스는 sources 에 git=False 로 적는다(그 소스는 '바뀌지 않았다'고 말할 수 없다)."""
    unit_files = {}
    for r in records:
        if r.get('rt') == 'unit' and r.get('file') and r.get('src'):
            unit_files.setdefault(r['src'], set()).add(r['file'])
    sys_roots = {}
    for sy in cfg['systems']:
        sys_roots.setdefault(sy['source'], []).append((sy['id'], [x.strip('/') for x in sy.get('roots', [])]))
    inside = lambda f, r: r in ('', '.') or f == r or f.startswith(r + '/')
    commits, files, srcs = [], {}, {}
    mk = MASKING.Masker(cfg.get('mask', True))          # 커밋 제목도 사람이 쓴 글이다
    for src in cfg['sources']:
        name, root = src['name'], roots[src['name']]
        if not git(root, 'rev-parse', '--git-dir'):
            srcs[name] = dict(git=False, commits=0)
            continue
        out = git(root, '-c', 'core.quotepath=off', 'log', f'--since={CHANGE_DAYS}.days.ago', '--no-merges', '--relative', '--name-only',
                  '--format=%x01%h%x02%ct%x02%s', '-n', str(CHANGE_MAX))
        n = 0
        for chunk in out.split('\x01')[1:]:
            head, *paths = chunk.split('\n')
            parts = head.split('\x02', 2)
            if len(parts) != 3 or not parts[1].isdigit():
                continue
            paths = [x.strip() for x in paths if x.strip()]
            if not paths:                                  # 이 소스의 폴더 밖만 건드린 커밋
                continue
            touched = sorted({sid for sid, rs in sys_roots.get(name, []) for f in paths if any(inside(f, r) for r in rs)})
            ci = len(commits)
            commits.append(dict(t=int(parts[1]), h=parts[0], s=mk.text(parts[2].strip()[:120]), src=name, sys=touched, n=len(paths)))
            n += 1
            for f in paths:
                if f in unit_files.get(name, ()):
                    files.setdefault(name, {}).setdefault(f, []).append(ci)
        srcs[name] = dict(git=True, commits=n)
    order = sorted(range(len(commits)), key=lambda i: -commits[i]['t'])       # 소스가 여럿이어도 새것부터 한 줄로
    pos = {old: new for new, old in enumerate(order)}
    return dict(generated=datetime.datetime.now().isoformat(timespec='seconds'), days=CHANGE_DAYS, tz=time.strftime('%z'), sources=srcs,
                commits=[commits[i] for i in order], files={sn: {f: sorted(pos[i] for i in ix)[:12] for f, ix in fs.items()} for sn, fs in files.items()})


def cmd_sync(cfg, args):
    SERVICES.read(cfg)                                     # 잘못 적은 설정은 오래 분석하기 전에 알린다
    store, version, rules = store_dir(cfg), engine_version(cfg), load_rules(cfg)
    out_dir = os.path.join(cfg['_dir'], cfg.get('out', '.'))
    with Lock(store):
        t0 = time.time()
        prev_manifest = {}
        mpath = os.path.join(out_dir, 'atlas-manifest.json')
        if os.path.exists(mpath):
            prev_manifest = json.load(open(mpath, encoding='utf-8'))
        prev_commits = {s['name']: s.get('commit') for s in prev_manifest.get('sources', [])}
        sources = []
        for src in cfg['sources']:
            info = prepare_source(cfg, src, fetch=not args.no_fetch, pull=args.pull)
            info['prev_commit'] = prev_commits.get(src['name'], '')
            sources.append(info)
        roots = {s['name']: source_root(cfg, s) for s in cfg['sources']}
        renamed, widened = upgrade_names(cfg), upgrade_rules(cfg)
        if renamed or widened:
            save_config(cfg)
        # 문법 패키지가 없어 읽을 수 없는 시스템은 건너뛰고 알린다. 설정이 "parser": "tree-sitter" 면 건너뛰지 않고 멈춘다.
        table = language_table(cfg.get('parser', 'auto'))
        skipped = [dict(id=s['id'], lang=s['lang'], need=table[s['lang']].split(': ')[1]) for s in cfg['systems']
                   if table.get(s['lang'], '').startswith('문법 없음') and cfg.get('parser') != 'tree-sitter']
        cfg = dict(cfg, systems=[s for s in cfg['systems'] if s['id'] not in {x['id'] for x in skipped}])
        results, report = [], []
        for g in groups_of(cfg):
            opts = dict(ns=g['ns'], api_hosts=cfg.get('api_hosts', []), rules=rules, parser=cfg.get('parser', 'auto'),
                        strings_xml=[p for s in g['systems'] for p in s.get('strings_xml', [])], skip_dirs=cfg.get('skip_dirs', []), mask=cfg.get('mask', True))
            key, nfiles = group_key(roots[g['source']], g, opts, version)
            cpath = os.path.join(store, 'groups', re.sub(r'[^\w.-]', '_', g['id']) + '.json')
            cached = json.load(open(cpath, encoding='utf-8')) if os.path.exists(cpath) and not args.force else None
            t1 = time.time()
            if cached and cached['key'] == key:
                res, status = cached['result'], 'reused'
            else:
                res, status = run_group(roots[g['source']], g['systems'], opts), 'analyzed'
                write_atomic(cpath, json.dumps(dict(key=key, result=res), ensure_ascii=False))
            results.append((g, res))
            parsers = res.get('stats', {}).get('parsers', {})
            report.append(dict(id=g['id'], systems=[s['id'] for s in g['systems']], files=nfiles, units=len(res['units']), status=status, ms=int((time.time() - t1) * 1000),
                               parser='tree-sitter' if parsers and all(v == 'tree-sitter' for v in parsers.values()) else '일부 tree-sitter' if 'tree-sitter' in parsers.values() else '내장'))
        # 데이터에는 '어느 커밋인가'만 넣는다. 직전 커밋은 실행할 때마다 달라질 수 있어 목록표에만 둔다
        records, summary = link(cfg, results, [{k: v for k, v in x.items() if k != 'prev_commit'} for x in sources], rules, roots)
        fp = fingerprints(records)
        fpath = os.path.join(store, 'fingerprints.json')
        old = json.load(open(fpath, encoding='utf-8')) if os.path.exists(fpath) else None
        changes = dict(added=[], removed=[], changed=[])
        if old is not None:
            changes = dict(added=sorted(k for k in fp if k not in old), removed=sorted(k for k in old if k not in fp),
                           changed=sorted(k for k in fp if k in old and old[k] != fp[k]))
        body = '[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in records) + '\n]\n'
        data_hash = hashlib.sha1(re.sub(r'"analyzed":"[^"]*",?', '', body).encode()).hexdigest()[:10]
        unchanged = prev_manifest.get('data_hash') == data_hash
        manifest = dict(name=cfg.get('name', ''), version=prev_manifest.get('version') if unchanged else datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + data_hash[:6],
                        built_at=datetime.datetime.now().isoformat(timespec='seconds'), engine=version, data_hash=data_hash, sources=sources, groups=report, skipped=skipped, summary=summary,
                        changes=prev_manifest.get('changes', changes) if unchanged else {k: v[:400] for k, v in changes.items()},
                        change_counts=prev_manifest.get('change_counts') if unchanged else {k: len(v) for k, v in changes.items()},
                        previous_version=prev_manifest.get('previous_version') if unchanged else prev_manifest.get('version'))
        os.makedirs(out_dir, exist_ok=True)
        if not unchanged:
            write_atomic(os.path.join(out_dir, 'atlas-data.json'), body)
            write_atomic(fpath, json.dumps(fp))
        chpath, chdoc = os.path.join(out_dir, CHANGES_FILE), None
        if cfg.get('changes', True) is False:
            if os.path.exists(chpath):
                os.remove(chpath)
        else:
            try:                                           # 커밋을 읽다가 난 문제로 분석 자체가 실패하지는 않게 한다
                chdoc = recent_changes(cfg, roots, records)
                write_atomic(chpath, json.dumps(chdoc, ensure_ascii=False, separators=(',', ':')))
            except Exception as e:
                log_error(cfg['_dir'], 'cli', 'sync:changes', e)
        write_atomic(mpath, json.dumps(manifest, ensure_ascii=False, indent=1))     # 목록표는 마지막에 쓴다: 화면은 이것을 보고 새 버전을 안다
    for s in sources:
        moved = f"{s['prev_commit']} → " if s['prev_commit'] and s['prev_commit'] != s['commit'] else ''
        print(f"소스 {s['name']}: " + (f"{s['branch']}@{moved}{s['commit']}{' (미커밋 수정 있음)' if s['dirty'] else ''}" if s['commit'] else 'git 저장소 아님 (현재 폴더 내용 기준)'))
    if widened:
        print(f"  모바일 앱 {', '.join(widened)}: 코드에 적힌 경로 문자열도 호출 후보로 읽게 했습니다.")
    for sid, old, new in renamed:
        print(f"  시스템 이름: {old} → {new}  (앱 이름을 찾아 바꿨습니다. 설정에서 고칠 수 있습니다)")
    for r in report:
        print(f"  묶음 {r['id']:<22} {'다시 분석' if r['status'] == 'analyzed' else '재사용   '} 파일 {r['files']:>4} · 유닛 {r['units']:>4} · {r['ms']:>5}ms · 파서 {r.get('parser', '내장')}")
    for x in skipped:
        print(f"  건너뜀 {x['id']}: {x['lang']} 문법이 없습니다. 설치: pip install tree-sitter {x['need']}  (requirements-parsers.txt 참고)")
    print(f"결과: 유닛 {summary['units']} · 메서드 {summary['members']} · 연결 {summary['edges']} {summary['by_kind']}")
    print(f"접점: 제공 API {summary['routes']}개 중 호출자 없는 것 {summary['open_routes']}개 · 호출 후보 {summary['http_candidates']}개")
    n_miss = sum(x.get('unread_calls', 0) for x in summary['diag']['systems'])
    if n_miss:
        print(f"읽지 못한 호출 {n_miss}개: 요청을 보내지만 주소를 읽지 못했습니다. 그 주소로 가는 선은 지도에 없습니다. 자리는 아래 연결 진단에 있습니다.")
    how, names = summary.get('resolved', {}), dict(unique='맞는 서버가 하나', host='주소', calls='설정', self='자기 시스템', mention='코드에 적힌 주소', source='같은 저장소', affinity='주로 부르는 서버(추정)', **{'one-word': '한 조각 경로(추정)', 'elsewhere': '같은 주소를 쓰는 다른 서버(추정)', 'screen': '화면 경로와 같은 글(추정)', 'page': '브라우저가 옮겨 가는 주소(추정)', 'verb': '메서드를 모르는 호출(추정)'}, prefix='접두어를 맞춰서', external='레거시')
    if how:
        print('호출 대상: ' + ' · '.join(f'{names[k]} {how[k]}' for k in names if how.get(k)) + (f" · 확인 필요 {summary['pending']}" if summary.get('pending') else ''))
    fl = summary.get('flow') or {}
    if summary.get('tables') or summary.get('procs') or fl.get('apis'):
        print(f"데이터 흐름: 테이블 {summary.get('tables', 0)}개 · " + (f"저장 프로시저 {summary['procs']}개 · " if summary.get('procs') else '') + f"필드를 맞춘 API 호출 {fl.get('apis', 0)}개(맞은 필드 {fl.get('fields', 0)})"
              + (f" · 400 가능 호출 {fl['risky']}곳 (서버가 필수로 보는 값을 채우지 않고 보냅니다)" if fl.get('risky') else ''))
    st = summary.get('same_tables') or {}
    if any(st.values()):
        print('  두 시스템에 같은 이름으로 있는 테이블: ' + ' · '.join(x for x in (f"같은 DB 로 확인 {st['same']}" if st['same'] else '', f"다른 DB 라 잇지 않음 {st['other']}" if st['other'] else '',
              f"같은 DB 인지 알 수 없어 추정으로 이음 {st['unknown']} (설정의 시스템에 database 이름을 적으면 정해집니다)" if st['unknown'] else '') if x))
    if fl.get('sql_missing'):
        print(f"  매퍼 XML 을 찾지 못한 SQL 호출 {fl['sql_missing']}곳 (이름공간 예: {', '.join(fl.get('missing_ns', [])[:3])}). 매퍼가 라이브러리 안에 있거나 다른 폴더에 있으면 시스템 설정의 mapper_roots 에 그 폴더를 적어 주세요.")
    for a in summary.get('auto', []):
        what = f"어노테이션 @{a['name']}" if a['kind'] == 'ann' else f"호출 {a['name']}(…)"
        print(f"  스스로 읽은 꼴: {a['sys']} 의 {what} {a['n']}개를 {'API 정의' if a['role'] == 'provide' else 'API 호출'}로 읽었습니다. 그렇게 보니 호출 {a['gain']}개가 이어졌습니다.")
    for sid, x in summary.get('external', {}).items():
        print(f"  레거시 {x['name']}: 이쪽으로 보내는 호출 {x['calls']}개" + ('' if x['calls'] else '  ← 맞는 호출이 없습니다. 주소(hosts)·경로 꼴(paths)을 확인하세요'))
    if summary.get('pending'):
        print(f"  확인 필요 {summary['pending']}개: 경로가 여러 서버에 맞아 선을 긋지 않았습니다. 화면의 '확인이 필요한 호출'에서 고르거나 설정의 link.calls 에 적어 주세요.")
    if summary.get('offmap'):
        print(f"  지도에 없는 주소로 가는 호출이 {summary['offmap']}곳 있습니다. 레거시라면 설정의 external 에 등록하면 지도에 나옵니다.")
    for a, b in summary.get('twins', []):
        print(f"  주의: {a} 와 {b} 의 API 목록이 똑같습니다. 같은 서버를 두 번 넣었다면 하나를 빼세요.")
    print_diag(summary, {s['id']: s['name'] for s in cfg['systems']})
    for f in summary['findings']:
        if f['kind'] == 'services':
            print('  주의: ' + f['text'])
    if chdoc and chdoc['commits']:
        print(f"최근 변경: 지난 {CHANGE_DAYS}일의 커밋 {len(chdoc['commits'])}개 · 지도에 있는 파일을 건드린 것 {len({i for fs in chdoc['files'].values() for ix in fs.values() for i in ix})}개")
    if unchanged:
        print(f"변경 없음. 버전 {manifest['version']} 유지 · {time.time() - t0:.1f}초")
    else:
        c = manifest['change_counts']
        print(f"새 버전 {manifest['version']} · 추가 {c['added']} · 삭제 {c['removed']} · 변경 {c['changed']} · {time.time() - t0:.1f}초")
    return manifest


def app_name(kind, start, top):
    """모바일 앱의 이름. start(소스 폴더)에서 top(저장소 맨 위)까지 올라가며 찾는다.
    화면에 보이는 이름(iOS 의 표시 이름, Android 의 app_name)을 먼저 쓰고, 없으면 프로젝트 이름을 쓴다. 못 찾으면 빈 문자열."""
    def grab(path, pattern):
        try:
            text = open(path, encoding='utf-8', errors='replace').read(800_000)
        except OSError:
            return ''
        for m in re.finditer(pattern, text):
            v = m.group(1).strip().strip('"').strip()
            if v and not re.search(r'[$@{}]', v):       # $(PRODUCT_NAME) · @string/… 처럼 다른 곳을 가리키는 값은 건너뛴다
                return v
        return ''
    d, top, fallback = os.path.abspath(start), os.path.abspath(top), ''
    while True:
        if kind == 'ios':
            projects = sorted(glob.glob(os.path.join(d, '*.xcodeproj')))
            for proj in projects:
                shown = grab(os.path.join(proj, 'project.pbxproj'), r'INFOPLIST_KEY_CFBundleDisplayName\s*=\s*([^;\n]+);')
                if shown:
                    return shown
                fallback = fallback or os.path.splitext(os.path.basename(proj))[0]
            shown = grab(os.path.join(d, 'Info.plist'), r'<key>CFBundleDisplayName</key>\s*<string>([^<]*)</string>')
            if shown:
                return shown
            fallback = fallback or grab(os.path.join(d, 'Package.swift'), r'\bname:\s*"([^"]+)"')
            if projects:
                break
        else:
            shown = grab(os.path.join(d, 'res', 'values', 'strings.xml'), r'<string\s+name="app_name"[^>]*>([^<]+)</string>')
            if shown:
                return shown
            for f in ('settings.gradle.kts', 'settings.gradle'):
                fallback = fallback or grab(os.path.join(d, f), r'rootProject\.name\s*=\s*["\']([^"\']+)["\']')
        if d == top or os.path.dirname(d) == d or not d.startswith(top):
            break
        d = os.path.dirname(d)
    return fallback


def flutter_name(cur):
    """Flutter 앱의 화면에 보이는 이름: Android 의 app_name · android:label, iOS 의 표시 이름에서 찾는다. 없으면 빈 문자열(그때는 pubspec 의 이름을 쓴다)."""
    def grab(path, pattern):
        try:
            m = re.search(pattern, open(path, encoding='utf-8', errors='replace').read(400_000))
        except OSError:
            return ''
        v = m.group(1).strip() if m else ''
        return '' if not v or re.search(r'[$@{}]', v) else v
    main = os.path.join(cur, 'android', 'app', 'src', 'main')
    return (grab(os.path.join(main, 'res', 'values', 'strings.xml'), r'<string\s+name="app_name"[^>]*>([^<]+)</string>')
            or grab(os.path.join(main, 'AndroidManifest.xml'), r'android:label="([^"]+)"')
            or grab(os.path.join(cur, 'ios', 'Runner', 'Info.plist'), r'<key>CFBundleDisplayName</key>\s*<string>([^<]*)</string>'))


OLD_APP_NAMES = {'iOS 앱': 'ios', 'Android 앱': 'android'}      # 예전에 붙이던 이름. 앱이 여럿이면 구분이 안 된다


def app_label(kind, name):
    """지도에 보일 모바일 시스템 이름: 앱 이름 + 플랫폼. 앱 이름을 못 찾으면 예전처럼 플랫폼만 적는다."""
    plat = 'iOS' if kind == 'ios' else 'Android'
    return (name if plat.lower() in name.lower() else f'{name} {plat}') if name else f'{plat} 앱'


def upgrade_rules(cfg):
    """예전에 등록된 모바일 앱에도 '경로 문자열 그물'을 켠다. 새로 추가하는 앱에는 detect 가 처음부터 넣는다."""
    changed = []
    for s in cfg['systems']:
        rules = s.get('rules') or []
        if ('client-path-arg' in rules or 'client-base-url' in rules) and 'client-slash-literal' not in rules and 'client-slash-literal' not in (s.get('rules_off') or []):
            s['rules'] = rules + ['client-slash-literal']
            changed.append(s['id'])
    return changed


def upgrade_names(cfg):
    """예전 이름('iOS 앱' · 'Android 앱')으로 등록된 모바일 시스템을 앱 이름으로 바꾼다. 사람이 고친 이름은 건드리지 않는다."""
    changed = []
    tops = {s['name']: source_root(cfg, s) for s in cfg['sources']}
    for s in cfg['systems']:
        kind, top = OLD_APP_NAMES.get(s['name']), tops.get(s['source'])
        if kind and top and os.path.isdir(top) and s.get('roots'):
            new = app_label(kind, app_name(kind, os.path.join(top, s['roots'][0]), top))
            if new != s['name']:
                changed.append((s['id'], s['name'], new))
                s['name'] = new
    return changed


IOS_DEP_DIRS = {'Carthage', 'Pods', 'Vendor', 'vendor', 'ThirdParty', 'Third-Party', 'thirdparty'}      # Xcode 프로젝트 옆에 두는 남의 코드


def detect(root, name):
    """폴더를 훑어 시스템 후보를 만든다. 결과는 설정 파일에 적히고, 사람이 고칠 수 있다."""
    found = []

    def rel(p):
        return os.path.relpath(p, root)

    def has(d, ext, depth=4):
        for cur, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            if cur[len(d):].count(os.sep) > depth:
                dirs[:] = []
            if any(f.endswith(ext) for f in fs):
                return True
        return False

    def count(d, exts):
        n = 0
        for cur, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            n += sum(1 for f in fs if f.endswith(exts))
        return n

    for cur, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith('.'))
        depth = cur[len(root):].count(os.sep)
        if depth > 3:
            dirs[:] = []
            continue
        base = os.path.basename(cur) or name
        if 'pubspec.yaml' in fs and has(os.path.join(cur, 'lib'), '.dart', 12):
            pub = open(os.path.join(cur, 'pubspec.yaml'), encoding='utf-8', errors='replace').read()
            pkg = (re.search(r'^name:\s*([\w.\-]+)', pub, re.M) or [None, base])[1]
            found.append(dict(id=base.lower(), name=flutter_name(cur) or pkg, sub='Flutter · Dart' if re.search(r'^\s*flutter\s*:', pub, re.M) else 'Dart', lang='dart', roots=[rel(os.path.join(cur, 'lib'))],
                              tests=[[rel(os.path.join(cur, 'test')), '.dart']] if os.path.isdir(os.path.join(cur, 'test')) else [], rules=['client-slash-literal']))
            dirs[:] = []          # android/ · ios/ 는 Flutter 가 만든 껍데기다
        elif any(d.endswith('.xcodeproj') for d in dirs) or 'Package.swift' in fs:
            # Swift 앱과 Objective-C 앱. 둘이 섞여 있으면 파일이 많은 쪽 언어로 읽는다(시스템 하나는 언어 하나)
            src_dirs = [d for d in dirs if not d.endswith(('.xcodeproj', '.xcworkspace', 'Tests', 'UITests')) and d not in IOS_DEP_DIRS]      # 받아 온 의존성(Carthage 등)은 세지도 읽지도 않는다
            n_swift, n_objc = sum(count(os.path.join(cur, d), ('.swift',)) for d in src_dirs), sum(count(os.path.join(cur, d), ('.m', '.mm')) for d in src_dirs)
            objc = n_objc > n_swift
            ext = ('.m', '.mm') if objc else '.swift'
            roots = [rel(os.path.join(cur, d)) for d in src_dirs if has(os.path.join(cur, d), ext)]
            tests = [[rel(os.path.join(cur, d)), e] for d in dirs if d.endswith('Tests') and not d.endswith('UITests') for e in (('.m', '.mm') if objc else ('.swift',))]
            if roots:
                found.append(dict(id='ios', name=app_label('ios', app_name('ios', os.path.join(root, roots[0]), cur)), sub='Objective-C' if objc else 'Swift', lang='objc' if objc else 'swift', ns='apple', roots=roots, tests=tests,
                                  rules=['client-slash-literal'] if objc else ['client-path-arg', 'client-slash-literal']))
            dirs[:] = []
        elif any(f in ('build.gradle', 'build.gradle.kts', 'pom.xml') for f in fs):
            for lang, sub, ext in (('kotlin', 'src/main/kotlin', '.kt'), ('kotlin', 'src/main/java', '.kt'), ('java', 'src/main/java', '.java')):   # Android 는 Kotlin 을 java 폴더에 두기도 한다
                roots = sorted(rel(p) for p in glob.glob(os.path.join(cur, '**', sub), recursive=True) if has(p, ext, 12))
                if roots:
                    android = any(os.path.exists(os.path.join(root, r, '..', 'AndroidManifest.xml')) for r in roots)
                    found.append(dict(id='android' if android else base.lower(), name=app_label('android', app_name('android', os.path.join(root, roots[0]), cur)) if android else base, sub=('Kotlin' if lang == 'kotlin' else 'Java') + (' · Android' if android else ' · JVM'),
                                      lang=lang, roots=roots, tests=[[r.replace('/main/', '/test/'), ext] for r in roots if os.path.isdir(os.path.join(root, r.replace('/main/', '/test/')))],
                                      rules=['client-base-url', 'client-slash-literal'] if android else []))
            dirs[:] = []
        elif 'package.json' in fs:
            pkg = open(os.path.join(cur, 'package.json'), encoding='utf-8', errors='replace').read()
            roots = [rel(os.path.join(cur, d)) for d in ('src', 'app', 'lib', 'pages', 'components', 'server') if os.path.isdir(os.path.join(cur, d))] or [rel(cur)]
            server = bool(re.search(r'"(@nestjs/core|express|fastify|koa|hono)"', pkg))
            s = dict(id=base.lower(), name=base, sub='NestJS' if '@nestjs/core' in pkg else 'Next.js' if '"next"' in pkg else 'Node.js' if server else 'Web', lang='ts', roots=roots,
                     rules=[] if '@nestjs/core' in pkg else ['client-slash-literal'])
            if os.path.isdir(os.path.join(cur, 'test')):
                s['tests'] = [[rel(os.path.join(cur, 'test')), '.js']]
            if '"next"' in pkg:
                s['alias_root'] = rel(cur) if rel(cur) != '.' else ''
            found.append(s)
            schema = os.path.join(cur, 'prisma', 'schema.prisma')
            if os.path.exists(schema):
                found.append(dict(id=base.lower() + '-db', name=base + ' DB', sub='Prisma 스키마', lang='prisma', roots=[rel(schema)]))
                s['db'] = base.lower() + '-db'
            dirs[:] = [d for d in dirs if d not in ('src', 'app', 'lib', 'pages', 'components', 'server', 'test', 'tests', 'public', 'prisma')]
        elif any(f in ('pyproject.toml', 'requirements.txt', 'setup.py', 'manage.py') for f in fs) and has(cur, '.py'):
            found.append(dict(id=base.lower(), name=base, sub='Python', lang='python', roots=[rel(cur)]))
            dirs[:] = []
        elif 'go.mod' in fs:
            found.append(dict(id=base.lower(), name=base, sub='Go', lang='go', roots=[rel(cur)]))
            dirs[:] = []
    return found


def unread_patterns(cfg, raw, diag, routes=()):
    """엔진이 모은 '읽지 못한 꼴'을 화면에 보일 목록으로. 경로처럼 생긴 문자열이 어노테이션·호출 인자로 놓여 있는데 어느 규칙도 읽지 않은 자리다.
    hint 는 그 꼴이 API 정의(provide)로 보이는지 호출(consume)로 보이는지에 대한 어림이다. 화면에서는 둘 다 고를 수 있다."""
    apps = {s['id'] for s in cfg['systems'] if any(r.startswith('client-') for r in s.get('rules') or [])}
    served = {x['id'] for x in diag['systems'] if x['routes']}
    out, ignored = [], set(cfg.get('link', {}).get('ignore_patterns', []))
    for sid, kind, name, argi, n, ex, *more in raw:
        beside = more[0] if more else []
        if n < 3 or pattern_id(sid, kind, name, argi) in ignored:
            continue
        if sum(1 for v in ex if match_route(routes, None, norm_path(v))) * 2 >= len(ex):      # 그 문자열들이 이미 있는 API 와 같다: 다른 방법(경로 문자열 그물 등)으로 이어진 꼴이라 알릴 것이 없다
            continue
        weak = sum(1 for v in ex if v.startswith('/')) * 2 < len(ex)       # 슬래시로 시작하지 않는 것이 대부분: 경로가 아닐 가능성이 크다. 화면에서는 접어 둔다
        ex = ex[:3]
        hint = 'consume' if sid in apps else 'provide' if kind == 'ann' or sid in served and re.search(r'(?i)(rout|mapping|handle|register|endpoint|path)', name) else 'consume'
        out.append(dict(id=pattern_id(sid, kind, name, argi), sys=sid, kind=kind, name=name, argi=argi, n=n, ex=ex, hint=hint, weak=weak, beside=[[b, k] for b, k in beside]))
    return sorted(out, key=lambda x: (x['weak'], -x['n']))[:24]


def custom_rule(sid, kind, name, argi, role):
    """읽지 못한 꼴 하나를 규칙으로. 그 꼴이 나온 시스템에만 걸리게 systems 로 좁힌다."""
    slug = re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-')
    base = dict(id=f"{sid}-{kind}-{slug}-{role}", kind='http', role=role, systems=[sid], unread_only=True, made=dict(sys=sid, kind=kind, name=name, argi=argi))
    if kind == 'ann':            # 어노테이션에 경로가 적힌 꼴. 클래스에 같은 어노테이션이 있으면 접두 경로로 본다
        return dict(base, type='annotation', names={name: '*'}, require_path=True, prefix=dict(names=[name]), unit_kind='controller' if role == 'provide' else 'client')
    last = name.split('.')[-1]
    verb = last.upper() if last.lower() in ('get', 'post', 'put', 'delete', 'patch', 'head') else None
    rule = dict(base, type='call', match=r'(?:^|\.)' + re.escape(name) + '$', arg=argi, lit=r'^(/|https?://|[A-Za-z{$])')
    rule.update(method=verb) if verb else rule.update(default_method='ALL' if role == 'provide' else 'GET')
    return rule


def custom_pack_path(cfg):
    return os.path.join(cfg['_dir'], cfg.get('rules_dir', 'rules'), 'custom.json')


def load_custom(cfg):
    p = custom_pack_path(cfg)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else dict(id='custom', title='화면에서 만든 규칙 (읽지 못한 꼴을 골라 만든 것)', rules=[])


def save_custom(cfg, pack):
    p = custom_pack_path(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if pack['rules']:
        write_atomic(p, json.dumps(pack, ensure_ascii=False, indent=2) + '\n')
    elif os.path.exists(p):
        os.remove(p)


APP_LANGS = ('swift', 'objc', 'kotlin', 'java', 'dart', 'ts', 'js')
READS = '읽을 수 있는 서버 API: Spring MVC 어노테이션 · JAX-RS(@Path) · NestJS · Express · FastAPI·Flask · Go.  앱 호출: Retrofit 어노테이션 · dio·http(Dart) · AFNetworking·NSURLSession(Objective-C) · axios·fetch · requests · 모바일 앱 코드에 적힌 경로 문자열("/a/b.do" · "a/b" · "https://주소/a/b").'


def diag_findings(summary, names):
    """연결 진단에서 사람이 봐야 할 것만 문장으로. (종류, 시스템 id, 문장) 목록. 화면의 설정 패널도 같은 판단을 쓴다."""
    d = summary.get('diag') or {}
    S, out = d.get('systems', []), []
    nm = lambda sid: names.get(sid, sid)
    if not S:
        return out
    if not sum(x['routes'] for x in S) and any(x['calls'] for x in S):
        out.append(('no-routes', '', '서버가 내주는 API 를 하나도 읽지 못했습니다. 서버 프레임워크의 규칙이 없거나 서버 소스가 빠져 있습니다.'))
    for p in d.get('prefixes', []):
        out.append(('prefix', p['frm'], f"{nm(p['frm'])} → {nm(p['to'])}: " + (f"호출 경로 앞의 {p['prefix']} 를 떼면 맞아서 {p['n']}개를 이었습니다." if p['kind'] == 'strip'
                                                                              else f"호출에는 없는 {p['prefix']} 가 API 경로 앞에 붙어 있어, 붙여서 {p['n']}개를 이었습니다.")
                    + (f" 그중 {p['unsure']}개는 같은 경로가 여러 클래스에 있어 어느 클래스인지 추정했습니다." if p.get('unsure') else '')))
    for o in d.get('shared', []):
        who = ' · '.join(nm(s) for s in dict.fromkeys(o['owners'] + o['also']))
        out.append(('shared-host', o['also'][0] if o['also'] else '', f"주소 {o['host']} 을(를) {who} 이(가) 함께 쓰는 것으로 보입니다. 이 주소로 가는 호출 {o['n']}개 가운데 "
                    + (f"{o['open']}개는 어느 서비스의 것인지 가르지 못해 잇지 않았습니다. " if o['open'] else '') + (f"{o['n'] - o['open']}개는 경로를 보고 추정으로 이었습니다. " if o['n'] > o['open'] else '')
                    + '함께 쓰는 서비스마다 주소(hosts)와 앞 경로(prefix)를 적으면 가릅니다.'))
    for x in S:
        if x.get('unread_calls'):
            out.append(('unread-calls', x['id'], f"{nm(x['id'])}: 요청을 보내는 코드 가운데 {x['unread_calls']}곳은 주소를 읽지 못했습니다. 읽지 못한 주소로 가는 선은 지도에 없습니다. "
                        + ', '.join(f"{e['file'].split('/')[-1]}:{e['line']}" for e in x['unread_ex'][:3]) + (' 등' if x['unread_calls'] > 3 else '')))
        if x.get('screens'):
            out.append(('screen-lits', x['id'], f"{nm(x['id'])}: 화면 경로로도 쓰는 글 {x['screens']}개가 다른 서버의 API 경로와도 같습니다. 화면 이동으로 보고 잇지 않았습니다. 요청이라면 선이 빠진 것이니 확인하세요. "
                        + ', '.join(f"{e['file'].split('/')[-1]}:{e['line']}" for e in x['screen_ex'][:3]) + (' 등' if x['screens'] > 3 else '')))
        if x['routes'] >= 3 and x.get('open') == x['routes'] and len(S) >= 2:      # 요청을 처리하는 곳은 있는데 거기로 들어오는 연결이 하나도 없다
            out.append(('no-callers', x['id'], f"{nm(x['id'])}: API {x['routes']}개를 내주는데 부르는 곳을 하나도 찾지 못했습니다. 이 서버를 부르는 앱의 호출을 읽지 못했거나 그 앱이 지도에 없습니다."))
        if x['calls'] >= 3 and not x['linked'] and not x['pending'] and not x['external']:
            out.append(('mismatch', x['id'], f"{nm(x['id'])}: 호출 {x['calls']}개를 읽었지만 어느 API 와도 경로가 맞지 않습니다. 호출 예와 API 예를 견줘 보세요."))
        elif not x['routes'] and not x['linked'] and not x['pending'] and not x['external'] and x.get('maybe', 0) >= 3 and x['lang'] in APP_LANGS and sum(y['routes'] for y in S):
            out.append(('maybe', x['id'], f"{nm(x['id'])}: 경로로 보이는 문자열이 {x['maybe']}개 있지만 어느 API 와도 맞지 않습니다. 이 앱이 부르는 서버가 지도에 없거나 경로가 다를 수 있습니다. 문자열 예와 API 예를 견줘 보세요."))
        elif not x['routes'] and not x['calls'] and not x.get('unread_calls') and x.get('hosts') and x['lang'] in APP_LANGS:      # 코드에 서버 주소는 적혀 있는데 호출이 하나도 안 잡혔다
            out.append(('silent', x['id'], f"{nm(x['id'])}: 코드에 서버 주소가 {x['hosts']}개 적혀 있는데 API 호출은 하나도 잡히지 않았습니다. 호출 방식을 아직 읽지 못하는 것으로 보입니다."))
    return out


def print_diag(summary, names, full=False):
    d, finds, un = summary.get('diag') or {}, diag_findings(summary, names), summary.get('unread') or []
    if not d.get('systems') or not (full or finds or un):
        return
    print('연결 진단')
    flagged = {sid for _, sid, _ in finds}
    for x in d['systems']:
        if not (x['routes'] or x['calls'] or full or x['id'] in flagged):
            continue
        parts = ([f"내주는 API {x['routes']}개" + (f" (부르는 곳 없는 것 {x['open']})" if x.get('open') else '')] if x['routes'] else []) + ([f"부르는 호출 {x['calls']}개 중 이어진 것 {x['linked']}" + (f" · 확인 필요 {x['pending']}" if x['pending'] else '')
                 + (f" · 레거시 {x['external']}" if x['external'] else '') + (f" · 못 이은 것 {x['unmatched']}" if x['unmatched'] else '')] if x['calls'] else []) + ([f"읽지 못한 호출 {x['unread_calls']}"] if x.get('unread_calls') else [])
        print(f"  {names.get(x['id'], x['id'])}: " + (' · '.join(parts) or '내주는 API 도, 부르는 호출도 없음'))
        if x['routes'] and (full or any(k in ('mismatch', 'maybe') for k, _, _ in finds)):
            print('      API 예: ' + ', '.join(x['route_ex']))
        if x['unmatched'] and (full or x['id'] in flagged):
            print('      못 이은 호출 예: ' + ', '.join(x['call_ex']))
        if x.get('maybe') and (full or x['id'] in flagged) and not x['linked']:
            print(f"      경로로 보이는 문자열 {x['maybe']}개 · 예: " + ', '.join(x['maybe_ex']))
        if x.get('unread_calls'):
            for e in x['unread_ex'][:40 if full else 3]:
                print(f"      읽지 못한 호출: {e['file']}:{e['line']} {e['call']}(…) · {UNREAD_WHY.get(e['why'], e['why'])}")
        if x.get('screens'):
            for e in x['screen_ex'][:12 if full else 3]:
                print(f"      화면 경로와 같은 글이라 잇지 않음: {e['file']}:{e['line']} {e['path']}")
        if x.get('weak') and (full or x['id'] in flagged):
            print(f"      한 조각뿐이라 잇지 않은 경로 {x['weak']}개 · 예: " + ', '.join(x['weak_ex']))
    for kind, sid, text in finds:
        print('  → ' + text)
    if any(k in ('no-routes', 'silent') for k, _, _ in finds):
        print('  ' + READS)
    strong = [x for x in un if not x.get('weak')]
    if strong:
        un = strong
        print('읽지 못한 꼴  (경로처럼 생긴 문자열이 놓여 있지만 어느 규칙도 읽지 않은 자리. 맞아떨어지는 상대가 있었다면 스스로 읽었을 것입니다)')
        for x in un[:12]:
            what = f"어노테이션 @{x['name']}" if x['kind'] == 'ann' else f"호출 {x['name']}(…)" + (f" {x['argi'] + 1}번째 인자" if x['argi'] else '')
            print(f"  {names.get(x['sys'], x['sys'])}: {what} · {x['n']}개 · 예: {', '.join(x['ex'])}" + (' · 함께 붙은 것: ' + ', '.join(f'@{b} {k}' for b, k in x['beside']) if x.get('beside') else ''))
        print('  설정 패널의 연결 진단에서 꼴을 골라 "API 정의로 읽기"나 "API 호출로 읽기"를 누르면 규칙이 만들어집니다.')


def cmd_diagnose(cfg, args):
    mpath = os.path.join(cfg['_dir'], cfg.get('out', '.'), 'atlas-manifest.json')
    if not os.path.exists(mpath):
        raise SystemExit('아직 결과가 없습니다. sync 를 먼저 실행하세요.')
    summary = json.load(open(mpath, encoding='utf-8')).get('summary', {})
    if not summary.get('diag'):
        raise SystemExit('이 결과에는 진단 정보가 없습니다. sync 를 한 번 다시 실행하세요.')
    print_diag(summary, {s['id']: s['name'] for s in cfg['systems']}, full=True)
    if not diag_findings(summary, {}) and not summary.get('unread'):
        print('  눈에 띄는 문제는 없습니다.')


def adopt_systems(cfg, name, systems):
    """새 소스에서 찾은 시스템에 소스 이름을 적고, 이미 있는 시스템과 id 가 겹치면 소스 이름을 앞에 붙인다."""
    taken = {s['id'] for s in cfg['systems']} | {x['id'] for x in cfg.get('external', [])} | {n['id'] for n in cfg.get('infra', [])}
    for s in systems:
        s['source'] = name
        s.setdefault('ns', s['id'])
        if s['id'] in taken or s['id'] in ('ios', 'android') and cfg['systems']:
            s['id'] = f"{name}-{s['id']}"
            s['ns'] = f"{name}-{s['ns']}"
        taken.add(s['id'])
    return systems


def cmd_add(cfg, args):
    target = args.target
    is_git = bool(re.match(r'^(https?://|git@|ssh://|file://)', target)) or target.endswith('.git')
    name = args.name or re.sub(r'\.git$', '', os.path.basename(target.rstrip('/'))).lower()
    if any(s['name'] == name for s in cfg['sources']):
        raise SystemExit(f'이미 등록된 소스 이름입니다: {name}')
    src = dict(name=name, git=target, **({'branch': args.branch} if args.branch else {})) if is_git else dict(name=name, path=os.path.abspath(os.path.expanduser(target)))     # 어느 폴더에서 실행해도 같은 곳을 가리키게 절대 경로로 적는다
    same = next((s['name'] for s in cfg['sources'] if (is_git and s.get('git') == target) or (not is_git and s.get('path') and os.path.realpath(s['path']) == os.path.realpath(src['path']))), None)
    if same:
        raise SystemExit(f'이미 추가된 소스입니다: {same}. 같은 서버는 한 번만 넣어야 지도에 하나로 나옵니다.')
    if is_git and not args.dry_run:
        prepare_source(cfg, src)
    root = source_root(cfg, src) if not (is_git and args.dry_run) else None
    systems = adopt_systems(cfg, name, detect(root, name) if root and os.path.isdir(root) else [])
    table = language_table(cfg.get('parser', 'auto'))
    note = lambda lang: '   ← 어댑터 없음: 분석에서 빠짐' if lang not in table else f"   ← 문법 없음: pip install tree-sitter {table[lang].split(': ')[1]} 전에는 건너뜀" if table[lang].startswith('문법 없음') else ''
    print(f"소스 {name}: {'git ' + target if is_git else root}")
    for s in systems:
        print(f"  시스템 {s['id']:<18} {s['sub']:<20} 언어 {s['lang']:<7} 루트 {', '.join(s['roots'][:3])}{' …' if len(s['roots']) > 3 else ''}{note(s['lang'])}")
    if not systems:
        print('  알아볼 수 있는 시스템이 없습니다. 설정 파일에 직접 적어 주세요.')
    if args.dry_run:
        print('(미리보기라 설정은 바꾸지 않았습니다)')
        return
    cfg['sources'].append(src)
    cfg['systems'] += [s for s in systems if s['lang'] in table]
    save_config(cfg)
    print(f"{cfg['_path']} 에 적었습니다. 이름·루트·모듈 규칙을 손본 뒤 sync 를 실행하세요.")


def cmd_status(cfg, args):
    mpath = os.path.join(cfg['_dir'], cfg.get('out', '.'), 'atlas-manifest.json')
    if not os.path.exists(mpath):
        print('아직 결과가 없습니다. sync 를 먼저 실행하세요.')
        return
    m = json.load(open(mpath, encoding='utf-8'))
    print(f"{m['name']} · 버전 {m['version']} · {m['built_at']} · 엔진 {m['engine']}")
    for s in m['sources']:
        print(f"  소스 {s['name']}: {s['branch']}@{s['commit']} ({s['commit_date']})")
    print(f"  유닛 {m['summary']['units']} · 연결 {m['summary']['edges']} · 지난 버전 대비 {m.get('change_counts')}")


def cmd_site(cfg, args):
    args.viewer = args.viewer or os.path.join(os.path.dirname(HERE), 'code-atlas.html')
    args.out = args.out or os.path.join(cfg['_dir'], 'site')
    body = open(args.viewer, encoding='utf-8').read()
    os.makedirs(args.out, exist_ok=True)
    head = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<style>body{margin:0}[hidden]{display:none!important}</style></head><body>\n')
    write_atomic(os.path.join(args.out, 'index.html'), head + body + '\n</body></html>\n')
    src, made = os.path.join(cfg['_dir'], cfg.get('out', '.')), ['index.html']
    for f in ('atlas-data.json', 'atlas-manifest.json', 'atlas-notes.json', 'atlas-runtime.json', APPLOG_FILE, TREND_FILE, CHANGES_FILE):      # 메모(사람이 쓴 설명)와 실측 응답 · 추이는 있을 때만
        if f in ('atlas-notes.json', 'atlas-runtime.json', APPLOG_FILE, TREND_FILE, CHANGES_FILE) and not os.path.exists(os.path.join(src, f)):
            continue
        text = open(os.path.join(src, f), encoding='utf-8').read()
        if f in ('atlas-runtime.json', APPLOG_FILE):       # 지도와 맞추지 못한 주소에는 무엇이 들었는지 모른다. 지도에 있는 앞 경로까지만 내보낸다
            doc = json.loads(text)
            mask = path_mask(cfg, json.load(open(os.path.join(src, 'atlas-data.json'), encoding='utf-8')))
            mask_paths(doc if f == 'atlas-runtime.json' else doc.get('results') or {}, mask)
            text = json.dumps(doc, ensure_ascii=False, indent=1)
        write_atomic(os.path.join(args.out, f), text)
        made.append(f)
    print(f'{args.out} 에 {", ".join(made)} 을 만들었습니다. 이 폴더를 사내 웹 서버에 올리면 됩니다.')


# ───────────────────────────── 실측 응답 (접속 로그 · 앱 쪽 캡처) ─────────────────────────────
LOG_KEYS = dict(method=('method', 'verb', 'http_method', 'request_method', 'requestmethod', 'httpmethod'),
                path=('path', 'uri', 'url', 'request_uri', 'requesturl', 'request_path', 'target', 'endpoint'),
                status=('status', 'status_code', 'statuscode', 'response_code', 'http_status', 'responsestatus', 'response_status'),
                ms=('duration_ms', 'latency_ms', 'elapsed_ms', 'response_time_ms', 'took_ms', 'request_time'),
                ua=('user_agent', 'useragent', 'http_user_agent', 'user-agent', 'agent'),
                client=('client', 'x_client', 'x-client', 'client_name', 'app', 'app_name'),
                host=('host', 'http_host', 'server_name', 'authority'),
                t=('time', 'timestamp', 'ts', '@timestamp', 'started', 'starteddatetime', 'datetime'))
LOG_CLF = re.compile(r'"(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(\S+)[^"]*"\s+(\d{3})\b')
LOG_LOOSE = re.compile(r'\b(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+((?:https?://[^/\s]+)?/\S*).*?(?<![\d.:/])([1-5]\d{2})(?![\d.])')
LOG_UA = re.compile(r'"\s+\d{3}\s+\S+\s+"[^"]*"\s+"([^"]*)"')                    # … 200 712 "리퍼러" "User-Agent"
LOG_TIME = re.compile(r'\[(\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4})\]')
STEP_MAX = 300
UPLOAD_MAX = 80_000_000      # 화면에서 올릴 수 있는 기록 파일의 크기
INST_MAX = 40                # 실측을 나눠 적는 주소(인스턴스) 수. 주소마다 다른 값을 쓰는 서비스에서 결과가 한없이 커지지 않게 한다
# User-Agent 로 어림하는 부르는 쪽의 종류. 브라우저(웹뷰 포함)는 Mozilla/ 로 시작하므로 먼저 본다.
UA_CLASSES = (('web', re.compile(r'^Mozilla/')), ('flutter', re.compile(r'\bDart/')), ('android', re.compile(r'okhttp|Dalvik', re.I)),
              ('ios', re.compile(r'CFNetwork|Darwin/|Alamofire')),
              ('server', re.compile(r'python-requests|python-httpx|aiohttp|Go-http-client|Java/|Apache-HttpClient|node-fetch|axios|undici|ReactorNetty', re.I)))


def parse_time(v, utc=False):
    """시각 → epoch 초. 숫자(초·밀리초), ISO 8601, 접속 로그의 26/Nov/2026:10:04:20 +0900 꼴을 받는다. 모르는 꼴이면 None.
    시간대가 적히지 않은 시각은 이 컴퓨터의 시간대로 본다. utc 를 켜면 UTC 로 본다(열 이름에 UTC 라고 적힌 표)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v / 1000 if v > 1e11 else float(v) if v > 1e8 else None
    s = str(v or '').strip().strip('[]')
    if re.fullmatch(r'\d{10}(\.\d+)?', s):
        return float(s)
    if re.fullmatch(r'\d{13}', s):
        return int(s) / 1000
    try:
        return datetime.datetime.strptime(s, '%d/%b/%Y:%H:%M:%S %z').timestamp()
    except ValueError:
        pass
    m = re.match(r'(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(\.\d+)?\s*(Z|[+-]\d\d:?\d\d)?$', s)
    if not m:
        return None
    tz = m.group(4) or ('Z' if utc else '')
    tz = '+00:00' if tz == 'Z' else tz[:3] + ':' + tz[-2:] if tz else ''
    try:
        return datetime.datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}{(m.group(3) or '.0')[:7].ljust(7, '0')}{tz}").timestamp()
    except ValueError:
        return None


def parse_log_record(line, custom=None, values=False, results=None):
    """접속 로그 한 줄 → dict(method, path, code, ms, ua, client, host, t). 알아볼 수 없으면 None.
    JSON 한 줄, nginx·Apache 기본 형식("GET /x HTTP/1.1" 200), 'GET /x … 200' 꼴의 앱 로그를 차례로 시도한다.
    ua · client 는 부르는 쪽을 가리는 데만 쓰고, host 는 어느 서버로 온 요청인지 가리는 데만 쓴다. 결과 파일에는 남기지 않는다.
    values 를 켰을 때만(ingest --values) JSON 한 줄에 적힌 요청·응답 본문을 함께 꺼낸다(ex). 켜지 않으면 본문은 읽지 않는다.
    results 는 설정에 적은 결과 코드 규칙이다. 있으면 그 칸의 값만 꺼낸다(rv)."""
    line = line.strip()
    if not line:
        return None
    rec = None
    if custom is not None:
        m = custom.search(line)
        if not m:
            return None
        g = m.groupdict()
        rec = dict(method=(g.get('method') or 'GET').upper(), path=g['path'], code=int(g['status']), ms=float(g['ms']) if g.get('ms') else None,
                   ua=g.get('ua') or '', client=g.get('client') or '', host=g.get('host') or '', t=parse_time(g.get('time')))
        if results:
            rec['rv'] = results.of_text(line, g.get('result'))
    elif line[0] == '{':
        try:
            o = json.loads(line)
        except ValueError:
            o = None
        if isinstance(o, dict):
            low = {}
            for k, v in o.items():                      # 한 겹 안쪽(httpRequest, request, response …)까지 본다
                if isinstance(v, dict):
                    for k2, v2 in v.items():
                        low.setdefault(k2.lower(), v2)
            low.update({k.lower(): v for k, v in o.items() if not isinstance(v, dict)})
            pick = lambda names: next((low[n] for n in names if low.get(n) not in (None, '')), None)
            method, path, status, ms = pick(LOG_KEYS['method']), pick(LOG_KEYS['path']), pick(LOG_KEYS['status']), pick(LOG_KEYS['ms'])
            if path is None or isinstance(status, bool) or not re.fullmatch(r'0|000|[1-5]\d{2}', str('' if status is None else status)):
                return None                             # 0 은 응답을 받지 못한 요청이다(앱이 남긴 기록). 버리지 않고 응답 없음으로 센다
            try:
                ms = float(ms) * (1000 if 'request_time' in low and ms == low.get('request_time') else 1) if ms is not None else None
            except (TypeError, ValueError):
                ms = None
            text = lambda names: str(pick(names) or '') if not isinstance(pick(names), (dict, list)) else ''
            rec = dict(method=str(method or 'GET').upper(), path=str(path), code=int(status), ms=ms,
                       ua=text(LOG_KEYS['ua']), client=text(LOG_KEYS['client']), host=text(LOG_KEYS['host']), t=parse_time(pick(LOG_KEYS['t'])))
            if values:
                rec['ex'] = exchange_of(o)
            if results:
                rec['rv'] = results.of_json(o, (exchange_of(o) or {}).get('res'), line)
    if rec is None:
        m = LOG_CLF.search(line) or LOG_LOOSE.search(line)
        if not m:
            return None
        ua, tm = LOG_UA.search(line), LOG_TIME.search(line)
        rec = dict(method=m.group(1), path=m.group(2), code=int(m.group(3)), ms=None, ua=ua.group(1) if ua else '', client='', host='',
                   t=parse_time(tm.group(1)) if tm else None)
        if results:
            rec['rv'] = results.of_text(line)
    url = re.match(r'https?://([^/\s?#]+)', rec['path'])
    rec['host'] = norm_host(url.group(1) if url else rec['host']) if (url or rec['host']) else ''
    rec['ua'] = '' if rec['ua'] == '-' else rec['ua']
    return rec


# 표(CSV): 첫 줄이 열 이름인 기록. 두 가지를 같은 방식으로 읽는다.
#   낱줄   한 줄이 요청 하나다 (로그를 표로 내려받은 것)
#   집계본  건수 열이 있다. 한 줄이 '그 시각 · 그 API · 그 상태 코드로 끝난 요청 수'다.
#          인프라를 맡은 쪽이 낱줄 로그 대신 넘겨줄 수 있는 꼴이다: 주소(IP), 사용자, 쿼리 문자열이 처음부터 들어 있지 않다.
# 열 이름은 글자와 숫자만 남겨 견준다(TimeGenerated [UTC] → timegenerated). 시각 열의 이름에 UTC 가 적혀 있으면 시간대 없는 시각을 UTC 로 읽는다.
CSV_KEYS = dict(t=('time', 'timestamp', 'ts', 'timegenerated', 'hour', 'bin', 'bucket', 'date', 'datetime', 'starttime', 'eventtime', 'started', 'starteddatetime'),
                method=('method', 'verb', 'httpmethod', 'requestmethod', 'csmethod'),
                path=('path', 'uri', 'url', 'uristem', 'csuristem', 'requesturi', 'requestpath', 'requesturl', 'urlpath', 'endpoint', 'route'),
                req=('request', 'name', 'operationname', 'operation'),                 # 'GET /x' 처럼 메서드와 경로가 한 칸에 든 열
                status=('status', 'statuscode', 'code', 'resultcode', 'scstatus', 'responsecode', 'httpstatus', 'httpstatuscode', 'responsestatus'),
                n=('count', 'requests', 'requestcount', 'hits', 'cnt'),
                host=('host', 'cshost', 'httphost', 'servername', 'authority', 'hostname', 'target'),
                ms=('durationms', 'duration', 'timetaken', 'latencyms', 'elapsedms', 'tookms', 'responsetimems'),
                ua=('useragent', 'httpuseragent', 'csuseragent', 'agent'),
                client=('client', 'caller', 'from', 'app', 'appname', 'clientname', 'xclient'))
CSV_VERBS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS')


def csv_columns(line, results=None):
    """기록의 첫 줄이 표의 머리줄이면 열의 자리를 돌려준다: dict(delim, cols={무엇: 몇 번째 칸}, utc). 아니면 None.
    상태 코드 열과 경로 열(또는 '메서드 경로'가 든 열)이 있어야 표로 본다."""
    import csv
    for delim in (',', '\t', ';'):
        if delim not in line:
            continue
        try:
            cells = next(csv.reader([line.strip()], delimiter=delim))
        except (csv.Error, StopIteration):
            continue
        cols, utc = {}, False
        for i, cell in enumerate(cells):
            raw = re.sub(r'[^a-z0-9]', '', cell.lower())
            name = re.sub(r'(utc|localtime)$', '', raw) or raw
            for what, names in CSV_KEYS.items():
                if what not in cols and name in names:
                    cols[what] = i
                    utc = utc or (what == 't' and raw.endswith('utc'))
                    break
        if 'status' in cols and ('path' in cols or 'req' in cols):
            return dict(delim=delim, cols=cols, utc=utc, rv=results.columns(cells) if results else None)
    return None


def parse_csv_record(line, spec):
    """표의 한 줄 → parse_log_record 와 같은 꼴. 건수 열이 있으면 n(그 줄이 나타내는 요청 수)이 붙는다. 알아볼 수 없으면 None.
    상태 코드 0 은 응답을 받지 못한 요청이다. 시각 열이 있는데 읽지 못한 줄은 버린다(엉뚱한 시각에 쌓이지 않게)."""
    import csv
    line = line.strip()
    if not line:
        return None
    try:
        cells = next(csv.reader([line], delimiter=spec['delim']))
    except (csv.Error, StopIteration):
        return None
    cols = spec['cols']
    cell = lambda what: cells[cols[what]].strip() if what in cols and cols[what] < len(cells) else ''
    method, path = cell('method').upper(), cell('path')
    m = re.match(r'([A-Za-z]+)\s+(\S+)', cell('req'))
    if m and m.group(1).upper() in CSV_VERBS:
        method, path = method or m.group(1).upper(), path or m.group(2)
    st = re.fullmatch(r'(0|[1-5]\d{2})(\.0+)?', cell('status'))
    if not st or not path or method not in CSV_VERBS:
        return None
    t = parse_time(cell('t'), spec['utc']) if 't' in cols else None
    if 't' in cols and t is None:
        return None
    rec = dict(method=method, path=path, code=int(st.group(1)), ms=None, ua=cell('ua'), client=cell('client'), host=cell('host').split('|')[0].strip(), t=t)
    if spec.get('rv'):
        rec['rv'] = [RESULTS.as_text(cells[i]) if i is not None and i < len(cells) else None for i in spec['rv']]
    if 'n' in cols:
        try:
            rec['n'] = int(float(cell('n')))
        except ValueError:
            return None
        if rec['n'] < 1:
            return None
    else:
        try:
            rec['ms'] = float(cell('ms')) if cell('ms') else None
        except ValueError:
            pass
    url = re.match(r'https?://([^/\s?#]+)', rec['path'])
    rec['host'] = norm_host(url.group(1) if url else rec['host']) if (url or rec['host']) else ''
    rec['ua'] = '' if rec['ua'] == '-' else rec['ua']
    return rec


def is_har(path):
    """HAR(프록시 도구나 브라우저가 저장하는 통신 기록)인가. 확장자나 파일 머리로 안다."""
    if path == '-':
        return False
    if path.lower().endswith('.har'):
        return True
    try:
        with open(path, encoding='utf-8-sig', errors='replace') as fh:
            return bool(re.match(r'\s*\{\s*"log"\s*:', fh.read(2048)))
    except OSError:
        return False


def load_har(path, client_header='', values=False, results=None):
    """HAR → 요청 기록들. 요청마다 시각, 메서드, 주소, 상태 코드, 걸린 시간만 꺼낸다.
    본문 · 쿠키 · 쿼리 문자열은 읽지 않는다. 헤더에서는 User-Agent 와, 설정에 적어 둔 구분용 헤더 하나만 본다(부르는 쪽을 가리는 데 쓴다).
    values 를 켰을 때만(ingest --values) 요청 본문(postData)과 응답 본문(content)을 함께 꺼낸다(ex). 쿠키와 다른 헤더는 그때도 읽지 않는다."""
    try:
        with open(path, encoding='utf-8-sig') as fh:
            entries = json.load(fh)['log']['entries']
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f'{path}: HAR 파일을 읽지 못했습니다 ({type(e).__name__}).')
    out = []
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict):
            continue
        rq, rs = e.get('request') or {}, e.get('response') or {}
        url = str(rq.get('url') or '')
        m = re.match(r'https?://([^/\s?#]+)', url)
        if not m:
            continue                                       # 웹소켓, data: 같은 것은 요청·응답으로 세지 않는다
        heads = {str(h.get('name', '')).lower(): str(h.get('value', '')) for h in rq.get('headers') or [] if isinstance(h, dict)}
        try:
            code = int(rs.get('status') or 0)
        except (TypeError, ValueError):
            code = 0
        ms = e.get('time')
        out.append(dict(method=str(rq.get('method') or 'GET').upper(), path=url, code=code if 100 <= code <= 599 else 0,   # 0: 응답을 받지 못함
                        ms=float(ms) if isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms >= 0 else None,
                        ua=heads.get('user-agent', ''), client=heads.get(client_header.lower(), '') if client_header else '',
                        host=norm_host(m.group(1)), t=parse_time(e.get('startedDateTime'))))
        text = lambda box: box.get('text') if isinstance(box, dict) and box.get('encoding') != 'base64' and isinstance(box.get('text'), str) else None
        if results:
            out[-1]['rv'] = results.of_json(e, text(rs.get('content')))
        if values:
            post, content = rq.get('postData'), rs.get('content')
            out[-1]['ex'] = dict(req=text(post), res=text(content), query=None)
    return out


# ───────────────────────────── 요청·응답 값: 비정상 응답의 실제 요청과 응답 ─────────────────────────────
# 기본은 값을 읽지 않는다. ingest 에 --values 를 줄 때만 비정상 응답의 요청·응답을 API 마다 몇 건씩 남긴다.
#   값이 든 기록   요청·응답 본문을 적어 둔 JSON 한 줄 로그(request_body · response_body · request.body …), HAR(postData · content)
#                 본문이 없는 접속 로그라면 실제 경로와 쿼리만 남는다(어느 주문 번호에서 404 가 났는지는 거기서도 보인다)
#   남기는 것      시각, 상태 코드, 부른 쪽, 걸린 시간, 실제 경로, 쿼리, 요청 본문, 응답 본문. 헤더와 쿠키는 읽지 않는다
#   가리는 것      이름이 비밀 값을 뜻하는 칸(password · pin · token …)과 토큰처럼 생긴 글자는 ‹가림› 으로 바꾼다. JSON 도 폼도 아닌 본문은 길이만 적는다
#                 가리기는 이름과 꼴에 기대므로 넉넉하게 가리는 쪽으로 틀린다. 이름·전화번호 같은 개인정보는 남기는 쪽(서버)에서 먼저 가려야 한다
#   두는 곳        작업 공간의 atlas-values.json. site 폴더에 넣지 않고, 로컬 서버가 토큰을 확인한 요청에만 내준다. AI 에 보내지 않는다
VALUES_FILE = 'atlas-values.json'
VALUES_PER_ROUTE, VALUES_MAX_CHARS, VALUES_ROUTES, VALUES_TEXT = 5, 4000, 200, 400
VALUE_KEYS = dict(req=('request_body', 'requestbody', 'req_body', 'reqbody', 'request_payload', 'requestpayload'),
                  res=('response_body', 'responsebody', 'res_body', 'resbody', 'resp_body', 'response_payload', 'responsepayload'),
                  query=('query', 'query_string', 'querystring'))
VALUE_NESTS = dict(req=('request', 'req', 'httprequest', 'http_request'), res=('response', 'res', 'resp', 'httpresponse', 'http_response'))
VALUE_MASK = '‹가림›'                    # 가린 자리에 적는 글. report 의 가림 표시와 같은 글자를 쓴다
SECRET_WORDS = {'password', 'passwd', 'pwd', 'pass', 'pin', 'secret', 'token', 'authorization', 'auth', 'cookie', 'session', 'credential', 'credentials',
                'card', 'cvc', 'cvv', 'ssn', 'otp', 'apikey', 'signature', 'jumin', 'rrn', 'key'}
SECRET_PARTS = ('password', 'passwd', 'secret', 'token', 'authorization', 'cookie', 'apikey', 'cardno', 'cardnumber', '비밀번호', '주민', '인증번호')
SECRET_TEXT = re.compile(r'(?:Bearer|Basic)\s+\S+|eyJ[\w-]{8,}\.[\w-]+\.[\w-]*|[A-Za-z0-9_\-+/=]{32,}')


def exchange_of(o):
    """JSON 한 줄 기록에서 요청·응답 값을 꺼낸다: dict(req, res, query). 하나도 없으면 None. 가리기 전의 값이라 메모리에만 둔다.
    바깥에 적은 이름(request_body · response_body …)을 먼저 보고, 없으면 request · response 안의 body(HAR 꼴이면 postData.text · content.text)를 본다."""
    flat = {str(k).lower(): v for k, v in o.items()}

    def pick(kind):
        for k in VALUE_KEYS[kind]:
            if flat.get(k) not in (None, ''):
                return flat[k]
        for nest in VALUE_NESTS.get(kind, ()):
            box = flat.get(nest)
            if not isinstance(box, dict):
                continue
            low = {str(k).lower(): v for k, v in box.items()}
            for k in ('body', 'payload'):
                if low.get(k) not in (None, ''):
                    return low[k]
            for k in ('postdata', 'content'):
                if isinstance(low.get(k), dict) and low[k].get('text') not in (None, ''):
                    return low[k]['text']
        return None
    ex = dict(req=pick('req'), res=pick('res'), query=pick('query'))
    return ex if any(v not in (None, '') for v in ex.values()) else None


def secret_key(key, extra=()):
    """이 칸의 이름이 비밀 값을 뜻하는가. 낱말로 나눠 본다(accessToken → access · token). extra 는 설정(runtime.mask)에 더 적어 둔 이름이다."""
    low = re.sub(r'[^0-9a-z가-힣]', '', str(key).lower())
    if low in extra or any(p in low for p in SECRET_PARTS):
        return True
    return any(w.lower() in SECRET_WORDS for w in re.findall(r'[A-Z]+(?![a-z])|[A-Za-z][a-z]*', str(key)))


def mask_value(v, extra=(), depth=0):
    """값에서 비밀로 보이는 것을 ‹가림› 으로 바꾼다. 이름이 비밀을 뜻하는 칸은 통째로, 그 밖의 글은 토큰처럼 생겼을 때만. 긴 글과 긴 목록은 앞부분만 둔다."""
    if isinstance(v, dict):
        return VALUE_MASK if depth > 8 else {str(k): VALUE_MASK if secret_key(k, extra) and x not in (None, '', [], {}) else mask_value(x, extra, depth + 1) for k, x in list(v.items())[:80]}
    if isinstance(v, list):
        return VALUE_MASK if depth > 8 else [mask_value(x, extra, depth + 1) for x in v[:40]] + (['…'] if len(v) > 40 else [])
    if isinstance(v, str):
        return VALUE_MASK if SECRET_TEXT.fullmatch(v.strip()) else v if len(v) <= VALUES_TEXT else v[:VALUES_TEXT] + '…'
    return v


def value_body(raw, extra=()):
    """요청·응답 본문 하나 → 화면에 보일 값. dict(v=가린 값) · dict(text=앞부분, more=전체 길이) · dict(note=남기지 않은 까닭) 가운데 하나. 본문이 없으면 None.
    JSON 과 폼(a=b&c=d)만 값을 남긴다. 그 밖의 글은 어디가 비밀인지 가릴 방법이 없어 길이만 적는다."""
    if raw in (None, ''):
        return None
    v = raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        try:
            v = json.loads(text)
        except ValueError:
            if not re.fullmatch(r'[^=&\s]+=[^&\s]*(?:&[^=&\s]+=[^&\s]*)*', text):
                return dict(note=f'JSON 이나 폼이 아닌 본문이라 남기지 않았습니다 ({len(text):,}자)')
            v = dict(urllib.parse.parse_qsl(text, keep_blank_values=True))
    v = mask_value(v, extra)
    text = json.dumps(v, ensure_ascii=False, indent=1)
    return dict(text=text[:VALUES_MAX_CHARS], more=len(text)) if len(text) > VALUES_MAX_CHARS else dict(v=v)


def mask_query(query, extra=()):
    """쿼리 문자열 → 가린 글. 이름이 비밀을 뜻하거나 값이 토큰처럼 생기면 ‹가림› 으로 바꾼다."""
    pairs = urllib.parse.parse_qsl(str(query).lstrip('?'), keep_blank_values=True)[:40]
    return '&'.join(f"{k}={VALUE_MASK if v and (secret_key(k, extra) or SECRET_TEXT.fullmatch(v)) else v[:120]}" for k, v in pairs)


def values_summary(events, source, abnormal, extra=()):
    """사건 목록 → atlas-values.json 내용: 비정상 응답의 실제 요청·응답을 API 마다 마지막 몇 건씩(새것부터). 값은 가려서 적는다.
    라우트에 맞지 않은 요청, 건수로 받은 줄(집계본)은 예시가 될 수 없어 뺀다."""
    import collections
    keep = {}
    for i in sorted(range(len(events)), key=lambda i: (events[i]['t'] is None, events[i]['t'] or 0, i)):
        e, r = events[i], events[i]['r']
        if r is None or not is_bad(e.get('ck', e['code']), abnormal) or e.get('n', 1) != 1:
            continue
        ex = e['rec'].get('ex') or {}
        path, _, query = (re.sub(r'^https?://[^/?#]*', '', e['rec']['path']).split('#')[0] or '/').partition('?')
        s = dict(code=e.get('ck', e['code']), path='/'.join(VALUE_MASK if SECRET_TEXT.fullmatch(x) else x[:120] for x in path.split('/')))
        if e['t'] is not None:
            s['t'] = datetime.datetime.fromtimestamp(e['t']).isoformat(timespec='seconds')
        if e['ms'] is not None:
            s['ms'] = round(e['ms'], 1)
        if e['by']:
            s['by'] = e['by']
        query = ex['query'] if isinstance(ex.get('query'), str) and ex['query'] else query
        if query:
            s['query'] = mask_query(query, extra)
        for k in ('req', 'res'):
            body = value_body(ex.get(k), extra)
            if body is not None:
                s[k] = body
        box = keep.setdefault((r['id'], r['m'], r['route']), dict(n=0, samples=collections.deque(maxlen=VALUES_PER_ROUTE)))
        box['n'] += 1
        box['samples'].append(s)
    routes = sorted((dict(id=uid, m=mn, route=route, n=b['n'], samples=list(b['samples'])[::-1]) for (uid, mn, route), b in keep.items()), key=lambda r: (-r['n'], r['route']))
    return dict(generated=datetime.datetime.now().isoformat(timespec='milliseconds'), source=source, abnormal_from=abnormal, per_route=VALUES_PER_ROUTE,
                bodies=any('req' in s or 'res' in s for r in routes for s in r['samples']), routes=routes[:VALUES_ROUTES])


def route_table(records):
    """분석 결과에서 '제공하는 API' 표를 만든다: 메서드, 경로 조각, 그것을 처리하는 유닛·메서드."""
    out = []
    for u in records:
        for m in (u.get('m') or []) if u.get('rt') == 'unit' else []:
            r = m.get('route') or ''
            if ' ' in r:
                method, path = r.split(' ', 1)
                out.append(dict(method=method.upper(), segs=norm_path(path), id=u['id'], m=m['n'], route=r, sys=u.get('sys')))
    return out


def route_callers(records):
    """분석 결과에서 '이 API 를 코드에서 부르는 시스템들'. (유닛 id, 메서드 이름) → 시스템 id 집합."""
    units, out = [r for r in records if r.get('rt') == 'unit'], {}
    for u in units:
        for m in u.get('m') or []:
            for h in m.get('h') or []:
                t = units[h[0]] if isinstance(h[0], int) and 0 <= h[0] < len(units) else None
                tm = (t.get('m') or []) if t else []
                if isinstance(h[1], int) and 0 <= h[1] < len(tm):
                    out.setdefault((t['id'], tm[h[1]]['n']), set()).add(u.get('sys'))
    return out


def ua_class(ua):
    return next((k for k, pat in UA_CLASSES if pat.search(ua or '')), None)


def system_class(s):
    """시스템이 어떤 종류의 부르는 쪽인가 (User-Agent 로 어림한 종류와 맞춰 볼 때 쓴다)."""
    sub, lang = (s.get('sub') or '').lower(), s.get('lang')
    return ('flutter' if lang == 'dart' else 'android' if 'android' in sub else 'ios' if lang in ('swift', 'objc') or 'ios' in sub
            else 'web' if sub in ('web', 'next.js') else 'server')


def host_scopes(cfg, iv=None):
    """주소 → 그 주소로 온 요청을 받을 수 있는 시스템들. 서버 자신의 주소면 그 서버 하나, 웹서버·WAS 의 주소면 그 뒤에 있는 것들.
    설정에 없는 주소는 None (어느 서버인지 모른다)."""
    iv = iv or infra_view(cfg)
    owners = [(frozenset([s['id']]), s.get('hosts', [])) for s in cfg['systems'] if s.get('hosts')]
    owners += [(frozenset(iv['reach'][nid]), n.get('hosts', [])) for nid, n in iv['nodes'].items() if n.get('hosts')]
    owners += [(frozenset([x['id']]), x.get('hosts', [])) for x in cfg.get('external', []) if x.get('hosts')]
    memo = {}

    def scope(host):
        if not host:
            return None
        if host not in memo:
            hit = [ids for ids, hosts in owners if host_match(host, hosts)]
            memo[host] = frozenset().union(*hit) if hit else None
        return memo[host]
    return scope


def log_segments(path, strip=()):
    path = re.sub(r'^https?://[^/]+', '', path.split('?')[0].split('#')[0])
    for pre in strip:
        if path == pre or path.startswith(pre.rstrip('/') + '/'):
            path = path[len(pre.rstrip('/')):]
            break
    return [s for s in path.strip('/').split('/') if s]


def match_log(table, method, segs, every=False):
    """실제 요청 경로(값이 들어 있다)에 맞는 라우트. 글자가 그대로 맞는 조각이 많은 쪽을 고른다.
    every 를 켜면 똑같이 잘 맞는 것을 모두 준다(같은 경로가 여러 서버에 있을 때 부르는 쪽이 고르게)."""
    best, best_score = [], -1
    for r in table:
        if len(r['segs']) != len(segs) or r['method'] not in (method, 'ALL', '*', 'ANY'):
            continue
        score = 0
        for a, b in zip(r['segs'], segs):
            if a.startswith(':'):
                continue
            if a != b:
                score = None
                break
            score += 2
        if score is None:
            continue
        score += 1 if r['method'] == method else 0
        if score > best_score:
            best, best_score = [r], score
        elif score == best_score:
            best.append(r)
    return best if every else best[0] if best else None


def shape_of(method, segs):
    """맞는 라우트가 없는 경로를 모을 때 쓰는 모양. 숫자·긴 식별자 조각은 값이므로 가린다."""
    return method + ' /' + '/'.join(':id' if re.fullmatch(r'\d+|[0-9a-fA-F-]{16,}|[A-Za-z0-9_-]{24,}', s) else s for s in segs[:8])


def path_mask(cfg, records):
    """지도의 API 와 맞추지 못한 주소('GET /a/b')를 내보내도 되는 글로 바꾸는 함수. 지도의 API 나 설정의 앞 경로와 글자 그대로 같은 앞부분만 남기고, 나머지 마디는 무엇이 들었는지 모르므로 모두 * 로 적는다.
    토큰이나 이름처럼 생겼는지 짐작해 거르지 않는다. 여러 번 거쳐도 같다."""
    front = set()
    for segs in [r['segs'] for r in route_table(records)] + [[x for x in p.strip('/').split('/') if x] for s in cfg['systems'] for p in s.get('prefix', []) + infra_view(cfg)['prefix'].get(s['id'], [])]:
        for n, x in enumerate(segs, 1):
            if x.startswith(':') or '*' in x:
                break
            front.add(tuple(segs[:n]))

    def mask(text):
        verb, _, path = str(text or '').partition(' ')
        segs, n = [x for x in path.split('/') if x], 0
        while n < len(segs) and tuple(segs[:n + 1]) in front:
            n += 1
        return (verb if verb in CSV_VERBS or verb == '-' else '?') + ' /' + '/'.join(segs[:n] + ['*'] * (len(segs) - n))
    return mask


def mask_paths(doc, mask):
    """실측(또는 앱 로그의 결과 코드)에 든, 지도와 맞추지 못한 주소를 모두 가린다. 작업 공간 밖으로 나가는 사본에 쓴다."""
    merge = {}
    for k, n in doc.get('unmatched') or []:
        merge[mask(k)] = merge.get(mask(k), 0) + n
    if merge:
        doc['unmatched'] = [[k, n] for k, n in sorted(merge.items(), key=lambda kv: -kv[1])]
    for x in (doc.get('lost') or {}).get('rows', []) + (doc.get('steps') or []):
        for k in ('path', 'shape'):
            if x.get(k):
                x[k] = mask(x[k])
    if doc.get('ambiguous'):
        doc['ambiguous']['ex'] = [mask_pair(x, mask) for x in doc['ambiguous'].get('ex', [])]
    return doc


def mask_pair(text, mask):
    """'GET /a/b → 서버 · 서버' 의 주소만 가린다."""
    a, arrow, b = text.partition(' → ')
    return mask(a) + arrow + b


def http_code(code):
    """적힌 코드에서 HTTP 상태 코드만. 앱 로그에서 읽어 상태 코드를 모르면('!E102') 200 으로 본다."""
    return code if isinstance(code, int) else int(re.match(r'\d*', str(code)).group() or 200)


def is_bad(code, abnormal):
    """비정상 응답인가. 0 은 응답을 받지 못한 요청(연결 실패 · 시간 초과)이라 늘 비정상이다. 결과 코드가 실패인 것('200!E102')도 비정상이다."""
    return '!' in str(code) or http_code(code) == 0 or http_code(code) >= abnormal


def error_kind(code):
    """비정상 응답의 종류. 운영에서 대응이 갈리는 셋으로 나눈다.
      응답 없음  연결 실패 · 시간 초과. 서버나 그 앞단(인프라 · 네트워크)이 받지 못했다
      서버 오류  5xx. 요청은 닿았고 서버 쪽에서 실패했다
      요청 오류  4xx. 서버는 멀쩡히 거절했다. 보낸 쪽(입력값 · 권한 · 앱 버전)을 먼저 본다
    HTTP 는 성공인데 결과 코드가 실패인 것('200!E102')은 '200 안의 실패'다. 설정(runtime.results)에 적었을 때만 나온다."""
    if '!' in str(code):
        return '200 안의 실패'
    code = http_code(code)
    return '응답 없음' if code == 0 else '서버 오류' if code >= 500 else '요청 오류'


def code_order(kv):
    return http_code(kv[0]), str(kv[0])


def runtime_summary(table_size, events, source, window, abnormal, steps=False, off_hosts=None):
    """사건 목록 → atlas-runtime.json 내용. 값(쿼리, 본문, 사용자 정보, User-Agent)은 담지 않고 횟수만 담는다.
    사건은 dict(r=맞은 라우트|None, shape, code, ms, by=부른 시스템 id|None, t=시각|None, at=받은 주소(인스턴스)|None).
    받은 주소를 아는 요청이 하나라도 있으면 라우트마다 주소별로도 나눠 적는다(at). 받은 쪽 서버의 주소일 뿐, 보낸 쪽의 주소(IP)는 읽지 않는다.
    steps 를 켜면 요청이 일어난 순서도 남긴다(한 기기의 동작 기록일 때). 순서에도 라우트와 상태 코드, 걸린 시간만 들어간다."""
    agg, unmatched, matched, callers, places = {}, {}, 0, {}, {}
    seen = {}
    for e in events:
        if e['r'] is not None and e.get('at'):
            seen[e['at']] = seen.get(e['at'], 0) + e.get('n', 1)
    keep = set(sorted(seen, key=lambda k: (-seen[k], k))[:INST_MAX])
    place = lambda e: '?' if not e.get('at') else e['at'] if e['at'] in keep else '*'      # ? 는 주소를 모르는 요청, * 는 요청이 적어 따로 적지 않은 주소들
    p95 = lambda ms: round(sorted(ms)[min(len(ms) - 1, int(len(ms) * 0.95))], 1)
    of = lambda e: e.get('ck', e['code'])                  # 결과 코드까지 본 것이면 '200!E102' 꼴이다
    for e in events:
        r, k = e['r'], e.get('n', 1)                       # k: 이 줄이 나타내는 요청 수. 집계본이 아니면 1
        if r is None:
            unmatched[e['shape']] = unmatched.get(e['shape'], 0) + k
            continue
        matched += k
        a = agg.setdefault((r['id'], r['m'], r['route']), dict(codes={}, ms=[], by={}, at={}, ug={}))
        a['codes'][of(e)] = a['codes'].get(of(e), 0) + k
        who, where = e['by'] or '?', place(e)
        a['by'].setdefault(who, {})
        a['by'][who][of(e)] = a['by'][who].get(of(e), 0) + k
        callers[who] = callers.get(who, 0) + k
        w = a['at'].setdefault(where, dict(by={}, ms=[], ug={}))
        w['by'].setdefault(who, {})
        w['by'][who][of(e)] = w['by'][who].get(of(e), 0) + k
        places[where] = places.get(where, 0) + k
        for x in (a['ug'], w['ug']) if e.get('gs') else ():      # User-Agent 의 종류로 어림한 부른 쪽. 서비스를 가를 때 기록에 적힌 것과 구별한다
            x.setdefault(who, {})
            x[who][of(e)] = x[who].get(of(e), 0) + k
        if e['ms'] is not None:
            a['ms'].append(e['ms'])
            w['ms'].append(e['ms'])
    split = lambda by: {who: {str(c): n for c, n in sorted(cs.items(), key=code_order)} for who, cs in sorted(by.items())}
    routes = []
    for (uid, mn, route), a in agg.items():
        rec = dict(id=uid, m=mn, route=route, n=sum(a['codes'].values()), codes={str(c): n for c, n in sorted(a['codes'].items(), key=code_order)})
        if set(a['by']) != {'?'}:                          # 부르는 쪽을 하나라도 가려냈을 때만 나눠 적는다
            rec['by'] = split(a['by'])
        if set(places) != {'?'}:                           # 받은 주소를 하나라도 알 때만 나눠 적는다. 주소 안에서는 다시 부르는 쪽별로 나눈다
            rec['at'] = {k: dict(by=split(w['by']), **({'ug': split(w['ug'])} if w['ug'] else {}), **({'p95': p95(w['ms'])} if w['ms'] else {})) for k, w in sorted(a['at'].items())}
        if a['ms']:
            rec['p95'] = p95(a['ms'])
        if a['ug']:
            rec['ug'] = split(a['ug'])                     # by 가운데 어림한 것
        routes.append(rec)
    routes.sort(key=lambda r: (-sum(n for c, n in r['codes'].items() if is_bad(c, abnormal)), -r['n']))
    doc = dict(generated=datetime.datetime.now().isoformat(timespec='milliseconds'), source=source, window=window, total=sum(e.get('n', 1) for e in events), matched=matched,
               abnormal_from=abnormal, known_routes=table_size, routes=routes,
               unmatched=sorted(unmatched.items(), key=lambda kv: -kv[1])[:15])
    if set(callers) - {'?'}:
        doc['callers'] = dict(sorted(callers.items(), key=lambda kv: -kv[1]))
    if set(places) - {'?'}:
        doc['instances'] = dict(sorted(places.items(), key=lambda kv: (kv[0] in '?*', -kv[1], kv[0])))
    if off_hosts:
        doc['off_hosts'] = off_hosts[:8]
    if steps:
        order = sorted(range(len(events)), key=lambda i: (events[i]['t'] is None, events[i]['t'] or 0, i))
        t0 = next((events[i]['t'] for i in order if events[i]['t'] is not None), None)
        doc['steps'] = []
        for i in order[:STEP_MAX]:
            e, r = events[i], events[i]['r']
            st = dict(code=of(e))
            if e['t'] is not None and t0 is not None:
                st['t'] = int(round((e['t'] - t0) * 1000))
            if e['ms'] is not None:
                st['ms'] = round(e['ms'], 1)
            if e['by']:
                st['by'] = e['by']
            if e.get('at'):
                st['at'] = place(e)
            st.update(dict(id=r['id'], m=r['m'], route=r['route']) if r else dict(shape=e['shape']))
            doc['steps'].append(st)
        doc['steps_total'] = len(events)
    return doc


# ───────────────────────────── 추이: 읽은 기록을 시간대별로 쌓아 둔다 ─────────────────────────────
# atlas-runtime.json 은 마지막에 읽은 기록 하나의 요약이다. 언제부터 오류가 났는지는 거기서 알 수 없다.
# 그래서 읽을 때마다 '시각(1시간 단위) × API' 의 요청 수와 오류 수를 작업 공간에 쌓아 두고(atlas-store/trend.json),
# 화면이 읽는 요약(atlas-trend.json)을 다시 만든다. 쌓는 것은 횟수뿐이다: 주소, 부른 쪽, 요청·응답의 값은 들어가지 않는다.
#   · 기록 하나(파일 하나)는 앞머리 2KB 의 지문으로 가린다. 같은 지문을 다시 읽으면 더하지 않고 바꿔 넣는다.
#     자라는 로그를 여러 번 읽거나 같은 파일을 다시 올려도 두 번 세지 않게 하려는 것이다.
#   · 시각은 이 컴퓨터의 시간대로 맞춘다. 시각이 없는 줄은 읽은 때의 것으로 넣는다.
TREND_FILE, TREND_STORE = 'atlas-trend.json', 'trend.json'
TREND_DAYS = 90                         # 쌓아 두는 기간. 가장 최근 기록에서 거슬러 센다
TREND_HOURS, TREND_SPAN = 48, 30        # 화면에 내보내는 창: 최근 48시간(시간별), 최근 30일(일별)
TREND_RECENT = 24                       # '최근'으로 보는 시간. 그 전과 견줘 달라졌는지 가린다
TREND_ROUTES = 200
KIND_KEYS = ('none', 'srv', 'req', 'biz')      # 응답 없음 · 서버 오류 · 요청 오류 · 200 안의 실패. 묶음의 값은 [요청, 응답 없음, 서버 오류, 요청 오류] 이고, 200 안의 실패가 있을 때만 다섯째 칸이 붙는다
KIND_NAMES = dict(none='응답 없음', srv='서버 오류', req='요청 오류', biz='200 안의 실패')
TREND_STATES = (('new', '새로 생김'), ('up', '늘어남'), ('first', '이전 기록 없음'), ('same', '평소 수준'), ('down', '줄어듦'), ('gone', '멎음'), ('idle', '최근 요청 없음'))


def hour_key(t):
    """epoch 초 → 이 컴퓨터 시간대의 '2026-12-01T09'."""
    return time.strftime('%Y-%m-%dT%H', time.localtime(t))


def hour_label(key):
    """'2026-12-01T09' → '12/01 09시'"""
    return f'{key[5:7]}/{key[8:10]} {key[11:13]}시'


def head_fingerprint(head):
    """기록의 앞머리(바이트) → 지문. 내용은 남기지 않는다."""
    return hashlib.sha256(head[:2048]).hexdigest()[:20]


def trend_source():
    return dict(routes=[], h={}, undated=0, _i={})


def trend_add(src, e, abnormal, now):
    """사건 하나를 기록 하나의 시간별 횟수에 더한다. API 에 맞지 않은 요청은 세지 않는다(실측 요약의 '요청'과 같은 기준)."""
    r, t = e['r'], e['t']
    if r is None:
        return
    if t is None or t > now + 86400:                       # 시각이 없거나 시계가 어긋난 줄: 읽은 때의 것으로 넣는다
        t, src['undated'] = now, src['undated'] + 1
    key = (r['id'], r['m'], r['route'])
    ri = src['_i'].get(key)
    if ri is None:
        ri = src['_i'][key] = len(src['routes'])
        src['routes'].append(list(key))
    row, k = src['h'].setdefault(hour_key(t), {}).setdefault(ri, [0, 0, 0, 0]), e.get('n', 1)
    row[0] += k
    if RESULTS.failed(e):
        row += [0] * (5 - len(row))
        row[4] += k
    elif is_bad(e['code'], abnormal):
        row[1 if e['code'] == 0 else 2 if e['code'] >= 500 else 3] += k


class TrendLock:
    """추이 저장소를 두 곳에서 한꺼번에 고쳐 쓰지 않게 한다(따라 읽는 중에 화면에서 파일을 올리는 경우). 잠깐 기다리고, 오래된 잠금은 넘겨받는다."""

    def __init__(self, path):
        self.path, self.mine = path + '.lock', False

    def __enter__(self):
        for _ in range(200):
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                self.mine = True
                break
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > 30:
                        os.remove(self.path)
                except OSError:
                    pass
                time.sleep(0.05)
        return self

    def __exit__(self, *exc):
        if self.mine:
            try:
                os.remove(self.path)
            except OSError:
                pass


def trend_doc(store, abnormal):
    """쌓아 둔 것 → 화면이 읽는 atlas-trend.json 내용. 쌓인 것이 없으면 None.
      hours · days   최근 48시간 · 30일의 묶음. all 은 [자리, 요청, 응답 없음, 서버 오류, 요청 오류] (요청이 있는 자리만)
      routes         오류가 난 적이 있는 API 마다 같은 꼴의 h · d
      changes        API × 오류 종류마다, 최근 24시간을 그 전과 견준 결과
        new   최근 24시간 안에 처음 나타났고, 그 전에 정상 요청이 있었다      first  처음 나타났는데 견줄 이전 요청이 없다
        up    전에도 났고 비율이 두 배 이상이 됐다(3건 이상)                same   전과 비슷하다        down  절반 이하로 줄었다
        gone  전에는 났는데 최근 요청은 모두 정상이다                       idle   전에는 났는데 최근에는 요청이 없다"""
    merged, undated = {}, 0
    for src in store['sources'].values():
        undated += src.get('undated', 0)
        for hk, rows in src['h'].items():
            b = merged.setdefault(hk, {})
            for ri, *v in rows:
                cur = b.setdefault(tuple(src['routes'][ri]), [0, 0, 0, 0, 0])
                for i in range(min(5, len(v))):
                    cur[i] += v[i]
    if not merged:
        return None
    keys = sorted(merged)
    T = datetime.datetime.strptime(keys[-1], '%Y-%m-%dT%H')
    hkeys = [(T - datetime.timedelta(hours=TREND_HOURS - 1 - i)).strftime('%Y-%m-%dT%H') for i in range(TREND_HOURS)]
    dkeys = [(T.date() - datetime.timedelta(days=TREND_SPAN - 1 - i)).isoformat() for i in range(TREND_SPAN)]
    hpos, dpos = {k: i for i, k in enumerate(hkeys)}, {k: i for i, k in enumerate(dkeys)}
    recent_from = (T - datetime.timedelta(hours=TREND_RECENT - 1)).strftime('%Y-%m-%dT%H')
    per, allh, alld = {}, {}, {}
    add = lambda box, i, v: box.__setitem__(i, [a + b for a, b in zip(box.get(i, [0, 0, 0, 0, 0]), v)])
    for hk in keys:
        for rk, v in merged[hk].items():
            p = per.setdefault(rk, dict(h={}, d={}, full=[]))
            p['full'].append((hk, v))
            if hk in hpos:
                add(allh, hpos[hk], v)
                add(p['h'], hpos[hk], v)
            if hk[:10] in dpos:
                add(alld, dpos[hk[:10]], v)
                add(p['d'], dpos[hk[:10]], v)
    sparse = lambda box: [[i] + (box[i] if box[i][4] else box[i][:4]) for i in sorted(box)]
    routes, changes = [], []
    for rk, p in per.items():
        errs = sum(sum(v[1:]) for _, v in p['full'])
        if not errs:
            continue
        routes.append((errs, dict(id=rk[0], m=rk[1], route=rk[2], h=sparse(p['h']), d=sparse(p['d']))))
        for ki, kind in enumerate(KIND_KEYS, 1):
            hit = [hk for hk, v in p['full'] if v[ki]]
            if not hit:
                continue
            er = sum(v[ki] for hk, v in p['full'] if hk >= recent_from)
            nr = sum(v[0] for hk, v in p['full'] if hk >= recent_from)
            eb = sum(v[ki] for hk, v in p['full'] if hk < recent_from)
            nb = sum(v[0] for hk, v in p['full'] if hk < recent_from)
            clean = sum(v[0] for hk, v in p['full'] if hk < hit[0])          # 처음 나타나기 전의 요청은 모두 이 종류의 오류 없이 지나갔다
            if er and hit[0] >= recent_from:
                st = 'new' if clean else 'first'
            elif er:
                ratio = (er / nr) / (eb / nb)
                st = 'up' if ratio >= 2 and er >= 3 else 'down' if ratio <= 0.5 else 'same'
            else:
                st = 'gone' if nr else 'idle'
            changes.append(dict(id=rk[0], m=rk[1], route=rk[2], k=kind, st=st, first=hit[0], last=hit[-1], recent=[er, nr], before=[eb, nb], clean=clean))
    order = [s for s, _ in TREND_STATES]
    changes.sort(key=lambda c: (order.index(c['st']), KIND_KEYS.index(c['k']), -c['recent'][0], -c['before'][0], c['route']))
    routes.sort(key=lambda x: (-x[0], x[1]['route']))
    return dict(generated=datetime.datetime.now().isoformat(timespec='milliseconds'), abnormal_from=abnormal, tz=time.strftime('%z'), sources=len(store['sources']), undated=undated,
                first=keys[0], last=keys[-1], kept_days=TREND_DAYS, recent_hours=TREND_RECENT,
                hours=dict(start=hkeys[0], n=TREND_HOURS, all=sparse(allh)), days=dict(start=dkeys[0], n=TREND_SPAN, all=sparse(alld)),
                routes=[r for _, r in routes[:TREND_ROUTES]], changes=changes[:300])


def trend_paths(cfg):
    return os.path.join(store_dir(cfg), TREND_STORE), os.path.join(os.path.normpath(os.path.join(cfg['_dir'], cfg.get('out', '.'))), TREND_FILE)


def trend_save(cfg, fresh, abnormal):
    """이번에 읽은 기록들(fresh: {지문: 기록 하나의 시간별 횟수})을 쌓아 둔 것에 넣고 atlas-trend.json 을 다시 만든다. 만든 요약을 돌려준다."""
    spath, dpath = trend_paths(cfg)
    with TrendLock(spath):
        try:
            store = json.load(open(spath, encoding='utf-8'))
            if store.get('v') != 1 or not isinstance(store.get('sources'), dict):
                raise ValueError
        except (OSError, ValueError):
            store = dict(v=1, sources={})
        for fp, src in fresh.items():
            h = {hk: [[ri] + row for ri, row in sorted(rows.items())] for hk, rows in src['h'].items()}
            if h and src.get('agg'):
                # 집계본의 한 칸은 '그 시각 · 그 API 의 합계'다. 기간이 겹치게 뽑은 집계본을 이어 읽어도 두 번 세지 않게,
                # 먼저 읽은 집계본에 있던 같은 칸은 빼고 새것만 남긴다. 낱줄 기록과는 견주지 않는다(같은 시간을 둘 다 읽히면 더해진다).
                mine = {(hk, tuple(src['routes'][ri])) for hk, rows in src['h'].items() for ri in rows}
                for ofp in [k for k, o in store['sources'].items() if k != fp and o.get('agg')]:
                    o = store['sources'][ofp]
                    o['h'] = {hk: left for hk, left in ((hk, [row for row in rows if (hk, tuple(o['routes'][row[0]])) not in mine]) for hk, rows in o['h'].items()) if left}
                    if not o['h']:
                        del store['sources'][ofp]
            if h:
                store['sources'][fp] = dict(read=datetime.datetime.now().isoformat(timespec='seconds'), routes=src['routes'], h=h, undated=src['undated'], **({'agg': 1} if src.get('agg') else {}))
            else:
                store['sources'].pop(fp, None)
        newest = max((hk for s in store['sources'].values() for hk in s['h']), default=None)
        if newest:                                         # 오래된 묶음은 버린다. 남은 것이 없는 기록은 통째로
            cut = (datetime.datetime.strptime(newest, '%Y-%m-%dT%H') - datetime.timedelta(days=TREND_DAYS)).strftime('%Y-%m-%dT%H')
            for fp in list(store['sources']):
                s = store['sources'][fp]
                s['h'] = {hk: rows for hk, rows in s['h'].items() if hk >= cut}
                if not s['h']:
                    del store['sources'][fp]
        write_atomic(spath, json.dumps(store, ensure_ascii=False, separators=(',', ':')))
        doc = trend_doc(store, abnormal)
        if doc:
            write_atomic(dpath, json.dumps(doc, ensure_ascii=False, separators=(',', ':')))
        elif os.path.exists(dpath):
            os.remove(dpath)
    return doc


def trend_clear(cfg):
    spath, dpath = trend_paths(cfg)
    for p in (spath, dpath):
        if os.path.exists(p):
            os.remove(p)


def trend_lines(doc):
    """읽은 뒤 터미널에 알려 주는 추이 줄들."""
    if not doc:
        return []
    count = lambda st: len({(c['id'], c['m']) for c in doc['changes'] if c['st'] == st})
    out = [f"  추이: {hour_label(doc['first'])} ~ {hour_label(doc['last'])} · 쌓은 기록 {doc['sources']}개"
           + ''.join(f' · {label} {count(st)}곳' for st, label in (('new', '새로 생긴 오류'), ('up', '늘어난 오류'), ('gone', '멎은 오류')) if count(st))]
    name = dict(TREND_STATES)
    for c in [c for c in doc['changes'] if c['st'] in ('new', 'up')][:6]:
        tail = f"그 전 요청 {c['clean']}건 정상" if c['st'] == 'new' else f"최근 {c['recent'][0]}/{c['recent'][1]}건 · 그 전 {c['before'][0]}/{c['before'][1]}건"
        out.append(f"    {name[c['st']]}  {c['route']:<36} {KIND_NAMES[c['k']]} · {hour_label(c['first'])}부터 · {tail}")
    if doc.get('undated'):
        out.append(f"    시각이 없는 요청 {doc['undated']}건은 읽은 때의 것으로 넣었습니다.")
    return out


INBOX_FILE = 'inbox.json'
INBOX_SKIP = ('.tmp', '.part', '.partial', '.crdownload', '.download', '.lock', '.swp')


# ───────────────────────────── 앱 로그: 클래스 · 메서드로 지도에 얹기 ─────────────────────────────
# 접속 로그가 없는 서버도 앱 로그는 남긴다. 앱 로그의 오류 줄에는 경로와 상태 코드 대신 '어느 코드가 남겼는지'가 있다:
#   · 스택 추적의 프레임   at com.shop.order.OrderService.place(OrderService.java:60) · File "app/routes.py", line 28, in create_booking
#   · 로그를 남긴 곳        ERROR OrderService [place 60] …  ·  ERROR 123 --- [app] [thread] c.s.order.OrderService : …
# 이것을 지도의 유닛(파일 경로, 메서드의 줄 범위)에 맞춰 '어느 유닛의 어느 메서드에서 오류가 몇 번 남았는지'를 atlas-applog.json 에 적는다.
#   · 세는 것은 오류(ERROR · FATAL · SEVERE)와 경고(WARN)뿐이다. 그 밖의 줄은 읽은 줄 수에만 든다.
#   · 스택 추적이 있으면 가장 안쪽 원인(Caused by 의 마지막)에서 우리 코드의 첫 프레임을 자리로 본다. 없으면 로그를 남긴 클래스다.
#   · 남기는 것은 횟수, 예외의 종류, 줄 번호, 처음과 마지막 시각이다. 메시지는 남기지 않는다(사용자 정보가 들어 있을 수 있다).
#   · 접속 로그의 실측(atlas-runtime.json)과는 따로 둔다. 한쪽을 읽어도 다른 쪽은 그대로다.
APPLOG_FILE = 'atlas-applog.json'
APPLOG_LEVELS = dict(FATAL='ERROR', SEVERE='ERROR', ERROR='ERROR', WARN='WARN', WARNING='WARN')
APPLOG_TIME = re.compile(r'\s*\[?(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?\s*(?:Z|[+-]\d\d:?\d\d)?|\d\d:\d\d:\d\d(?:[.,]\d+)?)\]?')
APPLOG_LEVEL = re.compile(r'(?<![\w.$])(TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|SEVERE)(?![\w.$])')
APPLOG_WHERE = re.compile(r'\s*([\w.$]+)\s+\[([\w$<>]+)\s+(\d+)\]')                 # 클래스 [메서드 줄]
APPLOG_CLASS = re.compile(r'(?:[A-Za-z_][\w$]*\.)*[A-Z][\w$]*')
FRAME_JVM = re.compile(r'\s*at\s+([\w.$]+)\.([\w$<>]+)\(([^():]*)(?::(\d+))?\)')
FRAME_PY = re.compile(r'\s*File "([^"]+)", line (\d+)(?:, in (\S+))?')
FRAME_JS = re.compile(r'\s*at\s+(?:(?:async\s+)?([\w.$<>\[\] ]+?)\s+\()?((?:file://)?[^\s()]+\.[A-Za-z]{1,5}):(\d+)(?::\d+)?\)?\s*$')
EXC_NAME = re.compile(r'\s*(Caused by:\s*)?((?:[A-Za-z_][\w$]*\.)*[A-Z][\w$]*(?:Exception|Error|Throwable|Fault|Failure|Interrupt|Timeout)[\w$]*)\s*(?::|$)')


def applog_header(line, custom=None):
    """앱 로그의 한 줄이 사건의 첫 줄이면 dict(t=시각 글자, level, cls, method, line, more=[이어지는 줄]), 앞 사건에 이어지는 줄이면 None.
    JSON 한 줄(logstash 꼴), 알려 준 글자꼴(--regex), '시각 … 레벨 … 클래스' 로 시작하는 흔한 꼴을 알아본다."""
    text = line.rstrip('\r\n')
    if text.lstrip().startswith('{'):
        try:
            o = json.loads(text)
        except ValueError:
            o = None
        if isinstance(o, dict):
            first = lambda *keys: next((o[k] for k in keys if o.get(k) not in (None, '')), '')
            level = str(first('level', 'severity', 'log.level', 'levelname', 'lvl')).upper()
            if not level:
                return None
            stack = first('stack_trace', 'stackTrace', 'stack', 'exception', 'error.stack_trace', 'exc_info')
            line_no = str(first('caller_line_number', 'line', 'lineno', 'line_number'))
            return dict(t=str(first('@timestamp', 'timestamp', 'time', 'ts', 'asctime')), level=level, cls=str(first('logger_name', 'logger', 'loggerName', 'log.logger', 'name', 'caller_class_name')),
                        method=str(first('caller_method_name', 'method', 'funcName')), line=int(line_no) if line_no.isdigit() else None,
                        more=str(stack).splitlines() if isinstance(stack, str) else [])
    if custom is not None:
        m = custom.search(text)
        if not m:
            return None
        g = {k: v or '' for k, v in m.groupdict().items()}
        if not g.get('level'):
            return None
        line_no = g.get('line', '')
        return dict(t=g.get('time') or g.get('ts') or '', level=g['level'].upper(), cls=g.get('cls') or g.get('class') or g.get('logger') or '', method=g.get('method', ''),
                    line=int(line_no) if line_no.isdigit() else None, more=[])
    t = APPLOG_TIME.match(text)
    head = text[t.end():t.end() + 160] if t else text[:160]
    lv = APPLOG_LEVEL.search(head)
    if not lv or (not t and lv.start() > 1 and not head.lstrip().startswith('[')):      # 시각으로도 레벨로도 시작하지 않으면 이어지는 줄이다
        return None
    rest = text[(t.end() if t else 0) + lv.end():]
    w = APPLOG_WHERE.match(rest)
    if w and APPLOG_CLASS.fullmatch(w.group(1)):
        return dict(t=t.group(1) if t else '', level=lv.group(1), cls=w.group(1), method=w.group(2), line=int(w.group(3)), more=[])
    cls = ''
    for tok in re.sub(r'\[[^\]]*\]', ' ', rest[:240]).split()[:6]:      # 레벨 뒤의 [스레드] · 프로세스 번호 · --- 를 건너뛰고 처음 나오는 클래스 이름
        tok = tok.rstrip(':')
        if tok in ('---', '-', '|', ':') or tok.isdigit():
            continue
        cls = tok if APPLOG_CLASS.fullmatch(tok) else ''
        break
    return dict(t=t.group(1) if t else '', level=lv.group(1), cls=cls, method='', line=None, more=[])


def applog_time(text, day=None, now=None):
    """앱 로그의 시각 글자 → epoch 초. 날짜 없이 시각만 있으면 day(파일 이름에서 읽은 날짜)나 오늘로 본다. 오늘로 보았는데 아직 오지 않은 시각이면 어제다."""
    text = (text or '').strip().replace(',', '.')
    if not text:
        return None
    if re.match(r'\d{4}-', text):
        return parse_time(re.sub(r'\s+(?=[Z+-])', '', text))
    now = time.time() if now is None else now
    base = day or datetime.datetime.fromtimestamp(now).strftime('%Y-%m-%d')
    at = parse_time(f'{base} {text}')
    return at - 86400 if at is not None and not day and at > now + 300 else at


class AppLogReader:
    """앱 로그의 줄을 받아 사건으로 묶는다: 첫 줄(시각 · 레벨 · 남긴 곳) + 이어지는 줄(스택 추적).
    따라 읽을 때는 다음 첫 줄이 오거나 잠깐 조용해져야 앞 사건이 끝난 것을 안다(feed 가 끝난 사건을 돌려주고, flush 로 남은 것을 꺼낸다)."""

    def __init__(self, custom=None):
        self.custom, self.cur, self.at, self.lines = custom, None, 0.0, 0

    def feed(self, line, now=0.0):
        if not line.strip():
            return None
        self.lines += 1
        head = applog_header(line, self.custom)
        if head is None:
            if self.cur is not None and len(self.cur['more']) < 400:
                self.cur['more'].append(line.rstrip('\r\n'))
            return None
        done, self.cur, self.at = self.cur, head, now
        return done

    def flush(self, older_than=None):
        if self.cur is None or (older_than is not None and self.at > older_than):
            return None
        done, self.cur = self.cur, None
        return done


def code_index(records, scope=None):
    """지도의 유닛을 파일 이름과 유닛 이름으로 찾는 표. scope(시스템 id 들)를 주면 그 시스템의 것만 넣는다."""
    by_base, by_name = {}, {}
    for u in records:
        if u.get('rt') != 'unit' or not u.get('file') or (scope and u.get('sys') not in scope):
            continue
        by_base.setdefault(os.path.basename(u['file']), []).append(u)
        by_name.setdefault(u['name'], []).append(u)
    return dict(base=by_base, name=by_name)


def code_method(u, name='', line=None):
    """유닛 안에서 그 줄이 든 메서드(없으면 이름이 같은 메서드)의 이름. 못 찾으면 ''."""
    ms = u.get('m') or []
    if line:
        hit = next((m for m in ms if m.get('l') and m['l'] <= line <= (m.get('e') or m['l'])), None)
        if hit:
            return hit['n']
    name = re.sub(r'^lambda\$([\w$]+?)\$\d+$', r'\1', name or '')      # 람다는 그것을 품은 메서드로
    name = u['name'] if name == '<init>' else name
    return name if name and any(m['n'] == name for m in ms) else ''


def code_pick(cands, name='', line=None, method=''):
    """후보가 여럿이면 이름이 같은 것, 그 메서드를 가진 것, 그 줄을 품은 것 순으로 좁힌다. 그래도 여럿이면(다른 시스템에 같은 것이 있으면) 고르지 않는다."""
    if len(cands) > 1 and name:
        cands = [u for u in cands if u['name'] == name] or cands
    if len(cands) > 1 and method:
        cands = [u for u in cands if any(m['n'] == method for m in u.get('m') or [])] or cands
    if len(cands) > 1 and line:
        cands = [u for u in cands if u.get('line', 0) <= line <= u.get('line', 0) + u.get('loc', 0)] or cands
    return cands[0] if len(cands) == 1 else None


def code_find(index, cls='', fname='', path='', method='', line=None):
    """프레임이나 로그를 남긴 곳 → (유닛, 메서드 이름). 지도에 없으면(라이브러리 · 프레임워크) None.
    cls 는 패키지가 붙은 클래스 이름(JVM), path 는 파일 경로(Python · JS). 패키지나 경로가 있으면 유닛의 파일 경로와 끝이 맞아야 한다:
    이름만 같은 남의 클래스를 우리 것으로 잡지 않으려는 것이다."""
    if path:
        segs = [x for x in re.sub(r'^file://', '', path).replace('\\', '/').split('/') if x and x != '.']
        cands, best = index['base'].get(segs[-1] if segs else '', []), 0
        scored = []
        for u in cands:
            have = u['file'].split('/')
            k = next((i for i in range(1, min(len(have), len(segs)) + 1) if have[-i] != segs[-i]), min(len(have), len(segs)) + 1) - 1
            scored.append((k, u))
            best = max(best, k)
        u = code_pick([u for k, u in scored if k == best and k >= (2 if len(segs) > 1 else 1)], '', line, method)
        return (u, code_method(u, method, line)) if u else None
    outer = cls.split('$')[0]
    parts = outer.split('.')
    simple, pkg = parts[-1], parts[:-1]
    cands = index['base'].get(fname) if fname and '.' in fname else None
    cands = cands if cands else index['name'].get(simple, [])
    if pkg and not any(len(x) == 1 for x in pkg):               # 패키지가 온전히 적혀 있다: 폴더가 그 패키지로 끝나야 한다
        want = '/' + '/'.join(pkg)
        match = [u for u in cands if ('/' + os.path.dirname(u['file'])).endswith(want)]
        cands = match or [u for u in cands if u['file'].endswith(('.kt', '.scala')) and len(cands) == 1]      # 폴더가 패키지를 따르지 않는 언어
    elif pkg:                                                   # c.e.l.order.OrderService 처럼 줄여 적힌 패키지: 첫 글자가 맞는 폴더
        def fits(u):
            dirs = os.path.dirname(u['file']).split('/')[-len(pkg):]
            return len(dirs) == len(pkg) and all(d == x or (len(x) == 1 and d.startswith(x)) for d, x in zip(dirs, pkg))
        cands = [u for u in cands if fits(u)]
    u = code_pick(cands, simple, line, method)
    return (u, code_method(u, method, line)) if u else None


def applog_locate(ev, index):
    """사건이 난 자리와 예외의 종류: dict(u=유닛|None, m=메서드 이름, line, ex=예외 이름, miss=지도에서 못 찾은 이름).
    스택 추적은 원인(Caused by)마다 한 묶음이다. 가장 안쪽 원인부터 거슬러 올라가며 우리 코드의 첫 프레임을 찾는다."""
    sections, ex = [[]], ''
    for raw in ev.get('more') or []:
        x = EXC_NAME.match(raw)
        if x and not raw.lstrip().startswith('at '):
            if x.group(1):
                sections.append([])
            ex = x.group(2).split('.')[-1]                     # 마지막에 나온 것이 가장 안쪽 원인이다(파이썬은 맨 끝 줄)
            continue
        f = FRAME_JVM.match(raw)
        if f:
            sections[-1].append(dict(cls=f.group(1), method=f.group(2), fname=f.group(3).strip(), line=int(f.group(4)) if f.group(4) else None))
            continue
        f = FRAME_PY.match(raw)
        if f:
            sections[-1].insert(0, dict(path=f.group(1), line=int(f.group(2)), method=f.group(3) or ''))      # 파이썬은 가장 안쪽이 맨 끝에 온다
            continue
        f = FRAME_JS.match(raw)
        if f:
            sections[-1].append(dict(path=f.group(2), line=int(f.group(3)), method=(f.group(1) or '').split('.')[-1]))
    for frames in reversed(sections):
        for f in frames:
            hit = code_find(index, **f)
            if hit:
                return dict(u=hit[0], m=hit[1], line=f['line'], ex=ex, miss='')
    cls = ev.get('cls') or ''
    hit = code_find(index, cls=cls, method=ev.get('method') or '', line=ev.get('line')) if cls else None
    if hit:
        return dict(u=hit[0], m=hit[1], line=ev.get('line'), ex=ex, miss='')
    top = next((f for frames in sections for f in frames), None)      # 못 찾았으면 무엇을 못 찾았는지 이름만 남긴다
    return dict(u=None, m='', line=None, ex=ex, miss=cls.split('.')[-1] if cls else (top.get('cls') or '').split('$')[0].split('.')[-1] or os.path.basename(top.get('path') or '') if top else '')


def applog_summary(found, source, window, lines):
    """자리를 찾은 사건들 → atlas-applog.json 내용. found 는 (시각|None, 레벨, applog_locate 의 결과)의 목록이고 오류와 경고만 들어 있다."""
    places, miss, levels = {}, {}, dict(ERROR=0, WARN=0)
    stamp = lambda t: datetime.datetime.fromtimestamp(t).isoformat(timespec='seconds') if t else ''
    for t, level, at in found:
        levels[level] += 1
        if at['u'] is None:
            if at['miss']:
                miss[at['miss']] = miss.get(at['miss'], 0) + 1
            continue
        p = places.setdefault((at['u']['id'], at['m']), dict(n=0, err=0, warn=0, ex={}, lines={}, first=None, last=None))
        p['n'] += 1
        p['err' if level == 'ERROR' else 'warn'] += 1
        if at['ex']:
            p['ex'][at['ex']] = p['ex'].get(at['ex'], 0) + 1
        if at['line']:
            p['lines'][at['line']] = p['lines'].get(at['line'], 0) + 1
        if t:
            p['first'], p['last'] = min(p['first'] or t, t), max(p['last'] or t, t)
    top = lambda d, k=4: [[a, n] for a, n in sorted(d.items(), key=lambda x: (-x[1], str(x[0])))[:k]]
    rows = [dict(id=uid, m=m, n=p['n'], err=p['err'], warn=p['warn'], ex=top(p['ex']), lines=top(p['lines']), first=stamp(p['first']), last=stamp(p['last']))
            for (uid, m), p in sorted(places.items(), key=lambda x: (-x[1]['err'], -x[1]['n'], x[0]))]
    return dict(generated=datetime.datetime.now().isoformat(timespec='milliseconds'), source=source, window=window, lines=lines, events=len(found), levels=levels,
                matched=sum(r['n'] for r in rows), places=rows[:400], unmatched=top(miss, 12))


def applog_scope(cfg, word):
    """--system 으로 준 시스템 이름이나 id → id 집합. 주지 않았으면 None(지도 전체에서 찾는다)."""
    if not word:
        return None
    hit = [s['id'] for s in cfg['systems'] if word.casefold() in (s['id'].casefold(), s['name'].casefold())]
    if len(hit) != 1:
        raise SystemExit(f"'{word}' 이(가) 어느 시스템인지 모르겠습니다. 지도에 있는 시스템: " + ', '.join(f"{s['id']}({s['name']})" if s['name'] != s['id'] else s['id'] for s in cfg['systems']))
    return {hit[0]}


def applog_report(doc):
    out = [f"앱 로그 {doc['lines']}줄 · 오류 {doc['levels']['ERROR']}건 · 경고 {doc['levels']['WARN']}건 · 지도에 맞은 것 {doc['matched']}건 · {len(doc['places'])}곳"]
    for r in doc['places'][:8]:
        out.append(f"  {r['id']}{'.' + r['m'] if r['m'] else ''}  " + ' · '.join(([f"오류 {r['err']}"] if r['err'] else []) + ([f"경고 {r['warn']}"] if r['warn'] else [])
                   + [f'{a}×{n}' for a, n in r['ex'][:2]] + ([f"줄 {r['lines'][0][0]}"] if r['lines'] else [])))
    x = doc.get('results')
    if x:
        out.append(f"  앱 로그의 결과 코드: 요청 {x['matched']}건 · 실패 {x['fail']}건" + (f" · 모르는 값 {x['unknown']}건" if x['unknown'] else '') + (f" · API 에 맞추지 못한 것 {x['total'] - x['matched']}건" if x['total'] > x['matched'] else ''))
        out += [f"    {r['route']:<40} " + ' '.join(f'{code_text(c)}×{n}' for c, n in r['codes'].items() if '!' in c) for r in x['routes'][:8] if any('!' in c for c in r['codes'])]
        out += lost_lines(x.get('lost'), '    ')
        if x.get('unsure'):
            out.append('    설정에 적은 값이 하나도 나오지 않았거나 값이 너무 여러 가지입니다. 결과 코드가 든 자리를 바르게 적었는지 보세요.')
    if doc['unmatched']:
        out.append('  지도에서 찾지 못한 곳(상위): ' + ', '.join(f'{a} ×{n}' for a, n in doc['unmatched'][:6]))
        out.append('  라이브러리나 프레임워크가 남긴 줄이면 그대로 둡니다. 우리 코드인데 못 찾았으면 그 소스가 지도에 들어 있는지, 같은 이름이 여러 시스템에 있으면 --system <시스템> 을 주었는지 봅니다.')
    return out


class AppResults:
    """앱 로그에 남은 결과 코드를 API 마다 센다(runtime.results 의 applog 글자꼴, 또는 경로와 결과 코드 칸이 함께 있는 JSON 한 줄).
    접속 로그의 실측에 더하지 않고 atlas-applog.json 에 따로 둔다. 같은 요청이 두 기록에 다 있을 수 있어서다. 나란히 보이는 일은 화면이 한다.
    요청 번호(id)가 있으면 한 요청이 여러 줄에 남아도 한 번만 세고, 그 가운데 가장 무거운 줄(HTTP 오류 · 실패)을 그 요청의 것으로 본다."""

    def __init__(self, cfg, args, records, cmds=None):
        self.M = log_matcher(cfg, args, records, cmds)
        self.on = bool(self.M.results)

    def feed(self, line, p, only=None, at=None):
        """at: 이 줄의 시각을 묻는 함수. 결과 코드가 든 줄에서만 부른다."""
        rec = self.M.results.of_applog(line, LOG_KEYS) if self.on else None
        if rec is None:
            return None
        rid = (rec.pop('id'), rec['path'].split('?')[0])
        url = re.match(r'https?://([^/\s?#]+)', rec['path'])
        e = self.M.event(self.M.stamp(dict(rec, rid=rid, ms=None, ua='', client='', host=norm_host(url.group(1)) if url else '', t=at() if at else None), p), only)
        e['rid'] = rid if rid[0] else None
        return e

    def doc(self, events, abnormal):
        events, best = self.M.settle(events), {}
        for e in events:
            if e['rid']:
                old = best.setdefault(e['rid'], e)
                if RESULTS.weight(e, abnormal) > RESULTS.weight(old, abnormal):
                    best[e['rid']] = e
        events = [e for e in events if (not e['rid'] or best[e['rid']] is e) and (e['code'] is not None or e.get('res'))]      # 쓸 규칙이 없고 상태 코드도 모르는 줄은 아무것도 말해 주지 않는다
        d = mask_paths(runtime_summary(0, events, '', '', abnormal), self.M.mask)
        last, ts = {}, [e['t'] for e in events if e['t'] is not None]
        for e in events:                                   # API 마다 마지막 실패(와 모르는 값)의 시각. 하나라도 시각을 모르면 적지 않는다
            if e['r'] is not None and re.search('[!?~]', str(e.get('ck', ''))) or e['r'] is not None and is_bad(e['code'] or 200, abnormal):
                key = (e['r']['id'], e['r']['m'], e['r']['route'])
                last[key] = None if e['t'] is None or last.get(key, 0) is None else max(last.get(key, 0), int(e['t']))
        for r in d['routes']:
            if last.get((r['id'], r['m'], r['route'])):
                r['bad_at'] = last[(r['id'], r['m'], r['route'])]
        lost = self.M.lost(events)
        if lost:
            when = [e['t'] for e in events if e['r'] is None]
            lost.update({} if None in when else dict(last=int(max(when))))      # 접속 로그와 같은 때인지 화면이 견준다
        return dict(self.M.results.note(events), total=d['total'], matched=d['matched'], abnormal_from=abnormal, routes=d['routes'], unmatched=d['unmatched'][:6],
                    **({'span': [int(min(ts)), int(max(ts))]} if ts else {}), **({'lost': lost} if lost else {}))


def line_time(line, cur, day, now):
    """앱 로그 한 줄의 시각(epoch 초). 줄에 적힌 것, 없으면 그 줄이 이어지는 사건(cur)의 것."""
    m = APPLOG_TIME.match(line)
    text = m.group(1) if m else ''
    if not text and line.lstrip().startswith('{'):
        try:
            o = json.loads(line)
            text = str(next((o[k] for k in ('@timestamp', 'timestamp', 'time', 'ts', 'asctime') if o.get(k) not in (None, '')), ''))
        except ValueError:
            pass
    text = text or (cur or {}).get('t', '')
    return applog_time(text, day, now) or parse_time(text)


def ingest_applog(cfg, args):
    """앱 로그 파일을 읽어 오류와 경고가 남은 자리를 atlas-applog.json 에 적는다(ingest … --applog). 접속 로그의 실측은 건드리지 않는다."""
    out_dir = os.path.normpath(os.path.join(cfg['_dir'], cfg.get('out', '.')))
    dpath = os.path.join(out_dir, 'atlas-data.json')
    if not os.path.exists(dpath):
        raise SystemExit('아직 분석 결과가 없습니다. 먼저 sync 를 실행하세요.')
    if not args.logs:
        raise SystemExit('앱 로그 파일을 주세요 (예: atlas.py -w <이름> ingest service.log --applog). 표준 입력은 - 로 적습니다.')
    for p in args.logs:
        if p != '-' and not os.path.isfile(p):
            raise SystemExit(f'파일이 없습니다: {p}')
    rt_cfg = cfg.get('runtime', {})
    word = args.regex or rt_cfg.get('applog_regex')
    custom = re.compile(word) if word else None
    records, only = json.load(open(dpath, encoding='utf-8')), applog_scope(cfg, getattr(args, 'system', None))
    index, res, revents = code_index(records, only), AppResults(cfg, args, records), []
    found, lines, now = [], 0, time.time()
    for p in args.logs:
        day = re.search(r'(\d{4}-\d\d-\d\d)', '' if p == '-' else os.path.basename(p))      # 돌려 둔 파일은 이름에 날짜가 있다. 시각만 찍힌 줄의 날짜로 쓴다
        reader = AppLogReader(custom)
        fh = sys.stdin if p == '-' else open(p, encoding='utf-8-sig', errors='replace')
        evs = []
        for line in fh:
            evs.append(reader.feed(line))
            revents.append(res.feed(line, p, only, lambda: line_time(line, reader.cur, day.group(1) if day else None, now)))
        for ev in evs + [reader.flush()]:
            level = APPLOG_LEVELS.get(ev['level']) if ev else None
            if level:
                found.append((applog_time(ev['t'], day.group(1) if day else None, now), level, applog_locate(ev, index)))
        lines += reader.lines
    source = args.label or ', '.join('표준 입력' if p == '-' else os.path.basename(p) for p in args.logs)
    doc = applog_summary(found, source, f'{len(found)}건', lines)
    if res.on:
        doc['results'] = res.doc([e for e in revents if e], args.abnormal)
    path = os.path.join(out_dir, APPLOG_FILE)
    write_atomic(path, json.dumps(doc, ensure_ascii=False, indent=1))
    print('\n'.join(applog_report(doc) + [f'{path} 에 적었습니다. 열려 있는 화면은 10초 안에 반영합니다.']))


# 실시간(ingest --live): 기록을 어디서 끌어오는지는 환경마다 다르다(서버의 파일, 컨테이너, 클라우드의 로그 서비스 …).
# 이 도구는 그 방법을 알지 못한다. 작업 공간 설정에 "기록을 한 줄씩 내놓는 명령"을 적어 두면 그 명령을 돌려 표준 출력을 따라 읽을 뿐이다.
#   "runtime": {"live": [{"name": "주문 서버", "command": "ssh web1 tail -n 0 -F /var/log/nginx/access.log", "instance": "api.example.com"},
#                        {"name": "주문 서버 상세", "command": "…", "values": true}]}
#   · command   셸에 그대로 넘긴다. 설정을 쓴 사람이 터미널에서 직접 돌리는 것과 같다. 화면에서는 켜고 끌 수만 있고, 명령을 고칠 수 없다.
#   · instance  이 기록을 받은 주소(기록에 주소가 없을 때). values 를 켜면 값만 읽고 건수에는 더하지 않는다(--values-from 과 같다).
#   · applog    접속 로그가 아니라 앱 로그다(--applog 와 같다). system 은 그 로그를 남긴 시스템이다(같은 이름의 클래스가 여러 시스템에 있을 때).
#   · 명령이 끝나면(연결이 끊기면) 잠시 뒤 다시 돌린다. 오래 돌다가 끊긴 것이면 곧바로, 뜨자마자 끝나기를 되풀이하면 30초까지 늘려 가며 기다린다.
LIVE_RETRY = (1, 2, 5, 10, 30)
LIVE_SETTLED = 10            # 다시 돌린 명령이 줄을 내지 않아도 이만큼(초) 살아 있으면 이어진 것으로 본다(조용한 기록)
LIVE_STATES = dict(wait='기다리는 중', up='받는 중', retry='다시 잇는 중', off='꺼짐')
LIVE_HELP = ('설정(atlas.config.json)의 runtime.live 에 기록을 한 줄씩 내놓는 명령을 적어 주세요. 예:\n'
             '  "runtime": {"live": [{"name": "주문 서버", "command": "ssh web1 tail -n 0 -F /var/log/nginx/access.log"}]}')


def live_sources(cfg, picks=()):
    """설정의 runtime.live → [dict(name, command, instance, values)]. picks 를 주면 그 이름의 것만 고른다."""
    out, seen = [], set()
    rows = cfg.get('runtime', {}).get('live') or []
    if not isinstance(rows, list):
        raise SystemExit('runtime.live 는 목록으로 적습니다.\n' + LIVE_HELP)
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get('command'), str) or not row['command'].strip():
            raise SystemExit(f'runtime.live 의 {i + 1}번째에 command(명령)가 없습니다.\n' + LIVE_HELP)
        name = str(row.get('name') or f'실시간 {i + 1}').strip()[:60]
        if name.casefold() in seen:
            raise SystemExit(f"runtime.live 에 같은 이름이 두 번 있습니다: {name}")
        seen.add(name.casefold())
        inst = re.sub(r'^https?://', '', str(row.get('instance') or '').strip()).split('/')[0]
        if row.get('values') and row.get('applog'):
            raise SystemExit(f"runtime.live 의 '{name}' 에 values 와 applog 가 함께 켜져 있습니다. 하나만 켭니다.")
        out.append(dict(name=name, command=row['command'].strip(), instance=norm_host(inst) if inst else '', values=bool(row.get('values')),
                        applog=bool(row.get('applog')), system=str(row.get('system') or '').strip()[:120]))
    if picks:
        want = {str(w).casefold() for w in picks}
        miss = want - {s['name'].casefold() for s in out}
        if miss:
            raise SystemExit(f"runtime.live 에 그런 이름이 없습니다: {', '.join(sorted(miss))}" + (f" (있는 이름: {', '.join(s['name'] for s in out)})" if out else '\n' + LIVE_HELP))
        out = [s for s in out if s['name'].casefold() in want]
    return out


def cmd_ingest(cfg, args):
    """기록 읽기의 들머리. 폴더를 주면 그 안의 파일을 기록 폴더로 읽고(ingest_folder), 아니면 준 파일들을 한 번에 읽는다(ingest_files)."""
    if getattr(args, 'live', False) and not (args.clear or args.clear_trend):
        if getattr(args, 'watch', False):
            raise SystemExit('--live 와 --watch 는 함께 쓰지 않습니다. --live 는 설정에 적은 명령을, --watch 는 폴더를 봅니다.')
        return ingest_files(cfg, args)
    if getattr(args, 'applog', False) and not (args.clear or args.clear_trend):
        if getattr(args, 'watch', False) or any(os.path.isdir(p) for p in args.logs or []):
            raise SystemExit('--applog 는 파일(또는 표준 입력)을 읽습니다. 기록 폴더(--watch)와는 함께 쓰지 않습니다.')
        return ingest_files(cfg, args) if args.follow else ingest_applog(cfg, args)
    if not (args.clear or args.clear_trend) and (getattr(args, 'watch', False) or any(os.path.isdir(p) for p in args.logs or [])):
        return ingest_folder(cfg, args)
    return ingest_files(cfg, args)


def ingest_folder(cfg, args):
    """기록 폴더: 폴더에 든 파일 가운데 아직 읽지 않았거나 읽은 뒤 바뀐 것만, 오래된 것부터 하나씩 읽는다.
    지도에 얹는 실측은 가장 나중 파일의 것이 되고, 추이에는 모두 쌓인다. --watch 를 주면 끝내지 않고 새 파일을 기다린다.
    날마다 손으로 읽히는 대신, 받은 기록을 한 폴더에 넣어 두기만 하면 되게 하려는 것이다(예약 작업으로 이 명령을 돌려도 된다).
    읽은 파일은 '앞머리 + 이름'의 지문과 크기 · 고친 시각으로 기억한다(atlas-store/inbox.json). 파일 이름과 내용은 적지 않는다."""
    import copy
    if len(args.logs or []) != 1 or not os.path.isdir(args.logs[0]):
        raise SystemExit('기록 폴더는 하나만 줍니다 (예: atlas.py -w <이름> ingest ~/기록폴더 --watch). --watch 는 폴더와 함께 씁니다.')
    if args.follow:
        raise SystemExit('--follow 는 파일 하나를 따라 읽을 때 씁니다. 폴더에 새로 들어오는 파일을 기다리려면 --watch 를 주세요.')
    folder, spath = os.path.abspath(args.logs[0]), os.path.join(store_dir(cfg), INBOX_FILE)
    try:
        seen = json.load(open(spath, encoding='utf-8')).get('seen', {})
    except (OSError, ValueError, AttributeError):
        seen = {}

    def one_pass(settle):
        """새 파일을 읽고 (읽은 수, 건너뛴 수)를 돌려준다. settle 초 안에 고쳐진 파일은 아직 쓰는 중일 수 있어 다음에 본다."""
        found, now = [], time.time()
        for ent in os.scandir(folder):
            if not ent.is_file() or ent.name.startswith(('.', '~')) or ent.name.lower().endswith(INBOX_SKIP):
                continue
            st = ent.stat()
            if st.st_size and now - st.st_mtime >= settle:
                found.append((st.st_mtime, ent.name, ent.path, st.st_size))
        read, live = 0, {}
        for mtime, name, path, size in sorted(found):
            try:
                with open(path, 'rb') as fh:
                    key = hashlib.sha256(fh.read(2048) + b'\0' + name.encode('utf-8', 'replace')).hexdigest()[:20]
            except OSError:
                continue
            mark = [size, int(mtime)]
            live[key] = mark
            if seen.get(key) == mark:
                continue
            one = copy.copy(args)
            one.logs, one.label, one.watch = [path], None, False
            print(f'── {name}')
            try:
                ingest_files(cfg, one)
            except SystemExit as e:                        # 읽지 못한 파일 하나 때문에 나머지를 멈추지 않는다
                print(f'  읽지 못했습니다: {e}')
            except Exception as e:
                log_error(cfg['_dir'], 'cli', 'ingest:folder', e)
                print(f'  읽다가 문제가 났습니다 ({type(e).__name__}). 오류 기록에 남겼습니다.')
            seen[key] = mark
            read += 1
        for key in [k for k in seen if k not in live]:     # 폴더에서 사라진 파일은 잊는다
            del seen[key]
        write_atomic(spath, json.dumps(dict(v=1, seen=seen), separators=(',', ':')))
        return read, len(live) - read

    read, old = one_pass(0)
    print(f'새로 읽은 파일 {read}개 · 이미 읽은 파일 {old}개' if read else f'새로 읽을 파일이 없습니다 (이미 읽은 파일 {old}개).')
    if not getattr(args, 'watch', False):
        return
    every = max(args.every, 2)
    print(f'{folder} 에 새 파일이 들어오기를 기다립니다. {every:g}초마다 봅니다. 끝내려면 Ctrl+C.')
    try:
        while True:
            time.sleep(every)
            one_pass(2)
    except KeyboardInterrupt:
        print('\n끝냈습니다.')


def code_text(c):
    """'200!E102' → '200·E102'. 터미널에 적는 꼴."""
    c = str(c)
    m = re.match(r'(\d*)([!?~])(.*)$', c)
    if not m:
        return '응답 없음' if c == '0' else c
    return {'!': f"{m.group(1) or '결과'}·{'실패' if m.group(3) == '*' else m.group(3)}", '?': f"{m.group(1) or '결과'}·{'값을 적지 않음' if m.group(3) == '*' else m.group(3)}(모르는 값)", '~': f'{m.group(1)}·결과 코드 없음'}[m.group(2)]


def print_results(doc):
    """결과 코드로 가른 수를 알린다. 모르는 값과 값이 없는 기록은 정상으로도 오류로도 세지 않았다는 것을 밝힌다."""
    x = doc.get('results')
    if not x:
        return
    print(f"  결과 코드: 성공 {x['ok']}건 · 실패 {x['fail']}건" + (f" · 모르는 값 {x['unknown']}건" if x['unknown'] else '') + (f" · 결과 코드가 없는 요청 {x['missing']}건" if x['missing'] else ''))
    if x['missing']:
        print('    결과 코드가 없는 요청은 정상으로도 오류로도 세지 않았습니다. 원래 결과 코드가 없는 API 면 systems 나 paths 로 규칙을 쓸 곳을 좁히세요.')
    if x['unknown']:
        print('    모르는 값은 정상으로도 오류로도 세지 않았습니다: ' + ', '.join(f"{'(설정에 없는 값이라 적지 않음)' if k == '*' else k} ×{n}" for k, n in x.get('unknown_ex', [])) + ". 설정의 runtime.results 에 success 나 failure 로 적으면 가립니다(대소문자를 가립니다).")
    if x.get('unsure'):
        print('    설정에 적은 값이 기록에 하나도 나오지 않았거나 값이 너무 여러 가지입니다. 결과 코드가 든 칸을 바르게 적었는지 보세요. 그런 값은 지도에 적지 않았습니다.')


NEAR_MAX, LOST_MAX = 3, 12       # 짝을 맺지 못한 요청의 임자 후보가 이보다 많으면 모르는 것으로 본다 · 경로까지 적는 줄 수


UNSURE = '결과 코드를 가리지 못함'


def lost_kind(code):
    return UNSURE if '?' in str(code) else error_kind(code)


def lost_lines(x, head='  '):
    """지도의 API 와 짝을 맺지 못한 비정상 요청을 종류와 함께 알린다."""
    if not x:
        return []
    kinds, by = {}, {}
    for r in x['rows']:
        for c, n in r['codes'].items():
            kinds[lost_kind(c)] = kinds.get(lost_kind(c), 0) + n
            if r.get('path'):                              # 받은 주소나 임자가 달라 나뉜 줄은 한데 적는다
                by.setdefault(r['path'], {})
                by[r['path']][c] = by[r['path']].get(c, 0) + n
    what = '비정상 요청' if len(kinds) and UNSURE not in kinds else '비정상이거나 실패인지 가리지 못한 요청'
    return [f"{head}지도의 API 와 맞추지 못한 {what} {x['n']}건 ({' · '.join(f'{k} {n}건' for k, n in kinds.items())}). 어느 API 인지 몰라 위의 수에 넣지 않았습니다: "
            + ', '.join(f'{path} ' + ' '.join(f'{code_text(c)}×{n}' for c, n in cs.items()) for path, cs in list(by.items())[:5])]


def log_matcher(cfg, args, records, cmds=None):
    """기록 한 줄(rec)을 지도의 API 에 맞추는 것들을 묶어 돌려준다. 접속 로그와, 앱 로그에서 읽은 결과 코드가 함께 쓴다."""
    import collections
    import types
    table, code_callers, rt_cfg = route_table(records), route_callers(records), cfg.get('runtime', {})
    strip, results = tuple(args.strip_prefix or rt_cfg.get('strip_prefix', [])), RESULTS.Results(cfg, SERVICES.path_match)
    mask = path_mask(cfg, records)
    name_of, grouped = {s['id']: s['name'] for s in cfg['systems']}, SERVICES.read(cfg)
    classes = {s['id']: system_class(s) for s in cfg['systems']}

    def system(word):
        """사람이 적은 시스템 이름이나 id → id."""
        hit = [s['id'] for s in cfg['systems'] if s['id'] == word] or [s['id'] for s in cfg['systems'] if word.casefold() in (s['id'].casefold(), s['name'].casefold())]
        if len(hit) != 1:
            raise SystemExit(f"'{word}' 이(가) 어느 시스템인지 모르겠습니다. 지도에 있는 시스템: " + ', '.join(f"{s['id']}({s['name']})" if s['name'] != s['id'] else s['id'] for s in cfg['systems']))
        return hit[0]

    fixed = system(args.from_) if args.from_ else None
    rules = []
    for pat, word in [(c.get('match', ''), c.get('system', '')) for c in rt_cfg.get('callers', [])] + [tuple(c.rsplit('=', 1)) if '=' in c else (c, '') for c in args.caller or []]:
        if not pat or not word:
            raise SystemExit("부르는 쪽 규칙은 '글자꼴=시스템' 으로 적습니다 (예: --caller 'shop-app/=mobile').")
        try:
            rules.append((re.compile(pat), system(word)))
        except re.error as e:
            raise SystemExit(f"부르는 쪽 규칙의 글자꼴 '{pat}' 을(를) 읽지 못했습니다: {e}")
    iv = infra_view(cfg)
    scope_of, tables = host_scopes(cfg, iv), {}
    # 인스턴스: 요청을 받은 주소. 캡처와 주소를 남기는 로그에서는 기록에 적혀 있고, 서버가 남긴 접속 로그처럼 주소가 없으면 사람이 알려 준다.
    #   --instance 주소              주소가 없는 줄은 모두 그 주소가 받은 것으로 본다
    #   --instance '파일 이름꼴=주소'   파일마다 다르게 (was1*.log=10.0.0.5:8080). 서버 한 대가 남긴 파일이면 주소가 적힌 줄에도 이것을 쓴다
    owners = cfg['systems'] + cfg.get('external', []) + list(iv['nodes'].values())
    registered = [norm_host(h) for o in owners for h in o.get('hosts', [])]
    inst_rules = []
    for word in args.instance or []:
        pat, _, host = word.rpartition('=')
        host = re.sub(r'^https?://', '', host.strip()).split('/')[0]
        if not host:
            raise SystemExit("인스턴스는 '주소' 또는 '파일 이름꼴=주소' 로 적습니다 (예: --instance 'was1*.log=10.0.0.5:8080').")
        inst_rules.append((pat.strip(), norm_host(host)))

    def stamp(rec, p):
        """이 줄을 받은 인스턴스(rec['inst'])를 정한다. 묶어 둔 주소 꼴(*.example.com)에 맞으면 그 꼴 하나로 모은다."""
        if rec is None:
            return None
        name = os.path.basename(p)
        told = (cmds[p]['instance'] or None) if p in (cmds or {}) else None       # 실시간: 그 명령에 적어 둔 주소
        if told is None:
            told = next((h for pat, h in inst_rules if pat and (fnmatch.fnmatchcase(name, pat) or fnmatch.fnmatchcase(p, pat))), None)
        if told is None and not rec['host']:
            told = next((h for pat, h in inst_rules if not pat), None)
        inst = told or rec['host']
        rec['inst'] = next((r for r in registered if host_match(inst, [r])), inst) if inst else ''
        rec['src'] = p
        if not rec['host']:                                # 주소가 없던 줄은 알려 준 주소로 서버를 가린다
            rec['host'] = inst
        return rec
    # 앞 경로: 설정에 적은 것(시스템의 prefix · 서버 구성의 붙는 경로)과, 적지 않았으면 코드 연결에서 추정한 것(분석 결과의 prefixes). (붙는 방식, 조각들, 그 서버, 부르는 쪽 | None)
    cut = lambda p: [x for x in p.strip('/').split('/') if x]
    told = sorted({(p, s['id']) for s in cfg['systems'] for p in s.get('prefix', []) + iv['prefix'].get(s['id'], [])}, key=lambda x: (-len(x[0]), x))
    told = [('strip', cut(p), sid, None) for p, sid in told if cut(p)]
    learned_pre = [(p['kind'], cut(p['prefix']), p['to'], p['frm']) for p in next((r for r in records if r.get('rt') == 'meta'), {}).get('prefixes', []) if cut(p['prefix'])]

    by_word = {}
    for s_ in cfg['systems']:                              # 시스템의 id 나 이름 → id. 둘 이상이 같은 글자를 쓰면 가리지 않는다
        for w in {s_['id'].casefold(), s_['name'].casefold()}:
            by_word[w] = None if w in by_word else s_['id']

    def known(rec):
        """이 요청을 누가 보냈는지 이미 아는 경우: 정해 준 것(--from), 적어 둔 규칙, 기록에 적힌 이름이 시스템 이름과 같은 것."""
        if fixed:
            return fixed
        text = (rec['ua'] + ' ' + rec['client']).strip()
        hit = next((sid for pat, sid in rules if pat.search(text)), None) if text else None
        return hit or by_word.get(rec['client'].strip().casefold()) if rec['client'] else hit

    def guess(rec, r):
        """User-Agent 의 종류로 어림한다. 그런 종류의 시스템이 하나로 좁혀지지 않으면 None."""
        cls = ua_class(rec['ua'])
        if not cls:
            return None
        cands = [s for s in sorted(code_callers.get((r['id'], r['m']), ())) if classes.get(s) == cls] if r else []
        if not cands and cls != 'server':                  # 코드에서 이 API 를 부르는 것으로 잡히지 않았어도, 그런 종류의 시스템이 지도에 하나뿐이면 그것이다
            cands = [s for s, c in classes.items() if c == cls]
        return cands[0] if len(cands) == 1 else None

    def one(cands):
        """후보가 한 API 를 가리키면 그 라우트, 아니면 None. 같은 서버의 같은 라우트가 여러 메서드에 있으면(파라미터로 가르는 처리기) 코드에서 부르는 것이 하나일 때 그것, 아니면 처음 것."""
        if len({(c['sys'], c['method'], tuple(':' if g.startswith(':') else g for g in c['segs'])) for c in cands}) != 1:
            return None
        used = [c for c in cands if code_callers.get((c['id'], c['m']))]
        return used[0] if len(used) == 1 else cands[0]

    def judged(e, path):
        """결과 코드를 본다. HTTP 오류는 이미 오류로 세므로 보지 않는다(한 요청을 두 번 세지 않는다)."""
        e['res'] = results.judge(e['rec'].get('rv'), e['r'], path, e['code'], e['rec']['method'], 'rid' in e['rec'], lambda: owners_of(e)) if results and (e['code'] is None or 200 <= e['code'] < min(400, args.abnormal)) else None
        return e

    def event(rec, only=None):
        segs = log_segments(rec['path'], strip)
        scope = frozenset(only) if only else scope_of(rec['host'])
        if not rec['method']:                              # 앱 로그에 메서드가 적혀 있지 않다: 그 경로의 API 가 하나일 때만 맞춘다
            hits = [e for v in CSV_VERBS for e in [event(dict(rec, method=v), only)] if e['r'] is not None and e['r']['method'] in (v, 'ALL', '*', 'ANY')]
            one_ = {id(e['r']) for e in hits}
            return hits[0] if len(one_) == 1 else event(dict(rec, method='-'), only)
        if scope not in tables:
            tables[scope] = [r for r in table if r['sys'] in scope] if scope else table
        tab = tables[scope]
        cands, who, inferred = match_log(tab, rec['method'], segs, every=True), known(rec), False

        def through(rows):
            """앞 경로를 떼거나 붙여 맞는 라우트. 여러 앞 경로에 맞으면 길게 뗀 것이 먼저이고, 길이가 같으면 모두 후보다."""
            got = {}
            for kind, pre, sid, frm in rows:
                own = [r for r in tab if r['sys'] == sid]
                if kind == 'strip' and segs[:len(pre)] == pre and len(segs) > len(pre):
                    hit, n = match_log(own, rec['method'], segs[len(pre):], every=True), len(pre)
                elif kind == 'add':
                    hit, n = match_log(own, rec['method'], pre + segs, every=True), 0
                else:
                    continue
                for r in hit:
                    if any(a == b and not a.startswith(':') for a, b in zip(r['segs'][::-1], segs[::-1])):       # 무엇이든 받는 라우트(/{a}/{b})에는 붙이지 않는다
                        got.setdefault(n, {})[id(r)] = r
            return list(got[max(got)].values()) if got else []
        if not cands:
            cands = through(told)
        if not cands and learned_pre:                      # 설정에 적지 않은 앞 경로: 코드 연결에서 추정한 것을 쓴다. 부른 쪽을 알면 그 시스템에서 추정한 것부터
            cands = through([x for x in learned_pre if who and x[3] == who]) or through(learned_pre)
            inferred = bool(cands)
        if len(cands) > 1 and who:                         # 같은 경로가 여러 서버에 있다: 부른 쪽이 코드에서 부르는 서버의 것을 고른다
            cands = [r for r in cands if who in code_callers.get((r['id'], r['m']), ())] or cands
        r = one(cands)                                     # 서로 다른 API 여럿에 똑같이 맞으면 고르지 않는다. 서버가 여럿이면 settle 이 같은 주소의 다른 요청을 보고 정한다
        by = who or guess(rec, r)
        return judged(dict(r=r, shape=None if r else shape_of(rec['method'], segs), code=rec['code'], ms=rec['ms'], by=by, gs=grouped and by is not None and not who, t=rec['t'], host=rec['host'],
                           at=rec.get('inst') or '', rec=rec, cands=cands if len(cands) > 1 else None, n=rec.get('n', 1), inferred=inferred), '/' + '/'.join(segs))

    def settle(events):
        """같은 경로가 여러 서버에 있어 고르지 못한 요청은, 같은 주소로 간 다른 요청들이 닿은 서버의 것으로 본다. 두 서버로 똑같이 갔으면 고르지 않는다. 서비스를 나눠 둔 지도에서는 한 서버로만 갔을 때만 고른다.
        주소가 없는 접속 로그는 기록 전체를 한 곳의 것으로 보고 센다."""
        votes = {}
        for e in events:
            if e['r'] and not e['cands']:
                votes.setdefault(e['host'], collections.Counter())[e['r']['sys']] += e['n']
        for e in events:
            v = votes.get(e['host']) if e['cands'] and not e['r'] else None
            if v:
                rows = {sid: [c for c in e['cands'] if c['sys'] == sid] for sid in {c['sys'] for c in e['cands']}}
                if grouped and sum(1 for sid in rows if v.get(sid)) > 1:
                    continue                              # 후보 서버가 모두 요청을 받은 기록이다. 많이 받은 쪽이라는 것만으로 서비스를 가르지 않는다
                top = max(v.get(sid, 0) for sid in rows)
                best = [sid for sid in rows if v.get(sid, 0) == top]
                r = one(rows[best[0]]) if top and len(best) == 1 else None
                if r is not None:
                    who = known(e['rec'])
                    e['r'], e['shape'], e['by'] = r, None, who or guess(e['rec'], r)
                    e['gs'] = grouped and e['by'] is not None and not who
                    judged(e, '/' + '/'.join(log_segments(e['rec']['path'], strip)))
        return results.mark(events) if results else events

    fronts = {}

    def owners_of(e):
        """지도의 API 와 짝을 맺지 못한 요청이 닿았을 만한 시스템들. 근거는 주소(호스트)와 앞 경로뿐이고, 좁혀지지 않으면 빈 목록이다."""
        if e['cands']:
            return sorted({c['sys'] for c in e['cands']})
        segs, scope = log_segments(e['rec']['path'], strip), scope_of(e['host'])
        if scope not in fronts:                            # 앞 경로 → 그것으로 시작하는 API 가 있는 시스템들. :id 자리는 무엇에나 맞으므로 거기서 멈춘다
            every, front = set(), {}
            for r in table:
                if scope is None or r['sys'] in scope:
                    every.add(r['sys'])
                    for n, x in enumerate(r['segs'], 1):
                        if x.startswith(':'):
                            break
                        front.setdefault(tuple(r['segs'][:n]), set()).add(r['sys'])
            fronts[scope] = every, front
        (every, front), deep = fronts[scope], {}
        for kind, pre, sid, _ in told:
            if kind == 'strip' and sid in every and segs[:len(pre)] == pre:
                deep[sid] = max(deep.get(sid, 0), len(pre))
        for n in range(1, len(segs) + 1):
            for sid in front.get(tuple(segs[:n]), ()):
                deep[sid] = max(deep.get(sid, 0), n)
        best = {sid for sid, n in deep.items() if n == max(deep.values())}
        if best and (len(best) < len(every) or len(every) == 1) and len(best) <= NEAR_MAX:
            return sorted(best)
        return sorted(scope) if scope and len(scope) <= NEAR_MAX else []

    def lost(events):
        """지도의 API 와 짝을 맺지 못한 비정상 요청. 어느 API 인지 몰라 라우트별 횟수에 들지 않으므로 따로 적는다. 하나도 없으면 None.
        실패인지 가리지 못한 것(200?…)도 정상이라고 할 수 없으므로 함께 적는다. path 는 지도에 있는 앞 경로까지만이고 나머지 마디는 * 다(path_mask).
        줄마다 {codes, n, path=가린 경로, at=받은 주소, by=기록에 적힌 부른 시스템, sys=닿았을 만한 시스템들, svc=그 가운데 설정의 경로로 좁힌 서비스들}. 줄이 많으면 나머지는 경로 없이 모은다."""
        got, places = {}, sorted({e['at'] for e in events if e.get('at')})[:INST_MAX]
        for e in events:
            c = e.get('ck', e['code'])
            if e['r'] is not None or not (is_bad(c, args.abnormal) or '?' in str(c)):
                continue
            ids = owners_of(e)
            svc = SERVICES.near(grouped, ids, '/' + '/'.join(log_segments(e['rec']['path'], strip))) if grouped else []
            x = got.setdefault((mask(e['shape']), known(e['rec']) or '', tuple(ids), tuple(svc), bool(e['cands']), '' if not e.get('at') else e['at'] if e['at'] in places else '*'), {})
            x[str(c)] = x.get(str(c), 0) + e['n']
        if not got:
            return None
        hard = lambda cs: sum(n for c, n in cs.items() if lost_kind(c) != '요청 오류')
        rows, order = {}, sorted(got.items(), key=lambda kv: (-hard(kv[1]), -sum(kv[1].values()), kv[0]))
        for i, ((shape, who, ids, svc, same, at), cs) in enumerate(order):
            x = rows.setdefault((shape if i < LOST_MAX else '', who, ids, svc, same, at), {})
            for c, n in cs.items():
                x[c] = x.get(c, 0) + n
        return dict(n=sum(sum(cs.values()) for cs in got.values()), hard=sum(hard(cs) for cs in got.values()),
                    rows=[dict(codes=dict(sorted(cs.items(), key=code_order)), n=sum(cs.values()), **{k: v for k, v in (('path', shape), ('by', who), ('sys', list(ids)), ('svc', list(svc)), ('same', int(same)), ('at', at)) if v})
                          for (shape, who, ids, svc, same, at), cs in rows.items()])
    return types.SimpleNamespace(table=table, name_of=name_of, owners=owners, scope_of=scope_of, stamp=stamp, event=event, settle=settle, results=results, code_callers=code_callers, lost=lost, mask=mask)


def ingest_files(cfg, args):
    """접속 로그나 앱 쪽 캡처(HAR · 앱이 남긴 기록)를 읽어 라우트별 응답 코드 횟수를 atlas-runtime.json 으로 만든다. 화면은 이것을 지도 위에 얹는다.
    누가 불렀는지 알 수 있으면(--from, User-Agent, 설정의 runtime.callers) 부르는 쪽별로 나눠 적고, 캡처라면 요청이 일어난 순서도 남긴다.
    어느 주소(인스턴스)가 받았는지 알 수 있으면(기록에 적힌 주소, --instance) 주소별로도 나눠 적는다."""
    import collections
    out_dir = os.path.normpath(os.path.join(cfg['_dir'], cfg.get('out', '.')))
    rpath, vpath, apath = os.path.join(out_dir, 'atlas-runtime.json'), os.path.join(out_dir, VALUES_FILE), os.path.join(out_dir, APPLOG_FILE)
    if args.clear or args.clear_trend:
        if args.clear:
            for path in (rpath, vpath, apath):             # 요청·응답 값과 앱 로그의 오류도 실측과 함께 지운다
                if os.path.exists(path):
                    os.remove(path)
            print('실측 응답을 지웠습니다.' + ('' if args.clear_trend else ' 쌓아 둔 추이는 그대로입니다 (지우려면 ingest --clear-trend).' if os.path.exists(trend_paths(cfg)[1]) else ''))
        if args.clear_trend:
            trend_clear(cfg)
            print('쌓아 둔 추이를 지웠습니다.')
        return
    dpath = os.path.join(out_dir, 'atlas-data.json')
    if not os.path.exists(dpath):
        raise SystemExit('아직 분석 결과가 없습니다. 먼저 sync 를 실행하세요.')
    cmds = {}                                          # 실시간: '실시간:이름' → 설정에 적은 명령. 파일 자리에 이 이름을 넣어 따라 읽기와 같은 길로 보낸다
    if getattr(args, 'live', False):
        found = live_sources(cfg, args.logs)
        if not found:
            raise SystemExit('실시간으로 읽을 명령이 없습니다. ' + LIVE_HELP)
        if all(s['values'] for s in found):
            raise SystemExit('값만 읽는 명령(values)뿐입니다. 건수를 셀 기록의 명령이 하나는 있어야 합니다.')
        cmds = {'실시간:' + s['name']: s for s in found}
        args.logs, args.follow = [k for k, s in cmds.items() if not s['values']], True
    # 앱 로그로 읽을 것: 실시간 명령 가운데 applog 를 켠 것, 또는 --applog --follow 로 준 것 모두. 접속 로그의 실측과 따로 적는다(atlas-applog.json)
    alog = {k for k, s in cmds.items() if s['applog']} | (set(args.logs or []) if getattr(args, 'applog', False) else set())
    if not args.logs:
        raise SystemExit('로그나 캡처 파일을 주세요. 표준 입력은 - 로 적습니다 (예: tail -f access.log | atlas.py -w <이름> ingest - --follow).')
    for p in args.logs:
        if p != '-' and p not in cmds and not os.path.isfile(p):
            raise SystemExit(f'파일이 없습니다: {p}')
    # 요청·응답 값(--values): 읽는 기록에 든 값을 남긴다. --values-from 으로 따로 준 기록은 값만 읽고 건수에는 더하지 않는다
    # (접속 로그로 건수를 세고, 서버가 비정상 응답만 따로 남긴 상세 로그에서 값을 읽을 때 쓴다. 같은 요청을 두 번 세지 않으려는 것이다).
    vfiles = list(getattr(args, 'values_from', None) or []) + [k for k, s in cmds.items() if s['values']]
    keep_values = bool(getattr(args, 'values', False) or vfiles)
    short = lambda p: '표준 입력' if p == '-' else cmds[p]['name'] if p in cmds else os.path.basename(p)
    for p in vfiles:
        if p not in cmds and not os.path.isfile(p):
            raise SystemExit(f'파일이 없습니다: {p}')
    records = json.load(open(dpath, encoding='utf-8'))
    rt_cfg = cfg.get('runtime', {})
    mask_extra = {re.sub(r'[^0-9a-z가-힣]', '', str(w).lower()) for w in rt_cfg.get('mask', [])}      # 더 가릴 칸의 이름 (설정의 runtime.mask)
    custom = re.compile(args.regex or rt_cfg['regex']) if (args.regex or rt_cfg.get('regex')) else None
    count_srcs = [p for p in args.logs if p not in alog]       # 접속 로그로 읽을 것. 없으면(앱 로그만 따라 읽으면) 실측과 값은 건드리지 않는다
    source = args.label or ', '.join(short(p) for p in count_srcs)
    M = log_matcher(cfg, args, records, cmds)
    table, name_of, owners, scope_of, stamp, event, settle = M.table, M.name_of, M.owners, M.scope_of, M.stamp, M.event, M.settle
    results = M.results

    def open_note(doc, events, span=None):
        """여러 API 에 똑같이 맞아 고르지 않은 요청을 요약에 따로 적는다. 못 맞춘 것과 까닭이 다르다."""
        n = sum(e['n'] for e in events if e['cands'] and not e['r'])
        if n:
            doc['ambiguous'] = dict(n=n, ex=list(dict.fromkeys(f"{e['shape']} → {' · '.join(sorted({name_of.get(c['sys'], c['sys']) for c in e['cands']}))}" for e in events if e['cands'] and not e['r']))[:5])
        lost = M.lost(events)
        if lost:
            doc['lost'] = lost
        if results:
            doc['results'] = results.note(events)
            ts = [e['t'] for e in events if e['t'] is not None]
            if span or ts:                                 # 앱 로그의 결과 코드와 같은 때의 기록인지 화면이 견준다
                doc['span'] = [int(x) for x in span or (min(ts), max(ts))]
        k = sum(e['n'] for e in events if e['inferred'] and e['r'])
        if k:
            doc['inferred'] = k
        return doc

    def report(doc, skipped):
        bad = sum(n for r in doc['routes'] for c, n in r['codes'].items() if is_bad(c, args.abnormal))
        print(f"요청 {doc['total']}건 · 라우트에 맞은 것 {doc['matched']}건 · 비정상({args.abnormal} 이상 · 응답 없음) {bad}건 · 알아보지 못한 줄 {skipped}")
        kinds = {}
        for r in doc['routes']:
            for c, n in r['codes'].items():
                if is_bad(c, args.abnormal):
                    kinds[error_kind(c)] = kinds.get(error_kind(c), 0) + n
        if kinds:
            print('  종류: ' + ' · '.join(f'{k} {kinds[k]}건' for k in ('응답 없음', '서버 오류', '200 안의 실패', '요청 오류') if kinds.get(k)))
        for r in [r for r in doc['routes'] if any(is_bad(c, args.abnormal) for c in r['codes'])][:8]:
            print(f"  비정상 {r['route']:<40} " + ' '.join(f"{code_text(c)}×{n}" for c, n in r['codes'].items() if is_bad(c, args.abnormal)) + f"  ({r['id']}.{r['m']})")
        print_results(doc)
        for text in lost_lines(doc.get('lost')):
            print(text)
        if doc.get('callers'):
            print('  부르는 쪽: ' + ' · '.join(f"{name_of.get(k, '가리지 못함')} {n}건" for k, n in doc['callers'].items()))
        elif doc['matched']:
            print("  부르는 쪽은 가리지 못했습니다. 한 앱의 기록이면 --from <시스템>, 로그의 User-Agent 로 가리려면 --caller '글자꼴=시스템' 을 주세요.")
        label = lambda k: '주소 모름' if k == '?' else '그 밖의 주소' if k == '*' else k
        if doc.get('instances'):
            print('  인스턴스: ' + ' · '.join(f'{label(k)} {n}건' for k, n in list(doc['instances'].items())[:6]) + (' …' if len(doc['instances']) > 6 else ''))
        elif doc['matched'] and any(len(o.get('hosts', [])) > 1 for o in owners):
            print("  기록에 받은 주소가 없어 인스턴스별로 나누지 못했습니다. 어느 인스턴스의 기록인지 알면 --instance <주소> (파일이 여럿이면 '파일 이름꼴=주소')를 주세요.")
        if doc.get('off_hosts'):
            print(f"  지도에 없는 주소로 간 요청 {sum(n for _, n in doc['off_hosts'])}건은 뺐습니다: " + ', '.join(f'{h} ×{n}' for h, n in doc['off_hosts'][:5]))
            print("  우리 서버의 주소라면 화면의 '서버 주소 묶기'로 그 서버에 붙이세요.")
        if doc.get('inferred'):
            print(f"  앞 경로를 맞춘 요청 {doc['inferred']}건: 설정에 없는 앞 경로를, 코드 연결에서 추정한 대로 떼거나 붙여 맞췄습니다.")
        if doc.get('ambiguous'):
            print(f"  여러 API 에 똑같이 맞아 고르지 않은 요청 {doc['ambiguous']['n']}건: " + ', '.join(dict.fromkeys(mask_pair(x, M.mask) for x in doc['ambiguous']['ex'])))
            print('  받은 주소를 알면 --instance <주소>, 부른 앱을 알면 --from <시스템> 을 주세요. 서버마다 앞 경로(prefix)를 설정에 적어도 갈라집니다.')
        if doc['unmatched'] and doc['matched'] < doc['total']:
            print('  라우트를 찾지 못한 경로(상위. 지도에 없는 마디는 * 로 가림): ' + ', '.join(f'{k} ×{n}' for k, n in mask_paths(dict(unmatched=doc['unmatched']), M.mask)['unmatched'][:5]))
            print('  경로 앞에 게이트웨이 접두어가 붙어 있으면 --strip-prefix /접두어 를 주세요.')
        if 'steps' in doc:
            print(f"  동작 순서 {len(doc['steps'])}단계를 남겼습니다" + (f" (전체 {doc['steps_total']}건 중 앞의 {STEP_MAX}건)" if doc['steps_total'] > len(doc['steps']) else '') + '. 화면의 "동작 따라가기"에서 차례로 볼 수 있습니다.')

    def head_of(p):
        try:
            with open(p, 'rb') as fh:
                return fh.read(2048)
        except OSError:
            return b''

    def keep_trend(by_source):
        """읽은 것을 추이에 쌓고 알려 줄 줄들을 돌려준다. 추이를 쌓다가 난 문제로 읽기 자체가 실패하지는 않게 한다."""
        try:
            return trend_lines(trend_save(cfg, by_source, args.abnormal))
        except Exception as e:
            log_error(cfg['_dir'], 'cli', 'ingest:trend', e)
            return [f'  추이는 쌓지 못했습니다 ({type(e).__name__}). 실측 응답은 그대로 적었습니다.']

    own_values, written = keep_values and not vfiles, [None]     # own_values: 건수를 세는 그 기록에서 값도 꺼낸다

    def value_events():
        """--values-from 으로 준 기록을 읽는다. 값을 꺼낼 사건만 만들고 건수와 추이에는 더하지 않는다."""
        out = []
        for p in vfiles:
            if is_har(p):
                found = load_har(p, rt_cfg.get('client_header', ''), values=True, results=results)
            else:
                with open(p, encoding='utf-8-sig', errors='replace') as fh:
                    found = [parse_log_record(line, None, values=True, results=results) for line in fh]
            out += [event(stamp(rec, p)) for rec in found if rec is not None]
        return settle(out)

    def write_values(events):
        """비정상 응답의 요청·응답 값을 적는다. --values 를 주지 않았으면 예전에 적어 둔 것을 지운다(지도에 얹힌 실측과 다른 기록의 값이 남으면 안 된다)."""
        if not keep_values:
            if os.path.exists(vpath):
                os.remove(vpath)
            return None
        doc = values_summary(events, ', '.join(dict.fromkeys(short(p) for p in vfiles)) if vfiles else source, args.abnormal, mask_extra)
        if doc['routes'] != written[0]:                    # 따라 읽을 때 같은 내용을 되풀이해 쓰지 않는다(화면이 펼쳐 둔 값을 접지 않게)
            write_atomic(vpath, json.dumps(doc, ensure_ascii=False, indent=1))
            written[0] = doc['routes']
        return doc

    def report_values(doc):
        n = sum(len(r['samples']) for r in doc['routes'])
        if not n:
            return '  요청·응답 값: 남길 비정상 응답이 없습니다.'
        return (f"  요청·응답 값: 비정상 응답 {n}건을 API {len(doc['routes'])}곳에 남겼습니다(가린 값은 {VALUE_MASK}). open 으로 연 화면의 메서드 설명에서 봅니다."
                + ('' if doc['bodies'] else '\n  이 기록에는 본문이 없어 실제 경로와 쿼리만 남겼습니다. 본문은 HAR 이나 요청·응답 본문을 적은 JSON 로그에 있습니다.'))

    if not args.follow:
        recs, skipped, capture, heads, tables_ = [], 0, bool(args.capture), {}, {}
        for p in args.logs:
            if is_har(p):
                capture = True
                heads[p] = head_of(p)
                recs += [stamp(rec, p) for rec in load_har(p, rt_cfg.get('client_header', ''), values=own_values, results=results)]
                continue
            heads[p] = b'' if p == '-' else head_of(p)
            fh = sys.stdin if p == '-' else open(p, encoding='utf-8-sig', errors='replace')
            spec, first = None, custom is None
            for line in fh:
                if p == '-' and len(heads[p]) < 2048:
                    heads[p] += line.encode('utf-8', 'replace')
                if first and line.strip():                 # 첫 줄이 열 이름이면 표(CSV)다. 건수 열이 있으면 집계본이다
                    first, spec = False, csv_columns(line, results)
                    if spec:
                        tables_[p] = 'n' in spec['cols']
                        continue
                rec = stamp(parse_csv_record(line, spec) if spec else parse_log_record(line, custom, values=own_values, results=results), p)
                if rec is None:
                    skipped += 1 if line.strip() else 0
                else:
                    recs.append(rec)
        events, off = settle([event(rec) for rec in recs]), []
        if capture:                                        # 기기의 통신을 통째로 잡은 기록에는 남의 서버(분석 도구, 광고, OS)로 간 요청이 섞여 있다
            hit = {}
            for e in events:
                if e['host']:
                    hit[e['host']] = hit.get(e['host'], 0) + (1 if e['r'] else 0)
            if any(hit.values()):                          # 맞은 요청이 하나도 없는 주소, 설정에도 없는 주소면 우리 서버가 아니다
                gone = {h for h, n in hit.items() if not n and scope_of(h) is None and not host_match(h, cfg.get('api_hosts', []))}
                off = [[h, n] for h, n in collections.Counter(e['host'] for e in events if e['host'] in gone).most_common()]
                events = [e for e in events if e['host'] not in gone]
        if args.last:
            events = events[-args.last:]
        doc = runtime_summary(len(table), events, source, f"{sum(e['n'] for e in events)}건" + (' (마지막)' if args.last else ''), args.abnormal, steps=capture, off_hosts=off)
        open_note(doc, events)
        if any(tables_.values()):
            doc['aggregated'] = True                       # 건수로 받은 기록이 들어 있다: 걸린 시간과 요청의 순서는 없다
        write_atomic(rpath, json.dumps(doc, ensure_ascii=False, indent=1))
        vdoc = write_values(value_events() if vfiles else events)      # 결과 코드가 실패인 응답의 값도 비정상으로 남는다
        if tables_:
            rows = len([1 for rec in recs if rec['src'] in tables_])
            print(f"표로 읽었습니다: {'집계본 (한 줄이 여러 요청)' if any(tables_.values()) else '한 줄이 요청 하나'} · {rows}줄")
        report(doc, skipped)
        if vdoc is not None:
            print(report_values(vdoc))
        now, by_source = time.time(), {head_fingerprint(heads[p]): dict(trend_source(), agg=bool(tables_.get(p))) for p in args.logs}
        for e in events:
            trend_add(by_source[head_fingerprint(heads[e['rec']['src']])], e, args.abnormal, now)
        print('\n'.join(keep_trend(by_source) + [f'{rpath} 에 적었습니다. 열려 있는 화면은 10초 안에 반영합니다.']))
        return
    # 따라가기: 새로 들어오는 줄을 읽으며 최근 N초 창을 몇 초마다 다시 적는다
    import signal
    import threading
    queue, done, stop = collections.deque(), threading.Event(), threading.Event()
    procs, lstate = {}, {k: dict(name=s['name'], state='wait', n=0, sys=set(scope_of(s['instance']) or ()) if s['instance'] else set()) for k, s in cmds.items()}
    say = lambda text: print(text, flush=True)             # 화면에서 켠 실시간은 출력이 파이프로 간다. 곧바로 보이게 밀어낸다

    def ended_how(rc):
        """명령이 어떻게 끝났는지를 사람이 읽을 말로. 신호로 죽었으면 종료 코드가 음수(-15)이거나, 셸이 대신 알리는 128+신호(143)로 온다."""
        if rc is None:
            return ''
        sig = -rc if rc < 0 else rc - 128 if rc > 128 else 0
        try:
            name = signal.Signals(sig).name if sig else ''
        except ValueError:
            name = ''
        if rc < 0:
            return f'(신호로 끝남: {name or sig})'
        return f'(종료 코드 {rc} · 신호로 끝난 듯함: {name})' if name else f'(종료 코드 {rc})'

    def run_command(p):
        """설정에 적은 명령을 돌려 표준 출력을 한 줄씩 읽는다. 명령이 끝나면 잠시 뒤 다시 돌린다."""
        src, st, tries = cmds[p], lstate[p], 0
        while not stop.is_set():
            began, tail, rc = time.time(), collections.deque(maxlen=3), None
            try:
                proc = subprocess.Popen(src['command'], shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                        encoding='utf-8', errors='replace', bufsize=1, start_new_session=os.name == 'posix')
            except OSError as e:
                tail.append(str(e))
            else:
                procs[p], st['began'] = proc, began
                st['state'] = 'retry' if st['state'] == 'retry' else 'wait'      # 다시 돌리자마자 이어진 것은 아니다. 줄이 오거나 얼마쯤 버텨야 이어진 것으로 본다
                threading.Thread(target=lambda: tail.extend(x.strip() for x in proc.stderr if x.strip()), daemon=True).start()
                for line in proc.stdout:
                    queue.append((p, line))
                    st['state'], st['n'] = 'up', st['n'] + 1
                rc = proc.wait()
            if stop.is_set():
                return
            tries = 0 if time.time() - began >= 30 else tries      # 오래 돌다가 끊긴 것이면 처음부터 센다
            wait = LIVE_RETRY[min(tries, len(LIVE_RETRY) - 1)]
            st['state'], tries = 'retry', tries + 1
            if tries <= len(LIVE_RETRY):
                say(f"  '{src['name']}' 명령이 끝났습니다" + ended_how(rc) + (f': {tail[-1][:200]}' if tail else '') + f'. {wait}초 뒤 다시 잇습니다.'
                    + (f' 이후로는 {wait}초마다 조용히 다시 잇습니다.' if tries == len(LIVE_RETRY) else ''))
            stop.wait(wait)

    def stop_commands():
        stop.set()
        for proc in list(procs.values()):
            if proc.poll() is None:
                try:                                       # 명령이 띄운 것(ssh, 파이프의 뒤쪽)까지 함께 끝낸다
                    os.killpg(proc.pid, signal.SIGTERM) if os.name == 'posix' else proc.terminate()
                except OSError:
                    pass

    def live_note(on):
        """명령마다 지금 받고 있는지. sys 는 그 명령의 기록에 나온 시스템들이다: 그 명령이 끊기면 어느 서비스의 상태를 믿을 수 없는지 화면이 안다."""
        for p, s in lstate.items():
            if s['state'] == 'retry' and p in procs and procs[p].poll() is None and time.time() - s['began'] >= LIVE_SETTLED:
                s['state'] = 'wait'
        return dict(on=on, sources=[dict(name=s['name'], state=s['state'] if on else 'off', lines=s['n'], **({'sys': sorted(s['sys'])} if s['sys'] else {}), **({'applog': 1} if cmds[p]['applog'] else {}), **({'values': 1} if cmds[p]['values'] else {})) for p, s in lstate.items()])

    def heard(p, *ids):
        if p in lstate:
            lstate[p]['sys'].update(x for x in ids if x)

    def reader(p):
        if p in cmds:
            return run_command(p)
        if p == '-':
            for line in sys.stdin:
                queue.append((p, line))
            done.set()
            return
        with open(p, encoding='utf-8', errors='replace') as fh:
            fh.seek(0, 2)                                  # 파일은 끝에서부터: 지금부터 들어오는 줄만 본다
            while True:
                line = fh.readline()
                if line:
                    queue.append((p, line))
                else:
                    time.sleep(0.4)

    for p in args.logs + vfiles:                           # 값만 읽을 기록(--values-from)도 같은 방식으로 따라 읽는다
        threading.Thread(target=reader, args=(p,), daemon=True).start()
    recent, vrecent, skipped = collections.deque(), collections.deque(), 0
    aword = rt_cfg.get('applog_regex') or (args.regex if getattr(args, 'applog', False) else None)
    for p in alog & set(cmds):
        heard(p, *(applog_scope(cfg, cmds[p]['system']) or ()))
    aread = {p: AppLogReader(re.compile(aword) if aword else None) for p in alog}
    aindex = {p: code_index(records, applog_scope(cfg, cmds[p]['system'] if p in cmds else getattr(args, 'system', None))) for p in alog}
    ares, rrecent = AppResults(cfg, args, records, cmds) if alog else None, collections.deque()      # 앱 로그에 남은 결과 코드
    arecent, adoc, asource = collections.deque(), None, ', '.join(short(p) for p in args.logs if p in alog)

    def take(ev, p, now):
        level = APPLOG_LEVELS.get(ev['level']) if ev else None
        if level:
            spot = applog_locate(ev, aindex[p])
            arecent.append((now, (applog_time(ev['t'], None, now) or now, level, spot)))
            heard(p, *([spot['u'].get('sys')] if spot['u'] else []))

    def applog_doc(on):
        d = applog_summary([x for _, x in arecent], asource, f'최근 {args.window}초', sum(r.lines for r in aread.values()))
        if ares.on:
            d['results'] = ares.doc([e for _, e in rrecent], args.abnormal)
        if cmds:
            d['live'] = live_note(on)
        write_atomic(apath, json.dumps(d, ensure_ascii=False, indent=1))
        return d
    live, live_fp, saved, dirty = trend_source(), head_fingerprint(f'follow {os.getpid()} {time.time()}'.encode()), time.time(), False      # 따라 읽는 한 번이 기록 하나다
    say(f"{', '.join(short(p) for p in args.logs)} 를 따라가는 중입니다. 최근 {args.window}초를 {args.every}초마다 적습니다. 끝내려면 Ctrl+C.")
    doc, boss = None, int(os.environ.get('ATLAS_LIVE_PARENT') or 0)
    if cmds:
        def ended(*_):
            raise KeyboardInterrupt
        try:
            signal.signal(signal.SIGTERM, ended)           # 화면에서 끄면 SIGTERM 이 온다. Ctrl+C 와 같이 정리하고 끝낸다
        except (ValueError, OSError):
            pass
    try:
        while True:
            now = time.time()
            if boss and os.getppid() != boss:              # 화면(로컬 서버)이 켠 것인데 그 서버가 사라졌다: 혼자 남아 돌지 않는다
                raise KeyboardInterrupt
            while queue:
                p, line = queue.popleft()
                if p in alog:                              # 앱 로그: 사건으로 묶어 오류와 경고의 자리를 찾는다
                    take(aread[p].feed(line, now), p, now)
                    hit = ares.feed(line, p, applog_scope(cfg, cmds[p]['system'] if p in cmds else getattr(args, 'system', None)), lambda: now)
                    if hit:
                        rrecent.append((now, hit))
                        heard(p, *([hit['r']['sys']] if hit['r'] else [c['sys'] for c in hit['cands'] or ()]))
                    continue
                if p in vfiles:                            # 값만 읽는 기록: 건수와 추이에는 더하지 않는다
                    rec = stamp(parse_log_record(line, None, values=True, results=results), p)
                    if rec is not None:
                        vrecent.append((now, event(rec)))
                    continue
                rec = stamp(parse_log_record(line, custom, values=own_values, results=results), p)
                if rec is None:
                    skipped += 1
                else:
                    recent.append((now, event(rec)))
                    e = recent[-1][1]
                    heard(p, *([e['r']['sys']] if e['r'] else [c['sys'] for c in e['cands'] or ()]))
                    trend_add(live, recent[-1][1], args.abnormal, now)
                    dirty = True
            if dirty and now - saved >= 30:                # 추이는 30초에 한 번만 고쳐 쓴다
                keep_trend({live_fp: live})
                saved, dirty = now, False
            over = done.is_set() and not queue
            for p in alog:                                 # 다음 첫 줄이 오지 않아도, 잠깐 조용했으면 그 사건은 끝난 것이다
                take(aread[p].flush(None if over else now - 1.0), p, now)
            for box in (recent, vrecent, arecent, rrecent):
                while box and box[0][0] < now - args.window:
                    box.popleft()
            if alog:
                adoc = applog_doc(True)
            vdoc = None
            if count_srcs:
                doc = runtime_summary(len(table), settle([e for _, e in recent]), source, f'최근 {args.window}초', args.abnormal)
                open_note(doc, [e for _, e in recent], (now - args.window, now))
                if cmds:
                    doc['live'] = live_note(True)          # 명령마다 지금 받고 있는지. 화면이 요약에 보여 준다
                write_atomic(rpath, json.dumps(doc, ensure_ascii=False, indent=1))
                vdoc = write_values([e for _, e in (vrecent if vfiles else recent)])
            if over:
                if doc is not None:
                    report(doc, skipped)
                if vdoc is not None:
                    print(report_values(vdoc))
                if adoc is not None:
                    print('\n'.join(applog_report(adoc)))
                if count_srcs:
                    print('\n'.join(keep_trend({live_fp: live})))
                return
            time.sleep(args.every)
    except KeyboardInterrupt:
        stop_commands()
        if dirty:
            keep_trend({live_fp: live})
        if cmds and doc is not None:                       # 꺼졌다고 적어 둔다: 화면이 멈춘 실측을 살아 있는 것으로 보이지 않게
            doc['live'] = live_note(False)
            write_atomic(rpath, json.dumps(doc, ensure_ascii=False, indent=1))
        if cmds and adoc is not None:
            applog_doc(False)
        say('\n끝냈습니다. 마지막으로 적은 내용은 남아 있습니다 (지우려면 ingest --clear).')
    finally:
        stop_commands()


# ───────────────────────────── 오류 기록 · 보고서 · 자가 점검 ─────────────────────────────
# 다른 컴퓨터에서 문제가 났을 때 무엇을 알려야 하는지 정해 둔다.
#   doctor   환경을 확인하고 저장소에 든 시험용 프로젝트로 시험을 돌린다. 분석 대상을 읽지 않으므로 결과를 그대로 알려도 된다.
#   오류 기록  예상하지 못한 오류는 작업 공간의 atlas-errors.jsonl 에 남는다(명령, 로컬 서버, 화면).
#   report   환경, 지도의 크기(개수만), 최근 오류를 한 글로 만든다. 분석 대상의 이름·경로·주소·문구는 가린다.
REPO = os.path.dirname(HERE)
ERRLOG, REPORT, DOCTOR = 'atlas-errors.jsonl', 'atlas-report.txt', 'atlas-doctor.txt'
MASK = '‹가림›'
CHROME_PATHS = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium',
                '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser']


def tidy(text):
    """글에서 저장소 위치와 사용자 폴더를 뗀다(경로에 사용자 이름이 들어 있다)."""
    return str(text).replace(REPO, '<도구>').replace(os.path.expanduser('~'), '~')


def tool_version():
    """이 도구의 버전: git 커밋(내려받은 폴더가 git 저장소일 때)과 고친 흔적."""
    try:
        head = subprocess.run(['git', '-C', REPO, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=5).stdout.strip()
        dirty = subprocess.run(['git', '-C', REPO, 'status', '--porcelain', '--untracked-files=no'], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head, dirty = '', ''
    return (head or 'git 정보 없음') + (' + 고친 파일 있음' if dirty else '')


def environment():
    """환경 정보. 보고서에 그대로 들어가므로 이름이나 경로는 넣지 않는다."""
    import platform
    import shutil
    from importlib import metadata

    def dist(name):
        try:
            return metadata.version(name)
        except Exception:
            return None

    def first_line(cmd):
        try:
            return (subprocess.run(cmd, capture_output=True, text=True, timeout=8).stdout.strip().splitlines() or [None])[0]
        except (OSError, subprocess.SubprocessError):
            return None
    chrome = next((p for p in CHROME_PATHS if os.path.exists(p)), None)
    return dict(tool=tool_version(), os=f'{platform.system()} {platform.mac_ver()[0] or platform.release()} · {platform.machine()}',
                python=platform.python_version(), venv=sys.prefix != getattr(sys, 'base_prefix', sys.prefix),
                parsers={n: dist(n) for n in ('tree-sitter', 'tree-sitter-java', 'tree-sitter-python', 'tree-sitter-go')}, anthropic=dist('anthropic'),
                node=first_line(['node', '--version']) if shutil.which('node') else None, chrome=os.path.basename(chrome) if chrome else None)


def env_lines(env):
    have = lambda v: v or '없음'
    parsers = ', '.join(f'{k} {v}' for k, v in env['parsers'].items() if v)
    return [f"도구 버전  {env['tool']}", f"운영체제   {env['os']}", f"파이썬     {env['python']}" + (' (가상 환경)' if env['venv'] else ''),
            f"정식 파서  {parsers or '없음 (내장 파서로 읽는다. Go 서버는 정식 파서가 있어야 읽는다)'}",
            f"AI 패키지  anthropic {have(env['anthropic'])}", f"Node       {have(env['node'])}", f"Chrome     {have(env['chrome'])}"]


def log_error(folder, kind, where, exc=None, **extra):
    """예상하지 못한 오류를 작업 공간의 atlas-errors.jsonl 에 한 줄로 남긴다: 언제, 무엇을 하다가, 도구의 어느 줄에서.
    오류 문구에는 분석 대상의 이름이 섞일 수 있다. 이 파일은 작업 공간에만 두고(git 에 넣지 않는다), 알릴 때는 report 가 가려서 내보낸다."""
    import platform
    import traceback
    rec = dict(at=datetime.datetime.now().isoformat(timespec='seconds'), kind=kind, where=str(where)[:80], tool=tool_version(), python=platform.python_version())
    if exc is not None:
        frames = [[os.path.relpath(f.filename, REPO) if f.filename.startswith(REPO + os.sep) else '(파이썬) ' + os.path.basename(f.filename), f.lineno, f.name]
                  for f in traceback.extract_tb(exc.__traceback__)]
        rec.update(type=type(exc).__name__, message=str(exc)[:600], frames=frames[-14:])
    rec.update(extra)
    path = os.path.join(folder, ERRLOG)
    try:
        old = open(path, encoding='utf-8').read().splitlines()[-199:] if os.path.exists(path) else []
        write_atomic(path, '\n'.join(old + [json.dumps(rec, ensure_ascii=False)]) + '\n')
    except OSError:
        return None
    return path


def known_names(cfg, out_dir):
    """보고서에서 가려야 할 것: 분석 대상에서 온 이름 전부(시스템, 소스, 주소, 유닛, 모듈, 파일, 메서드, 경로, 코드 속 문자열)."""
    names = set()

    def add(*values):
        for v in values:
            if isinstance(v, str) and len(v.strip()) >= 3:
                names.add(v.strip())

    def parts(path):
        add(path, *re.split(r'[\\/]+', path or ''))
    add(cfg.get('name'), *cfg.get('api_hosts', []))
    for s in cfg.get('sources', []):
        add(s.get('name'), s.get('git'), s.get('url'), s.get('branch'))
        parts(os.path.expanduser(s.get('path') or ''))
    for s in cfg.get('systems', []) + cfg.get('external', []) + cfg.get('infra', []):
        add(*(s.get(k) for k in ('id', 'name', 'ns', 'product', 'note')))
        for h in list(s.get('hosts') or []) + list(s.get('host_info') or {}):
            add(h, h.split(':')[0])
        add(*(i.get('note') for i in (s.get('host_info') or {}).values() if isinstance(i, dict)))
        for k in ('roots', 'tests', 'path', 'prefix', 'paths'):
            for v in s.get(k) or []:
                parts(v)
    dpath = os.path.join(out_dir, 'atlas-data.json')
    try:
        records = json.load(open(dpath, encoding='utf-8')) if os.path.exists(dpath) else []
    except (OSError, ValueError):
        records = []
    for r in records:
        if r.get('rt') == 'meta':
            for x in (r.get('offmap') or []) + (r.get('hosts_seen') or []):
                add(x.get('host'), *(x.get('paths') or []))
        elif r.get('rt') == 'unit':
            add(r.get('id'), r.get('name'), r.get('mod'), *(r.get('mod') or '').split(' / '), *(r.get('nested') or []), *(r.get('lit') or []), *(r.get('conf') or []))
            if r.get('file'):
                parts(r['file'])
                add(os.path.splitext(os.path.basename(r['file']))[0])
            for m in r.get('m') or []:
                add(m.get('n'), *(m.get('lit') or []))
                if m.get('route'):
                    parts(str(m['route']).split(' ')[-1])
    return sorted(names, key=len, reverse=True)


def redact(text, names):
    """밖에서 온 글(오류 문구, 화면의 오류 내역)에서 분석 대상의 것일 수 있는 부분을 가린다.
    주소, 따옴표 안의 값, 경로를 먼저 가리고(확장자는 남긴다), 그다음 아는 이름을 가린다. 넉넉하게 가리는 쪽으로 틀린다."""
    text = re.sub(r'https?://[^\s\'")]+', MASK, tidy(text))
    text = re.sub(r"'[^'\n]*'|\"[^\"\n]*\"|`[^`\n]*`", MASK, text)

    def path(m):
        ext = os.path.splitext(m.group(0))[1]
        return MASK + (ext if re.fullmatch(r'\.[A-Za-z0-9]{1,6}', ext or '') else '')
    text = re.sub(r'(?:[~.]|<도구>)?(?:/[^\s/:,;()\[\]{}<>‹›]+)+/?', path, text)
    for n in names:
        if n in text:
            text = text.replace(n, MASK)
    return re.sub(r'(?:' + MASK + r'[\s,·]*){2,}', MASK + ' ', text).strip()


def cmd_report(cfg, args):
    """알릴 때 붙여 넣을 보고서를 만든다. 환경, 지도의 크기(개수만), 최근 오류를 적고, 분석 대상의 이름·경로·주소·문구는 가린다."""
    folder, out_dir = cfg['_dir'], os.path.normpath(os.path.join(cfg['_dir'], cfg.get('out', '.')))
    names = known_names(cfg, out_dir)

    def read(name, default=None):
        try:
            return json.load(open(os.path.join(out_dir, name), encoding='utf-8'))
        except (OSError, ValueError):
            return default
    L = ['CodeAtlas 보고서 (분석 대상의 이름 · 경로 · 주소는 가렸습니다)', f"만든 때    {datetime.datetime.now().isoformat(timespec='seconds')}", *env_lines(environment()), '', '지도 (개수만)']
    man = read('atlas-manifest.json')
    if isinstance(man, dict) and isinstance(man.get('summary'), dict):
        s = man['summary']
        num = lambda k: s.get(k) if isinstance(s.get(k), (int, float)) else len(s.get(k) or [])
        L.append(f"  유닛 {num('units')} · 메서드 {num('members')} · 연결 {num('edges')} · 제공 API {num('routes')} (부르는 곳 없음 {num('open_routes')}) · 호출 후보 {num('http_candidates')}"
                 f" · 정하지 못한 호출 {num('pending')} · 지도 밖 주소 {num('offmap')}")
        L.append(f"  읽지 못한 꼴 {num('unread')}가지 · 스스로 읽은 꼴 {num('auto')}가지 · 건너뛴 묶음 {len(man.get('skipped') or [])} · 소스 {len(cfg.get('sources', []))}"
                 f" · 레거시 {len(cfg.get('external', []))} · 서버 구성 {len(cfg.get('infra', []))}")
        for i, d in enumerate((s.get('diag') or {}).get('systems') or [], 1):
            g = lambda k: d.get(k, 0) if isinstance(d.get(k, 0), (int, float)) else 0
            L.append(f"  시스템 {i} ({re.sub(r'[^a-z0-9+#]', '', str(d.get('lang') or '?').lower()) or '?'}): 유닛 {g('units')} · 제공 API {g('routes')} (부르는 곳 없음 {g('open')}) · 호출 {g('calls')}"
                     f" → 이어짐 {g('linked')} · 못 정함 {g('pending')} · 레거시 {g('external')} · 못 이음 {g('unmatched')} · 적힌 주소 {g('hosts')}")
    else:
        L.append('  아직 분석 결과가 없습니다 (sync 전이거나 실패).')
    rt = read('atlas-runtime.json')
    if isinstance(rt, dict):
        L += ['', '실측 (개수만)', f"  요청 {rt.get('total', 0)} · API 에 맞은 것 {rt.get('matched', 0)} · 맞지 않은 경로 {len(rt.get('unmatched') or [])}가지 · 부르는 쪽 {len(rt.get('callers') or {})}"
              f" · 인스턴스 {len(rt.get('instances') or {})} · 뺀 주소 {len(rt.get('off_hosts') or [])} · 동작 순서 {len(rt.get('steps') or [])}단계"]
    tr = read(TREND_FILE)
    if isinstance(tr, dict):
        L += ['', '추이 (개수만)', f"  쌓은 기록 {tr.get('sources', 0)} · 시간별 묶음 {len((tr.get('hours') or {}).get('all') or [])} · 일별 묶음 {len((tr.get('days') or {}).get('all') or [])}"
              f" · 오류가 난 API {len(tr.get('routes') or [])} · 견준 것 {len(tr.get('changes') or [])} · 시각 없는 요청 {tr.get('undated', 0)}"]
    ch = read(CHANGES_FILE)
    if isinstance(ch, dict):
        srcs = [v for v in (ch.get('sources') or {}).values() if isinstance(v, dict)]
        L += ['', '최근 변경 (개수만)', f"  커밋 {len(ch.get('commits') or [])} · 커밋이 건드린 지도 안 파일 {sum(len(v) for v in (ch.get('files') or {}).values() if isinstance(v, dict))}"
              f" · git 저장소인 소스 {sum(1 for v in srcs if v.get('git'))}/{len(srcs)}"]
    if isinstance(rt, dict) and rt.get('aggregated'):
        L.append('  실측에 건수로 받은 기록(집계본)이 들어 있음')
    try:
        ai = load_ai().public(load_ai().load(folder))
        L += ['', f"AI 연결    {ai.get('provider') or '정하지 않음'} · {'켜짐' if ai.get('on') else '꺼짐'}"]
    except Exception:
        pass
    path = os.path.join(folder, ERRLOG)
    errs = []
    for line in open(path, encoding='utf-8').read().splitlines() if os.path.exists(path) else []:
        try:
            errs.append(json.loads(line))
        except ValueError:
            pass
    shown = errs[-max(1, args.last):]
    L += ['', f'최근 오류 {len(shown)}건 (기록된 것 {len(errs)}건)' if errs else '최근 오류 없음 (기록된 것이 없습니다)']
    kinds = dict(cli='명령', server='로컬 서버', viewer='화면')
    for e in shown:
        where = e.get('where', '') if e.get('kind') != 'viewer' else redact(e.get('where', ''), names)
        L.append(f"  [{e.get('at', '')}] {kinds.get(e.get('kind'), '기타')} · {where} · {re.sub(r'[^A-Za-z0-9_.]', '', str(e.get('type') or ''))} · 도구 {e.get('tool', '')} · 파이썬 {e.get('python', '')}")
        if e.get('message'):
            L.append('    문구  ' + redact(e['message'], names)[:400])
        for f in e.get('frames') or []:
            if isinstance(f, list) and len(f) == 3:
                L.append(f'    위치  {f[0]}:{f[1]} {f[2]}')
        for row in str(e.get('stack') or '').splitlines()[:10]:
            L.append('    위치  ' + redact(row.strip(), names)[:200])
    text = '\n'.join(L) + '\n'
    write_atomic(os.path.join(folder, REPORT), text)
    print(text, end='')
    print(f'\n위 글을 알릴 때 그대로 붙여 넣으면 됩니다. 붙이기 전에 한 번 읽어 보세요: 가리지 못한 이름이 보이면 지우고 보내세요.\n같은 글이 {os.path.join(folder, REPORT)} 에 있습니다.', file=sys.stderr)


def cmd_doctor(args):
    """자가 점검. 환경을 확인하고, 저장소에 든 시험용 프로젝트로 시험을 돌려 결과를 파일 하나(atlas-doctor.txt)로 남긴다.
    분석 대상(작업 공간)은 읽지 않으므로 결과를 그대로 알려도 된다."""
    import shutil
    import tempfile
    env = environment()
    L = ['CodeAtlas 자가 점검 (시험용 프로젝트만 씁니다. 그대로 붙여 넣어도 됩니다)', f"만든 때    {datetime.datetime.now().isoformat(timespec='seconds')}", *env_lines(env), '']
    print('\n'.join(L), flush=True)
    py, me, fx = sys.executable, os.path.abspath(__file__), os.path.join(REPO, 'fixtures', 'shop')
    no_tests = None if os.path.isdir(os.path.join(REPO, 'tests')) and os.path.isdir(fx) else 'tests · fixtures 폴더가 없습니다'
    plan = [] if args.env else [
        ('연결 시험', [py, 'tests/link_check.py'], no_tests),
        ('연결 정확도 시험', [py, 'tests/calls_check.py'], no_tests),
        ('서비스 묶음 · 결과 코드 시험', [py, 'tests/services_check.py'], no_tests),
        ('화면 연결 · 가리기 시험', [py, 'tests/screens_check.py'], no_tests),
        ('로컬 서버 시험', [py, 'tests/server_check.py'], no_tests),
        ('반출 검사 시험', [py, 'tests/leak_check_test.py'], no_tests or (None if shutil.which('git') else 'git 이 없습니다')),
        ('화면 시험 (가짜 DOM)', 'smoke', no_tests or (None if env['node'] else 'Node 가 없습니다')),
        ('화면 시험 (실제 Chrome)', 'ui', no_tests or ('--quick 으로 건너뜀' if args.quick else None if env['node'] and env['chrome'] else 'Node 나 Chrome 이 없습니다')),
        ('서비스 상태 화면 시험 (실제 Chrome)', ['node', 'tests/services-ui.js'], no_tests or ('--quick 으로 건너뜀' if args.quick else None if env['node'] and env['chrome'] else 'Node 나 Chrome 이 없습니다'))]
    fails = 0

    def note(line):
        L.append(line)
        print(line, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        for title, cmd, skip in plan:
            if skip:
                note(f'건너뜀  {title}  ({skip})')
                continue
            print(f'  … {title} 돌리는 중', flush=True)
            t0 = time.time()
            try:
                if cmd == 'smoke':
                    ws = os.path.join(tmp, 'smoke')
                    os.makedirs(ws)
                    for step in (['init', 'doctor'], ['add', fx], ['sync', '--no-fetch'], ['ingest', os.path.join(fx, 'logs', 'capture-mobile.har'), '--from', 'mobile'], None):
                        r = subprocess.run([py, me, '--config', os.path.join(ws, 'atlas.config.json'), *step] if step else ['node', 'tests/viewer-smoke.js', 'code-atlas.html', ws],
                                           capture_output=True, text=True, timeout=300, cwd=REPO)
                        if r.returncode:
                            break
                else:
                    r = subprocess.run(['node', 'tests/ui-check.js', os.path.join(tmp, 'shots')] if cmd == 'ui' else cmd, capture_output=True, text=True, timeout=600, cwd=REPO)
                out, rc = (r.stdout or '') + (r.stderr or ''), r.returncode
            except subprocess.TimeoutExpired:
                out, rc = '시간 초과', 1
            except OSError as e:
                out, rc = f'{type(e).__name__}: {e}', 1
            rows = out.splitlines()
            ok, bad = sum(1 for x in rows if x.startswith('  통과')), [x for x in rows if x.startswith('  실패')]
            note(f"{'통과' if rc == 0 else '실패'}    {title}  (" + (f'확인 {ok + len(bad)}개 · 실패 {len(bad)}개 · ' if ok or bad else '') + f'{time.time() - t0:.0f}초)')
            if rc:
                fails += 1
                for x in (bad[:20] or []) + [x for x in rows[-12:] if x.strip() and x not in bad]:
                    note('        ' + tidy(x.strip())[:500])
    if plan:
        note('')
        note('결과: ' + ('모두 통과' if not fails else f'{fails}가지 실패. 위 내용을 그대로 알려 주세요.'))
    path = os.path.join(REPO, DOCTOR)
    try:
        write_atomic(path, '\n'.join(L) + '\n')
        print(f'\n같은 글을 {path} 에 남겼습니다. 문제가 있으면 이 파일의 내용을 그대로 붙여 넣으면 됩니다.', file=sys.stderr)
    except OSError:
        pass
    if fails:
        raise SystemExit(1)


# ── 편집기로 열기 ──────────────────────────────────────────────────────────
# 지도의 유닛을 그 파일 종류에 맞는 편집기로, 되면 그 줄에서 연다. 어느 편집기를 쓸지는 이 컴퓨터에 깔린 것을 보고 정하고(설정은 없다),
# 아는 편집기가 하나도 없으면 OS 의 기본 편집기로 파일만 연다.
EDITOR_ARGS = dict(code=lambda f, n: ['-g', f'{f}:{n}'], jb=lambda f, n: ['--line', str(n), f], xed=lambda f, n: ['-l', str(n), f], colon=lambda f, n: [f'{f}:{n}'])
EDITORS = dict(     # 키: (보여 줄 이름, 줄 번호를 넘기는 꼴, PATH 에서 찾을 명령, macOS 앱 이름, 앱 안의 실행 파일)
    vscode=('VS Code', 'code', ('code', 'code-insiders', 'codium'), ('Visual Studio Code*.app', 'VSCodium*.app'), tuple('Contents/Resources/app/bin/' + c for c in ('code', 'code-insiders', 'codium'))),
    cursor=('Cursor', 'code', ('cursor',), ('Cursor.app',), ('Contents/Resources/app/bin/cursor', 'Contents/Resources/app/bin/code')),
    windsurf=('Windsurf', 'code', ('windsurf',), ('Windsurf*.app',), ('Contents/Resources/app/bin/windsurf',)),
    zed=('Zed', 'colon', ('zed',), ('Zed*.app',), ('Contents/MacOS/cli',)),
    sublime=('Sublime Text', 'colon', ('subl',), ('Sublime Text*.app',), ('Contents/SharedSupport/bin/subl',)),
    xcode=('Xcode', 'xed', (), ('Xcode*.app',), ('Contents/Developer/usr/bin/xed',)),       # PATH 의 xed 는 Xcode 없이도 있어서 믿지 않는다
    **{k: (name, 'jb', (k,), (name + '*.app',), ('Contents/MacOS/' + k,)) for k, name in dict(
        idea='IntelliJ IDEA', studio='Android Studio', pycharm='PyCharm', webstorm='WebStorm', goland='GoLand', phpstorm='PhpStorm', rubymine='RubyMine', clion='CLion', rider='Rider').items()})
EDITOR_FOR = (      # 파일 종류마다 먼저 찾을 편집기. 없으면 EDITOR_ANY 를 차례로 찾는다
    (('.swift', '.m', '.mm', '.xib', '.storyboard'), ('xcode',)),
    (('.java', '.kt', '.kts', '.scala', '.groovy', '.gradle'), ('idea',)),
    (('.dart',), ('studio',)),
    (('.py',), ('pycharm',)), (('.go',), ('goland',)), (('.php',), ('phpstorm',)), (('.rb',), ('rubymine',)), (('.cs',), ('rider',)),
    (('.c', '.cc', '.cpp', '.h', '.hpp'), ('clion',)),
    (('.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.vue', '.svelte'), ('vscode', 'cursor', 'windsurf', 'webstorm')))
EDITOR_ANDROID = ('.java', '.kt', '.kts', '.gradle', '.xml')      # Android 프로젝트 안에 있으면 Android Studio 를 먼저 찾는다
EDITOR_ANY = ('vscode', 'cursor', 'windsurf', 'zed', 'sublime', 'idea', 'webstorm', 'pycharm', 'studio', 'goland', 'phpstorm', 'rubymine', 'clion', 'rider', 'xcode')


def editor_find(key):
    """이 컴퓨터에서 그 편집기를 부를 실행 파일. 깔려 있지 않으면 None."""
    import shutil
    _, _, cmds, apps, bins = EDITORS[key]
    for c in cmds:
        hit = shutil.which(c)
        if hit:
            return hit
    if sys.platform == 'darwin':              # 명령을 PATH 에 걸어 두지 않은 앱: 앱 꾸러미 안의 실행 파일을 바로 부른다
        for top in ('/Applications', os.path.expanduser('~/Applications')):
            for app in sorted((a for pat in apps for a in glob.glob(os.path.join(top, pat))), reverse=True):
                for b in bins:
                    exe = os.path.join(app, b)
                    if os.path.isfile(exe) and os.access(exe, os.X_OK):
                        return exe
    return None


def editor_order(path, root):
    """이 파일에 권할 편집기의 차례. 파일 종류에 맞는 것이 앞에 오고, 그 뒤로 아무 코드나 여는 편집기가 온다."""
    ext = os.path.splitext(path)[1].lower()
    first = next((keys for exts, keys in EDITOR_FOR if ext in exts), ())
    if ext in EDITOR_ANDROID:
        cur, root = os.path.dirname(os.path.abspath(path)), os.path.abspath(root)
        while len(cur) >= len(root) and cur != os.path.dirname(cur):
            if os.path.exists(os.path.join(cur, 'AndroidManifest.xml')) or os.path.exists(os.path.join(cur, 'src', 'main', 'AndroidManifest.xml')):
                first = ('studio', 'idea')
                break
            cur = os.path.dirname(cur)
    return list(dict.fromkeys(first + EDITOR_ANY))


PROJECT_TOP = ('.idea', '.vscode', 'settings.gradle', 'settings.gradle.kts', '*.sln', '*.xcworkspace', '*.xcodeproj')        # 프로젝트의 맨 위에만 있는 것
PROJECT_ANY = ('pom.xml', 'build.gradle', 'build.gradle.kts', 'package.json', 'pyproject.toml', 'setup.py', 'go.mod', 'Cargo.toml', 'composer.json', 'Gemfile', 'pubspec.yaml', 'Package.swift', '*.csproj')   # 모듈마다 있을 수 있는 것


def editor_project(path, root, xcode=False):
    """이 파일이 속한 프로젝트. 파일에서 저장소 폴더까지 올라가며 프로젝트 표시가 있는 가장 가까운 폴더를 찾는다.

    파일만 넘기면 편집기가 프로젝트 없이 그 파일 하나만 열기 때문에(임시 프로젝트를 만드는 편집기도 있다) 프로젝트를 함께 넘긴다.
    Xcode 가 여는 것은 폴더가 아니라 .xcworkspace · .xcodeproj 이고, 둘 다 없으면 Package.swift 가 있는 폴더다. 못 찾으면 None."""
    root, dirs = os.path.abspath(root), [os.path.dirname(os.path.abspath(path))]
    while dirs[-1] != root and len(dirs[-1]) > len(root) and os.path.dirname(dirs[-1]) != dirs[-1]:
        dirs.append(os.path.dirname(dirs[-1]))
    has = lambda d, pats: next((hit for pat in pats for hit in sorted(glob.glob(os.path.join(glob.escape(d), pat)))), None)
    if xcode:
        return next((hit for hit in (has(d, ('*.xcworkspace', '*.xcodeproj')) or (d if os.path.exists(os.path.join(d, 'Package.swift')) else None) for d in dirs) if hit), None)
    return next((d for pats in (PROJECT_TOP, PROJECT_ANY) for d in dirs if has(d, pats)), root)


def editor_command(path, line=0, root=None, find=None):
    """이 파일을 열 방법: dict(editor=보여 줄 이름, cmds=차례로 실행할 명령들, line=그 줄까지 가는지, project=함께 여는 프로젝트, env=더할 환경 변수).

    프로젝트를 함께 넘겨서, 그 프로젝트가 열려 있으면 그 창에서 열리고 아니면 프로젝트부터 열린다.
    아는 편집기를 찾지 못하면 OS 의 기본 편집기를 쓴다. 이때 파일을 '실행'하는 연결(스크립트를 돌리는 프로그램 등)을 타지 않도록
    편집으로만 열고, 프로젝트와 줄 번호는 넘기지 못한다. Windows 는 명령이 아니라 os.startfile 로 열어서 cmds 가 None 이다."""
    root = root or os.path.dirname(path)
    for key in editor_order(path, root):
        exe = (find or editor_find)(key)
        if exe:
            name, how = EDITORS[key][:2]
            proj, last = editor_project(path, root, how == 'xed'), EDITOR_ARGS[how](path, line) if line > 0 else [path]
            cmds = [[exe] + last] if not proj else [[exe, proj], [exe] + last] if how == 'xed' else [[exe, proj] + last]      # Xcode 는 프로젝트를 먼저 열고, 이어서 그 안의 파일을 연다
            env = dict(DEVELOPER_DIR=os.path.dirname(os.path.dirname(os.path.dirname(exe)))) if how == 'xed' else {}      # xcode-select 가 다른 곳을 가리켜도 이 Xcode 로 연다
            return dict(editor=name, cmds=cmds, line=line > 0, project=proj or '', env=env)
    cmds = [['open', '-t', path]] if sys.platform == 'darwin' else None if os.name == 'nt' else [['xdg-open', path]]
    return dict(editor='기본 편집기', cmds=cmds, line=False, project='', env={})


def editor_launch(how, path):
    """편집기를 띄운다. 띄우는 명령이 곧바로 실패로 끝나면 그 사실을 알린다(오래 떠 있는 것은 편집기 자신이라 기다리지 않는다)."""
    if how['cmds'] is None:
        try:
            os.startfile(path, 'edit')
        except OSError:
            subprocess.Popen(['notepad', path])
        return
    for i, argv in enumerate(how['cmds']):
        try:
            p = subprocess.Popen(argv, env=dict(os.environ, **how['env']), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=os.name != 'nt')
        except OSError as e:
            raise SystemExit(f'{how["editor"]} 을(를) 띄우지 못했습니다: {e.strerror or e}')
        try:
            if p.wait(timeout=1.5 if i == len(how['cmds']) - 1 else 15):      # 앞 명령(프로젝트 열기)은 끝나야 다음으로 간다
                raise SystemExit(f'{how["editor"]} 이(가) 파일을 열지 못했습니다(종료 코드 {p.returncode}).')
        except subprocess.TimeoutExpired:
            pass


def make_server(cfg, port=0):
    """작업 공간의 지도를 보여 줄 로컬 서버. 이 컴퓨터(127.0.0.1)에서만 열리고, 데이터 파일은 작업 공간에서 바로 읽어 sync 결과가 곧장 보인다.

    /api/… 는 화면의 설정 패널이 쓰는 주소다(폴더 추가, 레거시 등록, 서버 구성, 주소 묶기, 부르는 서버 지정, 배치 저장, 다시 분석, AI 연결).
    다른 웹 페이지가 이 주소를 몰래 부르지 못하게, 서버를 띄울 때 만든 토큰을 요청마다 확인하고 Host 가 이 컴퓨터인지도 본다.
    토큰은 /api/state 로만 내주는데, 다른 출처의 페이지는 그 응답을 읽을 수 없다."""
    import http.server
    import secrets
    import threading
    site, live, cfg_path = os.path.join(cfg['_dir'], 'site'), os.path.join(cfg['_dir'], cfg.get('out', '.')), cfg['_path']
    token, lock = secrets.token_urlsafe(18), threading.Lock()
    job = dict(running=False, kind='', log=[], rc=None)
    AI, ai_gate = load_ai(), threading.BoundedSemaphore(3)      # AI 요청은 한꺼번에 셋까지만: 화면이 잘못 돌아도 호출이 쏟아지지 않게

    def run_job(kind, argv, after=None):
        with lock:
            if job['running']:
                if after:
                    after()
                raise SystemExit('이미 실행 중인 작업이 있습니다.')
            job.update(running=True, kind=kind, log=[], rc=None)

        def work():
            try:
                p = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--config', cfg_path, *argv], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in p.stdout:
                    job['log'].append(line.rstrip())
                    del job['log'][:-200]
                job['rc'] = p.wait()
            except Exception as e:           # 실행 자체가 안 된 경우도 화면에 보이게 남긴다
                job['log'].append(str(e))
                job['rc'] = 1
            if after:                        # 올려 받은 기록은 읽고 나면 지운다
                try:
                    after()
                except OSError:
                    pass
            job['running'] = False
        threading.Thread(target=work, daemon=True).start()
        return dict(started=True)

    # 실시간: 설정(runtime.live)에 적어 둔 명령을 돌려 읽는 ingest --live 를 화면에서 켜고 끈다.
    # 화면은 켜고 끌 수만 있다. 명령은 설정 파일에만 적는다(웹 화면이 이 컴퓨터에서 돌릴 명령을 정하게 두지 않는다).
    feed = dict(proc=None, log=[], rc=None)

    def feed_on():
        return feed['proc'] is not None and feed['proc'].poll() is None

    def feed_view(c):
        try:
            rows, why = live_sources(c), ''
        except SystemExit as e:
            rows, why = [], str(e).split('\n')[0]
        return dict(running=feed_on(), rc=feed['rc'], log=feed['log'][-12:], error=why,
                    sources=[dict(name=r['name'], command=r['command'][:300], instance=r['instance'], values=r['values'], applog=r['applog'], system=r['system']) for r in rows])

    def feed_stop():
        p = feed['proc']
        if p is None or p.poll() is not None:
            return
        p.terminate()
        try:
            p.wait(8)
        except subprocess.TimeoutExpired:
            p.kill()

    def feed_start(c):
        with lock:
            if feed_on():
                return
            if job['running']:
                raise SystemExit('다른 작업이 끝난 뒤에 켜 주세요.')
            if not [r for r in live_sources(c) if not r['values']]:
                raise SystemExit('실시간으로 읽을 명령이 없습니다. 설정 파일의 runtime.live 에 적어 주세요.')
            feed.update(log=[], rc=None)
            p = feed['proc'] = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--config', cfg_path, 'ingest', '--live'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                text=True, encoding='utf-8', errors='replace', env=dict(os.environ, ATLAS_LIVE_PARENT=str(os.getpid()), PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8'))

        def work():
            for line in p.stdout:
                if line.strip():
                    feed['log'].append(line.rstrip())
                    del feed['log'][:-200]
            feed['rc'] = p.wait()
        threading.Thread(target=work, daemon=True).start()

    def state():
        c = load_config(cfg_path)
        mpath = os.path.join(live, 'atlas-manifest.json')
        man = json.load(open(mpath, encoding='utf-8')) if os.path.exists(mpath) else {}
        table = language_table(c.get('parser', 'auto'))
        return dict(token=token, name=c.get('name', ''), home=os.path.expanduser('~'),
                    sources=[dict(name=x['name'], path=x.get('path', ''), git=x.get('git', ''), systems=[y['id'] for y in c['systems'] if y['source'] == x['name']]) for x in c['sources']],
                    systems=[dict(id=y['id'], name=y['name'], sub=y.get('sub', ''), lang=y['lang'], source=y['source'], hosts=y.get('hosts', []), prefix=y.get('prefix', []),
                                  host_info=y.get('host_info', {}), skipped=table.get(y['lang'], '').startswith('문법 없음')) for y in c['systems']],
                    external=c.get('external', []), infra=c.get('infra', []), infra_kinds=INFRA_KINDS, link=dict(calls=c['link'].get('calls', {}), never=c['link'].get('never', {}), auto_off=c['link'].get('auto_off', []), ignore_patterns=c['link'].get('ignore_patterns', [])),
                    built_at=man.get('built_at', ''), version=man.get('version', ''), summary=man.get('summary', {}), job=dict(job, log=job['log'][-60:]),
                    findings=[dict(kind=k, id=sid, text=t) for k, sid, t in diag_findings(man.get('summary', {}), {y['id']: y['name'] for y in c['systems']})], reads=READS,
                    custom=[dict(id=r.get('id'), role=r.get('role'), **r.get('made', {})) for r in load_custom(c)['rules']],
                    ai=AI.public(AI.load(cfg['_dir'])), live=feed_view(c))

    def words(v, limit=30):
        """화면에서 온 목록 값: 문자열 목록이나 쉼표로 나눈 문자열을 받아 깨끗한 목록으로."""
        items = v if isinstance(v, list) else re.split(r'[,\n]', str(v or ''))
        return [str(x).strip()[:200] for x in items if str(x).strip()][:limit]

    def host_rows(rows):
        """화면에서 온 인스턴스 줄들 → (주소 목록, 주소별 환경·메모). 붙여 넣은 http:// 와 뒤쪽 경로는 떼고 소문자로 맞춘다."""
        hosts, info = [], {}
        for r in (rows if isinstance(rows, list) else [])[:80]:
            r = r if isinstance(r, dict) else dict(host=r)
            h = re.sub(r'^[a-z][a-z0-9+.-]*://', '', str(r.get('host') or '').strip().lower()).split('/')[0].strip()
            if not h:
                continue
            if not re.match(r'[\w.*:\[\]-]{1,200}$', h):
                raise SystemExit(f'주소로 읽을 수 없습니다: {h[:60]}')
            if h not in hosts:
                hosts.append(h)
            env, note = str(r.get('env') or '').strip()[:20], str(r.get('note') or '').strip()[:120]
            if env or note:
                info[h] = {k: v for k, v in (('env', env), ('note', note)) if v}
        return hosts, info

    def set_hosts(entry, hosts, info=None):
        """항목의 주소를 바꾼다. info 를 안 주면 남은 주소의 환경·메모는 그대로 둔다."""
        keep = entry.get('host_info', {}) if info is None else info
        entry['hosts'], entry['host_info'] = hosts, {h: v for h, v in keep.items() if h in hosts}
        for key in ('hosts', 'host_info'):
            if not entry[key]:
                del entry[key]

    def claim(c, owner, hosts):
        """주소 하나는 한 곳에만 둔다: owner 가 갖게 된 주소를 다른 시스템·레거시·서버 구성 항목에서 뺀다. 옮긴 개수를 돌려준다."""
        want, moved = {norm_host(h) for h in hosts}, 0
        for e in c['systems'] + c.get('external', []) + c.get('infra', []):
            if e is owner or not e.get('hosts'):
                continue
            rest = [h for h in e['hosts'] if norm_host(h) not in want]
            if len(rest) != len(e['hosts']):
                moved += len(e['hosts']) - len(rest)
                set_hosts(e, rest)
        return moved

    def all_ids(c):
        return {y['id'] for y in c['systems']} | {x['id'] for x in c.get('external', [])} | {n['id'] for n in c.get('infra', [])} | {'device', 'cloud'}

    def new_id(c, label, fallback):
        base = re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-') or fallback
        xid, k, taken = base, 2, all_ids(c)
        while xid in taken:
            xid, k = f'{base}-{k}', k + 1
        return xid

    def forget(c, gone, into=None):
        """없어진 id 를 가리키던 곳을 정리한다. into 를 주면 그 id 로 바꿔 건다(합쳐진 경우)."""
        swap = lambda ts: list(dict.fromkeys(t if t not in gone else into for t in ts if t not in gone or into))
        for key in ('calls', 'never'):
            c['link'][key] = {k: v for k, v in ((k, swap(ts)) for k, ts in c['link'].get(key, {}).items() if k not in gone) if v}
            if not c['link'][key]:
                del c['link'][key]
        for n in c.get('infra', []):
            n['to'] = [t for t in swap(n.get('to', [])) if t != n['id']]

    seen_errors = [0]

    def api(name, body):
        c = load_config(cfg_path)
        if name == 'job':
            return dict(job, log=job['log'][-60:])
        if name == 'ls':                      # 폴더 고르기: 이름만 내준다. 파일 내용은 읽지 않는다
            path = os.path.abspath(os.path.expanduser(str(body.get('path') or '~')))
            if body.get('child'):
                path = os.path.join(path, os.path.basename(str(body['child'])))
            if body.get('parent'):
                path = os.path.dirname(path)
            if not os.path.isdir(path):
                raise SystemExit(f'폴더가 아닙니다: {path}')
            try:
                names = sorted(os.listdir(path), key=str.lower)
            except OSError as e:
                raise SystemExit(f'이 폴더를 열 수 없습니다: {e.strerror}')
            names = [n for n in names if not n.startswith('.')]
            out = dict(path=path, parent=os.path.dirname(path) if os.path.dirname(path) != path else '', dirs=[n for n in names if os.path.isdir(os.path.join(path, n))][:600])
            have = {os.path.realpath(x['path']): x['name'] for x in c['sources'] if x.get('path')}         # 이미 추가한 폴더는 표시해 두 번 넣지 않게 한다
            out['added'] = [n for n in out['dirs'] if os.path.realpath(os.path.join(path, n)) in have]
            out['here'] = have.get(os.path.realpath(path), '')
            if body.get('files'):
                out['files'] = [n for n in names if os.path.isfile(os.path.join(path, n))][:600]
            return out
        if name == 'add':                     # 폴더를 소스로 추가. dry_run 이면 무엇을 알아보는지만 돌려준다
            target = os.path.abspath(os.path.expanduser(str(body.get('path') or '')))
            if not os.path.isdir(target):
                raise SystemExit(f'폴더가 아닙니다: {target}')
            same = next((x['name'] for x in c['sources'] if x.get('path') and os.path.realpath(x['path']) == os.path.realpath(target)), None)
            if same:
                raise SystemExit(f'이미 추가된 폴더입니다: {same}. 같은 서버는 한 번만 넣어야 지도에 하나로 나옵니다.')
            base = re.sub(r'[^a-z0-9._-]+', '-', str(body.get('name') or os.path.basename(target)).lower()).strip('-') or 'source'
            sname, k = base, 2
            while any(x['name'] == sname for x in c['sources']):
                sname, k = f'{base}-{k}', k + 1
            table = language_table(c.get('parser', 'auto'))
            systems = adopt_systems(c, sname, detect(target, sname))
            shown = [dict(id=y['id'], name=y['name'], sub=y.get('sub', ''), lang=y['lang'], roots=y['roots'][:4],
                          note='어댑터 없음: 분석에서 빠짐' if y['lang'] not in table else '문법 패키지 없음: 설치 전에는 건너뜀' if table[y['lang']].startswith('문법 없음') else '') for y in systems]
            if not body.get('dry_run'):
                if not systems:
                    raise SystemExit('이 폴더에서 알아볼 수 있는 시스템이 없습니다.')
                c['sources'].append(dict(name=sname, path=target))
                c['systems'] += [y for y in systems if y['lang'] in table]
                save_config(c)
            return dict(source=sname, path=target, systems=shown, added=not body.get('dry_run'))
        if name == 'remove':                  # 소스 빼기: 설정에서만 뺀다. 폴더와 그 안의 파일은 건드리지 않는다
            sname = str(body.get('source') or '')
            gone = {y['id'] for y in c['systems'] if y['source'] == sname}
            if not any(x['name'] == sname for x in c['sources']):
                raise SystemExit(f'없는 소스입니다: {sname}')
            c['sources'] = [x for x in c['sources'] if x['name'] != sname]
            c['systems'] = [y for y in c['systems'] if y['source'] != sname]
            forget(c, gone)
            save_config(c)
            return dict(removed=sorted(gone))
        if name == 'system':                  # 시스템 이름·주소·경로 접두어 고치기
            y = next((y for y in c['systems'] if y['id'] == body.get('id')), None)
            if not y:
                raise SystemExit('없는 시스템입니다.')
            if str(body.get('name') or '').strip():
                y['name'] = str(body['name']).strip()[:80]
            moved = 0
            if 'instances' in body:               # 서버 구성 화면: 주소마다 환경(개발·검증·운영)과 메모를 함께 받는다
                hosts, info = host_rows(body['instances'])
                set_hosts(y, hosts, info)
                moved = claim(c, y, hosts)
            elif 'hosts' in body:
                hosts, _ = host_rows(words(body['hosts']))
                set_hosts(y, hosts)
                moved = claim(c, y, hosts)
            if 'prefix' in body:
                y['prefix'] = words(body['prefix'])
                if not y['prefix']:
                    del y['prefix']
            save_config(c)
            return dict(ok=True, moved=moved)
        if name == 'external':                # 소스 없는 시스템(레거시) 등록·수정·삭제
            ext = c.setdefault('external', [])
            if body.get('remove'):
                c['external'] = [x for x in ext if x['id'] != body['remove']]
                forget(c, {body['remove']})
                save_config(c)
                return dict(ok=True)
            label = str(body.get('name') or '').strip()[:80]
            x = next((x for x in ext if x['id'] == body.get('id')), None)
            hosts, info = host_rows(body['instances']) if 'instances' in body else host_rows(words(body.get('hosts')))
            if 'instances' not in body:
                info = None
            if x and 'paths' not in body and 'clients' not in body:      # 서버 구성 화면에서 이름·주소만 고칠 때: 경로 꼴과 클라이언트 이름은 그대로 둔다
                body = dict(body, paths=x.get('paths', []), clients=x.get('clients', ''))
            paths, clients = words(body.get('paths')), str(body.get('clients') or '').strip()[:200]
            if not label:
                raise SystemExit('이름을 적어 주세요.')
            if not (hosts or paths or clients):
                raise SystemExit('주소, 경로 꼴, 클라이언트 이름 가운데 하나는 적어야 어떤 호출이 이 시스템으로 가는지 알 수 있습니다.')
            if clients:
                try:
                    re.compile(clients)
                except re.error as e:
                    raise SystemExit(f'클라이언트 이름 꼴이 정규식으로 읽히지 않습니다: {e}')
            if not x:
                x = dict(id=new_id(c, label, 'legacy'))
                ext.append(x)
            x.update(name=label, paths=paths, clients=clients)
            set_hosts(x, hosts, info)
            moved = claim(c, x, hosts)
            for key in ('paths', 'clients'):
                if not x[key]:
                    del x[key]
            save_config(c)
            return dict(id=x['id'], moved=moved)
        if name == 'infra':                   # 서버 구성: 웹서버·WAS·게이트웨이 등록·수정·삭제. 코드가 아니라 사람이 아는 것을 적는다
            nodes = c.setdefault('infra', [])
            if body.get('remove'):
                c['infra'] = [n for n in nodes if n['id'] != body['remove']]
                forget(c, {body['remove']})
                save_config(c)
                return dict(ok=True)
            kind, label = body.get('kind'), str(body.get('name') or '').strip()[:80]
            if kind not in INFRA_KINDS:
                raise SystemExit('종류(웹서버, WAS, 게이트웨이)를 골라 주세요.')
            if not label:
                raise SystemExit('이름을 적어 주세요.')
            n = next((n for n in nodes if n['id'] == body.get('id')), None)
            if not n:
                n = dict(id=new_id(c, label, kind))
                nodes.append(n)
            hosts, info = host_rows(body.get('instances'))
            to = [t for t in dict.fromkeys(words(body.get('to'), 60)) if t in all_ids(c) - {n['id'], 'device', 'cloud'}]
            paths = ['/' + '/'.join(norm_path(p)) for p in words(body.get('path'), 6) if norm_path(p)]
            n.update(kind=kind, name=label, product=str(body.get('product') or '').strip()[:60], to=to, path=paths, note=str(body.get('note') or '').strip()[:400])
            set_hosts(n, hosts, info)
            by = {m['id']: m.get('to', []) for m in nodes}

            def loops(cur, trail):
                return cur in trail or any(loops(t, trail | {cur}) for t in by.get(cur, []))
            if loops(n['id'], frozenset()):
                raise SystemExit('뒤에 있는 서버를 따라가면 다시 자기에게 돌아옵니다. 순서를 확인해 주세요.')
            moved = claim(c, n, hosts)
            for key in ('product', 'to', 'path', 'note'):
                if not n[key]:
                    del n[key]
            save_config(c)
            return dict(id=n['id'], moved=moved)
        if name == 'group':                   # 주소(인스턴스) 여러 개를 한 서버로 묶는다. 개발·운영 주소, 여러 대로 나뉜 서버를 지도에서 하나로 보이게 한다
            hosts, info = host_rows(body.get('instances') or [dict(host=h, env=body.get('env')) for h in words(body.get('hosts'), 80)])
            if not hosts:
                raise SystemExit('묶을 주소를 골라 주세요.')
            entries = c['systems'] + c.get('external', []) + c.get('infra', [])
            target = next((e for e in entries if e['id'] == body.get('to')), None)
            if not target:
                label = str(body.get('name') or '').strip()[:80]
                if body.get('to') or not label:
                    raise SystemExit('묶을 서버를 고르거나, 새 서버의 이름을 적어 주세요.')
                target = dict(id=new_id(c, label, 'legacy'), name=label)
                c.setdefault('external', []).append(target)
            had = {x['id'] for x in c.get('external', []) if x is not target and x.get('hosts')}
            moved = claim(c, target, hosts)
            set_hosts(target, list(dict.fromkeys(target.get('hosts', []) + hosts)), dict(target.get('host_info', {}), **info))
            # 주소가 전부 옮겨 가 비게 된 레거시는 합쳐진 것이다: 지우고, 그것을 가리키던 설정은 묶인 서버로 돌린다 (경로 꼴·클라이언트 이름으로 잡는 레거시는 남긴다)
            merged = {x['id'] for x in c.get('external', []) if x['id'] in had and not x.get('hosts') and not x.get('paths') and not x.get('clients')}
            if merged:
                c['external'] = [x for x in c['external'] if x['id'] not in merged]
                forget(c, merged, target['id'])
            save_config(c)
            return dict(id=target['id'], moved=moved, merged=sorted(merged))
        if name == 'link':                    # 애매한 호출을 어느 서버로 볼지(calls), 잇지 않을 서버(never)
            a, b, mode, ids = str(body.get('from') or ''), str(body.get('to') or ''), body.get('mode'), {y['id'] for y in c['systems']} | {x['id'] for x in c.get('external', [])}
            if a not in ids or (mode != 'clear' and b not in ids):
                raise SystemExit('없는 시스템입니다.')
            for key in ('calls', 'never'):
                cur = [t for t in c['link'].setdefault(key, {}).get(a, []) if t != b and mode != 'clear']
                if key == mode:
                    cur.insert(0, b)
                if cur:
                    c['link'][key][a] = cur
                else:
                    c['link'][key].pop(a, None)
            save_config(c)
            return dict(ok=True)
        if name == 'rule':                    # 읽지 못한 꼴을 규칙으로 만들거나, 만든 규칙을 지운다 (작업 공간의 rules/custom.json)
            pack = load_custom(c)
            if body.get('remove'):
                pack['rules'] = [r for r in pack['rules'] if r.get('id') != body['remove']]
                save_custom(c, pack)
                return dict(ok=True)
            sid, kind, pname, role = str(body.get('sys') or ''), body.get('kind'), str(body.get('name') or '')[:120], body.get('role')
            if sid not in {y['id'] for y in c['systems']} or kind not in ('ann', 'call') or role not in ('provide', 'consume') or not re.match(r'[A-Za-z_][\w.]*$', pname):
                raise SystemExit('만들 수 없는 규칙입니다.')
            rule = custom_rule(sid, kind, pname, int(body.get('argi') or 0), role)
            pack['rules'] = [r for r in pack['rules'] if r.get('made') != rule['made']] + [rule]       # 같은 꼴에는 규칙 하나: 다시 고르면 바꾼다
            save_custom(c, pack)
            return dict(id=rule['id'])
        if name == 'auto':                    # 스스로 읽은 꼴을 끄거나(off) 다시 켜고(on), 읽지 못한 꼴을 목록에서 무시(ignore)한다
            pid, act = str(body.get('id') or ''), body.get('act')
            if not re.match(r'[^|]+\|(ann|call)\|[A-Za-z_][\w.]*\|\d+$', pid) or act not in ('off', 'on', 'ignore', 'unignore'):
                raise SystemExit('알 수 없는 요청입니다.')
            key = 'ignore_patterns' if act in ('ignore', 'unignore') else 'auto_off'
            cur = [x for x in c['link'].get(key, []) if x != pid] + ([pid] if act in ('off', 'ignore') else [])
            if cur:
                c['link'][key] = cur
            else:
                c['link'].pop(key, None)
            save_config(c)
            return dict(ok=True)
        if name == 'layout':                  # 화면에서 옮긴 시스템 자리: 작업 공간 메모에 적어 같이 쓰는 사람에게도 같은 배치로 보이게 한다
            npath = os.path.join(live, 'atlas-notes.json')
            notes = json.load(open(npath, encoding='utf-8')) if os.path.exists(npath) else {}
            pos = {str(k)[:120]: [float(v[0]), float(v[1])] for k, v in (body.get('positions') or {}).items() if isinstance(v, list) and len(v) == 2}
            if pos:
                notes['positions'] = pos
            else:
                notes.pop('positions', None)
            write_atomic(npath, json.dumps(notes, ensure_ascii=False, indent=1))
            return dict(saved=len(pos))
        if name == 'ai-config':               # AI 연결 설정. 키는 받아서 작업 공간의 atlas-ai.json 에만 두고, 화면으로 돌려주지 않는다
            return dict(ai=AI.public(AI.update(cfg['_dir'], body)))
        if name in ('ai', 'ai-test'):         # 화면이 만든 글(구조 정보 + 문의)을 정해 둔 곳으로 보내고 답을 돌려준다
            if not ai_gate.acquire(blocking=False):
                raise AI.AIError('rate_limited', 'AI 요청이 이미 여러 개 돌고 있습니다. 끝난 뒤 다시 시도해 주세요.', 429)
            try:
                if name == 'ai-test':
                    out = AI.ask(AI.load(cfg['_dir']), '연결 시험입니다. OK 라고만 답하세요.', 'quick')
                    return dict(ok=True, model=out['model'], reply=out['text'].strip()[:80])
                return AI.ask(AI.load(cfg['_dir']), body.get('prompt'), body.get('tier'))
            finally:
                ai_gate.release()
        if name == 'sync':
            return run_job('sync', ['sync'] + ([] if any(x.get('git') for x in c['sources']) else ['--no-fetch']))
        if name == 'open':                    # 지도의 유닛을 편집기로 연다. 받는 것은 유닛의 이름과 줄 번호뿐이고, 파일은 분석 결과에서 찾는다
            dpath = os.path.join(live, 'atlas-data.json')
            recs = json.load(open(dpath, encoding='utf-8')) if os.path.exists(dpath) else []
            u = next((r for r in recs if r.get('rt') == 'unit' and r.get('id') == str(body.get('id') or '')), None)
            src = next((x for x in c['sources'] if u and x['name'] == u.get('src')), None)
            if not u or not u.get('file') or not src:
                raise SystemExit('소스 파일이 없는 유닛이라 열 수 없습니다.')
            root = os.path.realpath(source_root(c, src))
            # 매퍼 SQL 처럼 유닛과 다른 파일에 있는 것은 분석 결과에 그 파일이 적혀 있을 때만 연다
            other = str(body.get('file') or '')
            sql_files = {x[1] for m in u.get('m', []) for x in m.get('sql', [])}
            path = os.path.realpath(os.path.join(root, other if other and other in sql_files else u['file']))
            if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
                raise SystemExit(f'파일을 찾지 못했습니다: {u["file"]}. 분석한 뒤에 옮기거나 지웠다면 다시 분석해 주세요.')
            line = body.get('line')
            line = line if isinstance(line, int) and not isinstance(line, bool) and 0 < line < 10_000_000 else int(u.get('line') or 0)
            how = editor_command(path, line, root)
            editor_launch(how, path)
            return dict(editor=how['editor'], line=line if how['line'] else 0, file=other if other in sql_files else u['file'], project=os.path.basename(how['project']), copy=bool(src.get('git')))
        if name == 'live':                    # 실시간 켜고 끄기. 받는 것은 켤지 끌지뿐이다
            if body.get('on'):
                feed_start(c)
            else:
                feed_stop()
            return dict(live=feed_view(c))
        if name in ('ingest', 'ingest-file'):      # 접속 로그 · 캡처 읽기. 경로를 받거나(ingest), 화면에서 고른 파일의 내용을 받는다(ingest-file)
            if feed_on():                         # 실시간이 몇 초마다 실측을 고쳐 쓰고 있다. 읽은 기록이 곧바로 덮이지 않게 막는다
                raise SystemExit('실시간이 켜져 있습니다. 실시간을 끈 뒤에 기록을 읽혀 주세요.')
            opts = []
            if str(body.get('from') or '').strip():            # 이 기록을 보낸 시스템
                opts += ['--from', str(body['from']).strip()[:120]]
            if str(body.get('instance') or '').strip():        # 이 기록을 받은 주소(인스턴스)
                opts += ['--instance', str(body['instance']).strip().replace('=', '')[:200]]
            if name == 'ingest':
                path = os.path.abspath(os.path.expanduser(str(body.get('path') or '')))
                if not os.path.isfile(path):
                    raise SystemExit(f'파일이 아닙니다: {path}')
                return run_job('ingest', ['ingest', path] + opts)
            raw = body.get('_raw') or b''
            if not raw:
                raise SystemExit('파일 내용이 비어 있습니다.')
            fname = re.sub(r'[^\w.\- ()가-힣]', '_', os.path.basename(str(body.get('name') or '기록').replace('\\', '/')))[:120] or '기록'
            import shutil
            import tempfile
            os.makedirs(store_dir(cfg), exist_ok=True)
            box = tempfile.mkdtemp(prefix='upload-', dir=store_dir(cfg))      # 캡처에는 헤더와 본문의 값이 들어 있다. 읽는 동안만 두고 곧바로 지운다
            with open(os.path.join(box, fname), 'wb') as fh:
                fh.write(raw)
            return run_job('ingest', ['ingest', os.path.join(box, fname)] + opts, after=lambda: shutil.rmtree(box, ignore_errors=True))
        if name == 'values':                  # 비정상 응답의 요청·응답 값(ingest --values). 정적 파일로 내주지 않고, 토큰을 확인한 이 요청에만 내준다
            try:
                with open(os.path.join(live, VALUES_FILE), encoding='utf-8') as fh:
                    doc = json.load(fh)
                return doc if isinstance(doc, dict) and isinstance(doc.get('routes'), list) else dict(routes=[])
            except (OSError, ValueError):
                return dict(routes=[])
        if name == 'trend-clear':             # 쌓아 둔 추이 지우기. 잘못 읽힌 기록이 섞였을 때 처음부터 다시 쌓는다. 지도에 얹힌 실측은 그대로 둔다
            trend_clear(c)
            return dict(ok=True)
        if name == 'client-error':            # 화면에서 난 오류. 같은 기록에 남겨 report 로 함께 볼 수 있게 한다
            if seen_errors[0] >= 40:              # 같은 오류가 되풀이돼도 기록이 넘치지 않게
                return dict(ok=True, kept=False)
            seen_errors[0] += 1
            text = lambda k, n: str(body.get(k) or '')[:n]
            log_error(cfg['_dir'], 'viewer', text('where', 80), None, type=text('type', 60) or 'Error', message=text('message', 600), stack=text('stack', 3000))
            return dict(ok=True, kept=True)
        raise SystemExit('모르는 요청입니다.')

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=site, **k)

        def translate_path(self, path):
            name = path.split('?')[0].split('#')[0].lstrip('/')
            if name in ('atlas-data.json', 'atlas-manifest.json', 'atlas-notes.json', 'atlas-runtime.json', APPLOG_FILE, TREND_FILE, CHANGES_FILE):
                return os.path.join(live, name)
            return super().translate_path(path)

        def end_headers(self):
            self.send_header('Cache-Control', 'no-store')
            super().end_headers()

        def log_message(self, *a):
            pass

        def reply(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def local(self):
            return (self.headers.get('Host') or '').rsplit(':', 1)[0] in ('127.0.0.1', 'localhost')

        def do_GET(self):
            path = self.path.split('?')[0]
            if not path.startswith('/api/'):
                return super().do_GET()
            if not self.local():
                return self.reply(403, dict(error='이 컴퓨터에서 연 화면만 쓸 수 있습니다.'))
            if path == '/api/state':
                return self.reply(200, state())
            return self.reply(404, dict(error='모르는 요청입니다.'))

        def do_POST(self):
            path = self.path.split('?')[0]
            if not path.startswith('/api/') or not self.local() or not secrets.compare_digest(self.headers.get('X-Atlas-Token') or '', token):
                return self.reply(403, dict(error='허용되지 않은 요청입니다.'))
            try:
                n = int(self.headers.get('Content-Length') or 0)
                if path == '/api/ingest-file':                # 파일 내용은 본문 그대로, 이름과 고른 값은 머리말로 온다(퍼센트 인코딩)
                    if n > UPLOAD_MAX:
                        raise SystemExit(f'파일이 너무 큽니다({n // 1_000_000}MB). {UPLOAD_MAX // 1_000_000}MB 까지 올릴 수 있습니다. 더 크면 터미널의 ingest 명령으로 읽으세요.')
                    head = lambda k: urllib.parse.unquote(self.headers.get(k) or '')
                    body = dict(_raw=self.rfile.read(n) if n > 0 else b'', name=head('X-Atlas-Name'), **{'from': head('X-Atlas-From'), 'instance': head('X-Atlas-Instance')})
                else:
                    body = json.loads(self.rfile.read(n) or b'{}') if 0 < n <= 2_000_000 else {}
                self.reply(200, api(path[5:], body if isinstance(body, dict) else {}))
            except SystemExit as e:
                self.reply(400, dict(error=str(e)))
            except AI.AIError as e:
                self.reply(e.status, dict(error=e.message, code=e.code))
            except Exception as e:                       # 예상하지 못한 오류: 화면에 알리고 기록에 남긴다
                log_error(cfg['_dir'], 'server', path[5:], e)
                self.reply(400, dict(error=f'{type(e).__name__}: {e}', logged=True))

    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)
    httpd.stop_live = feed_stop                     # 서버를 내릴 때 켜 둔 실시간도 함께 끈다
    return httpd, f'http://127.0.0.1:{httpd.server_address[1]}/'


def cmd_open(cfg, args):
    if not os.path.exists(os.path.join(cfg['_dir'], cfg.get('out', '.'), 'atlas-data.json')):
        if cfg['systems']:
            raise SystemExit('아직 분석 결과가 없습니다. 먼저 sync 를 실행하세요.')
        args.no_fetch, args.pull, args.force = True, False, False       # 빈 작업 공간: 빈 지도를 만들어 열고, 폴더 추가는 화면에서 한다
        cmd_sync(cfg, args)
    args.viewer = args.out = None
    cmd_site(cfg, args)
    httpd, url = make_server(cfg, args.port)
    print(f'{url} 에서 보여 주는 중입니다(이 컴퓨터에서만 열립니다). 끝내려면 Ctrl+C.')
    if not args.no_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\n끝냈습니다.')
    finally:
        httpd.stop_live()
        httpd.server_close()


def main():
    use_project_venv()
    ap = argparse.ArgumentParser(description='코드 아틀라스')
    ap.add_argument('--config', help='설정 파일 경로 (기본: 현재 폴더의 atlas.config.json)')
    ap.add_argument('-w', '--workspace', metavar='이름', help='작업 공간 이름. 이 저장소의 workspaces/<이름>/atlas.config.json 을 쓴다')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('init'); p.add_argument('name', nargs='?')
    p = sub.add_parser('add'); p.add_argument('target'); p.add_argument('--name'); p.add_argument('--branch'); p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('sync'); p.add_argument('--no-fetch', action='store_true'); p.add_argument('--pull', action='store_true'); p.add_argument('--force', action='store_true')
    sub.add_parser('status')
    sub.add_parser('diagnose')
    p = sub.add_parser('site'); p.add_argument('viewer', nargs='?'); p.add_argument('out', nargs='?')
    p = sub.add_parser('open'); p.add_argument('--port', type=int, default=0); p.add_argument('--no-browser', action='store_true')
    p = sub.add_parser('ingest'); p.add_argument('logs', nargs='*'); p.add_argument('--follow', action='store_true'); p.add_argument('--window', type=int, default=300)
    p.add_argument('--from', dest='from_'); p.add_argument('--caller', action='append'); p.add_argument('--capture', action='store_true'); p.add_argument('--instance', action='append')
    p.add_argument('--every', type=float, default=3); p.add_argument('--last', type=int); p.add_argument('--abnormal', type=int, default=400); p.add_argument('--regex')
    p.add_argument('--strip-prefix', action='append'); p.add_argument('--label'); p.add_argument('--clear', action='store_true'); p.add_argument('--clear-trend', action='store_true')
    p.add_argument('--watch', action='store_true')
    p.add_argument('--applog', action='store_true', help='접속 로그가 아니라 앱 로그로 읽는다. 오류와 경고가 남은 자리를 스택 추적 · 클래스 이름으로 지도의 유닛에 맞춘다')
    p.add_argument('--system', help='--applog: 그 로그를 남긴 시스템(같은 이름의 클래스가 여러 시스템에 있을 때)')
    p.add_argument('--live', action='store_true', help='설정의 runtime.live 에 적은 명령을 돌려 그 출력을 따라 읽는다. 이름을 주면 그것만')
    p.add_argument('--values', action='store_true', help='비정상 응답의 요청·응답 값을 API 마다 몇 건씩 남긴다(가려서, 이 컴퓨터에만). 주지 않으면 값은 읽지 않는다')
    p.add_argument('--values-from', action='append', metavar='기록', help='값만 읽을 기록(서버가 비정상 응답의 요청·응답을 적어 둔 JSON 로그, HAR). 건수에는 더하지 않는다')
    p = sub.add_parser('doctor'); p.add_argument('--quick', action='store_true'); p.add_argument('--env', action='store_true')
    p = sub.add_parser('report'); p.add_argument('--last', type=int, default=10)
    args = ap.parse_args()
    if args.cmd == 'doctor':                  # 작업 공간 없이 돈다
        return cmd_doctor(args)
    ws_root = os.path.join(os.path.dirname(HERE), 'workspaces')
    have = sorted(d for d in os.listdir(ws_root) if os.path.exists(os.path.join(ws_root, d, 'atlas.config.json'))) if os.path.isdir(ws_root) else []
    if not args.workspace and not args.config and not os.path.exists('atlas.config.json') and args.cmd != 'init' and len(have) == 1:
        args.workspace = have[0]          # 작업 공간이 하나뿐이면 -w 를 생략해도 그것을 쓴다
        print(f'작업 공간 {have[0]} 을(를) 씁니다.', file=sys.stderr)
    if args.workspace and not args.config:
        args.config = os.path.join(os.path.dirname(HERE), 'workspaces', args.workspace, 'atlas.config.json')
    args.config = args.config or 'atlas.config.json'
    if args.cmd == 'init':
        args.name = args.name or args.workspace
        if not args.name:
            raise SystemExit('이름을 주세요: -w <이름> init 또는 init <이름>')
        os.makedirs(os.path.dirname(os.path.abspath(args.config)), exist_ok=True)
        if os.path.exists(args.config):
            raise SystemExit(f'{args.config} 가 이미 있습니다.')
        json.dump(dict(name=args.name, out='.', store='atlas-store', api_hosts=[], sources=[], systems=[], link={}), open(args.config, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print(f'{args.config} 를 만들었습니다. add 로 소스를 추가하세요.')
        return
    if not os.path.exists(args.config):
        if args.workspace and have:       # 이름을 잘못 적은 경우가 대부분이다: 있는 이름을 알려 준다
            raise SystemExit(f"작업 공간 '{args.workspace}' 이(가) 없습니다. 지금 있는 작업 공간: {', '.join(have)}\n"
                             f"  그중 하나를 쓰려면: python3 atlas/atlas.py -w {have[0]} {args.cmd} …\n  새로 만들려면: python3 atlas/atlas.py -w {args.workspace} init")
        raise SystemExit(f'{args.config} 가 없습니다. 먼저 init 을 실행하세요 (예: python3 atlas/atlas.py -w <이름> init).'
                         + (f" 지금 있는 작업 공간: {', '.join(have)} (-w <이름> 으로 고릅니다)" if have else ''))
    try:
        cfg = load_config(args.config)
        {'add': cmd_add, 'sync': cmd_sync, 'status': cmd_status, 'diagnose': cmd_diagnose, 'site': cmd_site, 'open': cmd_open, 'ingest': cmd_ingest, 'report': cmd_report}[args.cmd](cfg, args)
    except (SystemExit, KeyboardInterrupt, BrokenPipeError):
        raise
    except Exception as e:                    # 예상하지 못한 오류: 기록에 남기고, 무엇을 알리면 되는지 말해 준다
        import traceback
        folder = os.path.dirname(os.path.abspath(args.config))
        saved = log_error(folder, 'cli', args.cmd, e)
        last = next((f for f in reversed(traceback.extract_tb(e.__traceback__)) if f.filename.startswith(REPO + os.sep)), None)
        print(f"예상하지 못한 오류로 멈췄습니다: {type(e).__name__}" + (f' ({os.path.relpath(last.filename, REPO)}:{last.lineno})' if last else ''), file=sys.stderr)
        if saved:
            print(f'  내역을 {saved} 에 남겼습니다.', file=sys.stderr)
        where = f'-w {args.workspace}' if args.workspace else f'--config {args.config}'
        print(f'  알릴 때는 python3 atlas/atlas.py {where} report 가 만드는 글을 쓰세요. 분석한 프로젝트의 이름·경로·주소를 가린 글입니다.', file=sys.stderr)
        print('  이 컴퓨터에서 자세한 내역을 보려면 ATLAS_DEBUG=1 을 앞에 붙여 다시 실행하세요.', file=sys.stderr)
        if os.environ.get('ATLAS_DEBUG'):
            traceback.print_exc()
        raise SystemExit(2)


if __name__ == '__main__':
    main()

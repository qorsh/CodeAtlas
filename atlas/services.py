"""서비스 묶음: 여러 시스템(앱 · 서버)을 한 서비스로 보는 설정(atlas.config.json 의 services)을 읽는다.

  "services": [
    {"id": "tea", "name": "찻집", "systems": ["tea-app", "tea-server", {"id": "hub", "paths": ["/api/tea/*"], "modules": ["tea"]}]},
    {"id": "book", "name": "책방", "systems": ["book-app", {"id": "hub", "paths": ["/api/book/*"]}]}]

systems 의 한 칸은 시스템 id 이거나, 그 시스템의 일부다. 일부는 API 경로의 꼴(paths)이나 모듈의 꼴(modules)로 적는다.
한 시스템을 여러 서비스에 적어도 된다. 그 시스템(공유 서버)에서 난 고장을 어느 서비스의 것으로 볼지는 화면이 정한다(docs/viewer.md).
여기서는 적힌 꼴이 실제로 어느 API 에 맞는지만 풀어 준다. 연결을 보고 묶음을 짐작하지 않는다.
"""
import fnmatch
import re


def path_match(path, pats):
    """경로가 꼴 가운데 하나에 맞는가. * 가 있으면 그 꼴 그대로(* 는 / 도 넘는다), 없으면 그 경로와 그 아래 모두."""
    path = '/' + path.strip('/')
    for p in pats:
        p = '/' + p.strip('/')
        if fnmatch.fnmatchcase(path, p) if re.search(r'[*?\[]', p) else path == p or path.startswith(p.rstrip('/') + '/'):
            return True
        if p.endswith('/*') and path == p[:-2]:          # /api/tea/* 는 /api/tea 도 뜻한다
            return True
    return False


def module_match(unit, pats):
    """모듈 이름의 꼴. / 가 들어 있으면 파일 경로의 앞부분으로 본다(src/tea)."""
    for p in pats:
        if '/' in p:
            if path_match(unit.get('file') or '', [p]):
                return True
        elif fnmatch.fnmatchcase(unit.get('mod') or '', p):
            return True
    return False


def texts(v, where):
    v = [v] if isinstance(v, str) else v
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise SystemExit(f'{where} 은(는) 글자나 글자의 목록으로 적습니다.')
    return [x.strip() for x in v]


def read(cfg):
    """설정 → [{id, name, color, parts: [{id, paths, modules}]}]. 적힌 꼴이 틀렸으면 무엇이 틀렸는지 알리고 멈춘다."""
    rows = cfg.get('services')
    if rows in (None, []):
        return []
    if not isinstance(rows, list):
        raise SystemExit('services 는 목록으로 적습니다. 예: "services": [{"name": "찻집", "systems": ["tea-app", "tea-server"]}]')
    out, seen = [], set()
    for i, r in enumerate(rows):
        where = f'services 의 {i + 1}번째'
        if not isinstance(r, dict) or not str(r.get('name') or r.get('id') or '').strip():
            raise SystemExit(f'{where}에 이름(name)이 없습니다.')
        sid, name = str(r.get('id') or r['name']).strip(), str(r.get('name') or r['id']).strip()
        if sid in seen:
            raise SystemExit(f"services 에 같은 id 가 두 번 있습니다: {sid}")
        seen.add(sid)
        if not isinstance(r.get('systems'), list) or not r['systems']:
            raise SystemExit(f"{where}('{name}')에 systems(시스템 id 의 목록)가 없습니다.")
        parts = []
        for p in r['systems']:
            p = dict(id=p) if isinstance(p, str) else p
            if not isinstance(p, dict) or not str(p.get('id') or '').strip():
                raise SystemExit(f"{where}('{name}')의 systems 에는 시스템 id 나 {{\"id\": …, \"paths\": […], \"modules\": […]}} 를 적습니다.")
            parts.append(dict(id=str(p['id']).strip(), **{k: texts(p[k], f"{where}('{name}')의 {k}") for k in ('paths', 'modules') if p.get(k)}))
        color = str(r.get('color') or '')
        if color and not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            raise SystemExit(f"{where}('{name}')의 color 는 #RRGGBB 로 적습니다.")
        out.append(dict(id=sid, name=name, color=color, parts=parts))
    return out


def near(rows, ids, path):
    """지도에 없는 경로가 그 시스템들(ids)에 닿았다면 어느 서비스의 것일 수 있는가: 서비스 id 의 목록. rows 는 read 의 결과다.
    설정의 paths 에 맞으면 그 서비스, 아니면 그 시스템을 통째로 적은 서비스들, 그것도 없으면 그 시스템을 적은 서비스들."""
    out = []
    for sid in ids:
        mine = [(s['id'], p) for s in rows for p in s['parts'] if p['id'] == sid]
        hit = [i for i, p in mine if p.get('paths') and path_match(path, p['paths'])] or [i for i, p in mine if not (p.get('paths') or p.get('modules'))] or [i for i, p in mine]
        out += [i for i in hit if i not in out]
    return out


def resolve(cfg, units, known):
    """분석 결과에 맞춰 푼다: (화면에 줄 목록, 알릴 말들).
    own 은 일부만 적은 시스템에서 이 서비스의 것인 자리다: [유닛, 메서드 번호…]. 메서드가 없으면 그 유닛 전체다."""
    out, notes = [], []
    for s in read(cfg):
        systems, own, part = [], [], []
        for p in s['parts']:
            if p['id'] not in known:
                notes.append(f"서비스 '{s['name']}' 에 적힌 시스템 {p['id']} 이(가) 지도에 없습니다.")
                continue
            if p['id'] not in systems:
                systems.append(p['id'])
            if not (p.get('paths') or p.get('modules')):
                continue
            part.append(p['id'])
            hit = 0
            for i, u in enumerate(units):
                if u['sys'] != p['id']:
                    continue
                if p.get('modules') and module_match(u, p['modules']):
                    own.append([i])
                    hit += 1
                    continue
                ms = [k for k, m in enumerate(u.get('m', [])) if ' ' in (m.get('route') or '') and path_match(m['route'].split(' ', 1)[1], p.get('paths', []))]
                if ms:
                    own.append([i, *ms])
                    hit += 1
            if not hit:
                notes.append(f"서비스 '{s['name']}' 이(가) 시스템 {p['id']} 에서 고른 꼴({', '.join(p.get('paths', []) + p.get('modules', []))})에 맞는 API 나 모듈이 없습니다.")
        whole = [p['id'] for p in s['parts'] if p['id'] in known and not (p.get('paths') or p.get('modules'))]
        out.append(dict(id=s['id'], name=s['name'], systems=systems, **({'part': [x for x in dict.fromkeys(part) if x not in whole]} if part else {}),
                        **({'own': own} if own else {}), **({'color': s['color']} if s['color'] else {})))
    return out, notes

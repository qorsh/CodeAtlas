#!/usr/bin/env python3
"""테스트케이스 목록(tests/TESTCASES.md)을 시험 파일에서 뽑아 만든다.

  python3 tests/list_cases.py            # 목록을 다시 만든다
  python3 tests/list_cases.py --check    # 목록이 지금 시험과 같은지만 본다 (다르면 1 로 끝난다)

시험 파일은 묶음(print('제목') · // N) 제목)과 확인 항목(check('이름', …) · ok('이름', …))으로 되어 있다. 확인 항목의 이름이 곧 케이스다.
기능을 더할 때는 시험에 묶음을 더하고, 그 묶음이 어느 기능인지 아래 FEATURES 에 적은 뒤 이 명령을 돌린다.
어느 기능에도 넣지 않은 묶음이 있으면 목록을 만들지 않고 알려 준다.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'tests', 'TESTCASES.md')

# 시험 파일: 열쇠 → (경로, 무엇을 보는가, 묶음 제목을 찾는 꼴, 확인 항목을 찾는 꼴)
FILES = {
    'link': ('tests/link_check.py', '분석 · 실측 (명령줄)', re.compile(r"\s*print\('([^'%]+)'\)\s*$"), re.compile(r"\bcheck\(\s*f?(['\"])((?:\\.|(?!\1).)*)\1")),
    'calls': ('tests/calls_check.py', '연결 정확도 (지어낸 프로젝트)', re.compile(r"\s*print\('([^'%]+)'\)\s*$"), re.compile(r"\bcheck\(\s*f?(['\"])((?:\\.|(?!\1).)*)\1")),
    'screens': ('tests/screens_check.py', '화면과 코드 잇기 · 가리기 (지어낸 앱)', re.compile(r"\s*print\('([^'%]+)'\)\s*$"), re.compile(r"\bcheck\(\s*f?(['\"])((?:\\.|(?!\1).)*)\1")),
    'services': ('tests/services_check.py', '서비스 묶음 · 결과 코드 (지어낸 서비스)', re.compile(r"\s*print\('([^'%]+)'\)\s*$"), re.compile(r"\bcheck\(\s*f?(['\"])((?:\\.|(?!\1).)*)\1")),
    'server': ('tests/server_check.py', '로컬 서버 (설정용 주소)', re.compile(r"\s*print\('([^'%]+)'\)\s*$"), re.compile(r"\bcheck\(\s*f?(['\"])((?:\\.|(?!\1).)*)\1")),
    'leak': ('tests/leak_check_test.py', '반출 검사 (임시 git 저장소)', re.compile(r"\s*print\('([^'%]+)'\)\s*$"), re.compile(r"\bcheck\(\s*f?(['\"])((?:\\.|(?!\1).)*)\1")),
    'ui': ('tests/ui-check.js', '화면 (실제 Chrome 에 마우스 입력)', re.compile(r"\s*// (\d+[a-z]?\)\s*.+)$"), re.compile(r"\bok\(\s*(['\"`])((?:\\.|(?!\1).)*)\1")),
    'svcui': ('tests/services-ui.js', '서비스 상태 (실제 Chrome 의 첫 화면)', re.compile(r"\s*// (\d+[a-z]?\)\s*.+)$"), re.compile(r"\bok\(\s*(['\"`])((?:\\.|(?!\1).)*)\1")),
}

# 기능 → 그 기능을 보는 묶음들 (시험 파일 열쇠, 묶음 제목의 앞부분). 새 묶음을 만들면 여기에 적는다.
FEATURES = [
    ('서비스 상태: 어느 서비스의 어느 API 가 고장인지 첫 화면에서', [('services', '서비스 묶음:'), ('services', '지도의 API 와 맞추지 못한'), ('services', '실시간의 원본'), ('svcui', '1) '), ('svcui', '1b) '), ('svcui', '2) '), ('svcui', '4) '), ('svcui', '5) '), ('svcui', '6) '), ('svcui', '7) ')]),
    ('200 안의 실패: 결과 코드로 가르기', [('services', '200 안의 실패:'), ('services', '앱 로그의 결과 코드:'), ('services', '결과 코드 칸에 든'), ('services', '결과 코드를 읽는 자리'), ('services', '앱 로그의 요청 번호'), ('svcui', '3) '), ('svcui', '3b) ')]),
    ('연결 정확도: 화면 이동과 호출 가르기 · 감싼 호출 · 갈래 · 함께 쓰는 주소 · 앞 경로 · 구현 클래스 · 프로시저 · 어느 DB 인지', [('calls', '화면 이동:'), ('calls', '주소표:'), ('calls', '이름만 화면 이동'), ('calls', '감싼 호출:'), ('calls', '갈래:'), ('calls', '화면인지 요청인지:'), ('calls', '분석 시간:'), ('calls', '같은 주소:'), ('calls', '접속 로그:'), ('calls', '인터페이스:'), ('calls', '저장 프로시저:'), ('calls', '같은 테이블:')]),
    ('호출과 API 잇기: 여러 제품을 한 지도에', [('link', '1) '), ('link', '3) '), ('link', '5) '), ('link', '7) '), ('link', '9) '), ('link', '더해 이은 경로'), ('link', 'Objective-C:'), ('link', '접두어 동점:'), ('ui', '5) ')]),
    ('데이터 흐름: 서버 코드에서 DB 테이블 · 컬럼까지, 보내는 값과 400 가능', [('link', '데이터 흐름:'), ('link', '데이터 흐름 · ')]),
    ('메서드 간 호출 · 화면 파일의 동작 연결 · 민감값 가리기', [('link', 'Objective-C 메서드 간 호출'), ('link', 'Objective-C 호출: 잘못 잇지'), ('link', '민감값 가리기: 내보내는'), ('link', '민감값 가리기 규칙'), ('ui', '7o) ')]),
    ('화면과 코드: Android 단추 · iOS 화면 전환 · 주석 처리한 코드 · 상자의 상한', [('screens', 'Android 단추:'), ('screens', 'iOS 화면 전환:'), ('screens', '주석 처리한 코드:'), ('screens', '빈 주석 틀:'), ('screens', '가리기: 인증 헤더'), ('screens', '가리기 규칙:'), ('screens', '보내는 값:'), ('screens', '가리기와 연결:'), ('screens', '인증 헤더:'), ('screens', '설명:'), ('screens', '상자의 상한:')]),
    ('레거시: 소스 없는 시스템', [('link', '2) '), ('ui', '6) ')]),
    ('서버 주소와 서버 구성: 웹서버 · WAS · 주소 묶기', [('link', '4) '), ('link', '11) '), ('server', '서버 구성'), ('ui', '7c) ')]),
    ('연결 진단 · 읽지 못한 꼴 · 자가 수리', [('link', '6) '), ('link', '8) '), ('link', '10) '), ('ui', '7b) ')]),
    ('실측: 앱 쪽 캡처 · 부르는 쪽 구분 · 동작 따라가기', [('link', '실측:'), ('ui', '7e) ')]),
    ('인스턴스별로 보기: 주소마다 붙는 앱과 받은 요청', [('link', '인스턴스별:'), ('ui', '7g) ')]),
    ('운영: 오류의 종류 · 오류 현황 · 전달용 글 · 화면에서 기록 올리기', [('link', '오류의 종류'), ('server', '기록 올리기'), ('ui', '7h) ')]),
    ('추이: 언제부터 달라졌는지 · 평소와 견주기', [('link', '추이:'), ('server', '추이:'), ('ui', '7i) ')]),
    ('집계본과 기록 폴더: 건수로 받은 표 읽기 · 새 파일만 알아서 읽기', [('link', '집계본:'), ('link', '기록 폴더:'), ('server', '집계본:')]),
    ('최근 변경: 그 무렵 바뀐 코드 · AI 에 언제부터인지 알리기', [('link', '최근 변경:'), ('server', '최근 변경:'), ('ui', '7j) ')]),
    ('요청·응답 값: 비정상 응답의 실제 요청과 응답 · 가리기', [('link', '요청·응답 값:'), ('server', '요청·응답 값:'), ('ui', '7k) ')]),
    ('실시간: 설정에 적은 명령을 돌려 읽기 · 화면에서 켜고 끄기', [('link', '실시간:'), ('server', '실시간:'), ('ui', '7l) ')]),
    ('앱 로그: 오류가 남은 자리를 클래스 · 메서드로 지도에 얹기', [('link', '앱 로그:'), ('server', '앱 로그:'), ('ui', '7m) ')]),
    ('편집기로 열기: 유닛과 메서드를 파일 종류에 맞는 편집기로', [('server', '편집기로 열기:'), ('ui', '7n) ')]),
    ('로컬 서버와 설정 패널: 폴더 추가 · 다시 분석', [('server', '모바일 앱 이름'), ('server', '로컬 서버'), ('ui', '7) ')]),
    ('AI 연결', [('server', 'AI 연결'), ('ui', '7d) ')]),
    ('오류 기록 · 보고서 · 자가 점검', [('server', '오류 기록'), ('ui', '7f) ')]),
    ('반출 검사: 저장소가 원래 갖고 있던 이름은 빼고, 새로 들어온 이름을 잡는다', [('leak', '반출 검사 · ')]),
    ('지도 화면 조작: 이동 · 배치 · 휴대폰 폭', [('ui', '1) '), ('ui', '2) '), ('ui', '3) '), ('ui', '4) '), ('ui', '8) '), ('ui', '9) ')]),
]

# 확인 항목에 이름이 없어 목록에 케이스로 나오지 않는 시험
OTHERS = [
    ('tests/viewer-smoke.js', '화면 연기 시험. 브라우저 없이 가짜 DOM 으로 화면 스크립트를 끝까지 돌려, 예외 없이 그려지는지 본다', '`doctor` 가 돌린다'),
    ('tests/leak_check.py', '반출 검사. 저장소에 올라갈 파일에 분석 대상의 이름·경로가 새로 섞였는지 본다', '커밋·푸시 전에 직접 돌린다. 이 컴퓨터의 작업 공간을 읽으므로 `doctor` 는 돌리지 않는다'),
    ('tests/parser_parity.py', '파서 비교. 내장 파서와 정식 파서(tree-sitter)가 같은 구조를 읽는지 본다', 'tree-sitter 를 깐 환경에서 직접 돌린다'),
    ('tests/screenshot.py', '문서용 화면 찍기. 통과·실패를 가리는 시험은 아니다', '그림을 다시 찍을 때'),
]


def sections(key):
    """시험 파일 하나 → [(묶음 제목, [케이스 이름])]. 케이스가 없는 묶음은 뺀다."""
    path, _, head, case = FILES[key]
    out, cur, early = [], None, []
    for line in open(os.path.join(ROOT, path), encoding='utf-8'):
        m = head.match(line)
        if m and not m.group(1)[:1] in (' ', '('):
            cur = (m.group(1).strip(), early)          # 첫 묶음 제목보다 먼저 나온 확인은 첫 묶음의 것으로 본다
            early = []
            out.append(cur)
            continue
        for c in case.finditer(line):
            (cur[1] if cur else early).append(re.sub(r'\\(.)', r'\1', c.group(2)))
    return [s for s in out if s[1]]


def build():
    found = {k: sections(k) for k in FILES}
    used, missing = set(), []
    md = lambda t: t.replace('<', '\\<').replace('|', '\\|')
    short = lambda t: re.split(r'[:(]', re.sub(r'^\d+[a-z]?\)\s*', '', t))[0].strip() or t
    body, rows, total = [], [], 0
    for name, parts in FEATURES:
        blocks, n = [], 0
        for key, prefix in parts:
            hit = [(i, s) for i, s in enumerate(found[key]) if s[0].startswith(prefix)]
            if not hit:
                missing.append(f"{FILES[key][0]} 에 '{prefix}' 로 시작하는 묶음이 없습니다 ({name})")
                continue
            for i, (title, cases) in hit:
                used.add((key, i))
                n += len(cases)
                blocks.append(f"**{FILES[key][1]}** · `{FILES[key][0]}` · {md(short(title))}\n\n" + '\n'.join(f'{j}. {md(c)}' for j, c in enumerate(cases, 1)))
        total += n
        rows.append(f"| {md(name)} | {n} | {', '.join(dict.fromkeys(f'`{os.path.basename(FILES[k][0])}`' for k, _ in parts))} |")
        body.append(f'## {md(name)}\n\n케이스 {n}개\n\n' + '\n\n'.join(blocks))
    for key in FILES:
        for i, (title, cases) in enumerate(found[key]):
            if (key, i) not in used:
                missing.append(f"{FILES[key][0]} 의 묶음 '{title}' (케이스 {len(cases)}개)이 어느 기능에도 들어 있지 않습니다")
    if missing:
        raise SystemExit('목록을 만들지 못했습니다. tests/list_cases.py 의 FEATURES 를 고쳐 주세요.\n  ' + '\n  '.join(missing))
    head = f"""# 테스트케이스 목록

기능별로 무엇을 확인하는지 적은 목록이다. 케이스 {total}개가 기능 {len(FEATURES)}가지에 나뉘어 있다.

- 이 파일은 `python3 tests/list_cases.py` 가 시험 파일에서 뽑아 만든다. 손으로 고치지 않는다.
- 기능을 더할 때는 시험에 묶음을 더하고, `tests/list_cases.py` 의 `FEATURES` 에 그 묶음이 어느 기능인지 적은 뒤 목록을 다시 만든다.
- 모든 케이스는 저장소에 든 시험용 프로젝트(`fixtures/`)와 지어낸 기록으로만 돈다. 실제 프로젝트의 이름이나 주소는 쓰지 않는다.
- 한 번에 돌리기: `python3 atlas/atlas.py doctor`. 결과의 "확인 N개"는 실제로 돈 횟수라 여기 적힌 수와 조금 다를 수 있다(반복해서 도는 케이스, 환경에 따라 건너뛰는 케이스가 있다).

| 기능 | 케이스 | 시험 파일 |
|---|---|---|
""" + '\n'.join(rows) + f'\n| **합계** | **{total}** | |\n'
    tail = '## 이름 붙은 케이스가 없는 시험\n\n| 파일 | 무엇을 보는가 | 언제 도는가 |\n|---|---|---|\n' + '\n'.join(f'| `{f}` | {what} | {when} |' for f, what, when in OTHERS) + '\n'
    return head + '\n' + '\n\n'.join(body) + '\n\n' + tail


def main():
    text = build()
    if '--check' in sys.argv[1:]:
        old = open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else ''
        if old != text:
            print('테스트케이스 목록이 지금 시험과 다릅니다. python3 tests/list_cases.py 로 다시 만드세요.')
            return 1
        print('테스트케이스 목록이 시험과 같습니다.')
        return 0
    open(OUT, 'w', encoding='utf-8').write(text)
    print(f"{os.path.relpath(OUT, ROOT)} 을 만들었습니다 (케이스 {sum(1 for line in text.splitlines() if re.match(r'[0-9]+[.] ', line))}개).")
    return 0


if __name__ == '__main__':
    sys.exit(main())

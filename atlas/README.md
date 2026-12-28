# 코드 아틀라스 분석기

여러 저장소의 코드를 분석해 구성도 화면(`code-atlas.html`)이 읽는 데이터를 만든다.
파이썬 표준 라이브러리만으로 동작하고(3.14에서 확인했다), tree-sitter 를 깔면 정식 파서로 읽는 언어가 늘어난다. 분석 대상 코드는 읽기만 하고, 결과에는 코드 본문을 넣지 않는다.

## 쓰는 법

```bash
python3 atlas/atlas.py -w <이름> init                   # 작업 공간 workspaces/<이름>/ 과 설정 파일 만들기
python3 atlas/atlas.py -w <이름> add <폴더 | git 주소>   # 소스 추가. 종류를 감지해 설정에 적는다 (--dry-run 으로 미리보기)
python3 atlas/atlas.py -w <이름> sync                   # 바뀐 묶음만 다시 분석하고 결과 교체
python3 atlas/atlas.py -w <이름> status                 # 소스별 기준 커밋, 마지막 결과
python3 atlas/atlas.py -w <이름> diagnose               # 연결 진단: 시스템마다 내주는 API·부르는 호출이 얼마나 읽히고 이어졌는지, 못 이은 호출의 예
python3 atlas/atlas.py -w <이름> open                   # 이 컴퓨터에서만 열리는 서버를 띄우고 브라우저로 연다 (설정 패널 포함. 빈 작업 공간도 열린다)
python3 atlas/atlas.py -w <이름> site                   # 사내 웹 서버에 올릴 정적 파일 묶음 (workspaces/<이름>/site/)
python3 atlas/atlas.py -w <이름> ingest <접속 로그 | ->   # 실제 요청·응답을 지도에 얹는다 (--follow 로 계속 따라가기)
python3 atlas/atlas.py -w <이름> ingest <캡처.har> --from <시스템>   # 앱 쪽에서 잡은 통신 기록: 요청의 순서까지 남긴다
python3 atlas/atlas.py -w <이름> ingest <로그> --instance <주소>     # 주소가 없는 로그: 어느 인스턴스가 받았는지 알려 준다 ('파일 이름꼴=주소' 로 파일마다)
python3 atlas/atlas.py -w <이름> ingest --clear-trend    # 쌓아 둔 추이 지우기 (--clear 는 지도에 얹은 실측만 지운다)
python3 atlas/atlas.py -w <이름> ingest <집계본.csv>     # 첫 줄이 열 이름인 표. 건수 열이 있으면 한 줄을 그 건수만큼 센다
python3 atlas/atlas.py -w <이름> ingest <폴더> [--watch] # 기록 폴더: 아직 읽지 않았거나 바뀐 파일만 하나씩 읽는다 (--watch 는 새 파일을 기다린다)
python3 atlas/atlas.py doctor [--quick | --env]           # 자가 점검: 환경 확인 + 시험용 프로젝트로 전체 시험 (작업 공간 없이 돈다)
python3 atlas/atlas.py -w <이름> report [--last N]         # 알릴 때 붙여 넣을 보고서 (분석 대상의 이름은 가린다)
```

`-w <이름>` 은 이 저장소의 `workspaces/<이름>/atlas.config.json` 을 가리킨다(`workspaces/` 는 git 에서 제외돼 있다). 작업 공간을 저장소 밖에 두려면 `--config <설정 파일 경로>` 를 쓴다. 결과와 캐시는 설정 파일이 있는 폴더에 생긴다.

`sync` 가 만드는 것은 `atlas-data.json`(구성도 데이터)과 `atlas-manifest.json`(버전, 소스별 커밋, 지난 버전 대비 바뀐 유닛)이다.

## 구조: 층마다 따로 늘린다

| 층 | 위치 | 아는 것 | 늘리는 법 |
|---|---|---|---|
| 언어 어댑터 | `langs/*.py` | 문법. 유닛(클래스·파일)과 멤버(메서드)의 범위 | tree-sitter 문법이 있는 언어는 `langs/treesitter.py` 에 명세 한 덩어리, 아니면 파일 하나를 추가하고 `register_language` 호출 |
| 공통 엔진 | `engine/*.py` | 이름 풀기, 사실 추출(어노테이션, 문자열을 인자로 받는 호출) | 보통 손대지 않는다 |
| 규칙 팩 | `rules/*.json` | 프레임워크. 사실을 접점(제공·사용하는 API, 테이블, 토픽)으로 바꾼다 | JSON 파일 하나를 추가 |
| 연결기 | `atlas.py` 의 `link` | 접점 종류별로 제공과 사용을 맞춘다. 언어를 모른다 | 접점 종류가 새로 생길 때만 |

지금 들어 있는 것

- 언어: Swift, Objective-C, Kotlin, Dart(Flutter), TypeScript/JavaScript, Java, Python, Prisma 스키마(이상 내장 파서), Go(tree-sitter 필요)
- 규칙: NestJS, Express, Spring(MVC·Data·RestTemplate·Kafka), JPA, Retrofit, FastAPI·Flask, SQLAlchemy, axios·fetch, requests·httpx, AFNetworking·NSURLSession(Objective-C), Go(net/http·gin·echo·chi 라우터, http 클라이언트), Prisma, 코드 속 SQL, 어느 제품에나 있을 만한 외부·기기 서비스
- 데이터 흐름(`engine/dataflow.py`): MyBatis · iBatis 매퍼 XML 의 문장을 매퍼 인터페이스 메서드(namespace + id)나 문자열 id 로 부르는 자리(`dao.insertBySqlId(NAMESPACE + "id", vo)`, `sqlSession.selectList("ns.id")`)에 붙이고, SQL 의 테이블(읽기 · 쓰기)과 컬럼 ↔ 필드 표(`mapUnderscoreToCamelCase` 반영)를 만든다. 서버가 받는 VO 의 필드 · 필수 검사 · 닿는 컬럼과 앱이 보내는 VO 의 필드(Objective-C 는 `parameters:` 사전의 키)를 연결 단계(`atlas.py` 의 `data_flow`)가 이름으로 맞춰 "보내는 값 → 받는 필드 → 컬럼"과 "400 가능"을 만든다. 매퍼가 다른 폴더에 있으면 시스템 설정에 `"mapper_roots": ["폴더"]`, 낙타 이름 설정을 직접 정하려면 `"mybatis_camel": true`
- 메서드 간 호출: 공통 엔진은 `a.b(…)` 꼴을 읽는다. 호출을 그렇게 쓰지 않는 언어는 어댑터가 `register_language(…, calls=함수)` 로 "어디서 무엇을 부르고 받는 쪽이 누구인지"의 단서만 넘기고, 대상을 고르는 일은 엔진(`engine/scan.py` 의 `hinted_targets`)이 한다. Objective-C 가 이 길을 쓴다(`langs/objc.py`): `[self a:b:]` · `[super …]` · 블록 안의 `[weakSelf …]` · 프로퍼티 · ivar · 지역 변수의 타입 · 클래스 메서드와 `[[X alloc] init…]` 사슬 · `id<프로토콜>` 델리게이트(그 프로토콜을 채택한 클래스의 구현) · `@selector(…)`
- 화면과 코드 잇기(`engine/screens.py`): Android 레이아웃(`res/layout`)의 단추를 리스너(`setOnClickListener` 의 `this` · 람다 · 메서드 참조 · 익명 클래스, `onClick` 안의 `switch` · `when` · `if` 갈래, `android:onClick`)를 거쳐 실제로 부르는 메서드에 붙인다. iOS 는 스토리보드의 segue 와 코드의 `performSegueWithIdentifier:` · `instantiateViewControllerWithIdentifier:` 를 여는 화면에 이어 화면 전환 선으로 만든다
- 화면 파일의 동작 연결(`engine/extras.py`): Swift · Objective-C 시스템의 `.storyboard` · `.xib` 에서 `<action selector destination>` 을 읽어, 그 메서드에 어느 단추(글 · 이벤트 · 파일)가 이어져 있는지 붙인다
- 호출 따라가기(`engine/trace.py`): 요청을 실제로 내보내는 자리(`rules/call-sinks.json` 의 `sink`)에서 거꾸로 올라가 주소를 읽는다. 지역 변수, 상수, 설정 객체, 더하기 · 템플릿 · 갈래(삼항식 · `if` · `switch` · `when`)를 풀고, 주소를 매개변수로 받는 함수면 부르는 자리로 올라간다. 끝내 모르면 `ports.unread_calls` 에 자리와 까닭을 남긴다. 화면 이동(`router.push` · `navigate` · `<Link to>`)의 문자열은 API 호출 후보에서 뺀다. 화면 경로와 같은 글인데 요청일 수도 있는 것은 `ports.doubt`(이으면 추정)와 `ports.screens`(잇지 않고 알림)로 나간다
- 인터페이스에서 구현으로(`engine/impls.py`): 주입 이름 · 빈 이름 · `getBean` · 만드는 글로 구현을 고르고, 못 고르면 후보(`cc`)로 적는다
- 어느 DB 인지(`dbid.py`): JDBC 설정을 읽어 두 시스템의 같은 이름 테이블이 같은 DB 의 것인지 판정한다. 판정만 돌려주고 접속 정보는 밖으로 내지 않는다
- 민감값 가리기(`mask.py`): 설명으로 싣는 글(문서 주석 · 시그니처 · 문자열 단서 · 예외 문구 · 커밋 제목)과 코드에 적힌 주소 · 경로에서 값만 모양으로 찾아 `‹가림›` · `‹IP›` 로 바꾼다. 아래 "민감값 가리기" 참고
- 프레임워크 없이 경로 문자열을 직접 쓰는 클라이언트용 휴리스틱 3종(`client-*`). 넓게 잡으므로 시스템 설정의 `rules` 에 적었을 때만 켜진다
- 호출의 인자에서 더해 이은 문자열은 한 경로로 읽는다(`engine/facts.py` 의 `join_concat`): `base + "/orders/" + id + "/cancel"` → `/orders/{…}/cancel`, `base + "/orders/" + id` → `/orders/{…}`. 사이에 낀 것이 이름이나 `a.b()` 꼴의 호출 하나일 때만 잇는다

모든 연결에는 그것을 만든 규칙 이름이 `by` 로 남는다. 호출자를 찾지 못한 API 는 화면에 "열린 접점"으로 보인다.

### 규칙 팩 예

```json
{"id": "spring", "langs": ["java", "kotlin"], "rules": [
  {"id": "mvc", "type": "annotation", "kind": "http", "role": "provide",
   "names": {"GetMapping": "GET", "PostMapping": "POST", "RequestMapping": "*"},
   "prefix": {"names": ["RequestMapping"]}, "unit_kind": "controller"}
]}
```

규칙 종류는 `engine/rules.py` 맨 위에 정리돼 있다: `annotation`, `call`, `code`, `text`, `unit-annotation`, `unit-text`, `service`, `status`, `heuristic`, `sink`.

`call` 규칙에서 자주 쓰는 선택 항목

- `lit_method`: `"POST /orders"` 처럼 문자열 안에 메서드가 함께 적힌 꼴을 메서드와 경로로 나눈다.
- `handler`: 라우트를 등록하는 곳과 처리하는 곳이 다를 때(`mux.HandleFunc("/x", server.Reserve)`), 마지막 인자로 넘긴 메서드를 찾아 거기에 라우트를 붙인다.
- 문자열을 조립해 곧바로 넘기는 호출(`client.Get(fmt.Sprintf("%s/items/%d", base, id))`)은 엔진이 한 겹 벗겨 바깥 호출을 본다. 규칙에서 따로 할 일은 없다.

### 요청을 내보내는 자리 (`sink`)

통신 라이브러리의 호출 하나를 적는다. 그 라이브러리를 감싼 함수는 적지 않아도 된다(엔진이 부르는 곳까지 따라간다).

```json
{"id": "http-verb", "type": "sink", "langs": ["ts", "js"], "match": "^acmeHttp\\.(get|post)$", "url": 0, "method_group": 1}
```

- `match`: 부르는 이름의 정규식. `url`: 주소가 든 인자 번호(`"recv"` 면 받는 쪽), `url_key`: 인자가 객체일 때 주소가 든 열쇠.
- HTTP 메서드는 `method_group`(이름의 묶음), `method_arg`(인자 번호), `method_in`(객체의 `method`), `method_near`(가까운 글의 정규식) 가운데 하나로 읽는다.
- `quiet: true` 는 이름이 흔해 요청인지 확실하지 않은 것이다. 주소를 못 읽으면 까닭을 `maybe`(요청인지도 확실하지 않음)로 적는다.
- `new: true` 는 `new X(…)` 로 만들 때만 맞춘다. `skip_built: ["Request"]` 는 이미 만든 요청 객체를 넘긴 것이라 만든 자리에서 읽는다는 뜻이다.
- `"kind": "nav"` 는 화면 이동이다.

### 응답 코드 규칙 (`status`)

어느 메서드가 어떤 상태 코드를 내려주는지 찾는 정규식이다. 첫 묶음이 코드 숫자나 이름(`NOT_FOUND`, `StatusConflict`, `NotFoundException`)이면 된다.

```json
{"id": "status-const", "type": "status", "regex": "\\bhttp\\.Status([A-Z]\\w+)"}
{"id": "status-class", "type": "status", "unit": true, "regex": "@ResponseStatus\\(\\s*HttpStatus\\.([A-Z_]+)"}
```

- `unit: true` 는 타입 선언에 붙은 것일 때 그 타입(예외 클래스)의 코드로 삼는다. 그 예외를 던지는 자리가 모두 그 코드의 자리가 된다.
- 예외를 던지는 자리(`throw new X(…)`, `raise X(…)`, `orElseThrow(() -> new X(…))`)는 규칙 없이 엔진이 찾는다. X 의 코드는 ① 규칙이 붙인 것 ② 상속한 프레임워크 예외의 이름 ③ `@ExceptionHandler` 가 정한 것 ④ 클래스 이름으로 어림한 것 순서로 정하고, ④ 는 결과에 '추정'으로 표시된다.
- 결과는 멤버의 `st: [[코드, 줄, 문구, 추정 여부]]` 로 나간다. 문구는 그 문장에 함께 적힌 문자열 하나다.

### 민감값 가리기

분석은 코드 본문을 결과에 넣지 않지만, 설명으로 싣는 글에는 사람이 적어 둔 값이 섞여 있을 수 있다(시험하던 주소와 계정, 내부 서버의 IP, 키). `mask.py` 가 그런 값을 모양으로 찾아 가린다. 이름(클래스 · 메서드 · 필드 · 경로)은 건드리지 않고, 어느 제품의 이름이나 주소도 알지 못한다.

| 규칙 | 가리는 것 | 예 |
|---|---|---|
| `ip` | IPv4 주소. 유효한 점 넷 숫자는 주소로 본다. 사설 · 루프백 · 링크 로컬 대역은 언제나 가리고, 공인 대역은 바로 앞에 버전을 뜻하는 낱말이 있을 때만 버전으로 보고 둔다(`"minVersion": "3.2.0.1"` · `v1.2.3.4` · `jar 2.11.0.3` · `libfoo-1.2.3.4.so`). 낱말 안의 `ver`(`server 3.4.5.6`)는 단서가 아니다. `0.0.0.0` 과 넷마스크는 둔다. 경로 꼴로 적혀 있어도(`/api/1.2.3.4/items`) 가린다. 다만 지도 안 서버의 라우트에 글자 그대로 적힌 것은 주소가 아니라 경로의 이름이므로, 그 라우트와 그것을 부르는 경로에서만 둔다(접속 기록과 맞아야 한다). 라우트의 `{변수}` 자리에 들어온 주소는 가린다 | `http://‹IP›:8080/a` |
| `query` | 주소의 쿼리 값. 이름과 `{id}` · `%@` 같은 자리표는 둔다 | `/open?member=‹가림›&door=‹가림›` |
| `credential` | 칸 이름의 마지막 낱말이 비밀(password · pw · token · secret · apiKey …)이나 사람(userId · loginId · account · 사번 …)을 뜻하고 뒤에 값이 적힌 꼴. `tokenCount` · `pageId` · `cacheKey = "list"` 는 두고, 타입(`password: String`)과 `==` 도 둔다 | `password=‹가림›` · `"loginId":"‹가림›"` |
| `token` | `Bearer` · `Basic` 뒤의 값, JWT, 잘 알려진 키 머리글, 숫자와 글자가 섞인 32자 이상의 덩어리. 인증 헤더(`Authorization` · `Cookie` · `X-Api-Key` · `X-Auth-Token` …)에 넣는 값은 모양이 평범해도 가린다: `setValue:forHTTPHeaderField:` · `addHeader` · `headers.put` · `setObject:forKey:` · `headers.append` · `@Header` 의 기본값 · `@Headers("…")` · 사전 · 설명 글의 `curl -H`. 헤더 이름이나 값을 상수 · 변수에 담은 것, 같은 파일의 메서드가 돌려준 값도 따라간다. `fetch(ACCESS_TOKEN, "/a/b")` 처럼 헤더를 넣는 호출이 아니거나 값이 경로 꼴이면 건드리지 않는다 | `addHeader("Authorization", "‹가림›")` |
| `userinfo` | `scheme://아이디:비밀번호@호스트` 와 `jdbc:oracle:thin:아이디/비밀번호@호스트` 의 계정 | `jdbc:mysql://‹가림›@db…` |
| `host` | 밖에서 풀리지 않는 내부 이름(`*.local` · `*.internal` · `*.corp` · `*.intra` · `*.lan` …)과 공개 도메인 아래의 내부 구역(`x.corp.example.com`), 설정의 `mask.hosts` 에 적은 도메인. 주소로 쓰인 자리(`://` · `@` · host/server/서버 같은 낱말 뒤 · 포트나 경로가 붙은 것)이거나 소문자 낱말 셋 이상일 때만(`Store.local` · `threading.local()` 은 코드다. 홀로 적힌 `build.corp` 는 남는다). `mask.hosts` 에 적은 것은 자리와 상관없이 가리되, 서버의 라우트에 적힌 경로의 한 칸(`/build01/x`)이면 그 경로에서는 둔다 | `https://‹가림›/x` |
| `email` · `author` | 메일 주소의 계정, 주석의 작성자 표시(`@author …` · `Created by …` · `작성자: …`) 뒤의 이름. `@author` 는 줄 끝까지(이름이 여러 낱말이거나 괄호 · 메일이 붙어도) 가린다. `author` 라는 인자 · 필드는 건드리지 않는다 | `@author ‹가림›` |
| `pem` | `-----BEGIN … PRIVATE KEY-----` 덩어리 | |

- 기본으로 켜져 있다. 설정 파일에 `"mask": false` 를 적으면 전부 끄고, `"mask": {"off": ["email", "author"]}` 처럼 규칙을 골라 끈다. `"extra": ["정규식"]` 은 맞는 자리를 더 가리고, `"keys": ["칸 이름"]` 은 `credential` 이 그 이름도 보게 한다. `"hosts": ["lunch-corp.example"]` 은 그 도메인과 그 아래의 모든 이름을 사내 주소로 보고 가린다(회사가 공개 도메인을 사내 주소로 쓰는 경우). 설정을 바꾸면 다음 `sync` 가 다시 분석한다.
- 설명 글은 엔진이 결과를 묶을 때 가리므로 캐시(`atlas-store/`)에도 설명 글은 가린 채로 남는다. 다만 캐시의 접점(호출 경로 · 호스트 · 쿼리 값)은 연결에 써야 해서 원문 그대로다(주소 안의 계정 `//아이디:비밀번호@` 는 연결에 쓰지 않으므로 떼고 남긴다): 캐시 폴더는 밖에 내보내지 않는다. 경로와 호스트는 연결 단계가 원래 글로 맞춘 뒤, 결과 파일(`atlas-data.json` · `atlas-manifest.json` · `atlas-changes.json`)을 쓸 때 가린다. 이때는 `query` 를 쓰지 않는다(`?cmd=list` 처럼 값이 곧 API 이름인 경로가 있다).
- 문자열 단서(화면 문구로 고른 문자열)는 값만 떼어 낸 글이라 모양으로는 비밀인지 알 수 없다. 그 문자열이 놓인 자리의 이름(대입의 왼쪽 `API_KEY = "…"`, 사전의 키 `secret: '…'`, 인자 이름, 부른 함수 `setApiKey("…")`)이 비밀을 뜻하면 단서로 싣지 않는다(`engine/extras.py` 의 `secret_slot`).
- 코드에서 모은 호스트(지도에 없는 주소, 코드에 적힌 주소, 지도 안 서버의 '등록 전' 주소)는 글 전체가 주소이므로 숫자 주소와 내부 이름을 자리와 상관없이 가린다.
- 코드에 숫자로 적힌 서버 주소는 "지도에 없는 주소" 목록에 `‹IP›:포트` 로 나오고 `masked` 표시가 붙는다. 가린 주소는 화면에서 레거시로 등록할 수 없다. 설정 파일의 `external` 에 주소를 직접 적거나 `ip` 규칙을 끄고 다시 분석한다.
- 설정 파일에 사람이 적은 것(시스템 이름, 서버 주소, 서버 구성)과 접속 로그에서 온 실측은 이 규칙의 대상이 아니다(실측의 값은 `ingest --values` 가 따로 가린다).
- 모양으로 찾는 것이라 놓치는 값이 있을 수 있다. 밖으로 내보내기 전에 `site/` 의 파일을 한 번 훑어보고, 제품에만 있는 꼴은 `extra` 에 적는다.

### 제품 전용 규칙은 작업 공간에

화면에서 "읽지 못한 꼴"을 골라 만든 규칙은 `workspaces/<이름>/rules/custom.json` 에 적힌다. 여느 규칙 팩과 같은 형식이고, 규칙마다 `systems`(그 꼴이 나온 시스템)로 좁혀 다른 시스템에는 걸리지 않는다. 규칙에는 `langs` 도 적을 수 있다. 엔진은 규칙이 읽은 어노테이션과 호출 자리를 표시해 두었다가, 경로처럼 생긴 문자열이 놓였는데 표시가 없는 자리를 꼴별로 모아 `summary.unread` 에 남긴다(그 문자열이 이미 있는 API 와 같으면 다른 방법으로 이어진 것이라 뺀다).

사내 프레임워크나 그 제품만 쓰는 외부 서비스처럼 밖에 내놓을 수 없는 규칙은 `atlas/rules/` 에 넣지 않는다.
설정 파일 옆 `rules/*.json`(또는 설정의 `rules_dir`)에 두면 내장 팩 뒤에 함께 읽힌다.
팩 `id` 가 내장 팩과 같으면 그 팩을 통째로 대신하고, `service` 규칙은 `id` 가 같으면 작업 공간 것이 이긴다(제품에 맞춘 설명으로 바꿀 때 쓴다).

### 파서: 내장과 tree-sitter

어댑터 층에는 앞단이 둘 있다. 뒤 단계(이름 풀기, 사실, 규칙, 연결)는 어느 쪽이 읽었는지 모른다.

| | 내장 파서 | tree-sitter 앞단 (`langs/treesitter.py`) |
|---|---|---|
| 방식 | 주석·문자열을 지우고 괄호·들여쓰기 구조를 읽는 근사 분석 | 정식 문법으로 만든 구문 트리 |
| 설치 | 필요 없음 | `pip install -r requirements-parsers.txt` |
| 언어 | Swift, Objective-C, Kotlin, TS/JS, Java, Python, Prisma | Java, Python, Objective-C, Go (명세를 더하면 늘어난다) |

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-parsers.txt
```

- 파이썬 3.10 이상에서는 tree-sitter 0.27 묶음이, 3.9 에서는 그 판을 지원하는 마지막 묶음(0.23)이 깔린다. 두 묶음 모두 시험용 프로젝트에서 같은 결과를 낸다(3.9, 3.13, 3.14 에서 확인).
- 저장소의 `.venv` 에 tree-sitter 가 있으면 `atlas.py` 는 그 파이썬으로 스스로 다시 실행한다. 누가 어떤 파이썬으로 부르든 같은 파서로 분석돼야 결과와 캐시가 흔들리지 않기 때문이다(`ATLAS_NO_VENV=1` 로 끈다).
- 문법은 PyPI 의 언어별 패키지(`tree-sitter-java` 등)에 들어 있다. 실행 중에 내려받는 것이 없어 사내 PyPI 미러만으로 설치할 수 있다.
- 설정의 `"parser"`: `"auto"`(기본. 문법이 있으면 tree-sitter, 없으면 내장), `"builtin"`(항상 내장), `"tree-sitter"`(문법이 없으면 멈춘다).
- `auto` 에서 문법이 없는 언어의 시스템(내장 파서도 없는 Go 등)은 건너뛰고 `sync` 출력과 목록표의 `skipped` 에 남긴다.
- 어느 파서로 읽었는지는 `sync` 출력의 묶음마다 나온다. 설치된 파서의 판은 캐시 지문에 들어가므로, 파서를 올리면 그 묶음은 다시 분석된다.

새 언어를 tree-sitter 로 붙일 때 쓰는 것은 명세 하나다. 트리를 훑는 코드는 공용이다.

```python
SITTER_SPECS['go'] = dict(
    grammar='tree_sitter_go', exts=['.go'],
    types={'type_spec': ..., 'type_alias': 'type'},                 # 유닛이 되는 선언
    funcs=['function_declaration', 'method_declaration', 'method_elem'],   # 멤버가 되는 선언
    comments=['comment'], strings=['interpreted_string_literal', 'raw_string_literal'], chars=['rune_literal'],
    kind=sitter_kind, receiver=sitter_go_receiver,                  # 타입 밖에 선언하는 메서드의 소속
    file_unit=True, toplevel_calls=True, extensions=True)
```

명세를 쓰거나 고친 뒤에는 두 파서의 결과를 나란히 비교해 본다(내장 파서가 있는 언어).

```bash
.venv/bin/python tests/parser_parity.py java fixtures/shop/order-service
```

### 언어 어댑터가 할 일 (내장 파서를 직접 쓸 때)

`parse(시스템 id, 파일 경로, 모듈 이름)` 안에서 `load_file` 로 파일을 읽고 `add_unit` 으로 유닛을 등록한 뒤,
멤버를 `dict(n=이름, s=시그니처, a=시작 위치, b=끝 위치, k='func', d=설명)` 으로 붙인다.
프레임워크 의미는 넣지 않는다. `langs/java.py`(중괄호 언어)와 `langs/python.py`(들여쓰기 언어)가 본보기다.

## 설정 파일

```json
{
  "name": "제품 이름",
  "api_hosts": ["api.example.com"],
  "sources": [{"name": "app", "git": "git@host:team/app.git", "branch": "main"},
              {"name": "local", "path": "~/work/other"}],
  "systems": [{"id": "server", "name": "주문 서버", "source": "app", "lang": "java",
               "roots": ["src/main/java"], "tests": [["src/test/java", ".java"]], "db": "orders-db",
               "hosts": ["api.example.com", "order-service"], "prefix": ["/shop"]}],
  "external": [{"id": "erp", "name": "레거시 ERP", "hosts": ["erp.example.com"], "paths": ["/erp/**"], "clients": "Erp\\w*Client"}],
  "infra": [{"id": "web", "kind": "web", "name": "모바일 웹서버", "product": "Nginx", "hosts": ["m.example.com", "dev-m.example.com"],
             "host_info": {"m.example.com": {"env": "운영"}, "dev-m.example.com": {"env": "개발", "note": "사내망"}}, "to": ["was"]},
            {"id": "was", "kind": "was", "name": "주문 WAS", "product": "Tomcat", "hosts": ["10.0.0.5:8080"], "path": ["/shop"], "to": ["server"]}],
  "link": {"twins": [["android", "ios"]], "calls": {"admin-web": ["server"]}, "never": {"admin-web": ["other-server"]}}
}
```

여러 제품을 한 작업 공간에 넣을 때 쓰는 것들이다. 화면의 설정 패널이 같은 값을 고친다.

- `systems[].hosts`: 이 서버에 닿는 주소. 호출에 이 주소가 적혀 있으면 경로가 다른 서버와 겹쳐도 이 서버 안에서만 찾는다. 포트를 안 적으면 어느 포트든 맞고 `*.example.com` 꼴도 된다. 개발·운영·검증 주소를 모두 적어 둔다. 코드가 주소를 실행할 때 고르더라도(`${base()}/x`, 환경별 상수), 그 시스템의 코드에 적힌 주소의 주인이 이 서버 하나면 겹치는 경로의 호출이 이 서버에 붙는다.
- `systems[].prefix`: 게이트웨이가 경로 앞에 붙이는 접두어. `/shop/api/orders` 로 부르는 호출을 이 서버의 `/api/orders` 에 맞춘다.
  여러 서버가 한 주소를 함께 쓰면 모두에 같은 주소를 적고 `prefix` 로 가른다.
- `systems[].database`: 이 서버가 붙는 DB 의 이름(사람이 정한 글자). 두 서버에 같은 글자를 적으면 같은 DB, 다르면 다른 DB 로 보고 "같은 테이블"을 잇거나 끊는다. 접속 주소나 계정은 적지 않는다.
- `external`: 소스 없이 지도에 올리는 시스템(레거시). `hosts`(주소), `paths`(경로 꼴. `*` 는 조각 하나, `**` 는 나머지 전부), `clients`(호출하는 유닛 이름의 정규식) 가운데 하나라도 맞는 호출이 이쪽으로 간다. 시스템마다 유닛 하나가 생기고 우리가 부르는 API 가 멤버가 된다.
- `infra`: 서버 구성. 요청이 서버 코드에 닿기 전에 거치는 웹서버(`web`) · WAS(`was`) · 게이트웨이(`gw`)를 사람이 적는다. `hosts` 는 그 항목의 주소, `to` 는 뒤에 있는 것(다른 항목, 시스템, 레거시의 id), `path` 는 앞에서 붙는 경로(WAS 컨텍스트 경로, 프록시 경로)다.
  항목의 주소로 가는 호출은 `to` 를 따라가 닿는 서버들 안에서만 찾고, `path` 는 `prefix` 처럼 떼고 맞춘다. `to` 가 비어 있으면 레거시처럼 그 항목에서 끝난다. 결과에는 항목마다 시스템 하나와 유닛 하나가 생기고(멤버는 주소), `meta.chains`(맨 앞 항목에서 서버까지의 길)와 `meta.via`(부르는 시스템, 불리는 시스템, 거치는 항목들)가 붙는다.
  어느 길인지는 부르는 시스템의 코드에 그 길 위 항목의 주소가 적혀 있는지로 가린다. 적힌 것이 없으면 그 서버로 들어가는 길이 하나뿐일 때만 그 길로 보고, 서버 자신의 주소(`systems[].hosts`)를 적어 둔 시스템은 거치지 않는 것으로 본다. 풀이는 `atlas.py` 의 `infra_view` 에 있다.
- `services`: 여러 시스템을 한 서비스로 묶는다. `[{"id": "tea", "name": "찻집", "systems": ["tea-app", {"id": "hub", "paths": ["/hub/tea/*"], "modules": ["tea"]}], "color": "#5AD7FF"}]`. 결과는 지도 데이터 머리의 `services` 에 유닛과 멤버의 번호로 풀려 들어간다. 적는 법과 함께 쓰는 서버의 규칙은 [docs/setup.md](../docs/setup.md#서비스-묶음-여러-시스템을-한-서비스로).
- `runtime.results`: HTTP 200 안의 실패를 가르는 결과 코드의 규칙. 적는 법은 [docs/records.md](../docs/records.md#200-안의-실패-결과-코드로-가르기). 실측의 `codes` 에는 `200!E102`(실패) · `200?W7`(모르는 값) · `200~`(값이 없음)으로, 설정에 적지 않은 값은 `200!*` · `200?*` 로 들어간다. 지도의 API 와 맞추지 못한 비정상 요청은 실측의 `lost`(코드 · 경로의 모양 · 닿았을 만한 시스템과 서비스, 알면 받은 주소 `at`. 지도에 없는 마디는 `*`)에, 기록의 기간은 `span` 에, 부른 쪽 가운데 User-Agent 로 어림한 것은 라우트의 `ug` 에 있다(`services` 가 있을 때).
- `host_info`: 주소별 환경(운영·검증·개발 등)과 메모. `systems` · `external` · `infra` 어디에나 붙고, 표시에만 쓴다. 주소 하나는 한 곳에만 둔다(화면의 "주소 묶기"가 옮겨 준다).
  묶어 둔 주소는 결과의 `meta.instances` 에 하나씩 적힌다: `{"host": 주소, "sys": 주인(시스템 · 레거시 · 서버 구성 항목), "to": 그 주소로 온 요청이 닿는 곳, "said": 그 주소를 코드에 적은 시스템들, "env", "note"}`.
  묶어 두지 않은 주소라도 그 주소를 적은 호출이 한 서버로만 갔으면 `"loose": 1` 을 붙여 그 서버의 것으로 적는다. 화면의 "인스턴스별로 보기"가 이것과 실측의 `at` 을 함께 읽는다.
- `link.calls`: 경로가 여러 서버에 맞을 때 고를 서버(앞에 적은 것 먼저). `link.never`: 잇지 않을 서버.

경로가 그대로는 어느 서버와도 맞지 않는 호출은 접두어를 추정해 맞춘다. 호출 앞에 무언가 더 붙었거나(게이트웨이·WAS 의 컨텍스트 경로) 앞부분이 빠진(기준 주소에 경로가 든) 꼴인데, 같은 접두어로 맞는 호출이 셋 이상(또는 그 시스템의 못 맞춘 호출 절반 이상이면서 둘 이상)일 때만 받아들인다. 맞춘 접두어와 시스템별 집계는 `atlas-manifest.json` 의 `summary.diag` 에 남고 `diagnose` 명령과 설정 패널이 보여 준다.

자가 수리(`self_repair`)는 연결 단계에서 일어난다. 엔진이 읽지 못한 자리를 위치까지 내보내고(`ports.unread_sites`), 연결기가 꼴마다 "API 정의로 본다면" · "API 호출로 본다면"을 실제로 연결해 보고 이어지는 호출이 늘어나는 쪽을 받아들인다(셋 이상, 또는 둘 이상이면서 그 꼴의 절반 이상). 받아들인 것은 `summary.auto` 에 남고 규칙 파일은 만들지 않는다. `link.auto_off`(꼴 하나 끄기), `link.ignore_patterns`(목록에서 무시), `self_repair: false`(통째로 끄기)로 조절한다.

호출 대상을 가리는 순서와 근거는 `atlas.py` 의 `resolve_calls` 에 적혀 있다. 끝내 못 가린 호출은 선을 긋지 않고 결과의 `meta.pending` 에 남기고, 지도에 없는 주소로 가는 호출은 `meta.offmap` 에 모은다. `sync` 출력의 "호출 대상:" 줄이 근거별 건수다.

- `ns` 가 같은 시스템들은 한 묶음으로 함께 분석된다(서로 이름을 풀 수 있다).
- `module` 은 폴더 경로를 모듈 이름으로 바꾸는 정규식 치환 목록이다. 없으면 루트 기준 상대 경로를 쓴다.
- `rules` 로 기본에 없는 팩을 켜고, `rules_off` 로 기본 팩을 끈다.

### 사람이 쓴 설명: `atlas-notes.json` (선택)

결과 파일 옆에 두면 화면이 함께 읽는다. `site` 명령도 이 파일이 있으면 묶음에 넣는다.

```json
{
  "notes": {"server:OrderService": {"role": "무엇을 하는 곳", "inp": "받는 것", "how": "처리", "out": "내보내는 곳"}},
  "scenarios": [{"id": "pay-fail", "type": "q", "label": "문의", "q": "결제가 실패해요", "summary": "…",
                 "causes": [{"t": "제목", "d": "설명", "at": "server:PaymentClient#charge"}],
                 "steps": [{"u": "web:api#createOrder", "d": "이 단계에서 일어나는 일"}], "kw": ["payment", "order"]}],
  "alias": {"정기결제": ["subscription", "billing"]},
  "colors": {"server": "#8FA6FF"},
  "columns": [["ios", "android"], ["server"], ["db"]],
  "positions": {"server": [5200, -800]}
}
```

`columns` 는 시스템을 놓을 열을 직접 정한다. 없으면 시스템 사이의 연결 방향(부르는 쪽 → 불리는 쪽)으로 자동 배치한다. `positions` 는 시스템이 놓인 자리다. 화면이 처음 놓은 자리와 사람이 끌어 옮긴 자리를 모두 적어 둔다(`open` 으로 열었을 때. 정적 파일로 올린 화면에서는 그 브라우저에만 저장된다). 적혀 있는 시스템은 그 자리에 그대로 두고, 나중에 추가돼 자리가 없는 시스템만 자동 배치를 따르되 겹치면 아래로 비켜 놓는다. 화면의 `자동 정렬`이 전체를 다시 놓고 이 값을 새로 적는다.

유닛은 `시스템id:유닛이름`, 메서드는 `#메서드이름`, API 는 `@GET /경로` 로 가리킨다. `type` 은 `q`(문의), `fix`(수정 요청), `err`(오류) 중 하나다.

## 오류 기록과 보고서: `doctor` · `report`

- 명령이 예상하지 못한 오류로 멈추면(`SystemExit` 로 알리는 알려진 실수는 제외) 작업 공간의 `atlas-errors.jsonl` 에 한 줄을 남긴다:
  `{"at": "…", "kind": "cli" | "server" | "viewer", "where": "명령 · API 이름", "tool": "커밋", "python": "3.x", "type": "오류 종류", "message": "오류 문구", "frames": [["atlas/atlas.py", 줄, "함수"], …]}`.
  화면에서 난 오류는 `frames` 대신 `stack`(글)으로 온다. 최근 200건만 둔다.
- 로컬 서버의 `/api/client-error` 가 화면의 오류를 받는다(서버를 띄운 동안 40건까지).
- `report` 는 `known_names()` 로 가릴 이름을 모은다: 설정의 시스템 · 소스 · 주소 · 경로, 분석 결과의 유닛 · 모듈 · 파일 · 메서드 · 라우트 · 코드 속 문자열. `redact()` 는 주소, 따옴표 안의 값, 경로(확장자는 남김), 아는 이름 순으로 가린다. 밖에서 온 글(`message`, `stack`)에만 쓰고, 도구가 만든 `frames` 는 그대로 둔다.
- `doctor` 는 작업 공간을 읽지 않는다. 화면 시험용 데이터도 임시 폴더에 `fixtures/shop` 으로 새로 만든다.

## 실측 응답: `ingest`

접속 로그나 앱 쪽 캡처(HAR, 앱이 남긴 JSON 줄)의 요청을 분석해 둔 API(멤버의 `route`)에 맞춰 `atlas-runtime.json` 을 만든다. 화면은 이 파일을 10초마다 다시 읽는다.

```json
{"generated": "2026-11-26T10:00:00", "source": "access.log", "window": "최근 300초", "total": 125, "matched": 120, "abnormal_from": 400,
 "routes": [{"id": "inventory-service:Server", "m": "Reserve", "route": "POST /inventory/reserve", "n": 19, "codes": {"204": 12, "409": 4, "500": 3}, "p95": 1440.0}],
 "unmatched": [["GET /healthz", 5]]}
```

- 맞추는 법: 쿼리 문자열과 호스트를 떼고, 조각 수와 메서드가 같은 라우트 가운데 글자가 그대로 맞는 조각이 가장 많은 것을 고른다(`/orders/recent` 가 `/orders/{id}` 보다 먼저).
- 맞는 라우트가 없는 경로는 값(숫자·긴 식별자)을 가린 모양으로 상위 15개만 남긴다. 많이 남으면 `--strip-prefix` 가 필요하거나, 그 API 를 제공하는 코드가 아직 분석되지 않은 것이다.
- 부르는 쪽을 가려냈으면 라우트마다 `"by": {"mobile": {"200": 3, "500": 1}, "?": {"200": 2}}` 가 붙고(`?` 는 가리지 못한 요청), 맨 위에 `"callers": {"mobile": 4, "?": 2}` 가 생긴다. 하나도 가리지 못했으면 둘 다 없다.
  - 순서: `--from` → 규칙(`--caller '글자꼴=시스템'`, 설정의 `runtime.callers: [{"match": "글자꼴", "system": "id"}]`) → User-Agent 의 종류. 규칙의 글자꼴은 정규식이고 User-Agent 와 구분용 헤더 값에 맞춰 본다.
  - User-Agent 의 종류(브라우저 · Android · iOS · Flutter · 서버 라이브러리)는 그 API 를 코드에서 부르는 시스템(`h` 로 이어진 것) 가운데 같은 종류가 하나일 때만 쓴다. 코드에서 부르는 곳이 없으면, 지도에 그런 종류의 앱·웹이 하나뿐일 때 그것으로 본다.
- 캡처(HAR 이거나 `--capture`)면 `"steps": [{"t": 420, "code": 200, "ms": 41.0, "by": "mobile", "id": "…", "m": "find", "route": "GET /api/orders/{id}"}, {"t": 7200, "code": 200, "shape": "GET /api/coupons"}]` 로 요청의 순서를 남긴다. `t` 는 첫 요청부터의 밀리초, `shape` 는 맞는 API 가 없는 요청이다. 앞의 300건까지만 남기고 전체 수는 `steps_total` 에 적는다.
  - 캡처에서는 맞은 요청이 하나도 없고 설정에도 없는 주소로 간 요청을 뺀다(`"off_hosts": [["주소", 횟수]]`). 맞은 요청이 아예 없으면 빼지 않는다(접두어가 붙었는지 볼 수 있게).
  - HAR 의 구분용 헤더를 보려면 설정에 `"runtime": {"client_header": "X-Client"}` 를 적는다. 그 값은 규칙에 맞춰 보는 데만 쓴다.
- 받은 주소(인스턴스)를 하나라도 알면 라우트마다 `"at": {"api.example.com": {"by": {"mobile": {"200": 3}, "?": {"500": 1}}, "p95": 41.0}, "?": {"by": {"?": {"200": 2}}}}` 가 붙고(주소 → 부르는 쪽 → 코드), 맨 위에 `"instances": {"api.example.com": 4, "?": 2}` 가, 캡처의 단계에는 `"at"` 이 생긴다. `?` 는 주소를 모르는 요청, `*` 는 요청이 적어 따로 적지 않은 주소들이다(요청이 많은 40곳까지만 따로 적는다).
  - 주소는 기록에 적힌 것(JSON 의 `host` · `http_host` · `server_name` · `authority`, 요청 줄의 전체 URL, HAR 의 URL)을 쓴다. 받은 쪽의 주소만 읽고, 보낸 쪽의 주소(IP)는 읽지 않는다.
  - `--instance 주소` 는 주소가 없는 줄을 모두 그 주소가 받은 것으로 보고, `--instance '파일 이름꼴=주소'` 는 그 파일의 줄 전부(주소가 적힌 줄도)를 그 주소의 것으로 본다. 파일 이름꼴은 `was1*.log` 같은 꼴이다.
  - 설정의 `hosts` 에 맞는 주소는 거기 적힌 꼴 하나로 모은다(`dev-*.example.com`, 포트 생략). 맞는 것이 없으면 적힌 그대로 센다.
- 비정상 응답은 셋으로 나눠 센다(`error_kind`): 응답 없음(`0`), 서버 오류(500 이상), 요청 오류(400~499). 결과 파일에는 코드별 횟수만 있고, 종류는 `ingest` 의 출력과 화면이 그것으로 계산한다.
- 화면에서 고른 파일은 로컬 서버의 `POST /api/ingest-file` 로 온다. 본문이 파일 내용이고 이름 · 보낸 쪽 · 받은 주소는 `X-Atlas-Name` · `X-Atlas-From` · `X-Atlas-Instance` 머리말(퍼센트 인코딩)로 온다. 작업 공간의 `atlas-store/upload-*/` 에 잠깐 두고 읽은 뒤 지운다.
- 상태 코드 `0` 은 응답을 받지 못한 요청이다(HAR 의 실패한 요청). 기준과 상관없이 비정상으로 센다.
- **추이**: 읽을 때마다 API 에 맞은 요청을 "시각(1시간 단위, 읽는 컴퓨터의 시간대) × API" 로 세어 작업 공간의 `atlas-store/trend.json` 에 쌓고(`trend_add` · `trend_save`), 화면이 읽는 `atlas-trend.json` 을 다시 만든다(`trend_doc`).
  - 저장소는 `{"v": 1, "sources": {지문: {"read": 읽은 때, "routes": [[유닛 id, 메서드, 라우트]…], "h": {"2026-12-01T09": [[라우트 번호, 요청, 응답 없음, 서버 오류, 요청 오류]…]}, "undated": 시각이 없던 요청 수}}}` 다. 지문은 기록 앞머리 2KB 의 해시이고(`head_fingerprint`), 같은 지문을 다시 읽으면 더하지 않고 바꿔 넣는다. `--follow` 는 그 한 번이 기록 하나이고 30초마다 고쳐 쓴다. 가장 최근 묶음에서 90일(`TREND_DAYS`)보다 오래된 묶음은 버린다.
  - 요약은 `hours`(최근 48시간) · `days`(최근 30일)마다 `{"start": 첫 자리의 시각, "n": 자리 수, "all": [[자리, 요청, 응답 없음, 서버 오류, 요청 오류]…]}`, 오류가 난 적이 있는 API 마다 같은 꼴의 `routes[].h` · `routes[].d`, 그리고 `changes` 다. 요청이 없는 자리는 적지 않는다.
  - `changes` 는 API × 오류 종류마다 최근 24시간(`recent`: [오류, 요청])을 그 전(`before`)과 견준 것이다: `st` 는 `new`(최근에 처음 나타났고 그 전에 정상 요청이 있었다. `clean` 이 그 수) · `first`(견줄 이전 요청이 없다) · `up`(비율 두 배 이상, 3건 이상) · `same` · `down`(절반 이하) · `gone`(최근 요청은 모두 정상) · `idle`(최근 요청 없음), `first` · `last` 는 그 오류를 처음 · 마지막으로 본 시각이다.
  - 시각이 없거나 읽는 때보다 하루 넘게 앞선 줄은 읽은 때의 것으로 넣고 `undated` 에 센다. 쌓는 것은 횟수뿐이다(주소, 부른 쪽, 파일 이름은 들어가지 않는다). 로컬 서버의 `POST /api/trend-clear` 와 `ingest --clear-trend` 가 둘 다 지운다. `site` 는 `atlas-trend.json` 이 있으면 함께 내보낸다.
- **표(CSV)**: 첫 줄이 열 이름이면 표로 읽는다(`csv_columns` · `parse_csv_record`). 구분 글자는 쉼표 · 탭 · 세미콜론이고, 열 이름은 소문자로 바꿔 글자와 숫자만 남긴 뒤 `CSV_KEYS` 와 견준다(끝의 `utc` · `localtime` 은 떼고 견준다).
  - 상태 코드 열과, 경로 열 또는 `GET /x` 꼴이 든 열(`request` · `name` · `operationname`)이 있어야 표로 본다. 메서드가 HTTP 메서드가 아니거나, 상태 코드가 `0` · 세 자리 숫자가 아니거나, 시각 열이 있는데 읽지 못한 줄은 버린다.
  - 건수 열(`count` · `requests` · `requestcount` · `hits` · `cnt`)이 있으면 집계본이다. 사건마다 `n` 이 붙어 실측 요약과 추이가 그만큼 세고, 요약에 `"aggregated": true` 가 붙는다. 걸린 시간 열은 건수 열이 없을 때만 읽는다(밀리초).
  - 시각 열의 이름이 `utc` 로 끝나면 시간대 없는 시각을 UTC 로 읽는다(`parse_time(v, utc=True)`). 부른 쪽 열(`caller` · `client` · `from` · `app`)의 값은 규칙에 맞춰 보고, 맞는 규칙이 없으면 시스템의 id · 이름과 같은지 본다. 받은 주소 열(`host` · `cshost` · `target`)은 `|` 앞까지만 쓴다.
  - 집계본은 추이 저장소에 `"agg": 1` 로 적힌다. 새 집계본을 넣을 때, 먼저 읽은 집계본에 있던 같은 "시각 · API" 칸은 뺀다(`trend_save`). 낱줄 기록과는 견주지 않는다.
- **기록 폴더**(`ingest_folder`): 폴더의 파일을 고친 시각 순으로 하나씩 `ingest_files` 에 넘긴다. 읽은 파일은 `atlas-store/inbox.json` 에 `{"seen": {sha256(앞머리 2KB + 이름)의 앞 20자: [크기, 고친 시각]}}` 로 적고, 같은 값이면 건너뛴다. 폴더에서 사라진 파일은 잊는다. 이름이 `.` · `~` 로 시작하거나 `.part` · `.tmp` · `.crdownload` · `.download` · `.partial` · `.lock` · `.swp` 로 끝나는 파일과 빈 파일은 보지 않는다. `--watch` 는 `--every`(2초 이상)마다 다시 보고, 2초 안에 고쳐진 파일은 다음 차례로 미룬다. 파일 하나가 실패해도 나머지를 읽는다. 폴더는 하나만 받고 `--follow` 와 함께 쓰지 않는다.
- 같은 경로가 여러 서버에 있을 때: 부른 쪽을 알면 그 시스템이 코드에서 부르는 서버의 것을, 모르면 같은 주소(주소가 없는 로그는 그 입력 전체)의 다른 요청이 닿은 서버의 것을 고른다. 그래도 똑같이 맞으면 고르지 않고 `"ambiguous": {"n": 건수, "ex": […]}` 로 적는다. 설정에 앞 경로가 없으면 분석이 추정한 것(`meta.prefixes`)으로도 맞추고 그 수를 `"inferred"` 에 적는다. 서버 구성(`infra`)이나 시스템에 적은 주소로 온 요청은 그 뒤에 있는 서버의 API 에만 맞추고, `path`·`prefix` 는 떼고 맞춘다.
- 형식을 자동으로 못 알아보면 설정 파일에 `"runtime": {"regex": "…", "strip_prefix": ["/v1"]}` 를 적어 두고 쓴다.
- 다른 출처(APM, 게이트웨이 통계)의 숫자를 얹고 싶으면 위 모양의 파일을 직접 만들어 결과 파일 옆에 두면 된다.

## 최근 변경: `atlas-changes.json`

`sync` 는 분석을 마친 뒤 소스마다 `git log --since=30.days.ago --no-merges --relative --name-only` 를 한 번 돌려, 최근 커밋이 건드린 파일을 모은다(`recent_changes`). 읽기만 하고, 실패해도 분석은 끝까지 간다(오류 기록에 `sync:changes` 로 남는다).

```json
{"generated": "2026-12-01T09:00:00", "days": 30, "tz": "+0900", "sources": {"booking": {"git": true, "commits": 2}},
 "commits": [{"t": 1796001600, "h": "a1b2c3d", "s": "커밋 제목 한 줄", "src": "booking", "sys": ["booking-server"], "n": 1}],
 "files": {"booking": {"booking-server/app/routes.py": [0]}}}
```

- `commits` 는 새것부터다. `t` 는 커밋한 시각(epoch 초), `sys` 는 그 커밋이 건드린 시스템(시스템의 `roots` 아래 파일이 있을 때), `n` 은 그 소스 안에서 건드린 파일 수다. 작성자와 바뀐 내용은 읽지 않는다.
- `files` 에는 지도에 유닛으로 올라온 파일만 담는다(소스 → 파일 → `commits` 의 자리, 파일마다 12개까지). 유닛의 `src` · `file` 로 찾는다.
- git 저장소가 아닌 소스는 `"git": false` 로 적는다. 화면은 그런 소스의 코드를 두고 "바뀌지 않았다"고 말하지 않는다.
- 화면은 추이의 `new` · `first` 마다, 처음 나타난 시각의 앞 48시간 ~ 뒤 1시간에 그 요청이 거치는 유닛(멤버의 `c` 를 4단계, `h` 를 2단계까지 따라간다)을 건드린 커밋을 찾는다. `generated` 가 그 시각보다 앞이면 모른다고 알린다.
- 설정에 `"changes": false` 를 적으면 모으지 않고 있던 파일도 지운다. `site` 는 이 파일이 있으면 함께 내보내고, `report` 에는 개수만 나온다. AI 에는 보내지 않는다.

## 여럿이 함께 쓸 때

- **현행화는 한곳에서**: 서버나 CI 에서 `sync` 를 주기적으로(또는 푸시 때) 돌린다. 잠금 파일(`atlas-store/.lock`)이 겹쳐 도는 것을 막는다.
- **git 주소 소스**는 `atlas-store/sources/` 에 전용 복제본을 두고 원격 끝으로 옮긴다. 경로 소스는 읽기만 하고, `--pull` 을 줬을 때만 당겨 온다.
- **접근 토큰은 설정에 적지 않는다.** git 의 자격 증명 도우미나 배포 키를 실행 환경에 둔다. 비밀번호를 물으며 멈추지 않도록 프롬프트는 꺼 둔다.
- **결과 교체는 한 번에**: 임시 파일에 다 쓴 뒤 이름을 바꾼다. 목록표를 마지막에 쓰고, 열려 있는 화면은 1분마다 그것을 보고 "새 버전이 있습니다"를 띄운다.
- **캐시**: 묶음마다 엔진·규칙 버전, 설정, 파일 내용의 해시를 기록한다. 하나라도 바뀐 묶음만 다시 분석하고, 연결 단계는 저장된 접점만으로 다시 맞춘다.
- **접근 제어**는 이 도구가 하지 않는다. `site` 로 만든 폴더를 사내 로그인 뒤에 올린다. 혼자 볼 때는 `open` 을 쓴다(127.0.0.1 에서만 열린다). `python3 -m http.server` 는 기본으로 같은 네트워크의 다른 컴퓨터에도 열리므로 쓰지 않는다.
- **분석 대상의 내용은 도구 저장소에 넣지 않는다.** 설정·결과·캐시·메모·제품 전용 규칙은 작업 공간에만 두고, 커밋 전에 `python3 tests/leak_check.py` 로 확인한다.

## AI 연결: `ai.py`

`open` 으로 띄운 로컬 서버가 화면의 요청(`POST /api/ai`)을 받아 정해 둔 곳으로 넘긴다. 분석(`sync`)은 AI 없이 돌고, 이 모듈은 서버를 띄울 때만 읽는다.

- 설정은 작업 공간의 `atlas-ai.json` 에 둔다(git 제외, 이 사용자만 읽는 권한). 화면의 "AI 연결 설정"(`POST /api/ai-config`)이 고치고, 키는 `/api/state` 로 내주지 않는다(있는지만 알려 준다). 환경 변수 `ATLAS_AI_KEY` 가 있으면 파일의 키보다 먼저 쓴다.
- `provider`: `claude`(Claude API. `base_url` 을 적으면 같은 형식의 게이트웨이), `foundry`(Azure 의 Claude. `resource` 와 배포 이름), `openai`(OpenAI 호환 `…/chat/completions`. `auth` 는 `bearer` 또는 `api-key`).
- `claude` · `foundry` 는 공식 SDK(`anthropic`)로 보낸다. 스트리밍으로 받아 끝난 메시지만 쓰고, 생각 깊이는 `output_config.effort` 로 준다(후보 고르기·유닛 설명은 `low`, 경로 추적은 `medium`). 옛 모델이나 게이트웨이가 선택 항목을 거절하면 빼고 한 번 더 보낸다. `stop_reason` 이 `refusal` 이면 답을 쓰지 않는다.
- `openai` 는 표준 라이브러리로 보낸다. 설치가 필요 없다.
- `max_chars`: 화면이 한 번에 보내는 글의 한도. 유닛 목록이 이보다 길면 화면이 모듈 단계를 먼저 거친다.
- AI 요청은 한꺼번에 셋까지만 받는다. 다른 `/api/…` 와 마찬가지로 토큰과 Host 를 확인한다.

## 알아 둘 한계

- 내장 파서는 주석·문자열 제거와 괄호·들여쓰기 구조에 기댄 근사 분석이다. 매크로, 리플렉션, 의존성 주입 설정처럼 문법에 드러나지 않는 연결은 놓친다.
- Swift, Kotlin, TypeScript/JavaScript 는 아직 내장 파서로만 읽는다. tree-sitter 명세를 더하면 바꿀 수 있지만, 기존 결과와 달라지는 곳을 `tests/parser_parity.py` 로 확인한 뒤에 바꿔야 한다.
- 주소를 변수에 담아 두었다가 다른 줄에서 호출하는 코드(`url := ...; http.Get(url)`)는 TS · JS · Java · Kotlin · Swift · Objective-C 에서만 따라간다(`engine/trace.py`). Go · Python · Dart 에서는 호출과 주소를 잇지 못한다. 다만 `{BASE}/x` · `${BASE}/x` · `$BASE_URL/x` 처럼 문자열 맨 앞에 놓인 이름이 같은 시스템 안의 주소 상수(`BASE = "https://…"`) 하나를 가리키면 그 주소를 붙여 준다.
- 모바일 앱의 호출은 대부분 '경로 문자열 그물'(`client-slash-literal`)로 잡는다. 경로가 문자열로 코드에 적혀 있어야 하므로, 경로를 서버에서 내려받거나 설정 파일·리소스(`strings.xml`, plist)에 둔 앱은 잡지 못한다. 맞지 않은 문자열은 버리지만, 서버 API 와 우연히 같은 문자열이 있으면 선이 생길 수 있다.
- 서버 주소가 코드에 없는 호출(환경 변수, 배포 설정)은 주소 근거 없이 가린다. 경로가 여러 서버에 맞고 다른 근거도 없으면 "확인이 필요한 호출"로 남는다.
- 실측 응답은 접속 로그 수준이다. 서버 안의 어느 메서드에서 실패했는지, 요청 한 건이 시스템 사이를 어떻게 지났는지는 분산 추적 기록이 있어야 알 수 있고 아직 읽지 못한다. 앱 쪽 캡처의 "동작 따라가기"도 앱이 보낸 요청까지만 짚는다.
- 유닛 종류(화면·서비스·저장소 등)는 이름 끝말로 어림한다. 이름 규칙이 다른 팀에서는 종류가 덜 맞을 수 있다(연결에는 영향이 없다).
- 규칙이 없는 프레임워크의 접점은 잡히지 않는다. `sync` 출력의 "호출자 없는 API" 수와 화면의 열린 접점이 빠진 곳을 찾는 실마리다.

## 시험

`fixtures/shop/` 은 Java Spring 서버, Python FastAPI 서비스, Go 재고 서비스, React 웹, Kotlin Retrofit 앱으로 이루어진 작은 시험용 프로젝트다. `fixtures/booking/`(예약 서버와 웹: 쇼핑과 같은 경로의 API 가 있고, 쇼핑의 결제 서버를 함께 쓰며, 소스 없는 레거시 ERP 를 부른다)과 `fixtures/backoffice/`(겹치는 경로만 부르는 관리자 화면)는 여러 제품을 한 지도에 넣는 경우를 시험한다.

```bash
python3 atlas/atlas.py -w shop init
python3 atlas/atlas.py -w shop add fixtures/shop
python3 atlas/atlas.py -w shop sync      # tree-sitter 가 있으면 http 6 · db 2 · msg 1 · ext 1, 없으면 Go 를 건너뛰고 http 3 · db 2 · msg 1
python3 atlas/atlas.py -w shop ingest fixtures/shop/logs/access-nginx.txt   # 시험용 접속 로그: 비정상 14건이 3곳에서 나와야 한다
node tests/viewer-smoke.js code-atlas.html workspaces/shop                  # 그 결과로 화면이 끝까지 그려지는지 (좌표·응답 표시 포함)
.venv/bin/python tests/parser_parity.py java fixtures/shop/order-service    # 내장 파서와 tree-sitter 의 결과가 같은지 (차이 0건)
.venv/bin/python tests/parser_parity.py python fixtures/shop/payment-service
python3 tests/link_check.py                                                 # 여러 제품을 한 지도에: 호출 대상 가리기, 확인 필요, 함께 쓰는 서버, 레거시
python3 tests/screens_check.py                                              # Android 단추 · iOS 화면 전환 · 주석 처리한 코드 · 가리기 · 상자의 상한
python3 tests/server_check.py                                               # 설정 패널이 쓰는 로컬 서버 주소 (토큰·Host 확인 포함)
node tests/ui-check.js /tmp/atlas-ui                                        # 실제 Chrome 으로 시스템 목록·배치 편집·설정 패널을 눌러 본다
python3 tests/leak_check.py                                                 # 분석 대상의 내용이 저장소에 섞이지 않았는지
```

# 런치: CodeAtlas 를 시연해 볼 샘플

사내 점심 사전주문 서비스 "런치"다. CodeAtlas 를 실제처럼 돌려 보려고 만든 **지어낸 프로젝트**이고, 실제 회사나 제품과 관계가 없다.
모바일 앱 둘, 서버 둘, 소스가 없는 레거시 하나로 되어 있고, 서버는 이 컴퓨터에서 실제로 뜬다.

| 폴더 | 무엇 | 지도에서 |
|---|---|---|
| `lunch-ios/` | iOS 앱 (Swift · SwiftUI) | 앱 |
| `lunch-android/` | Android 앱 (Kotlin · Retrofit · Compose) | 앱 |
| `server/order-server/` | 주문 서버 (Spring Boot · JPA · H2). 앱이 부르는 API 17개와 주방 화면용 1개 | 서버 |
| `server/payment-server/` | 결제 서버 (Spring Boot). 주문 서버가 부른다 | 서버 |
| `tools/payroll_stub.py` | 급여공제 시스템을 흉내 낸다. 결제 서버가 부른다 | 레거시로 등록 (소스 없음) |
| `tools/play.py` | 요청 재생기. 앱과 주방 화면이 보내는 요청을 그대로 보낸다 | 넣지 않는다 |

![지도: 앱 둘이 주문 서버를 부르고, 주문 서버는 결제 서버를, 결제 서버는 급여공제(레거시)를 부른다](docs/map.png)

![새로 생긴 오류와 그 무렵 바뀐 코드: 버그가 든 커밋을 넣은 뒤의 화면](docs/new-error.png)

두 그림은 아래 시연 순서를 그대로 따라 한 뒤 찍은 것이다.

API 는 [API.md](API.md) 에 있다. 모델 10개(회원, 매장, 메뉴, 장바구니, 주문, 주문 항목, 결제, 쿠폰, 알림 등)와 주문의 상태 변화(결제됨 → 조리 중 → 수령 대기 → 수령함)가 있다.

## 필요한 것

- JDK 17 이상 (`java -version`)
- 처음 한 번은 인터넷: Gradle 과 Spring Boot 라이브러리를 내려받는다 (`services.gradle.org`, `repo.maven.apache.org`). 회사망에서 막혀 있으면 서버를 띄울 수 없다
- 파이썬 3.9 이상 (재생기와 급여공제 흉내. 맥 기본 파이썬이면 된다)
- 시연에는 앱을 띄우지 않아도 된다. 앱 소스는 지도에 올리려고 넣은 것이고, 요청은 재생기가 대신 보낸다. 앱을 직접 띄워 서버에 붙여 보려면 [앱을 직접 띄워 보기](#앱을-직접-띄워-보기)를 본다

## 1. 시연할 자리 만들기

이 폴더를 저장소 밖으로 복사해 따로 git 저장소로 만든다. "그 무렵 바뀐 코드"를 보려면 커밋이 있어야 하고, 시연하면서 만드는 커밋이 CodeAtlas 저장소에 섞이지 않아야 한다.

```bash
cp -R samples/lunch ~/lunch-poc && cd ~/lunch-poc && git init -q && git add -A && git commit -q -m "처음 올림"
```

## 2. 서버 띄우기

터미널 셋에서 하나씩 띄운다. 모두 `~/lunch-poc` 에서 시작한다.

```bash
python3 tools/payroll_stub.py
```

```bash
cd server && ./gradlew :payment-server:bootRun
```

```bash
cd server && ./gradlew :order-server:bootRun
```

- 주문 서버 `http://localhost:8080`, 결제 서버 `8081`, 급여공제 흉내 `8082`
- DB 는 메모리에 있다. 서버를 다시 띄우면 처음 상태로 돌아간다 (회원 40명: 사번 `E1001` ~ `E1040`, PIN `1234`)
- 접속 로그는 `server/order-server/logs/access_log.날짜.log` 에 쌓인다 (Tomcat 이 남기는 combined 형식)
- 비정상 응답(400 이상)의 요청과 응답은 `server/order-server/logs/detail/exchange.날짜.jsonl` 에 한 줄씩 쌓인다 (결제 서버도 같다. PIN 같은 비밀 값은 가리고 남긴다)

## 3. 요청 보내기

```bash
python3 tools/play.py --minutes 5 --users 8
```

손님 8명이 5분 동안 로그인 → 메뉴 보기 → 담기 → 주문 → 수령을 되풀이한다. 평소에도 늘 나는 오류가 조금 섞인다: 틀린 PIN(401), 만료된 토큰(401), 없는 주문(404), 준비 전 수령(409), 쓸 수 없는 쿠폰(422).

## 4. CodeAtlas 로 보기

CodeAtlas 저장소에서 한다.

```bash
python3 atlas/atlas.py -w lunch init
python3 atlas/atlas.py -w lunch add ~/lunch-poc
python3 atlas/atlas.py -w lunch sync
python3 atlas/atlas.py -w lunch open
```

- 지도에 앱 둘과 서버 둘이 올라오고, 앱 → 주문 서버 → 결제 서버로 선이 이어진다.
- **레거시 등록**: 왼쪽 위에 "지도에 없는 주소로 가는 호출"이 뜬다(결제 서버가 부르는 `payroll.lunch.example`). 설정 패널에서 "급여공제"라는 이름으로 등록하고 다시 분석하면 점선 상자로 올라온다.
- **주소 묶기**: 앱 코드에는 개발 주소와 운영 주소(`lunch-api.example.com`)가 적혀 있다. "서버 주소 묶기"에서 둘을 주문 서버에 묶으면 "인스턴스별로 보기"에 나뉘어 나온다.

실측을 얹는다. 폴더를 가리켜 두면 새로 쌓이는 로그를 알아서 읽는다.

```bash
python3 atlas/atlas.py -w lunch ingest ~/lunch-poc/server/order-server/logs --watch
```

## 5. 시연 순서

**한 줄로 바꾸기.** 아래 ② ~ ④ 의 상황은 시연 전환기로도 만든다. 서버 셋을 터미널 없이 띄워 두고, 상황마다 달라지는 서버만 다시 띄운다. 상황은 한 번에 하나다.

```bash
python3 tools/demo.py up
```

| 명령 | 상황 | 앱에서 보이는 것 |
|---|---|---|
| `demo.py case bug` | ② 코드를 고쳐서 생긴 오류 (버그 커밋을 넣고 주문 서버를 다시 띄운다) | 쿠폰 없이 주문하면 `500` |
| `demo.py case card-limit` | ③ 설정을 바꿔서 생긴 오류 (카드 하루 한도 9,000원) | 카드로 주문하다 한도를 넘는 순간부터 `502` |
| `demo.py case payroll` | ④ 레거시가 불안정할 때 (급여공제가 절반을 거절) | 급여공제로 결제한 주문만 절반쯤 `502` |
| `demo.py case payment-down` | 뒤쪽 서버가 죽었을 때 (결제 서버를 내린다) | 결제가 필요한 주문이 모두 `502`. 주문 서버의 앱 로그에 결제 클라이언트의 경고가 남는다 |
| `demo.py case normal` | 정상으로 되돌린다 (버그 커밋도 되돌린다) | |
| `demo.py restart` | 지금 상황 그대로 모두 다시 띄운다 | DB 가 처음 상태로 돌아간다 (품절과 주문 내역이 지워진다) |
| `demo.py status` · `demo.py down` | 떠 있는 것과 지금 상황 보기 · 모두 내리기 | |

- `bug` 는 시연할 자리의 git 에 커밋을 만든다. 그래서 저장소 밖으로 복사한 자리(1번)에서만 된다.
- 주문 서버를 다시 띄우는 상황(`bug` · `restart`)에서는 앱이 다시 로그인해야 한다.
- 서버의 콘솔 출력은 `server/<서버>/logs/console.out` 에 이어 적힌다. 앱 로그로 읽히려면 이 파일을 가리킨다.

**① 평소를 만든다.** 추이는 견줄 "평소"가 있어야 한다. 지난 이틀 치 접속 로그를 같은 형식으로 지어내 로그 폴더에 넣는다(서버를 부르지 않는다. 지어낸 기록이다).

```bash
python3 tools/play.py --history 2 --out server/order-server/logs
```

**② 코드를 고쳐서 생긴 오류.** 버그가 든 변경을 커밋하고 주문 서버를 다시 띄운 뒤 요청을 보낸다.

```bash
git apply tools/demo/coupon-zero.patch && git commit -q -am "주문: 쿠폰 번호 0 은 쿠폰 없음으로 본다"
```

- 주문 서버를 `Ctrl+C` 로 내리고 다시 `./gradlew :order-server:bootRun`, 그다음 `python3 tools/play.py`
- 쿠폰 없이 주문하면 `500` 이 난다. CodeAtlas 에서 `sync` 를 한 번 돌리면(새 커밋을 읽는다) 추이에 **`POST /api/orders` · 서버 오류 · 새로 생김**이 뜨고, 그 줄에 **그 무렵 바뀐 코드**로 방금 커밋이 붙는다.
- 되돌리기: `git revert --no-edit HEAD` 하고 주문 서버를 다시 띄운다.

**③ 설정을 바꿔서 생긴 오류.** 코드는 그대로 두고 결제 서버의 카드 한도만 낮춰 다시 띄운다.

```bash
cd server && ./gradlew :payment-server:bootRun --args='--lunch.payment.card-daily-limit=9000'
```

- 사원증 카드로 두 번째 주문부터 결제가 거절돼 주문이 `502` 로 끝난다. 추이에는 새로 생긴 오류로 뜨지만 "그 앞 48시간 동안 이 길의 코드는 바뀌지 않았습니다"가 붙는다. 코드가 아니라 설정 · 배포 · 뒤쪽 시스템을 볼 차례라는 뜻이다.

**④ 레거시가 불안정할 때.** 급여공제 흉내를 내리고 거절 비율을 줘서 다시 띄운다.

```bash
python3 tools/payroll_stub.py --fail 0.5
```

- 급여공제로 결제한 주문만 절반쯤 `502` 가 난다. 결제 서버의 로그(`server/payment-server/logs`)를 함께 읽히면 결제 서버 쪽에서도 보인다.

**④-2 어떤 값으로 불렀을 때 실패했는지.** 접속 로그에는 본문이 없다. 서버가 따로 남긴 상세 로그를 값으로 읽힌다(건수에는 더하지 않는다).

```bash
python3 atlas/atlas.py -w lunch ingest ~/lunch-poc/server/order-server/logs/access_log.*.log ~/lunch-poc/server/payment-server/logs/access_log.*.log \
  --values-from ~/lunch-poc/server/order-server/logs/detail/exchange.*.jsonl --values-from ~/lunch-poc/server/payment-server/logs/detail/exchange.*.jsonl
```

- 왼쪽 위의 "비정상 응답 위치 보기 · 요청·응답 값 N건"을 누르면, `POST /api/orders` 줄 아래에 `502` 가 한 줄씩 나온다. 누르면 앱이 보낸 요청(`payMethod` · `couponId` · `pickupTime`)과 받은 응답(`PAYMENT_FAILED`)이 펴진다.
- 같은 목록의 `POST /pay/approvals` 줄 아래에는 그 뒤에서 난 일이 보인다: ③에서는 `402 PAYMENT_DECLINED · 하루 한도를 넘어 승인할 수 없습니다`. 앱에는 "결제에 실패했습니다"만 가므로, 한도 때문이라는 것은 여기서만 알 수 있다.
- 틀린 PIN 으로 로그인하면 요청의 `pin` 은 로그에 `***` 로 남고 화면에는 `‹가림›` 으로 나온다. 서버의 필터(`common/ExchangeLogFilter.java`)가 남기기 전에 가리고, CodeAtlas 가 읽을 때 한 번 더 가린다.

**⑤ 서버가 죽었을 때 (응답 없음).** 서버의 접속 로그에는 받지 못한 요청이 남지 않는다. 앱 쪽에서 본 기록을 남기게 하고 주문 서버를 내린다.

```bash
python3 tools/play.py --capture app.jsonl
```

```bash
python3 atlas/atlas.py -w lunch ingest ~/lunch-poc/app.jsonl --capture
```

**⑥ 문의를 추적한다.** AI 를 붙였다면 검색창에 문의를 그대로 적는다. 예: "결제는 됐다고 뜨는데 주문 내역에 안 보여요", "쿠폰을 넣으면 주문이 안 돼요". 샘플은 지어낸 코드라 구조 정보가 밖으로 나가도 되지만, 회사 컴퓨터에서 외부 AI 를 써도 되는지는 따로 확인한다.

## 앱을 직접 띄워 보기

시연에는 필요 없다. 앱이 실제로 서버와 주고받는지 보고 싶을 때 한다. iOS 는 빌드해 시뮬레이터에서 로그인 → 메뉴 담기 → 주문까지 해 봤고, 그 요청이 지도에 "런치 iOS"의 것으로 올라오는 것을 확인했다(Xcode 27.1, iOS 18.4 시뮬레이터). **Android 는 해 보지 않았다.** 그쪽은 소스가 그렇게 짜여 있다는 것이지 돌려 본 결과가 아니다.

서버 셋을 먼저 띄운다(2번). 로그인은 사번 `E1001` ~ `E1040`, PIN `1234` 다.

**iOS (Xcode).** Xcode 프로젝트는 `lunch-ios/project.yml` 로 만든다([XcodeGen](https://github.com/yonaskolb/XcodeGen) 이 필요하다: `brew install xcodegen`).

```bash
cd lunch-ios && xcodegen generate && open Lunch.xcodeproj
```

시뮬레이터를 고르고 Debug 구성으로 실행한다. 디버그 빌드는 `http://localhost:8080` 을 부르고, 시뮬레이터의 `localhost` 는 이 맥이다. 실제 기기에서는 `localhost` 가 기기 자신이라 붙지 않는다.

앱은 수령 시간을 점심 시간대(11:30 ~ 13:30)에서만 고르게 한다. iOS 의 디버그 빌드는 밤(23:50)까지 고를 수 있게 해 두어 오후에도 주문해 볼 수 있다. Android 앱은 그렇게 해 두지 않았다.

XcodeGen 을 쓰지 않으려면 손으로 만든다.

1. Xcode 에서 iOS App 프로젝트를 새로 만든다 (Interface 는 SwiftUI, 최소 iOS 16).
2. 새 프로젝트에 저절로 생긴 Swift 파일 둘(앱 시작점과 첫 화면)을 지운다. 시작점(`@main`)은 `Lunch/App/LunchApp.swift` 에 있다.
3. `lunch-ios/Lunch/` 아래의 폴더 여섯(`App` · `Models` · `Networking` · `Stores` · `Features` · `Support`)을 프로젝트에 넣는다. `Info.plist` 와 `Package.swift` 는 넣지 않는다.
4. 타깃의 Info 에 `NSAppTransportSecurity` › `NSAllowsLocalNetworking` = `YES` 를 더한다. `http://` 로 붙기 때문이다 (샘플의 `Info.plist` 에 적어 둔 값이다).
5. 시뮬레이터에서 Debug 구성으로 실행한다.

**Android (Android Studio).** 빌드해 본 적이 없는 소스라 컴파일 오류가 날 수 있다.

1. Android Studio 로 `lunch-android/` 를 연다. Gradle wrapper 가 들어 있지 않아 Android Studio 가 쓸 Gradle 을 고르게 된다 (Android Gradle Plugin 8.5.2 는 Gradle 8.7 이상이 필요하다).
2. 에뮬레이터에서 debug 로 실행한다. 디버그 빌드는 `http://10.0.2.2:8080` 을 부른다. 에뮬레이터에서는 이 주소가 맥의 `localhost` 다. 실제 기기에서는 붙지 않는다.

**통신이 됐는지 보기.** 앱에서 로그인하고 메뉴를 담아 주문한 뒤 주문 서버의 접속 로그를 본다. 재생기를 끄고 보면 앱이 보낸 줄만 남는다.

```bash
tail -f server/order-server/logs/access_log.*.log
```

줄 끝의 User-Agent 로 누가 보냈는지 가린다. iOS 앱은 `앱 이름/빌드 번호 CFNetwork/… Darwin/…`, Android 앱은 `okhttp/…` 로 찍힌다. 이 로그를 `ingest` 로 읽히면 지도에 앱별로 나뉘어 올라온다.

## 알아 둘 것

- 재생기는 앱을 흉내 낼 뿐이다. 앱 소스가 실제로 그 요청을 보내는지는 정적 분석(지도의 선)으로만 이어져 있다.
- iOS 앱은 시뮬레이터에서 로그인 · 매장 · 메뉴 · 장바구니 · 주문 화면까지 눌러 봤다. 주문 내역 · 쿠폰 · 알림 화면은 눌러 보지 않았다. Android 소스는 빌드해 보지 않았다(이름과 참조가 맞는지만 확인했다).
- 서버는 Spring Boot 3.5 · Gradle 8.14 · JDK 24 에서 빌드하고 띄워 봤다. JDK 17 과 21 에서는 돌려 보지 않았다(컴파일 대상은 17 이다).
- `--history` 가 만든 로그는 지어낸 것이다. 실제 서버가 남긴 오늘 로그와 형식만 같다.
- 결제 수단은 둘이다: 사원증 카드(하루 한도 안에서 승인), 급여공제(급여공제 시스템에 공제를 올린다). 쿠폰 코드는 `WELCOME1000` · `SALAD500` · `RAINYDAY`.
- 주방 화면의 소스는 없다. 주방 화면용 API(`POST /api/staff/orders/{orderId}/status`)는 지도에서 "부르는 곳 없는 API"로 나오고, 실측에서는 가리지 못한 요청으로 잡힌다.

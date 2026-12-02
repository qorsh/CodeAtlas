# 런치 iOS

사내 점심 사전주문 서비스 "런치"의 iOS 앱 소스다. 코드 시각화 도구의 시연용으로 지어낸 샘플이며, 실제 회사나 제품과 관계가 없다. 배포할 수 있는 상태가 아니다 (Xcode 프로젝트, 아이콘, 서명 설정이 없다).

앱은 주문 서버의 API 1~17번만 부른다. 규약은 [`../API.md`](../API.md) 에 있다. 매장 주방용 API(18번), 결제 서버, 급여공제는 부르지 않는다.

## 폴더

```
Package.swift        타입 검사용 SwiftPM 패키지 (의존성 없음)
Lunch/
  Info.plist         앱 이름 · 버전 (SwiftPM 대상에서는 뺀다)
  App/               시작점, 빌드별 설정, 공용 객체 모음, 화면 이동 상태, 최상위 화면
  Models/            서버와 주고받는 값 (JSON 의 이름과 속성 이름이 같다)
  Networking/        APIClient 와 영역별 API (Auth · Store · Cart · Order · Coupon · Notification)
  Stores/            여러 화면이 함께 보는 상태 (토큰, 로그인, 장바구니)
  Features/          화면별 View 와 ViewModel
  Support/           오류 문구, 금액 · 시각 표기, 공용 화면 조각
```

호출은 `View → ViewModel → (Store) → …API → APIClient` 순서로 내려간다. 경로는 영역별 API 파일에 문자열로 적혀 있다.

## 서버 주소

`App/AppConfig.swift` 에 있다. 디버그 빌드는 `http://localhost:8080`, 릴리스 빌드는 `https://lunch-api.example.com` 을 쓴다.

## 타입 검사

SwiftUI 와 Foundation 만 쓰므로 macOS 에서 그대로 빌드된다.

```
swift build
```

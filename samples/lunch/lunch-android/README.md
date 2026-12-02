# 런치 Android

사내 점심 사전주문 서비스 "런치"의 Android 앱이다. 코드 시각화 도구의 예시로 쓰려고 지어낸 프로젝트이고, 실제 회사나 제품과 관계가 없다. 사번 · 이름 · 서버 주소도 모두 지어낸 값이다.

- 서버 API 규약은 한 단계 위의 `API.md` 에 있다. 앱은 주문 서버의 1~17번만 부른다. 주방 화면용 18번, 결제 서버, 급여공제는 부르지 않는다.
- Kotlin · Jetpack Compose · Retrofit 2(suspend 함수) · OkHttp · kotlinx.serialization · ViewModel + StateFlow 로 짰다. DI 프레임워크는 쓰지 않고 `AppContainer` 가 손으로 엮는다.
- **여기서는 빌드하지 않았다.** Android SDK 없이 소스만 쓴 것이라 컴파일과 실행을 확인하지 않았다. Gradle wrapper(스크립트와 jar)도 넣지 않았다.

## 폴더

```
lunch-android/
  settings.gradle.kts, build.gradle.kts, gradle.properties
  app/
    build.gradle.kts                  applicationId com.example.lunch, versionName 1.4.0
    src/main/AndroidManifest.xml
    src/main/res/values/strings.xml   화면 문구 전부 (오류 문구는 error_*)
    src/main/java/com/example/lunch/
      LunchApplication.kt             Application 과 AppContainer(의존성 묶음)
      LunchActivity.kt                 하나뿐인 액티비티
      config/ApiConfig.kt             서버 주소. 디버그 빌드는 개발 서버, 그 밖은 운영 서버
      data/model/                     서버가 주고받는 모델. 이름이 JSON 필드 이름과 같다
      data/remote/                    LunchApi(Retrofit, 1~17번), 요청 · 응답 DTO, AuthInterceptor,
                                      ApiError · ApiException · ApiErrorConverter, NetworkModule
      data/local/TokenStore.kt        로그인 토큰 (SharedPreferences)
      data/repository/                영역별 저장소: Auth, Store, Cart, Order, Coupon, Notification
      ui/login, stores, menu, cart, checkout, orders, coupons, notifications
                                      화면(Composable) 하나에 뷰모델 하나
      ui/navigation/                  NavHost 와 화면 경로, 아래쪽 탭
      ui/common/                      오류 문구 고르기, 금액 · 시각 표시, 함께 쓰는 화면 조각, 테마
```

## 호출이 흐르는 길

화면 → 뷰모델 → 저장소 → `LunchApi` → 주문 서버 순서다. 뷰모델은 `LunchApi` 를 직접 부르지 않는다.

| 화면 | 뷰모델 | 부르는 API (API.md 의 번호) |
|---|---|---|
| 로그인 | `LoginViewModel` | 1 |
| 매장 | `StoresViewModel` | 2, 3, 6 |
| 메뉴 목록 | `MenuListViewModel` | 3(매장 이름을 모를 때만), 4, 7 |
| 메뉴 상세 | `MenuDetailViewModel` | 5, 7 |
| 장바구니 | `CartViewModel` | 6, 7, 8 |
| 결제 | `CheckoutViewModel` | 6, 9, 14 |
| 주문 내역 | `OrderListViewModel` | 10 |
| 주문 상세 | `OrderDetailViewModel` | 11, 12, 13 |
| 쿠폰 | `CouponsViewModel` | 14, 15 |
| 알림 | `NotificationsViewModel` | 16, 17 |

## 오류를 다루는 곳

- 2xx 가 아닌 응답의 `{code, message}` 는 `ApiErrorConverter` 가 `ApiException` 으로 바꾼다. 저장소 밖으로는 `IOException`(그 가운데 `ApiException`)만 나간다.
- `code` 를 화면 문구로 바꾸는 곳은 `ui/common/ErrorMessages.kt` 하나다.
- `401` 은 `AuthInterceptor` 가 받아 토큰을 지운다. 세션 상태가 바뀌면 `LunchNavHost` 가 어느 화면에서든 로그인 화면으로 보낸다.
- `409 SOLD_OUT` 은 담을 때(메뉴 목록 · 상세 · 장바구니)와 주문할 때(결제) 문구를 보이고 메뉴 목록을 다시 받게 한다(`StoreRepository.invalidateMenus`).
- `502 PAYMENT_FAILED` 는 결제 화면에서 문구와 함께 "다시 결제하기"를 보인다. 주문 취소에서 나면 문구만 보인다.
- `409 ORDER_NOT_CANCELLABLE` · `409 ORDER_NOT_READY` 는 주문 상세에서 문구를 보이고 주문을 다시 받는다.
- `422 COUPON_NOT_USABLE` 은 결제 화면에서 고른 쿠폰을 풀고 쿠폰을 다시 받는다.

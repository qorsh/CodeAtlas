# 런치: API 규약

사내 점심 사전주문 서비스 "런치"의 서버 API 다. 지어낸 서비스이고, 실제 회사나 제품과 관계가 없다.

- 주문 서버: `http://localhost:8080` (운영 주소로는 `https://lunch-api.example.com` 을 쓴다고 해 둔다)
- 결제 서버: `http://localhost:8081` (주문 서버만 부른다. 앱은 부르지 않는다)
- 급여공제: 소스가 없는 레거시. 결제 서버가 부른다 (`/payroll/...`)
- 요청 · 응답의 본문은 JSON 이고 이름은 camelCase 다. 시각은 `2026-12-02T11:42:10`, 날짜는 `2026-12-31`, 시간은 `12:10` 꼴이다. 금액은 원 단위 정수다.
- 로그인 말고는 모두 `Authorization: Bearer <토큰>` 이 있어야 한다. 없거나 만료됐으면 `401`.
- 오류 응답의 본문은 늘 `{"code": "SOLD_OUT", "message": "품절된 메뉴입니다."}` 꼴이다. 앱은 `code` 로 가려 화면 문구를 정한다.

## 모델

```
Member        id, name, employeeNo, department, points
Store         id, name, location, open, closesAt
MenuItem      id, storeId, name, category, price, soldOut, remaining            (상세에는 description, calories 가 더 있다)
Cart          items: [CartItem], totalPrice
CartItem      id, menuId, menuName, unitPrice, quantity
Order         id, status, storeName, items: [OrderItem], totalPrice, discount, paidAmount, payMethod, paymentId, pickupNumber, pickupTime, orderedAt
OrderItem     menuId, menuName, unitPrice, quantity
OrderSummary  id, status, storeName, paidAmount, pickupNumber, orderedAt
Coupon        id, name, discount, minOrderPrice, expiresOn, used
Notification  id, type, title, body, orderId, read, createdAt
```

- `Order.status`: `PAID`(결제됨) → `PREPARING`(조리 중) → `READY`(수령 대기) → `PICKED_UP`(수령함). `CANCELLED`(취소)는 `PAID` 에서만 갈 수 있다.
- `payMethod`: `CARD`(사원증 카드) · `PAYROLL`(급여공제)
- `Notification.type`: `ORDER_PAID` · `ORDER_READY` · `ORDER_CANCELLED` · `COUPON_ISSUED`

## 주문 서버

| # | 메서드 · 경로 | 요청 본문 | 응답 | 오류 (`상태 코드 code`) |
|---|---|---|---|---|
| 1 | `POST /api/auth/login` | `{"employeeNo", "pin"}` | `200 {"token", "expiresAt", "member": Member}` | `401 LOGIN_FAILED` |
| 2 | `GET /api/me` | | `200 Member` | |
| 3 | `GET /api/stores` | | `200 [Store]` | |
| 4 | `GET /api/stores/{storeId}/menus` | | `200 [MenuItem]` | `404 STORE_NOT_FOUND` |
| 5 | `GET /api/menus/{menuId}` | | `200 MenuItem`(상세) | `404 MENU_NOT_FOUND` |
| 6 | `GET /api/cart` | | `200 Cart` | |
| 7 | `POST /api/cart/items` | `{"menuId", "quantity"}` | `201 Cart` | `400 INVALID_QUANTITY` · `404 MENU_NOT_FOUND` · `409 SOLD_OUT` |
| 8 | `DELETE /api/cart/items/{itemId}` | | `200 Cart` | `404 CART_ITEM_NOT_FOUND` |
| 9 | `POST /api/orders` | `{"payMethod", "couponId"(없으면 null), "pickupTime"}` | `201 Order` | `400 EMPTY_CART` · `409 SOLD_OUT` · `422 COUPON_NOT_USABLE` · `502 PAYMENT_FAILED` |
| 10 | `GET /api/orders` | | `200 [OrderSummary]` (새것부터) | |
| 11 | `GET /api/orders/{orderId}` | | `200 Order` | `404 ORDER_NOT_FOUND` |
| 12 | `POST /api/orders/{orderId}/cancel` | | `200 Order` | `404 ORDER_NOT_FOUND` · `409 ORDER_NOT_CANCELLABLE` · `502 PAYMENT_FAILED` |
| 13 | `POST /api/orders/{orderId}/pickup` | | `200 Order` | `404 ORDER_NOT_FOUND` · `409 ORDER_NOT_READY` |
| 14 | `GET /api/coupons` | | `200 [Coupon]` | |
| 15 | `POST /api/coupons/redeem` | `{"code"}` | `201 Coupon` | `404 COUPON_CODE_NOT_FOUND` · `409 COUPON_ALREADY_REDEEMED` |
| 16 | `GET /api/notifications` | | `200 [Notification]` (새것부터) | |
| 17 | `POST /api/notifications/{notificationId}/read` | | `204` | `404 NOTIFICATION_NOT_FOUND` |
| 18 | `POST /api/staff/orders/{orderId}/status` | `{"status"}` | `200 Order` | `403 STAFF_ONLY` · `404 ORDER_NOT_FOUND` · `409 INVALID_STATUS_CHANGE` |

- 1~17 은 앱(iOS · Android)이 부른다. 18 은 매장의 주방 화면이 부르고(`X-Staff-Key` 머리말), 그 화면의 소스는 이 샘플에 없다.
- 9 는 장바구니에 담긴 것을 주문으로 만든다: 품절 확인 → 쿠폰 확인 → 결제 서버에 승인 요청 → 주문 저장 → 장바구니 비우기 → 알림 만들기.

예: 주문하기

```
POST /api/orders
{"payMethod": "CARD", "couponId": 3, "pickupTime": "12:10"}

201
{"id": 101, "status": "PAID", "storeName": "한식 코너",
 "items": [{"menuId": 11, "menuName": "제육덮밥", "unitPrice": 6500, "quantity": 1}],
 "totalPrice": 6500, "discount": 1000, "paidAmount": 5500, "payMethod": "CARD", "paymentId": "P-20261202-0001",
 "pickupNumber": "A-017", "pickupTime": "12:10", "orderedAt": "2026-12-02T11:42:10"}
```

## 결제 서버

| 메서드 · 경로 | 요청 본문 | 응답 | 오류 |
|---|---|---|---|
| `POST /pay/approvals` | `{"orderRef", "employeeNo", "amount", "method"}` | `201 {"paymentId", "status": "APPROVED", "approvedAt"}` | `400 INVALID_AMOUNT` · `402 PAYMENT_DECLINED` · `502 PAYROLL_UNAVAILABLE` |
| `POST /pay/approvals/{paymentId}/cancel` | | `200 {"paymentId", "status": "CANCELLED"}` | `404 PAYMENT_NOT_FOUND` · `409 ALREADY_CANCELLED` |
| `GET /pay/approvals/{paymentId}` | | `200 {"paymentId", "orderRef", "amount", "method", "status", "approvedAt"}` | `404 PAYMENT_NOT_FOUND` |

`method` 가 `PAYROLL` 이면 결제 서버가 급여공제(레거시)를 부른다.

## 급여공제 (레거시, 소스 없음)

| 메서드 · 경로 | 요청 본문 | 응답 |
|---|---|---|
| `POST /payroll/deductions` | `{"employeeNo", "amount", "memo"}` | `201 {"deductionId", "accepted": true}` |
| `DELETE /payroll/deductions/{deductionId}` | | `204` |

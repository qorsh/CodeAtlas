package com.example.lunch.order.coupon;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 이미 썼거나, 기한이 지났거나, 최소 주문 금액에 못 미친다. */
@ResponseStatus(HttpStatus.UNPROCESSABLE_ENTITY)
public class CouponNotUsableException extends ApiException {
    public CouponNotUsableException() {
        super(HttpStatus.UNPROCESSABLE_ENTITY, "COUPON_NOT_USABLE", "이 주문에는 쓸 수 없는 쿠폰입니다.");
    }
}

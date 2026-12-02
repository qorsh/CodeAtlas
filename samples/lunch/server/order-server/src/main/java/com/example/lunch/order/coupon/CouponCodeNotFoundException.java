package com.example.lunch.order.coupon;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 등록하려는 쿠폰 코드가 없다. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class CouponCodeNotFoundException extends ApiException {
    public CouponCodeNotFoundException() {
        super(HttpStatus.NOT_FOUND, "COUPON_CODE_NOT_FOUND", "없는 쿠폰 코드입니다.");
    }
}

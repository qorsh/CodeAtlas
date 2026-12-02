package com.example.lunch.order.coupon;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 같은 코드를 두 번 등록하려 했다. */
@ResponseStatus(HttpStatus.CONFLICT)
public class CouponAlreadyRedeemedException extends ApiException {
    public CouponAlreadyRedeemedException() {
        super(HttpStatus.CONFLICT, "COUPON_ALREADY_REDEEMED", "이미 등록한 쿠폰입니다.");
    }
}

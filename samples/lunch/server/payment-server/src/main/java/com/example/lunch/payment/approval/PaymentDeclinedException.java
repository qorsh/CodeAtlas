package com.example.lunch.payment.approval;

import com.example.lunch.payment.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 사원증 카드의 하루 한도를 넘었다. */
@ResponseStatus(HttpStatus.PAYMENT_REQUIRED)
public class PaymentDeclinedException extends ApiException {
    public PaymentDeclinedException() {
        super(HttpStatus.PAYMENT_REQUIRED, "PAYMENT_DECLINED", "하루 한도를 넘어 승인할 수 없습니다.");
    }
}

package com.example.lunch.order.payment;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 결제 서버가 거절했거나 응답하지 않았다. */
@ResponseStatus(HttpStatus.BAD_GATEWAY)
public class PaymentFailedException extends ApiException {
    public PaymentFailedException() {
        super(HttpStatus.BAD_GATEWAY, "PAYMENT_FAILED", "결제에 실패했습니다. 잠시 후 다시 시도해 주세요.");
    }
}

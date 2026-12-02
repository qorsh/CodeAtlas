package com.example.lunch.payment.approval;

import com.example.lunch.payment.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 없는 결제 번호. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class PaymentNotFoundException extends ApiException {
    public PaymentNotFoundException() {
        super(HttpStatus.NOT_FOUND, "PAYMENT_NOT_FOUND", "결제 내역을 찾을 수 없습니다.");
    }
}

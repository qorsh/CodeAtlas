package com.example.lunch.payment.approval;

import com.example.lunch.payment.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 금액이 0 이하다. */
@ResponseStatus(HttpStatus.BAD_REQUEST)
public class InvalidAmountException extends ApiException {
    public InvalidAmountException() {
        super(HttpStatus.BAD_REQUEST, "INVALID_AMOUNT", "결제 금액이 올바르지 않습니다.");
    }
}

package com.example.lunch.payment.approval;

import com.example.lunch.payment.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 취소된 결제를 다시 취소하려 했다. */
@ResponseStatus(HttpStatus.CONFLICT)
public class AlreadyCancelledException extends ApiException {
    public AlreadyCancelledException() {
        super(HttpStatus.CONFLICT, "ALREADY_CANCELLED", "이미 취소된 결제입니다.");
    }
}

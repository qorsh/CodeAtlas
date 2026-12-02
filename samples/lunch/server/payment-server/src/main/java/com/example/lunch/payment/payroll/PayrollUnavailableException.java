package com.example.lunch.payment.payroll;

import com.example.lunch.payment.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 급여공제(레거시)가 거절했거나 응답하지 않았다. */
@ResponseStatus(HttpStatus.BAD_GATEWAY)
public class PayrollUnavailableException extends ApiException {
    public PayrollUnavailableException() {
        super(HttpStatus.BAD_GATEWAY, "PAYROLL_UNAVAILABLE", "급여공제 시스템이 응답하지 않습니다.");
    }
}

package com.example.lunch.order.store;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 남은 수량이 주문 수량보다 적다. */
@ResponseStatus(HttpStatus.CONFLICT)
public class SoldOutException extends ApiException {
    public SoldOutException() {
        super(HttpStatus.CONFLICT, "SOLD_OUT", "품절된 메뉴입니다.");
    }
}

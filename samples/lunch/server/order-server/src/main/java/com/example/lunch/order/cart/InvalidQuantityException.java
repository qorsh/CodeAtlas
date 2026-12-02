package com.example.lunch.order.cart;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 담는 수량이 범위를 벗어났다. */
@ResponseStatus(HttpStatus.BAD_REQUEST)
public class InvalidQuantityException extends ApiException {
    public InvalidQuantityException() {
        super(HttpStatus.BAD_REQUEST, "INVALID_QUANTITY", "수량은 1개 이상 10개 이하로 담을 수 있습니다.");
    }
}

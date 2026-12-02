package com.example.lunch.order.cart;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 빈 장바구니로 주문하려 했다. */
@ResponseStatus(HttpStatus.BAD_REQUEST)
public class EmptyCartException extends ApiException {
    public EmptyCartException() {
        super(HttpStatus.BAD_REQUEST, "EMPTY_CART", "장바구니가 비어 있습니다.");
    }
}

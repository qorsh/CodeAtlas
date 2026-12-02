package com.example.lunch.order.order;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 없는 주문이거나 남의 주문이다. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class OrderNotFoundException extends ApiException {
    public OrderNotFoundException() {
        super(HttpStatus.NOT_FOUND, "ORDER_NOT_FOUND", "주문을 찾을 수 없습니다.");
    }
}

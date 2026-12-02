package com.example.lunch.order.order;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 수령 대기 상태가 아닌 주문을 수령하려 했다. */
@ResponseStatus(HttpStatus.CONFLICT)
public class OrderNotReadyException extends ApiException {
    public OrderNotReadyException() {
        super(HttpStatus.CONFLICT, "ORDER_NOT_READY", "아직 준비되지 않은 주문입니다.");
    }
}

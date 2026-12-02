package com.example.lunch.order.order;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 결제됨 상태가 아닌 주문을 취소하려 했다. */
@ResponseStatus(HttpStatus.CONFLICT)
public class OrderNotCancellableException extends ApiException {
    public OrderNotCancellableException() {
        super(HttpStatus.CONFLICT, "ORDER_NOT_CANCELLABLE", "조리가 시작된 주문은 취소할 수 없습니다.");
    }
}

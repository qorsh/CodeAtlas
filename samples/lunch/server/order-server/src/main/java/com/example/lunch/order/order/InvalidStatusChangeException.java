package com.example.lunch.order.order;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 주문 상태를 순서에 맞지 않게 바꾸려 했다. */
@ResponseStatus(HttpStatus.CONFLICT)
public class InvalidStatusChangeException extends ApiException {
    public InvalidStatusChangeException() {
        super(HttpStatus.CONFLICT, "INVALID_STATUS_CHANGE", "그 상태로는 바꿀 수 없습니다.");
    }
}

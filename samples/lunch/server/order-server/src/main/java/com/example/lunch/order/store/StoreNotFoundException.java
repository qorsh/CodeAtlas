package com.example.lunch.order.store;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 없는 매장. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class StoreNotFoundException extends ApiException {
    public StoreNotFoundException() {
        super(HttpStatus.NOT_FOUND, "STORE_NOT_FOUND", "매장을 찾을 수 없습니다.");
    }
}

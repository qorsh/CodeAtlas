package com.example.lunch.order.order;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 주방 화면의 열쇠가 없거나 틀렸다. */
@ResponseStatus(HttpStatus.FORBIDDEN)
public class StaffOnlyException extends ApiException {
    public StaffOnlyException() {
        super(HttpStatus.FORBIDDEN, "STAFF_ONLY", "매장 직원만 할 수 있습니다.");
    }
}

package com.example.lunch.order.store;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 없는 메뉴. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class MenuNotFoundException extends ApiException {
    public MenuNotFoundException() {
        super(HttpStatus.NOT_FOUND, "MENU_NOT_FOUND", "메뉴를 찾을 수 없습니다.");
    }
}

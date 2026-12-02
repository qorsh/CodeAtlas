package com.example.lunch.order.auth;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 사번이 없거나 PIN 이 틀렸다. */
@ResponseStatus(HttpStatus.UNAUTHORIZED)
public class LoginFailedException extends ApiException {
    public LoginFailedException() {
        super(HttpStatus.UNAUTHORIZED, "LOGIN_FAILED", "사번 또는 PIN 이 맞지 않습니다.");
    }
}

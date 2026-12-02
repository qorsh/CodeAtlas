package com.example.lunch.payment.common;

import org.springframework.http.HttpStatus;

/** 오류 응답으로 바뀌는 예외. 상태 코드와, 부르는 쪽이 화면 문구를 고를 때 쓰는 code 를 갖는다. */
public class ApiException extends RuntimeException {
    private final HttpStatus status;
    private final String code;

    public ApiException(HttpStatus status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public HttpStatus status() {
        return status;
    }

    public String code() {
        return code;
    }
}

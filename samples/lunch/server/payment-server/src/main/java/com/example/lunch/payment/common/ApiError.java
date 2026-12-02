package com.example.lunch.payment.common;

/** 오류 응답의 본문. */
public record ApiError(String code, String message) {
}

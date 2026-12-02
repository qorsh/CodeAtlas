package com.example.lunch.order.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

/** 요청의 Authorization 머리말에서 토큰을 읽어 누구의 요청인지 정한다. 컨트롤러는 memberId 요청 속성으로 받는다. */
@Component
public class AuthInterceptor implements HandlerInterceptor {
    public static final String MEMBER_ID = "memberId";
    private static final String BEARER = "Bearer ";

    private final TokenStore tokenStore;

    public AuthInterceptor(TokenStore tokenStore) {
        this.tokenStore = tokenStore;
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        String header = request.getHeader("Authorization");
        if (header == null || !header.startsWith(BEARER)) {
            throw new UnauthorizedException();
        }
        Long memberId = tokenStore.memberIdOf(header.substring(BEARER.length()).trim()).orElseThrow(UnauthorizedException::new);
        request.setAttribute(MEMBER_ID, memberId);
        return true;
    }
}

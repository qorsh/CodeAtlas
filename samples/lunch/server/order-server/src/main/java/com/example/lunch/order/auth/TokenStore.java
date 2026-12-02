package com.example.lunch.order.auth;

import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/** 로그인 토큰을 메모리에 둔다. 서버를 다시 띄우면 모두 사라진다. */
@Component
public class TokenStore {
    /** 발급한 토큰 하나. */
    public record Session(String token, Long memberId, LocalDateTime expiresAt) {
    }

    private final Map<String, Session> sessions = new ConcurrentHashMap<>();
    private final long tokenMinutes;

    public TokenStore(@Value("${lunch.auth.token-minutes:120}") long tokenMinutes) {
        this.tokenMinutes = tokenMinutes;
    }

    public Session issue(Long memberId) {
        Session session = new Session(UUID.randomUUID().toString(), memberId, LocalDateTime.now().truncatedTo(ChronoUnit.SECONDS).plusMinutes(tokenMinutes));
        sessions.put(session.token(), session);
        return session;
    }

    /** 토큰의 주인. 없는 토큰이거나 만료됐으면 비어 있다. */
    public Optional<Long> memberIdOf(String token) {
        Session session = sessions.get(token);
        if (session == null) {
            return Optional.empty();
        }
        if (session.expiresAt().isBefore(LocalDateTime.now())) {
            sessions.remove(token);
            return Optional.empty();
        }
        return Optional.of(session.memberId());
    }
}

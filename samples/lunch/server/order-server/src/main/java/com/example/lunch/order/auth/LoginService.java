package com.example.lunch.order.auth;

import com.example.lunch.order.member.Member;
import com.example.lunch.order.member.MemberRepository;
import com.example.lunch.order.member.MemberView;
import java.time.LocalDateTime;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 사번과 PIN 으로 로그인해 토큰을 내준다. */
@Service
public class LoginService {
    /** 로그인 응답. */
    public record LoginResult(String token, LocalDateTime expiresAt, MemberView member) {
    }

    private final MemberRepository members;
    private final TokenStore tokenStore;

    public LoginService(MemberRepository members, TokenStore tokenStore) {
        this.members = members;
        this.tokenStore = tokenStore;
    }

    @Transactional(readOnly = true)
    public LoginResult login(String employeeNo, String pin) {
        Member member = members.findByEmployeeNo(employeeNo == null ? "" : employeeNo.trim()).orElseThrow(LoginFailedException::new);
        if (!member.matchesPin(pin)) {
            throw new LoginFailedException();
        }
        TokenStore.Session session = tokenStore.issue(member.getId());
        return new LoginResult(session.token(), session.expiresAt(), MemberView.of(member));
    }
}

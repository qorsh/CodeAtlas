package com.example.lunch.order.member;

import com.example.lunch.order.auth.UnauthorizedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class MemberService {
    private final MemberRepository members;

    public MemberService(MemberRepository members) {
        this.members = members;
    }

    /** 토큰의 주인을 찾는다. 토큰은 살아 있는데 회원이 없으면 다시 로그인하게 한다. */
    @Transactional(readOnly = true)
    public Member get(Long memberId) {
        return members.findById(memberId).orElseThrow(UnauthorizedException::new);
    }

    @Transactional(readOnly = true)
    public MemberView me(Long memberId) {
        return MemberView.of(get(memberId));
    }
}

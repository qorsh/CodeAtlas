package com.example.lunch.order.member;

import com.example.lunch.order.auth.AuthInterceptor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class MemberController {
    private final MemberService memberService;

    public MemberController(MemberService memberService) {
        this.memberService = memberService;
    }

    @GetMapping("/api/me")
    public MemberView me(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId) {
        return memberService.me(memberId);
    }
}

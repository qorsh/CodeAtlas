package com.example.lunch.order.auth;

import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/auth")
public class LoginController {
    /** 로그인 요청. */
    public record LoginRequest(String employeeNo, String pin) {
    }

    private final LoginService loginService;

    public LoginController(LoginService loginService) {
        this.loginService = loginService;
    }

    @PostMapping("/login")
    public LoginService.LoginResult login(@RequestBody LoginRequest request) {
        return loginService.login(request.employeeNo(), request.pin());
    }
}

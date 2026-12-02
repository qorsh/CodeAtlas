package com.example.lunch.order.coupon;

import com.example.lunch.order.auth.AuthInterceptor;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/coupons")
public class CouponController {
    /** 쿠폰 코드 등록 요청. */
    public record RedeemRequest(String code) {
    }

    private final CouponService couponService;

    public CouponController(CouponService couponService) {
        this.couponService = couponService;
    }

    @GetMapping
    public List<CouponView> coupons(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId) {
        return couponService.list(memberId);
    }

    @PostMapping("/redeem")
    @ResponseStatus(HttpStatus.CREATED)
    public CouponView redeem(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @RequestBody RedeemRequest request) {
        return couponService.redeem(memberId, request.code());
    }
}

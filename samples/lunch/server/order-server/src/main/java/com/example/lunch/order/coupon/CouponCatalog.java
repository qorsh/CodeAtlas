package com.example.lunch.order.coupon;

import java.util.Map;
import java.util.Optional;
import org.springframework.stereotype.Component;

/** 등록할 수 있는 쿠폰 코드와 그 내용. */
@Component
public class CouponCatalog {
    /** 코드 하나가 내주는 쿠폰. */
    public record Offer(String name, int discount, int minOrderPrice, int validDays) {
    }

    private static final Map<String, Offer> OFFERS = Map.of(
            "WELCOME1000", new Offer("첫 주문 1,000원 할인", 1000, 5000, 30),
            "SALAD500", new Offer("샐러드 바 500원 할인", 500, 4000, 14),
            "RAINYDAY", new Offer("비 오는 날 2,000원 할인", 2000, 8000, 3));

    public Optional<Offer> find(String code) {
        return Optional.ofNullable(code).map(c -> OFFERS.get(c.trim().toUpperCase()));
    }
}

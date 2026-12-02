package com.example.lunch.order.coupon;

import java.time.LocalDate;

public record CouponView(Long id, String name, int discount, int minOrderPrice, LocalDate expiresOn, boolean used) {
    public static CouponView of(Coupon coupon) {
        return new CouponView(coupon.getId(), coupon.getName(), coupon.getDiscount(), coupon.getMinOrderPrice(), coupon.getExpiresOn(), coupon.isUsed());
    }
}

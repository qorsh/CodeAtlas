package com.example.lunch.order.coupon;

import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDate;

/** 회원이 가진 쿠폰 하나. */
@Entity
@Table(name = "coupons")
public class Coupon {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private Long memberId;
    private String code;
    private String name;
    private int discount;
    private int minOrderPrice;
    private LocalDate expiresOn;
    private boolean used;

    protected Coupon() {
    }

    public Coupon(Long memberId, String code, String name, int discount, int minOrderPrice, LocalDate expiresOn) {
        this.memberId = memberId;
        this.code = code;
        this.name = name;
        this.discount = discount;
        this.minOrderPrice = minOrderPrice;
        this.expiresOn = expiresOn;
    }

    /** 이 금액의 주문에 쓸 수 있는가: 아직 안 썼고, 기한 안이고, 최소 주문 금액을 넘는다. */
    public boolean usableFor(int totalPrice, LocalDate today) {
        return !used && !expiresOn.isBefore(today) && totalPrice >= minOrderPrice;
    }

    public void use() {
        this.used = true;
    }

    public void giveBack() {
        this.used = false;
    }

    public Long getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public int getDiscount() {
        return discount;
    }

    public int getMinOrderPrice() {
        return minOrderPrice;
    }

    public LocalDate getExpiresOn() {
        return expiresOn;
    }

    public boolean isUsed() {
        return used;
    }
}

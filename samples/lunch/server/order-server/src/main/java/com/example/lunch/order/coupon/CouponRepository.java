package com.example.lunch.order.coupon;

import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CouponRepository extends JpaRepository<Coupon, Long> {
    List<Coupon> findByMemberIdOrderByIdDesc(Long memberId);

    Optional<Coupon> findByIdAndMemberId(Long id, Long memberId);

    boolean existsByMemberIdAndCode(Long memberId, String code);
}

package com.example.lunch.order.coupon;

import com.example.lunch.order.notification.NotificationService;
import java.time.LocalDate;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CouponService {
    private final CouponRepository coupons;
    private final CouponCatalog catalog;
    private final NotificationService notifications;

    public CouponService(CouponRepository coupons, CouponCatalog catalog, NotificationService notifications) {
        this.coupons = coupons;
        this.catalog = catalog;
        this.notifications = notifications;
    }

    @Transactional(readOnly = true)
    public List<CouponView> list(Long memberId) {
        return coupons.findByMemberIdOrderByIdDesc(memberId).stream().map(CouponView::of).toList();
    }

    /** 쿠폰 코드를 등록해 쿠폰함에 넣는다. 같은 코드는 한 번만 등록할 수 있다. */
    @Transactional
    public CouponView redeem(Long memberId, String code) {
        CouponCatalog.Offer offer = catalog.find(code).orElseThrow(CouponCodeNotFoundException::new);
        String normalized = code.trim().toUpperCase();
        if (coupons.existsByMemberIdAndCode(memberId, normalized)) {
            throw new CouponAlreadyRedeemedException();
        }
        Coupon coupon = coupons.save(new Coupon(memberId, normalized, offer.name(), offer.discount(), offer.minOrderPrice(), LocalDate.now().plusDays(offer.validDays())));
        notifications.couponIssued(memberId, coupon.getName());
        return CouponView.of(coupon);
    }

    /** 주문에 쿠폰을 쓴다. 쓸 수 없으면 CouponNotUsableException. 돌려주는 값은 할인 금액이다. */
    @Transactional
    public int use(Long memberId, Long couponId, int totalPrice) {
        Coupon coupon = coupons.findByIdAndMemberId(couponId, memberId).orElseThrow(CouponNotUsableException::new);
        if (!coupon.usableFor(totalPrice, LocalDate.now())) {
            throw new CouponNotUsableException();
        }
        coupon.use();
        return Math.min(coupon.getDiscount(), totalPrice);
    }

    /** 취소된 주문에 썼던 쿠폰을 되돌린다. */
    @Transactional
    public void giveBack(Long memberId, Long couponId) {
        coupons.findByIdAndMemberId(couponId, memberId).ifPresent(Coupon::giveBack);
    }
}

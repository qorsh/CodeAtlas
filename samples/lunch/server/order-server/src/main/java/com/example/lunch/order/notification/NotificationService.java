package com.example.lunch.order.notification;

import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 알림함. 주문의 상태가 바뀌거나 쿠폰이 생기면 여기에 쌓는다. */
@Service
public class NotificationService {
    private final NotificationRepository notifications;

    public NotificationService(NotificationRepository notifications) {
        this.notifications = notifications;
    }

    @Transactional(readOnly = true)
    public List<NotificationView> list(Long memberId) {
        return notifications.findTop50ByMemberIdOrderByIdDesc(memberId).stream().map(NotificationView::of).toList();
    }

    @Transactional
    public void markRead(Long memberId, Long notificationId) {
        notifications.findByIdAndMemberId(notificationId, memberId).orElseThrow(NotificationNotFoundException::new).markRead();
    }

    @Transactional
    public void orderPaid(Long memberId, Long orderId, String pickupNumber, String storeName) {
        notifications.save(new Notification(memberId, "ORDER_PAID", "주문이 접수됐습니다", pickupNumber + " 번 · " + storeName, orderId));
    }

    @Transactional
    public void orderReady(Long memberId, Long orderId, String pickupNumber, String storeName) {
        notifications.save(new Notification(memberId, "ORDER_READY", "주문이 준비됐습니다", pickupNumber + " 번 · " + storeName + " 에서 받아 가세요", orderId));
    }

    @Transactional
    public void orderCancelled(Long memberId, Long orderId, String pickupNumber) {
        notifications.save(new Notification(memberId, "ORDER_CANCELLED", "주문이 취소됐습니다", pickupNumber + " 번 주문의 결제를 취소했습니다", orderId));
    }

    @Transactional
    public void couponIssued(Long memberId, String couponName) {
        notifications.save(new Notification(memberId, "COUPON_ISSUED", "쿠폰이 도착했습니다", couponName, null));
    }
}

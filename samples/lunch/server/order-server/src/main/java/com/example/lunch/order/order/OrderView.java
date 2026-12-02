package com.example.lunch.order.order;

import com.example.lunch.order.payment.PayMethod;
import java.time.LocalDateTime;
import java.util.List;

/** 주문 상세. */
public record OrderView(Long id, OrderStatus status, String storeName, List<Item> items, int totalPrice, int discount, int paidAmount, PayMethod payMethod, String paymentId,
                        String pickupNumber, String pickupTime, LocalDateTime orderedAt) {
    public record Item(Long menuId, String menuName, int unitPrice, int quantity) {
    }

    /** 주문 목록의 한 줄. */
    public record Summary(Long id, OrderStatus status, String storeName, int paidAmount, String pickupNumber, LocalDateTime orderedAt) {
        public static Summary of(Order order) {
            return new Summary(order.getId(), order.getStatus(), order.getStoreName(), order.getPaidAmount(), order.getPickupNumber(), order.getOrderedAt());
        }
    }

    public static OrderView of(Order order) {
        List<Item> items = order.getItems().stream().map(i -> new Item(i.getMenuId(), i.getMenuName(), i.getUnitPrice(), i.getQuantity())).toList();
        return new OrderView(order.getId(), order.getStatus(), order.getStoreName(), items, order.getTotalPrice(), order.getDiscount(), order.getPaidAmount(), order.getPayMethod(),
                order.getPaymentId(), order.getPickupNumber(), order.getPickupTime(), order.getOrderedAt());
    }
}

package com.example.lunch.order.order;

import com.example.lunch.order.payment.PayMethod;
import jakarta.persistence.CascadeType;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.OneToMany;
import jakarta.persistence.Table;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;

/** 주문 하나. */
@Entity
@Table(name = "orders")
public class Order {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private Long memberId;
    private String storeName;

    @Enumerated(EnumType.STRING)
    private OrderStatus status;

    private int totalPrice;
    private int discount;
    private int paidAmount;

    @Enumerated(EnumType.STRING)
    private PayMethod payMethod;

    private String paymentId;
    private Long couponId;
    private String pickupNumber;
    private String pickupTime;
    private LocalDateTime orderedAt;

    @OneToMany(cascade = CascadeType.ALL, orphanRemoval = true, fetch = FetchType.EAGER)
    @JoinColumn(name = "order_id")
    private List<OrderItem> items = new ArrayList<>();

    protected Order() {
    }

    public Order(Long memberId, String storeName, List<OrderItem> items, int totalPrice, int discount, PayMethod payMethod, Long couponId, String pickupNumber, String pickupTime) {
        this.memberId = memberId;
        this.storeName = storeName;
        this.items.addAll(items);
        this.totalPrice = totalPrice;
        this.discount = discount;
        this.paidAmount = totalPrice - discount;
        this.payMethod = payMethod;
        this.couponId = couponId;
        this.pickupNumber = pickupNumber;
        this.pickupTime = pickupTime;
        this.status = OrderStatus.PAID;
        this.orderedAt = LocalDateTime.now().truncatedTo(ChronoUnit.SECONDS);
    }

    public void paidWith(String paymentId) {
        this.paymentId = paymentId;
    }

    public void cancel() {
        if (status != OrderStatus.PAID) {
            throw new OrderNotCancellableException();
        }
        status = OrderStatus.CANCELLED;
    }

    public void pickUp() {
        if (status != OrderStatus.READY) {
            throw new OrderNotReadyException();
        }
        status = OrderStatus.PICKED_UP;
    }

    public void moveTo(OrderStatus next) {
        if (next == null || !status.canMoveTo(next)) {
            throw new InvalidStatusChangeException();
        }
        status = next;
    }

    public Long getId() {
        return id;
    }

    public Long getMemberId() {
        return memberId;
    }

    public String getStoreName() {
        return storeName;
    }

    public OrderStatus getStatus() {
        return status;
    }

    public int getTotalPrice() {
        return totalPrice;
    }

    public int getDiscount() {
        return discount;
    }

    public int getPaidAmount() {
        return paidAmount;
    }

    public PayMethod getPayMethod() {
        return payMethod;
    }

    public String getPaymentId() {
        return paymentId;
    }

    public Long getCouponId() {
        return couponId;
    }

    public String getPickupNumber() {
        return pickupNumber;
    }

    public String getPickupTime() {
        return pickupTime;
    }

    public LocalDateTime getOrderedAt() {
        return orderedAt;
    }

    public List<OrderItem> getItems() {
        return items;
    }
}

package com.example.lunch.payment.approval;

import java.time.LocalDateTime;

public record PaymentView(String paymentId, String orderRef, int amount, PaymentMethod method, PaymentStatus status, LocalDateTime approvedAt) {
    public static PaymentView of(Payment payment) {
        return new PaymentView(payment.getPaymentId(), payment.getOrderRef(), payment.getAmount(), payment.getMethod(), payment.getStatus(), payment.getApprovedAt());
    }
}

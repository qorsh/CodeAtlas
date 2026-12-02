package com.example.lunch.payment.approval;

import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;

/** 승인한 결제 하나. */
@Entity
@Table(name = "payments")
public class Payment {
    @Id
    private String paymentId;

    private String orderRef;
    private String employeeNo;
    private int amount;

    @Enumerated(EnumType.STRING)
    private PaymentMethod method;

    @Enumerated(EnumType.STRING)
    private PaymentStatus status;

    /** 급여공제로 결제했을 때 급여공제 시스템이 준 번호. */
    private String deductionId;
    private LocalDateTime approvedAt;

    protected Payment() {
    }

    public Payment(String paymentId, String orderRef, String employeeNo, int amount, PaymentMethod method, String deductionId) {
        this.paymentId = paymentId;
        this.orderRef = orderRef;
        this.employeeNo = employeeNo;
        this.amount = amount;
        this.method = method;
        this.deductionId = deductionId;
        this.status = PaymentStatus.APPROVED;
        this.approvedAt = LocalDateTime.now().truncatedTo(ChronoUnit.SECONDS);
    }

    public void cancel() {
        if (status == PaymentStatus.CANCELLED) {
            throw new AlreadyCancelledException();
        }
        status = PaymentStatus.CANCELLED;
    }

    public String getPaymentId() {
        return paymentId;
    }

    public String getOrderRef() {
        return orderRef;
    }

    public int getAmount() {
        return amount;
    }

    public PaymentMethod getMethod() {
        return method;
    }

    public PaymentStatus getStatus() {
        return status;
    }

    public String getDeductionId() {
        return deductionId;
    }

    public LocalDateTime getApprovedAt() {
        return approvedAt;
    }
}

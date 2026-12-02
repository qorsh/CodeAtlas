package com.example.lunch.payment.approval;

import java.time.LocalDateTime;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

public interface PaymentRepository extends JpaRepository<Payment, String> {
    /** 그 사원이 since 뒤로 사원증 카드로 승인받은 금액의 합. */
    @Query("select coalesce(sum(p.amount), 0) from Payment p where p.employeeNo = ?1 and p.method = com.example.lunch.payment.approval.PaymentMethod.CARD "
            + "and p.status = com.example.lunch.payment.approval.PaymentStatus.APPROVED and p.approvedAt >= ?2")
    long sumCardApprovedSince(String employeeNo, LocalDateTime since);
}

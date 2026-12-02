package com.example.lunch.payment.approval;

import com.example.lunch.payment.payroll.PayrollClient;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.concurrent.atomic.AtomicLong;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 결제 승인과 취소. */
@Service
public class PaymentService {
    private final PaymentRepository payments;
    private final PayrollClient payrollClient;
    private final int cardDailyLimit;
    private final AtomicLong sequence = new AtomicLong();

    public PaymentService(PaymentRepository payments, PayrollClient payrollClient, @Value("${lunch.payment.card-daily-limit:300000}") int cardDailyLimit) {
        this.payments = payments;
        this.payrollClient = payrollClient;
        this.cardDailyLimit = cardDailyLimit;
    }

    /** 승인. 사원증 카드는 하루 한도를 보고, 급여공제는 급여공제 시스템에 공제를 올린다. */
    @Transactional
    public PaymentView approve(String orderRef, String employeeNo, int amount, PaymentMethod method) {
        if (amount <= 0) {
            throw new InvalidAmountException();
        }
        String deductionId = null;
        if (method == PaymentMethod.PAYROLL) {
            deductionId = payrollClient.deduct(employeeNo, amount, "런치 " + orderRef);
        } else if (payments.sumCardApprovedSince(employeeNo, LocalDate.now().atStartOfDay()) + amount > cardDailyLimit) {
            throw new PaymentDeclinedException();
        }
        return PaymentView.of(payments.save(new Payment(nextId(), orderRef, employeeNo, amount, method, deductionId)));
    }

    @Transactional
    public PaymentView cancel(String paymentId) {
        Payment payment = payments.findById(paymentId).orElseThrow(PaymentNotFoundException::new);
        payment.cancel();
        if (payment.getDeductionId() != null) {
            payrollClient.cancel(payment.getDeductionId());
        }
        return PaymentView.of(payment);
    }

    @Transactional(readOnly = true)
    public PaymentView get(String paymentId) {
        return PaymentView.of(payments.findById(paymentId).orElseThrow(PaymentNotFoundException::new));
    }

    /** 결제 번호: P-날짜-순번. 순번은 서버가 뜬 뒤로 센다(동시에 들어온 승인끼리 겹치지 않게 메모리에서 센다). */
    private String nextId() {
        return String.format("P-%s-%04d", LocalDate.now().format(DateTimeFormatter.BASIC_ISO_DATE), sequence.incrementAndGet());
    }
}

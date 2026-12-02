package com.example.lunch.payment.approval;

public enum PaymentMethod {
    /** 사원증 카드: 하루 한도 안에서 바로 승인한다 */
    CARD,
    /** 급여공제: 급여공제 시스템에 공제를 올린다 */
    PAYROLL
}

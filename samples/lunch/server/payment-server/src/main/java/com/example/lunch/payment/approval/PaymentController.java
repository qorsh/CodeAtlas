package com.example.lunch.payment.approval;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/pay/approvals")
public class PaymentController {
    /** 승인 요청. */
    public record ApprovalRequest(String orderRef, String employeeNo, int amount, PaymentMethod method) {
    }

    private final PaymentService paymentService;

    public PaymentController(PaymentService paymentService) {
        this.paymentService = paymentService;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public PaymentView approve(@RequestBody ApprovalRequest request) {
        return paymentService.approve(request.orderRef(), request.employeeNo(), request.amount(), request.method());
    }

    @PostMapping("/{paymentId}/cancel")
    public PaymentView cancel(@PathVariable String paymentId) {
        return paymentService.cancel(paymentId);
    }

    @GetMapping("/{paymentId}")
    public PaymentView payment(@PathVariable String paymentId) {
        return paymentService.get(paymentId);
    }
}

package com.example.lunch.order.payment;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

/** 결제 서버를 부른다. 승인이나 취소가 안 되면 PaymentFailedException 으로 알린다. */
@Component
public class PaymentClient {
    private static final Logger log = LoggerFactory.getLogger(PaymentClient.class);

    /** 승인 요청. */
    public record ApprovalRequest(String orderRef, String employeeNo, int amount, PayMethod method) {
    }

    /** 승인 · 취소 응답. */
    public record PaymentResult(String paymentId, String status) {
    }

    private final RestTemplate restTemplate;
    private final String baseUrl;

    public PaymentClient(RestTemplate restTemplate, @Value("${lunch.payment.base-url:http://localhost:8081}") String baseUrl) {
        this.restTemplate = restTemplate;
        this.baseUrl = baseUrl;
    }

    public PaymentResult approve(String orderRef, String employeeNo, int amount, PayMethod method) {
        try {
            PaymentResult result = restTemplate.postForObject(baseUrl + "/pay/approvals", new ApprovalRequest(orderRef, employeeNo, amount, method), PaymentResult.class);
            if (result == null || result.paymentId() == null) {
                throw new PaymentFailedException();
            }
            return result;
        } catch (RestClientException e) {
            log.warn("결제 승인 실패: {} ({})", orderRef, e.getMessage());
            throw new PaymentFailedException();
        }
    }

    public void cancel(String paymentId) {
        try {
            restTemplate.postForObject(baseUrl + "/pay/approvals/" + paymentId + "/cancel", null, PaymentResult.class);
        } catch (RestClientException e) {
            log.warn("결제 취소 실패: {} ({})", paymentId, e.getMessage());
            throw new PaymentFailedException();
        }
    }
}

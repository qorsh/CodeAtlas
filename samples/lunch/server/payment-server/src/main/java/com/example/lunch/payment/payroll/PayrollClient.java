package com.example.lunch.payment.payroll;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

/** 급여공제 시스템(레거시)을 부른다. 소스는 우리에게 없고, 주고받는 것만 안다. */
@Component
public class PayrollClient {
    private static final Logger log = LoggerFactory.getLogger(PayrollClient.class);

    /** 공제 요청. */
    public record DeductionRequest(String employeeNo, int amount, String memo) {
    }

    /** 공제 응답. */
    public record DeductionResult(String deductionId, boolean accepted) {
    }

    private final RestTemplate restTemplate;
    private final String baseUrl;

    public PayrollClient(RestTemplate restTemplate, @Value("${lunch.payroll.base-url:http://payroll.lunch.example}") String baseUrl) {
        this.restTemplate = restTemplate;
        this.baseUrl = baseUrl;
    }

    /** 공제를 올리고 공제 번호를 받는다. */
    public String deduct(String employeeNo, int amount, String memo) {
        try {
            DeductionResult result = restTemplate.postForObject(baseUrl + "/payroll/deductions", new DeductionRequest(employeeNo, amount, memo), DeductionResult.class);
            if (result == null || !result.accepted()) {
                throw new PayrollUnavailableException();
            }
            return result.deductionId();
        } catch (RestClientException e) {
            log.warn("급여공제 실패: {} ({})", employeeNo, e.getMessage());
            throw new PayrollUnavailableException();
        }
    }

    public void cancel(String deductionId) {
        try {
            restTemplate.delete(baseUrl + "/payroll/deductions/" + deductionId);
        } catch (RestClientException e) {
            log.warn("급여공제 취소 실패: {} ({})", deductionId, e.getMessage());
            throw new PayrollUnavailableException();
        }
    }
}

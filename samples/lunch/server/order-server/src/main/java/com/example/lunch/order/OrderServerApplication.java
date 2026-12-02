package com.example.lunch.order;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

/** 런치 주문 서버. 앱이 부르는 API 를 내주고, 결제는 결제 서버에 맡긴다. */
@SpringBootApplication
@EnableScheduling
public class OrderServerApplication {
    public static void main(String[] args) {
        SpringApplication.run(OrderServerApplication.class, args);
    }
}

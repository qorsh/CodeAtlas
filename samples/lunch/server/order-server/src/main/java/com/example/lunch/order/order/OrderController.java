package com.example.lunch.order.order;

import com.example.lunch.order.auth.AuthInterceptor;
import com.example.lunch.order.payment.PayMethod;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/orders")
public class OrderController {
    /** 주문하기 요청. */
    public record PlaceOrderRequest(PayMethod payMethod, Long couponId, String pickupTime) {
    }

    private final OrderService orderService;

    public OrderController(OrderService orderService) {
        this.orderService = orderService;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public OrderView place(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @RequestBody PlaceOrderRequest request) {
        return orderService.place(memberId, request.payMethod(), request.couponId(), request.pickupTime());
    }

    @GetMapping
    public List<OrderView.Summary> orders(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId) {
        return orderService.list(memberId);
    }

    @GetMapping("/{orderId}")
    public OrderView order(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @PathVariable Long orderId) {
        return orderService.get(memberId, orderId);
    }

    @PostMapping("/{orderId}/cancel")
    public OrderView cancel(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @PathVariable Long orderId) {
        return orderService.cancel(memberId, orderId);
    }

    @PostMapping("/{orderId}/pickup")
    public OrderView pickUp(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @PathVariable Long orderId) {
        return orderService.pickUp(memberId, orderId);
    }
}

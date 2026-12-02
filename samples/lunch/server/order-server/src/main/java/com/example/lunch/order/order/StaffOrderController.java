package com.example.lunch.order.order;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/** 매장의 주방 화면이 부르는 API. 회원 토큰 대신 X-Staff-Key 로 확인한다. */
@RestController
public class StaffOrderController {
    /** 조리 상태 변경 요청. */
    public record StatusChangeRequest(OrderStatus status) {
    }

    private final OrderService orderService;
    private final String staffKey;

    public StaffOrderController(OrderService orderService, @Value("${lunch.staff.key}") String staffKey) {
        this.orderService = orderService;
        this.staffKey = staffKey;
    }

    @PostMapping("/api/staff/orders/{orderId}/status")
    public OrderView changeStatus(@RequestHeader(value = "X-Staff-Key", required = false) String key, @PathVariable Long orderId, @RequestBody StatusChangeRequest request) {
        if (key == null || !key.equals(staffKey)) {
            throw new StaffOnlyException();
        }
        return orderService.changeStatus(orderId, request.status());
    }
}

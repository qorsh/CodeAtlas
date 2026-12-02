package com.example.lunch.order.order;

/** 주문의 상태. 결제됨 → 조리 중 → 수령 대기 → 수령함 순서로만 간다. 취소는 결제됨에서만 된다. */
public enum OrderStatus {
    PAID, PREPARING, READY, PICKED_UP, CANCELLED;

    /** 주방 화면이 이 상태에서 next 로 바꿀 수 있는가. */
    public boolean canMoveTo(OrderStatus next) {
        return (this == PAID && next == PREPARING) || (this == PREPARING && next == READY);
    }
}

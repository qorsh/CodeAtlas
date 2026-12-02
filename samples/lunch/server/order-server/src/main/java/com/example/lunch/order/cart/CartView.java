package com.example.lunch.order.cart;

import java.util.List;

/** 장바구니. 가격은 담을 때가 아니라 볼 때의 메뉴 가격으로 계산한다. */
public record CartView(List<Item> items, int totalPrice) {
    public record Item(Long id, Long menuId, String menuName, int unitPrice, int quantity) {
    }

    public static CartView of(List<Item> items) {
        return new CartView(items, items.stream().mapToInt(item -> item.unitPrice() * item.quantity()).sum());
    }
}

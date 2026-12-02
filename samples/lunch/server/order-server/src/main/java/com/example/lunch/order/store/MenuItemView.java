package com.example.lunch.order.store;

import com.fasterxml.jackson.annotation.JsonInclude;

/** 메뉴. 목록에서는 설명과 열량을 뺀다. */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record MenuItemView(Long id, Long storeId, String name, String category, int price, boolean soldOut, int remaining, String description, Integer calories) {
    public static MenuItemView summary(MenuItem menu) {
        return new MenuItemView(menu.getId(), menu.getStoreId(), menu.getName(), menu.getCategory(), menu.getPrice(), menu.isSoldOut(), menu.getRemaining(), null, null);
    }

    public static MenuItemView detail(MenuItem menu) {
        return new MenuItemView(menu.getId(), menu.getStoreId(), menu.getName(), menu.getCategory(), menu.getPrice(), menu.isSoldOut(), menu.getRemaining(), menu.getDescription(), menu.getCalories());
    }
}

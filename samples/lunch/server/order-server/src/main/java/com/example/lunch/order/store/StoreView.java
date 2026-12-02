package com.example.lunch.order.store;

public record StoreView(Long id, String name, String location, boolean open, String closesAt) {
    public static StoreView of(Store store) {
        return new StoreView(store.getId(), store.getName(), store.getLocation(), store.isOpen(), store.getClosesAt());
    }
}

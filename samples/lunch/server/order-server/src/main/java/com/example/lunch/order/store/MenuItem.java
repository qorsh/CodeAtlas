package com.example.lunch.order.store;

import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** 메뉴 하나. 그날 팔 수 있는 수량(remaining)이 0 이 되면 품절이다. */
@Entity
@Table(name = "menu_items")
public class MenuItem {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private Long storeId;
    private String name;
    private String category;
    private int price;
    private int dailyStock;
    private int remaining;
    private String description;
    private int calories;

    protected MenuItem() {
    }

    public MenuItem(Long storeId, String name, String category, int price, int dailyStock, String description, int calories) {
        this.storeId = storeId;
        this.name = name;
        this.category = category;
        this.price = price;
        this.dailyStock = dailyStock;
        this.remaining = dailyStock;
        this.description = description;
        this.calories = calories;
    }

    public boolean isSoldOut() {
        return remaining <= 0;
    }

    /** 주문 수량만큼 남은 수량을 줄인다. 모자라면 품절이다. */
    public void take(int quantity) {
        if (remaining < quantity) {
            throw new SoldOutException();
        }
        remaining -= quantity;
    }

    /** 취소된 주문의 수량을 되돌린다. */
    public void putBack(int quantity) {
        remaining = Math.min(dailyStock, remaining + quantity);
    }

    public void resetStock() {
        remaining = dailyStock;
    }

    public Long getId() {
        return id;
    }

    public Long getStoreId() {
        return storeId;
    }

    public String getName() {
        return name;
    }

    public String getCategory() {
        return category;
    }

    public int getPrice() {
        return price;
    }

    public int getRemaining() {
        return remaining;
    }

    public String getDescription() {
        return description;
    }

    public int getCalories() {
        return calories;
    }
}

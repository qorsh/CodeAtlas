package com.example.lunch.order.cart;

import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** 장바구니에 담은 메뉴 하나. */
@Entity
@Table(name = "cart_items")
public class CartItem {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private Long memberId;
    private Long menuId;
    private int quantity;

    protected CartItem() {
    }

    public CartItem(Long memberId, Long menuId, int quantity) {
        this.memberId = memberId;
        this.menuId = menuId;
        this.quantity = quantity;
    }

    public void add(int more) {
        this.quantity += more;
    }

    public Long getId() {
        return id;
    }

    public Long getMemberId() {
        return memberId;
    }

    public Long getMenuId() {
        return menuId;
    }

    public int getQuantity() {
        return quantity;
    }
}

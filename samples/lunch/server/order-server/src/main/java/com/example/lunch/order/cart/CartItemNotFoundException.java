package com.example.lunch.order.cart;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 장바구니에 없는 항목을 지우려 했다. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class CartItemNotFoundException extends ApiException {
    public CartItemNotFoundException() {
        super(HttpStatus.NOT_FOUND, "CART_ITEM_NOT_FOUND", "장바구니에 없는 항목입니다.");
    }
}

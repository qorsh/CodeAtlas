package com.example.lunch.order.cart;

import com.example.lunch.order.auth.AuthInterceptor;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/cart")
public class CartController {
    /** 담기 요청. */
    public record AddItemRequest(Long menuId, int quantity) {
    }

    private final CartService cartService;

    public CartController(CartService cartService) {
        this.cartService = cartService;
    }

    @GetMapping
    public CartView cart(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId) {
        return cartService.get(memberId);
    }

    @PostMapping("/items")
    @ResponseStatus(HttpStatus.CREATED)
    public CartView add(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @RequestBody AddItemRequest request) {
        return cartService.add(memberId, request.menuId(), request.quantity());
    }

    @DeleteMapping("/items/{itemId}")
    public CartView remove(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @PathVariable Long itemId) {
        return cartService.remove(memberId, itemId);
    }
}

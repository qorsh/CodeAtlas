package com.example.lunch.order.cart;

import com.example.lunch.order.store.MenuItem;
import com.example.lunch.order.store.MenuService;
import com.example.lunch.order.store.SoldOutException;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CartService {
    private static final int MAX_QUANTITY = 10;

    private final CartItemRepository cartItems;
    private final MenuService menuService;

    public CartService(CartItemRepository cartItems, MenuService menuService) {
        this.cartItems = cartItems;
        this.menuService = menuService;
    }

    @Transactional(readOnly = true)
    public CartView get(Long memberId) {
        return CartView.of(cartItems.findByMemberIdOrderByIdAsc(memberId).stream().map(this::view).toList());
    }

    /** 담기. 이미 담긴 메뉴면 수량을 더한다. 품절된 메뉴는 담지 못한다. */
    @Transactional
    public CartView add(Long memberId, Long menuId, int quantity) {
        if (quantity < 1 || quantity > MAX_QUANTITY) {
            throw new InvalidQuantityException();
        }
        MenuItem menu = menuService.find(menuId);
        if (menu.getRemaining() < quantity) {
            throw new SoldOutException();
        }
        CartItem item = cartItems.findByMemberIdAndMenuId(memberId, menuId).orElse(null);
        if (item == null) {
            cartItems.save(new CartItem(memberId, menuId, quantity));
        } else if (item.getQuantity() + quantity > MAX_QUANTITY) {
            throw new InvalidQuantityException();
        } else {
            item.add(quantity);
        }
        return get(memberId);
    }

    @Transactional
    public CartView remove(Long memberId, Long itemId) {
        CartItem item = cartItems.findByIdAndMemberId(itemId, memberId).orElseThrow(CartItemNotFoundException::new);
        cartItems.delete(item);
        cartItems.flush();
        return get(memberId);
    }

    @Transactional(readOnly = true)
    public List<CartItem> itemsOf(Long memberId) {
        return cartItems.findByMemberIdOrderByIdAsc(memberId);
    }

    @Transactional
    public void clear(Long memberId) {
        cartItems.deleteByMemberId(memberId);
    }

    private CartView.Item view(CartItem item) {
        MenuItem menu = menuService.find(item.getMenuId());
        return new CartView.Item(item.getId(), menu.getId(), menu.getName(), menu.getPrice(), item.getQuantity());
    }
}

package com.example.lunch.order.store;

import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 매장과 메뉴를 내주고, 주문이 들어오면 남은 수량을 줄인다. */
@Service
public class MenuService {
    private final StoreRepository stores;
    private final MenuItemRepository menus;

    public MenuService(StoreRepository stores, MenuItemRepository menus) {
        this.stores = stores;
        this.menus = menus;
    }

    @Transactional(readOnly = true)
    public List<StoreView> stores() {
        return stores.findAll().stream().map(StoreView::of).toList();
    }

    @Transactional(readOnly = true)
    public List<MenuItemView> menusOf(Long storeId) {
        if (!stores.existsById(storeId)) {
            throw new StoreNotFoundException();
        }
        return menus.findByStoreIdOrderByIdAsc(storeId).stream().map(MenuItemView::summary).toList();
    }

    @Transactional(readOnly = true)
    public MenuItemView detail(Long menuId) {
        return MenuItemView.detail(find(menuId));
    }

    @Transactional(readOnly = true)
    public MenuItem find(Long menuId) {
        return menus.findById(menuId).orElseThrow(MenuNotFoundException::new);
    }

    @Transactional(readOnly = true)
    public Store storeOf(MenuItem menu) {
        return stores.findById(menu.getStoreId()).orElseThrow(StoreNotFoundException::new);
    }

    /** 주문 수량만큼 잡아 둔다. 모자라면 SoldOutException. */
    @Transactional
    public MenuItem take(Long menuId, int quantity) {
        MenuItem menu = find(menuId);
        menu.take(quantity);
        return menu;
    }

    @Transactional
    public void putBack(Long menuId, int quantity) {
        menus.findById(menuId).ifPresent(menu -> menu.putBack(quantity));
    }
}

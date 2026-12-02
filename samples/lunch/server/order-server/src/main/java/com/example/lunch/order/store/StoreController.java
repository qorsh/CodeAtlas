package com.example.lunch.order.store;

import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class StoreController {
    private final MenuService menuService;

    public StoreController(MenuService menuService) {
        this.menuService = menuService;
    }

    @GetMapping("/stores")
    public List<StoreView> stores() {
        return menuService.stores();
    }

    @GetMapping("/stores/{storeId}/menus")
    public List<MenuItemView> menus(@PathVariable Long storeId) {
        return menuService.menusOf(storeId);
    }

    @GetMapping("/menus/{menuId}")
    public MenuItemView menu(@PathVariable Long menuId) {
        return menuService.detail(menuId);
    }
}

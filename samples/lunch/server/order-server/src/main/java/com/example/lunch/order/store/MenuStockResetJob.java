package com.example.lunch.order.store;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/** 날마다 아침 6시에 그날 팔 수량을 채운다. */
@Component
public class MenuStockResetJob {
    private static final Logger log = LoggerFactory.getLogger(MenuStockResetJob.class);

    private final MenuItemRepository menus;

    public MenuStockResetJob(MenuItemRepository menus) {
        this.menus = menus;
    }

    @Scheduled(cron = "0 0 6 * * *")
    @Transactional
    public void resetDailyStock() {
        menus.findAll().forEach(MenuItem::resetStock);
        log.info("메뉴 수량을 채웠습니다.");
    }
}

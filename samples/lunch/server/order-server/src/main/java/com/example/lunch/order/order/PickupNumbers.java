package com.example.lunch.order.order;

import com.example.lunch.order.store.Store;
import java.time.LocalDate;
import org.springframework.stereotype.Component;

/** 수령 번호를 만든다: 매장의 글자 + 그날 그 매장의 몇 번째 주문인지 (A-017). */
@Component
public class PickupNumbers {
    private final OrderRepository orders;

    public PickupNumbers(OrderRepository orders) {
        this.orders = orders;
    }

    public String next(Store store) {
        long todayCount = orders.countByStoreNameAndOrderedAtAfter(store.getName(), LocalDate.now().atStartOfDay());
        return String.format("%s-%03d", store.getPickupPrefix(), todayCount + 1);
    }
}

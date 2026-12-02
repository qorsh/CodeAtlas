package com.example.lunch.order.order;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface OrderRepository extends JpaRepository<Order, Long> {
    List<Order> findTop30ByMemberIdOrderByIdDesc(Long memberId);

    Optional<Order> findByIdAndMemberId(Long id, Long memberId);

    long countByStoreNameAndOrderedAtAfter(String storeName, LocalDateTime since);
}

package com.example.lunch.order.notification;

import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface NotificationRepository extends JpaRepository<Notification, Long> {
    List<Notification> findTop50ByMemberIdOrderByIdDesc(Long memberId);

    Optional<Notification> findByIdAndMemberId(Long id, Long memberId);
}

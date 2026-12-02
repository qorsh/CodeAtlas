package com.example.lunch.order.notification;

import com.example.lunch.order.auth.AuthInterceptor;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/notifications")
public class NotificationController {
    private final NotificationService notificationService;

    public NotificationController(NotificationService notificationService) {
        this.notificationService = notificationService;
    }

    @GetMapping
    public List<NotificationView> notifications(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId) {
        return notificationService.list(memberId);
    }

    @PostMapping("/{notificationId}/read")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void read(@RequestAttribute(AuthInterceptor.MEMBER_ID) Long memberId, @PathVariable Long notificationId) {
        notificationService.markRead(memberId, notificationId);
    }
}

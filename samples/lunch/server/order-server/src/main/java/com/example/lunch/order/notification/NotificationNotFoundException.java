package com.example.lunch.order.notification;

import com.example.lunch.order.common.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/** 없는 알림이거나 남의 알림이다. */
@ResponseStatus(HttpStatus.NOT_FOUND)
public class NotificationNotFoundException extends ApiException {
    public NotificationNotFoundException() {
        super(HttpStatus.NOT_FOUND, "NOTIFICATION_NOT_FOUND", "알림을 찾을 수 없습니다.");
    }
}

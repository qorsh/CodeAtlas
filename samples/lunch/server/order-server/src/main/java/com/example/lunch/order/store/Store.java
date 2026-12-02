package com.example.lunch.order.store;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** 매장(구내식당의 코너 하나). */
@Entity
@Table(name = "stores")
public class Store {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String name;
    private String location;

    @Column(name = "is_open")
    private boolean open;

    private String closesAt;
    /** 수령 번호 앞에 붙는 글자 (A-017 의 A). */
    private String pickupPrefix;

    protected Store() {
    }

    public Store(String name, String location, boolean open, String closesAt, String pickupPrefix) {
        this.name = name;
        this.location = location;
        this.open = open;
        this.closesAt = closesAt;
        this.pickupPrefix = pickupPrefix;
    }

    public Long getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public String getLocation() {
        return location;
    }

    public boolean isOpen() {
        return open;
    }

    public String getClosesAt() {
        return closesAt;
    }

    public String getPickupPrefix() {
        return pickupPrefix;
    }
}

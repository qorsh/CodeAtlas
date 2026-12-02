package com.example.lunch.order.member;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;

/** 회원(임직원). 사번으로 로그인하고, 주문하면 포인트가 쌓인다. */
@Entity
@Table(name = "members")
public class Member {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, unique = true)
    private String employeeNo;

    private String name;
    private String department;
    private String pinHash;
    private int points;

    protected Member() {
    }

    public Member(String employeeNo, String name, String department, String pin, int points) {
        this.employeeNo = employeeNo;
        this.name = name;
        this.department = department;
        this.pinHash = hash(pin);
        this.points = points;
    }

    public boolean matchesPin(String pin) {
        return pin != null && pinHash.equals(hash(pin));
    }

    /** 결제한 금액의 1% 를 포인트로 쌓는다. */
    public void earnPoints(int paidAmount) {
        this.points += paidAmount / 100;
    }

    private static String hash(String pin) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(pin.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    public Long getId() {
        return id;
    }

    public String getEmployeeNo() {
        return employeeNo;
    }

    public String getName() {
        return name;
    }

    public String getDepartment() {
        return department;
    }

    public int getPoints() {
        return points;
    }
}

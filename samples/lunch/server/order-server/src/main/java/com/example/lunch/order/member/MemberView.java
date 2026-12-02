package com.example.lunch.order.member;

/** 응답에 싣는 회원 정보. PIN 은 싣지 않는다. */
public record MemberView(Long id, String name, String employeeNo, String department, int points) {
    public static MemberView of(Member member) {
        return new MemberView(member.getId(), member.getName(), member.getEmployeeNo(), member.getDepartment(), member.getPoints());
    }
}

package com.example.lunch.order.seed;

import com.example.lunch.order.coupon.Coupon;
import com.example.lunch.order.coupon.CouponRepository;
import com.example.lunch.order.member.Member;
import com.example.lunch.order.member.MemberRepository;
import com.example.lunch.order.store.MenuItem;
import com.example.lunch.order.store.MenuItemRepository;
import com.example.lunch.order.store.Store;
import com.example.lunch.order.store.StoreRepository;
import java.time.LocalDate;
import java.util.List;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/** 서버가 뜰 때 넣는 처음 데이터. 모두 지어낸 것이다. 사번 E1001 ~ E1040, PIN 은 모두 1234. */
@Component
public class SeedData implements CommandLineRunner {
    private final MemberRepository members;
    private final StoreRepository stores;
    private final MenuItemRepository menus;
    private final CouponRepository coupons;

    public SeedData(MemberRepository members, StoreRepository stores, MenuItemRepository menus, CouponRepository coupons) {
        this.members = members;
        this.stores = stores;
        this.menus = menus;
        this.coupons = coupons;
    }

    @Override
    @Transactional
    public void run(String... args) {
        String[] familyNames = {"김", "이", "박", "최", "정", "강", "조", "윤", "장", "임"};
        String[] givenNames = {"하늘", "도윤", "서연", "지호"};
        String[] departments = {"플랫폼팀", "경영지원팀", "디자인팀", "영업1팀", "고객지원팀"};
        for (int i = 0; i < familyNames.length * givenNames.length; i++) {
            String name = familyNames[i % familyNames.length] + givenNames[i / familyNames.length];
            Member member = members.save(new Member("E" + (1001 + i), name, departments[i % departments.length], "1234", 1200 + (i % 12) * 350));
            if (i % 3 == 0) {
                coupons.save(new Coupon(member.getId(), "WELCOME1000", "첫 주문 1,000원 할인", 1000, 5000, LocalDate.now().plusDays(30)));
            }
        }
        Store korean = stores.save(new Store("한식 코너", "B1 구내식당", true, "13:30", "A"));
        Store snack = stores.save(new Store("분식 코너", "B1 구내식당", true, "14:00", "B"));
        Store salad = stores.save(new Store("샐러드 바", "1층 로비", true, "15:00", "C"));
        Store cafe = stores.save(new Store("카페", "1층 로비", true, "18:00", "D"));
        menus.saveAll(List.of(
                new MenuItem(korean.getId(), "제육덮밥", "덮밥", 6500, 400, "매콤한 제육볶음을 올린 덮밥", 720),
                new MenuItem(korean.getId(), "된장찌개 정식", "정식", 7000, 300, "된장찌개와 반찬 세 가지", 640),
                new MenuItem(korean.getId(), "비빔밥", "덮밥", 6000, 300, "나물 다섯 가지와 달걀", 560),
                new MenuItem(korean.getId(), "불고기 정식", "정식", 8500, 200, "불고기와 쌈 채소", 780),
                new MenuItem(snack.getId(), "떡볶이", "분식", 4500, 300, "밀떡으로 만든 떡볶이", 520),
                new MenuItem(snack.getId(), "김밥", "분식", 3500, 400, "기본 김밥 한 줄", 380),
                new MenuItem(snack.getId(), "라면", "면", 4000, 300, "달걀을 넣은 라면", 510),
                new MenuItem(snack.getId(), "돈가스", "튀김", 7500, 150, "등심 돈가스와 양배추", 840),
                new MenuItem(salad.getId(), "닭가슴살 샐러드", "샐러드", 6800, 60, "닭가슴살과 채소, 오리엔탈 소스", 320),
                new MenuItem(salad.getId(), "연어 포케", "포케", 9500, 25, "연어와 현미밥, 아보카도", 540),
                new MenuItem(salad.getId(), "두부 샐러드", "샐러드", 5800, 60, "구운 두부와 채소", 290),
                new MenuItem(cafe.getId(), "아메리카노", "커피", 2000, 800, "따뜻한 아메리카노", 10),
                new MenuItem(cafe.getId(), "카페라테", "커피", 2800, 600, "우유를 넣은 커피", 150),
                new MenuItem(cafe.getId(), "샌드위치", "빵", 4800, 80, "햄 치즈 샌드위치", 430)));
    }
}

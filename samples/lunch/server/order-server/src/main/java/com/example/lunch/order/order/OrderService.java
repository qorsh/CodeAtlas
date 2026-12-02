package com.example.lunch.order.order;

import com.example.lunch.order.cart.CartItem;
import com.example.lunch.order.cart.CartService;
import com.example.lunch.order.cart.EmptyCartException;
import com.example.lunch.order.coupon.CouponService;
import com.example.lunch.order.member.Member;
import com.example.lunch.order.member.MemberService;
import com.example.lunch.order.notification.NotificationService;
import com.example.lunch.order.payment.PayMethod;
import com.example.lunch.order.payment.PaymentClient;
import com.example.lunch.order.store.MenuItem;
import com.example.lunch.order.store.MenuService;
import com.example.lunch.order.store.Store;
import java.util.ArrayList;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 주문하기, 주문 보기, 취소, 수령. 주문의 상태가 바뀌는 곳은 모두 여기다. */
@Service
public class OrderService {
    private final OrderRepository orders;
    private final MemberService memberService;
    private final CartService cartService;
    private final MenuService menuService;
    private final CouponService couponService;
    private final PaymentClient paymentClient;
    private final NotificationService notifications;
    private final PickupNumbers pickupNumbers;

    public OrderService(OrderRepository orders, MemberService memberService, CartService cartService, MenuService menuService, CouponService couponService,
                        PaymentClient paymentClient, NotificationService notifications, PickupNumbers pickupNumbers) {
        this.orders = orders;
        this.memberService = memberService;
        this.cartService = cartService;
        this.menuService = menuService;
        this.couponService = couponService;
        this.paymentClient = paymentClient;
        this.notifications = notifications;
        this.pickupNumbers = pickupNumbers;
    }

    /**
     * 장바구니에 담긴 것을 주문으로 만든다.
     * 품절 확인 → 쿠폰 확인 → 결제 승인 → 주문 저장 → 장바구니 비우기 → 알림. 중간에 실패하면 앞에서 한 일은 모두 되돌린다.
     */
    @Transactional
    public OrderView place(Long memberId, PayMethod payMethod, Long couponId, String pickupTime) {
        Member member = memberService.get(memberId);
        List<CartItem> cart = cartService.itemsOf(memberId);
        if (cart.isEmpty()) {
            throw new EmptyCartException();
        }
        List<OrderItem> items = new ArrayList<>();
        Store store = null;
        int totalPrice = 0;
        for (CartItem cartItem : cart) {
            MenuItem menu = menuService.take(cartItem.getMenuId(), cartItem.getQuantity());
            items.add(new OrderItem(menu.getId(), menu.getName(), menu.getPrice(), cartItem.getQuantity()));
            totalPrice += menu.getPrice() * cartItem.getQuantity();
            if (store == null) {
                store = menuService.storeOf(menu);
            }
        }
        int discount = couponId == null ? 0 : couponService.use(memberId, couponId, totalPrice);
        Order order = orders.save(new Order(memberId, store.getName(), items, totalPrice, discount, payMethod, couponId, pickupNumbers.next(store), pickupTime));
        if (order.getPaidAmount() > 0) {
            PaymentClient.PaymentResult payment = paymentClient.approve("O-" + order.getId(), member.getEmployeeNo(), order.getPaidAmount(), payMethod);
            order.paidWith(payment.paymentId());
        }
        member.earnPoints(order.getPaidAmount());
        cartService.clear(memberId);
        notifications.orderPaid(memberId, order.getId(), order.getPickupNumber(), order.getStoreName());
        return OrderView.of(order);
    }

    @Transactional(readOnly = true)
    public List<OrderView.Summary> list(Long memberId) {
        return orders.findTop30ByMemberIdOrderByIdDesc(memberId).stream().map(OrderView.Summary::of).toList();
    }

    @Transactional(readOnly = true)
    public OrderView get(Long memberId, Long orderId) {
        return OrderView.of(find(memberId, orderId));
    }

    /** 취소. 조리가 시작되기 전(결제됨)에만 된다. 결제를 취소하고, 수량과 쿠폰을 되돌린다. */
    @Transactional
    public OrderView cancel(Long memberId, Long orderId) {
        Order order = find(memberId, orderId);
        order.cancel();
        if (order.getPaymentId() != null) {
            paymentClient.cancel(order.getPaymentId());
        }
        for (OrderItem item : order.getItems()) {
            menuService.putBack(item.getMenuId(), item.getQuantity());
        }
        if (order.getCouponId() != null) {
            couponService.giveBack(memberId, order.getCouponId());
        }
        notifications.orderCancelled(memberId, order.getId(), order.getPickupNumber());
        return OrderView.of(order);
    }

    /** 수령 확인. 수령 대기 상태일 때만 된다. */
    @Transactional
    public OrderView pickUp(Long memberId, Long orderId) {
        Order order = find(memberId, orderId);
        order.pickUp();
        return OrderView.of(order);
    }

    /** 주방 화면이 조리 상태를 바꾼다. 준비가 끝나면 주문한 사람에게 알린다. */
    @Transactional
    public OrderView changeStatus(Long orderId, OrderStatus next) {
        Order order = orders.findById(orderId).orElseThrow(OrderNotFoundException::new);
        order.moveTo(next);
        if (next == OrderStatus.READY) {
            notifications.orderReady(order.getMemberId(), order.getId(), order.getPickupNumber(), order.getStoreName());
        }
        return OrderView.of(order);
    }

    private Order find(Long memberId, Long orderId) {
        return orders.findByIdAndMemberId(orderId, memberId).orElseThrow(OrderNotFoundException::new);
    }
}

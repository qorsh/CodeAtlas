package com.example.lunch.data.repository

import com.example.lunch.data.model.Coupon
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.LunchApi
import com.example.lunch.data.remote.RedeemCouponRequest

/** 내 쿠폰과 쿠폰 코드 등록. */
class CouponRepository(
    private val api: LunchApi,
    private val errors: ApiErrorConverter,
) {
    suspend fun getCoupons(): List<Coupon> =
        errors.call { api.getCoupons() }

    suspend fun redeem(code: String): Coupon =
        errors.call { api.redeemCoupon(RedeemCouponRequest(code)) }
}

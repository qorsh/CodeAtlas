package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 구내식당의 매장(코너). [closesAt] 은 "13:30" 꼴의 마감 시각이다. */
@Serializable
data class Store(
    val id: Long,
    val name: String,
    val location: String,
    val open: Boolean,
    val closesAt: String,
)

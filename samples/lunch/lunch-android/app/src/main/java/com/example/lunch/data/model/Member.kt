package com.example.lunch.data.model

import kotlinx.serialization.Serializable

/** 로그인한 사원. */
@Serializable
data class Member(
    val id: Long,
    val name: String,
    val employeeNo: String,
    val department: String,
    val points: Int,
)

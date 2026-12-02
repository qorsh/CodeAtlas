package com.example.lunch.data.repository

import com.example.lunch.data.model.MenuItem
import com.example.lunch.data.model.Store
import com.example.lunch.data.remote.ApiErrorConverter
import com.example.lunch.data.remote.LunchApi
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow

/** 매장과 메뉴. */
class StoreRepository(
    private val api: LunchApi,
    private val errors: ApiErrorConverter,
) {
    @Volatile
    private var cachedStores: List<Store> = emptyList()

    private val _menuInvalidations = MutableSharedFlow<Unit>(
        extraBufferCapacity = 1,
        onBufferOverflow = BufferOverflow.DROP_OLDEST,
    )

    // 품절처럼 재고가 달라진 것을 알게 되면 신호가 온다. 메뉴 목록이 이것을 보고 다시 불러온다.
    val menuInvalidations: SharedFlow<Unit> = _menuInvalidations.asSharedFlow()

    suspend fun getStores(): List<Store> {
        val stores = errors.call { api.getStores() }
        cachedStores = stores
        return stores
    }

    // 매장 하나를 받는 API 는 없다. 목록에서 찾는다.
    suspend fun getStore(storeId: Long): Store? {
        val cached = cachedStores.firstOrNull { it.id == storeId }
        return cached ?: getStores().firstOrNull { it.id == storeId }
    }

    suspend fun getMenus(storeId: Long): List<MenuItem> =
        errors.call { api.getStoreMenus(storeId) }

    suspend fun getMenu(menuId: Long): MenuItem =
        errors.call { api.getMenu(menuId) }

    fun invalidateMenus() {
        _menuInvalidations.tryEmit(Unit)
    }
}

package com.example.lunch.data.remote

import java.io.IOException
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import okhttp3.ResponseBody
import retrofit2.HttpException
import retrofit2.Response

/** 2xx 가 아닌 응답의 `{code, message}` 본문을 [ApiException] 으로 바꾼다. */
class ApiErrorConverter(private val json: Json) {

    // 저장소는 API 호출을 이것으로 감싼다. 밖으로는 IOException(그 가운데 ApiException)만 나간다.
    suspend fun <T> call(block: suspend () -> T): T =
        try {
            block()
        } catch (e: HttpException) {
            throw convert(e)
        } catch (e: SerializationException) {
            throw IOException("응답을 해석하지 못했습니다.", e)
        }

    fun convert(exception: HttpException): ApiException =
        toException(exception.code(), exception.response()?.errorBody())

    // Response<T> 로 받는 호출(본문 없는 204)은 HttpException 이 나지 않아 직접 바꾼다.
    fun convert(response: Response<*>): ApiException =
        toException(response.code(), response.errorBody())

    private fun toException(status: Int, body: ResponseBody?): ApiException {
        val error = parse(body)
        return ApiException(
            status = status,
            code = error?.code ?: ErrorCode.UNKNOWN,
            serverMessage = error?.message.orEmpty(),
        )
    }

    private fun parse(body: ResponseBody?): ApiError? {
        val raw = try {
            body?.string()
        } catch (e: IOException) {
            null
        }
        if (raw.isNullOrBlank()) return null
        return try {
            json.decodeFromString(ApiError.serializer(), raw)
        } catch (e: SerializationException) {
            null
        }
    }
}

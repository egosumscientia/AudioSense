package com.audiosense.industrial.data

import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

class ApiException(message: String, val status: Int? = null) : Exception(message)

class ApiClient {
    private val json = Json {
        ignoreUnknownKeys = true
        isLenient = true
        explicitNulls = false
    }

    private val client = OkHttpClient.Builder()
        .connectTimeout(3, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(20, TimeUnit.SECONDS)
        .build()

    private fun url(baseUrl: String, path: String): okhttp3.HttpUrl {
        val base = baseUrl.trimEnd('/')
        return (base + path).toHttpUrlOrNull()
            ?: throw ApiException("URL de conexión no válida: $baseUrl")
    }

    private fun get(baseUrl: String, path: String, params: Map<String, String> = emptyMap()): String {
        val builder = url(baseUrl, path).newBuilder()
        params.forEach { (key, value) -> builder.addQueryParameter(key, value) }
        val request = Request.Builder().url(builder.build()).get().build()
        return execute(request)
    }

    private fun execute(request: Request): String {
        try {
            client.newCall(request).execute().use { response ->
                val body = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    throw ApiException(
                        "El backend respondió ${response.code}. ${body.take(160)}",
                        response.code,
                    )
                }
                return body
            }
        } catch (e: ApiException) {
            throw e
        } catch (e: IOException) {
            throw ApiException("Sin conexión con el backend: ${e.message ?: "error de red"}")
        }
    }

    suspend fun health(baseUrl: String): Health = withContext(Dispatchers.IO) {
        json.decodeFromString(Health.serializer(), get(baseUrl, "/v3/platform/health"))
    }

    suspend fun dashboard(baseUrl: String): Pair<Dashboard, String> = withContext(Dispatchers.IO) {
        val raw = get(baseUrl, "/v3/platform/dashboard")
        json.decodeFromString(Dashboard.serializer(), raw) to raw
    }

    suspend fun signal(baseUrl: String, assetId: String, sensorId: String? = null): SignalResponse =
        withContext(Dispatchers.IO) {
            val params = buildMap {
                put("asset_id", assetId)
                put("max_waveform_points", "512")
                put("max_spectrum_bins", "256")
                if (!sensorId.isNullOrBlank()) put("sensor_id", sensorId)
            }
            json.decodeFromString(
                SignalResponse.serializer(),
                get(baseUrl, "/v3/platform/signals", params),
            )
        }

    suspend fun history(
        baseUrl: String,
        assetId: String? = null,
        provenance: String? = null,
        condition: String? = null,
        page: Int = 1,
        perPage: Int = 25,
    ): HistoryPage = withContext(Dispatchers.IO) {
        val params = buildMap {
            put("page", page.toString())
            put("per_page", perPage.toString())
            put("order", "asc")
            if (!assetId.isNullOrBlank()) put("asset_id", assetId)
            if (!provenance.isNullOrBlank()) put("provenance", provenance)
            if (!condition.isNullOrBlank()) put("condition", condition)
        }
        json.decodeFromString(
            HistoryPage.serializer(),
            get(baseUrl, "/v3/platform/history", params),
        )
    }

    suspend fun compare(
        baseUrl: String,
        metric: String,
        baselineAsset: String,
        targetAsset: String,
    ): CompareResponse = withContext(Dispatchers.IO) {
        val params = mapOf(
            "metric" to metric,
            "baseline_asset" to baselineAsset,
            "target_asset" to targetAsset,
        )
        json.decodeFromString(
            CompareResponse.serializer(),
            get(baseUrl, "/v3/platform/compare", params),
        )
    }

    suspend fun analyze(baseUrl: String, wav: ByteArray, filename: String): AnalyzeResponse =
        withContext(Dispatchers.IO) {
            val body = MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart(
                    "file",
                    filename,
                    wav.toRequestBody("audio/wav".toMediaType()),
                )
                .build()
            val builder = url(baseUrl, "/analyze").newBuilder()
                .addQueryParameter("machine_type", "generic")
            val request = Request.Builder().url(builder.build()).post(body).build()
            json.decodeFromString(AnalyzeResponse.serializer(), execute(request))
        }
}

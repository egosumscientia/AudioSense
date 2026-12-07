package com.audiosense.industrial.data

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.serialization.json.Json

enum class Tab(val label: String) {
    DASHBOARD("Panel"),
    SIGNAL("Señal"),
    HISTORY("Histórico"),
    COMPARE("Comparar"),
    ACQUISITION("Adquisición"),
}

data class SignalState(
    val data: SignalResponse? = null,
    val loading: Boolean = false,
    val error: String? = null,
    val cached: Boolean = false,
)

data class HistoryState(
    val data: HistoryPage? = null,
    val loading: Boolean = false,
    val error: String? = null,
    val cached: Boolean = false,
)

data class CompareState(
    val data: CompareResponse? = null,
    val loading: Boolean = false,
    val error: String? = null,
)

class AppState(context: Context) {
    val settings = SettingsStore(context)
    val api = ApiClient()
    private val json = Json { ignoreUnknownKeys = true; isLenient = true; explicitNulls = false }

    var baseUrl by mutableStateOf(settings.baseUrl)
        private set
    var tab by mutableStateOf(Tab.DASHBOARD)
    var dashboard by mutableStateOf(DashboardState())
        private set

    var signalAsset by mutableStateOf("fan-01")
    var signalState by mutableStateOf(SignalState())
        private set
    var historyAsset by mutableStateOf<String?>(null)
    var historyProvenance by mutableStateOf<String?>(null)
    var historyCondition by mutableStateOf<String?>(null)
    var historyPage by mutableStateOf(1)
    var historyState by mutableStateOf(HistoryState())
        private set
    var compareMetric by mutableStateOf("rms_dbfs")
    var compareBaseline by mutableStateOf("fan-01")
    var compareTarget by mutableStateOf("pump-01")
    var compareState by mutableStateOf(CompareState())
        private set

    val assets: List<AssetInfo>
        get() = dashboard.dashboard?.catalog?.assets
            ?: dashboard.dashboard?.assets?.map {
                AssetInfo(it.asset_id, it.name, it.family, it.zone, it.description)
            }
            ?: emptyList()

    suspend fun refreshDashboard() {
        dashboard = dashboard.copy(connection = ConnectionState.LOADING, error = null)
        try {
            val (data, raw) = api.dashboard(baseUrl)
            settings.cachedDashboard = raw
            settings.cachedDashboardAt = System.currentTimeMillis()
            dashboard = DashboardState(
                dashboard = data,
                connection = ConnectionState.ONLINE,
                cachedAt = System.currentTimeMillis(),
            )
            ensureSelections()
        } catch (exc: Exception) {
            val cachedRaw = settings.cachedDashboard
            val cached = cachedRaw?.let {
                runCatching { json.decodeFromString(Dashboard.serializer(), it) }.getOrNull()
            }
            dashboard = if (cached != null) {
                DashboardState(
                    dashboard = cached,
                    connection = ConnectionState.CACHED,
                    cachedAt = settings.cachedDashboardAt.takeIf { it > 0 },
                    error = exc.message,
                )
            } else {
                DashboardState(
                    dashboard = null,
                    connection = ConnectionState.OFFLINE,
                    error = exc.message,
                )
            }
        }
    }

    suspend fun testConnection(url: String): String = try {
        val health = api.health(SettingsStore.normalizeBase(url))
        val backend = health.repository["backend"]?.toString()?.trim('"') ?: "desconocido"
        "Conexión correcta · esquema ${health.schema_version} · repositorio $backend · dBFS no es SPL"
    } catch (exc: Exception) {
        "Sin conexión: ${exc.message}"
    }

    fun updateBaseUrl(url: String) {
        val normalized = SettingsStore.normalizeBase(url)
        settings.baseUrl = normalized
        baseUrl = normalized
    }

    suspend fun loadSignal() {
        signalState = signalState.copy(loading = true, error = null)
        signalState = try {
            val data = api.signal(baseUrl, signalAsset)
            settings.cachedSignal = json.encodeToString(SignalResponse.serializer(), data)
            settings.cachedSignalAsset = signalAsset
            SignalState(data = data, loading = false)
        } catch (exc: Exception) {
            val cached = settings.cachedSignal
                ?.takeIf { settings.cachedSignalAsset == signalAsset }
                ?.let { runCatching { json.decodeFromString(SignalResponse.serializer(), it) }.getOrNull() }
            SignalState(
                data = cached ?: signalState.data,
                loading = false,
                error = exc.message,
                cached = cached != null,
            )
        }
    }

    suspend fun loadHistory() {
        historyState = historyState.copy(loading = true, error = null)
        val key = "$historyAsset|$historyProvenance|$historyCondition|$historyPage"
        historyState = try {
            val data = api.history(
                baseUrl = baseUrl,
                assetId = historyAsset,
                provenance = historyProvenance,
                condition = historyCondition,
                page = historyPage,
            )
            settings.cachedHistory = json.encodeToString(HistoryPage.serializer(), data)
            settings.cachedHistoryKey = key
            HistoryState(data = data, loading = false)
        } catch (exc: Exception) {
            val cached = settings.cachedHistory
                ?.takeIf { settings.cachedHistoryKey == key }
                ?.let { runCatching { json.decodeFromString(HistoryPage.serializer(), it) }.getOrNull() }
            HistoryState(
                data = cached ?: historyState.data,
                loading = false,
                error = exc.message,
                cached = cached != null,
            )
        }
    }

    suspend fun loadCompare() {
        compareState = compareState.copy(loading = true, error = null)
        compareState = try {
            CompareState(
                data = api.compare(baseUrl, compareMetric, compareBaseline, compareTarget),
                loading = false,
            )
        } catch (exc: Exception) {
            CompareState(data = compareState.data, loading = false, error = exc.message)
        }
    }

    private fun ensureSelections() {
        val ids = assets.map { it.asset_id }
        if (ids.isEmpty()) return
        if (signalAsset !in ids) signalAsset = ids.first()
        if (compareBaseline !in ids) compareBaseline = ids.first()
        if (compareTarget !in ids || compareTarget == compareBaseline) {
            compareTarget = ids.firstOrNull { it != compareBaseline } ?: ids.first()
        }
    }
}

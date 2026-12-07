package com.audiosense.industrial.data

import android.content.Context

class SettingsStore(context: Context) {
    private val prefs = context.applicationContext
        .getSharedPreferences("audiosense_settings", Context.MODE_PRIVATE)

    var baseUrl: String
        get() = prefs.getString(KEY_BASE_URL, DEFAULT_BASE_URL) ?: DEFAULT_BASE_URL
        set(value) = prefs.edit().putString(KEY_BASE_URL, normalizeBase(value)).apply()

    var microphoneEnabled: Boolean
        get() = prefs.getBoolean(KEY_MIC, false)
        set(value) = prefs.edit().putBoolean(KEY_MIC, value).apply()

    var cachedDashboard: String?
        get() = prefs.getString(KEY_DASHBOARD, null)
        set(value) = prefs.edit().putString(KEY_DASHBOARD, value).apply()

    var cachedDashboardAt: Long
        get() = prefs.getLong(KEY_DASHBOARD_AT, 0L)
        set(value) = prefs.edit().putLong(KEY_DASHBOARD_AT, value).apply()

    var cachedSignal: String?
        get() = prefs.getString(KEY_SIGNAL, null)
        set(value) = prefs.edit().putString(KEY_SIGNAL, value).apply()

    var cachedSignalAsset: String?
        get() = prefs.getString(KEY_SIGNAL_ASSET, null)
        set(value) = prefs.edit().putString(KEY_SIGNAL_ASSET, value).apply()

    var cachedHistory: String?
        get() = prefs.getString(KEY_HISTORY, null)
        set(value) = prefs.edit().putString(KEY_HISTORY, value).apply()

    var cachedHistoryKey: String?
        get() = prefs.getString(KEY_HISTORY_KEY, null)
        set(value) = prefs.edit().putString(KEY_HISTORY_KEY, value).apply()

    fun clearCache() {
        prefs.edit()
            .remove(KEY_DASHBOARD)
            .remove(KEY_DASHBOARD_AT)
            .remove(KEY_SIGNAL)
            .remove(KEY_SIGNAL_ASSET)
            .remove(KEY_HISTORY)
            .remove(KEY_HISTORY_KEY)
            .apply()
    }

    companion object {
        const val DEFAULT_BASE_URL = "http://10.0.2.2:8000"
        private const val KEY_BASE_URL = "base_url"
        private const val KEY_MIC = "microphone_enabled"
        private const val KEY_DASHBOARD = "cached_dashboard"
        private const val KEY_DASHBOARD_AT = "cached_dashboard_at"
        private const val KEY_SIGNAL = "cached_signal"
        private const val KEY_SIGNAL_ASSET = "cached_signal_asset"
        private const val KEY_HISTORY = "cached_history"
        private const val KEY_HISTORY_KEY = "cached_history_key"

        fun normalizeBase(raw: String): String {
            var value = raw.trim()
            if (value.isEmpty()) return DEFAULT_BASE_URL
            if (!value.startsWith("http://") && !value.startsWith("https://")) {
                value = "http://$value"
            }
            return value.trimEnd('/')
        }
    }
}

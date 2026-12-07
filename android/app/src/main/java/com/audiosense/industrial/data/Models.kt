package com.audiosense.industrial.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Indicator(
    val value: Double? = null,
    val label: String = "",
    val unit: String = "",
    val description: String = "",
)

@Serializable
data class Kpis(
    val assets_total: Int = 0,
    val assets_online: Int = 0,
    val assets_degraded: Int = 0,
    val assets_offline: Int = 0,
    val readings_total: Int = 0,
    val active_alarms: Int = 0,
    val last_update: String? = null,
    val measurements_by_source: Map<String, Int> = emptyMap(),
    val units: String = "",
    val not_spl: Boolean = true,
)

@Serializable
data class SensorInfo(
    val sensor_id: String = "",
    val asset_id: String = "",
    val kind: String = "",
    val sample_rate_hz: Double = 0.0,
    val channels: Int = 0,
    val bandwidth_hz: Double = 0.0,
    val calibration_status: String = "",
    val provenance: String = "",
    val unit: String = "",
    val not_spl: Boolean = true,
)

@Serializable
data class AssetInfo(
    val asset_id: String = "",
    val name: String = "",
    val family: String = "",
    val zone: String = "",
    val description: String = "",
)

@Serializable
data class Catalog(
    val assets: List<AssetInfo> = emptyList(),
    val sensors: List<SensorInfo> = emptyList(),
)

@Serializable
data class Alarm(
    val rule_id: String = "",
    val feature: String = "",
    val value: Double = 0.0,
    val threshold: Double = 0.0,
    val comparator: String = "",
    val unit: String = "",
    val triggered: Boolean = true,
    val margin: Double = 0.0,
    val result_type: String = "",
    val is_diagnosis: Boolean = false,
    val claim: String = "",
    val asset_id: String = "",
    val sensor_id: String = "",
    val reading_id: String = "",
    val recorded_at: String = "",
)

@Serializable
data class AlarmRule(
    val rule_id: String = "",
    val feature: String = "",
    val comparator: String = "",
    val threshold: Double = 0.0,
    val unit: String = "",
    val description: String = "",
    val result_type: String = "",
    val is_diagnosis: Boolean = false,
)

@Serializable
data class AcquisitionHealth(
    val status: String = "unknown",
    val buffer_dropped_blocks: Int = 0,
    val lost_blocks: Int = 0,
    val source_gaps: Int = 0,
    val loss_invariant_holds: Boolean = true,
    val last_sync: String = "",
    val clock_offset_ns: Long? = null,
    val delay_ns: Long? = null,
    val jitter_ns: Double? = null,
)

@Serializable
data class SensorReading(
    val sensor_id: String = "",
    val sensor: SensorInfo = SensorInfo(),
    val latest_reading_id: String = "",
    val recorded_at: String = "",
    val condition: String = "",
    val condition_label: String = "",
    val provenance: String = "",
    val signal_sha256: String = "",
    val indicators: Map<String, Indicator> = emptyMap(),
    val health: AcquisitionHealth = AcquisitionHealth(),
    val alarms: List<Alarm> = emptyList(),
    val not_a_diagnosis: Boolean = true,
)

@Serializable
data class Asset(
    val asset_id: String = "",
    val name: String = "",
    val family: String = "",
    val zone: String = "",
    val description: String = "",
    val status: String = "",
    val last_seen: String? = null,
    val sensors: List<SensorReading> = emptyList(),
    val active_alarms: List<Alarm> = emptyList(),
    val acquired_blocks: Int = 0,
)

@Serializable
data class UnitPolicy(
    val levels: String = "",
    val not_spl: Boolean = true,
    val statement: String = "",
)

@Serializable
data class ProvenancePolicy(
    val allowed: List<String> = emptyList(),
    val current: String = "",
    val statement: String = "",
)

@Serializable
data class Dashboard(
    val schema_version: String = "",
    val platform_version: String = "",
    val data_version: String = "",
    val generated_at: String = "",
    val kpis: Kpis = Kpis(),
    val catalog: Catalog = Catalog(),
    val assets: List<Asset> = emptyList(),
    val active_alarms: List<Alarm> = emptyList(),
    val alarm_rules: List<AlarmRule> = emptyList(),
    val unit_policy: UnitPolicy = UnitPolicy(),
    val provenance_policy: ProvenancePolicy = ProvenancePolicy(),
    val limitations: List<String> = emptyList(),
)

@Serializable
data class Waveform(
    val times_s: List<Double> = emptyList(),
    val amplitude: List<Double> = emptyList(),
    val unit: String = "",
    val points: Int = 0,
)

@Serializable
data class Spectrum(
    val freqs_hz: List<Double> = emptyList(),
    val amplitude: List<Double> = emptyList(),
    val resolution_hz: Double = 0.0,
    val window: String = "",
    val unit: String = "",
    val peak_hz: Double = 0.0,
    val bins: Int = 0,
)

@Serializable
data class SignalReading(
    val reading_id: String = "",
    val asset_id: String = "",
    val sensor_id: String = "",
    val recorded_at: String = "",
    val condition: String = "",
    val condition_label: String = "",
    val provenance: String = "",
    val signal_sha256: String = "",
    val indicators: Map<String, Double> = emptyMap(),
    val indicator_meta: Map<String, Indicator> = emptyMap(),
    val acquisition_health: AcquisitionHealth = AcquisitionHealth(),
    val units_policy: String = "",
    val not_a_diagnosis: Boolean = true,
)

@Serializable
data class SignalResponse(
    val reading: SignalReading = SignalReading(),
    val signal_sha256: String = "",
    val reconstructed: Boolean = false,
    val sample_rate_hz: Double = 0.0,
    val samples: Int = 0,
    val duration_s: Double = 0.0,
    val channels: Int = 0,
    val waveform: Waveform = Waveform(),
    val spectrum: Spectrum = Spectrum(),
    val provenance: String = "",
    val calibration_status: String = "",
    val units_policy: String = "",
    val not_spl: Boolean = true,
    val not_a_diagnosis: Boolean = true,
)

@Serializable
data class ReadingItem(
    val reading_id: String = "",
    val asset_id: String = "",
    val sensor_id: String = "",
    val recorded_at: String = "",
    val condition: String = "",
    val provenance: String = "",
    val signal_sha256: String = "",
    val indicators: Map<String, Double> = emptyMap(),
    val acquisition_health: AcquisitionHealth = AcquisitionHealth(),
)

@Serializable
data class HistoryPage(
    val items: List<ReadingItem> = emptyList(),
    val page: Int = 1,
    val per_page: Int = 25,
    val total: Int = 0,
    val pages: Int = 0,
    val has_next: Boolean = false,
    val has_prev: Boolean = false,
    val order: String = "asc",
    val result_sha256: String = "",
    val deterministic: Boolean = false,
)

@Serializable
data class Interval(
    val label: String = "",
    val n: Int = 0,
    val mean: Double = 0.0,
    val sd: Double = 0.0,
    val se: Double = 0.0,
    val confidence: Double = 0.95,
    val ci_low: Double = 0.0,
    val ci_high: Double = 0.0,
    val half_width: Double = 0.0,
    val sufficient: Boolean = false,
)

@Serializable
data class ComparisonStats(
    val difference: Double = 0.0,
    val se: Double = 0.0,
    val df: Double = 0.0,
    val t: Double = 0.0,
    val p_value: Double = 0.0,
    val reliable: Boolean = false,
    val numeric_warning: String? = null,
    val confidence: Double = 0.95,
    val ci_low: Double = 0.0,
    val ci_high: Double = 0.0,
    val cohen_d: Double = 0.0,
    val effect_label: String = "",
    val n_first: Int = 0,
    val n_second: Int = 0,
    val result_type: String = "",
    val is_diagnosis: Boolean = false,
)

@Serializable
data class CompareResponse(
    val schema_version: String = "",
    val platform_version: String = "",
    val metric: String = "",
    val indicator: Indicator = Indicator(),
    val baseline: Interval = Interval(),
    val target: Interval = Interval(),
    val comparison: ComparisonStats = ComparisonStats(),
    val sample_sufficient: Boolean = false,
    val conclusion: String = "",
    val result_type: String = "",
    val is_diagnosis: Boolean = false,
    val claim: String = "",
    val method: Map<String, String> = emptyMap(),
)

@Serializable
data class AnalyzeResponse(
    val rms_db: Double? = null,
    val rms_amplitude: Double? = null,
    val peak_dbfs: Double? = null,
    val dominant_freq_hz: Double? = null,
    val snr_db: Double? = null,
    val flatness: Double? = null,
    val crest_factor: Double? = null,
    val band_levels: List<Double?> = emptyList(),
    val band_edges_hz: List<Double> = emptyList(),
    val status: String = "",
    val is_anomaly: Boolean = false,
    val mensaje: String = "",
    val analysis_method: String = "",
    val heuristic_validation: String = "",
    val result_type: String = "",
    val data_source: String = "",
    val analysis_units: Map<String, String> = emptyMap(),
    val sample_rate_hz: Double = 0.0,
    val duration_s: Double = 0.0,
    val samples: Int = 0,
    val filename: String = "",
)

@Serializable
data class Health(
    val status: String = "",
    val schema_version: String = "",
    val repository: Map<String, kotlinx.serialization.json.JsonElement> = emptyMap(),
    val not_spl: Boolean = true,
    val not_a_diagnosis: Boolean = true,
)

enum class ConnectionState { ONLINE, CACHED, OFFLINE, LOADING }

data class DashboardState(
    val dashboard: Dashboard? = null,
    val connection: ConnectionState = ConnectionState.LOADING,
    val cachedAt: Long? = null,
    val error: String? = null,
)

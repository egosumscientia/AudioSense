package com.audiosense.industrial.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.audiosense.industrial.data.AssetInfo
import com.audiosense.industrial.data.HistoryState
import com.audiosense.industrial.data.ReadingItem

@Composable
fun HistoryScreen(
    state: HistoryState,
    assets: List<AssetInfo>,
    assetFilter: String?,
    provenanceFilter: String?,
    conditionFilter: String?,
    page: Int,
    onAsset: (String?) -> Unit,
    onProvenance: (String?) -> Unit,
    onCondition: (String?) -> Unit,
    onPage: (Int) -> Unit,
    onRefresh: () -> Unit,
) {
    val data = state.data
    LazyColumn(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(title = "Filtros", subtitle = "Consultas deterministas y paginadas") {
                OptionDropdown(
                    label = "Activo",
                    selected = assetFilter,
                    options = assets.map { it.asset_id to "${it.name} (${it.asset_id})" },
                    onSelected = onAsset,
                )
                OptionDropdown(
                    label = "Procedencia",
                    selected = provenanceFilter,
                    options = listOf(
                        "real" to "real",
                        "synthetic" to "synthetic",
                        "unknown" to "unknown",
                    ),
                    onSelected = onProvenance,
                )
                OptionDropdown(
                    label = "Condición",
                    selected = conditionFilter,
                    options = listOf(
                        "nominal" to "Nominal",
                        "carga_alta" to "Carga alta",
                        "carga_baja" to "Carga baja",
                    ),
                    onSelected = onCondition,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = onRefresh) { Text("Consultar") }
                }
            }
        }
        if (state.loading) item { CircularProgressIndicator() }
        if (state.error != null) {
            item {
                SectionCard(title = "Error en el histórico") {
                    Text(state.error, color = MaterialTheme.colorScheme.error)
                    if (state.cached) {
                        Text(
                            text = "Sin conexión · mostrando la última consulta en caché local.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.tertiary,
                        )
                    }
                }
            }
        }
        if (data != null) {
            item {
                Text(
                    text = "${data.total} lecturas · página ${data.page} de ${data.pages.coerceAtLeast(1)}",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
            }
            items(data.items, key = { it.reading_id }) { reading -> ReadingCard(reading) }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = { onPage(page - 1) },
                        enabled = data.has_prev && !state.loading,
                    ) { Text("Anterior") }
                    OutlinedButton(
                        onClick = { onPage(page + 1) },
                        enabled = data.has_next && !state.loading,
                    ) { Text("Siguiente") }
                }
            }
            item {
                SectionCard(title = "Reproducibilidad") {
                    InfoRow("result_sha256", shortHash(data.result_sha256))
                    InfoRow("Determinista", if (data.deterministic) "sí" else "no")
                    InfoRow("Orden", data.order)
                    Text(
                        text = "Los filtros se validan en el backend; la app no recalcula indicadores.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}

@Composable
private fun ReadingCard(reading: ReadingItem) {
    SectionCard(title = reading.reading_id, subtitle = "${reading.asset_id} · ${reading.sensor_id}") {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            StatusChip(text = reading.provenance, tone = reading.provenance)
            StatusChip(text = reading.condition, tone = reading.condition)
        }
        InfoRow("Registrada", formatTimestamp(reading.recorded_at))
        val rms = reading.indicators["rms_dbfs"]
        val dominant = reading.indicators["dominant_hz"]
        val crest = reading.indicators["crest_factor"]
        InfoRow("RMS", "${formatNumber(rms)} dBFS · no SPL")
        InfoRow("Dominante", "${formatNumber(dominant, 0)} Hz")
        InfoRow("Factor de cresta", formatNumber(crest))
        InfoRow("SHA-256", shortHash(reading.signal_sha256))
        InfoRow(
            "Salud adquisición",
            "${reading.acquisition_health.status} · pérdidas ${reading.acquisition_health.lost_blocks}",
        )
    }
}

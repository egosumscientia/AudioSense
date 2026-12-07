package com.audiosense.industrial.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.audiosense.industrial.data.Asset
import com.audiosense.industrial.data.ConnectionState
import com.audiosense.industrial.data.DashboardState
import com.audiosense.industrial.data.SensorReading

@Composable
fun DashboardScreen(state: DashboardState) {
    val dashboard = state.dashboard
    LazyColumn(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item { ConnectionBanner(state) }
        if (dashboard == null) {
            item {
                SectionCard(
                    title = "Sin datos disponibles",
                    subtitle = "No hay conexión con el backend y no existe una copia local.",
                ) {
                    Text(
                        text = "Verifique la URL en Ajustes. Dirección por defecto del emulador: " +
                            "http://10.0.2.2:8000",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    if (state.error != null) {
                        Text(
                            text = state.error,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                }
            }
            return@LazyColumn
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                KpiTile("Activos", dashboard.kpis.assets_total.toString(), Modifier.weight(1f))
                KpiTile("En línea", dashboard.kpis.assets_online.toString(), Modifier.weight(1f))
                KpiTile("Alarmas", dashboard.kpis.active_alarms.toString(), Modifier.weight(1f))
                KpiTile("Lecturas", dashboard.kpis.readings_total.toString(), Modifier.weight(1f))
            }
        }
        item {
            SectionCard(
                title = "Política de unidades y procedencia",
                subtitle = dashboard.unit_policy.statement,
            ) {
                InfoRow("Niveles", dashboard.unit_policy.levels)
                InfoRow(
                    "Procedencia actual",
                    dashboard.provenance_policy.current.ifBlank { "desconocida" },
                    dashboard.provenance_policy.statement,
                )
                InfoRow("Esquema", "${dashboard.schema_version} · plataforma ${dashboard.platform_version}")
                InfoRow("Actualizado", formatTimestamp(dashboard.generated_at))
            }
        }
        item {
            Text(
                text = "Activos y sensores",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(top = 4.dp),
            )
        }
        items(dashboard.assets, key = { it.asset_id }) { asset ->
            AssetCard(asset)
        }
        item {
            Text(
                text = "Alarmas activas (${dashboard.active_alarms.size})",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(top = 4.dp),
            )
        }
        if (dashboard.active_alarms.isEmpty()) {
            item { Text("Sin alarmas activas.", style = MaterialTheme.typography.bodyMedium) }
        } else {
            items(dashboard.active_alarms, key = { "${it.asset_id}-${it.rule_id}-${it.reading_id}" }) {
                AlarmCard(it)
            }
        }
        item {
            SectionCard(title = "Limitaciones declaradas") {
                dashboard.limitations.forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
                Text(
                    text = "Las alarmas son cambios medibles configurables; no son diagnósticos.",
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = FontWeight.Medium,
                )
            }
        }
    }
}

@Composable
private fun KpiTile(label: String, value: String, modifier: Modifier = Modifier) {
    androidx.compose.material3.Card(modifier = modifier) {
        Column(Modifier.padding(12.dp)) {
            Text(value, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(
                label,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun ConnectionBanner(state: DashboardState) {
    val text: String
    val tone: String
    when (state.connection) {
        ConnectionState.ONLINE -> {
            text = "En línea · datos del backend ${state.dashboard?.schema_version ?: ""}"
            tone = "ok"
        }
        ConnectionState.CACHED -> {
            text = "Sin conexión · copia local de ${formatTimestamp(state.cachedAt?.let { millisToIso(it) })}"
            tone = "cached"
        }
        ConnectionState.OFFLINE -> {
            text = "Sin conexión · no hay copia local"
            tone = "error"
        }
        ConnectionState.LOADING -> {
            text = "Consultando el backend…"
            tone = "cached"
        }
    }
    SectionCard(title = "Estado de conexión") {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (state.connection == ConnectionState.LOADING) {
                CircularProgressIndicator(modifier = Modifier.padding(4.dp))
            }
            StatusChip(text = text, tone = tone)
        }
        if (state.error != null) {
            Text(
                text = state.error,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
            )
        }
        Text(
            text = "La copia local permite consulta offline; las escrituras no se simulan sin contrato.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun AssetCard(asset: Asset) {
    SectionCard(
        title = asset.name,
        subtitle = "${asset.asset_id} · ${asset.family} · ${asset.zone}",
    ) {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            StatusChip(text = asset.status, tone = asset.status)
            Text(
                text = "Bloques: ${asset.acquired_blocks}",
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (asset.description.isNotBlank()) {
            Text(asset.description, style = MaterialTheme.typography.bodySmall)
        }
        asset.sensors.forEach { sensor -> SensorBlock(sensor) }
        if (asset.active_alarms.isNotEmpty()) {
            Text(
                text = "${asset.active_alarms.size} alarma(s) de cambio medible",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.tertiary,
                fontWeight = FontWeight.Medium,
            )
        }
    }
}

@Composable
private fun SensorBlock(sensor: SensorReading) {
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = "${sensor.sensor_id} · ${sensor.sensor.kind}",
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.SemiBold,
            )
            StatusChip(text = sensor.health.status, tone = sensor.health.status)
        }
        Text(
            text = "${sensor.condition_label} · ${sensor.provenance} · " +
                "${sensor.sensor.calibration_status}",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        val rms = sensor.indicators["rms_dbfs"]
        val dominant = sensor.indicators["dominant_hz"]
        val crest = sensor.indicators["crest_factor"]
        Text(
            text = "RMS ${formatNumber(rms?.value)} ${rms?.unit ?: "dBFS"} · " +
                "dominante ${formatNumber(dominant?.value, 0)} Hz · " +
                "cresta ${formatNumber(crest?.value)}",
            style = MaterialTheme.typography.bodySmall,
        )
        Text(
            text = "Pérdidas ${sensor.health.lost_blocks} · gaps ${sensor.health.source_gaps} · " +
                "buffer ${sensor.health.buffer_dropped_blocks} · invariante " +
                if (sensor.health.loss_invariant_holds) "válido" else "violado",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun AlarmCard(alarm: com.audiosense.industrial.data.Alarm) {
    SectionCard(title = alarm.rule_id, subtitle = "${alarm.asset_id} · ${alarm.sensor_id}") {
        StatusChip(
            text = if (alarm.is_diagnosis) "Diagnóstico" else "Cambio medible · no diagnóstico",
            tone = if (alarm.is_diagnosis) "error" else "degraded",
        )
        InfoRow("Magnitud", "${alarm.feature} = ${formatNumber(alarm.value)} ${alarm.unit}")
        InfoRow("Umbral", "${alarm.comparator} ${formatNumber(alarm.threshold)} ${alarm.unit}")
        InfoRow("Margen", formatNumber(alarm.margin))
        InfoRow("Lectura", alarm.reading_id)
        InfoRow("Registrada", formatTimestamp(alarm.recorded_at))
        Text(alarm.claim, style = MaterialTheme.typography.bodySmall)
    }
}

private fun millisToIso(millis: Long): String =
    java.time.Instant.ofEpochMilli(millis).toString()

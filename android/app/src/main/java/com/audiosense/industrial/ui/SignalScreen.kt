package com.audiosense.industrial.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.audiosense.industrial.data.AssetInfo
import com.audiosense.industrial.data.SignalState

@Composable
fun SignalScreen(
    state: SignalState,
    assets: List<AssetInfo>,
    selected: String,
    onSelect: (String) -> Unit,
    onRefresh: () -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            AssetDropdown(
                label = "Activo",
                selected = selected,
                assets = assets,
                onSelected = onSelect,
            )
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = onRefresh) { Text("Actualizar señal") }
            }
        }
        if (state.loading && state.data == null) {
            item { CircularProgressIndicator() }
        }
        if (state.error != null) {
            item {
                SectionCard(title = "Error al consultar la señal") {
                    Text(state.error, color = MaterialTheme.colorScheme.error)
                    if (state.cached) {
                        Text(
                            text = "Sin conexión · mostrando la última señal en caché local.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.tertiary,
                        )
                    }
                }
            }
        }
        val data = state.data
        if (data != null) {
            item {
                SectionCard(title = "Lectura representativa", subtitle = data.reading.reading_id) {
                    InfoRow("Activo", "${data.reading.asset_id} · ${data.reading.sensor_id}")
                    InfoRow("Condición", data.reading.condition_label.ifBlank { data.reading.condition })
                    InfoRow("Procedencia", data.provenance)
                    InfoRow("Calibración", data.calibration_status)
                    InfoRow("Registrada", formatTimestamp(data.reading.recorded_at))
                    InfoRow("Muestreo", "${formatNumber(data.sample_rate_hz, 0)} Hz · ${data.samples} muestras")
                    InfoRow("Duración", "${formatNumber(data.duration_s, 3)} s")
                    InfoRow("SHA-256 señal", shortHash(data.signal_sha256))
                    Text(
                        text = "Reconstruida: ${if (data.reconstructed) "sí" else "no"} · " +
                            "canales ${data.channels}",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            item {
                SectionCard(
                    title = "Forma de onda",
                    subtitle = "Unidad: ${data.waveform.unit} · ${data.waveform.points} puntos",
                ) {
                    WaveformChart(data.waveform.amplitude, data.waveform.unit)
                    if (data.waveform.amplitude.isNotEmpty()) {
                        Text(
                            text = "min ${formatNumber(data.waveform.amplitude.min(), 4)} · " +
                                "max ${formatNumber(data.waveform.amplitude.max(), 4)}",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
            item {
                SectionCard(
                    title = "Espectro de amplitud",
                    subtitle = "Ventana ${data.spectrum.window} · ${data.spectrum.bins} bins · " +
                        "pico ${formatNumber(data.spectrum.peak_hz, 0)} Hz",
                ) {
                    SpectrumChart(
                        freqs = data.spectrum.freqs_hz,
                        amplitudes = data.spectrum.amplitude,
                        unit = data.spectrum.unit,
                        peakHz = data.spectrum.peak_hz,
                    )
                    Text(
                        text = "Resolución ${formatNumber(data.spectrum.resolution_hz, 2)} Hz · " +
                            "unidad ${data.spectrum.unit}",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            item {
                SectionCard(
                    title = "Indicadores DSP del backend",
                    subtitle = "Calculados por el núcleo científico; la app no duplica algoritmos.",
                ) {
                    data.reading.indicator_meta.entries
                        .sortedBy { it.value.label }
                        .forEach { (key, meta) ->
                            val value = data.reading.indicators[key]
                            InfoRow(
                                label = meta.label.ifBlank { key },
                                value = "${formatNumber(value)} ${meta.unit}",
                                hint = meta.description,
                            )
                        }
                }
            }
            item {
                SectionCard(title = "Unidades y límites") {
                    Text(data.units_policy, style = MaterialTheme.typography.bodyMedium)
                    Text(
                        text = "dBFS no es SPL. No hay calibración instrumental en esta etapa.",
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium,
                    )
                    if (data.reading.acquisition_health.lost_blocks > 0) {
                        Text(
                            text = "Pérdidas declaradas: ${data.reading.acquisition_health.lost_blocks}",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
        }
    }
}

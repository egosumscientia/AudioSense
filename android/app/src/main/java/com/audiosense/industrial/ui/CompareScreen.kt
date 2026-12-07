package com.audiosense.industrial.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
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
import com.audiosense.industrial.data.CompareResponse
import com.audiosense.industrial.data.CompareState
import com.audiosense.industrial.data.Interval

private val METRICS = listOf(
    "rms_dbfs" to "Nivel RMS (dBFS)",
    "crest_factor" to "Factor de cresta",
    "dominant_hz" to "Frecuencia dominante (Hz)",
    "centroid_hz" to "Centroide espectral (Hz)",
    "flatness" to "Planitud espectral",
    "envelope_cv" to "Variación de envolvente",
)

@Composable
fun CompareScreen(
    state: CompareState,
    assets: List<AssetInfo>,
    baseline: String,
    target: String,
    metric: String,
    onBaseline: (String) -> Unit,
    onTarget: (String) -> Unit,
    onMetric: (String) -> Unit,
    onCompare: () -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(
                title = "Comparación de firmas",
                subtitle = "t de Student, Welch y d de Cohen ejecutados en el backend",
            ) {
                AssetDropdown("Activo base", baseline, assets, onSelected = onBaseline)
                AssetDropdown("Activo objetivo", target, assets, onSelected = onTarget)
                OptionDropdown(
                    label = "Indicador",
                    selected = metric,
                    options = METRICS,
                    onSelected = { onMetric(it ?: "rms_dbfs") },
                )
                Button(
                    onClick = onCompare,
                    enabled = baseline != target && !state.loading,
                ) { Text("Comparar") }
                if (baseline == target) {
                    Text(
                        text = "Seleccione activos distintos para comparar.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }
        }
        if (state.loading) item { CircularProgressIndicator() }
        if (state.error != null) {
            item {
                SectionCard(title = "Error en la comparación") {
                    Text(state.error, color = MaterialTheme.colorScheme.error)
                }
            }
        }
        state.data?.let { data ->
            item {
                SectionCard(
                    title = "Resultado",
                    subtitle = "${data.indicator.label} · ${data.indicator.unit}",
                ) {
                    StatusChip(
                        text = if (data.is_diagnosis) "Diagnóstico" else "Comparación · no diagnóstico",
                        tone = if (data.is_diagnosis) "error" else "ok",
                    )
                    Text(
                        text = data.conclusion,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(data.claim, style = MaterialTheme.typography.bodySmall)
                    Text(
                        text = "Tipo de resultado: ${data.result_type} · " +
                            "suficiencia muestral: ${if (data.sample_sufficient) "sí" else "no"}",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            item { IntervalCard("Base: ${data.baseline.label}", data.baseline) }
            item { IntervalCard("Objetivo: ${data.target.label}", data.target) }
            item {
                SectionCard(title = "Contraste estadístico") {
                    InfoRow("Diferencia", formatNumber(data.comparison.difference, 4))
                    InfoRow(
                        "IC ${(data.comparison.confidence * 100).toInt()}%",
                        "[${formatNumber(data.comparison.ci_low, 4)}; " +
                            "${formatNumber(data.comparison.ci_high, 4)}]",
                    )
                    InfoRow("t de Welch", formatNumber(data.comparison.t, 4))
                    InfoRow("gl", formatNumber(data.comparison.df, 2))
                    InfoRow("p-valor", formatNumber(data.comparison.p_value, 6))
                    InfoRow(
                        "d de Cohen",
                        "${formatNumber(data.comparison.cohen_d, 4)} · ${data.comparison.effect_label}",
                    )
                    InfoRow("n base / objetivo", "${data.comparison.n_first} / ${data.comparison.n_second}")
                    if (data.comparison.numeric_warning != null) {
                        Text(
                            text = data.comparison.numeric_warning,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.tertiary,
                        )
                    }
                }
            }
            item {
                SectionCard(title = "Método y límites") {
                    data.method.forEach { (key, value) -> InfoRow(key, value) }
                    Text(
                        text = "La comparación describe magnitudes medidas; no identifica causa, " +
                            "fallo ni gravedad.",
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium,
                    )
                }
            }
        }
    }
}

@Composable
private fun IntervalCard(title: String, interval: Interval) {
    SectionCard(title = title) {
        InfoRow("n", interval.n.toString())
        InfoRow("Media", formatNumber(interval.mean, 4))
        InfoRow("Desviación", formatNumber(interval.sd, 4))
        InfoRow("Error estándar", formatNumber(interval.se, 4))
        InfoRow(
            "IC ${(interval.confidence * 100).toInt()}%",
            "[${formatNumber(interval.ci_low, 4)}; ${formatNumber(interval.ci_high, 4)}]",
        )
        InfoRow("Suficiente", if (interval.sufficient) "sí" else "no")
    }
}

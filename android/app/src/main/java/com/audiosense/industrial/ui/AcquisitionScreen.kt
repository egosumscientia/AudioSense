package com.audiosense.industrial.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.audiosense.industrial.acquisition.AcquisitionController
import com.audiosense.industrial.data.SettingsStore
import kotlinx.coroutines.launch

@Composable
fun AcquisitionScreen(
    controller: AcquisitionController,
    settings: SettingsStore,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val lifecycleOwner = LocalLifecycleOwner.current
    var useMicrophone by remember { mutableStateOf(settings.microphoneEnabled) }
    var permissionMessage by remember { mutableStateOf<String?>(null) }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) {
            settings.microphoneEnabled = true
            controller.start(scope, useMicrophone = true)
        } else {
            permissionMessage = "Permiso de micrófono denegado; use la fuente simulada."
        }
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP && controller.running) controller.stop()
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    LazyColumn(
        modifier = Modifier.fillMaxWidth(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SectionCard(
                title = "Adquisición acústica",
                subtitle = "Contrato de bloques F09 · fuente simulada o micrófono desacoplado",
            ) {
                Text(
                    text = "Los bloques se numeran, hashean, persisten y recuperan localmente. " +
                        "La app no recalcula espectros: el análisis se solicita al núcleo del backend.",
                    style = MaterialTheme.typography.bodySmall,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(
                        selected = !useMicrophone,
                        onClick = {
                            useMicrophone = false
                            settings.microphoneEnabled = false
                        },
                        label = { Text("Simulada (sintética)") },
                    )
                    FilterChip(
                        selected = useMicrophone,
                        onClick = { useMicrophone = true },
                        label = { Text("Micrófono") },
                    )
                }
                if (useMicrophone) {
                    Text(
                        text = "AudioRecord 16 kHz mono PCM16. Requiere permiso y no está " +
                            "calibrado: dBFS no es SPL.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.tertiary,
                    )
                }
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = {
                        permissionMessage = null
                        if (useMicrophone) {
                            val granted = ContextCompat.checkSelfPermission(
                                context,
                                Manifest.permission.RECORD_AUDIO,
                            ) == PackageManager.PERMISSION_GRANTED
                            if (granted) {
                                settings.microphoneEnabled = true
                                controller.start(scope, true)
                            } else {
                                permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                            }
                        } else {
                            controller.start(scope, useMicrophone = false)
                        }
                    },
                    enabled = !controller.running,
                ) { Text("Iniciar adquisición") }
                OutlinedButton(
                    onClick = { controller.stop() },
                    enabled = controller.running,
                ) { Text("Detener") }
            }
        }
        if (permissionMessage != null) {
            item {
                Text(
                    text = permissionMessage ?: "",
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
        if (controller.error != null) {
            item {
                SectionCard(title = "Error de adquisición") {
                    Text(controller.error ?: "", color = MaterialTheme.colorScheme.error)
                    OutlinedButton(onClick = { controller.clearError() }) { Text("Descartar") }
                }
            }
        }
        item {
            SectionCard(title = "Estado") {
                StatusChip(
                    text = if (controller.running) "adquiriendo" else "detenida",
                    tone = if (controller.running) "online" else "cached",
                )
                InfoRow("Fuente", controller.sourceLabel.ifBlank { controller.sourceKind })
                InfoRow("Bloques capturados", controller.blocks.toString())
                InfoRow("Gaps declarados", controller.gaps.toString())
                InfoRow("Descartes de buffer", controller.dropped.toString())
                InfoRow("Secuencia", controller.lastEnvelope?.sequence?.toString() ?: "—")
                InfoRow(
                    "SHA-256 último bloque",
                    shortHash(controller.lastEnvelope?.dataSha256),
                )
                InfoRow(
                    "Muestreo",
                    "${formatNumber(controller.lastEnvelope?.sampleRateHz, 0)} Hz · " +
                        "${controller.lastEnvelope?.nSamples ?: 0} muestras",
                )
            }
        }
        controller.lastSamples?.let { samples ->
            item {
                SectionCard(
                    title = "Último bloque",
                    subtitle = "Forma de onda local, unidad de amplitud digital",
                ) {
                    WaveformChart(samples.toList(), "amplitud digital (FS=1.0)")
                    Text(
                        text = "No se presenta como SPL ni como medición calibrada.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
        item {
            SectionCard(
                title = "Almacén y recuperación",
                subtitle = "CRC32 + SHA-256 · deduplicación idempotente por block_id",
            ) {
                val recovery = controller.recovery
                InfoRow("Bloques recuperados", (recovery?.recoveredCount ?: 0).toString())
                InfoRow("Duplicados retirados", (recovery?.duplicatesRemoved ?: 0).toString())
                InfoRow("Registros corruptos", (recovery?.corruptRecords ?: 0).toString())
                InfoRow("Bytes truncados", (recovery?.truncatedBytes ?: 0).toString())
                InfoRow("Gaps de secuencia", (recovery?.sequenceGaps ?: 0).toString())
                InfoRow("Segmentos", (recovery?.segments?.size ?: 0).toString())
                InfoRow("Última verificación", formatTimestamp(
                    controller.lastVerifiedAt?.let { java.time.Instant.ofEpochMilli(it).toString() },
                ))
                Button(
                    onClick = { controller.verify() },
                    enabled = !controller.running,
                ) { Text("Verificar y sincronizar") }
                Text(
                    text = "La verificación relee los segmentos, valida integridad, trunca solo " +
                        "una cola corrupta y deduplica. F09/F10 no definen un endpoint de ingesta " +
                        "de audio, por lo que no se envía señal al servidor.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        item {
            SectionCard(
                title = "Analizar bloque en el backend",
                subtitle = "POST /analyze · reutiliza el núcleo científico existente",
            ) {
                Button(
                    onClick = { scope.launch { controller.analyzeLast() } },
                    enabled = controller.lastEnvelope != null && !controller.analyzing,
                ) { Text(if (controller.analyzing) "Analizando…" else "Enviar WAV y analizar") }
                if (controller.analyzeError != null) {
                    Text(controller.analyzeError ?: "", color = MaterialTheme.colorScheme.error)
                }
                controller.analyzeResult?.let { result ->
                    InfoRow("result_type", result.result_type)
                    InfoRow("Validación heurística", result.heuristic_validation)
                    InfoRow("Método", result.analysis_method)
                    InfoRow("RMS", "${formatNumber(result.rms_db)} dBFS")
                    InfoRow("Pico", "${formatNumber(result.peak_dbfs)} dBFS")
                    InfoRow("Dominante", "${formatNumber(result.dominant_freq_hz, 0)} Hz")
                    InfoRow("Planitud", formatNumber(result.flatness, 4))
                    InfoRow("Factor de cresta", formatNumber(result.crest_factor, 4))
                    InfoRow("Muestras", "${result.samples} · ${formatNumber(result.duration_s, 3)} s")
                    InfoRow("Estado heurístico", result.status)
                    Text(
                        text = "Resultado heurístico no validado. No es diagnóstico, no es alarma " +
                            "F10 y dBFS no es SPL calibrado.",
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium,
                    )
                }
            }
        }
    }
}

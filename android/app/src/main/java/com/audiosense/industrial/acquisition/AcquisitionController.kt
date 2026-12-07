package com.audiosense.industrial.acquisition

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.audiosense.industrial.data.AnalyzeResponse
import com.audiosense.industrial.data.ApiClient
import com.audiosense.industrial.data.SettingsStore
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class AcquisitionController(
    private val context: Context,
    private val api: ApiClient,
    private val settings: SettingsStore,
) {
    private val root = File(context.filesDir, "acquisition")
    private val segmentRoot = File(root, "segments")
    private val gapLog = File(root, "gaps.jsonl")
    private var store = SegmentStore(segmentRoot, maxRecordsPerSegment = 32, fsyncEach = true)
    private var source: AudioSource? = null
    private var job: Job? = null

    var running by mutableStateOf(false)
        private set
    var sourceKind by mutableStateOf("simulated")
        private set
    var sourceLabel by mutableStateOf("")
        private set
    var blocks by mutableStateOf(0)
        private set
    var gaps by mutableStateOf(0)
        private set
    var dropped by mutableStateOf(0)
        private set
    var lastSamples by mutableStateOf<DoubleArray?>(null)
        private set
    var lastEnvelope by mutableStateOf<BlockEnvelope?>(null)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var recovery by mutableStateOf<RecoveryReport?>(null)
        private set
    var lastVerifiedAt by mutableStateOf<Long?>(null)
        private set
    var analyzeResult by mutableStateOf<AnalyzeResponse?>(null)
        private set
    var analyzeError by mutableStateOf<String?>(null)
        private set
    var analyzing by mutableStateOf(false)
        private set

    init {
        root.mkdirs()
        segmentRoot.mkdirs()
        refreshRecovery()
    }

    fun start(scope: CoroutineScope, useMicrophone: Boolean) {
        if (running) return
        error = null
        analyzeResult = null
        analyzeError = null
        blocks = 0
        gaps = 0
        dropped = 0
        sourceKind = if (useMicrophone) "microphone" else "simulated"
        val newSource: AudioSource = if (useMicrophone) {
            MicrophoneSource(context)
        } else {
            SimulatedSource(gapEvery = 17)
        }
        try {
            newSource.open()
        } catch (exc: Exception) {
            error = exc.message ?: "No se pudo abrir la fuente"
            return
        }
        val report = refreshRecovery()
        val streamId = if (useMicrophone) "mic" else "sim"
        val last = report.recoveredBlocks.lastOrNull { it.streamId == streamId }
        val pipeline = AcquisitionPipeline(
            deviceId = "android-emulator",
            streamId = streamId,
            store = store,
            onGap = { event -> logGap(event) },
            initialSequence = (last?.sequence ?: -1L) + 1L,
            initialStartSample = last?.let { it.startSample + it.nSamples } ?: 0L,
        )
        source = newSource
        sourceLabel = newSource.label
        running = true
        job = scope.launch {
            var captured = 0
            try {
                while (isActive && running) {
                    val samples = withContext(Dispatchers.IO) { newSource.readBlock() }
                    if (samples == null) {
                        pipeline.noteGap()
                        gaps++
                    } else {
                        val result = withContext(Dispatchers.IO) {
                            pipeline.ingest(
                                samples = samples,
                                provenance = if (useMicrophone) "real" else "synthetic",
                                calibrationStatus = "uncalibrated_device",
                                units = "amplitud digital (FS=1.0)",
                            )
                        }
                        blocks++
                        captured++
                        lastSamples = samples
                        lastEnvelope = result.envelope
                        dropped = pipeline.buffer.droppedBlocks
                        gaps = pipeline.sourceGaps
                        if (result.append?.written == false) {
                            error = "El almacén rechazó el bloque ${result.envelope?.sequence}"
                        }
                    }
                    if (captured >= 400) break
                    delay(240)
                }
            } catch (exc: kotlinx.coroutines.CancellationException) {
                throw exc
            } catch (exc: Exception) {
                error = exc.message ?: "Fallo de adquisición"
            } finally {
                running = false
                runCatching { newSource.close() }
                source = null
                runCatching { store.close() }
                job = null
                refreshRecovery()
            }
        }
    }

    fun stop() {
        source?.let { runCatching { it.close() } }
        job?.cancel()
    }

    suspend fun analyzeLast() {
        val envelope = lastEnvelope
        if (envelope == null) {
            analyzeError = "No hay bloque adquirido para analizar"
            return
        }
        analyzing = true
        analyzeError = null
        try {
            val wav = WavEncoder.encode(envelope.payload, envelope.sampleRateHz.toInt())
            analyzeResult = api.analyze(
                settings.baseUrl,
                wav,
                "android-${envelope.blockId.replace(':', '-')}.wav",
            )
        } catch (exc: Exception) {
            analyzeError = exc.message
        } finally {
            analyzing = false
        }
    }

    fun verify() {
        refreshRecovery()
        lastVerifiedAt = System.currentTimeMillis()
    }

    fun clearError() {
        error = null
    }

    private fun refreshRecovery(): RecoveryReport {
        val report = SegmentStore.recover(segmentRoot, repair = true)
        recovery = report
        return report
    }

    private fun logGap(event: GapEvent) {
        runCatching {
            root.mkdirs()
            gapLog.appendText(
                """{"kind":"${event.kind}","sequence":${event.sequence},""" +
                    """"count":${event.count},"at_epoch_ms":${event.atEpochMs}}""" + "\n",
            )
        }
    }
}

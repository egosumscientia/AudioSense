package com.audiosense.industrial.acquisition

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import androidx.core.content.ContextCompat
import kotlin.math.PI
import kotlin.math.sin

interface AudioSource {
    val label: String
    fun open()
    fun readBlock(): DoubleArray?
    fun close()
}

/**
 * Fuente simulada determinista. No es un estimador ni un algoritmo DSP:
 * solo genera una señal de prueba con procedencia sintetica declarada.
 */
class SimulatedSource(
    private val sampleRateHz: Int = 16_000,
    private val blockSamples: Int = 4_000,
    private val gapEvery: Int = 0,
) : AudioSource {
    override val label = "Simulada (sintética)"
    private var blocks = 0L
    private var startSample = 0L

    override fun open() {
        blocks = 0L
        startSample = 0L
    }

    override fun readBlock(): DoubleArray? {
        blocks++
        if (gapEvery > 0 && blocks % gapEvery == 0L) return null
        val out = DoubleArray(blockSamples)
        for (i in 0 until blockSamples) {
            val n = startSample + i
            val t = n.toDouble() / sampleRateHz
            val phase = 2.0 * PI * 200.0 * t
            val value = 0.20 * sin(phase) + 0.06 * sin(3.0 * phase) + 0.02 * sin(5.0 * phase)
            val noise = (((n * 1103515245L + 12345L) ushr 16) and 0x7FFF).toDouble() / 32768.0 - 0.5
            out[i] = value + 0.002 * noise
        }
        startSample += blockSamples
        return out
    }

    override fun close() = Unit
}

/** Adaptador desacoplado de microfono; requiere permiso RECORD_AUDIO. */
class MicrophoneSource(
    private val context: Context,
    private val sampleRateHz: Int = 16_000,
    private val blockSamples: Int = 4_000,
) : AudioSource {
    override val label = "Micrófono del dispositivo"
    private var record: AudioRecord? = null

    @SuppressLint("MissingPermission")
    override fun open() {
        val granted = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.RECORD_AUDIO,
        ) == PackageManager.PERMISSION_GRANTED
        if (!granted) throw SecurityException("Permiso RECORD_AUDIO no concedido")
        val minBuffer = AudioRecord.getMinBufferSize(
            sampleRateHz,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
        )
        if (minBuffer <= 0) throw IllegalStateException("AudioRecord no disponible")
        val bufferBytes = maxOf(minBuffer, blockSamples * 2 * 2)
        val recorder = AudioRecord(
            MediaRecorder.AudioSource.MIC,
            sampleRateHz,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            bufferBytes,
        )
        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            recorder.release()
            throw IllegalStateException("No se pudo inicializar el micrófono")
        }
        recorder.startRecording()
        record = recorder
    }

    override fun readBlock(): DoubleArray? {
        val recorder = record ?: return null
        val shortBuffer = ShortArray(blockSamples)
        val read = recorder.read(shortBuffer, 0, blockSamples, AudioRecord.READ_BLOCKING)
        if (read <= 0) return null
        return DoubleArray(read) { shortBuffer[it] / 32768.0 }
    }

    override fun close() {
        record?.let {
            try {
                it.stop()
            } catch (_: IllegalStateException) {
            }
            it.release()
        }
        record = null
    }
}

object WavEncoder {
    fun encode(samples: DoubleArray, sampleRateHz: Int = 16_000): ByteArray {
        val dataSize = samples.size * 2
        val out = java.io.ByteArrayOutputStream(44 + dataSize)
        fun le32(value: Int) {
            out.write(value and 0xFF)
            out.write((value ushr 8) and 0xFF)
            out.write((value ushr 16) and 0xFF)
            out.write((value ushr 24) and 0xFF)
        }
        fun le16(value: Int) {
            out.write(value and 0xFF)
            out.write((value ushr 8) and 0xFF)
        }
        out.write("RIFF".toByteArray(Charsets.US_ASCII))
        le32(36 + dataSize)
        out.write("WAVE".toByteArray(Charsets.US_ASCII))
        out.write("fmt ".toByteArray(Charsets.US_ASCII))
        le32(16)
        le16(1)
        le16(1)
        le32(sampleRateHz)
        le32(sampleRateHz * 2)
        le16(2)
        le16(16)
        out.write("data".toByteArray(Charsets.US_ASCII))
        le32(dataSize)
        for (sample in samples) {
            val clamped = sample.coerceIn(-1.0, 1.0)
            val value = Math.round(clamped * 32767.0).toInt()
            le16(value)
        }
        return out.toByteArray()
    }
}

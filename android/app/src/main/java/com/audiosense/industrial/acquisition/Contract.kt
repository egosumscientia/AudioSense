package com.audiosense.industrial.acquisition

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.util.zip.CRC32
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/** Contrato de bloque F09 (schema 1.0), adaptado a Kotlin sin alterar campos. */
data class BlockEnvelope(
    val deviceId: String,
    val streamId: String,
    val sequence: Long,
    val startSample: Long,
    val sampleRateHz: Double,
    val channels: Int,
    val acquiredMonotonicNs: Long,
    val deviceTimeNs: Long,
    val dataSha256: String,
    val provenance: String,
    val calibrationStatus: String,
    val units: String,
    val payload: DoubleArray,
) {
    val blockId: String get() = "$deviceId:$streamId:$sequence"
    val nSamples: Int get() = payload.size

    override fun equals(other: Any?): Boolean =
        other is BlockEnvelope && blockId == other.blockId && dataSha256 == other.dataSha256

    override fun hashCode(): Int = blockId.hashCode()
}

@Serializable
data class BlockHeader(
    val acquired_monotonic_ns: Long,
    val calibration_status: String,
    val channels: Int,
    val data_sha256: String,
    val device_id: String,
    val device_time_ns: Long,
    val n_samples: Int,
    val provenance: String,
    val sample_rate_hz: Double,
    val schema_version: String,
    val sequence: Long,
    val start_sample: Long,
    val stream_id: String,
    val units: String,
)

object Integrity {
    private val headerJson = Json {
        encodeDefaults = true
        explicitNulls = false
    }

    fun payloadBytes(samples: DoubleArray): ByteArray {
        val buffer = ByteBuffer.allocate(samples.size * 8).order(ByteOrder.LITTLE_ENDIAN)
        samples.forEach { buffer.putDouble(it) }
        return buffer.array()
    }

    fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes)
            .joinToString("") { "%02x".format(it) }

    fun payloadSha256(samples: DoubleArray): String = sha256Hex(payloadBytes(samples))

    fun crc32(bytes: ByteArray): Long {
        val crc = CRC32()
        crc.update(bytes)
        return crc.value
    }

    fun headerBytes(envelope: BlockEnvelope): ByteArray {
        val header = BlockHeader(
            acquired_monotonic_ns = envelope.acquiredMonotonicNs,
            calibration_status = envelope.calibrationStatus,
            channels = envelope.channels,
            data_sha256 = envelope.dataSha256,
            device_id = envelope.deviceId,
            device_time_ns = envelope.deviceTimeNs,
            n_samples = envelope.nSamples,
            provenance = envelope.provenance,
            sample_rate_hz = envelope.sampleRateHz,
            schema_version = "1.0",
            sequence = envelope.sequence,
            start_sample = envelope.startSample,
            stream_id = envelope.streamId,
            units = envelope.units,
        )
        return headerJson.encodeToString(BlockHeader.serializer(), header).toByteArray()
    }
}

fun makeBlock(
    deviceId: String,
    streamId: String,
    sequence: Long,
    startSample: Long,
    sampleRateHz: Double,
    samples: DoubleArray,
    provenance: String,
    calibrationStatus: String,
    units: String,
    acquiredMonotonicNs: Long,
    deviceTimeNs: Long,
): BlockEnvelope {
    require(deviceId.isNotBlank() && streamId.isNotBlank()) {
        "device_id y stream_id son obligatorios"
    }
    require(sequence >= 0 && startSample >= 0) {
        "sequence y start_sample deben ser >= 0"
    }
    require(sampleRateHz.isFinite() && sampleRateHz > 0) {
        "sample_rate_hz debe ser > 0"
    }
    require(samples.isNotEmpty() && samples.all { it.isFinite() }) {
        "payload debe ser no vacio y finito"
    }
    return BlockEnvelope(
        deviceId = deviceId,
        streamId = streamId,
        sequence = sequence,
        startSample = startSample,
        sampleRateHz = sampleRateHz,
        channels = 1,
        acquiredMonotonicNs = acquiredMonotonicNs,
        deviceTimeNs = deviceTimeNs,
        dataSha256 = Integrity.payloadSha256(samples),
        provenance = provenance,
        calibrationStatus = calibrationStatus,
        units = units,
        payload = samples.copyOf(),
    )
}

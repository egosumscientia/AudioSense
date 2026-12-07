package com.audiosense.industrial.acquisition

import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.file.Files
import kotlinx.serialization.json.Json

data class AppendResult(
    val written: Boolean,
    val duplicate: Boolean,
    val outOfOrder: Boolean,
    val recordBytes: Int,
    val segment: String?,
)

data class RecoveryReport(
    val recoveredBlocks: List<BlockEnvelope>,
    val duplicatesRemoved: Int,
    val corruptRecords: Int,
    val truncatedBytes: Long,
    val segments: List<String>,
    val orderingAnomalies: Int,
    val streams: List<String>,
    val sequenceGaps: Int,
) {
    val recoveredCount: Int get() = recoveredBlocks.size
}

/**
 * Persistencia append-only compatible con F09:
 * MAGIC "ASB1" | header_len u32 LE | payload_len u32 LE | header JSON | payload f8 LE | crc32 u32 LE.
 * La recuperacion trunca solo la cola invalida y deduplica por block_id.
 */
class SegmentStore(
    private val root: File,
    private val maxRecordsPerSegment: Int = 32,
    private val fsyncEach: Boolean = true,
) {
    private val json = Json { ignoreUnknownKeys = false }
    private val seen = mutableSetOf<String>()
    private val lastSequence = mutableMapOf<String, Long>()
    private var segmentIndex = 0
    private var segmentRecords = 0
    private var output: FileOutputStream? = null
    private var currentSegment: String? = null
    private var opened = false

    var recordsWritten = 0L
        private set
    var bytesWritten = 0L
        private set
    var duplicatesRejected = 0L
        private set
    var outOfOrderRejected = 0L
        private set
    var recovery: RecoveryReport? = null
        private set

    init {
        require(maxRecordsPerSegment >= 1)
    }

    fun open(repair: Boolean = true): RecoveryReport {
        root.mkdirs()
        val report = recover(root, repair)
        recovery = report
        seen.clear()
        lastSequence.clear()
        report.recoveredBlocks.forEach {
            seen.add(it.blockId)
            lastSequence[it.streamId] = it.sequence
        }
        val existing = segmentFiles(root)
        segmentIndex = existing.mapNotNull {
            it.name.removePrefix("segment-").removeSuffix(".asb").toIntOrNull()
        }.maxOrNull()?.plus(1) ?: 0
        opened = true
        return report
    }

    fun append(block: BlockEnvelope): AppendResult {
        ensureOpen()
        if (block.blockId in seen) {
            duplicatesRejected++
            return AppendResult(false, true, false, 0, null)
        }
        val previous = lastSequence[block.streamId]
        if (previous != null && block.sequence <= previous) {
            outOfOrderRejected++
            return AppendResult(false, false, true, 0, null)
        }
        if (output == null || segmentRecords >= maxRecordsPerSegment) openSegment()
        val record = encodeRecord(block)
        val stream = output ?: error("segmento no disponible")
        stream.write(record)
        stream.flush()
        if (fsyncEach) stream.fd.sync()
        seen.add(block.blockId)
        lastSequence[block.streamId] = block.sequence
        segmentRecords++
        recordsWritten++
        bytesWritten += record.size
        return AppendResult(true, false, false, record.size, currentSegment)
    }

    fun close() {
        output?.flush()
        output?.fd?.sync()
        output?.close()
        output = null
        currentSegment = null
        opened = false
    }

    fun stats(): Map<String, Any?> = mapOf(
        "records_written" to recordsWritten,
        "bytes_written" to bytesWritten,
        "duplicates_rejected" to duplicatesRejected,
        "out_of_order_rejected" to outOfOrderRejected,
        "segments" to segmentFiles(root).size,
        "recovery" to recovery?.let {
            mapOf(
                "recovered_blocks" to it.recoveredCount,
                "duplicates_removed" to it.duplicatesRemoved,
                "corrupt_records" to it.corruptRecords,
                "truncated_bytes" to it.truncatedBytes,
                "sequence_gaps" to it.sequenceGaps,
            )
        },
    )

    private fun ensureOpen() {
        if (!opened) open()
    }

    private fun openSegment() {
        output?.flush()
        output?.fd?.sync()
        output?.close()
        var file: File
        do {
            file = File(root, "segment-%06d.asb".format(segmentIndex))
            segmentIndex++
        } while (file.exists())
        output = FileOutputStream(file, true)
        currentSegment = file.name
        segmentRecords = 0
    }

    companion object {
        private val MAGIC = byteArrayOf('A'.code.toByte(), 'S'.code.toByte(), 'B'.code.toByte(), '1'.code.toByte())
        private const val MAX_HEADER_BYTES = 1 shl 20
        private const val MAX_PAYLOAD_BYTES = 1 shl 30

        fun segmentFiles(root: File): List<File> =
            (root.listFiles { file -> file.isFile && file.name.matches(Regex("segment-\\d{6}\\.asb")) } ?: emptyArray())
                .sortedBy { it.name }

        fun encodeRecord(block: BlockEnvelope): ByteArray {
            val header = Integrity.headerBytes(block)
            val payload = Integrity.payloadBytes(block.payload)
            val body = header + payload
            val crc = Integrity.crc32(body)
            val buffer = ByteBuffer.allocate(12 + body.size + 4).order(ByteOrder.LITTLE_ENDIAN)
            buffer.put(MAGIC)
            buffer.putInt(header.size)
            buffer.putInt(payload.size)
            buffer.put(body)
            buffer.putInt(crc.toInt())
            return buffer.array()
        }

        fun recover(root: File, repair: Boolean = true): RecoveryReport {
            val blocks = mutableListOf<BlockEnvelope>()
            val seen = mutableSetOf<String>()
            val last = mutableMapOf<String, Long>()
            var duplicates = 0
            var corrupt = 0
            var truncated = 0L
            var ordering = 0
            var gaps = 0
            val segments = mutableListOf<String>()

            for (file in segmentFiles(root)) {
                segments.add(file.name)
                val raw = Files.readAllBytes(file.toPath())
                var offset = 0
                var validEnd = 0
                while (offset < raw.size) {
                    val decoded = try {
                        decodeRecord(raw, offset)
                    } catch (exc: Exception) {
                        null
                    }
                    if (decoded == null) {
                        corrupt++
                        truncated += raw.size - validEnd
                        if (repair) {
                            RandomAccessFile(file, "rw").use { it.setLength(validEnd.toLong()) }
                        }
                        break
                    }
                    val (block, next) = decoded
                    offset = next
                    validEnd = next
                    if (!seen.add(block.blockId)) {
                        duplicates++
                        continue
                    }
                    val previous = last[block.streamId]
                    if (previous != null) {
                        if (block.sequence <= previous) ordering++
                        else if (block.sequence > previous + 1) gaps += (block.sequence - previous - 1).toInt()
                    }
                    last[block.streamId] = block.sequence
                    blocks.add(block)
                }
            }
            return RecoveryReport(
                recoveredBlocks = blocks,
                duplicatesRemoved = duplicates,
                corruptRecords = corrupt,
                truncatedBytes = truncated,
                segments = segments,
                orderingAnomalies = ordering,
                streams = last.keys.sorted(),
                sequenceGaps = gaps,
            )
        }

        private fun decodeRecord(raw: ByteArray, offset: Int): Pair<BlockEnvelope, Int> {
            require(offset + 12 <= raw.size) { "cabecera truncada" }
            val buffer = ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN)
            buffer.position(offset)
            val magic = ByteArray(4).also { buffer.get(it) }
            require(magic.contentEquals(MAGIC)) { "magic invalido" }
            val headerLen = buffer.int
            val payloadLen = buffer.int
            require(headerLen in 1..MAX_HEADER_BYTES && payloadLen in 1..MAX_PAYLOAD_BYTES) {
                "longitudes fuera de rango"
            }
            val bodyStart = offset + 12
            val bodyEnd = bodyStart + headerLen + payloadLen
            val end = bodyEnd + 4
            require(end <= raw.size) { "registro truncado" }
            val headerBytes = raw.copyOfRange(bodyStart, bodyStart + headerLen)
            val payloadBytes = raw.copyOfRange(bodyStart + headerLen, bodyEnd)
            buffer.position(bodyEnd)
            val crc = buffer.int.toLong() and 0xFFFFFFFFL
            val body = headerBytes + payloadBytes
            require(Integrity.crc32(body) == crc) { "CRC32 no coincide" }
            val header = Json { ignoreUnknownKeys = false }
                .decodeFromString(BlockHeader.serializer(), headerBytes.decodeToString())
            require(header.channels >= 1 && header.n_samples >= 1) { "encabezado invalido" }
            require(payloadLen == header.n_samples * header.channels * 8) {
                "tamano de payload incoherente"
            }
            val payload = DoubleArray(header.n_samples)
            ByteBuffer.wrap(payloadBytes).order(ByteOrder.LITTLE_ENDIAN).asDoubleBuffer().get(payload)
            val hash = Integrity.sha256Hex(payloadBytes)
            require(hash == header.data_sha256) { "SHA-256 del payload no coincide" }
            val envelope = BlockEnvelope(
                deviceId = header.device_id,
                streamId = header.stream_id,
                sequence = header.sequence,
                startSample = header.start_sample,
                sampleRateHz = header.sample_rate_hz,
                channels = header.channels,
                acquiredMonotonicNs = header.acquired_monotonic_ns,
                deviceTimeNs = header.device_time_ns,
                dataSha256 = header.data_sha256,
                provenance = header.provenance,
                calibrationStatus = header.calibration_status,
                units = header.units,
                payload = payload,
            )
            return envelope to end
        }
    }
}

package com.audiosense.industrial.acquisition

import java.util.ArrayDeque

enum class OverflowPolicy { DROP_OLDEST, REJECT_NEW }

sealed class OfferResult {
    data class Accepted(val dropped: BlockEnvelope? = null) : OfferResult()
    data class Rejected(val dropped: BlockEnvelope? = null) : OfferResult()
}

/** Buffer FIFO acotado con las politicas de F09. */
class BoundedBuffer(
    private val capacity: Int,
    private val policy: OverflowPolicy = OverflowPolicy.DROP_OLDEST,
) {
    init {
        require(capacity >= 1) { "capacity debe ser >= 1" }
    }

    private val queue = ArrayDeque<BlockEnvelope>()
    var droppedBlocks = 0
        private set
    var rejectedBlocks = 0
        private set

    val size: Int get() = queue.size

    fun offer(block: BlockEnvelope): OfferResult {
        if (queue.size < capacity) {
            queue.addLast(block)
            return OfferResult.Accepted()
        }
        return when (policy) {
            OverflowPolicy.DROP_OLDEST -> {
                val dropped = queue.removeFirst()
                queue.addLast(block)
                droppedBlocks++
                OfferResult.Accepted(dropped)
            }
            OverflowPolicy.REJECT_NEW -> {
                rejectedBlocks++
                OfferResult.Rejected(block)
            }
        }
    }

    fun poll(): BlockEnvelope? = queue.pollFirst()
    fun peek(): BlockEnvelope? = queue.peekFirst()
    fun clear() = queue.clear()
}

data class GapEvent(
    val kind: String,
    val sequence: Long,
    val count: Int,
    val atEpochMs: Long,
)

data class IngestResult(
    val envelope: BlockEnvelope?,
    val append: AppendResult?,
    val dropped: BlockEnvelope?,
)

/** Orquesta bloques F09 con buffer acotado y registro de gaps explicitos. */
class AcquisitionPipeline(
    private val deviceId: String,
    private val streamId: String,
    private val store: SegmentStore,
    val buffer: BoundedBuffer = BoundedBuffer(8, OverflowPolicy.DROP_OLDEST),
    private val sampleRateHz: Double = 16_000.0,
    private val blockSamples: Int = 4_000,
    private val onGap: (GapEvent) -> Unit = {},
    initialSequence: Long = 0L,
    initialStartSample: Long = 0L,
) {
    var sequence = initialSequence
        private set
    var startSample = initialStartSample
        private set
    var sourceGaps = 0
        private set
    var lastEnvelope: BlockEnvelope? = null
        private set

    fun ingest(
        samples: DoubleArray,
        provenance: String,
        calibrationStatus: String,
        units: String,
        monotonicNs: Long = System.nanoTime(),
        wallClockMs: Long = System.currentTimeMillis(),
    ): IngestResult {
        val block = makeBlock(
            deviceId = deviceId,
            streamId = streamId,
            sequence = sequence,
            startSample = startSample,
            sampleRateHz = sampleRateHz,
            samples = samples,
            provenance = provenance,
            calibrationStatus = calibrationStatus,
            units = units,
            acquiredMonotonicNs = monotonicNs,
            deviceTimeNs = (startSample.toDouble() / sampleRateHz * 1e9).toLong(),
        )
        val offer = buffer.offer(block)
        var dropped: BlockEnvelope? = null
        if (offer is OfferResult.Accepted) {
            dropped = offer.dropped
            if (dropped != null) {
                sourceGaps++
                onGap(GapEvent("buffer_overflow", dropped.sequence, 1, wallClockMs))
            }
        } else if (offer is OfferResult.Rejected) {
            sourceGaps++
            onGap(GapEvent("buffer_overflow", block.sequence, 1, wallClockMs))
        }
        var append: AppendResult? = null
        while (true) {
            val next = buffer.poll() ?: break
            append = store.append(next)
        }
        lastEnvelope = block
        sequence++
        startSample += samples.size
        return IngestResult(block, append, dropped)
    }

    fun noteGap(kind: String = "source_gap", count: Int = 1, wallClockMs: Long = System.currentTimeMillis()) {
        sourceGaps += count
        val event = GapEvent(kind, sequence, count, wallClockMs)
        onGap(event)
        sequence += count
        startSample += count.toLong() * blockSamples
    }
}

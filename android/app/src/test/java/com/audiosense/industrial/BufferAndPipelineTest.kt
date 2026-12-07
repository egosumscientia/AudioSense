package com.audiosense.industrial

import com.audiosense.industrial.acquisition.AcquisitionPipeline
import com.audiosense.industrial.acquisition.BoundedBuffer
import com.audiosense.industrial.acquisition.OfferResult
import com.audiosense.industrial.acquisition.OverflowPolicy
import com.audiosense.industrial.acquisition.SegmentStore
import com.audiosense.industrial.acquisition.makeBlock
import java.io.File
import java.nio.file.Files
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class BufferAndPipelineTest {
    private lateinit var root: File

    @Before
    fun setUp() {
        root = Files.createTempDirectory("audiosense-buffer-test").toFile()
    }

    @After
    fun tearDown() {
        root.deleteRecursively()
    }

    private fun block(sequence: Long) = makeBlock(
        deviceId = "d",
        streamId = "s",
        sequence = sequence,
        startSample = sequence,
        sampleRateHz = 16000.0,
        samples = doubleArrayOf(0.1, 0.2),
        provenance = "synthetic",
        calibrationStatus = "uncalibrated",
        units = "amplitud digital",
        acquiredMonotonicNs = sequence,
        deviceTimeNs = sequence,
    )

    @Test
    fun dropOldestKeepsNewestAndCountsDrop() {
        val buffer = BoundedBuffer(2, OverflowPolicy.DROP_OLDEST)
        assertTrue(buffer.offer(block(0)) is OfferResult.Accepted)
        assertTrue(buffer.offer(block(1)) is OfferResult.Accepted)
        val result = buffer.offer(block(2)) as OfferResult.Accepted
        assertEquals(0L, result.dropped?.sequence)
        assertEquals(1, buffer.droppedBlocks)
        assertEquals(2, buffer.size)
        assertEquals(1L, buffer.poll()?.sequence)
    }

    @Test
    fun rejectNewKeepsOldestAndCountsRejection() {
        val buffer = BoundedBuffer(2, OverflowPolicy.REJECT_NEW)
        buffer.offer(block(0))
        buffer.offer(block(1))
        val result = buffer.offer(block(2)) as OfferResult.Rejected
        assertEquals(2L, result.dropped?.sequence)
        assertEquals(1, buffer.rejectedBlocks)
        assertEquals(0L, buffer.peek()?.sequence)
    }

    @Test
    fun pipelinePersistsAndAccountsGaps() {
        val store = SegmentStore(root)
        val gaps = mutableListOf<Long>()
        val pipeline = AcquisitionPipeline(
            deviceId = "android-emulator",
            streamId = "sim",
            store = store,
            onGap = { gaps.add(it.sequence) },
        )
        repeat(3) {
            val result = pipeline.ingest(
                samples = doubleArrayOf(0.0, 0.1, 0.2),
                provenance = "synthetic",
                calibrationStatus = "uncalibrated_device",
                units = "amplitud digital",
            )
            assertNotNull(result.envelope)
            assertTrue(result.append?.written == true)
        }
        assertEquals(3L, pipeline.sequence)
        assertEquals(9L, pipeline.startSample)

        pipeline.noteGap()
        assertEquals(4L, pipeline.sequence)
        assertEquals(1, pipeline.sourceGaps)
        assertEquals(listOf(3L), gaps)
        pipeline.ingest(
            samples = doubleArrayOf(0.0, 0.1, 0.2),
            provenance = "synthetic",
            calibrationStatus = "uncalibrated_device",
            units = "amplitud digital",
        )
        store.close()

        val report = SegmentStore.recover(root)
        assertEquals(4, report.recoveredCount)
        assertEquals(1, report.sequenceGaps)
    }
}

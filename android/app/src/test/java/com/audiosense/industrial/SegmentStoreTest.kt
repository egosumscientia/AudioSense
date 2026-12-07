package com.audiosense.industrial

import com.audiosense.industrial.acquisition.BlockEnvelope
import com.audiosense.industrial.acquisition.SegmentStore
import com.audiosense.industrial.acquisition.makeBlock
import java.io.File
import java.nio.file.Files
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class SegmentStoreTest {
    private lateinit var root: File

    @Before
    fun setUp() {
        root = Files.createTempDirectory("audiosense-f09-test").toFile()
    }

    @After
    fun tearDown() {
        root.deleteRecursively()
    }

    private fun block(sequence: Long, value: Double = 0.1): BlockEnvelope = makeBlock(
        deviceId = "android-emulator",
        streamId = "sim",
        sequence = sequence,
        startSample = sequence * 4,
        sampleRateHz = 16000.0,
        samples = doubleArrayOf(value, value + 0.01, value + 0.02, value + 0.03),
        provenance = "synthetic",
        calibrationStatus = "uncalibrated_device",
        units = "amplitud digital (FS=1.0)",
        acquiredMonotonicNs = sequence * 250_000_000,
        deviceTimeNs = sequence * 250_000_000,
    )

    @Test
    fun writesF09RecordAndRecoversBlocks() {
        val store = SegmentStore(root)
        store.open()
        assertTrue(store.append(block(0)).written)
        assertTrue(store.append(block(1)).written)
        assertTrue(store.append(block(2)).written)
        store.close()

        val file = SegmentStore.segmentFiles(root).single()
        val bytes = file.readBytes()
        assertEquals("ASB1", bytes.copyOfRange(0, 4).decodeToString())

        val report = SegmentStore.recover(root)
        assertEquals(3, report.recoveredCount)
        assertEquals(0, report.corruptRecords)
        assertEquals(0, report.sequenceGaps)
        assertEquals(listOf("sim"), report.streams)
    }

    @Test
    fun duplicateBlockIsRejectedAndIdempotentAfterReopen() {
        val store = SegmentStore(root)
        store.open()
        assertTrue(store.append(block(0)).written)
        val duplicate = store.append(block(0))
        assertFalse(duplicate.written)
        assertTrue(duplicate.duplicate)
        store.close()

        val reopened = SegmentStore(root)
        val recovery = reopened.open()
        assertEquals(1, recovery.recoveredCount)
        val again = reopened.append(block(0))
        assertTrue(again.duplicate)
        assertEquals(1, SegmentStore.recover(root).recoveredCount)
        reopened.close()
    }

    @Test
    fun outOfOrderBlockIsRejected() {
        val store = SegmentStore(root)
        store.open()
        assertTrue(store.append(block(2)).written)
        val rejected = store.append(block(1))
        assertFalse(rejected.written)
        assertTrue(rejected.outOfOrder)
        store.close()
        assertEquals(1, SegmentStore.recover(root).recoveredCount)
    }

    @Test
    fun recoveryCountsSequenceGaps() {
        val store = SegmentStore(root)
        store.open()
        store.append(block(0))
        store.append(block(3))
        store.close()
        val report = SegmentStore.recover(root)
        assertEquals(2, report.recoveredCount)
        assertEquals(2, report.sequenceGaps)
    }

    @Test
    fun recoveryTruncatesOnlyCorruptTail() {
        val store = SegmentStore(root)
        store.open()
        store.append(block(0))
        store.append(block(1))
        store.append(block(2))
        store.close()
        val file = SegmentStore.segmentFiles(root).single()
        val original = file.length()
        java.io.RandomAccessFile(file, "rw").use { it.setLength(original - 5) }

        val report = SegmentStore.recover(root, repair = true)
        assertEquals(2, report.recoveredCount)
        assertEquals(1, report.corruptRecords)
        assertEquals((original - 5) - file.length(), report.truncatedBytes)
        assertTrue(report.truncatedBytes > 0)
        assertTrue(file.length() < original - 5)
    }

    @Test
    fun crcRejectsCorruptedBody() {
        val store = SegmentStore(root)
        store.open()
        store.append(block(0))
        store.close()
        val file = SegmentStore.segmentFiles(root).single()
        val bytes = file.readBytes()
        bytes[20] = (bytes[20].toInt() xor 0xFF).toByte()
        file.writeBytes(bytes)

        val report = SegmentStore.recover(root, repair = true)
        assertEquals(0, report.recoveredCount)
        assertEquals(1, report.corruptRecords)
    }

    @Test
    fun segmentsRotateAtConfiguredLimit() {
        val store = SegmentStore(root, maxRecordsPerSegment = 2)
        store.open()
        store.append(block(0))
        store.append(block(1))
        store.append(block(2))
        store.close()
        assertEquals(2, SegmentStore.segmentFiles(root).size)
        assertEquals(3, SegmentStore.recover(root).recoveredCount)
    }
}

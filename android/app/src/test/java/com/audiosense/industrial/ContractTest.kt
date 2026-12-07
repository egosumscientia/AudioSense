package com.audiosense.industrial

import com.audiosense.industrial.acquisition.Integrity
import com.audiosense.industrial.acquisition.WavEncoder
import com.audiosense.industrial.acquisition.makeBlock
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class ContractTest {
    @Test
    fun sha256MatchesFips180PublishedVector() {
        assertEquals(
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            Integrity.sha256Hex("abc".toByteArray()),
        )
    }

    @Test
    fun crc32MatchesPublishedCheckValue() {
        assertEquals(0xCBF43926L, Integrity.crc32("123456789".toByteArray()))
    }

    @Test
    fun payloadHashMatchesIndependentPythonVector() {
        // Vector calculado con Python hashlib sobre struct.pack('<3d', 1.0, -1.0, 0.5).
        assertEquals(
            "bd76cff81bc9890ee9eec4d393b5498abe42a04f6e70b7c303fcdee897aef008",
            Integrity.payloadSha256(doubleArrayOf(1.0, -1.0, 0.5)),
        )
    }

    @Test
    fun littleEndianPayloadIsIeee754() {
        assertArrayEquals(
            byteArrayOf(0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xF0.toByte(), 0x3F),
            Integrity.payloadBytes(doubleArrayOf(1.0)),
        )
    }

    @Test
    fun wavHeaderIsCanonicalPcm16Mono() {
        val samples = DoubleArray(100) { if (it == 0) 12000.0 / 32767.0 else 0.0 }
        val wav = WavEncoder.encode(samples, 16000)
        assertEquals("RIFF", wav.copyOfRange(0, 4).decodeToString())
        assertEquals("WAVE", wav.copyOfRange(8, 12).decodeToString())
        assertEquals("fmt ", wav.copyOfRange(12, 16).decodeToString())
        assertEquals(16000, le32(wav, 24))
        assertEquals(2, le16(wav, 32))
        assertEquals(16, le16(wav, 34))
        assertEquals(200, le32(wav, 40))
        assertEquals(44 + 200, wav.size)
        assertEquals(12000, le16(wav, 44))
    }

    @Test
    fun blockRejectsNonFinitePayload() {
        assertThrows(IllegalArgumentException::class.java) {
            makeBlock(
                deviceId = "device",
                streamId = "stream",
                sequence = 0,
                startSample = 0,
                sampleRateHz = 16000.0,
                samples = doubleArrayOf(0.0, Double.NaN),
                provenance = "synthetic",
                calibrationStatus = "uncalibrated",
                units = "amplitud digital",
                acquiredMonotonicNs = 0,
                deviceTimeNs = 0,
            )
        }
    }

    private fun le16(bytes: ByteArray, offset: Int): Int =
        (bytes[offset].toInt() and 0xFF) or ((bytes[offset + 1].toInt() and 0xFF) shl 8)

    private fun le32(bytes: ByteArray, offset: Int): Int =
        (bytes[offset].toInt() and 0xFF) or
            ((bytes[offset + 1].toInt() and 0xFF) shl 8) or
            ((bytes[offset + 2].toInt() and 0xFF) shl 16) or
            ((bytes[offset + 3].toInt() and 0xFF) shl 24)
}

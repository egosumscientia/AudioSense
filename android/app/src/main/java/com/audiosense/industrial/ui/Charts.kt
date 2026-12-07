package com.audiosense.industrial.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

@Composable
fun WaveformChart(
    values: List<Double>,
    unit: String,
    modifier: Modifier = Modifier,
) {
    val lineColor = MaterialTheme.colorScheme.primary
    val gridColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.35f)
    val description = if (values.isEmpty()) {
        "Forma de onda sin datos"
    } else {
        "Forma de onda con ${values.size} puntos, unidad $unit"
    }
    Canvas(
        modifier
            .fillMaxWidth()
            .height(170.dp)
            .semantics { contentDescription = description },
    ) {
        drawLine(gridColor, Offset(0f, size.height / 2), Offset(size.width, size.height / 2), 1f)
        drawLine(gridColor, Offset(0f, 0f), Offset(0f, size.height), 1f)
        drawLine(gridColor, Offset(size.width, 0f), Offset(size.width, size.height), 1f)
        if (values.size < 2) return@Canvas
        val low = values.min()
        val high = values.max()
        val span = if (high > low) high - low else 1.0
        val path = Path()
        values.forEachIndexed { index, value ->
            val x = index.toFloat() / (values.size - 1) * size.width
            val y = size.height - ((value - low) / span * size.height).toFloat()
            if (index == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, lineColor, style = Stroke(width = 2f))
    }
}

@Composable
fun SpectrumChart(
    freqs: List<Double>,
    amplitudes: List<Double>,
    unit: String,
    peakHz: Double,
    modifier: Modifier = Modifier,
) {
    val barColor = MaterialTheme.colorScheme.tertiary
    val gridColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.35f)
    val description = "Espectro de amplitud con ${freqs.size} bins, unidad $unit, pico $peakHz hercios"
    Canvas(
        modifier
            .fillMaxWidth()
            .height(170.dp)
            .semantics { contentDescription = description },
    ) {
        drawLine(gridColor, Offset(0f, size.height), Offset(size.width, size.height), 1f)
        if (amplitudes.isEmpty()) return@Canvas
        val high = amplitudes.max().takeIf { it > 0.0 } ?: 1.0
        val step = size.width / amplitudes.size
        amplitudes.forEachIndexed { index, value ->
            val height = (value / high * size.height).toFloat().coerceIn(0f, size.height)
            drawRect(
                color = barColor,
                topLeft = Offset(index * step, size.height - height),
                size = androidx.compose.ui.geometry.Size(step.coerceAtLeast(1f), height),
            )
        }
    }
}

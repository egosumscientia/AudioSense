package com.audiosense.industrial.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Light = lightColorScheme(
    primary = Color(0xFF0B4F6C),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFCDE7F2),
    onPrimaryContainer = Color(0xFF06222E),
    secondary = Color(0xFF1B7F79),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFC9EDE9),
    onSecondaryContainer = Color(0xFF052B28),
    tertiary = Color(0xFFB3540A),
    onTertiary = Color.White,
    tertiaryContainer = Color(0xFFFFDCC2),
    onTertiaryContainer = Color(0xFF3B1A00),
    background = Color(0xFFF6F8FA),
    onBackground = Color(0xFF14181B),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF14181B),
    surfaceVariant = Color(0xFFE3E8EC),
    onSurfaceVariant = Color(0xFF41484D),
    outline = Color(0xFF71787D),
)

private val Dark = darkColorScheme(
    primary = Color(0xFF8FD0EA),
    onPrimary = Color(0xFF003547),
    primaryContainer = Color(0xFF004D66),
    onPrimaryContainer = Color(0xFFCDE7F2),
    secondary = Color(0xFF8FD3CD),
    onSecondary = Color(0xFF003734),
    secondaryContainer = Color(0xFF00504B),
    onSecondaryContainer = Color(0xFFC9EDE9),
    tertiary = Color(0xFFFFB77C),
    onTertiary = Color(0xFF5E2A00),
    tertiaryContainer = Color(0xFF853F00),
    onTertiaryContainer = Color(0xFFFFDCC2),
    background = Color(0xFF0E1215),
    onBackground = Color(0xFFE1E6EA),
    surface = Color(0xFF151A1E),
    onSurface = Color(0xFFE1E6EA),
    surfaceVariant = Color(0xFF41484D),
    onSurfaceVariant = Color(0xFFC1C8CD),
    outline = Color(0xFF8B9297),
)

@Composable
fun AudioSenseTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) Dark else Light,
        content = content,
    )
}

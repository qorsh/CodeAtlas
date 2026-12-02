package com.example.lunch.ui.common

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val LunchColors = lightColorScheme(
    primary = Color(0xFF2E7D32),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFDCEFD9),
    onPrimaryContainer = Color(0xFF0B3D10),
    secondary = Color(0xFFB26A00),
    onSecondary = Color.White,
    error = Color(0xFFB3261E),
)

// 앱 전체에 쓰는 색. 밝은 테마 하나만 둔다.
@Composable
fun LunchTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = LunchColors,
        content = content,
    )
}

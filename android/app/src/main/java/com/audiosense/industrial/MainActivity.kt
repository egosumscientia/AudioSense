package com.audiosense.industrial

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.audiosense.industrial.ui.AudioSenseApp
import com.audiosense.industrial.ui.AudioSenseTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            AudioSenseTheme {
                AudioSenseApp()
            }
        }
    }
}

package com.example.lunch

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.example.lunch.ui.common.LunchTheme
import com.example.lunch.ui.navigation.LunchNavHost

/** 하나뿐인 액티비티. 화면 전환은 [LunchNavHost] 가 맡는다. */
class LunchActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val container = (application as LunchApplication).container
        setContent {
            LunchTheme {
                LunchNavHost(container = container)
            }
        }
    }
}

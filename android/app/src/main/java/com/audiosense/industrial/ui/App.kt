package com.audiosense.industrial.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.audiosense.industrial.acquisition.AcquisitionController
import com.audiosense.industrial.data.AppState
import com.audiosense.industrial.data.Tab
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AudioSenseApp() {
    val context = LocalContext.current
    val appState = remember { AppState(context) }
    val controller = remember {
        AcquisitionController(context, appState.api, appState.settings)
    }
    val scope = rememberCoroutineScope()
    var settingsOpen by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) { appState.refreshDashboard() }
    LaunchedEffect(appState.tab, appState.signalAsset) {
        if (appState.tab == Tab.SIGNAL) appState.loadSignal()
    }
    LaunchedEffect(
        appState.tab,
        appState.historyAsset,
        appState.historyProvenance,
        appState.historyCondition,
        appState.historyPage,
    ) {
        if (appState.tab == Tab.HISTORY) appState.loadHistory()
    }
    LaunchedEffect(
        appState.tab,
        appState.compareBaseline,
        appState.compareTarget,
        appState.compareMetric,
    ) {
        if (appState.tab == Tab.COMPARE &&
            appState.compareBaseline != appState.compareTarget
        ) {
            appState.loadCompare()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("AudioSense Industrial", fontWeight = FontWeight.SemiBold)
                        Text(
                            text = "dBFS ≠ SPL · alarmas = cambio medible",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                },
                actions = {
                    TextButton(
                        onClick = { scope.launch { appState.refreshDashboard() } },
                    ) { Text("Actualizar") }
                    TextButton(onClick = { settingsOpen = true }) { Text("Ajustes") }
                },
            )
        },
        bottomBar = {
            NavigationBar {
                Tab.entries.forEach { tab ->
                    NavigationBarItem(
                        selected = appState.tab == tab,
                        onClick = { appState.tab = tab },
                        icon = { Text(tab.label.take(1)) },
                        label = { Text(tab.label) },
                    )
                }
            }
        },
    ) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            when (appState.tab) {
                Tab.DASHBOARD -> DashboardScreen(appState.dashboard)
                Tab.SIGNAL -> SignalScreen(
                    state = appState.signalState,
                    assets = appState.assets,
                    selected = appState.signalAsset,
                    onSelect = { appState.signalAsset = it },
                    onRefresh = { scope.launch { appState.loadSignal() } },
                )
                Tab.HISTORY -> HistoryScreen(
                    state = appState.historyState,
                    assets = appState.assets,
                    assetFilter = appState.historyAsset,
                    provenanceFilter = appState.historyProvenance,
                    conditionFilter = appState.historyCondition,
                    page = appState.historyPage,
                    onAsset = {
                        appState.historyAsset = it
                        appState.historyPage = 1
                    },
                    onProvenance = {
                        appState.historyProvenance = it
                        appState.historyPage = 1
                    },
                    onCondition = {
                        appState.historyCondition = it
                        appState.historyPage = 1
                    },
                    onPage = { appState.historyPage = it.coerceAtLeast(1) },
                    onRefresh = { scope.launch { appState.loadHistory() } },
                )
                Tab.COMPARE -> CompareScreen(
                    state = appState.compareState,
                    assets = appState.assets,
                    baseline = appState.compareBaseline,
                    target = appState.compareTarget,
                    metric = appState.compareMetric,
                    onBaseline = { appState.compareBaseline = it },
                    onTarget = { appState.compareTarget = it },
                    onMetric = { appState.compareMetric = it },
                    onCompare = { scope.launch { appState.loadCompare() } },
                )
                Tab.ACQUISITION -> AcquisitionScreen(
                    controller = controller,
                    settings = appState.settings,
                )
            }
        }
    }

    if (settingsOpen) {
        SettingsDialog(
            appState = appState,
            onDismiss = { settingsOpen = false },
            onSaved = {
                scope.launch {
                    appState.refreshDashboard()
                    if (appState.tab == Tab.SIGNAL) appState.loadSignal()
                    if (appState.tab == Tab.HISTORY) appState.loadHistory()
                }
            },
        )
    }
}

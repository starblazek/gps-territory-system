package com.gpstrack.client.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable
fun MainScreen(viewModel: MainViewModel, onRequestPermissions: () -> Unit) {
    val state = viewModel.state.collectAsState().value

    Column(modifier = Modifier.padding(16.dp)) {
        Text(text = "GPS Territory")
        Spacer(modifier = Modifier.height(16.dp))

        when (state) {
            is TrackState.Idle -> {
                Text("Status: Ready")
                Button(onClick = onRequestPermissions) {
                    Text("START TRACK")
                }
            }
            is TrackState.Starting -> {
                Text("Status: Starting...")
            }
            is TrackState.Recording -> {
                Text("Recording")
                Text("Distance: ${state.distance} m")
                Text("Duration: ${state.durationSec} s")
                Text("Speed: ${state.currentSpeed ?: 0f} m/s")
                Text("GPS accuracy: ${state.currentAccuracy ?: 0f} m")
                
                Spacer(modifier = Modifier.height(16.dp))
                Button(onClick = { viewModel.stopTrack() }) {
                    Text("STOP TRACK")
                }
            }
            is TrackState.SyncingAndStopping -> {
                Text("Status: Syncing remaining points and finishing...")
            }
            is TrackState.WaitingForSync -> {
                Text("Network unavailable.")
                Text("Unsynced points saved locally: ${state.unsyncedCount}")
                Spacer(modifier = Modifier.height(16.dp))
                Button(onClick = { viewModel.retryFinish() }) {
                    Text("RETRY SYNC & FINISH")
                }
                Spacer(modifier = Modifier.height(8.dp))
                Button(onClick = { viewModel.resumeTrack() }) {
                    Text("RESUME TRACKING")
                }
            }
            is TrackState.Completed -> {
                Text("Track finished")
                Text("Distance: ${state.distance} m")
                Text("Duration: ${state.durationSec} s")
                Text("Points: ${state.pointsCount}")
                
                Spacer(modifier = Modifier.height(16.dp))
                Button(onClick = { viewModel.reset() }) {
                    Text("NEW TRACK")
                }
            }
            is TrackState.Error -> {
                Text("Error: ${state.message}")
                Button(onClick = { viewModel.reset() }) {
                    Text("RETRY / OK")
                }
            }
        }
    }
}

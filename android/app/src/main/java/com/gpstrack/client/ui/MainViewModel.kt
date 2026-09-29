package com.gpstrack.client.ui

import android.location.Location
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.gpstrack.client.data.LocalTrackPoint
import com.gpstrack.client.data.TrackRepository
import com.gpstrack.client.location.LocationClient
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.*

sealed class TrackState {
    object Idle : TrackState()
    object Starting : TrackState()
    data class Recording(
        val distance: Float, 
        val durationSec: Long, 
        val currentSpeed: Float?, 
        val currentAccuracy: Float?
    ) : TrackState()
    object SyncingAndStopping : TrackState()
    data class WaitingForSync(
        val unsyncedCount: Int
    ) : TrackState()
    data class Completed(
        val distance: Float, 
        val durationSec: Long, 
        val pointsCount: Int
    ) : TrackState()
    data class Error(val message: String) : TrackState()
}

class MainViewModel(
    private val repository: TrackRepository,
    private val locationClient: LocationClient
) : ViewModel() {

    private val _state = MutableStateFlow<TrackState>(TrackState.Idle)
    val state: StateFlow<TrackState> = _state

    private var currentTrackId: Int? = null
    private var locationJob: Job? = null
    private var syncJob: Job? = null
    
    private var startTime: Long = 0
    private var totalDistance = 0f
    private var lastLocation: Location? = null

    private val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US).apply {
        timeZone = TimeZone.getTimeZone("UTC")
    }

    fun startTrack() {
        _state.value = TrackState.Starting
        viewModelScope.launch {
            try {
                currentTrackId = repository.createTrack()
                startTime = System.currentTimeMillis()
                totalDistance = 0f
                lastLocation = null
                
                _state.value = TrackState.Recording(0f, 0L, null, null)
                startLocationUpdates()
                startPeriodicSync()
            } catch (e: Exception) {
                _state.value = TrackState.Error("Failed to start: ${e.message}")
            }
        }
    }

    private fun startLocationUpdates() {
        locationJob = viewModelScope.launch {
            locationClient.getLocationUpdates().collect { loc ->
                val trackId = currentTrackId ?: return@collect
                
                lastLocation?.let { prev -> totalDistance += prev.distanceTo(loc) }
                lastLocation = loc
                val duration = (System.currentTimeMillis() - startTime) / 1000

                _state.value = TrackState.Recording(
                    distance = totalDistance,
                    durationSec = duration,
                    currentSpeed = if (loc.hasSpeed()) loc.speed else null,
                    currentAccuracy = if (loc.hasAccuracy()) loc.accuracy else null
                )

                val point = LocalTrackPoint(
                    trackId = trackId,
                    latitude = loc.latitude,
                    longitude = loc.longitude,
                    timestamp = sdf.format(Date(loc.time)),
                    accuracy = if (loc.hasAccuracy()) loc.accuracy else null,
                    speed = if (loc.hasSpeed()) loc.speed else null,
                    synced = false
                )
                repository.savePointLocally(point)
            }
        }
    }

    private fun startPeriodicSync() {
        syncJob = viewModelScope.launch {
            while (isActive) {
                delay(10000)
                currentTrackId?.let { 
                    repository.syncBatch(it) 
                    // We don't crash or stop the loop on failure.
                }
            }
        }
    }

    fun stopTrack() {
        val trackId = currentTrackId ?: return
        _state.value = TrackState.SyncingAndStopping
        
        locationJob?.cancel()
        syncJob?.cancel()

        viewModelScope.launch {
            try {
                var retries = 0
                while (repository.hasUnsynced(trackId)) {
                    if (retries >= 3) {
                        val count = repository.getUnsyncedCount(trackId)
                        _state.value = TrackState.WaitingForSync(count)
                        return@launch
                    }
                    val success = repository.syncBatch(trackId)
                    if (!success) {
                        retries++
                        delay(2000)
                    } else {
                        retries = 0
                    }
                }
                
                try {
                    val summary = repository.finishTrack(trackId)
                    _state.value = TrackState.Completed(
                        distance = summary.distance_m ?: 0f,
                        durationSec = summary.duration_seconds ?: 0L,
                        pointsCount = summary.points_count
                    )
                    currentTrackId = null
                } catch (e: Exception) {
                    val count = repository.getUnsyncedCount(trackId)
                    _state.value = TrackState.WaitingForSync(count)
                }
            } catch (e: Exception) {
                _state.value = TrackState.Error(e.message ?: "Sync/Finish failed")
            }
        }
    }

    fun resumeTrack() {
        if (_state.value is TrackState.WaitingForSync) {
            _state.value = TrackState.Recording(
                distance = totalDistance,
                durationSec = (System.currentTimeMillis() - startTime) / 1000,
                currentSpeed = null,
                currentAccuracy = null
            )
            startLocationUpdates()
            startPeriodicSync()
        }
    }

    fun retryFinish() {
        if (_state.value is TrackState.WaitingForSync) {
            stopTrack()
        }
    }

    fun reset() {
        _state.value = TrackState.Idle
    }
}

class MainViewModelFactory(
    private val repository: TrackRepository,
    private val locationClient: LocationClient
) : ViewModelProvider.Factory {
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
        return MainViewModel(repository, locationClient) as T
    }
}

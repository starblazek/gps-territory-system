package com.gpstrack.client.data

import com.gpstrack.client.api.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class TrackRepository(
    private val api: GpsApiService,
    private val dao: TrackPointDao,
    private val currentUser: String
) {
    suspend fun createTrack(): Int {
        return withContext(Dispatchers.IO) {
            val response = api.createTrack(currentUser, TrackCreateRequest())
            if (response.isSuccessful) {
                response.body()?.id ?: throw Exception("Empty body")
            } else {
                throw Exception("Failed to create track: ${response.code()}")
            }
        }
    }

    suspend fun savePointLocally(point: LocalTrackPoint) {
        withContext(Dispatchers.IO) {
            dao.insert(point)
        }
    }

    suspend fun hasUnsynced(trackId: Int): Boolean {
        return withContext(Dispatchers.IO) {
            dao.getUnsyncedPoints(trackId, 1).isNotEmpty()
        }
    }

    suspend fun syncBatch(trackId: Int): Boolean {
        return withContext(Dispatchers.IO) {
            val unsynced = dao.getUnsyncedPoints(trackId, 100)
            if (unsynced.isEmpty()) return@withContext true

            val batch = TrackPointBatchCreate(
                points = unsynced.map {
                    TrackPointCreate(
                        client_point_id = it.clientPointId,
                        latitude = it.latitude, 
                        longitude = it.longitude, 
                        timestamp = it.timestamp, 
                        accuracy = it.accuracy, 
                        speed = it.speed
                    )
                }
            )

            try {
                val response = api.uploadPointsBatch(trackId, currentUser, batch)
                if (response.isSuccessful) {
                    val idsToMark = unsynced.map { it.localId }
                    dao.markSynced(idsToMark)
                    true
                } else {
                    false
                }
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                false
            }
        }
    }

    suspend fun getUnsyncedCount(trackId: Int): Int {
        return withContext(Dispatchers.IO) {
            dao.getUnsyncedCount(trackId)
        }
    }

    suspend fun finishTrack(trackId: Int): TrackSummaryResponse {
        return withContext(Dispatchers.IO) {
            val finishRes = api.finishTrack(trackId, currentUser)
            if (!finishRes.isSuccessful) throw Exception("Failed to finish")
            
            val summaryRes = api.getSummary(trackId, currentUser)
            if (summaryRes.isSuccessful) {
                summaryRes.body() ?: throw Exception("Empty summary")
            } else {
                throw Exception("Failed to get summary")
            }
        }
    }
}

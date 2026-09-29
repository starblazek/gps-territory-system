package com.gpstrack.client.api

import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class TrackCreateRequest(val sport_type: String = "running")

@JsonClass(generateAdapter = true)
data class TrackResponse(
    val id: Int,
    val sport_type: String,
    val status: String
)

@JsonClass(generateAdapter = true)
data class TrackPointCreate(
    val client_point_id: String?,
    val latitude: Double,
    val longitude: Double,
    val timestamp: String,
    val accuracy: Float?,
    val speed: Float?
)

@JsonClass(generateAdapter = true)
data class TrackPointBatchCreate(
    val points: List<TrackPointCreate>
)

@JsonClass(generateAdapter = true)
data class TrackPointBatchResponse(
    val added_count: Int,
    val point_ids: List<Int>
)

@JsonClass(generateAdapter = true)
data class TrackSummaryResponse(
    val track_id: Int,
    val distance_m: Float?,
    val duration_seconds: Long?,
    val average_speed_mps: Float?,
    val points_count: Int
)

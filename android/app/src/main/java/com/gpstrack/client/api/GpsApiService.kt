package com.gpstrack.client.api

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path

interface GpsApiService {
    @POST("tracks")
    suspend fun createTrack(
        @Header("X-User") user: String,
        @Body request: TrackCreateRequest
    ): Response<TrackResponse>

    @POST("tracks/{track_id}/points/batch")
    suspend fun uploadPointsBatch(
        @Path("track_id") trackId: Int,
        @Header("X-User") user: String,
        @Body batch: TrackPointBatchCreate
    ): Response<TrackPointBatchResponse>

    @POST("tracks/{track_id}/finish")
    suspend fun finishTrack(
        @Path("track_id") trackId: Int,
        @Header("X-User") user: String
    ): Response<TrackResponse>

    @retrofit2.http.GET("tracks/{track_id}/summary")
    suspend fun getSummary(
        @Path("track_id") trackId: Int,
        @Header("X-User") user: String
    ): Response<TrackSummaryResponse>
}

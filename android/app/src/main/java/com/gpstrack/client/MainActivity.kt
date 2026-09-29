package com.gpstrack.client

import android.Manifest
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.lifecycle.ViewModelProvider
import com.gpstrack.client.api.GpsApiService
import com.gpstrack.client.data.AppDatabase
import com.gpstrack.client.data.TrackRepository
import com.gpstrack.client.location.LocationClient
import com.gpstrack.client.ui.MainScreen
import com.gpstrack.client.ui.MainViewModel
import com.gpstrack.client.ui.MainViewModelFactory
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory

class MainActivity : ComponentActivity() {

    private lateinit var viewModel: MainViewModel

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        val retrofit = Retrofit.Builder()
            .baseUrl("http://192.168.3.52:8000/")
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()

        val api = retrofit.create(GpsApiService::class.java)
        val db = AppDatabase.getDatabase(this)
        val repo = TrackRepository(api, db.trackPointDao(), currentUser = "android_user_1")
        val locClient = LocationClient(this.applicationContext)

        viewModel = ViewModelProvider(this, MainViewModelFactory(repo, locClient))[MainViewModel::class.java]

        val requestPermissionLauncher = registerForActivityResult(
            ActivityResultContracts.RequestMultiplePermissions()
        ) { permissions ->
            if (permissions[Manifest.permission.ACCESS_FINE_LOCATION] == true) {
                viewModel.startTrack()
            }
        }

        setContent {
            MainScreen(
                viewModel = viewModel,
                onRequestPermissions = {
                    requestPermissionLauncher.launch(
                        arrayOf(
                            Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION
                        )
                    )
                }
            )
        }
    }
}

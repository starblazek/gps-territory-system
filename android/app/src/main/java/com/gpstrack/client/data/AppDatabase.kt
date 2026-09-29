package com.gpstrack.client.data

import android.content.Context
import androidx.room.*

@Entity(tableName = "local_track_points")
data class LocalTrackPoint(
    @PrimaryKey(autoGenerate = true) val localId: Long = 0,
    val trackId: Int,
    val clientPointId: String = java.util.UUID.randomUUID().toString(),
    val latitude: Double,
    val longitude: Double,
    val timestamp: String,
    val accuracy: Float?,
    val speed: Float?,
    val synced: Boolean = false
)

@Dao
interface TrackPointDao {
    @Insert
    suspend fun insert(point: LocalTrackPoint)

    @Query("SELECT * FROM local_track_points WHERE trackId = :trackId AND synced = 0 ORDER BY localId ASC LIMIT :limit")
    suspend fun getUnsyncedPoints(trackId: Int, limit: Int): List<LocalTrackPoint>

    @Query("UPDATE local_track_points SET synced = 1 WHERE localId IN (:ids)")
    suspend fun markSynced(ids: List<Long>)

    @Query("SELECT COUNT(*) FROM local_track_points WHERE trackId = :trackId AND synced = 0")
    suspend fun getUnsyncedCount(trackId: Int): Int
}

@Database(entities = [LocalTrackPoint::class], version = 2, exportSchema = false)
abstract class AppDatabase : RoomDatabase() {
    abstract fun trackPointDao(): TrackPointDao

    companion object {
        @Volatile
        private var INSTANCE: AppDatabase? = null

        val MIGRATION_1_2 = object : androidx.room.migration.Migration(1, 2) {
            override fun migrate(database: androidx.sqlite.db.SupportSQLiteDatabase) {
                database.execSQL("ALTER TABLE local_track_points ADD COLUMN clientPointId TEXT NOT NULL DEFAULT ''")
                database.execSQL("UPDATE local_track_points SET clientPointId = lower(hex(randomblob(16)))")
            }
        }

        fun getDatabase(context: Context): AppDatabase {
            return INSTANCE ?: synchronized(this) {
                val instance = Room.databaseBuilder(
                    context.applicationContext,
                    AppDatabase::class.java,
                    "gps_track_database"
                )
                .addMigrations(MIGRATION_1_2)
                .build()
                INSTANCE = instance
                instance
            }
        }
    }
}

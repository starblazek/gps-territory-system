package com.gpstrack.client

import org.junit.Assert.assertEquals
import org.junit.Test
import java.text.SimpleDateFormat
import java.util.*

class SyncLogicTest {

    @Test
    fun testTimestampFormat() {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US).apply {
            timeZone = TimeZone.getTimeZone("UTC")
        }
        val date = Date(1727222400000L) // 2024-09-25T00:00:00Z roughly
        val formatted = sdf.format(date)
        assertEquals("2024-09-25T00:00:00Z", formatted)
    }
}

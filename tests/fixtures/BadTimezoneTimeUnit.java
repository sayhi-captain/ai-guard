package com.example.time;

import java.util.concurrent.TimeUnit;
import java.time.Instant;

public class BadTimezoneTimeUnit {

    public long calcWithTimeUnit() {
        // LSN-005: 毫秒时间戳加减时区偏移 (TimeUnit.HOURS.toMillis)
        return System.currentTimeMillis() + TimeUnit.HOURS.toMillis(8);
    }

    public long calcWithInstant() {
        // LSN-005 漏报模式: Instant.now().toEpochMilli() 加毫秒偏移
        return Instant.now().toEpochMilli() + 28800000;
    }
}

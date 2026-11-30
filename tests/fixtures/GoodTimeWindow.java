package com.example.time;

import java.time.format.DateTimeFormatter;
import java.util.concurrent.TimeUnit;

public class GoodTimeWindow {
    public void test() {
        long now = System.currentTimeMillis();
        long window24h = now - 24 * 3600 * 1000L;
        long window1h = now - TimeUnit.HOURS.toMillis(1);
        String startTime = DateTimeFormatter.ISO_LOCAL_DATE_TIME.format(java.time.LocalDateTime.now());
    }
}

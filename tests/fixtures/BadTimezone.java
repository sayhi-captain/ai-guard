package com.example.time;

public class BadTimeUtil {

    public long calcCallbackTimestamp(long rawTimestamp) {
        // LSN-005: 错误地对毫秒时间戳加时区小时
        return System.currentTimeMillis() + 8 * 3600 * 1000;
    }
}

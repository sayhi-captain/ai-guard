package com.example.util;

import java.text.SimpleDateFormat;
import java.util.Date;

public class BadDateUtil {
    // P0 级并发故障隐患：SimpleDateFormat 静态共享线程不安全
    private static final SimpleDateFormat SDF = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss");

    public static String format(Date date) {
        return SDF.format(date);
    }
}

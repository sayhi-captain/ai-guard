package com.example.time;

import java.util.concurrent.TimeUnit;

public class GoodTimeUnit {

    public void configureCache() {
        // 误报-1 修复验证: 允许正常业务中的缓存 TTL、定时任务延迟与超时设置
        long ttl = TimeUnit.HOURS.toMillis(2);
        long delay = TimeUnit.MINUTES.toMillis(30);
        long timeout = TimeUnit.SECONDS.toMillis(15);
    }
}

package com.example.config;

import org.springframework.beans.factory.annotation.Value;

public class GoodApolloValueService {

    // 允许在成员变量上直接使用 @Value 声明，Apollo 支持动态反射刷新
    @Value("${callservice.datasource.master.warmup.enabled:true}")
    boolean enabled;

    @Value("${callservice.datasource.master.warmup.query-timeout-seconds:3}")
    private int queryTimeoutSeconds;

    @Value("${callservice.datasource.master.warmup.startup-wait-millis:10000}")
    private long startupWaitMillis;
}

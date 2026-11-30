package com.example.config;

import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import javax.sql.DataSource;

public class BadApolloValueService {

    private final DataSource master;
    private final boolean enabled;
    private final int queryTimeoutSeconds;
    private final long startupWaitMillis;

    // 严禁作为构造器或方法参数注入 @Value，Apollo 变更后无法动态刷新
    public BadApolloValueService(@Qualifier("dataSourceMaster") DataSource master,
            @Value("${callservice.datasource.master.warmup.enabled:true}") boolean enabled,
            @Value("${callservice.datasource.master.warmup.query-timeout-seconds:3}") int queryTimeoutSeconds,
            @Value("${callservice.datasource.master.warmup.startup-wait-millis:10000}") long startupWaitMillis) {
        this.master = master;
        this.enabled = enabled;
        this.queryTimeoutSeconds = Math.max(1, queryTimeoutSeconds);
        this.startupWaitMillis = Math.max(1L, startupWaitMillis);
    }
}

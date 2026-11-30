package com.example.redis;

import org.springframework.data.redis.core.StringRedisTemplate;

public class BadRedisKeysConcat {
    private StringRedisTemplate redisTemplate;
    public static final String PREFIX = "user:";

    public void cleanCache() {
        // LEGACY-007: 模糊匹配 keys 带拼接参数
        redisTemplate.keys(PREFIX + "*");
    }
}

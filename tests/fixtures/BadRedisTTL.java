package com.example.service;

import org.springframework.data.redis.core.StringRedisTemplate;

public class BadRedisTTLService {

    private StringRedisTemplate redisTemplate;

    public void cacheUser(String key, String value) {
        // 缺少 TTL 参数
        redisTemplate.opsForValue().set(key, value);
    }
}

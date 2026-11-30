package com.example.service;

import javax.servlet.http.HttpServletRequest;
import org.apache.dubbo.config.annotation.Reference;
import org.apache.dubbo.config.annotation.Service;
import org.junit.Test;
import java.util.Arrays;
import java.util.List;
import java.util.Collections;
import java.util.stream.Collectors;

@Service
public class GoodJava8Service {

    @Reference(timeout = 3000, retries = 0, cluster = "failfast")
    private UserService userService;

    public void cleanBusinessMethod(HttpServletRequest request) {
        List<String> items = Arrays.asList("apple", "banana");
        List<String> collected = items.stream()
                .filter(s -> s.length() > 0)
                .collect(Collectors.toList());

        // 使用 CAS 乐观更新，无数据库显式锁
        int updated = updateWithVersion(1001L, 1);
    }

    private int updateWithVersion(Long id, int version) {
        // UPDATE account SET balance = balance - 10, version = version + 1 WHERE id = #{id} AND version = #{version}
        return 1;
    }

    @Test
    public void testClean() {
        // 标准 JUnit 4 测试
        org.junit.Assert.assertTrue(true);
    }
}

package com.example.test;

import org.springframework.test.context.DynamicPropertySource;

public class BadDynamicPropertyTest {
    // Spring Boot 2.1.7 (Spring 5.1.9) 压根没有该类
    @DynamicPropertySource
    static void properties() {
    }
}

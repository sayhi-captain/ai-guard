package com.example.service;

import org.apache.dubbo.config.annotation.Reference;

public class BadDubboTimeoutService {

    // 漏报-2 修复验证: @Reference 缺少 timeout 与 retries 参数声明
    @Reference
    private UserService userService;
}

package com.example.service;

import org.apache.dubbo.config.annotation.DubboReference;
import org.apache.dubbo.config.annotation.DubboService;

@DubboService
public class BadDubboService {

    @DubboReference
    private UserService userService;

    public void doSomething() {
        userService.getUser();
    }
}

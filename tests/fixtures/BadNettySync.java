package com.example.netty;

import org.springframework.transaction.annotation.Transactional;

public class BadNettyHandler {

    // 错误反例：注解在方法上方，同步开启写事务
    @Transactional
    public void channelRead(Object ctx, Object msg) {
        System.out.println("Processing message in Netty I/O thread synchronously...");
    }
}

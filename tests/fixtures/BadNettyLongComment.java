package com.example.netty;

import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.annotation.Propagation;

public class BadNettyLongCommentHandler {

    // 错误反例：带有丰富参数与多行注释的 Netty 同步写事务 (间距 > 200 字符)
    @Transactional(rollbackFor = Exception.class, propagation = Propagation.REQUIRED)
    // This method handles incoming SMPP PDU requests directly from the socket pipeline.
    // Sync persistence inside the I/O thread can cause thread pool exhaustion and write amplifications.
    public void channelRead(Object ctx, Object msg) {
        System.out.println("Processing message synchronously in Netty I/O thread");
    }
}

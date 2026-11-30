package com.example.netty;

import org.springframework.transaction.annotation.Transactional;

public class BadNettyThreshold800 {

    @Transactional
    /**
     * Long documentation block explaining how this Netty channel handler operates.
     * In this implementation, the incoming SMPP PDU is received and handled directly
     * by the event loop worker thread.
     * When database writes occur here, the entire socket connection will be blocked
     * until the relational database transaction commits or times out.
     * This comment ensures the distance between annotation and method is around 550 chars.
     */
    public void channelRead(Object ctx, Object msg) {
        System.out.println("sync write in netty thread");
    }
}

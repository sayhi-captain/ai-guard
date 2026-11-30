package com.example.service;

import org.apache.dubbo.config.annotation.Reference;
import org.springframework.transaction.annotation.Transactional;

public class BadTxRpcService {

    @Reference(timeout = 3000, retries = 0)
    private RemoteAccountService remoteAccountService;

    @Transactional(rollbackFor = Exception.class)
    public void executeInTx() {
        // LSN-003: 事务内调用 RPC 风险
        remoteAccountService.deductBalance(1L, 100);
    }
}

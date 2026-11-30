package com.example.service;

import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Isolation;

public class BadTxIsolationService {

    // 反向示例：纯读方法加事务 + 自定义 isolation + 滥用 propagation REQUIRES_NEW + readOnly = true
    @Transactional(propagation = Propagation.REQUIRES_NEW, readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public CallJobInfoPO load(Integer jobId) {
        return callJobInfoPOMapper.selectByPrimaryKey(jobId);
    }
}

package com.example.tx;

import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

public class BadTxIsolationNestedParens {
    // 前面属性值带有括号或数组大括号，确保括号平衡算法依然精准拦截 isolation
    @Transactional(value = "txManager", rollbackFor = {Exception.class}, isolation = Isolation.REPEATABLE_READ)
    public void doTx() {
    }
}

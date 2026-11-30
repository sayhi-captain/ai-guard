package com.example.service;

import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.annotation.Propagation;

public class GoodTxRollbackMultiLine {

    @Transactional(
        propagation = Propagation.REQUIRED,
        rollbackFor = Exception.class
    )
    public void multiLineTxMethod() {
        // 误报-3 修复验证: 跨多行声明 rollbackFor = Exception.class 应正确放行
        System.out.println("Valid multiline Transactional with rollbackFor");
    }
}

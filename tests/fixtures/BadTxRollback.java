package com.example.service;

import org.springframework.transaction.annotation.Transactional;

public class BadTxRollbackService {

    @Transactional(readOnly = true)
    public void queryData() {
        System.out.println("Missing rollbackFor = Exception.class");
    }
}

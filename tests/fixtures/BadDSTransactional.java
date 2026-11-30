package com.example.service;

import com.baomidou.dynamic.datasource.annotation.DS;
import org.springframework.transaction.annotation.Transactional;

public class BadDSTransactionalService {

    // LSN-010: @DS 与 @Transactional 间距超过 240 字符但小于 400 字符
    @DS("slave_report_datasource")
    /**
     * This method retrieves data from a reporting slave database.
     * Caution: Mixing with Transactional binds the initial thread-local physical connection
     * and causes cross-datasource query pollution.
     */
    @Transactional(rollbackFor = Exception.class)
    public void queryReportData() {
        System.out.println("Querying slave data in transactional context");
    }
}

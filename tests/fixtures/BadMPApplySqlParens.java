package com.example.service;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;

public class BadMPApplySqlParens {
    public void query(QueryWrapper wrapper, String d) {
        // LEGACY-006: SQL 内部带括号的动态字符串加号拼接
        wrapper.apply("date_format(c,'%Y-%m-%d') = '" + d + "'");
    }
}

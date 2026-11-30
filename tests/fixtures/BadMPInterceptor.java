package com.example.config;

import com.baomidou.mybatisplus.extension.plugins.MybatisPlusInterceptor;

public class BadMPConfig {
    // MyBatis-Plus 3.1~3.3 没有 MybatisPlusInterceptor (3.4.0+ 引入)
    public MybatisPlusInterceptor mpInterceptor() {
        return new MybatisPlusInterceptor();
    }
}

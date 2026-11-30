package com.example.service;

import com.example.util.EnvUtil;
import org.springframework.stereotype.Service;

@Service
public class GoodEnvUtilReuseService {

    public boolean isProd() {
        return EnvUtil.isTcsProd();
    }
}

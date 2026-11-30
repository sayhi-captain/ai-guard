package com.example.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class BadDuplicateEnvProfileService {

    private static final String TCS_PROD_PROFILE = "tcsprod";

    @Value("${spring.profiles.active:}")
    private String profile;

    public boolean isProd() {
        return TCS_PROD_PROFILE.equals(profile);
    }
}

package com.example.service;

public class BadRedundantFallback {

    public String query(String id) {
        try {
            return legacyFallbackV1(id);
        } catch (Exception e) {
        }
        return compatFallbackV2(id);
    }

    private String legacyFallbackV1(String id) {
        return id;
    }

    private String compatFallbackV2(String id) {
        return id;
    }

    private String thirdFallbackV3(String id) {
        return id;
    }
}

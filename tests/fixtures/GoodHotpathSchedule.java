package com.example.service;

public class GoodHotpathScheduleService {

    // LSN-011 正例: 前置校验环境 (仅新加坡生效) 或 Apollo 灰度开关
    public boolean checkCurrentSchedule(Object channel) {
        if (!isSingaporeEnv() || !ApolloUtils.getBooleanDefault("enable_company_timezone_schedule", false)) {
            return true;
        }
        if (scheduleGuard.allows(1001, 2002)) {
            return true;
        }
        return false;
    }

    private boolean isSingaporeEnv() {
        return "sigprod".equalsIgnoreCase(System.getenv("ENV"));
    }
}

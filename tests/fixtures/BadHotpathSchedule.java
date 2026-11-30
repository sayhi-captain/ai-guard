package com.example.service;

public class BadHotpathScheduleService {

    // LSN-011 反例: 核心调度主链路缺少环境变量与灰度判断，直接无条件调用 scheduleGuard
    public boolean checkCurrentSchedule(Object channel) {
        if (scheduleGuard.allows(1001, 2002)) {
            return true;
        }
        return false;
    }
}

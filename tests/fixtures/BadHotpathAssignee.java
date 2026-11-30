package com.example.service;

public class BadHotpathAssignee {
    public boolean checkCurrentSchedule(Object channel) {
        // LSN-011: 包含类似 assignee 的变量名，不应误判为已具备环境/灰度门禁！
        String assignee = "ops-user";
        if (scheduleGuard.allows(1001, 2002)) {
            return true;
        }
        return false;
    }
}

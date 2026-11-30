package com.example.dao;

public class BadLockingDao {

    public void queryWithLock(Long companyId) {
        // LSN-003 / LSN-009 生产事故代码
        String sql = "SELECT * FROM company WHERE id = ? FOR UPDATE";
        lockCompany(companyId);
    }

    private void lockCompany(Long companyId) {
        System.out.println("locking: " + companyId);
    }
}

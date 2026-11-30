-- LSN-009 / LSN-003: 显式共享锁也是被绝对禁用的
SELECT id, period_code, company_id FROM company_billing_period WHERE id = 123 FOR SHARE;

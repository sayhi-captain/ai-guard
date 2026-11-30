-- ===================================================
-- Notice: Do NOT use FOR UPDATE or FOR SHARE in queries
-- Historic pattern was: SELECT * FROM t FOR UPDATE;
-- ===================================================

SELECT id, name, status, version
FROM t_account
WHERE user_id = 1001;

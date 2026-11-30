package com.example;

public class GoodInlineIgnore {
    public void test() {
        // guard:ignore LESSON-003-009-LOCK-BAN 特殊历史遗留兼容
        String sql = "SELECT * FROM t FOR UPDATE";
    }
}

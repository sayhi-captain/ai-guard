package com.example;

public class BadStringEscapeComment {
    public void test() {
        // 字符串内的 "http://..." 与 "/api/*" 绝不能导致分词器将其后的代码误认为注释而逃逸！
        String url = "http://example.com/api/*";
        String sql = "SELECT * FROM t FOR UPDATE";
    }
}

package com.example.ignored;

// 此文件包含 var 语法违规，但在 .guardignore 中被 *IgnoredFile.java 排除
public class IgnoredFile {
    public void test() {
        var a = "should be ignored by .guardignore";
    }
}

package com.example.web;

import jakarta.servlet.http.HttpServletRequest;
import java.util.List;

public class BadModernSyntax {

    public void modernMethod(HttpServletRequest request) {
        var items = List.of("apple", "banana");
        var filtered = items.stream().filter(s -> !s.isBlank()).toList();
    }
}

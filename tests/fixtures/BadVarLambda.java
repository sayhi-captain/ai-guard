package com.example.service;

import java.util.List;
import java.util.function.BiFunction;

public class BadVarLambda {

    public void testLambdaVar(List<String> items) {
        // Java 10 var in for-each
        for (var item : items) {
            System.out.println(item);
        }
        // Java 11 var in lambda
        BiFunction<Integer, Integer, Integer> adder = (var a, var b) -> a + b;
    }
}

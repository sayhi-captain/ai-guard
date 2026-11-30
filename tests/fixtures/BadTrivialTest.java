package com.example.service;

import org.junit.Test;
import org.junit.Assert;

public class BadTrivialTest {

    @Test
    public void testWithoutAnyAssertion() {
        int x = 1 + 2;
        String s = "hello" + x;
    }

    @Test
    public void testConstantTautology() {
        Assert.assertTrue(true);
    }
}

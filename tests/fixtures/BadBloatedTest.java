package com.example.service;

import org.junit.Assert;
import org.junit.Test;

public class BadBloatedTest {

    private final PricingCalculator calculator = new PricingCalculator();

    @Test public void testCase01() { Assert.assertEquals(1, calculator.calc(1)); }
    @Test public void testCase02() { Assert.assertEquals(2, calculator.calc(2)); }
    @Test public void testCase03() { Assert.assertEquals(3, calculator.calc(3)); }
    @Test public void testCase04() { Assert.assertEquals(4, calculator.calc(4)); }
    @Test public void testCase05() { Assert.assertEquals(5, calculator.calc(5)); }
    @Test public void testCase06() { Assert.assertEquals(6, calculator.calc(6)); }
    @Test public void testCase07() { Assert.assertEquals(7, calculator.calc(7)); }
    @Test public void testCase08() { Assert.assertEquals(8, calculator.calc(8)); }
    @Test public void testCase09() { Assert.assertEquals(9, calculator.calc(9)); }
    @Test public void testCase10() { Assert.assertEquals(10, calculator.calc(10)); }
    @Test public void testCase11() { Assert.assertEquals(11, calculator.calc(11)); }
    @Test public void testCase12() { Assert.assertEquals(12, calculator.calc(12)); }
    @Test public void testCase13() { Assert.assertEquals(13, calculator.calc(13)); }
    @Test public void testCase14() { Assert.assertEquals(14, calculator.calc(14)); }
    @Test public void testCase15() { Assert.assertEquals(15, calculator.calc(15)); }
    @Test public void testCase16() { Assert.assertEquals(16, calculator.calc(16)); }
}

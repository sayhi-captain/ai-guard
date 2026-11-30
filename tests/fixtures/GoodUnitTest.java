package com.example.service;

import org.junit.Assert;
import org.junit.Ignore;
import org.junit.Test;

public class GoodUnitTest {

    @Test
    public void testRealCalculation() {
        int sum = 2 + 3;
        Assert.assertEquals(5, sum);
    }

    @Test(expected = IllegalArgumentException.class)
    public void testExpectedExceptionIsValid() {
        throw new IllegalArgumentException("invalid");
    }

    @Ignore("JIRA-2048 等待上游沙箱环境就绪")
    @Test
    public void testWithTicketReason() {
        String ticketStatus = System.getProperty("sandbox.status");
        Assert.assertNotNull(ticketStatus);
    }
}

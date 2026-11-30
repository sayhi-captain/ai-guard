package com.example.service;

import org.junit.Assume;
import org.junit.Ignore;
import org.junit.Test;
import org.junit.Assert;

public class BadDisabledTest {

    @Ignore
    @Test
    public void testSilentlyIgnored() {
        Assert.assertEquals(2, 1 + 1);
    }

    @Test
    public void testAssumeAlwaysFalse() {
        Assume.assumeTrue(false);
        Assert.assertEquals(2, 1 + 1);
    }

    // @Test
    public void testCommentedOut() {
        Assert.assertEquals(2, 1 + 1);
    }
}

package com.example.service;

import org.junit.Assert;
import org.junit.Test;
import org.mockito.Mockito;

public class BadMockSelfTest {

    @Test
    public void testMockReturnsStubbedOrder() {
        OrderDao orderDao = Mockito.mock(OrderDao.class);
        Order expected = new Order();
        Mockito.when(orderDao.findById(1L)).thenReturn(expected);
        Order actual = orderDao.findById(1L);
        Assert.assertEquals(expected, actual);
    }
}

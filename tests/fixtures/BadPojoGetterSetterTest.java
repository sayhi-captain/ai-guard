package com.example.dto;

import org.junit.Assert;
import org.junit.Test;

public class BadPojoGetterSetterTest {

    @Test
    public void testUserDtoGetterSetter() {
        UserDTO dto = new UserDTO();
        dto.setName("Alice");
        dto.setAge(30);
        Assert.assertEquals("Alice", dto.getName());
        Assert.assertEquals(30, dto.getAge());
        Assert.assertTrue(dto.toString().contains("Alice"));
    }
}

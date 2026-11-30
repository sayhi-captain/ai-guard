package com.example.service;

import javax.servlet.http.HttpServletRequest;
import org.apache.dubbo.config.annotation.Reference;
import org.apache.dubbo.config.annotation.Service;
import java.util.Collections;

/**
 * Documentation mentions:
 * In legacy database schemas, queries might historically have used FOR UPDATE.
 * Please do NOT use List.of() or jakarta.servlet packages.
 */
@Service
public class GoodCommentService {

    @Reference(timeout = 3000, retries = 0)
    private Object dummyService;

    public void doWork() {
        // Line comment: SELECT * FROM company FOR UPDATE is banned
        // Another comment: var x = 123;
        /* Block comment: lockCompany(1L); */
        System.out.println("Clean execution without triggers");
    }
}

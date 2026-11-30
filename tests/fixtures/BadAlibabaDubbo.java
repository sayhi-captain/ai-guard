package com.example.dubbo;

// 错误混用 Dubbo 2.6 的旧包名，在 2.7.3 中会导致注解失效或类加载冲突
import com.alibaba.dubbo.config.annotation.Reference;

public class BadAlibabaDubboConsumer {
    @Reference
    private Object remoteService;
}

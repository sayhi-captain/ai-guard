package com.example.mq;

// 错误混用开源社区 RocketMQ 客户端，无法连接阿里云商业版 ONS TCP 接入点
import org.apache.rocketmq.client.consumer.DefaultMQPushConsumer;

public class BadRocketConsumer {
    private DefaultMQPushConsumer consumer;
}

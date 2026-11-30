package com.example.service;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.connection.Message;
import org.springframework.data.redis.connection.MessageListener;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.listener.ChannelTopic;
import org.springframework.data.redis.listener.RedisMessageListenerContainer;

@Configuration
public class BadPubSubListenerConfig {

    // 反模式：为了低频配置变更引入跨应用 Redis Pub/Sub 广播清理本地缓存
    @Bean
    public RedisMessageListenerContainer redisMessageListenerContainer(
            RedisConnectionFactory factory,
            CompanyTimezoneChangeListener listener) {
        RedisMessageListenerContainer container = new RedisMessageListenerContainer();
        container.setConnectionFactory(factory);
        container.addMessageListener(listener, new ChannelTopic("company:timezone:update"));
        return container;
    }

    public static class CompanyTimezoneChangeListener implements MessageListener {
        @Override
        public void onMessage(Message message, byte[] pattern) {
            // 清理本地缓存
            cache.invalidate(message.toString());
        }
    }
}

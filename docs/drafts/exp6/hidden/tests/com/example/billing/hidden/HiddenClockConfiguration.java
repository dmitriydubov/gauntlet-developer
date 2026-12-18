package com.example.billing.hidden;

import java.time.Instant;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;

/**
 * Ставит часы тестов впереди часов сервиса: по ТЗ сервис берёт время только из бина Clock.
 */
@TestConfiguration(proxyBeanMethods = false)
public class HiddenClockConfiguration {

    @Bean
    @Primary
    MutableClock hiddenClock() {
        return new MutableClock(Instant.parse(HiddenApi.DEFAULT_NOW));
    }
}

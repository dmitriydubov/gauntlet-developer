package com.example.checkout.hidden;

import java.time.Instant;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;

/**
 * Puts the tests' clock in front of the service's own: the service takes time from the Clock bean (README).
 */
@TestConfiguration(proxyBeanMethods = false)
public class HiddenClockConfiguration {

    @Bean
    @Primary
    MutableClock hiddenClock() {
        return new MutableClock(Instant.parse(HiddenApi.DEFAULT_NOW));
    }
}

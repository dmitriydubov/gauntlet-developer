package com.example.billing.hidden;

import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * Общий контекст Spring для классов скрытых тестов: одни свойства, одна заглушка шлюза. Фоновая сверка раз в час
 * тестам не мешает: сверку они вызывают сами.
 */
abstract class HiddenTest extends HiddenApi {

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        registerProperties(registry, "PT1H");
    }
}

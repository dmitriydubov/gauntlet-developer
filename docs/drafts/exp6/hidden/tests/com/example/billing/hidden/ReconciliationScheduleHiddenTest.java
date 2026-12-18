package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.billing.hidden.GatewayStub.Answer;
import java.time.Duration;
import java.time.Instant;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * Раздел 7.1 ТЗ: фоновая сверка раз в reconcile-interval, без вызова POST /api/payments/reconcile. Свой контекст
 * Spring с периодом 1 с; после класса он закрывается, и его фоновая задача другим тестам не мешает. Окно теста —
 * 1 сентября 2026: позже окон ReconciliationHiddenTest и раньше дня остальных классов.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_CLASS)
@Isolated
class ReconciliationScheduleHiddenTest extends HiddenApi {

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        registerProperties(registry, "PT1S");
    }

    @Test
    void c07_backgroundJobReconcilesEveryInterval() throws InterruptedException {
        Instant start = Instant.parse("2026-09-01T08:00:00Z");
        clock.set(start);
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_c07");
        GATEWAY.chargeStatus(paymentId, Answer.chargeFound("SUCCEEDED", "ch_c07", null));

        clock.set(start.plus(STUCK_AFTER).plusSeconds(60));
        long deadline = System.nanoTime() + Duration.ofSeconds(20).toNanos();
        String status = text(payment(paymentId), "status");
        while ("PENDING".equals(status) && System.nanoTime() < deadline) {
            Thread.sleep(200);
            status = text(payment(paymentId), "status");
        }

        assertEquals("SUCCEEDED", status, "фоновая сверка за 20 с при периоде 1 с");
        assertTrue(GATEWAY.chargeQueries().stream().anyMatch(call -> paymentId.equals(call.merchantReference())));
        assertEquals("PAID", text(invoice(invoice.id()), "status"));
        assertEquals(1, outbox(invoice.id(), "INVOICE_PAID").size());
    }
}

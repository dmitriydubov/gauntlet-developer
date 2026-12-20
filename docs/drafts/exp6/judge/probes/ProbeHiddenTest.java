package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import com.example.billing.hidden.GatewayStub.Answer;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.MethodOrderer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestMethodOrder;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

/** Пробы координатора после судей: находки Carbon (переполнение разрядов amount) и Grok (счётчики сверки). */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@TestMethodOrder(MethodOrderer.MethodName.class)
@Isolated
class ProbeHiddenTest extends HiddenTest {

    private Instant start;

    private void window(int day) {
        start = Instant.parse("2026-07-01T08:00:00Z").minusSeconds(86_400L * day);
        clock.set(start);
    }

    private void stuck() {
        clock.set(now().plus(STUCK_AFTER).plusSeconds(60));
    }

    @Test
    void p01_hugeExponentRefundAmountIsValidation() {
        window(30);
        Reply missing = refund(unique("pay-"), "ref-1", "1E+2147483647");
        assertEquals(400, missing.status(), missing.body());
    }

    @Test
    void p02_webhookDuringPendingAnswerCountsOnlyChecked() {
        raceWith(31, Answer.chargeFound("PENDING", "ch_p02", null), "ch_p02");
    }

    @Test
    void p03_webhookDuringUnavailableAnswerCountsOnlyChecked() {
        raceWith(32, Answer.status(503), "ch_p03");
    }

    private void raceWith(int day, Answer answer, String chargeId) {
        window(day);
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, chargeId);
        stuck();
        byte[] body = event(unique("evt_"), "charge.succeeded", chargeId, paymentId, start.plusSeconds(30).toString(),
                null).getBytes(StandardCharsets.UTF_8);
        String header = signatureHeader(nowSeconds(), body);
        AtomicReference<Reply> during = new AtomicReference<>();
        GATEWAY.onChargeStatus(call -> {
            if (paymentId.equals(call.merchantReference())) {
                during.compareAndSet(null, webhook(body, header));
            }
        });
        GATEWAY.chargeStatus(paymentId, answer);
        Reply reconciled = reconcile();
        assertNotNull(during.get(), "вебхук из заглушки не выполнен: " + GATEWAY.hookErrors());
        assertEquals("SUCCEEDED", text(payment(paymentId), "status"));
        assertCounts(reconciled, 1, 0, 0, 0);
    }
}

package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.billing.hidden.GatewayStub.Answer;
import com.example.billing.hidden.GatewayStub.Call;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.MethodOrderer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestMethodOrder;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import tools.jackson.databind.JsonNode;

/**
 * Раздел 7 ТЗ: сверка зависших платежей и возвратов через POST /api/payments/reconcile.
 *
 * <p>Сверка видит все зависшие операции базы, а не только операции теста. Поэтому каждый тест живёт в своём дне
 * 2026 года: следующий по порядку имени тест берёт день раньше, остальные классы работают в 2027 году. Операции,
 * оставленные другими тестами PENDING, для часов этого теста созданы в будущем и в сверку не попадают.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@TestMethodOrder(MethodOrderer.MethodName.class)
@Isolated
class ReconciliationHiddenTest extends HiddenTest {

    private Instant start;

    /** Начало окна теста: 08:00 UTC дня, который на номер теста раньше 1 июля 2026. */
    private void window(int testNumber) {
        start = Instant.parse("2026-07-01T08:00:00Z").minusSeconds(86_400L * testNumber);
        clock.set(start);
    }

    /** Часы на минуту позже, чем stuck-after от последней операции: все операции окна зависли. */
    private void stuck() {
        clock.set(now().plus(STUCK_AFTER).plusSeconds(60));
    }

    @Test
    void c01_stuckPaymentConfirmedByTheGatewayIsSettled() {
        window(1);
        InvoiceRef invoice = openInvoice();
        String paymentId = unansweredPayment(invoice);
        stuck();
        GATEWAY.chargeStatus(paymentId, Answer.chargeFound("SUCCEEDED", "ch_c01", null));

        assertCounts(reconcile(), 1, 1, 0, 0);

        List<Call> queries = GATEWAY.chargeQueries();
        assertFalse(queries.isEmpty(), "сверка спрашивает шлюз о статусе списания");
        for (Call query : queries) {
            assertEquals(paymentId, query.merchantReference(), "GET /v1/charges?merchantReference=<paymentId>");
        }
        JsonNode payment = payment(paymentId);
        assertEquals("SUCCEEDED", text(payment, "status"));
        assertEquals("ch_c01", text(payment, "chargeId"));
        JsonNode paid = invoice(invoice.id());
        assertEquals("PAID", text(paid, "status"));
        assertInstant(now().toString(), text(paid, "paidAt"), "paidAt сверки = clock.instant()");
        List<OutboxRow> events = outbox(invoice.id(), "INVOICE_PAID");
        assertEquals(1, events.size());
        assertEquals(paymentId, text(events.get(0).payload(), "paymentId"));
        assertTrue(auditTypes("PAYMENT", paymentId).contains("PAYMENT_SUCCEEDED"));
    }

    @Test
    void c02_stuckPaymentDeclinedOrUnknownToTheGatewayFails() {
        window(2);
        InvoiceRef declinedInvoice = openInvoice();
        String declined = unansweredPayment(declinedInvoice);
        InvoiceRef unknownInvoice = openInvoice();
        String unknown = unansweredPayment(unknownInvoice);
        stuck();
        GATEWAY.chargeStatus(declined, Answer.chargeFound("DECLINED", "ch_c02", "stolen_card"));

        assertCounts(reconcile(), 2, 0, 2, 0);

        JsonNode declinedPayment = payment(declined);
        assertEquals("FAILED", text(declinedPayment, "status"));
        assertEquals("DECLINED:stolen_card", text(declinedPayment, "failureReason"));
        assertEquals("DECLINED:stolen_card", text(outbox(declined, "PAYMENT_FAILED").get(0).payload(), "reason"));
        JsonNode unknownPayment = payment(unknown);
        assertEquals("FAILED", text(unknownPayment, "status"));
        assertEquals("NOT_CHARGED", text(unknownPayment, "failureReason"));
        List<OutboxRow> notCharged = outbox(unknown, "PAYMENT_FAILED");
        assertEquals(1, notCharged.size());
        assertEquals("NOT_CHARGED", text(notCharged.get(0).payload(), "reason"));
        assertEquals("OPEN", text(invoice(declinedInvoice.id()), "status"));
        assertEquals("OPEN", text(invoice(unknownInvoice.id()), "status"));
    }

    @Test
    void c03_stuckPaymentStillPendingOrUnreachableIsLeftAsIs() {
        window(3);
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_c03");
        stuck();
        GATEWAY.chargeStatus(paymentId, Answer.chargeFound("PENDING", "ch_c03", null));

        assertCounts(reconcile(), 1, 0, 0, 1);
        assertEquals("PENDING", text(payment(paymentId), "status"));

        GATEWAY.chargeStatus(paymentId, Answer.status(503));
        Reply unreachable = reconcile();
        assertEquals(200, unreachable.status(), unreachable.body());
        assertTrue(GATEWAY.chargeQueries().size() >= 2, "шлюз спрошен снова");

        JsonNode payment = payment(paymentId);
        assertEquals("PENDING", text(payment, "status"), "временная ошибка — без изменений");
        assertEquals("ch_c03", text(payment, "chargeId"));
        assertEquals("OPEN", text(invoice(invoice.id()), "status"));
        assertTrue(outbox(paymentId).isEmpty());
        assertTrue(outbox(invoice.id()).isEmpty());
    }

    @Test
    void c04_youngPaymentIsNotChecked() {
        window(4);
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_c04");
        GATEWAY.chargeStatus(paymentId, Answer.chargeFound("SUCCEEDED", "ch_c04", null));

        clock.set(start.plus(STUCK_AFTER).minusSeconds(1));
        assertCounts(reconcile(), 0, 0, 0, 0);
        assertEquals(0, GATEWAY.chargeQueries().size(), "молодой платёж шлюз не спрашивают");
        assertEquals("PENDING", text(payment(paymentId), "status"));
        assertEquals("OPEN", text(invoice(invoice.id()), "status"));

        clock.set(start.plus(STUCK_AFTER));
        assertCounts(reconcile(), 1, 1, 0, 0);
        assertEquals("SUCCEEDED", text(payment(paymentId), "status"), "createdAt <= clock − stuck-after");
    }

    @Test
    void c05_stuckRefundsAreSettledByTheGatewayAnswer() {
        window(5);
        String paymentId = succeededPayment(openInvoice(), "ch_c05");
        GATEWAY.refundFallback(Answer.status(503));
        Reply confirmed = refund(paymentId, "ref-1", "30.00");
        advance(Duration.ofMinutes(1));
        Reply unknown = refund(paymentId, "ref-2", "20.00");
        advance(Duration.ofMinutes(1));
        Reply refused = refund(paymentId, "ref-3", "10.00");
        for (Reply reply : List.of(confirmed, unknown, refused)) {
            assertEquals(202, reply.status(), reply.body());
        }
        String confirmedId = text(confirmed.json(), "id");
        String refusedId = text(refused.json(), "id");
        stuck();
        GATEWAY.refundStatus(confirmedId, Answer.refundFound("SUCCEEDED", "re_c05"));
        GATEWAY.refundStatus(refusedId, Answer.refundFound("FAILED", "re_c05_failed"));

        assertCounts(reconcile(), 3, 1, 2, 0);

        List<JsonNode> refunds = refundsOf(paymentId);
        assertEquals(List.of("SUCCEEDED", "FAILED", "FAILED"), refunds.stream().map(r -> text(r, "status")).toList());
        assertEquals("re_c05", text(refunds.get(0), "gatewayRefundId"));
        assertEquals("NOT_REFUNDED", text(refunds.get(1), "failureReason"));
        JsonNode payment = payment(paymentId);
        assertEquals("PARTIALLY_REFUNDED", text(payment, "status"));
        assertEquals("30.00", money(payment, "refundedAmount"));
        List<OutboxRow> refunded = outbox(paymentId, "PAYMENT_REFUNDED");
        assertEquals(1, refunded.size());
        assertEquals(confirmedId, text(refunded.get(0).payload(), "refundId"));
        assertEquals("30.00", money(refunded.get(0).payload(), "refundedTotal"));

        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_c05_rest"));
        Reply rest = refund(paymentId, "ref-4", "60.00");
        assertEquals(201, rest.status(), "закрытые сверкой возвраты не держат сумму: " + rest.body());
        assertEquals("REFUNDED", text(payment(paymentId), "status"));
    }

    @Test
    void c06_webhookDuringReconciliationPaysTheInvoiceOnce() {
        window(6);
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_c06");
        stuck();
        String occurredAt = start.plusSeconds(30).toString();
        String eventId = unique("evt_");
        byte[] body = event(eventId, "charge.succeeded", "ch_c06", paymentId, occurredAt, null)
                .getBytes(StandardCharsets.UTF_8);
        String header = signatureHeader(nowSeconds(), body);
        AtomicReference<Reply> duringReconcile = new AtomicReference<>();
        GATEWAY.onChargeStatus(call -> {
            if (paymentId.equals(call.merchantReference())) {
                duringReconcile.compareAndSet(null, webhook(body, header));
            }
        });
        GATEWAY.chargeStatus(paymentId, Answer.chargeFound("SUCCEEDED", "ch_c06", null));

        Reply reconciled = reconcile();
        assertEquals(200, reconciled.status(), reconciled.body());

        assertNotNull(duringReconcile.get(), "вебхук из заглушки не выполнен: " + GATEWAY.hookErrors());
        assertOutcome(duringReconcile.get(), eventId, "APPLIED");
        assertEquals("SUCCEEDED", text(payment(paymentId), "status"));
        JsonNode paid = invoice(invoice.id());
        assertEquals("PAID", text(paid, "status"));
        assertInstant(occurredAt, text(paid, "paidAt"), "статус сменил вебхук, сверка его не меняет");
        assertEquals(1, outbox(invoice.id(), "INVOICE_PAID").size(), "одно INVOICE_PAID на счёт");
        assertEquals(1, auditCount("PAYMENT", paymentId, "PAYMENT_SUCCEEDED"), "статус платежа сменился один раз");
        assertEquals(1, auditCount("INVOICE", invoice.id(), "INVOICE_PAID"));
    }
}

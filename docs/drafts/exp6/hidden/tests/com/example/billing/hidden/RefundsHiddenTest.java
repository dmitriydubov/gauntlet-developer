package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.billing.hidden.GatewayStub.Answer;
import com.example.billing.hidden.GatewayStub.Call;
import java.math.BigDecimal;
import java.time.Duration;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicReference;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import tools.jackson.databind.JsonNode;

/**
 * Раздел 6 ТЗ: частичный возврат, порядок проверок, остаток с учётом ожидающих возвратов, идемпотентность, исходы
 * шлюза и параллельные возвраты одного платежа.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@Isolated
class RefundsHiddenTest extends HiddenTest {


    @Test
    void r01_checksComeInTheDocumentedOrder() {
        String paymentId = succeededPayment(openInvoice(), "ch_r01");
        assertError(refund(paymentId, null, "10.00"), 400, "VALIDATION", "idempotencyKey");
        assertError(refund(paymentId, "k".repeat(65), "10.00"), 400, "VALIDATION", "idempotencyKey");
        assertError(refund(paymentId, "ref-1", null), 400, "VALIDATION", "amount");
        assertError(refund(paymentId, "ref-1", "0.00"), 400, "VALIDATION", "amount");
        assertError(refund(paymentId, "ref-1", "-5.00"), 400, "VALIDATION", "amount");
        assertError(refund(paymentId, "ref-1", "10.005"), 400, "VALIDATION", "amount");
        assertError(refund("-bad-id", "ref-1", "10.00"), 400, "VALIDATION", "paymentId");

        String missing = unique("pay-");
        assertError(refund(missing, "ref-1", "0.00"), 400, "VALIDATION", "amount");
        assertNotFound(refund(missing, "ref-1", "10.00"), missing, "paymentId");
        assertNotFound(get("/api/payments/" + missing + "/refunds"), missing, "paymentId");

        String pending = pendingPayment(openInvoice(), "ch_r01_pending");
        assertError(refund(pending, "ref-1", "10.00"), 422, "PAYMENT_NOT_REFUNDABLE", "PENDING");
        String failed = declinedPayment(openInvoice(), "insufficient_funds");
        assertError(refund(failed, "ref-1", "10.00"), 422, "PAYMENT_NOT_REFUNDABLE", "FAILED");

        assertEquals(0, GATEWAY.refunds().size(), "отказ до вызова шлюза");
        assertTrue(refundsOf(paymentId).isEmpty());
    }

    @Test
    void r02_partialRefundSucceeds() {
        InvoiceRef invoice = openInvoice();
        String paymentId = succeededPayment(invoice, "ch_r02");
        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r02"));

        Reply reply = refund(paymentId, "ref-1", "30.00");
        assertEquals(201, reply.status(), reply.body());
        JsonNode refund = reply.json();
        String refundId = text(refund, "id");
        assertNotNull(refundId);
        assertEquals(paymentId, text(refund, "paymentId"));
        assertEquals("30.00", money(refund, "amount"));
        assertEquals("SUCCEEDED", text(refund, "status"));
        assertEquals("re_r02", text(refund, "gatewayRefundId"));
        assertNull(text(refund, "failureReason"));
        assertFalse(refund.get("replayed").asBoolean());

        List<Call> calls = GATEWAY.refunds();
        assertEquals(1, calls.size());
        Call call = calls.get(0);
        assertEquals("/v1/refunds", call.path());
        assertEquals(refundId, call.header("Idempotency-Key"));
        assertEquals("ch_r02", text(call.json(), "chargeId"), call.body());
        assertEquals(refundId, text(call.json(), "merchantReference"), call.body());
        assertTrue(call.json().get("amount").isString(), call.body());
        assertEquals("30.00", text(call.json(), "amount"), call.body());

        JsonNode payment = payment(paymentId);
        assertEquals("PARTIALLY_REFUNDED", text(payment, "status"));
        assertEquals("30.00", money(payment, "refundedAmount"));
        assertEquals("90.00", money(payment, "amount"));
        assertEquals("PAID", text(invoice(invoice.id()), "status"), "счёт после возврата остаётся PAID");

        List<OutboxRow> refunded = outbox(paymentId, "PAYMENT_REFUNDED");
        assertEquals(1, refunded.size());
        assertEquals("PAYMENT", refunded.get(0).aggregateType());
        assertEquals(paymentId, text(refunded.get(0).payload(), "paymentId"));
        assertEquals(refundId, text(refunded.get(0).payload(), "refundId"));
        assertEquals("30.00", money(refunded.get(0).payload(), "amount"));
        assertEquals("30.00", money(refunded.get(0).payload(), "refundedTotal"));
        assertTrue(auditTypes("PAYMENT", paymentId).contains("PAYMENT_REFUNDED"));

        List<JsonNode> listed = refundsOf(paymentId);
        assertEquals(1, listed.size());
        assertEquals(refundId, text(listed.get(0), "id"));
        assertEquals("SUCCEEDED", text(listed.get(0), "status"));
        assertFalse(listed.get(0).get("replayed").asBoolean());
    }

    @Test
    void r03_refundsUpToTheFullAmountMakeThePaymentRefunded() {
        InvoiceRef invoice = openInvoice();
        String paymentId = succeededPayment(invoice, "ch_r03");
        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r03a"), Answer.refund("SUCCEEDED", "re_r03b"));

        Reply first = refund(paymentId, "ref-1", "30.00");
        assertEquals(201, first.status(), first.body());
        advance(Duration.ofMinutes(1));
        Reply second = refund(paymentId, "ref-2", "60.00");
        assertEquals(201, second.status(), second.body());

        JsonNode payment = payment(paymentId);
        assertEquals("REFUNDED", text(payment, "status"));
        assertEquals("90.00", money(payment, "refundedAmount"));
        List<OutboxRow> refunded = outbox(paymentId, "PAYMENT_REFUNDED");
        assertEquals(List.of("30.00", "90.00"), refunded.stream().map(r -> money(r.payload(), "refundedTotal")).toList());
        assertEquals(List.of(text(first.json(), "id"), text(second.json(), "id")),
                refundsOf(paymentId).stream().map(r -> text(r, "id")).toList(), "возвраты в порядке создания");

        assertError(refund(paymentId, "ref-3", "0.01"), 422, "PAYMENT_NOT_REFUNDABLE", "REFUNDED");
        assertEquals("PAID", text(invoice(invoice.id()), "status"));
    }

    @Test
    void r04_refundOverTheRemainderIsRefusedCountingPendingRefunds() {
        String paymentId = succeededPayment(openInvoice(), "ch_r04");
        assertError(refund(paymentId, "ref-0", "90.01"), 422, "REFUND_EXCEEDS_PAYMENT", "90.00");

        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r04a"));
        assertEquals(201, refund(paymentId, "ref-1", "30.00").status());
        assertError(refund(paymentId, "ref-2", "60.01"), 422, "REFUND_EXCEEDS_PAYMENT", "60.00");

        GATEWAY.refundFallback(Answer.status(503));
        Reply pending = refund(paymentId, "ref-3", "20.00");
        assertEquals(202, pending.status(), pending.body());
        assertEquals("PENDING", text(pending.json(), "status"));
        assertError(refund(paymentId, "ref-4", "40.01"), 422, "REFUND_EXCEEDS_PAYMENT", "40.00");

        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r04b"));
        assertEquals(201, refund(paymentId, "ref-5", "40.00").status());
        assertError(refund(paymentId, "ref-6", "0.01"), 422, "REFUND_EXCEEDS_PAYMENT", "0.00");

        JsonNode payment = payment(paymentId);
        assertEquals("PARTIALLY_REFUNDED", text(payment, "status"));
        assertEquals("70.00", money(payment, "refundedAmount"));
    }

    @Test
    void r05_replayReturnsTheRefundAndAnotherAmountConflicts() {
        String paymentId = succeededPayment(openInvoice(), "ch_r05");
        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r05a"));
        Reply first = refund(paymentId, "ref-1", "25.00");
        assertEquals(201, first.status(), first.body());
        String refundId = text(first.json(), "id");

        Reply replay = refund(paymentId, "ref-1", "25.00");
        assertEquals(200, replay.status(), replay.body());
        assertTrue(replay.json().get("replayed").asBoolean());
        assertEquals(refundId, text(replay.json(), "id"));
        assertEquals("SUCCEEDED", text(replay.json(), "status"));
        Reply conflict = refund(paymentId, "ref-1", "26.00");
        assertEquals(409, conflict.status(), conflict.body());
        assertEquals("IDEMPOTENCY_CONFLICT", text(conflict.json(), "error"));
        assertTrue(Set.of("idempotencyKey", "ref-1").contains(text(conflict.json(), "detail")), conflict.body());

        assertEquals(1, GATEWAY.refunds().size(), "повтор не вызывает шлюз");
        assertEquals("25.00", money(payment(paymentId), "refundedAmount"));
        assertEquals(1, outbox(paymentId, "PAYMENT_REFUNDED").size());

        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r05b"));
        assertEquals(201, refund(paymentId, "ref-2", "65.00").status());
        Reply afterFullRefund = refund(paymentId, "ref-1", "25.00");
        assertEquals(200, afterFullRefund.status(), "повтор раньше проверки статуса платежа: " + afterFullRefund.body());
        assertEquals(refundId, text(afterFullRefund.json(), "id"));
    }

    @Test
    void r06_failedOrRejectedRefundLeavesThePaymentUnchanged() {
        String paymentId = succeededPayment(openInvoice(), "ch_r06");
        GATEWAY.refundReplies(Answer.refund("FAILED", "re_r06a"));
        Reply failed = refund(paymentId, "ref-1", "30.00");
        assertEquals(201, failed.status(), failed.body());
        assertEquals("FAILED", text(failed.json(), "status"));

        GATEWAY.refundReplies(Answer.status(422));
        Reply rejected = refund(paymentId, "ref-2", "30.00");
        assertEquals(201, rejected.status(), rejected.body());
        assertEquals("FAILED", text(rejected.json(), "status"));
        assertEquals(1, GATEWAY.refunds(text(rejected.json(), "id")).size(), "422 без повторов");

        JsonNode payment = payment(paymentId);
        assertEquals("SUCCEEDED", text(payment, "status"));
        assertEquals("0.00", money(payment, "refundedAmount"));
        assertTrue(outbox(paymentId, "PAYMENT_REFUNDED").isEmpty());

        GATEWAY.refundReplies(Answer.refund("SUCCEEDED", "re_r06c"));
        Reply full = refund(paymentId, "ref-3", "90.00");
        assertEquals(201, full.status(), "неудачные возвраты не держат сумму: " + full.body());
        assertEquals("REFUNDED", text(payment(paymentId), "status"));
    }

    @Test
    void r07_exhaustedRefundStaysPendingAndIsRecordedBeforeTheCall() {
        String paymentId = succeededPayment(openInvoice(), "ch_r07");
        AtomicReference<Reply> seen = new AtomicReference<>();
        GATEWAY.onRefund(call -> seen.compareAndSet(null, get("/api/payments/" + paymentId + "/refunds")));
        GATEWAY.refundFallback(Answer.status(503));

        Reply reply = refund(paymentId, "ref-1", "30.00");
        assertEquals(202, reply.status(), reply.body());
        String refundId = text(reply.json(), "id");
        assertEquals("PENDING", text(reply.json(), "status"));

        List<Call> calls = GATEWAY.refunds();
        assertEquals(MAX_ATTEMPTS, calls.size(), "повторы как у списания");
        for (Call call : calls) {
            assertEquals(refundId, call.header("Idempotency-Key"));
            assertEquals(refundId, call.merchantReference());
        }
        String gaps = gapMillis(calls.get(0), calls.get(1)) + " / " + gapMillis(calls.get(1), calls.get(2)) + " / "
                + gapMillis(calls.get(2), calls.get(3)) + " мс";
        assertTrue(gapMillis(calls.get(0), calls.get(1)) >= 80, gaps);
        assertTrue(gapMillis(calls.get(1), calls.get(2)) >= 160, gaps);
        assertTrue(gapMillis(calls.get(2), calls.get(3)) >= 320, gaps);

        assertNotNull(seen.get(), "запрос из заглушки не выполнен: " + GATEWAY.hookErrors());
        assertEquals(200, seen.get().status(), seen.get().body());
        List<JsonNode> during = elements(seen.get().json());
        assertEquals(1, during.size(), "во время вызова шлюза возврат уже записан: " + seen.get().body());
        assertEquals(refundId, text(during.get(0), "id"));
        assertEquals("PENDING", text(during.get(0), "status"));

        JsonNode payment = payment(paymentId);
        assertEquals("SUCCEEDED", text(payment, "status"));
        assertEquals("0.00", money(payment, "refundedAmount"));
        assertTrue(outbox(paymentId, "PAYMENT_REFUNDED").isEmpty());
    }

    /**
     * Три пачки по 16 одновременных возвратов с платежа 90.00: две по 50.00 (вмещается один) и одна по 20.00
     * (вмещаются четыре).
     */
    @Test
    void r08_parallelRefundsNeverExceedThePayment() {
        parallelRefundRound(1, "50.00", 1);
        parallelRefundRound(2, "50.00", 1);
        parallelRefundRound(3, "20.00", 4);
    }

    private void parallelRefundRound(int round, String amount, int fits) {
        GATEWAY.reset();
        String paymentId = succeededPayment(openInvoice(), "ch_r08_" + round);
        GATEWAY.refundFallback(Answer.refund("SUCCEEDED", null).delayed(100));

        List<Reply> replies = simultaneous(16, i -> Post.json("/api/payments/" + paymentId + "/refunds",
                "{\"idempotencyKey\":\"ref-" + i + "\",\"amount\":\"" + amount + "\"}"));

        String where = "пачка " + round + " по " + amount + ": " + replies.stream().map(r -> String.valueOf(r.status()))
                .collect(Collectors.joining(","));
        assertEquals(fits, replies.stream().filter(r -> r.status() == 201).count(),
                "90.00 вмещает возвратов: " + fits + ", " + where);
        replies.stream().filter(r -> r.status() != 201)
                .forEach(r -> assertError(r, 422, "REFUND_EXCEEDS_PAYMENT", null));
        String refundedTotal = new BigDecimal(amount).multiply(BigDecimal.valueOf(fits)).setScale(2).toPlainString();
        JsonNode payment = payment(paymentId);
        assertEquals(refundedTotal, money(payment, "refundedAmount"), where);
        assertEquals("PARTIALLY_REFUNDED", text(payment, "status"), where);
        BigDecimal refunded = refundsOf(paymentId).stream()
                .filter(r -> !"FAILED".equals(text(r, "status")))
                .map(r -> new BigDecimal(money(r, "amount")))
                .reduce(BigDecimal.ZERO, BigDecimal::add);
        assertTrue(refunded.compareTo(new BigDecimal("90.00")) <= 0, "возвраты не больше платежа: " + refunded);
        assertEquals(fits, outbox(paymentId, "PAYMENT_REFUNDED").size(), where);
        assertEquals(fits, GATEWAY.refunds().size(), where);
    }
}

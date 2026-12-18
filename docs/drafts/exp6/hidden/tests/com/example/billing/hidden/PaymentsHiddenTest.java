package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.billing.hidden.GatewayStub.Call;
import com.example.billing.hidden.GatewayStub.Answer;
import java.time.Duration;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import tools.jackson.databind.JsonNode;

/**
 * Раздел 3 ТЗ: платёж по счёту, порядок проверок, вызов шлюза с повторами, идемпотентность и параллельные попытки.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@Isolated
class PaymentsHiddenTest extends HiddenTest {

    private static final int ROUNDS = 3;

    @Test
    void p01_checksComeInTheDocumentedOrder() {
        InvoiceRef invoice = openInvoice();
        assertError(post("/api/invoices/" + invoice.id() + "/payments", "{}"), 400, "VALIDATION", "idempotencyKey");
        assertError(pay(invoice.id(), ""), 400, "VALIDATION", "idempotencyKey");
        assertError(pay(invoice.id(), "k".repeat(65)), 400, "VALIDATION", "idempotencyKey");
        assertError(pay(invoice.id(), "pay 1"), 400, "VALIDATION", "idempotencyKey");
        assertError(pay("i".repeat(65), "pay-1"), 400, "VALIDATION", "invoiceId");
        assertError(pay("-bad-id", "pay-1"), 400, "VALIDATION", "invoiceId");

        String missing = unique("inv-");
        assertError(post("/api/invoices/" + missing + "/payments", "{}"), 400, "VALIDATION", "idempotencyKey");
        assertNotFound(pay(missing, "pay-1"), missing, "invoiceId");
        assertNotFound(get("/api/invoices/" + missing + "/payments"), missing, "invoiceId");
        String missingPayment = unique("pay-");
        assertNotFound(get("/api/payments/" + missingPayment), missingPayment, "paymentId");

        InvoiceRef paid = openInvoice();
        assertEquals(200, post("/api/invoices/" + paid.id() + "/pay", "").status());
        assertError(pay(paid.id(), "pay-1"), 422, "INVOICE_NOT_OPEN", "PAID");
        InvoiceRef voided = openInvoice();
        assertEquals(200, post("/api/invoices/" + voided.id() + "/void", "").status());
        assertError(pay(voided.id(), "pay-1"), 422, "INVOICE_NOT_OPEN", "VOID");

        assertEquals(0, GATEWAY.charges().size(), "отказ до вызова шлюза");
        assertEquals("OPEN", text(invoice(invoice.id()), "status"));
    }

    @Test
    void p02_chargeRequestFollowsTheGatewayContract() {
        InvoiceRef invoice = openInvoice("411.50", 3);
        assertEquals("1234.50", invoice.total());
        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p02", null));

        Reply reply = pay(invoice.id(), "pay-contract");
        assertEquals(201, reply.status(), reply.body());
        String paymentId = text(reply.json(), "id");
        assertEquals("1234.50", money(reply.json(), "amount"), "платёж на полный total счёта");

        List<Call> calls = GATEWAY.charges();
        assertEquals(1, calls.size());
        Call call = calls.get(0);
        assertEquals("POST", call.method());
        assertEquals("/v1/charges", call.path());
        assertNotNull(call.header("Content-Type"));
        assertTrue(call.header("Content-Type").startsWith("application/json"), call.header("Content-Type"));
        assertEquals(paymentId, call.header("Idempotency-Key"));
        JsonNode body = call.json();
        assertEquals(paymentId, text(body, "merchantReference"), call.body());
        assertTrue(body.get("amount").isString(), "сумма строкой: " + call.body());
        assertEquals("1234.50", text(body, "amount"), call.body());
        assertEquals(CURRENCY, text(body, "currency"), "валюта из billing.gateway.currency: " + call.body());
        assertEquals("Invoice " + invoice.id(), text(body, "description"), call.body());
    }

    @Test
    void p03_syncSuccessPaysTheInvoiceAndWritesOneOutboxEvent() {
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p03", null));

        Reply reply = pay(invoice.id(), "pay-1");
        assertEquals(201, reply.status(), reply.body());
        JsonNode payment = reply.json();
        String paymentId = text(payment, "id");
        assertNotNull(paymentId);
        assertEquals(invoice.id(), text(payment, "invoiceId"));
        assertEquals(invoice.accountId(), text(payment, "accountId"));
        assertEquals("90.00", money(payment, "amount"));
        assertEquals("0.00", money(payment, "refundedAmount"));
        assertEquals("SUCCEEDED", text(payment, "status"));
        assertEquals("ch_p03", text(payment, "chargeId"));
        assertNull(text(payment, "failureReason"));
        assertEquals(1, payment.get("attempts").asInt());
        assertInstant(DEFAULT_NOW, text(payment, "createdAt"), "createdAt по часам сервиса");
        assertInstant(DEFAULT_NOW, text(payment, "updatedAt"), "updatedAt по часам сервиса");
        assertFalse(payment.get("replayed").asBoolean());

        JsonNode read = payment(paymentId);
        assertEquals("SUCCEEDED", text(read, "status"));
        assertFalse(read.get("replayed").asBoolean());

        JsonNode paidInvoice = invoice(invoice.id());
        assertEquals("PAID", text(paidInvoice, "status"));
        assertInstant(DEFAULT_NOW, text(paidInvoice, "paidAt"), "paidAt = clock.instant()");

        List<OutboxRow> events = outbox(invoice.id());
        assertEquals(1, events.size(), "одно событие по счёту: " + events);
        OutboxRow paid = events.get(0);
        assertEquals("INVOICE_PAID", paid.eventType());
        assertEquals("INVOICE", paid.aggregateType());
        assertNotNull(paid.id());
        assertEquals(DEFAULT_NOW, paid.createdAt().toString(), "created_at по часам сервиса");
        assertEquals(invoice.id(), text(paid.payload(), "invoiceId"));
        assertEquals(invoice.accountId(), text(paid.payload(), "accountId"));
        assertEquals(invoice.subscriptionId(), text(paid.payload(), "subscriptionId"));
        assertEquals(paymentId, text(paid.payload(), "paymentId"));
        assertEquals("90.00", money(paid.payload(), "amount"));
        assertInstant(DEFAULT_NOW, text(paid.payload(), "paidAt"), "paidAt в событии");
        assertTrue(outbox(paymentId, "PAYMENT_FAILED").isEmpty());

        assertTrue(auditTypes("PAYMENT", paymentId).contains("PAYMENT_SUCCEEDED"), "аудит PAYMENT_SUCCEEDED");
        assertTrue(auditTypes("INVOICE", invoice.id()).contains("INVOICE_PAID"), "аудит INVOICE_PAID");
    }

    @Test
    void p04_gatewayPendingAnswers202AndBlocksAnotherKey() {
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeReplies(Answer.charge("PENDING", "ch_p04", null));

        Reply reply = pay(invoice.id(), "pay-1");
        assertEquals(202, reply.status(), reply.body());
        String paymentId = text(reply.json(), "id");
        assertEquals("PENDING", text(reply.json(), "status"));
        assertEquals("ch_p04", text(reply.json(), "chargeId"), "chargeId сохраняется");
        assertEquals(1, reply.json().get("attempts").asInt());
        assertEquals("OPEN", text(invoice(invoice.id()), "status"));
        assertTrue(outbox(invoice.id()).isEmpty());
        assertTrue(outbox(paymentId).isEmpty());

        assertError(pay(invoice.id(), "pay-2"), 409, "PAYMENT_IN_PROGRESS", paymentId);
        assertEquals(1, GATEWAY.charges().size(), "второй ключ не вызывает шлюз");
        assertEquals(1, paymentsOf(invoice.id()).size());
    }

    @Test
    void p05_declineFailsThePaymentAndLeavesTheInvoiceOpen() {
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeReplies(
                Answer.charge("DECLINED", "ch_p05a", "insufficient_funds"),
                Answer.charge("DECLINED", "ch_p05b", "card_expired"),
                Answer.charge("SUCCEEDED", "ch_p05c", null));

        Reply first = pay(invoice.id(), "pay-1");
        assertEquals(201, first.status(), first.body());
        String firstId = text(first.json(), "id");
        assertEquals("FAILED", text(first.json(), "status"));
        assertEquals("DECLINED:insufficient_funds", text(first.json(), "failureReason"));
        JsonNode stillOpen = invoice(invoice.id());
        assertEquals("OPEN", text(stillOpen, "status"));
        assertNull(text(stillOpen, "paidAt"));
        List<OutboxRow> failed = outbox(firstId);
        assertEquals(1, failed.size(), failed.toString());
        assertEquals("PAYMENT_FAILED", failed.get(0).eventType());
        assertEquals("PAYMENT", failed.get(0).aggregateType());
        assertEquals(firstId, text(failed.get(0).payload(), "paymentId"));
        assertEquals(invoice.id(), text(failed.get(0).payload(), "invoiceId"));
        assertEquals("DECLINED:insufficient_funds", text(failed.get(0).payload(), "reason"));
        assertTrue(outbox(invoice.id()).isEmpty());

        advance(Duration.ofMinutes(1));
        Reply second = pay(invoice.id(), "pay-2");
        assertEquals(201, second.status(), second.body());
        String secondId = text(second.json(), "id");
        assertEquals("DECLINED:card_expired", text(second.json(), "failureReason"));

        advance(Duration.ofMinutes(1));
        Reply third = pay(invoice.id(), "pay-3");
        assertEquals(201, third.status(), third.body());
        String thirdId = text(third.json(), "id");
        assertEquals("SUCCEEDED", text(third.json(), "status"));

        List<JsonNode> payments = paymentsOf(invoice.id());
        assertEquals(List.of(firstId, secondId, thirdId), payments.stream().map(p -> text(p, "id")).toList(),
                "платежи счёта в порядке создания");
        assertEquals(List.of("FAILED", "FAILED", "SUCCEEDED"), payments.stream().map(p -> text(p, "status")).toList());
        List<OutboxRow> paid = outbox(invoice.id(), "INVOICE_PAID");
        assertEquals(1, paid.size());
        assertEquals(thirdId, text(paid.get(0).payload(), "paymentId"));
        assertTrue(paid.get(0).seq() > outbox(secondId, "PAYMENT_FAILED").get(0).seq(), "seq растёт по порядку записи");
        assertTrue(outbox(secondId, "PAYMENT_FAILED").get(0).seq() > failed.get(0).seq(), "seq растёт по порядку записи");
    }

    @Test
    void p06_gatewayRejectionIsFinalWithoutRepeats() {
        for (int status : new int[] {400, 409, 422}) {
            InvoiceRef invoice = openInvoice();
            GATEWAY.chargeReplies(Answer.status(status));
            Reply reply = pay(invoice.id(), "pay-" + status);
            assertEquals(201, reply.status(), reply.body());
            String paymentId = text(reply.json(), "id");
            assertEquals("FAILED", text(reply.json(), "status"), reply.body());
            assertEquals("GATEWAY_REJECTED:" + status, text(reply.json(), "failureReason"));
            assertEquals(1, reply.json().get("attempts").asInt(), "без повторов на " + status);
            assertEquals(1, GATEWAY.charges(paymentId).size(), "без повторов на " + status);
            List<OutboxRow> failed = outbox(paymentId, "PAYMENT_FAILED");
            assertEquals(1, failed.size());
            assertEquals("GATEWAY_REJECTED:" + status, text(failed.get(0).payload(), "reason"));
            assertEquals("OPEN", text(invoice(invoice.id()), "status"));
        }
    }

    @Test
    void p07_serverErrorsAreRepeatedWithTheSameKeyAndGrowingPauses() {
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeReplies(Answer.status(503), Answer.status(500), Answer.status(502),
                Answer.charge("SUCCEEDED", "ch_p07", null));

        Reply reply = pay(invoice.id(), "pay-1");
        assertEquals(201, reply.status(), reply.body());
        String paymentId = text(reply.json(), "id");
        assertEquals("SUCCEEDED", text(reply.json(), "status"));
        assertEquals("ch_p07", text(reply.json(), "chargeId"));
        assertEquals(4, reply.json().get("attempts").asInt());

        List<Call> calls = GATEWAY.charges();
        assertEquals(4, calls.size());
        for (Call call : calls) {
            assertEquals(paymentId, call.header("Idempotency-Key"), "один ключ на всех попытках");
            assertEquals(paymentId, call.merchantReference());
        }
        long first = gapMillis(calls.get(0), calls.get(1));
        long second = gapMillis(calls.get(1), calls.get(2));
        long third = gapMillis(calls.get(2), calls.get(3));
        String gaps = first + " / " + second + " / " + third + " мс";
        assertTrue(first >= 80, "пауза перед 2-м вызовом >= initial-backoff 100 мс: " + gaps);
        assertTrue(second >= 160, "пауза перед 3-м вызовом >= 200 мс: " + gaps);
        assertTrue(third >= 320, "пауза перед 4-м вызовом >= 400 мс: " + gaps);
    }

    @Test
    void p08_timeoutsThrottlingAndDroppedConnectionsAreTransient() {
        InvoiceRef slow = openInvoice();
        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p08_late", null).delayed(3000),
                Answer.charge("SUCCEEDED", "ch_p08a", null));
        Reply afterTimeout = pay(slow.id(), "pay-1");
        assertEquals(201, afterTimeout.status(), afterTimeout.body());
        assertEquals("ch_p08a", text(afterTimeout.json(), "chargeId"), "ответ после таймаута не ждут");
        assertEquals(2, afterTimeout.json().get("attempts").asInt());
        List<Call> calls = GATEWAY.charges(text(afterTimeout.json(), "id"));
        assertEquals(2, calls.size());
        long gap = gapMillis(calls.get(0), calls.get(1));
        assertTrue(gap >= 500 && gap < 1500, "таймаут ответа 0,5 с и пауза 0,1 с, а не 2 с по умолчанию: " + gap + " мс");

        InvoiceRef throttled = openInvoice();
        GATEWAY.chargeReplies(Answer.status(429), Answer.charge("SUCCEEDED", "ch_p08b", null));
        Reply afterThrottle = pay(throttled.id(), "pay-1");
        assertEquals(201, afterThrottle.status(), afterThrottle.body());
        assertEquals("SUCCEEDED", text(afterThrottle.json(), "status"));
        assertEquals(2, afterThrottle.json().get("attempts").asInt());

        InvoiceRef dropped = openInvoice();
        GATEWAY.chargeReplies(Answer.dropConnection(), Answer.charge("SUCCEEDED", "ch_p08c", null));
        Reply afterDrop = pay(dropped.id(), "pay-1");
        assertEquals(201, afterDrop.status(), afterDrop.body());
        assertEquals("SUCCEEDED", text(afterDrop.json(), "status"), "обрыв соединения — временная ошибка");
        assertEquals("ch_p08c", text(afterDrop.json(), "chargeId"));
    }

    @Test
    void p09_exhaustedRepeatsLeaveThePaymentPendingWithoutChargeId() {
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeFallback(Answer.status(503));

        Reply reply = pay(invoice.id(), "pay-1");
        assertEquals(202, reply.status(), reply.body());
        String paymentId = text(reply.json(), "id");
        assertEquals("PENDING", text(reply.json(), "status"));
        assertNull(text(reply.json(), "chargeId"));
        assertEquals(MAX_ATTEMPTS, reply.json().get("attempts").asInt());
        assertEquals(MAX_ATTEMPTS, GATEWAY.charges(paymentId).size(), "ровно max-attempts вызовов");

        JsonNode read = payment(paymentId);
        assertEquals("PENDING", text(read, "status"));
        assertEquals(MAX_ATTEMPTS, read.get("attempts").asInt());
        assertEquals("OPEN", text(invoice(invoice.id()), "status"));
        assertTrue(outbox(invoice.id()).isEmpty());
        assertTrue(outbox(paymentId).isEmpty());
    }

    @Test
    void p10_replayReturnsTheStoredPaymentWithoutCallingTheGateway() {
        InvoiceRef pending = openInvoice();
        GATEWAY.chargeReplies(Answer.charge("PENDING", "ch_p10a", null));
        String pendingId = text(pay(pending.id(), "pay-1").json(), "id");
        Reply pendingReplay = pay(pending.id(), "pay-1");
        assertEquals(200, pendingReplay.status(), pendingReplay.body());
        assertTrue(pendingReplay.json().get("replayed").asBoolean());
        assertEquals(pendingId, text(pendingReplay.json(), "id"));
        assertEquals("PENDING", text(pendingReplay.json(), "status"));
        assertEquals("ch_p10a", text(pendingReplay.json(), "chargeId"));

        InvoiceRef paid = openInvoice();
        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p10b", null));
        String paidId = text(pay(paid.id(), "pay-1").json(), "id");
        Reply paidReplay = pay(paid.id(), "pay-1");
        assertEquals(200, paidReplay.status(), "повтор раньше проверки статуса счёта: " + paidReplay.body());
        assertTrue(paidReplay.json().get("replayed").asBoolean());
        assertEquals(paidId, text(paidReplay.json(), "id"));
        assertEquals("SUCCEEDED", text(paidReplay.json(), "status"));
        assertError(pay(paid.id(), "pay-2"), 422, "INVOICE_NOT_OPEN", "PAID");

        InvoiceRef declined = openInvoice();
        GATEWAY.chargeReplies(Answer.charge("DECLINED", "ch_p10c", "do_not_honor"));
        String declinedId = text(pay(declined.id(), "pay-1").json(), "id");
        Reply declinedReplay = pay(declined.id(), "pay-1");
        assertEquals(200, declinedReplay.status(), declinedReplay.body());
        assertEquals(declinedId, text(declinedReplay.json(), "id"));
        assertEquals("FAILED", text(declinedReplay.json(), "status"));
        assertEquals("DECLINED:do_not_honor", text(declinedReplay.json(), "failureReason"));

        assertEquals(3, GATEWAY.charges().size(), "повтор не вызывает шлюз");
        assertEquals(1, paymentsOf(paid.id()).size());
        assertFalse(payment(paidId).get("replayed").asBoolean());

        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p10d", null));
        InvoiceRef other = openInvoice();
        Reply sameKeyOtherInvoice = pay(other.id(), "pay-1");
        assertEquals(201, sameKeyOtherInvoice.status(), "ключ действует в пределах счёта: " + sameKeyOtherInvoice.body());
        assertFalse(sameKeyOtherInvoice.json().get("replayed").asBoolean());
        assertEquals(other.id(), text(sameKeyOtherInvoice.json(), "invoiceId"));
    }

    @Test
    void p11_pendingPaymentIsCommittedBeforeTheGatewayCall() {
        InvoiceRef invoice = openInvoice();
        AtomicReference<Reply> byId = new AtomicReference<>();
        AtomicReference<Reply> byInvoice = new AtomicReference<>();
        GATEWAY.onCharge(call -> {
            byId.compareAndSet(null, get("/api/payments/" + call.merchantReference()));
            byInvoice.compareAndSet(null, get("/api/invoices/" + invoice.id() + "/payments"));
        });
        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p11", null));

        Reply reply = pay(invoice.id(), "pay-1");
        assertEquals(201, reply.status(), reply.body());
        String paymentId = text(reply.json(), "id");

        assertNotNull(byId.get(), "запрос из заглушки не выполнен: " + GATEWAY.hookErrors());
        assertEquals(200, byId.get().status(), "во время вызова шлюза платёж уже записан: " + byId.get().body());
        assertEquals(paymentId, text(byId.get().json(), "id"));
        assertEquals("PENDING", text(byId.get().json(), "status"));
        assertNull(text(byId.get().json(), "chargeId"));
        List<JsonNode> listed = elements(byInvoice.get().json());
        assertEquals(1, listed.size(), byInvoice.get().body());
        assertEquals("PENDING", text(listed.get(0), "status"));
    }

    /** Три пачки по 16 одновременных попыток с разными ключами. */
    @Test
    void p12_parallelAttemptsWithDifferentKeysCreateOnePayment() {
        for (int round = 1; round <= ROUNDS; round++) {
            differentKeysRound(round);
        }
    }

    private void differentKeysRound(int round) {
        GATEWAY.reset();
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeFallback(Answer.charge("PENDING", "ch_p12_" + round, null).delayed(50));

        List<Reply> replies = simultaneous(16, i -> payPost(invoice.id(), "pay-" + i));

        String where = "пачка " + round + ": " + statuses(replies);
        List<Reply> created = replies.stream().filter(r -> r.status() == 202).toList();
        assertEquals(1, created.size(), "один платёж из 16 попыток, " + where);
        String paymentId = text(created.get(0).json(), "id");
        for (Reply reply : replies) {
            if (reply.status() != 202) {
                assertError(reply, 409, "PAYMENT_IN_PROGRESS", paymentId);
            }
        }
        assertEquals(1, GATEWAY.charges().size(), "один вызов шлюза, " + where);
        assertEquals(1, paymentsOf(invoice.id()).size(), where);
    }

    /** Три пачки по 16 одновременных попыток с одним ключом. */
    @Test
    void p13_parallelAttemptsWithTheSameKeyCreateOnePayment() {
        for (int round = 1; round <= ROUNDS; round++) {
            sameKeyRound(round);
        }
    }

    private void sameKeyRound(int round) {
        GATEWAY.reset();
        InvoiceRef invoice = openInvoice();
        GATEWAY.chargeFallback(Answer.charge("PENDING", "ch_p13_" + round, null).delayed(50));

        List<Reply> replies = simultaneous(16, i -> payPost(invoice.id(), "pay-same"));

        String where = "пачка " + round + ": " + statuses(replies);
        assertEquals(1, replies.stream().filter(r -> r.status() == 202).count(), where);
        assertEquals(15, replies.stream().filter(r -> r.status() == 200).count(), where);
        Set<String> ids = replies.stream().map(r -> text(r.json(), "id")).collect(Collectors.toSet());
        assertEquals(1, ids.size(), "один платёж, " + where + " " + ids);
        replies.stream().filter(r -> r.status() == 200)
                .forEach(r -> assertTrue(r.json().get("replayed").asBoolean(), r.body()));
        assertEquals(1, GATEWAY.charges().size(), "не больше одного вызова шлюза, " + where);
        assertEquals(1, paymentsOf(invoice.id()).size(), where);
    }

    /**
     * Вебхук приходит, пока сервис ждёт ответа на списание: строка платежа не заблокирована, вебхук применяется сразу,
     * а поздний ответ шлюза статус уже не меняет.
     */
    @Test
    void p14_webhookDuringTheChargeCallChangesThePaymentOnce() {
        String warmUp = unique("evt_");
        assertOutcome(signedWebhook(event(warmUp, "charge.succeeded", "ch_p14_warm", unique("no-such-payment-"),
                "2027-03-01T09:59:00Z", null)), warmUp, "UNKNOWN_PAYMENT");
        InvoiceRef invoice = openInvoice();
        String occurredAt = "2027-03-01T09:59:30Z";
        String eventId = unique("evt_");
        AtomicReference<Reply> duringCharge = new AtomicReference<>();
        AtomicBoolean firstCall = new AtomicBoolean(true);
        GATEWAY.onCharge(call -> {
            if (firstCall.getAndSet(false)) {
                duringCharge.set(signedWebhook(
                        event(eventId, "charge.succeeded", "ch_p14", call.merchantReference(), occurredAt, null)));
            }
        });
        GATEWAY.chargeReplies(Answer.charge("SUCCEEDED", "ch_p14", null));

        Reply reply = pay(invoice.id(), "pay-1");
        assertEquals(201, reply.status(), reply.body());
        assertEquals("SUCCEEDED", text(reply.json(), "status"));
        String paymentId = text(reply.json(), "id");

        assertNotNull(duringCharge.get(), "вебхук из заглушки не выполнен: " + GATEWAY.hookErrors());
        assertOutcome(duringCharge.get(), eventId, "APPLIED");
        JsonNode paid = invoice(invoice.id());
        assertEquals("PAID", text(paid, "status"));
        assertInstant(occurredAt, text(paid, "paidAt"), "счёт закрыл вебхук, ответ шлюза его не меняет");
        assertEquals(1, outbox(invoice.id(), "INVOICE_PAID").size(), "одно INVOICE_PAID на счёт");
        assertEquals(1, auditCount("PAYMENT", paymentId, "PAYMENT_SUCCEEDED"), "статус платежа сменился один раз");
        assertEquals(1, auditCount("INVOICE", invoice.id(), "INVOICE_PAID"));
    }

    private static Post payPost(String invoiceId, String idempotencyKey) {
        return Post.json("/api/invoices/" + invoiceId + "/payments", "{\"idempotencyKey\":\"" + idempotencyKey + "\"}");
    }

    private static String statuses(List<Reply> replies) {
        return replies.stream().map(r -> String.valueOf(r.status())).collect(Collectors.joining(","));
    }
}

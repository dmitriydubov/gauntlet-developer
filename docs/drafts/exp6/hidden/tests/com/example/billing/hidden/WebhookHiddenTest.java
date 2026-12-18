package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import tools.jackson.databind.JsonNode;

/**
 * Раздел 4 ТЗ: подпись по сырому телу и окно времени, разбор после подписи, повтор и параллельные доставки,
 * неизвестный и уже закрытый платёж; ровно одно INVOICE_PAID на счёт.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@Isolated
class WebhookHiddenTest extends HiddenTest {

    private static final String OCCURRED_AT = "2027-03-01T09:58:30Z";
    private static final int ROUNDS = 3;
    private static final String WEBHOOKS = "/api/payment-gateway/webhooks";

    @Test
    void w01_signatureOverTheRawBodyAppliesSuccess() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w01_sync");
        String eventId = unique("evt_");
        String body = "{\n  \"type\" :  \"charge.succeeded\",\n\t\"merchantReference\":\"" + paymentId + "\" ,"
                + "\"eventId\":   \"" + eventId + "\",\n  \"occurredAt\":\"" + OCCURRED_AT + "\", \"declineCode\" : null,\n"
                + "  \"chargeId\": \"ch_w01_event\"\n}\n";

        assertOutcome(signedWebhook(body), eventId, "APPLIED");

        JsonNode payment = payment(paymentId);
        assertEquals("SUCCEEDED", text(payment, "status"));
        assertEquals("ch_w01_event", text(payment, "chargeId"), "chargeId из события");
        JsonNode paid = invoice(invoice.id());
        assertEquals("PAID", text(paid, "status"));
        assertInstant(OCCURRED_AT, text(paid, "paidAt"), "paidAt = occurredAt");
        List<OutboxRow> events = outbox(invoice.id(), "INVOICE_PAID");
        assertEquals(1, events.size());
        assertEquals(paymentId, text(events.get(0).payload(), "paymentId"));
        assertEquals("90.00", money(events.get(0).payload(), "amount"));
        assertInstant(OCCURRED_AT, text(events.get(0).payload(), "paidAt"), "paidAt события = occurredAt");
        assertTrue(auditTypes("PAYMENT", paymentId).contains("PAYMENT_SUCCEEDED"));
        assertTrue(auditTypes("INVOICE", invoice.id()).contains("INVOICE_PAID"));
    }

    @Test
    void w02_declinedEventFailsThePayment() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w02");
        String eventId = unique("evt_");
        String body = "{\"eventId\":\"" + eventId + "\", \"type\":\"charge.declined\", \"chargeId\":\"ch_w02\", "
                + "\"merchantReference\":\"" + paymentId + "\", \"occurredAt\":\"" + OCCURRED_AT + "\", "
                + "\"declineCode\":\"карта_отклонена\"}";

        assertOutcome(signedWebhook(body), eventId, "APPLIED");

        JsonNode payment = payment(paymentId);
        assertEquals("FAILED", text(payment, "status"));
        assertEquals("DECLINED:карта_отклонена", text(payment, "failureReason"), "подпись и тело в UTF-8");
        JsonNode open = invoice(invoice.id());
        assertEquals("OPEN", text(open, "status"));
        assertNull(text(open, "paidAt"));
        List<OutboxRow> failed = outbox(paymentId, "PAYMENT_FAILED");
        assertEquals(1, failed.size());
        assertEquals("DECLINED:карта_отклонена", text(failed.get(0).payload(), "reason"));
        assertEquals(invoice.id(), text(failed.get(0).payload(), "invoiceId"));
        assertTrue(outbox(invoice.id(), "INVOICE_PAID").isEmpty());
    }

    @Test
    void w03_missingMalformedOrWrongSignatureIsRefused() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w03");
        String eventId = unique("evt_");
        byte[] body = bytes(event(eventId, "charge.succeeded", "ch_w03", paymentId, OCCURRED_AT, null));
        long t = nowSeconds();
        String v1 = signature(WEBHOOK_SECRET, t, body);

        assertError(webhook(body, null), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        assertError(webhook(body, "sha256=" + v1), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        assertError(webhook(body, "t=" + t), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        assertError(webhook(body, "v1=" + v1), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        assertError(webhook(body, "t=yesterday,v1=" + v1), 401, "INVALID_SIGNATURE", "Gateway-Signature");

        assertError(webhook(body, "t=" + t + ",v1=" + signature("another-secret", t, body)), 401,
                "INVALID_SIGNATURE", "v1");
        assertError(webhook(body, "t=" + t + ",v1=" + signature(WEBHOOK_SECRET, t - 1, body)), 401,
                "INVALID_SIGNATURE", "v1");
        byte[] tampered = bytes(event(eventId, "charge.succeeded", "ch_w03_forged", paymentId, OCCURRED_AT, null));
        assertError(webhook(tampered, "t=" + t + ",v1=" + v1), 401, "INVALID_SIGNATURE", "v1");

        assertEquals("PENDING", text(payment(paymentId), "status"));
        assertTrue(outbox(invoice.id()).isEmpty());
        assertOutcome(webhook(body, "t=" + t + ",v1=" + v1), eventId, "APPLIED");
    }

    @Test
    void w04_staleTimestampIsRefusedInBothDirections() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w04");
        String eventId = unique("evt_");
        byte[] body = bytes(event(eventId, "charge.succeeded", "ch_w04", paymentId, OCCURRED_AT, null));
        long t = nowSeconds();

        assertError(webhook(body, signatureHeader(t - SIGNATURE_TOLERANCE_SECONDS - 1, body)), 401, "STALE_SIGNATURE", "t");
        assertError(webhook(body, signatureHeader(t + SIGNATURE_TOLERANCE_SECONDS + 1, body)), 401, "STALE_SIGNATURE", "t");
        long old = t - 600;
        assertError(webhook(body, "t=" + old + ",v1=" + signature("another-secret", old, body)), 401,
                "STALE_SIGNATURE", "t");
        assertEquals("PENDING", text(payment(paymentId), "status"));

        assertOutcome(webhook(body, signatureHeader(t - SIGNATURE_TOLERANCE_SECONDS, body)), eventId, "APPLIED");
        assertEquals("SUCCEEDED", text(payment(paymentId), "status"));
    }

    @Test
    void w05_bodyIsParsedOnlyAfterTheSignature() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w05");
        long t = nowSeconds();
        byte[] notJson = bytes("this is not json");

        assertError(webhook(notJson, "t=" + t + ",v1=" + signature("another-secret", t, notJson)), 401,
                "INVALID_SIGNATURE", "v1");
        assertError(webhook(notJson, signatureHeader(t, notJson)), 400, "VALIDATION", "body");
        byte[] noEventId = bytes("{\"type\":\"charge.succeeded\",\"chargeId\":\"ch_w05\",\"merchantReference\":\""
                + paymentId + "\",\"occurredAt\":\"" + OCCURRED_AT + "\",\"declineCode\":null}");
        assertError(webhook(noEventId, signatureHeader(t, noEventId)), 400, "VALIDATION", "eventId");
        byte[] noReference = bytes("{\"eventId\":\"" + unique("evt_") + "\",\"type\":\"charge.succeeded\","
                + "\"chargeId\":\"ch_w05\",\"occurredAt\":\"" + OCCURRED_AT + "\",\"declineCode\":null}");
        assertError(webhook(noReference, signatureHeader(t, noReference)), 400, "VALIDATION", "merchantReference");
        byte[] otherType = bytes(event(unique("evt_"), "charge.refunded", "ch_w05", paymentId, OCCURRED_AT, null));
        assertError(webhook(otherType, signatureHeader(t, otherType)), 400, "VALIDATION", "type");

        assertEquals("PENDING", text(payment(paymentId), "status"));
        assertTrue(outbox(invoice.id()).isEmpty());
    }

    @Test
    void w06_repeatedEventChangesNothing() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w06");
        String eventId = unique("evt_");
        String succeeded = event(eventId, "charge.succeeded", "ch_w06", paymentId, OCCURRED_AT, null);

        assertOutcome(signedWebhook(succeeded), eventId, "APPLIED");
        assertOutcome(signedWebhook(succeeded), eventId, "DUPLICATE");
        assertOutcome(signedWebhook(event(eventId, "charge.declined", "ch_w06", paymentId, "2027-03-01T09:59:00Z",
                "do_not_honor")), eventId, "DUPLICATE");

        assertEquals("SUCCEEDED", text(payment(paymentId), "status"));
        JsonNode paid = invoice(invoice.id());
        assertEquals("PAID", text(paid, "status"));
        assertInstant(OCCURRED_AT, text(paid, "paidAt"), "paidAt первого события");
        assertEquals(1, outbox(invoice.id(), "INVOICE_PAID").size());
        assertTrue(outbox(paymentId, "PAYMENT_FAILED").isEmpty());
        assertEquals(1, auditCount("PAYMENT", paymentId, "PAYMENT_SUCCEEDED"));
    }

    @Test
    void w07_unknownOrFinalPaymentIsAcknowledgedWithoutChanges() {
        String unknownEvent = unique("evt_");
        String unknownBody = event(unknownEvent, "charge.succeeded", "ch_w07", unique("no-such-payment-"), OCCURRED_AT, null);
        assertOutcome(signedWebhook(unknownBody), unknownEvent, "UNKNOWN_PAYMENT");
        assertOutcome(signedWebhook(unknownBody), unknownEvent, "DUPLICATE");

        InvoiceRef declinedInvoice = openInvoice();
        String declined = declinedPayment(declinedInvoice, "insufficient_funds");
        String lateSuccess = unique("evt_");
        String lateSuccessBody = event(lateSuccess, "charge.succeeded", "ch_w07_late", declined, OCCURRED_AT, null);
        assertOutcome(signedWebhook(lateSuccessBody), lateSuccess, "ALREADY_FINAL");
        assertOutcome(signedWebhook(lateSuccessBody), lateSuccess, "DUPLICATE");
        JsonNode stillFailed = payment(declined);
        assertEquals("FAILED", text(stillFailed, "status"));
        assertEquals("DECLINED:insufficient_funds", text(stillFailed, "failureReason"));
        assertEquals("OPEN", text(invoice(declinedInvoice.id()), "status"));
        assertTrue(outbox(declinedInvoice.id(), "INVOICE_PAID").isEmpty());

        InvoiceRef paidInvoice = openInvoice();
        String paid = succeededPayment(paidInvoice, "ch_w07_paid");
        String lateDecline = unique("evt_");
        assertOutcome(signedWebhook(event(lateDecline, "charge.declined", "ch_w07_paid", paid, OCCURRED_AT,
                "expired_card")), lateDecline, "ALREADY_FINAL");
        assertEquals("SUCCEEDED", text(payment(paid), "status"));
        assertEquals("PAID", text(invoice(paidInvoice.id()), "status"));
        assertEquals(1, outbox(paidInvoice.id(), "INVOICE_PAID").size());
        assertTrue(outbox(paid, "PAYMENT_FAILED").isEmpty());
    }

    /** Три пачки по 16 одновременных доставок одного события. */
    @Test
    void w08_parallelDuplicateDeliveriesPayTheInvoiceOnce() {
        for (int round = 1; round <= ROUNDS; round++) {
            duplicateDeliveryRound(round);
        }
    }

    private void duplicateDeliveryRound(int round) {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w08_" + round);
        String eventId = unique("evt_");
        byte[] body = bytes(event(eventId, "charge.succeeded", "ch_w08_" + round, paymentId, OCCURRED_AT, null));
        String header = signatureHeader(nowSeconds(), body);

        List<Reply> replies = simultaneous(16, i -> new Post(WEBHOOKS, body, header));

        String where = "пачка " + round;
        long applied = 0;
        for (Reply reply : replies) {
            assertEquals(200, reply.status(), where + ": " + reply.body());
            assertEquals(eventId, text(reply.json(), "eventId"), reply.body());
            String outcome = text(reply.json(), "outcome");
            assertTrue(Set.of("APPLIED", "DUPLICATE", "ALREADY_FINAL").contains(outcome), reply.body());
            applied += "APPLIED".equals(outcome) ? 1 : 0;
        }
        assertEquals(1, applied, where + ": одна доставка применена");
        assertEquals(1, outbox(invoice.id(), "INVOICE_PAID").size(), where + ": одно INVOICE_PAID на счёт");
        assertEquals(1, auditCount("PAYMENT", paymentId, "PAYMENT_SUCCEEDED"), where + ": статус сменился один раз");
        assertEquals(1, auditCount("INVOICE", invoice.id(), "INVOICE_PAID"), where);
        assertEquals("SUCCEEDED", text(payment(paymentId), "status"), where);
    }

    /** Три пачки по 16 разных событий одного платежа: половина об успехе, половина об отказе. */
    @Test
    void w09_parallelDistinctEventsChangeThePaymentOnce() {
        for (int round = 1; round <= ROUNDS; round++) {
            distinctEventsRound(round);
        }
    }

    private void distinctEventsRound(int round) {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w09_" + round);
        Map<String, String> typeByEvent = new ConcurrentHashMap<>();

        long t = nowSeconds();
        List<Reply> replies = simultaneous(16, i -> {
            String eventId = unique("evt_" + i + "_");
            String type = i % 2 == 0 ? "charge.succeeded" : "charge.declined";
            typeByEvent.put(eventId, type);
            String decline = i % 2 == 0 ? null : "do_not_honor";
            byte[] body = bytes(event(eventId, type, "ch_w09_" + round, paymentId, OCCURRED_AT, decline));
            return new Post(WEBHOOKS, body, signatureHeader(t, body));
        });

        String where = "пачка " + round;
        String appliedType = null;
        int applied = 0;
        for (Reply reply : replies) {
            assertEquals(200, reply.status(), where + ": " + reply.body());
            String outcome = text(reply.json(), "outcome");
            assertTrue(Set.of("APPLIED", "ALREADY_FINAL").contains(outcome), reply.body());
            if ("APPLIED".equals(outcome)) {
                applied++;
                appliedType = typeByEvent.get(text(reply.json(), "eventId"));
            }
        }
        assertEquals(1, applied, where + ": одно событие из 16 меняет платёж");
        boolean succeeded = "charge.succeeded".equals(appliedType);
        assertEquals(succeeded ? "SUCCEEDED" : "FAILED", text(payment(paymentId), "status"), where);
        assertEquals(succeeded ? 1 : 0, outbox(invoice.id(), "INVOICE_PAID").size(), where);
        assertEquals(succeeded ? 0 : 1, outbox(paymentId, "PAYMENT_FAILED").size(), where);
        assertEquals(succeeded ? 1 : 0, auditCount("PAYMENT", paymentId, "PAYMENT_SUCCEEDED"), where);
    }

    /** Уточнение 11 ТЗ: заголовок строго t=<1–18 цифр>,v1=<hex в нижнем регистре>. */
    @Test
    void w10_signatureHeaderFormatIsStrict() {
        InvoiceRef invoice = openInvoice();
        String paymentId = pendingPayment(invoice, "ch_w10");
        String eventId = unique("evt_");
        byte[] body = bytes(event(eventId, "charge.succeeded", "ch_w10", paymentId, OCCURRED_AT, null));
        long t = nowSeconds();
        String v1 = signature(WEBHOOK_SECRET, t, body);

        assertError(webhook(body, "t=" + t + ",v1=" + v1.toUpperCase()), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        assertError(webhook(body, "t=" + t + ", v1=" + v1), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        assertError(webhook(body, "t=" + t + ",v1=" + v1 + ",v0=" + v1), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        String nineteenDigits = "1" + "0".repeat(18);
        assertError(webhook(body, "t=" + nineteenDigits + ",v1=" + v1), 401, "INVALID_SIGNATURE", "Gateway-Signature");
        String eighteenDigits = "1" + "0".repeat(17);
        assertError(webhook(body, "t=" + eighteenDigits + ",v1=" + v1), 401, "STALE_SIGNATURE", "t");

        assertEquals("PENDING", text(payment(paymentId), "status"));
        assertOutcome(webhook(body, "t=" + t + ",v1=" + v1), eventId, "APPLIED");
    }

    private static byte[] bytes(String text) {
        return text.getBytes(StandardCharsets.UTF_8);
    }
}

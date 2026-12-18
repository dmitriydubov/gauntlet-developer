package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

/**
 * Раздел 8 ТЗ: прежние POST /api/invoices/{id}/pay и /void запрещены, пока у счёта есть платёж PENDING.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@Isolated
class LegacyHiddenTest extends HiddenTest {

    @Test
    void l01_payAndVoidAreRefusedWhileAPaymentIsPending() {
        InvoiceRef answered = openInvoice();
        String pending = pendingPayment(answered, "ch_l01");
        assertError(post("/api/invoices/" + answered.id() + "/pay", ""), 409, "PAYMENT_IN_PROGRESS", pending);
        assertError(post("/api/invoices/" + answered.id() + "/void", ""), 409, "PAYMENT_IN_PROGRESS", pending);
        assertEquals("OPEN", text(invoice(answered.id()), "status"));

        InvoiceRef unanswered = openInvoice();
        String unknownOutcome = unansweredPayment(unanswered);
        assertError(post("/api/invoices/" + unanswered.id() + "/pay", ""), 409, "PAYMENT_IN_PROGRESS", unknownOutcome);
        assertError(post("/api/invoices/" + unanswered.id() + "/void", ""), 409, "PAYMENT_IN_PROGRESS", unknownOutcome);
        assertEquals("OPEN", text(invoice(unanswered.id()), "status"));
        assertEquals("PENDING", text(payment(unknownOutcome), "status"));
        assertEquals("PENDING", text(payment(pending), "status"));
    }

    @Test
    void l02_payAndVoidWorkOnceThePaymentIsFinal() {
        InvoiceRef declined = openInvoice();
        declinedPayment(declined, "insufficient_funds");
        Reply paid = post("/api/invoices/" + declined.id() + "/pay", "");
        assertEquals(200, paid.status(), paid.body());
        assertEquals("PAID", text(paid.json(), "status"));

        InvoiceRef rejected = openInvoice();
        GATEWAY.chargeReplies(GatewayStub.Answer.status(422));
        assertEquals(201, pay(rejected.id(), "pay-1").status());
        Reply voided = post("/api/invoices/" + rejected.id() + "/void", "");
        assertEquals(200, voided.status(), voided.body());
        assertEquals("VOID", text(voided.json(), "status"));
    }
}

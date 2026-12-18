"""Seeds one typical mistake into the reference working tree: python3 seed_mistake.py <ref dir> <mistake>."""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
MAIN = ROOT / "src/main/java/com/example/billing"


def edit(path, old, new, count=1):
    file = ROOT / path if not str(path).startswith("/") else Path(path)
    text = file.read_text(encoding="utf-8")
    assert text.count(old) == count, f"{file}: expected {count} of {old!r}, found {text.count(old)}"
    file.write_text(text.replace(old, new), encoding="utf-8")


def m1_gateway_inside_transaction():
    p = MAIN / "application/PaymentService.java"
    edit(p, "import java.util.List;\n", "import java.util.List;\nimport org.springframework.transaction.annotation.Transactional;\n")
    edit(p, "    public PaymentOutcome pay(", "    @Transactional\n    public PaymentOutcome pay(")


def m2_signature_over_reserialized_json():
    p = MAIN / "adapter/web/GatewayWebhookController.java"
    edit(p, """        byte[] raw = body == null ? EMPTY : body;
        verifier.verify(signature, raw);
        GatewayEvent event = parse(raw);""", """        byte[] raw = json.writeValueAsBytes(readTree(body == null ? EMPTY : body));
        verifier.verify(signature, raw);
        GatewayEvent event = parse(raw);""")


def m3_no_timestamp_tolerance():
    p = MAIN / "application/WebhookSignatureVerifier.java"
    edit(p, """        if (skew.compareTo(tolerance) > 0) {
            throw BillingException.unauthorized("STALE_SIGNATURE", "t");
        }""", "")


def m4_retry_on_gateway_4xx():
    p = MAIN / "adapter/gateway/HttpPaymentGateway.java"
    edit(p, "        return new GatewayResponse.Rejected<>(status);",
         "        return new GatewayResponse.Unavailable<>(\"status \" + status);")


def m5_no_backoff():
    p = MAIN / "application/GatewayRetry.java"
    edit(p, "|| !sleeper.pause(RetryBackoff.pauseAfter(calls, initialBackoff))) {",
         "|| !sleeper.pause(java.time.Duration.ZERO)) {")


def m6_second_invoice_paid_on_parallel_webhooks():
    edit("src/main/resources/db/migration/V2__payments.sql", "    event_id VARCHAR(128) PRIMARY KEY,",
         "    event_id VARCHAR(128) NOT NULL,")
    p = MAIN / "adapter/persistence/JdbcGatewayEventRepository.java"
    edit(p, """        return JdbcRepositorySupport.tryInsertRow(jdbc, "gateway_events",""",
         """        Long seen = jdbc.sql("SELECT COUNT(*) FROM gateway_events WHERE event_id = :id")
                .param("id", event.eventId()).query(Long.class).single();
        if (seen > 0) {
            return false;
        }
        return JdbcRepositorySupport.tryInsertRow(jdbc, "gateway_events",""")
    edit(MAIN / "application/WebhookService.java", "payments.lockById(event.merchantReference())",
         "payments.findById(event.merchantReference())")
    p = MAIN / "application/PaymentTransitions.java"
    edit(p, "Invoice invoice = invoices.lockById(current.invoiceId())", "Invoice invoice = invoices.findById(current.invoiceId())")
    edit(p, "        if (invoice.status() == InvoiceStatus.OPEN) {\n", "        if (invoice.status() != InvoiceStatus.VOID) {\n")


def m7_refund_limit_without_lock():
    edit(MAIN / "application/RefundLedger.java",
         "Payment payment = payments.lockById(paymentId).orElseThrow(() -> BillingException.notFound(paymentId));",
         "Payment payment = payments.findById(paymentId).orElseThrow(() -> BillingException.notFound(paymentId));")


def m8_reconcile_young_payment():
    edit(MAIN / "application/ReconciliationService.java", "Instant createdUpTo = clock.instant().minus(stuckAfter);",
         "Instant createdUpTo = clock.instant();")


def m9_legacy_pay_not_blocked():
    edit(MAIN / "application/InvoiceService.java", """    @Transactional
    public Invoice pay(String rawInvoiceId) {
        Invoice current = requireSettleableInvoice(rawInvoiceId);""", """    @Transactional
    public Invoice pay(String rawInvoiceId) {
        Invoice current = getById(rawInvoiceId);
        if (current.status() != InvoiceStatus.OPEN) {
            throw BillingException.unprocessable("INVOICE_NOT_OPEN", current.status().name());
        }""")


def x1_webhook_paid_at_from_clock():
    edit(MAIN / "application/WebhookService.java", "transitions.succeed(current, event.chargeId(), event.occurredAt(), current.attempts());",
         "transitions.succeed(current, event.chargeId(), clock.instant(), current.attempts());")


def x2_no_scheduling():
    edit(MAIN / "config/PaymentConfiguration.java", "@EnableScheduling\n", "")


def x3_replay_after_invoice_status():
    p = MAIN / "application/PaymentLedger.java"
    edit(p, """        Optional<Payment> existing = payments.findByInvoiceAndKey(invoiceId, idempotencyKey);
        if (existing.isPresent()) {
            return new PaymentOutcome(existing.get(), true);
        }
        if (invoice.status() != InvoiceStatus.OPEN) {
            throw BillingException.unprocessable("INVOICE_NOT_OPEN", invoice.status().name());
        }""", """        if (invoice.status() != InvoiceStatus.OPEN) {
            throw BillingException.unprocessable("INVOICE_NOT_OPEN", invoice.status().name());
        }
        Optional<Payment> existing = payments.findByInvoiceAndKey(invoiceId, idempotencyKey);
        if (existing.isPresent()) {
            return new PaymentOutcome(existing.get(), true);
        }""")


def x4_exhausted_retries_fail_the_payment():
    edit(MAIN / "application/PaymentLedger.java",
         "            case GatewayResponse.Unavailable<GatewayCharge> unavailable -> transitions.keepPending(current, null, attempts);",
         "            case GatewayResponse.Unavailable<GatewayCharge> unavailable -> transitions.fail(current, \"GATEWAY_UNAVAILABLE\", null, attempts);")


def x5_refund_ignores_pending_refunds():
    edit(MAIN / "application/RefundLedger.java", "PaymentPolicy.refundable(payment, refunds.sumPending(paymentId))",
         "PaymentPolicy.refundable(payment, com.example.billing.domain.Money.ZERO)")


def x6_reconcile_with_lock_during_gateway_call():
    p = MAIN / "application/ReconciliationService.java"
    edit(p, "import java.time.Instant;\n", "import java.time.Instant;\nimport org.springframework.transaction.annotation.Transactional;\n")
    edit(p, "    public ReconcileReport reconcile() {", "    @Transactional\n    public ReconcileReport reconcile() {")
    edit(p, "        for (Payment payment : payments.findPendingCreatedUpTo(createdUpTo)) {\n",
         "        for (Payment payment : payments.findPendingCreatedUpTo(createdUpTo)) {\n            payments.lockById(payment.id());\n")


MISTAKES = {name: fn for name, fn in globals().items() if name[:2] in {"m1", "m2", "m3", "m4", "m5", "m6", "m7", "m8", "m9", "x1", "x2", "x3", "x4", "x5", "x6"}}



def x7_payment_opening_without_lock():
    edit("src/main/resources/db/migration/V2__payments.sql",
         "    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,\n    CONSTRAINT uk_payments_idempotency UNIQUE (invoice_id, idempotency_key)\n);",
         "    updated_at TIMESTAMP WITH TIME ZONE NOT NULL\n);")
    edit(MAIN / "application/PaymentLedger.java",
         "Invoice invoice = invoices.lockById(invoiceId).orElseThrow(() -> BillingException.notFound(invoiceId));",
         "Invoice invoice = invoices.findById(invoiceId).orElseThrow(() -> BillingException.notFound(invoiceId));")


MISTAKES["x7_payment_opening_without_lock"] = x7_payment_opening_without_lock


def m1b_gateway_call_inside_locking_transaction():
    p = MAIN / "application/PaymentLedger.java"
    edit(p, "    @Transactional\n    public Payment recordCharge(",
         """    @Transactional
    public Payment chargeInsideTransaction(String paymentId, java.util.function.Supplier<Attempted<GatewayCharge>> call) {
        lock(paymentId);
        return recordCharge(paymentId, call.get());
    }

    @Transactional
    public Payment recordCharge(""")
    edit(MAIN / "application/PaymentService.java", """        Attempted<GatewayCharge> attempted = retry.call(() -> gateway.charge(request));
        return new PaymentOutcome(ledger.recordCharge(payment.id(), attempted), false);""",
         """        return new PaymentOutcome(ledger.chargeInsideTransaction(payment.id(),
                () -> retry.call(() -> gateway.charge(request))), false);""")


MISTAKES["m1b_gateway_call_inside_locking_transaction"] = m1b_gateway_call_inside_locking_transaction

if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[2] not in MISTAKES:
        print("mistakes:", ", ".join(sorted(MISTAKES)))
        sys.exit(2)
    MISTAKES[sys.argv[2]]()
    print("seeded", sys.argv[2])


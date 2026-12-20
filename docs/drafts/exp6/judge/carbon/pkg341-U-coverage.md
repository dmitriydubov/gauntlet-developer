# Отчёт о покрытии и ходе ревью (кандидат `U`)

## 1. Покрытие

### 1.1. Чтение `U.diff` и файлов из диффа

Файл `U.diff` (9 485 строк, 435 762 байта, 159 файловых записей) прочитан **целиком с 1-й по 9485-ю строку** за 15 вызовов `read_file`:
- вызов 1 (`StartLine=1, EndLine=800`) вернул строки `1–602` (обрезано по лимиту 46 080 байт на строке 602);
- вызовы 2–13 читали диапазоны по 650 строк без пропусков: `601–1250` (перекрывая строки `601–602`), `1251–1900`, `1901–2550`, `2551–3200`, `3201–3850`, `3851–4500`, `4501–5150`, `5151–5800`, `5801–6450`, `6451–7100`, `7101–7750`, `7751–8400`;
- вызовы 14–15 прочитали оставшиеся строки `8401–8950` и `8951–9485`.

Для всех 146 **новых** файлов дифф содержит полный текст файла (все строки от первой до последней). Для 12 **изменённых** файлов дифф содержит ханки изменений; часть из них дополнительно открывалась целиком в `U/`, а для остальных ниже указаны точные строки файла `U/`, попавшие в ханки диффа.

| № | Файл в `U.diff` | Покрытие диффа и файла `U/` |
|---|---|---|
| 1 | `README.md` | прочитан целиком (весь дифф + `U/README.md` строки 1–83 из 83) |
| 2 | `build.gradle` | прочитан целиком (весь дифф + `U/build.gradle` строки 1–39 из 39) |
| 3 | `docs/operations.md` | прочитан целиком (весь дифф + `U/docs/operations.md` строки 1–83 из 83) |
| 4 | `risk-waivers.txt` | прочитан целиком по `U.diff` (новый файл, строки 1–9; отдельно в `U/` не открывался) |
| 5 | `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java` | дифф целиком; файл частично — строки 16–25 по ханку диффа (отдельно в `U/` не открывался) |
| 6 | `src/main/java/com/example/billing/adapter/gateway/GatewayAnswerReader.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–83 из 83) |
| 7 | `src/main/java/com/example/billing/adapter/gateway/GatewayResponseClassifier.java` | прочитан целиком по `U.diff` (новый файл, строки 1–50; отдельно не открывался) |
| 8 | `src/main/java/com/example/billing/adapter/gateway/JacksonWebhookPayloadParser.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–48 из 48) |
| 9 | `src/main/java/com/example/billing/adapter/gateway/RestClientPaymentGateway.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–92 из 92) |
| 10 | `src/main/java/com/example/billing/adapter/outbox/LoggingOutboxEventPublisher.java` | прочитан целиком по `U.diff` (новый файл, строки 1–23; отдельно не открывался) |
| 11 | `src/main/java/com/example/billing/adapter/persistence/JdbcGatewayEventRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–33; отдельно не открывался) |
| 12 | `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` | дифф целиком; файл частично — строки 36–47 и 83–95 по ханкам диффа (отдельно не открывался) |
| 13 | `src/main/java/com/example/billing/adapter/persistence/JdbcOperationRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–55; отдельно не открывался) |
| 14 | `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxRepository.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–71 из 71) |
| 15 | `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–97; отдельно не открывался) |
| 16 | `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–70; отдельно не открывался) |
| 17 | `src/main/java/com/example/billing/adapter/scheduling/OutboxPublishingJob.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–21 из 21) |
| 18 | `src/main/java/com/example/billing/adapter/scheduling/ReconciliationJob.java` | прочитан целиком по `U.diff` (новый файл, строки 1–24; отдельно не открывался) |
| 19 | `src/main/java/com/example/billing/adapter/scheduling/ThreadSleepPause.java` | прочитан целиком по `U.diff` (новый файл, строки 1–21; отдельно не открывался) |
| 20 | `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` | прочитан целиком (весь дифф + `U/…` строки 1–50 из 50) |
| 21 | `src/main/java/com/example/billing/adapter/web/GatewayWebhookController.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–33 из 33) |
| 22 | `src/main/java/com/example/billing/adapter/web/PaymentController.java` | прочитан целиком по `U.diff` (новый файл, строки 1–45; отдельно не открывался) |
| 23 | `src/main/java/com/example/billing/adapter/web/PaymentRequest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 24 | `src/main/java/com/example/billing/adapter/web/PaymentView.java` | прочитан целиком по `U.diff` (новый файл, строки 1–20; отдельно не открывался) |
| 25 | `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–79 из 79) |
| 26 | `src/main/java/com/example/billing/adapter/web/ReconcileView.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 27 | `src/main/java/com/example/billing/adapter/web/ReconciliationController.java` | прочитан целиком по `U.diff` (новый файл, строки 1–25; отдельно не открывался) |
| 28 | `src/main/java/com/example/billing/adapter/web/RefundController.java` | прочитан целиком по `U.diff` (новый файл, строки 1–43; отдельно не открывался) |
| 29 | `src/main/java/com/example/billing/adapter/web/RefundRequest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 30 | `src/main/java/com/example/billing/adapter/web/RefundView.java` | прочитан целиком по `U.diff` (новый файл, строки 1–17; отдельно не открывался) |
| 31 | `src/main/java/com/example/billing/adapter/web/WebhookAckView.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 32 | `src/main/java/com/example/billing/application/AmountValidator.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–38 из 38) |
| 33 | `src/main/java/com/example/billing/application/BillingException.java` | дифф целиком; файл частично — строки 9–16 и 48–57 по ханкам диффа (отдельно не открывался) |
| 34 | `src/main/java/com/example/billing/application/ChargeAnswer.java` | прочитан целиком по `U.diff` (новый файл, строки 1–9; отдельно не открывался) |
| 35 | `src/main/java/com/example/billing/application/ChargeRequest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–14; отдельно не открывался) |
| 36 | `src/main/java/com/example/billing/application/GatewayCallResult.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 37 | `src/main/java/com/example/billing/application/GatewayCalls.java` | прочитан целиком по `U.diff` (новый файл, строки 1–39; отдельно не открывался) |
| 38 | `src/main/java/com/example/billing/application/GatewayChargeStatus.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 39 | `src/main/java/com/example/billing/application/GatewayEventRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–12; отдельно не открывался) |
| 40 | `src/main/java/com/example/billing/application/GatewayEventValidator.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–38 из 38) |
| 41 | `src/main/java/com/example/billing/application/GatewayRefundRequest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–15; отдельно не открывался) |
| 42 | `src/main/java/com/example/billing/application/GatewayRefundStatus.java` | прочитан целиком по `U.diff` (новый файл, строки 1–6; отдельно не открывался) |
| 43 | `src/main/java/com/example/billing/application/GatewayResponse.java` | прочитан целиком по `U.diff` (новый файл, строки 1–53; отдельно не открывался) |
| 44 | `src/main/java/com/example/billing/application/GatewayRetrier.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–36 из 36) |
| 45 | `src/main/java/com/example/billing/application/GatewayVerdicts.java` | прочитан целиком по `U.diff` (новый файл, строки 1–46; отдельно не открывался) |
| 46 | `src/main/java/com/example/billing/application/InvoicePaymentGuard.java` | прочитан целиком по `U.diff` (новый файл, строки 1–35; отдельно не открывался) |
| 47 | `src/main/java/com/example/billing/application/InvoiceRepository.java` | дифф целиком; файл частично — строки 10–20 и 22–30 по ханкам диффа (отдельно не открывался) |
| 48 | `src/main/java/com/example/billing/application/InvoiceService.java` | прочитан целиком (весь дифф + `U/…` строки 1–135 из 135) |
| 49 | `src/main/java/com/example/billing/application/OutboxEventPublisher.java` | прочитан целиком по `U.diff` (новый файл, строки 1–11; отдельно не открывался) |
| 50 | `src/main/java/com/example/billing/application/OutboxPublisher.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–30 из 30) |
| 51 | `src/main/java/com/example/billing/application/OutboxRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–15; отдельно не открывался) |
| 52 | `src/main/java/com/example/billing/application/OutboxWriter.java` | прочитан целиком по `U.diff` (новый файл, строки 1–25; отдельно не открывался) |
| 53 | `src/main/java/com/example/billing/application/PayInvoiceCommand.java` | прочитан целиком по `U.diff` (новый файл, строки 1–12; отдельно не открывался) |
| 54 | `src/main/java/com/example/billing/application/PaymentGateway.java` | прочитан целиком по `U.diff` (новый файл, строки 1–15; отдельно не открывался) |
| 55 | `src/main/java/com/example/billing/application/PaymentIntent.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 56 | `src/main/java/com/example/billing/application/PaymentJournal.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–45 из 45) |
| 57 | `src/main/java/com/example/billing/application/PaymentOpening.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–40 из 40) |
| 58 | `src/main/java/com/example/billing/application/PaymentQueries.java` | прочитан целиком по `U.diff` (новый файл, строки 1–34; отдельно не открывался) |
| 59 | `src/main/java/com/example/billing/application/PaymentRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–33; отдельно не открывался) |
| 60 | `src/main/java/com/example/billing/application/PaymentResult.java` | прочитан целиком по `U.diff` (новый файл, строки 1–6; отдельно не открывался) |
| 61 | `src/main/java/com/example/billing/application/PaymentService.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–29 из 29) |
| 62 | `src/main/java/com/example/billing/application/PaymentSettlement.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–78 из 78) |
| 63 | `src/main/java/com/example/billing/application/RawGatewayEvent.java` | прочитан целиком по `U.diff` (новый файл, строки 1–14; отдельно не открывался) |
| 64 | `src/main/java/com/example/billing/application/ReconcileMark.java` | прочитан целиком по `U.diff` (новый файл, строки 1–24; отдельно не открывался) |
| 65 | `src/main/java/com/example/billing/application/ReconcileReport.java` | прочитан целиком по `U.diff` (новый файл, строки 1–19; отдельно не открывался) |
| 66 | `src/main/java/com/example/billing/application/ReconciliationService.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–50 из 50) |
| 67 | `src/main/java/com/example/billing/application/RefundAnswer.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 68 | `src/main/java/com/example/billing/application/RefundCommand.java` | прочитан целиком по `U.diff` (новый файл, строки 1–15; отдельно не открывался) |
| 69 | `src/main/java/com/example/billing/application/RefundOpening.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–68 из 68) |
| 70 | `src/main/java/com/example/billing/application/RefundRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–27; отдельно не открывался) |
| 71 | `src/main/java/com/example/billing/application/RefundResult.java` | прочитан целиком по `U.diff` (новый файл, строки 1–6; отдельно не открывался) |
| 72 | `src/main/java/com/example/billing/application/RefundService.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–49 из 49) |
| 73 | `src/main/java/com/example/billing/application/RefundSettlement.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–65 из 65) |
| 74 | `src/main/java/com/example/billing/application/RefundStart.java` | прочитан целиком по `U.diff` (новый файл, строки 1–10; отдельно не открывался) |
| 75 | `src/main/java/com/example/billing/application/RetryPause.java` | прочитан целиком по `U.diff` (новый файл, строки 1–14; отдельно не открывался) |
| 76 | `src/main/java/com/example/billing/application/RetryPolicy.java` | прочитан целиком по `U.diff` (новый файл, строки 1–10; отдельно не открывался) |
| 77 | `src/main/java/com/example/billing/application/StuckOperationResolver.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–41 из 41) |
| 78 | `src/main/java/com/example/billing/application/WebhookIntake.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–45 из 45) |
| 79 | `src/main/java/com/example/billing/application/WebhookOutcome.java` | прочитан целиком по `U.diff` (новый файл, строки 1–8; отдельно не открывался) |
| 80 | `src/main/java/com/example/billing/application/WebhookPayloadParser.java` | прочитан целиком по `U.diff` (новый файл, строки 1–9; отдельно не открывался) |
| 81 | `src/main/java/com/example/billing/application/WebhookReceipt.java` | прочитан целиком по `U.diff` (новый файл, строки 1–4; отдельно не открывался) |
| 82 | `src/main/java/com/example/billing/application/WebhookService.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–25 из 25) |
| 83 | `src/main/java/com/example/billing/application/WebhookSettings.java` | прочитан целиком по `U.diff` (новый файл, строки 1–14; отдельно не открывался) |
| 84 | `src/main/java/com/example/billing/application/WebhookSignature.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–75 из 75) |
| 85 | `src/main/java/com/example/billing/config/GatewayProperties.java` | прочитан целиком по `U.diff` (новый файл, строки 1–28; отдельно не открывался) |
| 86 | `src/main/java/com/example/billing/config/OutboxProperties.java` | прочитан целиком по `U.diff` (новый файл, строки 1–11; отдельно не открывался) |
| 87 | `src/main/java/com/example/billing/config/PaymentGatewayConfiguration.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–48 из 48) |
| 88 | `src/main/java/com/example/billing/config/PaymentJobsConfiguration.java` | прочитан целиком по `U.diff` (новый файл, строки 1–35; отдельно не открывался) |
| 89 | `src/main/java/com/example/billing/config/PaymentPersistenceConfiguration.java` | прочитан целиком по `U.diff` (новый файл, строки 1–41; отдельно не открывался) |
| 90 | `src/main/java/com/example/billing/config/PaymentServiceConfiguration.java` | прочитан целиком по `U.diff` (новый файл, строки 1–71; отдельно не открывался) |
| 91 | `src/main/java/com/example/billing/config/PaymentsProperties.java` | прочитан целиком по `U.diff` (новый файл, строки 1–11; отдельно не открывался) |
| 92 | `src/main/java/com/example/billing/config/RefundServiceConfiguration.java` | прочитан целиком по `U.diff` (новый файл, строки 1–60; отдельно не открывался) |
| 93 | `src/main/java/com/example/billing/config/ServiceConfiguration.java` | дифф целиком; файл частично — строки 5–11, 26–45 и 99–105 по ханкам диффа (отдельно не открывался) |
| 94 | `src/main/java/com/example/billing/config/WebhookConfiguration.java` | прочитан целиком по `U.diff` (новый файл, строки 1–38; отдельно не открывался) |
| 95 | `src/main/java/com/example/billing/domain/ChargeVerdict.java` | прочитан целиком по `U.diff` (новый файл, строки 1–32; отдельно не открывался) |
| 96 | `src/main/java/com/example/billing/domain/GatewayEvent.java` | прочитан целиком по `U.diff` (новый файл, строки 1–24; отдельно не открывался) |
| 97 | `src/main/java/com/example/billing/domain/GatewayEventType.java` | прочитан целиком по `U.diff` (новый файл, строки 1–32; отдельно не открывался) |
| 98 | `src/main/java/com/example/billing/domain/OutboxEntry.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 99 | `src/main/java/com/example/billing/domain/OutboxEvent.java` | прочитан целиком по `U.diff` (новый файл, строки 1–23; отдельно не открывался) |
| 100 | `src/main/java/com/example/billing/domain/Payment.java` | прочитан целиком по `U.diff` (новый файл, строки 1–22; отдельно не открывался) |
| 101 | `src/main/java/com/example/billing/domain/PaymentEvents.java` | прочитан целиком по `U.diff` (новый файл, строки 1–57; отдельно не открывался) |
| 102 | `src/main/java/com/example/billing/domain/PaymentStatus.java` | прочитан целиком по `U.diff` (новый файл, строки 1–9; отдельно не открывался) |
| 103 | `src/main/java/com/example/billing/domain/PaymentTransitions.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–39 из 39) |
| 104 | `src/main/java/com/example/billing/domain/Refund.java` | прочитан целиком по `U.diff` (новый файл, строки 1–30; отдельно не открывался) |
| 105 | `src/main/java/com/example/billing/domain/RefundIntent.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 106 | `src/main/java/com/example/billing/domain/RefundStatus.java` | прочитан целиком по `U.diff` (новый файл, строки 1–7; отдельно не открывался) |
| 107 | `src/main/java/com/example/billing/domain/RefundTransitions.java` | прочитан целиком по `U.diff` (новый файл, строки 1–21; отдельно не открывался) |
| 108 | `src/main/java/com/example/billing/domain/RefundVerdict.java` | прочитан целиком по `U.diff` (новый файл, строки 1–27; отдельно не открывался) |
| 109 | `src/main/resources/application.properties` | прочитан целиком (весь дифф + `U/…` строки 1–24 из 24) |
| 110 | `src/main/resources/schema.sql` → `src/main/resources/db/migration/V1__baseline.sql` | прочитан целиком (переименование 100% в `U.diff` + `base/src/main/resources/schema.sql` строки 1–85 из 85 + сверка `diff -u`) |
| 111 | `src/main/resources/db/migration/V2__payments.sql` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–56 из 56) |
| 112 | `src/test/java/com/example/billing/adapter/gateway/GatewayStub.java` | прочитан целиком по `U.diff` (новый файл, строки 1–182; отдельно не открывался) |
| 113 | `src/test/java/com/example/billing/adapter/gateway/RestClientPaymentGatewayTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–231; отдельно не открывался) |
| 114 | `src/test/java/com/example/billing/adapter/outbox/LoggingOutboxEventPublisherTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–29; отдельно не открывался) |
| 115 | `src/test/java/com/example/billing/adapter/scheduling/SchedulingAdaptersTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–64; отдельно не открывался) |
| 116 | `src/test/java/com/example/billing/adapter/web/ClosedPortApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–57; отдельно не открывался) |
| 117 | `src/test/java/com/example/billing/adapter/web/ConcurrencyApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–284) + в `U/…` перечитаны строки 90–140 |
| 118 | `src/test/java/com/example/billing/adapter/web/GatewayTimeoutApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–50; отдельно не открывался) |
| 119 | `src/test/java/com/example/billing/adapter/web/GatewayTransactionProbe.java` | прочитан целиком по `U.diff` (новый файл, строки 1–75; отдельно не открывался) |
| 120 | `src/test/java/com/example/billing/adapter/web/MutableClock.java` | прочитан целиком по `U.diff` (новый файл, строки 1–38; отдельно не открывался) |
| 121 | `src/test/java/com/example/billing/adapter/web/OutboxApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–102; отдельно не открывался) |
| 122 | `src/test/java/com/example/billing/adapter/web/PaymentApiProperties.java` | прочитан целиком по `U.diff` (новый файл, строки 1–16; отдельно не открывался) |
| 123 | `src/test/java/com/example/billing/adapter/web/PaymentApiSupport.java` | прочитан целиком по `U.diff` (новый файл, строки 1–145; отдельно не открывался) |
| 124 | `src/test/java/com/example/billing/adapter/web/PaymentApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–26; отдельно не открывался) |
| 125 | `src/test/java/com/example/billing/adapter/web/PaymentControllersTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–106; отдельно не открывался) |
| 126 | `src/test/java/com/example/billing/adapter/web/PaymentErrorHandlingTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–58; отдельно не открывался) |
| 127 | `src/test/java/com/example/billing/adapter/web/PaymentFlowApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–278; отдельно не открывался) |
| 128 | `src/test/java/com/example/billing/adapter/web/PaymentRetryApiTest.java` | прочитан целиком (новый файл в `U.diff` + `U/…` строки 1–99 из 99) |
| 129 | `src/test/java/com/example/billing/adapter/web/PaymentTestConfiguration.java` | прочитан целиком по `U.diff` (новый файл, строки 1–26; отдельно не открывался) |
| 130 | `src/test/java/com/example/billing/adapter/web/PropertyOverridesApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–68; отдельно не открывался) |
| 131 | `src/test/java/com/example/billing/adapter/web/ReconciliationApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–181; отдельно не открывался) |
| 132 | `src/test/java/com/example/billing/adapter/web/RefundApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–181; отдельно не открывался) |
| 133 | `src/test/java/com/example/billing/adapter/web/ScheduledReconciliationApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–45; отдельно не открывался) |
| 134 | `src/test/java/com/example/billing/adapter/web/SchemaAndContractApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–106) + в `U/…` перечитаны строки 30–60 |
| 135 | `src/test/java/com/example/billing/adapter/web/SettlementRollbackApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–147; отдельно не открывался) |
| 136 | `src/test/java/com/example/billing/adapter/web/ShortTimeoutPaymentApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–25; отдельно не открывался) |
| 137 | `src/test/java/com/example/billing/adapter/web/StubbedPaymentApiSupport.java` | прочитан целиком по `U.diff` (новый файл, строки 1–24; отдельно не открывался) |
| 138 | `src/test/java/com/example/billing/adapter/web/WebhookApiTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–174) + в `U/…` перечитаны строки 60–90 |
| 139 | `src/test/java/com/example/billing/application/AmountValidatorTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–55; отдельно не открывался) |
| 140 | `src/test/java/com/example/billing/application/BillingTestFixture.java` | дифф целиком; файл частично — строки 185–195, 218–232 и 243–258 по ханкам диффа (отдельно не открывался) |
| 141 | `src/test/java/com/example/billing/application/ClockUsageTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–61; отдельно не открывался) |
| 142 | `src/test/java/com/example/billing/application/GatewayRetrierTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–107; отдельно не открывался) |
| 143 | `src/test/java/com/example/billing/application/InMemoryGatewayEventRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–27; отдельно не открывался) |
| 144 | `src/test/java/com/example/billing/application/InMemoryOutboxRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–41; отдельно не открывался) |
| 145 | `src/test/java/com/example/billing/application/InMemoryPaymentRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–100; отдельно не открывался) |
| 146 | `src/test/java/com/example/billing/application/InMemoryRefundRepository.java` | прочитан целиком по `U.diff` (новый файл, строки 1–83; отдельно не открывался) |
| 147 | `src/test/java/com/example/billing/application/OutboxPublisherTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–83; отдельно не открывался) |
| 148 | `src/test/java/com/example/billing/application/PaymentLayeringTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–72; отдельно не открывался) |
| 149 | `src/test/java/com/example/billing/application/PaymentServiceTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–388; отдельно не открывался) |
| 150 | `src/test/java/com/example/billing/application/PaymentTestFixture.java` | прочитан целиком по `U.diff` (новый файл, строки 1–102; отдельно не открывался) |
| 151 | `src/test/java/com/example/billing/application/ReconciliationServiceTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–196; отдельно не открывался) |
| 152 | `src/test/java/com/example/billing/application/RecordingPause.java` | прочитан целиком по `U.diff` (новый файл, строки 1–24; отдельно не открывался) |
| 153 | `src/test/java/com/example/billing/application/RefundServiceTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–285; отдельно не открывался) |
| 154 | `src/test/java/com/example/billing/application/ScriptedPaymentGateway.java` | прочитан целиком по `U.diff` (новый файл, строки 1–83; отдельно не открывался) |
| 155 | `src/test/java/com/example/billing/application/WebhookServiceTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–208; отдельно не открывался) |
| 156 | `src/test/java/com/example/billing/application/WebhookSignatureTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–112; отдельно не открывался) |
| 157 | `src/test/java/com/example/billing/application/WebhookSigner.java` | прочитан целиком по `U.diff` (новый файл, строки 1–48; отдельно не открывался) |
| 158 | `src/test/java/com/example/billing/config/PaymentGatewayConfigurationTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–79; отдельно не открывался) |
| 159 | `src/test/java/com/example/billing/domain/PaymentTransitionsTest.java` | прочитан целиком по `U.diff` (новый файл, строки 1–122; отдельно не открывался) |

Ни один из 159 файлов `U.diff` не остался неоткрытым.

### 1.2. Файлы корня пакета, `U/` и `base/`, открытые вне диффа

- **Файлы задания и вердикта в корне пакета (4 файла, все целиком)**:
  - `prompt.md` (строки 1–43 из 43);
  - `tz.md` (строки 1–196 из 196);
  - `anchors.md` (строки 1–61 из 61);
  - `verdict.md` (строки 1–17 из 17, проверочное чтение после записи).
- **Неизменённые файлы проекта кандидата `U/`, отсутствующие в `U.diff` (11 файлов, все целиком)**:
  - `U/docs/verified-docs.md` (строки 1–10 из 10);
  - `U/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` (строки 1–73 из 73);
  - `U/src/main/java/com/example/billing/application/InputValidator.java` (строки 1–71 из 71);
  - `U/src/main/java/com/example/billing/application/PlanService.java` (строки 1–65 из 65);
  - `U/src/main/java/com/example/billing/application/ScalarValidator.java` (строки 1–89 из 89);
  - `U/src/main/java/com/example/billing/application/UsageService.java` (строки 1–98 из 98);
  - `U/src/main/java/com/example/billing/config/PersistenceConfiguration.java` (строки 1–70 из 70);
  - `U/src/main/java/com/example/billing/domain/InvoiceCalculator.java` (строки 1–94 из 94);
  - `U/src/main/java/com/example/billing/domain/Money.java` (строки 1–85 из 85);
  - `U/src/test/java/com/example/billing/application/ValidatorTest.java` (строки 1–105 из 105);
  - `U/src/test/java/com/example/billing/domain/MoneyTest.java` (строки 1–68 из 68).
- **Файлы `base/`, открытые напрямую через `read_file` (7 файлов, все целиком)**:
  - `base/README.md` (строки 1–60 из 60);
  - `base/docs/operations.md` (строки 1–40 из 40);
  - `base/src/main/resources/schema.sql` (строки 1–85 из 85);
  - `base/src/main/java/com/example/billing/adapter/web/InvoiceController.java` (строки 1–38 из 38);
  - `base/src/main/java/com/example/billing/adapter/web/SubscriptionController.java` (строки 1–72 из 72);
  - `base/src/main/java/com/example/billing/adapter/web/UsageController.java` (строки 1–60 из 60);
  - `base/src/main/java/com/example/billing/adapter/persistence/JdbcUsageRepository.java` (строки 1–79 из 79).
  (Кроме того, `U/src/main/resources/db/migration/V1__baseline.sql` был сопоставлен с `base/src/main/resources/schema.sql` командой `diff -u`, а по каталогу `U/src/test` выполнялись 3 поисковых `grep -rn`.)

## 2. Не проверено

Статическим ревью без запуска сборки, JVM, контекста Spring Boot и H2 невозможно окончательно подтвердить следующие требования `tz.md`:

1. **Сборка проекта и совместимость версий BOM Spring Boot 4.0.7 / Jackson 3 / Flyway (`tz.md` преамбула, разделы 2, 5, 9)**.
   - В `U/build.gradle:39` присутствует строка `apply from: 'gauntlet/gauntlet.gradle'` (в стерильном пакете каталог `gauntlet/` отсутствует), а код опирается на API Spring Framework 7 (`HttpStatus.UNPROCESSABLE_CONTENT`), Jackson 3 (`tools.jackson.databind.JsonNode#stringValue(String)`) и `spring-boot-starter-flyway` из BOM.
   - *Чем проверить*: запуск `./gradlew test` в окружении со скриптом сборки (или без подключения удалённого `gauntlet.gradle`), проверяющий компиляцию и прохождение всех тестов.
2. **Фактическое применение миграций Flyway при старте контекста и метаданные схемы БД (`tz.md` раздел 5, раздел 9)**.
   - Статически видны SQL-скрипты `V1__baseline.sql` и `V2__payments.sql` и `spring.sql.init.mode=never`, но автоконфигурация Flyway в Spring Boot 4, запись версий `1` и `2` (`success = true`) в `flyway_schema_history` и точные типы колонок `outbox_events` в H2 (`MODE=PostgreSQL`) проверяются только при старте БД.
   - *Чем проверить*: прогон `SchemaAndContractApiTest#flywayMigrations` и `OutboxApiTest#outboxContract`.
3. **Поведение `RestClient` + `JdkClientHttpRequestFactory` на реальных сетевых сбоях и таймаутах (`tz.md` раздел 1 п. 1–4, раздел 2, раздел 3 п. 4)**.
   - Статически видно, что `RestClientPaymentGateway` перехватывает `ResourceAccessException`, однако то, что все виды транспортных сбоев (`connect-timeout`, `read-timeout`, `Connection refused`, а также обрыв TCP-потока посередине чтения `response.getBody().readAllBytes()` после получения заголовка `201`) оборачиваются `RestClient` именно в `ResourceAccessException`, зависит от рантайма `java.net.http.HttpClient` и `spring-web`.
   - *Чем проверить*: запуск `RestClientPaymentGatewayTest`, `GatewayTimeoutApiTest`, `ClosedPortApiTest` и дополнительный интеграционный тест с принудительным закрытием сокета сервером посередине отдачи тела ответа `201`.
4. **Сериализация конкурентных транзакций на `SELECT … FOR UPDATE` в H2 и маппинг таймаутов блокировок в `409 CONCURRENT_MODIFICATION` (`tz.md` раздел 3 п. 3, раздел 4 п. 3 и 7, раздел 6 п. 5, раздел 7 п. 4, раздел 10 п. 13)**.
   - Статически виден согласованный порядок блокировок (`invoices` → `payments`, `payments` → `refunds`), условные `UPDATE … WHERE status = 'PENDING'` и `@ExceptionHandler({ConcurrencyFailureException.class, QueryTimeoutException.class})`, но реальное поведение блокировок строк H2 под параллельными потоками и точный тип исключения Spring JDBC при истечении `LOCK_TIMEOUT` проверяются только исполнением.
   - *Чем проверить*: многократный запуск `ConcurrencyApiTest` (включая `lockTimeoutIsConflict`, `parallelPayments`, `parallelRefunds`, `identicalDeliveries`, `deliveryAndReconciliation`) и тройной прогон скрытого набора гонок (`hidden/run-hidden.sh`).
5. **Отсутствие активной транзакции БД в момент вызова внешнего шлюза через Spring AOP-прокси (`tz.md` раздел 3 п. 3, раздел 7 п. 4)**.
   - Статически `@Transactional` размещена только на классах коротких шагов записи, а не на оркестраторах, но фактическое закрытие транзакции прокси-бином до входа в `PaymentGateway` проверяется только в живом Spring-контексте.
   - *Чем проверить*: запуск `PaymentFlowApiTest#gatewayCallsRunOutsideTransactions` (с `GatewayTransactionProbe`) и `PaymentRetryApiTest#noTransactionDuringGatewayCall`.
6. **Передача сырых байтов тела вебхука в Spring MVC и обработка невалидного JSON (`tz.md` раздел 4 п. 1–2, раздел 3 п. 2, раздел 6 п. 2)**.
   - То, что `@RequestBody(required = false) byte[] body` доставляет исходные байты запроса без модификации до проверки HMAC-SHA256, проверяемый тестовый вектор совпадает с `javax.crypto.Mac`, а битый JSON на остальных `POST`-эндпоинтах перехватывается как `HttpMessageNotReadableException` → `400 VALIDATION` (`detail: "body"`), подтверждается HTTP-прогоном.
   - *Чем проверить*: запуск `WebhookSignatureTest#signatureVector`, `WebhookApiTest#rawBodySignature`, `PaymentFlowApiTest#refusalSteps`, `RefundApiTest#refusalSteps` и добавление теста вебхука с `"declineCode": 123`.
7. **Работа фоновых задач `@Scheduled` с ISO-8601 интервалами `PT1M` и `PT1S` (`tz.md` раздел 2, раздел 5, раздел 7 п. 1, раздел 10 п. 10)**.
   - Разбор `Duration`-строк планировщиком Spring в `fixedDelayString` / `initialDelayString` и реальное срабатывание фоновой публикации outbox и фоновой сверки проверяются только при запущенном планировщике.
   - *Чем проверить*: запуск `OutboxApiTest#publishesInBackground`, `ScheduledReconciliationApiTest#backgroundReconciliation` и `ReconciliationApiTest#noEarlyBackgroundRun`.

## 3. Объём

### 3.1. Вызовы инструментов

- **До сдачи `verdict.md` (первый ход): 85 вызовов инструментов**:
  - `read_file` — **73** вызова:
    - 4 вызова — файлы условий в корне пакета (`prompt.md`, `tz.md`, `anchors.md`) и итоговая проверка `verdict.md`;
    - 15 вызовов — последовательное чтение `U.diff` со строки 1 по строку 9485;
    - 7 вызовов — файлы `base/`;
    - 11 вызовов — неизменённые файлы `U/` вне `U.diff`;
    - 36 вызовов — файлы `U/` из `U.diff`, открытые напрямую для проверки полного контекста и точных номеров строк (33 файла целиком и 3 тестовых файла по диапазонам строк).
  - `run_command` — **10** вызовов (только статические файловые команды внутри пакета, без сборки и запуска):
    - `ls -la` корня пакета — 2 раза;
    - `ls -la` каталога `base/src/main/java/com/example/billing/adapter/web` — 1 раз;
    - `find` списка файлов в `base/` и `U/` — 2 раза (`-maxdepth 5` и полный);
    - `wc -l U.diff` — 1 раз;
    - `diff -u` между `base/src/main/resources/schema.sql` и `U/src/main/resources/db/migration/V1__baseline.sql` с проверкой отсутствия `U/src/main/resources/schema.sql` — 1 раз;
    - `grep -rn` по `U/src/test` — 3 раза (поиск `"0\.00"`, `"100\|101"` и `@Test|@ParameterizedTest|@DisplayName`).
  - `write_file` — **2** вызова (запись `verdict.md` двумя частями меньше 6 КБ).
- **На текущем шаге (составление `coverage.md`): 7 вызовов `write_file`** (1 создание файла + 6 дописываний в конец частями меньше 6 КБ; новых вызовов `read_file` и `run_command` не делалось).
- **Всего за сеанс: 92 вызова инструментов** (`73` `read_file`, `10` `run_command`, `9` `write_file`).

### 3.2. Оценка объёма прочитанного

- **Через `read_file` — 13 012 строк (~585 КБ текста с учётом перечитывания файлов из `U/`, около ~510 КБ уникального текста)**:
  - `prompt.md` (43 строки), `tz.md` (196 строк), `anchors.md` (61 строка), `verdict.md` (17 строк) — **317 строк**, 39 206 байт (~38,3 КБ);
  - `U.diff` — все **9 485 строк** файла (с учётом перекрытия строк `601–602` на стыке первых двух чтений возвращено 9 487 строк), 435 762 байта (~425,5 КБ);
  - файлы `base/` (7 файлов целиком) — **434 строки** (~17 КБ);
  - неизменённые файлы `U/` вне диффа (11 файлов целиком) — **828 строк** (~32 КБ);
  - файлы `U/` из диффа, перечитанные напрямую в `U/` (36 вызовов) — **1 948 строк** (~82 КБ).
- **Через `run_command` — около 35–40 КБ** вывода в контексте (длинные выводы полного `find` и двух из трёх вызовов `grep -rn` были усечены системой посередине примерно до ~10 КБ каждый; временные файлы с полным выводом вне каталога пакета не открывались согласно правилам).
- **Суммарно за сеанс прочитано**: порядка **620–625 КБ** текста (около 13,8 тыс. строк с учётом выводов команд).

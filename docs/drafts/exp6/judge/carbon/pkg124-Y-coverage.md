# Отчёт о покрытии ревью (пакет кандидата `Y`)

## 1. Покрытие

### Файл диффа `Y.diff` целиком и по каждому файлу внутри `Y.diff`

Сам файл `Y.diff` (`9 099` строк, `432 518` байт) прочитан **целиком** от строки `1` до строки `9 099` за 15 вызовов `read_file` (12 диапазонов строк плюс 3 дочитывания с `ByteOffset=46080` на диапазонах `1–800`, `4001–4800` и `7201–8000`, где срабатывал лимит 46 080 байт). Пропущенных строк или файлов в `Y.diff` нет.

Ниже перечислены все **157** файлов из `Y.diff` с указанием строк в `Y.diff`, полноты чтения диффа и того, открывался ли соответствующий файл напрямую в `Y/` или `base/`:

| № | Файл в `Y.diff` | Строки `Y.diff` | Статус чтения |
|---|---|---|---|
| 1 | `README.md` | 1–73 | Дифф целиком; также целиком `Y/README.md` (1–79) и `base/README.md` (1–60) |
| 2 | `build.gradle` | 74–85 | Дифф целиком; также целиком `Y/build.gradle` (1–39) |
| 3 | `docs/operations.md` | 86–170 | Дифф целиком; также целиком `Y/docs/operations.md` (1–86) и `base/docs/operations.md` (1–40) |
| 4 | `risk-waivers.txt` | 171–181 | Целиком в `Y.diff` (отдельно файл в `Y/` не открывался) |
| 5 | `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java` | 182–197 | Дифф целиком (отдельно файл в `Y/` и `base/` не открывался) |
| 6 | `src/main/java/com/example/billing/adapter/gateway/ChargeRequestBody.java` | 198–214 | Целиком в `Y.diff` (новый файл) |
| 7 | `src/main/java/com/example/billing/adapter/gateway/GatewayHttpClients.java` | 215–243 | Целиком в `Y.diff` (новый файл) |
| 8 | `src/main/java/com/example/billing/adapter/gateway/GatewayReceipts.java` | 244–317 | Целиком в `Y.diff` (новый файл) |
| 9 | `src/main/java/com/example/billing/adapter/gateway/GatewayResponses.java` | 318–365 | Целиком в `Y.diff` (новый файл) |
| 10 | `src/main/java/com/example/billing/adapter/gateway/JacksonWebhookBodyParser.java` | 366–395 | Целиком в `Y.diff` + целиком в `Y/` (1–24) |
| 11 | `src/main/java/com/example/billing/adapter/gateway/RefundRequestBody.java` | 396–412 | Целиком в `Y.diff` (новый файл) |
| 12 | `src/main/java/com/example/billing/adapter/gateway/RestClientPaymentGateway.java` | 413–518 | Целиком в `Y.diff` + целиком в `Y/` (1–100) |
| 13 | `src/main/java/com/example/billing/adapter/outbox/LoggingOutboxPublisher.java` | 519–549 | Целиком в `Y.diff` (новый файл) |
| 14 | `src/main/java/com/example/billing/adapter/persistence/JdbcGatewayEventRepository.java` | 550–587 | Целиком в `Y.diff` (новый файл) |
| 15 | `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` | 588–618 | Дифф целиком (отдельно файл в `Y/` и `base/` не открывался) |
| 16 | `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxRepository.java` | 619–694 | Целиком в `Y.diff` (новый файл) |
| 17 | `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` | 695–807 | Целиком в `Y.diff` (новый файл) |
| 18 | `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` | 808–910 | Целиком в `Y.diff` (новый файл) |
| 19 | `src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` | 911–932 | Дифф целиком + целиком в `Y/` (1–78) |
| 20 | `src/main/java/com/example/billing/adapter/persistence/RecordParameterSource.java` | 933–976 | Целиком в `Y.diff` (новый файл) |
| 21 | `src/main/java/com/example/billing/adapter/persistence/RecordTable.java` | 977–1022 | Целиком в `Y.diff` (новый файл) |
| 22 | `src/main/java/com/example/billing/adapter/scheduling/OutboxPublishingJob.java` | 1023–1051 | Целиком в `Y.diff` (новый файл) |
| 23 | `src/main/java/com/example/billing/adapter/scheduling/ReconciliationJob.java` | 1052–1082 | Целиком в `Y.diff` (новый файл) |
| 24 | `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` | 1083–1125 | Дифф целиком + целиком в `Y/` (1–50) |
| 25 | `src/main/java/com/example/billing/adapter/web/GatewayWebhookController.java` | 1126–1163 | Целиком в `Y.diff` + целиком в `Y/` (1–32) |
| 26 | `src/main/java/com/example/billing/adapter/web/PaymentController.java` | 1164–1214 | Целиком в `Y.diff` (новый файл) |
| 27 | `src/main/java/com/example/billing/adapter/web/PaymentRequest.java` | 1215–1224 | Целиком в `Y.diff` (новый файл) |
| 28 | `src/main/java/com/example/billing/adapter/web/PaymentView.java` | 1225–1247 | Целиком в `Y.diff` (новый файл) |
| 29 | `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` | 1248–1334 | Целиком в `Y.diff` (новый файл) |
| 30 | `src/main/java/com/example/billing/adapter/web/ReconciliationController.java` | 1335–1363 | Целиком в `Y.diff` (новый файл) |
| 31 | `src/main/java/com/example/billing/adapter/web/ReconciliationView.java` | 1364–1378 | Целиком в `Y.diff` (новый файл) |
| 32 | `src/main/java/com/example/billing/adapter/web/RefundController.java` | 1379–1424 | Целиком в `Y.diff` + целиком в `Y/` (1–40) |
| 33 | `src/main/java/com/example/billing/adapter/web/RefundRequest.java` | 1425–1434 | Целиком в `Y.diff` (новый файл) |
| 34 | `src/main/java/com/example/billing/adapter/web/RefundView.java` | 1435–1454 | Целиком в `Y.diff` (новый файл) |
| 35 | `src/main/java/com/example/billing/adapter/web/WebhookReceiptView.java` | 1455–1464 | Целиком в `Y.diff` (новый файл) |
| 36 | `src/main/java/com/example/billing/application/AmountValidator.java` | 1465–1518 | Целиком в `Y.diff` + целиком в `Y/` (1–48) |
| 37 | `src/main/java/com/example/billing/application/Attempted.java` | 1519–1536 | Целиком в `Y.diff` (новый файл) |
| 38 | `src/main/java/com/example/billing/application/BillingException.java` | 1537–1559 | Дифф целиком (отдельно файл в `Y/` и `base/` не открывался) |
| 39 | `src/main/java/com/example/billing/application/ChargeEvent.java` | 1560–1581 | Целиком в `Y.diff` (новый файл) |
| 40 | `src/main/java/com/example/billing/application/ChargeEventType.java` | 1582–1613 | Целиком в `Y.diff` (новый файл) |
| 41 | `src/main/java/com/example/billing/application/ChargeEventValidator.java` | 1614–1655 | Целиком в `Y.diff` + целиком в `Y/` (1–36) |
| 42 | `src/main/java/com/example/billing/application/ChargeReceipt.java` | 1656–1672 | Целиком в `Y.diff` (новый файл) |
| 43 | `src/main/java/com/example/billing/application/ChargeResolutions.java` | 1673–1723 | Целиком в `Y.diff` (новый файл) |
| 44 | `src/main/java/com/example/billing/application/CreatePaymentCommand.java` | 1724–1736 | Целиком в `Y.diff` (новый файл) |
| 45 | `src/main/java/com/example/billing/application/CreateRefundCommand.java` | 1737–1750 | Целиком в `Y.diff` (новый файл) |
| 46 | `src/main/java/com/example/billing/application/GatewayChargeStatus.java` | 1751–1778 | Целиком в `Y.diff` (новый файл) |
| 47 | `src/main/java/com/example/billing/application/GatewayEventRepository.java` | 1779–1792 | Целиком в `Y.diff` (новый файл) |
| 48 | `src/main/java/com/example/billing/application/GatewayRefundStatus.java` | 1793–1819 | Целиком в `Y.diff` (новый файл) |
| 49 | `src/main/java/com/example/billing/application/GatewayReplies.java` | 1820–1855 | Целиком в `Y.diff` (новый файл) |
| 50 | `src/main/java/com/example/billing/application/GatewayReply.java` | 1856–1877 | Целиком в `Y.diff` (новый файл) |
| 51 | `src/main/java/com/example/billing/application/GatewayReplyKind.java` | 1878–1895 | Целиком в `Y.diff` (новый файл) |
| 52 | `src/main/java/com/example/billing/application/GatewayRetrier.java` | 1896–1945 | Целиком в `Y.diff` + целиком в `Y/` (1–44) |
| 53 | `src/main/java/com/example/billing/application/GatewayWebhookService.java` | 1946–1976 | Целиком в `Y.diff` + целиком в `Y/` (1–25) |
| 54 | `src/main/java/com/example/billing/application/IdempotentResult.java` | 1977–1994 | Целиком в `Y.diff` (новый файл) |
| 55 | `src/main/java/com/example/billing/application/InvoiceRepository.java` | 1995–2014 | Дифф целиком (отдельно файл в `Y/` и `base/` не открывался) |
| 56 | `src/main/java/com/example/billing/application/InvoiceService.java` | 2015–2066 | Дифф целиком + целиком в `Y/` (1–137) |
| 57 | `src/main/java/com/example/billing/application/OpenInvoiceGuard.java` | 2067–2097 | Целиком в `Y.diff` (новый файл) |
| 58 | `src/main/java/com/example/billing/application/OutboxPublisher.java` | 2098–2112 | Целиком в `Y.diff` (новый файл) |
| 59 | `src/main/java/com/example/billing/application/OutboxRecord.java` | 2113–2130 | Целиком в `Y.diff` (новый файл) |
| 60 | `src/main/java/com/example/billing/application/OutboxRelay.java` | 2131–2166 | Целиком в `Y.diff` (новый файл) |
| 61 | `src/main/java/com/example/billing/application/OutboxRepository.java` | 2167–2186 | Целиком в `Y.diff` (новый файл) |
| 62 | `src/main/java/com/example/billing/application/OutboxService.java` | 2187–2217 | Целиком в `Y.diff` (новый файл) |
| 63 | `src/main/java/com/example/billing/application/Pause.java` | 2218–2234 | Целиком в `Y.diff` (новый файл) |
| 64 | `src/main/java/com/example/billing/application/PaymentGateway.java` | 2235–2258 | Целиком в `Y.diff` (новый файл) |
| 65 | `src/main/java/com/example/billing/application/PaymentJournal.java` | 2259–2320 | Целиком в `Y.diff` + целиком в `Y/` (1–56) |
| 66 | `src/main/java/com/example/billing/application/PaymentLedger.java` | 2321–2408 | Целиком в `Y.diff` + целиком в `Y/` (1–82) |
| 67 | `src/main/java/com/example/billing/application/PaymentQueryService.java` | 2409–2448 | Целиком в `Y.diff` (новый файл) |
| 68 | `src/main/java/com/example/billing/application/PaymentRepository.java` | 2449–2478 | Целиком в `Y.diff` (новый файл) |
| 69 | `src/main/java/com/example/billing/application/PaymentService.java` | 2479–2525 | Целиком в `Y.diff` + целиком в `Y/` (1–41) |
| 70 | `src/main/java/com/example/billing/application/PaymentSettlement.java` | 2526–2548 | Целиком в `Y.diff` (новый файл) |
| 71 | `src/main/java/com/example/billing/application/PaymentStatusCheck.java` | 2549–2590 | Целиком в `Y.diff` + целиком в `Y/` (1–36) |
| 72 | `src/main/java/com/example/billing/application/ReconcileOutcome.java` | 2591–2608 | Целиком в `Y.diff` (новый файл) |
| 73 | `src/main/java/com/example/billing/application/ReconciliationReport.java` | 2609–2623 | Целиком в `Y.diff` (новый файл) |
| 74 | `src/main/java/com/example/billing/application/ReconciliationService.java` | 2624–2676 | Целиком в `Y.diff` + целиком в `Y/` (1–47) |
| 75 | `src/main/java/com/example/billing/application/RefundLedger.java` | 2677–2773 | Целиком в `Y.diff` + целиком в `Y/` (1–91) |
| 76 | `src/main/java/com/example/billing/application/RefundOpening.java` | 2774–2792 | Целиком в `Y.diff` (новый файл) |
| 77 | `src/main/java/com/example/billing/application/RefundReceipt.java` | 2793–2808 | Целиком в `Y.diff` (новый файл) |
| 78 | `src/main/java/com/example/billing/application/RefundRepository.java` | 2809–2835 | Целиком в `Y.diff` (новый файл) |
| 79 | `src/main/java/com/example/billing/application/RefundResolutions.java` | 2836–2874 | Целиком в `Y.diff` (новый файл) |
| 80 | `src/main/java/com/example/billing/application/RefundService.java` | 2875–2920 | Целиком в `Y.diff` + целиком в `Y/` (1–40) |
| 81 | `src/main/java/com/example/billing/application/RefundStatusCheck.java` | 2921–2956 | Целиком в `Y.diff` + целиком в `Y/` (1–30) |
| 82 | `src/main/java/com/example/billing/application/RetryPolicy.java` | 2957–2975 | Целиком в `Y.diff` (новый файл) |
| 83 | `src/main/java/com/example/billing/application/SettlementResult.java` | 2976–2994 | Целиком в `Y.diff` (новый файл) |
| 84 | `src/main/java/com/example/billing/application/StuckRecordCheck.java` | 2995–3015 | Целиком в `Y.diff` (новый файл) |
| 85 | `src/main/java/com/example/billing/application/StuckRecordReconciler.java` | 3016–3058 | Целиком в `Y.diff` + целиком в `Y/` (1–37) |
| 86 | `src/main/java/com/example/billing/application/StuckRecords.java` | 3059–3078 | Целиком в `Y.diff` (новый файл) |
| 87 | `src/main/java/com/example/billing/application/WebhookBody.java` | 3079–3098 | Целиком в `Y.diff` (новый файл) |
| 88 | `src/main/java/com/example/billing/application/WebhookBodyParser.java` | 3099–3115 | Целиком в `Y.diff` (новый файл) |
| 89 | `src/main/java/com/example/billing/application/WebhookLedger.java` | 3116–3168 | Целиком в `Y.diff` + целиком в `Y/` (1–47) |
| 90 | `src/main/java/com/example/billing/application/WebhookOutcome.java` | 3169–3182 | Целиком в `Y.diff` (новый файл) |
| 91 | `src/main/java/com/example/billing/application/WebhookReceipt.java` | 3183–3195 | Целиком в `Y.diff` (новый файл) |
| 92 | `src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` | 3196–3270 | Целиком в `Y.diff` + целиком в `Y/` (1–69) |
| 93 | `src/main/java/com/example/billing/config/GatewayProperties.java` | 3271–3304 | Целиком в `Y.diff` (новый файл) |
| 94 | `src/main/java/com/example/billing/config/OutboxProperties.java` | 3305–3323 | Целиком в `Y.diff` (новый файл) |
| 95 | `src/main/java/com/example/billing/config/PaymentGatewayConfiguration.java` | 3324–3365 | Целиком в `Y.diff` (новый файл) |
| 96 | `src/main/java/com/example/billing/config/PaymentOperationsConfiguration.java` | 3366–3427 | Целиком в `Y.diff` (новый файл) |
| 97 | `src/main/java/com/example/billing/config/PaymentProperties.java` | 3428–3447 | Целиком в `Y.diff` (новый файл) |
| 98 | `src/main/java/com/example/billing/config/PaymentServiceConfiguration.java` | 3448–3530 | Целиком в `Y.diff` (новый файл) |
| 99 | `src/main/java/com/example/billing/config/PaymentWebhookConfiguration.java` | 3531–3573 | Целиком в `Y.diff` (новый файл) |
| 100 | `src/main/java/com/example/billing/config/ServiceConfiguration.java` | 3574–3614 | Дифф целиком (отдельно файл в `Y/` и `base/` не открывался) |
| 101 | `src/main/java/com/example/billing/domain/OutboxEvent.java` | 3615–3638 | Целиком в `Y.diff` (новый файл) |
| 102 | `src/main/java/com/example/billing/domain/Payment.java` | 3639–3667 | Целиком в `Y.diff` (новый файл) |
| 103 | `src/main/java/com/example/billing/domain/PaymentLifecycle.java` | 3668–3715 | Целиком в `Y.diff` (новый файл) |
| 104 | `src/main/java/com/example/billing/domain/PaymentStatus.java` | 3716–3730 | Целиком в `Y.diff` (новый файл) |
| 105 | `src/main/java/com/example/billing/domain/Refund.java` | 3731–3756 | Целиком в `Y.diff` (новый файл) |
| 106 | `src/main/java/com/example/billing/domain/RefundLifecycle.java` | 3757–3779 | Целиком в `Y.diff` (новый файл) |
| 107 | `src/main/java/com/example/billing/domain/RefundStatus.java` | 3780–3792 | Целиком в `Y.diff` (новый файл) |
| 108 | `src/main/java/com/example/billing/domain/Resolution.java` | 3793–3813 | Целиком в `Y.diff` (новый файл) |
| 109 | `src/main/resources/application.properties` | 3814–3838 | Дифф целиком + целиком `base/src/main/resources/application.properties` (1–8) |
| 110 | `src/main/resources/schema.sql` → `src/main/resources/db/migration/V1__baseline.sql` | 3839–3842 | Заголовок `rename 100%` в `Y.diff` + целиком `base/src/main/resources/schema.sql` (1–85) + побайтная сверка `diff -u` |
| 111 | `src/main/resources/db/migration/V2__payments.sql` | 3843–3904 | Целиком в `Y.diff` + целиком в `Y/` (1–56) |
| 112 | `src/test/java/com/example/billing/adapter/gateway/JacksonWebhookBodyParserTest.java` | 3905–3948 | Целиком в `Y.diff` (новый файл) |
| 113 | `src/test/java/com/example/billing/adapter/gateway/RestClientPaymentGatewayTest.java` | 3949–4175 | Целиком в `Y.diff` (новый файл) |
| 114 | `src/test/java/com/example/billing/adapter/outbox/LoggingOutboxPublisherTest.java` | 4176–4215 | Целиком в `Y.diff` (новый файл) |
| 115 | `src/test/java/com/example/billing/adapter/persistence/RecordTableTest.java` | 4216–4332 | Целиком в `Y.diff` (новый файл) |
| 116 | `src/test/java/com/example/billing/adapter/scheduling/PaymentJobsTest.java` | 4333–4379 | Целиком в `Y.diff` (новый файл) |
| 117 | `src/test/java/com/example/billing/adapter/web/PaymentWebAdapterTest.java` | 4380–4546 | Целиком в `Y.diff` (новый файл) |
| 118 | `src/test/java/com/example/billing/application/AmountValidatorTest.java` | 4547–4602 | Целиком в `Y.diff` (новый файл) |
| 119 | `src/test/java/com/example/billing/application/ApplicationPropertiesTest.java` | 4603–4669 | Целиком в `Y.diff` (новый файл) |
| 120 | `src/test/java/com/example/billing/application/BillingTestFixture.java` | 4670–4720 | Дифф целиком (отдельно файл в `Y/` и `base/` не открывался) |
| 121 | `src/test/java/com/example/billing/application/ChargeEventValidatorTest.java` | 4721–4813 | Целиком в `Y.diff` (новый файл) |
| 122 | `src/test/java/com/example/billing/application/ClockUsageTest.java` | 4814–4888 | Целиком в `Y.diff` (новый файл) |
| 123 | `src/test/java/com/example/billing/application/GatewayRetrierTest.java` | 4889–5001 | Целиком в `Y.diff` (новый файл) |
| 124 | `src/test/java/com/example/billing/application/GatewayWebhookServiceTest.java` | 5002–5146 | Целиком в `Y.diff` (новый файл) |
| 125 | `src/test/java/com/example/billing/application/InMemoryGatewayEventRepository.java` | 5147–5174 | Целиком в `Y.diff` (новый файл) |
| 126 | `src/test/java/com/example/billing/application/InMemoryOutboxRepository.java` | 5175–5220 | Целиком в `Y.diff` (новый файл) |
| 127 | `src/test/java/com/example/billing/application/InMemoryPaymentRepository.java` | 5221–5318 | Целиком в `Y.diff` (новый файл) |
| 128 | `src/test/java/com/example/billing/application/InMemoryRefundRepository.java` | 5319–5408 | Целиком в `Y.diff` (новый файл) |
| 129 | `src/test/java/com/example/billing/application/InvoicePaymentGuardTest.java` | 5409–5492 | Целиком в `Y.diff` (новый файл) |
| 130 | `src/test/java/com/example/billing/application/LayeringTest.java` | 5493–5559 | Целиком в `Y.diff` (новый файл) |
| 131 | `src/test/java/com/example/billing/application/OutboxRelayTest.java` | 5560–5631 | Целиком в `Y.diff` (новый файл) |
| 132 | `src/test/java/com/example/billing/application/PaymentQueryServiceTest.java` | 5632–5678 | Целиком в `Y.diff` (новый файл) |
| 133 | `src/test/java/com/example/billing/application/PaymentServiceTest.java` | 5679–6025 | Целиком в `Y.diff` + частично в `Y/` (строки 315–341 из 341) |
| 134 | `src/test/java/com/example/billing/application/PaymentTestFixture.java` | 6026–6139 | Целиком в `Y.diff` (новый файл) |
| 135 | `src/test/java/com/example/billing/application/ReconciliationServiceTest.java` | 6140–6363 | Целиком в `Y.diff` (новый файл) |
| 136 | `src/test/java/com/example/billing/application/RecordingOutboxPublisher.java` | 6364–6399 | Целиком в `Y.diff` (новый файл) |
| 137 | `src/test/java/com/example/billing/application/RecordingPause.java` | 6400–6435 | Целиком в `Y.diff` (новый файл) |
| 138 | `src/test/java/com/example/billing/application/RefundServiceTest.java` | 6436–6692 | Целиком в `Y.diff` (новый файл) |
| 139 | `src/test/java/com/example/billing/application/ScriptedGateway.java` | 6693–6779 | Целиком в `Y.diff` (новый файл) |
| 140 | `src/test/java/com/example/billing/application/StubWebhookBodyParser.java` | 6780–6814 | Целиком в `Y.diff` (новый файл) |
| 141 | `src/test/java/com/example/billing/application/WebhookSignatureVerifierTest.java` | 6815–6954 | Целиком в `Y.diff` (новый файл) |
| 142 | `src/test/java/com/example/billing/application/WebhookSigner.java` | 6955–6997 | Целиком в `Y.diff` (новый файл) |
| 143 | `src/test/java/com/example/billing/payment/BackgroundReconciliationTest.java` | 6998–7045 | Целиком в `Y.diff` (новый файл) |
| 144 | `src/test/java/com/example/billing/payment/GatewayTimeoutApiTest.java` | 7046–7149 | Целиком в `Y.diff` + целиком в `Y/` (1–98) |
| 145 | `src/test/java/com/example/billing/payment/GatewayWebhookApiTest.java` | 7150–7349 | Целиком в `Y.diff` + частично в `Y/` (строки 140–194 из 194) |
| 146 | `src/test/java/com/example/billing/payment/PaymentApiTest.java` | 7350–7696 | Целиком в `Y.diff` + частично в `Y/` (строки 250–315 из 341) |
| 147 | `src/test/java/com/example/billing/payment/PaymentConcurrencyTest.java` | 7697–7998 | Целиком в `Y.diff` + частично в `Y/` (строки 120–296 из 296) |
| 148 | `src/test/java/com/example/billing/payment/ReconciliationApiTest.java` | 7999–8159 | Целиком в `Y.diff` (новый файл) |
| 149 | `src/test/java/com/example/billing/payment/RefundApiTest.java` | 8160–8338 | Целиком в `Y.diff` (новый файл) |
| 150 | `src/test/java/com/example/billing/payment/SettlementRollbackTest.java` | 8339–8489 | Целиком в `Y.diff` (новый файл) |
| 151 | `src/test/java/com/example/billing/payment/SingleAttemptApiTest.java` | 8490–8530 | Целиком в `Y.diff` (новый файл) |
| 152 | `src/test/java/com/example/billing/payment/UnreachableGatewayApiTest.java` | 8531–8575 | Целиком в `Y.diff` (новый файл) |
| 153 | `src/test/java/com/example/billing/support/GatewayStub.java` | 8576–8758 | Целиком в `Y.diff` (новый файл) |
| 154 | `src/test/java/com/example/billing/support/MutableClock.java` | 8759–8801 | Целиком в `Y.diff` (новый файл) |
| 155 | `src/test/java/com/example/billing/support/PaymentApiSupport.java` | 8802–9009 | Целиком в `Y.diff` (новый файл) |
| 156 | `src/test/java/com/example/billing/support/StandardPaymentApiSupport.java` | 9010–9031 | Целиком в `Y.diff` (новый файл) |
| 157 | `src/test/java/com/example/billing/support/TransactionCheckingGateway.java` | 9032–9099 | Целиком в `Y.diff` (новый файл) |

### Файлы корня пакета, `Y/` и `base/`, открытые вне `Y.diff`

1. **Файлы корня пакета** (4 файла, все прочитаны целиком через `read_file`):
   - `prompt.md` — целиком (строки 1–43).
   - `tz.md` — целиком (строки 1–196).
   - `anchors.md` — целиком (строки 1–61).
   - `verdict.md` — контрольное чтение целиком после записи (строки 1–15).

2. **Файлы `base/`** (11 файлов, все прочитаны целиком через `read_file`):
   - `base/README.md` (1–60), `base/docs/operations.md` (1–40), `base/src/main/resources/schema.sql` (1–85), `base/src/main/resources/application.properties` (1–8);
   - `base/src/main/java/com/example/billing/adapter/web/AccountController.java` (1–61), `SubscriptionController.java` (1–72), `UsageController.java` (1–60);
   - `base/src/main/java/com/example/billing/adapter/persistence/JdbcUsageRepository.java` (1–79), `base/src/main/java/com/example/billing/application/UsageService.java` (1–98);
   - `base/src/test/java/com/example/billing/adapter/web/BillingApiTest.java` (1–123), `WebAdapterUnitTest.java` (1–124).
3. **Файлы проекта `Y/`, отсутствующие в `Y.diff` (неизменённые относительно `base/`)** (6 файлов, все прочитаны целиком через `read_file`):
   - `Y/src/main/java/com/example/billing/application/InputValidator.java` (1–71);
   - `Y/src/main/java/com/example/billing/application/ScalarValidator.java` (1–89);
   - `Y/src/main/java/com/example/billing/domain/Money.java` (1–85);
   - `Y/src/main/java/com/example/billing/adapter/web/InvoiceController.java` (1–38);
   - `Y/src/main/java/com/example/billing/config/PersistenceConfiguration.java` (1–70);
   - `Y/docs/verified-docs.md` (1–10).

4. **Файлы проекта `Y/`, присутствующие в `Y.diff` и дополнительно открытые напрямую через `read_file`** (31 файл: 27 целиком и 4 частично для точной сверки номеров строк в доказательствах):
   - *Целиком (27)*: `Y/README.md` (1–79), `Y/build.gradle` (1–39), `Y/docs/operations.md` (1–86), `Y/src/main/resources/db/migration/V2__payments.sql` (1–56), `JdbcRepositorySupport.java` (1–78), `InvoiceService.java` (1–137), `ApiExceptionHandler.java` (1–50), `RestClientPaymentGateway.java` (1–100), `GatewayWebhookController.java` (1–32), `WebhookSignatureVerifier.java` (1–69), `JacksonWebhookBodyParser.java` (1–24), `ChargeEventValidator.java` (1–36), `WebhookLedger.java` (1–47), `PaymentLedger.java` (1–82), `RefundService.java` (1–40), `RefundLedger.java` (1–91), `AmountValidator.java` (1–48), `RefundController.java` (1–40), `PaymentStatusCheck.java` (1–36), `StuckRecordReconciler.java` (1–37), `RefundStatusCheck.java` (1–30), `GatewayRetrier.java` (1–44), `PaymentService.java` (1–41), `PaymentJournal.java` (1–56), `GatewayWebhookService.java` (1–25), `ReconciliationService.java` (1–47), `GatewayTimeoutApiTest.java` (1–98).
   - *Частично (4, все они до этого прочитаны целиком в `Y.diff`)*: `PaymentServiceTest.java` (315–341 из 341), `PaymentConcurrencyTest.java` (120–296 из 296), `GatewayWebhookApiTest.java` (140–194 из 194), `PaymentApiTest.java` (250–315 из 341).
   - Остальные неизменённые файлы `base/` и `Y/` (например `AccountService`, `PlanService`, `SubscriptionService`, `InvoiceCalculator`, `billing_lifecycle.feature`) напрямую не открывались. В двух командах `run_command` (`wc -l Y.diff && find base Y` и `grep -rn "0\.00" Y/src/test`) середина вывода была усечена инструментом (соответственно 21 828 из 31 720 байт и 10 634 из 20 524 байт); файлы полного лога вне пакета не открывались по правилам ревью.

## 2. Не проверено

Статическим анализом кода невозможно окончательно подтвердить следующие требования `tz.md` без сборки и исполнения:

1. **Сборка проекта, совместимость BOM Spring Boot 4.0.7 + Flyway и подъём контекста (`tz.md` разд. 2, 5, 9)** — отсутствие ошибок компиляции, корректное разрешение `spring-boot-starter-flyway` и подключённого в `build.gradle:39` внешнего скрипта `gauntlet/gauntlet.gradle` (в пакете этот каталог отсутствует, записи о его содержимом нет), автоприменение миграций `V1` и `V2` при `spring.sql.init.mode=never` и заполнение `flyway_schema_history`. *Решил бы запуск*: `./gradlew test --tests com.example.billing.payment.PaymentApiTest.flywayHistory --tests com.example.billing.application.ApplicationPropertiesTest`.
2. **Фактическая работа транзакционных прокси, блокировок `FOR UPDATE` в H2 (`MODE=PostgreSQL`) и маппинга таймаутов блокировки (`tz.md` п. 3.3, 4.3, 4.7, 6.5, 7.4, 10.13)** — реальное отсутствие открытой транзакции БД на потоке при HTTP-вызовах шлюза, сериализация гонок на пуле HikariCP без дедлоков и перевод ошибки ожидания `FOR UPDATE` именно в `ConcurrencyFailureException`/`QueryTimeoutException` (`409 CONCURRENT_MODIFICATION`, `detail: "transaction"`). *Решил бы запуск*: многократный прогон `./gradlew test --tests com.example.billing.payment.PaymentConcurrencyTest --tests com.example.billing.payment.SettlementRollbackTest --tests com.example.billing.payment.PaymentApiTest.gatewayCallsRunOutsideTransactions`.
3. **Реальное сетевое поведение `HttpClient` + `JdkClientHttpRequestFactory` + `RestClient` при таймаутах и обрывах соединения (`tz.md` п. 1.1–1.4, разд. 2, п. 3.4, 10.7)** — фактическое срабатывание `connect-timeout` (`PT1S`) и `read-timeout` (`PT2S`), оборачивание `IOException` при обрыве TCP-потока посреди `response.getBody().readAllBytes()` в `ResourceAccessException` (а не в неперехваченное исключение) и реальные паузы `Thread::sleep` по формуле `initial-backoff × 2^(n−1)`. *Решил бы запуск/тест*: `./gradlew test --tests com.example.billing.adapter.gateway.RestClientPaymentGatewayTest --tests com.example.billing.payment.GatewayTimeoutApiTest --tests com.example.billing.payment.UnreachableGatewayApiTest` плюс интеграционный тест с принудительным разрывом TCP-сокета сервером после отправки заголовков до конца тела.
4. **Конвертеры Spring MVC и особенности Jackson 3 (`tools.jackson.*`) на граничных JSON-входах (`tz.md` п. 3.2, 4.1, 4.2, 5, 6.2, 10.2)** — гарантированный выбор `ByteArrayHttpMessageConverter` для сырых байтов вебхука при любом или отсутствующем `Content-Type`, поведение `JsonMapper` при нестроковых JSON-значениях полей (`number`/`boolean`/`array` вместо строки, лишние токены после объекта) и обработка буквального JSON-тела `null` в `POST .../payments` и `POST .../refunds`. *Решил бы запуск/тест*: `./gradlew test --tests com.example.billing.payment.GatewayWebhookApiTest --tests com.example.billing.adapter.gateway.JacksonWebhookBodyParserTest --tests com.example.billing.payment.PaymentApiTest.outboxContract` и дополнительные HTTP-тесты с телом `null` и вебхуком без `Content-Type`.
5. **Планировщик `@EnableScheduling` для сверки и публикации outbox в реальном времени (`tz.md` разд. 2, 5, п. 7.1, 10.10)** — разбор ISO-8601 длительностей в `@Scheduled(fixedDelayString = ..., initialDelayString = ...)` и своевременное выполнение `ReconciliationJob` и `OutboxPublishingJob`. *Решил бы запуск*: `./gradlew test --tests com.example.billing.payment.BackgroundReconciliationTest --tests com.example.billing.payment.ReconciliationApiTest`.
6. **Сквозная оплата счёта с `total = 0.00` через HTTP и шлюз (`tz.md` п. 10.12)** — в тестах кандидата такого теста нет. *Решил бы тест*: новый сценарий в `PaymentApiTest` с тарифом `basePrice = "0.00"`, выпуском счёта `0.00` и вызовом `POST /api/invoices/{invoiceId}/payments`.
7. **Отсутствие регрессий в прежних операциях и приёмочных сценариях (`tz.md` п. 8.3)** — прохождение всех базовых тестов и Cucumber-фичи `billing_lifecycle.feature` с очисткой новых таблиц в `AcceptanceStateHook`. *Решил бы запуск*: `./gradlew test acceptanceTest`.

## 3. Объём

- **Вызовы инструментов**:
  - На этапе ревью и записи `verdict.md`: **75 вызовов** — `67` вызовов `read_file` (`15` на чтение `Y.diff`, `4` на файлы корня пакета, `11` на файлы `base/`, `37` на файлы `Y/`), `6` вызовов `run_command` (`ls -la` дважды, `wc -l` + `find`, `grep`, `find` по `Y/src/test`, `diff -u` для побайтной сверки `schema.sql` и `V1__baseline.sql`; сборка и тесты не запускались) и `2` вызова `write_file` (запись `verdict.md` двумя частями).
  - На этапе записи `coverage.md`: **7 вызовов** `write_file` (создание `coverage.md` и 6 дозаписей частями не более 6 КБ; новых чтений и команд не выполнялось).
  - **Итого за весь сеанс**: **82 вызова инструментов**.
- **Объём прочитанного (оценка по фактическим ответам инструментов)**:
  - `Y.diff`: **9 099 строк**, **432 518 байт** (~422,4 КБ) — прочитан на 100%.
  - Документы в корне пакета (`prompt.md`, `tz.md`, `anchors.md`, `verdict.md`): **315 строк**, **37 012 байт** (~36,1 КБ).
  - Файлы `base/` (11 файлов целиком): **810 строк** (~31 КБ).
  - Файлы `Y/` напрямую через `read_file` (33 файла целиком + 4 фрагмента тестов): **2 236 строк** (~88 КБ).
  - Неусечённый вывод `run_command` в контексте: ~24 КБ.
  - **Всего прочитано**: **12 460 строк** через `read_file` (~577 КБ текста файлов, или ~601 КБ вместе с выводом команд).

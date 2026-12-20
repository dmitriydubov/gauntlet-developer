# Отчёт о работе в сеансе (`pkg617`, кандидат `L`)

## 1. Покрытие

### Чтение диффа `L.diff`
Файл `L.diff` (7 782 строки, 372 668 байт, 120 файлов) прочитан **целиком** (`1–7782`) за 13 вызовов `read_file`, включая 3 дочитывания с `ByteOffset=46080` на диапазонах `1–800`, `4001–4800` и `5601–6400`.

- Все **107 новых файлов** из `L.diff` прочитаны **целиком** (полный текст каждого нового файла содержится в `L.diff`; 19 из них дополнительно открывались напрямую в `L/`).
- Переименованный файл `src/main/resources/schema.sql` -> `src/main/resources/db/migration/V1__baseline.sql` (`similarity index 100%`) открыт и прочитан **целиком** и в `L/`, и в `base/`.
- Из **12 изменённых файлов** 6 дополнительно открыты и прочитаны в `L/` **целиком**, а 6 прочитаны **частично** (только ханки изменений и их контекст в `L.diff`, без открытия остальных строк файла в `L/`).

### Пофайловое покрытие `L.diff` (все 120 файлов)

| № | Файл в `L.diff` | Изменение | Покрытие файла | Где и какие строки прочитаны |
|---|---|---|---|---|
| 1 | `README.md` | изменён | целиком | `L.diff:1–54` + `L/README.md` (`1–75`) |
| 2 | `build.gradle` | изменён | целиком | `L.diff:55–66` + `L/build.gradle` (`1–39`) |
| 3 | `docs/operations.md` | изменён | целиком | `L.diff:67–125` + `L/docs/operations.md` (`1–69`) |
| 4 | `risk-waivers.txt` | новый | целиком | `L.diff:126–136` (все 5 строк) |
| 5 | `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java` | изменён | частично | только ханк `L.diff:137–151` (строки `16–25` файла в `L/`); файл в `L/` не открывался |
| 6 | `src/main/java/com/example/billing/adapter/gateway/GatewayPayloadParser.java` | новый | целиком | `L.diff:152–289` + `L/` (`1–132`) |
| 7 | `src/main/java/com/example/billing/adapter/gateway/PaymentGatewayHttpClient.java` | новый | целиком | `L.diff:290–445` + `L/` (`1–150`) |
| 8 | `src/main/java/com/example/billing/adapter/gateway/ThreadBackoffSleeper.java` | новый | целиком | `L.diff:446–472` (все 21 строка) |
| 9 | `src/main/java/com/example/billing/adapter/outbox/JacksonOutboxPayloadSerializer.java` | новый | целиком | `L.diff:473–545` (все 67 строк) |
| 10 | `src/main/java/com/example/billing/adapter/outbox/LoggingOutboxPublisher.java` | новый | целиком | `L.diff:546–576` (все 25 строк) |
| 11 | `src/main/java/com/example/billing/adapter/persistence/AbstractPendingJdbcRepository.java` | новый | целиком | `L.diff:577–664` (все 82 строки) |
| 12 | `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` | изменён | частично | только ханки `L.diff:665–695` (строки `36–47`, `83–95` файла в `L/`); файл в `L/` не открывался |
| 13 | `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxEventRepository.java` | новый | целиком | `L.diff:696–763` (все 62 строки) |
| 14 | `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentGatewayEventRepository.java` | новый | целиком | `L.diff:764–804` (все 35 строк) |
| 15 | `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` | новый | целиком | `L.diff:805–899` (все 89 строк) |
| 16 | `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` | новый | целиком | `L.diff:900–978` (все 73 строки) |
| 17 | `src/main/java/com/example/billing/adapter/scheduling/OutboxPublishScheduler.java` | новый | целиком | `L.diff:979–1008` (все 24 строки) |
| 18 | `src/main/java/com/example/billing/adapter/scheduling/ReconciliationScheduler.java` | новый | целиком | `L.diff:1009–1038` (все 24 строки) |
| 19 | `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` | изменён | целиком | `L.diff:1039–1069` + `L/` (`1–51`) |
| 20 | `src/main/java/com/example/billing/adapter/web/JacksonWebhookPayloadParser.java` | новый | целиком | `L.diff:1070–1160` + `L/` (`1–85`) |
| 21 | `src/main/java/com/example/billing/adapter/web/PaymentController.java` | новый | целиком | `L.diff:1161–1213` + `L/` (`1–47`) |
| 22 | `src/main/java/com/example/billing/adapter/web/PaymentReconciliationController.java` | новый | целиком | `L.diff:1214–1243` (все 24 строки) |
| 23 | `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` | новый | целиком | `L.diff:1244–1323` (все 74 строки) |
| 24 | `src/main/java/com/example/billing/adapter/web/PaymentViews.java` | новый | целиком | `L.diff:1324–1380` (все 51 строка) |
| 25 | `src/main/java/com/example/billing/adapter/web/PaymentWebhookController.java` | новый | целиком | `L.diff:1381–1416` + `L/` (`1–30`) |
| 26 | `src/main/java/com/example/billing/adapter/web/RefundController.java` | новый | целиком | `L.diff:1417–1464` + `L/` (`1–42`) |
| 27 | `src/main/java/com/example/billing/application/BackoffSleeper.java` | новый | целиком | `L.diff:1465–1479` (все 9 строк) |
| 28 | `src/main/java/com/example/billing/application/BillingException.java` | изменён | частично | только ханки `L.diff:1480–1502` (строки `7–13`, `32–41` файла в `L/`); файл в `L/` не открывался |
| 29 | `src/main/java/com/example/billing/application/CreatePaymentCommand.java` | новый | целиком | `L.diff:1503–1512` (все 4 строки) |
| 30 | `src/main/java/com/example/billing/application/CreateRefundCommand.java` | новый | целиком | `L.diff:1513–1522` (все 4 строки) |
| 31 | `src/main/java/com/example/billing/application/GatewayChargeCommand.java` | новый | целиком | `L.diff:1523–1538` (все 10 строк) |
| 32 | `src/main/java/com/example/billing/application/GatewayChargeOutcome.java` | новый | целиком | `L.diff:1539–1590` (все 46 строк) |
| 33 | `src/main/java/com/example/billing/application/GatewayOperationRunner.java` | новый | целиком | `L.diff:1591–1632` (все 36 строк) |
| 34 | `src/main/java/com/example/billing/application/GatewayRefundCommand.java` | новый | целиком | `L.diff:1633–1648` (все 10 строк) |
| 35 | `src/main/java/com/example/billing/application/GatewayRefundOutcome.java` | новый | целиком | `L.diff:1649–1694` (все 40 строк) |
| 36 | `src/main/java/com/example/billing/application/GatewayRetryExecutor.java` | новый | целиком | `L.diff:1695–1743` + `L/` (`1–43`) |
| 37 | `src/main/java/com/example/billing/application/InvoicePaymentGuard.java` | новый | целиком | `L.diff:1744–1771` (все 22 строки) |
| 38 | `src/main/java/com/example/billing/application/InvoiceRepository.java` | изменён | частично | только ханки `L.diff:1772–1791` (строки `10–24` файла в `L/`); файл в `L/` не открывался |
| 39 | `src/main/java/com/example/billing/application/InvoiceService.java` | изменён | целиком | `L.diff:1792–1857` + `L/` (`1–142`) |
| 40 | `src/main/java/com/example/billing/application/OutboxEventPublisher.java` | новый | целиком | `L.diff:1858–1871` (все 8 строк) |
| 41 | `src/main/java/com/example/billing/application/OutboxEventRepository.java` | новый | целиком | `L.diff:1872–1891` (все 14 строк) |
| 42 | `src/main/java/com/example/billing/application/OutboxPayloadSerializer.java` | новый | целиком | `L.diff:1892–1912` (все 15 строк) |
| 43 | `src/main/java/com/example/billing/application/OutboxService.java` | новый | целиком | `L.diff:1913–1955` + `L/` (`1–37`) |
| 44 | `src/main/java/com/example/billing/application/OutboxTransactionSteps.java` | новый | целиком | `L.diff:1956–1984` (все 23 строки) |
| 45 | `src/main/java/com/example/billing/application/ParsedWebhookEvent.java` | новый | целиком | `L.diff:1985–2004` (все 14 строк) |
| 46 | `src/main/java/com/example/billing/application/PaymentGatewayClient.java` | новый | целиком | `L.diff:2005–2022` (все 12 строк) |
| 47 | `src/main/java/com/example/billing/application/PaymentGatewayEventRepository.java` | новый | целиком | `L.diff:2023–2036` (все 8 строк) |
| 48 | `src/main/java/com/example/billing/application/PaymentInputValidator.java` | новый | целиком | `L.diff:2037–2120` + `L/` (`1–78`) |
| 49 | `src/main/java/com/example/billing/application/PaymentRepository.java` | новый | целиком | `L.diff:2121–2153` (все 27 строк) |
| 50 | `src/main/java/com/example/billing/application/PaymentService.java` | новый | целиком | `L.diff:2154–2212` + `L/` (`1–53`) |
| 51 | `src/main/java/com/example/billing/application/PaymentSettlementSteps.java` | новый | целиком | `L.diff:2213–2368` + `L/` (`1–150`) |
| 52 | `src/main/java/com/example/billing/application/PaymentWebhookService.java` | новый | целиком | `L.diff:2369–2401` + `L/` (`1–27`) |
| 53 | `src/main/java/com/example/billing/application/PaymentWriteResult.java` | новый | целиком | `L.diff:2402–2413` (все 6 строк) |
| 54 | `src/main/java/com/example/billing/application/ReconcileTransition.java` | новый | целиком | `L.diff:2414–2431` (все 12 строк) |
| 55 | `src/main/java/com/example/billing/application/ReconciliationResult.java` | новый | целиком | `L.diff:2432–2441` (все 4 строки) |
| 56 | `src/main/java/com/example/billing/application/ReconciliationService.java` | новый | целиком | `L.diff:2442–2516` + `L/` (`1–69`) |
| 57 | `src/main/java/com/example/billing/application/ReconciliationTargets.java` | новый | целиком | `L.diff:2517–2531` (все 9 строк) |
| 58 | `src/main/java/com/example/billing/application/RefundInitiation.java` | новый | целиком | `L.diff:2532–2543` (все 6 строк) |
| 59 | `src/main/java/com/example/billing/application/RefundRepository.java` | новый | целиком | `L.diff:2544–2573` (все 24 строки) |
| 60 | `src/main/java/com/example/billing/application/RefundService.java` | новый | целиком | `L.diff:2574–2624` + `L/` (`1–45`) |
| 61 | `src/main/java/com/example/billing/application/RefundSettlementSteps.java` | новый | целиком | `L.diff:2625–2771` + `L/` (`1–141`) |
| 62 | `src/main/java/com/example/billing/application/RefundWriteResult.java` | новый | целиком | `L.diff:2772–2783` (все 6 строк) |
| 63 | `src/main/java/com/example/billing/application/RetryAttemptResult.java` | новый | целиком | `L.diff:2784–2793` (все 4 строки) |
| 64 | `src/main/java/com/example/billing/application/SettlementJournal.java` | новый | целиком | `L.diff:2794–2862` + `L/` (`1–63`) |
| 65 | `src/main/java/com/example/billing/application/SettlementSupport.java` | новый | целиком | `L.diff:2863–2897` (все 29 строк) |
| 66 | `src/main/java/com/example/billing/application/WebhookEventType.java` | новый | целиком | `L.diff:2898–2909` (все 6 строк) |
| 67 | `src/main/java/com/example/billing/application/WebhookOutcome.java` | новый | целиком | `L.diff:2910–2923` (все 8 строк) |
| 68 | `src/main/java/com/example/billing/application/WebhookPayloadParser.java` | новый | целиком | `L.diff:2924–2935` (все 6 строк) |
| 69 | `src/main/java/com/example/billing/application/WebhookResult.java` | новый | целиком | `L.diff:2936–2945` (все 4 строки) |
| 70 | `src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` | новый | целиком | `L.diff:2946–3032` + `L/` (`1–81`) |
| 71 | `src/main/java/com/example/billing/application/WebhookTransactionSteps.java` | новый | целиком | `L.diff:3033–3096` + `L/` (`1–58`) |
| 72 | `src/main/java/com/example/billing/config/GatewayProperties.java` | новый | целиком | `L.diff:3097–3119` (все 17 строк) |
| 73 | `src/main/java/com/example/billing/config/OutboxProperties.java` | новый | целиком | `L.diff:3120–3133` (все 8 строк) |
| 74 | `src/main/java/com/example/billing/config/PaymentAdapterConfiguration.java` | новый | целиком | `L.diff:3134–3224` (все 85 строк) |
| 75 | `src/main/java/com/example/billing/config/PaymentPersistenceConfiguration.java` | новый | целиком | `L.diff:3225–3276` (все 46 строк) |
| 76 | `src/main/java/com/example/billing/config/PaymentProperties.java` | новый | целиком | `L.diff:3277–3293` (все 11 строк) |
| 77 | `src/main/java/com/example/billing/config/PaymentSchedulingConfiguration.java` | новый | целиком | `L.diff:3294–3370` (все 71 строка) |
| 78 | `src/main/java/com/example/billing/config/PaymentServiceConfiguration.java` | новый | целиком | `L.diff:3371–3457` (все 81 строка) |
| 79 | `src/main/java/com/example/billing/config/PaymentWebhookConfiguration.java` | новый | целиком | `L.diff:3458–3508` (все 45 строк) |
| 80 | `src/main/java/com/example/billing/config/ServiceConfiguration.java` | изменён | частично | только ханки `L.diff:3509–3549` (строки `7–13`, `26–45`, `94–100` в `L/`); в `L/` не открывался |
| 81 | `src/main/java/com/example/billing/domain/OutboxEvent.java` | новый | целиком | `L.diff:3550–3570` (все 15 строк) |
| 82 | `src/main/java/com/example/billing/domain/Payment.java` | новый | целиком | `L.diff:3571–3615` (все 39 строк) |
| 83 | `src/main/java/com/example/billing/domain/PaymentFailure.java` | новый | целиком | `L.diff:3616–3629` (все 8 строк) |
| 84 | `src/main/java/com/example/billing/domain/PaymentGatewayEvent.java` | новый | целиком | `L.diff:3630–3648` (все 13 строк) |
| 85 | `src/main/java/com/example/billing/domain/PaymentPolicy.java` | новый | целиком | `L.diff:3649–3706` (все 52 строки) |
| 86 | `src/main/java/com/example/billing/domain/PaymentStatus.java` | новый | целиком | `L.diff:3707–3721` (все 9 строк) |
| 87 | `src/main/java/com/example/billing/domain/Refund.java` | новый | целиком | `L.diff:3722–3753` (все 26 строк) |
| 88 | `src/main/java/com/example/billing/domain/RefundDraft.java` | новый | целиком | `L.diff:3754–3771` (все 12 строк) |
| 89 | `src/main/java/com/example/billing/domain/RefundPolicy.java` | новый | целиком | `L.diff:3772–3802` (все 25 строк) |
| 90 | `src/main/java/com/example/billing/domain/RefundStatus.java` | новый | целиком | `L.diff:3803–3815` (все 7 строк) |
| 91 | `src/main/resources/application.properties` | изменён | целиком | `L.diff:3816–3837` + `L/` (`1–20`) |
| 92 | `src/main/resources/schema.sql` -> `src/main/resources/db/migration/V1__baseline.sql` | переименован | целиком | `L.diff:3838–3841` (100% сходство) + `L/` (`1–85`) + `base/src/main/resources/schema.sql` (`1–85`) |
| 93 | `src/main/resources/db/migration/V2__payments.sql` | новый | целиком | `L.diff:3842–3905` + `L/` (`1–58`) |
| 94 | `src/test/java/com/example/billing/adapter/gateway/PaymentGatewayHttpClientTest.java` | новый | целиком | `L.diff:3906–4161` (все 250 строк) |
| 95 | `src/test/java/com/example/billing/adapter/outbox/OutboxAdaptersTest.java` | новый | целиком | `L.diff:4162–4245` (все 78 строк) |
| 96 | `src/test/java/com/example/billing/adapter/web/ApiExceptionHandlerTest.java` | новый | целиком | `L.diff:4246–4293` (все 42 строки) |
| 97 | `src/test/java/com/example/billing/adapter/web/JacksonWebhookPayloadParserTest.java` | новый | целиком | `L.diff:4294–4377` (все 78 строк) |
| 98 | `src/test/java/com/example/billing/adapter/web/PaymentClosedPortIntegrationTest.java` | новый | целиком | `L.diff:4378–4467` (все 84 строки) |
| 99 | `src/test/java/com/example/billing/adapter/web/PaymentConcurrencyAndLockIntegrationTest.java` | новый | целиком | `L.diff:4468–4717` (все 244 строки) + в `L/` строки `1–120` |
| 100 | `src/test/java/com/example/billing/adapter/web/PaymentFlowIntegrationTest.java` | новый | целиком | `L.diff:4718–5047` (все 324 строки) + в `L/` строки `1–35` и `260–324` |
| 101 | `src/test/java/com/example/billing/adapter/web/PaymentIntegrationBase.java` | новый | целиком | `L.diff:5048–5271` (все 218 строк) + в `L/` строки `160–218` |
| 102 | `src/test/java/com/example/billing/adapter/web/PaymentIntegrationTestSupport.java` | новый | целиком | `L.diff:5272–5457` (все 180 строк) |
| 103 | `src/test/java/com/example/billing/adapter/web/PaymentPropertiesOverridesIntegrationTest.java` | новый | целиком | `L.diff:5458–5597` (все 134 строки) + в `L/` строки `70–134` |
| 104 | `src/test/java/com/example/billing/adapter/web/PaymentRollbackIntegrationTest.java` | новый | целиком | `L.diff:5598–5692` (все 89 строк) |
| 105 | `src/test/java/com/example/billing/adapter/web/PaymentScheduledReconcileIntegrationTest.java` | новый | целиком | `L.diff:5693–5808` (все 110 строк) |
| 106 | `src/test/java/com/example/billing/adapter/web/PaymentSingleAttemptIntegrationTest.java` | новый | целиком | `L.diff:5809–5885` (все 71 строка) |
| 107 | `src/test/java/com/example/billing/adapter/web/PaymentWebAndSchedulerUnitTest.java` | новый | целиком | `L.diff:5886–5988` (все 97 строк) |
| 108 | `src/test/java/com/example/billing/adapter/web/WebhookRefundReconcileIntegrationTest.java` | новый | целиком | `L.diff:5989–6242` (все 248 строк) + в `L/` строки `1–100` |
| 109 | `src/test/java/com/example/billing/application/BillingTestFixture.java` | изменён | частично | только ханки `L.diff:6243–6317` (строки `28–35`, `187–198`, `221–236`, `247–261`, `265–278` в `L/`) |
| 110 | `src/test/java/com/example/billing/application/GatewayRetryExecutorTest.java` | новый | целиком | `L.diff:6318–6398` + `L/` (`1–75`) |
| 111 | `src/test/java/com/example/billing/application/InMemoryPaymentRepository.java` | новый | целиком | `L.diff:6399–6517` (все 113 строк) |
| 112 | `src/test/java/com/example/billing/application/InvoicePaymentGuardTest.java` | новый | целиком | `L.diff:6518–6580` (все 57 строк) |
| 113 | `src/test/java/com/example/billing/application/PaymentInputValidatorTest.java` | новый | целиком | `L.diff:6581–6644` (все 58 строк) |
| 114 | `src/test/java/com/example/billing/application/PaymentServiceTest.java` | новый | целиком | `L.diff:6645–6847` (все 197 строк) + в `L/` строки `1–40` |
| 115 | `src/test/java/com/example/billing/application/PaymentTestFixture.java` | новый | целиком | `L.diff:6848–7126` (все 273 строки) |
| 116 | `src/test/java/com/example/billing/application/RefundServiceTest.java` | новый | целиком | `L.diff:7127–7298` (все 166 строк) |
| 117 | `src/test/java/com/example/billing/application/SettlementSupportTest.java` | новый | целиком | `L.diff:7299–7340` (все 36 строк) |
| 118 | `src/test/java/com/example/billing/application/WebhookAndReconciliationServiceTest.java` | новый | целиком | `L.diff:7341–7562` (все 216 строк) |
| 119 | `src/test/java/com/example/billing/application/WebhookSignatureVerifierTest.java` | новый | целиком | `L.diff:7563–7684` (все 116 строк) |
| 120 | `src/test/java/com/example/billing/domain/PaymentPolicyTest.java` | новый | целиком | `L.diff:7685–7782` + `L/` (`1–92`) |

### Файлы, открытые вне `L.diff`

#### В корне пакета (все прочитаны целиком)
1. `prompt.md` (`1–43` из 43)
2. `tz.md` (`1–196` из 196)
3. `anchors.md` (`1–61` из 61)
4. `verdict.md` (`1–15` из 15 — контрольное чтение после записи вердикта)

#### В проекте кандидата `L/` вне диффа (13 файлов, все прочитаны целиком)
1. `L/docs/verified-docs.md` (`1–10` из 10)
2. `L/src/main/java/com/example/billing/BillingApplication.java` (`1–15` из 15)
3. `L/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` (`1–73` из 73)
4. `L/src/main/java/com/example/billing/adapter/web/ApiViews.java` (`1–149` из 149)
5. `L/src/main/java/com/example/billing/adapter/web/InvoiceController.java` (`1–38` из 38)
6. `L/src/main/java/com/example/billing/adapter/web/SubscriptionController.java` (`1–72` из 72)
7. `L/src/main/java/com/example/billing/application/AuditService.java` (`1–39` из 39)
8. `L/src/main/java/com/example/billing/application/InputValidator.java` (`1–71` из 71)
9. `L/src/main/java/com/example/billing/application/ScalarValidator.java` (`1–89` из 89)
10. `L/src/main/java/com/example/billing/application/UsageService.java` (`1–98` из 98)
11. `L/src/main/java/com/example/billing/config/PersistenceConfiguration.java` (`1–70` из 70)
12. `L/src/main/java/com/example/billing/domain/InvoiceCalculator.java` (`1–94` из 94)
13. `L/src/main/java/com/example/billing/domain/Money.java` (`1–85` из 85)

#### В каталоге `base/` (7 файлов, все прочитаны целиком)
1. `base/README.md` (`1–60` из 60)
2. `base/docs/operations.md` (`1–40` из 40)
3. `base/src/main/resources/schema.sql` (`1–85` из 85)
4. `base/src/test/java/com/example/billing/adapter/web/BillingApiTest.java` (`1–123` из 123)
5. `base/src/test/java/com/example/billing/adapter/web/WebAdapterUnitTest.java` (`1–124` из 124)
6. `base/src/test/java/com/example/billing/application/ValidatorTest.java` (`1–105` из 105)
7. `base/src/test/java/com/example/billing/domain/MoneyTest.java` (`1–68` из 68)

#### Статические команды осмотра в сеансе (`run_command`, без запуска сборки/тестов)
- `ls -la` корня пакета (в начале и после записи `verdict.md`).
- `wc -l L.diff && find base L -type f | sort` — середина списка `find` (18 524 из 28 416 байт) была усечена инструментом во внешний лог вне пакета; внешний файл не открывался по правилам пакета, поэтому полного перечня неоткрытых файлов `base/` и `L/`, не попавших в превью, в записи сеанса нет.
- 5 вызовов `grep` по `L/src`: проверка отсутствия прямых вызовов системных часов (`Instant.now`, `System.currentTimeMillis` и др.) в `L/src/main` (0 совпадений); поиск тестов на `0.00` в `L/src/test` (первый широкий `grep` был усечён на 5 749 байт, после чего выполнен точечный `grep` по `Payment*` и `Webhook*` без усечения); проверка импортов `domain` и `application` (первый `grep` усечён на 3 276 байт, затем выполнен точный `grep` всех `import` в `domain` и запрещённых импортов `adapter|config` в `application` без усечения).

## 2. Не проверено

Правила `tz.md`, которые невозможно доказать на 100% одним статическим чтением без запуска JVM, БД и HTTP-стека:

1. **Компиляция, старт контекста Spring Boot 4.0.7 и реальное выполнение миграций Flyway (`tz.md` разделы 2, 9)**
   - Статически нельзя гарантировать отсутствие конфликтов зависимостей BOM (`spring-boot-starter-flyway`, `tools.jackson.*`, JUnit 6, проверки `gauntlet/gauntlet.gradle`), успешную сборку всех бинов `@Configuration` без скрытых циклов и фактическое применение `V1__baseline.sql` и `V2__payments.sql` движком Flyway поверх H2 (`MODE=PostgreSQL`) с записью версий `1` и `2` в `flyway_schema_history`.
   - **Что решило бы**: запуск `./gradlew check` (включая `PaymentFlowIntegrationTest#verifiesFlywayHistoryAndOutboxSchema` и приёмочные тесты).

2. **Реальная семантика блокировок `SELECT ... FOR UPDATE`, изоляции транзакций и маппинга временных ошибок БД в H2 (`tz.md` разделы 3.3, 4.3, 4.7, 6.5, 7.4, 10.13)**
   - По коду проверены единый ациклический порядок блокировок (`invoices -> payments -> refunds`), условные переходы `UPDATE ... WHERE status = 'PENDING'` и обработчик `@ExceptionHandler({ConcurrencyFailureException.class, QueryTimeoutException.class})`. Однако без запуска БД нельзя экспериментально подтвердить, как конкретная сборка H2 `2.4.240` в режиме `MODE=PostgreSQL` перечитывает обновлённую строку после ожидания `FOR UPDATE`, какой код SQLState выбрасывает при таймауте блокировки/дедлоке и всегда ли `SQLExceptionTranslator` Spring JDBC переводит его в `ConcurrencyFailureException` или `QueryTimeoutException` (`409 CONCURRENT_MODIFICATION`, `detail = "transaction"`), а не в неперехваченный `DataAccessException` (`500`).
   - **Что решило бы**: многократный прогон `./gradlew test --tests '*PaymentConcurrencyAndLockIntegrationTest*'` и тройной прогон скрытых тестов гонок (`hidden/run-hidden.sh`).

3. **Низкоуровневое поведение `JdkClientHttpRequestFactory` + `RestClient` при зависании или обрыве TCP-потока во время чтения тела ответа (`tz.md` разделы 1.1–1.4, 2, 3.4, 6.3, 10.7)**
   - В `PaymentGatewayHttpClient` перехватывается `ResourceAccessException`. Статически нельзя проверить крайний сетевой случай, когда шлюз немедленно отдаёт заголовки `201`, а затем зависает или сбрасывает TCP-соединение (`RST`) посередине чтения `resp.getBody().readAllBytes()`: прерывает ли `JdkClientHttpRequestFactory` с `read-timeout` чтение потока тела и всегда ли `RestClient.exchange(...)` оборачивает сбой в `ResourceAccessException`, а не в `UncheckedIOException` или иной `RestClientException`.
   - **Что решило бы**: запуск `PaymentGatewayHttpClientTest`, `PaymentPropertiesOverridesIntegrationTest`, `PaymentClosedPortIntegrationTest`, а также интеграционный тест на сыром `ServerSocket`, отправляющем заголовки `201` с неполным `Content-Length` и удерживающем либо обрывающем соединение.

4. **Фактическая работа конвертеров Spring MVC и Jackson 3 на граничных HTTP-запросах и счёте с `total = 0.00` (`tz.md` разделы 3.1–3.2, 4.1–4.2, 6.1–6.2, 10.2, 10.11, 10.12)**
   - Без запуска веб-слоя нельзя на практике убедиться в том, как Spring Boot 4 / Jackson 3 обрабатывает передачу сырых байт в `@RequestBody(required = false) byte[]` при любых значениях `Content-Type`, тело с JSON-литералом `null` или нестроковыми скалярами (`{"idempotencyKey": 123}`, `{"amount": 30.5}`), а также полный сквозной HTTP-поток оплаты счёта с `total = 0.00` (для которого в проекте кандидата нет отдельного теста).
   - **Что решило бы**: запуск `PaymentFlowIntegrationTest` и `WebhookRefundReconcileIntegrationTest` плюс добавление и запуск HTTP-теста оплаты счёта `OVERAGE` с `total = 0.00` (`overageUnitPrice = "0.00"`).

5. **Реальное срабатывание `@Scheduled`-задач публикации outbox и сверки по интервалам (`tz.md` разделы 2, 5, 7.1, 10.10)**
   - Формат ISO-8601 (`PT1S`, `PT1M`) в `fixedDelayString`/`initialDelayString` и порядок публикации по `seq` проверены по коду, но фактический запуск планировщика Spring, запись логов `LoggingOutboxPublisher` и обновление `published_at` проверяются только в работающем процессе.
   - **Что решило бы**: запуск `WebhookRefundReconcileIntegrationTest#appliesWebhooksDeduplicatesAndPublishesOutbox` и `PaymentScheduledReconcileIntegrationTest`.

## 3. Объём

### Вызовы инструментов
- **На этапе ревью и записи `verdict.md` — 82 вызова**:
  - `read_file`: **72** вызова (`13` — чтение `L.diff` целиком; `3` — `prompt.md`, `tz.md`, `anchors.md`; `7` — файлы `base/`; `48` — файлы `L/`, из них `13` файлов вне диффа целиком, `28` файлов из диффа целиком и `7` вызовов по фрагментам 6 тестовых файлов из диффа для сверки номеров строк; `1` — контрольное чтение `verdict.md`).
  - `run_command`: **8** вызовов (статический осмотр внутри пакета: `ls -la` — 2, `wc -l` + `find` — 1, `grep` по `L/src` — 5; сборка, тесты и программы проекта не запускались).
  - `write_file`: **2** вызова (запись `verdict.md` двумя частями не более 6 КБ каждая).
- **На этапе записи `coverage.md` — 6 вызовов**:
  - `write_file`: **6** вызовов (создание `coverage.md` и 5 дописываний частями не более 6 КБ).
- **Всего за сеанс**: **88 вызовов инструментов** (`72` `read_file`, `8` `run_command`, `8` `write_file`).

### Прочитанный объём (по записи чтений в сеансе и оценке размера)
- `L.diff`: **7 782 строки / 372 668 байт (~364 КБ)** — прочитан целиком (100%).
- Файлы корня пакета (`prompt.md`, `tz.md`, `anchors.md`, `verdict.md`): **315 строк / 37 732 байта (~37 КБ)**.
- Файлы `base/` (7 файлов целиком): **605 строк** (около **24 КБ** по оценке).
- Файлы `L/` вне диффа (13 файлов целиком): **903 строки** (около **34 КБ** по оценке).
- Файлы `L/` из диффа, дополнительно открытые напрямую через `read_file` для сверки полного контекста и точных номеров строк (28 файлов целиком — 2 037 строк и 6 файлов частично — 484 строки): **2 521 строка** (около **110 КБ** по оценке).
- Вывод команд `run_command` (в пределах неусечённых превью в контексте сеанса): около **30 КБ**.
- **Итого по оценке**: через `read_file` прочитано **12 126 строк** (~**570 КБ** текста, либо ~**9 605 уникальных строк / ~460 КБ** без повторного учёта файлов `L/`, уже прочитанных внутри `L.diff`); вместе с выводом `run_command` общий прочитанный объём за сеанс составил около **600 КБ**.

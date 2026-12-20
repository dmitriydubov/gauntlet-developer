# Отчёт о покрытии и действиях в сеансе (кандидат `G`)

## 1. Покрытие

### 1.1. Файлы из `G.diff`

Сам файл `G.diff` (все 9 037 строк, 119 файловых секций `diff --git`) прочитан **целиком** за 15 вызовов `read_file`: вызов `1–800` вернул строки `1–601` (усечение на лимите 46 080 байт), далее без пропусков прочитаны диапазоны `600–1200`, `1201–1800`, `1801–2400`, `2401–3000`, `3001–3600`, `3601–4200`, `4201–4800`, `4801–5400`, `5401–6000`, `6001–6600`, `6601–7200`, `7201–7800`, `7801–8420`, `8421–9037`.

Ниже по каждому из 119 файлов `G.diff` указано покрытие как по диффу (для новых файлов дифф содержит 100% текста файла), так и по прямому открытию файла в `G/` (и `base/`):

| № | Файл в `G.diff` | Статус чтения |
|---|---|---|
| 1 | `README.md` | Целиком: дифф (`G.diff:1–72`), `G/README.md` (`1–86` из 86) и `base/README.md` (`1–60` из 60) |
| 2 | `build.gradle` | Целиком: дифф (`G.diff:73–84`) и `G/build.gradle` (`1–35` из 35) |
| 3 | `docs/operations.md` | Целиком: дифф (`G.diff:85–196`) и `G/docs/operations.md` (`1–117` из 117); `base/docs/operations.md` отдельно не открыт |
| 4 | `risk-waivers.txt` | Целиком в `G.diff` (`197–206`, новый файл); отдельно в `G/` не открыт |
| 5 | `src/main/java/com/example/billing/adapter/gateway/GatewayClientSettings.java` | Целиком в `G.diff` (`207–226`, новый файл); отдельно в `G/` не открыт |
| 6 | `src/main/java/com/example/billing/adapter/gateway/JacksonGatewayEventParser.java` | Целиком: в `G.diff` (`227–285`) и в `G/` (`1–53` из 53) |
| 7 | `src/main/java/com/example/billing/adapter/gateway/RestClientPaymentGateway.java` | Целиком: в `G.diff` (`286–485`) и в `G/` (`1–194` из 194) |
| 8 | `src/main/java/com/example/billing/adapter/outbox/LoggingEventPublisher.java` | Целиком в `G.diff` (`486–512`, новый файл); отдельно в `G/` не открыт |
| 9 | `src/main/java/com/example/billing/adapter/outbox/OutboxPublishJob.java` | Целиком в `G.diff` (`513–551`, новый файл); отдельно в `G/` не открыт |
| 10 | `src/main/java/com/example/billing/adapter/persistence/JdbcGatewayEventRepository.java` | Целиком в `G.diff` (`552–591`, новый файл); отдельно в `G/` не открыт |
| 11 | `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` | Дифф целиком (`G.diff:592–622`), сам файл частично (строки `36–47`, `83–95` через ханки диффа; отдельно в `G/` и `base/` не открыт) |
| 12 | `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxRepository.java` | Целиком в `G.diff` (`623–694`, новый файл); отдельно в `G/` не открыт |
| 13 | `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` | Целиком в `G.diff` (`695–835`, новый файл); отдельно в `G/` не открыт |
| 14 | `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` | Целиком в `G.diff` (`836–955`, новый файл); отдельно в `G/` не открыт |
| 15 | `src/main/java/com/example/billing/adapter/scheduling/PaymentReconciliationJob.java` | Целиком: в `G.diff` (`956–986`) и в `G/` (`1–25` из 25) |
| 16 | `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` | Целиком: дифф (`G.diff:987–1022`) и `G/.../ApiExceptionHandler.java` (`1–53` из 53) |
| 17 | `src/main/java/com/example/billing/adapter/web/PaymentApiViews.java` | Целиком в `G.diff` (`1023–1084`, новый файл); отдельно в `G/` не открыт |
| 18 | `src/main/java/com/example/billing/adapter/web/PaymentController.java` | Целиком в `G.diff` (`1085–1141`, новый файл); отдельно в `G/` не открыт |
| 19 | `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` | Целиком в `G.diff` (`1142–1224`, новый файл); отдельно в `G/` не открыт |
| 20 | `src/main/java/com/example/billing/adapter/web/PaymentWebhookController.java` | Целиком в `G.diff` (`1225–1263`, новый файл); отдельно в `G/` не открыт |
| 21 | `src/main/java/com/example/billing/adapter/web/ReconciliationController.java` | Целиком в `G.diff` (`1264–1293`, новый файл); отдельно в `G/` не открыт |
| 22 | `src/main/java/com/example/billing/adapter/web/RefundController.java` | Целиком в `G.diff` (`1294–1345`, новый файл); отдельно в `G/` не открыт |
| 23 | `src/main/java/com/example/billing/application/BillingException.java` | Дифф целиком (`G.diff:1346–1370`), сам файл частично (строки `9–16`, `48–57` через ханки диффа; отдельно в `G/` и `base/` не открыт) |
| 24 | `src/main/java/com/example/billing/application/ChargeOutcome.java` | Целиком в `G.diff` (`1371–1406`, новый файл); отдельно в `G/` не открыт |
| 25 | `src/main/java/com/example/billing/application/ChargeReply.java` | Целиком в `G.diff` (`1407–1429`, новый файл); отдельно в `G/` не открыт |
| 26 | `src/main/java/com/example/billing/application/ChargeRequest.java` | Целиком в `G.diff` (`1430–1448`, новый файл); отдельно в `G/` не открыт |
| 27 | `src/main/java/com/example/billing/application/CreatePaymentCommand.java` | Целиком в `G.diff` (`1449–1461`, новый файл); отдельно в `G/` не открыт |
| 28 | `src/main/java/com/example/billing/application/CreateRefundCommand.java` | Целиком в `G.diff` (`1462–1475`, новый файл); отдельно в `G/` не открыт |
| 29 | `src/main/java/com/example/billing/application/EventPublisher.java` | Целиком в `G.diff` (`1476–1492`, новый файл); отдельно в `G/` не открыт |
| 30 | `src/main/java/com/example/billing/application/GatewayEventParser.java` | Целиком в `G.diff` (`1493–1510`, новый файл); отдельно в `G/` не открыт |
| 31 | `src/main/java/com/example/billing/application/GatewayEventRepository.java` | Целиком в `G.diff` (`1511–1527`, новый файл); отдельно в `G/` не открыт |
| 32 | `src/main/java/com/example/billing/application/GatewayLookup.java` | Целиком в `G.diff` (`1528–1558`, новый файл); отдельно в `G/` не открыт |
| 33 | `src/main/java/com/example/billing/application/GatewayOutcomes.java` | Целиком в `G.diff` (`1559–1627`, новый файл); отдельно в `G/` не открыт |
| 34 | `src/main/java/com/example/billing/application/GatewayResult.java` | Целиком в `G.diff` (`1628–1658`, новый файл); отдельно в `G/` не открыт |
| 35 | `src/main/java/com/example/billing/application/GatewayRetrier.java` | Целиком: в `G.diff` (`1659–1720`) и в `G/` (`1–56` из 56) |
| 36 | `src/main/java/com/example/billing/application/InvoiceRepository.java` | Дифф целиком (`G.diff:1721–1746`), сам файл частично (строки `10–30` нового файла через ханки диффа; отдельно в `G/` и `base/` не открыт) |
| 37 | `src/main/java/com/example/billing/application/InvoiceService.java` | Целиком: дифф (`G.diff:1747–1803`) и `G/.../InvoiceService.java` (`1–146` из 146) |
| 38 | `src/main/java/com/example/billing/application/JsonPayload.java` | Целиком в `G.diff` (`1804–1861`, новый файл); отдельно в `G/` не открыт |
| 39 | `src/main/java/com/example/billing/application/OutboxPublishResult.java` | Целиком в `G.diff` (`1862–1882`, новый файл); отдельно в `G/` не открыт |
| 40 | `src/main/java/com/example/billing/application/OutboxRelay.java` | Целиком в `G.diff` (`1883–1923`, новый файл); отдельно в `G/` не открыт |
| 41 | `src/main/java/com/example/billing/application/OutboxRepository.java` | Целиком в `G.diff` (`1924–1949`, новый файл); отдельно в `G/` не открыт |
| 42 | `src/main/java/com/example/billing/application/OutboxService.java` | Целиком в `G.diff` (`1950–2028`, новый файл); отдельно в `G/` не открыт |
| 43 | `src/main/java/com/example/billing/application/PaymentGateway.java` | Целиком в `G.diff` (`2029–2049`, новый файл); отдельно в `G/` не открыт |
| 44 | `src/main/java/com/example/billing/application/PaymentRecorder.java` | Целиком: в `G.diff` (`2050–2232`) и в `G/` (`1–177` из 177) |
| 45 | `src/main/java/com/example/billing/application/PaymentRepository.java` | Целиком в `G.diff` (`2233–2280`, новый файл); отдельно в `G/` не открыт |
| 46 | `src/main/java/com/example/billing/application/PaymentService.java` | Целиком: в `G.diff` (`2281–2345`) и в `G/` (`1–59` из 59) |
| 47 | `src/main/java/com/example/billing/application/PaymentTransition.java` | Целиком в `G.diff` (`2346–2363`, новый файл); отдельно в `G/` не открыт |
| 48 | `src/main/java/com/example/billing/application/PaymentWriteResult.java` | Целиком в `G.diff` (`2364–2378`, новый файл); отдельно в `G/` не открыт |
| 49 | `src/main/java/com/example/billing/application/RawGatewayEvent.java` | Целиком в `G.diff` (`2379–2406`, новый файл); отдельно в `G/` не открыт |
| 50 | `src/main/java/com/example/billing/application/ReconciliationResult.java` | Целиком в `G.diff` (`2407–2424`, новый файл); отдельно в `G/` не открыт |
| 51 | `src/main/java/com/example/billing/application/ReconciliationService.java` | Целиком: в `G.diff` (`2425–2534`) и в `G/` (`1–104` из 104) |
| 52 | `src/main/java/com/example/billing/application/ReconciliationSettings.java` | Целиком в `G.diff` (`2535–2551`, новый файл); отдельно в `G/` не открыт |
| 53 | `src/main/java/com/example/billing/application/RefundOutcome.java` | Целиком в `G.diff` (`2552–2576`, новый файл); отдельно в `G/` не открыт |
| 54 | `src/main/java/com/example/billing/application/RefundRecorder.java` | Целиком: в `G.diff` (`2577–2707`) и в `G/` (`1–125` из 125) |
| 55 | `src/main/java/com/example/billing/application/RefundReply.java` | Целиком в `G.diff` (`2708–2728`, новый файл); отдельно в `G/` не открыт |
| 56 | `src/main/java/com/example/billing/application/RefundRepository.java` | Целиком в `G.diff` (`2729–2767`, новый файл); отдельно в `G/` не открыт |
| 57 | `src/main/java/com/example/billing/application/RefundRequest.java` | Целиком в `G.diff` (`2768–2786`, новый файл); отдельно в `G/` не открыт |
| 58 | `src/main/java/com/example/billing/application/RefundService.java` | Целиком в `G.diff` (`2787–2846`, новый файл); отдельно в `G/` не открыт |
| 59 | `src/main/java/com/example/billing/application/RefundTransition.java` | Целиком в `G.diff` (`2847–2864`, новый файл); отдельно в `G/` не открыт |
| 60 | `src/main/java/com/example/billing/application/RefundWriteResult.java` | Целиком в `G.diff` (`2865–2879`, новый файл); отдельно в `G/` не открыт |
| 61 | `src/main/java/com/example/billing/application/RetrySettings.java` | Целиком в `G.diff` (`2880–2898`, новый файл); отдельно в `G/` не открыт |
| 62 | `src/main/java/com/example/billing/application/ScalarValidator.java` | Целиком: дифф (`G.diff:2899–2947`), `G/.../ScalarValidator.java` (`1–113` из 113) и `base/.../ScalarValidator.java` (`1–89` из 89) |
| 63 | `src/main/java/com/example/billing/application/Sleeper.java` | Целиком в `G.diff` (`2948–2965`, новый файл); отдельно в `G/` не открыт |
| 64 | `src/main/java/com/example/billing/application/WebhookOutcome.java` | Целиком в `G.diff` (`2966–2979`, новый файл); отдельно в `G/` не открыт |
| 65 | `src/main/java/com/example/billing/application/WebhookResult.java` | Целиком в `G.diff` (`2980–2992`, новый файл); отдельно в `G/` не открыт |
| 66 | `src/main/java/com/example/billing/application/WebhookService.java` | Целиком: в `G.diff` (`2993–3071`) и в `G/` (`1–73` из 73) |
| 67 | `src/main/java/com/example/billing/application/WebhookSettings.java` | Целиком в `G.diff` (`3072–3094`, новый файл); отдельно в `G/` не открыт |
| 68 | `src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` | Целиком: в `G.diff` (`3095–3175`) и в `G/` (`1–75` из 75) |
| 69 | `src/main/java/com/example/billing/config/GatewayProperties.java` | Целиком в `G.diff` (`3176–3209`, новый файл); отдельно в `G/` не открыт |
| 70 | `src/main/java/com/example/billing/config/OutboxProperties.java` | Целиком в `G.diff` (`3210–3228`, новый файл); отдельно в `G/` не открыт |
| 71 | `src/main/java/com/example/billing/config/PaymentConfiguration.java` | Целиком в `G.diff` (`3229–3424`, новый файл); отдельно в `G/` не открыт |
| 72 | `src/main/java/com/example/billing/config/PaymentProperties.java` | Целиком в `G.diff` (`3425–3444`, новый файл); отдельно в `G/` не открыт |
| 73 | `src/main/java/com/example/billing/config/ServiceConfiguration.java` | Целиком по базе + диффу: дифф (`G.diff:3445–3472`) и `base/.../ServiceConfiguration.java` (`1–102` из 102); `G/.../ServiceConfiguration.java` отдельно не открыт |
| 74 | `src/main/java/com/example/billing/domain/GatewayEvent.java` | Целиком в `G.diff` (`3473–3495`, новый файл); отдельно в `G/` не открыт |
| 75 | `src/main/java/com/example/billing/domain/GatewayEventType.java` | Целиком в `G.diff` (`3496–3531`, новый файл); отдельно в `G/` не открыт |
| 76 | `src/main/java/com/example/billing/domain/OutboxEvent.java` | Целиком в `G.diff` (`3532–3555`, новый файл); отдельно в `G/` не открыт |
| 77 | `src/main/java/com/example/billing/domain/Payment.java` | Целиком в `G.diff` (`3556–3585`, новый файл); отдельно в `G/` не открыт |
| 78 | `src/main/java/com/example/billing/domain/PaymentPolicy.java` | Целиком в `G.diff` (`3586–3738`, новый файл); отдельно в `G/` не открыт |
| 79 | `src/main/java/com/example/billing/domain/PaymentStatus.java` | Целиком в `G.diff` (`3739–3753`, новый файл); отдельно в `G/` не открыт |
| 80 | `src/main/java/com/example/billing/domain/Refund.java` | Целиком в `G.diff` (`3754–3778`, новый файл); отдельно в `G/` не открыт |
| 81 | `src/main/java/com/example/billing/domain/RefundStatus.java` | Целиком в `G.diff` (`3779–3791`, новый файл); отдельно в `G/` не открыт |
| 82 | `src/main/resources/application.properties` | Дифф целиком (`G.diff:3792–3819`), сам файл частично (строки `5–26` из 26 через ханк диффа; строки `1–4` отдельно в `G/` и `base/` не открывались) |
| 83 | `src/main/resources/schema.sql` → `src/main/resources/db/migration/V1__baseline.sql` | Целиком: заголовок переименования (`G.diff:3820–3823`), `base/src/main/resources/schema.sql` (`1–85` из 85) и `G/src/main/resources/db/migration/V1__baseline.sql` (`1–85` из 85) |
| 84 | `src/main/resources/db/migration/V2__payments.sql` | Целиком в `G.diff` (`3824–3885`, новый файл); отдельно в `G/` не открыт |
| 85 | `src/test/java/com/example/billing/ArchitectureTest.java` | Целиком в `G.diff` (`3886–3977`, новый файл); отдельно в `G/` не открыт |
| 86 | `src/test/java/com/example/billing/DocumentationTest.java` | Целиком в `G.diff` (`3978–4037`, новый файл); отдельно в `G/` не открыт |
| 87 | `src/test/java/com/example/billing/adapter/gateway/RestClientPaymentGatewayTest.java` | Целиком в `G.diff` (`4038–4236`, новый файл); в `G/` дополнительно открыт частично (строки `65–90` из 193) |
| 88 | `src/test/java/com/example/billing/adapter/outbox/LoggingEventPublisherTest.java` | Целиком в `G.diff` (`4237–4274`, новый файл); отдельно в `G/` не открыт |
| 89 | `src/test/java/com/example/billing/adapter/web/PaymentErrorMappingTest.java` | Целиком в `G.diff` (`4275–4336`, новый файл); отдельно в `G/` не открыт |
| 90 | `src/test/java/com/example/billing/application/BillingTestFixture.java` | Дифф целиком (`G.diff:4337–4382`), сам файл частично (строки `185–195`, `218–237`, `253–259` через ханки диффа; отдельно в `G/` и `base/` не открыт) |
| 91 | `src/test/java/com/example/billing/application/ClockSourceTest.java` | Целиком в `G.diff` (`4383–4478`, новый файл); отдельно в `G/` не открыт |
| 92 | `src/test/java/com/example/billing/application/FakePaymentGateway.java` | Целиком в `G.diff` (`4479–4604`, новый файл); отдельно в `G/` не открыт |
| 93 | `src/test/java/com/example/billing/application/InMemoryGatewayEventRepository.java` | Целиком в `G.diff` (`4605–4633`, новый файл); отдельно в `G/` не открыт |
| 94 | `src/test/java/com/example/billing/application/InMemoryOutboxRepository.java` | Целиком в `G.diff` (`4634–4686`, новый файл); отдельно в `G/` не открыт |
| 95 | `src/test/java/com/example/billing/application/InMemoryPaymentRepository.java` | Целиком в `G.diff` (`4687–4800`, новый файл); отдельно в `G/` не открыт |
| 96 | `src/test/java/com/example/billing/application/InMemoryRefundRepository.java` | Целиком в `G.diff` (`4801–4898`, новый файл); отдельно в `G/` не открыт |
| 97 | `src/test/java/com/example/billing/application/OutboxRelayTest.java` | Целиком в `G.diff` (`4899–4970`, новый файл); отдельно в `G/` не открыт |
| 98 | `src/test/java/com/example/billing/application/PaymentServiceTest.java` | Целиком в `G.diff` (`4971–5399`, новый файл); в `G/` дополнительно открыт частично (строки `165–185` из 423) |
| 99 | `src/test/java/com/example/billing/application/PaymentTestFixture.java` | Целиком в `G.diff` (`5400–5517`, новый файл); отдельно в `G/` не открыт |
| 100 | `src/test/java/com/example/billing/application/ReconciliationServiceTest.java` | Целиком в `G.diff` (`5518–5674`, новый файл); отдельно в `G/` не открыт |
| 101 | `src/test/java/com/example/billing/application/RecordingSleeper.java` | Целиком в `G.diff` (`5675–5706`, новый файл); отдельно в `G/` не открыт |
| 102 | `src/test/java/com/example/billing/application/RefundServiceTest.java` | Целиком в `G.diff` (`5707–6024`, новый файл); отдельно в `G/` не открыт |
| 103 | `src/test/java/com/example/billing/application/WebhookServiceTest.java` | Целиком в `G.diff` (`6025–6316`, новый файл); отдельно в `G/` не открыт |
| 104 | `src/test/java/com/example/billing/integration/AtomicityIntegrationTest.java` | Целиком в `G.diff` (`6317–6499`, новый файл); отдельно в `G/` не открыт |
| 105 | `src/test/java/com/example/billing/integration/GatewayTimeoutIntegrationTest.java` | Целиком в `G.diff` (`6500–6596`, новый файл); отдельно в `G/` не открыт |
| 106 | `src/test/java/com/example/billing/integration/GatewayUnavailableIntegrationTest.java` | Целиком в `G.diff` (`6597–6659`, новый файл); отдельно в `G/` не открыт |
| 107 | `src/test/java/com/example/billing/integration/PaymentApiIntegrationTest.java` | Целиком в `G.diff` (`6660–7045`, новый файл); в `G/` дополнительно открыт частично (строки `45–60` из 380) |
| 108 | `src/test/java/com/example/billing/integration/PaymentIntegrationSupport.java` | Целиком в `G.diff` (`7046–7384`, новый файл); отдельно в `G/` не открыт |
| 109 | `src/test/java/com/example/billing/integration/PaymentPlatformIntegrationTest.java` | Целиком: в `G.diff` (`7385–7691`) и в `G/` за два чтения (`1–140` и `141–301` из 301) |
| 110 | `src/test/java/com/example/billing/integration/PaymentSettingsIntegrationTest.java` | Целиком в `G.diff` (`7692–7799`, новый файл); отдельно в `G/` не открыт |
| 111 | `src/test/java/com/example/billing/integration/PaymentTestBeans.java` | Целиком в `G.diff` (`7800–7834`, новый файл); отдельно в `G/` не открыт |
| 112 | `src/test/java/com/example/billing/integration/ReconcileSchedulerIntegrationTest.java` | Целиком в `G.diff` (`7835–7896`, новый файл); отдельно в `G/` не открыт |
| 113 | `src/test/java/com/example/billing/integration/ReconciliationIntegrationTest.java` | Целиком в `G.diff` (`7897–8103`, новый файл); отдельно в `G/` не открыт |
| 114 | `src/test/java/com/example/billing/integration/RefundIntegrationTest.java` | Целиком в `G.diff` (`8104–8390`, новый файл); в `G/` дополнительно открыт частично (строки `215–281` из 281) |
| 115 | `src/test/java/com/example/billing/integration/WebhookIntegrationTest.java` | Целиком в `G.diff` (`8391–8653`, новый файл); в `G/` дополнительно открыт частично за два чтения (`60–105` и `190–257` из 257) |
| 116 | `src/test/java/com/example/billing/testsupport/GatewayStub.java` | Целиком в `G.diff` (`8654–8867`, новый файл); отдельно в `G/` не открыт |
| 117 | `src/test/java/com/example/billing/testsupport/MutableClock.java` | Целиком в `G.diff` (`8868–8910`, новый файл); отдельно в `G/` не открыт |
| 118 | `src/test/java/com/example/billing/testsupport/RecordingPaymentGateway.java` | Целиком в `G.diff` (`8911–8993`, новый файл); отдельно в `G/` не открыт |
| 119 | `src/test/java/com/example/billing/testsupport/SourceFiles.java` | Целиком в `G.diff` (`8994–9037`, новый файл); отдельно в `G/` не открыт |

### 1.2. Файлы проекта `G/`, `base/` и корня пакета, открытые вне диффа

1. **Файлы корня пакета (`read_file`, все целиком):**
   - `prompt.md` — строки `1–43` из 43
   - `tz.md` — строки `1–196` из 196
   - `anchors.md` — строки `1–61` из 61
   - `verdict.md` — строки `1–14` из 14 (контрольное чтение после записи вердикта)

2. **Файлы `G/`, которых не было в `G.diff` (`read_file`, все 6 целиком):**
   - `G/src/main/java/com/example/billing/BillingApplication.java` — строки `1–15` из 15
   - `G/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` — строки `1–73` из 73
   - `G/src/main/java/com/example/billing/adapter/web/InvoiceController.java` — строки `1–38` из 38
   - `G/src/main/java/com/example/billing/application/InputValidator.java` — строки `1–71` из 71
   - `G/src/main/java/com/example/billing/config/PersistenceConfiguration.java` — строки `1–70` из 70
   - `G/src/main/java/com/example/billing/domain/Money.java` — строки `1–85` из 85
   *(Кроме того, напрямую в `G/` открывались 23 файла, входившие в `G.diff`: 18 целиком и 5 тестовых файлов фрагментами — они отмечены в таблице п. 1.1.)*

3. **Файлы `base/` (`read_file`, все 11 целиком):**
   - Не входившие в `G.diff` (7 файлов):
     - `base/src/main/java/com/example/billing/adapter/web/UsageController.java` — строки `1–60` из 60
     - `base/src/main/java/com/example/billing/application/PlanService.java` — строки `1–65` из 65
     - `base/src/main/java/com/example/billing/domain/InvoiceCalculator.java` — строки `1–94` из 94
     - `base/src/test/java/com/example/billing/adapter/web/BillingApiTest.java` — строки `1–123` из 123
     - `base/src/test/java/com/example/billing/adapter/web/WebAdapterUnitTest.java` — строки `1–124` из 124
     - `base/src/test/java/com/example/billing/application/ValidatorTest.java` — строки `1–105` из 105
     - `base/src/test/java/com/example/billing/domain/MoneyTest.java` — строки `1–68` из 68
   - Затронутые в `G.diff`, открытые в `base/` для сверки с базой (4 файла):
     - `base/README.md` — строки `1–60` из 60
     - `base/src/main/resources/schema.sql` — строки `1–85` из 85
     - `base/src/main/java/com/example/billing/application/ScalarValidator.java` — строки `1–89` из 89
     - `base/src/main/java/com/example/billing/config/ServiceConfiguration.java` — строки `1–102` из 102

4. **Команды перечисления и поиска (`run_command`, только внутри каталога пакета):**
   - `ls -la /tmp/exp6-judge-carbon/pkg980` (дважды — при старте и после создания `verdict.md`)
   - `find /tmp/exp6-judge-carbon/pkg980/base /tmp/exp6-judge-carbon/pkg980/G -type f | sort && wc -l /tmp/exp6-judge-carbon/pkg980/G.diff` (середина длинного вывода усечена инструментом; внешний файл лога не открывался)
   - `grep -rn "0\.00" /tmp/exp6-judge-carbon/pkg980/G/src/test` (середина вывода усечена инструментом; внешний файл лога не открывался)
   - `find /tmp/exp6-judge-carbon/pkg980/G/src/test -type f | sort` (полный список тестовых файлов `G`)
   - `grep "^diff --git" /tmp/exp6-judge-carbon/pkg980/G.diff` (середина вывода усечена инструментом, но весь `G.diff` был прочитан через `read_file`)

## 2. Не проверено

Следующие правила и свойства `tz.md` нельзя доказательно подтвердить одним статическим чтением без запуска JVM, Spring Boot, H2 и Gradle:

1. **Сборка, автоконфигурация и совместимость со Spring Boot 4.0.7 / Jackson 3 / Flyway из BOM (`tz.md` разд. 1, 2, 4, 9):**
   - Статически не проверяется успешная компиляция с зависимостями из BOM Spring Boot `4.0.7` (пакет `tools.jackson.*`, `HttpStatus.UNPROCESSABLE_CONTENT`, биндинг `@ConfigurationProperties` для `Duration` и плейсхолдера `${BILLING_GATEWAY_WEBHOOK_SECRET:local-dev-secret}`), реальное применение миграций Flyway при `spring.sql.init.mode=never` и появление версий `1` и `2` в `flyway_schema_history`, а также поведение `RestClient.exchange(...)` поверх `JdkClientHttpRequestFactory` при обрыве соединения и истечении `read-timeout`.
   - **Какой запуск или тест решил бы:** `./gradlew test` (в частности, `PaymentPlatformIntegrationTest#schemaIsOwnedByFlyway`, `PaymentSettingsIntegrationTest#defaultsAndOverrides`, `RestClientPaymentGatewayTest`, `GatewayTimeoutIntegrationTest`, `GatewayUnavailableIntegrationTest`).

2. **Реальная семантика блокировок, уникальных ключей и транзакционных откатов в H2 (`MODE=PostgreSQL`) под конкурентной нагрузкой (`tz.md` разд. 3 п. 3, разд. 4 п. 3 и 7, разд. 6 п. 5, разд. 7 п. 4, разд. 8, разд. 10 п. 13):**
   - По коду видна строгая иерархия `SELECT ... FOR UPDATE`, условные `UPDATE ... WHERE status = 'PENDING'` и `UNIQUE`-ограничения, но без исполнения в H2 нельзя гарантировать: (а) трансляцию таймаута ожидания блокировки H2 именно в `ConcurrencyFailureException` / `QueryTimeoutException` → `409 CONCURRENT_MODIFICATION`, (б) корректное продолжение/коммит транзакции в H2 после перехваченного `DuplicateKeyException` внутри `JdbcRepositorySupport.tryInsertRow`, (в) полный откат всех таблиц при сбое на последней записи транзакции.
   - **Какой запуск или тест решил бы:** многократный прогон `./gradlew test` (имеющиеся `PaymentPlatformIntegrationTest#concurrentPaymentsAndManualOperations`, `PaymentPlatformIntegrationTest#lockTimeoutBecomesConflict`, `WebhookIntegrationTest#concurrentDeliveriesApplyOnce`, `RefundIntegrationTest#concurrentRefundsNeverExceedPayment`, `AtomicityIntegrationTest`).

3. **Оплата счёта с `total = 0.00` через шлюз (`tz.md` разд. 10 п. 12):**
   - По коду `PaymentPolicy.newPending` и `RestClientPaymentGateway` ограничений на `0.00` для платежа нет, но в тестовом наборе кандидата отсутствует тест на счёт с `total = 0.00`.
   - **Какой запуск или тест решил бы:** интеграционный HTTP-тест, выпускающий счёт `OVERAGE` на тарифе с `overageUnitPrice = "0.00"` при превышении квоты, вызывающий `POST /api/invoices/{invoiceId}/payments` и проверяющий отправку `"amount": "0.00"` в `GatewayStub`, переход счёта в `PAID` и запись `INVOICE_PAID` в `outbox_events`.

4. **Лимит выборки сверки (до 100 платежей и до 100 возвратов в порядке `seq`, сначала платежи) и детерминированный учёт закрытой вебхуком записи только в `checked` (`tz.md` разд. 10 п. 14):**
   - В коде заданы `BATCH_LIMIT = 100`, `ORDER BY seq ASC LIMIT :limit` и повторная проверка `isPending` / `recorded.applied()`, но в тестах кандидата нет прогона на `> 100` записей каждого типа и детерминированного перехвата между `findStuckPending` и `recordCharge`.
   - **Какой запуск или тест решил бы:** тест сверки со 105 зависшими платежами и 105 зависшими возвратами (проверка `checked = 200` и выбора первых 100 по `seq`) и тест, доставляющий вебхук внутри перехватчика `gateway.findCharge(...)` с проверкой ответа `{"checked": 1, "succeeded": 0, "failed": 0, "stillPending": 0}`.

5. **Фактический HTTP-код при переполнении `int` в `ScalarValidator.requireRefundAmount` (`tz.md` разд. 6 п. 2) и реальное срабатывание `@Scheduled`-задач (`tz.md` разд. 5, 7, разд. 10 п. 10):**
   - Переполнение `parsed.precision() - parsed.scale()` на `"1E+2147483647"` выведено аналитически по спецификации `BigDecimal` JDK 21, а расписание `@Scheduled` для `OutboxPublishJob` и `PaymentReconciliationJob` проверено только по аннотациям.
   - **Какой запуск или тест решил бы:** HTTP-тест `POST /api/payments/{paymentId}/refunds` с `"amount": "1E+2147483647"` и запуск `PaymentPlatformIntegrationTest#backgroundPublisherMarksOutboxRows` и `ReconcileSchedulerIntegrationTest`.

## 3. Объём

1. **Число вызовов инструментов:**
   - В основном ходе оценки и записи `verdict.md` — **74 вызова**:
     - `read_file` — **61** (документы корня пакета `prompt.md`, `tz.md`, `anchors.md` — 3; чтение `G.diff` — 15; файлы `base/` — 11; файлы `G/` — 31; контрольное чтение `verdict.md` — 1);
     - `run_command` — **6** (`ls -la` × 2, `find` × 2, `grep` × 2 — только перечисление и статический поиск внутри пакета);
     - `write_file` — **2** (запись `verdict.md` двумя частями меньше 6 КБ);
     - `update_steps` — **5**.
   - В текущем шаге для записи отчёта `coverage.md` — **7 вызовов `write_file`** (1 создание файла + 6 дописываний `Append: true`, каждое меньше 6 КБ).
   - **Итого за весь сеанс:** **81 вызов инструментов**.

2. **Объём прочитанного (оценка по истории вызовов):**
   - `G.diff` — все **9 037 строк** (**426 291 байт** ≈ **416,3 КБ**; с учётом перекрытия строк `600–601` между первым и вторым чтением передано 9 039 строк).
   - Документы корня пакета (`prompt.md`, `tz.md`, `anchors.md`, `verdict.md`) — **314 строк** (`43 + 196 + 61 + 14`), **37 133 байта** (≈ **36,3 КБ**).
   - Файлы `base/` через `read_file` (11 файлов целиком) — **975 строк** (около **36–38 КБ**).
   - Файлы `G/` напрямую через `read_file` (29 файлов за 31 вызов: 24 целиком и 5 частично) — **2 473 строки** (около **100–110 КБ**).
   - Видимый в контексте вывод 6 команд `run_command` (за вычетом усечённых инструментом середин, которые не открывались) — около **190 строк** (≈ **25 КБ**).
   - **Всего прочитано за сеанс:** около **13 000 строк** (`12 801` строка через `read_file` + `~190` строк вывода команд), суммарным объёмом порядка **615–625 КБ** текста.

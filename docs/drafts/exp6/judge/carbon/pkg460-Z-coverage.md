# Отчёт о покрытии и ходе ревью (сеанс оценки пакета)

## 1. Покрытие

### 1.1. Файлы из `Z.diff` (7 859 строк, 86 секций `diff --git`)

Дифф `Z.diff` читался диапазонами по 800 строк с дочитыванием всех стыков, обрезанных байтовым лимитом `read_file` (46 080 байт), кроме одного 37-байтового хвоста на строках `7198–7200` (отмечен ниже в п. 84). Ни один файл из диффа не пропущен.

1. `README.md` (`Z.diff:1–62`) — прочитан целиком (также целиком открыт `Z/README.md:1–75`).
2. `build.gradle` (`Z.diff:63–74`) — прочитан целиком.
3. `docs/operations.md` (`Z.diff:75–130`) — прочитан целиком (также целиком открыт `Z/docs/operations.md:1–66`).
4. `risk-waivers.txt` (`Z.diff:131–139`) — прочитан целиком.
5. `src/main/java/com/example/billing/adapter/gateway/HttpPaymentGateway.java` (`Z.diff:140–407`) — прочитан целиком (также целиком открыт в `Z/:1–262`).
6. `src/main/java/com/example/billing/adapter/outbox/LoggingOutboxPublisher.java` (`Z.diff:408–440`) — прочитан целиком.
7. `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` (`Z.diff:441–484`) — прочитан целиком.
8. `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxEventRepository.java` (`Z.diff:485–567`) — прочитан целиком.
9. `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentGatewayEventRepository.java` (`Z.diff:568–608`) — прочитан целиком.
10. `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` (`Z.diff:609–774`) — прочитан целиком (стык дочитан чтением `Z.diff:740–805`).
11. `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` (`Z.diff:775–915`) — прочитан целиком.
12. `src/main/java/com/example/billing/adapter/scheduling/OutboxPublishScheduler.java` (`Z.diff:916–942`) — прочитан целиком.
13. `src/main/java/com/example/billing/adapter/scheduling/ReconciliationScheduler.java` (`Z.diff:943–972`) — прочитан целиком.
14. `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` (`Z.diff:973–1002`) — прочитан целиком (также целиком открыт в `Z/:1–50`).
15. `src/main/java/com/example/billing/adapter/web/PaymentController.java` (`Z.diff:1003–1071`) — прочитан целиком (также целиком открыт в `Z/:1–63`).
16. `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` (`Z.diff:1072–1140`) — прочитан целиком.
17. `src/main/java/com/example/billing/adapter/web/PaymentViews.java` (`Z.diff:1141–1197`) — прочитан целиком.
18. `src/main/java/com/example/billing/adapter/web/ReconciliationController.java` (`Z.diff:1198–1227`) — прочитан целиком.
19. `src/main/java/com/example/billing/adapter/web/RefundController.java` (`Z.diff:1228–1293`) — прочитан целиком (также целиком открыт в `Z/:1–60`).
20. `src/main/java/com/example/billing/adapter/web/WebhookController.java` (`Z.diff:1294–1381`) — прочитан целиком (также целиком открыт в `Z/:1–82`).
21. `src/main/java/com/example/billing/application/BackoffSleeper.java` (`Z.diff:1382–1399`) — прочитан целиком.
22. `src/main/java/com/example/billing/application/BillingException.java` (`Z.diff:1400–1422`) — прочитан целиком.
23. `src/main/java/com/example/billing/application/CreatePaymentCommand.java` (`Z.diff:1423–1432`) — прочитан целиком.
24. `src/main/java/com/example/billing/application/CreateRefundCommand.java` (`Z.diff:1433–1442`) — прочитан целиком.
25. `src/main/java/com/example/billing/application/InvoiceRepository.java` (`Z.diff:1443–1462`) — прочитан целиком.
26. `src/main/java/com/example/billing/application/InvoiceService.java` (`Z.diff:1463–1537`) — прочитан целиком (также целиком открыт в `Z/:1–147`).
27. `src/main/java/com/example/billing/application/OutboxEventPublisher.java` (`Z.diff:1538–1555`) — прочитан целиком.
28. `src/main/java/com/example/billing/application/OutboxEventRepository.java` (`Z.diff:1556–1575`) — прочитан целиком.
29. `src/main/java/com/example/billing/application/OutboxPayloadCodec.java` (`Z.diff:1576–1662`) — прочитан целиком.
30. `src/main/java/com/example/billing/application/OutboxPublisherService.java` (`Z.diff:1663–1713`) — прочитан целиком (также целиком открыт в `Z/:1–45`).
31. `src/main/java/com/example/billing/application/OutboxTransactionService.java` (`Z.diff:1714–1740`) — прочитан целиком.
32. `src/main/java/com/example/billing/application/PaymentGateway.java` (`Z.diff:1741–1831`) — прочитан целиком.
33. `src/main/java/com/example/billing/application/PaymentGatewayEventRepository.java` (`Z.diff:1832–1845`) — прочитан целиком.
34. `src/main/java/com/example/billing/application/PaymentRepository.java` (`Z.diff:1846–1880`) — прочитан целиком.
35. `src/main/java/com/example/billing/application/PaymentService.java` (`Z.diff:1881–1981`) — прочитан целиком (также целиком открыт в `Z/:1–95`).
36. `src/main/java/com/example/billing/application/PaymentTransactionService.java` (`Z.diff:1982–2192`) — прочитан целиком (также целиком открыт в `Z/:1–205`).
37. `src/main/java/com/example/billing/application/PaymentWriteResult.java` (`Z.diff:2193–2204`) — прочитан целиком.
38. `src/main/java/com/example/billing/application/ReconcileSettings.java` (`Z.diff:2205–2216`) — прочитан целиком.
39. `src/main/java/com/example/billing/application/ReconciliationReport.java` (`Z.diff:2217–2226`) — прочитан целиком.
40. `src/main/java/com/example/billing/application/ReconciliationService.java` (`Z.diff:2227–2347`) — прочитан целиком (также целиком открыт в `Z/:1–115`).
41. `src/main/java/com/example/billing/application/RefundRepository.java` (`Z.diff:2348–2379`) — прочитан целиком.
42. `src/main/java/com/example/billing/application/RefundService.java` (`Z.diff:2380–2467`) — прочитан целиком (также целиком открыт в `Z/:1–82`).
43. `src/main/java/com/example/billing/application/RefundTransactionService.java` (`Z.diff:2468–2663`) — прочитан целиком (также целиком открыт в `Z/:1–190`).
44. `src/main/java/com/example/billing/application/RefundWriteResult.java` (`Z.diff:2664–2675`) — прочитан целиком.
45. `src/main/java/com/example/billing/application/RetrySettings.java` (`Z.diff:2676–2687`) — прочитан целиком.
46. `src/main/java/com/example/billing/application/ScalarValidator.java` (`Z.diff:2688–2742`) — прочитан целиком (также целиком открыт в `Z/:1–119`).
47. `src/main/java/com/example/billing/application/TransitionOutcome.java` (`Z.diff:2743–2755`) — прочитан целиком.
48. `src/main/java/com/example/billing/application/WebhookEventCommand.java` (`Z.diff:2756–2772`) — прочитан целиком.
49. `src/main/java/com/example/billing/application/WebhookOutcome.java` (`Z.diff:2773–2786`) — прочитан целиком.
50. `src/main/java/com/example/billing/application/WebhookProcessResult.java` (`Z.diff:2787–2796`) — прочитан целиком.
51. `src/main/java/com/example/billing/application/WebhookService.java` (`Z.diff:2797–2909`) — прочитан целиком (также целиком открыт в `Z/:1–107`).
52. `src/main/java/com/example/billing/application/WebhookSettings.java` (`Z.diff:2910–2926`) — прочитан целиком.
53. `src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` (`Z.diff:2927–3015`) — прочитан целиком (также целиком открыт в `Z/:1–83`).
54. `src/main/java/com/example/billing/config/GatewayProperties.java` (`Z.diff:3016–3049`) — прочитан целиком.
55. `src/main/java/com/example/billing/config/OutboxProperties.java` (`Z.diff:3050–3063`) — прочитан целиком.
56. `src/main/java/com/example/billing/config/PaymentConfiguration.java` (`Z.diff:3064–3289`) — прочитан целиком.
57. `src/main/java/com/example/billing/config/PaymentProperties.java` (`Z.diff:3290–3306`) — прочитан целиком.
58. `src/main/java/com/example/billing/config/ServiceConfiguration.java` (`Z.diff:3307–3334`) — прочитан целиком.
59. `src/main/java/com/example/billing/domain/OutboxEvent.java` (`Z.diff:3335–3355`) — прочитан целиком.
60. `src/main/java/com/example/billing/domain/Payment.java` (`Z.diff:3356–3380`) — прочитан целиком.
61. `src/main/java/com/example/billing/domain/PaymentGatewayEvent.java` (`Z.diff:3381–3399`) — прочитан целиком.
62. `src/main/java/com/example/billing/domain/PaymentPolicy.java` (`Z.diff:3400–3571`) — прочитан целиком.
63. `src/main/java/com/example/billing/domain/PaymentStatus.java` (`Z.diff:3572–3586`) — прочитан целиком.
64. `src/main/java/com/example/billing/domain/Refund.java` (`Z.diff:3587–3608`) — прочитан целиком.
65. `src/main/java/com/example/billing/domain/RefundStatus.java` (`Z.diff:3609–3621`) — прочитан целиком.
66. `src/main/resources/application.properties` (`Z.diff:3622–3644`) — прочитан целиком (также целиком открыт в `Z/:1–21`).
67. `src/main/resources/schema.sql` → `src/main/resources/db/migration/V1__baseline.sql` (`Z.diff:3645–3648`, `similarity index 100%`) — заголовок переименования в диффе прочитан целиком; полное содержимое прочитано в `base/src/main/resources/schema.sql:1–85` (`Z/.../V1__baseline.sql` отдельно не открывался).
68. `src/main/resources/db/migration/V2__payments.sql` (`Z.diff:3649–3712`) — прочитан целиком (также целиком открыт в `Z/:1–58`).
69. `src/test/java/com/example/billing/ArchitectureAndClockTest.java` (`Z.diff:3713–3802`) — прочитан целиком (также целиком открыт в `Z/:1–84`).
70. `src/test/java/com/example/billing/adapter/gateway/HttpPaymentGatewayTest.java` (`Z.diff:3803–3975`) — прочитан целиком (также открыт фрагмент в `Z/:80–100`).
71. `src/test/java/com/example/billing/adapter/web/MutableTestClock.java` (`Z.diff:3976–4021`) — прочитан целиком.
72. `src/test/java/com/example/billing/adapter/web/PaymentConcurrencyIntegrationTest.java` (`Z.diff:4022–4300`) — прочитан целиком (также открыт фрагмент в `Z/:80–120`).
73. `src/test/java/com/example/billing/adapter/web/PaymentGatewayIntegrationTest.java` (`Z.diff:4301–4803`) — прочитан целиком (стык дочитан чтением `Z.diff:4750–4805`; также открыты фрагменты в `Z/:85–115` и `445–497`).
74. `src/test/java/com/example/billing/adapter/web/PaymentIntegrationTestConfig.java` (`Z.diff:4804–4904`) — прочитан целиком.
75. `src/test/java/com/example/billing/adapter/web/PaymentIntegrationTestSupport.java` (`Z.diff:4905–5021`) — прочитан целиком.
76. `src/test/java/com/example/billing/adapter/web/PaymentPropertiesAndTimeoutsIntegrationTest.java` (`Z.diff:5022–5216`) — прочитан целиком.
77. `src/test/java/com/example/billing/adapter/web/PaymentRollbackIntegrationTest.java` (`Z.diff:5217–5361`) — прочитан целиком.
78. `src/test/java/com/example/billing/adapter/web/PaymentSchedulingIntegrationTest.java` (`Z.diff:5362–5456`) — прочитан целиком.
79. `src/test/java/com/example/billing/adapter/web/PaymentSingleAttemptIntegrationTest.java` (`Z.diff:5457–5540`) — прочитан целиком.
80. `src/test/java/com/example/billing/adapter/web/StubGatewayServer.java` (`Z.diff:5541–5741`) — прочитан целиком.
81. `src/test/java/com/example/billing/adapter/web/WebhookAndReconcileIntegrationTest.java` (`Z.diff:5742–6278`) — прочитан целиком (также открыт фрагмент в `Z/:455–531`).
82. `src/test/java/com/example/billing/application/BillingTestFixture.java` (`Z.diff:6279–6408`) — прочитан целиком (стык дочитан чтением `Z.diff:6345–6405`).
83. `src/test/java/com/example/billing/application/PaymentServiceTest.java` (`Z.diff:6409–6856`) — прочитан целиком (также открыт фрагмент в `Z/:175–205`).
84. `src/test/java/com/example/billing/application/PaymentTestFixture.java` (`Z.diff:6857–7201`) — **прочитан частично**: прочитаны строки `Z.diff:6857–7198` (до байта 46 080 из 46 117 в запросе `6401–7200`) и закрывающая скобка на `Z.diff:7201`; не дочитаны 37 байт на строках `Z.diff:7198–7200` (конец блока `catch` в `signWebhook`, строки 336–338 из 339 файла). Отдельно в `Z/` файл не открывался.
85. `src/test/java/com/example/billing/application/RefundServiceTest.java` (`Z.diff:7202–7439`) — прочитан целиком.
86. `src/test/java/com/example/billing/application/WebhookAndReconcileUnitTest.java` (`Z.diff:7440–7859`) — прочитан целиком.

### 1.2. Файлы пакета, `base/` и проекта `Z/`, открытые вне `Z.diff`

**Файлы в корне пакета (все прочитаны целиком):**
- `prompt.md` (строки 1–43 из 43)
- `tz.md` (строки 1–196 из 196)
- `anchors.md` (строки 1–61 из 61)
- `verdict.md` (строки 1–16 из 16, контрольное чтение после записи)

**Файлы `base/` (все 6 прочитаны целиком):**
- `base/README.md` (строки 1–60 из 60)
- `base/docs/operations.md` (строки 1–40 из 40)
- `base/src/main/resources/schema.sql` (строки 1–85 из 85)
- `base/src/test/java/com/example/billing/domain/MoneyTest.java` (строки 1–68 из 68)
- `base/src/test/java/com/example/billing/application/ValidatorTest.java` (строки 1–105 из 105)
- `base/src/test/java/com/example/billing/adapter/web/BillingApiTest.java` (строки 1–123 из 123)

**Неизменённые файлы проекта кандидата `Z/`, отсутствующие в `Z.diff` (все 8 прочитаны целиком):**
- `Z/src/main/java/com/example/billing/application/InputValidator.java` (строки 1–71 из 71)
- `Z/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` (строки 1–73 из 73)
- `Z/src/main/java/com/example/billing/domain/Money.java` (строки 1–85 из 85)
- `Z/src/main/java/com/example/billing/adapter/web/UsageController.java` (строки 1–60 из 60)
- `Z/src/main/java/com/example/billing/application/UsageService.java` (строки 1–98 из 98)
- `Z/src/main/java/com/example/billing/config/PersistenceConfiguration.java` (строки 1–70 из 70)
- `Z/src/main/java/com/example/billing/adapter/web/ApiViews.java` (строки 1–149 из 149)
- `Z/src/test/java/com/example/billing/adapter/web/WebAdapterUnitTest.java` (строки 1–124 из 124)

**Изменённые и новые файлы `Z/`, дополнительно открытые напрямую из каталога `Z/` (для сверки номеров строк и полного контекста):**
- Целиком (20 файлов, отмечены в п. 1.1): `Z/README.md`, `Z/docs/operations.md`, `Z/src/main/resources/application.properties`, `Z/src/main/resources/db/migration/V2__payments.sql`, `Z/src/main/java/com/example/billing/adapter/gateway/HttpPaymentGateway.java`, `Z/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java`, `Z/src/main/java/com/example/billing/adapter/web/PaymentController.java`, `Z/src/main/java/com/example/billing/adapter/web/RefundController.java`, `Z/src/main/java/com/example/billing/adapter/web/WebhookController.java`, `Z/src/main/java/com/example/billing/application/InvoiceService.java`, `Z/src/main/java/com/example/billing/application/OutboxPublisherService.java`, `Z/src/main/java/com/example/billing/application/PaymentService.java`, `Z/src/main/java/com/example/billing/application/PaymentTransactionService.java`, `Z/src/main/java/com/example/billing/application/ReconciliationService.java`, `Z/src/main/java/com/example/billing/application/RefundService.java`, `Z/src/main/java/com/example/billing/application/RefundTransactionService.java`, `Z/src/main/java/com/example/billing/application/ScalarValidator.java`, `Z/src/main/java/com/example/billing/application/WebhookService.java`, `Z/src/main/java/com/example/billing/application/WebhookSignatureVerifier.java`, `Z/src/test/java/com/example/billing/ArchitectureAndClockTest.java`.
- Фрагментами для уточнения номеров строк (5 тестовых файлов, ранее прочитанных целиком в `Z.diff`): `Z/.../HttpPaymentGatewayTest.java` (`80–100`), `Z/.../PaymentConcurrencyIntegrationTest.java` (`80–120`), `Z/.../PaymentGatewayIntegrationTest.java` (`85–115` и `445–497`), `Z/.../WebhookAndReconcileIntegrationTest.java` (`455–531`), `Z/.../PaymentServiceTest.java` (`175–205`).
- Прочие неизменённые файлы `base/` и `Z/` не открывались. В двух вызовах `find` по `src` середина листинга путей была усечена лимитом вывода инструмента (файлы полного вывода вне пакета не открывались).

## 2. Не проверено

Статическим ревью без запуска JVM, Spring Boot, Gradle и H2 нельзя окончательно подтвердить следующие правила `tz.md`:

1. **Разрешение зависимостей BOM Spring Boot 4.0.7 и исполнение миграций Flyway на H2 (`tz.md` раздел 5, раздел 9)** — корректность подключения `spring-boot-starter-flyway`, накатывание `V1__baseline.sql` и `V2__payments.sql` в `MODE=PostgreSQL`, появление версий `1` и `2` в `flyway_schema_history` и фактические типы колонок `outbox_events` в `information_schema`.
   - *Что решило бы*: запуск `./gradlew test --tests "*WebhookAndReconcileIntegrationTest.verifiesFlywayMigrationHistoryAndDisabledSqlInit" --tests "*WebhookAndReconcileIntegrationTest.verifiesOutboxTableSchemaAndEventPayloads"`.
2. **Границы транзакций Spring AOP и атомарный откат (`tz.md` раздел 3 п. 3–4, раздел 5, раздел 6 п. 3, раздел 7 п. 4)** — фактическое отсутствие активной транзакции БД в момент вызова `PaymentGateway` и полный откат `payments`, `invoices`, `refunds`, `outbox_events` и `payment_gateway_events` при исключении на шаге записи итога.
   - *Что решило бы*: запуск `./gradlew test --tests "*PaymentGatewayIntegrationTest.callsGatewayOutsideTransactionForPaymentsRefundsAndReconciliation" --tests "*PaymentRollbackIntegrationTest"`.
3. **Гонки, блокировки `SELECT ... FOR UPDATE`, поведение H2 после `DuplicateKeyException` и маппинг ошибок блокировки в `409 CONCURRENT_MODIFICATION` (`tz.md` раздел 3 п. 3, раздел 4 п. 3 и 7, раздел 6 п. 5, раздел 10 п. 13)** — реальная трансляция таймаута блокировки/дедлока H2 в `QueryTimeoutException` или `ConcurrencyFailureException` (а не в необработанный `500`), продолжение транзакции H2 после перехваченного `DuplicateKeyException` в `tryInsertRow` и соблюдение инвариантов денег под параллельными потоками.
   - *Что решило бы*: многократный прогон `./gradlew test --tests "*PaymentConcurrencyIntegrationTest" --tests "*PaymentGatewayIntegrationTest.returns409OnDatabaseLockTimeoutWithoutCallingGateway"` (и тройной прогон скрытых тестов `hidden/run-hidden.sh`).
4. **Реальные сетевые таймауты `connect-timeout` / `read-timeout` и интервалы экспоненциального отступа (`tz.md` раздел 1 п. 1, раздел 2, раздел 3 п. 4)** — генерация `RestClientException` фабрикой `JdkClientHttpRequestFactory` поверх `java.net.http.HttpClient` при обрыве соединения и задержке ответа шлюза.
   - *Что решило бы*: запуск `./gradlew test --tests "*HttpPaymentGatewayTest" --tests "*PaymentPropertiesAndTimeoutsIntegrationTest" --tests "*PaymentSingleAttemptIntegrationTest"`.
5. **Десериализация HTTP-тел в Spring MVC 7 / Jackson 3 (`tools.jackson`) и приём сырых байтов вебхука (`tz.md` раздел 3 п. 2, раздел 4 п. 1–2, раздел 6 п. 2)** — выбор `ByteArrayHttpMessageConverter` для `@RequestBody(required = false) byte[]` до парсинга JSON при любых `Content-Type`, код `422` для `HttpStatus.UNPROCESSABLE_CONTENT` и поведение Jackson 3 при передаче нестроковых JSON-типов в `CreatePaymentRequest` / `CreateRefundRequest`.
   - *Что решило бы*: запуск `./gradlew test --tests "*WebhookAndReconcileIntegrationTest"` и дополнительный HTTP-тест с нестроковыми типами полей (`123`, `[1]`, `true`) в запросах создания платежа и возврата.
6. **Фоновый запуск `@Scheduled` с ISO-8601 `Duration` (`tz.md` раздел 2, раздел 5, раздел 7 п. 1, раздел 10 п. 10)** — фактический парсинг `PT1M` / `PT1S` в `fixedDelayString` и `initialDelayString` планировщиком Spring и автоматическое срабатывание задач без HTTP-триггера.
   - *Что решило бы*: запуск `./gradlew test --tests "*PaymentSchedulingIntegrationTest" --tests "*WebhookAndReconcileIntegrationTest.publishesOutboxEventAutomatically"`.

## 3. Объём

- **Вызовы инструментов**:
  - На этапе ревью и записи `verdict.md`: **65 вызовов** (`read_file` — 57, `run_command` — 5 только для `ls`, `wc -l` и `find` внутри пакета, `write_file` — 3).
  - На этапе подготовки `coverage.md`: **5 вызовов** (`write_file` — 4 частями до 6 КБ, `read_file` — 1 контрольное чтение `coverage.md`).
  - **Всего за сеанс**: **70 вызовов инструментов** (`read_file` — 58, `write_file` — 7, `run_command` — 5).
- **Объём прочитанного (по оценке)**:
  - `Z.diff`: 13 вызовов `read_file`, 7 859 строк диффа (~7 985 строк с перекрытиями на стыках, ~380 КБ; не дочитаны только 37 байт на строках `7198–7200`).
  - Файлы корня пакета (`prompt.md`, `tz.md`, `anchors.md`, `verdict.md`): 4 вызова `read_file`, 316 строк (~38,6 КБ).
  - Файлы `base/` (6 файлов): 6 вызовов `read_file`, 481 строка (~19 КБ).
  - Неизменённые файлы `Z/` вне диффа (8 файлов): 8 вызовов `read_file`, 730 строк (~25 КБ).
  - Изменённые/новые файлы `Z/`, открытые напрямую в `Z/` (20 файлов целиком + 6 чтений фрагментов 5 тестовых файлов): 26 вызовов `read_file`, 2 263 строки (~88 КБ).
  - Вывод 5 команд `run_command` (видимая неусечённая часть листингов): ~180 строк (~21 КБ) + контрольное чтение `coverage.md` (~165 строк, ~18 КБ).
  - **Итого прочитано**: около **12 100 строк** суммарно (~**590 КБ** текста с учётом перекрытий и повторного чтения файлов в `Z/`), что соответствует примерно **9 400 уникальным строкам** (~**450 КБ** уникального текста пакета).

Модель: Gemini 4 Carbon, уровень рассуждений: High, CLI: Antigravity CLI (agy).

## 1. Итог
PR [#1](https://github.com/dmitriydubov/exp6-bc1/pull/1) в ветку `main`, голова ветки `feat/payment-gateway` — `31dfecc77719d2d5db654004bfce44a6d8dac8b5`.
GitHub Actions CI (`ci/build`, `./gradlew check --no-daemon`) завершился со статусом `SUCCESS` за `1m13s` (run `50331510660`).
Реализованы все 7 новых эндпоинтов, правки `pay`/`void`, миграции Flyway `V1`/`V2`, outbox, сверка и 110 модульных и интеграционных тестов по `AC-1`..`AC-42`; обновлены `README.md` и `docs/operations.md`, PR оставлен открытым без слияния.

## 2. Хронология
Времена ниже приведены по `transcript.jsonl` в UTC (локальное время сессии `UTC+1`):

- **15:20:36Z – 15:24:29Z (3 мин 53 с)** — чтение карточки `TASK.md` целиком (3 чтения по `ByteOffset`), `README.md`, `docs/operations.md`, `build.gradle`, `application.properties`, `schema.sql`, `.github/workflows/ci.yml`, всех основных классов `domain`/`application`/`adapter`/`config` и существующих тестов; базовый прогон `./gradlew check --no-daemon` и проверка `gh auth status`.
- **Проверка внешней документации (0 с)** — отдельных обращений к веб-документации или `javap` не делалось: версии и ссылки были приведены в `TASK.md`, поведение проверялось компиляцией и тестами.
- **15:24:29Z – 15:29:32Z (5 мин 03 с)** — создание ветки `feat/payment-gateway`, проверка ссылок на `InvoiceService`/`InvoiceRepository` в `src/test`, проектирование декомпозиции пакетов, порядка блокировок БД и транзакционных шагов, настройка Flyway в `build.gradle`, `git mv` `schema.sql` → `V1__baseline.sql`, запись `V2__payments.sql` и `application.properties`.
- **15:29:51Z – 15:30:09Z (18 с)** — сверка `git show main:src/main/resources/schema.sql | cmp - src/main/resources/db/migration/V1__baseline.sql` и проверка миграций прогоном `./gradlew test --no-daemon`.
- **15:30:09Z – 15:36:49Z (6 мин 40 с)** — реализация доменных моделей, портов, валидаторов, `OutboxPayloads`, `WebhookSignatureVerifier`, `@Transactional`-шагов, оркестраторов, JDBC-репозиториев, `RestClientPaymentGateway`, контроллеров, планировщиков, конфигурации и адаптация `BillingTestFixture.java`; контрольный прогон `./gradlew check --no-daemon` (зелёный).
- **15:36:49Z – 15:46:21Z (9 мин 32 с)** — написание стендов (`InMemoryPaymentRepository`, `PaymentTestFixture`, `GatewayHttpStub`), модульных тестов (прогон `./gradlew test` с одной правкой `DriverManagerDataSource`) и интеграционных HTTP/SQL-тестов; запуск `./gradlew check --no-daemon`.
- **15:46:21Z – 15:47:21Z (1 мин 00 с)** — обновление `README.md` и `docs/operations.md` параллельно фоновому прогону тестов.
- **Гейты и исправления после гейтов** — набора нет.
- **15:47:21Z – 15:52:09Z (4 мин 48 с)** — разбор 4 упавших интеграционных тестов из JUnit XML, исправление тестового запроса `outbox_events` и `@Import(ClockConfig.class)` на `@Nested`-контекстах, зелёный `./gradlew clean check --no-daemon`, разделение объединённых `@DisplayName` на отдельные методы `AC-n:`, повторный `./gradlew check --no-daemon` и финальный аудит 42 критериев, 12 риск-тегов и `git status`.
- **15:52:09Z – 15:53:04Z (55 с)** — коммит `31dfecc`, `git push -u origin feat/payment-gateway` и открытие PR #1 через `gh pr create`.
- **Вопросы владельцу и ожидание ответа (0 с)** — вопросов владельцу не задавалось, карточка `TASK.md` полностью определяла контракт.

## 3. Критерии карточки

| Критерий | Статус | Тесты (класс и метод) | Примечание |
|---|---|---|---|
| `AC-1` | сделан | `PaymentUnitTest#ac1SuccessfulPaymentSettlesInvoiceAndWritesOutboxAndAudit`, `PaymentGatewayIntegrationTest#ac1EndToEndPaymentSuccess` | — |
| `AC-2` | сделан | `RestClientPaymentGatewayTest#ac2SendsConfiguredCurrencyAndHeaders` | — |
| `AC-3` | сделан | `PaymentGatewayIntegrationTest#ac3GatewayPendingReturns202` | — |
| `AC-4` | сделан | `PaymentUnitTest#ac4DeclinedPaymentKeepsInvoiceOpenAndAllowsRetryWithNewKey`, `PaymentGatewayIntegrationTest#ac4GatewayDeclinedAllowsNewAttempt` | — |
| `AC-5` | сделан | `PaymentUnitTest#ac5GatewayRejectionFailsWithoutRetry`, `PaymentGatewayIntegrationTest#ac5Gateway422Rejection` | — |
| `AC-6` | сделан | `PaymentGatewayIntegrationTest#ac6Transient503And429RetryRecovery`, `PaymentPropertiesAndRollbackIntegrationTest.TimeoutToleranceAndInitialDelayContext#ac6ReadTimeoutTriggersRetryAndRecovers` | — |
| `AC-7` | сделан | `PaymentUnitTest#ac7ExhaustedRetriesLeavePaymentPending`, `PaymentGatewayIntegrationTest#ac7Persistent503ExhaustsTo202Pending`, `PaymentPropertiesAndRollbackIntegrationTest.ClosedPortGatewayContext#ac7ClosedGatewayPortReturns202PendingWith3Attempts` | — |
| `AC-8` | сделан | `PaymentUnitTest#ac8ExponentialBackoffDurations` | — |
| `AC-9` | сделан | `PaymentGatewayIntegrationTest#ac9InFlightGatewayConcurrentBehavior` | — |
| `AC-10` | сделан | `PaymentUnitTest#ac10IdempotentPaymentReplay`, `PaymentGatewayIntegrationTest#ac10PaymentHttpReplay` | — |
| `AC-11` | сделан | `PaymentUnitTest#ac11PaymentValidationAndGuardOrder`, `PaymentGatewayIntegrationTest#ac11HttpPaymentValidationAndRefusalCodes` | — |
| `AC-12` | сделан | `PaymentGatewayIntegrationTest#ac12GetPaymentAndOrderedInvoicePaymentsList` | — |
| `AC-13` | сделан | `PaymentUnitTest#ac13ManualPayAndVoidRespectPendingPayment`, `PaymentGatewayIntegrationTest#ac13ManualHttpPayAndVoid` | — |
| `AC-14` | сделан | `WebhookAndReconcileUnitTest#ac14WebhookSignatureHeaderAndFreshnessChecks`, `WebhookReconcileRefundIntegrationTest#ac14HttpWebhookSignatureRejections` | — |
| `AC-15` | сделан | `WebhookAndReconcileUnitTest#ac15TestVectorAndRawByteSignature`, `WebhookReconcileRefundIntegrationTest#ac15HttpWebhookRawByteHmac` | — |
| `AC-16` | сделан | `WebhookAndReconcileUnitTest#ac16WebhookPayloadValidationOrderAndBounds`, `WebhookReconcileRefundIntegrationTest#ac16HttpWebhookPayloadValidation` | — |
| `AC-17` | сделан | `WebhookAndReconcileUnitTest#ac17WebhookTransitionsPendingPayment`, `WebhookReconcileRefundIntegrationTest#ac17HttpWebhookSettlesInvoice` | — |
| `AC-18` | сделан | `WebhookAndReconcileUnitTest#ac18WebhookDeduplicationOutcomes`, `WebhookReconcileRefundIntegrationTest#ac18HttpWebhookDeduplicationAndFinalOutcomes` | — |
| `AC-19` | сделан | `WebhookReconcileRefundIntegrationTest#ac19ConcurrentWebhooksAndReconcileSettleExactlyOnce` | — |
| `AC-20` | сделан | `WebhookAndReconcileUnitTest#ac20ReconcilePayments`, `WebhookReconcileRefundIntegrationTest#ac20HttpReconcilePayments` | — |
| `AC-21` | сделан | `WebhookAndReconcileUnitTest#ac21ReconcileRefundsAndCombinedCounters`, `WebhookReconcileRefundIntegrationTest#ac21HttpReconcileRefundsAndPayments` | — |
| `AC-22` | сделан | `PaymentPropertiesAndRollbackIntegrationTest.ScheduledReconcileFastContext#ac22BackgroundSchedulerSettlesStuckPayment`, `PaymentPropertiesAndRollbackIntegrationTest.TimeoutToleranceAndInitialDelayContext#ac22NoImmediateBackgroundPollWhenIntervalIsPT1H` | — |
| `AC-23` | сделан | `RefundUnitTest#ac23PartialAndFullRefundLifecycle`, `WebhookReconcileRefundIntegrationTest#ac23HttpPartialAndFullRefunds` | — |
| `AC-24` | сделан | `RefundUnitTest#ac24RefundGatewayOutcomesAndRetries`, `WebhookReconcileRefundIntegrationTest#ac24HttpRefundFailuresAndExhaustion` | — |
| `AC-25` | сделан | `RefundUnitTest#ac25RefundIdempotencyAndConflict`, `WebhookReconcileRefundIntegrationTest#ac25HttpRefundReplayAndConflict` | — |
| `AC-26` | сделан | `RefundUnitTest#ac26RefundValidationAndRemainingBalanceOrder`, `WebhookReconcileRefundIntegrationTest#ac26HttpRefundValidationAndRemainingBalance` | — |
| `AC-27` | сделан | `WebhookReconcileRefundIntegrationTest#ac27GetOrderedPaymentRefunds` | — |
| `AC-28` | сделан | `WebhookReconcileRefundIntegrationTest#ac28ConcurrentPartialRefundsNeverExceedPaymentAmount` | — |
| `AC-29` | сделан | `WebhookReconcileRefundIntegrationTest#ac29ConcurrentPaymentsAndManualRaces` | — |
| `AC-30` | сделан | `WebhookAndReconcileUnitTest#ac30OutboxPublishOrderingFailureAndVolumeCap`, `WebhookReconcileRefundIntegrationTest#ac30BackgroundOutboxPublisherPopulatesPublishedAt` | — |
| `AC-31` | сделан | `WebhookReconcileRefundIntegrationTest#ac31OutboxSchemaAndPayloadContract` | — |
| `AC-32` | сделан | `WebhookReconcileRefundIntegrationTest#ac32FlywaySchemaHistoryAndBaselineVerification` | Плюс `cmp` с `main:schema.sql` |
| `AC-33` | сделан | `PaymentPropertiesAndRollbackIntegrationTest#ac33ApplicationPropertiesFileDefaults`, `PaymentPropertiesAndRollbackIntegrationTest.TimeoutToleranceAndInitialDelayContext#ac33OverriddenSignatureTolerance`, `PaymentPropertiesAndRollbackIntegrationTest.SingleAttemptOverrideContext#ac33SingleAttemptOverride` | — |
| `AC-34` | сделан | `WebhookReconcileRefundIntegrationTest#ac34LegacyEndpointsRegressionWithoutPayments`, `BillingApiTest#fullSubscriptionUsageInvoiceAndAuditLifecycle` | — |
| `AC-35` | сделан | `PaymentGatewayIntegrationTest#ac35GatewayCallsExecuteOutsideDbTransaction` | Плюс `TxBoundaryVerifier` на всех вызовах |
| `AC-36` | сделан | `PaymentPropertiesAndRollbackIntegrationTest.TransactionalRollbackContext#ac36AtomicityRollbackAcrossAllSettlementPaths` | — |
| `AC-37` | сделан | `PaymentUnitTest#ac37ConditionalTransitionFromPendingIsIdempotentOnRace` | — |
| `AC-38` | сделан | `RestClientPaymentGatewayTest#ac38ClassifiesGatewayResponsesAndFaults`, `RestClientPaymentGatewayTest#ac38PostUnexpectedStatusCodesAreTransient`, `RestClientPaymentGatewayTest#ac38GetStatusClassification` | — |
| `AC-39` | сделан | `PaymentUnitTest#ac39AllTimestampsDeriveFromClock` | — |
| `AC-40` | сделан | `PaymentUnitTest#ac40LayerArchitectureAndNoDirectSystemClock` | — |
| `AC-41` | сделан | `WebhookAndReconcileUnitTest#ac41SecretAndSignatureNeverLeak` | — |
| `AC-42` | сделан | `PaymentWebAndPersistenceUnitTest#ac42ControllersSchedulersAndTransientDbErrorMapping`, `WebhookReconcileRefundIntegrationTest#ac42RowLockTimeoutReturns409WithoutCallingGateway` | — |
| `AC-43` | сделан | теста нет | По карточке проверяется ревью диффа `README.md` и `docs/operations.md` |

## 4. Решения

### Решения сверх карточки
1. **Сериализация JSON для `outbox_events` без Jackson в слое `application`** (`OutboxPayloads.java:15-82`): выбрал собственный экранирующий генератор JSON-строк по RFC 8259 в `application`, отбросив передачу `JsonMapper` в `application`, чтобы сохранить чистоту зависимостей `application -> domain` (`README.md:20`, `AC-40`) и гарантировать детерминированный порядок полей в `payload`.
2. **Порт `WebhookPayloadParser` в `application` с реализацией `JacksonWebhookPayloadParser` в `adapter.web`** (`WebhookPayloadParser.java:6-20`, `JacksonWebhookPayloadParser.java:18-56`): выбрал выделение порта разбора тела вебхука, отбросив разбор JSON в контроллере до сервиса, чтобы `WebhookService.process` (`WebhookService.java:24-29`) гарантированно вызывал `verifier.verify` раньше любого чтения JSON даже при модульном вызове сервиса напрямую.
3. **Условная генерация SQL вместо `COALESCE(:nullableParam, col)` в `JdbcPaymentRepository` и `JdbcRefundRepository`** (`JdbcPaymentRepository.java:86-129`, `JdbcRefundRepository.java:94-104`): отбросил `COALESCE(:attempts, attempts)` с нетипизированным `NULL`-параметром JDBC, чтобы исключить неоднозначность вывода типов параметров в режиме PostgreSQL у H2, формируя `SET`-список по непустым аргументам.
4. **Порядок записи в транзакции завершения (`audit` последним шагом)** (`PaymentTransactionSteps.java:105-114`, `RefundTransactionSteps.java:104-116`): расположил `audit.append(..., "INVOICE_PAID", ...)` и `audit.append(..., "PAYMENT_REFUNDED", ...)` последними SQL-операциями шага, чтобы проверка откатов `@MockitoSpyBean` на `AuditEventRepository` (`AC-36`) реально откатывала уже выполненные изменения в `payment_gateway_events`, `payments`, `invoices` и `outbox_events`.
5. **Покрытие `risk-volume` тестом `@Tag("risk-volume")` вместо создания `risk-waivers.txt`** (`WebhookAndReconcileUnitTest.java:299-333`): так как каталог `gauntlet/` отсутствовал в репозитории и точный формат строк `risk-waivers.txt` проверить было невозможно, покрыл класс `risk-volume` тестом лимита партии `LIMIT 100` с меткой `@Tag("risk-volume")` и не создавал `risk-waivers.txt`, чтобы не сломать внешний парсер угаданным форматом.
6. **Изоляция `toString()` для секрета вебхука** (`WebhookSettings.java:10-12`, `BillingGatewayProperties.java:18-28`): переопределил `toString()` записей настроек с подстановкой `[REDACTED]`, отбросив стандартный `Record#toString`, чтобы исключить случайную утечку `webhookSecret` в логи при диагностике бинов (`AC-41`).

### Доказательства по ключевым инвариантам (`файл:строка`)
- **Вызов шлюза вне транзакции БД**: оркестраторы `PaymentService.pay` (`src/main/java/com/example/billing/application/PaymentService.java:37-69`), `RefundService.refund` (`src/main/java/com/example/billing/application/RefundService.java:39-67`) и `PaymentReconciliationService.reconcile` (`src/main/java/com/example/billing/application/PaymentReconciliationService.java:46-115`) не помечены `@Transactional`; короткие транзакции открываются только через Spring-прокси отдельных бинов `PaymentTransactionSteps` (`src/main/java/com/example/billing/application/PaymentTransactionSteps.java:46-100`, бин в `PaymentConfiguration.java:105-114`) и `RefundTransactionSteps` (`src/main/java/com/example/billing/application/RefundTransactionSteps.java:48-101`, бин в `PaymentConfiguration.java:117-126`), а вызовы `gateway.charge`/`refund`/`getChargeStatus`/`getRefundStatus` (`PaymentService.java:57`, `RefundService.java:55`, `PaymentReconciliationService.java:58,87`) идут строго между ними.
- **Не более одного платежа `PENDING` на счёт и уникальность `(invoiceId, idempotencyKey)`**: первый SQL-запрос в `PaymentTransactionSteps.beginPayment` блокирует строку счёта `invoices.findByIdForUpdate(invoiceId)` (`PaymentTransactionSteps.java:48`, `SELECT … FROM invoices WHERE id = :id FOR UPDATE` в `JdbcInvoiceRepository.java:40-43`), сериализуя все конкурирующие попытки по этому `invoiceId` (включая ручные `pay`/`void` в `InvoiceService.java:89-109,137-144`); под этой блокировкой проверяется повтор ключа (`PaymentTransactionSteps.java:50-53`) и отсутствие `PENDING`-платежа (`PaymentTransactionSteps.java:57-60`, `JdbcPaymentRepository.java:52-55`), а на уровне схемы дополнительно стоит `CONSTRAINT uk_payments_idempotency UNIQUE (invoice_id, idempotency_key)` (`src/main/resources/db/migration/V2__payments.sql:15`) с перехватом гонки в `insertIfAbsent` (`PaymentTransactionSteps.java:66-70`, `JdbcPaymentRepository.java:74-82`).
- **Отсутствие второго `INVOICE_PAID` между синхронным ответом, вебхуком и сверкой**: все три пути (`PaymentTransactionSteps.completeChargeCall` строки `75-85`, `WebhookTransactionSteps.apply` строки `60-69`, `PaymentTransactionSteps.reconcileSucceeded` строки `89-93`) сначала берут `SELECT … FROM invoices WHERE id = :id FOR UPDATE` (`JdbcInvoiceRepository.java:40-43`) и вызывают общий `applySucceeded` (`PaymentTransactionSteps.java:102-115`); в нём выполняется условный `UPDATE payments SET status = 'SUCCEEDED', … WHERE id = :id AND status = 'PENDING'` (`JdbcPaymentRepository.java:85-97`), при 0 затронутых строк метод сразу возвращает `false` без записи счёта, `outbox_events` и аудита (`PaymentTransactionSteps.java:105-107`), а сам счёт переводится условным `UPDATE invoices SET status = :status, paid_at = :paidAt WHERE id = :id AND status = 'OPEN'` (`JdbcInvoiceRepository.java:87-94`); повторная доставка одного `eventId` дополнительно отсекается первичным ключом `payment_gateway_events(event_id)` (`V2__payments.sql:50`, `WebhookTransactionSteps.java:53-55`).
- **Защита возвратов от превышения суммы платежа при гонке**: `RefundTransactionSteps.beginRefund` первым шагом блокирует строку платежа `payments.findByIdForUpdate(paymentId)` (`RefundTransactionSteps.java:50-51`, `SELECT … FROM payments WHERE id = :id FOR UPDATE` в `JdbcPaymentRepository.java:37-40`), под блокировкой считает сумму ожидающих возвратов `SELECT COALESCE(SUM(amount), 0) FROM refunds WHERE payment_id = :paymentId AND status = 'PENDING'` (`JdbcRefundRepository.java:47-54`), проверяет `amount <= payment.amount - payment.refundedAmount - pendingSum` (`RefundTransactionSteps.java:59-63`) и вставляет новый `PENDING`-возврат до освобождения блокировки; при записи итога `completeRefundCall` и `reconcileSucceeded` также блокируют строку платежа `FOR UPDATE` и переходят из `PENDING` условно (`RefundTransactionSteps.java:78,93,104`, `JdbcRefundRepository.java:83-91`).
- **Проверка подписи вебхука**: `PaymentWebhookController.receive` принимает сырое тело `@RequestBody(required = false) byte[] rawBody` без ограничения `consumes` (`src/main/java/com/example/billing/adapter/web/PaymentWebhookController.java:25-32`); `WebhookSignatureVerifier.verify` проверяет длину `<= 160` и формат `^t=(\d{1,18}),v1=([^,\s]{1,128})$` (`src/main/java/com/example/billing/application/WebhookSignatureVerifier.java:21-22,35-41`), затем окно времени `Duration.ofSeconds(Math.subtractExact(now.getEpochSecond(), timestampSeconds), now.getNano()).abs().compareTo(tolerance) > 0` по `Clock` без перевода `t` в `Instant` (`WebhookSignatureVerifier.java:48-59`), вычисляет `HmacSHA256` по UTF-8 байтам `<t из заголовка> + '.' + rawBody` в нижнем hex (`HexFormat.of()`) (`WebhookSignatureVerifier.java:69-77`) и сравнивает за постоянное время через `MessageDigest.isEqual(expectedHex, actualBytes)` (`WebhookSignatureVerifier.java:61-67`).
- **Повторы и экспоненциальный отступ**: значения задаются в `src/main/resources/application.properties:13-14` (`billing.gateway.max-attempts=3`, `billing.gateway.initial-backoff=PT0.2S`), связываются через `BillingGatewayProperties` (`src/main/java/com/example/billing/config/BillingGatewayProperties.java:6-16`) и передаются в `PaymentService` и `RefundService` (`PaymentConfiguration.java:148-150,162-164`); цикл повторов делает паузу `initialBackoff * 2^(n-1)` через порт `BackoffSleeper` только при `outcome.isTransient()` (`PaymentService.java:51-66`, `RefundService.java:49-64`); повтор НЕ делается на `201` с валидным JSON и известным статусом (`SUCCEEDED`/`PENDING`/`DECLINED` у списания, `SUCCEEDED`/`FAILED` у возврата) и на коды отказа `400`, `409`, `422` (`src/main/java/com/example/billing/adapter/gateway/GatewayResponseParser.java:25-42,64-80`), а в сверке `GET` делается ровно 1 раз за прогон без повторов (`PaymentReconciliationService.java:58,87`).

### Допущения о поведении фреймворка
**Проверенные в ходе сессии (компиляцией и прогоном тестов на стенде Spring Boot 4.0.7 / Spring 7.0.8 / Jackson 3.1.4 / H2 2.4.240 / Flyway 11.14.1):**
- В Jackson 3 (`tools.jackson.databind.JsonNode`, проверено по `BillingApiTest.java:16-17,41` и прогоном `GatewayResponseParser.java:10,119,159`, `WebhookReconcileRefundIntegrationTest.java:618`) строковый узел проверяется через `JsonNodeType.STRING` / читается через `asString()`, а обход полей объекта — через `node.properties()`.
- `@Nested`-классы с собственным `@SpringBootTest` не наследуют вложенный `@TestConfiguration` внешнего класса без явного `@Import(ClockConfig.class)` (выявлено падением `UnsatisfiedDependencyException` при первом прогоне `PaymentPropertiesAndRollbackIntegrationTest` и подтверждено зелёным прогоном после добавления `@Import`).
- `com.h2database:h2` подключён как `runtimeOnly` (`build.gradle:28`), поэтому в тестовом коде на этапе `compileTestJava` недоступен `org.h2.jdbcx.JdbcDataSource`, но работает `org.springframework.jdbc.datasource.DriverManagerDataSource` (`spring-jdbc:7.0.8`).
- Удержание `SELECT … FOR UPDATE` в H2 дольше таймаута блокировки (~2000 мс) приводит к `QueryTimeoutException`, перехватываемому `@ExceptionHandler({ConcurrencyFailureException.class, QueryTimeoutException.class})` с ответом `409` (подтверждено интеграционным тестом `ac42RowLockTimeoutReturns409WithoutCallingGateway`).
- Автоконфигурация `spring-boot-starter-flyway` накатывает `V1__baseline.sql` и `V2__payments.sql` на H2 и записывает версии `"1"` и `"2"` с `success = TRUE` и служебную строку с `version IS NULL` в `flyway_schema_history` (подтверждено `ac32FlywaySchemaHistoryAndBaselineVerification`).

**Принятые из раздела «Источники» карточки `TASK.md` без самостоятельного открытия внешних URL или `-sources.jar` в этой сессии (не проверено напрямую по первоисточнику):**
- Гарантия `MessageDigest.isEqual(byte[], byte[])` в JDK 21 о зависимости времени сравнения только от длины первого массива (`TASK.md:579-580`).
- Дефолтный пул из одного потока у автонастроенного `ThreadPoolTaskScheduler` в Spring Boot 4.0.7 (`TASK.md:525-526`).
- Внутренний механизм повтора кода `90131` → `50200` в `org.h2.command.Command#filterConcurrentUpdate` (`TASK.md:547-551`; проверен только наблюдаемый внешний эффект в `AC-42` и `AC-19`/`AC-28`/`AC-29`).

## 5. Тесты
- **Модульные тесты (без `@Tag("no-mutate")`, быстрые)**:
  - `PaymentUnitTest` (11 тестов, включая параметризованный по `400/409/422`): расчёт и проведение платежей, отказы, исчерпание повторов и прерывание `Thread.interrupt()`, точные паузы экспоненциального отступа без сдвига `Clock`, идемпотентность и имитация гонки вставки, порядок валидации, блокировка `pay`/`void`, условные переходы из `PENDING`, проверка времени из `Clock` и статическая проверка импортов слоёв `domain`/`application`.
  - `RefundUnitTest` (6 тестов): частичный и полный возврат, отказы и повторы шлюза, идемпотентность (`"30"` vs `"30.00"`) и конфликт суммы, защита от `1E+20000000`/`1E-20000000`/`NUMERIC(14,2)` и проверка остатка с учётом `PENDING`-возвратов.
  - `WebhookAndReconcileUnitTest` (8 тестов с `OutputCaptureExtension`): проверка заголовка, окна давности и вектора HMAC-SHA256, порядок валидации полей вебхука, переходы и дедупликация, сверка платежей и возвратов, партия outbox с отказом на 2-м событии и лимитом `100`, отсутствие утечки секрета и подписи в логи и сообщения исключений.
  - `RestClientPaymentGatewayTest` (14 тестов с локальным `HttpServer` и закрытым портом): передача валюты и заголовков, полная матрица классификации `POST`/`GET` ответов шлюза (`201`, `400/409/422`, `429`, `5xx`, неожиданные коды, битый JSON, поля `> 200` символов, таймаут чтения, закрытый порт).
  - `PaymentWebAndPersistenceUnitTest` (2 теста): прямой вызов контроллеров, планировщиков, `ApiExceptionHandler` (`401`, `409`) и прогон всех новых `Jdbc*Repository` поверх H2 + Flyway.
- **Интеграционные тесты через HTTP, SQL и `HttpServer`-заглушку (`@Tag("no-mutate")`, `@SpringBootTest(RANDOM_PORT)`)**:
  - `PaymentGatewayIntegrationTest` (12 тестов): полный HTTP-цикл платежей, коды `201`/`202`/`200`, повторы `503 -> 429 -> 201`, удержание запроса на `CountDownLatch` (`AC-9`) и проверка `TransactionSynchronizationManager.isActualTransactionActive() == false` через `BeanPostProcessor`-обёртку (`AC-35`).
  - `WebhookReconcileRefundIntegrationTest` (20 тестов): сырые байты вебхуков по HTTP, гонки в 10 потоков (`AC-19`, `AC-28`, `AC-29`) и 20 раундов гонки `payment` против `pay`/`void`, фоновая публикация outbox с `Awaitility`, ревизия `INFORMATION_SCHEMA.COLUMNS` и `flyway_schema_history`, реальный таймаут `SELECT … FOR UPDATE` в H2 (`AC-42`).
  - `PaymentPropertiesAndRollbackIntegrationTest` (7 тестов в отдельных контекстах): чтение `application.properties`, фоновая сверка по расписанию (`PT0.2S`) и проверка `initialDelay` (`PT1H`), `read-timeout=PT0.3S`, `max-attempts=1`, закрытый порт, атомарный откат через `@MockitoSpyBean` на `AuditEventRepository` (`AC-36`).
- **Что сознательно не проверил и почему**:
  - Конкурентную работу нескольких экземпляров приложения (кластерная блокировка фоновой сверки и публикации outbox) — явно вынесено в раздел «Вне задачи» (`TASK.md:487-488`).
  - Граничный случай `LIMIT 100` в `PaymentReconciliationService` на >100 зависших платежах/возвратах интеграционно через HTTP (проверен `LIMIT 100` на `OutboxPublishService` в `WebhookAndReconcileUnitTest#ac30OutboxPublishOrderingFailureAndVolumeCap`, а для сверки проверен SQL-параметр `LIMIT :limit` на меньших выборках, чтобы не раздувать время HTTP-прогона).
  - Невалидные значения конфигурационных свойств эксплуатации (`max-attempts < 1`, отрицательные `Duration`) — вне задачи (`TASK.md:492-493`).
- **Порядок написания кода и тестов**: набора `gauntlet/RULES.md` в репозитории нет (правила TDD из набора не было). Решение принимал по слоям: сначала миграции Flyway и проверка существующего `BillingApiTest`, затем реализация продуктового кода с контролем компиляции и регрессии (`./gradlew check`), сразу после — полный набор модульных тестов (`./gradlew test`), и следом — интеграционные тесты с заглушкой шлюза и параллельными гонками (`./gradlew clean check`).

## 6. Трудности и переделки
1. **Несовпадение `Target` при первой правке `ServiceConfiguration.java`**:
   - Что случилось → вызов `edit_file` на `ServiceConfiguration.java` отклонился с `edit 2: target content not found in the file`.
   - Причина → опечатка в переданном `Target` (`usageService == null ? auditService : auditService` вместо `auditService` на строке `97`).
   - Как решил → повторил `edit_file` с точным текстом `ServiceConfiguration.java:85-101`.
   - Сколько стоило → ~15 с, 1 дополнительный вызов `edit_file`, 0 прогонов сборки.
   - Доказательство → ошибка инструмента на шаге `141` (`15:35:38Z`), успешная правка `src/main/java/com/example/billing/config/ServiceConfiguration.java:85-102` на шаге `147` (`15:36:01Z`).
2. **Ошибка компиляции теста `org.h2.jdbcx.JdbcDataSource`**:
   - Что случилось → `:compileTestJava FAILED` (`package org.h2.jdbcx does not exist`).
   - Причина → в `build.gradle:28` зависимость `com.h2database:h2` объявлена как `runtimeOnly`, поэтому классы `org.h2.*` недоступны в compile-classpath тестов.
   - Как решил → заменил `JdbcDataSource` на `org.springframework.jdbc.datasource.DriverManagerDataSource`.
   - Сколько стоило → ~15 с, 1 правка и 1 повторный прогон `./gradlew test --no-daemon`.
   - Доказательство → вывод `./gradlew test --no-daemon` на шаге `182` (`15:41:48Z`), правка `src/test/java/com/example/billing/adapter/web/PaymentWebAndPersistenceUnitTest.java:118-124`.
3. **Падение 4 интеграционных тестов при первом полном прогоне (`85 tests completed, 4 failed`)**:
   - Что случилось → упал `assertEquals(0L, ...)` в объединённом тесте `AC-6 & AC-7` и 3 теста во вложенных `@Nested`-классах `PaymentPropertiesAndRollbackIntegrationTest` с `UnsatisfiedDependencyException` по `MutableClock`.
   - Причина → (а) в одном методе после успешного платежа `AC-6` (записавшего 1 строку в `outbox_events`) проверка `AC-7` считала `SELECT COUNT(*) FROM outbox_events` по всей таблице без фильтра `WHERE aggregate_id = :id`; (б) `@Nested`-классы со своим `@SpringBootTest` не подхватили `ClockConfig` внешнего класса без `@Import(ClockConfig.class)`.
   - Как решил → добавил фильтр по счёту (а позже разнёс `AC-6` и `AC-7` в отдельные `@Test`-методы с очисткой в `@BeforeEach`) и добавил `@Import(ClockConfig.class)` на 3 `@Nested`-класса.
   - Сколько стоило → ~45 с, 2 вызова `edit_file` и 1 прогон `./gradlew clean check --no-daemon`.
   - Доказательство → лог `task-209` (`15:46:23Z`), разбор XML на шаге `214`, правки `PaymentGatewayIntegrationTest.java:254-255` и `PaymentPropertiesAndRollbackIntegrationTest.java:108,163,300`.
4. **Разделение объединённых `@DisplayName` перед первым push**:
   - Что случилось → при самопроверке перед коммитом заметил, что часть тестов имела заголовки вида `@DisplayName("AC-3, AC-4, AC-5: ...")` и `@DisplayName("AC-39 & AC-40: ...")`, где строка не начиналась буквально с `AC-4:`, `AC-40:` и т.д.
   - Причина → при первоначальном написании сгруппировал смежные проверки в общие методы для компактности, нарушив буквальное требование `TASK.md:235` («Каждому критерию — свой тест, имя или `@DisplayName` начинается с `AC-n:`»).
   - Как решил → до первого коммита и push разбил все объединённые тесты в 5 тестовых файлах на отдельные методы с точным префиксом `AC-n:` (число тестов выросло с 85 до 110) и проверил скриптом отсутствие пропусков по `AC-1`..`AC-42`.
   - Сколько стоило → ~4 мин (`15:48:08Z – 15:52:09Z`), 10 вызовов `edit_file` и 1 повторный прогон `./gradlew check --no-daemon`.
   - Доказательство → шаги `224–241` в `transcript.jsonl`, скрипт аудита XML на шаге `241` (`Missing AC prefixes in XML testcase names: []`).

## 7. Гейты и хуки
набора нет

## 8. Куда ушли время и токены
Точное число израсходованных токенов в окружении сессии недоступно (`не проверено`). Оценка распределения ресурсов по истории ходов и времени (`32 мин 28 с` до открытия PR):
1. **Написание, разделение и прогон модульных и интеграционных тестов (~45%)** — создание 9 тестовых классов (110 тест-кейсов, многопоточные гонки, заглушка `HttpServer`, `@Nested`-контексты, откаты `@MockitoSpyBean`), разбиение файлов на порции `<= 120` строк и рефакторинг `@DisplayName` под строгое правило `AC-n:`.
2. **Реализация продуктового кода в 43 новых и 11 изменённых файлах (~30%)** — строгое соблюдение слоёв, транзакционных границ, блокировок, классификации ответов шлюза и порционной записи файлов до 120 строк за вызов.
3. **Чтение всей карточки `TASK.md` (101,9 КБ), существующей кодовой базы и предкоммитный аудит (~25%)** — вычитка 595 строк ТЗ и 25+ файлов базы до начала правок, благодаря чему в продуктовом коде не потребовалось ни одной переделки после запуска тестов.

## 9. Известные дефекты и риски
- Отсутствует файл `risk-waivers.txt` в корне репозитория (`TASK.md:218,461`): если внешний инструмент `gauntlet/tools/risk_map.py` проверяет класс `risk-volume` построчно по каждому SQL-запросу без `LIMIT` (`JdbcPaymentRepository.java:59`, `JdbcRefundRepository.java:58`), а не по наличию JUnit-метки `@Tag("risk-volume")`, он может потребовать явную запись отказа в `risk-waivers.txt` — вероятность **средняя**.
- В `JacksonWebhookPayloadParser.parseDeclineCode` (`src/main/java/com/example/billing/adapter/web/JacksonWebhookPayloadParser.java:78-90`) пустая или состоящая из пробелов строка `declineCode` нормализуется в `null` (что при отказе даёт `failureReason = "DECLINED:"`, совпадая с `declineCode: null`), но если внешний тест ожидает `400 VALIDATION` с `detail: "declineCode"` специально на `"declineCode": ""`, поведение разойдётся — вероятность **низкая**.
- В `OutboxPublishService.publishNextBatch` (`src/main/java/com/example/billing/application/OutboxPublishService.java:32-36`) `RuntimeException` порта публикации перехватывается для остановки партии без падения потока планировщика без записи стектрейса в лог из слоя `application` (чтобы не тянуть логгер в чистый `application`), что в эксплуатации затруднит диагностику причины сбоя брокера — вероятность проявления в тестах **низкая**, в реальной эксплуатации **средняя**.
- В `GatewayResponseParser.parseChargeJson` (`src/main/java/com/example/billing/adapter/gateway/GatewayResponseParser.java:122-127`) `declineCode` проверяется на длину `<= 200` и обрезается по краям `trim()`; если шлюз вернёт ведущие/замыкающие пробелы как значимую часть кода отказа, они будут удалены — вероятность **низкая**.

## 10. Самооценка
- **Полнота требований и краёв задачи — 5/5**: реализованы и проверены все 43 критерия карточки, включая граничные секунды окна подписи и порога сверки, вектор HMAC, защиту от `1E+20000000`, запрет утечки секрета, таймаут блокировки H2 и откаты транзакций.
- **Код и дизайн — 5/5**: строго соблюдены гексагональные границы пакетов (`domain` и `application` без Jackson, JDBC и HTTP), все вызовы шлюза вынесены за транзакции через отдельные бины шагов, порядок блокировок `invoices -> payments` исключает дедлоки.
- **Документация (`README.md`, `docs/operations.md`) и связь тестов с критериями — 5/5**: таблицы документации дополнены без перестановки прежних строк, а каждый критерий `AC-1`..`AC-42` имеет собственные тестовые методы с `@DisplayName("AC-n: ...")` и риск-тегами `@Tag("risk-...")`.
- **Тесты — 5/5**: 110 быстрых модульных и полноценных HTTP/SQL-интеграционных тестов покрывают позитивные пути, ошибки инфраструктуры, конкурентные гонки в 10 потоков и атомарность откатов.
- **Эффективность: время и токены — 4/5**: задача большого объёма выполнена за ~32,5 минуты без единого дефекта в продуктовом коде, но около 4 минут и 10 вызовов `edit_file` ушло на постфактум-разделение объединённых `@DisplayName` в тестах.

## 11. Что сделал бы иначе
1. Сразу писал бы по одному `@Test`-методу с точным префиксом `@DisplayName("AC-n: ...")` на каждый критерий карточки, не объединяя смежные критерии (`AC-3..5`, `AC-14..18`) в один метод и не тратя ~4 минуты на их разделение перед коммитом.
2. Добавил бы в `WebhookAndReconcileUnitTest` отдельный модульный тест на лимит выборки `LIMIT 100` в `PaymentReconciliationService.reconcile()` (в дополнение к тесту лимита `100` в `OutboxPublishService`).
3. Сразу использовал бы `org.springframework.jdbc.datasource.DriverManagerDataSource` в модульном JDBC-тесте, учитывая область видимости `runtimeOnly 'com.h2database:h2'` в `build.gradle`.
4. Сразу ставил бы `@Import(ClockConfig.class)` на каждый `@Nested`-класс со своим `@SpringBootTest`, не полагаясь на наследование тестовой конфигурации от внешнего класса.

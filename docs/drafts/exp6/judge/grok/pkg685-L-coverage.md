# Покрытие сеанса

Оценки и дефекты не пересматривались. `verdict.md` не менялся. Журнала вызовов на диске нет: список ниже собран по памяти сеанса. Где точной границы не помню, так и написано.

## 1. Покрытие

### `L.diff`

Файл на 9094 строки (`wc -l`). Целиком не прочитан.

Прочитанные окна (с перекрытиями):

- строки 1–200
- строки 200–999 (offset 200, limit 800)
- строки 1000–1999 (offset 1000, limit 1000)
- строки 1990–2989 (запрос был limit 1100, отдача обрезана до 1000 строк)
- строки 2986–3985 (так же обрезано до 1000)
- строки 3974–4673 (offset 3974, limit 700)

Итого тело диффа прочитано непрерывно по строки 1–4673 включительно. Строки 4674–9094 не открывались.

По всему `L.diff` отдельно искались только строки `^diff --git`. Это список файлов в диффе, не их текст. Хвост после 4673 известен по заголовкам, не по содержимому.

В прочитанной части диффа были, среди прочего: `README.md`, `build.gradle`, `docs/operations.md`, `risk-waivers.txt`, правка `AcceptanceStateHook`, адаптеры gateway/outbox/persistence/scheduling/web, прикладные сервисы платежа, возврата, вебхука и сверки, домен, конфиг, `application.properties`, перенос `schema.sql` → `V1__baseline.sql`, весь `V2__payments.sql`, тесты `RestClientPaymentGatewayTest`, `ThreadSleepPauseTest`, `LoggingOutboxPublisherTest`, `BackgroundJobsTest`, `GatewayDownIntegrationTest` и начало `PaymentApiIntegrationTest` (обрыв на проверке `409 PAYMENT_IN_PROGRESS`).

Заголовки диффа после строки 4673, тела которых в диффе нет: остаток `PaymentApiIntegrationTest`; целиком `PaymentConcurrencyIntegrationTest`, `PaymentIntegrationSupport`, `PaymentRetryIntegrationTest`, `PaymentWebAdapterTest`, `ReconciliationIntegrationTest`, `RefundIntegrationTest`, `ScheduledReconciliationIntegrationTest`, `SchemaAndSettingsIntegrationTest`, `TransactionBoundaryIntegrationTest`, `WebhookIntegrationTest`, `BillingTestFixture`, `ClockOnlyTimeTest`, `FakePaymentGateway`, `GatewayRetryTest`, `InMemoryGatewayEventRepository`, `InMemoryOutboxRepository`, `InMemoryPaymentRepository`, `InMemoryRefundRepository`, `InvoicePaymentGuardTest`, `OutboxPublishingServiceTest`, `PaymentQueryServiceTest`, `PaymentServiceTest`, `PaymentTestFixture`, `ReconciliationServiceTest`, `RecordingPause`, `RecordingPublisher`, `RefundServiceTest`, `SecretLeakTest`, `WebhookServiceTest`, `WebhookSigner`, `GatewayPropertiesTest`, `GatewayEventTypeTest`, `ApiClient`, `GatewayStub`, `MutableClock`, `PaymentScenario`, `TestClockConfiguration`.

### Файлы `L/` вне диффа

Каталог `L/src/main/java/com/example/billing` только перечислен (`list_dir`), без чтения содержимого всех файлов.

Открыты целиком (или чтение упёрлось в конец файла): `JdbcRepositorySupport.java`, `InputValidator.java`, `Money.java`, `ApiExceptionHandler.java`, `ScalarValidator.java`, `PersistenceConfiguration.java`, `AuditService.java`, `BillingApplication.java`, `build.gradle`, `ScheduledReconciliationIntegrationTest.java`, `RefundService.java`, `GatewayRetry.java`, `InMemoryPaymentRepository.java`, `PaymentSettler.java`, `GatewayResponseParser.java` (первый заход с offset 300 был пустым: в файле 102 строки; затем файл прочитан с начала), `WebhookEventValidator.java`, `application.properties`, `PaymentService.java`, `WebhookService.java`, `PaymentLedger.java`, `GatewayHttpClients.java`, `docs/verified-docs.md` (запрос на 80 строк, в выдаче строки 1–10, отметки об обрезке не было).

Частично:

- `InvoiceService.java` — примерно строки 50–179 и отдельно 87–102. Начало файла с диска не читалось; узкий hunk конструктора был в уже прочитанном диффе.
- `WebhookServiceTest.java` — строки 1–280. Дальше не читал.
- `docs/operations.md` — строки 40–89. Начало файла с диска не читалось; diff `operations.md` целиком попал в строки 1–200 `L.diff`.
- `TransactionBoundaryIntegrationTest.java` — строки 1–180.
- `JdbcInvoiceRepository.java` — строки 1–120.
- `RefundServiceTest.java` — строки 70–169.
- `WebhookSignatureVerifier.java` — строки 35–64. Сам класс целиком был в прочитанном окне диффа.
- `V2__payments.sql` — с диска строки 1–20; полный текст был в диффе.
- `ReconciliationService.java` — строки 20–39. Класс целиком был в диффе.
- `PaymentSteps.java` — строки 24–63. Класс целиком был в диффе.
- `RefundSteps.java` — с диска примерно строки 20–74. Класс целиком был в диффе.
- `SchemaAndSettingsIntegrationTest.java` — строки 40–47.
- `PaymentConcurrencyIntegrationTest.java` — строки 70–79.
- `InvoiceGuard.java` — строки 14–27. Класс целиком был в диффе.
- `WebhookIntegrationTest.java` — строки 60–67.
- `PaymentRetryIntegrationTest.java` — строки 22–29.
- `src/main/resources/db/migration/V1__baseline.sql` — файл не открывался. Поиск `FOREIGN KEY|REFERENCES` вернул шесть строк.

`README.md` с диска не открывался. Текст правки был в начале `L.diff`. Позже поиск по `README.md` дал номера строк 7, 24, 42, 44, 74, не весь файл.

Поиск `@DisplayName` по `L/src/test` дал имена тестов, не тела. Так же точечно искались `Instant.now` / `System.currentTimeMillis` в `L/src/main` (совпадений нет), `@Transactional`, `tryInsertRow` / `CONCURRENT`, `gauntlet` в `*.gradle`, строки про деньги и `BATCH_SIZE` в тестах, несколько фраз в `README.md` и `operations.md`.

Не открывались: приёмочный `.feature`, `AcceptanceStateHook` с диска (только hunk в диффе), большинство тестов из хвоста диффа, `GatewayStub`, `ApiClient`, `MutableClock`, `PaymentScenario`, `FakePaymentGateway`, in-memory репозитории кроме `InMemoryPaymentRepository`, `PaymentServiceTest`, `ReconciliationServiceTest`, `RefundIntegrationTest` и прочие из списка заголовков выше, если они не названы в этом разделе.

### `base/`

Открыт только `base/build.gradle` целиком. Исходники, тесты, `schema.sql`, `README.md` и `docs/` базы не открывались. Сравнение `V1` с базовым `schema.sql` по байтам не делалось: в диффе у переименования указано similarity index 100%.

## 2. Не проверено

Сборку, тесты и сервер не запускал. Скрытый прогон `C` не смотрел. Ниже то, что по коду не доказывается, и какой запуск это закрыл бы.

- Фактический HTTP: код ответа, порядок полей JSON, `Content-Type` без лишнего charset, что `RestClient.exchange` не превращает 400/409/422 в исключение до классификатора. Решает прогон `RestClientPaymentGatewayTest` и `PaymentApiIntegrationTest` против заглушки. Текст первого теста в диффе есть, прогона нет.
- Таймауты `PT1S`/`PT2S` и пауза `initial-backoff × 2^(n−1)` на живых часах. Логика `GatewayRetry` и `ThreadSleepPause` прочитана, стена времени не измерялась. Решает `PaymentRetryIntegrationTest` и `ThreadSleepPauseTest`.
- Гонки разделов 3, 4 и 6: один `PENDING` на счёт, один ключ идемпотентности, один `INVOICE_PAID`, десять параллельных возвратов. Блокировки в коде видны, поведение H2 `FOR UPDATE` и перехват `DuplicateKeyException` внутри транзакции без отката всей транзакции — нет. Решают `PaymentConcurrencyIntegrationTest`, `WebhookIntegrationTest` (AC-19) и `RefundIntegrationTest` (AC-28). Тела этих тестов не читались, кроме нескольких строк.
- Сверка и вебхук одного платежа меняют статус один раз, запись «закрыта между отбором и итогом» попадает только в `checked`. Код `SettlementEffect` виден в диффе; сценарий гонки не исполнялся. Решает `ReconciliationServiceTest` / `ReconciliationIntegrationTest` — тела не читались.
- Старт Flyway: в `flyway_schema_history` версии 1 и 2, `schema.sql` отсутствует, V1 совпадает со старой схемой, модуль Flyway для H2 есть в BOM. В диффе — переименование и `spring.sql.init.mode=never`. Решает `SchemaAndSettingsIntegrationTest`; с диска прочитаны только строки 40–47, прогона нет.
- `@Scheduled` с `PT1M`/`PT1S`: примет ли Spring ISO-8601, а не миллисекунды. Аннотации прочитаны в диффе, планировщик не запускался. Решает `ScheduledReconciliationIntegrationTest` (файл прочитан, не запущен) и публикация outbox с `Awaitility` в `PaymentApiIntegrationTest`.
- `409 CONCURRENT_MODIFICATION` / `detail=transaction` на `QueryTimeoutException` и дедлок. Обработчик прочитан, исключение из БД не вызывалось. Решает `PaymentWebAdapterTest` и сценарий удержания `FOR UPDATE` в `PaymentConcurrencyIntegrationTest` — тела не читались.
- Окно подписи ровно `PT5M` при ненулевых наносекундах часов и сравнение HMAC при разной длине `v1`. Формула и `MessageDigest.isEqual` прочитаны. Решает `WebhookServiceTest` (прочитаны строки 1–280, где окно и верхний регистр есть) плюс замер времени, которого нет.
- Фоновая публикация outbox по `seq`, останов партии при сбое, `published_at` из `Clock`. Сервис прочитан в диффе, журнал и планировщик не запускались. Решают `OutboxPublishingServiceTest` и `LoggingOutboxPublisherTest` (второй попал в прочитанный дифф).
- Приёмочные сценарии прежних счетов, подписок и потребления (`billing_lifecycle.feature`) после смены `pay`/`void` и удаления `schema.sql`. Feature-файл не открывался, Cucumber не запускался.
- Счёт `total = 0.00` через шлюз (уточнение 10.12). В прочитанном коде отдельного запрета нет, теста с таким входом в просмотренных `@DisplayName` нет. Решает отдельный HTTP-тест с планом нулевой цены. Это пробел проверки, не дыра, которую я видел в коде.
- Лимит сверки 100+100 и порядок `seq`. Константа `BATCH_SIZE` и `ORDER BY seq` прочитаны, выборки на 101 строке не было. Решает тест с более чем 100 зависшими платежами.
- Длинный `chargeId` / `declineCode` (>200) — дефект в `verdict.md`. Поведения на таком ответе шлюза прогоном не подтверждал.

## 3. Объём

Точного счётчика нет. По ходу сеанса оценка такая: около 70 вызовов инструментов до этого отчёта. Из них примерно 6 чтений `L.diff`, 1 `wc -l` диффа, около 35 чтений файлов (`read_file`), около 12 поисков (`grep`), 2 `list_dir`, 1 чтение `base/build.gradle`, запись `verdict.md`, `wc -c` и повторное чтение `verdict.md`. Плюс эта запись `coverage.md`.

Прочитанный объём, грубо: `prompt.md`, `tz.md`, `anchors.md` целиком; около 4700 строк из 9094 `L.diff`; десятки коротких Java-файлов целиком и куски тестов. В строках это порядка 8–10 тысяч, не считая повторных перекрытий диффа. Сеть, сборка и тесты не запускались.

# Покрытие сеанса

Оценки и `verdict.md` не менялись. Ниже только то, что видно по вызовам этого сеанса. Внешний счётчик вызовов не вёлся: числа — оценка по истории.

## 1. Покрытие

### `D.diff`

Файл один: `D.diff`, 7859 строк (`wc -l`). Целиком не прочитан.

Прочитаны куски содержимого:

- строки 1463–1552 — хунка `InvoiceService.java` (запрет `pay`/`void` при `PENDING`, условная смена статуса);
- строки 2688–2747 — хунка `ScalarValidator.java` (`requireRefundAmount`);
- строки 3620–3739 — хвост `application.properties`, заголовок переименования `schema.sql` → `V1__baseline.sql` (`similarity index 100%`), начало `V2__payments.sql`, начало `ArchitectureAndClockTest.java`.

Отдельно, не как сплошное чтение:

- `grep '^diff --git'` — только список путей и номера строк заголовков (около 90 файлов), тела хунков нет;
- `grep` по `flyway` / `sql.init` — отдельные совпадения около строк 71, 83–84, 110, 3630–3631, 3645, 5160, 6265, 6276.

Остальные примерно 7500 строк диффа не открыты. Большую часть новых файлов смотрел уже в дереве `D/`, не через дифф.

### Файлы пакета вне диффа

Корень, целиком: `prompt.md`, `tz.md`, `anchors.md`. Каталог пакета — один `list_dir` (имена, не содержимое).

`base/`:

- `base/README.md` — не открыт целиком; `grep` по «ключ|idempotency|формат» вернул строки 30, 31, 33, 54;
- `base/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` — целиком (41 строка);
- `base/src/main/java/com/example/billing/application/ScalarValidator.java` — строки 1–80, дальше лимит чтения, хвост не видел.

`base/schema.sql` и остальные файлы `base/` не открывал. Равенство `V1` базе видел только по заголовку диффа «similarity index 100%», побайтово не сверял.

### `D/`, прочитаны целиком (ответ инструмента дошёл до конца файла)

Код платежа и возврата: `PaymentPolicy.java`, `PaymentService.java`, `PaymentTransactionService.java`, `RefundService.java`, `RefundTransactionService.java`, `Payment.java`, `Refund.java`, `Money.java`, `BillingException.java`, `InputValidator.java`, `ScalarValidator.java`, `BackoffSleeper.java`, `IdGenerator.java`, `AuditService.java`, `OutboxPayloadCodec.java`, `OutboxPublisherService.java`, `OutboxTransactionService.java`, `PaymentGateway.java`, `WebhookService.java`, `WebhookSignatureVerifier.java`, `ReconciliationService.java`.

Адаптеры и конфиг: `HttpPaymentGateway.java`, `LoggingOutboxPublisher.java`, `JdbcPaymentRepository.java`, `JdbcRefundRepository.java`, `JdbcInvoiceRepository.java`, `JdbcOutboxEventRepository.java`, `JdbcPaymentGatewayEventRepository.java`, `JdbcRepositorySupport.java`, `PaymentController.java`, `RefundController.java`, `WebhookController.java`, `ReconciliationController.java`, `PaymentViews.java`, `PaymentViewMapper.java`, `ApiExceptionHandler.java`, `ReconciliationScheduler.java`, `OutboxPublishScheduler.java`, `GatewayProperties.java`, `PaymentProperties.java`, `OutboxProperties.java`, `PaymentConfiguration.java`, `ServiceConfiguration.java`, `PersistenceConfiguration.java`, `BillingApplication.java`.

Ресурсы и документы: `V2__payments.sql`, `application.properties`, `build.gradle`, `README.md`, `docs/operations.md`, `risk-waivers.txt`.

Тест целиком: `MutableTestClock.java` (40 строк).

### `D/`, частично

- `UsageService.java` — строки 40–89;
- `ApiViews.java` — строки 1–80;
- `WebhookAndReconcileUnitTest.java` — строки 1–220;
- `PaymentServiceTest.java` — строки 100–319;
- `PaymentConcurrencyIntegrationTest.java` — строки 70–249;
- `HttpPaymentGatewayTest.java` — строки 80–167 (до конца видимого файла; 1–79 нет);
- `RefundServiceTest.java` — строки 160–231;
- `PaymentGatewayIntegrationTest.java` — строки 190–239;
- `WebhookAndReconcileIntegrationTest.java` — строки 240–319 и 500–531, плюс `grep` по `contentType` / подписи (отдельные строки около 87–239);
- `V1__baseline.sql` — не открыт; `grep` `IDENTITY` дал строки 65 и 77;
- повторно `ScalarValidator.java` строки 40–59 (файл уже был прочитан целиком).

`grep` по дереву `D/` без открытия файла: `@DisplayName` почти всех `*Test.java` (имена критериев, не тела); `Instant.now` в `src/main` — совпадений нет; `tryInsertRow` / `CONCURRENT` — отдельные строки репозиториев и `SubscriptionService`; `nextId` — список вызовов. Тела `ArchitectureAndClockTest`, `PaymentPropertiesAndTimeoutsIntegrationTest`, `PaymentSchedulingIntegrationTest`, `PaymentRollbackIntegrationTest`, `PaymentSingleAttemptIntegrationTest`, `PaymentTestFixture`, `StubGatewayServer`, доменных тестов и старых сервисов (`AccountService`, `PlanService`, `SubscriptionService`, `InvoiceCalculator` и т.д.) не читал. `settings.gradle`, `gradlew`, обёртка Gradle — нет.

## 2. Не проверено

Сборку и тесты не запускал (так задано). Код путей читал; исполнение не доказывает следующее.

- Раздел 1. Реальный HTTP: байты JSON, `Content-Type`, `Idempotency-Key`, кодирование `merchantReference`, таймаут `PT1S`/`PT2S`, что `RestClient.exchange` не бросает на `4xx`. Решил бы прогон `HttpPaymentGatewayTest` и `PaymentGatewayIntegrationTest` против заглушки.
- Раздел 2. Что Spring связывает `PT…` и что `@Scheduled(fixedDelayString=\${…})` принимает `PT1M`/`PT1S`, а не миллисекунды. Решил бы подъём контекста: `PaymentSchedulingIntegrationTest`, `PaymentPropertiesAndTimeoutsIntegrationTest`.
- Раздел 3. Гонка «один `PENDING` на счёт» и уникальность ключа на H2 (`FOR UPDATE`, `DuplicateKeyException` не портит транзакцию). Что в базе `attempts = 0`, пока идёт первый вызов. Решил бы `PaymentConcurrencyIntegrationTest` и тест с задержкой шлюза, читающий строку платежа во время вызова.
- Раздел 4. Что `@RequestBody byte[]` при `application/json` — сырое тело, а не разбор Jackson; что вектор HMAC совпадает с независимым расчётом (сам HMAC не считал); что сравнение реально постоянно по времени. Решил бы `WebhookAndReconcileIntegrationTest` (AC-14, AC-15) и отдельный расчёт HMAC.
- Раздел 5. Откат outbox вместе со статусом; порядок `seq`; `published_at` после лога. Решил бы `PaymentRollbackIntegrationTest` и чтение `outbox_events` после оплаты.
- Раздел 6. Сумма `SUCCEEDED`+`PENDING` не выше платежа при параллельных возвратах. Решил бы прогон AC-28.
- Раздел 7. Лимит 100, порядок `seq`, счётчики, когда вебхук успевает раньше сверки; один GET без повторов. Решил бы AC-20, AC-21 и гонку вебхук+reconcile (AC-19).
- Раздел 8. Гонка `pay`/`void` с созданием платежа. Решил бы AC-29. Ручной `pay` не пишет outbox — в коде видно, прогоном не подтверждено.
- Раздел 9. После старта в `flyway_schema_history` версии 1 и 2; `V1` побайтно равен `base/schema.sql`. Решил бы старт приложения или AC-32 и `diff` `V1` с `base/schema.sql`. Заголовок диффа «similarity 100%» видел, содержимое `V1` не читал.
- Раздел 10. Таймаут блокировки H2 становится `409 CONCURRENT_MODIFICATION` / `transaction` (есть обработчик, перевод исключения Spring не исполнял). Счёт `total = 0.00` через шлюз: отдельной ветки отказа в прочитанном коде нет, `InvoiceCalculator` не открывал. Оба варианта зоны `409` на старых ручках не прогонял.

Скрытые тесты (`C`) не запускались и в пакете не открывались.

## 3. Объём

Оценка по истории сеанса, не по повторному обходу диска.

Вызовов инструментов до этой записки: около 91. Из них чтение файлов — около 70, `grep` — около 12, команды оболочки — 3 (`wc` диффа и `find`, потом `wc` уже записанного `verdict.md`), запись — 1 (`verdict.md`). Плюс один `list_dir` корня пакета.

Прочитано примерно 6–7 тысяч строк ответов инструментов. Сплошные исходники `D/` — порядка 4300 строк, куски тестов — около 1200, куски `D.diff` — около 270 строк из 7859, плюс `prompt.md` / `tz.md` / `anchors.md` (около 300) и короткие куски `base/`. Дифф по объёму покрыт слабо: индекс файлов и три окна. Дерево кандидата — 153 файла по `find`; содержимое большинства тестов и старого домена не читалось.

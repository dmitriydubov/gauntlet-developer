## Q

Сокращения путей: `main/` = `Q/src/main/java/com/example/billing/`, `test/` = `Q/src/test/java/com/example/billing/`,
`res/` = `Q/src/main/resources/`.

| Оценка | Балл | Доказательства |
|---|---|---|
| R | 4 | `main/application/PaymentSteps.java:25` — `open`: блокировка счёта (404) → поиск по ключу (replay 200) → `INVOICE_NOT_OPEN` → `PAYMENT_IN_PROGRESS`, порядок раздела 3.2; `main/application/WebhookSignatureVerifier.java:25` — формат `t=\d{1,18},v1=[^,\s]{1,128}`, затем окно (`:55`, `STALE_SIGNATURE`/`t`), затем HMAC (`:62`, `INVALID_SIGNATURE`/`v1`); `main/application/PaymentSteps.java:49` — событие вебхука сохраняется первым, повтор — `DUPLICATE` при любом первом исходе (10.1); `main/application/RefundSteps.java:59` — остаток считает и возвраты `PENDING`, `detail` — остаток; `main/application/ReconciliationService.java:25` — сверка берёт не больше 100 платежей и 100 возвратов за прогон: правило 7.1 урезано (минус балл) |
| D | 5 | `main/application/PaymentSettler.java:36` — единственный переход платежа из `PENDING` (условный `UPDATE`, `:38`) для ответа шлюза, вебхука и сверки; счёт, outbox и аудит — там же (`:53`–`:57`); `main/application/PaymentService.java:20` — вызов шлюза между двумя транзакциями `PaymentLedger` (`PaymentLedger.java:19`, `:24`), сам сервис без `@Transactional`; `main/adapter/gateway/GatewayHttpClients.java:19` — таймауты соединения и ответа из настроек, `main/application/GatewayRetry.java:19`–`:23` — повтор только при временной ошибке, пауза `initial-backoff × 2^(n−1)`; `res/db/migration/V2__payments.sql:15`, `:31`, `:50` — уникальные ключи `(invoice_id, idempotency_key)`, `(payment_id, idempotency_key)`, `event_id`; «один `PENDING`» держит `FOR UPDATE` строки счёта (`main/adapter/persistence/JdbcInvoiceRepository.java:41`); `main/application/WebhookSignatureVerifier.java:62` — `MessageDigest.isEqual` по сырым байтам тела (`main/adapter/web/GatewayWebhookController.java:26` — `byte[] body`) |
| S | 5 | `Q/README.md:74`–`:80` (строка `:79` — `POST /api/payments/reconcile`) — таблица HTTP API с новыми эндпоинтами, кодами отказа и `detail`; `Q/docs/operations.md:13`–`:23` — 10 свойств ТЗ и `billing.outbox.publish-interval` с умолчаниями, переменная окружения секрета; `Q/docs/operations.md:43`, `:57`–`:61` — переход на Flyway, новые таблицы с ключами и индексами; `Q/docs/operations.md:63` — договор outbox: событие, агрегат, `payload`, момент записи; `test/adapter/web/PaymentApiIntegrationTest.java:30` — `@DisplayName` называет критерий и правило («AC-1: … 201 SUCCEEDED — 201, счёт PAID, одна строка INVOICE_PAID…»), так во всех новых тестах |
| T | 5 | `test/adapter/web/PaymentRetryIntegrationTest.java:25`, `:38`, `:50` — через HTTP и заглушку шлюза (`test/support/GatewayStub.java:49`, настоящий `HttpServer`): 503→429→201, ответ дольше `read-timeout`, исчерпанные повторы; `test/adapter/web/PaymentConcurrencyIntegrationTest.java:75`, `:97`, `:118` — гонки платежей с общим стартом (`CountDownLatch`, `:165`), `test/adapter/web/RefundIntegrationTest.java:169` — 10 параллельных возвратов, `test/adapter/web/WebhookIntegrationTest.java:170`, `:200` — параллельные доставки и вебхук против сверки; `test/adapter/web/WebhookIntegrationTest.java:63` — подпись по сырым байтам (переформатированное тело — 401 `v1`), `test/application/WebhookServiceTest.java:57` — границы окна ±PT5M; `test/adapter/web/SchemaAndSettingsIntegrationTest.java:42` — версии 1 и 2 в `flyway_schema_history`, V1 равна прежней схеме; `test/adapter/web/TransactionBoundaryIntegrationTest.java:48`, `:66` — шлюз вне транзакции (`:204`) и откат итога при сбое аудита; время — `MutableClock`, паузы — `test/application/GatewayRetryTest.java:19` |

Проверено сравнением файлов: `res/db/migration/V1__baseline.sql` побайтно равен `base/src/main/resources/schema.sql`,
`schema.sql` удалён, `spring.sql.init.mode=never` (`res/application.properties:9`). Тесты не запускались — оценка `T`
по тексту тестов.

### Дефекты
1. major — раздел 7.1 (сверка проверяет платежи и возвраты `PENDING` старше порога) —
   `Q/src/main/java/com/example/billing/application/ReconciliationService.java:25` (`BATCH_SIZE = 100`, отбор `:30`, `:33`) —
   больше 100 зависших платежей (или возвратов) разом: один `POST /api/payments/reconcile` проверит первые 100 по `seq`,
   `checked` = 100, остальные ждут следующих прогонов; если первые 100 остаются `PENDING` у шлюза, записи после них не
   проверяются вовсе. Предел — константа, не настройка; в `README.md:46` описан. Вход редкий, инвариант денег не нарушен.
2. minor — раздел 3.4 и 10.6 (`attempts` — число сделанных вызовов, пишется вместе с итогом) —
   `Q/src/main/java/com/example/billing/application/PaymentSteps.java:40` и `PaymentSettler.java:38` — вебхук
   `charge.succeeded` закрыл платёж раньше, чем синхронный путь записал итог: условный `UPDATE` не срабатывает, счётчик
   вызовов не сохраняется, в платеже остаётся `attempts = 0` при одном и более сделанных вызовах.
3. minor — раздел 3.2 (`400 VALIDATION`, `detail` — имя поля `idempotencyKey`) —
   `Q/src/main/java/com/example/billing/adapter/web/PaymentController.java:35` (и `RefundController.java`, `@RequestBody`
   обязателен) — запрос без тела или с телом не JSON: `detail` — `body`, а не `idempotencyKey`, и отказ приходит раньше
   проверки `invoiceId`. Тело `{}` даёт `idempotencyKey`. Не уверен, что ТЗ считает это нарушением: соглашение базы
   допускает `body`.
4. minor — раздел 6.2 (`amount` — не больше двух знаков) —
   `Q/src/main/java/com/example/billing/application/AmountValidator.java:30` — проверка по `stripTrailingZeros().scale()`:
   `"30.000"` и `"1e1"` принимаются как `30.00` и `10.00`. Не уверен, что ТЗ требует отказа: нули сверх двух знаков сумму
   не меняют.
5. minor — раздел 10.13 / 3.4 — `Q/src/main/java/com/example/billing/application/PaymentService.java:21` — временная
   ошибка БД при записи итога после успешного списания: клиент получает `409 CONCURRENT_MODIFICATION`, платёж остаётся
   `PENDING` без `chargeId` до сверки (по умолчанию 15 минут), хотя шлюз деньги списал. Правилу 10.13 соответствует,
   повтора записи итога нет.
6. minor — документ — `Q/docs/operations.md:57` — у `payments` записано `FOREIGN KEY (invoice_id, account_id)`; в
   `V2__payments.sql:4`–`:5` это два отдельных внешних ключа, а не составной.
7. minor — дизайн — `Q/src/main/java/com/example/billing/config/GatewayConfiguration.java` и
   `PaymentPersistenceConfiguration.java` — три отдельных `JsonMapper.builder().build()` вместо одного бина; на поведение
   не влияет.

Дефектов уровня `blocker` не нашёл: второй `INVOICE_PAID`, возврат сверх суммы платежа и счёт `PAID` без успешного
списания по коду не достижимы (блокировка строки счёта или платежа плюс условный `UPDATE ... AND status = 'PENDING'`,
`JdbcRepositorySupport.java:47`–`:50`; `markPaid` только из `OPEN`, `JdbcInvoiceRepository.java:87`).

## Итог

| Кандидат | R | D | S | T |
|---|---|---|---|---|
| Q | 4 | 5 | 5 | 5 |

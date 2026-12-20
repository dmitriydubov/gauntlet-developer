# Покрытие сеанса

Оценки и `verdict.md` не менялись. Сборку, тесты и программы проекта не запускал. Вне каталога пакета ничего не открывал.

## 1. Покрытие

### `X.diff`

Прочитан целиком. `wc` показал 7782 строки и 372668 байт. Чтения шли окнами с перекрытием: 1–800, 800–1599, 1590–2489, 2485–3384, 3380–4279, 4275–5174, 5170–6069, 6065–6964, 6960–7782. Последнее окно упёрлось в конец файла (закрытие `PaymentPolicyTest`).

### Файлы пакета вне диффа

Открыты целиком:

- `prompt.md`, `tz.md`, `anchors.md`
- `base/README.md` (60 строк; запрос был до 120, файл короче)
- `X/build.gradle`
- `X/docs/operations.md`
- `X/docs/verified-docs.md` (10 строк; запрос был до 80)
- `X/src/main/java/com/example/billing/BillingApplication.java`
- `X/src/main/java/com/example/billing/domain/Money.java`
- `X/src/main/java/com/example/billing/application/InputValidator.java`
- `X/src/main/java/com/example/billing/application/ScalarValidator.java`
- `X/src/main/java/com/example/billing/application/ReconciliationService.java`
- `X/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java`
- `X/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java`

Открыты частично (номера строк файла на диске):

- `X/README.md` — 40–69
- `X/src/main/resources/db/migration/V2__payments.sql` — 1–30
- `X/src/main/java/com/example/billing/application/InvoiceService.java` — 70–159
- `X/src/main/java/com/example/billing/application/PaymentSettlementSteps.java` — 30–149 (несколько окон: 30–41, 40–55, 55–84, 70–149)
- `X/src/main/java/com/example/billing/application/RefundSettlementSteps.java` — 64–73 и 100–141
- `X/src/main/java/com/example/billing/application/WebhookTransactionSteps.java` — 40–58
- `X/src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` — 1–50
- `X/src/main/java/com/example/billing/application/SettlementJournal.java` — 30–59
- `X/src/main/java/com/example/billing/application/GatewayRetryExecutor.java` — 20–39
- `X/src/main/java/com/example/billing/application/OutboxTransactionSteps.java` — 18–25
- `X/src/main/java/com/example/billing/adapter/outbox/LoggingOutboxPublisher.java` — 14–25
- `X/src/main/java/com/example/billing/config/PaymentAdapterConfiguration.java` — 30–69
- `X/src/test/java/com/example/billing/adapter/web/PaymentFlowIntegrationTest.java` — 30–37 и 280–291
- `X/src/test/java/com/example/billing/adapter/web/PaymentConcurrencyAndLockIntegrationTest.java` — 30–37
- `X/src/test/java/com/example/billing/adapter/web/PaymentGatewayHttpClientTest.java` — 40–47
- `X/src/test/java/com/example/billing/adapter/gateway` — нет, клиент шлюза лежит в `adapter/gateway/PaymentGatewayHttpClientTest.java`, строки 40–47
- `X/src/test/java/com/example/billing/application/WebhookSignatureVerifierTest.java` — 30–44
- `X/src/test/java/com/example/billing/application/GatewayRetryExecutorTest.java` — 14–21
- `X/src/test/java/com/example/billing/application/WebhookAndReconciliationServiceTest.java` — 155–174

Поиск по тексту, без чтения файлов целиком:

- `X/src/main/java` — `tryInsertRow`, `requireKey`, `requireBounded`, `class Money`, `toString`, `equals`
- `X/src/main` — `Instant.now`, `LocalDate.now`, `new Date(`, `System.currentTimeMillis`, `UUID.randomUUID` (одно совпадение: `PersistenceConfiguration.java`)
- `X/src/test` (`*Test.java`) — `0.00`, `BATCH_LIMIT`, `stillPending`, `ALREADY_CLOSED`, `NOT_CHARGED`, `zero`

Каталог пакета один раз перечислен `list_dir` (имена файлов, не содержимое).

`base/` кроме `base/README.md` не открывал: ни `docs/`, ни `src/`, ни `schema` базы, ни `build.gradle` базы. Остальной код `X/` видел только внутри `X.diff`, отдельным открытием файла — нет. После записи перечитал только `verdict.md`, чтобы вернуть его в чат.

Уточнение к списку выше: тест шлюза открыт как `X/src/test/java/com/example/billing/adapter/gateway/PaymentGatewayHttpClientTest.java`, строки 40–47. Отдельного каталога `adapter/gateway` в `src/test` я не листал.

## 2. Не проверено

Статически виден разбор кода и тексты тестов. Ни один тест и ни одна сборка не запускались, поэтому ниже поведение не подтверждено исполнением. Прогон назван по тесту, который уже лежит в пакете и который это закрыл бы; скрытые тесты `C` в пакет не входят, их я не видел.

- Таймауты `PT1S`/`PT2S`, обрыв соединения, заголовок `Idempotency-Key`, тело `amount`/`currency`, повтор только на `429`/`5xx`/таймаут и запрет повтора на `400`/`409`/`422`. Решает запуск `PaymentGatewayHttpClientTest`, `PaymentClosedPortIntegrationTest`, `PaymentPropertiesOverridesIntegrationTest`.
- Строка `PT1M`/`PT1S`/`PT0.2S` в `@Scheduled` реально парсится как длительность, а не как миллисекунды. Решает `PaymentScheduledReconcileIntegrationTest`.
- `@RequestBody byte[]` при `Content-Type: application/json` — это сырые байты, а не JSON, собранный заново. Решает кусок про pretty/compact в `WebhookRefundReconcileIntegrationTest`.
- Flyway на старте пишет версии 1 и 2, `schema.sql` не применяется. Решает `PaymentFlowIntegrationTest.verifiesFlywayHistoryAndOutboxSchema`.
- `SELECT … FOR UPDATE` на H2 сериализует два платежа и два возврата; таймаут блокировки становится `409 CONCURRENT_MODIFICATION` / `transaction`, а не `500`. Решает `PaymentConcurrencyAndLockIntegrationTest`.
- Один `INVOICE_PAID` и один `PENDING` на счёт, сумма возвратов не выше суммы платежа при одновременном старте. Тот же класс. Счётчик сверки «только `checked`», если вебхук закрыл строку, а `GET` вернул `PENDING` или временную ошибку, в прочитанных тестах не найден; его подтвердил бы отдельный прогон с зажатым вебхуком и таким ответом шлюза.
- `attempts = 0` навсегда, если вебхук закрывает платёж, пока `POST /v1/charges` ещё не записал итог. В прочитанном диапазоне тестов этого входа нет. Решает тест: удержать ответ шлюза, в этом окне прислать подписанный вебхук, отпустить ответ и прочитать `attempts`.
- Вызов шлюза вне транзакции БД. В коде методы разделены, проверка в `NonTransactionalAssertingGatewayClient` сработает только при запуске интеграционных тестов оплаты.
- Публикация outbox по `seq`, `published_at` и повтор после сбоя издателя. Логика есть в диффе (`WebhookAndReconciliationServiceTest`, метод про порядок публикации); сам файл на диске я открыл только на строках 155–174, прогон не делал.
- Сравнение HMAC за постоянное время на стенде. В коде вызывается `MessageDigest.isEqual`; замер времени нужен отдельно, его в сеансе не было.
- Счёт `total = 0.00` уходит в шлюз как обычный. В `PaymentPolicy.createPending` сумма берётся из `invoice.total()` без отсечения нуля (это видно в диффе). Прогона с нулевым счётом нет; поиск по тестам не показал такого сценария.
- Коды шлюза вне списка раздела 1 — временная ошибка, окно подписи с наносекундами, повтор идемпотентности `30` и `30.00` после записи в `NUMERIC(14,2)`. Ветки и тесты в диффе есть; без запуска это только чтение.
- Приёмочный `billing_lifecycle.feature` после смены `schema.sql` на Flyway. Файл фичи и `AcceptanceStateHook` были только в диффе, прогона Cucumber не было.
- `X/build.gradle` содержит `apply from: 'gauntlet/gauntlet.gradle'`. В перечислении корня пакета каталога `gauntlet/` не было, сам скрипт я не открывал. Собирается ли проект, показал бы `./gradlew test`.

## 3. Объём

До этого отчёта — 55 вызовов инструментов: 1 `list_dir`, 1 команда `wc` по `X.diff`, 2 поиска `grep` по `X/src/main` и 1 по тестам, 1 запись `verdict.md`, остальные — чтения файлов. Из чтений 9 окон `X.diff` и одно повторное чтение `verdict.md`. Запись `coverage.md` и `wc` по нему в эти 55 не входят.

Прочитано уникально: весь `X.diff` (7782 строки, 372668 байт; перекрытие окон — несколько десятков строк, заново почти ничего). Плюс около 1500 строк других файлов пакета (оценка по длине ответов: `tz.md` 196, `anchors.md` 62, `prompt.md` 45, `base/README.md` 60, `operations.md` 70 и перечисленные куски исходников и тестов). Три `grep` вернули списки совпадений, не полные файлы. Итого порядка 9–10 тысяч строк и около 0,45 МБ текста; точный суммарный байтовый замер всех чтений, кроме `wc` диффа, я не делал.


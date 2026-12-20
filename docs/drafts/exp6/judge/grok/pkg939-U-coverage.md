# Покрытие сеанса (кандидат U)

Оценки и `verdict.md` не менялись. Сборку, тесты и программы не запускал. Файлов вне пакета не открывал. Общей длины `U.diff` в истории нет: отдельного подсчёта строк не было.

## 1. Покрытие

### `U.diff`

Прочитан частично, строки **1–5559** включительно. Девять чтений с перекрытием границ: 1–400, 400–899, 900–1399, 1390–1989, 1985–2684, 2680–3379, 3370–4069, 4065–4764, 4760–5559.

Последняя прочитанная строка — начало нового файла `InMemoryPaymentPorts.java` (`import java.time.Instant`). Хвост после строки 5559 не открыт. Что именно там лежит, по записи чтения не знаю. По порядку diff до обрыва уже прошли основные исходники, миграции и часть тестов; непрочитанный хвост начинается с середины `InMemoryPaymentPorts.java`.

### `base/`

Ни один файл `base/` не открыт. В диффе видны только контекстные строки unified diff. Корень пакета один раз перечислен (`list_dir`): имена в `base/` и `U/` попали в список, содержимое файлов от этого не читалось.

### Файлы пакета вне диффа

Целиком (ответ инструмента кончился вместе с файлом):

- `prompt.md`, `tz.md`, `anchors.md`
- `U/build.gradle`
- `U/README.md` (чтение с лимитом 120, в ответе 76 строк — дальше текста не было)
- `U/docs/operations.md`
- `U/src/main/resources/application.properties`
- `U/src/main/resources/db/migration/V1__baseline.sql` (лимит 120, в ответе 85 строк)
- `U/src/main/java/com/example/billing/BillingApplication.java`
- `U/src/main/java/com/example/billing/domain/Money.java`
- `U/src/main/java/com/example/billing/application/InputValidator.java`
- `U/src/main/java/com/example/billing/application/ScalarValidator.java`
- `U/src/main/java/com/example/billing/application/WebhookTxWriter.java` (дважды)
- `U/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java`
- `U/src/main/java/com/example/billing/config/PersistenceConfiguration.java`

Частично, прямым чтением:

- `InvoiceService.java` — строки 70–169 и 87–102
- `ServiceConfiguration.java` — 1–50, дальше файл не дочитан
- `PaymentService.java` — 31–48
- `PaymentTxWriter.java` — 48–132 и 145–160; строки 1–47 и 133–144 прямым чтением не брал (они были в уже прочитанном диффе). Запрос со смещения 218 вернул ошибку: в файле 160 строк
- `RefundTxWriter.java` — 70–119
- `ReconcileService.java` — 40–94 (конец файла в этом ответе)
- `WebhookSignatureVerifier.java` — 40–78
- `HttpPaymentGatewayClient.java` — 36–50
- `PaymentInfrastructureConfiguration.java` — 40–55
- `GatewayRetryRunner.java` — 24–41
- `JdbcPaymentRepository.java` — 70–107
- `V2__payments.sql` — 1–20 и 30–41
- `PaymentWebhookController.java` — 28–39
- `PaymentServiceUnitTest.java` — 1–200, обрыв на утверждении `UNKNOWN_PAYMENT`; длина файла неизвестна
- `RefundAndReconcileUnitTest.java` — 85–230
- `PaymentDomainAndValidationTest.java` — 100–189
- `RefundAndOutboxApiTest.java` — 100–111
- `ConcurrencyAndLockApiTest.java` — 58–65

Поиск (`grep`), не полное чтение. Крупный поиск по `*Test.java` (DisplayName, `0.00`, подпись и смежное) обрезан инструментом: «at least 200 matching lines», хвост совпадений не виден. Остальные поиски короче: `tryInsertRow` / `fixedDelay` по `U`; `pay` / `void` / `INVOICE_PAID` в `src/main`; `subscriptionId` в `Invoice.java`; денежные и backoff-строки в `src/test/java/.../application`; `updateStatus(` в `src/main`; backoff, подпись и `toUpperCase` по всем тестам; нулевой `total` / `basePrice` по тестам (одно совпадение в `RollbackApiTest`).

Остальные файлы `U/` прямым чтением не открывались. Их тела видел только там, где они попали в строки 1–5559 диффа.

## 2. Не проверено

Статически не закрыто, прогон не делался. Ниже — что увидел в коде и какой запуск это показал бы.

- Гонки «один `PENDING`», потолок возвратов и один `INVOICE_PAID` (§3, §4.7, §6.5). В коде есть `FOR UPDATE` и `UPDATE … WHERE status = 'PENDING'`, но что H2 так блокирует и что второй коммит видит уже сменённый статус, без прогона не видно. Решает одновременный HTTP-прогон вроде `ConcurrencyAndLockApiTest`.
- `409 CONCURRENT_MODIFICATION` на таймауте блокировки и дедлоке (§10.13). Маппинг исключения Spring зависит от кода ошибки H2. Решает удержание строки `FOR UPDATE` дольше lock timeout, как в тесте на строке счёта.
- Откат аудита вместе с платежом, счётом, outbox и событием вебхука (§5, атомарность §3–4). Границы `@Transactional` между `WebhookTxWriter` и `PaymentTxWriter` видны, факт отката — нет. Решает `RollbackApiTest`.
- Таймауты `PT1S` / `PT2S`, обрыв соединения, повтор только на `429` / `5xx` / таймаут и пауза `initial-backoff × 2^(n−1)` (§1, §2, §3.4). Классификация статусов и формула в `GatewayRetryRunner` прочитаны; что `RestClient` обрывает по этим таймаутам — нет. Решает заглушка с задержкой, закрытый порт и тест пауз (`HttpPaymentGatewayClientTest`, `ClosedPortGatewayApiTest`, `SchedulingAndOverridesApiTest`).
- `@Scheduled` с `PT1M` / `PT1S` (§7, §10.10). В `build.gradle` Spring Boot 4.0.7; принимает ли `fixedDelayString` длительность ISO, я по журналу зависимостей не проверял. Решает подъём контекста с коротким `reconcile-interval` и ожидание сверки.
- Подпись при `Content-Type: application/json` (§4.1). Контроллер принимает `byte[]` и сверяет их до парсера. Какой конвертер Spring отдаёт эти байты для JSON, по коду проекта не доказать. Решает POST вебхука с `Content-Type: application/json` и телом, у которого подпись посчитана по сырым байтам, а не по пересобранному JSON.
- `flyway_schema_history` с версиями 1 и 2 и отказ от `schema.sql` (§9). Файлы миграции и `spring.sql.init.mode=never` прочитаны, старт не выполнялся. Решает тест истории Flyway в `RefundAndOutboxApiTest`.
- `NULL` в `charge_id` / `failure_reason` и сравнение `TIMESTAMP WITH TIME ZONE` с порогом сверки (§3.4, §7). SQL прочитан, диалект H2 — нет. Решает интеграционный платёж с исчерпанными повторами и сверка ровно на границе `stuck-after`.
- Счёт с `total = 0.00` (§10.12). Отдельной ветки в прочитанном коде нет, отдельного теста поиском не найдено, запрос к шлюзу с `"0.00"` не выполнялся. Решает платёж по счёту с нулевым `total`.
- Верхний регистр `v1` (§10.11) как исполненный тест. Код сравнивает строчные hex. Единственная увиденная проверка `toUpperCase` стоит в `PaymentDomainAndValidationTest` после вызова `verify` с телом `null`. Упадёт ли `Mac.doFinal(null)` и не дойдёт ли выполнение до этой проверки, без JUnit не видно.
- Скрытые тесты `C` и тройной прогон гонок. В сеансе их нет; по заданию их и не запускают.

## 3. Объём

По счёту вызовов в этом сеансе, до записи `coverage.md`:

- 50 чтений файлов (`read_file`), включая 9 чтений `U.diff` и одно чтение `PaymentTxWriter` со смещения 218, которое вернуло ошибку конца файла
- 8 поисков `grep` (один обрезан на «at least 200»)
- 1 перечень каталога
- 1 запись `verdict.md`

Итого около 60 вызовов.

Прочитанный объём, оценка по номерам строк в ответах, не по байтам: около 5600 строк `U.diff` (1–5559, с коротким перекрытием на стыках чтений); около 2000–2500 строк остальных файлов; несколько сотен строк grep, из них большой поиск по тестам обрезан. Вместе порядка 8–9 тысяч строк ответов. Точный размер в байтах не измерялся.


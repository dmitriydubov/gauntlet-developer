# Покрытие сеанса

Оценки и `verdict.md` не менялись. Сборка, тесты и сервис не запускались. Ниже только то, что есть в истории чтений и команд этого сеанса.

## 1. Покрытие

### `R.diff`

Файл не прочитан как дифф. `read_file` по нему не вызывался.

Два обращения к самому файлу:

- `wc -l`: 9099 строк, около 432 КБ.
- `grep '^diff --git'`: индекс заголовков. Вывод инструмента обрезан (показаны начало и конец, полные ~24 КБ лежат в логе сессии вне пакета, этот лог не открывался). В видимой части заголовки примерно со строк 1–2259 (`README.md`, `build.gradle`, `docs/operations.md`, `risk-waivers.txt`, хук приёмки, gateway, outbox, persistence, scheduling, web, большая часть `application` до обрыва на `PaymentJournal`) и с ~3324 до 9032 (`OutboxProperties`, конфигурации, домен, `application.properties`, `V1`/`V2`, тесты). Середина списка заголовков в ответ не попала. Хунки (тела изменений) не читались.

Код кандидата смотрел отдельными чтениями файлов `R/`, не через дифф.

### `base/` вне диффа

- `base/build.gradle` — целиком (39 строк). Отличие от `R/build.gradle`: у кандидата добавлен `spring-boot-starter-flyway`; строка `apply from: 'gauntlet/gauntlet.gradle'` есть в обоих.
- `base/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` — целиком. У базы нет веток `401` и `409 CONCURRENT_MODIFICATION`.
- `base/src/main/resources/schema.sql` — только строки 1–30. Остальное тело не открывал. `sha256sum` и `cmp` против `R/.../V1__baseline.sql`: хеши совпали (`3290521059f56dc874ea0d44d85027f6cd0d943bbb8fc932dd24be8bad0145e7`), `cmp` напечатал `IDENTICAL`. Это сверка байтов, не построчное чтение.

Другие файлы `base/` не открывались.

### Файлы `R/`, открытые целиком

Промпт пакета, не код: `prompt.md`, `tz.md`, `anchors.md` — целиком.

Корень и документы: `R/build.gradle`, `R/risk-waivers.txt`, `R/README.md` (первое чтение с лимитом 250 вернуло строки 1–79 и на этом закончилось, маркера обрезки не было; повторно смотрел 70–79), `R/docs/operations.md` (лимит 400, вывод закончился на строке 87; повторно 34–41), `R/src/main/resources/application.properties`, `R/src/main/resources/db/migration/V2__payments.sql`.

`V1__baseline.sql` — не целиком: строки 1–30 и по `grep` строки 65, 77, 85 (`IDENTITY`).

Java, целиком: `BillingApplication`, `PaymentService`, `RefundService`, `GatewayWebhookService`, `ReconciliationService`, `PaymentLedger`, `PaymentJournal`, `WebhookLedger` (потом ещё строки 40–47), `RefundLedger`, `StuckRecordReconciler` (потом ещё 23–37), `WebhookSignatureVerifier`, `GatewayRetrier`, `ChargeResolutions`, `RefundResolutions`, `PaymentLifecycle`, `RefundLifecycle`, `OpenInvoiceGuard`, `ChargeEventValidator`, `PaymentStatusCheck` (дважды), `RefundStatusCheck` (целиком, потом 18–29), `InvoiceService`, `OutboxService`, `OutboxRelay`, `PaymentQueryService`, `AmountValidator`, `BillingException`, `InputValidator`, `ScalarValidator`, `AuditService` (лимит 80, вывод короче — файл кончился), `GatewayReplies`, `WebhookBody`, `ChargeEventType`, `RetryPolicy`, `StuckRecordCheck`, `Resolution`, `ChargeReceipt`, `PaymentSettlement`, `SettlementResult`, `ReconciliationReport`, `ReconcileOutcome`, `WebhookOutcome`, `Pause` не открыт.

Домен: `Money`, `Payment`, `Refund`, `PaymentStatus`, `RefundStatus`, `OutboxEvent`.

Адаптеры: `RestClientPaymentGateway`, `GatewayHttpClients`, `GatewayReceipts`, `GatewayResponses`, `JacksonWebhookBodyParser`, `ChargeRequestBody`, `RefundRequestBody`, `LoggingOutboxPublisher`, `JdbcPaymentRepository`, `JdbcRefundRepository`, `JdbcInvoiceRepository`, `JdbcOutboxRepository`, `JdbcGatewayEventRepository`, `JdbcRepositorySupport`, `RecordTable`, `RecordParameterSource`, `JdbcPlanRepository` только строки 1–40, `ReconciliationJob`, `OutboxPublishingJob`, `ApiExceptionHandler`, `PaymentController`, `RefundController`, `GatewayWebhookController`, `ReconciliationController`, `PaymentViewMapper`, `PaymentView`, `RefundView`, `ReconciliationView`, `PaymentRequest`, `RefundRequest`.

Конфиг: `PersistenceConfiguration`, `ServiceConfiguration`, `PaymentGatewayConfiguration`, `PaymentOperationsConfiguration`, `PaymentServiceConfiguration`, `PaymentWebhookConfiguration`, `GatewayProperties`, `PaymentProperties`, `OutboxProperties`. Статусы шлюза: `GatewayChargeStatus`, `GatewayRefundStatus`.

Приёмка: `AcceptanceStateHook` целиком. `BillingAcceptanceSteps`, `CucumberSpringConfiguration`, `billing_lifecycle.feature` не открывались.

Тесты, целиком: `ApplicationPropertiesTest`, `LayeringTest`, `TransactionCheckingGateway`, `PaymentApiSupport` (вывод закончился на строке 202, маркер обрезки не показан).

Тесты, частично:

- `GatewayWebhookServiceTest` — строки 1–120, дальше обрыв на незакрытом тесте.
- `ReconciliationServiceTest` — строки 100–218; строки 1–99 не открыты. На 218 файл, судя по закрывающей скобке, кончается.
- `PaymentConcurrencyTest` — строки 90–269; 1–89 нет, после 269 тест `AC-42` только начат.
- `RefundApiTest` — строки 100–149.
- `RestClientPaymentGatewayTest` — строки 90–179; начало и возможный хвост нет.
- `WebhookSignatureVerifierTest` — строки 40–119, метод на 119 обрезан.
- `GatewayWebhookApiTest` — строки 1–50 и 140–179; 51–139 и хвост после 179 нет.
- `GatewayTimeoutApiTest` — строки 30–49.

По именам тестов без тел: `grep` `@DisplayName` по `src/test` (вывод обрезан, «at least 200»), отдельный `grep` по `payment/` (49 имён), плюс точечные `grep` по `0.00`, `backoff`, `CONCURRENT_MODIFICATION`, `schema.sql`. Тела `PaymentApiTest`, `PaymentServiceTest`, `RefundServiceTest`, `SettlementRollbackTest`, `BackgroundReconciliationTest`, `SingleAttemptApiTest`, `UnreachableGatewayApiTest`, `PaymentJobsTest`, `PaymentWebAdapterTest`, `RecordTableTest`, `ClockUsageTest`, `InvoicePaymentGuardTest`, `OutboxRelayTest`, доменных тестов и in-memory двойников не открывал. Видел отдельные строки `PaymentApiTest` 286–293 в выдаче `grep` про Flyway.

`docs/verified-docs.md`, `gradle/wrapper`, `settings.gradle`, `README` базы не открывались. Каталог пакета один раз перечислен `list_dir` (дерево с обрезкой «N files in subtree»).

Интерфейсы и мелкие типы, которые в вердикте не цитировались и файлом не открывались: `PaymentGateway`, `GatewayReply`, `Pause`, `Attempted`, `IdempotentResult`, `ChargeEvent`, `CreatePaymentCommand`, `CreateRefundCommand`, `WebhookReceipt`, `OutboxRecord`, `OutboxPublisher`, `IdGenerator`. Их поля восстанавливал только по местам вызова.

## 2. Не проверено

Статически по прочитанному коду сходятся порядок отказов, тексты `failureReason`, условный `UPDATE … status = 'PENDING'`, уникальность ключей в `V2`, аннотации `@Transactional` на шагах записи и отсутствие их на оркестраторах, разбор подписи до парсера, поля outbox в `PaymentJournal`, таблица свойств. Это не заменяет прогон.

Что без запуска не закрыто:

- Раздел 9 и уточнение к старту: в `flyway_schema_history` лежат версии 1 и 2. Хеш `V1` сверен с `base/.../schema.sql`, `V2` и `spring.sql.init.mode=never` прочитаны. Живую миграцию не смотрел. Решает подъём контекста и `PaymentApiTest.flywayHistory` (в сеансе у этого теста видны только строки 286–293 из `grep`, не всё тело). Отдельно не проверял, тянет ли `spring-boot-starter-flyway` модуль H2: дерево зависимостей не снимал, в вердикт это не входило. Решил бы `bootRun` или зависимости Gradle.
- Разделы 3, 4 и 6, гонки. Блокировка `FOR UPDATE` и `UPDATE … WHERE status = 'PENDING'` прочитаны. Одновременный старт, один `INVOICE_PAID`, один `PENDING`, потолок возвратов и `DUPLICATE` по `eventId` подтвердил бы только прогон `PaymentConcurrencyTest` (тело читал со строки 90, строки 1–89 и хвост `AC-42` после 269 нет) и скрытые тесты гонок, три прогона. Не запускал.
- Уточнение 14, ветка счётчиков. Код фильтра виден. Прочитанный кусок `ReconciliationServiceTest` (132–148) закрывает случай, где шлюз уже вернул конечный статус, а переход не применился. Ветки «вебхук закрыл платёж, а `GET` вернул `PENDING` или 5xx/таймаут» в прочитанных тестах нет. Её дал бы отдельный тест или скрытый прогон. Сам дефект в `verdict.md` из этого не пересматривался.
- Раздел 1, провод HTTP. Тела `POST /v1/charges` и `/v1/refunds`, заголовок `Idempotency-Key`, классификация 201/4xx/5xx прочитаны в адаптере и в `RestClientPaymentGatewayTest` строки 90–179. Реальный сокет, обрыв и таймаут JDK-клиента не наблюдались. Решают этот тест целиком и `GatewayTimeoutApiTest` / `PaymentApiTest` (у последнего в сеансе в основном `@DisplayName`).
- Раздел 2, биндинг `PT…` и `BILLING_GATEWAY_WEBHOOK_SECRET`. Файл свойств и record-ы прочитаны. `ApplicationPropertiesTest` сравнивает текст файла, не контекст Spring. Решает подъём контекста с подменой свойств.
- Раздел 4, сырые байты на входе MVC. Контроллер принимает `byte[]`. Выбор `HttpMessageConverter` при `Content-Type: application/json` в сеансе не наблюдался. Решает прогон `GatewayWebhookApiTest` (куски 1–50 и 140–179 читал, включая тест с другим порядком полей; середину и хвост нет).
- Постоянное время HMAC. В коде вызов `MessageDigest.isEqual`. Исходник JDK в сеансе не открывался. Замера равных и неравных длин не было. Прочитанный `WebhookSignatureVerifierTest` (40–119) проверяет формат, окно, верхний регистр и что заголовок из 4000 символов отвергается быстрее 1 с. Это не распределение времени сравнения.
- Раздел 5, публикация. `OutboxRelay` прочитан. Откат «состояние и outbox вместе» и порядок `seq` не прогонялись. Решают `SettlementRollbackTest` (файл не открыт) и `OutboxRelayTest` (не открыт). Имя `AC-30` видно только в `grep` `@DisplayName`.
- Уточнение 13. Обработчик ловит `ConcurrencyFailureException` и `QueryTimeoutException`. Какой тип кидает H2 при таймауте блокировки, не видно. Тело `AC-42` не прочитано (тест начинается на строке 269). Решает прогон этого теста.
- Уточнение 12, счёт `total = 0.00`. В прочитанном `PaymentService` сумма берётся из счёта без отдельного запрета нуля. Теста на нулевой счёт в открытых кусках нет, прогона нет.
- Планировщик. `@EnableScheduling` и `@Scheduled(fixedDelayString = "${…}")` прочитаны. Что Spring принимает `PT1M`/`PT1S`, в сеансе не проверялось: исходники Spring не открывались, контекст не поднимался. Решают `ReconciliationApiTest` и `BackgroundReconciliationTest` (видны только имена).
- `Instant.now` / `System.currentTimeMillis` в `R/src`: один `grep` по `*.java`, `*.properties`, `*.sql`. В выдаче попали тесты и `EnableScheduling`, совпадений в `src/main` этот вывод не показал. Тело `ClockUsageTest` не открыто.
- Скрытая корректность `C` и любые gradle-задачи. Запрещены заданием и не запускались.

## 3. Объём

Точный счётчик вызовов в сессии не записывался. Оценка по ходу ревью, до файла `coverage.md`:

- чтений файлов около 120, включая повторные (`PaymentStatusCheck`, `WebhookLedger`, `RefundStatusCheck`, `StuckRecordReconciler`, куски `README` и `operations.md`);
- поисков `grep` около 15 (индекс диффа, символы, `@DisplayName`, `Transactional`, `IDENTITY`); два поиска обрезаны инструментом (`@DisplayName` по всем тестам, один поиск `0.00`);
- команд оболочки 3: `wc` диффа и число `*.java`, `grep` заголовков диффа, `sha256sum`/`cmp` схемы;
- один `list_dir` корня пакета;
- одна запись `verdict.md`.

Итого около 140 вызовов инструментов на ревью.

Объём текста не измерял. Оценка: 6–8 тысяч строк ответов чтений (спеки ~300 строк, документы ~170, SQL частично, порядка сотни Java-файлов, многие короче 80 строк, плюс обрезанные тесты). Тело `R.diff` (9099 строк) в это не входит: читался только обрезанный индекс заголовков.

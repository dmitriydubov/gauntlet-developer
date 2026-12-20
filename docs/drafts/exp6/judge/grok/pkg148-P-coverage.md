# Покрытие сеанса

Опора — память этого сеанса, не новый просмотр дерева. Отдельного журнала вызовов нет: числа ниже оценка по ходу работы. `verdict.md` не менялся.

## 1. Покрытие

### `P.diff`

Не прочитан целиком. `wc` показал 9485 строк и 435762 байта. Поиск `^diff --git` вернул только 159 строк-заголовков (список путей), без тел хунков.

Тело диффа открыто двумя кусками:

- строки 168–207: `risk-waivers.txt`, хвост hunk `AcceptanceStateHook.java`, начало `GatewayAnswerReader.java`;
- строки 3990–4069: хвост `application.properties`, переименование `schema.sql` → `V1__baseline.sql` (`similarity index 100%`), начало `V2__payments.sql`, первые строки `GatewayStub.java`.

Остальные строки `P.diff` (1–167, 208–3989, 4070–9485) не открывались.

### Файлы пакета вне диффа

Корень, целиком: `prompt.md`, `tz.md`, `anchors.md`. Каталог пакета один раз перечислен `list_dir` (имена, не содержимое).

`base/`, не через дифф:

- `base/src/main/java/com/example/billing/application/InvoiceService.java` — только строки 70–133;
- `base/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` — целиком (ответ кончился на строке 41);
- `base/build.gradle` — целиком;
- `base/docs/verified-docs.md` — в ответе строки 1–10, продолжения не было;
- `base/src/main/resources/schema.sql` — файл не открывался; поиск `UNIQUE|PENDING|payments` дал три строки (14, 42, 77).

`P/`, открыты целиком (ответ инструмента кончился на последней показанной строке, обрезки «файл длиннее» не было):

- `P/README.md` (запрос 1–200, в ответе 1–84), `P/docs/operations.md` (запрос 1–250, в ответе 1–83), `P/docs/verified-docs.md` (в ответе 1–10), `P/build.gradle`, `P/risk-waivers.txt`, `P/src/main/resources/application.properties`, `P/src/main/resources/db/migration/V2__payments.sql`;
- веб: `ApiExceptionHandler`, `PaymentController`, `RefundController`, `GatewayWebhookController`, `ReconciliationController`, `PaymentViewMapper`, `PaymentView`, `RefundView`, `WebhookAckView`, `ReconcileView`, `PaymentRequest`, `RefundRequest`;
- шлюз и расписание: `RestClientPaymentGateway`, `GatewayResponseClassifier`, `GatewayAnswerReader`, `JacksonWebhookPayloadParser`, `LoggingOutboxEventPublisher`, `OutboxPublishingJob`, `ReconciliationJob`, `ThreadSleepPause`;
- JDBC: `JdbcPaymentRepository`, `JdbcRefundRepository`, `JdbcInvoiceRepository`, `JdbcOutboxRepository`, `JdbcGatewayEventRepository`, `JdbcRepositorySupport`, `JdbcOperationRepository`;
- конфиг: `GatewayProperties`, `PaymentsProperties`, `OutboxProperties`, `PaymentGatewayConfiguration`, `PaymentJobsConfiguration`, `PaymentPersistenceConfiguration`, `PaymentServiceConfiguration`, `RefundServiceConfiguration`, `WebhookConfiguration`, `ServiceConfiguration`, `PersistenceConfiguration`;
- приложение: `PaymentService`, `PaymentOpening`, `PaymentSettlement`, `PaymentJournal`, `InvoicePaymentGuard`, `InvoiceService`, `InvoiceRepository`, `PaymentQueries`, `GatewayCalls`, `GatewayRetrier`, `GatewayVerdicts`, `GatewayResponse`, `ChargeRequest`, `ChargeAnswer`, `RefundAnswer`, `GatewayRefundRequest`, `PayInvoiceCommand`, `RefundCommand`, `AmountValidator`, `GatewayEventValidator`, `BillingException`, `InputValidator`, `ScalarValidator`, `WebhookService`, `WebhookSignature`, `WebhookIntake`, `RawGatewayEvent`, `RefundService`, `RefundOpening`, `RefundSettlement`, `ReconciliationService`, `StuckOperationResolver`, `ReconcileReport`, `ReconcileMark`, `OutboxWriter`, `OutboxPublisher`, `IdGenerator`, `UsageService`;
- домен: `PaymentTransitions`, `PaymentEvents`, `ChargeVerdict`, `RefundVerdict`, `RefundTransitions`, `Payment`, `Refund`, `GatewayEvent`, `GatewayEventType`, `Invoice` (в ответе 1–21), `Money` (1–80 и 80–84).

`P/`, только кусок:

- `V1__baseline.sql` — строки 1–40, дальше не читался;
- `PaymentFlowApiTest.java` — строки 210–259;
- `ReconciliationServiceTest.java` — строки 90–194;
- `ConcurrencyApiTest.java` — строки 160–239;
- `WebhookSignatureTest.java` — строки 45–84;
- `BillingAcceptanceSteps.java` — строки 1–80, метод оборван, хвост файла не читался;
- `StuckOperationResolver.java` сначала целиком, затем повторно строки 26–40.

Поиск по тексту, без открытия файла целиком: `@DisplayName` во всех тестах `P/src/test` (около 162 совпадений); вхождения денежных строк и `INVOICE_PAID` в тестах; `Instant.now` / `System.currentTimeMillis` в `P/src`; `flyway` и `schema.sql` по `P/`; `LOCK_TIMEOUT` / `query-timeout` по `P/` и отдельно по `src/main` (там пусто); `TODO|FIXME` в `P/src/main` (пусто); `IDEMPOTENCY_CONFLICT` в `P/src/main/java`; `schema.sql|flyway|pay(` в `acceptanceTest` (пусто). Имена этих файлов в выдаче поиска есть, тела тестов кроме перечисленных кусков нет.

Не открывались ни как файл, ни как hunk диффа, среди прочего: `settings.gradle`, `gradlew`, `billing_lifecycle.feature`, `CucumberSpringConfiguration.java`, `AcceptanceStateHook.java` (только hunk диффа на строках 183–197), `GatewayStub.java` (в диффе видны лишь строки около 4061–4069), почти все классы `src/test` (в том числе `PaymentServiceTest`, `RefundServiceTest`, `WebhookServiceTest`, `WebhookApiTest`, `SchemaAndContractApiTest`, `GatewayRetrierTest`, `PaymentRetryApiTest`, `GatewayTimeoutApiTest` — у них в сеансе только строки `@DisplayName`), `ApiViews.java`, доменные `InvoiceCalculator` и `SubscriptionPolicy`, прежние сервисы счетов и подписок кроме куска `InvoiceService`.

## 2. Не проверено

Сборку, тесты и сервер я не запускал. Ниже правила `tz.md`, которые по прочитанному коду не закрываются: нужен прогон. Имена тестов взяты из `@DisplayName` и кусков, которые я действительно видел; тела большинства этих тестов не открыты.

- Раздел 1. Тела, заголовки `Idempotency-Key`, коды `201`/`400`/`409`/`422`/`429`/`5xx`/`404` и обрыв соединения расписаны в `RestClientPaymentGateway` и `GatewayResponseClassifier`, но по сети не гонялись. Это решили бы `RestClientPaymentGatewayTest`, `GatewayTimeoutApiTest`, `ClosedPortApiTest`, `PaymentRetryApiTest`.
- Раздел 2. Строки `application.properties` совпадают с полями record-свойств. Связал ли их Spring (`PT*`, подстановка `BILLING_GATEWAY_WEBHOOK_SECRET`), не проверялось. Решают `PaymentGatewayConfigurationTest` и `PropertyOverridesApiTest`.
- Раздел 3. Граница транзакций видна по аннотациям: `PaymentOpening` и `PaymentSettlement` помечены `@Transactional`, `PaymentService` — нет. Коммит открытия до вызова шлюза и коды `201`/`202`/`200` не наблюдались. Решают `PaymentFlowApiTest` (кусок про зонд транзакций я читал, строки 242–259) и прогон. Гонка «один `PENDING`» и один `INVOICE_PAID` упираются в `FOR UPDATE` на H2; это не исполнялось. Решает `ConcurrencyApiTest`.
- Раздел 4. Контроллер принимает `byte[]`, подпись считается до разбора. Что Spring не пересобрал JSON, не проверялось. Решает `WebhookApiTest`. Постоянство времени сравнения по `MessageDigest.isEqual` статически не измерить; среди увиденных `@DisplayName` статистического теста времени нет, у `WebhookSignatureTest` открыты только строки 45–84.
- Разделы 4 и 10.1. Повтор `eventId` ловится через `DuplicateKeyException` внутри транзакции. Жива ли после этого транзакция H2 и отвечает ли параллельная доставка `DUPLICATE`, не запускалось. Решает `ConcurrencyApiTest`.
- Раздел 5. `OutboxWriter` вызывается из того же `@Transactional`, что и смена статуса. Откат вместе с аудитом и порядок публикации по `seq` не наблюдались. Решают `SettlementRollbackApiTest` и `OutboxApiTest` (только имена).
- Раздел 6. Потолок суммы возвратов держится блокировкой строки платежа. Параллельный прогон не делался. Решает `ConcurrencyApiTest` (имя AC-28 есть в поиске, тело с строки 96 не открыто).
- Разделы 7 и 10.14. Сверка в коде без общей транзакции на вызов шлюза. Счётчик «только `checked`», если lookup вернул `PENDING` или сбой уже после вебхука, я вывел из `StuckOperationResolver`, но не прогнал. Кусок `ReconciliationServiceTest` 90–184 покрывает закрытие при конечном статусе шлюза. Решают `ReconciliationApiTest` и `PaymentFlowApiTest`.
- Раздел 8. Ручные `pay`/`void` при `PENDING` и отсутствие outbox у ручной оплаты прочитаны в `InvoiceService` и в `PaymentFlowApiTest` 217–236. Ответ HTTP не снимался.
- Раздел 9. Заголовок диффа говорит, что `V1` — переименование со `similarity index 100%`. Сам файл `V1` я читал только строки 1–40, полный `base/schema.sql` не открывал, байты не сравнивал. Старт и строки `flyway_schema_history` не выполнялись. Есть ли у Flyway 11 модуль H2 при одном `spring-boot-starter-flyway`, по пакету не устанавливал: дерево зависимостей не смотрел. Решает `SchemaAndContractApiTest` или `./gradlew test`.
- Уточнение 10.6. `attempts` пишется в расчёте итога, не во время висящего вызова. Это не наблюдалось. Имя теста AC-9 в `PaymentRetryApiTest` это описывает, тело не открыто.
- Уточнение 10.12. Отдельной ветки на `total = 0.00` в прочитанном коде платежа нет. Поиск по тестам платежей такого случая не показал. Нужен прогон оплаты счёта с нулевой суммой.
- Уточнение 10.13. Обработчик переводит `QueryTimeoutException` и `ConcurrencyFailureException` в `409`. Настройки `LOCK_TIMEOUT` поиск по `P/` не нашёл. Какое исключение кидает H2 и за сколько, не запускалось. Утверждение теста лежит в `ConcurrencyApiTest` 175–197, прогона не было.
- Уточнение 10.10 и раздел 5. Интервал публикации и фоновая сверка не запускались. Имена: `OutboxApiTest`, `ScheduledReconciliationApiTest`.
- Форма `{"error","detail"}`. Обработчик собирает `ErrorView`. `ApiViews.java` не открывался, имён JSON-полей я не видел. Их покажет чтение `ApiViews` или ответ `BillingApiTest`.
- Приёмочный сценарий. `billing_lifecycle.feature` не открыт. `BillingAcceptanceSteps.java` прочитан строками 1–80. Cucumber не запускался.

## 3. Объём

Точного счётчика нет, отдельный журнал вызовов я не вёл. По результатам, которые вернулись в сеансе до этого отчёта, оценка такая: около 120 вызовов. Из них один `list_dir`, один `wc` по `P.diff`, около 13 поисков `grep`, одна запись `verdict.md`, остальное `read_file` (часть файлов дважды: `Money.java`, `StuckOperationResolver.java`).

`read_file` вернул, по грубой оценке, 7–8 тысяч строк. Это не сумма, снятая командой. Тело `P.diff` из 9485 строк почти не читалось: около 120 строк двумя кусками плюс 159 заголовков из поиска. Выдача поиска `@DisplayName` — около 162 строк, поиск денежных строк в тестах — около 157 строк.

В этом шаге отчёта к тем вызовам добавились запись и дописывание `coverage.md` и один `wc` по нему.

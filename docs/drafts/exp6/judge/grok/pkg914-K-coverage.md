# Покрытие сеанса

Оценки и `verdict.md` не менялись. Сборка, тесты и код проекта не запускались. Вне каталога пакета ничего не открывалось. Ниже только то, что есть в истории вызовов этого сеанса. Точного журнала вызовов нет: числа в разделе 3 — оценка по ходам.

## 1. `K.diff`

Файл не прочитан целиком. `wc` показал 9037 строк и 426291 байт. Содержимое:

- `grep` по `^diff --git` — все строки заголовков (119 файлов) с номерами строк диффа, без хунков.
- `read_file` со смещения 3810, лимит 30 — строки 3810–3839: хвост ханка `application.properties`, заголовок переименования `schema.sql` → `V1__baseline.sql` (`similarity index 100%`), начало ханка `V2__payments.sql` (примерно до колонки `charge_id`).

Остальные строки `K.diff` (1–3809 и 3840–9037) не открывались. Тела изменений смотрел в файлах `K/`, не в диффе.

## Файлы `K/` вне диффа

Прочитаны целиком (ответ инструмента дошёл до конца файла, без обрезки):

- `README.md` (вызов с лимитом 200; в ответе строки 1–86, продолжения не было), `build.gradle`, `docs/operations.md` (до строки 117), `risk-waivers.txt`, `src/main/resources/application.properties`, `src/main/resources/db/migration/V2__payments.sql`.
- `adapter/gateway/JacksonGatewayEventParser.java`, `RestClientPaymentGateway.java`.
- `adapter/outbox/LoggingEventPublisher.java`, `OutboxPublishJob.java`.
- `adapter/persistence/JdbcGatewayEventRepository.java`, `JdbcInvoiceRepository.java`, `JdbcOutboxRepository.java`, `JdbcPaymentRepository.java`, `JdbcRefundRepository.java`, `JdbcRepositorySupport.java`.
- `adapter/scheduling/PaymentReconciliationJob.java`.
- `adapter/web/ApiExceptionHandler.java`, `PaymentApiViews.java`, `PaymentController.java`, `PaymentViewMapper.java`, `PaymentWebhookController.java`, `ReconciliationController.java`, `RefundController.java`.
- `application/BillingException.java`, `ChargeOutcome.java`, `GatewayOutcomes.java`, `GatewayResult.java`, `GatewayRetrier.java`, `IdGenerator.java`, `InputValidator.java`, `InvoiceService.java`, `JsonPayload.java`, `OutboxRelay.java`, `OutboxService.java`, `PaymentPolicy.java` (это `domain/`), `PaymentRecorder.java`, `PaymentService.java`, `ReconciliationService.java`, `RefundOutcome.java`, `RefundRecorder.java`, `RefundService.java`, `ScalarValidator.java`, `Sleeper.java`, `WebhookService.java`, `WebhookSettings.java`, `WebhookSignatureVerifier.java`.
- `config/GatewayProperties.java`, `OutboxProperties.java`, `PaymentConfiguration.java`, `PaymentProperties.java`, `PersistenceConfiguration.java`, `ServiceConfiguration.java`.
- `domain/GatewayEventType.java`, `Money.java`, `OutboxEvent.java`, `Payment.java`, `PaymentPolicy.java`.

`V1__baseline.sql` двумя вызовами: строки 1–30 и 30–86 (второй вызов: смещение 30, лимит 80; ответ кончился на строке 86). Хвост после 86, если он есть, не видел.

Частично:

- `src/test/.../WebhookServiceTest.java` — строки 1–160 (метод `appliesChargeOutcomeEvents` обрезан).
- `src/test/.../ArchitectureTest.java` — строки 1–80 (метод `count` обрезан).
- `src/test/.../ReconcileSchedulerIntegrationTest.java` — строки 1–50 (тест обрезан на `clock.set`).
- `src/test/.../PaymentPlatformIntegrationTest.java` — строки 270–309.
- `src/test/.../PaymentApiIntegrationTest.java` — строки 90–169.
- `PaymentTestFixture.java` — только `grep`: строки 17, 21, 22, 89.

Только `grep`, без чтения файла целиком: выдача `@DisplayName` по `src/test` обрезана («at least 200»); последний увиденный фрагмент — `PaymentServiceTest.java` около строки 224. Отдельные попадания: `README.md` (поиск по ключам), `WebhookServiceTest` (STALE), тесты на `0.00` и `concurrent`, `fixedDelayString` / интервалы, `CREATE UNIQUE` в `V2`. Полные тела этих тестов не читались.

Из списка диффа не открывал (ни хунк, ни файл), среди прочих: `GatewayClientSettings.java`; команды и порты `ChargeReply`, `ChargeRequest`, `CreatePaymentCommand`, `CreateRefundCommand`, `EventPublisher`, `GatewayEventParser`, `GatewayEventRepository`, `GatewayLookup`, `PaymentGateway`, `PaymentRepository`, `PaymentTransition`, `PaymentWriteResult`, `RawGatewayEvent`, `ReconciliationResult`, `ReconciliationSettings`, `RefundReply`, `RefundRepository`, `RefundRequest`, `RefundTransition`, `RefundWriteResult`, `RetrySettings`, `WebhookOutcome`, `WebhookResult`, `InvoiceRepository`, `OutboxRepository`, `OutboxPublishResult`; `domain/GatewayEvent.java`, `PaymentStatus.java`, `Refund.java`, `RefundStatus.java`; почти все тесты (`PaymentServiceTest` целиком, `RefundServiceTest`, `RefundIntegrationTest`, `WebhookIntegrationTest`, `ReconciliationIntegrationTest`, `AtomicityIntegrationTest`, `GatewayTimeoutIntegrationTest`, `RestClientPaymentGatewayTest`, `DocumentationTest`, `ClockSourceTest`, фикстуры in-memory, `GatewayStub` и остальные из заголовков диффа). `list_dir` корня пакета свернул поддеревья (`7 files in subtree` и т.п.), пофайлово их не раскрывал.

## `base/`

- `src/main/java/.../application/InputValidator.java` — вызов с лимитом 80, в ответе строки 1–70.
- `src/main/resources/schema.sql` — строки 1–30.
- `grep` по `ErrorView`: фрагменты `adapter/web/ApiExceptionHandler.java` и строка 13 `ApiViews.java` (`record ErrorView(String error, String detail)`).

Остальной `base/` не открывался. Побайтово `schema.sql` и `V1__baseline.sql` не сравнивал: совпадение начала (30 строк) и строка диффа `similarity index 100%`.

## 2. Не проверено статически

Код этих веток я видел, но без прогона нельзя подтвердить, что рантайм ведёт себя так же. Решающий запуск — уже написанные тесты кандидата (`./gradlew test`) или скрытый прогон; я их не запускал.

- Гонки разделов 3, 4 и 6 (один `PENDING` на счёт, один `INVOICE_PAID`, сумма возвратов, `DUPLICATE`/`ALREADY_FINAL`). В коде — `SELECT … FOR UPDATE` и условный `UPDATE`, частичного уникального индекса «один PENDING» нет. Нужен одновременный HTTP-старт: `PaymentPlatformIntegrationTest`, `RefundIntegrationTest`, `WebhookIntegrationTest`.
- `409 CONCURRENT_MODIFICATION` / `detail=transaction` на таймауте блокировки H2 и дедлоке (уточнение 10.13). Нужен тест удержания строки, в имени выдачи `grep` это `PaymentPlatformIntegrationTest` около AC-42; тело теста не читал и не запускал.
- Повтор после `DuplicateKeyException` в той же транзакции (H2 не обрывает транзакцию). Нужен параллельный вебхук с одним `eventId`.
- Подпись по сырым байтам на реальном MVC: что `byte[]` не перехватывает Jackson до проверки HMAC (раздел 4). Нужен HTTP-тест `WebhookIntegrationTest` (AC-15 в именах `grep`); файл целиком не читал.
- Окно `|clock − t| > signature-tolerance` на часах с наносекундами и граница ровно `PT5M`. В юнит-тесте видел секундные границы (строки 70–76 `WebhookServiceTest`); прогон не делал.
- `@Scheduled` и строки `PT1M` / `PT1S` / `PT0.2S` (разделы 2, 7, уточнение 10.10). Парсинг длительности Spring Boot 4.0.7 по исходникам пакета не проверить. Нужен подъём контекста: `ReconcileSchedulerIntegrationTest` (читал только начало) и кусок `PaymentPlatformIntegrationTest` про `PT1H`.
- Таймауты соединения и чтения, повторы `5xx`/`429`/обрыв, отсутствие повтора на `400`/`409`/`422` (разделы 1–3, 6). Классификация есть в `RestClientPaymentGateway`; живой сокет не смотрел. Нужны `GatewayTimeoutIntegrationTest`, `GatewayUnavailableIntegrationTest`, `RestClientPaymentGatewayTest` — файлы не читал.
- Flyway: после старта в `flyway_schema_history` версии 1 и 2, `schema.sql` отсутствует, `V1` побайтно равен прежней схеме (раздел 9). Видел `spring.sql.init.mode=never`, зависимость Flyway и заголовок диффа `similarity index 100%`. Полный `cmp` и старт приложения не делал.
- Счёт `total = 0.00` (уточнение 10.12). Отдельного запрета в прочитанном `PaymentPolicy` / `PaymentService` нет. Теста оплаты нулевого счёта в прочитанных фрагментах не было (`grep` по `0.00` попадал в `refundedAmount` и суммы возвратов).
- «Остальные правила счетов, подписок и потребления не меняются» (раздел 8.3). `base/` кроме `InputValidator` (1–70), начала `schema.sql` и `grep` по `ErrorView` не открывал. Регресс — прежние тесты `BillingApiTest` и соседние; их не читал и не запускал.
- Фоновая публикация outbox: порядок `seq`, `published_at`, остановка пачки при сбое порта (раздел 5). Логику `OutboxRelay` читал; планировщик и лог вживую не смотрел.
- Счётчики сверки, если вебхук закрыл строку между отбором и итогом (уточнение 10.14). Разбор по коду `ReconciliationService` есть; гонка счётчиков без прогона не наблюдаема.
- Длина и отказ БД: `payload` 4000, `failure_reason` 255, `event_id` 200. Лимиты в прочитанных валидаторах и `V2` сходятся с обычными кодами; вставки на границе длины не выполнял.
- Скрытые тесты и доля `C` в этом сеансе недоступны: каталога `hidden/` в пакете не открывал (и не искал вне пакета).

## 3. Объём

Оценка, не машинный журнал. Около 88 вызовов инструментов:

- `read_file` — около 62 (в том числе `prompt.md`, `tz.md`, `anchors.md`, исходники `K/`, куски тестов, два куска `base/`, 30 строк `K.diff`, в конце `verdict.md`);
- `grep` — около 14 (заголовки диффа, символы в `K/src`, `@DisplayName` с обрезкой на 200, точечные поиски);
- `list_dir` — 1 (корень пакета, поддеревья свёрнуты);
- оболочка — 2 (`wc` диффа и `wc` уже записанного `verdict.md`);
- `write` — 1 (`verdict.md`).

По объёму текста: дифф почти не читался (заголовки плюс ~30 строк из 9037). Целиком или крупными кусками прочитано порядка 50 файлов `K/` — грубо 6–8 тысяч строк вместе с выдачей `grep`. `base/` — около 100 строк и два коротких `grep`. Повторный сплошной проход диффа и непрочитанные тесты из раздела 1 в оценку «прочитано» не входят.

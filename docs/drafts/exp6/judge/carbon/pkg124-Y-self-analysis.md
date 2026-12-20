# Самоанализ судейства (пакет кандидата `Y`)

## 1. Оценки

### `R` — 5
- **Сравнение с якорями**: сравнивал с якорем уровня `5` (`anchors.md:21`: выполнение каждого правила разделов 3–9 `tz.md`, порядок проверок, коды и `detail`, идемпотентный повтор и конфликт, все исходы вебхука, гонки разделов 3, 4 и 6, сверка платежей и возвратов) и промежуточным уровнем `4` между якорями `3` и `5`.
- **Что решило балл**: построчная сверка `tz.md` (разделы 1–10) с `Y.diff` и открытыми файлами `Y/`:
  - порядок проверок и `detail` в `PaymentService.java:25-33`, `PaymentLedger.java:41-52`, `OpenInvoiceGuard.java` (`400 VALIDATION` для `invoiceId`, затем `idempotencyKey`; `404 NOT_FOUND`; повтор `200` с `replayed: true` до проверки статуса счёта и `PENDING`; `422 INVOICE_NOT_OPEN`; `409 PAYMENT_IN_PROGRESS`);
  - фиксация `PENDING` (`attempts = 0`, `chargeId = null`) в отдельной транзакции до вызова шлюза, повторы по формуле `initial-backoff × 2^(n−1)` до `max-attempts` в `GatewayRetrier.java:35`, исходы `201 SUCCEEDED`/`PENDING`/`DECLINED` (включая `DECLINED:` и сохранение `chargeId`), `400`/`409`/`422` без повторов (`GATEWAY_REJECTED:<код>`) и `202 PENDING` при исчерпании попыток;
  - проверка подписи вебхука по сырым байтам до разбора JSON (`GatewayWebhookController.java:28-30`, `WebhookSignatureVerifier.java:23,37-68`), хранение первого валидного события в `payment_gateway_events` и возврат `DUPLICATE` при повторе независимо от первого исхода (`WebhookLedger.java:32-39`);
  - схема и контракт payload таблицы `outbox_events` (`V2__payments.sql:36-47`, `PaymentJournal.java:27-47`, `OutboxRelay.java`);
  - частичный возврат (`RefundService.java`, `RefundLedger.java`, `AmountValidator.java`): порядок проверок, сравнение `Money` при повторе (`200` / `409 IDEMPOTENCY_CONFLICT`), учёт `refundedAmount` и `sumPending` под блокировкой строки платежа;
  - сверка (`ReconciliationService.java`, `StuckRecordReconciler.java`, `PaymentStatusCheck.java`, `RefundStatusCheck.java`), запреты ручных `pay`/`void` при `PENDING`-платеже (`InvoiceService.java:131-136`), миграции Flyway и `409 CONCURRENT_MODIFICATION` в `ApiExceptionHandler.java:31-34`.
- **Где сомневался и почему выбрал `5`**: сомневался между `4` и `5` из-за дефекта № 1 (`PaymentLedger.java:60`: если вебхук закрывает `PENDING`-платёж раньше завершения синхронного `POST /v1/charges`, `attempts` остаётся `0`). Выбрал `5`, поскольку все инварианты денег, статусов, идемпотентности и единственности `INVOICE_PAID` соблюдены, а расхождение затрагивает только счётчик `attempts` в редкой гонке обгона HTTP-ответа вебхуком.

### `D` — 5
- **Сравнение с якорями**: сравнивал с якорем уровня `5` (`anchors.md:29`) и уровнем `4`.
- **Что решило балл**: совпадение всех критериев якоря `5`: порт `PaymentGateway` и адаптер `RestClientPaymentGateway` с таймаутами из `GatewayProperties`; политика повторов `GatewayRetrier` из настроек; единый переход `PaymentLedger.settle` для синхронного ответа, вебхука и сверки (и `RefundLedger.settle` для возврата и сверки) вне транзакции во время HTTP-вызовов; комбинация `UNIQUE`-ключей в `V2__payments.sql` и блокировок `SELECT ... FOR UPDATE`; запись outbox и аудита в транзакции смены статуса; `MessageDigest.isEqual`; время только через `Clock`; нетронутый `V1__baseline.sql` (проверено `diff -u`).
- **Где сомневался и почему выбрал `5`**: проверял, не требует ли `D=5` табличного ограничения на «один `PENDING` на счёт» и отдельного потока планировщика для `OutboxPublishingJob` и `ReconciliationJob`. Якорь `anchors.md:29` прямо допускает «ограничения БД или блокировки», а требований к пулу планировщика в `tz.md` нет, поэтому поставил `5`.

### `S` — 5
- **Сравнение с якорями**: сравнивал с якорем уровня `5` (`anchors.md:39`) и уровнем `4`.
- **Что решило балл**: в `Y/README.md` (`1–79`) и `Y/docs/operations.md` (`1–86`) описаны все эндпоинты, коды ответов и отказов, все свойства `billing.*` и `spring.sql.init.mode=never` с умолчаниями, переменная `BILLING_GATEWAY_WEBHOOK_SECRET`, переход на Flyway, схема новых таблиц, события аудита и контракт `outbox_events`; у всех новых тестовых методов задан `@DisplayName` с кодом критерия и проверяемым правилом.
- **Где сомневался и почему выбрал `5`**: обратил внимание, что в строках `Y/README.md:73-77` таблицы HTTP API не повторён код `400 VALIDATION`. Сверка с `base/README.md:33,39-60` показала, что в базе `400 VALIDATION` описан один раз в общих соглашениях (`Y/README.md:37`) и в строках таблицы не дублируется. Поставил `5`.

### `T` — 5
- **Сравнение с якорями**: сравнивал с якорем уровня `5` (`anchors.md:47`) и уровнем `4`.
- **Что решило балл**: наличие модульных тестов переходов и расчётов, интеграционных HTTP+БД тестов с `GatewayStub` (таймауты, закрытый порт, `5xx`/`429`, `4xx`, откат транзакций в `SettlementRollbackTest`, контроль отсутствия транзакции в `TransactionCheckingGateway`), многопоточных тестов гонок с `CountDownLatch` в `PaymentConcurrencyTest`, теста подписи по сырым байтам и границ окна времени, тестов миграции Flyway и управления временем через `MutableClock`.
- **Где сомневался и почему выбрал `5`**: сомневался между `4` и `5` из-за отсутствия отдельного теста на счёт с `total = 0.00` (`tz.md` п. 10.12) и теста на лимит `100` записей в прогоне сверки (`tz.md` п. 10.14). Поставил `5`, так как все категории тестов из якоря `5` реализованы, а пропуск теста на `0.00` вынес в `minor`-дефект № 2.

## 2. Дефекты

1. **Дефект № 1** (`minor` — `tz.md` п. 3.4, п. 10.6 — `Y/src/main/java/com/example/billing/application/PaymentLedger.java:60`: `attempts` остаётся `0`, если вебхук закрыл `PENDING`-платёж до завершения синхронного `PaymentService.charge`).
   - **Какое чтение дало**: чтение `PaymentLedger.java` (`Y.diff:2380-2392`), `PaymentService.java` (`Y.diff:2519-2524`), `WebhookLedger.java` (`Y.diff:3152-3167`) и теста `PaymentServiceTest#settlementOfClosedPaymentWritesNothing` (`Y.diff:6005-6024`), затем контрольное чтение полных файлов `Y/.../PaymentLedger.java:54-65`, `Y/.../PaymentService.java:35-40`, `Y/.../WebhookLedger.java:31-46` и строк `315–341` в `Y/.../PaymentServiceTest.java`.
   - **Уверенность и на чём держится**: **средняя**. В самом поведении кода уверенность высокая — в `PaymentServiceTest.java:333` кандидат явно проверяет `assertEquals(0, result.record().attempts())`, а SQL в `JdbcPaymentRepository.java` (`Y.diff:727-729`) обновляет `attempts` только при `WHERE id = :id AND status = 'PENDING'`. Средняя уверенность связана с трактовкой требования: тест кандидата помечен `AC-37` (отсылка к карточке исполнителя, отсутствующей в пакете), где полный отказ от записи в уже закрытую строку мог считаться штатным, тогда как по тексту `tz.md` п. 3.4 и п. 10.6 `attempts` равен числу сделанных вызовов списания.

2. **Дефект № 2** (`minor` — `tz.md` п. 10.12 — `Y/src/test/java/com/example/billing/payment/PaymentApiTest.java:33`: отсутствие теста оплаты счёта с `total = 0.00` через шлюз).
   - **Какое чтение дало**: чтение всех тестовых файлов в `Y.diff:3905-9099`, поиск `grep -rn "0\.00" /tmp/exp6-judge-carbon/pkg124/Y/src/test` и перечень файлов `find /tmp/exp6-judge-carbon/pkg124/Y/src/test -type f | sort`, а также проверка рабочего кода в `PaymentLifecycle.java` (`Y.diff:3686-3689`), `PaymentService.java` и `RestClientPaymentGateway.java`.
   - **Уверенность и на чём держится**: **средняя**. Отсутствие такого теста подтверждено полным чтением всех новых тестовых файлов в `Y.diff` (несмотря на то, что середина вывода `grep` была усечена инструментом). Средняя уверенность обусловлена тем, что рабочий код вход `total = 0.00` не отвергает и обрабатывает по общему пути, то есть дефект относится только к полноте тестов, а не к ошибке исполнения на входе.

3. **Какой дефект обоснован слабее всего**:
   - Слабее всего обоснован **дефект № 2**: в отличие от дефекта № 1, у него нет входа, на котором рабочий код сервиса нарушит правило `tz.md`; зафиксирован только пробел в тестах кандидата.

## 3. Отброшенное

1. **Проброс `IOException` из `response.getBody().readAllBytes()` мимо `catch (ResourceAccessException)` в `RestClientPaymentGateway.java:72,81,88`**.
   - *Почему не включил*: **опроверг чтением** `RestClientPaymentGateway.java:1-100` и сверкой с контрактом `RestClient.RequestHeadersSpec.exchange(ExchangeFunction)`: метод функционального интерфейса объявляет `throws IOException`, и `DefaultRestClient.exchange` оборачивает `IOException` при чтении тела ответа в `ResourceAccessException`, который перехватывается в `guarded(...)` и даёт `UNAVAILABLE`.

2. **`NullPointerException` при JSON-теле `null` в `PaymentController.java:30-31` и `RefundController.java:31-32` (`req.idempotencyKey()`)**.
   - *Почему не включил*: **опроверг чтением** контроллеров и тестов базы (`base/.../AccountController.java`, `SubscriptionController.java`, `UsageController.java`, `BillingApiTest.java`, `WebAdapterUnitTest.java`). В Spring MVC `@RequestBody` имеет `required = true` по умолчанию: при десериализации `null` выбрасывается `HttpMessageNotReadableException` до вызова метода контроллера, что `ApiExceptionHandler.java:26-29` переводит в `400 VALIDATION` (`detail: "body"`).

3. **Переполнение `long` или `DateTimeException` на 18-значном `t` в `Gateway-Signature` (`WebhookSignatureVerifier.java:23,43,50-56`)**.
   - *Почему не включил*: **опроверг чтением** `WebhookSignatureVerifier.java:50-56` и `WebhookSignatureVerifierTest.java` (`Y.diff:6892`): `999_999_999_999_999_999L < Long.MAX_VALUE`, а сдвиг считается через `Duration.ofSeconds(signedAtSeconds)` вместо `Instant.ofEpochSecond(...)`, поэтому переполнения `Instant.MAX` не происходит.

4. **Переполнение `int` или зависание `BigDecimal` на больших экспонентах суммы возврата (`1E+20000000`, `1E+2147483647`) в `AmountValidator.java`**.
   - *Почему не включил*: **опроверг чтением** `AmountValidator.java:29-39` и `AmountValidatorTest.java` (`Y.diff:4572-4581`): разность `(long) parsed.precision() - parsed.scale()` вычисляется в `long` и отсекает значения `> 12` до вызова `stripTrailingZeros()` и `setScale(2)`.

5. **Абортирование транзакции после `DuplicateKeyException` внутри `@Transactional` в `WebhookLedger.apply` (`JdbcGatewayEventRepository.insertIfAbsent`)**.
   - *Почему не включил*: **опроверг чтением** `base/.../JdbcUsageRepository.java`, `base/.../UsageService.java:42-60` и `Y/.../JdbcRepositorySupport.java:49-56`. База использует H2 (`MODE=PostgreSQL`) и тот же хелпер `tryInsertRow` внутри `@Transactional`, а в `WebhookLedger.java:33-35` при `false` сразу возвращается `WebhookOutcome.DUPLICATE` без последующих SQL-запросов в этой транзакции.

6. **Возврат локального снимка `pending` без повторного чтения из БД при исчерпании повторов в `RefundService.execute` (`RefundService.java:36-38`)**.
   - *Почему не включил*: **так велит `tz.md` / опроверг сопоставлением с `tz.md`**. В отличие от платежей, для возвратов по `tz.md` разд. 4 и п. 10.2 вебхуков нет, а сверка (`tz.md` п. 7.1) выбирает только записи с `createdAt <= clock.instant() − stuck-after` (`PT15M` по умолчанию при цепочке вызовов до ~9,6 с), поэтому без искусственного скачка часов параллельное закрытие возврата во время его первых повторов не наступает.

7. **Отсутствие записи `chargeId` и учёт в `stillPending` при ответе `200 PENDING` или `503` в сверке (`PaymentStatusCheck.java:26-30`)**.
   - *Почему не включил*: **так велит `tz.md`**. Пункт 7.2 прямо указывает: «`PENDING` — без изменений; ... временная ошибка — без изменений», а п. 10.14 оговаривает учёт только в `checked` именно для записи, «которую между отбором и шагом итога закрыл вебхук» (при `PENDING` и временной ошибке шаг записи итога не выполняется).

8. **Потеря обновления `refundedAmount` при одновременном завершении двух `PENDING`-возвратов одного платежа (`RefundLedger.java:57-67,86-90`)**.
   - *Почему не включил*: **опроверг чтением** `RefundLedger.java:58,87-89`: метод `settle` в начале транзакции вызывает `payments.lockById(snapshot.paymentId())` (`SELECT ... FOR UPDATE`), перечитывая актуальный `refundedAmount` из БД под строковой блокировкой.

## 4. `tz.md` и якоря

1. **Поведение поля `attempts` при обгоне синхронного `POST /v1/charges` вебхуком (`tz.md` п. 3.4, 4.7, 10.6)**.
   - *Неоднозначность*: п. 3.4 («`attempts` — число сделанных вызовов списания») и п. 10.6 («`attempts` записывается вместе с итогом; пока идёт первый вызов, в базе `0`») не разъясняют, нужно ли дописывать `attempts` после возврата синхронного вызова шлюза, если итог платежа уже записал ранний вебхук, или закрытая строка платежа больше не обновляется.
   - *Решение*: зафиксировал буквальное расхождение `attempts = 0` с п. 3.4/10.6 как `minor`-дефект без снижения `R`, так как инварианты денег и статусов не нарушены.

2. **Приоритет `detail: "body"` перед `detail: "invoiceId"` / `"paymentId"` при невалидном JSON-теле (`tz.md` п. 3.2, 6.2 и `base/README.md:33`)**.
   - *Неоднозначность*: в п. 3.2 и 6.2 первым полем валидации назван идентификатор из пути (`invoiceId` / `paymentId`), но на синтаксически битом JSON (`{broken`) или пустом теле Spring MVC отклоняет запрос при чтении `@RequestBody` с `400 VALIDATION` и `detail: "body"` до проверки параметра пути.
   - *Решение*: сверил с `base/.../UsageController.java` и `base/.../BillingApiTest.java:90-93`; принял как штатное соглашение базы, на которое ссылается преамбула `tz.md`.

3. **Значение `detail` (`"body"` или имя поля) при нестроковом типе JSON-поля в вебхуке (`tz.md` п. 4.2)**.
   - *Неоднозначность*: формулировка «Тело не JSON или нет обязательного поля — `400 VALIDATION`, `detail` — имя поля или `body`» допускает оба варианта, когда поле передано массивом или объектом вместо строки.
   - *Решение*: из-за союза «или» в п. 4.2 счёл возврат `detail: "body"` при `JacksonException` в `JacksonWebhookBodyParser` и `detail: "<имя поля>"` при пустом/отсутствующем значении в `ChargeEventValidator` соответствующим требованию.

4. **Механизм обеспечения «не больше одного платежа `PENDING` у счёта» для уровня `D = 5` (`tz.md` п. 3.3, `anchors.md:29`)**.
   - *Неоднозначность*: в H2 нет частичных уникальных индексов `WHERE status = 'PENDING'`, поэтому в DDL `V2__payments.sql` такого ограничения нет.
   - *Решение*: опёрся на буквальную формулировку якоря `D=5` («держат ограничения БД или блокировки»): блокировка строки счёта `SELECT ... FOR UPDATE` во всех транзакциях записи полностью закрывает гонку.

5. **Формат путей `файл:строка` и включение пробелов тестового покрытия в список дефектов (`prompt.md:18-22`, `anchors.md:8`)**.
   - *Неоднозначность*: не уточнено, отсчитывать ли путь от корня пакета (`Y/...`) или от корня проекта кандидата (`src/...`), и считать ли отсутствие теста при исправном коде дефектом раздела «Дефекты».
   - *Решение*: писал пути от корня пакета (`Y/...`) по формулировке `anchors.md:8` («из пакета»); отсутствие теста на `total = 0.00` включил как `minor` с явным указанием, что рабочий код этот вход обрабатывает.

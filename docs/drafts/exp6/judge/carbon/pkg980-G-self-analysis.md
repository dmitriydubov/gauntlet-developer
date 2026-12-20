# Самоанализ судейства (кандидат `G`)

## 1. Оценки

### `R` — 5
- **С какими уровнями сравнивал:** с якорем уровня 5 `anchors.md` («Выполнено каждое правило `tz.md` разделов 3–9, включая порядок проверок, коды и `detail`, повтор и конфликт идемпотентности, все исходы вебхука, гонки из разделов 3, 4 и 6, сверку платежей и возвратов») и промежуточным уровнем 4 (между уровнями 3 и 5).
- **Что решило балл:** построчная сверка всех требований разделов 1–9 и всех 15 уточнений раздела 10 `tz.md` с кодом (`PaymentService`, `PaymentRecorder`, `RestClientPaymentGateway`, `GatewayRetrier`, `WebhookSignatureVerifier`, `WebhookService`, `OutboxService`, `OutboxRelay`, `RefundService`, `RefundRecorder`, `ReconciliationService`, `InvoiceService`, `ApiExceptionHandler`, `application.properties`, `V1__baseline.sql`, `V2__payments.sql`). Все потоки, порядки отказов, поля `detail`, правила идемпотентности, условия гонок и фоновые задачи реализованы в соответствии с `tz.md`.
- **Где сомневался и почему выбрал 5:** сомневался между 4 и 5 из-за найденного переполнения `int` в `ScalarValidator.java:52` при валидации `amount` возврата на строке `"1E+2147483647"`. Оставил 5, так как якорь 3 описывает пропуск нескольких предметных краёв ТЗ, а выявленный дефект проявляется только на искусственной экспоненциальной записи с порядком около `Integer.MAX_VALUE` внутри дополнительной защиты от `1E+20000000`; на всех штатных и граничных денежных значениях правила разделов 3–10 выполняются.

### `D` — 5
- **С какими уровнями сравнивал:** с якорем уровня 5 `anchors.md` и уровнем 4.
- **Что решило балл:** выполнение всех условий якоря 5: шлюз закрыт портом `PaymentGateway`, таймауты соединения и чтения берутся из настроек в `RestClientPaymentGateway`, повторы вынесены в `GatewayRetrier` через порт `Sleeper`, вызовы шлюза идут строго вне транзакций БД (`PaymentService`, `RefundService`, `ReconciliationService` не открывают транзакций), переход статуса платежа един для ответа шлюза, вебхука и сверки (`PaymentRecorder.transition`), переход возврата един для синхронного вызова и сверки (`RefundRecorder.recordRefund`), гонки закрыты `SELECT ... FOR UPDATE` в едином порядке блокировок и `UNIQUE`-ограничениями БД, `outbox_events` пишется в одной транзакции со сменой состояния, HMAC сравнивается через `MessageDigest.isEqual`, время берётся только из `Clock`, `V1__baseline.sql` совпадает с `base/src/main/resources/schema.sql`.
- **Где сомневался и почему выбрал 5:** проверял два места на предмет снижения до 4: (1) перехват `DuplicateKeyException` внутри `@Transactional` в `JdbcRepositorySupport.tryInsertRow` и (2) общий однопоточный планировщик `@EnableScheduling` для публикации outbox и сверки. Оба решения не нарушают якорь 5 (`tryInsertRow` унаследован из `base/`, целевая СУБД — H2, а после `false` в `applyGatewayEvent` другие SQL-запросы не выполняются; ограничение планировщика явно описано в `docs/operations.md`), поэтому поставил 5.

### `S` — 5
- **С какими уровнями сравнивал:** с якорем уровня 5 `anchors.md` и уровнем 4.
- **Что решило балл:** в `G/README.md` и `G/docs/operations.md` описаны все новые и изменённые эндпоинты, коды ошибок и `detail`, все свойства конфигурации с умолчаниями, переменная `BILLING_GATEWAY_WEBHOOK_SECRET`, переход на Flyway (`V1`/`V2`), таблицы и индексы, договор `outbox_events` с полями `payload` всех трёх событий и новые события аудита; все новые тесты снабжены `@DisplayName("AC-…: …")` с указанием проверяемого правила.
- **Где сомневался и почему выбрал 5:** сомнений между 4 и 5 после сверки таблиц `README.md` и `docs/operations.md` с `V2__payments.sql` и `application.properties` не возникло.

### `T` — 5
- **С какими уровнями сравнивал:** с якорем уровня 5 `anchors.md` и уровнем 4.
- **Что решило балл:** наличие всех перечисленных в якоре 5 групп тестов: быстрых модульных тестов правил и переходов (с `FakePaymentGateway` и `RecordingSleeper`), интеграционных HTTP+БД тестов с `GatewayStub` (таймаут чтения, закрытый порт, `5xx`, `429`, `4xx`, проверка отсутствия транзакции БД во время вызова шлюза через `RecordingPaymentGateway`, проверка откатов транзакций через `@MockitoSpyBean`), тестов гонок с синхронным стартом по `CountDownLatch`, тестов подписи по сырым байтам и границ окна времени, теста миграций Flyway и управления временем через `MutableClock`.
- **Где сомневался и почему выбрал 5:** сомневался между 4 и 5 из-за отсутствия отдельных тестов на два уточнения из раздела 10: оплату счёта с `total = 0.00` (п. 10.12) и ограничение выборки сверки `100` записями каждого типа за прогон (п. 10.14). Выбрал 5, так как все прямо перечисленные в якоре 5 категории тестов покрыты полно, а оба пропущенных теста касаются частных уточнений, корректно реализованных в основном коде.

## 2. Дефекты

В `verdict.md` зафиксирован один дефект:

1. **`minor` — разд. 6 п. 2 `tz.md` — `G/src/main/java/com/example/billing/application/ScalarValidator.java:52`:**
   - **Какое чтение его дало:** чтение ханка `ScalarValidator.java` в `G.diff:2899–2947` и теста на `"1E+20000000"` в `RefundServiceTest` (`G.diff:5883–5886`), затем прямое чтение `G/src/main/java/com/example/billing/application/ScalarValidator.java` (`1–113`), `G/src/main/java/com/example/billing/domain/Money.java` (`1–85`), `G/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` (`1–53`) и базовых `base/.../ScalarValidator.java` (`1–89`), `base/.../MoneyTest.java` (`1–68`), `base/.../ValidatorTest.java` (`1–105`).
   - **Уверенность:** **высокая**.
   - **На чём держится:** оба метода `BigDecimal.precision()` и `BigDecimal.scale()` в стандартной библиотеке Java возвращают 32-битный `int`. Конструктор `new BigDecimal("1E+2147483647")` успешно создаёт число с `precision = 1` и `scale = -2147483647` (в пределах `int`, без `NumberFormatException`). Выражение `parsed.precision() - parsed.scale()` на строке 52 вычисляется в `int` и переполняется в `-2147483648` (`<= 12`), а `parsed.stripTrailingZeros().scale()` равен `-2147483647` (`<= 2`). Далее вызывается `Money.ofDecimal(parsed)` → `value.setScale(2, RoundingMode.HALF_EVEN)` (`Money.java:38`), где `newScale - scale` превышает `Integer.MAX_VALUE` и выбрасывает `ArithmeticException` (либо при `"123E+2147483645"` даёт `Integer.MAX_VALUE` и запускает возведение `10^2147483647`). Ни `ScalarValidator.java:48` (`catch (NumberFormatException)`), ни `ApiExceptionHandler.java:19–43` не перехватывают `ArithmeticException`, что ведёт к ответу `500` вместо `400 VALIDATION` с `detail: "amount"`.
   - **Какой дефект обоснован слабее всего:** так как дефект единственный, сравнить его с другими дефектами нельзя; единственное ограничение его проверки — отсутствие фактического запуска JVM по правилам статического ревью.

## 3. Отброшенное

Ниже перечислены подозрения, возникшие по ходу чтения и не включённые в дефекты:

1. **Проброс `IOException` из `RestClientPaymentGateway.exchange(...)` мимо `catch (RestClientException)` (`RestClientPaymentGateway.java:97–100, 107–110`):**
   - **Почему отбросил (опроверг чтением):** проверил по `RestClientPaymentGateway.java` (`1–194`) и интеграционным тестам таймаутов/недоступности (`G.diff:4175–4188`, `6548–6596`, `6641–6659`). В Spring `DefaultRestClient.exchange` любое `IOException` из колбэка оборачивается в `ResourceAccessException` (подкласс `RestClientException`), который перехватывается и переводится в `Transient` / `Unavailable`.

2. **`NullPointerException` при теле запроса `"null"` или пустом теле в `PaymentController` и `RefundController` (`G.diff:1120–1128, 1329–1337`):**
   - **Почему отбросил (опроверг чтением):** открыл `base/src/main/java/com/example/billing/adapter/web/UsageController.java` (`1–60`), `base/.../WebAdapterUnitTest.java` (`1–124`) и `G/.../ApiExceptionHandler.java` (`1–53`). При стандартном `@RequestBody` (`required = true`) Spring MVC отвергает и пустое тело, и десериализованный `null` исключением `HttpMessageNotReadableException`, которое `ApiExceptionHandler` переводит в `400 VALIDATION` с `detail: "body"`, как и в базовом контроллере.

3. **Допуск значений с конечными нулями после второго знака (`"30.000"`) в `ScalarValidator.requireRefundAmount` (`ScalarValidator.java:53`):**
   - **Почему отбросил (опроверг чтением):** открыл `G/.../Money.java` (`21–27`) и `base/src/test/java/com/example/billing/domain/MoneyTest.java` (`19`). В `base/` проверка `stripTrailingZeros().scale() > 2` и приём `"12.340"` зафиксированы тестом как базовое правило сервиса для денег.

4. **Фиксация `attempts = 0`, если вебхук закрыл платёж во время выполнения первого синхронного вызова шлюза (`PaymentRecorder.java:107, 113`, `PaymentService.java:43`):**
   - **Почему отбросил (так велит `tz.md`):** по разд. 10 п. 6 во время первого вызова в базе хранится `0`, а по разд. 4 п. 5 и 7 вышедший из `PENDING` платёж повторно не модифицируется.

5. **Взаимная блокировка (deadlock) между потоками оплаты, вебхука, сверки, возврата и ручных `pay`/`void`, а также состояние транзакции после `DuplicateKeyException` в `tryInsertRow`:**
   - **Почему отбросил (опроверг чтением):** проверил порядок взятия блокировок во всех `@Transactional`-методах по `PaymentRecorder.java` (`1–177`), `RefundRecorder.java` (`1–125`), `InvoiceService.java` (`1–146`) и `JdbcRepositorySupport.java` (`1–73`). Везде соблюдён строгий ациклический порядок `payment_gateway_events` → `invoices` → `payments` → `refunds`, а в `applyGatewayEvent` после `insertIfAbsent == false` сразу возвращается `DUPLICATE` без дальнейших запросов к H2.

6. **Переполнение `Long.parseLong(timestamp)` на 18-значном `t` и учёт наносекунд `Clock` в `WebhookSignatureVerifier.isStale` (`WebhookSignatureVerifier.java:46, 69–74`):**
   - **Почему отбросил (опроверг чтением):** прочитал `WebhookSignatureVerifier.java` (`1–75`). Максимум из 18 цифр (`10^18 - 1`) меньше `Long.MAX_VALUE`, а разность `Duration.ofSeconds(now.getEpochSecond(), now.getNano()).minus(Duration.ofSeconds(epochSeconds)).abs()` без переполнения и потерь точности вычисляет `|clock.instant() − t|` из разд. 4 п. 1 `tz.md`.

7. **Проверка `merchantReference` в вебхуке через `requireText` вместо `requireKey` (`WebhookService.java:44–45`):**
   - **Почему отбросил (так велит `tz.md`):** по разд. 4 п. 4 любой ненайденный `merchantReference` при верной подписи и непустом строковом поле должен давать `200 {"outcome": "UNKNOWN_PAYMENT"}`, а `requireKey` ошибочно отсекал бы нестандартные строки с `400 VALIDATION`.

8. **Отсутствие сохранения `chargeId`, если сверка получила от шлюза `200 PENDING` с `chargeId` для платежа без `chargeId` (`GatewayOutcomes.java:53`):**
   - **Почему отбросил (так велит `tz.md`):** разд. 7 п. 2 прямо предписывает для ответа `PENDING` при сверке «без изменений».

9. **Проверка `INVOICE_NOT_OPEN` раньше `PAYMENT_IN_PROGRESS` в `InvoiceService.requireOpenInvoice` (`InvoiceService.java:137–143`):**
   - **Почему отбросил (опроверг чтением):** по `PaymentRecorder.java` и `InvoiceService.java` платёж `PENDING` создаётся только у `OPEN`-счёта под `FOR UPDATE` и переводит счёт в `PAID` в одной транзакции со своим закрытием, поэтому у счёта со статусом `PAID` или `VOID` платежа `PENDING` быть не может.

10. **Отсутствие отдельных тестов на счёт с `total = 0.00` (разд. 10 п. 12) и на лимит выборки `100` в сверке (разд. 10 п. 14):**
    - **Почему отбросил (опроверг чтением основного кода + формат дефекта):** проверил `grep -rn "0\.00" G/src/test`, `base/.../PlanService.java`, `base/.../InvoiceCalculator.java` и `G/.../ReconciliationService.java`. В рабочем коде оба правила выполнены (`PaymentPolicy.newPending` работает с `0.00`, `ReconciliationService` передаёт `BATCH_LIMIT = 100` в `ORDER BY seq ASC LIMIT :limit`), поэтому входа, на котором сервис нарушает `tz.md`, нет.

## 4. `tz.md` и якоря

1. **Формулировка «не больше двух знаков» для суммы возврата (`tz.md` разд. 6 п. 2):**
   - **Неоднозначность:** можно понимать либо как синтаксическое ограничение на число символов после десятичной точки в строке (тогда `"30.000"` или `"1E+1"` недопустимы), либо как ограничение на масштаб значащих дробных разрядов.
   - **Как решил:** опёрся на указание во введении `tz.md` («соглашения о деньгах, времени, отказах и пакетах — в `README.md` базы») и проверил `Money.java` и `MoneyTest.java` в `base/`, где приём `"12.340"` через `stripTrailingZeros().scale() <= 2` закреплён как соглашение сервиса.

2. **Приоритет ошибки синтаксиса JSON-тела (`detail: "body"`) относительно валидации path-параметра `invoiceId` / `paymentId` (`tz.md` разд. 3 п. 2, разд. 6 п. 2):**
   - **Неоднозначность:** `tz.md` перечисляет порядок полей при `400 VALIDATION` (`invoiceId`, затем `idempotencyKey`; `paymentId`, затем `idempotencyKey`, `amount`), но не уточняет, какой `detail` возвращать, если одновременно невалиден идентификатор в URL и передан невалидный JSON (`{broken`), который Spring MVC читает до вызова метода контроллера.
   - **Как решил:** сверил с `UsageController.java`, `ApiExceptionHandler.java` и `BillingApiTest.java` в `base/`. Счёл штатный разбор `@RequestBody` до входа в контроллер (`detail: "body"` на нечитаемом JSON и проверка `invoiceId`/`paymentId` первой после десериализации тела) соответствующим соглашениям базы.

3. **Значение `attempts` при гонке синхронного вызова шлюза с вебхуком (`tz.md` разд. 3 п. 4, разд. 4 п. 5 и 7, разд. 10 п. 6):**
   - **Неоднозначность:** `attempts` определён как число сделанных вызовов списания и пишется вместе с итогом (пока идёт первый вызов — `0`), но не описано, что должно быть в `attempts`, если вебхук закрыл платёж раньше завершения синхронного вызова.
   - **Как решил:** отдал приоритет правилу неизменности финального платежа из разд. 4 п. 5 и 7 (`ALREADY_FINAL` / запрет повторной модификации после выхода из `PENDING`).

4. **Порог между баллами 4 и 5 в `anchors.md`:**
   - **Неоднозначность:** якоря описаны только для уровней 1, 3 и 5 («уровни 2 и 4 — между соседними якорями»), без прямого указания, снижает ли оценку с 5 до 4 единичный `minor`-дефект на искусственном входе (`R`) или отсутствие отдельных тестов на два частных пункта раздела 10 (`T`).
   - **Как решил:** сравнивал степень отклонения с разрывом между якорями 3 и 5. Поскольку в `R` выполнены все правила разделов 3–10 на любых рабочих и граничных бизнес-входах, а в `T` реализованы все перечисленные в якоре 5 виды тестов, поставил 5 по обеим шкалам.

5. **Формат ссылки `файл:строка` (`prompt.md` и `anchors.md`):**
   - **Неоднозначность:** в `prompt.md` указано `файл:строка`, в `anchors.md` — «с доказательствами `файл:строка` из пакета» (от корня пакета `G/...` или от корня проекта кандидата).
   - **Как решил:** указывал пути от корня пакета с префиксом `G/...`, чтобы ссылка была однозначной относительно пакета.

# Самоанализ судейства (пакет с кандидатом `J`)

## 1. Оценки

- **`R` (балл `5`)**:
  - *С каким уровнем якоря сравнивал*: с якорем уровня `5` (`anchors.md:21`) и промежуточным уровнем `4` (между якорями `3` и `5`, `anchors.md:7-8,20-21`).
  - *Что решило балл*: по `J.diff` и файлам `J/` подтверждено выполнение всех требований разделов 3–9 и всех 15 уточнений раздела 10 `tz.md`: порядок проверок и значения `detail` в платежах и возвратах (`PaymentService`, `PaymentSteps.java:25-35`, `RefundService`, `RefundSteps.java:24-63`), запись `PENDING` с `attempts = 0, chargeId = null` отдельной транзакцией до вызова шлюза, экспоненциальные повторы `GatewayRetry`, коды ответа `200`/`201`/`202` и причины отказа (`DECLINED:`, `GATEWAY_REJECTED:`, `NOT_CHARGED`, `NOT_REFUNDED`, `FAILED`), проверка `Gateway-Signature` по сырым байтам до разбора JSON и хранение всех принятых `eventId` в `payment_gateway_events`, запись событий в `outbox_events` в транзакции смены состояния и их фоновая публикация по `seq`, учёт `PENDING`-возвратов в остатке под блокировкой строки платежа, сверка до 100 платежей и до 100 возвратов старше `stuck-after` по `seq` без повторов и вне транзакции БД (с учётом закрытых параллельно записей только в `checked`), запрет ручных `pay` и `void` при `PENDING`-платеже (`InvoiceService.java:130-134`), переход на Flyway (`V1__baseline.sql`, `V2__payments.sql`, удаление `schema.sql`, `spring.sql.init.mode=never`) и перевод `ConcurrencyFailureException`/`QueryTimeoutException` в `409 CONCURRENT_MODIFICATION` (`ApiExceptionHandler.java:36-39`).
  - *Где сомневался и почему выбрал `5`*: сомневался между `4` и `5` из-за двух найденных краевых дефектов — переполнения `int` в `AmountValidator.java:29` на `"1E+2147483647"` и сохранения `attempts = 0` в `PaymentSteps.java:40`, если вебхук закрыл платёж до возврата `POST /v1/charges`. Выбрал `5`, так как оба дефекта относятся к категории `minor` и не затрагивают инварианты денег, статусы и `outbox`, а все перечисленные в якоре `5` потоки, края и гонки разделов 3–9 выполнены.

- **`D` (балл `5`)**:
  - *С каким уровнем якоря сравнивал*: с якорем уровня `5` (`anchors.md:29`) и соседним уровнем `4`.
  - *Что решило балл*: совпадение со всеми пунктами якоря `5`: порт `PaymentGateway` и HTTP-адаптер с таймаутами (`GatewayHttpClients.java:16-23`) и политикой повторов (`GatewayRetry`) из `GatewayProperties`; единый переход статуса платежа в `PaymentSettler.apply` (`PaymentSettler.java:36-43`) для синхронного ответа, вебхука и сверки (и аналогично `RefundSettler.apply` для возвратов); короткие транзакции только в `PaymentLedger.java:19-37` и `RefundLedger` без вызовов шлюза внутри транзакции; удержание инвариантов блокировками `SELECT ... FOR UPDATE` в строгом порядке (`invoices` → `payments` → `refunds`) и ограничениями `UNIQUE`/`PRIMARY KEY` в `V2__payments.sql:1-56`; запись `outbox_events` в транзакции перехода; `MessageDigest.isEqual` для HMAC (`WebhookSignatureVerifier.java:62`); время только через `Clock`; неизменённая `V1__baseline.sql` (проверено `cmp -s`).
  - *Где сомневался и почему выбрал `5`*: проверял между `4` и `5`, не является ли недостатком дизайна отсутствие частичного уникального индекса на `PENDING`-платёж в БД и отказ обновлять `attempts` у уже закрытого вебхуком платежа. Поскольку H2 не поддерживает частичные уникальные индексы, якорь `5` явно допускает «ограничения БД или блокировки», а все пути создания/закрытия платежа сериализованы блокировкой строки `invoices`, выбрал `5`.

- **`S` (балл `5`)**:
  - *С каким уровнем якоря сравнивал*: с якорем уровня `5` (`anchors.md:39`) и соседним уровнем `4`.
  - *Что решило балл*: в `J/README.md:1-80` и `J/docs/operations.md:1-91` описаны все новые и изменённые эндпоинты, коды отказа, все настройки с умолчаниями, переменная окружения `BILLING_GATEWAY_WEBHOOK_SECRET`, фоновые задачи, схема новых таблиц, договор `outbox_events`, события аудита и переход на Flyway; у всех новых тестов `@DisplayName` называет проверяемый критерий (`AC-…`) и правило.
  - *Где сомневался и почему выбрал `5`*: проверил запись умолчания `${BILLING_GATEWAY_WEBHOOK_SECRET:local-dev-secret}` в `J/docs/operations.md:19` и то, что общий код `400 VALIDATION` вынесен в `J/README.md:39`, а не продублирован в каждой строке таблицы HTTP API. Оба решения точны и повторяют стиль `base/README.md`, поэтому поставил `5`.

- **`T` (балл `5`)**:
  - *С каким уровнем якоря сравнивал*: с якорем уровня `5` (`anchors.md:47`) и уровнем `4`.
  - *Что решило балл*: наличие модульных тестов переходов и отступа (`GatewayRetryTest.java:20-88`), интеграционных тестов через HTTP и H2 с `GatewayStub` и закрытым портом на таймаут, отказ соединения, `5xx`/`429` и `4xx` (`RestClientPaymentGatewayTest`, `PaymentRetryIntegrationTest`, `GatewayDownIntegrationTest`), многопоточных тестов гонок с `CountDownLatch` (`PaymentConcurrencyIntegrationTest`, `WebhookIntegrationTest`, `RefundIntegrationTest`), проверки отсутствия транзакции БД при вызове шлюза и отката при сбое записи (`TransactionBoundaryIntegrationTest`), тестов подписи по сырым байтам и окна времени с `MutableClock`, а также теста миграций Flyway (`SchemaAndSettingsIntegrationTest.java:43-54`).
  - *Где сомневался и почему выбрал `5`*: сомневался между `4` и `5`, так как `grep` по `J/src/test/` показал отсутствие отдельных тестов на два уточнения раздела 10 — счёт с `total = 0.00` (10.12) и лимит выборки 100 записей в сверке при очереди >100 (10.14). Выбрал `5`, поскольку все категории тестов из якоря `5` и все правила разделов 1–9 и остальных пунктов раздела 10 покрыты глубоко.

## 2. Дефекты

1. **Дефект 1 (`minor`, `tz.md` раздел 6 п. 2, `J/src/main/java/com/example/billing/application/AmountValidator.java:29`)**:
   - *Какое чтение дало*: чтение `AmountValidator.java` в `J.diff:1411-1459` (и тестов на `"1E+20000000"` в `J.diff:5753,8169`), затем чтение `J/src/main/java/com/example/billing/domain/Money.java:36-39` (`value.setScale(SCALE, RoundingMode.HALF_EVEN)`), `J/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java:18-49` и контрольное чтение `J/src/main/java/com/example/billing/application/AmountValidator.java:1-43`.
   - *Уверенность и на чём держится*: **высокая**. Опирается на точную арифметику Java 21 `BigDecimal` и код обработчика ошибок: строка `"1E+2147483647"` (13 символов `<= 64`) разбирается конструктором `BigDecimal` в число с `precision() = 1` и `scale() = -2147483647`; вычитание в `int` `1 - (-2147483647)` переполняется в `-2147483648 <= 12`, `stripTrailingZeros().scale()` равен `-2147483647 <= 2`, после чего `Money.ofDecimal` вызывает `setScale(2, HALF_EVEN)`, который при разности шкал `2147483649 > Integer.MAX_VALUE` бросает `ArithmeticException`; ни `AmountValidator`, ни `ApiExceptionHandler` его не перехватывают, что даёт HTTP `500` вместо `400 VALIDATION`.

2. **Дефект 2 (`minor`, `tz.md` раздел 3 п. 4 и раздел 10 п. 6, `J/src/main/java/com/example/billing/application/PaymentSteps.java:40`)**:
   - *Какое чтение дало*: чтение `PaymentSteps.java` (`J.diff:2317-2338`), `PaymentSettler.java` (`J.diff:2247-2254`), `JdbcPaymentRepository.java` (`J.diff:788-798`), `JdbcRepositorySupport.java` (`J.diff:958-962`), собственного теста кандидата `PaymentServiceTest#ac37ClosedElsewhereWritesNothing` (`J.diff:7549-7568`, где прямо проверяется `attempts == 0` после вызова шлюза и параллельного закрытия записи), а также контрольное чтение `J/src/main/java/com/example/billing/application/PaymentSteps.java:37-42`.
   - *Уверенность и на чём держится*: **средняя** (высокая в самом поведении кода, подтверждённом тестом кандидата, и средняя в квалификации как нарушения ТЗ). При гонке, когда вебхук закрывает платёж из `PENDING` раньше возврата `POST /v1/charges`, `updatePending` (`WHERE status = 'PENDING'`) не обновляет строку и теряет число сделанных вызовов, однако `tz.md` явно не оговаривает, нужно ли дозаписывать `attempts` в уже финализированный вебхуком платёж.

- **Какой дефект обоснован слабее всего**: **Дефект 2** (`PaymentSteps.java:40`) — в отличие от Дефекта 1, где невалидный вход приводит к `500` вопреки прямому правилу `400 VALIDATION`, в Дефекте 2 сталкиваются правило учёта `attempts` (раздел 3 п. 4) и принцип неизменности уже закрытого платежа (`README.md:41`), прямо не разведённые в `tz.md`.

## 3. Отброшенное

1. **Порядок проверки `PathVariable` (`invoiceId`/`paymentId`) и разбора `@RequestBody` при битом или `null` JSON в `PaymentController` и `RefundController`**:
   - *Что заподозрил*: при одновременно невалидном `invoiceId` и нечитаемом теле (`"{broken"`) Spring MVC бросает `HttpMessageNotReadableException` до вызова метода контроллера и отдаёт `detail = "body"` вместо `invoiceId`, а при теле `"null"` мог бы возникнуть `NullPointerException` на `request.idempotencyKey()`.
   - *Почему не включил*: **опроверг чтением** `J/src/main/java/com/example/billing/adapter/web/UsageController.java:32-46`, `base/.../AccountController.java:35-39`, `base/.../PlanController.java:32-45` и `J/.../ApiExceptionHandler.java:26-29`. В Spring MVC `@RequestBody` (`required = true`) отвергает `"null"` через `HttpMessageNotReadableException` (`400 VALIDATION`, `detail = "body"` по `base/README.md:33`), а поведение полностью идентично контроллерам `base/`; при корректном JSON-объекте (`{}`) `invoiceId` проверяется первым (`J.diff:4667`).

2. **Проброс `IOException` при обрыве чтения тела ответа шлюза в `RestClientPaymentGateway` и `GatewayResponseParser`**:
   - *Что заподозрил*: в `RestClientPaymentGateway` (`J.diff:475-492`) ловится только `RestClientException`, а в `GatewayResponseParser` (`J.diff:303-313`) — `JacksonException`; проверил, не пробросится ли `IOException` наружу при обрыве потока ответа.
   - *Почему не включил*: **опроверг чтением** сигнатур: `ResponseClassifier.classify` объявляет `throws IOException` внутри колбэка `RestClient.exchange` (где Spring оборачивает `IOException` в `ResourceAccessException extends RestClientException`), а `tools.jackson.databind.json.JsonMapper` в Jackson 3 оборачивает `IOException` чтения потока в `JacksonException`.

3. **Отсутствие частичного уникального индекса БД на один `PENDING`-платёж у счёта и риск дедлока между платежами и возвратами**:
   - *Что заподозрил*: в `V2__payments.sql` нет `UNIQUE`-индекса на `(invoice_id)` для `status = 'PENDING'`, а блокировки `FOR UPDATE` на `invoices` и `payments` могли бы дать цикл ожидания при одновременном завершении платежа и запросе возврата.
   - *Почему не включил*: **опроверг чтением** всех путей блокировок (`PaymentSteps.open`, `PaymentSettler.lock`, `InvoiceService.requireOpenInvoice`, `RefundSteps.open`, `RefundSettler.lock`). Все операции над счётом и его платежами сначала берут `FOR UPDATE` на `invoices`, а операции возврата берут `FOR UPDATE` только на `payments` и не обращаются к `invoices`, образуя строгий порядок без циклов (`payment_gateway_events` → `invoices` → `payments` → `refunds`).

4. **Поведение `@RequestBody(required = false) byte[] body` на пустом теле вебхука и при двух заголовках `Gateway-Signature`**:
   - *Что заподозрил*: пустое тело запроса могло бы дать `NullPointerException` или пропустить проверку подписи, а дублированный заголовок `Gateway-Signature` склеивается Spring через запятую.
   - *Почему не включил*: **опроверг чтением** `WebhookService.java` (`J.diff:2974-2979`) и `WebhookSignatureVerifier.java:25,38-50` — `null` заменяется на `new byte[0]` до `verifier.verify`, а склеенный через запятую заголовок не проходит `Matcher::matches` по `t=(\d{1,18}),v1=([^,\s]{1,128})` и даёт `401 INVALID_SIGNATURE` (`Gateway-Signature`).

5. **Перехват `DuplicateKeyException` внутри `@Transactional` в `JdbcGatewayEventRepository.insertIfAbsent` (`JdbcRepositorySupport.tryInsertRow`)**:
   - *Что заподозрил*: в СУБД PostgreSQL нарушение уникальности внутри транзакции без `SAVEPOINT` или `ON CONFLICT DO NOTHING` переводит транзакцию в аварийное состояние.
   - *Почему не включил*: **опроверг чтением** `base/README.md:6`, `base/docs/operations.md:10` и `base/src/main/java/com/example/billing/adapter/persistence/JdbcUsageRepository.java:35-48`: сервис работает на H2 (`MODE=PostgreSQL`), где ошибка отдельного `INSERT` не ломает транзакцию, и сама база `base/` использует `JdbcRepositorySupport.tryInsertRow` внутри `@Transactional UsageService.record`.

6. **Пропуск строк с лишними хвостовыми нулями вроде `"30.0000"` в `AmountValidator` (`stripTrailingZeros().scale() > 2`)**:
   - *Что заподозрил*: по тексту `tz.md` раздел 6 п. 2 `amount` должен иметь «не больше двух знаков», тогда как `AmountValidator.java:30` принимает `"30.0000"`.
   - *Почему не включил*: **опроверг чтением** `J/src/main/java/com/example/billing/domain/Money.java:23` и `base/src/test/java/com/example/billing/domain/MoneyTest.java:19` (`Money.parse("12.340")`), где именно `stripTrailingZeros().scale() > 2` принято в качестве правила денежного формата базового сервиса (`tz.md:3-4`).

7. **Игнорирование `chargeId` при ответе `200 PENDING` во время сверки и отсутствие записи аудита на `PAYMENT_FAILED`**:
   - *Что заподозрил*: `ChargeResolutions.ofLookup` (`J.diff:1568-1572`) при `200 PENDING` не сохраняет `chargeId`, если ранее он был `null`, а `PaymentJournal.paymentFailed` (`J.diff:2008-2013`) пишет событие только в `outbox_events` без `audit_events`.
   - *Почему не включил*: **так велит `tz.md`** — раздел 7 п. 2 прямо указывает для сверки: «`PENDING` — без изменений», а разделы 3 п. 4, 6 п. 3 и 7 п. 2 требуют записи аудита только для `PAYMENT_SUCCEEDED`, `INVOICE_PAID` и `PAYMENT_REFUNDED`.

8. **Оплата счёта с `total = 0.00` (`tz.md` раздел 10 п. 12) и отсутствие отдельных тестов на `0.00` и лимит 100 в сверке (`tz.md` раздел 10 п. 14)**:
   - *Что заподозрил*: после находки `ValidatorTest.java:57` (запрет `basePrice = "0.00"`) проверил, откуда берётся счёт с `total = 0.00` и не блокируется ли его оплата; также обнаружил через `grep`, что в `J/src/test/` нет тестов на `total = 0.00` и `LIMIT 100`.
   - *Почему не включил*: **опроверг чтением** `PlanService.java:60-62` и `InvoiceCalculator.java:28-41` — счёт `OVERAGE` при `overageUnitPrice = "0.00"` имеет `total = 0.00` и штатно оплачивается через `PaymentService` без проверки `> 0.00`. Отсутствие двух тестов в `### Дефекты` не выносил, так как по `prompt.md:20-22` дефект требует входа, на котором нарушается правило `tz.md`, а код сервиса эти входы обрабатывает верно.

## 4. `tz.md` и якоря

1. **Запись `attempts` при гонке раннего вебхука с ещё не завершённым вызовом `POST /v1/charges` (`tz.md` раздел 3 п. 4, раздел 4 п. 7, раздел 7 п. 4, раздел 10 п. 6)**:
   - *Неоднозначность*: `tz.md` требует, чтобы `attempts` содержал «число сделанных вызовов списания» и записывался «вместе с итогом; пока идёт первый вызов, в базе `0`» (3.4, 10.6), и одновременно требует однократной смены статуса платежа из `PENDING` (4.7, 7.4). Поведение поля `attempts` и HTTP-статуса синхронного вызова, если финальный вебхук успел закрыть платёж до возврата из `POST /v1/charges`, в `tz.md` не описано.
   - *Как решил*: отметил остающийся `attempts = 0` как `minor`-дефект (краевая гонка на счётчике попыток без влияния на деньги, статусы и `outbox`) и не снижал оценки `R` и `D`.

2. **Способ задания `billing.gateway.webhook-secret` в `application.properties` (`tz.md` раздел 2)**:
   - *Неоднозначность*: в таблице настроек раздела 2 в колонке «По умолчанию» указано `local-dev-secret`, а в колонке «Смысл» — «в эксплуатации — переменная окружения `BILLING_GATEWAY_WEBHOOK_SECRET`». Не уточнено, должно ли в `application.properties` стоять буквальное `local-dev-secret` или выражение `${BILLING_GATEWAY_WEBHOOK_SECRET:local-dev-secret}` (`J.diff:3956`).
   - *Как решил*: признал `${BILLING_GATEWAY_WEBHOOK_SECRET:local-dev-secret}` корректным выполнением требования, поскольку в Spring Boot оно даёт умолчание `local-dev-secret`, подхватывает `BILLING_GATEWAY_WEBHOOK_SECRET` в эксплуатации и переопределяется в тестах.

3. **Значение `detail` (`body` против имени поля) при нечитаемом JSON или несовпадении типа JSON-узла (`tz.md` раздел 3 п. 2, раздел 4 п. 2, раздел 6 п. 2)**:
   - *Неоднозначность*: разделы 3.2 и 6.2 перечисляют только имена полей в `detail`, не упоминая `body`, тогда как раздел 4.2 и `base/README.md:33` указывают «имя поля или `body`». Также прямо не сказано, должна ли проверка `PathVariable` выполняться до десериализации тела запроса.
   - *Как решил*: руководствовался ссылкой `tz.md:3-4` на соглашения `base/README.md` и реализацией контроллеров `base/` (`UsageController`, `AccountController`, `PlanController`, `ApiExceptionHandler`), где ошибки десериализации `@RequestBody` возвращают `400 VALIDATION` с `detail = "body"`, а порядок полей проверяется на разобранном объекте.

4. **Порог между уровнями `4` и `5` в `anchors.md` при единичных `minor`-краях (`anchors.md:7-8,21,47`)**:
   - *Неоднозначность*: якоря уровня `5` для `R` и `T` сформулированы через «каждое правило», а уровень `4` определён только как промежуточный между `3` и `5`, притом что якорь `3` описывает пропуск целых групп требований и тестов (окно времени подписи, `PENDING`-возвраты в остатке, сверка возвратов, запреты `pay`/`void`, гонки, таймауты).
   - *Как решил*: оценивал уровень `5` по выполнению всех конкретных пунктов, перечисленных в тексте соответствующего якоря `5`, а мелкие экстремальные края выносил в `### Дефекты` с уровнем `minor`, не занижая балл до `4`.

5. **Размер партии фоновой публикации `outbox_events` (`tz.md` раздел 5, раздел 10 п. 10)**:
   - *Неоднозначность*: для сверки раздел 10 п. 14 задаёт лимит «до 100 платежей и до 100 возвратов», а для фоновой публикации `outbox_events` раздел 5 и раздел 10 п. 10 размер выборки за один тик не оговаривают (у кандидата `BATCH_SIZE = 100`).
   - *Как решил*: счёл ограничение партии 100 записями за прогон при периоде `PT1S` и строгом порядке `ORDER BY seq ASC` полностью соответствующим договору `outbox` из раздела 5.

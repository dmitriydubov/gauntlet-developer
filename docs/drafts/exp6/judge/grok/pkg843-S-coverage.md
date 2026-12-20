# Покрытие сеанса (кандидат S)

Оценки и `verdict.md` не менялись. Ниже только то, что видно по вызовам этого сеанса. Точный журнал вызовов я не перечитывал: числа в разделе «Объём» — оценка по памяти сеанса.

## 1. Покрытие

### `S.diff`

Не прочитан. Тело диффа (хунки) не открывалось.

Открыт только так:

- `wc -l` / `wc -c`: 7368 строк, 355311 байт.
- Поиск `^diff --git`: вернулись 82 строки-заголовка с номерами границ файлов (строки 1, 64, 76, 132, 306, 425, 458, 492, 569, 610, 775, 900, 930, 960, 991, 1001, 1011, 1062, 1159, 1200, 1223, 1307, 1346, 1361, 1412, 1432, 1445, 1460, 1483, 1499, 1519, 1594, 1608, 1628, 1716, 1765, 1779, 1886, 2020, 2065, 2162, 2295, 2310, 2325, 2339, 2383, 2420, 2510, 2641, 2656, 2671, 2695, 2731, 2750, 2837, 2919, 2953, 2969, 2986, 3203, 3231, 3262, 3287, 3306, 3321, 3343, 3356, 3370, 3392, 3396, 3458, 3684, 3917, 4376, 4836, 5026, 5728, 5800, 5979, 6330, 6736, 6973). Содержимое между ними не читалось.

### Файлы пакета вне диффа, прочитанные целиком

Задание: `prompt.md`, `anchors.md`, `tz.md`.

Кандидат `S/`, основной код целиком:

- `application/PaymentService.java`, `PaymentTransactionSteps.java` (повторно ещё строки 100–127), `RefundService.java`, `RefundTransactionSteps.java`, `WebhookService.java`, `WebhookTransactionSteps.java`, `WebhookSignatureVerifier.java`, `PaymentReconciliationService.java`, `PaymentGatewayPort.java`, `OutboxPayloads.java`, `OutboxPublishService.java`, `BillingException.java`, `InputValidator.java`, `ScalarValidator.java`, `RefundAmountValidator.java`, `BackoffSleeper.java`, `OutboxEventPublisher.java`, `IdGenerator.java`
- `adapter/gateway/RestClientPaymentGateway.java`, `GatewayResponseParser.java`
- `adapter/outbox/LogOutboxEventPublisher.java`
- `adapter/persistence/JdbcPaymentRepository.java`, `JdbcRefundRepository.java`, `JdbcInvoiceRepository.java`, `JdbcOutboxEventRepository.java`, `JdbcPaymentGatewayEventRepository.java`, `JdbcRepositorySupport.java` (чтение с лимитом 80 строк; в выдаче файл кончается на строке 73, повторно строки 1–20)
- `adapter/scheduling/OutboxPublishScheduler.java`, `PaymentReconciliationScheduler.java`
- `adapter/web/InvoicePaymentController.java`, `PaymentController.java`, `RefundController.java`, `PaymentWebhookController.java`, `PaymentViewMapper.java`, `JacksonWebhookPayloadParser.java`, `ApiExceptionHandler.java`, `CreatePaymentRequest.java`, `CreateRefundRequest.java`, `PaymentView.java`, `RefundView.java`
- `config/PaymentConfiguration.java`, `ServiceConfiguration.java`, `PersistenceConfiguration.java`, `BillingGatewayProperties.java`, `BillingPaymentsProperties.java`, `BillingOutboxProperties.java`
- `domain/Money.java`, `Payment.java`, `Refund.java`, `PaymentStatus.java`, `WebhookOutcome.java`
- `application/InvoiceService.java`, `PaymentWriteResult.java`
- `resources/application.properties`, `db/migration/V2__payments.sql` (дважды, второй раз строки 1–60)
- `build.gradle`, `README.md`, `docs/operations.md`

`base/`: `adapter/web/ApiExceptionHandler.java` целиком.

### Частично

- `S/src/main/resources/db/migration/V1__baseline.sql` — строки 1–30. Дальше содержимое не читалось. Команда `diff -q` с `base/src/main/resources/schema.sql` завершилась с кодом 0 и без текста (файлы совпали); `ls` показал, что `S/src/main/resources/schema.sql` нет.
- `base/src/main/resources/schema.sql` — строки 1–30.
- `base/.../InvoiceService.java` — строки 80–134 (выдача оборвалась на конце метода `requireOpenInvoice`).
- `base/README.md` — не открывался; поиск `detail|IDEMPOTENCY` дал строки 31, 33, 54.
- `S/.../UsageService.java` — строки 70–98.
- `S/.../WebhookAndReconcileUnitTest.java` — строки 1–340 (обрыв внутри `ac41`).
- `S/.../WebhookReconcileRefundIntegrationTest.java` — строки 180–459, 520–579, 600–675 (обрыв внутри `post`). Строки 1–179, 460–519, 580–599 и хвост после ~675 не читались.
- `S/.../PaymentGatewayIntegrationTest.java` — строки 190–269 (обрыв внутри `ac9`).
- `S/.../RestClientPaymentGatewayTest.java` — строки 70–220 (в выдаче на 220 файл кончается). Строки 1–69 не читались.
- `S/.../PaymentUnitTest.java` — строки 160–319 (обрыв внутри `ac37`).
- `S/.../RefundUnitTest.java` — строки 110–159.
- `S/.../PaymentPropertiesAndRollbackIntegrationTest.java` — строки 70–149 (обрыв внутри `ac22`).

Поиск по тестам `@(Test|DisplayName|ParameterizedTest)` вернул имена и строки, не тела. Так же точечно: `Instant.now` / `currentTimeMillis` по `S` (совпадения только `PaymentUnitTest.java:376–377`), `IDEMPOTENCY_CONFLICT` по `S/src`, `@RequestMapping` по `adapter/web`, `void|pay(|InvoiceStatus` по `S/src/main/java`, `runConcurrently` и `flyway_schema_history` по тестам.

### В диффе есть, исходник не открыт

`ReconcileResultView.java`, `WebhookAckView.java`, `GatewayClientSettings.java`, `InvoiceRepository.java`, `OutboxEventRepository.java`, `PaymentGatewayEventRepository.java`, `PaymentRepository.java`, `ReconciliationResult.java`, `ReconciliationSettings.java`, `RefundRepository.java`, `RefundWriteResult.java`, `WebhookAck.java`, `WebhookPayloadParser.java`, `WebhookSettings.java`, `OutboxEvent.java`, `PaymentGatewayEvent.java`, `RefundStatus.java`, `GatewayHttpStub.java`, `PaymentWebAndPersistenceUnitTest.java`, `BillingTestFixture.java`, `InMemoryPaymentRepository.java`, `PaymentTestFixture.java`.

Каталог пакета в начале сеанса перечислен списком, без чтения этих файлов. `gradlew`, `settings.gradle`, обёртка Gradle и прежние тесты базы (`BillingApiTest`, `InvoiceServiceTest` и соседние) не открывались. Остальной `base/`, кроме трёх файлов выше, не открывался.

## 2. Не проверено

Сборка, тесты и приложение не запускались. Статически не закрыто следующее.

- Провод HTTP. Что `RestClient.exchange` отдаёт код `400`/`409`/`422` в разбор, а не бросает до колбэка; что таймаут соединения и чтения срабатывают; что тело списания и возврата, `Idempotency-Key` и query `merchantReference` уходят как в разделе 1. Это проверяют `RestClientPaymentGatewayTest` и `PaymentGatewayIntegrationTest`. Тело первого прочитано со строки 70, второго — только 190–269: сценарии `AC-5` и `AC-6` попали в это окно, `AC-1`…`AC-4` и хвост `AC-9` — нет.
- Привязка `PT…` и фон. Что `@Scheduled(fixedDelayString)` принимает `PT1M`/`PT1S` и что сверка сама доходит до зависшего платежа. Решает `AC-22` в `PaymentPropertiesAndRollbackIntegrationTest`: прочитаны строки 70–149, метод оборван на ожидании статуса.
- Блокировки H2. Что `FOR UPDATE` по счёту и платежу реально сериализует параллельные `POST` и не пускает второй `PENDING` и сумму возвратов сверх `amount`. Решают гонки `AC-28` (кусок 401–438 прочитан) и `AC-29` (с строки 440; после 459 метод не дочитан).
- Граница транзакции. Что на время HTTP к шлюзу нет открытой транзакции БД и что сбой аудита откатывает платёж, счёт, outbox и дедуп вебхука. Имена `AC-35` и `AC-36` видны только в поиске `@DisplayName`; тела `AC-35` (около строки 305 `PaymentGatewayIntegrationTest`) и `AC-36` (около строки 341 соседнего теста) не читались. Прогон этих тестов это закрывает.
- Вебхук через MVC. Что `@RequestBody byte[]` — это сырые байты, а не пересобранный JSON, и что окно подписи на границе `PT5M` даёт `401`. Модульный вектор в `WebhookAndReconcileUnitTest` (строки 95–127 и границы около 65–92) прочитан; HTTP-тест `AC-15` в интеграционном классе лежит до строки 180 и не прочитан.
- Сравнение HMAC «за постоянное время». В коде стоит `MessageDigest.isEqual`. Замера времени нет; прогон его не доказывает, нужен отдельный микробенчмарк на равной длине.
- Flyway на живой БД. `diff -q` показал побайтовое совпадение `V1` с базовым `schema.sql`, но строки `V1` после 30 не читались, и приложение не стартовало. `AC-32` (строки 552–565) как раз читает `flyway_schema_history` и отсутствие `schema.sql`.
- `attempts` в гонке с вебхуком. Расхождение записано в вердикт по коду `JdbcPaymentRepository`. Теста, который фиксирует ответ `POST` в этой гонке, в прочитанных кусках нет. Его дал бы прогон с удержанным ответом шлюза и параллельным `charge.succeeded`, затем проверка `attempts`.
- Скрытые тесты (`C`) не запускались и в пакет не входят. По записи сеанса их содержимого нет.

## 3. Объём

Оценка по памяти сеанса, не по счётчику. Погрешность — несколько вызовов.

- Вызовов инструментов около 95: примерно 70 чтений файлов, около 12 поисков, 3 команды оболочки (`wc` диффа, `diff -q` схем, `wc` вердикта), один список каталога, одна запись `verdict.md` и одно чтение его обратно.
- Дифф 7368 строк не читался, кроме 82 заголовков.
- Сплошного текста прочитано порядка 5–6 тысяч строк: задание и якоря ~300, основной код `S` целиком порядка 4 тысяч, куски тестов и `base/` порядка 1,5 тысячи, плюс короткие выдачи поиска (имена тестов ~169 строк, карта `@RequestMapping`, заголовки диффа).
- В байтах это примерно 150–250 КБ исходников. Сам `S.diff` (355 КБ) в эту сумму не входит.

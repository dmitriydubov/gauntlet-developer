# Покрытие сеанса

Оценки и `verdict.md` не менялись. Счётчик вызовов в журнале не вёлся: числа ниже восстановлены по истории сеанса.

## 1. Покрытие

Кандидат один: `G.diff` (9414 строк, `wc -l`).

### `G.diff`

Прочитан частично, пятью вызовами `read_file`:

- строки 1–700
- строки 700–1399
- строки 1400–2199
- строки 2190–3089 (перекрытие с предыдущим куском)
- строки 3090–4039

Строки 4040–9414 диффа не открывались. Это хвост тестов: со `SourceRulesTest` (дифф начинается около строки 4019, в последнем куске видны только импорты) и дальше `GatewayStub`, `RestClientPaymentGatewayTest`, API-тесты платежей, вебхука, сверки, возвратов и модульные тесты сервисов до `GatewayClientConfigurationTest`.

Индекс `diff --git` снят командой `rg` по `G.diff`. Вывод обрезан («first/last», около 19,6 КБ из 24,6 КБ): видны имена с `README.md` до оборванного пути `RefundOpening.java`, затем с `OutboxMessage.java` до `GatewayClientConfigurationTest.java`. Середина списка имён в этом выводе отсутствует. Тела этих серединых файлов попали в чтение диффа 2190–4039, тела тестов после строки 4039 — нет.

В прочитанном куске диффа целиком видны новые производственные файлы задачи (шлюз, платежи, возвраты, вебхук, сверка, outbox, миграция `V2`, `application.properties`, правки `README.md`, `docs/operations.md`, `InvoiceService`, `ApiExceptionHandler`). Это текст диффа, не отдельные открытия файлов.

### Файлы вне диффа

`base/` открыт только `base/build.gradle` (файл короткий, вызов с limit 80 показал его до конца, включая `apply from: 'gauntlet/gauntlet.gradle'`). Исходники, тесты, `schema.sql` и документы базы отдельно не открывались; неизменённый код базы виден лишь как контекст диффа.

Корень пакета: `list_dir` один раз. Поддеревья свёрнуты счётчиками (`adapter/web` 22 файла, `domain` 37 и т.д.), пофайлово не перечислялись.

Открыты целиком (выдача дошла до конца файла):

- `prompt.md`, `tz.md`, `anchors.md`
- `G/src/main/java/com/example/billing/domain/Money.java`
- `G/src/main/java/com/example/billing/application/InputValidator.java`
- `G/src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java`
- `G/src/main/java/com/example/billing/application/WebhookSignatureVerifier.java`
- `G/src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java`
- `G/src/main/java/com/example/billing/application/PendingTransition.java`
- `G/src/main/java/com/example/billing/application/AmountValidator.java`
- `G/src/main/java/com/example/billing/application/RefundOpening.java`
- `G/src/main/java/com/example/billing/application/ChargeVerdicts.java`
- `G/src/main/java/com/example/billing/domain/PaymentCalculator.java`
- `G/src/main/java/com/example/billing/application/WebhookEventValidator.java`
- `G/src/main/java/com/example/billing/application/WebhookProcessing.java`
- `G/src/main/java/com/example/billing/application/PaymentSettlement.java`
- `G/src/main/java/com/example/billing/application/RefundSettlement.java`
- `G/src/main/java/com/example/billing/application/StuckRecordReconciliation.java`
- `G/src/main/java/com/example/billing/config/PersistenceConfiguration.java`
- `G/src/main/java/com/example/billing/adapter/web/PaymentController.java`
- `G/src/main/resources/application.properties`
- `G/src/main/resources/db/migration/V2__payments.sql`
- `G/docs/operations.md` (limit 160, в выдаче строки 1–84 и конец)
- `G/build.gradle`
- `G/src/test/java/com/example/billing/SourceRulesTest.java`
- `G/src/test/java/com/example/billing/adapter/web/TestClockConfiguration.java`
- `verdict.md` (после записи, для сверки)

Открыты частично:

- `G/src/main/java/com/example/billing/application/InvoiceService.java` — строки 60–137. Строки 1–59 с диска не читались (куски конструктора есть только в диффе).
- `G/src/main/java/com/example/billing/adapter/gateway/GatewayResponseReader.java` — строки 15–39 и 50–106. Строки 1–14 с диска нет; весь файл есть в диффе.
- `G/src/main/java/com/example/billing/application/PaymentService.java` — строки 20–32.
- `G/src/main/java/com/example/billing/application/GatewayRetry.java` — строки 18–37.
- `G/src/main/java/com/example/billing/config/GatewayClientConfiguration.java` — строки 20–39.
- `G/src/main/java/com/example/billing/application/ReconciliationService.java` — строки 14–19 и 28–47.
- `G/README.md` — строки 30–79. Начало и возможный хвост после 79 с диска не читались (правки начала есть в диффе).
- `G/src/test/java/com/example/billing/application/WebhookSignatureVerifierTest.java` — строки 50–139.
- `G/src/test/java/com/example/billing/adapter/web/PaymentApiTest.java` — строки 140–219.
- `G/src/test/java/com/example/billing/adapter/web/OutboxApiTest.java` — строки 90–127.
- `G/src/test/java/com/example/billing/adapter/web/RefundApiTest.java` — строки 60–109.
- `G/src/test/java/com/example/billing/application/PaymentServiceTest.java` — строки 90–119.
- `G/src/test/java/com/example/billing/adapter/web/WebhookApiTest.java` — строки 65–74.
- `G/src/test/java/com/example/billing/adapter/web/PaymentConcurrencyApiTest.java` — строки 38–47.
- `G/src/test/java/com/example/billing/adapter/web/PaymentRetryApiTest.java` — строки 20–37.

Только grep, файл не открывался:

- `G/src/main/resources/db/migration/V1__baseline.sql` — совпадения `CREATE TABLE` / `REFERENCES` на строках 1, 12, 20, 22, 23, 34, 36, 47, 49, 50, 64, 66, 75. Первый grep по `FOREIGN KEY` совпадений не дал.
- `G/src/test/java/com/example/billing/adapter/web/PaymentApi.java` — три строки про `openInvoice` и сумму 120.50.
- Поиск `Instant.now` / `System.currentTimeMillis` по `G/src`: совпадений нет, файлы по одному не открывались.
- `@DisplayName` по `G/src/test`: около 147 строк имён тестов, тела не читались, кроме срезов выше.
- Поиск нулевой суммы, `CONCURRENT_MODIFICATION`, `JsonMapper`, `schema.sql` / `flyway` — только совпадения.

Не открывались: приёмочные `.feature` и их Java, `settings.gradle`, wrapper Gradle, прочие тесты из непрочитанного хвоста диффа, любой файл вне каталога пакета.

## 2. Не проверено

Сборка, тесты и сервер не запускались. Ниже то, что по коду не доказывается без прогона.

- Раздел 1 и таймауты раздела 2. По коду видны пути `RestClient`, разбор кодов и `ResourceAccessException`. Не проверено, что `exchangeForRequiredValue` отдаёт тело при `4xx`/`5xx`, а не бросает исключение раньше классификатора, и что connect/read timeout совпадают с `PT1S`/`PT2S`. Это закрыли бы `RestClientPaymentGatewayTest`, `PaymentRetryApiTest`, `PaymentClosedPortApiTest` (тела почти не читались; у retry с диска видны только строки 20–37).
- `@Scheduled` со строками `PT1S` и `PT1M`. В тексте аннотации длительность есть; что Spring принимает ISO-8601, а не миллисекунды, статически не видно. Решил бы запуск `ReconciliationScheduleApiTest` и `PaymentJobsTest` (файлы не открывались, только `@DisplayName` через grep).
- Раздел 9. В диффе `V1` помечен как rename со similarity 100%, `V2` прочитан, `schema.sql` с диска не открывался. Что после старта в `flyway_schema_history` лежат успешные версии 1 и 2 и что стартера Flyway хватает для H2, не запускалось. Это утверждения в `OutboxApiTest` строки 101–114; сам тест не выполнялся.
- Гонки разделов 3, 4 и 6. Блокировка `FOR UPDATE` и условный `UPDATE ... status = 'PENDING'` прочитаны. Не проверено поведение H2: ждёт ли вторая транзакция, не рвёт ли пойманный `DuplicateKeyException` транзакцию вебхука, не теряется ли `attempts`, если вебхук закрыл платёж раньше синхронного ответа. Это `PaymentConcurrencyApiTest` (с диска строки 38–47, не тело гонки) и `PaymentInFlightApiTest` (не открыт).
- Раздел 5, одна транзакция outbox. Вызовы журнала стоят внутри `@Transactional` у `PaymentSettlement` / `RefundSettlement` / `WebhookProcessing`. Откат при сбое записи `INVOICE_PAID` не прогонялся. Это `PaymentRollbackApiTest` (не открыт, есть только имя в grep).
- Уточнение 10.13. Обработчик `ConcurrencyFailureException` и `QueryTimeoutException` прочитан. Что блокировка строки на HTTP даёт `409` и `detail=transaction`, не запускалось. Это `LockTimeoutApiTest` (не открыт).
- Уточнение 10.12. Отдельного теста счёта `total = 0.00` в просмотренных кусках и в grep по платёжным тестам нет. Прогон не добавил бы доказательства, пока такого теста нет; его пришлось бы написать: `POST /payments` по счёту с нулевым `total` и проверить тело списания `"0.00"`.
- Сравнение подписи «за постоянное время». В коде `MessageDigest.isEqual`. Длительность от длины `v1` измерением не проверялась. `WebhookSignatureVerifierTest` с диска — строки 50–139, не весь файл и не прогон.
- `build.gradle` и у базы, и у G заканчивается на `apply from: 'gauntlet/gauntlet.gradle'`. Каталога `gauntlet/` в пакете при `list_dir` не было. Собирается ли проект, не проверялось.
- Скрытые тесты и балл `C` не считались: так задано в `prompt.md`.

## 3. Объём

Точного счётчика в сеансе нет. По шагам истории получается около 76 вызовов инструментов, плюс эта запись `coverage.md`.

Состав оценки такой:

- 1 `list_dir` корня пакета
- 1 команда оболочки: `wc -l G.diff` и `rg "^diff --git"` (вывод обрезан посередине)
- 5 чтений `G.diff` (диапазоны в разделе 1)
- около 40 чтений файлов проекта, `base/build.gradle`, `prompt.md`, `tz.md`, `anchors.md` и повторное чтение `verdict.md`
- около 18 `grep` (имена тестов, `Instant.now`, нулевые суммы, Flyway, `V1`, Jackson)
- 1 запись `verdict.md`

Прочитанный объём, грубо, без точного подсчёта строк по журналу:

- дифф: строки 1–4039 из 9414, то есть около 43% файла; хвост 4040–9414 не читался
- `tz.md` целиком (196 строк по выдаче), `anchors.md` целиком, `prompt.md` целиком
- прямые чтения исходников и срезов тестов из раздела 1, с повторами одних и тех же мест (`GatewayResponseReader`, `InvoiceService`, `ReconciliationService`) ради номеров строк; оценка 3–4 тысячи строк вместе с повторами
- grep `@DisplayName` — около 147 строк совпадений, не полные файлы тестов

Итог ревью опирается на производственный код в первой половине диффа и на точечные файлы. Большая часть тестов кандидата просмотрена по именам, не по телу.

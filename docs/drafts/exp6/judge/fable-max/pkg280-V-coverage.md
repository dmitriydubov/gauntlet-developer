# Покрытие сеанса: пакет `pkg280`, кандидат `V`

Источник — история моих чтений и команд в этом сеансе. Оценки и дефекты не менял, `verdict.md` после сдачи не трогал.

## 1. Покрытие

### `V.diff` — прочитан частично

В диффе 7 859 строк и 86 записей о файлах. Напрямую из диффа прочитаны строки 1–140, 1400–1540, 2688–2745 и 6279–6410: 471 строка, около 6 %. Заголовки всех 86 записей (`diff --git`, `new file`, `rename`) вывел одним `grep`: записей `deleted file` нет, переименование одно (`schema.sql` → `V1__baseline.sql`). Остальное содержимое диффа читал не из него, а из файлов `V/`. Совпадение `V.diff` с разницей между `base/` и `V/` не проверял: патч не применял, полный `diff -r` не делал.

Чем закрыта каждая запись диффа, кроме тестов:

| Записи диффа | Как прочитано |
|---|---|
| `README.md`, `build.gradle`, `docs/operations.md`, `risk-waivers.txt` | из диффа целиком (строки 1–139); `README.md`, `docs/operations.md` и `risk-waivers.txt` ещё и из `V/` целиком; `V/build.gradle` отдельно не открывал, был только `grep` без совпадений |
| 54 новых файла `src/main/java` (`adapter/gateway`, `adapter/outbox`, `adapter/scheduling`, новые классы `adapter/persistence`, `adapter/web`, `application`, `config`, `domain`) | из `V/` целиком, каждый |
| `BillingException.java` | фрагмент диффа (1400–1422) и файл `V/` целиком |
| `InvoiceRepository.java` | фрагмент диффа (1443–1462) и `diff` файла базы с `V/` |
| `InvoiceService.java` | фрагмент диффа (1463–1537), строки 86–147 файла `V/`; файл базы целиком |
| `ScalarValidator.java` | фрагмент диффа (2688–2742), строки 40–64 файла `V/`; файл базы целиком |
| `JdbcInvoiceRepository.java` | `diff` файла базы с `V/` (все отличия), строки 36–50 и 86–104 файла `V/`; файл базы целиком; фрагмент диффа напрямую не читал |
| `ApiExceptionHandler.java`, `application.properties` | файлы `V/` целиком; фрагменты диффа напрямую не читал |
| `ServiceConfiguration.java` | `diff` файла базы с `V/` (три добавленные строки); файл базы целиком; фрагмент диффа не читал |
| `schema.sql` → `V1__baseline.sql` | `diff` с `base/src/main/resources/schema.sql`: отличий нет; файл базы целиком |
| `V2__payments.sql` | из `V/` целиком |

Тесты, 18 записей диффа:

| Файл теста | Прочитано | Не прочитано |
|---|---|---|
| `ArchitectureAndClockTest`, `HttpPaymentGatewayTest`, `MutableTestClock`, `PaymentIntegrationTestConfig`, `PaymentIntegrationTestSupport`, `StubGatewayServer`, `PaymentTestFixture` | из `V/` целиком | — |
| `PaymentGatewayIntegrationTest` | целиком: строки 1–35 — из начала обрезанного вывода, 36–498 — чтением | — |
| `BillingTestFixture` | фрагменты диффа (6279–6408) | сам файл в `V/` и в `base/` не открывал |
| `PaymentConcurrencyIntegrationTest` | 36–273 | 1–35 |
| `PaymentPropertiesAndTimeoutsIntegrationTest` | 30–189 | 1–29 |
| `PaymentRollbackIntegrationTest` | 28–139 | 1–27 |
| `PaymentSchedulingIntegrationTest` | 28–89 | 1–27 |
| `PaymentSingleAttemptIntegrationTest` | 28–78 | 1–27 |
| `WebhookAndReconcileIntegrationTest` | 38–531 | 1–37 |
| `PaymentServiceTest` | 30–441 | 1–29 и 442 |
| `RefundServiceTest` | 28–232 | 1–27 |
| `WebhookAndReconcileUnitTest` | 44–414 | 1–43 |

В непрочитанных началах девяти файлов, судя по продолжению, пакет, импорты и аннотации класса; самих строк не видел (всего 282 строки). Имена тестов и `@DisplayName` в трёх модульных классах дополнительно вывел через `grep`.

### Вне диффа

Документы пакета: `prompt.md`, `tz.md`, `anchors.md` — целиком.

`base/`, целиком 21 файл: `README.md`, `docs/operations.md`, `build.gradle`, `src/main/resources/application.properties`, `schema.sql`; `application/`: `InvoiceService`, `InvoiceRepository`, `BillingException`, `ScalarValidator`, `InputValidator`, `AuditService`, `IdGenerator`; `adapter/persistence/`: `JdbcInvoiceRepository`, `JdbcRepositorySupport`, `JdbcAuditEventRepository`; `adapter/web/`: `ApiExceptionHandler`, `InvoiceController`; `config/`: `PersistenceConfiguration`, `ServiceConfiguration`; `domain/`: `Money`, `Invoice`.

`base/`, только строки из `grep` или сравнение без чтения: `UsageService.java` (строки 57 и 94), `UsageServiceTest.java` (42 и 91); семь старых тестовых классов и каталог тестов `domain` сравнил с `V/` через `diff -q` — отличий нет; в `BillingApiTest` и `InvoiceServiceTest` искал `DisplayName` — совпадений нет.

`V/` вне диффа: `BillingApplication.java` целиком; `InvoiceController.java` и `PersistenceConfiguration.java` сравнил с базой через `diff` — совпадают. Из остальных неизменённых файлов видел только строки, попавшие в `grep`: `PersistenceConfiguration.java:32`, `JdbcPlanRepository.java:58`, `InputValidator.java:44`, `UsageService.java:57,94`, отдельные строки `ValidatorTest`, `PlanAndAccountServiceTest`, `SubscriptionPolicyTest`, `MoneyTest`, `UsageServiceTest`. Списки файлов `base/` и `V/` с числом строк вывел через `find` и `wc -l`.

Не открывал ни в `base/`, ни в `V/`: `AccountService`, `PlanService`, `SubscriptionService`, `UsageService` (кроме двух строк), прочие порты и JDBC-репозитории, остальные контроллеры, `ApiViews`, `BillingViewMapper`, `ViewMapper`, `InvoiceCalculator`, `SubscriptionPolicy` и прочие типы `domain`, содержимое старых тестов, `settings.gradle`, файлы Gradle wrapper, `.gitignore`, `.gitattributes`.

### Прочие команды

Поиски `grep` по `V/`: `IDEMPOTENCY_CONFLICT`; обращения к часам, `sleep`, `@Transactional`, `catch`, `TODO` в `src/main`; `@Disabled`, `@Ignore`, `assume` в тестах; счётчики `@Tag` и `@DisplayName`; признаки тестов на предел 100, нулевую сумму, запросы статуса, `OutboxPayloadCodec`, `PaymentPolicy`; проверки тела и строки запроса к шлюзу в тестах; `aggregate_id`, `created_at`, `detail` в документах; `TaskScheduler` и `spring.task`. HMAC тестового вектора пересчитал своим скриптом на Python, код проекта не запускал: значение совпало.

Один `grep` искал в `V/` имена моделей и инструментов: совпадений 0. Задание этого не требовало и просило не угадывать автора; на оценки поиск не повлиял.

Вне пакета файлов не открывал. Один длинный вывод команды среда сохранила в файл вне пакета (`…/tool-results/bwm298ujv.txt`); его не открывал, нужные строки перечитал из пакета. `ls -la` корня пакета показал строку `..`; содержимое родительского каталога не выводил. Инструкции репозиториев (`CLAUDE.md`) и фоновые реплики координатора были в контексте сеанса с запуска — это не мои чтения.

Запись в пакет: `verdict.md` (один `Write`, три дозаписи, одна правка ссылки на файл до сдачи) и этот `coverage.md`.

## 2. Не проверено

Сборку, тесты и приложение не запускал. Чтением кода нельзя подтвердить:

| Правило `tz.md` | Что не подтверждено | Что решило бы |
|---|---|---|
| все | код и тесты компилируются: имена API Jackson 3, `JdkClientHttpRequestFactory`, `RestClient.exchange` | `./gradlew compileJava compileTestJava` |
| 9 | `spring-boot-starter-flyway` есть в BOM сборки, Flyway стартует, в `flyway_schema_history` версии `1` и `2` | тест `verifiesFlywayMigrationHistoryAndDisabledSqlInit` или запуск приложения и запрос к таблице |
| 3.3, 4.3, 4.7, 6.5, 7.4 | поведение H2 под параллельными запросами: `SELECT … FOR UPDATE` после ожидания отдаёт свежую строку; вторая вставка того же `eventId` ждёт и получает нарушение уникальности, а не таймаут | три теста `PaymentConcurrencyIntegrationTest`, несколько прогонов; скрытые тесты гонок |
| 1, 2 | таймауты соединения и ответа срабатывают; таймаут и отказ соединения доходят до адаптера как `RestClientException`; обрыв соединения посреди ответа | `PaymentPropertiesAndTimeoutsIntegrationTest`, `HttpPaymentGatewayTest`; для обрыва — тест с заглушкой, закрывающей сокет после приёма запроса (у кандидата такого нет) |
| 1.1–1.4 | вид запросов на проводе: `Content-Type` без `charset`, `Idempotency-Key`, тело, строка запроса | списание — тест AC-1 в `PaymentGatewayIntegrationTest`; возврат и запросы статуса — новый тест с записью запроса заглушкой или скрытые тесты |
| 3.3, 7.4 | транзакции у бинов из `@Bean` действительно открываются и закрываются, шлюз вызывается вне них | тест AC-35 с `GatewayTxMonitor` |
| 3.4, 10.6 | гонка вебхука с синхронным ответом (дефект 2) выведена из кода, не воспроизведена | тест: заглушка шлюза шлёт вебхук до ответа на `POST /v1/charges`, затем проверка `attempts` |
| 4.1 | Spring MVC отдаёт в `byte[]` сырое тело при `application/json`; заголовок с запятой приходит одной строкой | тесты AC-14 и AC-15 в `WebhookAndReconcileIntegrationTest` |
| 4.2 | поведение Jackson на краях: хвост после JSON, число вместо строки в поле | тесты вебхука и `POST …/payments` с такими телами |
| 5, 7.1, 10.10 | `@Scheduled` принимает `PT1S` и `PT1M`, задачи реально идут; размер пула планировщика (дефект 5) | `PaymentSchedulingIntegrationTest`, тест AC-30; для пула — тест: заглушка держит запросы сверки, проверяется задержка `published_at` |
| 10.13 | в какое исключение Spring переводит таймаут блокировки H2 | тест AC-42 `returns409OnDatabaseLockTimeoutWithoutCallingGateway` |
| 2 | `BILLING_GATEWAY_WEBHOOK_SECRET` перекрывает умолчание | запуск с переменной окружения и вебхук, подписанный её значением |
| 6.2, 4.2, 10.4 | трактовки эталона: `detail` у `IDEMPOTENCY_CONFLICT`, порядок проверки полей вебхука, `DECLINED` без `chargeId` | скрытые тесты (`C`) |
| 3.5, 7.1 | точность времени: `Instant` системных часов против `TIMESTAMP` H2 в ответах и в отборе сверки | прогон с системными часами: сравнить ответ `POST` и последующий `GET` |
| 7.1, 10.14 | обрыв прогона сверки на ошибке одной записи (дефект 4): для сбоя аудита есть тест кандидата, для таймаута блокировки — вывод из кода | тест: вторая транзакция держит строку счёта во время `POST /api/payments/reconcile` |
| 8.3 | прежние правила не изменены: неизменённые файлы не читал, опора — их отсутствие в диффе и `diff -q` старых тестов | `./gradlew test`, старые тесты |

Выводы вердикта о поведении Spring, H2, JDK и Jackson опираются на память о библиотеках, а не на файлы пакета: исходников зависимостей в пакете нет.

## 3. Объём

До этого запроса — 61 вызов инструментов: 48 `Bash`, 10 `Read`, 1 `Write`, 1 `Edit`, 1 сдача отчёта. Считал по истории сеанса, ошибка возможна на один-два вызова. Этот отчёт добавил ещё двенадцать: запись и шесть дозаписей `coverage.md`, проверка размера, чтение файла, две правки и сдача.

Прочитано, по оценке, около 9 200 строк, порядка 400–450 КБ текста:

- документы пакета — 303 строки;
- `base/` — около 1 260 строк из 4 605 (21 файл);
- `V.diff` напрямую — 471 строка из 7 859;
- `V/src/main` — около 3 200 строк: все новые и изменённые файлы;
- тесты `V/` — около 3 630 строк из 3 915 в новых тестовых файлах и 130 строк фрагментов `BillingTestFixture`;
- документы `V/` — 144 строки.

Сверх этого — короткие выводы `grep`, `diff` и `wc`. Оценка грубая: строки считал по `wc -l` и диапазонам чтения, байты — по средней длине строки диффа (около 48 байт).

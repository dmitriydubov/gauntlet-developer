# Покрытие сеанса: пакет `pkg885`, кандидат `S`

Источник — история моих чтений и команд в этом сеансе. Оценки и дефекты не менял, `verdict.md` не трогал.

## 1. Покрытие

### `S.diff` (единственный дифф в пакете, 7 368 строк по `wc -l`)

Как файл открыт частично, по содержимому прочитан целиком.

- Прямо в файле диффа читал строки 1–135, 425–494, 900–1779, 3203–7368 — 5 251 строку. В них `README.md`, `build.gradle`, `docs/operations.md`, все изменённые файлы базы, контроллеры и представления, планировщики, часть `application`, домен, свойства, миграция `V2` и все тесты с тестовыми заготовками.
- Строки 136–424, 495–899 и 1780–3202 (2 117 строк) в файле диффа не открывал. Это 29 целиком добавленных файлов: `GatewayResponseParser`, `RestClientPaymentGateway`; `JdbcOutboxEventRepository`, `JdbcPaymentGatewayEventRepository`, `JdbcPaymentRepository`, `JdbcRefundRepository`; `PaymentGatewayPort`, `PaymentReconciliationService`, `PaymentRepository`, `PaymentService`, `PaymentTransactionSteps`, `PaymentWriteResult`, `ReconciliationResult`, `ReconciliationSettings`, `RefundAmountValidator`, `RefundRepository`, `RefundService`, `RefundTransactionSteps`, `RefundWriteResult`, `WebhookAck`, `WebhookPayloadParser`, `WebhookService`, `WebhookSettings`, `WebhookSignatureVerifier`, `WebhookTransactionSteps`, `BillingGatewayProperties`, `BillingOutboxProperties`, `BillingPaymentsProperties`, `PaymentConfiguration`. Каждый из них прочитал целиком как файл в `S/` (`cat -n`).
- Сверка: своим скриптом сравнил добавленные строки всех 70 новых файлов диффа с файлами в `S/`, расхождений 0. `diff -rq base S` дал тот же перечень файлов, что и заголовки диффа (80 строк вывода).

### Файлы `S/`, открытые как файлы

- Целиком: 29 файлов из списка выше, а также `GatewayClientSettings`, `BackoffSleeper`, `Payment`, `PaymentStatus`, `Refund`, `RefundStatus`, `OutboxEvent`, `PaymentGatewayEvent`, `WebhookOutcome`, `PaymentGatewayEventRepository`, `JacksonWebhookPayloadParser`, `PaymentWebhookController`, `WebhookAckView`, `OutboxPublishService`, `OutboxPublishScheduler`, `PaymentReconciliationScheduler`, `PaymentViewMapper`, `InvoicePaymentController`, `ServiceConfiguration`, `PersistenceConfiguration`, `BillingApplication`, `ApiExceptionHandler`, `InvoiceService`, `V2__payments.sql`, `application.properties`.
- `README.md` и `docs/operations.md` — целиком, но с обрезкой строк на 330 символах; изменённые строки полностью читал в диффе.
- Частично: `OutboxPayloads.java` 14–62, `JdbcInvoiceRepository.java` 36–46 и 80–96; остальное в них — по диффу.
- `V1__baseline.sql` не печатал: `diff` с `base/src/main/resources/schema.sql` показал совпадение.
- Тестовые файлы `S/src/test` читал только в диффе. По файлам шёл `grep`: номера строк `@DisplayName`, счётчики тестов, поиск тестов на отдельные правила. `BillingTestFixture.java` целиком не открывал, видел только его куски в диффе.
- Не открывал: остальные файлы `S/`, совпадающие с базой (сервисы и контроллеры тарифов, организаций, подписок и потребления, прежние тесты, `settings.gradle`, обёртку Gradle, `.gitignore`, `.gitattributes`). `S/build.gradle` видел только в диффе.

### Файлы `base/`

- Целиком: `README.md`, `docs/operations.md`, `build.gradle`, `application.properties`, `schema.sql`; из `application` — `InvoiceService`, `InputValidator`, `ScalarValidator`, `BillingException`, `AuditService`, `IdGenerator`, `InvoiceRepository`, `AuditEventRepository`, `UsageService`; из `adapter` — `ApiExceptionHandler`, `InvoiceController`, `ApiViews`, `ViewMapper`, `JdbcInvoiceRepository`, `JdbcRepositorySupport`, `JdbcAuditEventRepository`, `JdbcUsageRepository`; из `config` — `PersistenceConfiguration`, `ServiceConfiguration`; из `domain` — `Invoice`, `Money`, `AuditEvent`, `InvoiceStatus`; `BillingApplication`.
- `grep` по `base/src`: строки с `IDEMPOTENCY_CONFLICT`, счётчики `@DisplayName` и `@Test` в тестах.
- Не открывал: остальные сервисы, репозитории и контроллеры, `InvoiceCalculator` и прочий домен, все тесты базы, `settings.gradle`, обёртку Gradle.

### Задание

`prompt.md`, `tz.md`, `anchors.md` — целиком.

### Вне пакета

Два случая, в обоих — мой собственный вывод по файлам пакета.

- Вывод `cat -n` по 14 файлам `base/` не поместился в ответ инструмента, среда сохранила его в свой файл результатов вне пакета, и я прочитал этот файл. В нём только текст файлов пакета.
- Вывод `diff -rq base S` я записал во временный файл в корне рабочей папки сеанса (вне пакета), прочитал и позже удалил.

Других каталогов, пакетов, репозиториев и сети не открывал, родительские каталоги не перечислял.

### Что запускал

Сборку, тесты и программы проекта не запускал. Команды: `ls`, `find`, `cat`, `sed`, `grep`, `wc`, `diff`. Свои фрагменты `python3` из стандартного ввода: сверка диффа с файлами `S/`, пересчёт HMAC-вектора из теста кандидата (файлов не читает), проверка ссылок `файл:строка` и правка строк в `verdict.md` до сдачи.

## 2. Не проверено

Я читал код, SQL и тесты. В таблице — правила `tz.md`, где вывод опирается на поведение среды исполнения, и запуск, который это решил бы.

| Правило | Что не проверить чтением | Чем решается |
|---|---|---|
| 3.3, 4.3, 4.7, 6.5, 7.4 (гонки) | Поведение H2 под параллельными запросами: ожидание блокировки строки, её таймаут, дедлоки, видимость чужого коммита после `FOR UPDATE`, ошибка дубля ключа после ожидания | Скрытые тесты гонок в три прогона; тесты кандидата AC-19, AC-28, AC-29 многократно |
| 1.1–1.4 (обмен со шлюзом) | Заголовки и JSON на проводе; срабатывание таймаутов соединения и ответа; исход при обрыве соединения посреди ответа; совместимость клиента JDK с заглушкой скрытых тестов (версию HTTP кандидат не задаёт) | `RestClientPaymentGatewayTest` и HTTP-тесты с заглушкой; сценария с обрывом посреди ответа у кандидата нет |
| 2 (настройки) | Привязку свойств, разбор `PT0.2S`, подстановку `BILLING_GATEWAY_WEBHOOK_SECRET`, интервалы `@Scheduled` из свойств | Старт контекста: `./gradlew test`, запуск с переменной окружения |
| 3.2, 6.2 (тело запроса) | Ответ на пустое тело, `null`, нестроковые `idempotencyKey` и `amount`: это поведение Spring и Jackson | HTTP-тесты с такими телами |
| 4.1 (сырые байты) | Что `byte[]` в контроллере получает тело без изменений при `Content-Type: application/json`; HTTP-тесты кандидата шлют вебхук без этого заголовка | HTTP-тест вебхука с `application/json` и телом с пробелами |
| 4.6 (переход из вебхука) | Вызов пакетных методов `PaymentTransactionSteps` через прокси бина (пункт 8 вердикта) | Тесты кандидата AC-15, AC-17 через HTTP |
| 3.3, 7.4 (шлюз вне транзакции) | Что `@Transactional` на бинах из `@Bean` действительно открывает и закрывает транзакцию вокруг каждого шага | Тест кандидата AC-35 с `TxBoundaryVerifier` |
| 5 (таблица и публикация) | Типы колонок в самой БД, автоинкремент `seq`, работу фоновой публикации и `published_at` | Скрытые тесты, читающие `outbox_events`; AC-30, AC-31 |
| 7.1 (фоновая сверка) | Что планировщик включён и ходит с заданным интервалом | AC-22 |
| 9 (Flyway) | Что `spring-boot-starter-flyway` разрешается из BOM сборки, миграции применяются на H2, в `flyway_schema_history` версии `1` и `2` | `./gradlew test` (AC-32) или старт сервиса и запрос к таблице |
| 10.13 | Какое исключение Spring даёт на таймаут блокировки и дедлок H2 и ловит ли его обработчик | AC-42 с удержанной блокировкой строки |
| 3.5, 3.6, 6.4 | Сериализацию представлений (поля `null`, имена), порядок по `seq` при равном времени, точность времени в H2 при системных часах | AC-1, AC-12, AC-27; прогон с системным `Clock` |

Кроме таблицы:

- Компиляцию и прохождение 70 новых тестов и прежних тестов базы не проверял, это решает `./gradlew test`. Число прежних тестов точно не считал: `grep` дал 26 совпадений `@Test`, в счёт могли попасть другие аннотации.
- Пункты вердикта, которые опираются на знание среды, а не на запуск: 1 (тип исключения при таймауте блокировки), 5 (один поток планировщика по умолчанию), 6 (бессрочный `PENDING`), 8 (прокси и пакетные методы). Подтверждаются сценариями: удержать блокировку строки счёта во время сверки; подвесить заглушку шлюза при зависших платежах и смотреть `published_at`; вернуть из заглушки `chargeId` в 201 символ.
- Две развилки запуском кандидата не решаются: `detail` у `409 IDEMPOTENCY_CONFLICT` (значение ключа или имя поля) и `attempts`, когда итог записал вебхук. Их решает эталон или ответ координатора.

## 3. Объём

- Вызовов инструментов до сдачи вердикта — 68 по моему подсчёту по истории: `Bash` 45, чтение файлов 18, правка `verdict.md` 4, сдача 1. На этот отчёт — ещё шесть: четыре записи частей `coverage.md`, одно чтение его для возврата, одна сдача.
- Прочитано, оценка: 10–11 тыс. строк, порядка 0,5–0,6 МБ текста. Дифф напрямую — 5 251 строка. Файлы `S/` через `cat` — около 3,1 тыс. строк: 2,1 тыс. закрывают диапазоны диффа, не открытые в самом диффе, остальное повторяет дифф или не менялось. Файлы `base/` — около 1,7 тыс. строк. `prompt.md`, `tz.md` и `anchors.md` — 303 строки. Сверх этого — вывод `grep` и повторные чтения `verdict.md`.
- Точного счётчика токенов и байт у меня нет. Числа строк диффа взяты из `wc -l` и смещений чтения, остальное — оценка по выводу команд.

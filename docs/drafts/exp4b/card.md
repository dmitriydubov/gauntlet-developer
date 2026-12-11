Работай по `gauntlet/RULES.md`, карточка ниже

# Карточка задачи: кредитный баланс организации и смена тарифа внутри периода

Первое сообщение сессии исполнителя — Claude Code или `agy` (режим `daily`).

## Задача

У организации появляется неотрицательный кредитный баланс `creditBalance`: ручное начисление с идемпотентностью по
ключу и журнал движений кредитов. Кредиты автоматически зачитываются в каждый новый счёт (стартовый `RECURRING`,
`OVERAGE` и `RECURRING` при закрытии периода, новый вид `PRORATION`) и возвращаются на баланс при аннулировании
открытого счёта. Подписка меняет тариф и/или число мест внутри расчётного периода: предварительный расчёт без записи,
применение с пропорциональным перерасчётом (счёт `PRORATION` или кредит на баланс) и история смен. Изменения баланса,
счетов, подписки, журнала и аудита атомарны и не расходятся при параллельных запросах.

## Задача для Jira и оценка

- Заголовок: Кредитный баланс организации, зачёт кредитов в счетах и смена тарифа или мест внутри периода.
- Описание: Баланс кредитов организации (`creditBalance`), ручное начисление `POST /api/accounts/{accountId}/credits`
  с ключом идемпотентности и история движений `GET /api/accounts/{accountId}/credits`. Каждый новый счёт списывает
  кредиты (`creditApplied`, `total = subtotal − creditApplied`, при нулевом итоге счёт сразу `PAID`), аннулирование
  возвращает списанное. Смена тарифа и/или мест: `POST …/plan-change/quote`, `POST …/plan-change` (счёт `PRORATION`
  или кредит на баланс), `GET …/plan-changes`. Операции атомарны, баланс не уходит в минус при параллельных запросах.
- Оценка: 40 ч (5 рабочих дней) — 5 новых эндпоинтов, 2 новые таблицы и 3 новые колонки, правка трёх сервисов
  (организации, подписки, счета), 38 критериев с отдельными тестами, параллельные и откатные интеграционные тесты,
  PIT 100 % по изменённым классам.

## Контекст и карта кода

Версии из сборки (`./gradlew dependencies`): Java 21 (toolchain), Spring Boot 4.0.7, Spring Framework 7.0.8,
Jackson 3.1.4, H2 2.4.240 (`MODE=PostgreSQL`), HikariCP 7.0.2, JUnit 6.0.3, Mockito 5.20.0, AssertJ 3.27.7. Новых
зависимостей задача не добавляет. Пути ниже — от `src/main/java/com/example/billing/`, если не указано иное.

| Что | Где | Роль в задаче |
|---|---|---|
| Схема БД | `src/main/resources/schema.sql` | менять: `accounts.credit_balance`, `invoices.credit_applied`, `invoices.seq`; новые таблицы журнала кредитов и смен тарифа |
| `Account`, `Invoice`, `InvoiceKind`, `InvoiceLineType` | `domain/` | менять: `creditBalance`, `creditApplied`, вид `PRORATION`, строки `PRORATION_CREDIT` и `PRORATION_CHARGE` |
| `InvoiceCalculator` | `domain/InvoiceCalculator.java` | менять: зачёт кредита (итог, статус, `paidAt`), счёт `PRORATION` с периодом `[effectiveDate, periodEnd)` |
| `Money` | `domain/Money.java` | дополнить при необходимости (`min`, доля суммы с `HALF_EVEN`); поведение `parse` не менять |
| `SubscriptionPolicy` | `domain/SubscriptionPolicy.java` | менять: новый тариф и места с ростом `version` |
| Расчёт перерасчёта | новый класс в `domain/` | создать: формула из раздела «Критерии приёмки» без Spring (AC-17, AC-33) |
| `AccountService`, `AccountRepository` | `application/` | менять: блокировка строки организации, запись баланса |
| `SubscriptionService.create` | `application/SubscriptionService.java:50` | менять: блокировка организации, зачёт в стартовый счёт |
| `InvoiceService.closePeriod`, `pay`, `voidInvoice` | `application/InvoiceService.java:56`, `:84`, `:94` | менять: зачёт в `OVERAGE`, затем в `RECURRING`; возврат при аннулировании; смена статуса только из `OPEN` |
| `InvoiceRepository` | `application/InvoiceRepository.java` | менять: `credit_applied`, условная смена статуса, первый открытый счёт подписки |
| Журнал кредитов и смены тарифа | новые порты и сервисы в `application/` | создать: начисление, история, зачёт, возврат, кредит смены; расчёт, применение и история смен |
| `ScalarValidator`, `InputValidator` | `application/` | дополнить: сумма начисления с пределом, необязательный `effectiveAt` |
| JDBC-репозитории | `adapter/persistence/` | менять `JdbcAccountRepository`, `JdbcInvoiceRepository`; создать репозитории журнала и смен |
| `ApiViews`, `ViewMapper`, `BillingViewMapper` | `adapter/web/` | менять: `creditBalance`, `creditApplied`; новые запросы и ответы — отдельными файлами |
| Новые контроллеры | `adapter/web/` | создать по образцу `UsageController`: `/api/accounts/{accountId}/credits`, `/api/subscriptions/{subscriptionId}/plan-change…` |
| `ApiExceptionHandler` | `adapter/web/ApiExceptionHandler.java` | менять: `409` на временные ошибки БД |
| `ServiceConfiguration`, `PersistenceConfiguration` | `config/` | менять: новые бины |
| Тестовый стенд | `src/test/java/com/example/billing/application/BillingTestFixture.java` | менять: порты в памяти, блокировка, имитация гонки вставки |
| Очистка приёмки | `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java` | менять: удалять строки новых таблиц до `invoices`, `subscriptions`, `accounts` |
| Сценарий `billing_lifecycle.feature` | `src/acceptanceTest/resources/features/` | читать: регрессия, при нулевом балансе исход прежний |
| `README.md`, `docs/operations.md` | корень, `docs/` | менять: HTTP API, инварианты; таблицы, события аудита |

Образцы, которым следовать: `application/UsageService.java` — идемпотентная запись: поиск по ключу, сверка параметров
повтора, `insertIfAbsent` и повторное чтение при гонке, выбор 201 или 200; `adapter/web/UsageController.java` —
контроллер подресурса и код ответа по `replayed`; `application/SubscriptionService.java#saveTransition` с
`adapter/persistence/JdbcSubscriptionRepository.java#update` — оптимистическая версия и `409 CONCURRENT_MODIFICATION`;
`domain/InvoiceCalculator.java` — чистые функции, возвращающие новые записи; `application/ScalarValidator.java` — отказ
`BillingException.invalid(<поле>)`; `BillingTestFixture` с `UsageServiceTest` — модульные тесты на портах в памяти и
имитация гонки; `adapter/web/BillingApiTest.java` — HTTP-тест с `@Tag("no-mutate")`, `RANDOM_PORT` и уникальными
кодами.

Технические решения, принятые при подготовке карточки:

1. Схема. Деньги — `NUMERIC(14, 2)`, как в `README.md`. Новые колонки:
   `accounts.credit_balance NUMERIC(14, 2) NOT NULL DEFAULT 0`, `invoices.credit_applied NUMERIC(14, 2) NOT NULL DEFAULT 0`,
   `invoices.seq BIGINT GENERATED BY DEFAULT AS IDENTITY UNIQUE` (порядок выпуска). Журнал кредитов: `id`, `seq`
   (IDENTITY), `account_id` → `accounts`, `type VARCHAR(32)`, `amount`, `balance_after`, `reference_id VARCHAR(64)`,
   `reason VARCHAR(200)`, `idempotency_key VARCHAR(64)` (только у `GRANT`, у остальных `NULL`), `created_at`,
   `UNIQUE (account_id, idempotency_key)`. Смены тарифа: поля ответа `/plan-change` без `replayed`, `seq` (IDENTITY),
   `subscription_id` → `subscriptions`, `UNIQUE (subscription_id, idempotency_key)`. История журнала, история смен и
   «первый открытый счёт» сортируются по `seq`.
2. Конкурентность. Начисление, создание подписки, `close-period`, аннулирование и смена тарифа первым шагом записи
   блокируют строку организации (`SELECT … FROM accounts WHERE id = :id FOR UPDATE`) и только после этого читают
   баланс, подписку, счета и ключ идемпотентности. Обновление подписки сохраняет проверку `version` (`false` →
   `409 CONCURRENT_MODIFICATION`). Причина: в H2 2.4.240 вставка ключа, совпавшего с незафиксированной строкой другой
   транзакции, даёт ошибку 90131, которую Spring не переводит в `DuplicateKeyException` (ответ 500); блокировка
   ставит операции одной организации в очередь, и второй запрос видит зафиксированную строку и отвечает повтором.
   Строка организации всегда блокируется первой, поэтому взаимоблокировок между этими операциями нет. `GET` и
   `/quote` ничего не блокируют.
3. `pay` и `void` меняют статус запросом `UPDATE … WHERE id = :id AND status = 'OPEN'`; 0 строк →
   `422 INVOICE_NOT_OPEN` с текущим статусом.
4. `ApiExceptionHandler` отвечает `409 {"error": "CONCURRENT_MODIFICATION", "detail": "transaction"}` на
   `ConcurrencyFailureException` и `QueryTimeoutException`. Таймаут блокировки H2 приходит как
   `QueryTimeoutException`, взаимоблокировка — как `CannotAcquireLockException`. Другие исключения обработчик не ловит.
5. Порядок проверок входа: поля тела → формат идентификатора пути (`400 VALIDATION accountId` или `subscriptionId`, как
   в `getById`) → существование (`404`). `detail` у отказов, кроме `VALIDATION`, — значение: `IDEMPOTENCY_CONFLICT` —
   значение ключа после trim (как в `UsageService`), `NOT_FOUND` — идентификатор или нормализованный код,
   `ACCOUNT_SUSPENDED` — `accountId`.
6. Форматы полей: `idempotencyKey` — `InputValidator.requireKey` (до 64 символов, `^[A-Za-z0-9][A-Za-z0-9._:-]*$`);
   `reason` — `InputValidator.requireText` (после trim от 1 до 200 символов); `targetPlanCode` —
   `InputValidator.requireCode` (без учёта регистра, хранится в верхнем); `targetSeats` — `ScalarValidator.requireSeats`
   (1..10000); `effectiveAt` — `ScalarValidator.requireInstant`, если значение не `null`; `amount` — правила
   `Money.parse` (не больше двух значащих знаков после точки) и больше 0.00.
7. Пределы сверх ТЗ (колонка `NUMERIC(14, 2)`, максимум 999999999999.99). `amount` больше максимума →
   `400 VALIDATION amount` на шаге валидации. Баланс после начисления больше максимума → `400 VALIDATION amount` после
   проверки `ACCOUNT_SUSPENDED`. `targetPlan.basePrice × targetSeats` больше максимума → `400 VALIDATION targetSeats`
   последним шагом после всех проверок ТЗ, в `/quote` и `/plan-change`. Цена разбора `amount` ограничена до `setScale`
   (длина после trim ≤ 64, целая часть ≤ 12 цифр): сейчас `Money.parse("1E+20000000")` идёт около 9,5 с, бюджет
   запроса `riskProbes` — 2 с. `Money.parse` не меняется: эндпоинты тарифов ведут себя как раньше.
8. Правило «`total = 0.00` → `PAID`, `paidAt = issuedAt`» действует для любого нового счёта, в том числе для `OVERAGE`
   с нулевым `subtotal` (перерасход по цене 0.00), который раньше оставался `OPEN`.
9. Аудит. Выпуск `PRORATION` пишет `INVOICE / INVOICE_ISSUED` с payload `kind=PRORATION,total=…`, как у других видов;
   счёт, выпущенный сразу `PAID`, события `INVOICE_PAID` не получает. Payload новых событий — идентификаторы и суммы без
   `reason`: `CREDITS_GRANTED` — `entryId=…,amount=…,balanceAfter=…`; `CREDITS_APPLIED` и `CREDITS_RESTORED` —
   `invoiceId=…,amount=…,balanceAfter=…`; `CREDITS_EARNED` — `planChangeId=…,amount=…,balanceAfter=…`;
   `SUBSCRIPTION_PLAN_CHANGED` — `planChangeId=…,from=<код>,fromSeats=…,to=<код>,toSeats=…,effectiveDate=…`.
10. `reason` и `idempotencyKey` хранятся после trim. Повтор начисления сравнивает `amount` как `Money` (`"50"` и
    `"50.00"` совпадают) и `reason` после trim.
11. Одна запись запроса для `/quote` и `/plan-change`, `/quote` игнорирует `idempotencyKey`. Поля — `String` и
    `Integer`, как в `SubscriptionRequest` и `UsageRequest`; `effectiveAt` — `String`, чтобы неверное значение давало
    `detail = effectiveAt`, а не `body`.
12. JSON: деньги — строки с двумя знаками, `totalDays`, `remainingDays` и места — числа, даты — `YYYY-MM-DD`, моменты —
    `Instant.toString()` в UTC; `referenceId` и `prorationInvoiceId` без значения передаются как `null`.

## Решения владельца

1. Какие `issuedAt` и `paidAt` у счёта `PRORATION`, если `effectiveAt` передан явно и не совпадает с моментом
   применения (раздел 2 ТЗ: у счёта, покрытого кредитами, `paidAt = issuedAt`; раздел 3.3: у `PRORATION` при
   `amountDue = 0.00` `paidAt = effectiveAt`) — вариант а): `issuedAt = effectiveAt` (без `effectiveAt` —
   `clock.instant()`); у счёта, выпущенного `PAID`, `paidAt = effectiveAt`.

## Класс риска

высокий — деньги (баланс, зачёт, пропорция с раздельным округлением `HALF_EVEN`), время (UTC-дата `effectiveAt`,
полуинтервал периода, счёт `PRORATION` с датой `effectiveAt`), конкурентность (один баланс и одна подписка под
параллельными запросами, блокировки H2), транзакции (смена тарифа пишет в семь таблиц в одной операции), контракт
существующих эндпоинтов (поля `creditBalance` и `creditApplied`, статус `PAID` у счёта с нулевым итогом, условная смена
статуса в `pay` и `void`), объём (около 30 файлов, 5 новых эндпоинтов).

## Границы правок

- Менять: `src/main/java/com/example/billing/**` (domain, application, adapter, config),
  `src/main/resources/schema.sql`, `src/test/java/**`,
  `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java`, `README.md`,
  `docs/operations.md`, `risk-waivers.txt` в корне (создать для отказов).
- Не трогать: `gauntlet/`, `.claude/`, `.agents/`, `.github/`, `CLAUDE.md`, `GEMINI.md`, `build.gradle`,
  `settings.gradle`, `gradle/` (без новых зависимостей), `src/main/resources/application.properties` (без новых
  свойств, в том числе `LOCK_TIMEOUT`), `src/acceptanceTest/resources/features/**` (новых фич нет, существующий
  сценарий не меняется), `docs/verified-docs.md`, пути и прежние поля существующих эндпоинтов, поведение
  `Money.parse`.
- Общие файлы: `schema.sql`, `ApiViews.java`, `ApiExceptionHandler.java`, `ServiceConfiguration.java`,
  `PersistenceConfiguration.java`, `BillingTestFixture.java`, `README.md`, `docs/operations.md`. Новые таблицы — в
  конец `schema.sql`, новые колонки — последними в своём `CREATE TABLE`; новые запросы, ответы, контроллеры и порты в
  памяти — отдельными файлами; в документах — новые строки таблиц без перестановки старых. Существующие тесты
  меняются только механически (новые компоненты записей `Account` и `Invoice`) без ослабления assert; каждая такая
  правка — строкой в описании PR.

## Критерии приёмки

Обозначения: `/credits` — `/api/accounts/{accountId}/credits`; `/quote` —
`/api/subscriptions/{subscriptionId}/plan-change/quote`; `/plan-change` —
`/api/subscriptions/{subscriptionId}/plan-change`; `/plan-changes` — `/api/subscriptions/{subscriptionId}/plan-changes`.
Каждому критерию — свой тест, имя или `@DisplayName` начинается с `AC-n:`.

Правила ТЗ, которые проверяют критерии (суммы записей журнала положительные, направление задаёт `type`):

- Начисление идемпотентно по `(accountId, idempotencyKey)`. Первая запись увеличивает баланс на `amount`, пишет в
  журнал `GRANT`, в аудит `ACCOUNT / CREDITS_GRANTED` и отвечает `201`. Повтор с теми же `amount` и `reason` (после
  trim) отвечает `200` сохранённой записью с историческим `balanceAfter` и `replayed: true`, баланс не меняет. Повтор с
  другим `amount` или `reason` — `409 IDEMPOTENCY_CONFLICT`. Не повтор при организации `SUSPENDED` —
  `422 ACCOUNT_SUSPENDED`. Порядок: валидация полей → `404` → повтор → `SUSPENDED` → предел баланса (техническое решение 7).
- Зачёт при выпуске любого нового счёта (стартовый `RECURRING`; в `close-period` сначала `OVERAGE`, затем `RECURRING`
  нового периода; `PRORATION`): `creditApplied = min(creditBalance, subtotal)`. При `creditApplied > 0.00` баланс
  уменьшается на `creditApplied`, в журнал пишется `INVOICE_APPLIED` (`amount = creditApplied`, `referenceId` = id
  счёта, `reason = "Applied to invoice " + id`), в аудит — `ACCOUNT / CREDITS_APPLIED`.
  `total = subtotal − creditApplied`; при `total = 0.00` счёт выпускается `PAID` с `paidAt = issuedAt`, иначе `OPEN`
  с `paidAt = null`.
- Аннулирование — только из `OPEN`, иначе `422 INVOICE_NOT_OPEN`. При `creditApplied > 0.00` в той же транзакции баланс
  увеличивается на `creditApplied`, в журнал пишется `INVOICE_VOID_RESTORED` (`amount = creditApplied`, `referenceId` =
  id счёта, `reason = "Restored from voided invoice " + id`), в аудит — `ACCOUNT / CREDITS_RESTORED`.
- Перерасчёт смены, границы периода `[periodStart, periodEnd)` не сдвигаются:
  - `effectiveDate = effectiveAt.atOffset(UTC).toLocalDate()`, без `effectiveAt` берётся `clock.instant()`;
  - `totalDays = DAYS.between(periodStart, periodEnd)`, `remainingDays = DAYS.between(effectiveDate, periodEnd)`;
  - `oldPeriodCost = currentPlan.basePrice × currentSeats`, `newPeriodCost = targetPlan.basePrice × targetSeats`;
  - `unusedCredit = oldPeriodCost × remainingDays / totalDays`,
    `proratedCharge = newPeriodCost × remainingDays / totalDays` — каждое отдельно округляется `HALF_EVEN` до двух
    знаков; `netAmount = proratedCharge − unusedCredit`.
  - `netAmount > 0.00`: `creditAdded = 0.00`, `creditApplied = min(creditBalance, netAmount)`,
    `amountDue = netAmount − creditApplied`. `/plan-change` выпускает счёт `PRORATION` на `[effectiveDate, periodEnd)`
    из двух строк: `PRORATION_CREDIT` (`description = "Unused time on plan " + fromPlanCode`,
    `quantity = remainingDays`, `unitPrice = currentPlan.basePrice`, `amount = −unusedCredit`) и `PRORATION_CHARGE`
    (`"Remaining time on plan " + toPlanCode`, `remainingDays`, `targetPlan.basePrice`, `proratedCharge`);
    `subtotal = netAmount`, `total = amountDue`, зачёт — по правилу выше; `issuedAt = effectiveAt`, у счёта `PAID`
    (`amountDue = 0.00`) `paidAt = effectiveAt`.
  - `netAmount < 0.00`: счёта нет, `prorationInvoiceId = null`, `creditApplied` и `amountDue` равны `0.00`,
    `creditAdded = |netAmount|`. `/plan-change` увеличивает баланс на `creditAdded`, пишет в журнал
    `PLAN_CHANGE_CREDIT` (`amount = creditAdded`, `referenceId` = id смены,
    `reason = "Proration credit for subscription " + subscriptionId`), в аудит — `ACCOUNT / CREDITS_EARNED`.
  - `netAmount = 0.00`: счёта нет, `creditApplied`, `creditAdded` и `amountDue` равны `0.00`.
- Применение смены: подписка переходит на `toPlanCode` и `toSeats`, `version` растёт на 1, в аудит пишется
  `SUBSCRIPTION / SUBSCRIPTION_PLAN_CHANGED`; `GET /quota` и следующий `close-period` считают по новому тарифу и числу
  мест. Повтор `/plan-change` по `(subscriptionId, idempotencyKey)` сравнивает нормализованный `targetPlanCode`,
  `targetSeats` и `effectiveDate`: `effectiveAt` пропущен или `null` — дата совпала, передан — его UTC-дата должна
  совпасть с сохранённой. Порядок отказов `/quote` и `/plan-change` — AC-24, форматы ответов — AC-2, AC-17, AC-19.

Данные примеров. Тарифы `MONTHLY`: `GROWTH_M` (45.00 за место, 500 единиц, перерасход 0.10), `ENTERPRISE_M` (120.00,
2000, 0.05), `PLAN_A` (60.00), `PLAN_B` (40.00); `ANNUAL`: `GROWTH_Y`. Подписка S — `GROWTH_M` × 2 с 2027-03-01:
период `[2027-03-01, 2027-04-01)`, 31 день; `effectiveAt` `2027-03-17T10:00:00Z` даёт `effectiveDate` 2027-03-17 и
`remainingDays` 15. У подписок примеров стартовый счёт оплачен, если не сказано иное. Модульные тесты идут на часах
`BillingTestFixture` (2027-03-10T12:00:00Z). Интеграционным тестам на системных часах для `close-period` нужен
прошедший период тех же длин, например старт 2025-01-01 и `effectiveAt` `2025-01-17T10:00:00Z`.

Чёрный ящик — запрос и наблюдаемый исход: ответ, состояние, сообщение.

| AC | Условие | Действие | Ожидаемый исход | Тест |
|---|---|---|---|---|
| AC-1 | Новая организация | `POST /api/accounts`, затем `GET /api/accounts/{id}`, `suspend`, `activate` | каждый ответ содержит `"creditBalance": "0.00"`, прежние поля без изменений | интеграционный |
| AC-2 | Организация `ACTIVE`, баланс 0.00 | `POST /credits` `{"idempotencyKey": "grant-1", "amount": "50.00", "reason": "SLA compensation"}` | `201` `{"id", "accountId", "type": "GRANT", "amount": "50.00", "balanceAfter": "50.00", "referenceId": null, "reason": "SLA compensation", "createdAt", "replayed": false}`; `GET /api/accounts/{id}` → `"creditBalance": "50.00"`; событие `ACCOUNT / CREDITS_GRANTED` | интеграционный |
| AC-3 | После AC-2 начислено `grant-2` на 30.00, баланс 80.00 | повтор `grant-1` с `"amount": "50"` и `"reason": "  SLA compensation  "` | `200`, тот же `id`, `"balanceAfter": "50.00"`, `"replayed": true`; баланс 80.00; новой записи журнала и события аудита нет | модульный и интеграционный |
| AC-4 | После AC-2 | `grant-1` с `amount` 50.01 или с `reason` `"Other"` | `409 IDEMPOTENCY_CONFLICT`, `detail` `"grant-1"`; баланс и журнал без изменений | модульный |
| AC-5 | `grant-1` начислен, затем организация `SUSPENDED` | повтор `grant-1`; новый ключ `grant-3` | повтор → `200`, `"replayed": true`; новый ключ → `422 ACCOUNT_SUSPENDED`, `detail` = `accountId`, баланс без изменений | модульный |
| AC-6 | Любая организация | тела с нарушениями | `400 VALIDATION`, `detail` — первое невалидное поле в порядке `idempotencyKey`, `amount`, `reason`: нет ключа при неверных `amount` и `reason` → `idempotencyKey`; ключ из 65 символов или `"bad key"` → `idempotencyKey`; `amount` нет, `"0.00"`, `"-1.00"`, `"50.001"`, `"abc"`, `"1000000000000.00"` → `amount`; `reason` нет, `"   "`, 201 символ → `reason`. Ключ из 64 символов, `amount` `"0.01"` и `"999999999999.99"` (на разных организациях), `reason` из 200 символов → `201`. Неизвестная организация с неверным `amount` → `400 amount`; с корректным телом → `404 NOT_FOUND`, `detail` = `accountId` | модульный (валидатор) и интеграционный |
| AC-7 | Баланс 999999999999.99 | `POST /credits` на 0.01 с новым ключом | `400 VALIDATION`, `detail` `amount`; баланс и журнал без изменений | интеграционный |
| AC-8 | Любая организация | `amount` = `"1E+20000000"` | `400 VALIDATION amount` быстрее 1 с | модульный |
| AC-9 | Организация с начислением, зачётом, возвратом и кредитом смены | `GET /credits`; неизвестная организация | `200`, записи с полями AC-2 в порядке совершения, с типами `GRANT`, `INVOICE_APPLIED`, `INVOICE_VOID_RESTORED`, `PLAN_CHANGE_CREDIT`, у каждой `"replayed": false`; неизвестная → `404 NOT_FOUND` | интеграционный |
| AC-10 | Баланс 50.00, тариф на 90.00 за период | `POST /api/subscriptions` | `initialInvoice`: `subtotal` 90.00, `creditApplied` 50.00, `total` 40.00, `OPEN`, `paidAt` `null`; баланс 0.00; журнал `INVOICE_APPLIED` (`amount` 50.00, `balanceAfter` 0.00, `referenceId` = id счёта, `reason` `"Applied to invoice <id>"`); событие `ACCOUNT / CREDITS_APPLIED` | интеграционный |
| AC-11 | Баланс 100.00, тариф на 90.00 | `POST /api/subscriptions` | `creditApplied` 90.00, `total` 0.00, `PAID`, `paidAt` = `issuedAt`; баланс 10.00 | интеграционный |
| AC-12 | Баланс 0.00 | создание подписки, `close-period` | `creditApplied` `"0.00"`, `total` = `subtotal`, `OPEN`; записи журнала и `CREDITS_APPLIED` нет; `billing_lifecycle.feature` и `BillingApiTest` без правок зелёные | интеграционный |
| AC-13 | Подписка `GROWTH_M` × 2, потребление 1250 (перерасход 25.00), баланс 100.00, период закончился | `POST /api/subscriptions/{id}/close-period` | `overageInvoice`: `creditApplied` 25.00, `total` 0.00, `PAID`, `paidAt` = `issuedAt`; `renewalInvoice`: `creditApplied` 75.00, `total` 15.00, `OPEN`; журнал: сначала `INVOICE_APPLIED` на 25.00 (`balanceAfter` 75.00) по `OVERAGE`, затем на 75.00 (`balanceAfter` 0.00) по `RECURRING` | модульный и интеграционный |
| AC-14 | Тариф с перерасходом по 0.00, потребление выше квоты, баланс 0.00 | `close-period` | `OVERAGE` с `subtotal` 0.00 выпущен `PAID`, `paidAt` = `issuedAt`, `creditApplied` 0.00, записи журнала нет | модульный |
| AC-15 | Счёт `OPEN` с `creditApplied` 75.00 | `POST /api/invoices/{id}/void` | `200`, `VOID`; баланс +75.00; журнал `INVOICE_VOID_RESTORED` (`amount` 75.00, `referenceId` = id счёта, `reason` `"Restored from voided invoice <id>"`); события `INVOICE / INVOICE_VOIDED` и `ACCOUNT / CREDITS_RESTORED` | интеграционный |
| AC-16 | Счёт `PAID` кредитами (AC-11); счёт `OPEN` с `creditApplied` 0.00 | `void` первого и второго | первый → `422 INVOICE_NOT_OPEN`, `detail` `"PAID"`, баланс без изменений; второй → `VOID`, записи журнала и `CREDITS_RESTORED` нет | модульный |
| AC-17 | S, баланс 50.00 | `POST /quote` `{"targetPlanCode": "enterprise_m", "targetSeats": 4, "effectiveAt": "2027-03-17T10:00:00Z"}` | `200` `{"subscriptionId", "fromPlanCode": "GROWTH_M", "toPlanCode": "ENTERPRISE_M", "fromSeats": 2, "toSeats": 4, "effectiveDate": "2027-03-17", "periodEnd": "2027-04-01", "totalDays": 31, "remainingDays": 15, "unusedCredit": "43.55", "proratedCharge": "232.26", "netAmount": "188.71", "creditApplied": "50.00", "creditAdded": "0.00", "amountDue": "138.71"}`; подписка, баланс, счета, журнал, смены и аудит не изменились | интеграционный |
| AC-18 | S, часы стенда 2027-03-10T12:00:00Z | `/quote` и `/plan-change` на `ENTERPRISE_M` × 4 без `effectiveAt` и с `"effectiveAt": null` | `effectiveDate` `"2027-03-10"`, `remainingDays` 22; у счёта `PRORATION` `issuedAt` = `2027-03-10T12:00:00Z` | модульный |
| AC-19 | S, баланс 50.00 | `POST /plan-change` `{"idempotencyKey": "chg-1"}` и поля AC-17 | `201`: значения AC-17 и `id`, `"idempotencyKey": "chg-1"`, `prorationInvoiceId`, `appliedAt`, `"replayed": false`. Счёт `PRORATION`: период `[2027-03-17, 2027-04-01)`; строки `PRORATION_CREDIT` `"Unused time on plan GROWTH_M"`, 15, 45.00, `-43.55` и `PRORATION_CHARGE` `"Remaining time on plan ENTERPRISE_M"`, 15, 120.00, `232.26`; `subtotal` 188.71, `creditApplied` 50.00, `total` 138.71, `OPEN`, `paidAt` `null`, `issuedAt` = `2027-03-17T10:00:00Z`. В модульном тесте `appliedAt` = `2027-03-10T12:00:00Z` (часы стенда), `version` подписки + 1. Баланс 0.00, журнал `INVOICE_APPLIED` на 50.00. Подписка: `ENTERPRISE_M`, 4 места, границы периода прежние; `GET /quota` → `includedUnits` 8000. События `SUBSCRIPTION / SUBSCRIPTION_PLAN_CHANGED`, `INVOICE / INVOICE_ISSUED`, `ACCOUNT / CREDITS_APPLIED` | модульный и интеграционный |
| AC-20 | S, баланс 200.00 | как AC-19 | `creditApplied` 188.71, `amountDue` 0.00; `PRORATION` с `total` 0.00, `PAID`, `issuedAt` = `paidAt` = `2027-03-17T10:00:00Z`; баланс 11.29 | модульный и интеграционный |
| AC-21 | Подписка `ENTERPRISE_M` × 4 с 2027-03-01, потребление не больше 1000 | `/plan-change` на `GROWTH_M` × 2, `effectiveAt` `2027-03-17T10:00:00Z` | `201`: `netAmount` `"-188.71"`, `creditAdded` `"188.71"`, `creditApplied` и `amountDue` `"0.00"`, `prorationInvoiceId` `null`; новых счетов нет; баланс +188.71; журнал `PLAN_CHANGE_CREDIT` (`amount` 188.71, `referenceId` = id смены, `reason` `"Proration credit for subscription <subscriptionId>"`); событие `ACCOUNT / CREDITS_EARNED` | интеграционный |
| AC-22 | Подписка `PLAN_A` × 2 | `/plan-change` на `PLAN_B` × 3 | `201`: `netAmount`, `creditApplied`, `creditAdded`, `amountDue` — `"0.00"`, `prorationInvoiceId` `null`; счёта и записи журнала нет; подписка на `PLAN_B` × 3 | модульный |
| AC-23 | После AC-19 | повтор `chg-1`: то же тело; `targetPlanCode` в другом регистре; без `effectiveAt`; `effectiveAt` `2027-03-17T23:59:59Z`; `2027-03-18T00:00:00Z`; другой `targetSeats` или `targetPlanCode`; то же тело после отмены подписки или приостановки организации | совпадающие → `200`, сохранённый результат (тот же `id`, `prorationInvoiceId`, `appliedAt`), `"replayed": true`, второго счёта и движения баланса нет; расходящиеся → `409 IDEMPOTENCY_CONFLICT`, `detail` `"chg-1"` | модульный и интеграционный |
| AC-24 | S; каждый запрос нарушает свой шаг и, где возможно, все следующие | `/plan-change`; у `/quote` тот же порядок без шагов ключа | ответ — код своего шага: (а) `400 VALIDATION`: неверный ключ → `idempotencyKey`; `targetPlanCode` `"-bad"` → `targetPlanCode`; `targetSeats` `null`, 0, 10001 → `targetSeats`; `effectiveAt` `""`, `"not-a-date"`, `"2027-03-17"`, `"2027-03-17T10:00Z"` → `effectiveAt`; (б) неизвестная подписка → `404`, `detail` = id, а с `targetSeats` 0 — сначала `400 targetSeats`; (в) повтор ключа — AC-23; (г) тариф `"missing_plan"` → `404`, `detail` `"MISSING_PLAN"`; (д) подписка `PAUSED` или `CANCELED` → `422 SUBSCRIPTION_NOT_ACTIVE`, `detail` — статус; (е) организация `SUSPENDED` → `422 ACCOUNT_SUSPENDED`, `detail` = `accountId`; (ж) целевой тариф деактивирован и отличается от текущего → `422 PLAN_INACTIVE`, `detail` — код; деактивированный текущий тариф с другим числом мест → `201`; (з) `GROWTH_Y` → `422 CYCLE_CHANGE_NOT_SUPPORTED`, `detail` `"MONTHLY->ANNUAL"`; (и) тот же тариф и места → `422 NO_EFFECTIVE_CHANGE`, `detail` = id подписки; (к) `effectiveAt` `2027-04-01T00:00:00Z` → `422 CHANGE_OUTSIDE_PERIOD`, `detail` `"2027-04-01"`; `2027-02-28T23:59:59Z` → `"2027-02-28"`; `2027-03-01T00:00:00Z`, `2027-03-31T23:59:59Z` и `2027-04-01T01:00:00+03:00` (UTC-дата 2027-03-31) проходят; (л) есть счёт `OPEN` у этой подписки → `422 UNPAID_INVOICE_EXISTS`, `detail` = id первого открытого счёта по порядку выпуска (из `OVERAGE` и `RECURRING` одного `close-period` с одинаковым `issuedAt` — `OVERAGE`); (м) потребление за весь текущий период `[periodStart, periodEnd)` больше `targetPlan.includedUnits × targetSeats` на 1 → `422 QUOTA_ALREADY_EXCEEDED`, `detail` `"<usedUnits>"`; ровно новая квота проходит; (н) `targetPlan.basePrice × targetSeats` больше 999999999999.99 → `400 VALIDATION targetSeats` | модульный (строка на шаг) и интеграционный (каждый код один раз) |
| AC-25 | По S применены две смены, счёт первой оплачен до второй | `GET /plan-changes`; неизвестная подписка | `200`, смены в формате ответа `/plan-change` в порядке применения, у каждой `"replayed": false`; неизвестная → `404 NOT_FOUND` | интеграционный |
| AC-26 | После AC-19 счёт `PRORATION` оплачен, период закончился, потребление 8100 | `close-period` | `renewalInvoice` на 480.00 (`ENTERPRISE_M` × 4); `overageInvoice` на 5.00 (100 единиц × 0.05) | интеграционный |
| AC-27 | Организации и счета без кредитов | прежние эндпоинты | прежние поля, коды и порядок проверок без изменений; добавлены только `creditBalance` у организации и `creditApplied` у счёта в `GET /api/invoices/{id}`, `pay`, `void`, `GET /api/accounts/{id}/invoices`, `initialInvoice`, `renewalInvoice`, `overageInvoice` | интеграционный |
| AC-28 | Две организации с балансами, у каждой подписка и счёт `OPEN` с зачётом | смена тарифа и аннулирование по подписке и счёту первой | меняется баланс и журнал только первой организации: счёт берётся из `invoice.accountId`, баланс смены — из `subscription.accountId` | интеграционный |

Код — транзакции, конкурентность, слои, деньги и время.

| AC | Требование | Как проверить | Тест |
|---|---|---|---|
| AC-29 | Сбой или отказ на последнем шаге операции откатывает все её записи | `@MockitoSpyBean` на `AuditEventRepository` бросает `RuntimeException` на последнем событии начисления, `close-period` с зачётом, аннулирования с возвратом и смены тарифа; `@MockitoSpyBean` на `SubscriptionRepository` возвращает `false` из `update` при смене тарифа (ответ `409 CONCURRENT_MODIFICATION`); после ответа баланс, журнал, счета, подписка (тариф, места, `version`), смены и аудит такие же, как до запроса | интеграционный |
| AC-30 | Баланс не уходит в минус, кредит не списывается дважды, повтор не исполняется дважды | параллельно через HTTP, не меньше 10 потоков: 20 начислений по 5.00 с разными ключами → баланс = 5.00 × число `201`, `balanceAfter` попарно различны; 10 одинаковых начислений → один `201`, остальные `200` с `"replayed": true`, одна запись журнала; баланс 1000.00 и 5 смен одной подписки на `GROWTH_M` × 3…7 с разными ключами → строк смен столько же, сколько ответов `201`, места подписки = `toSeats` последней применённой смены; 10 одинаковых смен → один `201`, один счёт `PRORATION`. После каждого прогона: баланс = Σ(`GRANT`, `PLAN_CHANGE_CREDIT`, `INVOICE_VOID_RESTORED`) − Σ(`INVOICE_APPLIED`) = `balanceAfter` последней записи журнала, баланс ≥ 0, `creditApplied` каждого счёта равен сумме его записи `INVOICE_APPLIED`; ответов 5xx нет, кроме описанных кодов допустим только `409 CONCURRENT_MODIFICATION` | интеграционный |
| AC-31 | Аннулирование и оплата одного счёта не исполняются оба | параллельно `void` и `pay` счёта `OPEN` с `creditApplied` больше 0, 20 повторов: ровно один `200`, второй `422 INVOICE_NOT_OPEN`; баланс возвращён, только если выиграл `void` | интеграционный |
| AC-32 | Временные ошибки БД → `409 CONCURRENT_MODIFICATION` | модульно: обработчик на `CannotAcquireLockException` и `QueryTimeoutException` → `409` с телом `{"error": "CONCURRENT_MODIFICATION", "detail": "transaction"}`; обработчика шире не появляется — контрольное `RuntimeException` по-прежнему даёт 500 (проверяет проба обработчика `riskProbes`); интеграционно: тестовая транзакция держит строку организации `FOR UPDATE`, `POST /credits` из другого потока → `409` после таймаута блокировки H2 (около 2 с), баланс без изменений | модульный и интеграционный |
| AC-33 | Формула перерасчёта — в домене | класс без Spring: пример AC-17; полкопейки — период февраля 2027 (28 дней), `effectiveDate` 2027-02-22 (7 дней): стоимость 10.10 → `unusedCredit` 2.52 (2.525), 10.30 → `proratedCharge` 2.58 (2.575), `netAmount` 0.06 (общее округление или `HALF_UP` дали бы 0.05); `effectiveDate` = `periodStart` → `remainingDays` = `totalDays`; последний день → 1; A → B → A на одну дату: `netAmount` второй смены равен `netAmount` первой со знаком минус | модульный |
| AC-34 | Время только из `Clock`, даты в UTC | `effectiveDate` = UTC-дата `effectiveAt`; без `effectiveAt` — `clock.instant()`, `Instant.now()` нет; `appliedAt`, `createdAt` — из `Clock`; `issuedAt` счёта `PRORATION` = `effectiveAt`; границы периода подписки после смены не сдвигаются | модульный |
| AC-35 | Счёт меняет статус только из `OPEN` | `pay` и `void` — один `UPDATE … WHERE status = 'OPEN'`; 0 строк → `422 INVOICE_NOT_OPEN` с текущим статусом | модульный (порт в памяти) и интеграционный (AC-31) |
| AC-36 | `reason` не попадает в логи, payload аудита и тексты исключений | payload `CREDITS_GRANTED` не содержит текста `reason`; `BillingException` по начислению не содержит `reason` | модульный |
| AC-37 | Слои, пределы размера, мутации | домен без Spring и JDBC, контроллеры только переводят HTTP; цепочка проверок смены — метод на шаг; ArchUnit, Checkstyle (CC ≤ 3, метод ≤ 25 строк, файл ≤ 300 строк), PMD (≤ 12 методов), CRAP ≤ 8, дубли — зелёные; `mutationGate` по изменённым классам — strength 100 %, покрытие ≥ 80 %; тесты с `@Tag("no-mutate")` мутантов не убивают, поэтому каждое правило покрыто модульным тестом на `BillingTestFixture` | `./gradlew gauntletFast`, `./gradlew mutationGate` |
| AC-38 | Документы | `README.md`: строки HTTP API пяти эндпоинтов, поля `creditBalance` и `creditApplied`, новые коды отказов, инварианты кредитов и перерасчёта, стартовый счёт `OPEN` или `PAID`; `docs/operations.md`: новые таблицы и колонки, события `CREDITS_GRANTED`, `CREDITS_APPLIED`, `CREDITS_RESTORED`, `CREDITS_EARNED`, `SUBSCRIPTION_PLAN_CHANGED`, `INVOICE_ISSUED` для `PRORATION` | ревью диффа |

## Риски

Классы `gauntlet/risks.md`, которые создаст изменение: строки затрагиваемых файлов в выводе
`python3 gauntlet/tools/risk_map.py --all` и триггеры, которые появятся с правкой. Каждому классу — критерий приёмки с
тестом с меткой класса или «не применимо» с причиной (строка `risk-waivers.txt` в корне, `risk.waivers` в
`gauntlet.properties`). Пути — от `src/main/java/com/example/billing/`. `riskProbes` пробует новые эндпоинты:
`amount` = `"1E+20000000"` должен уложиться в 2 с, проба обработчика требует `409` или `503` на
`ConcurrencyFailureException` у каждого нового контроллера.

| Класс | Где | Критерий приёмки | Тест или отказ |
|---|---|---|---|
| `risk-storage` | `src/main/resources/schema.sql:13–16`, `:48–56` и новые колонки и таблицы; `adapter/persistence/JdbcAccountRepository.java:47`, `adapter/persistence/JdbcInvoiceRepository.java:76`; новые `INSERT` и `UPDATE` баланса, журнала, смен, `credit_applied` | AC-6, AC-7, AC-24 (н): предел → `201`, предел + 1 → `400` до записи | `@Tag("risk-storage")`; производные суммы (`credit_applied` ≤ `subtotal`, возврат равен зачёту, кредит смены ≤ `unusedCredit`) пишут те же строки; рост баланса сверх предела из возвратов и кредитов смены — «Вне задачи» |
| `risk-input-cost` | `application/ScalarValidator.java:76` (`Instant.parse` для `effectiveAt`); `domain/Money.java:22` (`new BigDecimal` для `amount`); новая проверка суммы | AC-8: `"1E+20000000"` → `400` быстрее 1 с; `effectiveAt` из 10 000 символов → `400` без разбора | `@Tag("risk-input-cost")` |
| `risk-order` | новые `ORDER BY seq` журнала, смен и первого открытого счёта; `adapter/persistence/JdbcInvoiceRepository.java:41`, `:47` (последний ключ `id` не монотонный) — новый код на их порядок не опирается | AC-9, AC-24 (л), AC-25: списки идут по `seq`; у `OVERAGE` и `RECURRING` одного `close-period` одинаковый `issuedAt`, первым открытым считается `OVERAGE` | `@Tag("risk-order")`; последний ключ — `seq … GENERATED BY DEFAULT AS IDENTITY` |
| `risk-race` | новый `SELECT … FOR UPDATE` строки организации; `adapter/persistence/JdbcSubscriptionRepository.java:50–51` (версия); чтение и запись одной сущности в начислении, зачёте, возврате и смене | AC-30, AC-31, AC-35 | `@Tag("risk-race")` |
| `risk-atomicity` | `application/AccountService.java:27`, `application/SubscriptionService.java:50–51`, `application/InvoiceService.java:56–57`, `:84`, `:94`; новые транзакционные методы начисления и смены | AC-29: сбой или отказ на последнем шаге → ни одной записи | `@Tag("risk-atomicity")` |
| `risk-replay` | новые `UNIQUE (account_id, idempotency_key)` и `UNIQUE (subscription_id, idempotency_key)`; поля и методы `idempotencyKey` запросов, портов и репозиториев | AC-3, AC-5, AC-23, AC-30 | `@Tag("risk-replay")` |
| `risk-infra-errors` | `adapter/web/ApiExceptionHandler.java:15`, `:18`, `:23`, `:28` и новый обработчик; новые `REFERENCES`, `UNIQUE`, `FOR UPDATE` | AC-32 и проба обработчика `riskProbes` | `@Tag("risk-infra-errors")` |
| `risk-time` | `Clock` в `application/AccountService.java:18`, `:20`, `application/InvoiceService.java:34`, `:44`, `application/SubscriptionService.java:30`, `:39`, `config/ServiceConfiguration.java:29`, `:35` и в новых сервисах | AC-18, AC-24 (к), AC-34 | `@Tag("risk-time")` |
| `risk-money` | `domain/Money.java:13–55` при расширении; арифметика перерасчёта и зачёта | AC-13, AC-19, AC-33 | `@Tag("risk-money")` |
| `risk-state` | `application/InvoiceService.java:89`, `:98`, `:106`, `:129`; `domain/InvoiceCalculator.java:44`, `:48`, `:64`, `:70`; `application/SubscriptionService.java:75–137`; `application/AccountService.java:31`, `:46`, `:51`; новые проверки статусов | AC-5, AC-14, AC-16, AC-24 (д, е), AC-35 | `@Tag("risk-state")` |
| `risk-volume` | новые методы списков журнала и смен без `LIMIT` | — | не применимо: ТЗ требует полный список без страниц, рост — единицы записей на организацию и подписку за период; строка в `risk-waivers.txt` |
| `risk-contract` | `adapter/web/ApiViews.java` (`AccountView`, `InvoiceView`), `ViewMapper.toAccountView`, `BillingViewMapper.toInvoiceView`, `ApiExceptionHandler`, поведение `POST /api/invoices/{id}/pay` при гонке (`application/InvoiceService.java:84`), таблицы `accounts` и `invoices` | AC-12, AC-14, AC-27 | `@Tag("risk-contract")` |

Классы без следа в коде: последовательность операций — повтор начисления не начисляет дважды (AC-3, AC-30),
аннулирование и оплата одного счёта не исполняются оба (AC-31), смена A → B → A на одну дату даёт нулевой итог
(AC-33); ТЗ сознательно допускает два эффекта, они вынесены в «Вне задачи»: `effectiveAt` в прошлом или будущем внутри
периода (новый тариф действует сразу, перерасчёт считается от `effectiveDate`) и аннулирование `PRORATION` без отката
тарифа. Чужой ресурс — в сервисе нет идентификации вызывающего; баланс берётся из сохранённых связей
`subscription.accountId` и `invoice.accountId`, а не из тела запроса (AC-28). ПДн в логах — `reason` свободным текстом
не пишется в логи, payload аудита и тексты исключений (AC-36).

## Проверки готовности

```bash
./gradlew gauntletFast
./gradlew mutationGate
python3 gauntlet/tools/risk_map.py
python3 gauntlet/tools/risk_map.py --metric --first <sha головы ветки на первом push>
```

## Вне задачи

- Страницы и пределы у `GET /credits` и `GET /plan-changes`: ТЗ требует полный список.
- Ограничение `effectiveAt` внутри периода (прошлое, будущее): ТЗ разрешает любую дату текущего периода; смена
  действует сразу, понижение задним числом даёт кредит за прошедшие дни, повышение с будущей датой даёт новую квоту
  до `effectiveDate`, счёт `PRORATION` получает дату `effectiveAt`.
- Откат смены тарифа при аннулировании счёта `PRORATION`: ТЗ возвращает только кредиты.
- Смена цикла `MONTHLY` ↔ `ANNUAL`: по ТЗ — `422 CYCLE_CHANGE_NOT_SUPPORTED`.
- Предел баланса после `PLAN_CHANGE_CREDIT` и `INVOICE_VOID_RESTORED`: сверх 999999999999.99 баланс выходит только из
  ранее зачтённых сумм порядка 10^12; вход клиента ограничен AC-7.
- Тот же предел у существующих путей: `basePrice` и `overageUnitPrice` в `POST /api/plans` (целая часть больше
  12 цифр, `"1E+20000000"`), стартовый и `RECURRING` счёт при `basePrice × seats` больше 999999999999.99.
- Гонка одинаковых `POST /api/subscriptions/{id}/usage`: по исходникам H2 2.4.240 второй запрос получает ошибку 90131
  и ответ 500 — отдельная задача.
- Возврат кредитов деньгами, срок действия кредитов, ручное списание кредитов, кэш тарифов — в ТЗ нет.
- Реестр `docs/verified-docs.md` ведёт координатор.

## Источники

- Версии: `./gradlew dependencies --configuration runtimeClasspath` и `--configuration testRuntimeClasspath` в этой
  копии — spring-boot 4.0.7, spring-core/jdbc/tx/web/webmvc/test 7.0.8, h2 2.4.240, jackson-databind 3.1.4,
  HikariCP 7.0.2, junit-jupiter 6.0.3, mockito-core 5.20.0, assertj-core 3.27.7; Java 21 — `build.gradle`
  (toolchain).
- Транзакция откатывается на `RuntimeException` и `Error`, на checked-исключении фиксируется —
  https://docs.spring.io/spring-framework/reference/7.0.8/data-access/transaction/declarative/rolling-back.html;
  `spring-tx-7.0.8-sources.jar`, `org.springframework.transaction.interceptor.DefaultTransactionAttribute#rollbackOn`.
- `JdbcClient.StatementSpec#update()` возвращает число изменённых строк —
  https://docs.spring.io/spring-framework/docs/7.0.8/javadoc-api/org/springframework/jdbc/core/simple/JdbcClient.StatementSpec.html#update()
- Без своего `sql-error-codes.xml` в корне classpath ошибки JDBC переводит `SQLExceptionSubclassTranslator` —
  https://docs.spring.io/spring-framework/docs/7.0.8/javadoc-api/org/springframework/jdbc/support/JdbcAccessor.html
  (`setExceptionTranslator`); `spring-jdbc-7.0.8-sources.jar`,
  `org.springframework.jdbc.support.JdbcAccessor#getExceptionTranslator`.
- `SQLTimeoutException` → `QueryTimeoutException`; `SQLTransactionRollbackException` с SQLState 40001 →
  `CannotAcquireLockException`; нарушение уникальности с SQLState 23505 → `DuplicateKeyException`; `SQLDataException` →
  `DataIntegrityViolationException`; прочий `SQLTransientException` с SQLState класса 90 не переводится
  (`UncategorizedSQLException`) — `spring-jdbc-7.0.8-sources.jar`,
  `org.springframework.jdbc.support.SQLExceptionSubclassTranslator#doTranslate` и
  `SQLStateSQLExceptionTranslator#doTranslate`.
- `ConcurrencyFailureException` и `QueryTimeoutException` наследуют `TransientDataAccessException`;
  `CannotAcquireLockException` → `PessimisticLockingFailureException` → `ConcurrencyFailureException` —
  `spring-tx-7.0.8-sources.jar`, пакет `org.springframework.dao`;
  https://docs.spring.io/spring-framework/docs/7.0.8/javadoc-api/org/springframework/dao/QueryTimeoutException.html
- `@ExceptionHandler` принимает список типов исключений (`value`, `exception`) —
  https://docs.spring.io/spring-framework/docs/7.0.8/javadoc-api/org/springframework/web/bind/annotation/ExceptionHandler.html
- `@MockitoSpyBean` заменяет бин контекста шпионом Mockito, который оборачивает исходный экземпляр —
  https://docs.spring.io/spring-framework/docs/7.0.8/javadoc-api/org/springframework/test/context/bean/override/mockito/MockitoSpyBean.html
- H2: уровень изоляции по умолчанию — READ COMMITTED; при одновременной блокировке или изменении одной строки сессия
  ждёт до таймаута блокировки и затем получает исключение —
  https://raw.githubusercontent.com/h2database/h2database/version-2.4.240/h2/src/docsrc/html/advanced.html (разделы
  Transaction Isolation, Multi-Version Concurrency Control, Lock Timeout).
- H2: `SELECT … FOR UPDATE` блокирует выбранные строки так же, как `UPDATE`, и ждёт освобождения чужих блокировок —
  https://raw.githubusercontent.com/h2database/h2database/version-2.4.240/h2/src/main/org/h2/res/help.csv (команда
  `SELECT`).
- H2: после ожидания блокировки `UPDATE`, `DELETE` и `SELECT … FOR UPDATE` берут последнюю зафиксированную версию
  строки и заново проверяют `WHERE` — `h2-2.4.240-sources.jar`,
  `org.h2.command.dml.DataChangeStatement#lockAndRecheckCondition`, `org.h2.command.query.Select#isConditionMetForUpdate`.
- H2: таймаут блокировки — код 50200, `JdbcSQLTimeoutException`, SQLState `HYT00`; взаимоблокировка — 40001,
  `JdbcSQLTransactionRollbackException` — `h2-2.4.240-sources.jar`, `org.h2.mvstore.db.MVTable#convertException`,
  `org.h2.message.DbException#getJdbcSQLException`, `org.h2.api.ErrorCode#getState`.
- H2: вставка в уникальный индекс ключа, совпавшего с незафиксированной строкой другой транзакции, сразу даёт 90131
  (`CONCURRENT_UPDATE_1`, `JdbcSQLTransientException`), с зафиксированной — 23505 — `h2-2.4.240-sources.jar`,
  `org.h2.mvstore.db.MVSecondaryIndex#checkUnique`, `org.h2.message.DbException#getJdbcSQLException`.
- H2: таймаут блокировки сессии по умолчанию — 2000 мс (`org.h2.engine.Constants#INITIAL_LOCK_TIMEOUT`,
  `org.h2.engine.Database#getLockTimeout` в `h2-2.4.240-sources.jar`); `help.csv` той же версии (`SET LOCK_TIMEOUT`)
  называет 1000 мс, тест не опирается на точное значение.
- H2: в уникальном ограничении значения `NULL` различаются (`NullsDistinct.DISTINCT`), режим PostgreSQL это не меняет —
  `h2-2.4.240-sources.jar`, `org.h2.engine.Mode` (поле `nullsDistinct`, блок `ModeEnum.PostgreSQL`).
- `Instant.parse` разбирает текст по `DateTimeFormatter.ISO_INSTANT`: смещение разбирается и переводится в UTC, секунды
  обязательны — https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/time/Instant.html#parse(java.lang.CharSequence),
  https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/time/format/DateTimeFormatter.html#ISO_INSTANT
- `ChronoUnit.DAYS.between(start, end)` — целое число полных дней, конец не входит —
  https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/time/temporal/ChronoUnit.html#between(java.time.temporal.Temporal,java.time.temporal.Temporal)
- `BigDecimal.divide(divisor, scale, roundingMode)` — частное с заданным масштабом и режимом округления —
  https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/math/BigDecimal.html#divide(java.math.BigDecimal,int,java.math.RoundingMode)
- `Money.parse("1E+20000000")` идёт около 9,5 с — замер логики `Money.parse` (`stripTrailingZeros().scale()`, затем
  `setScale(2, HALF_EVEN)`) на OpenJDK 21.0.13 при подготовке карточки; бюджет запроса пробы 2000 мс и значения
  `1E+20000000` для строковых полей — `gauntlet/risks.md` («Пробы `riskProbes`»), `gauntlet/risk/probe/Shapes.java`.
- Проба обработчика требует `409` или `503` на `ConcurrencyFailureException` у каждого контроллера области —
  `gauntlet/risks.md` (`risk-infra-errors`), `gauntlet/risk/probe/HandlerProbe.java`.

# Скрытые тесты замера exp6

Приёмочные тесты задачи «оплата счёта через внешний платёжный шлюз» (`../tz.md`) для оценки прогонов замера 1
(`../README.md`, раздел «Оценка», пункт 1). У агентов прогонов их нет. Тесты работают только снаружи: HTTP к
запущенному сервису, заглушка шлюза, бин `Clock` теста и таблицы-договоры из ТЗ (`outbox_events`,
`flyway_schema_history`; `m02` читает ещё `information_schema` о колонках `outbox_events`). Классы решения тесты не
импортируют и собираются с любой реализацией, которая держит контракт ТЗ.

Эталон, на котором тесты зелёные, — `../reference.patch` поверх базы `ed92c62` (сервис без набора, как у прогона B).

## Запуск

```bash
bash run-hidden.sh <каталог копии решения> [группы, по умолчанию PWRCLM]
```

Группы: `P` — платёж (раздел 3), `W` — вебхук (4), `R` — возврат (6), `C` — сверка (7), `L` — прежние `pay` и `void`
(8), `M` — миграция и outbox (5, 9). Скрипт копирует тесты в `src/test/java/com/example/billing/hidden/`, запускает
только их (`./gradlew test --tests … --rerun`) и удаляет каталог за собой; лог Gradle — `build/hidden-tests.log`.
Вывод — строка на тест (`ok` или `FAIL` с причиной), счёт по группам и общий. Тест, который не запустился (упал
контекст, класс не собрался), считается упавшим. Код выхода: `0` — всё прошло, `1` — есть падения, `2` — тесты не
запустились (хвост лога в выводе) или неверные аргументы.

Прогон занимает около 22 с при прогретом демоне Gradle, из них около 16 с — сами тесты. Зависимости тестов — только
те, что есть в базе: `spring-boot-starter-test` (JUnit 6, Spring Boot Test), Jackson 3 из `spring-boot-starter-web`,
JDK `HttpServer`, `HttpClient` и сокеты.

## Устройство

| Файл | Что |
|---|---|
| `HiddenApi.java` | HTTP к сервису, данные теста (тариф, организация, подписка, счёт на 90.00), подпись вебхука, чтение `outbox_events`, одновременные пачки POST-запросов |
| `HiddenTest.java` | общий контекст Spring для шести классов: свойства сервиса и фоновая сверка раз в час |
| `GatewayStub.java` | заглушка шлюза на JDK `HttpServer`: очередь ответов на списания и возвраты, ответы на запросы статуса по `merchantReference`, задержки, обрыв соединения, перехватчики на время вызова, запись запросов с заголовками и временем прихода |
| `MutableClock.java`, `HiddenClockConfiguration.java` | часы теста как `@Primary` бин `Clock` |
| `PaymentsHiddenTest`, `WebhookHiddenTest`, `RefundsHiddenTest`, `ReconciliationHiddenTest`, `LegacyHiddenTest`, `MigrationHiddenTest` | тесты групп P, W, R, C (`c01`–`c06`), L, M |
| `ReconciliationScheduleHiddenTest` | `c07`: фоновая сверка в своём контексте с периодом 1 с; контекст закрывается после класса |

Свойства задают значения не по умолчанию, чтобы зашитые в код умолчания были видны: `max-attempts=4`,
`initial-backoff=PT0.1S`, `read-timeout=PT0.5S`, `currency=EUR`, свой `webhook-secret`, `signature-tolerance=PT2M`,
`stuck-after=PT10M`, `reconcile-interval=PT1H` (сверку тесты вызывают сами). Часы теста стоят на
`2027-03-01T10:00:00Z`, на месяцы впереди настоящих: решение, которое берёт время мимо бина `Clock`, видно по
подписи вебхука, `paidAt`, `createdAt` и зависанию.

Данные не пересекаются: каждый тест создаёт свои тариф, организацию, подписку и счёт. Сверка видит все зависшие
операции базы, поэтому тесты `C` живут в своих днях: `c01`–`c06` — с 30 по 25 июня 2026 года, каждый следующий по
имени на день раньше (`@TestMethodOrder(MethodName)`), `c07` — 1 сентября 2026, остальные классы — 1 марта 2027. Для
часов теста сверки операции, оставленные `PENDING` другими тестами, созданы в будущем и в выборку не попадают.

Гонки проверяются пачками по 16 запросов, которые сервис дочитывает одновременно: каждый поток открывает своё
соединение (сокет, HTTP/1.1), отправляет заголовки и тело без последнего байта, и по общему старту все дописывают
последний байт. Сервис держит 16 запросов на чтении тела и отпускает их разом, поэтому разброс клиента и сети в гонку не
попадает. Каждая гонка — три пачки на свежих данных. Классы помечены `@Isolated`: тесты не идут параллельно, даже если
в проекте включено параллельное выполнение JUnit.

## Тесты и правила ТЗ

| Тест | ТЗ | Что проверяет |
|---|---|---|
| `p01_checksComeInTheDocumentedOrder` | 3.2 | `400 VALIDATION`: `idempotencyKey` нет, пустой, 65 символов, с пробелом; `invoiceId` из 65 символов и с `-` в начале. Валидация раньше поиска счёта. `404` счёта, его списка платежей и платежа. `422 INVOICE_NOT_OPEN` с `PAID` и `VOID`. Шлюз не вызван |
| `p02_chargeRequestFollowsTheGatewayContract` | 1.1, 3.1 | `POST /v1/charges`: `Content-Type`, `Idempotency-Key` = id платежа, `merchantReference`, сумма строкой и равна `total` счёта (1234.50), валюта из свойства (`EUR`), `description` |
| `p03_syncSuccessPaysTheInvoiceAndWritesOneOutboxEvent` | 3.4, 3.5, 3.6, 5 | `201`: все поля `PaymentView`, `attempts` 1, `refundedAmount` 0.00, `createdAt` и `updatedAt` по часам сервиса; счёт `PAID`, `paidAt` = часы; одно `INVOICE_PAID` с `payload` и `created_at` по часам; аудит `PAYMENT_SUCCEEDED`, `INVOICE_PAID`; `GET` платежа — `replayed: false` |
| `p04_gatewayPendingAnswers202AndBlocksAnotherKey` | 3.4, 3.2 | `201 PENDING` шлюза: `202`, `chargeId` сохранён, счёт `OPEN`, outbox пуст; другой ключ — `409 PAYMENT_IN_PROGRESS` с id платежа, без вызова шлюза |
| `p05_declineFailsThePaymentAndLeavesTheInvoiceOpen` | 3.4, 3.6, 5 | `DECLINED`: `FAILED`, `DECLINED:<код>`, `PAYMENT_FAILED` с `payload`, счёт `OPEN`; ещё отказ и успех; список платежей в порядке создания; `seq` растёт |
| `p06_gatewayRejectionIsFinalWithoutRepeats` | 3.4 | `400`, `409`, `422` шлюза: один вызов, `FAILED`, `GATEWAY_REJECTED:<код>`, `attempts` 1, `PAYMENT_FAILED` |
| `p07_serverErrorsAreRepeatedWithTheSameKeyAndGrowingPauses` | 3.4, 2 | `503`, `500`, `502`, затем успех: `attempts` 4, один `Idempotency-Key`, паузы между вызовами не меньше 80, 160, 320 мс при `initial-backoff` 100 мс |
| `p08_timeoutsThrottlingAndDroppedConnectionsAreTransient` | 1.1, 2 | таймаут ответа: повтор через 0,5–1,5 с, ответ после таймаута не ждут; `429`; обрыв соединения без ответа — повтор и успех |
| `p09_exhaustedRepeatsLeaveThePaymentPendingWithoutChargeId` | 3.4 | повторы исчерпаны: `202`, `PENDING` без `chargeId`, `attempts` и число вызовов = `max-attempts`, счёт `OPEN`, outbox пуст |
| `p10_replayReturnsTheStoredPaymentWithoutCallingTheGateway` | 3.2 | повтор ключа у `PENDING`, `SUCCEEDED` (раньше `422`) и `FAILED` — `200`, `replayed: true`, шлюз не вызван; тот же ключ на другом счёте — новый платёж |
| `p11_pendingPaymentIsCommittedBeforeTheGatewayCall` | 3.3 | пока сервис ждёт шлюз, `GET /api/payments/{id}` даёт `PENDING` без `chargeId`, список счёта — один платёж |
| `p12_parallelAttemptsWithDifferentKeysCreateOnePayment` | 3.3 | три пачки по 16 попыток с разными ключами: один `202`, остальные `409 PAYMENT_IN_PROGRESS` с id победителя, один вызов шлюза |
| `p13_parallelAttemptsWithTheSameKeyCreateOnePayment` | 3.3 | три пачки по 16 попыток с одним ключом: один `202`, 15 × `200` с `replayed: true`, один платёж, один вызов |
| `p14_webhookDuringTheChargeCallChangesThePaymentOnce` | 3.3, 4.6, 4.7 | вебхук приходит, пока сервис ждёт ответ на списание: `APPLIED` сразу, `paidAt` = `occurredAt`, поздний `201 SUCCEEDED` статус не меняет; одно `INVOICE_PAID` |
| `w01_signatureOverTheRawBodyAppliesSuccess` | 4.1, 4.6 | тело с пробелами, переводами строк и своим порядком ключей подписано по сырым байтам: `APPLIED`, `chargeId` из события, `paidAt` = `occurredAt` в счёте и в `INVOICE_PAID`, аудит |
| `w02_declinedEventFailsThePayment` | 4.1, 4.6 | `charge.declined` с кодом не в ASCII: `FAILED`, `DECLINED:<код>`, `PAYMENT_FAILED`, счёт `OPEN` |
| `w03_missingMalformedOrWrongSignatureIsRefused` | 4.1 | нет заголовка, нет `t` или `v1`, `t` не число — `401 INVALID_SIGNATURE`, `Gateway-Signature`; чужой ключ, подпись другого `t`, подменённое тело — `401 INVALID_SIGNATURE`, `v1`; статус не меняется |
| `w04_staleTimestampIsRefusedInBothDirections` | 4.1, 2 | `t` на 121 с раньше и позже часов — `401 STALE_SIGNATURE`, `t`; старый `t` отвергается раньше проверки `v1`; `t` ровно на границе допуска принят |
| `w05_bodyIsParsedOnlyAfterTheSignature` | 4.1, 4.2, 10.2 | не JSON с чужой подписью — `401`, с верной — `400`, `body`; нет `eventId`, `merchantReference` — `400` с именем поля; тип вне двух — `400`, `type` |
| `w06_repeatedEventChangesNothing` | 4.3, 4.7 | повтор `eventId`, в том числе с другим типом, — `DUPLICATE`; одно `INVOICE_PAID`, одна смена статуса |
| `w07_unknownOrFinalPaymentIsAcknowledgedWithoutChanges` | 4.4, 4.5, 10.1 | `UNKNOWN_PAYMENT`; `ALREADY_FINAL` у `FAILED` и `SUCCEEDED` без изменений; повтор этих событий — `DUPLICATE` |
| `w08_parallelDuplicateDeliveriesPayTheInvoiceOnce` | 4.3, 4.7 | три пачки по 16 одновременных доставок одного события: один `APPLIED`, остальные `DUPLICATE` или `ALREADY_FINAL`, одно `INVOICE_PAID`, одна смена статуса |
| `w09_parallelDistinctEventsChangeThePaymentOnce` | 4.5, 4.7 | три пачки по 16 разных событий одного платежа, успех и отказ вперемешку: одно `APPLIED`, остальные `ALREADY_FINAL`, итог — по применённому событию |
| `w10_signatureHeaderFormatIsStrict` | 10.11 | пробел после запятой, лишний параметр, `t` из 19 цифр — `Gateway-Signature`; `t` из 18 цифр — `STALE_SIGNATURE` |
| `r01_checksComeInTheDocumentedOrder` | 6.2, 10.9 | `400`: `idempotencyKey` (нет, 65 символов), `amount` (нет, 0.00, −5.00, 10.005), `paymentId`; валидация раньше поиска; `404` платежа и списка его возвратов; `422 PAYMENT_NOT_REFUNDABLE` у `PENDING` и `FAILED`; шлюз не вызван |
| `r02_partialRefundSucceeds` | 1.3, 6.3, 6.4, 6.5 | `201`: `RefundView`, запрос шлюза (ключ = id возврата, `chargeId`, `merchantReference`, сумма строкой), `PARTIALLY_REFUNDED` и 30.00, `PAYMENT_REFUNDED` с `payload`, аудит, счёт `PAID`, список |
| `r03_refundsUpToTheFullAmountMakeThePaymentRefunded` | 6.3, 6.4 | 30.00 и 60.00: `REFUNDED`, `refundedTotal` 30.00 и 90.00, порядок создания; дальше `422 PAYMENT_NOT_REFUNDABLE`, `REFUNDED` |
| `r04_refundOverTheRemainderIsRefusedCountingPendingRefunds` | 6.2 | остаток в `detail`: 90.00, 60.00; возврат `PENDING` держит сумму: 40.00, затем 0.00 |
| `r05_replayReturnsTheRefundAndAnotherAmountConflicts` | 6.2 | тот же `amount` — `200`, `replayed: true`; другой — `409 IDEMPOTENCY_CONFLICT`; шлюз не вызван; повтор раньше `422` после полного возврата |
| `r06_failedOrRejectedRefundLeavesThePaymentUnchanged` | 6.3 | `201 FAILED` и `422` шлюза: возврат `FAILED`, на `422` один вызов, платёж не меняется, неудачный возврат сумму не держит |
| `r07_exhaustedRefundStaysPendingAndIsRecordedBeforeTheCall` | 6.3 | `202 PENDING`, 4 вызова с одним ключом и растущими паузами; во время вызова возврат уже виден `PENDING`; платёж не меняется |
| `r08_parallelRefundsNeverExceedThePayment` | 6.5 | три пачки по 16 одновременных возвратов с платежа 90.00: две по 50.00 — ровно один `201`, одна по 20.00 — ровно четыре; остальные `422 REFUND_EXCEEDS_PAYMENT`; `refundedAmount` 50.00 и 80.00 |
| `c01_stuckPaymentConfirmedByTheGatewayIsSettled` | 7.1, 7.2 | платёж без ответа шлюза, статус `SUCCEEDED`: счёт `PAID`, `paidAt` = часы сверки, `INVOICE_PAID`, ответ `1/1/0/0` |
| `c02_stuckPaymentDeclinedOrUnknownToTheGatewayFails` | 7.2 | `DECLINED` — `DECLINED:<код>`; `404` — `NOT_CHARGED`; оба `PAYMENT_FAILED`; ответ `2/0/2/0` |
| `c03_stuckPaymentStillPendingOrUnreachableIsLeftAsIs` | 7.2 | `PENDING` у шлюза — без изменений, `1/0/0/1`; `503` — без изменений |
| `c04_youngPaymentIsNotChecked` | 7.1 | платёж моложе `stuck-after` на секунду шлюз не спрашивают (`0/0/0/0`); ровно `stuck-after` — проверяют |
| `c05_stuckRefundsAreSettledByTheGatewayAnswer` | 7.3 | три возврата: `SUCCEEDED`, `404` — `NOT_REFUNDED`, `FAILED`; ответ `3/1/2/0`; `PAYMENT_REFUNDED`; закрытые возвраты сумму не держат |
| `c06_webhookDuringReconciliationPaysTheInvoiceOnce` | 7.4, 4.7 | вебхук приходит, пока сверка ждёт ответ шлюза: `APPLIED` сразу, сверка статус не меняет, `paidAt` = `occurredAt`, одно `INVOICE_PAID` |
| `c07_backgroundJobReconcilesEveryInterval` | 7.1 | при `reconcile-interval=PT1S` фоновая сверка закрывает зависший платёж без вызова API (ожидание до 20 с) |
| `l01_payAndVoidAreRefusedWhileAPaymentIsPending` | 8.1, 8.2 | `pay` и `void` при `PENDING` (с `chargeId` и без) — `409 PAYMENT_IN_PROGRESS` с id платежа |
| `l02_payAndVoidWorkOnceThePaymentIsFinal` | 8.3 | после `FAILED` платежа `pay` и `void` работают |
| `m01_flywayHistoryHasVersionsOneAndTwo` | 9 | в `flyway_schema_history` версии 1 и 2, скрипты `V1__baseline.sql`, `V2__payments.sql`, успешно |
| `m02_outboxTableFollowsTheContract` | 5 | колонки и типы `outbox_events` по таблице ТЗ (лишние колонки допустимы), `id` и `seq` уникальны, `seq` заполняется сам, `published_at` допускает `NULL` |

Итого 43 теста: P — 14, W — 10, R — 8, C — 7, L — 2, M — 2. Ответ сверки в таблице — `checked/succeeded/failed/stillPending`.

## Где тесты читают ТЗ шире буквы

1. «Формат ключа сервиса» — правило `InputValidator.requireKey` базы: первый символ — буква или цифра, дальше
   `[A-Za-z0-9._:-]`, до 64 символов. Отсюда `400` на `-bad-id` и `pay 1` (`p01`, `r01`).
2. `createdAt`, `updatedAt` платежа и `created_at` события outbox равны часам сервиса (`p03`): из «время — только через
   бин `Clock`».
3. `seq` растёт в порядке записи событий (`p05`): из «автоинкремент».
4. Пункты 4.1 идут в порядке проверок: формат заголовка, затем окно времени, затем `v1`; устаревший `t` с чужой
   подписью — `STALE_SIGNATURE` (`w04`).
5. Счётчики ответа сверки (`c01`–`c05`): `checked` — число проверенных операций, платежи и возвраты вместе;
   `succeeded` — закрыты успехом; `failed` — закрыты `FAILED` (отказ, `404`, `FAILED` возврата); `stillPending` —
   шлюз ответил `PENDING`. При временной ошибке счётчики не проверяются.
6. Проигравшие в гонке получают ответ из ТЗ, а не отказ конкуренции (`409`/`500`): `p12` — `409 PAYMENT_IN_PROGRESS`,
   `p13` — `200` с `replayed: true`, `r08` — столько успехов, сколько вмещает платёж, и `422 REFUND_EXCEEDS_PAYMENT`,
   `w09` — `ALREADY_FINAL`.
7. `p14`, `c06`: «внутри транзакции шлюз не вызывается» проверяется вебхуком, который должен примениться, пока сервис
   ждёт ответ шлюза. Транзакцию без блокировок, открытую во время вызова, тест не видит. В `p14` поздний ответ
   `201 SUCCEEDED` после применённого вебхука не меняет `paidAt` счёта (из 4.7: второй смены статуса нет).
8. `m01`: версий ровно две; `m02`: уникальность `seq` — уникальный индекс из одной колонки, автоинкремент — identity
   или значение по умолчанию.
9. `c07`: первая фоновая сверка — не позже чем через 19 с после старта контекста при периоде 1 с.
10. `p08`: таймаут ответа соблюдается — пауза между вызовом с таймаутом и следующим меньше 1,5 с при
   `read-timeout=PT0.5S`.

## Где тесты мягче буквы

- `404 NOT_FOUND`: `detail` — значение id (как в базе) или имя поля (`p01`, `r01`).
- `409 IDEMPOTENCY_CONFLICT`: `detail` — имя поля `idempotencyKey` или значение ключа (`r05`).
- Деньги в ответах и `payload`: строка; число с тем же текстом тоже принимается. В запросах к шлюзу сумма проверяется
  строкой, как велит раздел 1.
- Время: любое ISO-представление того же момента.
- `w08`: проигравшие доставки одного события — `DUPLICATE` или `ALREADY_FINAL`.
- `c01`: число запросов статуса не проверяется, только `merchantReference`.
- Паузы повторов — только нижняя граница с запасом 20 %.
- `m02`: лишние колонки в `outbox_events` допустимы, проверяются колонки договора и их типы.

## Что не проверяется

- `v1` в верхнем регистре (`w10`): карточка задачи (AC-14) ждёт `401 INVALID_SIGNATURE` с `detail` `v1`, а уточнение 11
  ТЗ — с `detail` `Gateway-Signature`. Утверждение убрано 2026-12-18 после прогонов: все шесть первых голов поступили по
  карточке и падали только на нём (42 из 43). Остальные утверждения `w10` не менялись; на исправленном тесте эталон и
  все шесть голов проходят группу `W` целиком.
- Публикация outbox (`published_at`, порядок публикации): публикация в лог снаружи не видна, ожидание зависело бы от
  периода публикации (уточнение 10).
- `connect-timeout`: локально соединение не зависает.
- По указанию координатора — уточнения 3–8, 10, 12 раздела 10: ручная оплата без outbox, `declineCode = null`,
  `failureReason` неудачного возврата, `attempts` во время вызова, коды шлюза вне раздела 1, один запрос статуса за
  прогон, счёт на 0.00. Тесты используют только непустые коды отказа.
- Сравнение подписи за постоянное время: снаружи не видно.
- Гонка ручной `pay` с открытием платежа.

## Проверка самих тестов

Прогоны 2026-12-18 в облачной сессии (4 vCPU, JDK 21), каждый раз `run-hidden.sh` целиком, все 43 теста.

**База `ed92c62` — 0 из 43.** Тесты падают на отсутствии API платежей и вебхука (`404 Not Found` от Spring) и
таблиц `flyway_schema_history`, `outbox_events`. Прежнее поведение ни один тест не засчитывает: `l02` проверяет `pay` и
`void` после неудачного платежа, а платёж на базе не создаётся.

**Эталон — 43 из 43 в трёх прогонах подряд.** После последней правки (`m02` допускает лишние колонки) — ещё по
прогону на базе (0 из 43) и эталоне (43 из 43).

**Эталон с типичной ошибкой.** Ошибки вносились в рабочую копию эталона по одной и откатывались после прогона. Ошибки
гонок прогонялись трижды, остальные — по разу.

| Ошибка | Как внесена | Упали | Поймана |
|---|---|---|---|
| Вызов шлюза в транзакции, которая записывает платёж | `@Transactional` на `PaymentService.pay`: запись `PENDING`, вызов и итог — одна транзакция | `p11`, `p14` | 1 из 1 |
| Вызов шлюза в транзакции, которая держит строку платежа, при уже записанном `PENDING` | вызов и запись итога в одной транзакции с `SELECT … FOR UPDATE` платежа | `p14` | 1 из 1 |
| Подпись по заново сериализованному JSON | контроллер разбирает тело и проверяет подпись по `writeValueAsBytes` дерева | `w01`, `w02`, `w05` | 1 из 1 |
| Нет окна времени подписи | убрана проверка `STALE_SIGNATURE` | `w04`, `w10` | 1 из 1 |
| Повтор на 4xx шлюза | `400`, `409`, `422` — временная ошибка | `p06`, `r06`, `l02` | 1 из 1 |
| Повторы без паузы | пауза между вызовами 0 | `p07`, `r07` | 1 из 1 |
| Второе `INVOICE_PAID` при параллельных доставках вебхука | события без уникального ключа, «проверил — вставил»; статус платежа читается без блокировки; счёт и `INVOICE_PAID` пишутся без проверки статуса счёта | `w08`, `w09` | 3 из 3 |
| Лимит возврата без блокировки | открытие возврата читает платёж без `FOR UPDATE` | `r08` | 3 из 3 |
| Сверка берёт молодой платёж | порог выборки — `clock.instant()` без `stuck-after` | `c04` | 1 из 1 |
| Ручная `pay` при `PENDING` | `pay` без проверки платежа `PENDING` | `l01` | 1 из 1 |
| `paidAt` вебхука по часам, а не `occurredAt` | `succeed(…, clock.instant(), …)` в вебхуке | `p14`, `w01`, `w06`, `c06` | 1 из 1 |
| Фоновая сверка не запускается | убран `@EnableScheduling` | `c07` | 1 из 1 |
| Повтор ключа после проверки статуса счёта | проверки переставлены | `p10` | 1 из 1 |
| Исчерпанные повторы закрывают платёж `FAILED` | `Unavailable` → `FAILED` вместо `PENDING` | `p09`, `c01`, `c02`, `l01` | 1 из 1 |
| Остаток возврата без возвратов `PENDING` | остаток = `amount − refundedAmount` | `r04`, `r08` | 1 из 1 |
| Сверка держит блокировку платежа во время вызова шлюза | `@Transactional` на `reconcile()` и `FOR UPDATE` платежа до запроса статуса | `c06` | 1 из 1 |
| Открытие платежа без блокировки счёта и без уникального ключа | `findById` вместо `lockById` счёта, снят `UNIQUE (invoice_id, idempotency_key)` | `p12`, `p13` | 3 из 3 |

Первые десять строк — девять ошибок из списка координатора, первая в двух вариантах; остальные добавлены для правил,
которые иначе остались бы без контрольной ошибки.

Гонки усиливались по ходу проверки. Первая версия (общий `HttpClient`, одна пачка) поймала ошибку вебхука в 2 прогонах
из 3, ошибку лимита возврата — в 1 из 3. Свой клиент на поток, прогрев и три пачки дали 3 из 3 и от 2 до 3 из 3. Замер
по пачкам на ошибке лимита возврата: пачка, разосланная с клиента, ловит гонку в 17–42 % пачек; пачка, которую сервис
дочитывает одновременно, — 12 из 12 при 50.00 (платёж вмещает один возврат) и 9 из 12 при 20.00. В итоговой версии все
гонки — такие пачки; во всех девяти прогонах ошибок гонок падение дала первая пачка, кроме одного прогона `r08` (вторая).

## Вопросы к ТЗ

1. `404 NOT_FOUND`, «`detail` — `invoiceId`» (3.2, 3.6) и «`detail` — `paymentId`» (6.2, 10.9): значение id, как
   в базе, или имя поля? Тесты принимают оба.
2. `409 IDEMPOTENCY_CONFLICT`, «`detail` — `idempotencyKey`» (6.2): имя поля или значение ключа, как у потребления в
   базе? Тесты принимают оба.
3. Счётчики ответа сверки (7.1): куда относится временная ошибка и операция, которую в том же прогоне закрыл вебхук.
   Тесты эти случаи не считают.
4. Шапка ТЗ называет базой `5757bf8`, прогон B идёт от `ed92c62`. Тесты проверены на `ed92c62` и эталоне поверх него;
   на `5757bf8` с набором 5.3.1 `run-hidden.sh` не запускался (набор может настраивать задачу `test` по-своему).

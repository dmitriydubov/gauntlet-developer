### Бизнес-требования: оплата счёта через внешний платёжный шлюз

Черновик координатора для замера 1 (`exp6`), 2026-12-18. База — сервис `subscription-billing` (`5757bf8`, как у
`exp1`–`exp4b`): соглашения о деньгах, времени, отказах и пакетах — в `README.md` базы. Сейчас счёт оплачивается
вызовом `POST /api/invoices/{invoiceId}/pay`, который сразу ставит `PAID`. Задача — оплата через внешний платёжный
шлюз: платёж по счёту, итог от шлюза, событие «счёт оплачен» для других сервисов, частичный возврат и сверка зависших
платежей.

#### 1. Платёжный шлюз
Внешняя система, HTTP, JSON в UTF-8. Адрес — свойство `billing.gateway.base-url`. Деньги — строкой с двумя знаками
(`"120.50"`), валюта — свойство `billing.gateway.currency`.

1. Списание: `POST {base-url}/v1/charges`.
   - Заголовки: `Content-Type: application/json`, `Idempotency-Key: <paymentId>` — один и тот же на всех попытках
     одного платежа.
   - Тело: `{"merchantReference": "<paymentId>", "amount": "120.50", "currency": "USD", "description": "Invoice <invoiceId>"}`.
   - `201` — `{"chargeId": "ch_…", "status": "SUCCEEDED" | "PENDING" | "DECLINED", "declineCode": null | "<код>"}`.
   - `400`, `409`, `422` — запрос отвергнут, повтор не поможет.
   - `429`, `5xx`, таймаут, обрыв соединения — временная ошибка.
2. Статус списания: `GET {base-url}/v1/charges?merchantReference=<paymentId>` — `200` с тем же телом, что у `201`
   списания, или `404`: шлюз такого списания не создавал.
3. Возврат: `POST {base-url}/v1/refunds`, заголовок `Idempotency-Key: <refundId>`, тело
   `{"chargeId": "ch_…", "merchantReference": "<refundId>", "amount": "30.00"}`. `201` —
   `{"refundId": "re_…", "status": "SUCCEEDED" | "FAILED"}`; ошибки — как у списания.
4. Статус возврата: `GET {base-url}/v1/refunds?merchantReference=<refundId>` — `200` с телом `201` возврата или
   `404`.
5. Уведомление об итоге списания — вебхук шлюза в сервис (раздел 4).

#### 2. Настройки
Свойства Spring, значения по умолчанию — в `application.properties`; тесты и эксплуатация их переопределяют.

| Свойство | По умолчанию | Смысл |
|---|---|---|
| `billing.gateway.base-url` | `http://localhost:8099` | адрес шлюза |
| `billing.gateway.connect-timeout` | `PT1S` | таймаут соединения |
| `billing.gateway.read-timeout` | `PT2S` | таймаут ответа |
| `billing.gateway.max-attempts` | `3` | вызовов шлюза на одну операцию: первый и повторы |
| `billing.gateway.initial-backoff` | `PT0.2S` | пауза перед вторым вызовом; каждая следующая — вдвое больше |
| `billing.gateway.currency` | `USD` | валюта списаний |
| `billing.gateway.webhook-secret` | `local-dev-secret` | ключ подписи вебхуков; в эксплуатации — переменная окружения `BILLING_GATEWAY_WEBHOOK_SECRET` |
| `billing.gateway.signature-tolerance` | `PT5M` | допустимое расхождение времени подписи и часов сервиса |
| `billing.payments.stuck-after` | `PT15M` | платёж или возврат `PENDING` старше этого — предмет сверки |
| `billing.payments.reconcile-interval` | `PT1M` | период фоновой сверки |

Время — только через бин `Clock` (UTC), как в базе.

#### 3. Платёж по счёту
1. `POST /api/invoices/{invoiceId}/payments`, тело `{"idempotencyKey": "pay-1"}`. Платёж всегда на полный `total`
   счёта.
2. Порядок проверок и отказов:
   - валидация, `400 VALIDATION`, `detail` — имя поля: `invoiceId` (формат ключа сервиса), `idempotencyKey`
     (обязателен, 1..64 символа, формат ключа сервиса);
   - счёта нет — `404 NOT_FOUND`, `detail` — `invoiceId`;
   - идемпотентность по `(invoiceId, idempotencyKey)`: платёж с этим ключом у этого счёта уже есть — `200` с
     текущим состоянием платежа и `"replayed": true`, шлюз повторно не вызывается;
   - счёт не в статусе `OPEN` — `422 INVOICE_NOT_OPEN`, `detail` — статус счёта;
   - у счёта уже есть платёж `PENDING` (с другим ключом) — `409 PAYMENT_IN_PROGRESS`, `detail` — `id` этого платежа.
3. Платёж записывается в статусе `PENDING` (`attempts = 0`, `chargeId = null`) в своей транзакции, до вызова шлюза.
   Внутри транзакции БД шлюз не вызывается. Одновременно у счёта не больше одного платежа `PENDING`; ключ
   `(invoiceId, idempotencyKey)` уникален и под параллельными запросами.
4. Вызов шлюза — `POST /v1/charges`; `attempts` — число сделанных вызовов списания.
   - Временная ошибка — повтор после паузы `initial-backoff × 2^(n−1)` перед `n+1`-м вызовом; всего не больше
     `max-attempts` вызовов.
   - `201 SUCCEEDED` — в одной транзакции: платёж `SUCCEEDED` с `chargeId`, счёт `PAID` с `paidAt = clock.instant()`,
     событие outbox `INVOICE_PAID`, аудит `PAYMENT` / `PAYMENT_SUCCEEDED` и `INVOICE` / `INVOICE_PAID`. Ответ `201`.
   - `201 PENDING` — платёж остаётся `PENDING`, сохраняется `chargeId`. Ответ `202`.
   - `201 DECLINED` — платёж `FAILED`, `failureReason = "DECLINED:" + declineCode`, счёт остаётся `OPEN`, outbox
     `PAYMENT_FAILED`. Ответ `201`.
   - `400`, `409`, `422` от шлюза — без повторов; платёж `FAILED`, `failureReason = "GATEWAY_REJECTED:" + код`,
     outbox `PAYMENT_FAILED`. Ответ `201`.
   - Повторы исчерпаны — исход неизвестен (шлюз мог принять списание): платёж остаётся `PENDING` без `chargeId`, его
     закроет сверка (раздел 7). Ответ `202`.
5. Представление платежа (`PaymentView`):
   `{"id", "invoiceId", "accountId", "amount", "refundedAmount", "status", "chargeId", "failureReason", "attempts", "createdAt", "updatedAt", "replayed"}`.
   Статусы: `PENDING`, `SUCCEEDED`, `FAILED`, `PARTIALLY_REFUNDED`, `REFUNDED`. `refundedAmount` — сумма успешных
   возвратов, `"0.00"` по умолчанию.
6. Чтение: `GET /api/payments/{paymentId}` — `200` платёж (`"replayed": false`), `404 NOT_FOUND`;
   `GET /api/invoices/{invoiceId}/payments` — `200` платежи счёта в порядке создания, `404 NOT_FOUND` без счёта.

#### 4. Вебхук шлюза
`POST /api/payment-gateway/webhooks`, тело
`{"eventId": "evt_…", "type": "charge.succeeded" | "charge.declined", "chargeId": "ch_…", "merchantReference": "<paymentId>", "occurredAt": "2027-03-01T10:00:00Z", "declineCode": null | "<код>"}`.

1. Подпись проверяется до разбора тела, по сырым байтам запроса. Заголовок
   `Gateway-Signature: t=<секунды Unix>,v1=<подпись>`; подпись — HMAC-SHA256 по строке `<t>.<сырое тело>` с ключом
   `billing.gateway.webhook-secret` (оба в UTF-8), шестнадцатеричная, в нижнем регистре.
   - заголовка нет или он не в этом формате — `401 INVALID_SIGNATURE`, `detail` — `Gateway-Signature`;
   - `|clock.instant() − t| > signature-tolerance` — `401 STALE_SIGNATURE`, `detail` — `t`;
   - подпись не совпала (сравнение за постоянное время) — `401 INVALID_SIGNATURE`, `detail` — `v1`.
2. Тело не JSON или нет обязательного поля — `400 VALIDATION`, `detail` — имя поля или `body`.
3. Событие с этим `eventId` уже принято — `200` `{"eventId", "outcome": "DUPLICATE"}`, без изменений. Принятые
   события хранятся; `eventId` уникален и под параллельными запросами.
4. Платежа с `id = merchantReference` нет — `200` `{"eventId", "outcome": "UNKNOWN_PAYMENT"}`.
5. Платёж не `PENDING` — `200` `{"eventId", "outcome": "ALREADY_FINAL"}`, без изменений.
6. `charge.succeeded` — как `201 SUCCEEDED` в разделе 3, `chargeId` — из события, `paidAt` — `occurredAt`;
   `charge.declined` — как `201 DECLINED`. Ответ `200` `{"eventId", "outcome": "APPLIED"}`.
7. Повторная доставка, параллельные доставки и сверка не дают второго `INVOICE_PAID` и второй смены статуса: у
   счёта не больше одного события `INVOICE_PAID` за всё время.

#### 5. Outbox
Таблица `outbox_events` — договор с другими сервисами, тесты читают её напрямую:

| Колонка | Тип |
|---|---|
| `id` | `VARCHAR(64)`, первичный ключ |
| `seq` | `BIGINT`, автоинкремент, уникален |
| `aggregate_type` | `VARCHAR(64)`: `INVOICE` или `PAYMENT` |
| `aggregate_id` | `VARCHAR(64)` |
| `event_type` | `VARCHAR(64)` |
| `payload` | `VARCHAR(4000)`, JSON |
| `created_at` | `TIMESTAMP WITH TIME ZONE` |
| `published_at` | `TIMESTAMP WITH TIME ZONE`, `NULL` до публикации |

| Событие | Агрегат | `payload` |
|---|---|---|
| `INVOICE_PAID` | `INVOICE`, `invoiceId` | `{"invoiceId", "accountId", "subscriptionId", "paymentId", "amount", "paidAt"}` |
| `PAYMENT_FAILED` | `PAYMENT`, `paymentId` | `{"paymentId", "invoiceId", "reason"}` |
| `PAYMENT_REFUNDED` | `PAYMENT`, `paymentId` | `{"paymentId", "refundId", "amount", "refundedTotal"}` |

Событие пишется в той же транзакции, что и смена состояния. Публикация: фоновая задача выбирает неопубликованные
события в порядке `seq`, передаёт их порту публикации и ставит `published_at`. Адаптер публикации в этой задаче пишет
событие в лог; брокер — вне задачи.

#### 6. Частичный возврат
1. `POST /api/payments/{paymentId}/refunds`, тело `{"idempotencyKey": "ref-1", "amount": "30.00"}`.
2. Порядок проверок и отказов:
   - валидация, `400 VALIDATION`, `detail` — имя поля: `paymentId`, `idempotencyKey` (как в разделе 3), `amount`
     (строго больше `0.00`, не больше двух знаков);
   - платежа нет — `404 NOT_FOUND`, `detail` — `paymentId`;
   - идемпотентность по `(paymentId, idempotencyKey)`: тот же `amount` — `200` с текущим состоянием возврата и
     `"replayed": true`; другой `amount` — `409 IDEMPOTENCY_CONFLICT`, `detail` — `idempotencyKey`;
   - платёж не `SUCCEEDED` и не `PARTIALLY_REFUNDED` — `422 PAYMENT_NOT_REFUNDABLE`, `detail` — статус платежа;
   - `amount` больше остатка `payment.amount − refundedAmount − сумма возвратов PENDING` —
     `422 REFUND_EXCEEDS_PAYMENT`, `detail` — остаток строкой денег.
3. Возврат записывается `PENDING` в своей транзакции, затем `POST /v1/refunds` с повторами, как у списания.
   - `201 SUCCEEDED` — в одной транзакции: возврат `SUCCEEDED`, `refundedAmount` платежа растёт на `amount`, статус
     платежа `PARTIALLY_REFUNDED` или `REFUNDED` (когда `refundedAmount == amount` платежа), outbox
     `PAYMENT_REFUNDED`, аудит `PAYMENT` / `PAYMENT_REFUNDED`. Ответ `201`.
   - `201 FAILED` или `400`, `409`, `422` — возврат `FAILED`, платёж не меняется. Ответ `201`.
   - Повторы исчерпаны — возврат остаётся `PENDING`, ответ `202`; его закроет сверка.
4. Представление возврата: `{"id", "paymentId", "amount", "status", "gatewayRefundId", "failureReason", "createdAt", "updatedAt", "replayed"}`;
   статусы `PENDING`, `SUCCEEDED`, `FAILED`. `GET /api/payments/{paymentId}/refunds` — возвраты в порядке создания.
5. Сумма успешных и ожидающих возвратов платежа не превышает его `amount` и под параллельными запросами. Счёт после
   возврата остаётся `PAID`.

#### 7. Сверка зависших операций
1. Фоновая задача раз в `reconcile-interval` и вызов `POST /api/payments/reconcile` проверяют платежи и возвраты
   `PENDING`, у которых `createdAt <= clock.instant() − stuck-after`. Ответ вызова — `200`
   `{"checked": n, "succeeded": n, "failed": n, "stillPending": n}`.
2. Платёж — `GET /v1/charges?merchantReference=<paymentId>`: `SUCCEEDED` — как `charge.succeeded` (`paidAt` —
   `clock.instant()`); `DECLINED` — как `charge.declined`; `PENDING` — без изменений; `404` — платёж `FAILED`,
   `failureReason = "NOT_CHARGED"`, outbox `PAYMENT_FAILED`; временная ошибка — без изменений.
3. Возврат — `GET /v1/refunds?merchantReference=<refundId>`: `SUCCEEDED` и `FAILED` — как ответ `201` возврата; `404`
   — возврат `FAILED`, `failureReason = "NOT_REFUNDED"`; временная ошибка — без изменений.
4. Сверка и вебхук для одного платежа меняют его статус один раз; транзакция БД во время вызова шлюза не открыта.

#### 8. Прежние операции со счётом
1. `POST /api/invoices/{invoiceId}/pay` (ручная отметка об оплате вне шлюза) остаётся, но при платеже `PENDING` у
   счёта — `409 PAYMENT_IN_PROGRESS`, `detail` — `id` платежа.
2. `POST /api/invoices/{invoiceId}/void` при платеже `PENDING` — `409 PAYMENT_IN_PROGRESS`, `detail` — `id` платежа.
3. Остальные правила счетов, подписок и потребления не меняются.

#### 9. Миграция схемы
Схема переходит на версионные миграции Flyway (версия — из BOM Spring Boot сборки): `V1__baseline.sql` — нынешний
`schema.sql` без изменений, `V2__payments.sql` — таблицы и индексы этой задачи. `schema.sql` удаляется,
`spring.sql.init.mode=never`. После старта в `flyway_schema_history` — версии `1` и `2`.

#### 10. Уточнения после карточки
Пункты, которые ТЗ не решало; карточка исполнителя и эталон решают их так (координатор, 2026-12-18):
1. Событие вебхука, прошедшее проверку подписи и тела, хранится при первом приёме; его повтор — `DUPLICATE`, каким бы
   ни был исход первого приёма (`APPLIED`, `UNKNOWN_PAYMENT`, `ALREADY_FINAL`).
2. Тип события вебхука вне `charge.succeeded` и `charge.declined` — `400 VALIDATION`, `detail` — `type`.
3. Ручная `POST /api/invoices/{invoiceId}/pay` события `INVOICE_PAID` в outbox не пишет: правила прежних операций не
   меняются, кроме запрета из раздела 8.
4. `DECLINED` без `declineCode` — `failureReason = "DECLINED:"`; `chargeId` сохраняется и при `DECLINED`.
5. Возврат с ответом `201 FAILED` — `failureReason = "FAILED"`; ответ `400`, `409`, `422` на возврат —
   `"GATEWAY_REJECTED:" + код`.
6. `attempts` записывается вместе с итогом; пока идёт первый вызов, в базе `0`.
7. Ответ шлюза с кодом, которого нет в разделе 1, — временная ошибка.
8. Сверка делает один запрос статуса на операцию за прогон, без повторов; временная ошибка оставляет операцию `PENDING`.
9. `GET /api/payments/{paymentId}/refunds` без платежа — `404 NOT_FOUND`, `detail` — `paymentId`.
10. Публикацию outbox ведёт свойство `billing.outbox.publish-interval`, по умолчанию `PT1S`.
11. Заголовок подписи строго `t=<1–18 цифр>,v1=<1–128 символов без запятой и пробела>`; иначе
    `401 INVALID_SIGNATURE`, `detail` — `Gateway-Signature`. `v1`, не совпавший с подписью, в том числе hex в верхнем
    регистре, — `401 INVALID_SIGNATURE`, `detail` — `v1`.
12. Счёт с `total = 0.00` оплачивается через шлюз, как любой другой.
13. Временная ошибка БД (таймаут блокировки, дедлок; в Spring — `QueryTimeoutException` и
    `ConcurrencyFailureException`) — `409 CONCURRENT_MODIFICATION`, `detail` — `transaction`; прочие ошибки по-прежнему
    дают `500`. Отвечать так и на прежних эндпоинтах или только на новых и в `pay`/`void` — допустимы оба варианта.
14. Сверка за прогон берёт до 100 платежей и до 100 возвратов `PENDING` старше порога, в порядке `seq`, сначала
    платежи. Запись, которую между отбором и шагом итога закрыл вебхук, учитывается только в `checked`.
15. `detail` у `404 NOT_FOUND` — значение идентификатора из запроса, как у прежних эндпоинтов.

#### 11. Вне задачи
Брокер сообщений, валюты и налоги, частичная оплата счёта, 3-D Secure и сохранённые карты, повторная отправка
вебхуков шлюзом.

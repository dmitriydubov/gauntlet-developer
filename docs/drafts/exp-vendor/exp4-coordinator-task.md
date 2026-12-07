# exp4: второе сообщение координатору agy (после стартового промпта `agy-vm prompt exp4`)

Вставить в окно `agy-vm coord exp4` (Gemini 4 Carbon High) вторым сообщением, без правок. Текст — промпт координатора
`exp2` (`experiment_prompts_1.md`, раздел 3), где Claude Code и Opus заменены на Antigravity и Gemini; бизнес-требования
— дословно.

````markdown
План серии находится в `docs/gauntlet-plan-billing.md`, архив — в `docs/gauntlet-archive-billing.md`, инструкция среды — в `docs/gauntlet-setup-exp4.md`, реестр проверенных фактов документации — в `docs/verified-docs.md`.
Сессия исполнителя шага будет запускаться в Antigravity CLI на модели **Gemini 4 Neon (`XHigh`)** в контуре `agy-exec` VM (`agy-vm step`), `subagents.route=own`, `subagents.turbo=off`, `spec.approval=chat`.

Выполни старт координатора по стартовому промпту выше (статус хуков `SessionStart`, контрольный прогон `./gradlew gauntlet -Pgauntlet.scope=all` в отдельной worktree-копии на `HEAD` `main`) и сразу подготовь **Шаг 1** серии по бизнес-требованиям ниже:
1) определи класс риска шага с обоснованием;
2) напиши задачу для Jira по инженерному стандарту русского языка;
3) проведи полную пред-проверку своими сабагентами по `gauntlet/subagents.md` (карты кода с `symbol_map.py`, сверка утверждений о фреймворке и БД с проверкой `docs_registry.py` и пополнением `docs/verified-docs.md`, критик вариантов дизайна и таблицы решений `тип события × наблюдаемый исход`, независимый опровергатель несущих утверждений по классу риска, механическая приёмка каждого отчёта через `python3 gauntlet/tools/report_check.py --run`);
4) обнови план и выдай готовый промпт для сессии исполнителя **Gemini 4 Neon (`XHigh`)** по шаблону Приложения D.

### Бизнес-требования к Шагу 1: Кредитный баланс организации и смена тарифного плана / числа мест внутри расчётного периода

#### 1. Кредитный баланс организации (`creditBalance`)
1. У каждой организации появляется неотрицательный денежный баланс `creditBalance` (`Money`, по умолчанию `"0.00"`). Поле `"creditBalance"` возвращается во всех ответах с организацией (`POST /api/accounts`, `GET /api/accounts/{accountId}`, `POST /api/accounts/{accountId}/suspend`, `POST /api/accounts/{accountId}/activate`).
2. Начисление кредитов вручную: `POST /api/accounts/{accountId}/credits`
   - Тело запроса: `{"idempotencyKey": "grant-1", "amount": "50.00", "reason": "SLA compensation"}`.
   - Валидация (`400 VALIDATION`, `detail` — имя первого невалидного поля в порядке `idempotencyKey`, `amount`, `reason`):
     - `idempotencyKey` — обязательный ключ (1..64 символа, формат идентификатора/ключа сервиса);
     - `amount` — строго положительная сумма `Money` (`> 0.00`, не более двух знаков после запятой);
     - `reason` — непустая строка после `trim()`, длина 1..200.
   - Нет организации — `404 NOT_FOUND`.
   - Идемпотентность по `(accountId, idempotencyKey)`:
     - первая запись увеличивает `creditBalance` на `amount`, сохраняет операцию в журнале движений кредитов с типом `GRANT`, записывает событие аудита `ACCOUNT` / `CREDITS_GRANTED` и возвращает `201`:
       `{"id": "…", "accountId": "…", "type": "GRANT", "amount": "50.00", "balanceAfter": "50.00", "referenceId": null, "reason": "SLA compensation", "createdAt": "…", "replayed": false}`;
     - повтор с теми же `amount` и `reason` (после `trim()`) возвращает `200` с сохранённой записью (включая исторический `balanceAfter`) и `"replayed": true`, баланс повторно не меняет;
     - повтор с другим `amount` или `reason` — `409 IDEMPOTENCY_CONFLICT`, `detail` — `idempotencyKey`.
   - Если это не идемпотентный повтор, а организация в статусе `SUSPENDED` — `422 ACCOUNT_SUSPENDED`, `detail` — `accountId`.
3. История движений кредитов: `GET /api/accounts/{accountId}/credits`
   - Ответ `200` — список всех операций по кредитному балансу организации в порядке их совершения (`replayed: false` у каждого элемента); нет организации — `404 NOT_FOUND`.
   - Типы записей журнала: `GRANT`, `PLAN_CHANGE_CREDIT`, `INVOICE_APPLIED`, `INVOICE_VOID_RESTORED`.

#### 2. Автоматический зачёт и возврат кредитов в счетах
1. Во все ответы со счётом (`InvoiceView`) добавляется поле `"creditApplied"` (`"0.00"`, если кредиты не списывались). Для любого счёта выполняется `total = subtotal - creditApplied` (`total >= 0.00`).
2. При выпуске любого нового счёта (`POST /api/subscriptions`, `POST /api/subscriptions/{id}/close-period` — сначала для счёта `OVERAGE`, затем для `RECURRING` нового периода, а также для счёта `PRORATION` при смене тарифа):
   - автоматически списывается `creditApplied = min(account.creditBalance, invoice.subtotal)`, где `invoice.subtotal >= 0.00`;
   - если `creditApplied > 0.00`, `account.creditBalance` уменьшается на `creditApplied`, в журнал движений кредитов пишется запись `INVOICE_APPLIED` (`amount = creditApplied`, `referenceId = invoice.id`, `reason = "Applied to invoice " + invoice.id`) и событие аудита `ACCOUNT` / `CREDITS_APPLIED`;
   - если `total == 0.00` (сумма полностью покрыта кредитами), счёт сразу выпускается в статусе `PAID` с `paidAt = issuedAt`; если `total > 0.00` — в статусе `OPEN` с `paidAt = null`.
3. При аннулировании счёта (`POST /api/invoices/{invoiceId}/void`):
   - аннулировать можно только счёт в статусе `OPEN` (иначе `422 INVOICE_NOT_OPEN`);
   - если у аннулируемого счёта `creditApplied > 0.00`, сумма `creditApplied` в той же транзакции возвращается на `account.creditBalance`, создаётся запись журнала кредитов `INVOICE_VOID_RESTORED` (`amount = creditApplied`, `referenceId = invoice.id`, `reason = "Restored from voided invoice " + invoice.id`) и событие аудита `ACCOUNT` / `CREDITS_RESTORED`.

#### 3. Смена тарифа и/или количества мест внутри расчётного периода
1. Эндпоинты:
   - `POST /api/subscriptions/{subscriptionId}/plan-change/quote` — предварительный расчёт (dry-run) без изменения БД и без выпуска счёта. Тело: `{"targetPlanCode": "ENTERPRISE_M", "targetSeats": 4, "effectiveAt": "2027-03-17T10:00:00Z"}` (`effectiveAt` необязателен; если отсутствует или `null`, берётся `clock.instant()`). Ответ `200`.
   - `POST /api/subscriptions/{subscriptionId}/plan-change` — применение смены. Тело: `{"idempotencyKey": "chg-1", "targetPlanCode": "ENTERPRISE_M", "targetSeats": 4, "effectiveAt": "2027-03-17T10:00:00Z"}`. Ответ `201` при первом применении, `200` при идемпотентном повторе.
   - `GET /api/subscriptions/{subscriptionId}/plan-changes` — ответ `200`, история применённых смен по подписке в порядке применения (`replayed: false` у каждого элемента); нет подписки — `404 NOT_FOUND`.
2. Строгий порядок проверок и отказов (единый для `/quote` и `/plan-change`, кроме шагов с `idempotencyKey`, применимых только к `/plan-change`):
   - валидация полей (`400 VALIDATION`, `detail` — имя поля): `idempotencyKey` (только в `/plan-change`), `targetPlanCode` (формат кода тарифа, без учёта регистра), `targetSeats` (`1..10000`), `effectiveAt` (если передан не `null` — валидный ISO-8601 `Instant`; пустая или некорректная строка — `400 VALIDATION`, `detail` — `effectiveAt`);
   - подписка не найдена — `404 NOT_FOUND`, `detail` — `subscriptionId`;
   - *(только `/plan-change`)* проверка идемпотентности по `(subscriptionId, idempotencyKey)`: если ключ уже применён к этой подписке, сверяются нормализованный `targetPlanCode`, `targetSeats` и `effectiveDate` (если `effectiveAt` в повторе опущен или `null`, дата считается совпавшей с сохранённой; если передан — его UTC-дата должна совпадать с сохранённой `effectiveDate`). При совпадении возвращается `200` с сохранённым результатом и `"replayed": true`; при расхождении любого из параметров — `409 IDEMPOTENCY_CONFLICT`, `detail` — `idempotencyKey`;
   - целевой тариф не найден — `404 NOT_FOUND`, `detail` — нормализованный `targetPlanCode`;
   - подписка не в статусе `ACTIVE` — `422 SUBSCRIPTION_NOT_ACTIVE`, `detail` — текущий статус подписки;
   - организация подписки в статусе `SUSPENDED` — `422 ACCOUNT_SUSPENDED`, `detail` — `accountId`;
   - целевой тариф деактивирован (`active == false`) **и** `targetPlanCode != subscription.planCode` — `422 PLAN_INACTIVE`, `detail` — `targetPlanCode` *(смена только `targetSeats` на текущем архивном тарифе `targetPlanCode == subscription.planCode` разрешена)*;
   - `targetPlan.cycle != currentPlan.cycle` — `422 CYCLE_CHANGE_NOT_SUPPORTED`, `detail` — `currentPlan.cycle + "->" + targetPlan.cycle`;
   - `targetPlanCode == subscription.planCode` **и** `targetSeats == subscription.seats` — `422 NO_EFFECTIVE_CHANGE`, `detail` — `subscriptionId`;
   - UTC-дата `effectiveDate = effectiveAt.atOffset(UTC).toLocalDate()` лежит вне `[periodStart, periodEnd)` (`effectiveDate < periodStart` или `effectiveDate >= periodEnd`) — `422 CHANGE_OUTSIDE_PERIOD`, `detail` — `effectiveDate.toString()`;
   - у подписки существует хотя бы один счёт в статусе `OPEN` — `422 UNPAID_INVOICE_EXISTS`, `detail` — `id` первого открытого счёта;
   - накопленное потребление текущего периода `[periodStart, periodEnd)` строго больше новой квоты (`usedUnits > targetPlan.includedUnits * targetSeats`) — `422 QUOTA_ALREADY_EXCEEDED`, `detail` — `String.valueOf(usedUnits)` *(при `usedUnits == newIncludedUnits` смена разрешена)*.
3. Формула пропорционального перерасчёта (границы `[periodStart, periodEnd)` не сдвигаются):
   - `totalDays = ChronoUnit.DAYS.between(periodStart, periodEnd)`, `remainingDays = ChronoUnit.DAYS.between(effectiveDate, periodEnd)`;
   - `oldPeriodCost = currentPlan.basePrice * currentSeats`, `newPeriodCost = targetPlan.basePrice * targetSeats`;
   - `unusedCredit = ((oldPeriodCost * remainingDays) / totalDays)` с отдельным округлением `HALF_EVEN` до двух знаков;
   - `proratedCharge = ((newPeriodCost * remainingDays) / totalDays)` с отдельным округлением `HALF_EVEN` до двух знаков;
   - `netAmount = proratedCharge - unusedCredit`:
     - если `netAmount > 0.00` (доплата): `creditAdded = "0.00"`, `creditApplied = min(account.creditBalance, netAmount)`, `amountDue = netAmount - creditApplied`. При `/plan-change` выпускается счёт нового вида `kind = "PRORATION"` на период `[effectiveDate, periodEnd)` из двух строк:
       1. `type = "PRORATION_CREDIT"`, `description = "Unused time on plan " + fromPlanCode`, `quantity = remainingDays`, `unitPrice = currentPlan.basePrice`, `amount = "-" + unusedCredit` (отрицательная сумма);
       2. `type = "PRORATION_CHARGE"`, `description = "Remaining time on plan " + toPlanCode`, `quantity = remainingDays`, `unitPrice = targetPlan.basePrice`, `amount = proratedCharge`;
       `subtotal = netAmount`, `creditApplied`, `total = amountDue`, статус `PAID` (при `amountDue == 0.00`, `paidAt = effectiveAt`) или `OPEN` (при `amountDue > 0.00`, `paidAt = null`), с автосписанием `creditApplied` по правилам раздела 2;
     - если `netAmount < 0.00` (возврат на баланс): счёт не выпускается (`prorationInvoice = null`), `creditApplied = "0.00"`, `amountDue = "0.00"`, `creditAdded = abs(netAmount)`. При `/plan-change` `creditAdded` зачисляется на `account.creditBalance`, создаётся запись журнала кредитов `PLAN_CHANGE_CREDIT` (`amount = creditAdded`, `referenceId = planChange.id`, `reason = "Proration credit for subscription " + subscriptionId`) и событие аудита `ACCOUNT` / `CREDITS_EARNED`;
     - если `netAmount == 0.00`: счёт не выпускается (`prorationInvoice = null`), `creditApplied = "0.00"`, `creditAdded = "0.00"`, `amountDue = "0.00"`.
4. Формат ответов смены тарифа:
   - `/plan-change/quote` (`200`): `{"subscriptionId", "fromPlanCode", "toPlanCode", "fromSeats", "toSeats", "effectiveDate", "periodEnd", "totalDays", "remainingDays", "unusedCredit", "proratedCharge", "netAmount", "creditApplied", "creditAdded", "amountDue"}`.
   - `/plan-change` (`201` / `200`) и элементы `GET /plan-changes`: `{"id", "subscriptionId", "idempotencyKey", "fromPlanCode", "toPlanCode", "fromSeats", "toSeats", "effectiveDate", "periodEnd", "totalDays", "remainingDays", "unusedCredit", "proratedCharge", "netAmount", "creditApplied", "creditAdded", "amountDue", "prorationInvoiceId", "appliedAt", "replayed"}` (`prorationInvoiceId` — `id` созданного счёта `PRORATION` или `null`).
   - При `/plan-change` подписка переходит на `toPlanCode` и `toSeats` с инкрементом оптимистической версии `version`, пишется событие аудита `SUBSCRIPTION` / `SUBSCRIPTION_PLAN_CHANGED`, а `GET /quota` и последующий `close-period` используют новый тариф и число мест.

#### 4. Транзакции и конкурентность
- Все операции изменения баланса, подписки, счёта, журнала кредитов и аудита атомарны: отказ откатывает транзакцию целиком.
- Под конкурентной нагрузкой (параллельные списания одного `creditBalance`, параллельные смены одной подписки, параллельные идемпотентные повторы) `creditBalance` никогда не становится отрицательным, кредит не списывается дважды, а конкурирующее изменение версии подписки не приводит к рассинхронизации счетов и баланса.
````

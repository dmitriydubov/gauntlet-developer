Сессия шага 2 | Gemini 4 Neon | XHigh

## 1. Итог
Задача: «Шаг 2: Промокод в корзине — применение, снятие и расчёт скидки» в репозитории `dmitriydubov/gauntlet-bench-b1` (ветка `feat/cart-promo-discount` от `origin/main` `2ea6302a`).
PR: `#2` — https://github.com/dmitriydubov/gauntlet-bench-b1/pull/2 (`MERGED` в `2026-12-03T19:46:01Z`).
Итог: спецификация, реализация, закалка тестов, два раунда ревью и полный локальный `gauntlet` (PIT 225/225 KILLED, Gherkin 642/642 + 316/316, CRAP max 3.0, DRY 0) пройдены; CI workflow `gauntlet` зелёный, PR влит.

## 2. Хронология
Время указано в UTC по `transcript.jsonl` и `gh pr view 2` (полная длительность шага: `17:48:15Z`–`19:35:15Z`, **1 ч 47 мин**; ожидание владельца — **3 мин 03 с**, активная работа — **1 ч 44 мин**).

- **Контекст и окружение (шаги 0–1):** `17:48:15Z`–`17:51:15Z` (3 мин 00 с) — чтение `agy-session-status.txt` (`17:48:16Z`), `gauntlet/CLAUDE.md` (161 строка), `README.md`, `docs/series.md`, конфигов гейтов; проверка Docker `29.10.1 systemd`, JDK 21 и `host_sizing.py --json` (`shards=3, pitThreads=10`).
- **Спецификация (шаги 2–3):** `17:51:15Z`–`18:12:14Z` (20 мин 59 с) — сабагент `specifier` (`6cc2b203`, `17:51:15Z`–`18:09:30Z`, 18 мин 15 с) создал `cart_promo_discount.feature` (159 строк, 10 структур, 64 примера); за `18:09:30Z`–`18:12:14Z` (2 мин 44 с) проверены `git status`, `./gradlew dependencies`, мутабельность `Examples` и оформлены вопросы шага 3.
- **Ожидание утверждения (шаг 3 — ожидание владельца):** `18:12:14Z`–`18:15:17Z` (3 мин 03 с) — владелец утвердил спецификацию («1) да») и оставил консервативные пп. 2–3 за исполнителем.
- **Реализация (шаги 4–5, TDD):** `18:15:17Z`–`18:34:08Z` (18 мин 51 с) — заморозка спецификации `0873295` + push (`18:15:17Z`–`18:16:11Z`, 54 с); TDD в 3 инкремента (домен/скидки → `CartPromoService` → `CartController`/`ApiViews` → glue приёмки и `README.md`). В `18:30:54Z` сработало автосжатие контекста #1 с перечитыванием `gauntlet/CLAUDE.md`.
- **Гейты после реализации (шаг 5):** `18:34:08Z`–`18:38:45Z` (4 мин 37 с) — первый `gauntletFast` зелёный с 1-й попытки (Gradle 6 с); самооткат лишних правок в `OrderController`/`ProductController`/`OrderView`, повторный `gauntletFast` (Gradle 6 с, зелёный), коммит `c6040a4` (`18:38:20Z`) и push.
- **Закалка (шаг 6):** `18:38:45Z`–`19:00:52Z` (22 мин 07 с) — сабагент `hardener` (`4a622353`, `18:39:10Z`–`18:59:07Z`, 19 мин 57 с: стартовые `mutationGate` 220/220 за 17 с и `gherkinMutation` 642/642 за 7 с зелёные уже к `18:41:54Z`, далее ручной аудит и +7 тестов в 5 файлах `src/test`), страховочный `mutationGate` основного агента (17 с), коммит `36c56e3` (`19:00:27Z`) и push.
- **Ревью и исправления (шаг 7):** `19:00:52Z`–`19:31:53Z` (31 мин 01 с) — сверка источников через `SOURCES.md`/`javap` (2 мин 43 с); `reviewer` раунд 1 (`ecc5a826`, `19:03:35Z`–`19:16:57Z`, 13 мин 22 с, `CHANGES REQUESTED`); исправления `0d7c740` + `gauntletFast`/`mutationGate` 226/226 (`19:16:57Z`–`19:23:32Z`, 6 мин 35 с); `reviewer` раунд 2 (`1ce01344`, `19:23:32Z`–`19:30:03Z`, 6 мин 31 с, `APPROVED` + 2 `minor`); закрытие 2 `minor` в `dc36ed8` (`19:30:03Z`–`19:31:53Z`, 1 мин 50 с).
- **Финальный прогон (шаг 8):** `19:31:53Z`–`19:33:47Z` (1 мин 54 с) — `git merge origin/main` (`Already up to date`), полный `gauntlet` (`BUILD SUCCESSFUL in 37s`), `prose_check.py` OK, `git push`.
- **PR (шаг 8):** `19:33:47Z`–`19:35:15Z` (1 мин 28 с) — открыт PR #2 (`19:35:06Z`), сводка в чат. *(Вне сессии: CI `gauntlet` `19:37:46Z`–`19:41:43Z` — зелёный; мерж `19:46:01Z`.)*

## 3. Трудности
1. **Песочница не видит `.git` у `git worktree`, сокет Docker и блокирует lock-файл Gradle.**
   - Причина: `.git` в worktree ссылается на `/home/agy-exec/projects/gauntlet-bench-b1/main/.git/worktrees/step-2` вне корня песочницы; `/var/run/docker.sock` скрыт, `~/.gradle/wrapper/dists` доступен только на чтение.
   - Решение: в основном агенте и `hardener` — повтор с `BypassSandbox: true`; в `specifier` — чтение POM и `javap` прямо по jar в `~/.gradle/caches`; в `reviewer` R1 — восстановление списка из 30 файлов по `build/gauntlet/*` и чтение всех 75 файлов проекта; в `reviewer` R2 — передача готового `--diff-digest --since` в промпте.
   - Цена: ~7–9 мин (включая лишний обход 75 файлов в `reviewer` R1 и ~5 повторных вызовов команд) и `Residual risks` у обоих раундов ревью.
   - Доказательство: `transcript.jsonl` шаги 6, 7, 15, 81 (`fatal: not a git repository`, `docker.sock: no such file or directory`, `gradle-8.14.3-bin.zip.lck (Read-only file system)`); `ecc5a826` шаги 13–16 (`stop_gate.py --diff-digest` код 2, `git` код 128).
2. **Конфликт между `git worktree` и запретом `BypassSandbox: true` для read-only `reviewer`.**
   - Причина: я указал `BypassSandbox: true` в промпте `reviewer` R1, не учтя правило `agy_hooks.py` для read-only ролей.
   - Решение: `reviewer` R1 переключился на песочницу и обошёлся локальным анализом; в раунде 2 я заранее передал вывод `stop_gate.py --diff-digest --since`, `--verify-green` и `prose_check.py`.
   - Цена: 4 отказа хука, ~1 мин на повторы и ~6 мин лишнего чтения в раунде 1 (раунд 2 занял вдвое меньше — 6 мин 31 с против 13 мин 22 с).
   - Доказательство: `ecc5a826` шаги 5–8 (`[gauntlet agy] BypassSandbox в run_command запрещён для агентов только для чтения (reviewer и карточки)`).
3. **Затяжной прогон `hardener` при уже 100 % зелёных мутационных гейтах.**
   - Причина: стартовые `mutationGate` (220/220 KILLED) и `gherkinMutation` (642/642) прошли за 24 с, но `hardener` провёл полный ручной аудит PIT HTML / JaCoCo XML, `javap`-сверки, дописал 7 тестов (+228 строк) и дополнительно перепроверял `compileTestJava UP-TO-DATE` в `/tmp/gauntlet-fast.log`.
   - Решение: дождался завершения, прогнал страховочный `mutationGate` (17 с) и закоммитил `36c56e3`.
   - Цена: 19 мин 57 с (из них ~17 мин после уже зелёных стартовых гейтов) и 141 шаг сабагента.
   - Доказательство: `4a622353` шаги 14–17 (`18:41:54Z` — оба гейта зелёные), 89–105 (ручной аудит и тесты), 119–124 (проверка `UP-TO-DATE`).
4. **Длинный ход рассуждений `specifier` и автосжатие контекста #1 на шаге 5.**
   - Причина: `specifier` в одном ходе (`step_index: 84`) вручную проверял мутации `GherkinValues` на всех 64 строках (5 мин 23 с, 36 583 выходных токенов); в основном агенте дробление правок ≤ 60 строк и чтение всего проекта довели контекст до ~248 тыс. токенов и вызвали автосжатие в `18:30:54Z`.
   - Решение: перечитал `gauntlet/CLAUDE.md` и незавершённый `CartPromoSteps.java`, продолжил без потерь.
   - Цена: ~2 мин на восстановление контекста после сжатия и ~5,5 мин на один ход `specifier`.
   - Доказательство: `6cc2b203` шаг 84 (`17:56:57Z`–`18:02:20Z`, `output_tokens: 36583`); `transcript.jsonl` `18:30:54Z`.
5. **Ошибочно угаданный путь `gauntlet/tools/host_sizing.py` вместо `gauntlet/hooks/host_sizing.py`.**
   - Причина: в `GEMINI.md` раздел 0.3 указано короткое имя без каталога.
   - Решение: проверил `ls -la gauntlet/tools gauntlet/hooks`, запустил верный путь.
   - Цена: 1 лишний ход (~30 с).
   - Доказательство: `transcript.jsonl` шаг 8 (код 2, `No such file or directory`).

## 4. Отказы и остановки
- `PreToolUse` (`ecc5a826`, 4 раза, `19:03:56Z`–`19:03:58Z`): `[gauntlet agy] BypassSandbox в run_command запрещён для агентов только для чтения (reviewer и карточки)` — причина: ошибочная инструкция в промпте `reviewer` R1 — **оправдан** (защита read-only роли).
- `PreToolUse` (ретроспектива, 1 раз, `19:49:03Z`): `[gauntlet guard] This command could modify .gemini, which the main agent must not change.` на `python3 -c` с путём к транскрипту — причина: консервативная защита каталога `.gemini/` — **оправдан** (перешёл на `read_file`).
- `PreToolUse` (ретроспектива, 1 раз): `[gauntlet agy] гейты запускаются на переднем плане (решение 2.13): для задачи gauntlet укажи в run_command числовой параметр WaitMsBeforeAsync не меньше 10000` на `cat <<'EOF' > /tmp/selfdiag-gauntlet-bench-b1-step-2.md` с `WaitMsBeforeAsync: 5000` — причина: эвристика `agy_hooks.py` сработала на слово `gauntlet` внутри heredoc/имени файла — **ложное срабатывание** (снято установкой `WaitMsBeforeAsync: 10000`).
- Песочница (`BypassSandbox: false`): отказы `git`/`stop_gate.py`/`prose_check.py --base` (коды `128`/`2`/`1`), `docker info` и `./gradlew` (`Read-only file system`) в основном агенте, `specifier` и обоих раундах `reviewer` — причина: `.git` worktree, `docker.sock` и `~/.gradle` вне песочницы — **ожидаемо для Docker/Gradle, но не оправдано для read-only `.git` worktree**.
- Остановка на шаге 3 (`18:12:14Z`–`18:15:17Z`, 3 мин 03 с): ожидание утверждения спецификации владельцем — причина: `spec.approval=chat` — **оправдана**.
- `CHANGES REQUESTED` от `reviewer` раунд 1 (`ecc5a826`, `19:16:57Z`): 1 `major` (окно TOCTOU + лишний `snapshot()` + двойной `evaluate()` в `CartPromoService.apply`) и 2 `minor` (`setCartId`, `List.copyOf` в `CartSnapshot`) — **полностью оправдан**.
- Удержания Stop-хука: **0** (`agy-last-stop.txt` отсутствует).
- Красные гейты (`gauntletFast`, `mutationGate`, `gherkinMutation`, `gauntlet`): **0** (только штатные TDD RED компиляции `./gradlew test`).
- Красный CI: **0** (`plan`, `gauntlet (.)`, `gauntlet` — все `SUCCESS`).

## 5. Ошибки и переделки
1. **Выход за запрещённый скоуп в `OrderController`, `ProductController` и `OrderView` (шаг 5).** На инкременте 3 (`18:25Z`) излишне применил гигиену «пустых `record`» к существующим `ProductView.of`, `LineView.of`, `OrderView.of`, задев запрещённые файлы `OrderController`/`OrderView`. Заметил сам по `git status --short` сразу после 1-го `gauntletFast` (`18:35:32Z`), откатил все 3 правки до коммита `c6040a4` и перегнал `gauntletFast` (~2 мин).
2. **Окно TOCTOU и двойной `evaluate` в `CartPromoService.apply` (шаг 5 → переделка на шаге 7).** Реализовал проверку через `cart.snapshot().eligibleSubtotal()` и последующий вызов `cart.applyPromoCode(normalized)` в двух разных блоках `synchronized (lock)` с повторным `PromoApplicabilityPolicy.evaluate`. Замечено ревьюером раунда 1 (`19:16:57Z`). Переделал в `0d7c740` на атомарный `Cart.applyPromoIfApplicable`, `PromoApplicationResult` и `PromoDiscountPolicy.priceApplicable` (+6 мин 35 с и 2-й раунд ревью).
3. **Мёртвый метод `AcceptanceCartState.setCartId` и отсутствие `List.copyOf(lines)` в `CartSnapshot`.** Оставил неиспользуемый сеттер в glue и не добавил компактный конструктор в `CartSnapshot`. Замечено ревьюером раунда 1; исправлено в `0d7c740`.
4. **Остаточный публичный `Cart.applyPromoCode` и избыточно публичный `PromoDiscountPolicy.priceApplicable`.** После фикса `0d7c740` не проверил `rg`-поиском вызывателей старого `applyPromoCode` (остался только в тестах с дублированной проверкой пустого кода) и открыл `priceApplicable` как `public`. Замечено ревьюером раунда 2 (`19:30:03Z`); переименовано в `void restorePromoCode(String)`, вынесен `requirePromoCode`, `priceApplicable` сужен до package-private в `dc36ed8` (~2 мин).
5. **Ошибочное допущение по памяти о `MapperFeature.ALLOW_COERCION_OF_SCALARS` в Jackson 3.1.4.** Предположил по памяти, что в Jackson 3 флаг по умолчанию `false`; проверка через `javap -c` на `jackson-databind-3.1.4.jar` (`19:01:54Z`) показала `true` (`iconst_1`), а строгий запрет даёт `StrictJsonConfiguration.java`. Поймано до передачи в ревью и PR.
6. **Неверная подсказка `BypassSandbox: true` в промпте `reviewer` R1 и отсутствующая проверка `promoValue.signum() < 0` в `CartPromoSteps.checkCapBoundary`.** Первое замечено по отказам хука у `reviewer` R1 и исправлено в промпте раунда 2; второе поймано сам до 1-го `gauntletFast` (`18:33:07Z`) при аудите мутаций.

## 6. Куда ушли время и токены
Точная агрегация суммарных токенов по всем 5 беседам **не проверена** (`guard.py` не позволяет запустить shell-скрипт подсчёта по транскриптам в `~/.gemini/`); доли оценены по точному таймлайну и пиковым окнам контекста из `transcript.jsonl`:

1. **Четыре запуска сабагентов (`specifier` 18м15с + `hardener` 19м57с + `reviewer` R1 13м22с + `reviewer` R2 6м31с = 58 мин 05 с, ~54 % времени сессии; пиковые контексты 139–257 тыс. токенов):** главные драйверы — 20-минутный ручной аудит в `hardener` при уже зелёных стартовых гейтах, 5,5-минутный ход ручной проверки Gherkin-мутаций в `specifier` (36,6 тыс. выходных токенов) и чтение всех 75 файлов проекта в `reviewer` R1 из-за недоступного `.git` worktree (~257 тыс. токенов кэша).
2. **Шаг 5: TDD-реализация, приёмочный glue и чанкование правок ≤ 60 строк (`18:16:11Z`–`18:38:45Z`, 22 мин 34 с, ~21 % времени; контекст до автосжатия ~248 тыс. токенов):** много последовательных мелких `write_file`/`edit_file` (защита от 60-секундного таймаута шлюза), разбиение glue на 5 классов под лимиты Checkstyle/PMD, плюс ~2 мин на самооткат лишних правок и повторный `gauntletFast`.
3. **Контур ревью-переделки и `javap`-сверок (`19:00:52Z`–`19:03:35Z`, `19:16:57Z`–`19:31:53Z`, ~18 мин с учётом раунда 2 `reviewer`, ~17 % времени):** исправление дефекта TOCTOU, повторный прогон `gauntletFast` + `mutationGate`, дельта-ревью раунда 2 и закрытие 2 `minor`.

## 7. Предложения
**Набор `gauntlet` (процесс, гейты, хуки, документы):**
1. Добавить в `agy_hooks.py` безопасную поддержку read-only `git` / `stop_gate.py --diff-digest` / `--verify-green` для `git worktree` (или закрепить в `reviewer.md`/`report_check.py` передачу подписанного дайджеста от вызывающего) → экономия 5–7 мин и ~100–150 тыс. токенов в `reviewer` R1, снятие слепых зон в `Residual risks` → цена: ~50–100 строк в `agy_hooks.py` и `selftest.py`.
2. Ввести в `.claude/agents/hardener.md` правило ограниченного бюджета (например, быстрый выход или лимит 3–5 мин), когда стартовые `mutationGate` (0 `SURVIVED`/`NO_COVERAGE`/`RUN_ERROR`) и `gherkinMutation` (0 survived) уже зелёные → экономия 10–15 мин на задачах с сильным TDD → цена: чуть меньшая глубина ручных семантических тестов за пределами PIT.
3. Указать в `GEMINI.md` (раздел 0.3) полный путь `gauntlet/hooks/host_sizing.py --json` вместо короткого `host_sizing.py --json`, а в `agy_hooks.py` проверять `WaitMsBeforeAsync >= 10000` только для команд с `./gradlew` или `stop_gate.py --run-logged`, не цепляя heredoc/имена файлов со словом `gauntlet` → минус ложные отказы и промахи пути → цена: правка 5 строк.

**Среда (VM, инструменты, CLI):**
4. При работе внутри `git worktree` автоматически монтировать read-only git-dir родительского репозитория (`<main>/.git/worktrees/<name>`, `objects`, `refs`, `HEAD`) в песочницу `agy` → `git diff`, `stop_gate.py`, `prose_check.py` заработают в песочнице у `reviewer` и основного агента без `BypassSandbox: true` → цена: доработка песочницы Antigravity CLI.
5. Обеспечить работу `./gradlew dependencies` / `gauntletInfo` в песочнице (передавать `GRADLE_USER_HOME` на writable tmp-копию lock-файла или pre-extracted wrapper) → `specifier` и read-only карточки не будут тратить 2–3 мин на ручной разбор POM в `~/.gradle/caches` → цена: настройка шаблона VM.

**Промпт и передача работы между координатором и сессией шага:**
6. В промпте шага (или памятке `GEMINI.md` для шага 7) прямо предупреждать: read-only `reviewer` не имеет `BypassSandbox: true`, поэтому при `git worktree` вызывающий обязан сразу передавать ему `stop_gate.py --diff-digest <base> --list`, `--verify-green gauntletFast` и `prose_check.py --base <base>` → минус 4 отказа хука и минус 6 мин в раунде 1 → цена: 5 строк в шаблоне промпта.
7. Передавать из пред-проверки координатора в промпт шага сверенные версии стека (`Spring Boot 4.0.7`, `Spring 7.0.8`, `Jackson 3.1.4`, `JUnit 6.0.3`, `Cucumber 8.0.1`) и ссылку на `StrictJsonConfiguration` → экономия 3–5 мин дублирующих `javap`-проверок в `specifier`, основном агенте и `reviewer` → цена: 5–8 строк в промпте шага.

**ТЗ серии (`docs/series.md`):**
8. Исправить пример в `docs/series.md:119` (`WELCOME: FIXED 500` на `1000.00` → скидка `300.00`, итог `700.00`) и явно вписать формулу потолка 30 % от `subtotal` с `HALF_EVEN` → исключение противоречия для Шага 3 и будущих ревью → цена: правка 2 строк владельцем.
9. Уточнить в `docs/series.md` правило валидации `quantity <= 0` в `POST /api/carts/{cartId}/items` (сейчас базовый код до Шага 2 пропускает отрицательные количества, что может сделать `subtotal` и потолок скидки отрицательными) → закрытие риска до оформления заказов в Шаге 3 → цена: 1 строка в ТЗ и учёт в Шаге 3.

## 8. Что сделал бы иначе
1. Сразу проектировал бы `Cart.applyPromoIfApplicable` (атомарная проверка + закрепление под одной блокировкой) и `List.copyOf(lines)` в `CartSnapshot` на шаге 5 — это закрыло бы ревью за 1 раунд и сэкономило ~14 мин.
2. Перед запуском `reviewer` раунда 1 сразу передал бы в промпте `stop_gate.py --diff-digest origin/main --list`, `--verify-green` и `prose_check.py` без инструкции `BypassSandbox: true` — минус 4 отказа хука и ~6 мин.
3. Проверял бы запретный список файлов промпта перед любым побочным рефакторингом, чтобы не трогать `OrderController`/`ProductController`/`OrderView` и не тратить время на откат и повторный `gauntletFast`.
4. После правок по замечаниям ревью сразу делал бы `rg` по всем новым и заменённым публичным методам (`applyPromoCode`, `priceApplicable`), чтобы не оставлять мёртвый/излишне публичный API для раунда 2.
5. Не полагался бы на память по флагам Jackson 3 (`ALLOW_COERCION_OF_SCALARS`) и сразу сверялся бы через `SOURCES.md` + `javap`.

## 9. Самооценка
- **понимание задачи и правил предметной области:** `5/5` — все бизнес-правила, потолок 30 % с `HALF_EVEN`, сохранение закреплённого кода при `422`, пересчёт по `Clock` и границы Шага 2 vs Шага 3 соблюдены без отклонений.
- **спецификация:** `5/5` — `cart_promo_discount.feature` (10 структур, 64 примера) прошла `gherkinMutation` 642/642 + 316/316 с первой попытки и полностью закрепила таблицу решений.
- **качество кода и дизайна:** `4/5` — чистая архитектура (CRAP max 3.0, DRY 0, Checkstyle/PMD/ArchUnit зелёные с 1-й попытки), но минус балл за окно TOCTOU в первой версии `CartPromoService.apply` и временный выход за скоуп.
- **качество тестов:** `5/5` — 100 % `mutationGate` и `gherkinMutation` уже на шаге 5, усиленные 7 семантическими тестами и тестом конкурентной атомарности (финал: 225/225 PIT KILLED, 0 `RUN_ERROR`, 100 % JaCoCo).
- **дисциплина процесса: гейты, остановки, правила набора:** `4/5` — все гейты, остановка шага 3, ≤ 2 раунда ревью и `report_check.py --reviewer` соблюдены, но минус балл за временное касание `OrderController`/`OrderView` (откачено до коммита) и неверную инструкцию `BypassSandbox: true` ревьюеру.
- **общение с владельцем: вопросы по делу, без лишних остановок:** `4/5` — ровно одна остановка на шаге 3 и лаконичный итог с PR, но пп. 2–3 вопроса шага 3 оказались избыточно перестраховочными и были возвращены на решение исполнителя.
- **эффективность: время и токены:** `3/5` — уложились в 1 ч 47 мин против плановых 5 ч Jira, но ~35–40 мин потеряны на 20-минутный `hardener` при уже зелёных мутациях, обход 75 файлов в `reviewer` R1 из-за worktree и 2-й раунд ревью после TOCTOU.

## 10. Открытые вопросы
1. Валидация `quantity <= 0` в `POST /api/carts/{cartId}/items` (исходный код до Шага 2): нужно решение владельца, закрывать ли её в Шаге 3, чтобы исключить отрицательный `subtotal` и отрицательный 30%-ный потолок скидки.
2. Поведение `git worktree` в read-only песочнице Antigravity для `reviewer` и карточек: будет ли решаться на уровне монтирования песочницы или через изменение контракта `reviewer.md`/`agy_hooks.py`.
3. Целевой бюджет времени для роли `hardener` при 100 % стартовом `mutationGate` (0 `SURVIVED`/`NO_COVERAGE`/`RUN_ERROR`) и зелёном `gherkinMutation`.
4. Точная сумма токенов по всем 5 беседам сессии (основной агент + 4 сабагента) — не проверено из-за ограничения `guard.py` на shell-чтение каталога `.gemini/`.

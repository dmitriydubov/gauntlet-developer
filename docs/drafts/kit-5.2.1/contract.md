# Ревизия 5.2.1 — CI в бесплатных лимитах и правки по замеру exp4b (контракт, редакция 3)

Источники: решения владельца 2026-12-11 — оплату Actions не починить, CI живёт в бесплатных лимитах, риск принят;
план после замера в силе. Замер exp4b — `docs/drafts/exp4b/results.md`. История прогонов `dmitriydubov/rvl-online`.
Контракт 5.2.0, п. 14.4. Ссылки на код — на бандл 5.2.0 (`main`, `b14d516`).

Редакция 1 — черновик с вопросами владельцу (раздел 9); редакция 2 (2026-12-11) — решения владельца (раздел 11);
редакция 3 (2026-12-11) — причина `startup_failure` в публичных репозиториях (раздел 6).

## 1. Сейчас

1. Приватные репозитории гоняют CI только в бесплатных минутах Actions. В rvl-online последний успешный прогон —
   2026-12-02. С 2026-12-08 по 2026-12-10 все 29 прогонов `gauntlet` и 70 прогонов `gauntlet kit` закончились
   `failure` с аннотацией задания «The job was not started because recent account payments have failed or your
   spending limit needs to be increased» (например, прогоны `48542027761` и `48580339422`).
2. Расход в ноябре (rvl-online, длительность прогонов): `gauntlet` на `pull_request` — 71 прогон, около 1 900 мин;
   `schedule` — 2 прогона, 148 мин; `gauntlet kit` — 27 прогонов по одному заданию (GitHub округляет каждое задание
   до минуты вверх).
3. Откуда расход в `.github/workflows/gauntlet.yml` и `gauntlet-kit.yml`:
   - задание `plan` строит матрицу из всех охраняемых сборок: досягаемость одной сборки из другой по путям не
     определить (комментарий в `plan`), поэтому PR только с документами `project_files/` гоняет обе сборки rvl-online;
   - `schedule` каждую ночь гоняет `scope=all` и парную сверку ускорителей, даже если `main` не менялась;
   - `gauntlet kit` срабатывает на `edited` — правка заголовка или описания PR (на `exp4b#1` второе срабатывание
     пришло от обновления описания);
   - таймаут задания `build` — 360 мин.
4. Когда задания не стартовали, `daily` не может закончить работу. `gauntlet/RULES.md`, «Готово», п. 4: «CI `gauntlet`
   на PR зелёный. Красный — чини в той же ветке»; `GEMINI.md` адаптера, раздел 1, п. 4: `gh pr checks --watch`,
   «красное чини в той же ветке». Незапущенное задание выглядит красным, а чинить исполнителю нечего.
5. Правило выката (`gauntlet/PROCESS.md:101`, `gauntlet/REFERENCE.md`, раздел 2): в прод — только коммит основной
   ветки с успешным статус-чеком `gauntlet (scope=all)`. Чек создаёт токен workflow; без минут его не будет.
6. В публичных репозиториях `gauntlet kit` заканчивается `startup_failure` (стенд `gauntlet-bench#3`, `exp4b#1`;
   прогоны `48626832730`, `48809568081`, `48810233513`). Тот же файл в rvl-online задания создаёт — их останавливает
   только биллинг. Текст ошибки из интерфейса (п. 14.4 контракта 5.2.0): «GitHub restricts `pull_request_target` on
   public repositories by default. To allow the event trigger, configure an Actions policy». Раздел 6.
7. Обновление до 5.1+ не называет базовый список старого долга `gauntlet/config/risk-baseline.txt`: о нём молчат
   `gauntlet/INSTALL.md`, `kit_update.py` и `install.sh`. На стенде exp4b список пуст, и `scope=all` красный
   (на `main` — 106 триггеров `riskCensus` и 18 находок `riskProbes`); с построенным списком (112 записей) зелёный.
8. `agy` 1.5.29: хуки `daily` работают — строка статуса сессии exp4b
   (`[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast`).

## 2. Что делает ревизия

| № | Что | Где |
|---|---|---|
| 1 | Состояние «CI не запустился» отдельно от красного CI | `gauntlet/tools/ci_status.py`, `RULES.md`, `GEMINI.md`, `templates/pr-body.md` |
| 2 | Экономия минут Actions | `gauntlet.yml`, `gauntlet-kit.yml` |
| 3 | Выпуск без минут Actions: правило прежнее | `REFERENCE.md`, раздел 2 |
| 4 | Старт `gauntlet kit` в публичных репозиториях: шаг политики Actions | `INSTALL.md`, `install.sh`, `kit_update.py`, `ci_status.py`, `REFERENCE.md` |
| 5 | Базовый список старого долга при установке и обновлении | `INSTALL.md`, `kit_update.py`, `gauntletInfo` |
| 6 | `agy` 1.5.29 в таблице адаптера | `adapters/antigravity/README.md` |

## 3. «CI не запустился»

- `python3 gauntlet/tools/ci_status.py --pr <n>` читает через `gh api` проверки головы PR и печатает по строке на
  проверку и итог: `passed`, `failed`, `not-started` или `pending`. `not-started` — аннотация задания о биллинге,
  лимите расходов или минутах, прогон с `startup_failure`; причина приводится дословно. Коды выхода различают все
  четыре итога.
- `RULES.md`, «Готово», п. 4, и `GEMINI.md`, раздел 1, п. 4: при `not-started` исполнитель гоняет полный `gauntlet` на голове
  PR локально (`stop_gate.py --run-logged gauntlet`), кладёт его строки и строку `ci_status.py` в раздел «Гейты»
  описания PR и заканчивает работу. При `failed` — как сейчас: чинить в той же ветке.
- Предел `RULES.md` — 6 000 символов (`RULES_MAX_CHARS`); шаблон — 5 787, заполненный файл exp4b — 5 954. Правка
  п. 4 не удлиняет шаблон: подробности — в `REFERENCE.md`, в п. 4 — ссылка.
- Хуки Stop не меняются: они держат `gauntletFast`.

## 4. Минуты Actions

- `plan` при `pull_request` и `scope=changed` даёт пустую матрицу, только когда PR не меняет ни одного файла сборок
  и общих файлов. Файлы сборки — исходники (`src/**`), файлы Gradle (`build.gradle*`, `settings.gradle*`,
  `gradle.properties`, `gradle/**`, `gradlew*`) и объявленные входы (`test.inputs`, `acceptance.inputs`). Общие файлы —
  набор (`gauntlet/`), корневые файлы Gradle и workflow. Так PR только с `README.md`, `docs/` или `project_files/`
  пропускается и в корневой сборке. Иначе — все сборки, как сейчас. Пустая матрица — итоговое задание `gauntlet`
  зелёное со строкой «no guarded build changed»; имя обязательной проверки не меняется.
- `schedule` не гоняет сборку, если на голове `main` уже есть успешный `gauntlet (scope=all)`. Парная сверка
  ускорителей — раз в неделю, в воскресном прогоне `schedule` (решение 11.2); пропуск без изменений `main` действует и
  на неё.
- `gauntlet kit` на `edited` без смены базовой ветки (`github.event.changes.base`) пропускается условием задания:
  пропущенное задание минут не тратит.
- Таймаут `build` при `scope=changed` — 120 мин (решение 11.4); `scope=all` оставляет 360.
- Оценка координатора по rvl-online за ноябрь: пустую матрицу получили бы 24 прогона PR из 71 — 638 мин из 1 897
  (около трети). Метод: файлы PR — `compare` базы PR с головой прогона; файл сборки — по правилу выше, с объявленными
  входами модулей (`data-reference/docs/openapi.yaml`, `contract-service/docs/operations.md`).

## 5. Выпуск без минут Actions

Правило выката прежнее (решение 11.1): в прод — только коммит основной ветки с успешным `gauntlet (scope=all)` от
Actions. Когда минут нет, выпуск ждёт минут следующего месяца. `REFERENCE.md`, раздел 2, называет это прямо и даёт
команду ручного прогона для выпуска — `workflow_dispatch` со `scope=all` на SHA основной ветки. Экономия раздела 4
оставляет минуты на этот прогон.

## 6. Старт `gauntlet kit` в публичных репозиториях

Причина — политика GitHub по умолчанию: в публичных репозиториях без своей политики событий Actions workflow с
`pull_request_target` не запускаются; в приватных и внутренних политика не действует; принудительно — с 2026-12-02
(https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target). Разрешает владелец:
Settings → Actions → Policies, политика с правилом событий, разрешающим `pull_request_target`, и областью — путь
`.github/workflows/gauntlet-kit.yml` (https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution;
REST — `POST /repos/{owner}/{repo}/actions/policies`, `conditions.workflow_path.include`, правило
`restrict_action_events` с `allowed_events`, https://docs.github.com/en/rest/actions/policies). `gauntlet-kit.yml`
код PR не запускает: берёт основную ветку и сравнивает объекты git — то, что документация требует от таких
workflow. Переходить на `pull_request` нельзя: PR мог бы выключить проверку правкой файла.

- `INSTALL.md` (установка и обновление): для публичного репозитория — шаг с этой политикой в интерфейсе и командой
  REST; без неё проверка `gauntlet kit unchanged` не появляется на PR.
- `install.sh` и `kit_update.py --apply` печатают шаг, если `gh api repos/{owner}/{repo}` показывает публичный
  репозиторий; без `gh` — печатают его как условие.
- `ci_status.py`: `startup_failure` прогона `gauntlet kit` — `not-started` с этой причиной и шагом `INSTALL.md`.
- `REFERENCE.md`, раздел 1 (диагностика): строка о `startup_failure` и политике.
- Живая проверка: владелец создаёт политику на стенде, исполнитель видит старт `gauntlet kit` на черновом PR.

## 7. Базовый список старого долга

- `INSTALL.md`: шаг при установке и при обновлении до 5.1+ — `./gradlew riskCensus riskProbes
  -Pgauntlet.scope=all --continue`, затем `python3 gauntlet/tools/risk_map.py --baseline`; список — файл владельца,
  коммит в PR установки.
- `kit_update.py --apply` печатает этот шаг, если список пуст.
- `gauntletInfo` печатает число записей списка.

## 8. Тесты

- `ci_status.py`: классификация на фикстурах — успех, красный, биллинг, `startup_failure`, ожидание, смесь.
- Workflow: матрица по изменённым файлам (исходник, файл Gradle, объявленный вход, общий файл, только документы — в
  корневой сборке и в модуле), пропуск ночного прогона, парная сверка только в воскресном прогоне, условие
  `gauntlet kit`, таймауты 120 и 360.
- Живая проверка на копии стенда `dmitriydubov/gauntlet-bench` (ветка `live/kit-5.2.1`, PR — черновики, после отчёта
  владелец закрывает их и удаляет ветки): PR только с `README.md` — итог `gauntlet` зелёный без сборки; PR с правкой
  в `src/` — полная сборка. Если `pull_request_target` берёт workflow базовой ветки PR (сверить по документации
  GitHub), условие `gauntlet kit` проверяется правкой описания черновика PR в `live/kit-5.2.1`, а заодно виден
  старт задания `gauntlet kit` в публичном репозитории; иначе — после слияния. Пропуск ночного прогона проверяется
  после слияния. Что не проверено до слияния — строкой «Не проверено» в описании PR.
- `install.sh` и `kit_update.py --apply` печатают шаг политики `pull_request_target` для публичного репозитория и не
  печатают его для приватного; `ci_status.py` распознаёт `startup_failure`.
- Размеры: `RULES.md` ≤ 6 000 символов на шаблоне и на заполненном exp4b; `GEMINI.md` ≤ 8 000 байт.
- `INSTALL.md` называет шаг базового списка; `kit_update.py --apply` печатает его на проекте с пустым списком.
- Полный `tests/run.py --gradle` и CI `kit-tests.yml` зелёные.

## 9. Вопросы владельцу (решены — раздел 11)

1. Выпуск, когда минут нет. A — владелец гоняет `scope=all` локально и ставит commit status через
   `release_stamp.py`; B — правило прежнее, выпуск ждёт минут следующего месяца (ручной `workflow_dispatch`); C — A,
   когда минут нет, иначе B. Рекомендация: C.
2. Парная сверка ускорителей в `schedule`: раз в неделю (воскресенье) / только вручную / каждую ночь. Рекомендация:
   раз в неделю.
3. Исполнитель: Opus 5.5 `max` в облаке Claude / Gemini 4 Neon `XHigh` в agy. Рекомендация: Opus — правки CI и
   Python, живая проверка agy не нужна; ревью — Codex Astra.
4. Таймаут `build` при `scope=changed`: 120 мин / оставить 360. Рекомендация: 120 — зависшее задание съедает до
   шести часов минут.

## 10. Не входит

- Ревизия 5.3: критерий описания контракта в шаблоне карточки, закрытие инвариантов вроде баланса (`CHECK` и
  условный `UPDATE`) в `gauntlet/risks.md`, правило против контейнеров зависимостей ради лимитов в `RULES.md`.
- Раскатка 5.2.x на rvl-online, medsi-integration, medius, quorum-code — после 5.2.1, по команде владельца.

## 11. Решения владельца (редакция 2, 2026-12-11)

1. Выпуск, когда минут нет, — B: правило прежнее, выпуск ждёт минут следующего месяца; `release_stamp.py` не нужен.
2. Парная сверка ускорителей — раз в неделю.
3. Исполнитель — Gemini 4 Neon `XHigh` в agy; ревью — Codex Astra и сверка координатора.
4. Таймаут `build` при `scope=changed` — 120 мин.
5. Текст ошибки `startup_failure` получен (редакция 3): политика GitHub по умолчанию для `pull_request_target` в
   публичных репозиториях; правка — раздел 6.

# Карточка задачи: `5.4.1-pkg4-bundle-release` — системные защиты по итогам самоанализа, финальная пересборка бандла и выпуск ревизии `5.4.1`

- **Репозиторий:** `dmitriydubov/gauntlet-developer`
- **Базовая ветка PR:** `antigravity`
- **Рабочая ветка исполнителя:** `feat/541-pkg4-bundle-release` (от актуального `origin/antigravity`)
- **Класс риска:** `средний` (финальный подъём меток ревизии до `5.4.1 от 2026-12-24`, восстановление таблицы `5.4.0` и формирование раздела `5.4.1` в `CHANGELOG.md`, `docs/decisions.md`, `README.md`, `gauntlet-method-universal.md` и точечные системные защиты из самоанализа Пакетов 2–3)
- **Оценка:** `6 ч` инженерной трудоёмкости (~35–45 мин облачной сессии `Gemini 4 Neon XHigh` + пред-PR ревью свежим `reviewer-pkg4`)

## 1. Цель и контекст

Завершить подготовку релиза ревизии **`5.4.1` (`2026-12-24`)** дистрибутива `gauntlet-developer` после влития Пакетов `1` (PR #43), `2a` (PR #44), `2b` (PR #45) и `3` (PR #46):

1. **Закрепить 3 системные защиты из самоанализа облачных и Swarm-сессий + 3 точечные техправки ревью Пакетов 2a–3:**
   - потолок объёма одной карточки исполнителя (`≤ 1 500–2 000` строк нового кода / `≤ 2–3` связных подсистем, с делением более крупных задач на серию подкарточек) в `gauntlet/roles/coordinator.md` и `docs/vendors/antigravity/cloud.md`;
   - обязательный блок `Открытые пробы (правило 12)` в чекпоинте `/tmp/gauntlet-step-state.md` в `gauntlet/adapters/antigravity/project/GEMINI.md` и `docs/vendors/antigravity/cloud.md` (переживает автосжатие и обязан быть пуст до коммита);
   - пред-PR барьер в `docs/vendors/antigravity/cloud.md` (3-пунктная самопроверка диффа + свежий read-only ревьюер в Swarm до `gh pr create`), а также исправление разделителя `;` в сниппете `IsDaemon: true` (`### 4.2`) и актуализация резервного маршрута `ci_status.py` при `HTTP 403` без `checks:read` (`### 4.3`);
   - в файлах бандла: дополнить модульный docstring `gauntlet/tools/ci_status.py` описанием резервного маршрута `HTTP 403` + `mergeable_state`; в `gauntlet/tools/StandardsGate.java` (`scanJavaPackages`) записывать `IOException` при обходе существующего корня в `findings` вместо немого `catch` (minor раунда 2 ревью PR #46); кратко отразить `standardsGate`, `blackboxStyleGate`, `prose.properties` и резервный маршрут `ci_status.py` в `gauntlet/README.md` и `gauntlet/REFERENCE.md`.
2. **Поднять метки ревизии до `5.4.1` (`2026-12-24`) во всех документах дистрибутива и пересобрать `gauntlet-kit-bundle.md`:**
   - `gauntlet-kit-bundle.md` (`# Бандл эталонного набора gauntlet (ревизия 5.4.1 от 2026-12-24)`, `134` файла в манифесте);
   - `gauntlet-method-universal.md`, `README.md`, `CHANGELOG.md` (с дословным восстановлением раздела `## Ревизия 5.4.0 — 2026-12-21` из `origin/main` и программно вычисленной таблицей размеров `5.4.0 → 5.4.1`) и `docs/decisions.md` (`4.2–5.4.1`).

## 2. Таблица запаса размеров и жёсткие инварианты (прочитать до правки!)

| Файл | Текущий размер (`253beb2`) | Жёсткий предел в `tests/` | Запас и обязательное правило |
|---|---|---|---|
| `gauntlet/PROCESS.md` | **`21 577 байт`** | `<= 21 600 байт` (`test_bundle.py:274`) | **запас всего `23 байта` — `gauntlet/PROCESS.md` НЕ трогать!** |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | `7 813 байт` | `<= 8 000 байт` (`test_agy_hooks.py:933, 1086, 1297, 1310`) | запас `187 байт` — держать строго `<= 8 000 байт`! |
| `gauntlet/roles/coordinator.md` | `9 873 симв.` (`16 210 Б`) | `<= 10 000 симв.` (`test_bundle.py:1293, 1319`) | запас **`127 символов`** — уложиться в `<= 10 000 симв.` (при необходимости ужать соседнюю фразу), сохранив ровно 5 разделов `## ` и 12 шагов `### Цикл задачи`! |
| `gauntlet/tools/StandardsGate.java` | `63 726 байт` | `< 85 000 байт` (`test_bundle.py:727`) | запас `> 21 КБ` |
| `gauntlet/tools/IntegrityCheck.java` | `84 390 байт` | `< 85 000 байт` (`test_bundle.py:727`) | **не трогать в Пакете 4** |
| `gauntlet/prose-rules.md` | `29 835 байт` | `<= 30 000 байт` (`test_bundle.py:1182`) | **не трогать в Пакете 4** |
| Манифест `gauntlet-kit-bundle.md` | `134 файла` | `len(self.manifest) == 134` (`test_bundle.py:94`) | новых файлов в бандл не добавлять (`134` файла) |

Жёсткие инварианты `RevisionMarks` (`tests/test_bundle.py:768-831`) и совместимости:
1. **Единый номер и дата ревизии (`5.4.1` и `2026-12-24`):**
   - `gauntlet-kit-bundle.md` строка 1: `# Бандл эталонного набора gauntlet (ревизия 5.4.1 от 2026-12-24)` и в шапке до `## Как распаковать`: `Полная история ревизий 1 … 5.4.1 вынесена`;
   - `gauntlet-method-universal.md`: `Ревизия 5.4.1, 2026-12-24`, `бандл gauntlet-kit-bundle.md ревизии 5.4.1`, `1 … 5.4.1 с таблицами размеров файлов`;
   - `README.md`: `**5.4.1 (2026-12-24)**` и `Обоснование правок ревизий 4.2–5.4.1:`;
   - `CHANGELOG.md` (**хронология сверху вниз — от новых к старым!**): заголовок `## Ревизия 5.4.1 — 2026-12-24` над восстановленным из `origin/main` разделом `## Ревизия 5.4.0 — 2026-12-21`;
   - `docs/decisions.md` (**хронология сверху вниз — от старых к новым!**): строка 1 `# Решения по правкам ревизий 4.2–5.4.1\n`, а новый раздел `## Ревизия 5.4.1: ...` добавляется **в конец файла** после раздела `5.4.0`.
2. **Точное восстановление `5.4.0` в `CHANGELOG.md` и генерация таблицы `5.4.1`:**
   - весь текст от `## Ревизия 5.4.0 — 2026-12-21` до конца файла `CHANGELOG.md` восстанови побайтно из `git show origin/main:CHANGELOG.md` (чтобы оригинальная таблица размеров `5.3.1 → 5.4.0` вернулась к опубликованным числам `main`);
   - таблицу `### Размеры затронутых файлов бандла` под `## Ревизия 5.4.1 — 2026-12-24` (`| Файл | Было (5.4.0), байт | Стало (5.4.1), байт |`) сгенерируй скриптом Python напрямую из сравнения манифестов `origin/main:gauntlet-kit-bundle.md` (`130` файлов) и финального пересобранного `gauntlet-kit-bundle.md` (`134` файла; для 4 новых файлов в колонке `Было` — `—`).
3. **`TheHumanNotTheOwner` (`tests/test_bundle.py:1636-1668`) и `tests/test_vendors_docs.py`:** не добавляй словоформы с корнем `владел` в файлы бандла; сохрани все проверяемые подстроки в `README.md` (`test_5_0_positioning`, `RootReadmeOf540`) и `docs/vendors/antigravity/cloud.md` (`test_vendors_docs.py:106-135`, без путей `/Users/` и битых ссылок).

## 3. Границы правок и точки изменения (`файл:строка` на базе `origin/antigravity` `253beb2`)

- **Файлы внутри `gauntlet-kit-bundle.md`:**
  - `gauntlet/roles/coordinator.md` (`:55-95`, **строго `<= 10 000` символов!**) — правило декомпозиции карточки при объёме `> 1 500–2 000` новых строк или `> 3` разнородных компонентов;
  - `gauntlet/adapters/antigravity/project/GEMINI.md` (`:15-21`, **строго `<= 8 000` байт!**) — секция `Открытые пробы (правило 12)` в чекпоинте `/tmp/gauntlet-step-state.md`;
  - `gauntlet/tools/ci_status.py` (`:1-35`) — упоминание резервного маршрута `actions/runs` + страховки `mergeable_state` при `HTTP 403` без `checks:read` в модульном docstring;
  - `gauntlet/tools/StandardsGate.java` (`:514, 542, 743-773`) — передача `List<String> findings` в `scanJavaPackages` и запись ошибки чтения при `IOException` во время `Files.walk` существующего каталога;
  - `gauntlet/README.md` (`:55-120`) и `gauntlet/REFERENCE.md` (`:1-90`) — краткое отражение `standardsGate` (`StandardsGate.java`, `standards.gradle`), `blackboxStyleGate`, `prose.properties` и резервного маршрута `ci_status.py` при `HTTP 403`.
- **Файлы вне бандла:**
  - `gauntlet-kit-bundle.md` — каноническая пересборка §8.4 с первой строкой `# Бандл эталонного набора gauntlet (ревизия 5.4.1 от 2026-12-24)` и обновлением шапки (`1 … 5.4.1`, упоминание `tools/StandardsGate.java`);
  - `docs/vendors/antigravity/cloud.md` (`:108-155`) — исправление `;` в `IsDaemon: true`, актуализация `### 4.3` про резервный маршрут `ci_status.py` при `HTTP 403`, `Открытые пробы (правило 12)` в `### 4.4` и новый подраздел `### 4.5. Декомпозиция пакетов и пред-PR барьер в облаке и Swarm`;
  - `gauntlet-method-universal.md` (`:11-24, 935-965`), `README.md` (`:19, 26, 45-64, 202-208`), `CHANGELOG.md` (`:1-155`), `docs/decisions.md` (`:1, конец файла`);
  - `tests/test_bundle.py`, `tests/test_vendors_docs.py`, `tests/test_standards_gate.py` — проверки на `AC-1..AC-4`.
- **НЕ трогать в Пакете 4:** `gauntlet/PROCESS.md` (`21 577 / 21 600` Б!), `gauntlet/tools/IntegrityCheck.java`, `gauntlet/prose-rules.md`, `gauntlet/roles/{executor,reviewer,tester,reviewer-checklist}.md`, `.claude/agents/{reviewer,hardener,specifier}.md`.

## 4. Критерии приёмки (`AC-1..AC-4`)

1. **`AC-1` (Системные защиты из самоанализа Пакетов 2–3 и точечные техправки ревью):**
   - в `gauntlet/roles/coordinator.md` (**строго `<= 10 000` символов**, сохранены все 5 заголовков `## ` и 12 шагов `### Цикл задачи`): добавлено правило декомпозиции карточки — задачу объёмом свыше `~1 500–2 000` новых строк или затрагивающую больше трёх разнородных подсистем делить на серию карточек;
   - в `gauntlet/adapters/antigravity/project/GEMINI.md` (**строго `<= 8 000` байт**, сохранены все иглы `tests/test_agy_hooks.py`): в п. 0.2 уточнено, что `/tmp/gauntlet-step-state.md` хранит список `Открытые пробы (правило 12)` (пустой перед коммитом);
   - в `docs/vendors/antigravity/cloud.md` (сохранены все иглы `tests/test_vendors_docs.py:106-135`, без `/Users/` и битых ссылок):
     - в `### 4.2` команда `IsDaemon: true` начинается с `rm -f /tmp/gauntlet-gate.log /tmp/gauntlet-gate.rc /tmp/gauntlet-gate.pid;` (с явным предупреждением отделять `rm -f` точкой с запятой `;`, а не `&&`, и без блокирующего `wait`);
     - в `### 4.3` отражено, что `gh pr checks` без `checks:read` падает с `HTTP 403`, тогда как `python3 gauntlet/tools/ci_status.py --pr <n>` в `5.4.1` автоматически переключается на резервный маршрут `actions/runs` со страховкой `mergeable_state`;
     - в `### 4.4` добавлено требование вести в `/tmp/gauntlet-step-state.md` блок `Открытые пробы (правило 12)` (любой непроверенный API записывается сразу, переживает автосжатие и закрывается пробой до коммита);
     - добавлен подраздел `### 4.5. Декомпозиция пакетов и пред-PR барьер в облаке и Swarm`: лимит `≤ 1 500–2 000` новых строк / `≤ 2–3` связных подсистем на 1 пакет/воркер; 3-пунктная самопроверка диффа до `gh pr create` (скан на fail-open и немые `catch`, парный негативный тест каждого исключения/селектора, impact-`rg` по `tests/` при смене счётчиков/выводов шаблона); обязательное пред-PR ревью свежим read-only воркером `reviewer-<pkg>` в Swarm со сверкой `report_check.py --reviewer --checklist` до открытия PR;
   - в `gauntlet/tools/ci_status.py` модульный docstring описывает резервный маршрут `actions/runs` + `mergeable_state` при `HTTP 403 Resource not accessible by integration`;
   - в `gauntlet/tools/StandardsGate.java` метод `scanJavaPackages` принимает `List<String> findings` и при `IOException` во время обхода `Files.walk(r)` существующего каталога добавляет находку ошибки чтения вместо немого `catch (IOException ignored)`;
   - в `gauntlet/README.md` и `gauntlet/REFERENCE.md` отражены `standardsGate` (`StandardsGate.java`, `standards.gradle`), `blackboxStyleGate`, `gauntlet/config/prose.properties` и резервный маршрут `ci_status.py` при `HTTP 403`.

2. **`AC-2` (Финальная пересборка `gauntlet-kit-bundle.md` ревизии `5.4.1 от 2026-12-24`):**
   - шапка `gauntlet-kit-bundle.md` открывается строкой `# Бандл эталонного набора gauntlet (ревизия 5.4.1 от 2026-12-24)`, содержит `Полная история ревизий 1 … 5.4.1 вынесена в CHANGELOG.md` и перечисляет `tools/StandardsGate.java` среди Java-инструментов набора;
   - бандл пересобран каноническим сборщиком §8.4 `gauntlet-method-universal.md` (`134` файла в манифесте, round-trip побайтно совпадает).

3. **`AC-3` (Синхронизация меток ревизии `5.4.1` в `gauntlet-method-universal.md`, `README.md`, `CHANGELOG.md` и `docs/decisions.md`):**
   - `gauntlet-method-universal.md`: обновлены строки `Ревизия 5.4.1, 2026-12-24.`, `бандл gauntlet-kit-bundle.md ревизии 5.4.1.`, `1 … 5.4.1 с таблицами размеров файлов вынесена в CHANGELOG.md`, а в дереве состава `gauntlet/` (около `:935-965`) отражены `StandardsGate.java`, `standards.gradle`, `prose.properties` и 9-й агент `precheck-card`;
   - `README.md`: обновлены `Обоснование правок ревизий 4.2–5.4.1:` (`:19`) и `Текущая ревизия обоих документов — **5.4.1 (2026-12-24)**.` (`:26`); в `## Как это работает` (`:45-64`) актуализировано описание пред-PR гейтов `light`/`strict` и упомянут `standardsGate` (с сохранением всех проверяемых строк `test_5_0_positioning` и `RootReadmeOf540`); в начало `## Ревизии` (перед `- **5.4.0 (2026-12-21)**`) добавлен подробный пункт `- **5.4.1 (2026-12-24)** — ...` (`134` файла в манифесте);
   - `CHANGELOG.md`:
     1) весь блок от `## Ревизия 5.4.0 — 2026-12-21` до конца файла восстановлен побайтно из `origin/main` (`git show origin/main:CHANGELOG.md`), включая оригинальную таблицу размеров `5.3.1 → 5.4.0`;
     2) сверху перед `## Ревизия 5.4.0 — 2026-12-21` добавлен раздел **`## Ревизия 5.4.1 — 2026-12-24`** по подразделам (облачный контур Antigravity и каталог `docs/vendors/`, облегчённый цикл `light` и единая шкала тяжести, инструменты обновления и `ci_status.py` / `blackboxStyleGate`, автоматические проверки раздела 17 — `standardsGate`, ArchUnit и `docs/navigation.md`, `prose_check.py` и `prose.properties`, `tests.redOnBase`, `report_check.py --reviewer` и `--run` `javap -cp`, системные защиты по итогам живых облачных/Swarm-сессий) и подраздел **`### Размеры затронутых файлов бандла`** (`| Файл | Было (5.4.0), байт | Стало (5.4.1), байт |`), программно сгенерированный по всем изменившимся и добавленным (`—`) файлам между `origin/main:gauntlet-kit-bundle.md` (`130` файлов) и финальным `gauntlet-kit-bundle.md` (`134` файла);
   - `docs/decisions.md`: строка 1 обновлена на `# Решения по правкам ревизий 4.2–5.4.1`, а в конец файла (после раздела `## Ревизия 5.4.0: ...`) добавлен раздел **`## Ревизия 5.4.1: переход на облачный Google Antigravity, единая шкала тяжести и автоматические проверки раздела 17`** с обоснованием инженерных решений `5.4.1.1`..`5.4.1.9` и отвергнутых альтернатив.

4. **`AC-4` (Регрессионные тесты и пред-PR ревью свежим воркером `reviewer-pkg4` в Swarm):**
   - в `tests/test_bundle.py` (`RevisionMarks`) добавлена проверка, что таблица размеров раздела `## Ревизия 5.4.1` в `CHANGELOG.md` покрывает все файлы, изменившиеся или добавленные в манифесте относительно `5.4.0`, а также проверка правила декомпозиции в `gauntlet/roles/coordinator.md`;
   - в `tests/test_vendors_docs.py` и `tests/test_agy_hooks.py` добавлены проверки на `Открытые пробы (правило 12)` в `GEMINI.md` и `cloud.md`, разделитель `;` после `rm -f` и раздел `4.5` в `cloud.md`;
   - в `tests/test_standards_gate.py` добавлен модульный тест на `scanJavaPackages` с нечитаемым подкаталогом (`chmod 000`, с пропуском под `root` и восстановлением прав в `finally`), проверяющий запись ошибки чтения в `findings`;
   - до `git push` и `gh pr create` локальный коммит в `/tmp/wt-pkg4` обязан пройти пред-PR ревью свежим read-only воркером `@reviewer-pkg4` в Swarm (`VERDICT: APPROVED`, подтверждённый `report_check.py --reviewer --base origin/antigravity --checklist --repo /tmp/wt-pkg4`).

## 5. Проверки готовности и пред-PR барьер в Swarm

1. Каноническая пересборка `gauntlet-kit-bundle.md` (`5.4.1 от 2026-12-24`, `134` файла, round-trip OK) и проверка лимитов (`PROCESS.md <= 21 600` Б, `GEMINI.md <= 8 000` Б, `coordinator.md <= 10 000` симв., `StandardsGate.java < 85 000` Б).
2. 3-пунктная самопроверка `git diff origin/antigravity..HEAD` (отсутствие fail-open/немых `catch`, парные негативные тесты, impact-`rg` по `5.4.0` и размерам в `tests/`).
3. Адресные модули: `test_bundle`, `test_vendors_docs`, `test_agy_hooks`, `test_standards_gate`, `test_ci_status`, `test_prose_check`, `test_report_check`, `test_install`, `test_hooks_selftest` (и `prose_check.py` по ссылкам `README.md` и `docs/vendors/**`).
4. Полный `python3 -B tests/run.py --fast` (через `IsDaemon: true` с `;` после `rm -f` и окнами `kill -0` по `≤ 300 с`).
5. **Обязательный пред-PR барьер в Swarm (ДО `git push` и `gh pr create`):** закоммитить локально в `/tmp/wt-pkg4`, вызвать `@reviewer-pkg4` на доске Swarm, дождаться его отчёта (`VERDICT: APPROVED` + `report_check.py --reviewer --base origin/antigravity --checklist`), при наличии `blocker`/`major` исправить и повторить проверку, и только после `APPROVED` запушить `feat/541-pkg4-bundle-release` и открыть PR в базовую ветку **`antigravity`** (не мержить!).

# Карточка задачи: `5.4.1-pkg1-vendors` — каталог настройки вендоров `docs/vendors/` и перевод Antigravity в основной статус

- **Репозиторий:** `dmitriydubov/gauntlet-developer`
- **Базовая ветка PR:** `antigravity`
- **Рабочая ветка исполнителя:** `feat/541-pkg1-vendors` (от актуального `origin/antigravity`)
- **Класс риска:** `низкий` (документация репозитория дистрибутива, эталонный shell-скрипт облачной ВМ и регрессионный тест `tests/`)
- **Оценка:** `6 ч` инженерной трудоёмкости (~25–35 мин облачной сессии `Gemini 4 Neon Extra`)

## 1. Цель и контекст

Собрать в `gauntlet-developer` единый прикладной каталог пошаговой настройки вендоров **`docs/vendors/`** для перехода с Claude Code на **Google Antigravity** как основной вендор разработки (с **`Grok Build 4.7 (xhigh)`** на macOS в роли внешнего кросс-вендорного ревьюера и 2-го чтеца карточки). В рамках ревизии `5.4.1` (Пакет 1) создаётся полный комплект документации и скриптов для **облачного контура Antigravity (`Remote Agents`)** + внешнего ревьюера Grok на Mac и архивной справки по Claude Code (руководства по локальным `agy` CLI и `grok` CLI для всех ролей войдут в `5.4.2`, в `docs/vendors/README.md` они обозначаются в дорожной карте `5.4.2` без мёртвых ссылок на несуществующие файлы).

Опорные материалы в `origin/antigravity` (прочитать перед началом работы):
- `docs/drafts/antigravity/cloud-environments.md` — проверенный шаблон облачных сред, переменных, доменов и скрипта ВМ;
- `docs/drafts/antigravity/plan.md` — зафиксированные находки живого прогона `5.4.0` (конфликт `pyenv` и `apt` на `python3-markdown`, `4 vCPU / 15 GiB / systemd`, лимит ~594 с у `run_command` без `IsDaemon`, гибернация облачной ВМ между ходами и удержание ВМ окнами `≤ 300 с` при `IsDaemon: true`, `single-branch` refspec клонов, интерактивный запуск Grok TUI с `/context-window` → `500k`, `GROK_CLAUDE_HOOKS_ENABLED=0` и `/copy`);
- `README.md` (`:1-200`) — текущая таблица «Состав репозитория», «Как запустить в новом проекте» и «Статусы вендоров».

## 2. Жёсткие ограничения существующих тестов `tests/` (не нарушить!)

Перед правкой корневого `README.md` учти инварианты, проверяемые `python3 tests/run.py`:
1. **`tests/test_bundle.py:766-770, 806-815, 1104-1111`:** НЕ меняй в этом пакете номер текущей ревизии бандла `**5.4.0 (2026-12-21)**` и строку `Обоснование правок ревизий 4.2–5.4.0:` в `README.md` (атомарный подъём номера до `5.4.1` во всех 5 файлах делается в Пакете 4 вместе с пересборкой `gauntlet-kit-bundle.md`).
2. **`tests/test_bundle.py:793-794`:** список заголовков второго уровня `## ` до `## Ревизии` в корневом `README.md` обязан остаться строго из четырёх элементов: `["Состав репозитория", "Как это работает", "Как запустить в новом проекте", "Статусы вендоров"]` (не добавляй новых `## ` заголовков).
3. **`tests/test_bundle.py:786-800, 1512-1531`:** сохрани обязательные подстроки в `## Состав репозитория` (строка `.github/workflows/kit-tests.yml`) и `## Как это работает`, не используй запрещённые штампы (`не читая код`, `Всё остальное делает агент`, `«хорошесть» модели`, `координатора серии нет`, `gauntlet/prompts/`) и соблюдай правила инженерного русского языка `gauntlet/prose-rules.md` из распакованного бандла.
4. **`tests/test_install.py:2159-2166`:** в разделе `## Как запустить в новом проекте` корневого `README.md` обязан остаться **ровно один** блок ````   ```bash ```` с отступом в 3 пробела, начинающийся со строки `BUNDLE=...` (`len(blocks) == 1`). Ссылки на `docs/vendors/` добавляй обычным текстом/списком без новых `bash`-блоков в этом разделе.
5. **`tests/test_agy_hooks.py:1743-1745, 1984-1995`:** в пункте `3. **Полный процесс (\`refactor\`)**` до строки `Подробности` сохрани `GAUNTLET_MODE=refactor agy` с `--settings`, и любой backtick-фрагмент в `README.md`, содержащий одновременно `GAUNTLET_MODE=refactor` и слово `agy`, обязан включать `--settings`.

## 3. Границы правок

- **Создать новые файлы:**
  - `docs/vendors/README.md`
  - `docs/vendors/antigravity/cloud.md`
  - `docs/vendors/antigravity/setup-cloud-vm.sh` (права `0755`, `chmod +x`)
  - `docs/vendors/grok-build/mac-reviewer.md`
  - `docs/vendors/claude-code/README.md`
  - `tests/test_vendors_docs.py` (модульные тесты на полноту и непротиворечивость `docs/vendors/` и `setup-cloud-vm.sh`)
- **Изменить существующие файлы:**
  - `README.md` (строка `docs/vendors/` в таблице `## Состав репозитория`, ссылка на пошаговую настройку облачной среды в `## Как запустить в новом проекте`, перевод **Google Antigravity (`agy`)** в статус **«Основной»** и **Claude Code** в статус **«База совместимости (миграция на Antigravity)»** в таблице `## Статусы вендоров`).
- **НЕ трогать в Пакете 1:** `gauntlet-kit-bundle.md`, `gauntlet-method-universal.md`, `CHANGELOG.md`, `docs/decisions.md`, `docs/drafts/`.

## 4. Критерии приёмки (`AC-1..AC-10`)

1. **`AC-1` (`docs/vendors/README.md` — матрица вендоров и ролей):** создана сводная страница каталога с таблицей распределения ролей (`coordinator`, `executor`, `tester`, `reviewer`) по моделям и контурам:
   - основная связка: Координатор — `Gemini 4 Carbon (High)`, Исполнитель и Тестировщик — `Gemini 4 Neon (Extra / XHigh)`, Внешний кросс-вендорный ревьюер и 2-е чтение карточки (`4.14`) — `Grok Build 4.7 (xhigh, окно 500k)`; резервная связка — `Neon Extra / Neon Extra + Grok 4.7 xhigh`;
   - навигация по готовым руководствам `5.4.1` (`antigravity/cloud.md`, `antigravity/setup-cloud-vm.sh`, `grok-build/mac-reviewer.md`, `claude-code/README.md`) и явная отметка, что руководства по локальным CLI (`antigravity/cli.md` и `grok-build/cli.md`) выходят в ревизии `5.4.2` (без битых markdown-ссылок на ещё не созданные файлы).
2. **`AC-2` (`docs/vendors/antigravity/cloud.md` — архитектура облачных проектов):** пошагово описана настройка двух типов проектов в Antigravity Cloud (`Remote Agents`):
   - **1 админ-проект** (`Настройка Gauntlet` / `gauntlet-admin`, подключены репозитории экосистемы, `GAUNTLET_GUARD=off`, модель `Gemini 4 Carbon High`);
   - **1 единый проект на каждый рабочий сервис** (ровно **один** подключённый GitHub-репозиторий сервиса, чтобы сессия стартовала в `/home/antigravity/<owner>/<repo>` и подхватывала корневой `GEMINI.md`; переменная `GAUNTLET_GUARD` **не задаётся**; внутри этого одного проекта в отдельных изолированных чатах/ВМ запускаются `coordinator` на `Carbon High`, `executor` на `Neon Extra` и `tester` на `Neon Extra`; пресет разрешений — `Always proceed (Turbo)`).
3. **`AC-3` (`docs/vendors/antigravity/cloud.md` — переменные среды, секреты и домены):** приведены готовые к копированию блоки:
   - блок переменных среды `.env` для сервисов на Java 21 (`JAVA_HOME`, `GAUNTLET_GATE_JAVA_HOME`, `ORG_GRADLE_PROJECT_publicRepositories=true`, `GAUNTLET_GRADLE_ARGS=--no-configuration-cache`, `TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/`), вариант для Java 25 (`quorum-code`) и отличие админ-проекта (`GAUNTLET_GUARD=off`);
   - полный список разрешённых доменов `Network Permissions → Read URLs (Allow)` из `cloud-environments.md` (`antigravity.google`, документации Java/Gradle/Spring/PostgreSQL/Liquibase/RabbitMQ/JUnit/Testcontainers/PIT/ArchUnit/Checkstyle/PMD/JaCoCo/GitHub/Maven Central mirror и фронтенд-домены для `quorum-code`).
4. **`AC-4` (`docs/vendors/antigravity/setup-cloud-vm.sh` — эталонный скрипт облачной ВМ):** исполняемый (`chmod +x`) bash-скрипт, проходящий `bash -n`, который учитывает все факты живого прогона на облачной ВМ Antigravity (`Ubuntu 24.04`, `4 vCPU`, `15 GiB RAM`, пользователь `antigravity`, только `sudo -n apt-get`, Docker `29.10` с `systemd` cgroup v2 уже запущен):
   - устанавливает `poppler-utils` и `openjdk-25-jdk-headless` через `sudo -n apt-get` (без `update-java-alternatives`, не требуя root для него) **и** ставит пакет `markdown` в активный пользовательский `python3` из `pyenv` (`python3 -m pip install -q --disable-pip-version-check markdown || true`, плюс `sudo -n apt-get install -y -qq python3-markdown || true`), чтобы `python3 project_files/md2docx.py` работал из `PATH` без `ModuleNotFoundError`;
   - параллельно с общим дедлайном `200 с` прогревает образы `mirror.gcr.io` для Testcontainers и `docker compose` (как в `cloud-environments.md`), не останавливая системный `dockerd`;
   - записывает `~/.gradle/init.d/central-mirror.init.gradle` с зеркалом `https://maven-central.storage-download.googleapis.com/maven2/` и завершается `exit 0`.
5. **`AC-5` (`docs/vendors/antigravity/cloud.md` — операционные правила облачных сессий):** задокументированы 4 практических ограничения облачного рантайме Jetski и способы работы с ними:
   - `single-branch` клон репозитория в ВМ: для получения чужих веток обязателен явный refspec `git fetch origin <ветка>:refs/remotes/origin/<ветка>`;
   - лимит `~594 с` на синхронный/обычный `run_command` (`IsDaemon: false`) и **гибернация облачной ВМ при завершении хода**: обычные быстрые гейты (`:test`, `gauntletQuick`, `riskProbes`) укладываются в один вызов `< 10 мин`, а при необходимости прогона `> 10 мин` в ВМ (`strict` или `tester` `release`) процесс запускается с `IsDaemon: true` (`set -o pipefail; ... 2>&1 | tee /tmp/<gate>.log`), после чего агент **не завершает ход**, а удерживает ВМ от заморозки серией переднеплановых наблюдателей `IsDaemon: false` по `≤ 300–480 с` (`kill -0 <pid>`);
   - отсутствие `checks:read` у облачного токена GitHub интеграции (`HTTP 403 Resource not accessible by integration` в `gh pr checks` / `ci_status.py`) и порядок локальной фиксации гейтов в описании PR;
   - шаблоны стартовых сообщений для ручного открытия облачных чатов `coordinator`, `executor`, `tester` (`test`) и `tester` (`release`), а также правило сохранения промежуточного состояния на диск перед шагами на случай автосжатия (`# Resuming from a compaction`, учитывая отсутствие кнопки `/compact` в веб-интерфейсе `antigravity.google.com/remote`).
6. **`AC-6` (`docs/vendors/grok-build/mac-reviewer.md` — внешний ревьюер Grok Build 4.7 на Mac):** пошаговое руководство по запуску `Grok Build 4.7 (xhigh)` на macOS для двух точек облачного цикла (2-е чтение карточки `4.14` и внешнее ревью после PR):
   - проверка `grok login` и `grok models` (`default = "grok-4.7"`, `default_reasoning_effort = "xhigh"` в `~/.grok/config.toml`);
   - интерактивный запуск TUI (почему он предпочтительнее слепого `grok -p`): подготовка изолированного `git worktree`, сохранение входного пакета в файл на диске, короткая команда чтения в `pbcopy`, запуск `GROK_CLAUDE_HOOKS_ENABLED=0 grok --cwd <wt> --sandbox read-only --always-approve --no-memory -m grok-4.7 --effort xhigh`;
   - переключение окна контекста посессионной slash-командой **`/context-window` → `500k`** (вместо дефолтных `256k` с автосжатием на `80%` ≈ `205k`), вставка `Cmd+V`, ограничение песочницы `--sandbox read-only` на macOS (запись разрешена только в `/tmp/`, `./gradlew` в дереве копии заблокирован) и выгрузка готового отчёта командой **`/copy`** → `pbpaste > ...` с механической проверкой `report_check.py --run` / `report_check.py --reviewer`.
7. **`AC-7` (`docs/vendors/claude-code/README.md` — справка по миграции с Claude Code):** краткая памятка о соответствии прежних механизмов облачного Claude Code (`gauntlet-admin` vs `Default`, `.claude/settings.json`, автоархивация дочерних сессий) новому основному контуру Antigravity Cloud + Grok Build 4.7, а также о том, что файлы `.claude/` и `CLAUDE.md` в бандле сохраняются как слой обратной совместимости и источник общих карточек `checker.md`.
8. **`AC-8` (обновление корневого `README.md`):**
   - в таблицу `## Состав репозитория` добавлена строка [`docs/vendors/`](docs/vendors/README.md) с описанием пошаговых руководств и скриптов настройки вендоров;
   - в `## Как запустить в новом проекте` добавлено указание на [`docs/vendors/antigravity/cloud.md`](docs/vendors/antigravity/cloud.md) и [`docs/vendors/grok-build/mac-reviewer.md`](docs/vendors/grok-build/mac-reviewer.md) без нарушения единичности блока `BUNDLE=...`;
   - в таблице `## Статусы вендоров` строка **Google Antigravity (`agy`)** переведена в статус **«Основной»** (со ссылкой на `docs/vendors/antigravity/cloud.md`), строка **Grok Build (`grok`)** дополнена ссылкой на `docs/vendors/grok-build/mac-reviewer.md`, строка **Claude Code** переведена в **«База совместимости (миграция на Antigravity)»** (со ссылкой на `docs/vendors/claude-code/README.md`), замороженные вендоры не изменены.
9. **`AC-9` (чистота русского инженерного текста и shell-синтаксиса):**
   - `bash -n docs/vendors/antigravity/setup-cloud-vm.sh` завершается с кодом `0`, файл имеет бит исполнения (`-x`);
   - все новые и изменённые `.md` файлы (`docs/vendors/**/*.md`, `README.md`) проходят `prose_check.py` из распакованного бандла без нарушений, не содержат персональных локальных путей (`/Users/...`) и битых относительных ссылок.
10. **`AC-10` (модульный тест `tests/test_vendors_docs.py` и полная регрессия `tests/run.py`):**
    - добавлен быстрый тест `tests/test_vendors_docs.py` (входит в `plain`-набор `tests/run.py`), проверяющий наличие и непустоту файлов `docs/vendors/`, `bash -n` и исполняемость `setup-cloud-vm.sh` (наличие `pip install` `markdown`, `poppler-utils`, `openjdk-25-jdk-headless`, `mirror.gcr.io`, `central-mirror.init.gradle`), ключевые разделы `cloud.md` и `mac-reviewer.md` (`/context-window`, `500k`, `GROK_CLAUDE_HOOKS_ENABLED=0`, `IsDaemon`), отсутствие битых локальных markdown-ссылок в `docs/vendors/` и статус «Основной» у Google Antigravity в корневом `README.md`;
    - полный прогон `python3 tests/run.py` в `gauntlet-developer` проходит на `100%` (`OK`, `exit code: 0`).

## 5. Проверки готовности перед открытием PR

1. `bash -n docs/vendors/antigravity/setup-cloud-vm.sh && test -x docs/vendors/antigravity/setup-cloud-vm.sh` → код `0`.
2. Распаковать `gauntlet/tools/prose_check.py` через `python3 -c 'import sys; sys.path.insert(0,"tests"); import kit, subprocess; subprocess.run([sys.executable, "-B", f"{kit.kit()}/gauntlet/tools/prose_check.py", "--", "README.md", "docs/vendors/README.md", "docs/vendors/antigravity/cloud.md", "docs/vendors/grok-build/mac-reviewer.md", "docs/vendors/claude-code/README.md"], check=True)'` → `PROSE CHECK OK`.
3. `python3 tests/run.py` → `OK` (`exit code: 0`, включая новый `test_vendors_docs.py`, `test_bundle.py`, `test_agy_hooks.py`, `test_install.py`).
4. `git diff --name-only origin/antigravity...HEAD` содержит только файлы из раздела «Границы правок».
5. Открыть PR из `feat/541-pkg1-vendors` в базовую ветку **`antigravity`** (`gh pr create --base antigravity ...`), не мержить.

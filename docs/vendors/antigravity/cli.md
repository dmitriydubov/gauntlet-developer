# Локальный CLI Google Antigravity (`agy`) на macOS

Руководство описывает настройку локального `agy` CLI (`1.5.22+`, проверено до `1.5.29`) на macOS для четырёх ролей единого режима `daily` (`coordinator`, `executor`, `reviewer`, `tester`). Для облачной виртуальной машины (`Remote Agents`) используйте [облачное руководство](cloud.md).

## 1. Окружение macOS и доверие рабочей папке

Перед работой в `agy` CLI подготовьте переменные окружения в `~/.zshenv` (или `~/.zshrc`), чтобы локальные сборки, Docker и Gradle использовали нужную версию Java и публичные репозитории:

```zsh
export PATH="/opt/homebrew/bin:/opt/homebrew/sbin:$PATH"
export SDKMAN_DIR="$HOME/.sdkman"
export JAVA_HOME="$SDKMAN_DIR/candidates/java/current"
export GAUNTLET_GATE_JAVA_HOME="$JAVA_HOME"
export ORG_GRADLE_PROJECT_publicRepositories=true
export DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"
export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE="/var/run/docker.sock"
```

Для проектов на Java 25 (`quorum-code`) укажите путь установленной JDK 25 в `JAVA_HOME` и `GAUNTLET_GATE_JAVA_HOME`. Перед запуском тестов с Testcontainers проверьте Colima:

```bash
colima start
docker info --format '{{.ServerVersion}} {{.CgroupDriver}}'
```

Выполните вход в `agy` и подтвердите доверие корню проекта и родительскому каталогу рабочих копий (`trustedWorkspaces`): без доверия `.agents/hooks.json` не загружается.

## 2. Установка шаблонов адаптера, `verify` и `settings`

Ни `gauntlet/install.sh`, ни агенты не создают и не обновляют корневые файлы адаптера. Человек копирует `10` шаблонов из `gauntlet/adapters/antigravity/project/` отдельным запросом на слияние (PR) и проверяет установку из корня репозитория:

```bash
cp gauntlet/adapters/antigravity/project/GEMINI.md GEMINI.md
mkdir -p .agents
cp -R gauntlet/adapters/antigravity/project/.agents/. .agents/
env -u GAUNTLET_GUARD python3 -I -B gauntlet/adapters/antigravity/agy_hooks.py verify
```

Подкоманда `verify` работает только на чтение и побайтно сверяет все `10` файлов `project/` с корнем (предупреждая при наличии `AGENTS.md`). Затем она прогоняет `selftest` хуков `daily` вместе с fail-closed `sh`-обёрткой `PreToolUse` (код `0`).

### Генерация файла разрешений (`--settings`)

В `agy 1.5.22+` любое относительное правило пути в `permissions.deny` ломает песочницу терминала ошибкой `non-absolute file path`. Генерируйте файл разрешений с абсолютными путями `<REPO>/...` и `<HOME>/...` для каждой рабочей копии (`worktree`) отдельно:

```bash
SETTINGS="/tmp/agy-settings-$(basename "$PWD").json"
python3 -I -B gauntlet/adapters/antigravity/agy_hooks.py settings --repo "$PWD" > "$SETTINGS"
```

Передавайте `--settings "$SETTINGS"` во **всех** командах `agy`, включая продолжение сессии `agy -c --settings "$SETTINGS"` и `--conversation <id>`. Без `--settings` CLI загружает пользовательский `~/.gemini/antigravity-cli/settings.json` и слой проектных правил `deny` выпадает.

## 3. Запуск ролей `daily` и работа `.agents/hooks.json`

### Матрица моделей и команды запуска

| Роль | Модель и уровень | Запуск TUI в режиме `daily` (выбор модели — `/model` внутри TUI) |
|---|---|---|
| Координатор (`coordinator`) | `Gemini 4 Neon` (`XHigh`) или `Gemini 4 Carbon` (`High`) | `agy --settings "$SETTINGS" --effort high` |
| Исполнитель (`executor`) | `Gemini 4 Helium` (`XHigh`) или `Gemini 4 Neon` (`XHigh`) | `agy --settings "$SETTINGS" --effort xhigh` |
| Тестировщик (`tester`) | `Gemini 4 Neon` (`XHigh`) | `agy --settings "$SETTINGS" --effort xhigh` |
| Внешний ревьюер (`reviewer`) | `Claude Opus 5.5` (`Max`) или `Gemini 4 Carbon` (`High`) | `agy --settings "$SETTINGS" --mode auto --effort max` |

В `agy 1.5.29` флаг `--model` не определён (`flags provided but not defined: -model`): уровень рассуждений передаётся при старте через `--effort` (`high` / `xhigh` / `max`), а сама модель переключается командой `/model` внутри TUI (либо задаётся в пользовательском профиле до запуска `-p`).

Жёсткие ограничения запуска:

- не используйте режим `Orchestrator`, уровни `Low`/`Medium`, флаг `--dangerously-skip-permissions`, команды `/learn` и `/swarm`;
- флаг `--sandbox` применяется только в фоновых read-only прогонах карточек и ревью на копии. В песочнице нет сети и сокета Docker, поэтому пишущая сессия задачи идёт без `--sandbox`;
- в `agy` CLI гейты запускаются на переднем плане через `stop_gate.py --run-logged` с `WaitMsBeforeAsync` не меньше `10000`, без `IsDaemon` и без ухода в фон (`&`, `nohup`, `setsid`, `disown`).

### Ролевая работа `.agents/hooks.json` в `daily`

Локальные хуки `.agents/hooks.json` (`agy_hooks.py`) поддерживают все четыре роли режима `daily`:

- **7 read-only сабагентов:** разрешены `reviewer`, `precheck-mapper`, `precheck-framework`, `precheck-critic`, `precheck-refuter`, `precheck-card` и `review-repro` с `send_message` родителю.
- **Ролевая маршрутизация `Stop`:** на ветке тестировщика `test/*` с правками только внутри `src/test/` хук `Stop` переключает проверку на `blackboxStyleGate`; в основной разработке — на `gauntletQuick` (включая `securityGate`, `checkstyleBlackbox`/`pmdBlackbox` и `recordMutationProbe`, с зачётом штампов `gauntletFast` и `gauntlet`); при изменённых `.feature` запускает `gauntletFast`.
- **Fail-closed `PreToolUse`:** все `PreToolUse`-команды обёрнуты в `sh`-обёртку, которая при сбое `python3` или `agy_hooks.py` печатает `{"decision":"deny",...}` и выходит с кодом `0`.

## 4. Автосжатие, индикатор контекста и `transcript_full.jsonl`

### 4.1. Порог автосжатия (`AGY_CLI_AUTO_COMPACT_OVERRIDE`)

Задайте переменную окружения перед запуском `agy` (или в `~/.zshenv`), чтобы отложить автосжатие контекста до `80 %` окна:

```bash
export AGY_CLI_AUTO_COMPACT_OVERRIDE=80%
```

После любого автосжатия (`# Resuming from a compaction`) агент первым действием перечитывает чекпоинт (`<registry.dir>/journal.md` или `/tmp/gauntlet-step-state.md`), проверяет `git status` / `git log`, перечитывает `gauntlet/RULES.md` и файл роли.

### 4.2. Телеметрия строки статуса (`usageIndicators` и `statusLine`)

В пользовательском `~/.gemini/antigravity-cli/settings.json` включите индикатор заполнения контекста и строку статуса:

```json
{
  "usageIndicators": ["context"],
  "statusLine": {
    "enabled": true
  }
}
```

Учитывайте, что флаг `--settings "$SETTINGS"` заменяет пользовательский файл, а не сливается с ним. Если нужен постоянный индикатор контекста вместе с проектными правилами `deny`, добавьте эти ключи в сгенерированный вне репозитория файл `"$SETTINGS"` (не изменяя шаблон `gauntlet/adapters/antigravity/settings.permissions.json`).

### 4.3. Протокол сеанса `transcript_full.jsonl`

`agy` сохраняет полную историю вызовов инструментов беседы в `transcript_full.jsonl` внутри каталога данных сессии (`~/.gemini/antigravity-cli/brain/<session_id>/.system_generated/logs/`). Передайте путь к этому файлу в `report_check.py --reviewer --transcript`, чтобы механически сверить список открытых файлов и покрытый дифф:

```bash
python3 -B gauntlet/tools/report_check.py --reviewer --checklist --repo "$PWD" --base <base_sha> --card-repo <coord_wt> --transcript <путь>/transcript_full.jsonl /tmp/review.report.md
```

### 4.4. Внешнее AppSec-ревью и изоляция песочницы

- **Новая сессия на каждый раунд AppSec-ревью и форензики (без `-c`):** шлюз безопасности Antigravity на каждом новом ходе целиком перепроверяет накопленный контекст беседы. При ревью правил безопасности с плотной серией эксплойт-проб (`SQLi`, `XXE`, `Runtime.exec`, K8s `privileged`) продолжение того же треда через `-c` / `--conversation` может упереться в `blocked by content safety filters`. Запускайте раунд 2 и техническую самодиагностику новой сессией `agy`, читая прошлый отчёт и логи с диска.
- **Трёхступенчатая фильтрация сбоев Seatbelt:** если прогон тестов внутри песочницы `agy` даёт ошибки окружения (`Operation not permitted` на системных временных путях), перепроверьте упавшие модули вне песочницы, а остаточные падения сверьте на чистом архиве базы (`git archive <base_sha>`).

## 5. Пакетный read-only запуск карточек разведки и `4.14`

В едином режиме `daily` карточки разведки (`4.1`–`4.4`, `4.9`–`4.14`) запускаются координатором как read-only сабагенты сессии либо отдельным read-only вызовом `agy -p` в чистом detached `git worktree` под `--sandbox`. Маршрутизация моделей (выбирается через `/model` в профиле перед запуском `-p`):

- `Gemini 4 Carbon` (`High`) или `Gemini 4 Neon` (`XHigh`) — карточки `4.3` и `4.14`;
- `Gemini 4 Neon` (`XHigh`) — карточки `4.2` и `4.4`;
- `Gemini 4 Helium` (`XHigh`) — карточка `4.1`.

Команда запуска одной карточки в изолированной копии:

```bash
agy -p "$(cat /tmp/card-4.1.md)" \
  --sandbox --agent precheck-mapper --mode accept-edits \
  --effort xhigh \
  --print-timeout 60m \
  --settings "$SETTINGS" > /tmp/card-4.1.report.md 2> /tmp/card-4.1.err
```

Механическая приёмка отчёта карточки выполняется командой:

```bash
python3 -B gauntlet/tools/report_check.py --run --repo "$PWD" /tmp/card-4.1.report.md
```

Скрипт `report_check.py --run` сверяет разделы отчёта, цитаты `файл:строка` и повторяет read-only команды (`- команда:`) на чистой копии репозитория. Внешнее кросс-вендорное ревью PR после работы `agy` описано в [руководстве внешнего ревьюера Grok Build](../grok-build/mac-reviewer.md).

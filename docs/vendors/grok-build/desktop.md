# Десктопное приложение Grok Build (`Grok Build.app`) на macOS

Руководство описывает настройку десктопного приложения `Grok Build.app 3.36+` (`Agents Window` и режим `Projects`) на macOS для работы резервной связки Gauntlet `Grok 4.7` + воркеры `Inherit` + `Fast` на базе нативного адаптера `gauntlet/adapters/grok/`.

Приложение читает корневой `AGENTS.md`, правило `.cursor/rules/gauntlet.mdc` (`alwaysApply: true`), девять ролевых сабагентов `.cursor/agents/*.md` и хуки `.cursor/hooks.json`. Для терминальной работы на той же рабочей копии используйте [руководство `grok` CLI](cli.md).

## 1. Окружение macOS (`~/.zshenv`)

Графическое приложение macOS запускает дочерние оболочки неинтерактивно и не читает `~/.zshrc`. Добавьте маркерный блок `gauntlet-mac-env` в `~/.zshenv` (через `$HOME`, без личных путей), чтобы инструменты видели JDK и Docker:

```zsh
# >>> gauntlet-mac-env >>>
export PATH="/opt/homebrew/bin:/opt/homebrew/sbin:$PATH"

export SDKMAN_DIR="$HOME/.sdkman"
export JAVA_HOME="$SDKMAN_DIR/candidates/java/current"
export GAUNTLET_GATE_JAVA_HOME="$JAVA_HOME"
export PATH="$JAVA_HOME/bin:$PATH"

export ORG_GRADLE_PROJECT_publicRepositories=true
export DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"
export TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE="/var/run/docker.sock"
# <<< gauntlet-mac-env <<<
```

Для репозиториев на Java 25 (например, `quorum-code`) подставьте путь установленной JDK 25 в `JAVA_HOME` и `GAUNTLET_GATE_JAVA_HOME` либо переопределяйте их перед запуском сессии. После правки `~/.zshenv` полностью перезапустите `Grok Build.app` (`Cmd+Q` и повторный запуск), чтобы процесс приложения перечитал переменные окружения.

Перед запуском интеграционных тестов и `riskProbes` убедитесь, что демон Colima запущен и отвечает:

```bash
colima start
docker info --format '{{.ServerVersion}} {{.CgroupDriver}}'
```

## 2. Настройки приложения и отказ от `terminalAllowlist`

### 2.1. Конфигурация редактора и отключение `Third-Party Imports`

Настройки пользовательского профиля хранятся в `~/Library/Application Support/Cursor/User/settings.json` (или в `~/Library/Application Support/Grok Build/User/settings.json` при раздельных профилях). Проверьте три параметра:

1. **Включите `Privacy Mode`** в настройках аккаунта приложения, чтобы исходный код проектов не уходил на обучение.
2. **Выключите `Third-Party Imports` (`Third-Party Imports: OFF`)**, чтобы `Grok Build.app` не импортировал `.claude/settings.json` и `.agents/hooks.json` и не запускал дублирующие хуки поверх `.cursor/hooks.json`.
3. **Задайте предел числа рабочих деревьев (`cursor.worktreeMaxCount`)** и переключите поведение новых сообщений в чате с `steer` (`Направить`) на **`queue` (`В очередь`)**, чтобы уточнения человека не прерывали текущий ход и `stop`-хук (оставив `steer` для ручной немедленной отправки из очереди):

```json
{
  "cursor.worktreeMaxCount": 8,
  "cursor.composer.queueMessageDefaultBehavior": "queue",
  "cursor.composer.queueManualSendBehavior2": "steer"
}
```

### 2.2. Вкладка `Agents → Auto-Run` и запрет `terminalAllowlist`

Откройте вкладку настроек **`Agents → Auto-Run`** и выставьте параметры:

- **Режим запуска:** `Run Everything` — при нём команды терминала идут без блокирующего запроса на каждый шаг, а все запреты держит fail-closed хук `beforeShellExecution` в `.cursor/hooks.json`.
- **`Command Allowlist`:** оставьте **пустым**, а в файле `~/.cursor/permissions.json` **не задавайте ключ `terminalAllowlist`**. Любой непустой список разрешённых команд активирует встроенную песочницу Seatbelt в macOS, которая блокирует локальные сокеты `localhost`, Colima (`docker.sock`) и Gradle Daemon.
- **Защитные переключатели:** включите `Auto-Approve Reads`, `External-File Protection` и `Dotfile Protection`.
- **`Allowed Domains`:** при выбранном режиме `Run Everything` этот список заполнять не требуется.

## 3. Установка шаблонов адаптера в проект

Ни `gauntlet/install.sh`, ни агенты корневые файлы адаптера не создают. Человек копирует `14` шаблонов из `gauntlet/adapters/grok/project/` в корень репозитория отдельным запросом на слияние (PR) и проверяет совпадение:

```bash
cp -R gauntlet/adapters/grok/project/. .
env -u GAUNTLET_GUARD python3 -I -B gauntlet/adapters/grok/grok_hooks.py verify
```

Команда `verify` работает только на чтение и завершается кодом `0`, когда:

- все `14` шаблонов корня побайтно совпадают с эталоном (`14 root files match project/ byte for byte`): `AGENTS.md`, `.cursor/rules/gauntlet.mdc`, `.cursor/hooks.json`, `.cursor/agents/*.md` (`9` файлов), `.grok/hooks/gauntlet.json` и `.grok/config.toml`;
- самопроверка хуков проходит на всех четырёх сочетаниях `cursor|cli × daily|refactor` (`selftest (cursor/daily): PASSED`, `selftest (cursor/refactor): PASSED`, `selftest (cli/daily): PASSED`, `selftest (cli/refactor): PASSED`).

Если в корне проекта уже лежит `GEMINI.md`, `verify` печатает предупреждение `WARNING:` (код возврата `0`), напоминая, что оба адаптера установлены рядом. CI-проверка `gauntlet kit unchanged` и шаблон `CODEOWNERS` охраняют `AGENTS.md`, `.cursor/`, `.cursorignore`, `.cursorindexingignore` и `.grok/` наравне с `gauntlet/`.

## 4. Выбор моделей в интерфейсе по ролям и режим `Проекты` (`Projects`)

При работе через вкладку **`Проекты` (`Projects`)** все три роли (`coordinator`, `executor`, `tester`) исполняются в облачных Linux-ВМ `Cloud Agents` (`bc-*`); предварительная настройка снимка ВМ и переменных дашборда описана в [руководстве облачной среды Grok Build (`cloud.md`)](cloud.md).

| Роль | Модель в UI | Параметры | Контекст |
|---|---|---|---|
| Координатор (`coordinator`) | `Grok 4.7` | `Extra High` (`xhigh`), `Max Mode` включён на задачах `hard` (`0` автосжатий на шагах `1–10`), без `Fast` | `500k` (или `256k` на малых задачах) |
| Ревьюер (`reviewer`) в сессии, шаг 8, 1-е чтение `4.14` (и кросс-вендорное 2-е чтение `4.14` / ревью PR для Antigravity) | `Grok 4.7` | `Extra High` (`xhigh`), `Max Mode` включён, без `Fast` (для самой связки Grok Build 2-е чтение `4.14` и внешнее ревью PR выполняются кросс-вендорно в Antigravity `Gemini 4 Carbon High`) | `500k` |
| Исполнитель (`executor`) и тестировщик (`tester`) | **`Inherit` (`Наследовать`)** | режим **`Fast`** (`fast=true`, наследует `Grok 4.7` от ведущего чата; `Composer 2.5` без `Fast` допустим только для мелких правок документов низкого риска) | наследует `Grok 4.7` |

YAML-шапка `.cursor/agents/reviewer.md` закрепляет `grok-4.7[context=500k,reasoning_effort=xhigh,fast=false]` и `readonly: true`. Передача явного аргумента `model` при вызове `Task` (и понижение сабагента в `subagentStart` до `composer*`, `default` или `low`/`medium`) отклоняется хуком, а каждый принятый отчёт сабагента сохраняется через `stop_gate.py` в `.git/gauntlet-hook/accepted-<тип>-latest.md` (`accepted-reviewer.json`, свежесть которого проверяется на `stop`).

Правила запуска и работы в `Agents Window` и `Projects`:

- открывайте отдельную сессию на каждую задачу и называйте роль первым сообщением: `Ты — <роль>: работай по gauntlet/roles/<роль>.md`;
- в локальном `Agents Window` агент приводит `.git/gauntlet-hook/grok-session-status.txt`, а в облачных ВМ `Projects` (`bc-*`, где `sessionStart` не пишет этот файл) отрабатывает по откату `AGENTS.md §0.1` и доказывает чтение `gauntlet/RULES.md` (`wc -l` и заголовки `##`);
- встроенные команды `/goal`, `/workflow` и `/deep-research` в сессиях набора не используются;
- в режиме `daily` хук `stop` (`loop_limit: 4`) автоматически ведёт ветку тестировщика `test/*` (правки только в `src/test/`) на `blackboxStyleGate`, профиль `light` — на `gauntletQuick`, профиль `strict` и режим `refactor` — на `gauntletFast`.

## 5. Диагностика сети (`Network Diagnostics`) и чек-лист проверки

### Ложный сбой `CDN: Failed to fetch`

Встроенная проверка **`Network Diagnostics`** в `Grok Build.app` версий `3.35–3.36` может показывать красную строку `CDN: Failed to fetch`. Причина — технический ответ `404` без CORS-заголовков на корневом URL `https://cursor-cdn.com/`.

Если проверки **`API`**, **`Agent`**, **`Marketplace`** и **`Authentication`** зелёные, ошибка `CDN: Failed to fetch` на работу агентов не влияет. Дополнительные сетевые настройки не требуются.

### Чек-лист перед первой задачей

1. `colima start` и `docker info` отвечают без ошибок; в `~/.zshenv` прописан блок `gauntlet-mac-env`.
2. В приложении включён `Privacy Mode`, выключен `Third-Party Imports`, в `Agents → Auto-Run` выбран `Run Everything`, `Command Allowlist` пуст, а в `~/.cursor/permissions.json` нет `terminalAllowlist`.
3. `env -u GAUNTLET_GUARD python3 -I -B gauntlet/adapters/grok/grok_hooks.py verify` завершается кодом `0` (`14 root files match project/ byte for byte` и 4 строки `selftest (...): PASSED`).
4. После старта новой локальной сессии `Agents Window` создан свежий `.git/gauntlet-hook/grok-session-status.txt`, а модель вывела его в первом сообщении (в облачных ВМ режима `Projects` `bc-*`, где `sessionStart` не вызывается, модель первой строкой фиксирует отсутствие файла и отрабатывает по `AGENTS.md §0.1`).
5. Пробный вызов сабагента `reviewer` идёт на `Grok 4.7` (`500k`, `xhigh`), не может править файлы и проходит `python3 -B gauntlet/tools/report_check.py --reviewer --checklist`.

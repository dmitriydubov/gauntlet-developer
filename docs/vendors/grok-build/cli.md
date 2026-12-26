# Локальный CLI Grok Build (`grok`) на macOS

Руководство описывает настройку терминального `grok 1.0.116+` CLI на macOS для всех четырёх ролей `daily` (`coordinator`, `executor`, `tester`, `reviewer`) и режима `refactor` с адаптером `gauntlet/adapters/grok/`. Для графического приложения `Agents Window` используйте [руководство `Grok Build.app`](desktop.md); для узкого сценария внешнего read-only ревьюера и чтения `4.14` — [руководство `mac-reviewer.md`](mac-reviewer.md).

## 1. Установка, вход и пользовательский `~/.grok/config.toml`

### 1.1. Установка и авторизация

Установите или обновите CLI `xAI`, выполните вход и проверьте список доступных моделей:

```bash
curl -fsSL https://x.ai/cli/install.sh | bash
grok --version
grok login
grok models
```

Команда `grok models` должна показывать `grok-4.7` и `composer-2.5`.

### 1.2. Настройка `~/.grok/config.toml`

Добавьте параметры в пользовательский файл `~/.grok/config.toml`, сохраняя остальные секции файла:

```toml
[models]
default = "grok-4.7"
default_reasoning_effort = "xhigh"

[compat.claude]
hooks = false

[permission]
deny = [
  "Bash(gh pr merge:*)",
  "Bash(git push --force:*)",
  "Bash(git push -f:*)",
  "Bash(git commit --amend:*)",
  "Bash(git rebase:*)",
  "Edit(gauntlet/**)",
  "Edit(.cursor/**)",
  "Edit(.grok/**)",
  "Edit(.agents/**)",
  "Edit(.claude/**)",
  "Edit(AGENTS.md)",
  "Edit(CLAUDE.md)",
  "Edit(GEMINI.md)",
  "Edit(.github/workflows/gauntlet.yml)",
  "Edit(.github/workflows/gauntlet-kit.yml)",
  "Edit(CODEOWNERS)",
  "Edit(.github/CODEOWNERS)",
]
```

Зачем нужна каждая секция:

- `[compat.claude] hooks = false` отключает загрузку `.claude/settings.json`, чтобы CLI не запускал хуки Claude Code параллельно с `.grok/hooks/gauntlet.json`.
- `[permission] deny` добавляет второй защитный слой на уровне CLI против слияния запроса на слияние (PR) командой `gh pr merge`, переписывания истории (`force-push`, `--amend`, `rebase`) и правки файлов набора, конфигов агентов, workflow и `CODEOWNERS`.
- На уровне репозитория адаптер поставляет проектный файл `.grok/config.toml` с секцией `[permission]` и списком `deny` для всех охраняемых путей.

## 2. Проектные хуки `.grok/hooks/gauntlet.json` и проверка установки

Если шаблоны адаптера ещё не установлены в репозиторий, скопируйте `14` файлов из `gauntlet/adapters/grok/project/` в корень отдельным PR и проверьте установку:

```bash
cp -R gauntlet/adapters/grok/project/. .
env -u GAUNTLET_GUARD python3 -I -B gauntlet/adapters/grok/grok_hooks.py verify
```

Ожидаемый итог: код `0`, строка `14 root files match project/ byte for byte` и четыре строки `selftest (...): PASSED`.

Подтвердите доверие рабочей копии (`grok --trust` при запуске или slash-команда `/hooks-trust` внутри сессии), чтобы активировать проектные `.grok/config.toml` и `.grok/hooks/gauntlet.json`.

Файл `.grok/hooks/gauntlet.json` подключает четыре события CLI через `gauntlet/adapters/grok/grok_hooks.py`:

- `SessionStart` — записывает `.git/gauntlet-hook/grok-session-status.txt` (режим `daily`/`refactor`, профиль, `docker:`, UTC-метку `written:`);
- `PreToolUse` — работает за fail-closed `sh`-обёрткой (`"failClosed": true`) и отклоняет правку файлов набора, конфигов агентов, запрещённые формы `git`, `gh pr merge`, создание новых `.feature` в `daily`, `Move`/`Rename`, явный `model` у сабагентов и неразрешённые типы сабагентов;
- `SubagentStop` — проверяет `mutationGate` у `hardener` в `refactor`, форму отчёта `reviewer` через `report_check.py` и разделы/доказательства остальных `READ_ONLY_AGENTS` (до `2` возвратов);
- `Stop` — в режиме `daily` маршрутизирует ветку `test/*` (правки только в `src/test/`) на `blackboxStyleGate`, профиль `light` на `gauntletQuick`, профиль `strict` и `refactor` на `gauntletFast`, а также блокирует раннее завершение хода при активных `backgroundTasks` (`subagent` или `gradlew` / `stop_gate.py --run-logged`).

## 3. Интерактивный запуск ролей и `/context-window`

| Роль | Команда запуска в рабочей копии | Окно контекста |
|---|---|---|
| Координатор (`coordinator`) | `grok --trust -m grok-4.7 --effort xhigh` | `256k` (`500k` через `/context-window` на задачах `hard`) |
| Исполнитель (`executor`) | `grok --trust -m grok-4.7 --effort xhigh` | `256k` (или `500k` на крупных модулях) |
| Тестировщик (`tester`) | `grok --trust -m grok-4.7 --effort xhigh` | `256k` (или `500k` на крупных модулях) |
| Ревьюер (`reviewer`), шаг 8, `4.14` | `grok --trust -m grok-4.7 --effort xhigh` | `500k` (команда `/context-window`) |

Модель `composer-2.5` (`grok --trust -m composer-2.5`, окно `200k`) допускается только для мелких правок документов низкого риска. Для полного процесса `refactor` запускайте команды таблицы с префиксом `GAUNTLET_MODE=refactor`.

Сразу после старта сессии `reviewer`, шага 8 или чтения карточки `4.14` переключите окно контекста с `256k` на `500k`:

```text
/context-window
```

В `grok` CLI вывод сабагента обрезается на `16 000` байтах, а поле `lastAssistantMessage` в хуке `SubagentStop` — на `32 768` символах. Длинные отчёты карточек сохраняйте в `/tmp/precheck-*.report.md` и проверяйте с диска.

## 4. Пакетный read-only запуск, безопасный ввод в `zsh` и `report_check.py`

### Безопасная подготовка промпта в `zsh` (`pbcopy <<'EOF'`)

В интерактивном `zsh` на macOS действует `NO_INTERACTIVECOMMENTS`. Любая строка с ведущим `#` вне кавычек и heredoc-блока трактуется как команда и ломает ввод. Не вставляйте сырой Markdown с `#`-заголовками напрямую в командную строку `zsh`.

Для буфера обмена используйте однокавычный `pbcopy <<'EOF'` без `#`-строк на верхнем уровне оболочки. Другой вариант — передать файл `/tmp/grok-task.md` через `stdin` или короткой командой чтения:

```zsh
pbcopy <<'EOF'
Ты — reviewer: работай по gauntlet/roles/reviewer.md и gauntlet/roles/reviewer-checklist.md.
Карточка задачи лежит в /tmp/coord-wt/docs/registry/tasks/demo.md.
База: origin/main. Ревизия головы: HEAD.
Выполни полное ревью диффа и выведи отчёт по 7 разделам и 30 строкам чек-листа.
EOF
```

Для пакетного read-only прогона без записи в рабочее дерево можно подать подготовленный файл через `stdin`:

```bash
GROK_CLAUDE_HOOKS_ENABLED=0 grok --cwd /tmp/grok-review-wt --sandbox read-only --always-approve --no-memory -m grok-4.7 --effort xhigh < /tmp/grok-task.md
```

Переключение окна на `500k` через `/context-window` доступно только в интерактивном текстовом интерфейсе (TUI), подробности — в [руководстве внешнего ревьюера](mac-reviewer.md).

### Механическая приёмка отчётов (`report_check.py`)

После завершения сессии скопируйте отчёт из TUI командой `/copy` в файл `/tmp/grok-report.md` (`pbpaste > /tmp/grok-report.md`) и проверьте его инструментом `report_check.py`.

Для отчёта карточки разведки или второго чтения `4.14`:

```bash
python3 -B gauntlet/tools/report_check.py --run --repo /tmp/grok-review-wt /tmp/grok-report.md
```

Для отчёта ревьюера передавайте флаг `--card-repo`, если отчёт цитирует строки карточки из ветки координатора вне ветки PR:

```bash
python3 -B gauntlet/tools/report_check.py --reviewer --checklist --repo /tmp/grok-review-wt --base <base_sha> --card-repo /tmp/coord-wt /tmp/grok-report.md
```

Код выхода `0` подтверждает формат, 30 строк чек-листа, цитаты `файл:строка` и повтор read-only команд. После проверки удалите временный `worktree`: `git worktree remove /tmp/grok-review-wt`.

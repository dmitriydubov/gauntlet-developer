# Каталог настройки вендоров Gauntlet

Каталог содержит пошаговые руководства и скрипты для работы с набором Gauntlet. Документы охватывают основной контур Google Antigravity (`Remote Agents` и `agy` CLI на macOS) и резервную платформу Grok Build (`Grok Build.app`, `grok` CLI и внешний ревьюер). Также в каталоге есть справка по миграции с Claude Code.

Основной вендор разработки — **Google Antigravity**. Независимую кросс-вендорную проверку карточек высокого риска (карточка `4.14` в `gauntlet/subagents.md`) и запросов на слияние (PR) выполняет **Grok Build 4.7** на macOS.

## Матрица вендоров, ролей и моделей

### Основная связка (`Google Antigravity`)

| Роль | Модель и уровень | Контур запуска | Основные задачи |
|---|---|---|---|
| Координатор (`coordinator`) | `Gemini 4 Neon` (`Extra` / `XHigh`) или `Gemini 4 Carbon` (`High`) | Облако Antigravity (`Remote Agents`) или `agy` CLI на macOS | Вопросы начала, реестр фактов, карточка задачи, 1-е чтение `4.14`, разбор PR |
| Исполнитель (`executor`) | **`Gemini 4 Helium` (`Extra` / `XHigh`)** (или `Gemini 4 Neon` `Extra` / `XHigh`) | Облако Antigravity (`Remote Agents`) или `agy` CLI на macOS | Реализация по карточке, тесты `AC-n`, локальные гейты (`gauntletQuick`, `riskProbes`), PR |
| Тестировщик (`tester`) | `Gemini 4 Neon` (`Extra` / `XHigh`) | Облако Antigravity (`Remote Agents`) или `agy` CLI на macOS | Независимые тесты чёрного ящика (`test`, развязка моделей с `Helium`) и пробы выпуска (`release`) |
| Внешний ревьюер (`reviewer`) | `Grok Build 4.7` (`xhigh`, окно `500k`) | Интерактивный текстовый интерфейс (TUI) `grok` CLI или `Grok Build.app` на macOS | Второе чтение карточки `4.14` и внешнее ревью после PR |

### Резервные связки

В едином режиме `daily` ревизии `5.5.0` поддерживаются две проверенные парными замерами конфигурации:

1. **Полная резервная платформа Grok Build (`Grok Build.app 3.36+` `Projects` / `Cloud Agents` и `grok 1.0.116+` CLI):**
   - координатор (`coordinator`) — `Grok 4.7` (`xhigh`, окно `500k` в `Projects` на задачах `hard` или `256k`, `fast=false`);
   - ревьюер (`reviewer`) в сессии, шаг 8 и 1-е чтение карточки `4.14` — `Grok 4.7` (`xhigh`, окно `500k`, `Max Mode`, `fast=false`), тогда как 2-е чтение карточки `4.14` и внешнее ревью после PR для резервной связки Grok Build выполняются кросс-вендорно в **Google Antigravity** (`Gemini 4 Carbon` `High`);
   - воркеры исполнителя (`executor`) и тестировщика (`tester`) — **`Inherit` (`Наследовать` `Grok 4.7`) + режим `fast`** в `Projects` и `-m grok-4.7 --effort xhigh` в `grok` CLI (`Composer 2.5` без `Fast` используется только для мелких документационных задач низкого риска).
2. **Связка экономии недельной квоты Carbon внутри Antigravity (`Neon Extra / Helium Extra + Grok 4.7 xhigh`):**
   - координатор (вместе со всеми `inherit`-сабагентами разведки в облаке) — `Gemini 4 Neon` (`Extra` / `XHigh`), исполнитель — `Gemini 4 Helium` (`Extra` / `XHigh`), независимый тестировщик — `Gemini 4 Neon` (`Extra` / `XHigh`), внешний кросс-вендорный ревьюер и второй чтец карточки `4.14` — `Grok Build 4.7` (`xhigh`, окно `500k`).

## Готовые руководства ревизии 5.5.0

| Материал | Назначение |
|---|---|
| [Облачная среда Antigravity (`antigravity/cloud.md`)](antigravity/cloud.md) | Архитектура облачных проектов, переменные среды, домены сети, операционные правила и шаблоны старта |
| [Скрипт облачной виртуальной машины (ВМ) (`antigravity/setup-cloud-vm.sh`)](antigravity/setup-cloud-vm.sh) | Готовый исполняемый скрипт ВМ для поля `Setup script` в проектах Antigravity |
| [Локальный CLI Antigravity на macOS (`antigravity/cli.md`)](antigravity/cli.md) | Настройка `agy` CLI (`1.5.22+`), `agy_hooks.py`, 4 роли `daily`, автосжатие, телеметрия и раннер карточек |
| [Облачная среда Grok Build (`grok-build/cloud.md`)](grok-build/cloud.md) | Скрипты снимка `Active build` (`Ubuntu 24.04`), привязка репозитория в `Environments`, `Secrets` и 3 роли в `Projects` (`bc-*`) |
| [Десктопное приложение Grok Build (`grok-build/desktop.md`)](grok-build/desktop.md) | Настройка `Grok Build.app 3.36+`: `~/.zshenv`, `Third-Party Imports: OFF`, `Run Everything`, очередь `queue`, модели `Inherit + Fast` |
| [Локальный CLI Grok Build (`grok-build/cli.md`)](grok-build/cli.md) | Настройка `grok 1.0.116+` CLI: `~/.grok/config.toml`, хуки, `/context-window` `500k`, ввод в `zsh` и `report_check.py` |
| [Внешний ревьюер Grok на macOS (`grok-build/mac-reviewer.md`)](grok-build/mac-reviewer.md) | Интерактивный read-only запуск `Grok Build 4.7` (`xhigh`, окно `500k`) для чтения `4.14` и внешнего ревью PR |
| [Миграция с Claude Code (`claude-code/README.md`)](claude-code/README.md) | Соответствие прежних механизмов облачного Claude Code новому контуру и слой обратной совместимости |

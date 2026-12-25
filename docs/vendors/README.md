# Каталог настройки вендоров Gauntlet

Каталог содержит пошаговые руководства и скрипты для работы с набором Gauntlet. Документы охватывают основной контур Google Antigravity (`Remote Agents` и `agy` CLI на macOS) и резервную платформу Grok Build (`Grok Build.app`, `grok` CLI и внешний ревьюер). Также в каталоге есть справка по миграции с Claude Code.

Основной вендор разработки — **Google Antigravity**. Независимую кросс-вендорную проверку карточек высокого риска (карточка `4.14` в `gauntlet/subagents.md`) и запросов на слияние (PR) выполняет **Grok Build 4.7** на macOS.

## Матрица вендоров, ролей и моделей

### Основная связка (`Google Antigravity`)

| Роль | Модель и уровень | Контур запуска | Основные задачи |
|---|---|---|---|
| Координатор (`coordinator`) | `Gemini 4 Carbon` (`High`) | Облако Antigravity (`Remote Agents`) или `agy` CLI на macOS | Вопросы начала, реестр фактов, карточка задачи, разбор PR |
| Исполнитель (`executor`) | `Gemini 4 Neon` (`Extra` / `XHigh`) — все профили; **`Gemini 4 Helium` (`Extra` / `XHigh`)** — равноправный исполнитель в `light` | Облако Antigravity (`Remote Agents`) или `agy` CLI на macOS | Реализация по карточке, тесты `AC-n`, локальные гейты, PR |
| Тестировщик (`tester`) | `Gemini 4 Neon` (`Extra` / `XHigh`) | Облако Antigravity (`Remote Agents`) или `agy` CLI на macOS | Независимые тесты чёрного ящика (`test`) и пробы выпуска (`release`) |
| Внешний ревьюер (`reviewer`) | `Grok Build 4.7` (`xhigh`, окно `500k`) | Интерактивный текстовый интерфейс (TUI) `grok` CLI или `Grok Build.app` на macOS | Второе чтение карточки `4.14` и внешнее ревью после PR |

### Резервная связка

В ревизии `5.4.2` поддерживаются две резервные конфигурации.

1. **Полная резервная платформа Grok Build (`Grok Build.app 3.36+` `Agents Window` и `grok 1.0.116+` CLI):**
   - координатор (`coordinator`) — `Grok 4.7` (`xhigh`, окно `256k`, `fast=false`);
   - ревьюер (`reviewer`), шаг 8 и карточка `4.14` — `Grok 4.7` (`xhigh`, окно `500k`, `Max Mode`, `fast=false`);
   - исполнитель (`executor`) и тестировщик (`tester`) — `Composer 2.5` (`200k`, `fast=false`, в `6×` экономичнее `Fast` при той же точности).
2. **Экономия недельной квоты внутри Antigravity:**
   - координатор — `Gemini 4 Neon` (`Extra` / `XHigh`), исполнитель в профиле `light` — `Gemini 4 Helium` (`Extra` / `XHigh`) или `Gemini 4 Neon` (`Extra` / `XHigh`), тестировщик — `Gemini 4 Neon` (`Extra` / `XHigh`), внешний кросс-вендорный ревьюер и второй чтец карточки `4.14` — `Grok Build 4.7` (`xhigh`, окно `500k`).
   - Краткая формула: `Neon Extra / Helium Extra (или Neon Extra) + Grok 4.7 xhigh`.

## Готовые руководства ревизии 5.4.2

| Материал | Назначение |
|---|---|
| [Облачная среда Antigravity (`antigravity/cloud.md`)](antigravity/cloud.md) | Архитектура облачных проектов, переменные среды, домены сети, операционные правила и шаблоны старта |
| [Скрипт облачной виртуальной машины (ВМ) (`antigravity/setup-cloud-vm.sh`)](antigravity/setup-cloud-vm.sh) | Готовый исполняемый скрипт ВМ для поля `Setup script` в проектах Antigravity |
| [Локальный CLI Antigravity на macOS (`antigravity/cli.md`)](antigravity/cli.md) | Настройка `agy` CLI (`1.5.22+`), `agy_hooks.py`, 4 роли `daily`, автосжатие, телеметрия и раннер карточек |
| [Десктопное приложение Grok Build (`grok-build/desktop.md`)](grok-build/desktop.md) | Настройка `Grok Build.app 3.36+`: `~/.zshenv`, `Third-Party Imports: OFF`, `Run Everything`, модели и диагностика сети |
| [Локальный CLI Grok Build (`grok-build/cli.md`)](grok-build/cli.md) | Настройка `grok 1.0.116+` CLI: `~/.grok/config.toml`, хуки, `/context-window` `500k`, ввод в `zsh` и `report_check.py` |
| [Внешний ревьюер Grok на macOS (`grok-build/mac-reviewer.md`)](grok-build/mac-reviewer.md) | Интерактивный read-only запуск `Grok Build 4.7` (`xhigh`, окно `500k`) для чтения `4.14` и внешнего ревью PR |
| [Миграция с Claude Code (`claude-code/README.md`)](claude-code/README.md) | Соответствие прежних механизмов облачного Claude Code новому контуру и слой обратной совместимости |

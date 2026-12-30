# Справка по миграции с Claude Code на Antigravity и Grok Build

Документ сопоставляет прежние механизмы облачного Claude Code с новым основным контуром Google Antigravity (`Remote Agents`) и Grok Build 4.7.

## Соответствие механизмов облачных контуров

| Прежний механизм Claude Code | Новый основной контур | Что меняется в работе |
|---|---|---|
| Админ-окружение `gauntlet-admin` с `GAUNTLET_GUARD=off` | Админ-проект `Настройка Gauntlet` в Antigravity Cloud | Подключены репозитории экосистемы, задано `GAUNTLET_GUARD=off`, модель `Gemini 4 Carbon` (`High`) |
| Рабочее окружение `Default` с режимом `Accept edits` | Единый проект рабочего сервиса в Antigravity Cloud | Подключён ровно один репозиторий, `GAUNTLET_GUARD` не задаётся, пресет `Always proceed (Turbo)` |
| Список `Allowed domains` уровня `Custom` | Глобальный список `Network Permissions → Read URLs` (`Allow`) | Домены документации и зеркал задаются один раз для всех проектов |
| Хуки `.claude/settings.json` в облачной сессии | Явные команды гейтов в ВМ и защита на GitHub | Локальные хуки `.agents/hooks.json` в облаке не вызываются; файлы набора держат `gauntlet kit unchanged` и `CODEOWNERS` |
| Автоархивация дочерних сессий после задачи | Отдельный чат и ВМ на каждую роль внутри проекта | Каждая беседа стартует в чистой виртуальной машине (ВМ); состояние серии хранится в `<registry.dir>/journal.md` |
| Второе чтение `4.14` и внешнее ревью через второй контур | Интерактивный `Grok Build 4.7` (`xhigh`, окно `500k`) на macOS | Запуск в изолированном `git worktree` под `--sandbox read-only` с приёмкой `report_check.py` |

## Слой обратной совместимости в бандле

Перевод Google Antigravity в основной статус не удаляет поддержку Claude Code из бандла `gauntlet-kit-bundle.md`:

- корневой `CLAUDE.md` и каталог `.claude/` (`.claude/settings.json` и read-only сабагент `.claude/agents/reviewer.md`) сохраняются как база установки и обратной совместимости;
- единый четырёхролевой режим `daily` по `gauntlet/RULES.md` и `gauntlet/roles/*.md` продолжает работать в существующих проектах;
- каталог карточек разведки и перекрёстного чтения `gauntlet/subagents.md` используется всеми вендорами одинаково;
- проверка `gauntlet kit unchanged` и хуки охраны продолжают защищать и файлы `.claude/` и `CLAUDE.md`, и файлы `.agents/` и `GEMINI.md`.

## Куда переходить дальше

- Обзор ролей, моделей и дорожной карты — [каталог вендоров (`../README.md`)](../README.md).
- Пошаговая настройка облачных проектов и скрипт ВМ — [облачная среда Antigravity (`../antigravity/cloud.md`)](../antigravity/cloud.md).
- Запуск внешнего кросс-вендорного ревьюера — [Grok Build 4.7 на macOS (`../grok-build/mac-reviewer.md`)](../grok-build/mac-reviewer.md).

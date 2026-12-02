# Раунд 23: черновики ядра сабагентов и адаптеров вендоров

> **Статусы вендоров с ревизии 4.18.0** (см. `README.md` репозитория, раздел «Статусы вендоров»):
> - **Claude Code** — базовый вендор набора (`gauntlet/`, `.claude/`).
> - **Antigravity (`agy`)** — резервный вендор: адаптер перенесён в набор 4.17.0 (`gauntlet/adapters/antigravity/`); черновик `adapters/gemini.md` сохранён только как исторический справочник (источники и проверка).
> - **Grok Build (`grok`)** — режим Турбо (`gauntlet/tools/turbo.py`) и маршрут карточек `grok` в наборе; черновой адаптер сессий `adapters/grok` (`grok.md`, `grok_hooks.py`) остаётся активным черновиком и **не заморожен** (`tests/test_grok_draft.py`, `tests/test_reviewer_verdict_parity.py`).
> - **Codex CLI (`codex`), Qwen Code (`qwen`), Kimi Code (`kimi`)** — **заморожены с 4.18.0**: черновики `adapters/{codex,qwen,kimi}.md` не обновляются при ревизиях набора, маршруты карточек перенесены в их раздел «Маршрут карточек (заморожен)», а их тесты (`tests/test_codex_hooks.py` и ветка Codex в `tests/test_reviewer_verdict_parity.py`) по умолчанию пропускаются и включаются переменной `GAUNTLET_VENDORS=codex,kimi,qwen` (или `GAUNTLET_VENDORS=all`).

Черновики, а не часть набора: в бандл не входят. Тесты репозитория (`tests/run.py`) по умолчанию гоняют хуки чернового
адаптера Grok (`test_grok_draft.py`, `test_reviewer_verdict_parity.py`) и адаптер Antigravity из бандла
(`test_agy_hooks.py`, `test_agy_card_check.py`, а вживую — `tests/agy_live.py`), а тесты замороженных черновиков Codex,
Qwen и Kimi (`test_codex_hooks.py` и метод Codex в `test_reviewer_verdict_parity.py`) включаются через
`GAUNTLET_VENDORS=all`; собственные тесты `adapters/grok/test_*.py`, `adapters/kimi/tests/` и `adapters/qwen/tests/`
запускаются отдельно. Сведённая редакция ядра, маршрута и сверки отчётов вошла в ревизию 4.5 (`gauntlet/subagents.md`,
`gauntlet/tools/report_check.py`); этот каталог сохранён как справочник.

- `core.md` — ядро: правило тщательности, приёмка отчётов координатором, формат отчёта, карточки сабагентов.
- `core-critique.md` — независимая критика ядра: 3 блокера, 17 мажоров, 5 миноров, с предложенным текстом.
  `critic-proto/report_check.py` — прототип механической сверки отчёта (цитаты `файл:строка` и дешёвые команды).
- `routing.md` — правило маршрута сабагентов: свои, CLI другого вендора, вручную через владельца.
- `adapters/<вендор>.md` — адаптер: что это и куда ставить, промпты, сопоставление механизмов, пределы и
  источники, раздел «Проверка». Рядом — файлы для установки (`files/`), прослойки хуков и их тесты.
- `pilot/` — пакет теневого пилота координатора (`carbon-coordinator.md`), лист сравнения связок (`comparison.md`) и
  сводка по ролям и первоисточникам (`rolefit.json`).

Вендоры (на 2026-11-24): Codex — OpenAI Codex CLI 0.172.0; Gemini Carbon — модель Gemini 4 Carbon в Antigravity
CLI `agy` 1.5.16; Grok 4.7 Build — Grok Build (`grok`, @xai-official/grok 1.0.92) с моделью Grok 4.7; Kimi 3.1 Pro —
модель Kimi K3.1 Pro в Kimi Code CLI 2.7.3; Qwen 4 Max — модель Qwen4-Max в Qwen Code 0.28.4.

Каждый черновик проверен отдельным агентом по первоисточникам (документация и исходники версии, пакеты npm,
issues), найденные дыры исправлены на месте. Вживую CLI вендоров не запускались: в этой среде нет их ключей.
Хуки проверены на синтетических событиях в формате вендора.

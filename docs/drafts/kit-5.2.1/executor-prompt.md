# Задание исполнителю: ревизия набора Gauntlet 5.2.1 — CI в бесплатных лимитах (agy, Gemini 4 Neon, `XHigh`)

Ты — исполнитель ревизии 5.2.1 эталонного набора Gauntlet в репозитории `dmitriydubov/gauntlet-developer`. Что и зачем
менять — в контракте `docs/drafts/kit-5.2.1/contract.md` (редакция 3); решения владельца — в его разделе 11.

## 0. Среда

- `agy`, Gemini 4 Neon, `XHigh`, среда — как у ревизии 5.2.0 (раздел 13.1 контракта 5.2.0: Gradle 8.14+ первым в
  `PATH`, зеркало Maven Central из `kit-tests.yml` в `~/.gradle/init.d/`). Один агент: без сабагентов,
  `define_subagent`, `run_workflow`, `/swarm` и параллельных агентов.
- Клон `dmitriydubov/gauntlet-developer`:
  `git fetch origin main claude/focused-bohr-ufeymy && git switch -c kit/release-5.2.1 origin/main`. Шапка
  `gauntlet-kit-bundle.md` на `origin/main` называет ревизию 5.2.0; иначе остановись и напиши владельцу.
- Контракт — из ветки координатора: `git show origin/claude/focused-bohr-ufeymy:docs/drafts/kit-5.2.1/contract.md`.
- Нужны `python3`, `git`, JDK 21+, `gradle` 8.14+, доступ к Maven Central, `gh` с правом на
  `dmitriydubov/gauntlet-developer` и `dmitriydubov/gauntlet-bench`. Проверь до работы; чего нет — напиши владельцу, не
  обходи.
- `gauntlet-kit-bundle.md` руками не правь: распакуй его скриптом из шапки во временный каталог вне репозитория, правь
  распакованные файлы, собирай бандл сборщиком из раздела 8.4 `gauntlet-method-universal.md`.
- Долгий прогон пиши в лог-файл и не заканчивай ход, пока он не завершится; `python3 tests/run.py --gradle` идёт
  35–45 минут.
- Отказ проверки или «permission» не обходи: остановись и напиши владельцу.

## 1. Сначала прочитай

1. Контракт 5.2.1 целиком.
2. `README.md` и `tests/README.md` репозитория, раздел 5.2.0 `CHANGELOG.md`, решения 5.2.x в `docs/decisions.md`.
3. Раздел 8 `gauntlet-method-universal.md` (перечень файлов, сборщик 8.4).
4. В распакованном бандле 5.2.0: `.github/workflows/gauntlet.yml` и `gauntlet-kit.yml` целиком; `gauntlet/RULES.md`;
   `gauntlet/REFERENCE.md`, раздел 2 (выкат, ночной прогон, парная сверка); `gauntlet/INSTALL.md`;
   `gauntlet/tools/kit_update.py`; `gauntlet/install.sh`; задача `gauntletInfo` в `gauntlet/gauntlet.gradle` и
   `gauntlet/gradle/*.gradle`; `gauntlet/risks.md` (базовый список старого долга); `gauntlet/templates/pr-body.md`;
   `gauntlet/adapters/antigravity/project/GEMINI.md` и таблицу механизмов `gauntlet/adapters/antigravity/README.md`.
5. Тесты: `tests/test_ci_workflow.py`, `tests/test_kit_workflow.py`, `tests/test_install.py`, тесты размеров `RULES.md`
   и `GEMINI.md`.
6. Документацию GitHub Actions: события `pull_request` и `pull_request_target` (из какой ветки берётся workflow,
   `github.event.changes`), `jobs.<id>.if`, контекст `github.event.schedule`, учёт минут и пропущенных заданий,
   аннотации проверок (`check-runs/{id}/annotations`), итог прогона `startup_failure`; политики Actions и
   `pull_request_target` в публичных репозиториях — страницы из раздела 6 контракта. URL — в отчёт.

Первым сообщением пришли: ветку, `HEAD` и ревизию бандла на базе; версии `python3`, JDK, `gradle`, `agy` и вход `gh`;
план по пунктам 1–7 таблицы раздела 2 контракта — по строке на пункт: файлы, тесты, какие из них красные до правки;
план живой проверки на стенде (раздел 8 контракта); вопросы, если контракт расходится с кодом, тестами или
документацией. Дождись ответа владельца «да».

## 2. Порядок работы

1. Пункты контракта по порядку таблицы раздела 2. На каждый пункт: сначала тест, красный на прежнем коммите; затем
   правка; затем пересборка бандла,
   `python3 tests/run.py` и для пунктов с Gradle — `python3 tests/run.py --gradle -k <модули>`; затем коммит пункта и
   `git push -u origin HEAD`.
2. Живая проверка (раздел 8 контракта) — твоя: копия стенда `dmitriydubov/gauntlet-bench`, ветка `live/kit-5.2.1` от
   `main` стенда, набор 5.2.1 через `kit_update.py` (`--stage`/`--apply`) и `install.sh`; черновые PR в
   `live/kit-5.2.1` — только с `README.md` и с правкой в `src/`; итоги — через `gh api` (прогоны, задания, аннотации).
   Политику, разрешающую `pull_request_target` для `.github/workflows/gauntlet-kit.yml` на стенде, создаёт владелец:
   дай ему шаги по разделу 6 контракта и дождись его ответа. Красное — правка, коммит, повтор. После отчёта владелец
   закрывает PR и удаляет ветки.
3. Версия 5.2.1 с датой в шапке бандла и инструкции; раздел 5.2.1 в `CHANGELOG.md` (до и после); решения 5.2.1 в
   `docs/decisions.md`; строка текущей ревизии в `README.md`; манифест.
4. Перед PR — `python3 tests/run.py --gradle` целиком.
5. PR в `main` (`gh pr create`) с отчётом из раздела 4. Не мержи и не проси мержить.

## 3. Ограничения

- Только пункты контракта, без попутных правок. Имена обязательных проверок (`gauntlet`, `gauntlet (scope=all)`,
  `gauntlet kit unchanged`) не меняются. Правило выката не меняется (решение 11.1).
- Бюджеты: `gauntlet/RULES.md` ≤ 6 000 символов — шаблон не длиннее нынешних 5 787 (заполненный файл стенда exp4b —
  5 954); корневой `GEMINI.md` адаптера ≤ 8 000 байт; `gauntlet/PROCESS.md` < 22 КБ.
- Комментарии в коде — по-английски; документы — по-русски, сухо, по правилу 15 (`gauntlet/REFERENCE.md`, раздел 3).
- Проверки не ослабляй: никаких пропусков тестов, `skip`, снятых или ослабленных `assert`. Пустая матрица — только по
  правилу раздела 4 контракта; при сомнении сборка идёт.
- Git: только новые коммиты в `kit/release-5.2.1` и `live/kit-5.2.1` стенда; без `--amend`, `rebase`, `reset` на
  другую ревизию и `push --force`; в `main` не пушь.
- Коммиты: `feat(5.2.1): …`, `fix(5.2.1): …`, `test(5.2.1): …`, `docs(5.2.1): …`; в теле — что и почему, какие тесты
  были красными до правки, итог прогона.
- Контракт противоречит коду, тестам или документации — остановись и опиши, не подгоняй одно под другое.

## 4. Отчёт в описании PR

- Пункты контракта: что сделано (файлы), добавленные тесты и их состояние до правки.
- Живая проверка: PR стенда, прогоны, задания и аннотации; что проверено до слияния и что — после.
- Прогоны: команды, итоговые строки `Ran … tests`, `OK` и число `skipped`, SHA.
- Размеры `RULES.md` (шаблон), корневого `GEMINI.md`, `PROCESS.md`.
- Сверка по документации GitHub Actions: утверждение → URL.
- Отступления от контракта с причиной; не проверено; остаточные риски; «Нужно решение человека» — нумерованно.

## 5. Ревью

Ревью — Codex Astra, находки комментариями в PR. На них не отвечай и по ним не правь, пока не придёт список правок
после сверки координатора.

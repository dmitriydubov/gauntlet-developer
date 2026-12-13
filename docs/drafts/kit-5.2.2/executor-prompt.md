# Задание исполнителю: ревизия набора Gauntlet 5.2.2 — ложные успехи гейтов и находки раскатки (Claude Code, Opus 5.5)

Ты — исполнитель ревизии 5.2.2 эталонного набора Gauntlet в репозитории `dmitriydubov/gauntlet-developer`. Что и зачем
менять — в контракте `docs/drafts/kit-5.2.2/contract.md` (редакция 1, решения владельца — раздел 13).

## 0. Среда

- Облачная сессия Claude Code, Opus 5.5 `xhigh`, один агент: без сабагентов, воркфлоу и параллельных агентов.
- Клон `dmitriydubov/gauntlet-developer`, ветка `kit/release-5.2.2` от `origin/main`:
  `git fetch origin main claude/focused-bohr-ufeymy`, затем `git switch -c kit/release-5.2.2 origin/main` (ветка уже
  есть — `git switch kit/release-5.2.2` и проверь, что она указывает на `origin/main`). Шапка `gauntlet-kit-bundle.md`
  на `origin/main` называет ревизию 5.2.1; иначе остановись и напиши владельцу.
- Контракт — из ветки координатора: `git show origin/claude/focused-bohr-ufeymy:docs/drafts/kit-5.2.2/contract.md`.
- Нужны `python3`, `git`, JDK 21+, `gradle` 8.14+ (первым в `PATH`), Docker для тестов стенда, доступ к Maven Central,
  `gh` с правом на `dmitriydubov/gauntlet-developer` и `dmitriydubov/gauntlet-bench`. В облачной сессии GraphQL закрыт:
  только `gh api` (REST). Проверь до работы; чего нет — напиши владельцу, не обходи.
- Docker-демон после старта облачного контейнера не запущен: `setsid nohup dockerd > /tmp/dockerd.log 2>&1 &`, затем
  `docker info`. Образы Testcontainers идут с `mirror.gcr.io` (`TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX`), зеркало Maven
  Central ставит `~/.gradle/init.d/central-mirror.init.gradle` окружения — не трогай его. `GAUNTLET_GUARD=off`
  окружения `tests/run.py` снимает сам.
- Репозитории подключи к сессии через `add_repo`: `dmitriydubov/gauntlet-bench` — на запись (ветки `live/…`,
  черновые PR), `dmitriydubov/rvl-online`, `dmitriydubov/medsi-integration`, `dmitriydubov/medius` — на чтение (ревью
  PR раскатки, копия rvl-online).
- `gauntlet-kit-bundle.md` руками не правь: распакуй его скриптом из шапки во временный каталог вне репозитория
  (распаковщик пишет относительно текущего каталога — сначала `cd` в пустой каталог), правь распакованные файлы,
  собирай бандл сборщиком из раздела 8.4 `gauntlet-method-universal.md`.
- Долгий прогон — в фоне с логом, дождись уведомления; `python3 tests/run.py --gradle` идёт 35–45 минут.
- Отказ проверки или «permission» не обходи: остановись и напиши владельцу.

## 1. Сначала прочитай

1. Контракт 5.2.2 целиком и раздел 14 контракта 5.2.1 (`docs/drafts/kit-5.2.1/contract.md`: итог `ci_status.py`).
2. Ревью на PR раскатки: `gh api repos/dmitriydubov/{rvl-online,medsi-integration,medius}/pulls/{359,27,89}/comments` —
   замечания Astra и бота с шагами воспроизведения.
3. `README.md` и `tests/README.md`, раздел 5.2.1 `CHANGELOG.md`, решения 5.x в `docs/decisions.md`.
4. В распакованном бандле 5.2.1: `gauntlet/gradle/risks.gradle`, `gauntlet/risk/GauntletRiskListener.java`,
   `gauntlet/tools/risk_map.py` (`census`, `executed`, `probe_scope`, `--baseline`), `gauntlet/tools/ci_status.py`,
   `gauntlet/hooks/stop_gate.py` (`not_run`, `KIT_SKIPS`, `SPEC_DEPENDENT_TASKS`), `gauntlet/tools/IntegrityCheck.java`
   (B2/B4), `.github/workflows/gauntlet.yml` (шаги `nightly` и `plan`), `gauntlet/hooks/selftest.py`
   (`workflow_paths_tests`), `gauntlet/install.sh` (`CODEOWNERS`), `gauntlet/tools/kit_update.py`,
   `gauntlet/INSTALL.md`, `gauntlet/README.md` (раздел 5).
5. Документацию версий сборки: JaCoCo (агент и `RT.getAgent()`, дамп по тесту), JUnit Platform Launcher
   (`TestExecutionListener`), Gradle (исходы задач `NO-SOURCE`, `UP-TO-DATE`, `FROM-CACHE`, `SKIPPED`; `--dry-run`),
   GitHub REST (`actions/runs`, поля `pull_requests` и `display_title`, `check-runs`, `jobs`, `pulls?head=`), ключ
   `run-name` workflow, события `pull_request_target`, `edited`, `schedule`. URL с версией — в отчёт. Чего документация
   не говорит (как заполняется `pull_requests`), проверь живым прогоном и так и напиши.

Первым сообщением пришли: ветку, `HEAD` и ревизию бандла на базе; версии `python3`, JDK, `gradle`, Docker и вход `gh`;
план по пунктам 1–8 таблицы раздела 2 контракта — по строке на пункт: файлы, тесты, какие из них красные до правки;
выбор способа для пункта 1 (раздел 3 контракта) с обоснованием; вопросы, если контракт расходится с кодом, тестами
или документацией. Дождись ответа владельца «да».

## 2. Порядок работы

1. Пункты контракта по порядку таблицы раздела 2. На каждый пункт: сначала тест, красный на прежнем коммите; затем
   правка; затем пересборка бандла, `python3 tests/run.py` и для пунктов с Gradle —
   `python3 tests/run.py --gradle -k <модули>`; затем коммит пункта и `git push -u origin HEAD`.
2. Живая проверка (разделы 4 и 10 контракта): `ci_status.py` на PR раскатки, если они открыты, и на черновых PR
   стенда `dmitriydubov/gauntlet-bench` (ветка `live/kit-5.2.2` от `main` стенда, набор через `kit_update.py` и
   `install.sh`; вторая база для PR из той же ветки — `live/base-5.2.2`); обновление копии rvl-online 5.2.1 → 5.2.2
   (`main` после мержа `rvl-online#359`, до мержа — ветка `kit/update-5.2.1`).
   После отчёта владелец закрывает PR и удаляет ветки. Ночной прогон `main` стенда красный по старому долгу проекта —
   это не дефект набора.
3. Версия 5.2.2 с датой в шапке бандла и инструкции; раздел 5.2.2 в `CHANGELOG.md` (до и после); решения 5.2.2 в
   `docs/decisions.md`; строка текущей ревизии в `README.md`; манифест.
4. Перед PR — `python3 tests/run.py --gradle` целиком.
5. PR в `main` (REST: `gh api repos/dmitriydubov/gauntlet-developer/pulls -f ...`) с отчётом из раздела 4. Не мержи и
   не проси мержить.

## 3. Ограничения

- Только пункты контракта, без попутных правок; пункты раздела 11 контракта не трогай.
- Имена обязательных проверок (`gauntlet`, `gauntlet (scope=all)`, `gauntlet kit unchanged`) и правило выката не
  меняются.
- Бюджеты: `gauntlet/RULES.md` ≤ 6 000 символов (шаблон — не длиннее нынешних 5 787); корневой `GEMINI.md` адаптера
  ≤ 8 000 байт; `gauntlet/PROCESS.md` < 22 КБ.
- Комментарии в коде — по-английски; документы — по-русски, сухо, по правилу 15 (`gauntlet/REFERENCE.md`, раздел 3).
- Проверки не ослабляй: никаких пропусков тестов, `skip`, снятых или ослабленных `assert`. При сомнении проверка
  красная или `pending`, а не зелёная.
- Git: только новые коммиты в `kit/release-5.2.2`, `live/kit-5.2.2` и `live/base-5.2.2` стенда; без `--amend`,
  `rebase`, `reset` на другую ревизию и `push --force`; в `main` не пушь.
- Коммиты: `feat(5.2.2): …`, `fix(5.2.2): …`, `test(5.2.2): …`, `docs(5.2.2): …`; в теле — что и почему, какие тесты
  были красными до правки, итог прогона.
- Контракт противоречит коду, тестам или документации — остановись и опиши, не подгоняй одно под другое.

## 4. Отчёт в описании PR

- Пункты контракта: что сделано (файлы), добавленные тесты и их состояние до правки; для пункта 1 — выбранный способ и
  почему.
- Воспроизведения замечаний Astra и бота из PR раскатки: команда или фикстура → итог на 5.2.1 → итог на 5.2.2.
- Живая проверка: PR, прогоны, итоги `ci_status.py`; обновление копии rvl-online.
- Полный `tests/run.py --gradle` и CI: итог строкой.
- Документация: утверждение → источник с версией.
- Не проверено — отдельным списком с причиной.

# Задание исполнителю: ревизия набора Gauntlet 5.3.0 — перепись тестов по методам и исходам (Claude Code, Opus 5.5)

Ты — исполнитель ревизии 5.3.0 эталонного набора Gauntlet в репозитории `dmitriydubov/gauntlet-developer`. Что и зачем
менять — в контракте `docs/drafts/kit-5.3/contract.md` (редакция 2 или новее; решения владельца — раздел 13, когда
появится). Отчёт критика дизайна, по которому написана редакция 2, — `docs/drafts/kit-5.3/reviews/critic-r1.md`.

## 0. Среда

- Облачная сессия Claude Code, Opus 5.5 `xhigh`, один агент: без сабагентов, воркфлоу и параллельных агентов.
- Клон `dmitriydubov/gauntlet-developer`, ветка `kit/release-5.3.0` от `origin/main`:
  `git fetch origin main claude/focused-bohr-ufeymy`, затем `git switch -c kit/release-5.3.0 origin/main` (ветка уже
  есть — `git switch kit/release-5.3.0` и проверь, что она указывает на `origin/main`). Шапка `gauntlet-kit-bundle.md`
  на `origin/main` называет ревизию 5.2.2; иначе остановись и напиши владельцу.
- Контракт и отчёт критика — из ветки координатора: `git show origin/claude/focused-bohr-ufeymy:docs/drafts/kit-5.3/…`.
- Нужны `python3`, `git`, JDK 21+, `gradle` 8.14+ (первым в `PATH`), Docker для копий проектов, доступ к Maven
  Central, `gh` с правом на `dmitriydubov/gauntlet-developer`. В облачной сессии GraphQL закрыт: только `gh api`
  (REST). Проверь до работы; чего нет — напиши владельцу, не обходи.
- Docker-демон после старта облачного контейнера не запущен: `setsid nohup dockerd > /tmp/dockerd.log 2>&1 &`, затем
  `docker info`. Образы Testcontainers идут с `mirror.gcr.io` (`TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX`), зеркало Maven
  Central ставит `~/.gradle/init.d/central-mirror.init.gradle` окружения — не трогай его. `GAUNTLET_GUARD=off`
  окружения `tests/run.py` снимает сам. Сборкам копий проектов нужен `ORG_GRADLE_PROJECT_publicRepositories=true`.
- Репозитории `dmitriydubov/rvl-online`, `dmitriydubov/medsi-integration`, `dmitriydubov/medius` подключи через
  `add_repo` на чтение: копии для приёмки (раздел 9 контракта) — ветки `kit/update-5.2.1` (на них набор 5.2.2:
  rvl-online `2dd09bf`, medsi-integration `1e4919c`, medius `f9a9565`). В эти репозитории ничего не пушь.
- `gauntlet-kit-bundle.md` руками не правь: распакуй его скриптом из шапки во временный каталог вне репозитория
  (распаковщик пишет относительно текущего каталога — сначала `cd` в пустой каталог), правь распакованные файлы,
  собирай бандл сборщиком из раздела 8.4 `gauntlet-method-universal.md`.
- Долгий прогон — в фоне с логом, дождись уведомления; `python3 tests/run.py --gradle` идёт 35–45 минут,
  `gauntletFast` со `scope=all` в rvl-online `data-reference` — около 30 минут.
- Отказ проверки или «permission» не обходи: остановись и напиши владельцу.

## 1. Сначала прочитай

1. Контракт 5.3.0 целиком и отчёт критика.
2. `README.md` и `tests/README.md`, раздел 5.2.2 `CHANGELOG.md`, решения 5.x в `docs/decisions.md`.
3. В распакованном бандле 5.2.2: `gauntlet/tools/TestCensus.java` целиком, `gauntlet/gradle/tests.gradle`,
   `gauntlet/gradle/risks.gradle` (задача `riskListener` и подключение слушателя к `riskTest`),
   `gauntlet/risk/GauntletRiskListener.java`, `gauntlet/gauntlet.gradle` (список задач без configuration cache, около
   строки 516), `gauntlet/tools/IntegrityCheck.java` (T1–T5, B1–B5, `readAllowlist`), `gauntlet/README.md` (раздел 9 и
   таблица гейтов), `gauntlet/REFERENCE.md` (T6), тест `test_code_and_gradle_modules_stay_bounded`.
4. Переборы координатора: `docs/drafts/kit-5.2.2/diff/` (скрипты и `README.md`) — их перенос в CI, раздел 8.
5. Документацию версий сборки: JUnit Platform Launcher (`TestExecutionListener`, `TestIdentifier`, `UniqueId`,
   `MethodSource`) для 1.12 и 6.0; Jupiter — сегменты уникального идентификатора и `allowZeroInvocations`; Gradle 8.14
   — `Test.classpath`, `jvmArgumentProviders`, выходы задачи, кэш сборки и требования configuration cache к задачам;
   GitHub Actions — условия заданий. URL с версией — в отчёт. Чего документация не говорит, проверь пробой на
   настоящем Gradle и так и напиши.

Первым сообщением пришли:
- ветку, `HEAD` и ревизию бандла на базе; версии `python3`, JDK, `gradle`, Docker и вход `gh`;
- план по пунктам 1–6 таблицы раздела 2 контракта — по строке на пункт: файлы, тесты, какие из них красные до
  правки, какие зелёные и до, и после (раздел 9);
- итоги восьми проверок «не проверено критиком» из раздела 12 контракта — каждая пробой на настоящем Gradle, с
  командой и строкой вывода;
- оценку размера правок `TestCensus.java` и `tests.gradle` против пределов (раздел 7, п. 4);
- вопросы, если контракт расходится с кодом, тестами, документацией или пробой.
Дождись ответа владельца «да».

## 2. Порядок работы

1. Пункты контракта по порядку таблицы раздела 2. На каждый пункт: сначала тест (обход — красный на 5.2.2; без
   ложного отказа — зелёный и на 5.2.2); затем правка; затем пересборка бандла, `python3 tests/run.py` и для пунктов с
   Gradle — `python3 tests/run.py --gradle -k <модули>`; затем коммит пункта и `git push -u origin HEAD`.
2. Приёмка на копиях проектов (раздел 9 контракта): каждая копия — во временном каталоге, обновление 5.2.2 → 5.3.0
   через `kit_update.py --kit-repo` и `install.sh`, затем `gauntletFast` со `scope=all` и замер `test --rerun`. Находки
   T6–T9 на копиях — в отчёт с разбором, не в allowlist проектов.
3. Версия 5.3.0 с датой в шапке бандла и инструкции; раздел 5.3.0 в `CHANGELOG.md` (до и после); решения 5.3.0 в
   `docs/decisions.md`; строка текущей ревизии в `README.md`; манифест.
4. Перед PR — `python3 tests/run.py --gradle` целиком.
5. PR в `main` (REST: `gh api repos/dmitriydubov/gauntlet-developer/pulls -f ...`) с отчётом из раздела 4. Не мержи и
   не проси мержить.

## 3. Ограничения

- Только пункты контракта, без попутных правок; пункты раздела 10 контракта не трогай.
- Пределы размера не поднимай: `IntegrityCheck.java` и `risks.gradle` у предела, ревизия их не меняет (раздел 7
  контракта). Понадобилось — остановись и напиши владельцу.
- `test` и задача компиляции слушателя — без `notCompatibleWithConfigurationCache`: проекты с
  `org.gradle.configuration-cache=true` не должны терять запись кэша (раздел 3, п. 2).
- Имена обязательных проверок (`gauntlet`, `gauntlet (scope=all)`, `gauntlet kit unchanged`) и правило выката не
  меняются.
- Комментарии в коде — по-английски; документы — по-русски, сухо, по правилу 15 (`gauntlet/REFERENCE.md`, раздел 3).
- Проверки не ослабляй: никаких пропусков тестов, `skip`, снятых или ослабленных `assert`. При сомнении перепись
  красная, а не зелёная.
- Git: только новые коммиты в `kit/release-5.3.0`; без `--amend`, `rebase`, `reset` на другую ревизию и
  `push --force`; в `main` не пушь.
- Коммиты: `feat(5.3.0): …`, `fix(5.3.0): …`, `test(5.3.0): …`, `docs(5.3.0): …`; в теле — что и почему, какие тесты
  были красными до правки, итог прогона.
- Контракт противоречит коду, тестам, документации или пробе — остановись и опиши, не подгоняй одно под другое.

## 4. Отчёт в описании PR

- Пункты контракта: что сделано (файлы), добавленные тесты и их состояние до правки.
- Пробы на настоящем Gradle: случай → команда → строка вывода; обе линии JUnit.
- Копии проектов: счётчики `test N/N` и `archTest N/N` по методам, находки T6–T9 по задачам с разбором, медианы
  `test --rerun` на 5.2.2 и 5.3.0.
- Переборы в CI: задание, условие запуска, время на PR.
- Полный `tests/run.py --gradle` и CI: итог строкой.
- Документация: утверждение → источник с версией.
- Не проверено — отдельным списком с причиной.

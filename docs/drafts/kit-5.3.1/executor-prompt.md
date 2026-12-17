# Задание исполнителю: ревизия набора Gauntlet 5.3.1 — журнал исходов задач вместо разбора консоли (Claude Code, Opus 5.5)

Ты — исполнитель ревизии 5.3.1 эталонного набора Gauntlet в репозитории `dmitriydubov/gauntlet-developer`. Что и зачем
менять — в контракте `docs/drafts/kit-5.3.1/contract.md` (редакция 3 или новее; решения владельца — раздел 13). Отчёт
критика дизайна, по которому написана редакция 3, — `docs/drafts/kit-5.3.1/reviews/critic-r1.md`. Пробы координатора —
`docs/drafts/kit-5.3.1/probes/`.

## 0. Среда

- Облачная сессия Claude Code, Opus 5.5 `xhigh`, один агент: без сабагентов, воркфлоу и параллельных агентов.
- Клон `dmitriydubov/gauntlet-developer`, ветка `kit/release-5.3.1` от `origin/main`:
  `git fetch origin main claude/focused-bohr-ufeymy`, затем `git switch -c kit/release-5.3.1 origin/main`. Если ветка
  уже есть — `git switch kit/release-5.3.1` и проверь, что она указывает на `origin/main`. Шапка
  `gauntlet-kit-bundle.md` на `origin/main` должна называть ревизию 5.3.0; иначе остановись и напиши владельцу.
- Контракт, отчёт критика и пробы — из ветки координатора: `git show origin/claude/focused-bohr-ufeymy:docs/drafts/kit-5.3.1/…`.
- Нужны:
  - `python3`, `git`;
  - JDK 21 и JDK 17: Gradle 8.2.1 на JDK 21 не запускается; JDK 17 ставится `apt-get install -y
    openjdk-17-jdk-headless`, ошибку настройки пакета `zsh` при этом можно не чинить;
  - `gradle` 8.14.3 (первым в `PATH`) и Gradle 8.2.1 для пробы №28 — дистрибутив с `services.gradle.org`, распакуй вне
    репозитория;
  - Docker для копий проектов, доступ к Maven Central;
  - `gh` с правом на `dmitriydubov/gauntlet-developer`. В облачной сессии GraphQL закрыт: только `gh api` (REST).

  Проверь до работы; чего нет — напиши владельцу, не обходи.
- Docker-демон после старта облачного контейнера не запущен: `setsid nohup dockerd > /tmp/dockerd.log 2>&1 &`, затем
  `docker info`. Зеркало Maven Central ставит `~/.gradle/init.d/central-mirror.init.gradle` окружения — не трогай его.
  `GAUNTLET_GUARD=off` окружения `tests/run.py` снимает сам. Сборкам копий проектов нужен
  `ORG_GRADLE_PROJECT_publicRepositories=true`.
- Репозитории `dmitriydubov/rvl-online`, `dmitriydubov/medsi-integration`, `dmitriydubov/medius` подключи через
  `add_repo` на чтение. Копии для приёмки — их `main` с набором 5.3.0 (мерж раскатки: rvl-online `4528d19`, medius
  `e6a1ff6`, medsi-integration `ecb35a1`). В эти репозитории ничего не пушь.
- `gauntlet-kit-bundle.md` руками не правь. Распакуй его скриптом из шапки во временный каталог вне репозитория:
  распаковщик пишет относительно текущего каталога, поэтому сначала `cd` в пустой каталог. Правь распакованные файлы,
  собирай бандл сборщиком из раздела 8.4 `gauntlet-method-universal.md`.
- Долгий прогон — в фоне с логом, дождись уведомления. `python3 tests/run.py --gradle` идёт 35–50 минут, `gauntletFast`
  со `scope=all` в rvl-online `data-reference` — около 22 минут.
- Отказ проверки или «permission» не обходи: остановись и напиши владельцу.

## 1. Сначала прочитай

1. Контракт 5.3.1 целиком, отчёт критика и `probes/README.md`.
2. `README.md` и `tests/README.md`, раздел 5.3.0 `CHANGELOG.md`, решения 5.x в `docs/decisions.md`.
3. В распакованном бандле 5.3.0:
   - `gauntlet/hooks/stop_gate.py`: константы строк 80–140, `run_gradle()` и `run_gradle_fast()` (около 715–810),
     `gate_tasks()`, `not_run()`, `not_run_message()`, `verify_ran()`, `classify_run()`, `is_green_gate_output()`
     (1000–1105), запись штампа (около 1333–1360), `run_logged()` (1552), `verify_green()` (1880–1925);
   - `gauntlet/gauntlet.gradle`: `skippedByTheKit` (276), список задач без configuration cache (515);
   - `gauntlet/gradle/lock.gradle` — существующая служба сборки;
   - отпечатки окружения: `gauntlet/gradle/pit.gradle` (около 256–263, 412, 512) и `gauntlet/gradle/gherkin-env.gradle`
     (около 300–356); шарды — `gauntlet/gradle/gherkin-tasks.gradle` (около 261–319);
   - `gauntlet/tools/TestCensus.java`: `CHANNEL_WORDS` и `channelNamed()` (около 1397–1450);
   - `.github/workflows/gauntlet.yml`: три запуска Gradle гейта (около 588, 842, 907) и путь артефакта (около 636);
   - `gauntlet/README.md` (раздел 9), `gauntlet/REFERENCE.md` (Stop и `--verify-ran`), `gauntlet/PROCESS.md`,
     `gauntlet/subagents.md`, адаптер Antigravity — где они называют строки `> Task`.
4. Тесты: `tests/test_hooks_stop_gate.py` (`VerifyRan`, классификация), `tests/test_gradle_e2e.py` (`GateRan`),
   `tests/run.py`, `tests/test_bundle.py` (пределы размера).
5. Документацию версий сборки — URL с версией в отчёт:
   - Gradle 8.14.3: глава «Using Shared Build Services» (раздел «Receiving information about task execution»), Javadoc
     `BuildEventsListenerRegistry`, `OperationCompletionListener`, `TaskFinishEvent`, `TaskSkippedResult`,
     `TaskSuccessResult`, `BuildServiceRegistry` и `BuildServiceRegistration`, `Project.getBuildTreePath()`;
   - GitHub Actions — переменные окружения шага и команды.

   Чего документация не говорит, проверь пробой на настоящем Gradle и так и напиши.

Первым сообщением пришли:
- ветку, `HEAD` и ревизию бандла на базе; версии `python3`, JDK 21 и 17, Gradle 8.14.3 и 8.2.1, Docker и вход `gh`;
- план по пунктам 1–7 таблицы раздела 2 контракта — по строке на пункт: файлы, тесты, какие из них красные до правки,
  какие зелёные и до, и после (раздел 7);
- итоги проверок раздела 11 контракта — каждая пробой на настоящем Gradle, с командой и строкой вывода;
- оценку размера правок `stop_gate.py`, `journal.gradle`, `gauntlet.gradle`, `pit.gradle`, `gherkin-env.gradle` и
  `TestCensus.java` против пределов (раздел 8);
- вопросы, если контракт расходится с кодом, тестами, документацией или пробой.

Дождись ответа владельца «да».

## 2. Порядок работы

1. Пункты контракта по порядку таблицы раздела 2. На каждый пункт:
   - сначала тест: пробел — красный на 5.3.0; без ложного успеха — красный и на 5.3.0, и после;
   - затем правка;
   - затем пересборка бандла, `python3 tests/run.py`, а для пунктов с Gradle — `python3 tests/run.py --gradle -k
     <модули>`;
   - затем коммит пункта и `git push -u origin HEAD`.
2. Приёмка на копиях проектов (раздел 7 контракта). Каждая копия — во временном каталоге, обновление 5.3.0 → 5.3.1
   через `kit_update.py --kit-repo` и `install.sh`. Затем `stop_gate.py --run-logged gauntletFast` и `--verify-ran
   gauntletFast`: вердикт и список задач — как на 5.3.0, замер времени — раздел 11. Расхождения — в отчёт с разбором.
3. Версия 5.3.1 с датой в шапке бандла и инструкции; раздел 5.3.1 в `CHANGELOG.md` (было и стало); решения 5.3.1 в
   `docs/decisions.md`; строка текущей ревизии в `README.md`; манифест.
4. Перед PR — `python3 tests/run.py --gradle` целиком.
5. PR в `main` (REST: `gh api repos/dmitriydubov/gauntlet-developer/pulls -f ...`) с отчётом из раздела 4. Не мержи и
   не проси мержить.

## 3. Ограничения

- Только пункты контракта, без попутных правок; пункты раздела 9 контракта не трогай.
- Пределы размера не поднимай (раздел 8 контракта). Понадобилось — остановись и напиши владельцу.
- Журналы-фикстуры для модульных тестов `stop_gate.py` снимай с настоящего Gradle со службой набора, хотя бы по
  одному на каждый исход и на запись пропуска набора. Рукописная фикстура, которой нет у настоящей службы, даёт
  зелёный тест на неработающей правке (урок раунда 2 PR #40).
- Имена обязательных проверок (`gauntlet`, `gauntlet (scope=all)`, `gauntlet kit unchanged`) и правило выката не
  меняются.
- Комментарии в коде — по-английски; документы — по-русски, сухо, по правилу 15 (`gauntlet/REFERENCE.md`, раздел 3).
- Проверки не ослабляй: никаких пропусков тестов, `skip`, снятых или ослабленных `assert`. При сомнении вердикт
  красный, а не зелёный.
- Git: только новые коммиты в `kit/release-5.3.1`; без `--amend`, `rebase`, `reset` на другую ревизию и
  `push --force`; в `main` не пушь.
- Коммиты: `feat(5.3.1): …`, `fix(5.3.1): …`, `test(5.3.1): …`, `docs(5.3.1): …`; в теле — что и почему, какие тесты
  были красными до правки, итог прогона.
- Ответы в треды ревью публикуй только с разрешения пользователя своей сессии.
- Контракт противоречит коду, тестам, документации или пробе — остановись и опиши, не подгоняй одно под другое.

## 4. Отчёт в описании PR

- Пункты контракта: что сделано (файлы), добавленные тесты и их состояние до правки.
- Пробы на настоящем Gradle: случай → команда → строка вывода; Gradle 8.14.3 и 8.2.1.
- Копии проектов: вердикт и список задач гейта на 5.3.0 и 5.3.1, время `--run-logged gauntletFast` (медиана трёх
  прогонов), журнал medius `infoclinica-adapter`.
- Ускорители: история PIT и пропуск мутантов Gherkin на втором прогоне подряд.
- Полный `tests/run.py --gradle` и CI: итог строкой.
- Документация: утверждение → источник с версией.
- Удалённые тесты консольных шаблонов — по строке с причиной.
- Не проверено — отдельным списком с причиной.

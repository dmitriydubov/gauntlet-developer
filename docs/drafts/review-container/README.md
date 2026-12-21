# Контейнер ревьюера

Замена VM `agy-gauntlet` для внешнего ревью PR набора на Docker этого Mac: Linux, JDK 21 (по умолчанию), JDK 17 и
JDK 25, Python 3.12, Gradle 8.14.3 на PATH, git, gh и agy. JDK 17 нужен Gradle 8.2.1 в тесте №28 ревизии 5.3.1: тест
сам пишет обёртку 8.2.1 и ищет JDK в `/usr/lib/jvm`. Это инструменты CI набора (`.github/workflows/kit-tests.yml`), так
что `python3 tests/run.py --gradle` в контейнере идёт так же, как в CI.

Зачем. В четвёртом раунде Carbon работал в agy прямо на macOS: песочница терминала agy закрывает UNIX-сокеты, системный
Python 3.9 без `tomllib`, Gradle нет, а `/tmp` и `/var` — симлинки. Набор сам требует запускать agy в задаче без
`--sandbox` в отдельной VM или контейнере: в `--sandbox` нет сети и сокета Docker для Gradle (`gauntlet/REFERENCE.md`,
таблица адаптера agy). Здесь изоляция — сам контейнер.

## Первый запуск

Из каталога `docs/drafts/review-container` рабочей копии ветки `claude/focused-bohr-ufeymy`:

```bash
./review-container.sh build
```

```bash
./review-container.sh start
```

```bash
./review-container.sh shell
```

В оболочке контейнера один раз войдите в agy: `agy`, вход по ссылке (откройте её на Mac), затем `/exit`. Проверка
инструментов там же: `java -version`, `gradle --version`, `python3 --version`, `gh auth status`.

`gh` в контейнере берёт токен с Mac (`gh auth token`), если gh на Mac вошёл. Иначе один раз:

```bash
./review-container.sh gh-login
```

## Ревью

```bash
REVIEW_DIR=/tmp/review-531-carbon ./review-container.sh agy
```

Каталог раунда берётся из промпта ревью. Скрипт работает на Mac, внутри контейнера его нет. Откроется agy с Gemini 4
Carbon High в этом каталоге: третья строка баннера — «Gemini 4 Carbon (High)». Простой `agy` в оболочке контейнера
открывается на модели по умолчанию; в agy 1.6.0 это Gemini 4 Neon (High). Вставьте промпт раунда; рабочую копию ревьюер клонирует сам внутри
контейнера (`gh repo clone dmitriydubov/gauntlet-developer …`). Самоанализ — в ту же сессию:

```bash
REVIEW_DIR=/tmp/review-531-carbon ./review-container.sh agy -c
```

Флаг `-c` продолжает последний разговор. Если после ревью в том же контейнере открывались другие сеансы agy,
запусти `agy` без `-c` и выбери разговор ревью командой `/resume`: иначе вопросы уйдут в чужой сеанс.

Протокол сеанса — журнал вызовов инструментов, `transcript_full.jsonl`. По нему координатор сверяет покрытие и
независимость ревью. Команда находит самый свежий протокол в контейнере и копирует его на Mac:

```bash
mkdir -p ~/Downloads/review && p=$(docker exec gauntlet-review sh -c 'find / -name transcript_full.jsonl -not -path "/proc/*" 2>/dev/null | xargs ls -t 2>/dev/null | head -1') && echo "$p" && docker cp "gauntlet-review:$p" ~/Downloads/review/
```

Самый свежий — тот сеанс, который работал последним: выгружай протокол сразу после самоанализа. В протоколе весь
сеанс целиком, в репозиторий он не кладётся. Разбор:

```bash
python3 docs/drafts/review-container/transcript_report.py ~/Downloads/review/transcript_full.jsonl
```

Скрипт печатает время, расход токенов, записи в файлы, обращения к GitHub до и после публикации, фоновые команды и
покрытие чтения по файлам. Каталог ревьюера задаёт `--root`, по умолчанию `/tmp/review-540-carbon/`.

Образец `--grep` ищется в трёх местах: в строках команд, в файлах, которые ревьюер записал, и в выводе команд. Пробу
ревьюер обычно пишет скриптом: в строке команды тогда стоит только имя файла, сами команды — в его тексте, итог — в
выводе. Совпадение в журнале покрытия или в тексте ревью запуском не считается: смотри, в каком файле оно найдено.
Образец, который начинается с дефиса, передаётся через знак равенства:

```bash
python3 docs/drafts/review-container/transcript_report.py ~/Downloads/review/transcript_full.jsonl \
  --root /tmp/review-540-carbon-r2/ --grep 'report_check\.py[^\n]*--reviewer' --grep=--no-daemon
```

Файлы ревью на Mac:

```bash
./review-container.sh cp /tmp/review-531-carbon/coverage.md .
```

После раунда контейнер удаляется, тома со входами остаются (`reset` удаляет и их):

```bash
./review-container.sh stop
```

После правки `Dockerfile` образ пересобирается, и каждый контейнер запускается заново: `build`, затем `stop` и `start`
(для Grok — с `REVIEW_CONTAINER=gauntlet-review-grok`). Входы agy, Grok и gh остаются в томах.

## Второй ревьюер: Grok Build

Тот же образ, свой контейнер и свои тома: ревьюеры не видят файлов и входов друг друга. Сборка образа — та же
(`./review-container.sh build`, слой Grok включён по умолчанию; `INSTALL_GROK=0` — без него).

```bash
export REVIEW_CONTAINER=gauntlet-review-grok
```

```bash
./review-container.sh start && ./review-container.sh grok-login && ./review-container.sh gh-login
```

```bash
REVIEW_DIR=/tmp/review-531-grok ./review-container.sh grok
```

Grok запускается с `--sandbox disabled --permission-mode bypassPermissions --no-memory`: без вопросов на команды, без
своей песочницы (изоляция — контейнер) и без памяти между сессиями; `git push`, `gh pr merge` и `gh pr review`
запрещены. Модель и усилие — `GROK_MODEL` (по умолчанию `grok-4.7`) и `GROK_EFFORT` (по умолчанию `xhigh`); список
моделей после входа — `grok models` в оболочке контейнера. Флаги сверены по `grok --help` версии 1.0.112.

## Что внутри

- Сокет Docker хоста не пробрасывается. Тестам набора демон Docker не нужен (Docker в них — заглушки), а сокет внутри
  контейнера даёт права root на Mac.
- agy хранит вход в Secret Service. `entrypoint.sh` поднимает сессионный D-Bus и gnome-keyring с хранилищем в открытом
  формате, как `agy-unlock-keyring` прежней VM; файл лежит в томе с правами `0600`.
- Настройки agy (`~/.gemini/antigravity-cli/settings.json`) `entrypoint.sh` сливает при каждом входе, как генератор
  прежней VM: `toolPermission: always-proceed`, `enableTerminalSandbox: false`, `agentMode: accept-edits` — agy не
  спрашивает разрешения на команды, изоляция — сам контейнер; запрещены `git push`, `gh pr merge` и `gh pr review`.
  Песочница терминала agy в Docker не поднимается: ей нужны непривилегированные пространства имён.
- Gradle скачивается с проверкой sha256 из gradle.org/release-checksums.
- Тома: `gauntlet-review-gemini` (agy), `gauntlet-review-keyrings`, `gauntlet-review-gradle` (кэш),
  `gauntlet-review-gh`. Рабочие копии и `/tmp` живут в контейнере и исчезают с ним.
- Аргументы сборки: `BASE_IMAGE` (по умолчанию `ubuntu:24.04`), `GRADLE_URL`, `INSTALL_AGY=0` — образ без agy.
- Тот же образ годится для сравнения ревьюеров (план, 2.6): Claude Code и Grok build добавляются слоем установки
  своего CLI.

## Проверено

Облачная среда координатора, linux/amd64, 2026-12-15, голова PR `6ed2346`:
- образ собирается: пакеты Ubuntu (gh 2.45.0 из universe, JDK 21 и 25, gnome-keyring), Java 21 по умолчанию,
  Gradle 8.14.3 с проверкой sha256, Python 3.12.3;
- `entrypoint.sh`: `secret-tool store` и `lookup` через Secret Service работают, файл хранилища — `0600`;
- `python3 tests/run.py` внутри контейнера: 1503 теста. Восемь падений первого прогона — от подготовки, не от образа:
  копия без истории git (тесты обновления читают выпущенные бандлы из неё) и `ORG_GRADLE_PROJECT_publicRepositories`
  в окружении образа (убран). На полном клоне все 16 тестов этих классов проходят. Тесты, которые в облаке Claude
  Code падают из-за обёртки `rm`, здесь проходят.

Grok: `grok 1.0.112` ставится через npm и запускается в образе (Node 22 облачной среды), флаги скрипта CLI принимает;
слой NodeSource здесь не проверен — прокси облачной среды не пускает к `deb.nodesource.com`. Вход — `grok login
--device-auth`, кодом устройства.

На Mac 2026-12-15 (arm64): образ собрался, agy 1.5.31 поставился и вошёл, gh вошёл, Carbon работает без вопросов.
Слой Grok собрался там же: Node.js 22.24.0 из NodeSource, grok 1.0.112; вход кодом устройства прошёл, `grok models`
показывает `grok-4.7` моделью по умолчанию.

Облачная среда координатора, linux/amd64, 2026-12-17: слой пакетов с `openjdk-17-jdk-headless` собирается
(17.0.21.1 рядом с 21.0.13.1 и 25.0.5.1), Java по умолчанию — 21. Загрузка Gradle при сборке образа здесь упирается
в TLS прокси облачной среды; на Mac образ пересобирает владелец.

На Mac 2026-12-18 (arm64): образ пересобран с JDK 17 (17.0.21.1, Java по умолчанию — 21), Gradle 8.14.3 по sha256,
agy обновился до 1.6.0, grok 1.0.112; `gh auth status` в контейнере — вход есть. С `--model gemini-4-carbon` баннер
agy 1.6.0 показывает Gemini 4 Carbon (High).

Не проверено: установка agy (прокси облачной среды не пускает к серверу выпусков agy) и вход в него, сборка на arm64,
`--gradle` внутри контейнера (в облачной среде Maven Central — только через её прокси). Это покажет первый запуск
на Mac. Рабочую копию клонируйте целиком (`gh repo clone` так и делает): тестам обновления нужна история git.

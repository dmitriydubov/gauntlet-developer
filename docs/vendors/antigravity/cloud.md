# Настройка облачного контура Google Antigravity (`Remote Agents`)

Руководство описывает настройку проектов Google Antigravity Cloud (`antigravity.google.com/remote`), переменные среды, разрешения сети, скрипт виртуальной машины (ВМ) и операционные правила облачных сессий.

## 1. Параметры облачной ВМ Antigravity

Облачная сессия запускается в изолированной ВМ на `Ubuntu 24.04` с `4` виртуальными ядрами процессора и `15 ГиБ` оперативной памяти. Параметры среды:

- **Пользователь и права `sudo`:** скрипт настройки (`Setup script`, `/home/antigravity/env-setup.sh`) выполняется от пользователя `antigravity`, а не от `root`. Разрешена только команда `sudo -n apt-get`; у утилиты `update-java-alternatives` прав `sudo` нет. После установки пакета `openjdk-25-jdk-headless` системная ссылка `/usr/bin/java` указывает на Java 25, поэтому Java 21 закрепляют переменные `JAVA_HOME` и `GAUNTLET_GATE_JAVA_HOME`.
- **Docker:** демон `dockerd` версии `29.10` с драйвером `overlayfs` и `systemd` cgroup v2 уже запущен платформой до старта скрипта. Скрипт-прослойка `docker_pause_shim.py` не требуется, останавливать `dockerd` в конце скрипта не нужно.
- **Python и `pyenv`:** в переменной `PATH` активен пользовательский интерпретатор `python3` из `pyenv`. Системный пакет `python3-markdown` из `apt` в него не попадает, поэтому пакет `markdown` ставится в активный `python3` через `pip`.
- **Жизненный цикл ВМ и хуки:** каждая новая беседа стартует в чистой ВМ и выполняет `Setup script` заново. Локальные хуки `.agents/hooks.json` в `Remote Agents` не вызываются, поэтому `ORG_GRADLE_PROJECT_publicRepositories=true` задаётся в переменных среды проекта.

## 2. Архитектура облачных проектов

В Antigravity Cloud заводят два типа проектов: один общий админ-проект и по одному единому проекту на каждый рабочий сервис.

| Параметр | Админ-проект (`Настройка Gauntlet`) | Проект рабочего сервиса |
|---|---|---|
| Назначение | Разработка дистрибутива, аналитика, раскатка `kit_update.py`, правка `gauntlet.properties` | Работа всех ролей сервиса: `coordinator`, `executor`, `tester` |
| Репозитории GitHub | Репозитории экосистемы: `gauntlet-developer`, `rvl-exp7-lab`, `gauntlet-bench`, `blind-eval` и сервисы | Ровно **один** репозиторий целевого сервиса |
| Стартовый каталог | `/home/antigravity` | `/home/antigravity/<owner>/<repo>` (подхватывается корневой `GEMINI.md`) |
| Пресет разрешений | `Always proceed (Turbo)` | `Always proceed (Turbo)` |
| Переменная `GAUNTLET_GUARD` | `off` (разрешена правка файлов набора) | Не задаётся (на PR действует `gauntlet kit unchanged`) |
| Модели чатов | `Gemini 4 Carbon` (`High`) | Координатор — `Gemini 4 Carbon` (`High`); исполнитель и тестировщик — `Gemini 4 Neon` (`Extra`) |

### Пошаговое создание проектов

1. Откройте `antigravity.google.com/remote` и подключите плагин GitHub для нужных репозиториев.
2. Создайте админ-проект `Настройка Gauntlet` (`gauntlet-admin`), подключите репозитории экосистемы, задайте пресет `Always proceed (Turbo)`, добавьте переменные с `GAUNTLET_GUARD=off` и вставьте скрипт [`setup-cloud-vm.sh`](setup-cloud-vm.sh).
3. Создайте отдельный проект с **одним** подключённым репозиторием для каждого сервиса: `dmitriydubov/rvl-online`, `dmitriydubov/medius`, `dmitriydubov/medsi-integration`, `dmitriydubov/quorum-code` или `dmitriydubov/rvl-history-run`.
4. Оставьте переменную `GAUNTLET_GUARD` незаданной, включите пресет `Always proceed (Turbo)`, добавьте переменные среды сервиса и вставьте скрипт [`setup-cloud-vm.sh`](setup-cloud-vm.sh).
5. Внутри проекта рабочего сервиса открывайте отдельные беседы (каждая получает свою изолированную ВМ): для координатора выбирайте `Gemini 4 Carbon` (`High`), для исполнителя и тестировщика — `Gemini 4 Neon` (`Extra` / `XHigh`).

## 3. Переменные среды, секреты, скрипт ВМ и домены сети

### 3.1. Переменные среды для сервисов на Java 21

Вставьте блок в раздел `.env` (Environment variables) проекта рабочего сервиса на Java 21:

```dotenv
JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
GAUNTLET_GATE_JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
ORG_GRADLE_PROJECT_publicRepositories=true
GAUNTLET_GRADLE_ARGS=--no-configuration-cache
TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/
```

### 3.2. Вариант для Java 25 (`quorum-code`) и админ-проекта

Вставьте блок в раздел `.env` проекта `quorum-code`, где проект и гейты работают на Java 25:

```dotenv
JAVA_HOME=/usr/lib/jvm/java-25-openjdk-amd64
GAUNTLET_GATE_JAVA_HOME=/usr/lib/jvm/java-25-openjdk-amd64
ORG_GRADLE_PROJECT_publicRepositories=true
GAUNTLET_GRADLE_ARGS=--no-configuration-cache
TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/
```

Для админ-проекта `Настройка Gauntlet` (`gauntlet-admin`) используйте пять переменных Java 21 и добавьте строку отключения охраны:

```dotenv
GAUNTLET_GUARD=off
```

Токены GitHub и секреты внешних API не хранятся в репозитории и не попадают в логи. GitHub подключается встроенным плагином проекта, а дополнительные ключи задаются в разделе секретов среды.

### 3.3. Скрипт настройки облачной ВМ (`Setup script`)

Содержимое файла [`setup-cloud-vm.sh`](setup-cloud-vm.sh) скопируйте целиком в поле `Setup script` каждого проекта Antigravity. Скрипт выполняется за 3–4 минуты и завершается кодом `0`:

- ставит `poppler-utils`, `openjdk-25-jdk-headless` и `python3-markdown` через `sudo -n apt-get`;
- ставит пакет `markdown` в активный пользовательский `python3` (`pyenv`) командой `python3 -m pip install -q --disable-pip-version-check markdown || true`, чтобы `python3 project_files/md2docx.py` работал без `ModuleNotFoundError`;
- прогревает образы `mirror.gcr.io` для Testcontainers и `docker compose` с общим дедлайном `200 с`, не останавливая системный `dockerd`;
- записывает `~/.gradle/init.d/central-mirror.init.gradle` с зеркалом `https://maven-central.storage-download.googleapis.com/maven2/`.

### 3.4. Разрешённые домены (`Network Permissions → Read URLs (Allow)`)

Добавьте общий список доменов документации и зеркал в глобальные настройки `Network Permissions → Read URLs` (`Allow`):

- `antigravity.google`
- `docs.oracle.com`, `openjdk.org`, `adoptium.net`
- `docs.gradle.org`, `plugins.gradle.org`
- `docs.spring.io`, `spring.io`
- `jakarta.ee`, `javadoc.io`, `central.sonatype.com`, `repo.maven.apache.org`, `maven-central.storage-download.googleapis.com`
- `www.postgresql.org`, `jdbc.postgresql.org`, `docs.liquibase.com`
- `www.rabbitmq.com`, `rabbitmq.github.io`
- `docs.junit.org`, `junit.org`, `assertj.github.io`, `site.mockito.org`, `java.testcontainers.org`, `cucumber.io`, `pitest.org`, `www.archunit.org`
- `checkstyle.org`, `docs.pmd-code.org`, `www.jacoco.org`
- `jspecify.dev`, `projectlombok.org`, `mapstruct.org`, `resilience4j.readme.io`, `shedlock.anatoliy-balakirev.dev`
- `tomcat.apache.org`, `www.slf4j.org`, `logback.qos.ch`, `docs.micrometer.io`
- `raw.githubusercontent.com`, `github.com`, `api.osv.dev`
- для `quorum-code`: `react.dev`, `vite.dev`, `www.typescriptlang.org`, `vitest.dev`, `testing-library.com`, `stryker-mutator.io`, `*.playwright.dev`, `developer.mozilla.org`, `developer.hashicorp.com`, `kubernetes.io`

## 4. Операционные правила облачных сессий (Jetski)

### 4.1. Клон `single-branch` и явный `refspec`

Облачная ВМ клонирует репозиторий в режиме `single-branch`, поэтому `git fetch origin` по умолчанию не подтягивает чужие ветки. Для получения ветки координатора, исполнителя, тестировщика или базовой ветки задавайте явный `refspec`:

Выполните команду, подставив имя нужной ветки:

```bash
git fetch origin <ветка>:refs/remotes/origin/<ветка>
```

### 4.2. Лимит `~594 с` у `run_command` и гибернация ВМ

Обычный вызов `run_command` с `IsDaemon: false` ограничен примерно `594 с`, а завершение хода агента отправляет облачную ВМ в гибернацию и замораживает запущенные процессы:

- быстрые гейты (`:test`, `gauntletQuick`, `riskProbes`) укладываются в один обычный вызов `run_command` (`IsDaemon: false`, меньше `10 мин`);
- если нужен прогон дольше `10 мин` — локальный полный `gauntlet` / `gauntletFast` при `not-started` CI или прогон `tester` на входе `release`, — запустите его отдельным вызовом с `IsDaemon: true`. Сначала очистите старые файлы состояния и отделите `rm -f` от фоновой подоболочки `( … ) &` точкой с запятой `;`, а не `&&` (при `&& … &` bash уводит в фон всю связку вместе с `rm -f` и `$!` указывает на обёртку), и не добавляйте в конце блокирующий `wait`:

Запустите длинный прогон в режиме `IsDaemon: true` с сохранением лога и `PID`:

```bash
rm -f /tmp/gauntlet-gate.log /tmp/gauntlet-gate.rc /tmp/gauntlet-gate.pid; ( set -o pipefail; ./gradlew gauntlet --console=plain > /tmp/gauntlet-gate.log 2>&1; echo $? > /tmp/gauntlet-gate.rc ) & echo $! > /tmp/gauntlet-gate.pid
```

- после старта демон-команды агент **не завершает ход**, а удерживает ВМ от гибернации серией переднеплановых наблюдателей (`IsDaemon: false`) окнами по `≤ 300 с` (до `480 с`) до завершения процесса:

Запускайте переднеплановый наблюдатель окнами по `≤ 300 с`, пока процесс жив:

```bash
pid=$(cat /tmp/gauntlet-gate.pid)
end=$((SECONDS + 300))
while kill -0 "$pid" 2>/dev/null && [ "$SECONDS" -lt "$end" ]; do
  sleep 15
done
kill -0 "$pid" 2>/dev/null && echo "STILL_RUNNING" || echo "FINISHED rc=$(cat /tmp/gauntlet-gate.rc 2>/dev/null || echo '?')"
```

### 4.3. Отсутствие `checks:read` у облачного токена GitHub

Встроенный токен интеграции GitHub в облачной ВМ не имеет права `checks:read`. Из-за этого команда `gh pr checks` по-прежнему возвращает ошибку `HTTP 403 Resource not accessible by integration`.

С ревизии `5.4.1` скрипт `python3 gauntlet/tools/ci_status.py --pr <n>` при `HTTP 403 Resource not accessible by integration` на `commits/{sha}/check-runs` автоматически переключается на резервный маршрут через `actions/runs` и `actions/runs/{id}/jobs?filter=all` (включая распознавание `not-started` без выделенного раннера и шагов) со страховкой `mergeable_state` (`passed` только при `clean`/`has_hooks`, иначе `pending` для защиты от скрытых внешних проверок).

Порядок фиксации гейтов в облаке:

1. Выполните требуемые гейты локально в ВМ перед открытием PR.
2. После открытия PR проверьте статус через `python3 gauntlet/tools/ci_status.py --pr <n>`; если он вернул `pending` из-за `mergeable_state` при `HTTP 403` на `checks:read`, приложите фактический вывод локальных прогонов и заметку о `HTTP 403` в раздел «Гейты» описания PR.
3. Проверку внешних не-Actions проверок на GitHub при необходимости выполняет человек или локальная машина с полным токеном.

### 4.4. Защита от автосжатия контекста

В веб-интерфейсе `antigravity.google.com/remote` нет ручной кнопки `/compact`: автосжатие запускается платформой само и заменяет историю пересказом. Чтобы не терять точные ревизии и решения:

- **Перед переходом к следующему шагу** координатор сохраняет состояние на диск в `<registry.dir>/journal.md` и файлы задачи. Туда попадают текущий шаг, ветки и SHA из `git`, счётчик раундов ревью, решения человека и открытые находки.
- Исполнитель и тестировщик сохраняют чекпоинт на диск ВМ в `/tmp/gauntlet-step-state.md` вне рабочего дерева `git` и ведут в нём обязательный блок **`Открытые пробы (правило 12)`**: любой непроверенный API записывается в этот список сразу, переживает автосжатие контекста и обязан быть закрыт живой пробой до коммита (перед коммитом блок пуст).
- При появлении системного заголовка `# Resuming from a compaction` агент первым действием перечитывает файл состояния и сверяет `git status` и `git log`. Затем он перечитывает файл роли и `gauntlet/RULES.md`, не доверяя SHA и номерам строк из сжатого пересказа.

### 4.5. Декомпозиция пакетов и пред-PR барьер в облаке и Swarm

- **Декомпозиция объёма:** на один пакет и одного воркера-исполнителя закладывайте не более `≤ 1 500–2 000` строк нового кода и `≤ 2–3` связных подсистем. Более крупную задачу координатор делит на серию последовательных подкарточек, чтобы не размывать внимание модели и не провоцировать раннее автосжатие.
- **3-пунктная самопроверка диффа до `gh pr create`:** перед передачей на ревью и открытием PR исполнитель прогоняет по своему диффу: (1) скан на fail-open ветки и немые `catch`, (2) наличие парного негативного теста для каждого нового исключения, флага и селектора, (3) impact-`rg` по `tests/` при любом изменении счётчиков, лимитов или формулировок шаблонов.
- **Обязательное пред-PR ревью в Swarm:** до `git push` и `gh pr create` локальный коммит исполнителя проверяет свежий read-only воркер `reviewer-<pkg>` в Swarm, а его отчёт принимается механической сверкой `python3 gauntlet/tools/report_check.py --reviewer --checklist`. Только после `VERDICT: APPROVED` ветка пушится и открывается PR.

## 5. Шаблоны стартовых сообщений для облачных чатов

Открывайте каждую роль в новой беседе проекта сервиса с пресетом `Always proceed (Turbo)`.

Шаблон первого сообщения для **координатора** (модель `Gemini 4 Carbon`, уровень `High`):

```text
Ты — координатор: работай по `gauntlet/roles/coordinator.md` и `GEMINI.md`.
Вход: ТЗ задачи или путь документа в репозитории.
Состояние серии и карточки веди в `<registry.dir>/journal.md` и `<registry.dir>/tasks/` в ветке координатора.
```

Шаблон первого сообщения для **исполнителя** (модель `Gemini 4 Neon`, уровень `Extra`):

```text
Ты — исполнитель: работай по `gauntlet/roles/executor.md` и `GEMINI.md`.
Ветка координатора: `<ветка_координатора>` (ревизия `<sha>`).
Карточка задачи: `<registry.dir>/tasks/<задача>.md` (прочитай через `git fetch origin <ветка_координатора>:refs/remotes/origin/<ветка_координатора>` и `git show origin/<ветка_координатора>:<путь>`).
Работай в новой ветке `<ветка_задачи>` от `origin/main`.
```

Шаблон первого сообщения для **тестировщика (`test`, задачи высокого риска)** (модель `Gemini 4 Neon`, уровень `Extra`):

```text
Ты — тестировщик: работай по `gauntlet/roles/tester.md`, вход `test <registry.dir>/tasks/<задача>.md`.
Ветка координатора: `<ветка_координатора>` (ревизия `<sha>`).
Карточку прочитай через `git fetch origin <ветка_координатора>:refs/remotes/origin/<ветка_координатора>` и `git show origin/<ветка_координатора>:<путь>`.
Работай в новой ветке `<ветка_тестировщика>` от `origin/main`; ветку исполнителя не читай.
```

Шаблон первого сообщения для **тестировщика (`release`, перед тегом выпуска)** (модель `Gemini 4 Neon`, уровень `Extra`):

```text
Ты — тестировщик: работай по `gauntlet/roles/tester.md`, вход `release <база>..<голова>`, предел времени прогона `<N>` минут.
Работай в новой ветке `release-check-<голова>` от `<голова>`.
```

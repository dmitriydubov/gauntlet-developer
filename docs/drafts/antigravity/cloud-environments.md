# Шаблоны облачных сред Antigravity (`Remote Agents`)

Дата фиксации: 2026-12-22. Проверено на живой облачной VM Antigravity (Ubuntu 24.04, пользователь `antigravity`,
Docker 29.10, `Cgroup Driver: systemd` v2).

## 1. Особенности облачной VM Antigravity (отличия от облака Claude Code)

1. **Пользователь и права `sudo`:** Setup script (`/home/antigravity/env-setup.sh`) выполняется от пользователя
   `antigravity`, а не от `root`. Разрешён только `sudo -n apt-get`; команда `update-java-alternatives` прав `sudo` не
   имеет. После установки `openjdk-25-jdk-headless` пакет переключает `/usr/bin/java` на Java 25, поэтому Java 21 для
   Gradle и гейтов закрепляется переменными `JAVA_HOME` и `GAUNTLET_GATE_JAVA_HOME`.
2. **Docker:** демон `dockerd` уже запущен платформой до старта скрипта с `overlayfs` и `systemd` cgroup v2
   (`docker_pause_shim.py` не требуется). Останавливать демон в конце Setup script не нужно.
3. **Жизненный цикл VM и хуки:** каждая новая беседа стартует в чистой VM и выполняет Setup script заново (снимок между
   разными беседами не кэшируется). Локальные хуки `.agents/hooks.json` в `Remote Agents` не вызываются — поэтому
   переменную `ORG_GRADLE_PROJECT_publicRepositories=true` (которую локально выставляет `SessionStart`) нужно задавать
   прямо в переменных среды проекта, чтобы прямые вызовы `./gradlew test` и `./gradlew dependencies` не шли во
   внутренний Nexus.
4. **Рабочий каталог при старте:** если к проекту подключён **один** репозиторий GitHub, сессия стартует прямо в
   `/home/antigravity/<owner>/<repo>` и автоматически загружает его корневой `GEMINI.md`. Если репозиториев несколько
   (как в админской среде), старт идёт в `/home/antigravity`.

---

## 2. Сравнение двух видов облачных проектов

| Параметр | `Координатор gauntlet-developer` (`gauntlet-admin`) | `<Сервис>` (единый проект рабочего сервиса) |
|---|---|---|
| **Кто работает** | Координатор самого набора Gauntlet: разработка дистрибутива, аналитика, раскатка `kit_update.py`, правка `gauntlet.properties` | Все роли конкретного сервиса: Координатор сервиса (`coordinator.md`), Исполнитель (`executor.md`) и Тестировщик (`tester.md`) — каждая беседа внутри проекта получает отдельную изолированную VM |
| **Resources (GitHub)** | Все репозитории экосистемы (`gauntlet-developer`, `rvl-exp7-lab`, `gauntlet-bench`, `blind-eval`, `quorum-code`, `rvl-online`, `medius`, `medsi-integration`) | **Один** целевой репозиторий сервиса (`dmitriydubov/rvl-online`, `dmitriydubov/medius`, `dmitriydubov/medsi-integration` или `dmitriydubov/rvl-history-run`) |
| **Permission preset** | `Always proceed (Turbo)` | `Always proceed (Turbo)` |
| **`GAUNTLET_GUARD`** | `off` (разрешена работа с файлами набора) | **НЕ задаётся** (ни координатор сервиса, ни исполнитель, ни тестировщик файлы `gauntlet/` не правят; на PR действует `gauntlet kit unchanged`) |
| **Модели чатов** | `Gemini 4 Carbon` (`High`) | Координатор — `Gemini 4 Carbon` (`High`); Исполнитель и Тестировщик — `Gemini 4 Neon` (`Extra` / `XHigh`) |

---

## 3. Готовый шаблон облачного проекта рабочего сервиса

### 3.1. Environment variables (вставить в `.env` проекта исполнителя)

```dotenv
JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
GAUNTLET_GATE_JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
ORG_GRADLE_PROJECT_publicRepositories=true
GAUNTLET_GRADLE_ARGS=--no-configuration-cache
TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/
```

> Для проекта **`quorum-code`** (Java 25): заменить `JAVA_HOME` и `GAUNTLET_GATE_JAVA_HOME` на
> `/usr/lib/jvm/java-25-openjdk-amd64`.
>
> Для админской среды **`Настройка Gauntlet`**: использовать те же 5 переменных **плюс** строку `GAUNTLET_GUARD=off`.

### 3.2. Setup script (единый для `gauntlet-admin` и сред исполнителей)

```bash
#!/bin/bash
# Облачное окружение Antigravity (gauntlet-admin и среды исполнителей проектов).
# Выполняется от пользователя antigravity (разрешён sudo -n apt-get; Docker уже запущен платформой).
# Должен завершиться с кодом 0 и уложиться в ~3-4 минуты.
set -u
export DEBIAN_FRONTEND=noninteractive

# 1. poppler-utils (pdftoppm) и JDK 25 (для toolchain quorum-code; дефолтную Java 21 для остальных
#    проектов держат JAVA_HOME и GAUNTLET_GATE_JAVA_HOME из переменных среды проекта).
( sudo -n apt-get update -qq || true
  sudo -n apt-get install -y -qq poppler-utils
  sudo -n apt-get install -y -qq openjdk-25-jdk-headless
) > /tmp/setup-apt.log 2>&1 &
apt_pid=$!

# 2. Предзагрузка образов Testcontainers и docker compose с mirror.gcr.io (обход лимита 429 Docker Hub).
(
  if docker info > /dev/null 2>&1; then
    deadline=$((SECONDS + 200))
    pull() { local left=$((deadline - SECONDS)); [ "$left" -gt 0 ] && timeout "$left" docker pull -q "$1"; }

    # Образы под префиксом TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/ (rvl-online, medsi-integration)
    for image in postgres:16.10-alpine rabbitmq:4.1-alpine testcontainers/ryuk:0.14.0; do
      pull "mirror.gcr.io/${image}" || true
    done

    # Образы docker compose под исходными именами без префикса
    for image in postgres:16.10-alpine eclipse-temurin:21-jre; do
      pull "mirror.gcr.io/library/${image}" && docker tag "mirror.gcr.io/library/${image}" "${image}" || true
    done

    # Образы medius (явный docker.io/ в build.gradle модулей перекрывает префикс Testcontainers)
    for image in library/postgres:17.2 library/rabbitmq:3.13-management testcontainers/ryuk:0.14.0; do
      pull "mirror.gcr.io/${image}" && docker tag "mirror.gcr.io/${image}" "${image#library/}" || true
    done
  fi
) > /tmp/setup-docker.log 2>&1 &
docker_pid=$!

# 3. Зеркало Google для Maven Central (защита от 429/404 repo.maven.apache.org в облаке).
gradle_home="${GRADLE_USER_HOME:-${HOME:-/home/antigravity}/.gradle}"
mkdir -p "$gradle_home/init.d"
cat > "$gradle_home/init.d/central-mirror.init.gradle" <<'EOF'
def centralMirror = uri('https://maven-central.storage-download.googleapis.com/maven2/')
def mirrorName = 'MavenCentralMirrorBeforePluginPortal'
def useMirror = { RepositoryHandler repositories ->
    repositories.withType(MavenArtifactRepository).configureEach { repository ->
        if (repository.url?.host == 'repo.maven.apache.org') {
            repository.url = centralMirror
        }
    }
}
def mirrorBeforePortal = { RepositoryHandler repositories ->
    def hasPortal = repositories.withType(MavenArtifactRepository).any { it.url?.host == 'plugins.gradle.org' }
    if (hasPortal && repositories.findByName(mirrorName) == null) {
        def mirror = repositories.maven { name = mirrorName; url = centralMirror }
        repositories.remove(mirror)
        repositories.addFirst(mirror)
    }
}
beforeSettings { settings ->
    useMirror(settings.pluginManagement.repositories)
    useMirror(settings.dependencyResolutionManagement.repositories)
}
settingsEvaluated { settings ->
    mirrorBeforePortal(settings.pluginManagement.repositories)
}
allprojects { project ->
    useMirror(project.buildscript.repositories)
    useMirror(project.repositories)
    project.buildscript.configurations.named('classpath').configure { classpath ->
        classpath.incoming.beforeResolve { mirrorBeforePortal(project.buildscript.repositories) }
    }
}
EOF

wait "$apt_pid" "$docker_pid" || true
exit 0
```

### 3.3. Глобальные `Network Permissions → Read URLs` (`Allow`)

Список доменов документации из `gauntlet/SOURCES.md`, общий для всех проектов:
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

---

## 4. Шаблоны первых сообщений для ручного запуска облачных сессий

Координатор отдаёт человеку готовый блок, человек открывает новую беседу в облачном проекте сервиса (модель
`Gemini 4 Neon`, уровень `Extra`, пресет `Always proceed (Turbo)`):

- **Исполнитель:**
  ```text
  Ты — исполнитель: работай по `gauntlet/roles/executor.md` и `GEMINI.md`.
  Ветка координатора: `<ветка_координатора>` (ревизия `<sha>`).
  Карточка задачи: `<registry.dir>/tasks/<задача>.md` (прочитай через `git fetch origin <ветка_координатора>` и `git show FETCH_HEAD:<путь>`).
  Работай в новой ветке `<ветка_задачи>` от `origin/main`.
  ```
- **Тестировщик (`test`, задачи высокого риска):**
  ```text
  Ты — тестировщик: работай по `gauntlet/roles/tester.md`, вход `test <registry.dir>/tasks/<задача>.md`.
  Ветка координатора: `<ветка_координатора>` (ревизия `<sha>`).
  Работай в новой ветке `<ветка_тестировщика>` от `origin/main`; ветку исполнителя не читай.
  ```
- **Тестировщик (`release`, перед тегом выпуска):**
  ```text
  Ты — тестировщик: работай по `gauntlet/roles/tester.md`, вход `release <база>..<голова>`, предел времени прогона `<N>` минут.
  Работай в новой ветке `release-check-<голова>` от `<голова>`.
  ```

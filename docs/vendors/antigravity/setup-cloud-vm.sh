#!/bin/bash
# Эталонный Setup script облачной ВМ Antigravity (Ubuntu 24.04, 4 vCPU, 15 GiB RAM).
# Выполняется от пользователя antigravity (разрешён только sudo -n apt-get; Docker 29.10
# с systemd cgroup v2 уже запущен платформой). Завершается с кодом 0 за 3-4 минуты.
set -u
export DEBIAN_FRONTEND=noninteractive

# 1. Пакеты ОС: poppler-utils (pdftoppm), JDK 25 (для toolchain quorum-code; Java 21 для
#    остальных сервисов фиксируют JAVA_HOME и GAUNTLET_GATE_JAVA_HOME из переменных среды)
#    и системный python3-markdown.
( sudo -n apt-get update -qq || true
  sudo -n apt-get install -y -qq poppler-utils
  sudo -n apt-get install -y -qq openjdk-25-jdk-headless
  sudo -n apt-get install -y -qq python3-markdown || true
) > /tmp/setup-apt.log 2>&1 &
apt_pid=$!

# 2. Пакет markdown в активный пользовательский python3 (pyenv), чтобы python3 project_files/md2docx.py
#    работал из PATH без ModuleNotFoundError из-за разделения pyenv и системного apt.
( timeout 120 python3 -m pip install -q --disable-pip-version-check markdown || true
) > /tmp/setup-pip.log 2>&1 &
pip_pid=$!

# 3. Прогрев образов Testcontainers и docker compose с mirror.gcr.io с общим дедлайном 200 с.
#    Системный dockerd не останавливается.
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

# 4. Зеркало Google для Maven Central (защита от 429/404 repo.maven.apache.org в облаке).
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

wait "$apt_pid" "$pip_pid" "$docker_pid" || true
exit 0

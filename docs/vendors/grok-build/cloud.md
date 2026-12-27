# Облачная среда Grok Build (`Cloud Agents` и режим `Projects`)

Руководство описывает настройку облачных виртуальных машин **`Cloud Agents → Environments`** (`https://grok.com/dashboard/cloud-agents/environments`) для запуска резервной многоролевой связки Gauntlet через режим **`Проекты` (`Projects`)** десктопного приложения [`Grok Build.app` (`desktop.md`)](desktop.md).

## 1. Архитектура облачных ВМ и запрет `.cursor/environment.json`

1. **Все три роли режима `Projects` идут в облаке:** в `Grok Build.app 3.36+` при работе через **`Проекты` (`Projects`)** и ведущий чат `coordinator`, и порождаемые им воркеры `executor` и `tester` исполняются **не на локальном Mac**, а в отдельных изолированных облачных Linux-ВМ `Ubuntu 24.04` (`Linux cursor 6.12.120+`, пользователь `ubuntu`, каталог `/agent/repos/<repo>`, идентификаторы сессий `bc-*`).
2. **Дисковый снимок `Active build`:** платформа один раз собирает предпрогретый снимок диска по трём скриптам (`Base install` → `Install` → снимок; при пробуждении каждой новой ВМ исполняется `Start`). Снимок сохраняет `/var/lib/docker` и `$HOME/.gradle`, но останавливает все фоновые процессы (`dockerd`, `containerd`).
3. **Никакого `.cursor/environment.json` в git:** вся настройка среды задаётся **только в веб-дашборде** `Cloud Agents → Environments`. Коммитить `.cursor/environment.json` в репозиторий запрещено: каталог `.cursor/` входит в `HUMAN_OWNED`, а `python3 -I -B gauntlet/adapters/grok/grok_hooks.py verify` сверяет точный список из `12` корневых файлов шаблона `gauntlet/adapters/grok/project/`.

## 2. Три скрипта снимка облачной ВМ (`Ubuntu 24.04`)

### 2.1. `Base install script` (системные пакеты и Docker без `dpkg`-промпта)

Системный шаг платформы `install-agent-store-fuse` заранее создаёт `/etc/fuse.conf`, поэтому установка `fuse-overlayfs` без флагов `--force-confdef` / `--force-confold` зависает и падает на неинтерактивном вопросе `dpkg`. Используйте скрипт:

```bash
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive

sudo apt-get update -qq
sudo apt-get install -y -qq \
  -o Dpkg::Options::="--force-confdef" \
  -o Dpkg::Options::="--force-confold" \
  ca-certificates curl jq git unzip zip poppler-utils \
  python3-pip python3-markdown \
  openjdk-21-jdk-headless openjdk-25-jdk-headless \
  docker.io fuse-overlayfs iptables

sudo update-alternatives --set iptables /usr/sbin/iptables-legacy || true
sudo update-alternatives --set ip6tables /usr/sbin/ip6tables-legacy || true

sudo mkdir -p /etc/docker
printf '{\n  "storage-driver": "fuse-overlayfs"\n}\n' | sudo tee /etc/docker/daemon.json >/dev/null
python3 -m pip install --break-system-packages -q markdown || true
```

### 2.2. `Install script` (зеркало Maven Central, прогрев образов без `systemd` и остановка до снимка)

В пакете `docker.io 29.1+` на `Ubuntu 24.04` в контейнерном окружении отсутствует `/etc/init.d/docker` (`service docker start` завершается ошибкой `docker: unrecognized service`). Демоны `containerd` и `dockerd` поднимаются напрямую в фоне на время `docker pull` (без повторного флага `--storage-driver` в командной строке: в Moby `29.1+` одновременное задание `storage-driver` в `/etc/docker/daemon.json` и во флаге CLI останавливает старт демона ошибкой конфликта директив), после чего штатно гасятся перед снятием снимка:

```bash
set -euxo pipefail

mkdir -p "$HOME/.gradle/init.d"
cat > "$HOME/.gradle/init.d/central-mirror.init.gradle" <<'EOF'
allprojects {
    buildscript {
        repositories {
            maven { url = uri("https://maven-central.storage-download.googleapis.com/maven2/") }
        }
    }
    repositories {
        maven { url = uri("https://maven-central.storage-download.googleapis.com/maven2/") }
    }
}
EOF

sudo rm -f /var/run/docker.pid /var/run/docker.sock
sudo nohup containerd >/tmp/containerd-build.log 2>&1 </dev/null &
sleep 2
sudo nohup dockerd >/tmp/dockerd-build.log 2>&1 </dev/null &

for i in $(seq 1 30); do
  sudo docker info >/dev/null 2>&1 && break
  sleep 1
done
sudo docker info >/dev/null

sudo docker pull mirror.gcr.io/library/postgres:16.10-alpine
sudo docker pull mirror.gcr.io/library/rabbitmq:4.1-alpine

if [ -x ./gradlew ]; then
  ./gradlew --version --no-daemon
fi

sudo killall dockerd containerd 2>/dev/null || true
sleep 2
sudo rm -f /var/run/docker.pid /var/run/docker.sock
```

### 2.3. `Start script` (автоподъём Docker при старте каждой ВМ `bc-*`)

```bash
set -euo pipefail

if ! docker info >/dev/null 2>&1; then
  sudo rm -f /var/run/docker.pid /var/run/docker.sock
  if ! pgrep -x containerd >/dev/null 2>&1; then
    sudo nohup containerd >/tmp/containerd.log 2>&1 </dev/null &
    sleep 1
  fi
  sudo nohup dockerd >/tmp/dockerd.log 2>&1 </dev/null &
  for i in $(seq 1 30); do
    sudo docker info >/dev/null 2>&1 && break
    sleep 1
  done
  sudo chmod 666 /var/run/docker.sock
fi
```

## 3. Параметры веб-дашборда `Cloud Agents → Environments` и привязка репозитория

Создайте и **явно привяжите к целевому GitHub-репозиторию** среду в `Settings → Cloud Agents → Environments` (до создания карточки проекта в `Grok Build.app`; если репозиторий не привязан к среде со снимком `Active build`, платформа поднимает дефолтный образ `/workspace` без бинарника `docker` и без переменных `Secrets`):

- **`Environment target` в `Projects` (`Grok Build.app`):** выбирайте только облачную среду (**`Cloud`** без локального **`This Mac` / `Этот Mac`**), убедившись, что статус сборки снимка репозитория — **`Active build`** (`Succeed`).
- **`Platform`:** `Not set`.
- **`Secrets` (переменные окружения сервиса; в рабочих сервисах `GAUNTLET_GUARD` НЕ задаётся, в админ-среде добавляется `GAUNTLET_GUARD=off`; без хвостовых пробелов в значениях):**
  - `JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64` *(для сервисов на Java 25, таких как `quorum-code`, укажите `/usr/lib/jvm/java-25-openjdk-amd64`)*;
  - `GAUNTLET_GATE_JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64` *(или `java-25-openjdk-amd64`)*;
  - `ORG_GRADLE_PROJECT_publicRepositories=true`;
  - `GAUNTLET_GRADLE_ARGS=--no-configuration-cache`;
  - `TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/`.
- **`Clone`:** `Shallow clone: OFF` (полная история необходима для `stop_gate.py --diff-digest` и `git merge-base`), `Branches: All branches`.
- **`Virtualization`:** `Nested virtualization: OFF`.
- **`Build settings`:** `Update stale builds: ON`, `Staleness threshold: 0` (`0 always pulls` — каждый воркер стартует на актуальной голове репозитория, а не на коммите старого снимка).
- **Быстрая проверка при старте первой сессии:** если агент сообщает `docker: command not found` или пустой `ORG_GRADLE_PROJECT_publicRepositories`, не продолжайте карточку — проверьте привязку именно этого репозитория в `Cloud Agents → Environments`, дождитесь `Active build` и перезапустите сессию проекта.

## 4. Модели и жизненный цикл хуков в режиме `Projects`

1. **Модели в `Projects`:**
   - ведущий чат `coordinator` — **`Grok 4.7`**, `Extra High` (`xhigh`), контекст **`500k` (`Max Mode`)** (позволяет пройти шаги `1–10` задач уровня `hard` без автосжатия контекста);
   - модель воркеров (`Worker Model` для `executor` и `tester`) — **`Inherit` (`Наследовать`) + режим `Fast`** (`fast=true`): воркеры наследуют `Grok 4.7` от ведущего чата; `Composer 2.5` допустим только для мелких документационных правок низкого риска;
   - настройка чата `Новые сообщения` (`cursor.composer.queueMessageDefaultBehavior`) — **`В очередь` (`queue`)** вместо `Направить` (`steer`), чтобы сообщения человека не прерывали текущий ход и `stop`-хук.
2. **Фактическая работа `.cursor/hooks.json` в облачных ВМ `bc-*`:**
   - `sessionStart` в облачном рантайме не вызывается (`grok-session-status.txt` отсутствует) — агент штатно отрабатывает по откату `AGENTS.md §0.1` (`printenv GAUNTLET_GUARD` + чтение `gauntlet/RULES.md` и роли);
   - **все рабочие хуки (`beforeShellExecution`, `preToolUse`, `subagentStart`, `subagentStop`, `stop`) физически исполняются внутри каждой ВМ `bc-*`**: `guard` блокирует запись в `HUMAN_OWNED`, неизвестные MCP-инструменты и понижение модели сабагентов (`composer*`, `low`/`medium`); `stop` запускает `blackboxStyleGate` / `gauntletQuick` / `gauntletFast` (`loop_limit: 4`);
   - поскольку store дочернего сабагента не монтируется в родительскую ВМ, а UI-уведомление может обрезаться, хук `subagentStop` (`grok_hooks.py report`, `loop_limit: 3`) при приёмке атомарно сохраняет через `stop_gate.py` полный текст отчёта в **`.git/gauntlet-hook/accepted-<тип>-latest.md`** и штамп **`.git/gauntlet-hook/accepted-reviewer.json`** (`head`, `tree`, `verdict`, `diff_digest`), свежесть которого (`verdict: APPROVED` на текущем дереве и коммите) `stop_gate.py` проверяет на `stop`. Родительская сессия читает полный отчёт оттуда, никогда не конструируя `/tmp/reviewer-*.md` вручную.

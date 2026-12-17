# Контейнер ревьюера набора: инструменты CI набора (.github/workflows/kit-tests.yml) и CLI ревьюеров agy и Grok Build.
# Ubuntu 24.04 на любой архитектуре (на Mac с Apple Silicon — arm64), Python 3.12, JDK 21 по умолчанию, JDK 17 (Gradle
# 8.2.1 для №28 ревизии 5.3.1) и JDK 25, Gradle 8.14.3 на PATH. Сокет Docker хоста сюда не пробрасывается: тестам
# набора демон Docker не нужен.
ARG BASE_IMAGE=ubuntu:24.04
FROM ${BASE_IMAGE}

ARG GRADLE_VERSION=8.14.3
# gradle.org/release-checksums, binary-only ZIP 8.14.3; совпадает с хешем архива из релиза gradle/gradle-distributions
ARG GRADLE_SHA256=bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531
ARG GRADLE_URL=https://services.gradle.org/distributions/gradle-${GRADLE_VERSION}-bin.zip
ARG INSTALL_AGY=1
ARG INSTALL_GROK=1
ARG GROK_VERSION=1.0.112

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8

# gh — из архива Ubuntu (universe): для `gh api` и клона приватного репозитория его версии хватает
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl gnupg git unzip jq less ripgrep tmux procps file \
      openjdk-17-jdk-headless openjdk-21-jdk-headless openjdk-25-jdk-headless \
      python3 python3-venv \
      gh \
      dbus gnome-keyring libsecret-1-0 libsecret-tools \
 && rm -rf /var/lib/apt/lists/*

RUN update-java-alternatives --set "java-1.21.0-openjdk-$(dpkg --print-architecture)" 2>/dev/null || true \
 && java -version 2>&1 | head -1

RUN curl -fsSLo /tmp/gradle.zip "${GRADLE_URL}" \
 && echo "${GRADLE_SHA256}  /tmp/gradle.zip" | sha256sum -c - \
 && unzip -q /tmp/gradle.zip -d /opt \
 && ln -s "/opt/gradle-${GRADLE_VERSION}/bin/gradle" /usr/local/bin/gradle \
 && rm /tmp/gradle.zip

# Grok Build CLI: Node.js 22 из репозитория NodeSource и пакет npm, как в прежней VM agy-gauntlet
RUN if [ "${INSTALL_GROK}" = "1" ]; then \
      install -m 0755 -d /etc/apt/keyrings \
   && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
      | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
   && printf 'deb [arch=%s signed-by=/etc/apt/keyrings/nodesource.gpg] %s nodistro main\n' \
      "$(dpkg --print-architecture)" https://deb.nodesource.com/node_22.x > /etc/apt/sources.list.d/nodesource.list \
   && apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/* \
   && npm install -g --no-audit --no-fund "@xai-official/grok@${GROK_VERSION}" && grok --version; \
    fi

COPY entrypoint.sh /usr/local/bin/review-entrypoint
RUN chmod 0755 /usr/local/bin/review-entrypoint && useradd -m -s /bin/bash reviewer

USER reviewer
WORKDIR /home/reviewer
# ORG_GRADLE_PROJECT_publicRepositories здесь не задаётся: хук SessionStart набора пишет его сам, и тест test_modes
# это проверяет
ENV PATH=/home/reviewer/.local/bin:${PATH} \
    AGY_CLI_DISABLE_AUTO_UPDATE=true AGY_CLI_AUTO_COMPACT_OVERRIDE=80% PYTHONDONTWRITEBYTECODE=1

# каталоги томов создаются заранее: пустой именованный том получает их владельца из образа
RUN mkdir -p .gemini .local/share/keyrings .gradle .config/gh .grok && chmod 0700 .local/share/keyrings .grok

# agy (Antigravity CLI) — нативная сборка linux, установщиком, как в прежней VM agy-gauntlet
RUN if [ "${INSTALL_AGY}" = "1" ]; then curl -fsSL https://antigravity.google/cli/install.sh | bash && agy --version; fi

ENTRYPOINT ["review-entrypoint"]
CMD ["bash", "-l"]

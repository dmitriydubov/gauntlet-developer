#!/usr/bin/env bash
# Контейнер ревьюера на Docker этого Mac: сборка образа, запуск, вход, agy или Grok, выгрузка файлов, остановка.
# Работает в bash 3.2 macOS. Тома хранят вход agy, Grok и gh, хранилище ключей и кэш Gradle между запусками.
# Каждому ревьюеру — свой контейнер (REVIEW_CONTAINER) и свои тома с его именем: ревьюеры не видят файлов друг друга.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
IMAGE="${REVIEW_IMAGE:-gauntlet-review:1}"
NAME="${REVIEW_CONTAINER:-gauntlet-review}"
VOLUMES=(-v "${NAME}-gemini:/home/reviewer/.gemini"
         -v "${NAME}-keyrings:/home/reviewer/.local/share/keyrings"
         -v "${NAME}-gradle:/home/reviewer/.gradle"
         -v "${NAME}-gh:/home/reviewer/.config/gh"
         -v "${NAME}-grok:/home/reviewer/.grok")

usage() {
  cat <<'USAGE'
Использование: review-container.sh <команда>
  build                 собрать образ gauntlet-review:1
  start                 запустить контейнер в фоне (повторный вызов ничего не меняет)
  shell                 bash внутри контейнера
  agy [аргументы agy]   agy с Gemini 4 Carbon High в каталоге REVIEW_DIR (по умолчанию /tmp/review)
  grok [аргументы grok] Grok Build (GROK_MODEL, по умолчанию grok-4.7; GROK_EFFORT, по умолчанию xhigh) в REVIEW_DIR
  grok-login            вход в Grok внутри контейнера кодом устройства (ссылку открыть на Mac)
  gh-login              вход gh внутри контейнера, если на Mac нет gh
  cp <путь> [куда]      скопировать файл или каталог из контейнера на Mac
  stop                  удалить контейнер (тома с входами остаются)
  reset                 удалить контейнер и тома (вход agy, Grok и gh придётся повторить)
Контейнер по умолчанию — gauntlet-review; другой ревьюер — свой: REVIEW_CONTAINER=gauntlet-review-grok.
USAGE
}

# токен gh с Mac, если gh там есть и вошёл; в контейнере он нужен для клона и `gh api`
token_env() {
  if command -v gh >/dev/null 2>&1 && gh auth token >/dev/null 2>&1; then
    GH_TOKEN="$(gh auth token)"
    export GH_TOKEN
    echo "-e GH_TOKEN"
  fi
}

running() { [ -n "$(docker ps -q -f "name=^${NAME}$")" ]; }

case "${1:-}" in
  build)
    docker build -t "$IMAGE" "$here" ;;
  start)
    if ! running; then
      docker rm -f "$NAME" >/dev/null 2>&1 || true
      docker run -d --name "$NAME" --cap-add IPC_LOCK "${VOLUMES[@]}" "$IMAGE" sleep infinity >/dev/null
    fi
    echo "контейнер $NAME запущен" ;;
  shell)
    running || { echo "сначала: $0 start" >&2; exit 1; }
    # shellcheck disable=SC2046
    docker exec -it $(token_env) "$NAME" review-entrypoint bash -l ;;
  agy)
    shift
    running || { echo "сначала: $0 start" >&2; exit 1; }
    dir="${REVIEW_DIR:-/tmp/review}"
    docker exec "$NAME" mkdir -p "$dir"
    # shellcheck disable=SC2046
    docker exec -it $(token_env) -w "$dir" "$NAME" review-entrypoint \
      agy --model gemini-4-carbon --effort high "$@" ;;
  grok)
    shift
    running || { echo "сначала: $0 start" >&2; exit 1; }
    dir="${REVIEW_DIR:-/tmp/review}"
    docker exec "$NAME" mkdir -p "$dir"
    # без вопросов на команды и без песочницы Grok: изоляция — сам контейнер; без памяти между сессиями
    # shellcheck disable=SC2046
    docker exec -it $(token_env) -w "$dir" "$NAME" review-entrypoint \
      grok --sandbox disabled --permission-mode bypassPermissions --no-memory \
      --deny 'Bash(git push:*)' --deny 'Bash(gh pr merge:*)' --deny 'Bash(gh pr review:*)' \
      -m "${GROK_MODEL:-grok-4.7}" --effort "${GROK_EFFORT:-xhigh}" "$@" ;;
  grok-login)
    running || { echo "сначала: $0 start" >&2; exit 1; }
    docker exec -it "$NAME" review-entrypoint grok login --device-auth ;;
  gh-login)
    running || { echo "сначала: $0 start" >&2; exit 1; }
    docker exec -it "$NAME" review-entrypoint gh auth login --hostname github.com --git-protocol https ;;
  cp)
    [ $# -ge 2 ] || { usage; exit 1; }
    docker cp "$NAME:$2" "${3:-.}" ;;
  stop)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    echo "контейнер $NAME удалён, тома сохранены" ;;
  reset)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker volume rm "${NAME}-gemini" "${NAME}-keyrings" "${NAME}-gradle" "${NAME}-gh" "${NAME}-grok" \
      >/dev/null 2>&1 || true
    echo "контейнер и тома удалены" ;;
  *)
    usage
    exit 1 ;;
esac

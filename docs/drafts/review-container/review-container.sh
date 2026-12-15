#!/usr/bin/env bash
# Контейнер ревьюера на Docker этого Mac: сборка образа, запуск, вход, agy, выгрузка файлов, остановка.
# Работает в bash 3.2 macOS. Том хранит вход agy, хранилище ключей, кэш Gradle и вход gh между запусками.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
IMAGE="${REVIEW_IMAGE:-gauntlet-review:1}"
NAME="${REVIEW_CONTAINER:-gauntlet-review}"
VOLUMES=(-v gauntlet-review-gemini:/home/reviewer/.gemini
         -v gauntlet-review-keyrings:/home/reviewer/.local/share/keyrings
         -v gauntlet-review-gradle:/home/reviewer/.gradle
         -v gauntlet-review-gh:/home/reviewer/.config/gh)

usage() {
  cat <<'USAGE'
Использование: review-container.sh <команда>
  build                 собрать образ gauntlet-review:1
  start                 запустить контейнер в фоне (повторный вызов ничего не меняет)
  shell                 bash внутри контейнера
  agy [аргументы agy]   agy с Gemini 4 Carbon High в каталоге REVIEW_DIR (по умолчанию /tmp/review)
  gh-login              вход gh внутри контейнера, если на Mac нет gh
  cp <путь> [куда]      скопировать файл или каталог из контейнера на Mac
  stop                  удалить контейнер (тома с входами остаются)
  reset                 удалить контейнер и тома (вход agy и gh придётся повторить)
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
    docker volume rm gauntlet-review-gemini gauntlet-review-keyrings gauntlet-review-gradle gauntlet-review-gh \
      >/dev/null 2>&1 || true
    echo "контейнер и тома удалены" ;;
  *)
    usage
    exit 1 ;;
esac

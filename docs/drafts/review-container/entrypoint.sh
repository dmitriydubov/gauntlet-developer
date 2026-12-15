#!/usr/bin/env bash
# Сессионная шина D-Bus и разблокированное хранилище gnome-keyring в открытом формате: agy хранит вход
# в Secret Service. Рецепт — agy-unlock-keyring прежней VM agy-gauntlet; защита — права 0700 и 0600 внутри тома.
set -euo pipefail
dir="$HOME/.local/share/keyrings"
mkdir -p "$dir"
chmod 0700 "$dir"
if [ ! -f "$dir/login.keyring" ]; then
  printf '[keyring]\ndisplay-name=Login\nctime=0\nmtime=0\nlock-on-idle=false\nlock-after=false\n' > "$dir/login.keyring"
  chmod 0600 "$dir/login.keyring"
fi
if [ ! -f "$dir/default" ]; then
  printf 'login' > "$dir/default"
  chmod 0600 "$dir/default"
fi
exec dbus-run-session -- bash -c '
  eval "$(printf "" | gnome-keyring-daemon --daemonize --login 2>/dev/null)" || true
  eval "$(gnome-keyring-daemon --start --components=secrets 2>/dev/null)" || true
  exec "$@"' review-entrypoint "$@"

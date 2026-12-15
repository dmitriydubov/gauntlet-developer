#!/usr/bin/env bash
# Сессионная шина D-Bus и разблокированное хранилище gnome-keyring в открытом формате: agy и gh хранят вход
# в Secret Service. Рецепт — agy-unlock-keyring прежней VM agy-gauntlet; защита — права 0700 и 0600 внутри тома.
# Настройки agy — как у прежней VM: без вопросов на команды и без песочницы терминала, изоляция — сам контейнер;
# запреты на push, слияние и одобрение PR. Слияние с тем, что agy уже сохранил, вход не трогается.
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
python3 - <<'PY'
import json, os
p = os.path.expanduser("~/.gemini/antigravity-cli/settings.json")
os.makedirs(os.path.dirname(p), exist_ok=True)
cfg = json.load(open(p)) if os.path.exists(p) else {}
cfg.update({"agentMode": "accept-edits", "toolPermission": "always-proceed", "enableTerminalSandbox": False})
cfg["trustedWorkspaces"] = sorted(set(cfg.get("trustedWorkspaces", []) + ["/tmp"]))
perms = cfg.setdefault("permissions", {})
perms["deny"] = sorted(set(perms.get("deny", []) + ["command(git push)", "command(gh pr merge)", "command(gh pr review)"]))
with open(p, "w") as f:
    json.dump(cfg, f, indent=2)
os.chmod(p, 0o600)
PY
exec dbus-run-session -- bash -c '
  eval "$(printf "" | gnome-keyring-daemon --daemonize --login 2>/dev/null)" || true
  eval "$(gnome-keyring-daemon --start --components=secrets 2>/dev/null)" || true
  exec "$@"' review-entrypoint "$@"

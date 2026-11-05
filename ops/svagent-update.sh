#!/bin/bash
# SV-Lotse only. Install an isolated revision; activate atomically; rollback on failed health.
set -Eeuo pipefail
ROOT=${SV_DEPLOY_ROOT:-/opt/svagent}
CONFIG=${SV_DEPLOY_CONFIG:-/etc/svagent}
LOCK=${SV_DEPLOY_LOCK:-/run/svagent-update.lock}
exec 9>"$LOCK"
flock -n 9 || exit 0
BRANCH=$(cat "$CONFIG/branch")
APP=$ROOT/app
REMOTE=$(git -C "$APP" remote get-url origin)
case "$REMOTE" in
  git@github.com:Samuelk0nrad/sv-ki-challenge.git|https://github.com/Samuelk0nrad/sv-ki-challenge.git) ;;
  *) echo 'Refusing deployment from a different repository'; exit 1;;
esac
# A working current revision must exist before installing this updater.
OLD=$(readlink "$ROOT/current")
test -f "$OLD/.revision"
timeout 60 git -C "$APP" fetch -q origin "$BRANCH"
NEW=$(git -C "$APP" rev-parse FETCH_HEAD)
if [ "$(cat "$OLD/.revision")" = "$NEW" ] && [ "${1:-}" != --erzwingen ]; then exit 0; fi
RELEASE=$ROOT/releases/$NEW
SWITCHED=0
atomic_link() {
  local target=$1
  local slot
  slot=$(mktemp -d "$ROOT/current-link.XXXXXX")
  ln -s "$target" "$slot/link"
  python3 -c 'import os,sys; os.replace(sys.argv[1],sys.argv[2])' "$slot/link" "$ROOT/current"
  rmdir "$slot"
}
cleanup() {
  local code=$?
  trap - EXIT TERM INT HUP
  if [ "$SWITCHED" = 1 ]; then
    echo "Health/activation interrupted or failed; restoring previous revision"
    atomic_link "$OLD"
    systemctl restart svagent || true
  elif [ "$code" != 0 ]; then
    echo 'Release installation failed; running version unchanged'
  fi
  exit "$code"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
trap 'exit 129' HUP
printf 'Preparing release %s\n' "$NEW"
install -d -m 755 "$RELEASE"
if [ ! -f "$RELEASE/.source-ready" ]; then
  install -d -m 755 "$RELEASE/app"
  git -C "$APP" archive "$NEW" | tar -x -C "$RELEASE/app"
  touch "$RELEASE/.source-ready"
fi
if [ ! -f "$RELEASE/.installed" ]; then
  python3 -m venv "$RELEASE/venv"
  PY=$RELEASE/venv/bin/python
  timeout 600 "$PY" -m pip install -q -r "$RELEASE/app/requirements.lock"
  # Ubuntu's system pip can miss the isolated backend executable; supply a pinned
  # build backend in this release only. No global Python/uv installation changes.
  timeout 120 "$PY" -m pip install -q 'uv-build==0.11.17'
  PATH="$RELEASE/venv/bin:$PATH" timeout 180 "$PY" -m pip install -q --no-deps -e "$RELEASE/app/knowledge" -e "$RELEASE/app"
  "$PY" -m pip check
  touch "$RELEASE/.installed"
fi
printf '%s\n' "$NEW" > "$RELEASE/.revision"
SWITCHED=1
atomic_link "$RELEASE"
systemctl restart svagent
healthy() {
  curl -fsS --max-time 5 http://127.0.0.1:8790/health 2>/dev/null | python3 -c '
import json,sys
try:
 h=json.load(sys.stdin)
 assert h.get("runtime_ready") is True and h.get("knowledge_ready") is True
except Exception: sys.exit(1)
'
}
OK=0
for _ in $(seq 1 30); do
  if healthy; then OK=1; break; fi
  sleep 1
done
[ "$OK" = 1 ]
SWITCHED=0
trap - EXIT TERM INT HUP
printf 'Active release %s (runtime and knowledge ready)\n' "$NEW"
# Frontend and source index are independent artifacts. Never rebuild or replace
# them here: the service must open one complete, pre-verified index revision.

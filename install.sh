#!/usr/bin/env bash
# CH & GRP Joiner Bot - VPS installer (root, no sudo needed)
set -e
cd "$(dirname "$0")"

echo "=== CH & GRP Joiner Bot Install ==="

# --- 1. Python install (jodi na thake) ---
install_python() {
  echo "Python3 / venv install kora hocche..."
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y python3 python3-pip python3-venv
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y python3 python3-pip
  elif command -v yum >/dev/null 2>&1; then
    yum install -y python3 python3-pip
  elif command -v apk >/dev/null 2>&1; then
    apk add --no-cache python3 py3-pip
  elif command -v pacman >/dev/null 2>&1; then
    pacman -Sy --noconfirm python python-pip
  else
    echo "ERROR: Python3 nije install kore abar chalao."
    exit 1
  fi
}

if ! command -v python3 >/dev/null 2>&1; then
  install_python
fi

# --- 2. Virtualenv + requirements ---
if [ ! -x .venv/bin/python ]; then
  if ! python3 -m venv .venv 2>/dev/null; then
    rm -rf .venv
    install_python
    python3 -m venv .venv
  fi
fi
if [ ! -x .venv/bin/pip ]; then
  .venv/bin/python -m ensurepip --upgrade >/dev/null 2>&1 || true
fi
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r requirements.txt -q
echo "✅ Requirements install hoyeche"

# --- 3. Ager .env thakle value gula rakha ---
get_old() {
  if [ -f .env ]; then
    grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//" || true
  fi
}
OLD_TOKEN="$(get_old BOT_TOKEN)"
OLD_OWNER="$(get_old OWNER_ID)"
OLD_API_ID="$(get_old API_ID)"
OLD_API_HASH="$(get_old API_HASH)"

ask() { # ask "Prompt" "old-value" -> echoes value (Enter = old)
  local prompt="$1" old="$2" val=""
  if [ -n "$old" ]; then
    read -r -p "$prompt [Enter = ager ta rakha]: " val
    [ -z "$val" ] && val="$old"
  else
    read -r -p "$prompt: " val
  fi
  echo "$val"
}

echo ""
echo "Ekta ekta kore value dao:"
BOT_TOKEN="$(ask '1) BOT_TOKEN (BotFather theke)' "$OLD_TOKEN")"
OWNER_ID="$(ask '2) OWNER_ID (tomar numeric Telegram ID)' "$OLD_OWNER")"
echo ""
echo "ACCOUNT LOGIN / direct add-er jonno API_ID + API_HASH lagbe (my.telegram.org theke)."
echo "Na dile bot cholbe, kintu direct add hobe na — one-time invite link baniye dibe."
API_ID="$(ask '3) API_ID (Enter = skip)' "$OLD_API_ID")"
API_HASH=""
if [ -n "$API_ID" ]; then
  API_HASH="$(ask '4) API_HASH' "$OLD_API_HASH")"
fi

if [ -z "$BOT_TOKEN" ] || [ -z "$OWNER_ID" ]; then
  echo "ERROR: BOT_TOKEN ar OWNER_ID obosshoi lagbe."
  exit 1
fi
case "$OWNER_ID" in
  ''|*[!0-9]*) echo "ERROR: OWNER_ID shudhu number hobe."; exit 1 ;;
esac
if [ -n "$API_ID" ]; then
  case "$API_ID" in
    ''|*[!0-9]*) echo "ERROR: API_ID shudhu number hobe."; exit 1 ;;
  esac
  if [ -z "$API_HASH" ]; then
    echo "ERROR: API_ID dile API_HASH-o lagbe."
    exit 1
  fi
fi

# --- 4. Token verify ---
echo "Bot token check kora hocche..."
BOT_TOKEN="$BOT_TOKEN" .venv/bin/python - <<'PY'
import json, os, sys, urllib.request
token = os.environ["BOT_TOKEN"]
try:
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getMe", timeout=20) as r:
        data = json.loads(r.read().decode())
except Exception as e:
    print(f"ERROR: Token check fail: {e}"); sys.exit(1)
if not data.get("ok"):
    print("ERROR: BOT_TOKEN bhul."); sys.exit(1)
print(f"✅ Bot pawa geche: @{data['result'].get('username')}")
PY

# --- 5. .env lekha ---
BOT_TOKEN="$BOT_TOKEN" OWNER_ID="$OWNER_ID" API_ID="$API_ID" API_HASH="$API_HASH" \
.venv/bin/python - <<'PY'
import os
lines = [
    f'BOT_TOKEN="{os.environ["BOT_TOKEN"]}"',
    f'OWNER_ID="{os.environ["OWNER_ID"]}"',
]
if os.environ.get("API_ID"):
    lines.append(f'API_ID="{os.environ["API_ID"]}"')
if os.environ.get("API_HASH"):
    lines.append(f'API_HASH="{os.environ["API_HASH"]}"')
with open(".env", "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
PY
chmod 600 .env
echo "✅ .env save hoyeche (chmod 600)"

# --- 6. Purano instance cholle bondho (Conflict error erate) ---
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "Purano bot cholchilo, bondho kora hocche..."
  kill "$(cat bot.pid)" 2>/dev/null || true
  sleep 1
  kill -9 "$(cat bot.pid)" 2>/dev/null || true
  rm -f bot.pid
fi

# --- 7. Start mode ---
echo ""
echo "Bot kivabe start hobe?"
echo "  1) Background (nohup)  [default]"
echo "  2) Foreground (ei terminal-e cholbe, Ctrl+C = bondho)"
if [ -d /run/systemd/system ]; then
  echo "  3) systemd service (VPS restart holeo auto-start)"
fi
read -r -p "Choose koro [1]: " MODE
MODE="${MODE:-1}"

chmod +x start.sh stop.sh restart.sh 2>/dev/null || true

case "$MODE" in
  2)
    echo "Bot foreground-e start hocche... Telegram-e giye /start dao."
    exec .venv/bin/python bot.py
    ;;
  3)
    if [ ! -d /run/systemd/system ]; then
      echo "systemd nai, background-e start hocche..."
      ./start.sh
    else
      cat > /etc/systemd/system/ch-and-grp-joiner.service <<EOF
[Unit]
Description=CH and GRP Joiner Bot
After=network-online.target

[Service]
WorkingDirectory=$(pwd)
ExecStart=$(pwd)/.venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
      systemctl daemon-reload
      systemctl enable --now ch-and-grp-joiner
      echo "✅ systemd service start hoyeche. Log: journalctl -u ch-and-grp-joiner -f"
    fi
    ;;
  *)
    ./start.sh
    ;;
esac

echo ""
echo "✅ Shesh! Telegram-e bot-e giye /start dao — malik hole menu asbe:"
echo "   [JOIN MEMBER] [CH/GP SET] [ACCOUNT LOGIN]"
echo "Prothome CH/GP SET diye channel/group set koro, tarpor ACCOUNT LOGIN koro."

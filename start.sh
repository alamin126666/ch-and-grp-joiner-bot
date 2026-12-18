#!/usr/bin/env bash
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "❌ .env nai. Age ./install.sh chalao."
  exit 1
fi

if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "Bot already cholche (PID $(cat bot.pid)). Age ./stop.sh dao, ba ./restart.sh chalao."
  exit 0
fi
rm -f bot.pid

PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"

nohup "$PY" bot.py >> bot.log 2>&1 &
echo $! > bot.pid
sleep 3

if kill -0 "$(cat bot.pid)" 2>/dev/null; then
  # Telethon session file thakle protect koro
  [ -f userbot.session ] && chmod 600 userbot.session 2>/dev/null || true
  echo "✅ Bot background-e start hoyeche (PID $(cat bot.pid))"
  echo "Log dekho: tail -f bot.log"
  echo "Telegram-e bot-e /start dao — [JOIN MEMBER] [CH/GP SET] [ACCOUNT LOGIN] menu ashar kotha."
else
  echo "❌ Bot start hoy nai. Log dekho:"
  tail -20 bot.log
  rm -f bot.pid
  exit 1
fi

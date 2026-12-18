#!/usr/bin/env bash
cd "$(dirname "$0")"

if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  kill "$(cat bot.pid)" 2>/dev/null || true
  sleep 1
  kill -9 "$(cat bot.pid)" 2>/dev/null || true
  rm -f bot.pid
  echo "✅ Bot bondho kora hoyeche."
elif [ -d /run/systemd/system ] && systemctl is-active --quiet ch-and-grp-joiner 2>/dev/null; then
  systemctl stop ch-and-grp-joiner
  echo "✅ systemd service bondho kora hoyeche."
else
  rm -f bot.pid
  echo "Bot cholche na."
fi

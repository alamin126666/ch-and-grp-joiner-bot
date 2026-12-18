# CH & GRP Joiner Bot (Owner Only)

## System
- Bot-e `/start` dile age check hobe — **malik** (OWNER_ID) hole keyboard menu asbe,
  malik na hole **Access Denied** asbe, menu asbe na.
- Keyboard menu-te 3 ta button:
  - **[CH/GP SET]** — target channel/group set koro (link `https://t.me/name`, `@username`, ba numeric ID `-100...`)
  - **[ACCOUNT LOGIN]** — phone number + OTP (+ 2FA thakle password) diye adder account login koro
  - **[JOIN MEMBER]** — member-er `@username` dao, bot take target channel/group-e direct add kore dibe
- Direct add na hole (privacy restriction / FloodWait / login na thakle) bot
  **one-time invite link** baniye dibe.

## VPS Install (root, sudo lagbe na)
VPS-e ekta ekta kore command dao:

```bash
apt update && apt install -y git
```

```bash
git clone https://github.com/alamin126666/ch-and-grp-joiner-bot.git
```

```bash
cd ch-and-grp-joiner-bot
```

```bash
chmod +x install.sh start.sh stop.sh restart.sh
```

```bash
./install.sh
```

Update nite chaile pore:
```bash
git pull
```
tarpor `./restart.sh` chalao (`.env` ar session file theke jabe).

Install-er somoy ekta ekta kore chaibe:
1. `BOT_TOKEN` — BotFather theke
2. `OWNER_ID` — tomar numeric Telegram ID
3. `API_ID` — my.telegram.org theke (ACCOUNT LOGIN / direct add-er jonno)
4. `API_HASH` — my.telegram.org theke

Abar install chalale Enter dile ager value-i theke jabe.
Tarpor start mode choose koro: **1 = Background** (default), 2 = Foreground,
3 = systemd (VPS-e systemd thakle-i dekhabe).

## Prothom Setup (Telegram-e)
1. Bot-ke target channel/group-e **Admin** koro (invite/add permission soho)
2. Adder account-keo oi channel/group-e **Admin** koro ("Add subscribers" permission soho)
3. Bot-e `/start` → **[CH/GP SET]** → channel/group link ba ID dao
4. **[ACCOUNT LOGIN]** → phone number (country code soho, jemon `+8801...`) → OTP code dao
5. **[JOIN MEMBER]** → jar username add korba seta dao

Note:
- Private channel/group hole link na diye numeric **Chat ID** (`-100...`) dao
- Jar privacy setting direct add block kore, take Telegram add korte dibe na —
  bot tokhon one-time invite link baniye dibe
- Bar bar add korle Telegram **FloodWait** dite pare; tokhon kichukhon wait koro

## Commands
```bash
./start.sh      # background-e start
```

```bash
./stop.sh       # bondho
```

```bash
./restart.sh    # restart
```

```bash
tail -f bot.log # live log (Ctrl+C = log theke ber howa, bot bondho hobe na)
```

⚠️ VPS reboot hole (systemd na thakle) bot nije nije start hobe na.
Reboot-er por folder-e giye `./start.sh` chalate hobe.

## Files
- `bot.py` — main bot (asol code, change kora hoy nai)
- `install.sh` / `start.sh` / `stop.sh` / `restart.sh` — VPS setup
- `requirements.txt` — Python packages
- `.env` — token/owner/API (install-e toiri hoy, chmod 600)
- `bot_data.json` — set kora target channel/group save thake
- `userbot.session` — ACCOUNT LOGIN-er session save thake

⚠️ `.env` file ba `userbot.session` karo sathe share koro na, GitHub-eo push koro na —
egula diye tomar bot/account-e dhoka jabe.

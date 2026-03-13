# RCB Ticket Bot

> Real-time IPL ticket monitoring for Royal Challengers Bengaluru at M. Chinnaswamy Stadium — with multi-channel alert bombardment.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-62%20passed-brightgreen.svg)](#testing)

---

## The Problem

RCB home-match tickets at Chinnaswamy Stadium sell out in **seconds**. By the time you see the announcement on social media, open the page, and try to book — they're gone. You need to know the *instant* tickets go live.

## The Solution

A Python bot that runs 24/7 on your machine and:

- **Polls ticket pages** (BookMyShow, RCB Official, Paytm Insider) every 20 seconds
- **Monitors news sources** (Google News, Twitter/X via Nitter, Reddit) every 60 seconds
- **Detects ticket signals** using keyword matching on page content
- **Fires all alert channels simultaneously** the moment tickets are detected

## Alert Channels

When tickets go live, the bot enters **bombardment mode** — every configured channel fires 5 rapid messages:

| Channel | How | Setup Required |
|---------|-----|----------------|
| **Phone Push** | [ntfy.sh](https://ntfy.sh) — free, no signup | Install app, subscribe to topic |
| **Telegram** | Bot API messages | Create bot via @BotFather |
| **Email** | Gmail SMTP (HTML + plain text) | Gmail App Password |
| **Desktop** | macOS Notification Centre | None (macOS only) |
| **Sound** | Alarm via `afplay` | None (macOS only) |
| **Voice** | macOS text-to-speech | None (macOS only) |
| **Browser** | Auto-opens all ticket pages | None |

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      RCB Ticket Bot                         │
├──────────────┬──────────────┬───────────────────────────────┤
│  Web Monitor │ News Monitor │        Alert Manager          │
│              │              │                               │
│ • BookMyShow │ • Google RSS │ • Telegram (5x rapid-fire)    │
│ • RCB Site   │ • Nitter/X   │ • Email (5x urgent)           │
│ • Insider    │ • Reddit     │ • Phone Push (5x via ntfy)    │
│              │              │ • Desktop + Sound + Voice      │
│ Every 20s    │ Every 60s    │ • Auto-open browser            │
└──────┬───────┴──────┬───────┴───────────────┬───────────────┘
       │              │                       │
       └──── SHA-256 hash comparison ─────────┘
             + keyword signal detection
```

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/sathwikabramoni183/rcb-ticket-bot.git
cd rcb-ticket-bot
pip install -e .
```

Or with Selenium support (for advanced browser automation):

```bash
pip install -e ".[selenium]"
```

### 2. Configure

```bash
cp .env.example .env
```

Edit `.env` with your credentials. At minimum, set up **one** alert channel:

<details>
<summary><strong>Phone Push (easiest — 2 minutes)</strong></summary>

1. Install the [ntfy app](https://ntfy.sh) on your phone (Android/iOS)
2. In the app, subscribe to a secret topic name (e.g. `my-rcb-alerts-xyz123`)
3. Set in `.env`:
   ```
   NTFY_TOPIC=my-rcb-alerts-xyz123
   NTFY_ENABLED=true
   ```
</details>

<details>
<summary><strong>Telegram</strong></summary>

1. Message [@BotFather](https://t.me/BotFather) on Telegram → `/newbot` → copy the token
2. Start a chat with your bot, send `/start`
3. Visit `https://api.telegram.org/bot<TOKEN>/getUpdates` → find `chat.id`
4. Set in `.env`:
   ```
   TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
   TELEGRAM_CHAT_ID=987654321
   ```
</details>

<details>
<summary><strong>Email (Gmail)</strong></summary>

1. Go to [Google App Passwords](https://myaccount.google.com/apppasswords)
2. Generate an app password for "Mail"
3. Set in `.env`:
   ```
   EMAIL_SENDER=your.email@gmail.com
   EMAIL_PASSWORD=abcd-efgh-ijkl-mnop
   EMAIL_RECEIVERS=you@gmail.com,friend@gmail.com
   ```
</details>

### 3. Test

```bash
# Verify all alert channels
python -m rcb_ticket_bot --test

# Run one check cycle
python -m rcb_ticket_bot --once
```

### 4. Run

```bash
# Run in foreground
python -m rcb_ticket_bot

# Run in background (keeps running after terminal closes)
nohup python -m rcb_ticket_bot &

# Run with screen (recommended for servers)
screen -S rcb
python -m rcb_ticket_bot
# Ctrl+A, D to detach — screen -r rcb to reattach
```

### 5. Run as macOS Service (auto-start on boot)

```bash
# Create launch agent (edit paths to match your setup)
cp scripts/com.rcb.ticketbot.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.rcb.ticketbot.plist

# Check status
launchctl list | grep rcb

# Stop
launchctl unload ~/Library/LaunchAgents/com.rcb.ticketbot.plist
```

## CLI Reference

```
python -m rcb_ticket_bot [OPTIONS]

Options:
  --test       Test all alert channels and exit
  --once       Run one check cycle and exit
  --selenium   Open BookMyShow with Selenium (anti-detection mode)
  -h, --help   Show help
```

## Configuration Reference

All settings live in `.env`. See [`.env.example`](.env.example) for the full template.

| Variable | Default | Description |
|----------|---------|-------------|
| `CHECK_INTERVAL_SECONDS` | `20` | Seconds between website checks |
| `TWITTER_CHECK_INTERVAL_SECONDS` | `60` | Seconds between news checks |
| `AUTO_OPEN_BROWSER` | `true` | Open ticket pages when signal detected |
| `TELEGRAM_BOT_TOKEN` | — | Telegram Bot API token |
| `TELEGRAM_CHAT_ID` | — | Telegram chat ID for notifications |
| `EMAIL_SENDER` | — | Gmail address to send from |
| `EMAIL_PASSWORD` | — | Gmail App Password |
| `EMAIL_RECEIVERS` | — | Comma-separated recipient list |
| `NTFY_TOPIC` | — | ntfy.sh topic name |
| `NTFY_ENABLED` | `false` | Enable phone push notifications |
| `BOOKMYSHOW_URL` | BookMyShow RCB page | Primary ticket page |
| `RCB_OFFICIAL_URL` | RCB official site | RCB ticket page |
| `PAYTM_INSIDER_URL` | Insider search | Paytm Insider search |
| `CA_BUNDLE` | — | Custom CA cert bundle (for corporate proxies) |

## Corporate Networks

If you're on a corporate network with an SSL-intercepting proxy, the bot will fail with certificate errors. Fix:

```bash
# macOS: generate a combined CA bundle
bash scripts/generate_ca_bundle.sh

# Then set in .env:
CA_BUNDLE=ca_bundle.pem
```

## Project Structure

```
rcb-ticket-bot/
├── src/rcb_ticket_bot/        # Main package
│   ├── __init__.py
│   ├── __main__.py            # CLI entry point
│   ├── bot.py                 # Core orchestrator
│   ├── config.py              # Environment configuration
│   ├── web_monitor.py         # Ticket page polling
│   ├── news_monitor.py        # Google News / Twitter / Reddit
│   ├── alerts.py              # All alert channels
│   └── browser.py             # Auto-open + Selenium
├── tests/                     # Comprehensive test suite
│   ├── test_alerts.py
│   ├── test_config.py
│   ├── test_keywords.py
│   ├── test_news_monitor.py
│   └── test_web_monitor.py
├── scripts/                   # Helper scripts
│   └── generate_ca_bundle.sh
├── .env.example               # Configuration template
├── pyproject.toml             # Build config, linting, dependencies
├── LICENSE                    # MIT
├── CONTRIBUTING.md            # Contribution guidelines
└── README.md                  # You are here
```

## Testing

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest -v

# With coverage
pytest --cov=rcb_ticket_bot --cov-report=term-missing

# Lint
ruff check src/ tests/

# Type check
mypy src/
```

## How It Works

1. **Warm-up phase** — On first start, the bot indexes all existing page content and news articles without triggering alerts. This prevents false positives from pre-existing "book now" text on old pages.

2. **Monitoring phase** — Every 20 seconds, the bot fetches each ticket URL, computes a SHA-256 hash of the visible text, and compares it to the previous hash. If the page changed, it scans for ticket-related keywords.

3. **News phase** — Every 60 seconds, the bot queries Google News RSS, Nitter (Twitter frontend), and Reddit for RCB ticket discussions. New articles are checked against the hot-keyword list.

4. **Alert phase** — When a ticket signal is detected (page change + hot keyword, or hot news article), the bot enters bombardment mode and fires all configured channels with 5 rapid messages each. A 60-second cooldown prevents duplicate alerts for the same event.

## Disclaimer

This bot is for **personal use** to monitor publicly available information. It does not bypass CAPTCHAs, circumvent rate limits, or automate purchases. You still need to complete the booking manually. The bot simply ensures you know the instant tickets become available.

## License

[MIT](LICENSE) — use it, fork it, share it.

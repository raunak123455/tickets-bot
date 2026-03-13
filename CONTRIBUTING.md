# Contributing

Thanks for your interest in contributing to **RCB Ticket Bot**!

## Development Setup

```bash
git clone https://github.com/sathwikabramoni183/rcb-ticket-bot.git
cd rcb-ticket-bot
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,selenium]"
cp .env.example .env   # configure your credentials
```

## Running Tests

```bash
pytest -v                # unit tests
pytest --cov             # with coverage
python -m rcb_ticket_bot --test   # live alert channel test
```

## Code Quality

```bash
ruff check src/ tests/   # lint
ruff format src/ tests/  # auto-format
mypy src/                # type-check
```

## Pull Requests

1. Fork the repo and create a feature branch from `main`.
2. Write tests for new functionality.
3. Ensure `ruff check` and `pytest` pass before submitting.
4. Keep PRs focused — one feature or fix per PR.
5. Update the README if you add new configuration options.

## Adding a New Alert Channel

1. Create a class in `src/rcb_ticket_bot/alerts.py` following the existing pattern.
2. Wire it into `AlertManager.__init__` and the `send_ticket_alert` / `send_news_alert` methods.
3. Add the relevant env vars to `.env.example` and `Config`.
4. Write unit tests in `tests/test_alerts.py`.

## Adding a New News Source

1. Add a `check_<source>()` method to `NewsMonitor` in `src/rcb_ticket_bot/news_monitor.py`.
2. Call it from `check_all()`.
3. Write tests in `tests/test_news_monitor.py`.

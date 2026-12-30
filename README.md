# AI Trade Autopsy

Enter a trade by hand. The app downloads the matching candles from your own Upstox account, rebuilds the market around the trade, measures what happened, and shows the evidence behind each mistake. It runs entirely on your computer and **cannot place orders**.

## Start

You need Python 3.10 to 3.13, Node.js 20.19 or newer, and a C++20 compiler.

```bash
# On a Mac, once
xcode-select --install
brew install python@3.12 node
brew install libomp            # optional, enables XGBoost

./scripts/setup.sh             # builds the engine, backend and interface
./scripts/start.sh             # then open http://127.0.0.1:8000
```

Choose **Explore with sample data** to look around first. The sample journal is synthetic and can be removed in one click.

### Connect Upstox (free)

1. Open the Developer Apps page of your Upstox account, go to the **Analytics** tab and generate an Analytics Token.
2. Paste it in **Settings**. The app checks it with Upstox before saving it.

The token is read-only, valid for a year, and each account can have one. No static IP is needed for the market-data calls this app makes.

### Turn on AI (optional)

Every measurement and finding works without AI. For written reviews and questions, install [Ollama](https://ollama.com), pull a model (for example `ollama pull qwen3:8b`), and pick it in Settings. OpenAI, Anthropic and Gemini also work with your own API key; they are billed by those companies, and nothing is sent until you tick the consent box.

## Appearance

Dark by default. The **Dark theme** switch at the bottom of the sidebar (top right on a phone) changes to light, charts included. The choice is remembered in that browser.

## What it does

| Area | Summary |
|---|---|
| Trade entry | Any number of entries and exits, fees per fill, stop, target, strategy, mood, notes. Open and closed trades. |
| Market data | Upstox V3 candles, cached day by day in SQLite, throttled below the published limits. Live prices for open trades over WebSocket. |
| C++ engine | FIFO P&L in exact integers, MAE/MFE, drawdown, expectancy, profit factor, sizing, slippage, fill quality, exit replays, bootstrap ranges, indicators. |
| Market conditions | Trend, momentum, volatility, VWAP distance, day's range, gaps, volume and candle shapes at entry and exit, using only candles that had already closed. |
| Findings | 12 fixed rules, including possible FOMO, possible revenge trades, overtrading and holding past the stop. Each shows its numbers and its rule. |
| AI | Reviews and chat in which every number is checked against calculated results. Sentences that fail are removed and listed. |
| Models | Logistic regression and XGBoost, tested walk-forward, plus an isolation forest for unusual trades. Reports "no dependable pattern" when that is the truth. |

## Layout

```
frontend/     React, TypeScript, Tailwind, Plotly
backend/      FastAPI, SQLAlchemy, Upstox client, detectors, AI, ML
cpp-engine/   C++20 library, pybind11 module, benchmarks
data/sample/  Synthetic candles and trades
data/local/   Your database (created on first run, never committed)
docs/         Architecture, database, API, metrics, AI, performance, limitations
scripts/      setup, start, benchmark
```

For interface work, run `./scripts/start.sh` and `npm run dev` in `frontend/`, then open port 5173. API reference while running: http://127.0.0.1:8000/api/docs

## Your data and Upstox's rules

- Trades, candles and reports live in `data/local/`. Copy that folder to back up.
- Tokens and API keys go to the system keychain. If there is none, they go to an encrypted file readable only by you.
- Upstox permits private use, including long-term local storage. It does **not** permit showing or passing its market data to other people, free or paid. Each person must run their own copy with their own token. Do not host this app for others, and do not share your database.
- The server listens on 127.0.0.1 only and has no login. Do not put it behind a tunnel or proxy.

Read [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for what is incomplete or untested. This is a journal and review tool, not investment advice.

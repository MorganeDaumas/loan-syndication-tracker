# Loan Syndication Tracker

A loan syndication and private debt distribution dashboard, served as a Streamlit app. It reuses the engine and the look of
Markets Terminal (same data store, caching, 20-second refresh and quality rules) and adds pages built around the questions a
loan syndication desk asks every morning: what does money cost, are investors buying credit, which deals are coming, what can go wrong.

Every figure shows its provider, date and delay. Nothing is simulated: when a source does not respond, the page says
"unavailable" instead of showing an estimate.

## Pages (step 1)

- **Desk Overview**: Euribor 3M, €STR, SOFR, SONIA, ECB / Fed / BoE policy rates, Bund and UST 10Y, EUR/USD, EUR/GBP;
  daily moves of listed loan, CLO, high-yield and investment-grade ETFs; credit-related headlines; agenda for the next 10 days.
- **Rates & Benchmarks**: Euribor 1W–12M (term structure and history), overnight risk-free rates (€STR, SOFR with 30/90-day
  averages, SONIA), multi-source verified central-bank rates, and a loan cost calculator (term loan or RCF: margin,
  commitment fee, utilisation fee, upfront fee, 0% floor).
- **Credit Markets**: BKLN, SRLN (leveraged loans), JAAA, JBBB (CLO), HYG, JNK, IHYG (high yield), LQD, IEAC (investment grade):
  live price, 1M / 3M / YTD / 1Y total return, distance from the 52-week high, 1-year chart.
- **Markets backdrop** (from Markets Terminal): government curves, FX, commodities, equity indices, large corporates,
  volatility, macro, economic calendar, news; tools: watchlists, business cycle, data sources.

## Data sources and licences

- **Euribor**: Bank of Finland publication (Euribor® © EMMI), 24-hour delay, non-commercial educational use.
- **€STR**: ECB Data Portal · **SOFR**: Federal Reserve Bank of New York via FRED · **SONIA**: Bank of England.
- **Policy rates**: official statements and data portals, cross-checked (see Markets Terminal).
- **ETF prices**: Yahoo Finance (exchange-delayed where indicated).
- **ICE BofA credit spreads**: not reproduced. ICE Data Indices forbids reproduction without written permission; the pages
  link to the FRED series instead. (`LS_SHOW_ICE_SPREADS=1` would display them, only with that permission.)
- **Not shown**: SARON (SIX), CME Term SOFR (licensed), TONA (no free feed connected yet).

## How it works

- `app.py`: Streamlit entry point (`st.App`), serves the interface on `/terminal/` and the data API on `/terminal/api/`.
- `terminal/`: Python data engine. Loan-syndication data lives in `terminal/services/loans.py`
  (endpoints `/api/ls/desk`, `/api/ls/benchmarks`, `/api/ls/credit`).
- `frontend/`: React + TypeScript + Tailwind. `frontend/dist` is the built version and is committed
  (Streamlit Community Cloud does not build the frontend). After any frontend change: `cd frontend && npm install && npm run build`.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py      # then open http://localhost:8501/terminal/
```

## Publish

`./publish.sh "what changed"` (add + commit + pull --rebase + push). Streamlit Community Cloud redeploys automatically;
reboot the app after backend changes.

# Decisions log

One entry per decision, newest last. Each says what was decided, why, and what would change it.

## D-001 (2026-12-12) Data sources: free route
- **Decision:** Alpaca (paper account) for daily bars and news; SEC EDGAR for filings and
  fundamentals; Yahoo's chart API only as a research cross-check, never for paper or live trading
  (per the framework's docs/DATA.md).
- **Why:** chosen by the member. No cost. Paid point-in-time data with delisted companies
  (Sharadar, Polygon, EODHD, Norgate) or CRSP was not bought; CRSP via a university WRDS licence
  may not permit commercial use and must be checked before anyone uses it here.
- **Known cost of this choice:** survivorship bias wherever delisted companies are missing;
  see the data notes in REPORT.md.

## D-002 (2026-12-12) Cloud research environment
- This repo's research ran in a cloud session whose network allows only SEC EDGAR, Alpaca's
  **paper** and market-data hosts, Yahoo's chart API and GitHub. Alpaca's live-trading host
  (`api.alpaca.markets`) is deliberately not allowed there.
- No key, account number or contact email is stored in this repo. Credentials come from the
  environment (see `.env.example`).

## D-003 (2026-12-12) Git workflow
- Work is pushed to branch `claude/strategies-v1`, not straight to `main`; a founder or the
  member merges it after review.

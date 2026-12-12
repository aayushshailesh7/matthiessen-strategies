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

## D-004 (2026-12-12) Access check: Alpaca failed, push worked
- `git push` to this repo: **works**.
- Alpaca `GET /v2/account` and `GET /v2/stocks/bars`: **HTTP 401**. The proxy adds the saved
  secret key, but the key ID header (`APCA-API-KEY-ID`) is not attached, and the
  `ALPACA_API_KEY_ID` / `MTC_SEC_USER_AGENT` environment variables are not loaded in the running
  session (environment variables load when a session starts). Work stopped here as instructed.

## D-005 (2026-12-12) Access check, second try
- **SEC EDGAR: works** with a declared contact in the User-Agent (kept outside git, in
  `/home/user/.sec_user_agent` for this cloud session; `MTC_SEC_USER_AGENT` on the minis).
- **Alpaca: still HTTP 401** (`{"message": "unauthorized."}` on `GET /v2/account`; nginx 401 on
  `GET /v2/stocks/bars`) with the key ID sent in `APCA-API-KEY-ID` and the saved secret injected
  under `APCA-API-SECRET-KEY` on both hosts. The pair is being rejected by Alpaca. Stopped again.

## D-006 (2026-12-12) Research runs on Yahoo + SEC while Alpaca is fixed
- **Decision (member's call):** Phases 2 and 3 use Yahoo daily prices and SEC EDGAR; Alpaca is
  verified later for the Phase 4 paper smoke test and the volume check.
- **Yahoo is an unofficial source.** Its chart endpoint is public but undocumented, can change
  or block without notice, and its terms do not allow redistributing the data. Data stays on the
  machine that downloaded it (`data/` is gitignored) and is never used for paper or live trading
  (framework docs/DATA.md).
- **How it limits the backtests:**
  1. **Survivorship:** only companies listed today are available. Companies that failed,
     were delisted or were acquired are missing. This flatters long books in small caps and
     biotech the most, and removes the best short candidates. Results are upper bounds.
  2. **Adjusted prices:** total-return adjusted bars are used for returns; raw bars (as traded)
     for price and liquidity filters. Reverse splits make adjusted prices meaningless as levels.
  3. **Volume:** Yahoo reports consolidated volume, so participation caps are realistic in
     level, but there is no quote data: spreads are estimated, not measured.
  4. **No intraday data and no halts feed:** halts are inferred from missing or zero-volume
     days only.

## D-007 (2026-12-12) Phase 3 candidates and parameters fixed before testing
- Four candidates (C1-C4) and their parameters, execution model, periods and kill rules are
  written in research/SUMMARY.md before any data was loaded. They are not tuned afterwards.

# Deploying the member strategies (paper only)

This sets up the **paper** runner for the strategies in `config/paper-runs.toml` on a Mac mini
(Apple Silicon, macOS 14 or later). It never trades real money: fills are simulated, no order is
sent to any broker, and nothing in this repo can switch to live (see "Before live" at the end).

Time needed: about 20 minutes of typing, then about 1.5 hours for the first data download.

## 1. Prerequisites (on the mini)

- Apple Silicon Mac mini on the firm's Tailscale network, with the `mtc` user that owns `/opt/mtc`
  (framework `infra/README.md`). Any admin user works; replace `mtc` below.
- Command line tools and Python 3.12:

```bash
xcode-select --install
```

```bash
brew install python@3.12 git
```

- An **Alpaca paper** account's API key pair (paper keys only).
- A contact e-mail for the SEC's User-Agent rule (the SEC refuses anonymous clients).
- About 3 GB of free disk for data.

## 2. SSH in and give the mini read access to this private repo

From your laptop, over Tailscale:

```bash
ssh mtc@<prod-mini-tailnet-name>
```

On the mini, make a read-only deploy key for this repo:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/mtc_strategies_deploy -C "mtc-strategies deploy key"
```

```bash
cat ~/.ssh/mtc_strategies_deploy.pub
```

Add that public key on GitHub: repo `matthiessen-strategies` -> Settings -> Deploy keys -> Add,
**leave "Allow write access" off**. Then tell SSH to use it:

```bash
printf 'Host github-mtcx\n  HostName github.com\n  User git\n  IdentityFile ~/.ssh/mtc_strategies_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
```

```bash
ssh -T github-mtcx
```

(GitHub answers "successfully authenticated ... does not provide shell access": that is correct.)

## 3. Install

```bash
sudo mkdir -p /opt/mtc-strategies && sudo chown "$(id -un)" /opt/mtc-strategies
```

```bash
git clone --branch claude/strategies-v1 git@github-mtcx:aayushshailesh7/matthiessen-strategies.git /opt/mtc-strategies
```

```bash
cd /opt/mtc-strategies && make setup && make test
```

`make setup` builds `.venv` with Python 3.12 and the framework pinned to the tested commit
(`requirements.lock`), creates `data/ state/ logs/ reports/`, and copies `.env.example` to `.env`
(mode 600). `make test` must end with `OK`.

## 4. Configure secrets (never in git)

Edit `/opt/mtc-strategies/.env` (it is gitignored and mode 600):

- `MTC_SEC_USER_AGENT="Matthiessen Trading Company research <contact e-mail>"`
- `APCA_API_KEY_ID=` and `APCA_API_SECRET_KEY=`: the **paper** key pair
- optional `MTC_DISCORD_WEBHOOK=` for alerts (same variable as the framework)
- `MTCX_ALPACA_FEED=sip` (leave it; see step 5)

```bash
chmod 600 .env && make alpaca-check
```

`make alpaca-check` reads the account (paper host only) and compares IEX and SIP volume for a
few names over a past month. It places no orders.

## 5. If Alpaca refuses `feed=sip`

The volume caps and the dollar-volume filters need full-market volume. Alpaca documents SIP as a
paid feed (Unlimited plan, $99/month at the time of writing). If `make alpaca-check` says sip is
refused, **do not** switch `MTCX_ALPACA_FEED` to `iex` (REPORT.md, "IEX-only volume" explains
why the strategy would change); the paper pass will refuse to trade and alert instead. Buying
the plan is the member's and founders' decision.

## 6. First run (downloads the data, then one paper pass)

Before the first paper session (14 December 2026 in `config/paper-runs.toml`), settle
DECISIONS.md D-014 (C2's size versus the paper drawdown stop). If you choose to halve the size,
change `dollars_per_name = 500` to `250` in `config/paper.toml`, commit, and record it.

```bash
make paper
```

The first run downloads Alpaca daily bars for the universe (`config/universe.txt`, about 5,600
names, roughly 30 minutes at the free API rate) and the SEC filings and earnings for the same
names (about an hour into an empty cache: the SEC's limit is 10 requests a second and some
requests stall), builds the signal file, then runs one paper pass per strategy. Later
runs only fetch what is new. Then:

```bash
make status
```

Exit status 0 and `OK` per strategy means healthy. A `STALE` line says what was missing; nothing
traded that day.

## 7. Run it unattended

```bash
sudo make install-launchd
```

This installs `/Library/LaunchDaemons/com.matthiessen.strategies.plist`, which starts the runner
at boot, restarts it if it crashes, and runs one pass per session at `MTCX_RUN_AT` (17:15 local).
If the mini was off, it catches up when it comes back. Check it:

```bash
sudo launchctl print system/com.matthiessen.strategies | head -20
```

```bash
make status
```

## 8. Where things go

| What | Where |
|---|---|
| Runner log (rotates at 10 MB, 10 files) | `logs/mtcx.log` |
| launchd start-up errors only | `logs/launchd.out` |
| Daily paper log, one row per session | `reports/paper/<strategy>/daily.csv` |
| Latest report vs backtest, positions, queued orders, flags | `reports/paper/<strategy>/latest.md` |
| Paper ledger (framework format, `mtc report --db` reads it) | `state/paper/<strategy>.db` |
| Runner heartbeat and last pass | `state/daemon.json`, `state/paper/status.json` |
| Data (never commit; Yahoo research data must not be shared) | `data/` |
| Backtest results | `reports/backtest/*.json`, `REPORT.md` |

Back up `state/` and `reports/` with the firm's daily ledger backup.

## 9. Stopping

| To | Do | Effect |
|---|---|---|
| Stop paper trading, keep the runner | `make kill` | writes `state/KILL`; every pass reports `KILLED` and changes nothing |
| Resume | `make unkill` | next pass trades again |
| Stop one strategy | `touch state/KILL.<strategy>` | same, for that strategy |
| Firm-wide stop | `touch /opt/mtc/engine/state/KILL` (framework `mtc kill`) | this runner honours it too |
| Stop the runner completely | `sudo make uninstall-launchd` | SIGTERM; it stops its current step and exits |
| Restart after an update | `sudo launchctl kickstart -k system/com.matthiessen.strategies` | |

On SIGTERM, a crash or a power cut the runner leaves the last complete state: a paper ledger is
only ever replaced whole. If the data feed fails (Alpaca or SEC down, a partial download, a
missing session), the pass refuses to trade, records `STALE`, and alerts; it does not act on old
data.

## 10. Updating

```bash
cd /opt/mtc-strategies && git pull && make setup && make test
```

```bash
sudo launchctl kickstart -k system/com.matthiessen.strategies
```

## 11. Before live (founder checklist; nothing here does any of it)

Live trading is a founder's change in the firm's repo, never in this one: the strategy is added
to `/opt/mtc/engine/config/allocations.toml` at stage `live`, run by the framework's own live
path, with `MTC_ALLOW_LIVE=1` on the prod box. Before that review:

1. PAPER.md criteria met in full: at least 60 sessions and 30 round trips, no stop rule hit,
   drift checks inside their bands, fill-quality check done against real quotes.
2. Full-market (SIP) volume confirmed for the volume caps, or the caps re-derived for the feed.
3. Framework gaps closed or accepted in writing (REPORT.md, "Framework gaps"): especially 8
   (`mtc paper` / `alpaca-run` do not pass signals, so this strategy cannot trade through the
   framework's live path today), 1 (market orders only), 5 (no stale-data check in `alpaca-run`)
   and 6 (no participation check at the gateway).
4. Results re-checked on a survivorship-free data set (delisted names included). The backtests
   here use today's listings only.
5. Compliance: the firm's `docs/LEGAL-CHECKLIST.md`; no manipulative tactics, and every order
   at or under 2% of average daily volume so the firm never moves a thin price itself.
6. A start at a fraction of the allocation, a written loss limit, and a named person who checks
   `make status` daily.

## Troubleshooting

- `alpaca-check` says HTTP 401: the key ID or secret is wrong, or a live key was used on the paper
  host. Regenerate the paper keys in the Alpaca dashboard.
- SEC HTTP 403: `MTC_SEC_USER_AGENT` is missing or has no e-mail address.
- `STALE ... signals built ... before session`: the refresh failed; read `logs/mtcx.log`.
- `holiday table ends in ...`: add next year's NYSE holidays to `mtcx/calendar.py`.

## Appendix: from-scratch test of this guide (12 December 2026)

Run in a Linux research container (not a Mac), from an empty `/opt/mtc-strategies`, commit
`2b17343` of branch `claude/strategies-v1`. Results, step by step:

| Step | Result |
|---|---|
| 1. xcode-select, brew | not testable on Linux; Python 3.12 was already installed |
| 2. SSH deploy key | not testable here (needs repo settings); cloned over HTTPS instead |
| 3. clone, `make setup`, `make test` | passed: venv with Python 3.12, framework pinned at 42ecab8 installed from GitHub, all tests OK |
| 4. `.env`, `make alpaca-check` | `.env` created mode 600 and ignored by git; check **failed: HTTP 401** (the Alpaca key pair is rejected; DECISIONS.md D-013) |
| 6. `make paper` | ran 28 minutes; bars step failed on the 401, SEC step succeeded for all 5,625 names, signal rebuild skipped, paper pass **refused to trade** (`STALE`) and alerted; exit non-zero |
| 6. `make status` | reported the failed pass, the missing data and the stale strategy; exit non-zero |
| 7. `make launchd` | plist rendered and parsed (Label, UserName, RunAtLoad, KeepAlive, ExitTimeOut correct); `launchctl` not testable on Linux |
| runner loop | `scripts/run.sh` started, `make status` showed it running, SIGTERM stopped it cleanly in 1 s, exit 0 |
| 9. `make kill` / `make unkill` | pass reported `KILLED` and did nothing; resumed after `unkill` |
| offline pass with data present | `WAITING` (paper starts 14 December), as designed |

The final commit was also cloned fresh: `make setup` and `make test` passed (37 tests).

Still to verify on the mini: `brew`, the deploy key, `sudo make install-launchd`, a reboot, and a
full `make paper` once an Alpaca key pair works and the feed question (step 5) is settled.

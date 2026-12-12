# Matthiessen member strategies. Everything defaults to PAPER; nothing here can trade live.
#
#   make setup            venv with pinned Python 3.12 and the pinned framework; creates .env
#   make test             unit tests
#   make paper            refresh data, then one paper pass for every strategy in config/paper-runs.toml
#   make paper-offline    one paper pass on the data already on disk (no downloads)
#   make status           health check (exit 0 = healthy)
#   make alpaca-check     Alpaca paper keys work? which volume feed does the plan allow?
#   make kill / unkill    stop / resume all paper trading (state/KILL)
#   make backtest         re-run the four pre-registered backtests into reports/backtest/
#   make launchd          render the launchd plist for this checkout
#   sudo make install-launchd / uninstall-launchd   start-at-boot runner on/off (macOS)

SHELL := /bin/bash
PYTHON ?= python3.12
VENV := .venv
PY := $(VENV)/bin/python
ENV := set -a; [ -f .env ] && . ./.env; set +a; export MTCX_HOME="$(CURDIR)";
DATA ?= data
PLIST := com.matthiessen.strategies.plist
RUN_USER ?= $(or $(SUDO_USER),$(shell id -un))

.PHONY: alpaca-check setup test paper paper-offline status kill unkill backtest launchd install-launchd uninstall-launchd clean-venv

setup:
	@command -v $(PYTHON) >/dev/null || { echo "need $(PYTHON): brew install python@3.12"; exit 1; }
	@$(PYTHON) -c 'import sys; assert sys.version_info[:2] == (3, 12), sys.version' \
	  || { echo "$(PYTHON) is not Python 3.12"; exit 1; }
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade "pip==25.2"
	$(PY) -m pip install --quiet -r requirements.lock
	$(PY) -m pip install --quiet --no-deps --no-build-isolation -e .
	mkdir -p $(DATA) state logs reports/paper reports/backtest
	@if [ ! -f .env ]; then cp .env.example .env; chmod 600 .env; \
	  echo "created .env from .env.example: set MTC_SEC_USER_AGENT before 'make paper'"; fi
	@$(PY) -c 'import mtc, mtcx; print("ok: framework at", mtc.__file__)'

test:
	$(PY) -m unittest discover -s tests -t . -q

paper:
	@$(ENV) $(PY) -m mtcx.daemon --once

paper-offline:
	@$(ENV) $(PY) -m mtcx.daemon --once --skip-refresh

status:
	@$(ENV) $(PY) -m mtcx.daemon status

alpaca-check:
	@$(ENV) $(PY) scripts/alpaca_check.py

kill:
	@mkdir -p state && echo "manual stop by $$(id -un) at $$(date '+%F %T')" > state/KILL && echo "state/KILL set: paper trading stopped"

unalpaca-check:
	@$(ENV) $(PY) scripts/alpaca_check.py

kill:
	@rm -f state/KILL && echo "state/KILL removed: paper trading resumes at the next pass"

# Pre-registered runs (research/SUMMARY.md). Needs the full data set in $(DATA).
backtest:
	@$(ENV) for args in \
	  "c1-below-cash --symbols-file $(DATA)/biotech_symbols.txt --benchmark XBI" \
	  "c2-micro-pead --signal-symbols sue_band --benchmark IWC" \
	  "c3-dilution-short --signal-symbols offering" \
	  "c4-micro-overreaction --signal-symbols crash --benchmark IWC"; do \
	  set -- $$args; name=$$1; shift; \
	  $(PY) -m mtcx.backtest --config config/research.toml -s $$name --prices $(DATA)/prices \
	    --signals $(DATA)/mtcx_signals.pkl.gz --start 2016-01-01 --trials 4 "$$@" \
	    --out reports/backtest/$$name.json > logs/backtest-$$name.log || exit 1; \
	  echo "$$name -> reports/backtest/$$name.json"; done

launchd:
	@mkdir -p logs
	sed -e 's|@HOME@|$(CURDIR)|g' -e 's|@USER@|$(RUN_USER)|g' infra/$(PLIST).in > logs/$(PLIST)
	@plutil -lint logs/$(PLIST) 2>/dev/null || true
	@echo "rendered logs/$(PLIST) (runs as $(RUN_USER))"

install-launchd: launchd
	cp logs/$(PLIST) /Library/LaunchDaemons/$(PLIST)
	chown root:wheel /Library/LaunchDaemons/$(PLIST)
	chmod 644 /Library/LaunchDaemons/$(PLIST)
	launchctl bootstrap system /Library/LaunchDaemons/$(PLIST)
	@echo "installed: starts at boot, restarts on crash. 'make status' to check."

uninstall-launchd:
	-launchctl bootout system/com.matthiessen.strategies
	rm -f /Library/LaunchDaemons/$(PLIST)
	@echo "runner stopped and removed"

clean-venv:
	rm -rf $(VENV)

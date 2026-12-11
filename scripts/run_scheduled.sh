#!/bin/sh
# Run by cron (see scripts/crontab.example).
# Runs gvoice-cleanup without the DELETE prompt and appends output to logs/scheduled.txt.
# Extra arguments are passed through, for example:  --config /path/to/gvoice-cleanup.toml
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
echo "==== $(date) ====" >> logs/scheduled.txt

# Chrome needs a screen to open its window on. On Linux, cron has no DISPLAY,
# so point it at your desktop session (usually :0). Harmless on macOS.
DISPLAY="${DISPLAY:-:0}"
export DISPLAY

exec .venv/bin/gvoice-cleanup run --yes "$@" >> logs/scheduled.txt 2>&1

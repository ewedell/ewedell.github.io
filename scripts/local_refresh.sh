#!/usr/bin/env bash
# Refresh Google Scholar citations from this computer and publish them.
#
# Google Scholar blocks GitHub's servers, so this runs locally (weekly, via the
# systemd user timer in scripts/systemd/). It pulls the latest site, runs the
# scraper (which keeps the old data if anything looks wrong), and commits and
# pushes only _data/scholar.json. The push makes GitHub rebuild the site.
#
# Run by hand any time:  scripts/local_refresh.sh
# Log:                   ~/.local/state/scholar-refresh.log

set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG="${XDG_STATE_HOME:-$HOME/.local/state}/scholar-refresh.log"
mkdir -p "$(dirname "$LOG")"
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="

fail() {
    echo "FAILED: $1"
    notify-send -u critical -a "Website" "Website citations not updated" \
        "$1. Your site still shows the previous numbers. Details: $LOG" 2>/dev/null || true
    exit 1
}

cd "$REPO" || fail "Website folder not found at $REPO"
git pull --ff-only --quiet || fail "Could not pull the latest site from GitHub"
python3 scripts/update_scholar.py || fail "Google Scholar refresh failed or the data looked wrong"

if git diff --quiet -- _data/scholar.json; then
    echo "Nothing to publish."
    exit 0
fi
# Commit only the citation data, even if other files have unsaved edits.
git commit --quiet -m "Update Google Scholar citations" -- _data/scholar.json \
    || fail "Could not commit the new citation data"
git push --quiet || fail "Could not push the new citation data to GitHub"
echo "Published."

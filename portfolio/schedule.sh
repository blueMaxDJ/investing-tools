#!/usr/bin/env bash
# Run `tracker.py update` every weekday after the US market closes, using a
# systemd user timer. If the computer is off or asleep at that time, it runs
# as soon as it's back (Persistent=true).
#
#   portfolio/schedule.sh install [HH:MM]   # default 17:30 local time
#   portfolio/schedule.sh status
#   portfolio/schedule.sh run               # run now
#   portfolio/schedule.sh uninstall
#
# Private-repo mode (GitHub runs the job): a backup for GitHub's schedule, which
# can start runs hours late or drop them. At 7:15 am and 1:45 pm Pacific on
# weekdays (or when the computer wakes up), start the GitHub job if that
# morning's / afternoon's email hasn't gone out yet.
#   portfolio/schedule.sh install-backup YOU/portfolio-data
#   portfolio/schedule.sh uninstall-backup
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
UNIT="$HOME/.config/systemd/user"
NAME=portfolio-update
case "${1:-status}" in
  install)
    at="${2:-17:30}"
    mkdir -p "$UNIT"
    cat > "$UNIT/$NAME.service" <<UNITEOF
[Unit]
Description=Portfolio tracker: daily re-price, health check, dashboard
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=$(command -v python3) $DIR/tracker.py update
UNITEOF
    cat > "$UNIT/$NAME.timer" <<UNITEOF
[Unit]
Description=Run portfolio update on weekdays at $at

[Timer]
OnCalendar=Mon..Fri *-*-* $at:00
Persistent=true
RandomizedDelaySec=120

[Install]
WantedBy=timers.target
UNITEOF
    systemctl --user daemon-reload
    systemctl --user enable --now "$NAME.timer"
    systemctl --user list-timers "$NAME.timer" --no-pager ;;
  status)
    systemctl --user list-timers "$NAME.timer" --no-pager || true
    journalctl --user -u "$NAME.service" -n 15 --no-pager 2>/dev/null || true ;;
  run)
    systemctl --user start "$NAME.service" && journalctl --user -u "$NAME.service" -n 20 --no-pager ;;
  uninstall)
    systemctl --user disable --now "$NAME.timer" 2>/dev/null || true
    rm -f "$UNIT/$NAME.service" "$UNIT/$NAME.timer"
    systemctl --user daemon-reload
    echo "Removed." ;;
  install-backup)
    repo="${2:?usage: schedule.sh install-backup YOU/portfolio-data}"
    mkdir -p "$UNIT"
    cat > "$UNIT/portfolio-kick.service" <<UNITEOF
[Unit]
Description=Portfolio: start the GitHub job if today's email hasn't gone out
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecStart=$(command -v python3) $DIR/tracker.py remote-kick --repo $repo
# right after the computer wakes up the network may not be back yet: try again
Restart=on-failure
RestartSec=90
UNITEOF
    cat > "$UNIT/portfolio-kick.timer" <<UNITEOF
[Unit]
Description=Backup trigger for the portfolio emails (weekdays 7:15 am and 1:45 pm Pacific)

[Timer]
OnCalendar=Mon..Fri *-*-* 07:15:00 America/Los_Angeles
OnCalendar=Mon..Fri *-*-* 13:45:00 America/Los_Angeles
Persistent=true
RandomizedDelaySec=60

[Install]
WantedBy=timers.target
UNITEOF
    systemctl --user daemon-reload
    systemctl --user enable --now portfolio-kick.timer
    systemctl --user list-timers portfolio-kick.timer --no-pager ;;
  uninstall-backup)
    systemctl --user disable --now portfolio-kick.timer 2>/dev/null || true
    rm -f "$UNIT/portfolio-kick.service" "$UNIT/portfolio-kick.timer"
    systemctl --user daemon-reload
    echo "Removed." ;;
  *) sed -n '2,17p' "$0"; exit 1 ;;
esac

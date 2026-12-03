#!/usr/bin/env bash
# Run `tracker.py update` every weekday after the US market closes, using a
# systemd user timer. If the computer is off or asleep at that time, it runs
# as soon as it's back (Persistent=true).
#
#   portfolio/schedule.sh install [HH:MM]   # default 17:30 local time
#   portfolio/schedule.sh status
#   portfolio/schedule.sh run               # run now
#   portfolio/schedule.sh uninstall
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
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac

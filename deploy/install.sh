# Deploy TrendPilot on a fresh Debian/Ubuntu VPS (run as root).
# Idempotent enough to re-run after a git pull.
set -euo pipefail

APP_DIR=/opt/trendpilot
APP_USER=trendpilot
DAILY_AT="${DAILY_AT:-08:00}"

apt-get update -qq
apt-get install -y -qq python3 git ca-certificates >/dev/null

if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --create-home --shell /usr/sbin/nologin "$APP_USER"
fi

mkdir -p "$APP_DIR"
if [ ! -d "$APP_DIR/.git" ]; then
  echo "Clone the repository into $APP_DIR first, then re-run." >&2
  exit 1
fi

cd "$APP_DIR"
python3 -m trendpilot init
chown -R "$APP_USER":"$APP_USER" "$APP_DIR"

sed "s|^WorkingDirectory=.*|WorkingDirectory=$APP_DIR|; s|--at 08:00|--at $DAILY_AT|" \
  "$APP_DIR/deploy/trendpilot-scheduler.service" > /etc/systemd/system/trendpilot-scheduler.service
cp "$APP_DIR/deploy/trendpilot-api.service" /etc/systemd/system/trendpilot-api.service

systemctl daemon-reload
systemctl enable --now trendpilot-api.service trendpilot-scheduler.service
systemctl --no-pager status trendpilot-api.service trendpilot-scheduler.service | head -n 20

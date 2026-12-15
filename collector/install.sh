#!/usr/bin/env bash
# Install the Token Tank collector as a systemd service on Linux.
#
#   sudo bash collector/install.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev
#
# (On a server where you are root, leave out "sudo".)
#
# The service runs as the user who owns the AI tools' logins: the user who ran sudo,
# or root when run as root. Running it again updates the collector and keeps the push key.
set -euo pipefail

SERVICE=tokentank
APP_DIR=/opt/tokentank
CONF_DIR=/etc/tokentank
STATE_DIR=/var/lib/tokentank
UNIT=/etc/systemd/system/$SERVICE.service
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

die() { echo "Error: $*" >&2; exit 1; }

[ "$(uname -s)" = Linux ] || die "this script is for Linux. On a Mac use: bash collector/install-macos.sh <worker-url>"
[ "$(id -u)" -eq 0 ] || die "run it with sudo: sudo bash collector/install.sh <worker-url>"

# --- Worker address
URL="${1:-}"
[ -n "$URL" ] || die "give your Worker's address, e.g. sudo bash collector/install.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev"
URL="${URL%/}"; URL="${URL%/usage.json}"; URL="${URL%/push}"; URL="${URL%/}"
[[ "$URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?$ ]] \
  || die "the Worker address should look like https://tokentank.YOUR-SUBDOMAIN.workers.dev"
case "$URL" in *YOUR-SUBDOMAIN*) die "replace YOUR-SUBDOMAIN with your own workers.dev subdomain";; esac

# --- Tools we need
command -v systemctl >/dev/null || die "systemd is needed (systemctl not found)"
command -v openssl >/dev/null || die "openssl is needed: apt install -y openssl"
PY="$(command -v python3 || true)"
[ -n "$PY" ] || die "python3 is needed: apt install -y python3"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || die "python3 3.8 or newer is needed"
[ -f "$SRC_DIR/collector.py" ] || die "collector.py not found next to this script"

# --- Who the service runs as
RUN_USER="${SUDO_USER:-}"
[ -n "$RUN_USER" ] || RUN_USER=root
RUN_GROUP="$(id -gn "$RUN_USER")"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
[ -n "$RUN_HOME" ] && [ -d "$RUN_HOME" ] || die "could not find the home folder of $RUN_USER"
[[ "$RUN_HOME" =~ ^/[A-Za-z0-9._/-]*$ ]] || die "unsupported characters in the home folder path: $RUN_HOME"
echo "Service user: $RUN_USER (home $RUN_HOME)"

# --- PATH for the service: that user's own PATH (from a login shell), plus the usual places.
# systemd starts services with a bare PATH, where tools in ~/.local/bin or npm's folder are missing.
as_user=()
[ "$RUN_USER" = "$(id -un)" ] || as_user=(sudo -u "$RUN_USER" -H)
USER_PATH="$(cd / && timeout -k 5 15 "${as_user[@]}" bash -lic 'printf "\n__TOKENTANK_PATH__=%s\n" "$PATH"' \
  </dev/null 2>/dev/null | sed -n 's/^__TOKENTANK_PATH__=//p' | tail -n 1 || true)"
SVC_PATH=""
IFS=: read -r -a dirs <<< "$USER_PATH:$RUN_HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
for d in "${dirs[@]}"; do
  [[ "$d" =~ ^/[A-Za-z0-9._/+-]*$ ]] || continue   # absolute, no spaces or special characters
  [ -d "$d" ] || continue
  case ":$SVC_PATH:" in *":$d:"*) continue;; esac
  SVC_PATH="${SVC_PATH:+$SVC_PATH:}$d"
done
found=""
for t in claude codex agy grok; do
  PATH="$SVC_PATH" command -v "$t" >/dev/null 2>&1 && found="$found $t"
done
echo "AI tools found:${found:- none}"
[ -n "$found" ] || echo "Warning: none of claude, codex, agy, grok was found for $RUN_USER. Install and log in to them, then run this again." >&2

# --- Program
install -d -m 755 "$APP_DIR"
install -m 644 "$SRC_DIR/collector.py" "$APP_DIR/collector.py"
# The hook script that AI tools call to report session states (see docs/HOOKS.md).
if [ -f "$SRC_DIR/hook.py" ]; then install -m 755 "$SRC_DIR/hook.py" "$APP_DIR/hook.py"; fi
rm -rf "$APP_DIR/__pycache__"

# --- Settings and push key
install -d -m 755 "$CONF_DIR"
tmp="$(mktemp "$CONF_DIR/.config.env.XXXXXX")"
cat > "$tmp" <<EOF
# Token Tank collector settings (written by collector/install.sh).
# Your Worker's address:
TOKENTANK_URL=$URL
# File holding the push key that your Worker accepts:
TOKENTANK_KEY_FILE=$CONF_DIR/push-key
EOF
chmod 644 "$tmp"
mv -f "$tmp" "$CONF_DIR/config.env"

if [ -s "$CONF_DIR/push-key" ]; then
  echo "Keeping the existing push key ($CONF_DIR/push-key)"
else
  tmp="$(mktemp "$CONF_DIR/.push-key.XXXXXX")"
  ( umask 077; openssl rand -hex 32 > "$tmp" )
  mv -f "$tmp" "$CONF_DIR/push-key"
  echo "Made a new push key ($CONF_DIR/push-key)"
fi
chown "$RUN_USER:$RUN_GROUP" "$CONF_DIR/push-key"
chmod 600 "$CONF_DIR/push-key"

# --- State folder (last good numbers, no secrets)
install -d -m 700 -o "$RUN_USER" -g "$RUN_GROUP" "$STATE_DIR"
chown -R "$RUN_USER:$RUN_GROUP" "$STATE_DIR"

# --- systemd unit
tmp="$(mktemp)"
cat > "$tmp" <<EOF
[Unit]
Description=Token Tank collector (sends AI plan usage to your Cloudflare Worker)
Wants=network-online.target
After=network-online.target

[Service]
Type=simple
User=$RUN_USER
Group=$RUN_GROUP
# The AI tools find their logins under HOME, so it must be this user's home.
Environment=HOME=$RUN_HOME
Environment=PATH=$SVC_PATH
StateDirectory=$SERVICE
StateDirectoryMode=0700
WorkingDirectory=$STATE_DIR
ExecStart=$PY -I $APP_DIR/collector.py
Restart=always
RestartSec=10
UMask=0077
TimeoutStopSec=30
# Logs: journalctl -u $SERVICE

[Install]
WantedBy=multi-user.target
EOF
install -m 644 "$tmp" "$UNIT"
rm -f "$tmp"

systemctl daemon-reload
systemctl enable "$SERVICE" >/dev/null 2>&1
systemctl restart "$SERVICE"
sleep 3
if systemctl is-active --quiet "$SERVICE"; then
  echo "Installed and running."
  echo "  Status: systemctl status $SERVICE"
  echo "  Logs:   journalctl -u $SERVICE -f"
  echo "  Check:  open $URL in a browser; your numbers appear within a minute."
else
  echo "The service did not start. See: journalctl -u $SERVICE -n 50" >&2
  exit 1
fi

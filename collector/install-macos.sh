#!/bin/bash
# Install the Token Tank collector on a Mac, as a LaunchAgent that runs while you are logged in.
#
#   bash collector/install-macos.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev
#
# Run it in Terminal on the Mac itself, as yourself (no sudo).
# Running it again updates the collector, keeps the push key and restarts it.
#
# Untested on macOS: written carefully, but not yet run on a Mac.
set -euo pipefail

LABEL=com.tokentank.collector
APP_DIR="$HOME/Library/Application Support/tokentank"
CONF_DIR="$HOME/.config/tokentank"
LOG_FILE="$HOME/Library/Logs/tokentank.log"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

die() { echo "Error: $*" >&2; exit 1; }
xml() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

[ "$(uname -s)" = Darwin ] || die "this script is for macOS. On Linux use: sudo bash collector/install.sh <worker-url>"
[ "$(id -u)" -ne 0 ] || die "run it without sudo: bash collector/install-macos.sh <worker-url>"

# --- Worker address
URL="${1:-}"
[ -n "$URL" ] || die "give your Worker's address, e.g. bash collector/install-macos.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev"
URL="${URL%/}"; URL="${URL%/usage.json}"; URL="${URL%/push}"; URL="${URL%/}"
[[ "$URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?$ ]] \
  || die "the Worker address should look like https://tokentank.YOUR-SUBDOMAIN.workers.dev"
case "$URL" in *YOUR-SUBDOMAIN*) die "replace YOUR-SUBDOMAIN with your own workers.dev subdomain";; esac

# --- Tools we need
PY="$(command -v python3 || true)"
[ -n "$PY" ] || die "python3 is needed: run xcode-select --install, then run this again"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null \
  || die "python3 3.8 or newer is needed: run xcode-select --install (or install Python), then run this again"
command -v openssl >/dev/null || die "openssl is needed"
[ -f "$SRC_DIR/collector.py" ] || die "collector.py not found next to this script"

# --- PATH for the agent: your Terminal's PATH plus the usual places.
# launchd starts agents with a bare PATH, where Homebrew, npm and ~/.local/bin tools are missing.
SVC_PATH=""
all_dirs="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
OLD_IFS="$IFS"; IFS=:; set -f
for d in $all_dirs; do
  case "$d" in /*) ;; *) continue;; esac
  [ -d "$d" ] || continue
  case ":$SVC_PATH:" in *":$d:"*) continue;; esac
  SVC_PATH="${SVC_PATH:+$SVC_PATH:}$d"
done
IFS="$OLD_IFS"; set +f
found=""
for t in claude codex agy grok; do
  PATH="$SVC_PATH" command -v "$t" >/dev/null 2>&1 && found="$found $t"
done
echo "AI tools found:${found:- none}"
[ -n "$found" ] || echo "Warning: none of claude, codex, agy, grok was found. Install and log in to them, then run this again." >&2

# --- Program
mkdir -p "$APP_DIR" "$CONF_DIR" "$(dirname "$PLIST")" "$(dirname "$LOG_FILE")"
cp "$SRC_DIR/collector.py" "$APP_DIR/collector.py"
chmod 644 "$APP_DIR/collector.py"
# The hook script that AI tools call to report session states (see docs/HOOKS.md).
if [ -f "$SRC_DIR/hook.py" ]; then cp "$SRC_DIR/hook.py" "$APP_DIR/hook.py"; chmod 755 "$APP_DIR/hook.py"; fi
rm -rf "$APP_DIR/__pycache__"

# --- Settings and push key
chmod 700 "$CONF_DIR"
(
  umask 077
  cat > "$CONF_DIR/config.env.tmp" <<EOF
# Token Tank collector settings (written by collector/install-macos.sh).
# Your Worker's address:
TOKENTANK_URL=$URL
# File holding the push key that your Worker accepts:
TOKENTANK_KEY_FILE=$CONF_DIR/push-key
EOF
)
mv -f "$CONF_DIR/config.env.tmp" "$CONF_DIR/config.env"

if [ -s "$CONF_DIR/push-key" ]; then
  echo "Keeping the existing push key ($CONF_DIR/push-key)"
else
  ( umask 077; openssl rand -hex 32 > "$CONF_DIR/push-key.tmp" )
  mv -f "$CONF_DIR/push-key.tmp" "$CONF_DIR/push-key"
  echo "Made a new push key ($CONF_DIR/push-key)"
fi
chmod 600 "$CONF_DIR/push-key"

# --- LaunchAgent
cat > "$PLIST.tmp" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$(xml "$PY")</string>
    <string>-I</string>
    <string>$(xml "$APP_DIR/collector.py")</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>HOME</key>
    <string>$(xml "$HOME")</string>
    <key>PATH</key>
    <string>$(xml "$SVC_PATH")</string>
  </dict>
  <key>WorkingDirectory</key>
  <string>$(xml "$APP_DIR")</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>30</integer>
  <key>StandardOutPath</key>
  <string>$(xml "$LOG_FILE")</string>
  <key>StandardErrorPath</key>
  <string>$(xml "$LOG_FILE")</string>
</dict>
</plist>
EOF
plutil -lint "$PLIST.tmp" >/dev/null || die "the LaunchAgent file came out wrong ($PLIST.tmp)"
chmod 644 "$PLIST.tmp"
mv -f "$PLIST.tmp" "$PLIST"

# --- (Re)load it
uid="$(id -u)"
launchctl bootout "gui/$uid/$LABEL" >/dev/null 2>&1 || launchctl unload "$PLIST" >/dev/null 2>&1 || true
launchctl enable "gui/$uid/$LABEL" >/dev/null 2>&1 || true
loaded=""
for _ in 1 2 3 4 5; do
  if launchctl bootstrap "gui/$uid" "$PLIST" >/dev/null 2>&1; then loaded=1; break; fi
  sleep 1
done
if [ -z "$loaded" ]; then
  launchctl load -w "$PLIST" || die "could not start it. Run this in Terminal on the Mac itself (not over SSH)."
fi

sleep 3
if launchctl list "$LABEL" 2>/dev/null | grep -q '"PID"'; then
  echo "Installed and running. It starts again each time you log in."
  echo "  Logs:  tail -f ~/Library/Logs/tokentank.log"
  echo "  Check: open $URL in a browser; your numbers appear within a minute."
else
  echo "It did not start. See: tail -n 50 ~/Library/Logs/tokentank.log" >&2
  exit 1
fi

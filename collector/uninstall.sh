#!/usr/bin/env bash
# Remove the Token Tank collector from Linux: the service, the program, its settings,
# its push key and its state. Your AI tools and their logins are not touched.
#
#   sudo bash collector/uninstall.sh
set -euo pipefail

SERVICE=tokentank
[ "$(id -u)" -eq 0 ] || { echo "Error: run it with sudo: sudo bash collector/uninstall.sh" >&2; exit 1; }

if [ -f "/etc/systemd/system/$SERVICE.service" ]; then
  systemctl disable --now "$SERVICE" >/dev/null 2>&1 || true
  rm -f "/etc/systemd/system/$SERVICE.service"
  systemctl daemon-reload
  systemctl reset-failed "$SERVICE" >/dev/null 2>&1 || true
fi
rm -rf /opt/tokentank /etc/tokentank /var/lib/tokentank

echo "The Token Tank collector is removed."
echo "Your Worker still remembers the old push key. If you install the collector again later,"
echo "reset the key as described under \"wrong key\" in docs/SETUP.md."
echo "If you added Token Tank hooks to your AI tools, remove them from the tools' settings too"
echo "(see \"Removing the hooks\" in docs/HOOKS.md). A leftover hook without \"|| true\" at the end"
echo "can make Claude Code, Codex and Grok Build refuse every prompt."

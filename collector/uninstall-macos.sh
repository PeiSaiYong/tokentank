#!/bin/bash
# Remove the Token Tank collector from a Mac: the LaunchAgent, the program, its settings,
# its push key and its log. Your AI tools and their logins are not touched.
#
#   bash collector/uninstall-macos.sh
#
# Untested on macOS.
set -euo pipefail

LABEL=com.tokentank.collector
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

[ "$(uname -s)" = Darwin ] || { echo "Error: this script is for macOS. On Linux use: sudo bash collector/uninstall.sh" >&2; exit 1; }

launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || launchctl unload "$PLIST" >/dev/null 2>&1 || true
rm -f "$PLIST"
rm -rf "$HOME/Library/Application Support/tokentank" "$HOME/.config/tokentank"
rm -f "$HOME/Library/Logs/tokentank.log"

echo "The Token Tank collector is removed."
echo "Your Worker still remembers the old push key. If you install the collector again later,"
echo "reset the key as described under \"wrong key\" in docs/SETUP.md."
echo "If you added Token Tank hooks to your AI tools, remove them from the tools' settings too"
echo "(see \"Removing the hooks\" in docs/HOOKS.md). A leftover hook without \"|| true\" at the end"
echo "can make Claude Code, Codex and Grok Build refuse every prompt."

# Changelog

All notable changes to Token Tank.
Versions follow [Semantic Versioning](https://semver.org): a new feature raises the middle number, a fix raises the last one.

To update, pull the repo, then add the widget again from the new `widget/widget.js` and `widget/widget.json` (keep your own Worker address in both).
If you run the collector, run its install script again: it updates the collector and `hook.py`, and keeps your push key.

## 1.1.3 (2026-12-16)

### Fixed

- In the extra large size (iPad), a long reset time next to a long limit name, such as "Gemini weekly" with "Resets Sat 12:30 AM", could be cut off at the edge.
  Each limit there now shows its percent, a clock icon and the reset time, the same way the medium widget does, so it always fits.

### Docs

- A new [gallery](docs/GALLERY.md) shows every look in every state and size, in light and dark mode.
- All screenshots are redrawn from one sample at one moment, so the widget and the live page agree.
- The cloud server steps now work with any provider, not just one.

## 1.1.2 (2026-12-15)

### Changed

- The last update time is now a small cloud icon with a tick and the time ("5:04 PM"), instead of the word "Updated".
  After 30 minutes it becomes a red cloud with a warning.
- In medium it sits centred under both columns, in a quieter grey, so it no longer reads as part of the AI above it.

## 1.1.1 (2026-12-15)

### Fixed

- In the medium widget, every small line now has the same text size.
  A long reset time such as "Resets Fri 12:30 AM" used to shrink to fit next to its Tank, so it looked smaller than "Updated 5:04 PM" and the other lines.
  The reset now shows as a clock icon and its time ("Fri 12:30 AM"), which always fits at full size.

## 1.1.0 (2026-12-15)

### New

- **Last update time.** The medium and large widgets show when your server last read the usage, for example "Updated 5:04 PM", with the day added when it wasn't today.
  It turns red after 30 minutes, even when the widget has not refreshed, so you can tell at a glance when the numbers are stuck.
  In medium it sits under the tiles, and in large it sits next to the refresh button.
  The small widget has no room for it.

### Changed

- The medium widget's bars and Tanks are a little slimmer, to make room for the new line.

## 1.0.0 (2026-12-15)

First launch.

### The widget

- An iPhone Home Screen widget for the Claude app, in small, medium and large.
- One bar per AI (Antigravity, ChatGPT, Claude, Grok), all four equal, in a fixed order.
- Each bar works like a fuel gauge: it starts full and drains as you use your plan, with the percent left and the day and time the weekly limit resets.
  Plans that have a 5-hour limit show that too.
- Bars in brand colours: Antigravity in 4 colours, ChatGPT purple with glittery stars, Claude orange, Grok black (white in dark mode).
- **Live session states.** Each AI has its own Tank, a little pixel fuel can in its colours, whose face shows what that AI is doing:
  alert when a session needs your answer (the row also turns into a dark band), busy while one is working, happy when one just finished, and resting when nothing runs.
  The number beside it counts the sessions, with no words on the widget.
- Usage that goes up from anywhere (a phone, the web, a desktop app) shows that AI as working too.
- Tap the small or medium widget to refresh it: the numbers, bars and Tanks pop back in with a bounce, and every Tank shuffles its feet.
- **Choose your look** with two lines at the top of `widget/widget.js`: pixel Tanks or plain icons (a bell, a lightning bolt, a tick), in colour or black and white.

### Behind it

- A Cloudflare Worker with a D1 database that stores the numbers and serves them to the widget and to a live page.
  Only the first push key it sees can push, and it stores only the key's hash.
- A collector that reads your plan usage every minute on an always-on server or your Mac, and pushes it to the Worker.
  It only reads usage and never sends a prompt, so it doesn't use up your limits.
- `hook.py` for Claude Code, Codex, Grok Build and Antigravity CLI: it sends only the AI's name, a scrambled session id and the state, never any chat text.
  It can't block your AI tool, retries in the background, and keeps a note of its newest problem in `~/.cache/tokentank/last-error`.
- A setup guide for running it on your own computer or a cloud server, and a copy-paste prompt for Claude Code.

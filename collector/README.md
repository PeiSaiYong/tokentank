# Collector

A small Python program that reads how much of each AI plan limit you have used, and when each limit resets, and sends it to your Worker every 60 seconds.
It uses only the Python 3 standard library (Python 3.8 or newer) and runs on Linux and macOS.

> **Untested on macOS.**
> The Mac parts (Keychain, LaunchAgent, `install-macos.sh`) were written carefully but have not been run on a Mac yet.
> The Linux parts run on an Ubuntu server.

It only reads usage.
It never sends a prompt to a model, so it doesn't use up your limits.
It never prints, logs, copies or sends a token, key or password.
When a login needs refreshing, the AI tool's own CLI does it.

| File | What it does |
|---|---|
| `collector.py` | The collector. |
| `install.sh` | Linux: installs it as the systemd service `tokentank`. |
| `install-macos.sh` | macOS: installs it as a LaunchAgent that runs while you are logged in. |
| `uninstall.sh`, `uninstall-macos.sh` | Remove it again. |
| `hook.py` | Called by the AI tools' hooks to report Working, Needs you and Done. See [docs/HOOKS.md](../docs/HOOKS.md). |

The step-by-step guide is [docs/SETUP.md](../docs/SETUP.md).

## Commands

```bash
python3 collector/collector.py --dry-run   # read once, print percentages and reset times, send nothing
python3 collector/collector.py --once      # read once, send to your Worker, print what was read
python3 collector/collector.py             # run forever (what the service runs)
```

`--dry-run` needs no settings and writes nothing to disk, so you can run it before installing.
It prints only percentages and reset times (in your local time), plus a reason for any AI it left out.

Install, update or remove:

```bash
sudo bash collector/install.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev    # Linux (as root on a server: no sudo)
bash collector/install-macos.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev   # macOS, no sudo
sudo bash collector/uninstall.sh                                               # Linux
bash collector/uninstall-macos.sh                                              # macOS
```

Running an install script again updates the collector, keeps the push key and restarts it.

## What each install script sets up

| | Linux (`install.sh`) | macOS (`install-macos.sh`) |
|---|---|---|
| Runs as | the user who ran `sudo` (or root, when run as root), with `HOME` set to that user's home, so it uses that user's logins | you |
| Program | `/opt/tokentank/collector.py` | `~/Library/Application Support/tokentank/collector.py` |
| Settings | `/etc/tokentank/config.env` | `~/.config/tokentank/config.env` |
| Push key | `/etc/tokentank/push-key` (600, owned by the service user) | `~/.config/tokentank/push-key` (600) |
| State (last good numbers, no secrets) | `/var/lib/tokentank/state.json` | `~/Library/Application Support/tokentank/state.json` |
| Started by | systemd unit `tokentank` (starts at boot, restarts if it stops) | `~/Library/LaunchAgents/com.tokentank.collector.plist` (`RunAtLoad`, `KeepAlive`) |
| Logs | `journalctl -u tokentank` | `~/Library/Logs/tokentank.log` |

The push key is made with `openssl rand -hex 32`, only if the file doesn't exist yet.
Your Worker remembers the first key that pushes to it, so keep this file if you reinstall.

Both scripts also give the service the `PATH` of your own shell (plus the usual install places), because services start with a bare `PATH` where tools in `~/.local/bin`, Homebrew or npm's folder are missing.
If you install an AI tool later, run the install script again.

### Settings

`config.env` holds two lines:

```bash
TOKENTANK_URL=https://tokentank.YOUR-SUBDOMAIN.workers.dev
TOKENTANK_KEY_FILE=/etc/tokentank/push-key
```

The environment variables `TOKENTANK_URL` and `TOKENTANK_KEY_FILE` override the file, and `TOKENTANK_CONFIG` points to a different `config.env`.
The collector reads the settings again every round, so an edited file takes effect without a restart.

## How each AI's usage is read

An AI is **left out** when its CLI isn't installed or isn't logged in.
Any other problem (network, timeout, an unexpected answer) is sent as `"ok": false` with the error and the last numbers that were read, and never stops the other AIs.
The four are read in parallel, each with a 20-second limit.

### Claude (Claude Code)

- **Endpoint:** `GET https://api.anthropic.com/api/oauth/usage`, with `Authorization: Bearer <access token>` and `anthropic-beta: oauth-2025-04-20`.
- **Login:** Claude Code's own OAuth login, read only.
  - Linux: `~/.claude/.credentials.json` (or `$CLAUDE_CONFIG_DIR/.credentials.json`), the `claudeAiOauth` object.
  - macOS: the login Keychain item `Claude Code-credentials`, read with `security find-generic-password -s "Claude Code-credentials" -w`.
    The output stays in memory and is never printed.
    If the Keychain has no such item, the file above is tried.
- **Fields:** `limits[]`, each with `percent_precise` (or `percent`), `group`/`kind` (`session` is the 5-hour limit, `weekly…` the weekly ones), `scope.model.display_name` for per-model limits, and `resets_at`.
  The older shape (`five_hour`, `seven_day`, `seven_day_<model>`, each with `utilization` and `resets_at`) is read too.
  The plan name comes from `rateLimitTier` / `subscriptionType` in the login.
- **Left out when:** `claude` isn't on `PATH`, or there is no login, or the login has no `accessToken` (for example an API-key login, which has no plan limits).
- **Refreshing the login:** Claude Code's refresh token works only once.
  If anything else used it, Claude Code's own copy would stop working and you would have to log in again.
  So the collector never refreshes the login itself.
  When the access token has expired (or the endpoint answers 401), it runs `claude mcp get tokentank-login-check`.
  That makes one authenticated call that is not a model call (it lists claude.ai connectors), and before it Claude Code refreshes its own login and saves it where it keeps it, under its own lock.
  The collector then reads the login again.
  It tries this at most once every 2 minutes.

### ChatGPT (Codex)

- **Endpoint:** `codex app-server`, JSON-RPC over stdin/stdout (one JSON object per line, no `"jsonrpc"` field):
  1. `initialize` with `clientInfo`, then the `initialized` notification;
  2. `account/read` with `{"refreshToken": false}`;
  3. `account/rateLimits/read` with `{"excludeResetCreditDetails": true}`.
- **Login:** Codex's own ChatGPT login (`~/.codex/auth.json` or the keyring, as Codex is set up).
  The app-server refreshes it itself.
- **Fields:** `rateLimits` and `rateLimitsByLimitId`, each with `planType`, `limitName` and `primary` / `secondary` windows holding `usedPercent`, `windowDurationMins` (300 is the 5-hour limit, 10080 the weekly one) and `resetsAt`.
- **Left out when:** `codex` isn't on `PATH`, `account/read` returns `"account": null` (not logged in), or the account type isn't `chatgpt` (an API key has no plan limits).
- The collector never calls `account/rateLimitResetCredit/consume`, which would spend a reset credit.

### Antigravity (`agy`)

- **Endpoint:** `agy usage --json`, Antigravity's own quota command.
  It makes no model call (it reports zero turns and zero tokens).
- **Login:** agy's own, which it refreshes itself.
  agy keeps it in one of two places: a desktop keyring (on a Mac, the Keychain) when you signed in on the computer itself, or a file store under `~/.gemini/antigravity-cli` when you signed in over SSH.
  agy only looks in the file store when it sees an SSH session, so under systemd or launchd a login made over SSH looks like "Please sign in".
  The collector therefore runs agy with `HOME` set to the user's home and, when needed, with `SSH_TTY` set (agy only checks that it is set).
  On Linux it tries the file store first, on macOS the Keychain first, and then remembers which one worked.
- **Fields:** `status` (`SUCCESS`), then `command.data.groups[]`: the Gemini group's `buckets[]`, each with `window` (`5h` or `weekly`), `remaining_fraction` and `reset_time`.
  Percent used is `(1 - remaining_fraction) × 100`.
- **Left out when:** `agy` isn't on `PATH`, or it says to sign in, both with and without `SSH_TTY`.

### Grok (Grok Build)

- **Endpoint:** `grok agent stdio`, Grok's agent protocol (JSON-RPC 2.0 over stdin/stdout):
  `initialize` with `protocolVersion: 1`, then the extension method `_x.ai/billing` with `{}`.
  This is what Grok's own `/usage` screen reads.
  No session is opened and no prompt is sent.
  (`grok usage` needs Grok's background service, which a server may not run.)
- **Login:** Grok's own (`~/.grok/auth.json`), which it refreshes itself during the call.
- **Fields:** `config.creditUsagePercent`, `config.currentPeriod.type` (weekly, monthly or daily) and `config.currentPeriod.end` (or `config.billingPeriodEnd`) as the reset time, and `subscription_tier` as the plan name.
- **Left out when:** `grok` isn't on `PATH`, or `_x.ai/billing` answers "Authentication required".

## Rate limits

If an AI answers with a rate-limit error (HTTP 429, "too many requests" and similar), the collector leaves that AI alone for **5 minutes**.
Meanwhile it keeps sending that AI's last numbers with `"ok": false` and an error saying until when it is paused.
The pause is kept in the state file, so a restart doesn't cut it short.

## The JSON it sends

Every 60 seconds the collector sends `POST <your Worker>/push` with the header `X-Push-Key: <your push key>` and a body like this (sample numbers):

```json
{
  "at": "2026-01-15T09:30:00Z",
  "services": {
    "claude": {
      "ok": true,
      "windows": [
        { "kind": "session", "label": "5-hour", "used": 12.5, "resetsAt": "2026-01-15T12:00:00Z" },
        { "kind": "weekly", "label": "Weekly", "used": 40, "resetsAt": "2026-01-19T08:00:00Z" }
      ]
    },
    "chatgpt": {
      "ok": false,
      "error": "network error: timed out",
      "windows": [
        { "kind": "weekly", "label": "Weekly", "used": 3, "resetsAt": "2026-01-20T10:00:00Z" }
      ]
    },
    "antigravity": {
      "ok": true,
      "windows": [
        { "kind": "weekly", "label": "Gemini weekly", "used": 25, "resetsAt": "2026-01-20T10:00:00Z" },
        { "kind": "session", "label": "Gemini 5-hour", "used": 10, "resetsAt": "2026-01-15T11:00:00Z" }
      ]
    }
  }
}
```

- `at`: when the numbers were read (UTC).
- `services`: one entry per AI that is set up, keyed `claude`, `chatgpt`, `antigravity`, `grok`. An AI that is left out is simply missing.
- `ok`: whether this round's read worked. When it is `false`, `error` says why and `windows` holds the last good numbers.
- `plan`: the plan name, when the AI reports one.
- `windows[]`: one per limit. `kind` is `session` (5-hour), `weekly` or `other`; `label` is shown as is; `used` is the percent used (0 to 100); `resetsAt` is the reset time in UTC, when known.

The Worker adds `receivedAt` and serves the latest body at `/usage.json`.

## Logs

- Linux: `journalctl -u tokentank -f`
- macOS: `tail -f ~/Library/Logs/tokentank.log`

The service writes a line when it starts, whenever an AI's status or the push result changes, at least once an hour, and when it backs off or asks Claude Code to refresh its login.
Lines contain percentages and short error messages, never tokens: anything that looks like a token or an email address is replaced before it is written.

## Known issues

- **Undocumented endpoints.** None of these usage endpoints is officially documented, and they can change or break with any update of the AI tools.
  Grok's `_x.ai/billing` is an internal method and is the most likely to change.
- **Claude rate limits.** The Claude usage endpoint often answers 429 when it is read every minute.
  The collector then pauses Claude for 5 minutes, so Claude's numbers can be a few minutes old.
- **Claude login refresh.** The `claude mcp get` refresh has not yet been seen running for real: where Claude Code is also used on the same computer, it refreshes its own login first.
  If Claude shows "login expired", run `claude` once on that computer.
- **One collector per Worker.** The Worker accepts only the first push key it saw. See "wrong key" in [docs/SETUP.md](../docs/SETUP.md).
- **Linux desktop and agy.** The systemd service can't reach a desktop keyring.
  If agy is left out on a Linux PC although you are signed in, sign in to agy once from an SSH session, so it keeps its login in a file (untested).
- **macOS (untested):**
  - The first read of the Claude Code login may show a Keychain prompt naming `security`. Click **Always Allow**.
  - If you set `CLAUDE_CONFIG_DIR`, Claude Code uses a differently named Keychain item, which the collector doesn't look for.
  - The LaunchAgent runs only while you are logged in, and nothing is read while the Mac sleeps.
  - Python from python.org may lack CA certificates; the collector then uses `/etc/ssl/cert.pem`.
- **Windows** isn't supported. Use a Linux server (see [docs/SETUP.md](../docs/SETUP.md)).

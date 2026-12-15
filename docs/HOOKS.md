# Session states: Working, Needs you, Done

The widget can show what each AI is doing right now.
A lightning bolt means a session is working.
A bell (and a dark band) means a session is waiting for your answer or approval.
A tick means a session just finished.

These come from two places:

- **Hooks in the coding tools** (Claude Code, Codex, Grok Build, Antigravity CLI).
  Each tool runs `collector/hook.py` at key moments, and the script tells your Worker the new state.
  This gives Needs you, Working and Done, with a count of sessions.
- **The usage counters** the collector already reads.
  When an AI's usage goes up between two readings, the Worker marks it Working for 10 minutes.
  This also catches use on a phone, a website or a desktop app, with no session count.

The phone apps and websites can't report Needs you or Done: nothing outside them can see their chats.

## What the hook sends

Only the AI's name, a scrambled session number and the state.
Never any chat text.
The script prints nothing, makes the tool wait for no more than a moment, and always exits without an error, so it can't break your tool.

## How long each state lasts

| State | Set by | Clears |
|---|---|---|
| Needs you | a question or an approval request | the next event of that session, or after 1 hour |
| Working | a prompt, a tool run, or usage going up | Done or Needs you, or 10 minutes after the last sign of work |
| Done | the end of a turn | the next prompt, or after 10 minutes |

On the widget, Needs you outranks Working, and Done can show beside either.

Some limits, because no tool reports these moments:

- After you approve a command, Needs you stays until that command finishes.
- If a session waits for you while another of its tools or helper agents is still running, that one's next event turns it back to Working.
- A session that is killed (a closed laptop, a lost connection) can't say goodbye: its last state clears by the times above.
- A single tool run or model call longer than 10 minutes can stop showing as Working until its next event.

If the Worker can't be reached, the script tries again for about 20 seconds in the background, then drops that event and notes why (see [When a state doesn't show](#when-a-state-doesnt-show)).

## Setting it up

The installers copy `hook.py` next to the collector:

- Linux: `/opt/tokentank/hook.py`
- Mac: `~/Library/Application Support/tokentank/hook.py`

The examples below use the Linux path.
On a Mac, use the Mac path in quotes, because it has a space in it.
Inside JSON those quotes need a backslash:

```json
"command": "python3 \"$HOME/Library/Application Support/tokentank/hook.py\" claude working 2>/dev/null || true"
```

Keep `2>/dev/null || true` at the end of every command.
If `hook.py` is ever gone, Python stops with exit code 2, and Claude Code, Codex and Grok Build read 2 as "block this": every prompt and tool run would be refused.

Add the hooks next to any hooks you already have: don't replace them.
If a settings file already has a `hooks` part, add these events inside it.
Each tool's hook format can change between versions, so check its docs if one doesn't fire.

### What each tool can report

| Tool | Checked on | Working | Needs you | Done | Session end |
|---|---|---|---|---|---|
| Claude Code | 2.1.347 | yes | yes | yes | yes |
| Codex | 0.177.4 | yes | approvals only (not tried live) | yes | yes, when its background server closes the session |
| Grok Build | 1.0.112 | yes | yes (not tried live) | yes | yes |
| Antigravity CLI | 1.5.31 | yes | no event for it | yes | no event for it |

"Not tried live" means the event is in the tool's own docs and a made-up event reached the Worker, but no real approval prompt was used to test it.

### Claude Code

In `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude working 2>/dev/null || true" }] }],
    "PreToolUse": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude working 2>/dev/null || true" }] }],
    "PostToolUse": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude working 2>/dev/null || true" }] }],
    "Notification": [{ "matcher": "permission_prompt|elicitation_dialog|elicitation_url_dialog", "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude needs 2>/dev/null || true" }] }],
    "Stop": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude done 2>/dev/null || true" }] }],
    "StopFailure": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude done 2>/dev/null || true" }] }],
    "Interrupt": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude done 2>/dev/null || true" }] }],
    "SessionEnd": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py claude end 2>/dev/null || true" }] }]
  }
}
```

Type `/hooks` in Claude Code to check they're loaded.
Sessions that are already open pick them up too.
Needs you arrives about 6 seconds after the question appears, and only if you aren't typing.
`Interrupt` (you pressed Esc) needs Claude Code 2.1.335 or newer.
These also work for Claude Code inside the Claude desktop app.

### Codex

In `~/.codex/hooks.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt working 2>/dev/null || true" }] }],
    "PreToolUse": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt working 2>/dev/null || true" }] }],
    "PostToolUse": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt working 2>/dev/null || true" }] }],
    "PermissionRequest": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt needs 2>/dev/null || true" }] }],
    "Stop": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt done 2>/dev/null || true" }] }],
    "Interrupt": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt done 2>/dev/null || true" }] }],
    "SessionEnd": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py chatgpt end 2>/dev/null || true" }] }]
  }
}
```

Codex skips new hooks until you trust them.
Start `codex`: it says the hooks need review, and you can look at them and trust them there, or later with `/hooks`.
Do this again whenever you change a hook.

`PermissionRequest` fires when Codex asks for approval.
Codex has no hook for a plain question in its reply: that turn shows as Done.

Codex can keep a session open in its background server after you close the window, so its session end can come later.

Don't use Codex's `notify` setting for this.
It only reports the end of a turn, and it also fires for a hidden helper session, so one chat counts as two.
If you already have a `notify` command, leave it as it is: these hooks work next to it.

### Grok Build

In `~/.grok/hooks/tokentank.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok working 2>/dev/null || true" }] }],
    "PreToolUse": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok working 2>/dev/null || true" }] }],
    "PostToolUse": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok working 2>/dev/null || true" }] }],
    "Notification": [{ "matcher": "permission_prompt|elicitation_dialog", "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok needs 2>/dev/null || true" }] }],
    "Stop": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok done 2>/dev/null || true" }] }],
    "StopFailure": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok done 2>/dev/null || true" }] }],
    "StopCancelled": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok done 2>/dev/null || true" }] }],
    "SessionEnd": [{ "hooks": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py grok end 2>/dev/null || true" }] }]
  }
}
```

Keep the `matcher` on `Notification`.
Without it, Grok's "waiting for your next prompt" notice would show as Needs you.

Run `grok inspect` to check they're loaded.
Grok runs your own hooks only in folders you trust, so it may ask you to trust a folder the first time (or type `/hooks-trust`).

Grok Build also runs Claude Code's hooks.
The script notices when Grok is the one calling it and counts the event as Grok, so having both is fine.

### Antigravity CLI

In `~/.gemini/config/hooks.json` (the format is different: a name first, then its events):

```json
{
  "tokentank": {
    "PreInvocation": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py antigravity working 2>/dev/null || true" }],
    "Stop": [{ "type": "command", "command": "python3 /opt/tokentank/hook.py antigravity done 2>/dev/null || true" }]
  }
}
```

Type `/hooks` in Antigravity CLI to check they're loaded.
`PreInvocation` runs before every model call, so it also covers the time between tools.
Don't add `PreToolUse`: Antigravity reads that hook's answer as a permission decision, and no answer counts as "allow".

Antigravity has no hook for waiting for your input, so it can't report Needs you.
It has no hook for the end of a session either: Done clears by itself after 10 minutes.

## Testing without using tokens

Send a test event and look for it in your Worker's `/usage.json` under `sessions`:

```bash
echo '{"session_id":"test"}' | python3 /opt/tokentank/hook.py claude needs
curl -s https://tokentank.YOUR-SUBDOMAIN.workers.dev/usage.json
echo '{"session_id":"test"}' | python3 /opt/tokentank/hook.py claude end
```

## When a state doesn't show

The hooks stay silent in your AI tools, so the script keeps its newest problem in a small file:

```bash
cat ~/.cache/tokentank/last-error
```

No such file means nothing has gone wrong yet.
The line starts with the date and time, then the event and the reason. It never holds your key or any chat text.
It stays until the next problem replaces it, so check the time: an old line can be a short network problem that is long over.

| It says | Do this |
|---|---|
| `HTTP 403 {"error":"wrong key"}` | Reset the key as described under "wrong key" in [SETUP.md](SETUP.md). |
| `could not reach the Worker` | Check the internet connection and the Worker's address in the collector's `config.env`. |
| `no settings found` or `No such file or directory` | Run the installer again. |
| `the tool sent no session id` | The tool's hook format changed: check its hooks docs. |

If there is no problem noted and still no state, the tool isn't running the hook: check `/hooks` in the tool (Codex must trust it first).

## Removing the hooks

Delete the Token Tank entries (the ones that run `hook.py`) from the settings files above, and leave the rest.
For Grok Build, delete `~/.grok/hooks/tokentank.json`.
Do this before or after you uninstall the collector: with `|| true` at the end, leftover hooks do nothing.

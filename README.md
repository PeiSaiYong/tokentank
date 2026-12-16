# Token Tank

See how much of your AI plans is left, and when each limit resets, on your iPhone Home Screen.

**Version 1.1.3** · [What's new](CHANGELOG.md) · [Gallery: every look, state and size](docs/GALLERY.md)

<p>
<img src="docs/images/widgets-light.png" alt="The widget in small, medium and large sizes" width="49%">
<img src="docs/images/widgets-dark.png" alt="The same widget sizes in dark mode" width="49%">
</p>

It covers four AI tools: **Antigravity**, **ChatGPT** (through Codex), **Claude** (through Claude Code) and **Grok** (through Grok Build).
You can use any of them, you don't need all four.

Each AI gets a bar in its brand colours that works like a fuel gauge: it starts full and drains as you use your plan.
Next to it you see the percent left and the day and time the weekly limit resets.
Plans that have a 5-hour limit show that too.

Each AI also has its own Tank: a little pixel fuel can in that AI's colours.
Its face shows what that AI is doing right now, with no words:
alert when a session is waiting for your answer (the whole row also turns into a dark band), busy while one is working, happy when one has just finished, and resting when nothing is going on.
The number next to Tank is how many sessions are in that state, and a tick with a number shows sessions that just finished while others are still going.
See [docs/HOOKS.md](docs/HOOKS.md).

Tap the small or medium widget to refresh it.
The numbers, bars and Tanks spring back in with a little bounce, and every Tank shuffles its feet.

The medium and large widgets show when your server last read the usage: a small grey cloud with a tick and the time.
After 30 minutes it becomes a red cloud with a warning, so you can tell at a glance when the numbers are stuck.

<img src="docs/images/tank-poses.png" alt="One Tank per AI, and Tank's four faces" width="60%">

## Choose your look

Prefer plain icons, or no colour at all? Two lines near the top of `widget/widget.js` set the look:

```js
const PIXEL = true;    // true: each AI shows its state with its own little pixel Tank. false: plain icons (a bell, a lightning bolt, a tick).
const COLOUR = true;   // true: each AI in its brand colours. false: black and white only.
```

Change them before you add the widget (see [docs/SETUP.md](docs/SETUP.md), Part 4).

<img src="docs/images/looks.png" alt="The medium widget in all four looks: pixel Tanks or plain icons, in colour or black and white" width="100%">

The [gallery](docs/GALLERY.md) shows every look in every state and size, in light and dark mode.

The live web page shows every limit of every plan, with a countdown to each reset:

<p>
<img src="docs/images/live-page-light.png" alt="The live web page" width="32%">
<img src="docs/images/live-page-dark.png" alt="The live web page in dark mode" width="32%">
</p>

All screenshots show the same sample numbers at the same moment.
In the widget screenshots, Claude has a session waiting for your answer and one that just finished, ChatGPT has two sessions working, and Antigravity and Grok are resting.

> **Unofficial project.**
> Not made by, or affiliated with, Anthropic, OpenAI, Google or xAI.
> The product names are only used to say which tool a number belongs to.

## How it works

```mermaid
flowchart LR
    A["Your Mac, Linux PC or cloud server<br/>(logged in to your AI tools)"] -- "every 60 s:<br/>% used + reset times" --> B["Your Cloudflare Worker<br/>(free)"]
    B --> C["Live web page<br/>(updates every few seconds)"]
    B --> D["iPhone widget<br/>(Claude app)"]
```

1. **Collector** (`collector/`): a small Python program that runs on your own Mac or Linux PC, or on a cloud server.
   Every 60 seconds it asks each AI tool for your account's usage, using the logins of the command-line tools on that computer.
   It only reads usage, it never sends a prompt, so it doesn't use up your limits.
2. **Worker** (`worker/`): a tiny Cloudflare Worker that stores the latest numbers.
   It also serves a live page that refreshes every few seconds.
3. **Widget** (`widget/`): a Home Screen widget for the Claude iPhone app that reads your Worker.
   iOS decides when widgets refresh, usually every 15 to 60 minutes.
   For a truly live view, add the Worker's page to your Home Screen from Safari.

## What you need

- A computer to run the collector, either:
  - **your own Mac or Linux PC** (free, updates only while it's on and awake), or
  - **a cloud server** (a few dollars a month, updates all the time).
- A free Cloudflare account.
- Paid plans for the AI tools you want to track, plus their command-line tools: Claude Code, Codex, Antigravity CLI (`agy`), Grok Build (`grok`).
- An iPhone with iOS 26.4 or later and the newest Claude app (for the widget).

## Set it up

Follow **[docs/SETUP.md](docs/SETUP.md)**.
It is written step by step for beginners.

If you use Claude Code, the guide starts with a prompt you can copy and paste, so Claude Code does most of the setup for you.

## Everyone hosts their own

There is no shared server.
Each person runs their own collector (on their own computer or server), logged in to their own accounts, and their own Worker.
Nobody else can see your logins.
Your usage numbers are only visible to people who know your Worker's address.

## Important caveats

- The collector reads usage through endpoints that these companies do not officially document.
  They can change or break at any time.
- Automated use of your login may go against a service's terms.
  Read the terms of the services you use, and use this at your own risk.
- If you use a cloud server, it holds logins to your AI accounts.
  Keep it updated and don't share access to it.
- This is a practical warning, not legal advice.

## Licence

MIT, see [LICENSE](LICENSE).

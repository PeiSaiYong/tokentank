# Setup guide

This guide takes you from nothing to a working widget.
It takes about 20 to 45 minutes.
You don't need to be a developer: you will copy and paste commands.

There are four parts:

1. Make your Cloudflare Worker (where the numbers are stored).
2. Choose where the collector runs: your own computer, or a cloud server.
3. Install the collector there.
4. Add the widget to your iPhone.

Wherever you see `YOUR-SUBDOMAIN`, use your own Cloudflare workers.dev subdomain.

---

## The easy way: let Claude Code set it up

If you have Claude Code, it can do most of this guide for you.

1. Download this repository onto the computer where the collector will run (your Mac, Linux PC or cloud server).
   On GitHub, click the green **Code** button and copy the address, then run `git clone PASTE-THE-ADDRESS-HERE tokentank` and `cd tokentank`.
2. Start Claude Code in that folder: type `claude` and press Enter.
3. Copy everything in the box below, paste it into Claude Code, and press Enter.
4. Answer its questions and approve the commands it asks to run.
   It will stop and tell you when you need to sign in to something yourself.

```text
I want to set up Token Tank from this repository. First read README.md and docs/SETUP.md.

1. Check which of these tools are installed and logged in on this computer: claude, codex, agy, grok. List them for me. For any I want but don't have yet, show me the install and login commands from docs/SETUP.md and wait while I do it.
2. Cloudflare Worker: ask me if I already have a Worker address. If not, and this computer has a web browser, deploy it for me as in Part 1 of docs/SETUP.md (wrangler login, d1 create, put the database_id into worker/wrangler.toml, run schema.sql, deploy) and tell me the address. If this computer has no browser (a server), tell me to do Part 1 on my own computer and give you the address.
3. Run "python3 collector/collector.py --once --dry-run" and show me only the percentages and reset times it prints.
4. Install the collector with the right script for this computer (bash collector/install-macos.sh on a Mac, sudo bash collector/install.sh on Linux), using my Worker address. Confirm it is running and that my Worker address followed by /usage.json shows my numbers.
5. Edit widget/widget.js and widget/widget.json to use my Worker address, and remove the AI tools I don't use from the SV list in widget.js. Ask me which look I want (PIXEL and COLOUR under YOUR LOOK at the top of widget.js, shown in docs/GALLERY.md) and set it. Tell me where these two files are, so I can attach them in the Claude iPhone app.

Rules:
- Never print, log, copy or send any token, key, cookie or password.
- Never send a prompt to claude, codex, agy or grok: only read usage.
- Ask me before installing anything that is not in docs/SETUP.md.
```

When it's done, go to Part 4 to add the widget to your iPhone.

If you'd rather do it yourself, follow the parts below.

---

## Part 1: Make your Cloudflare Worker

Do this part on your own computer (Mac, Windows or Linux), because it opens a browser to sign in.

1. Make a free account at [cloudflare.com](https://dash.cloudflare.com/sign-up) if you don't have one.
2. Install [Node.js](https://nodejs.org) (the LTS version).
3. Download this repository: click the green **Code** button on GitHub, then **Download ZIP**, and unzip it.
4. Open a terminal in the `worker` folder of the download.
   On a Mac: open Terminal, type `cd ` (with a space), drag the `worker` folder into the window, and press Enter.
5. Sign in to Cloudflare:

   ```bash
   npx wrangler login
   ```

   A browser window opens.
   Click **Allow**.
6. Create the small database:

   ```bash
   npx wrangler d1 create tokentank
   ```

   It prints a `database_id` (a long code with dashes).
   Open `wrangler.toml` in a text editor and paste that code in place of `PASTE-YOUR-DATABASE-ID-HERE`.
   Save the file.
7. Create the table:

   ```bash
   npx wrangler d1 execute tokentank --remote --file=schema.sql
   ```

8. Put the Worker online:

   ```bash
   npx wrangler deploy
   ```

   At the end it prints your Worker's address, like `https://tokentank.YOUR-SUBDOMAIN.workers.dev`.
   Write it down: you need it in Part 3 and Part 4.
9. Open that address in your browser.
   You should see a page called **Token Tank** that says **Waiting for your server**.

---

## Part 2: Choose where the collector runs

The collector checks your usage every 60 seconds.
It needs a computer that is logged in to the AI tools you use.

| | Your own computer | A cloud server |
|---|---|---|
| Cost | Free | A few dollars a month |
| Logins | Uses the ones you already have | You log in once more, on the server |
| Updates | Only while the computer is on and awake | All the time |
| Works on | Mac, Linux | Any Ubuntu server |

If you already use Claude Code, Codex, Antigravity or Grok Build on your Mac, start with **your own computer**.
You can move to a cloud server later if you want updates while your Mac sleeps.

On Windows, use a cloud server: the collector doesn't run on Windows directly.

Then follow **Part 3A** (Mac), **Part 3B** (Linux PC) or **Part 3C** (cloud server).

---

## Part 3A: On your Mac

1. Make sure the tools you want are installed and logged in.
   For each one you use, open Terminal and run it once:
   - Claude: `claude` (log in if asked, then type `/exit`)
   - ChatGPT: `codex login`
   - Antigravity: `agy` (sign in if asked, then type `/exit`)
   - Grok: `grok login`

   If one isn't installed yet, see "Install the AI tools" at the end of this guide.
2. Open Terminal in the folder you downloaded in Part 1 (the one that holds `collector`, `worker` and `widget`).
3. Check that the collector can read your usage, without sending anything:

   ```bash
   python3 collector/collector.py --once --dry-run
   ```

   It prints the percent used and reset time for each tool it found.
   macOS may ask whether Python can use a saved login from your Keychain.
   Click **Allow** (or **Always Allow** so it doesn't ask again).
4. Install it, giving it your Worker's address from Part 1:

   ```bash
   bash collector/install-macos.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev
   ```

   It starts now, and again each time you log in to your Mac.
5. Open your Worker's address in a browser.
   Within a minute you should see your real numbers.

To see what it's doing: `tail -f ~/Library/Logs/tokentank.log` (press Ctrl+C to stop watching).

---

## Part 3B: On your Linux PC

1. Make sure the tools you want are installed and logged in, as your normal user (see "Install the AI tools" at the end).
2. Download this repository and open a terminal in it.
   On GitHub, click the green **Code** button and copy the address it shows.
   Then run these, pasting that address in place of `PASTE-THE-ADDRESS-HERE`:

   ```bash
   git clone PASTE-THE-ADDRESS-HERE tokentank
   cd tokentank
   ```

3. Check that the collector can read your usage, without sending anything:

   ```bash
   python3 collector/collector.py --once --dry-run
   ```

4. Install it, giving it your Worker's address from Part 1:

   ```bash
   sudo bash collector/install.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev
   ```

   It runs as your user, so it uses your logins, and starts again after a reboot.
5. Check that it runs:

   ```bash
   systemctl status tokentank
   ```

   You want to see **active (running)**.
   Press `q` to leave that screen.

---

## Part 3C: On a cloud server

Any small Ubuntu server works, from any cloud provider (for example DigitalOcean, Hetzner, Vultr, Linode or AWS Lightsail).

### Create the server

1. Sign up with a cloud provider and create a new server.
   Providers call it a server, an instance, a VPS or a droplet.
2. Pick **Ubuntu** (the newest LTS), the smallest size, and a region near you.
3. Set a strong root password (or an SSH key if you know how), and create the server.

### Open the server's terminal

1. Open your server's page on the provider's website.
2. Click its browser terminal, usually called **Console**, **Web Console** or **Launch console**.
   A black terminal opens in your browser, showing a line that ends with `#`.
   (If you know SSH, you can also connect from your own computer with `ssh root@YOUR-SERVER-ADDRESS`.)

Every command below goes into this terminal.
Paste it and press Enter.

### Update the server

```bash
apt update && apt upgrade -y
```

If a blue box asks a question, press Enter to accept the default.
Then restart the server:

```bash
reboot
```

Wait one minute, then close the console and open it again.

### Log in to your AI tools on the server

Install and log in to each tool you use (see "Install the AI tools" below, and use the **server** login commands).
The logins show a link that you open on your phone or computer.
You never paste a password into the terminal.

### Install the collector

On GitHub, click the green **Code** button and copy this repository's address.
Then run these, pasting that address in place of `PASTE-THE-ADDRESS-HERE`:

```bash
apt install -y git
git clone PASTE-THE-ADDRESS-HERE tokentank
cd tokentank
python3 collector/collector.py --once --dry-run
bash collector/install.sh https://tokentank.YOUR-SUBDOMAIN.workers.dev
systemctl status tokentank
```

The dry run prints your usage without sending it.
After the install, `systemctl status` should show **active (running)**.
Press `q` to leave that screen.
Then open your Worker's address in a browser: within a minute you should see your real numbers.

---

## Part 4: Add the widget to your iPhone

You need iOS 26.4 or later and the newest Claude app.

1. Open `widget/widget.js` in a text editor.
   Near the top, change `https://tokentank.YOUR-SUBDOMAIN.workers.dev/usage.json` to your Worker's address, ending in `/usage.json`.
2. Open `widget/widget.json` and change `tokentank.YOUR-SUBDOMAIN.workers.dev` to your Worker's host name (no `https://`, no `/usage.json`).
3. Optional: if you don't use one of the AI tools, delete its line from the `SV` list near the top of `widget.js`.
   Optional: choose your look with the two lines under `YOUR LOOK` near the top of `widget.js`.
   `PIXEL = false` shows plain icons (a bell, a lightning bolt, a tick) instead of the pixel Tanks, and `COLOUR = false` makes the widget black and white.
   The README shows all four looks.
4. In the Claude app on your iPhone, start a new chat, attach both files, and ask:

   > Make me a Home Screen widget from these two files.

5. When it's ready, touch and hold your Home Screen, tap **Edit**, then **Add Widget**, choose **Claude**, and pick this widget.
6. If the widget asks for permission to reach your Worker, tap **Allow**.

**For a live view**, open your Worker's address in Safari, tap **Share**, then **Add to Home Screen**.
That page refreshes every few seconds.

---

## Install the AI tools

Only install the ones you have a plan for.
Commands marked **server** are for a computer without a browser (like a cloud server).

**Claude Code**

```bash
curl -fsSL https://claude.ai/install.sh | bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
claude
```

Choose to log in with your Claude account.
On a server, it shows a link: open it, sign in, and paste the code back.
Then type `/exit`.

**Codex (for ChatGPT)**

Needs Node.js.
On an Ubuntu server, install it with:

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt install -y nodejs
```

Then:

```bash
npm install -g @openai/codex
codex login
```

**Server:** first turn on **Device code authorization** in ChatGPT (**Settings**, then **Security**), then use `codex login --device-auth` instead, open the link, and enter the code.

**Antigravity CLI**

```bash
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy
```

Sign in with your Google account.
On a server, it prints a link: open it, sign in, and paste the code back.
Then type `/exit`.

**Grok Build**

```bash
curl -fsSL https://x.ai/cli/install.sh | bash
grok login
```

**Server:** use `grok login --device-auth` instead, open the link, and enter the code.

---

## Troubleshooting

**The page or widget says "Waiting for your server".**
On Linux, run `systemctl status tokentank` and, if it isn't **active (running)**, `journalctl -u tokentank -n 50`.
On a Mac, run `tail -n 50 ~/Library/Logs/tokentank.log`.

**The numbers stop while my Mac sleeps.**
That's expected when the collector runs on your Mac.
The widget's large size shows how old the numbers are.
Use a cloud server (Part 3C) for updates around the clock.

**One AI says it can't read usage.**
Its login probably expired.
Log in to that tool again, then restart the collector: `sudo systemctl restart tokentank` on Linux, or run the Mac install command again.

**The collector's log says "wrong key".**
Your Worker remembers a different push key, for example after you moved the collector to another computer.
On your computer, in the `worker` folder, run:

```bash
npx wrangler d1 execute tokentank --remote --command "DELETE FROM kv WHERE k = 'keyhash'"
```

The next push registers the new key.
Only run one collector per Worker.

**The widget on my phone still shows an old version.**
Open the Claude app, open the widget's chat, and tap **Update** on its card if you see one.
If that doesn't help, remove the widget from your Home Screen and add it again.

**Commands say "command not found".**
Run `source ~/.bashrc` (Linux) or open a new Terminal window (Mac) and try again.

## Remove it

- Mac: `bash collector/uninstall-macos.sh`
- Linux or server: `sudo bash collector/uninstall.sh`
- Worker: in the `worker` folder, `npx wrangler delete`

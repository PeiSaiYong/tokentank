#!/usr/bin/env python3
"""Token Tank collector.

Every 60 seconds it reads how much of each AI plan limit you have used (percent
used and reset time of each limit window) for Claude Code, Codex (ChatGPT),
Antigravity and Grok Build, and POSTs it to your own Cloudflare Worker.

It only reads usage. It never sends a prompt to a model, never prints or logs a
token, and never writes or copies a login. When a login needs refreshing, the
tool's own CLI does it (see each reader below).

An AI whose CLI is not installed, or not logged in, is left out.

Python 3.8+ standard library only. Linux and macOS.

Usage:
  collector.py                 run forever (the systemd service / launchd agent)
  collector.py --once          one round: read, push, print what was read
  collector.py --dry-run       one round: read and print only, push nothing

Settings (environment variables win over the file):
  TOKENTANK_URL       your Worker's address, e.g. https://tokentank.YOUR-SUBDOMAIN.workers.dev
  TOKENTANK_KEY_FILE  file holding the push key
  read from config.env in /etc/tokentank (Linux) or ~/.config/tokentank (macOS),
  or the file named by TOKENTANK_CONFIG.
"""

import argparse
import concurrent.futures
import datetime as dt
import glob
import json
import os
import pwd
import re
import select
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

VERSION = "1.1.1"
USER_AGENT = f"tokentank-collector/{VERSION}"

IS_MAC = sys.platform == "darwin"

INTERVAL = 60            # seconds between rounds
SERVICE_TIMEOUT = 20     # per-AI time limit in the service
ONCE_TIMEOUT = 60        # per-AI time limit for --once / --dry-run (leaves time to answer a Keychain prompt)
BACKOFF_SECS = 300       # after a rate-limit answer (HTTP 429), leave that AI alone for 5 minutes
HEARTBEAT_SECS = 3600    # the service logs a summary when something changes, and at least this often

SERVICES = ("claude", "chatgpt", "antigravity", "grok")
NAMES = {"claude": "Claude", "chatgpt": "ChatGPT (Codex)", "antigravity": "Antigravity", "grok": "Grok"}


def _home():
    home = os.environ.get("HOME")
    if home and os.path.isdir(home):
        return home
    try:
        return pwd.getpwuid(os.getuid()).pw_dir
    except KeyError:
        return os.path.expanduser("~")


HOME = _home()

if IS_MAC:
    CONFIG_FILE = os.path.join(HOME, ".config", "tokentank", "config.env")
    DEFAULT_STATE_DIR = os.path.join(HOME, "Library", "Application Support", "tokentank")
else:
    CONFIG_FILE = "/etc/tokentank/config.env"
    DEFAULT_STATE_DIR = "/var/lib/tokentank" if os.getuid() == 0 else os.path.join(HOME, ".local", "state", "tokentank")
CONFIG_FILE = os.environ.get("TOKENTANK_CONFIG") or CONFIG_FILE
# systemd's StateDirectory= sets STATE_DIRECTORY.
STATE_DIR = (os.environ.get("STATE_DIRECTORY") or "").split(":")[0] or DEFAULT_STATE_DIR
WORK_DIR = STATE_DIR  # working folder for the CLIs; --dry-run uses a temporary one


# ----------------------------------------------------------------- helpers

_SECRET_PATTERNS = [
    (re.compile(r"(?i)bearer\s+\S+"), "Bearer <redacted>"),
    (re.compile(r"\beyJ[\w-]{6,}\.[\w-]+\.[\w-]*"), "<redacted>"),           # JWTs
    (re.compile(r"\b(?:sk|ya29|xai|rt|at)[-_.][\w.-]{16,}"), "<redacted>"),  # API keys / OAuth tokens
    (re.compile(r"\b[A-Za-z0-9_\-+/=]{40,}\b"), "<redacted>"),               # any long opaque string
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
]


def sanitize(text, limit=200):
    s = str(text)
    for pat, rep in _SECRET_PATTERNS:
        s = pat.sub(rep, s)
    s = " ".join(s.split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


_TO_JOURNAL = bool(os.environ.get("JOURNAL_STREAM"))  # journald adds its own timestamps


def log(msg):
    line = sanitize(msg, 2000)
    if not _TO_JOURNAL:
        line = time.strftime("%Y-%m-%d %H:%M:%S ") + line
    print(line, flush=True)


def utc_now():
    return dt.datetime.now(dt.timezone.utc)


def iso(value):
    """Normalise a time (ISO string, unix seconds or ms) to 'YYYY-MM-DDTHH:MM:SSZ'. None if unknown.
    Works on Python 3.8 (whose fromisoformat only takes 3 or 6 fraction digits and +HH:MM)."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, str) and re.fullmatch(r"\s*\d+(\.\d+)?\s*", value):
            value = float(value)
        if isinstance(value, (int, float)):
            ts = float(value)
            if ts > 1e12:  # milliseconds
                ts /= 1000.0
            t = dt.datetime.fromtimestamp(ts, dt.timezone.utc)
        else:
            s = str(value).strip()
            s = re.sub(r"[Zz]$", "+00:00", s)
            s = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", s)
            s = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], s, count=1)
            t = dt.datetime.fromisoformat(s)
            if t.tzinfo is None:
                t = t.replace(tzinfo=dt.timezone.utc)
        return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def pct(value):
    v = float(value)
    return round(min(100.0, max(0.0, v)), 1)


def window(kind, label, used, resets_at):
    w = {"kind": kind, "label": label, "used": pct(used)}
    r = iso(resets_at)
    if r:
        w["resetsAt"] = r
    return w


def duration_window_name(mins):
    """(kind, label) for a window length in minutes."""
    if mins is None:
        return "other", "Limit"
    mins = int(mins)
    if mins == 300:
        return "session", "5-hour"
    if mins == 10080:
        return "weekly", "Weekly"
    if mins % 1440 == 0:
        return "other", f"{mins // 1440}-day"
    if mins % 60 == 0:
        return "other", f"{mins // 60}-hour"
    return "other", f"{mins}-minute"


_RATE_LIMIT_RE = re.compile(
    r"\b429\b|too many requests|rate[- ]?limited|rate limit (?:exceeded|reached|error)|resource[_ ]exhausted",
    re.I,
)


class ServiceError(Exception):
    """Reading one AI failed. Reported in the push as ok: false, with the last good numbers."""

    def __init__(self, msg, rate_limited=False):
        super().__init__(msg)
        self.rate_limited = rate_limited or bool(_RATE_LIMIT_RE.search(str(msg)))


class NotSetUp(Exception):
    """The AI's CLI is not installed or not logged in: leave it out of the push."""


def _search_path():
    """PATH for the CLIs. Services start with a bare PATH, so add the usual install places."""
    dirs = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d]
    h = HOME
    dirs += [os.path.join(h, ".local", "bin"), os.path.join(h, "bin"), os.path.join(h, ".npm-global", "bin"),
             os.path.join(h, ".bun", "bin"), os.path.join(h, ".volta", "bin"), os.path.join(h, ".grok", "bin")]
    dirs += sorted(glob.glob(os.path.join(h, ".nvm", "versions", "node", "*", "bin")), reverse=True)
    if IS_MAC:
        dirs += ["/opt/homebrew/bin", "/opt/homebrew/sbin"]
    dirs += ["/usr/local/bin", "/usr/bin", "/bin", "/usr/local/sbin", "/usr/sbin", "/sbin"]
    out = []
    for d in dirs:
        if d not in out and os.path.isabs(d) and os.path.isdir(d):
            out.append(d)
    return os.pathsep.join(out)


CHILD_PATH = _search_path()

# Passed through to the CLIs if set. Everything else (and any token in the environment) stays out.
_PASS_ENV = ("USER", "LOGNAME", "TMPDIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
             "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "SSL_CERT_FILE",
             "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy")


def child_env(extra=None):
    """Small environment for the CLIs. HOME must be the home of the user who logged in to them:
    every CLI finds its login (and writes its refreshed login) under HOME."""
    env = {"HOME": HOME, "PATH": CHILD_PATH, "LANG": "C.UTF-8", "NO_COLOR": "1", "TERM": "dumb"}
    for k in _PASS_ENV:
        if os.environ.get(k):
            env[k] = os.environ[k]
    env.update(extra or {})
    return env


def which(name):
    path = shutil.which(name, path=CHILD_PATH)
    if not path:
        raise NotSetUp(f"`{name}` is not installed (not found on PATH)")
    return path


def time_left(deadline):
    return max(1.0, deadline - time.monotonic())


_children = set()
_children_lock = threading.Lock()


def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(2)
        except subprocess.TimeoutExpired:
            pass


def run_cli(args, timeout, extra_env=None):
    """Run a CLI to completion in its own process group. Returns (exit code, stdout, stderr).
    The output stays in memory: callers only parse it or log a sanitized excerpt."""
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            cwd=WORK_DIR, env=child_env(extra_env), start_new_session=True)
    with _children_lock:
        _children.add(proc)
    try:
        out, err = proc.communicate(timeout=max(1.0, timeout))
        return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        raise ServiceError(f"`{os.path.basename(args[0])}` timed out")
    finally:
        _kill_group(proc)
        with _children_lock:
            _children.discard(proc)


class StdioRpc:
    """Minimal newline-delimited JSON-RPC client for a CLI's stdio server."""

    def __init__(self, args, deadline, jsonrpc_field=True):
        self.deadline = deadline
        self.jsonrpc_field = jsonrpc_field
        self.next_id = 1
        self.buf = b""
        self.name = os.path.basename(args[0])
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, cwd=WORK_DIR, env=child_env(),
                                     start_new_session=True)
        with _children_lock:
            _children.add(self.proc)

    def _send(self, obj):
        if self.jsonrpc_field:
            obj = dict(jsonrpc="2.0", **obj)
        try:
            self.proc.stdin.write((json.dumps(obj) + "\n").encode())
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            raise ServiceError(f"{self.name} exited early")

    def notify(self, method, params=None):
        msg = {"method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)

    def request(self, method, params):
        rid = self.next_id
        self.next_id += 1
        self._send({"id": rid, "method": method, "params": params})
        fd = self.proc.stdout.fileno()
        while True:
            left = self.deadline - time.monotonic()
            if left <= 0:
                raise ServiceError(f"{self.name}: {method} timed out")
            ready, _, _ = select.select([fd], [], [], min(left, 1.0))
            if not ready:
                if self.proc.poll() is not None:
                    raise ServiceError(f"{self.name} exited (code {self.proc.returncode})")
                continue
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                raise ServiceError(f"{self.name} closed its output")
            self.buf += chunk
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("id") == rid and ("result" in msg or "error" in msg):
                    if "error" in msg:
                        err = msg.get("error") or {}
                        if isinstance(err, dict):
                            detail = err.get("message") or ""
                            if isinstance(err.get("data"), str):
                                detail = f"{detail} ({err['data']})" if detail else err["data"]
                        else:
                            detail = str(err)
                        raise ServiceError(f"{method}: {detail or err}")
                    return msg.get("result")
                if "method" in msg and "id" in msg:
                    # A request from the server (e.g. a permission prompt). We never accept any.
                    self._send({"id": msg["id"], "error": {"code": -32601, "message": "not supported by tokentank"}})

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        _kill_group(self.proc)
        with _children_lock:
            _children.discard(self.proc)


def _ssl_context():
    ctx = ssl.create_default_context()
    # python.org builds on macOS ship without CA certificates until "Install Certificates" is run.
    # macOS always has /etc/ssl/cert.pem, so fall back to it.
    if IS_MAC and not ctx.get_ca_certs() and os.path.exists("/etc/ssl/cert.pem"):
        cafile = ssl.get_default_verify_paths().cafile
        if not cafile or not os.path.exists(cafile):
            ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


SSL_CONTEXT = _ssl_context()


def http_json(url, headers, timeout, data=None):
    """GET (or POST when data is given). Returns (status, parsed JSON or None)."""
    req = urllib.request.Request(url, data=data, headers=dict({"User-Agent": USER_AGENT,
                                                               "Accept": "application/json"}, **headers))
    try:
        with urllib.request.urlopen(req, timeout=max(1.0, timeout), context=SSL_CONTEXT) as resp:
            body = resp.read()
            status = resp.status
    except urllib.error.HTTPError as e:
        body = e.read() if e.fp else b""
        status = e.code
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ServiceError(f"network error: {getattr(e, 'reason', e)}")
    try:
        return status, json.loads(body.decode("utf-8", "replace")) if body else None
    except ValueError:
        return status, None


# ----------------------------------------------------------------- Claude Code

CLAUDE_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
CLAUDE_KEYCHAIN_SERVICE = "Claude Code-credentials"
CLAUDE_REFRESH_MIN_GAP = 120  # seconds between attempts to have Claude Code refresh its login

_claude_last_refresh = None  # monotonic time of the last refresh attempt
_claude_refresh_lock = threading.Lock()


def _claude_creds_file():
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude")
    return os.path.join(base, ".credentials.json")


def _claude_keychain(deadline):
    """macOS: Claude Code keeps its login in the login Keychain. Read it with `security`.
    The secret is only held in memory; it is never printed or written anywhere."""
    try:
        p = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", CLAUDE_KEYCHAIN_SERVICE, "-w"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           cwd=WORK_DIR, env=child_env(), timeout=time_left(deadline))
    except subprocess.TimeoutExpired:
        raise ServiceError("timed out reading the Claude Code login from the Keychain (answer the Keychain prompt)")
    except OSError:
        return None
    if p.returncode == 44:  # errSecItemNotFound
        return None
    if p.returncode != 0:
        raise ServiceError(f"the Keychain did not give out the Claude Code login (security exit {p.returncode}); "
                           "allow it when macOS asks")
    raw = p.stdout.decode("utf-8", "replace").strip()
    try:
        data = json.loads(raw)
    except ValueError:
        try:
            data = json.loads(bytes.fromhex(raw).decode("utf-8"))  # `security -w` prints hex for non-text data
        except ValueError:
            raise ServiceError("could not parse the Claude Code login from the Keychain")
    return data if isinstance(data, dict) else None


def _claude_oauth(deadline):
    data = _claude_keychain(deadline) if IS_MAC else None
    if data is None:
        try:
            with open(_claude_creds_file()) as f:
                data = json.load(f)
        except FileNotFoundError:
            data = None
        except (ValueError, OSError):
            raise ServiceError("could not read the Claude Code login file")
    if not isinstance(data, dict):
        raise NotSetUp("Claude Code is not logged in")
    o = data.get("claudeAiOauth") or {}
    if not isinstance(o, dict) or not o.get("accessToken"):
        raise NotSetUp("Claude Code is not logged in with a Claude account (plan)")
    return o


def _claude_plan(o):
    tier = str(o.get("rateLimitTier") or "").lower()
    m = re.search(r"max_(\d+x)", tier)
    if m:
        return f"Max {m.group(1)}"
    sub = str(o.get("subscriptionType") or "").lower()
    return sub.replace("_", " ").title() if sub else None


def _claude_refresh(deadline, reason):
    """Ask Claude Code itself to refresh its OAuth login.

    Claude Code's refresh token is single-use: if anything else used it, Claude
    Code's own copy would stop working and you would have to log in again. So
    the collector never refreshes the login itself. Instead it runs
    `claude mcp get <unknown name>`, which makes one authenticated, non-model
    API call (listing claude.ai connectors). Before that call Claude Code checks
    its access token and refreshes it if expired, saving the new login where it
    keeps it (file or Keychain) under its own lock. No prompt is sent.
    """
    global _claude_last_refresh
    with _claude_refresh_lock:
        if _claude_last_refresh is not None and time.monotonic() - _claude_last_refresh < CLAUDE_REFRESH_MIN_GAP:
            return "throttled"
        _claude_last_refresh = time.monotonic()
    before = _claude_oauth(deadline).get("expiresAt")
    log(f"claude: {reason}; asking Claude Code to refresh its login")
    try:
        run_cli([which("claude"), "mcp", "get", "tokentank-login-check"], timeout=min(15.0, time_left(deadline)))
    except (ServiceError, NotSetUp) as e:
        log(f"claude: refresh attempt failed: {e}")
        return "failed"
    after = _claude_oauth(deadline).get("expiresAt")
    if after and after != before and after / 1000 > time.time():
        log(f"claude: login refreshed by Claude Code, new access token valid until {iso(after)}")
        return "refreshed"
    log("claude: Claude Code did not refresh the login")
    return "failed"


def read_claude(deadline):
    """GET api.anthropic.com/api/oauth/usage with Claude Code's OAuth access token."""
    which("claude")
    o = _claude_oauth(deadline)
    plan = _claude_plan(o)
    rt_exp = o.get("refreshTokenExpiresAt") or 0
    if rt_exp and rt_exp / 1000 < time.time():
        raise ServiceError("Claude login has expired; run `claude` and log in again")
    refresh = None
    exp = o.get("expiresAt") or 0
    if exp and exp / 1000 - time.time() <= 60:
        refresh = _claude_refresh(deadline, "access token expired")
        o = _claude_oauth(deadline)

    def fetch(token):
        return http_json(CLAUDE_USAGE_URL, {"Authorization": f"Bearer {token}",
                                            "anthropic-beta": "oauth-2025-04-20"},
                         timeout=time_left(deadline))

    status, body = fetch(o["accessToken"])
    if status == 401 and refresh != "refreshed":
        refresh = _claude_refresh(deadline, "usage endpoint said 401")
        if refresh == "refreshed":
            o = _claude_oauth(deadline)
            status, body = fetch(o["accessToken"])
    if status == 429:
        raise ServiceError("HTTP 429 (rate limited)", rate_limited=True)
    if status == 401:
        if refresh == "throttled":
            raise ServiceError("Claude access token expired; waiting to retry Claude Code's refresh")
        raise ServiceError("Claude login expired and Claude Code could not refresh it; run `claude` once")
    if status != 200 or not isinstance(body, dict):
        raise ServiceError(f"usage endpoint returned HTTP {status}")
    windows = _claude_windows(body)
    if not windows:
        raise ServiceError("usage response had no limit windows")
    return {"plan": plan, "windows": windows}


def _claude_scope(limit):
    scope = limit.get("scope") or {}
    if not isinstance(scope, dict):
        return None
    for key in ("model", "surface"):
        part = scope.get(key)
        if isinstance(part, dict):
            name = part.get("display_name") or part.get("id")
            if name:
                return str(name)
        elif isinstance(part, str) and part:
            return part
    return None


def _claude_windows(body):
    out = []
    limits = body.get("limits")
    if isinstance(limits, list) and limits:
        for lim in limits:
            if not isinstance(lim, dict):
                continue
            used = lim.get("percent_precise", lim.get("percent"))
            if used is None:
                continue
            kind_raw = str(lim.get("kind") or "")
            group = str(lim.get("group") or "")
            scope = _claude_scope(lim)
            if group == "session" or kind_raw == "session":
                kind, label = "session", "5-hour"
            elif group == "weekly" or kind_raw.startswith("weekly"):
                kind, label = "weekly", "Weekly"
            else:
                kind, label = "other", (kind_raw or group or "Limit").replace("_", " ").capitalize()
            if scope:
                label += f" ({scope})"
            out.append(window(kind, label, used, lim.get("resets_at")))
        return out
    # Older response shape: top-level five_hour / seven_day / seven_day_<model> objects.
    for key, val in body.items():
        if not isinstance(val, dict) or "utilization" not in val:
            continue
        used = val.get("utilization_precise", val.get("utilization"))
        if used is None:
            continue
        if key == "five_hour":
            kind, label = "session", "5-hour"
        elif key == "seven_day":
            kind, label = "weekly", "Weekly"
        elif key.startswith("seven_day_"):
            kind, label = "weekly", f"Weekly ({key[10:].replace('_', ' ').title()})"
        else:
            kind, label = "other", key.replace("_", " ").capitalize()
        out.append(window(kind, label, used, val.get("resets_at")))
    return out


# ----------------------------------------------------------------- Codex (ChatGPT plan)

def read_codex(deadline):
    """`codex app-server` (JSON-RPC over stdio, one JSON object per line, no "jsonrpc" field):
    initialize, the `initialized` notification, account/read, then account/rateLimits/read.
    The app-server refreshes the ChatGPT login itself when needed.
    Never call account/rateLimitResetCredit/consume: it spends a reset credit."""
    rpc = StdioRpc([which("codex"), "app-server"], deadline, jsonrpc_field=False)
    try:
        rpc.request("initialize", {"clientInfo": {"name": "tokentank", "title": "Token Tank usage collector",
                                                  "version": VERSION}})
        rpc.notify("initialized")
        acct = rpc.request("account/read", {"refreshToken": False})
        account = acct.get("account") if isinstance(acct, dict) else None
        if not isinstance(account, dict):
            raise NotSetUp("Codex is not logged in")
        if account.get("type") != "chatgpt":
            raise NotSetUp("Codex is logged in with an API key, which has no plan limits")
        res = rpc.request("account/rateLimits/read", {"excludeResetCreditDetails": True})
    finally:
        rpc.close()
    if not isinstance(res, dict) or not isinstance(res.get("rateLimits"), dict):
        raise ServiceError("rate-limit response missing")
    buckets = res.get("rateLimitsByLimitId") or {}
    main_id = res["rateLimits"].get("limitId") or "codex"
    ordered = [(main_id, res["rateLimits"])] + [(k, v) for k, v in buckets.items()
                                               if k != main_id and isinstance(v, dict)]
    windows, plan = [], None
    for bucket_id, snap in ordered:
        plan = plan or snap.get("planType")
        suffix = "" if bucket_id == main_id else f" ({snap.get('limitName') or bucket_id})"
        for slot in ("primary", "secondary"):
            w = snap.get(slot)
            if not isinstance(w, dict) or w.get("usedPercent") is None:
                continue
            kind, label = duration_window_name(w.get("windowDurationMins"))
            windows.append(window(kind, label + suffix, w["usedPercent"], w.get("resetsAt")))
    if not windows:
        raise ServiceError("no rate-limit windows returned")
    plan_name = str(plan).replace("_", " ").title() if plan and plan != "unknown" else None
    return {"plan": plan_name, "windows": windows}


# ----------------------------------------------------------------- Antigravity

# agy keeps its login in one of two places:
#   - a desktop keyring (the macOS Keychain on a Mac), when you signed in on the computer itself;
#   - a file store under ~/.gemini/antigravity-cli, when you signed in over SSH.
# agy only looks in the file store when it sees an SSH session (it checks that SSH_TTY is set),
# so under systemd or launchd a login made over SSH looks like "Please sign in". Setting
# SSH_TTY for the agy child points it at the same store the interactive CLI used, where agy
# also saves its own refreshed login. HOME must be the home of that user, too.
_AGY_MODES = ({"SSH_TTY": "/dev/null"}, {}) if not IS_MAC else ({}, {"SSH_TTY": "/dev/null"})
_agy_mode = None  # the mode that worked last time
_SIGN_IN_RE = re.compile(r"sign[ -]?in|not (?:logged|signed) in|log ?in required", re.I)


def _agy_usage(deadline, extra_env):
    code, out, err = run_cli([which("agy"), "usage", "--json"], timeout=time_left(deadline), extra_env=extra_env)
    data = None
    for chunk in [out] + out.splitlines():
        chunk = chunk.strip()
        if chunk.startswith("{"):
            try:
                data = json.loads(chunk)
                break
            except ValueError:
                continue
    if isinstance(data, dict) and data.get("status") == "SUCCESS":
        return data
    detail = ""
    if isinstance(data, dict):
        detail = str(data.get("error") or data.get("response") or data.get("status") or "")
    detail = detail or err or out
    if _SIGN_IN_RE.search(detail):
        return None  # not signed in, in this mode
    raise ServiceError(f"`agy usage` failed (exit {code}): {sanitize(detail, 120)}")


def read_antigravity(deadline):
    """`agy usage --json`: Antigravity's own quota command. It makes no model call
    (it reports num_turns 0 and zero tokens) and refreshes its own login."""
    global _agy_mode
    modes = list(_AGY_MODES)
    if _agy_mode in modes:
        modes.remove(_agy_mode)
        modes.insert(0, _agy_mode)
    data = None
    for mode in modes:
        data = _agy_usage(deadline, mode)
        if data is not None:
            _agy_mode = mode
            break
    if data is None:
        raise NotSetUp("agy is not signed in")
    groups = (((data.get("command") or {}).get("data") or {}).get("groups")) or []
    if not groups:
        raise ServiceError("`agy usage` returned no quota groups")
    main = next((g for g in groups if "gemini" in str(g.get("name", "")).lower()), groups[0])
    prefix = "Gemini" if "gemini" in str(main.get("name", "")).lower() else str(main.get("name") or "Quota")
    windows = []
    for b in main.get("buckets") or []:
        frac = b.get("remaining_fraction")
        if frac is None:
            continue
        w = str(b.get("window") or "").lower()
        if w in ("5h", "5-hour", "five_hour"):
            kind, label = "session", f"{prefix} 5-hour"
        elif w in ("weekly", "week", "7d"):
            kind, label = "weekly", f"{prefix} weekly"
        else:
            kind, label = "other", f"{prefix} {w or b.get('name') or 'limit'}"
        windows.append(window(kind, label, (1.0 - float(frac)) * 100.0, b.get("reset_time")))
    if not windows:
        raise ServiceError("no Gemini quota windows returned")
    return {"windows": windows}


# ----------------------------------------------------------------- Grok Build

def read_grok(deadline):
    """`grok agent stdio` (ACP, JSON-RPC 2.0 over stdio): initialize, then the `_x.ai/billing`
    extension method, which is what the TUI's /usage reads. No session is opened and no prompt
    is sent. Grok refreshes its own login as part of the call.
    (`grok usage` needs Grok's background service, which a server may not run.)"""
    rpc = StdioRpc([which("grok"), "agent", "stdio"], deadline)
    try:
        rpc.request("initialize", {"protocolVersion": 1,
                                   "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False},
                                                          "terminal": False},
                                   "clientInfo": {"name": "tokentank", "version": VERSION}})
        try:
            res = rpc.request("_x.ai/billing", {})
        except ServiceError as e:
            if re.search(r"authenticat|not logged in|sign in|log in", str(e), re.I):
                raise NotSetUp("Grok is not logged in")
            raise
    finally:
        rpc.close()
    cfg = (res or {}).get("config") if isinstance(res, dict) else None
    if not isinstance(cfg, dict):
        raise ServiceError("billing response missing")
    used = cfg.get("creditUsagePercent")
    if used is None:
        raise ServiceError("billing response had no usage percent")
    period = cfg.get("currentPeriod") or {}
    ptype = str(period.get("type") or "").upper()
    if "WEEK" in ptype:
        kind, label = "weekly", "Weekly credits"
    elif "MONTH" in ptype:
        kind, label = "other", "Monthly credits"
    elif "DAY" in ptype or "DAILY" in ptype:
        kind, label = "other", "Daily credits"
    else:
        kind, label = "other", "Credits"
    resets = period.get("end") or cfg.get("billingPeriodEnd")
    return {"plan": res.get("subscription_tier") or None, "windows": [window(kind, label, used, resets)]}


READERS = {
    "claude": read_claude,
    "chatgpt": read_codex,
    "antigravity": read_antigravity,
    "grok": read_grok,
}


# ----------------------------------------------------------------- settings

def read_settings():
    """(push URL or None, key file, problem text or None). Read again every round, so an
    edited config.env takes effect without a restart."""
    cfg = {}
    try:
        with open(CONFIG_FILE) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                if k.startswith("export "):
                    k = k[len("export "):].strip()
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                cfg[k] = v
    except OSError:
        pass
    url = (os.environ.get("TOKENTANK_URL") or cfg.get("TOKENTANK_URL") or "").strip()
    key_file = os.environ.get("TOKENTANK_KEY_FILE") or cfg.get("TOKENTANK_KEY_FILE") or \
        os.path.join(os.path.dirname(CONFIG_FILE), "push-key")
    key_file = os.path.expanduser(key_file)
    if not url:
        return None, key_file, f"no Worker address: set TOKENTANK_URL (in {CONFIG_FILE})"
    url = url.rstrip("/")
    for suffix in ("/push", "/usage.json"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    if not re.match(r"^https?://[^\s/]+", url):
        return None, key_file, "TOKENTANK_URL must be a web address starting with https://"
    return url + "/push", key_file, None


def read_push_key(key_file):
    try:
        with open(key_file) as f:
            key = f.read().strip()
    except OSError:
        return None
    return key if len(key) >= 32 else None


def push(payload):
    push_url, key_file, problem = read_settings()
    if problem:
        return False, problem
    key = read_push_key(key_file)
    if not key:
        return False, f"push key missing or too short ({key_file})"
    data = json.dumps(payload, separators=(",", ":")).encode()
    try:
        status, body = http_json(push_url, {"Content-Type": "application/json", "X-Push-Key": key},
                                 timeout=15, data=data)
    except ServiceError as e:
        return False, str(e)
    if 200 <= status < 300:
        return True, f"HTTP {status}"
    detail = ""
    if isinstance(body, dict):
        detail = body.get("error") or body.get("message") or ""
    return False, sanitize(f"HTTP {status} {detail}".strip())


# ----------------------------------------------------------------- state, collect, loop

STATE_FILE = os.path.join(STATE_DIR, "state.json")  # last good numbers + back-off times, no secrets


def load_state():
    try:
        with open(STATE_FILE) as f:
            s = json.load(f)
            return s if isinstance(s, dict) else {}
    except (FileNotFoundError, ValueError, OSError):
        return {}


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(state, f)
        os.replace(tmp, STATE_FILE)
    except OSError as e:
        log(f"warning: could not save state: {e}")


_pool = concurrent.futures.ThreadPoolExecutor(max_workers=8, thread_name_prefix="reader")
_running = {}  # service -> future still running from an earlier round


def collect(state, timeout=SERVICE_TIMEOUT):
    """Read every AI in parallel. Returns (payload, skipped) where skipped maps a left-out
    AI to the reason. One AI failing never stops the others."""
    now = time.time()
    results, futures = {}, {}
    backoff = state.setdefault("backoff_until", {})
    for svc in SERVICES:
        until = backoff.get(svc, 0)
        if until > now:
            results[svc] = ("paused", until)  # still backing off: don't call the service
            continue
        prev = _running.get(svc)
        if prev is not None and not prev.done():
            results[svc] = ServiceError("previous read still running")
            continue
        deadline = time.monotonic() + timeout
        fut = _pool.submit(READERS[svc], deadline)
        futures[svc] = fut
        _running[svc] = fut
    wait_until = time.monotonic() + timeout + 5
    for svc, fut in futures.items():
        try:
            results[svc] = fut.result(timeout=max(0.1, wait_until - time.monotonic()))
        except concurrent.futures.TimeoutError:
            results[svc] = ServiceError("timed out")
        except (ServiceError, NotSetUp) as e:
            results[svc] = e
        except Exception as e:  # a bug or an unexpected response shape: report, never crash
            results[svc] = ServiceError(f"{type(e).__name__}: {e}")

    last_good = state.setdefault("last_good", {})
    services, skipped = {}, {}
    for svc in SERVICES:
        r = results[svc]
        if isinstance(r, NotSetUp):
            skipped[svc] = str(r)
            last_good.pop(svc, None)
            continue
        if isinstance(r, dict):
            entry = {"ok": True}
            if r.get("plan"):
                entry["plan"] = r["plan"]
            entry["windows"] = r["windows"]
            services[svc] = entry
            last_good[svc] = {"plan": r.get("plan"), "windows": r["windows"], "at": iso(now)}
            continue
        if isinstance(r, tuple) and r[0] == "paused":
            msg = f"rate-limited earlier; paused until {iso(r[1])}"
        else:
            err = r if isinstance(r, ServiceError) else ServiceError(str(r))
            if err.rate_limited:
                backoff[svc] = now + BACKOFF_SECS
                msg = f"{err}; paused 5 min until {iso(backoff[svc])}"
                log(f"{svc}: rate-limited ({sanitize(err)}), backing off for {BACKOFF_SECS // 60} min")
            else:
                msg = str(err)
        prev = last_good.get(svc) or {}
        entry = {"ok": False, "error": sanitize(msg, 160)}
        if prev.get("plan"):
            entry["plan"] = prev["plan"]
        entry["windows"] = prev.get("windows") or []
        services[svc] = entry
    for svc in list(backoff):
        if backoff[svc] <= now:
            del backoff[svc]
    return {"at": iso(now), "services": services}, skipped


def summary_line(payload, skipped):
    parts = []
    for svc in SERVICES:
        if svc in skipped:
            parts.append(f"{svc} not set up")
            continue
        s = payload["services"][svc]
        wins = ", ".join(f"{w['label']} {w['used']:g}%" for w in s.get("windows", []))
        parts.append(f"{svc} {'ok' if s['ok'] else 'ERROR ' + repr(s.get('error'))}" + (f" [{wins}]" if wins else ""))
    return " | ".join(parts)


def _local_time(stamp):
    try:
        t = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).astimezone()
        return t.strftime("%a %d %b %H:%M")
    except (TypeError, ValueError):
        return "unknown"


def print_report(payload, skipped):
    """Percentages and reset times only (no plan names, no account details)."""
    for svc in SERVICES:
        name = NAMES[svc]
        if svc in skipped:
            print(f"{name}: left out ({skipped[svc]})")
            continue
        s = payload["services"][svc]
        print(name if s["ok"] else f"{name}: could not read usage ({s.get('error')})")
        for w in s.get("windows", []):
            reset = f"resets {_local_time(w['resetsAt'])}" if w.get("resetsAt") else "no reset time given"
            print(f"    {w['label']:<24} {w['used']:>5g}% used   {reset}")


_stop = threading.Event()


def _on_signal(signum, _frame):
    _stop.set()


def _kill_children():
    with _children_lock:
        procs = list(_children)
    for p in procs:
        _kill_group(p)


def run_once(dry_run):
    global WORK_DIR
    if dry_run:
        # Touch nothing on disk: no state file, and the CLIs run in an empty temporary folder.
        with tempfile.TemporaryDirectory(prefix="tokentank-") as tmp:
            WORK_DIR = tmp
            payload, skipped = collect({}, timeout=ONCE_TIMEOUT)
            print_report(payload, skipped)
            print("dry run: nothing was sent")
        return 0
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    state = load_state()
    payload, skipped = collect(state, timeout=ONCE_TIMEOUT)
    save_state(state)
    print_report(payload, skipped)
    ok, info = push(payload)
    print(f"push: {'ok' if ok else 'FAILED'} ({info})")
    return 0 if ok else 1


def run_forever():
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    state = load_state()
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    log(f"tokentank collector {VERSION} starting: every {INTERVAL}s, per-AI timeout {SERVICE_TIMEOUT}s")
    next_run = time.monotonic()
    last_sig, last_logged = None, 0.0
    while not _stop.is_set():
        try:
            payload, skipped = collect(state)
            save_state(state)
            ok, info = push(payload)
            sig = (ok, info if not ok else "", tuple(sorted(skipped)),
                   tuple((k, v["ok"], v.get("error")) for k, v in sorted(payload["services"].items())))
            if sig != last_sig or time.monotonic() - last_logged >= HEARTBEAT_SECS:
                log(("pushed: " if ok else f"PUSH FAILED ({info}): ") + summary_line(payload, skipped))
                last_sig, last_logged = sig, time.monotonic()
        except Exception as e:  # never let one bad round stop the service
            log(f"error in this round: {type(e).__name__}: {e}")
        next_run += INTERVAL
        if next_run < time.monotonic():
            next_run = time.monotonic()
        _stop.wait(max(0.0, next_run - time.monotonic()))
    log("tokentank collector stopping")
    _kill_children()
    return 0


def main():
    ap = argparse.ArgumentParser(description="Read AI plan usage and send it to your Token Tank Worker.")
    ap.add_argument("--once", action="store_true", help="one round: read, push, print, then exit")
    ap.add_argument("--dry-run", action="store_true",
                    help="one round: print percentages and reset times only, push nothing")
    ap.add_argument("--no-push", dest="dry_run", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    os.umask(0o077)
    if args.once or args.dry_run:
        try:
            return run_once(args.dry_run)
        finally:
            _kill_children()
    return run_forever()


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Token Tank hook: tells your Worker that an AI session started working, needs you, finished or ended.

Your AI tools run this from their hook settings (see docs/HOOKS.md):

    python3 hook.py <ai> <state>

    <ai>     claude | chatgpt | antigravity | grok
    <state>  working | needs | done | end
             codex: read the state from a Codex "notify" message (agent-turn-complete = done).
             Codex hooks are better: "notify" also fires for hidden helper sessions.

What it sends: the AI's name, a scrambled session number and the state. Never any chat text.
It never prints anything (some tools add a hook's output to the chat), makes the tool wait only a moment,
and always exits 0, so a problem here can't break your AI tool.
In the hook settings, keep the "|| true" after the command: if this file is ever gone, Python exits with 2,
and several tools read 2 as "block this".
When something goes wrong, the newest problem is in ~/.cache/tokentank/last-error (never a key or chat text).

Settings come from TOKENTANK_URL and TOKENTANK_KEY_FILE, or from the collector's config.env
(/etc/tokentank/config.env on Linux, ~/.config/tokentank/config.env on a Mac).
"""
import fcntl
import hashlib
import json
import os
import re
import select
import sys
import time

AIS = {"claude", "chatgpt", "antigravity", "grok"}
STATES = {"working", "needs", "done", "end"}
SESSION_KEYS = ("session_id", "sessionId", "conversation_id", "conversationId", "thread_id", "threadId", "thread-id")
USER_AGENT = "tokentank-hook/1.1.3"  # Cloudflare blocks Python's default one (error 1010)
# Seconds in which the same state of one session isn't sent again.
REPEAT = {"working": 60, "needs": 5, "done": 5, "end": 10}
LATE = 10          # seconds after a session's end in which a late "done" or "needs" is ignored
RETRIES = (2, 8)   # seconds to wait before trying a failed send again
KEEP = 86400       # seconds to keep the small state files
FOLDER = os.path.join(os.path.expanduser("~/.cache"), "tokentank")
ERROR_FILE = os.path.join(FOLDER, "last-error")
CONFIG_FILES = ("/etc/tokentank/config.env", os.path.expanduser("~/.config/tokentank/config.env"))


def note_problem(text):
    """Keep the newest problem where you can find it. Callers pass no chat text; the key is cut out to be sure."""
    try:
        key = config()[1]
        if key:
            text = text.replace(key, "***")
    except Exception:
        pass
    try:
        os.makedirs(FOLDER, mode=0o700, exist_ok=True)
        event = " ".join(a for a in sys.argv[1:3] if a in AIS | STATES | {"codex"}) or "unknown event"
        line = "%s  %s: %s" % (time.strftime("%Y-%m-%d %H:%M:%S %z"), event, " ".join(text.split())[:300])
        temporary = "%s.%d" % (ERROR_FILE, os.getpid())
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(line + "\n")
        os.replace(temporary, ERROR_FILE)
    except OSError:
        pass


def config():
    url, key_file = os.environ.get("TOKENTANK_URL"), os.environ.get("TOKENTANK_KEY_FILE")
    for path in CONFIG_FILES:
        if url and key_file:
            break
        try:
            with open(path) as f:
                for line in f:
                    name, _, value = line.strip().partition("=")
                    value = value.strip().strip('"').strip("'")
                    if name == "TOKENTANK_URL" and not url:
                        url = value
                    elif name == "TOKENTANK_KEY_FILE" and not key_file:
                        key_file = value
        except OSError:
            pass
    if not url or not key_file:
        return None, None
    with open(key_file) as f:
        return url.rstrip("/"), f.read().strip()


def read_stdin():
    """Everything the tool sends, without ever waiting long: some tools may leave the pipe open."""
    data, start = [], time.monotonic()
    while time.monotonic() - start < 3:
        if not select.select([0], [], [], 0.3 if data else 1)[0]:
            break
        chunk = os.read(0, 1 << 20)
        if not chunk:
            break
        data.append(chunk)
    return b"".join(data).decode("utf-8", "replace")


def read_payload(args):
    """The hook's JSON: from stdin (most tools) or the last argument (Codex notify). Only ids are used."""
    raw = args[-1] if args and args[-1].lstrip().startswith("{") else ""
    if not raw and not os.isatty(0):
        raw = read_stdin()
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except ValueError:
        # Cut off or damaged: the first id in it is still good.
        found = re.search(r'"(%s)"\s*:\s*"([^"\\]+)"' % "|".join(SESSION_KEYS), raw)
        return {found.group(1): found.group(2)} if found else {}


def session_of(payload):
    for key in SESSION_KEYS:
        value = payload.get(key)
        if isinstance(value, (str, int)) and str(value):
            return str(value)
    return None


def last_event(path):
    """The state, time and number of the session's newest event."""
    try:
        with open(path) as f:
            state, at, number = f.read().split()
        return state, float(at), number
    except (OSError, ValueError):
        return None, 0.0, None


def record(path, state):
    """Note this event as the session's newest. Returns its number, or None when it needn't be sent."""
    os.makedirs(FOLDER, mode=0o700, exist_ok=True)
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = time.time()
        last, at, _ = last_event(path)
        age = now - at
        if last == state and 0 <= age < REPEAT[state]:
            return None
        if last == "end" and state in ("done", "needs") and 0 <= age < LATE:
            return None
        number = "%d-%d" % (time.time_ns(), os.getpid())
        write(path, state, now, number)
        return number


def write(path, state, at, number):
    temporary = "%s.%d" % (path, os.getpid())
    with open(temporary, "w") as f:
        f.write("%s %f %s" % (state, at, number))
    os.replace(temporary, path)


def clean_up():
    for name in os.listdir(FOLDER):
        path = os.path.join(FOLDER, name)
        if path == ERROR_FILE:
            continue
        try:
            if time.time() - os.path.getmtime(path) > KEEP:
                os.remove(path)
        except OSError:
            pass


def opener():
    # Loaded here, in the detached process, because they are slow to load and the tool is waiting before that.
    import ssl
    import urllib.request
    context = ssl.create_default_context()
    # python.org builds on macOS ship without CA certificates; macOS always has /etc/ssl/cert.pem.
    if sys.platform == "darwin" and not context.get_ca_certs() and os.path.exists("/etc/ssl/cert.pem"):
        context.load_verify_locations("/etc/ssl/cert.pem")
    # Proxies come from the environment only: asking macOS for them can crash a forked process.
    return urllib.request.build_opener(urllib.request.ProxyHandler(urllib.request.getproxies_environment()),
                                       urllib.request.HTTPSHandler(context=context))


def send(url, key, body):
    import urllib.request
    request = urllib.request.Request(url + "/event", data=json.dumps(body).encode(), method="POST",
                                     headers={"content-type": "application/json", "x-push-key": key,
                                              "user-agent": USER_AGENT})
    opener().open(request, timeout=4).read()


def try_send(url, key, body):
    """Send once. Returns None when it worked, or (what went wrong, whether trying again can help)."""
    import http.client
    import urllib.error
    try:
        send(url, key, body)
        return None
    except urllib.error.HTTPError as e:
        try:
            answer = e.read(200).decode("utf-8", "replace")
        except (OSError, http.client.HTTPException):
            answer = ""
        # A wrong key or address doesn't get better by trying again.
        return "the Worker answered HTTP %d %s" % (e.code, answer), e.code >= 500 or e.code == 429
    except (OSError, http.client.HTTPException) as e:
        return "could not reach the Worker: %s" % (getattr(e, "reason", None) or e or type(e).__name__), True


def deliver(path, number, url, key, body):
    """Send one event. Events of a session go one at a time, and only the newest: a slow one can't undo a later one."""
    with open(path + ".send", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for wait in RETRIES + (None,):
            if last_event(path)[2] != number:
                return
            problem = try_send(url, key, body)
            if not problem:
                return
            if not problem[1] or wait is None:
                break
            time.sleep(wait)
        note_problem(problem[0])
        # Not delivered: forget it, so the next event is sent even if it's the same state.
        with open(path + ".lock", "w") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX)
            if last_event(path)[2] == number:
                os.remove(path)


def main():
    args = sys.argv[1:]
    if len(args) < 2 or args[0] not in AIS or args[1] not in STATES | {"codex"}:
        return note_problem("the hook command needs an AI (%s) and a state (%s)"
                            % (", ".join(sorted(AIS)), ", ".join(sorted(STATES))))
    ai, state = args[0], args[1]
    payload = read_payload(args[2:])
    if state == "codex":
        state = {"agent-turn-complete": "done", "approval-requested": "needs"}.get(str(payload.get("type")), "")
    if state not in STATES:
        return
    # Grok Build also runs Claude Code's hooks. When Grok is the one running this, count it as Grok.
    if ai == "claude" and os.environ.get("GROK_HOOK_EVENT"):
        ai = "grok"
    session = session_of(payload)
    if not session:
        # Without an id, every event would look like a new session.
        return note_problem("the tool sent no session id, so this event was skipped")
    # Helper agents belong to the session that started them: their end is not its end.
    root = payload.get("rootConversationId")
    if isinstance(root, str) and root and root != session:
        if state != "working":
            return
        session = root
    if state == "done" and (payload.get("subagentType") or payload.get("agent_id")):
        return
    url, key = config()
    if not url:
        return note_problem("no settings found: run the installer again")
    session = hashlib.sha256((ai + ":" + session).encode()).hexdigest()[:24]
    path = os.path.join(FOLDER, ai + "-" + session)
    try:
        number = record(path, state)
        if not number:
            return
    except OSError:
        path = None  # the folder can't be written (full disk, read-only home): send without keeping order
    # Let the AI tool carry on at once: the sending happens in a detached child process.
    if os.fork() > 0:
        return
    os.setsid()
    # Let go of the tool's pipes, or a tool that reads the hook's output to the end waits for the sending too.
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    body = {"ai": ai, "session": session, "state": state}
    if path:
        deliver(path, number, url, key, body)
        clean_up()
    else:
        try_send(url, key, body)


if __name__ == "__main__":
    try:
        devnull = open(os.devnull, "w")
        sys.stdout, sys.stderr = devnull, devnull
        main()
    except BaseException as e:
        # Only the kind of error and its line: its text could hold something private.
        line = e.__traceback__
        while line and line.tb_next:
            line = line.tb_next
        note_problem("%s in hook.py line %s%s" % (type(e).__name__, line.tb_lineno if line else "?",
                                                  ": " + e.strerror if isinstance(e, OSError) and e.strerror else ""))
    os._exit(0)

#!/usr/bin/env python3
"""ss-improve.py: starts the Claude session behind the page's "Improve this map" button.

Answers one HTTP request on stdin, which must be the connection itself: a systemd socket with Accept=yes, behind the web
server that serves the page at /, with /improve sent here. Needs `claude` (signed in) and `rex` on PATH.
  SSMAP_CLAUDE_CWD   the checkout the session opens in
  SSMAP_URL          where the page is served; requests from any other site are refused
  SSMAP_IMPROVE_NOTE added to every prompt, e.g. how to publish from this machine
The session is a normal one in a new Rex session, with Remote Control on: answer it there or in the Claude app.
"""
import glob, json, os, re, socket, subprocess, sys, tempfile, time, uuid
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

LINK = re.compile(r"https://claude\.ai/code/session_\w+")


def start(note, prompt, sid):
    """Opens the session, then waits for its link: Claude writes it to the transcript once Remote Control is up.
    Asked again with the same id (a second tap, a reload, a lost answer), it only waits."""
    words = "-".join(re.findall(r"[a-z0-9]+", note.lower())[:5])[:40]
    label = f"map-{words or 'note'}-{sid[:4]}"
    extra = os.environ.get("SSMAP_IMPROVE_NOTE")
    # After "--" a note is only ever text, whatever it starts with
    lock = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), f"silksong-improve-{sid}")
    try: open(lock, "x").close(); first = True
    except FileExistsError: first = False
    try:
        if first: subprocess.run(["rex", "new", label, "-c", os.environ["SSMAP_CLAUDE_CWD"], "--", "claude", "--remote-control", label, "--session-id", sid,
                                 "--permission-mode", "auto", "--", prompt + (f"\n\n{extra}" if extra else "")], check=True, timeout=20, stdin=subprocess.DEVNULL, stdout=sys.stderr)
    except BaseException: os.unlink(lock); raise            # not started: the next try may
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    url = None
    for _ in range(50):                                      # none after 25 s: a dialog may be waiting in the terminal
        time.sleep(.5)
        if not os.path.exists(lock): raise OSError("the first try failed")
        for f in glob.glob(f"{glob.escape(home)}/projects/*/{sid}.jsonl"):
            # a line Claude Code wrote itself, not one quoting the prompt
            for line in open(f, encoding="utf-8"):
                if '"type":"system"' in line and (m := LINK.search(line)): url = m[0]
        if url: break
    return {"host": socket.gethostname(), "session": label, "url": url}


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def reply(self, code, body):
        body = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close"); self.end_headers(); self.wfile.write(body); self.close_connection = True

    def do_POST(self):
        page = urlsplit(os.environ["SSMAP_URL"])
        if self.path != "/improve": return self.reply(404, {"error": "not found"})
        if self.headers.get("Origin") != f"{page.scheme}://{page.netloc}" or self.headers.get_content_type() != "application/json":
            return self.reply(403, {"error": "only the map page may ask"})
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 32768: raise ValueError
            ask = json.loads(self.rfile.read(size)); note, prompt = ask["note"].strip(), ask["prompt"].strip()
            sid = str(uuid.UUID(ask.get("id") or str(uuid.uuid4())))   # a page from before ids sends none
            if not note or not prompt or "\0" in prompt: raise ValueError
        except (TypeError, KeyError, ValueError, AttributeError): return self.reply(400, {"error": "write what should change first"})
        try: self.reply(200, start(note, prompt, sid))
        except (OSError, subprocess.SubprocessError) as e:
            print(e, file=sys.stderr); self.reply(500, {"error": f"couldn't start a session on {socket.gethostname()}"})


if __name__ == "__main__":
    with socket.socket(fileno=0) as s: Handler(s, s.getpeername(), None)

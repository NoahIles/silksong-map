#!/usr/bin/env python3
"""The page's "Improve this map" button: ss-improve.py against a stand-in `rex`, then the page against a stand-in server.

  python3 tests/improve.py                        the starter
  python3 tests/improve.py --page <chromium> <page.html> <out dir>    the page, as served (playwright)"""
import http.client, json, os, pathlib, socket, subprocess, sys, tempfile, threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL, LINK, bad = "https://map.test/", "https://claude.ai/code/session_01AbC", []


def check(name, good, got=""):
    if not good: bad.append(name)
    print("PASS" if good else "FAIL", name, "" if good else got)


def starter():
    tmp = pathlib.Path(tempfile.mkdtemp()); (tmp / "bin").mkdir()
    # Notes its arguments, then writes the transcript line Claude Code writes, after one that quotes another link
    rex = tmp / "bin/rex"; rex.write_text(f"""#!{sys.executable}
import json, os, sys
if os.path.exists("{tmp}/broken"): sys.exit(1)
open("{tmp}/starts", "a").write("x")
json.dump(sys.argv[1:], open("{tmp}/argv", "w")); d = "{tmp}/claude/projects/x"; os.makedirs(d, exist_ok=True)
with open(d + "/" + sys.argv[sys.argv.index("--session-id") + 1] + ".jsonl", "w") as f:
    f.write('{{"type":"user","content":"https://claude.ai/code/session_wrong"}}\\n{{"type":"system","url":"{LINK}"}}\\n')
"""); rex.chmod(0o755)
    env = os.environ | {"PATH": f"{tmp}/bin:{os.environ['PATH']}", "SSMAP_URL": URL, "SSMAP_CLAUDE_CWD": "/repo", "CLAUDE_CONFIG_DIR": f"{tmp}/claude", "XDG_RUNTIME_DIR": str(tmp), "SSMAP_IMPROVE_NOTE": "Then publish."}

    def ask(body, method="POST", path="/improve", **headers):
        srv = socket.create_server(("127.0.0.1", 0))
        def serve():
            c, _ = srv.accept()
            with c: subprocess.run([sys.executable, "-I", str(ROOT / "ss-improve.py")], stdin=c, env=env, stderr=subprocess.DEVNULL)
        t = threading.Thread(target=serve); t.start()
        h = http.client.HTTPConnection(*srv.getsockname(), timeout=40)
        h.request(method, path, body if isinstance(body, str) else json.dumps(body), {"Origin": "https://map.test", "Content-Type": "application/json"} | {k.replace("_", "-"): v for k, v in headers.items()})
        r = h.getresponse(); out = r.status, r.read(); h.close(); t.join(); srv.close(); return out

    argv = lambda: json.loads((tmp / "argv").read_text())
    note = "--model x; $(touch pwned) `id`"
    code, r = ask({"note": note, "prompt": "--resume " + note}); r = json.loads(r); a = argv()
    check("starts, with Claude's own link", (code, r["url"], r["host"]) == (200, LINK, socket.gethostname()), (code, r))
    check("in the checkout, in the session it names", a[:4] == ["new", r["session"], "-c", "/repo"], a)
    check("a hostile note stays one piece of text", a[-2:] == ["--", f"--resume {note}\n\nThen publish."], a)
    (tmp / "argv").unlink(); fine = {"note": "a", "prompt": "b"}
    for name, want, got in (("another site", 403, ask(fine, Origin="https://evil.test")), ("a plain form", 403, ask(fine, Content_Type="text/plain")), ("another path", 404, ask(fine, path="/")),
                            ("no note", 400, ask({"note": " ", "prompt": "b"})), ("not json", 400, ask("{")), ("a list", 400, ask([1])), ("an id that is a path", 400, ask(fine | {"id": "../../x"})), ("too long", 400, ask({"note": "a", "prompt": "b" * 40000})), ("GET", 501, ask("", "GET"))):
        check(f"refuses {name}", got[0] == want and not (tmp / "argv").exists(), got)
    (tmp / "broken").touch(); code, r = ask(fine); check("says when rex fails", code == 500 and "couldn't start" in json.loads(r)["error"], (code, r))
    (tmp / "broken").unlink(); (tmp / "starts").write_text(""); once = fine | {"id": "6f1c1a52-7d0e-4b53-9a39-0d6c1a0f7b11"}
    (tmp / "broken").touch(); ask(once); (tmp / "broken").unlink(); got = []
    both = [threading.Thread(target=lambda: got.append(ask(once))) for _ in range(2)]; [t.start() for t in both]; [t.join() for t in both]; got.append(ask(once))
    check("one id, one session, also after a failed try", (tmp / "starts").read_text() == "x" and {c for c, _ in got} == {200} and len({r for _, r in got}) == 1, ((tmp / "starts").read_text(), got))


def page(exe, file, out):
    from playwright.sync_api import sync_playwright
    answer, asks = {"status": 200, "json": {"host": "rex", "session": "map-pin-1a2b", "url": LINK}}, []; hold, held = [], []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe, args=["--disable-gpu"]); pg = b.new_page(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        def serve(r):
            if r.request.url.endswith("/improve"): asks.append(r.request.post_data_json); held.append(r) if hold else r.abort() if answer["status"] == 0 else r.fulfill(**answer)
            else: r.fulfill(path=file, content_type="text/html")
        pg.route("https://map.test/**", serve); pg.goto(URL); pg.wait_for_timeout(1000)
        said = lambda want: pg.wait_for_function("(w) => document.querySelector('#asked').textContent.includes(w)", arg=want, timeout=5000) and pg.inner_text("#asked")
        pg.evaluate("document.querySelector('#fix').open = true"); pg.evaluate("document.body.classList.add('tall')"); ask = lambda: pg.evaluate("document.querySelector('#ask').click()")
        ask(); check("page: an empty note sends nothing", said("Write what") and not asks, asks)
        pg.fill("#say", "The pin is off"); answer.update(status=502, json={}); ask(); said("No session yet"); check("page: a failure keeps the note", pg.input_value("#say") == "The pin is off")
        answer.update(status=0); ask(); said("no answer"); pg.reload(); pg.wait_for_timeout(500); hold.append(1); ask(); said("Starting"); pg.wait_for_timeout(300)
        state = lambda: pg.evaluate("[document.querySelector('#ask').textContent, document.querySelector('#ask').getAttribute('aria-disabled'), document.querySelector('#say').readOnly]")
        busy = state(); pg.screenshot(path=f"{out}/improve-busy.png"); hold.clear(); held[0].fulfill(status=502, json={}); said("No session yet")
        check("page: the button is off while one starts, then on again", (busy, state()) == (["Starting...", "true", True], ["Start a Claude session", "false", False]), (busy, state()))
        ids = {a["id"] for a in asks}; check("page: every try for a note, also after a reload, has one id", len(asks) == 3 and len(ids) == 1, asks)
        pg.type("#say", "!"); ask(); said("No session yet"); check("page: an edited note gets another", asks[-1]["id"] not in ids, asks); pg.fill("#say", "The pin is off")
        asks.clear(); answer.update(status=200, json={"host": "rex", "session": "map-pin-1a2b", "url": LINK}); pg.evaluate("document.querySelector('#ask').click(); document.querySelector('#ask').click()"); text = said("map-pin-1a2b")
        check("page: two taps, one session, with the note", len(asks) == 1 and asks[0]["note"] == "The pin is off" and "The pin is off" in asks[0]["prompt"] and "On screen" in asks[0]["prompt"], asks)
        check("page: says where, links there", "on rex" in text and pg.get_attribute("#asked a", "href") == LINK, text); pg.screenshot(path=f"{out}/improve.png")
        pg.reload(); check("page: the link outlasts a new save", LINK == pg.get_attribute("#asked a", "href") and pg.input_value("#say") == "")
        pg.fill("#say", "x"); answer["json"] = answer["json"] | {"url": "javascript:alert(1)"}; ask(); said("no link yet"); check("page: only a claude.ai link", pg.locator("#asked a").count() == 0)
        b.close()


page(*sys.argv[2:]) if sys.argv[1:2] == ["--page"] else starter()
sys.exit(f"{len(bad)} failed" if bad else 0)

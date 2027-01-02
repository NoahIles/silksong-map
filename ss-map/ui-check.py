"""ui-check.py <chromium> <page.html> <out> [part]: clicks through the page the way a player would, all parts at once or just one.

Draw the page with SSMAP_CLAUDE_CWD=/tmp/ssmap-checkout so the feedback button shows."""
import pathlib, subprocess, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
exe, page, out = sys.argv[1:4]
T0 = time.monotonic(); failed, errs, reqs = [], [], []
def ok(name, v, got=""):   # got: what to print beside it, never part of the verdict
    if not v: failed.append(name)
    print("PASS" if v else "FAIL", name, got or ("" if v is True else v))
# Each part starts on a fresh page with nothing saved, and must not lean on another: they run at the same time.
def filters(pg, b):
    print(pg.evaluate("""() => SSMAP.D.items.filter((i) => i.at && i.at[2] === 'exact').map((i) => { const m = SSMAP.maskOf(i.scene); if (!m) return null; let d = 1e9; for (let k = 0; k < m.far.length; k++) if (m.far[k] > 0) d = Math.min(d, Math.hypot(m.x + k % m.w + .5 - i.at[0], m.y + Math.floor(k / m.w) + .5 - i.at[1])); return [i.n, +d.toFixed(1)]; }).filter((x) => x && x[1] > 2.5)"""))
    n0 = pg.locator(".pin").count(); want = pg.evaluate("new Set(SSMAP.items.filter((i) => i.at && i.c !== 'taken' && SSMAP.D.kinds.find((k) => k[0] === i.k)[2]).map((i) => { const p = SSMAP.keeperOf(i); return p ? p.name + i.at : i.n; })).size + 1"); ok("pins at start", n0 == want > 0, f"{n0} drawn, {want} expected")
    pg.fill("#q", pg.evaluate("SSMAP.items.find((i) => i.c !== 'taken' && !SSMAP.D.kinds.find((k) => k[0] === i.k)[2]).n.toLowerCase()")); ok("search reaches hidden kinds", pg.locator("#rows .row").count() >= 1 and pg.locator("#rows .row").first.inner_text()); pg.fill("#q", "zzz"); ok("empty search says so", "Nothing matches" in pg.inner_text("#rows")); pg.fill("#q", "")
    pg.click("#more summary"); pg.click("#verdicts .chip.c-reach"); ok("verdict filter hides", pg.locator(".pin.c-reach").count() == 0 and pg.locator("#rows .c-reach").count() == 0); pg.click("#verdicts .chip.c-reach")
    pg.click("#verdicts .chip.c-taken"); took = pg.evaluate("""() => { const at = {}; for (const i of SSMAP.items) if (i.at && SSMAP.D.kinds.find((k) => k[0] === i.k)[2]) { const p = SSMAP.keeperOf(i); (at[p ? p.name + i.at : i.n] ||= []).push(i.c); }
        const all = Object.values(at).filter((l) => l.every((c) => c === 'taken')).length; return [all, SSMAP.items.filter((i) => i.at && i.c === 'taken' && SSMAP.D.kinds.find((k) => k[0] === i.k)[2]).length]; }"""); ok("taken shown on request", pg.locator(".pin.c-taken").count() == took[0] > 0, (pg.locator(".pin.c-taken").count(), took)); pg.screenshot(path=f"{out}/ui-taken.png"); pg.click("#verdicts .chip.c-taken")
    wrong = lambda: pg.evaluate("""() => { const v = [...document.querySelectorAll('#verdicts [aria-pressed=true]')].map((b) => b.dataset.key);
        return [...document.querySelectorAll('#kinds .chip')].map((b) => [b.dataset.key, SSMAP.items.filter((i) => i.k === b.dataset.key && v.includes(i.c)).length, b.textContent.trim(), b.offsetWidth > 0])
          .filter(([k, n, t, seen]) => seen !== n > 0 || (seen && t !== `${k} ${n}`)); }""")
    ok("kind counts at start", not wrong(), wrong())
    for v in ("blocked", "taken"): pg.click(f"#verdicts .chip.c-{v}"); ok(f"kind counts follow {v}, empty kinds go", not wrong(), wrong())
    for v in ("blocked", "taken"): pg.click(f"#verdicts .chip.c-{v}")
    on = pg.locator("#verdicts [aria-pressed=true]"); keys = on.evaluate_all("(l) => l.map((b) => b.dataset.key)")
    for v in keys: pg.click(f"#verdicts .c-{v}")
    ok("no verdicts, no kinds", pg.locator("#kinds .chip:visible").count() == 0)
    for v in keys: pg.click(f"#verdicts .c-{v}")
    pg.click("#kinds .chip:has-text('Boss')"); ok("kind filter adds", pg.locator(".pin").count() > n0); pg.click("#layers .chip:has-text('Benches')"); ok("bench layer", pg.locator(".spot").count() > 40); pg.wait_for_timeout(300); pg.screenshot(path=f"{out}/ui-layers.png"); pg.click("#layers .chip:has-text('Benches')")
    groups = ("verdicts", "kinds", "layers"); state = lambda: {g: pg.locator(f"#{g} .chip").evaluate_all("(l) => l.map((b) => b.getAttribute('aria-pressed'))") for g in groups}
    for g in groups:
        for text, want in (("Hide all", "false"), ("Show all", "true")):
            was = state(); pg.click(f"#{g} .group button:has-text('{text}')"); now = state()
            ok(f"{text}: {g}, and only those", set(now[g]) == {want} and all(now[o] == was[o] for o in groups if o != g), now)
            if g != "layers": ok(f"{text}: {g}, pins follow", (pg.locator(".pin").count() == 0) == (want == "false"), pg.locator(".pin").count())
    ok("show all brings the layers back", pg.locator(".spot").count() > 40); pg.screenshot(path=f"{out}/ui-filters.png")


def silk_and_soul(pg):
    """Everything shown, then the wish these parts are about and the names of what it asks."""
    pg.click("#more summary")
    for g in ("verdicts", "kinds", "layers"): pg.click(f"#{g} .group button:has-text('Show all')")
    w = pg.evaluate("SSMAP.D.wishes.find((w) => w.name === 'Silk and Soul')"); return w, [p["n"] for p in w["parts"]]


def wishes(pg, b):
    w, parts = silk_and_soul(pg)
    want = pg.evaluate("SSMAP.items.filter((i) => i.k === 'Quest item' && i.at).length")
    pg.click("#kinds .group button:has-text('Hide all')"); pg.click("#kinds .chip[data-key='Quest item']")
    ok("quest item chip shows just the wishes' parts", pg.locator(".pin").count() == want >= len(parts) == 4, (pg.locator(".pin").count(), want))
    pg.evaluate("(n) => SSMAP.pick(SSMAP.items.find((i) => i.n === n))", "Hermit's Soul"); pg.wait_for_timeout(300); pg.click("#detail .wish"); card = pg.inner_text("#detail")
    ok("a part leads to its wish", pg.inner_text("#detail h2") == w["name"]); pg.keyboard.press("Escape")
    pg.fill("#q", "silk and soul"); pg.click("#tabs [data-tab=items]"); ok("search by the wish's name: its parts, and the wish", (pg.locator("#rows .row:not(.wish)").count(), pg.locator("#rows .wish").count()) == (4, 1)); pg.fill("#q", "")
    chips = pg.locator("#mine .chip").all_inner_texts(); ok("accepted wishes are under the search", [c.split() for c in chips] == [["Silk", "and", "Soul", "1/4"]], chips); before = pg.locator(".pin").count()
    pg.click("#mine .chip"); ok("one click keeps the map to the wish, the list stays on items", (pg.locator(".pin").count(), pg.inner_text("#detail h2"), pg.get_attribute("#mine .chip", "aria-pressed"), pg.get_attribute("#tabs [data-tab=items]", "aria-pressed")) == (4, w["name"], "true", "true")); pg.screenshot(path=f"{out}/ui-mine.png")
    pg.keyboard.press("Escape"); ok("closing brings all pins back, and the keyboard to the wish's button", pg.locator(".pin").count() == before and pg.evaluate("document.activeElement.dataset.key") == f"wish:{w['name']}")


def wish_log(pg, b):
    w, parts = silk_and_soul(pg); pg.click("#kinds .group button:has-text('Hide all')"); pg.click("#kinds .chip[data-key='Quest item']")
    names = lambda: pg.locator(".pin").count(); mapped = lambda: pg.evaluate("location.hash && decodeURIComponent(location.hash.slice(1))"); was = names()
    pg.click("#tabs [data-tab=wishes]"); heads = pg.locator("#rows > h3, #rows summary").all_inner_texts(); want = pg.evaluate("['open', 'offered', 'later', 'done'].map((s) => SSMAP.D.wishes.filter((w) => w.state === s).length).filter(Boolean)")
    ok("log: accepted, on offer, waiting, with every wish", [int(h.split("(")[1].split(")")[0]) for h in heads] == want and "Accepted" in heads[0], heads)
    later = pg.evaluate("SSMAP.D.wishes.filter((w) => w.state === 'later').map((w) => [w.name, w.why])"); text = pg.inner_text("#rows"); ok("log: each waiting wish says for what", all(f"Waits for {y}" in text for _, y in later), later[:3]); ok("log: every wish has a picture that loads", pg.evaluate("[...document.querySelectorAll('#rows .wish')].every((r) => r.querySelector(':scope > img')?.naturalWidth)")); ok("log: no gaps in the text", "undefined" not in text and "null" not in text)
    pg.fill("#q", "snare setter"); ok("log: found by a part", pg.locator("#rows .wish").count() == 1 and "Items (1)" in pg.inner_text("#tabs"), pg.inner_text("#tabs")); pg.fill("#q", "")
    for vw, vh in ((3440, 1440), (1061, 447), (390, 844)):
        pg.set_viewport_size({"width": vw, "height": vh}); pg.evaluate("SSMAP.show(null, null)"); pg.wait_for_timeout(200); pg.click("#rows .wish:has-text('Silk and Soul')"); pg.wait_for_timeout(400); card = pg.inner_text("#detail")
        ok(f"wish page {vw}: every part, what is had, who takes it", all(n in card for n in parts) and "1 of 4" in card and card.count("Got it, ") == 1 and "To the Caretaker" in card); ok(f"wish page {vw}: nothing sticks out", not pg.evaluate("[...document.querySelectorAll('html, .panel, #rows')].some((e) => e.scrollWidth > e.clientWidth + 1)"))
        hidden = pg.evaluate("[...document.querySelectorAll('.pin')].filter((p) => { const r = p.getBoundingClientRect(), e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return !p.contains(e); }).length")
        ok(f"wish on the map {vw}: its four parts, none covered", (names(), hidden) == (4, 0), (names(), hidden)); pg.screenshot(path=f"{out}/ui-log-{vw}.png")
    pg.set_viewport_size({"width": 1920, "height": 1080}); ok("link holds the wish", mapped() == "wish:Silk and Soul", mapped())
    near = pg.evaluate("() => SSMAP.D.wishes.find((w) => w.name === 'Silk and Soul').todo.filter((i) => i.route).map((i) => i.route.legs.reduce((a, l) => a + l.steps.length, 0))"); ok("parts nearest first, numbered so", near == sorted(near) and pg.locator(".part .num:not(.no)").all_inner_texts() == [str(i + 1) for i in range(len(near))] == sorted(pg.locator(".pin .num").all_inner_texts()), near)
    pg.locator(".part:has-text(\"Maiden's Soul\")").click(); ok("a part opens its own page and route", pg.inner_text("#detail h2") == "Maiden's Soul" and pg.locator(".step").count() > 2 and names() == 4)
    pg.reload(); pg.wait_for_timeout(1500); ok("link holds the part and its wish", pg.inner_text("#detail h2") == "Maiden's Soul" and "Silk and Soul" in pg.inner_text(".back.to"), mapped())
    pg.click(".back.to"); ok("back to the wish", pg.inner_text("#detail h2") == "Silk and Soul" and pg.locator("#detail .part").count() == 4); pg.reload(); pg.wait_for_timeout(1500); ok("wish link opens it", pg.inner_text("#detail h2") == "Silk and Soul" and names() == 4)
    pg.keyboard.press("Escape"); ok("closing brings the other pins back, and the keyboard to the log", names() == was and not pg.locator("#detail").is_visible() and pg.evaluate("document.activeElement.dataset.n") == "Silk and Soul", (names(), was))
    pg.keyboard.press("Enter"); ok("a wish opens from the keyboard", pg.inner_text("#detail h2") == "Silk and Soul"); pg.keyboard.press("Tab"); pg.keyboard.press("Tab"); pg.keyboard.press("Enter"); ok("and a part of it", pg.inner_text("#detail h2") == pg.evaluate("SSMAP.D.wishes.find((w) => w.name === 'Silk and Soul').todo[0].n"), pg.inner_text("#detail h2")); pg.keyboard.press("Escape"); pg.keyboard.press("Escape")
    odd = pg.evaluate("""() => { const bad = []; for (const w of SSMAP.D.wishes) { SSMAP.show(w, null); const t = document.querySelector('#detail').innerText; if (/undefined|null|NaN/.test(t) || !t.includes(w.asks) || document.querySelectorAll('#detail .part').length !== w.all.length) bad.push(w.name); } SSMAP.show(null, null); return bad; }"""); ok("every wish has a sound page", not odd, odd)
    pg.evaluate("SSMAP.show(SSMAP.D.wishes.find((w) => w.name === 'Dark Hearts'), null)"); pg.wait_for_timeout(300); ok("a waiting wish shows its places", names() == 47 and "Waits for Act 3" in pg.inner_text("#detail"), names()); pg.screenshot(path=f"{out}/ui-log-later.png"); pg.keyboard.press("Escape")
    pg.evaluate("SSMAP.show(SSMAP.D.wishes.find((w) => w.name === 'Final Audience'), null)"); pg.wait_for_timeout(300); card = pg.inner_text("#detail").lower(); ok("a waiting wish: what gets it offered comes before what it asks", -1 < card.find("to get it offered") < card.find("wake the second sentinel") < card.find("what it will ask"), card[:300]); pg.keyboard.press("Escape")
    pg.reload(); pg.wait_for_timeout(500); ok("the tab outlasts a reload", pg.get_attribute("#tabs [data-tab=wishes]", "aria-pressed") == "true");


def completion(pg, b):
    ok("completion: out of the list's head", "%" not in pg.inner_text("#list header")); pg.click("#tabs [data-tab=done]"); text = pg.inner_text("#rows"); d = pg.evaluate("SSMAP.D.done")
    ok("completion: percentage, act and bench", all(x in text for x in (f"{pg.evaluate('SSMAP.D.save.pct')}%", "Act 2", "Last bench: ")) and not any(x in text for x in ("undefined", "null", "NaN")), text[:120])
    ok("completion: every part with its tally", all(f"{r['n']} of {r['of']}" in text and r["name"] in text for r in [*d["rows"], d["sea"], *d["more"]])); ok("completion: pictures load", pg.evaluate("[...document.querySelectorAll('.score img')].every((i) => i.naturalWidth)"))
    pg.click("summary.score:has-text('Masks')"); r = pg.locator("#rows details[open]:not(.trip) .row"); n = r.count(); ok("completion: a part unfolds to what is left", n == len(next(x for x in d["rows"] if x["name"] == "Masks")["left"]) > 0, n)
    name = r.first.get_attribute("data-n"); r.first.click(); ok("completion: one of them opens its page", pg.inner_text("#detail h2") == name, name); pg.screenshot(path=f"{out}/ui-completion.png")
    pg.keyboard.press("Escape"); ok("completion: closing keeps the fold and the keyboard's place", r.count() == n and pg.evaluate("document.activeElement.dataset.n") == name)
    for vw, vh in ((951, 587), (1061, 447), (390, 844)):
        pg.set_viewport_size({"width": vw, "height": vh}); pg.wait_for_timeout(300); pg.evaluate("document.querySelector('#rows').scrollTop = 0"); pg.screenshot(path=f"{out}/ui-completion-{vw}.png")
        ok(f"completion {vw}: nothing sticks out", not pg.evaluate("[...document.querySelectorAll('html, .panel, #rows, #tabs')].some((e) => e.scrollWidth > e.clientWidth + 1)"))
    pg.reload(); pg.wait_for_timeout(1000); ok("completion: the tab outlasts a reload", pg.get_attribute("#tabs [data-tab=done]", "aria-pressed") == "true")
    pg.fill("#q", "mask"); ok("completion: a search shows the items", pg.get_attribute("#tabs [data-tab=items]", "aria-pressed") == "true" and pg.locator("#rows .row").count() > 0)


def places(pg, b):
    pg.click("#more summary")
    ok("caravan pin", pg.locator(".caravan").is_visible())
    clear = pg.evaluate("""() => { const c = SSMAP.D.caravan.at, m = SSMAP.map.latLngToContainerPoint([-c[1], c[0]]), r = document.querySelector('.caravan').getBoundingClientRect(); return m.y - r.bottom; }"""); ok("caravan pin stands clear of its place", clear >= 20, clear)
    pg.click("#layers .chip:has-text('Caravan')"); ok("caravan chip hides it", pg.locator(".caravan").count() == 0); pg.click("#layers .chip:has-text('Caravan')")
    pg.click("#tuck"); ok("tuck hides the list", not pg.locator("#list").is_visible() and pg.locator("#untuck").is_visible()); ok("filters stay when tucked", pg.locator("#more summary").is_visible()); pg.screenshot(path=f"{out}/ui-tucked.png"); pg.click("#untuck"); ok("untuck brings it back", pg.locator("#list").is_visible() and not pg.locator("#untuck").is_visible())
    pg.click("#more summary")
    pg.locator(".pin.c-reach:not(.face)").nth(3).hover(); pg.wait_for_timeout(200); ok("tooltip", pg.locator(".leaflet-tooltip").first.inner_text()); pg.locator(".pin.c-reach:not(.face)").nth(3).click(); ok("pin click opens route", pg.locator("#detail h2").inner_text())
    ok("link holds the target", pg.url.split("#")[1]); pg.locator("#detail li").last.click(); pg.wait_for_timeout(700); pg.screenshot(path=f"{out}/ui-step.png"); ok("step click zooms", pg.evaluate("SSMAP.map.getZoom()") >= 2.4)
    pg.keyboard.press("Escape"); ok("Escape closes", not pg.locator("#detail").is_visible() and pg.locator(".step").count() <= 2)
    pg.locator("#rows .row:has-text('Hidden Hunter'), #rows .row:has-text('Silk Soar')").first.click(); pg.wait_for_timeout(500); ok("blocked: no route drawn", pg.locator("#detail li").count() == 0 and pg.inner_text("#detail")); pg.screenshot(path=f"{out}/ui-blocked.png")
    pg.evaluate("SSMAP.pick(SSMAP.items.find((i) => i.n === 'Snitch Pick'))"); pg.wait_for_timeout(300); shop = pg.inner_text("#detail .shop") if pg.locator("#detail .shop").count() else ""
    ok("shop card: trader, price, purse", "Grindle" in shop and "740" in shop and "You carry" in shop, shop); pg.screenshot(path=f"{out}/ui-shop.png")
    art = pg.evaluate("Object.keys(SSMAP.D.traders).length"); ok("traders have pictures", art >= 8, art)
    if shop: pg.locator("#detail .ware").first.click(); ok("a ware opens its own page", pg.inner_text("#detail h2") != "Snitch Pick", pg.inner_text("#detail h2"))
    w = pg.evaluate("() => (SSMAP.items.find((i) => i.c === 'wish') || {}).n")
    if w: pg.evaluate("(n) => SSMAP.pick(SSMAP.items.find((i) => i.n === n))", w); pg.wait_for_timeout(500); ok("wish reward says which wish", "Wish reward" in pg.inner_text("#detail") and "The wish: " in pg.inner_text("#detail"), pg.inner_text("#detail")[:200]); pg.screenshot(path=f"{out}/ui-wish.png")
    for n, f in (("Weavenest Atla - Mask Shard", "ui-weavenest"), ("Deep Docks - Memory Locket", "ui-docks")):
        pg.evaluate("(n) => SSMAP.pick(SSMAP.items.find((i) => i.n === n))", n); pg.wait_for_timeout(1500); pg.screenshot(path=f"{out}/{f}.png")
    pg.evaluate("() => SSMAP.pick(SSMAP.items.filter((i) => i.route).sort((a, b) => { const n = (i) => Math.max(0, ...i.route.legs.flatMap((l) => l.steps.flatMap((s) => (s.uses || []).map((u) => u.any.length)))); return n(b) - n(a); })[0])"); pg.evaluate("document.querySelectorAll('#detail li details').forEach((d) => { d.open = true; })")
    more = pg.locator(".ways button"); n = pg.locator(".ways tr:visible").count(); ok("ways through a room: a table, the long ones folded", n > 2 and more.count() > 0, (n, more.count()))
    more.first.click(); ok("more ways unfold, and the page stays", pg.locator(".ways tr:visible").count() > n and pg.locator("#detail").is_visible()); ok("ways: no gaps in the text", not any(x in t for t in pg.locator(".ways").all_inner_texts() for x in ("undefined", "null", "[object")))
    ok("ways: nothing sticks out", not pg.evaluate("[...document.querySelectorAll('#detail')].some((e) => e.scrollWidth > e.clientWidth + 1)")); pg.screenshot(path=f"{out}/ui-ways.png")


def feedback(pg, b):
    link = lambda: (pg.evaluate("document.querySelector('#ask').addEventListener('click', (e) => e.preventDefault(), { once: true })"), pg.click("#ask"), urllib.parse.parse_qs(urllib.parse.urlsplit(pg.get_attribute("#ask", "href")).query))[2]
    pg.keyboard.press("Escape"); pg.click("#fix summary"); pg.click("#say"); pg.keyboard.type("bench a/b & \"c\"?"); ok("slash stays in the note", pg.input_value("#say") == 'bench a/b & "c"?'); q = link()
    ok("session link, nothing picked", q["cwd"] == ["/tmp/ssmap-checkout"] and 'bench a/b & "c"?' in q["q"][0] and "Selected" not in q["q"][0], q)
    pg.evaluate("() => SSMAP.pick(SSMAP.items.filter((i) => i.route).sort((a, b) => JSON.stringify(b.route).length - JSON.stringify(a.route).length)[0])"); pg.fill("#say", "\u00e9" * 2000); t = link()["q"][0]
    ok("session link holds the route", "Selected: " in t and "Route shown: 1. " in t, t[:200]); ok("longest prompt fits the 5000 limit", len(t) <= 5000, len(t)); pg.fill("#say", "The pin is off"); pg.screenshot(path=f"{out}/ui-feedback.png")


def reload(pg, b):
    pg.click("#more summary")
    flipped = ("#verdicts .chip.c-taken", "#kinds .chip:has-text('Boss')", "#layers .chip:has-text('Benches')")
    state = lambda: [pg.get_attribute(s, "aria-pressed") for s in flipped]
    for s in flipped: pg.click(s)
    seen = lambda: (state(), pg.locator(".pin").count(), pg.locator(".spot").count())
    before = seen(); pg.reload(); pg.wait_for_timeout(1500)
    ok("filters survive a reload", seen() == before, [before, seen()])
    view = lambda: pg.evaluate("(() => { const c = SSMAP.map.getCenter(); return [c.lng, -c.lat, SSMAP.map.getZoom()].map((v) => +v.toFixed(1)); })()")
    near = lambda a, b: all(abs(x - y) < 2 for x, y in zip(a[:2], b)) and a[2] == b[2]
    for name, do in (("with nothing picked", ""), ("with a route open", "SSMAP.pick(SSMAP.items.find((i) => i.route)); ")):
        pg.evaluate("() => { " + do + "SSMAP.map.setView([-1149, 954], 0.8, { animate: false }); }"); was = view(); pg.reload(); pg.wait_for_timeout(1500)
        ok(f"the view survives a reload {name}", was[2] == 0.8 and near(view(), was), [was, view()])
    link = pg.url; pg.goto("about:blank"); pg.goto(link); pg.wait_for_timeout(1500); ok("a link opened afresh goes to its target", not near(view(), was), view())


def phone(pg, b):
    """Driven by touch."""
    ph = b.new_context(viewport={"width": 390, "height": 750}, offline=True, has_touch=True, is_mobile=True).new_page(); ph.on("pageerror", lambda e: errs.append(str(e)))
    ph.goto(pathlib.Path(page).resolve().as_uri()); ph.wait_for_timeout(1500); high = lambda s="#list": (ph.wait_for_timeout(350), ph.evaluate("(s) => Math.round(document.querySelector(s).getBoundingClientRect().height)", s))[1]
    def pull(dy):
        r = ph.locator("#grip").bounding_box(); ph.mouse.move(195, r["y"] + 10); ph.mouse.down(); ph.mouse.move(195, r["y"] + 10 + dy / 2); ph.mouse.move(195, r["y"] + 10 + dy); ph.mouse.up()
    half = high(); pull(-200); up = high(); pull(200); mid = high(); pull(250); low = high(); ph.tap("#grip"); ok("phone: the sheet pulls to three heights, a tap opens it", low < 100 < half == mid == high() < up, (low, half, mid, up))
    seen = ph.evaluate("(() => { const b = document.querySelector('#rows').getBoundingClientRect(); return [...document.querySelectorAll('#rows .row')].filter((r) => r.querySelector('small').getBoundingClientRect().bottom <= b.bottom).length; })()"); ok("phone: rows in sight at the start", seen >= 2, seen)
    top = ph.evaluate("['#hj', '#dock'].filter((q) => { const e = document.querySelector(q), b = e.getBoundingClientRect(); return !e.contains(document.elementFromPoint((b.left + b.right) / 2, b.top + 1)); })"); ok("phone: the handle covers no button", not top, top); ph.screenshot(path=f"{out}/ui-phone.png")
    near = ph.evaluate("""() => { for (const p of document.querySelectorAll('.pin')) { const r = p.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
        for (const [a, d] of [[16, 0], [-16, 0], [0, 16], [0, -16]]) { const e = document.elementFromPoint(x + a, y + d); if (!e || e.closest('.leaflet-marker-icon') || !e.closest('#map')) continue;
          const by = [...document.querySelectorAll('.pin')].map((q) => { const s = q.getBoundingClientRect(); return [Math.hypot(s.x + s.width / 2 - x - a, s.y + s.height / 2 - y - d), q.who ? `who:${q.who.name}` : q.item.n]; }).sort((m, n) => m[0] - n[0]); return [x + a, y + d, by[0][1]]; } } }""")
    ph.mouse.click(near[0], near[1]); ph.wait_for_timeout(600); ok("phone: a near miss takes the nearest pin", ph.evaluate("decodeURIComponent(location.hash)").endswith(near[2]), near)
    ph.evaluate("SSMAP.pick(SSMAP.items.filter((i) => i.route).sort((a, b) => JSON.stringify(b.route).length - JSON.stringify(a.route).length)[0])"); pull(-200); high("#detail"); ph.locator("#detail li .step").last.tap(); high("#detail")
    p = ph.evaluate("(() => { const r = document.querySelector('.step.flash').getBoundingClientRect(); return [r.y, r.bottom, document.querySelector('#detail').getBoundingClientRect().y]; })()"); ok("phone: a tapped step shows in the middle of the map left above the sheet", abs((p[0] + p[1]) / 2 - p[2] / 2) < 40, p)
    ph.evaluate("document.querySelector('#detail').scrollTop = 9e9"); ph.screenshot(path=f"{out}/ui-phone-route.png"); at = ph.locator("#detail .close").bounding_box()["y"]; ph.tap("#detail .close"); ok("phone: Close is in reach at the end of a long route", at > p[2] and not ph.locator("#detail").is_visible())
    ph.tap("#q"); ok("phone: searching gets the tall sheet", high() == up); ok("phone: nothing sticks out", not ph.evaluate("[...document.querySelectorAll('html, .panel, #rows')].some((e) => e.scrollWidth > e.clientWidth + 1)"))


def people(pg, b):
    pg.click("#tabs [data-tab=people]"); rows = pg.locator("#rows .row").all_inner_texts(); text = pg.inner_text("#rows")
    givers, shops = pg.evaluate("[new Set(SSMAP.D.wishes.map((w) => w.giver).filter(Boolean)).size, SSMAP.D.vendors.length]"); both = pg.evaluate("SSMAP.people.filter((p) => p.by && p.wishes.length).length")
    ok("people: every shopkeeper and wish giver, and the Green Prince, once", len(rows) == givers + shops - both + 1 and both == 1 and len(set(rows)) == len(rows), (len(rows), givers, shops, both))
    ok("people: the couriers and Squill are there", "Couriers Tipp and Pill" in text and "Squill" in text and not any(x in text for x in ("undefined", "null")), text)
    had = pg.locator(".pin").count(); pg.click("#rows .row:has-text('Tipp and Pill')"); pg.wait_for_timeout(300); want = pg.evaluate("SSMAP.D.wishes.filter((w) => /Tipp and Pill/.test(w.giver)).length")
    ok("people: the couriers' page has all their wishes, the map marks them", (pg.locator("#detail .wish").count(), pg.inner_text(".here.end"), pg.locator(".pin").count()) == (want, "Couriers Tipp and Pill", 1) and want >= 8, want); pg.screenshot(path=f"{out}/ui-people.png")
    pg.locator("#detail .wish").first.click(); ok("people: a wish leads back to them", "Tipp and Pill" in pg.inner_text(".back.to")); pg.keyboard.press("Escape"); ok("people: Escape goes back, then closes", pg.inner_text("#detail h2") == "Couriers Tipp and Pill")
    pg.reload(); pg.wait_for_timeout(1500); ok("people: link and tab outlast a reload", pg.inner_text("#detail h2") == "Couriers Tipp and Pill" and pg.get_attribute("#tabs [data-tab=people]", "aria-pressed") == "true")
    pg.keyboard.press("Escape"); ok("people: closing brings the pins back, and the keyboard to the row", pg.locator(".pin").count() == had and not pg.locator("#detail").is_visible() and "Tipp" in pg.evaluate("document.activeElement.dataset.n"))
    ok("people: no ware or wish to accept has a pin of its own", pg.evaluate("![...document.querySelectorAll('.pin')].some((p) => p.item && (p.item.shop || p.item.n.startsWith('Accept: ')))"))
    shop = pg.evaluate("""() => { const p = [...document.querySelectorAll('.pin.face')].find((q) => q.who.by && q.querySelector('.many')); return p && [p.who.name, p.querySelector('.many').textContent]; }""")
    ok("people: a shop with several wares is one pin with their number", shop and int(shop[1]) > 1, shop)
    pg.evaluate("(n) => [...document.querySelectorAll('.pin.face')].find((q) => q.who.name === n).click()", shop[0]); ok("people: a click on it opens their page", pg.inner_text("#detail h2") == shop[0]); pg.keyboard.press("Escape")
    pg.fill("#q", "snitch pick"); ok("people: found by what they sell", [r.split("\n")[0] for r in pg.locator("#rows .row").all_inner_texts()] == ["Grindle"], pg.inner_text("#rows")); pg.click("#rows .row"); pg.click("#detail .ware:has-text('Snitch Pick')"); ok("people: a ware opens its page, and back", pg.inner_text("#detail h2") == "Snitch Pick" and "Grindle" in pg.inner_text(".back.to")); pg.click(".back.to"); pg.wait_for_timeout(300); pg.screenshot(path=f"{out}/ui-people-shop.png"); pg.keyboard.press("Escape"); pg.fill("#q", "")
    prince = "[...document.querySelectorAll('.pin.face')].filter((q) => q.who.name === 'Green Prince')"
    ok("people: the Green Prince has a pin among the others", pg.evaluate(prince + ".length") == 1 and pg.locator(".pin").count() > 1); pg.evaluate(prince + "[0].click()"); pg.wait_for_timeout(300)
    ok("people: his page says where he is", "Verdania" in pg.inner_text("#detail") and "Craw Lake" in pg.inner_text("#detail") and pg.locator(".pin").count() == 1, pg.inner_text("#detail")); pg.screenshot(path=f"{out}/ui-people-prince.png"); pg.keyboard.press("Escape")
    odd = pg.evaluate("""() => { const bad = []; for (const p of SSMAP.people) { SSMAP.show(null, null, true, p); const d = document.querySelector('#detail'), n = p.wares.length + (p.more || []).length; if (/undefined|null|NaN/.test(d.innerText) || d.querySelectorAll('.ware').length !== n || d.querySelectorAll('.wish').length !== p.wishes.length || !(n + p.wishes.length || p.says) || !p.at || d.scrollWidth > d.clientWidth + 1) bad.push(p.name); } SSMAP.show(null, null); return bad; }"""); ok("people: every page is sound and has a place", not odd, odd)


def dock(pg, b):
    """The sheet on an upright phone, a sidebar on its side or when asked for."""
    box = lambda s="#list": pg.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round); }", s)
    fits = lambda: pg.evaluate("[...document.querySelectorAll('html, .panel, #rows, #tabs, #list header')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.id || e.tagName)")
    sidebar = lambda w, h, s="#list": (r := box(s))[0] < 20 and r[2] < w * .65 and r[3] > h * .9
    for w, h in ((669, 435), (900, 400)):
        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(200); ok(f"dock {w}x{h}: a sidebar, no button", sidebar(w, h) and not pg.locator("#dock").is_visible() and not fits(), (box(), fits())); pg.screenshot(path=f"{out}/ui-dock-{w}.png")
    cdp = pg.context.new_cdp_session(pg); cdp.send("Emulation.setSafeAreaInsetsOverride", {"insets": {"top": 0, "left": 60, "right": 50, "bottom": 20}}); pg.wait_for_timeout(200); l, m = box(), box("#more")
    ok("dock on its side: clear of the camera and the home bar", l[0] >= 60 and l[1] + l[3] <= 380 and m[0] + m[2] <= 850, (l, m)); pg.screenshot(path=f"{out}/ui-dock-insets.png"); cdp.send("Emulation.setSafeAreaInsetsOverride", {"insets": {}})
    small = pg.evaluate("['#q', '#say'].filter((s) => parseFloat(getComputedStyle(document.querySelector(s)).fontSize) < 16)"); ok("dock: no text box makes iOS zoom in", not small, small)
    icon = pg.evaluate("(async () => { const i = new Image(); i.src = document.querySelector('link[rel=apple-touch-icon]').href; await i.decode(); return [i.naturalWidth, i.naturalHeight]; })()"); ok("dock: a Home Screen icon", icon == [180, 180], icon)
    for w, h in ((435, 669), (360, 740)):
        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(400); ok(f"dock {w}x{h}: a sheet at first", box()[2] == w and box()[3] < h * .6 and not fits(), (box(), fits())); pg.screenshot(path=f"{out}/ui-dock-{w}-sheet.png")
        pg.click("#dock"); pg.wait_for_timeout(300); ok(f"dock {w}x{h}: the button makes it a sidebar", sidebar(w, h) and not pg.locator("#grip").is_visible() and not fits(), (box(), fits())); pg.screenshot(path=f"{out}/ui-dock-{w}-side.png")
        pg.fill("#q", "a"); ok(f"dock {w}x{h}: tabs with counts fit", not fits(), fits()); pg.screenshot(path=f"{out}/ui-dock-{w}-search.png"); pg.fill("#q", "")
        pg.evaluate("SSMAP.pick(SSMAP.items.find((i) => i.route))"); pg.wait_for_timeout(300); d = box("#detail"); seen = pg.evaluate("(x) => [...document.querySelectorAll('.step.goal')].filter((e) => e.getBoundingClientRect().x > x).length", d[0] + d[2])
        ok(f"dock {w}x{h}: a route shows beside the sidebar", sidebar(w, h, "#detail") and seen == 1, (d, seen)); pg.screenshot(path=f"{out}/ui-dock-{w}-route.png"); pg.click("#detail .close")
        cut = pg.evaluate("""() => { const bad = []; for (const p of SSMAP.people) { SSMAP.show(null, null, true, p); if ([...document.querySelectorAll('#detail, #detail .shop, #detail .keeper, #detail .stock')].some((e) => e.scrollWidth > e.clientWidth + 1)) bad.push(p.name); } SSMAP.show(null, null); return bad; }"""); ok(f"dock {w}x{h}: no person's page is cut off", not cut, cut)
        pg.reload(); pg.wait_for_timeout(1500); ok(f"dock {w}x{h}: remembered", sidebar(w, h)); pg.click("#dock"); pg.wait_for_timeout(400); ok(f"dock {w}x{h}: and back to the sheet", box()[2] == w)


def journal(pg, b):
    pg.click("#tabs [data-tab=done]"); n = pg.evaluate("SSMAP.D.next.length"); ok("next: one to three, the first open", 1 <= n <= 3 and pg.locator(".trip").count() == n and pg.locator(".trip[open]").count() == 1, n)
    row = pg.locator(".trip[open] .row").first; name = row.get_attribute("data-n"); row.click(); ok("next: a stop opens with its route", pg.inner_text("#detail h2") == name and pg.locator(".step").count() > 0, name); pg.evaluate("SSMAP.show(null, null)")
    pg.click(".trip[open] > summary"); pg.click("#tabs [data-tab=items]"); pg.click("#tabs [data-tab=done]"); ok("next: one folded stays folded", pg.locator(".trip[open]").count() == 0)
    ok("hunts don't show on the map by themselves", pg.evaluate("[...document.querySelectorAll('.pin')].every((p) => !p.item || p.item.k !== 'Hunt')"))
    pg.click("#hj"); due = pg.evaluate("SSMAP.D.journal.filter((e) => !e.optional).length"); ok("journal: opens over the map", pg.locator("#journal").is_visible() and not pg.locator("#list").is_visible() and f"of {due} entries" in pg.inner_text("#journal .hero"))
    ok("journal: every entry listed", pg.locator(".entry").count() == pg.evaluate("SSMAP.D.journal.length")); pg.screenshot(path=f"{out}/ui-journal.png")
    pg.fill("#journal input", "mawling"); ok("journal: search", pg.locator(".entry").count() == 1); pg.click(".entry summary"); place = pg.inner_text(".entry .part span >> nth=0").split("\n")[0]; pg.click(".entry .part >> nth=0")
    ok("journal: a place leads to the map", not pg.locator("#journal").is_visible() and place in pg.inner_text("#detail h2") and pg.locator(".step").count() > 0, place); ok("the room lists what to hunt", "Mawling" in pg.inner_text("#detail"))
    was = pg.url; pg.click("#detail .row:has-text('Mawling')"); pg.click("#journal .back.to"); ok("the way back keeps the open place, in the address too", pg.url == was and place in pg.inner_text("#detail h2"), (was, pg.url))
    pg.click("#detail .row:has-text('Mawling')"); ok("and leads back to the entry, open", pg.locator(".entry[open]").get_attribute("data-n") == "Mawling"); pg.reload(); pg.wait_for_timeout(1000); ok("journal: outlasts a reload", pg.locator("#journal").is_visible())
    pg.keyboard.press("Escape"); ok("Escape goes back to the map", pg.locator("#list").is_visible() and pg.locator("#journal").is_hidden()); pg.go_back(); pg.wait_for_timeout(300); ok("and the browser's Back to the journal", pg.locator("#journal").is_visible())
    for w, h in ((1920, 1080), (951, 587), (390, 844), (320, 568), (844, 390)):
        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(200); pg.evaluate("document.querySelectorAll('#journal details').forEach((d) => { d.open = true; })")
        cut = pg.evaluate("[...document.querySelectorAll('#journal, #journal header, #journal .hero, .entry, .entry > summary, .entry .part')].filter((e) => e.scrollWidth > e.clientWidth + 1).length"); ok(f"journal {w}x{h}: nothing cut off", cut == 0, cut); pg.screenshot(path=f"{out}/ui-journal-{w}.png")
    pg.keyboard.press("Escape")
    for w, h in ((1920, 1080), (390, 844), (844, 390)):
        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(300); pg.click("#tabs [data-tab=done]"); pg.evaluate("document.querySelectorAll('.trip').forEach((d) => { d.open = true; })")
        cut = pg.evaluate("[...document.querySelectorAll('#rows, .trip, .trip > summary, .trip .row, #list header')].filter((e) => e.scrollWidth > e.clientWidth + 1).length"); ok(f"next {w}x{h}: nothing cut off", cut == 0, cut); pg.screenshot(path=f"{out}/ui-next-{w}.png")


PARTS = {f.__name__: f for f in (filters, wishes, wish_log, completion, journal, places, people, dock, feedback, reload, phone)}
if not sys.argv[4:]:
    runs = [subprocess.Popen([sys.executable, *sys.argv, n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in PARTS]
    with ThreadPoolExecutor(len(runs)) as pool:
        for n, r, text in zip(PARTS, runs, pool.map(lambda r: r.communicate()[0], runs)):
            print(f"--- {n}\n{text}", end="", flush=True)
            if r.returncode: failed.append(n)
    print("failing parts:", ", ".join(failed) or "none"); sys.exit(bool(failed))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe, args=["--disable-gpu"])
    c = b.new_context(viewport={"width": 1920, "height": 1080}, offline=True); pg = c.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None); pg.on("request", lambda r: reqs.append(r.url[:80]) if not r.url.startswith(("data:", "blob:")) else None)
    pg.goto(pathlib.Path(page).resolve().as_uri()); pg.wait_for_timeout(1500)
    PARTS[sys.argv[4]](pg, b); print(f"{sys.argv[4]} took {time.monotonic() - T0:.0f} s")
    ok("no script errors", not errs, errs); ok("only the page itself was requested", len(set(reqs)) == 1, set(reqs)); b.close()
sys.exit(bool(failed))

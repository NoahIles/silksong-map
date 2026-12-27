"""ui-check.py <chromium> <page.html> <out>: clicks through the page the way a player would.

Draw the page with SSMAP_CLAUDE_CWD=/tmp/ssmap-checkout so the feedback button shows."""
import sys, pathlib, urllib.parse
from playwright.sync_api import sync_playwright
exe, page, out = sys.argv[1:4]
failed = []
def ok(name, v, got=""):   # got: what to print beside it, never part of the verdict
    if not v: failed.append(name)
    print("PASS" if v else "FAIL", name, got or ("" if v is True else v))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe, args=["--disable-gpu"])
    c = b.new_context(viewport={"width": 1920, "height": 1080}, offline=True); pg = c.new_page(); errs, reqs = [], []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None); pg.on("request", lambda r: reqs.append(r.url[:80]) if not r.url.startswith(("data:", "blob:")) else None)
    pg.goto(pathlib.Path(page).resolve().as_uri()); pg.wait_for_timeout(1500)
    print(pg.evaluate("""() => SSMAP.D.items.filter((i) => i.at && i.at[2] === 'exact').map((i) => { const m = SSMAP.maskOf(i.scene); if (!m) return null; let d = 1e9; for (let k = 0; k < m.far.length; k++) if (m.far[k] > 0) d = Math.min(d, Math.hypot(m.x + k % m.w + .5 - i.at[0], m.y + Math.floor(k / m.w) + .5 - i.at[1])); return [i.n, +d.toFixed(1)]; }).filter((x) => x && x[1] > 2.5)"""))
    n0 = pg.locator(".pin").count(); want = pg.evaluate("SSMAP.items.filter((i) => i.at && i.c !== 'taken' && SSMAP.D.kinds.find((k) => k[0] === i.k)[2]).length"); ok("pins at start", n0 == want > 0, f"{n0} drawn, {want} expected")
    pg.fill("#q", pg.evaluate("SSMAP.items.find((i) => i.c !== 'taken' && !SSMAP.D.kinds.find((k) => k[0] === i.k)[2]).n.toLowerCase()")); ok("search reaches hidden kinds", pg.locator("#rows .row").count() >= 1 and pg.locator("#rows .row").first.inner_text()); pg.fill("#q", "zzz"); ok("empty search says so", "Nothing matches" in pg.inner_text("#rows")); pg.fill("#q", "")
    pg.click("#more summary"); pg.click("#verdicts .chip.c-reach"); ok("verdict filter hides", pg.locator(".pin.c-reach").count() == 0 and pg.locator("#rows .c-reach").count() == 0); pg.click("#verdicts .chip.c-reach")
    pg.click("#verdicts .chip.c-taken"); ok("taken shown on request", pg.locator(".pin.c-taken").count() > 10); pg.screenshot(path=f"{out}/ui-taken.png"); pg.click("#verdicts .chip.c-taken")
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
    q = pg.evaluate("SSMAP.D.quest"); parts = lambda: pg.evaluate("SSMAP.D.quest.parts")
    pg.click("#kinds .group button:has-text('Hide all')"); pg.click("#kinds .chip[data-key='Quest item']")
    ok("quest item chip shows just the wish's parts", pg.locator(".pin").count() == len(parts()) == 4, pg.locator(".pin").count())
    pg.evaluate("(n) => SSMAP.pick(SSMAP.items.find((i) => i.n === n))", "Hermit's Soul"); pg.wait_for_timeout(300); card = pg.inner_text("#detail .shop")
    ok("quest card lists every part and what is had", all(n in card for n in parts()) and f"{q['name']}: 1 of 4 found" in card and card.count("Got it") == 1, card); pg.screenshot(path=f"{out}/ui-quest.png")
    pg.locator("#detail .ware:has-text(\"Maiden's Soul\")").click(); ok("a part opens its own page", pg.inner_text("#detail h2") == "Maiden's Soul"); pg.keyboard.press("Escape")
    pg.fill("#q", "silk and soul"); ok("search by the wish's name", pg.locator("#rows .row").count() == 4); pg.fill("#q", "")
    pg.evaluate("localStorage.clear()"); pg.reload(); pg.wait_for_timeout(1500); pg.click("#more summary")   # back to the defaults for what follows
    ok("caravan pin", pg.locator(".caravan").is_visible())
    clear = pg.evaluate("""() => { const c = SSMAP.D.caravan.at, m = SSMAP.map.latLngToContainerPoint([-c[1], c[0]]), r = document.querySelector('.caravan').getBoundingClientRect(); return m.y - r.bottom; }"""); ok("caravan pin stands clear of its place", clear >= 20, clear)
    pg.click("#layers .chip:has-text('Caravan')"); ok("caravan chip hides it", pg.locator(".caravan").count() == 0); pg.click("#layers .chip:has-text('Caravan')")
    pg.click("#tuck"); ok("tuck hides the list", not pg.locator("#list").is_visible() and pg.locator("#untuck").is_visible()); ok("filters stay when tucked", pg.locator("#more summary").is_visible()); pg.screenshot(path=f"{out}/ui-tucked.png"); pg.click("#untuck"); ok("untuck brings it back", pg.locator("#list").is_visible() and not pg.locator("#untuck").is_visible())
    pg.click("#more summary")
    pg.locator(".pin.c-reach").nth(3).hover(); pg.wait_for_timeout(200); ok("tooltip", pg.locator(".leaflet-tooltip").first.inner_text()); pg.locator(".pin.c-reach").nth(3).click(); ok("pin click opens route", pg.locator("#detail h2").inner_text())
    ok("link holds the target", pg.url.split("#")[1]); pg.locator("#detail li").nth(2).click(); pg.wait_for_timeout(700); pg.screenshot(path=f"{out}/ui-step.png"); ok("step click zooms", pg.evaluate("SSMAP.map.getZoom()") >= 2.4)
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
    link = lambda: (pg.evaluate("document.querySelector('#ask').addEventListener('click', (e) => e.preventDefault(), { once: true })"), pg.click("#ask"), urllib.parse.parse_qs(urllib.parse.urlsplit(pg.get_attribute("#ask", "href")).query))[2]
    pg.keyboard.press("Escape"); pg.click("#fix summary"); pg.click("#say"); pg.keyboard.type("bench a/b & \"c\"?"); ok("slash stays in the note", pg.input_value("#say") == 'bench a/b & "c"?'); q = link()
    ok("session link, nothing picked", q["cwd"] == ["/tmp/ssmap-checkout"] and 'bench a/b & "c"?' in q["q"][0] and "Selected" not in q["q"][0], q)
    pg.evaluate("() => SSMAP.pick(SSMAP.items.filter((i) => i.route).sort((a, b) => JSON.stringify(b.route).length - JSON.stringify(a.route).length)[0])"); pg.fill("#say", "\u00e9" * 2000); t = link()["q"][0]
    ok("session link holds the route", "Selected: " in t and "Route shown: 1. " in t, t[:200]); ok("longest prompt fits the 5000 limit", len(t) <= 5000, len(t)); pg.fill("#say", "The pin is off"); pg.screenshot(path=f"{out}/ui-feedback.png")
    pg.keyboard.press("Escape"); pg.goto(pg.url.split("#")[0]); pg.reload(); pg.wait_for_timeout(1500); pg.click("#more summary")
    flipped = ("#verdicts .chip.c-taken", "#kinds .chip:has-text('Boss')", "#layers .chip:has-text('Benches')")
    state = lambda: [pg.get_attribute(s, "aria-pressed") for s in flipped]
    for s in flipped: pg.click(s)
    seen = lambda: (state(), pg.locator(".pin").count(), pg.locator(".spot").count())
    before = seen(); pg.reload(); pg.wait_for_timeout(1500)
    ok("filters survive a reload", seen() == before, [before, seen()])
    ok("no script errors", not errs, errs); ok("only the page itself was requested", len(set(reqs)) == 1, set(reqs)); b.close()
sys.exit(bool(failed))

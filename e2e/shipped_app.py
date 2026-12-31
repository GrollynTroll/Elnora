"""Builds the interface exactly the way the release does and drives it in headless Chrome."""
import contextlib, functools, http.server, os, re, shutil, subprocess, sys, tempfile, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(target: Path) -> Path:
    """Same steps as the release workflow: interface.html, then fit.py, plus public/."""
    shutil.copytree(ROOT / "public", target, dirs_exist_ok=True)
    shutil.copytree(ROOT / "app-ui", target / "app-ui")
    shutil.copy(ROOT / "app-ui/interface.html", target / "index.html")
    subprocess.run([sys.executable, "app-ui/fit.py"], cwd=target, check=True)
    return target


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextlib.contextmanager
def served():
    with tempfile.TemporaryDirectory() as tmp:
        root = build(Path(tmp))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(root)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}/"
        finally:
            server.shutdown()


@contextlib.contextmanager
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL", "chrome"))
        try:
            yield b
        finally:
            b.close()


def new_page(b, url, calm=True):
    ctx = b.new_context(viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True)
    # The tests must not depend on the network.
    ctx.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    ctx.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    if calm:
        ctx.add_init_script(
            "if(!localStorage.getItem('elnora.settings.v1')){localStorage.setItem('elnora.xmas.2026','1');"
            "localStorage.setItem('elnora.settings.v1',JSON.stringify({theme:'dark',calmMode:true,groupByFives:true,defaultOptionCount:4}))}"
        )
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector(".home-bar")
    page.wait_for_selector(".intro-overlay", state="detached", timeout=10000)
    return page


# Write records straight into the app's own database (it must already have been opened once).
PUT = """async (rows) => {
  const db = await new Promise((res, rej) => { const r = indexedDB.open('elnora'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error) });
  const tx = db.transaction(Object.keys(rows), 'readwrite');
  for (const [store, list] of Object.entries(rows)) for (const v of list) tx.objectStore(store).put(v);
  await new Promise((res, rej) => { tx.oncomplete = res; tx.onerror = () => rej(tx.error) });
  db.close();
}"""

GET = """async (store) => {
  const db = await new Promise((res, rej) => { const r = indexedDB.open('elnora'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error) });
  const q = db.transaction(store).objectStore(store).getAll();
  const out = await new Promise((res, rej) => { q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error) });
  db.close();
  return out;
}"""


def seed_tome(page, tome_id="t1", questions=20, answers=0, drawings=0, strokes_per_drawing=3, **extra):
    folder = {"id": tome_id, "name": "Seeded " + tome_id, "questionCount": questions, "optionCount": 4,
              "createdAt": 1, "updatedAt": 1, **extra}
    stroke = {"c": "#1C1B18", "w": 8, "s": True, "p": [[100 + i * 6, 200 + (i % 9) * 11, 0.5] for i in range(60)]}
    page.evaluate(PUT, {
        "folders": [folder],
        "answers": [{"key": f"{tome_id}:{q}", "folderId": tome_id, "q": q, "a": q % 4} for q in range(1, answers + 1)],
        "drawings": [{"key": f"{tome_id}:{q}", "folderId": tome_id, "q": q, "updatedAt": 1,
                      "data": {"v": 1, "w": 1000, "h": 1600, "strokes": [stroke] * strokes_per_drawing}}
                     for q in range(1, drawings + 1)],
    })
    page.reload()
    page.wait_for_selector(".home-bar")
    page.wait_for_selector(".intro-overlay", state="detached", timeout=10000)


def open_tome(page, tome_id="t1"):
    page.click(f"[aria-label='Open Seeded {tome_id}']")


# ---- tests -------------------------------------------------------------------

def edit_setup(page, count):
    page.click("[aria-label='Options for Seeded t1']")
    page.click("text=Edit setup")
    page.get_by_label("Number of questions").fill(str(count))


def test_loads_cleanly_under_the_content_security_policy(b, url):
    page = new_page(b, url, calm=False)
    blocked = []
    page.on("console", lambda m: "Content Security Policy" in m.text and blocked.append(m.text))
    page.add_init_script("document.addEventListener('securitypolicyviolation',e=>console.log('Content Security Policy '+e.violatedDirective+' '+e.blockedURI))")
    page.reload()
    page.wait_for_selector(".home-bar")
    assert page.locator("meta[http-equiv='Content-Security-Policy']").count() == 1
    assert not blocked, blocked
    # and the policy really is in force
    assert page.evaluate("fetch('https://example.com').then(()=>'sent',()=>'blocked')") == "blocked"


def test_a_damaged_drawing_does_not_blank_the_app(b, url):
    page = new_page(b, url)
    seed_tome(page, drawings=2)
    bad = [{"key": "t1:3", "folderId": "t1", "q": 3, "data": {"v": 1}, "updatedAt": 1},
           {"key": "t1:4", "folderId": "t1", "q": 4, "data": None, "updatedAt": 1}]
    page.evaluate(PUT, {"drawings": bad})
    open_tome(page)
    page.wait_for_selector(".row .bubble")
    assert page.locator(".row .dthumb-svg").count() == 2
    assert len(page.evaluate(GET, "drawings")) == 4, "damaged records must stay in storage"
    assert not page.errors, page.errors


def test_edit_setup_cannot_delete_before_warning(b, url):
    page = new_page(b, url)
    seed_tome(page, questions=500, answers=500, drawings=150)
    page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": 6})
    edit_setup(page, 5)
    # Sample the button the instant it could be tapped.
    seen = page.evaluate("""() => new Promise(done => { const look = () => {
        const b = [...document.querySelectorAll('button')].find(b => ['Save','Apply and delete'].includes(b.textContent));
        if (b.disabled) return requestAnimationFrame(look); done(b.textContent) }; look() })""")
    assert seen == "Apply and delete", seen
    page.click("role=button[name='Cancel']")
    assert len(page.evaluate(GET, "answers")) == 500
    edit_setup(page, 5)
    page.click("role=button[name='Apply and delete']")
    page.wait_for_selector("role=dialog", state="detached")
    assert len(page.evaluate(GET, "answers")) == 5
    assert len(page.evaluate(GET, "drawings")) == 5
    assert not page.errors, page.errors


def test_completion_interrupted_earlier_is_repaired(b, url):
    page = new_page(b, url)
    seed_tome(page, questions=5, answers=2)
    page.evaluate(PUT, {"submissions": [{"folderId": "t1", "completedAt": 123, "questionCount": 5, "optionCount": 4,
                                         "answers": {"1": 1}, "notes": {}, "drawings": {"2": {"v": 1}}}]})
    open_tome(page)
    page.click("role=button[name=/complete test/i]")
    page.locator("role=dialog").get_by_role("button", name=re.compile("complete", re.I)).click()
    page.wait_for_selector("text=To review")
    assert page.evaluate(GET, "folders")[0]["completedAt"] == 123
    assert not page.errors, page.errors


def test_render_failure_offers_a_way_back(b, url):
    page = new_page(b, url)
    seed_tome(page, completedAt=5)
    page.evaluate(PUT, {"submissions": [{"folderId": "t1", "completedAt": 5, "questionCount": 20, "optionCount": 4,
                                         "answers": None, "notes": None, "drawings": {}}]})
    open_tome(page)
    page.click("role=button[name='Back to library']")
    page.wait_for_selector(".home-bar")


def test_drawing_and_note_are_saved(b, url):
    page = new_page(b, url)
    seed_tome(page)
    open_tome(page)
    page.click("[aria-label='Edit drawing for question 1'], [aria-label='Add drawing to question 1'], [aria-label='Add drawing for question 1']")
    page.wait_for_selector(".draw-screen .page")
    page.wait_for_timeout(400)
    box = page.locator(".draw-screen .page").bounding_box()
    page.mouse.move(box["x"] + 30, box["y"] + 30)
    page.mouse.down()
    page.mouse.move(box["x"] + 120, box["y"] + 90, steps=8)
    page.mouse.up()
    page.locator(".draw-screen").get_by_role("button", name=re.compile("^(save|done)", re.I)).click()
    page.wait_for_selector(".row .dthumb-svg")
    assert len(page.evaluate(GET, "drawings")[0]["data"]["strokes"]) == 1
    assert not page.errors, page.errors


def test_newest_changelog_entry_is_current(b, url):
    page = new_page(b, url)
    page.goto(url + "#/updates")
    page.wait_for_selector(".log-card")
    assert page.locator(".log-card em").count() == 1
    assert page.locator(".log-card").first.locator("em").count() == 1


if __name__ == "__main__":
    failed = 0
    with served() as url, browser() as b:
        for name, test in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
            try:
                test(b, url)
                print("PASS", name, flush=True)
            except Exception as e:
                failed += 1
                print("FAIL", name, type(e).__name__, str(e)[:600], flush=True)
            finally:
                for c in b.contexts:
                    c.close()
    sys.exit(1 if failed else 0)

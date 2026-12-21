"""Browser assertions shared by the loopback app and the unplugged interview ZIP."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZipFile

from corpus import CLOCKS
from portfolio import KIT, verify
from readiness import BRIEFS, ROOT


def check_layout(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator(".rail").first.bounding_box()["width"] > 160


def play(page, *, offline=False, refresh=False):
    page.set_default_timeout(6000)
    page.locator(".stats").wait_for()
    assert page.locator(".stats b").all_text_contents() == ["0", "0", "0"]
    assert page.locator(".outcome b").all_text_contents() == [
        "Too late",
        "Outside window",
        "Outside window",
    ]
    assert page.locator("select option").count() == len(CLOCKS)
    if not offline:
        page.screenshot(path="tmp/v10-desktop.png", full_page=True)
        if refresh:
            page.screenshot(path="samples/portfolio/dashboard.png", full_page=True)
    for profile, fields in CLOCKS.items():
        page.select_option("select", profile)
        assert page.locator(".source code").all_text_contents() == [*fields, "available"]
    page.select_option("select", "sentinel")
    page.locator("#next").press("Enter")
    assert page.locator(".stats b").all_text_contents() == ["1", "0", "0"]
    page.get_by_role("button", name="20 min").click()
    assert page.locator(".stats b").all_text_contents() == ["2", "1", "0"]
    page.locator("#next").click()
    assert page.locator(".clocks strong").last.inner_text() == "10:10:00"
    assert page.locator(".stats b").all_text_contents() == ["1", "0", "0"]
    page.get_by_role("button", name="+121s").click()
    assert page.locator(".clocks strong").last.inner_text() == "10:10:01"
    assert page.locator(".stats b").all_text_contents() == ["0", "0", "0"]
    for lang in ("en", "zh-HK"):
        if lang == "zh-HK":
            page.locator("#language").click()
            assert "漏報" in page.locator("h1").inner_text()
        assert page.locator("html").get_attribute("lang") == lang
        if offline:
            with page.expect_popup() as event:
                page.locator("header a").click()
            guide = event.value
            guide.wait_for_url("**/briefs/" + lang + ".html", timeout=6000)
            assert guide.locator("html").get_attribute("lang") == lang
            assert guide.locator("article").count() == 3
            assert guide.locator("tbody tr").count() == 5
            assert guide.evaluate("window.opener === null")
            guide.close()
        else:
            with page.expect_download() as event:
                page.locator("header a").click()
            assert event.value.path().read_bytes() == (ROOT / BRIEFS[lang]).read_bytes()
        for width in (320, 390, 680, 850, 1024, 1280):
            page.set_viewport_size({"width": width, "height": 880})
            check_layout(page)
            if not offline and lang == "zh-HK" and width in (320, 390, 1280):
                page.screenshot(path=f"tmp/v10-zh-{width}.png", full_page=True)
    page.locator("summary").click()
    assert "+121" in page.locator("details p").inner_text()
    page.locator("#next").click()
    assert page.locator(".clocks strong").last.inner_text() == "10:08:00"
    assert page.locator("nav button").first.get_attribute("aria-pressed") == "true"


def check_showcase(browser, workspace, refresh=False):
    Path("tmp").mkdir(exist_ok=True)
    with workspace.expect_popup() as event:
        workspace.locator(".demoLink").click()
    page = event.value
    page.wait_for_url("**/demo", timeout=6000)
    assert urlsplit(page.url).path == "/demo"
    assert page.evaluate("window.opener === null")
    page.close()

    for offline in (False, True):
        with TemporaryDirectory(dir="tmp") as folder:
            if offline:
                verify()
                with ZipFile(KIT) as archive:
                    archive.extractall(folder)
                url = (Path(folder).resolve() / "index.html").as_uri()
            else:
                url = workspace.url.split("#")[0].rstrip("/") + "/demo"
            context = browser.new_context(
                viewport={"width": 1280, "height": 880}, offline=offline, reduced_motion="reduce"
            )
            context.add_init_script("""
                for (const key of ['localStorage', 'sessionStorage', 'indexedDB']) {
                    Object.defineProperty(window, key, {get(){ throw new Error("Demo accessed " + key) }})
                }
            """)
            page = context.new_page()
            errors, requests = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("request", lambda req: requests.append(req.url))
            try:
                page.goto(url)
                play(page, offline=offline, refresh=refresh)
                assert not errors, errors
                assert all(req.startswith(url.rsplit("/", 1)[0] + "/") for req in requests), requests
                assert all(
                    req == url or req.endswith(("demo.css", "demo.js", "en.pdf", "zh-HK.pdf"))
                    for req in requests
                ), requests
            finally:
                context.close()
    print("Demo passed with storage blocked. Both PDF downloads and offline speaking guides verified.")

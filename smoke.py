"""Optional browser check. Starts and stops its own loopback server."""
import argparse
import json
import socket
import threading
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
from stage_smoke import check_stage
from app import app, NAME
from reporting import BROWSER_CHANNEL
from coverage_demo import demo_plan
from rule_smoke import check_rules
from trend_smoke import check_trends
from showcase_smoke import check_showcase
import uvicorn


def check_reports_and_history(browser, page):
    Path("tmp").mkdir(exist_ok=True)
    page.get_by_role("button", name="Reports", exact=True).click()
    page.get_by_label("Report language").select_option("zh-HK")
    assert page.get_by_label("Mask identifiers").is_checked()
    page.locator(".investigations").screenshot(path="tmp/report-options.png")
    with page.expect_download(timeout=30000) as pdf:
        page.get_by_role("button", name="Download PDF").click()
    data = pdf.value.path().read_bytes()
    assert data.startswith(b"%PDF-") and len(data) > 10000
    with page.expect_download() as html:
        page.get_by_role("button", name="Download HTML").click()
    doc = html.value.path().read_text(encoding="utf8")
    assert "管理層摘要" in doc and "LAB-001" not in doc and "EV-01" not in doc
    preview = browser.new_page(viewport={"width":390, "height":850}, java_script_enabled=False)
    preview.set_default_timeout(6000)
    preview.set_content(doc)
    preview.get_by_role("link", name="技術調查").click()
    preview.locator(".context").first.wait_for()
    preview.check("#compact")
    assert not preview.locator(".context").first.is_visible()
    assert preview.evaluate("document.documentElement.scrollWidth <= innerWidth")
    preview.close()
    page.get_by_label("Report audience").select_option("executive")
    page.get_by_label("Mask identifiers").uncheck()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as internal:
        page.get_by_role("button", name="Download HTML").click()
    doc = internal.value.path().read_text(encoding="utf8")
    assert "LAB-001" in doc and "證據附錄" not in doc
    history = page.get_by_role("button", name="Investigation history", exact=True)
    history.click()
    page.get_by_label("Snapshot name").fill("Original")
    page.get_by_label("Review notes").fill("Check receipt times")
    page.get_by_role("button", name="Save snapshot").click()
    original = page.get_by_label("Compare Original")
    original.wait_for()
    page.reload()
    page.locator(".metrics").wait_for()
    page.get_by_text("02 QRadar visibility", exact=True).click()
    history.click()
    page.get_by_role("button", name="Load history").click()
    original.wait_for()
    assert "Check receipt times" in page.locator(".snapshots").inner_text()
    page.get_by_label("Snapshot name").fill("Second")
    page.get_by_label("Investigation status").select_option("Needs evidence")
    page.get_by_role("button", name="Save snapshot").click()
    second = page.get_by_label("Compare Second")
    second.wait_for()
    search = page.get_by_label("Filter history")
    search.fill("check RECEIPT")
    assert original.count() == 1 and second.count() == 0
    original.check()
    search.fill("needs evidence")
    second.check()
    assert "Original → Second" in page.locator(".comparison h2").inner_text()
    assert "Needs evidence" in page.locator(".comparison").inner_text()
    assert page.locator(".difference").count() > 0
    assert "Different case IDs" in page.locator(".comparison").inner_text()
    page.locator(".investigations").screenshot(path="tmp/history-review.png")
    page.set_viewport_size({"width":390, "height":850})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width":1280, "height":860})
    search.fill("")
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".snapshots section").filter(has=second).get_by_role("button", name="Delete").click()
    second.wait_for(state="detached")
    assert page.locator(".comparison").count() == 0
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Reopen", exact=True).click()
    page.get_by_role("heading", name="Reopened snapshot").wait_for()
    page.locator(".metrics").wait_for()
    assert json.loads(page.get_by_label("Case JSON", exact=True).input_value())["case_id"] == "LAB-001"
    page.get_by_label("Trial minutes").fill("20")
    history.click()
    page.get_by_label("Snapshot name").fill("Twenty minutes")
    page.get_by_role("button", name="Save snapshot").click()
    page.get_by_label("Compare Twenty minutes").wait_for()
    original.check()
    page.get_by_label("Compare Twenty minutes").check()
    comparison = page.locator(".comparison").inner_text()
    assert "0 changed findings" in comparison
    assert "10 min · RECOVERED_IN_REPLAY" in comparison and "20 min · REVIEW" in comparison
    assert "Repeated 1" in comparison and "deduplication" in comparison
    assert "Different case IDs" not in comparison
    page.locator(".comparison").screenshot(path="tmp/trial-review.png")
    page.get_by_text("01 Late arrival", exact=True).click()
    page.locator(".metrics").wait_for()


def check_coverage(browser, page, refresh=False):
    button = lambda name: page.get_by_role("button",name=name,exact=True)
    button("Coverage").click()
    matrix = page.locator(".socMatrix")
    matrix.wait_for()
    assert matrix.locator("td button").count() == 92
    assert "65.2" in page.locator(".socScore").inner_text()
    assert "300 of 460" in page.locator(".socScore").inner_text()
    assert "LATE_ARRIVAL" in page.locator(".socInspector").inner_text()
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path="tmp/coverage-dashboard.png",full_page=True)
    if refresh:
        page.screenshot(path="samples/coverage/dashboard.png",full_page=True)
    page.set_viewport_size({"width":390,"height":850})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path="tmp/coverage-mobile.png")
    page.set_viewport_size({"width":320,"height":740})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    button("T1098.003 Splunk Failed").click()
    assert "approved activity" in page.locator(".socInspector").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width":1280,"height":860})
    button("T1078.004 Sentinel Failed").click()
    assert "Reconcile recorded alerts" in page.locator(".socInspector").inner_text()
    page.get_by_label("Coverage state").select_option("failed")
    assert matrix.locator("td button:enabled").count() == 12
    page.get_by_label("ATT&CK tactic").select_option("TA0006")
    page.get_by_label("Coverage profile").select_option("qradar")
    assert matrix.locator("td button:enabled").count() == 1
    assert "67.5" in page.locator(".socScore").inner_text()
    page.get_by_label("Find technique or rule").fill("no-such-id")
    page.locator(".socEmpty").wait_for()
    page.get_by_label("Find technique or rule").fill("LAB-01-01")
    matrix.wait_for()
    button("Export reports").click()
    page.get_by_label("Coverage report language").select_option("zh-HK")
    with page.expect_download(timeout=30000) as download:
        button("Coverage PDF").click()
    pdf = download.value.path().read_bytes()
    assert pdf.startswith(b"%PDF-") and len(pdf)>10000
    with page.expect_download() as download:
        button("Coverage HTML").click()
    html = download.value.path().read_text(encoding="utf8")
    assert "65.2" in html and "覆蓋矩陣" in html and "LAB-" not in html
    doc = browser.new_page(viewport={"width":390,"height":850},java_script_enabled=False)
    doc.set_default_timeout(6000)
    doc.set_content(html)
    assert doc.locator(".grid a").count() == 44
    doc.locator('.grid a[href="#review-0"]').click()
    assert doc.locator(":target").get_attribute("id") == "review-0"
    doc.locator("#review-0 a").first.click()
    assert doc.locator(":target").get_attribute("id") == "A01"
    assert doc.evaluate("document.documentElement.scrollWidth <= innerWidth")
    doc.close()
    page.get_by_label("Navigator layer scope").select_option("sentinel")
    with page.expect_download() as layer:
        button("Navigator layer JSON").click()
    payload=json.loads(layer.value.path().read_bytes())
    assert payload["versions"]["layer"]=="4.5" and payload["domain"]=="enterprise-attack"
    assert len(payload["techniques"])==7
    assert all("sentinel" in t["comment"] and "qradar" not in t["comment"] for t in payload["techniques"])
    page.once("dialog",lambda d:d.accept())
    button("Replay LAB-01-01 incident 1").click()
    page.get_by_role("heading",name="Replay LAB-01-01-POS").wait_for()
    assert "LATE ARRIVAL" in page.locator("button.track").first.inner_text().upper()
    button("Coverage").click()
    button("Manage scope").click()
    page.get_by_label("Enterprise technique").fill("T1110.001")
    page.get_by_label("Expected label").select_option("incident")
    button("Start local review").click()
    button("Add to review").wait_for()
    assert matrix.locator("td button").count()==1
    with page.expect_download() as download:
        page.once("dialog",lambda d:d.accept())
        button("Save portfolio JSON").click()
    local=json.loads(download.value.path().read_bytes())
    assert len(local["rules"])==1 and local["rules"][0]["id"]=="LAB-01-01"
    upload=page.get_by_label("Open portfolio JSON")
    def send(payload):
        upload.set_input_files({"name":"review.json","mimeType":"application/json",
                                "buffer":json.dumps(payload).encode()})
    page.once("dialog",lambda d:d.accept())
    send({"version":1,"scope":[],"rules":[]})
    page.locator(".soc [role=alert]").wait_for()
    assert matrix.locator("td button").count()==1
    local["rules"][0]["tests"].append(demo_plan()["rules"][0]["tests"][1])
    page.once("dialog",lambda d:d.accept())
    send(local)
    button("Replay LAB-01-01 benign 2").wait_for()
    assert "3 of 5 checks passed" in page.locator(".socScore").inner_text()
    page.once("dialog",lambda d:d.accept())
    button("Restore demo").click()
    button("Start local review").wait_for()
    assert matrix.locator("td button").count()==92
    button("Back to investigation").click()
    page.get_by_text("01 Late arrival",exact=True).click()
    page.locator(".metrics").wait_for()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-previews", action="store_true", help="Overwrite the synthetic README screenshots")
    args = parser.parse_args()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            with sync_playwright() as p:
                browser = p.chromium.launch(channel=BROWSER_CHANNEL, headless=True)
                page = browser.new_page(viewport={"width":1280, "height":860})
                page.set_default_timeout(6000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{port}")
                page.locator(".metrics").wait_for()
                assert "Baseline" in page.locator("[data-mode]").inner_text()
                page.locator("[data-search-evidence]").fill("EV-01")
                assert page.locator("[data-evidence-list] tbody tr").count() == 1
                page.locator("[data-search-evidence]").fill("nonexistent-synthetic-event")
                assert page.locator("[data-evidence-empty]").is_visible()
                page.locator("[data-clear-evidence]").click()
                assert page.locator("[data-evidence-list] tbody tr").count() == 2
                assert page.evaluate("document.activeElement.id === 'evidence-query'")
                if args.refresh_previews:
                    page.screenshot(path="preview.png", full_page=True)
                Path("tmp").mkdir(exist_ok=True)
                page.screenshot(path="tmp/current-investigation.png",full_page=True)
                check_stage(page, NAME)
                check_showcase(browser,page,args.refresh_previews)
                check_reports_and_history(browser, page)
                check_coverage(browser,page,args.refresh_previews)
                check_rules(browser,page,args.refresh_previews)
                check_trends(browser,page,args.refresh_previews)
                page.select_option("header select", "Asia/Hong_Kong")
                with page.expect_download() as event:
                    page.get_by_text("↓ Export findings").click()
                data = json.loads(event.value.path().read_bytes())
                assert data["tool"] == NAME
                assert data["runs"][0]["result"] == "LATE_ARRIVAL"
                assert page.locator(".steps button").count() == 7
                assert "18:05:00" in page.locator("button.track").first.inner_text()
                page.locator(".steps button").nth(2).click()
                page.locator(".inspect button").first.click()
                page.locator("button.track").nth(1).click()
                assert "outside window" in page.locator(".eventDetail summary").inner_text()
                page.get_by_role("button", name="Trial · 10m").click()
                assert "Trial" in page.locator("[data-mode]").inner_text()
                assert "not recorded alerts" in page.locator("[data-model-boundary]").inner_text()
                assert "matched" in page.locator(".eventDetail summary").inner_text()
                page.get_by_role("button", name="Focus window").click()
                assert page.locator("button.track").count() == 1
                page.get_by_label("Previous run").click()
                page.get_by_label("Trace event").select_option("EV-02")
                assert "other" in page.locator(".eventDetail summary").inner_text()
                page.get_by_role("button", name="All windows").click()
                assert page.locator("button.track").count() == 3
                page.get_by_label("Trial minutes").fill("5")
                page.locator(".metrics").wait_for()
                assert page.locator(".metrics b").last.inner_text() == "0"
                page.get_by_text("02 QRadar visibility").click()
                page.get_by_text("Map export columns", exact=False).click()
                page.check("#estimate")
                page.get_by_text("Apply mapping").click()
                page.get_by_text("MATCH_WITHOUT_ALERT", exact=True).first.wait_for()
                for title in ("11 QRadar export", "12 Sentinel export", "13 Splunk export"):
                    page.get_by_text(title, exact=True).click()
                    page.get_by_text("Import audit", exact=False).first.wait_for()
                    assert "attested" in page.locator("article summary").nth(2).inner_text()
                    assert "LATE ARRIVAL" in page.locator("button.track").first.inner_text().upper()
                page.get_by_text("14 OpenSearch partial").click()
                page.get_by_text("Coverage forced", exact=False).first.wait_for()
                page.get_by_text("13 Splunk export").click()
                page.locator("article input[type=file]").first.set_input_files({
                    "name":"sample.json","mimeType":"application/json",
                    "buffer":json.dumps({"results":[{"_time":"1796119260","result":"success",
                                                    "available":1796119320}]}).encode()})
                page.get_by_text("Demo runs cleared", exact=False).wait_for()
                assert page.locator(".metrics").count() == 0
                page.get_by_label("Load executions").set_input_files({
                    "name":"runs.csv","mimeType":"text/csv",
                    "buffer":b"at,end,status,alerts\n2026-12-01T10:05:00Z,2026-12-01T10:05:00Z,ok,0"})
                page.get_by_text("MATCH_WITHOUT_ALERT", exact=True).first.wait_for()
                assert "unverified" in page.locator("article summary").nth(2).inner_text()
                page.get_by_text("15 Shared dependency", exact=True).click()
                page.locator(".graph svg").wait_for()
                assert page.locator(".patterns button").count() == 2
                assert "Execution status: failed" in page.locator(".causes section").inner_text()
                page.get_by_text("Trace run 3").click()
                assert page.locator("button.track").nth(2).get_attribute("aria-pressed") == "true"
                page.locator(".ranks button").nth(1).click()
                assert "AR-11" in page.locator(".causes section").inner_text()
                if args.refresh_previews:
                    page.locator(".diagnostics").screenshot(path="diagnostics.png")
                page.get_by_role("button", name="Inspect AZ-sign-in").press("Enter")
                assert "RECOVERED IN REPLAY" in page.locator(".validation").inner_text()
                assert "AZ-12" in page.locator(".eventDetail summary").inner_text()
                page.get_by_role("button", name="Inspect SP-access").click()
                assert "Reported alerts: 0" in page.locator(".causes section").inner_text()
                page.locator(".patterns button").filter(has_text="QR-login").click()
                assert "AR-11" in page.locator(".eventDetail summary").inner_text()
                page.get_by_text("16 Counterevidence", exact=True).click()
                page.locator(".ranks button").last.click()
                assert "Counterevidence" in page.locator(".causes section").inner_text()
                page.get_by_text("17 Duplicate risk", exact=True).click()
                assert "deduplication" in page.locator(".validation").inner_text()
                page.get_by_text("Benchmark lab", exact=True).click()
                page.get_by_text("Gates passed", exact=True).wait_for()
                page.locator(".bench .delta").filter(has_text="TN → FP").click()
                assert page.locator(".bench tbody tr").count() == 4
                page.select_option('[aria-label="Benchmark profile"]', "qradar")
                page.evaluate("window.scrollTo(0,0)")
                if args.refresh_previews:
                    page.screenshot(path="benchmarks/dashboard.png",full_page=True)
                page.locator(".bench tbody button").first.click()
                page.locator(".ruleList button").last.wait_for()
                assert "qradar" in page.locator(".ruleList button").first.inner_text()
                assert "BELOW THRESHOLD" in page.locator("button.track").first.inner_text()
                page.locator(".ruleList button").last.click()
                assert "MATCH" in page.locator("button.track").first.inner_text()
                page.get_by_text("Benchmark lab", exact=True).click()
                page.get_by_label("Outcome filter").select_option("all")
                page.get_by_label("Search scenarios").fill("S1-3-300")
                assert page.locator(".bench tbody tr").count() == 1
                page.get_by_text("Try another rule",exact=False).click()
                page.locator(".experiment input[name=count]").fill("9")
                page.get_by_text("Run comparison",exact=True).click()
                page.get_by_text("Gates failed",exact=True).wait_for()
                assert "New missed incidents" in page.locator(".bench [role=alert]").inner_text()
                with page.expect_download() as trial:
                    page.get_by_text("Export JSON ↓",exact=True).click()
                assert json.loads(trial.value.path().read_bytes())["rules"]["candidate"]["threshold"] == 9
                page.get_by_text("Restore snapshot").click()
                page.get_by_text("Gates passed",exact=True).wait_for()
                page.set_viewport_size({"width":390, "height":850})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_text("Back to investigation", exact=True).click()
                for btn in page.locator("aside button").all()[:-2]:
                    btn.click()
                    page.locator(".metrics").wait_for()
                    assert page.locator(".steps button").count() == 7
                    page.locator(".steps button").last.click()
                    assert "Ticket" in page.locator(".inspect").inner_text()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_text("Case editor", exact=False).click()
                page.locator("textarea").fill("{")
                page.get_by_role("button",name="Run analysis").click()
                page.locator("[role=alert]").wait_for()
                assert not errors, errors
                browser.close()
                print(NAME, "browser checks OK")
        finally:
            server.should_exit = True
            thread.join(3)


if __name__ == "__main__":
    main()

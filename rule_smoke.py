"""Browser workflow for the Detection-as-Code workspace, including failure paths."""

import json
from pathlib import Path


def check_rules(browser, page, refresh=False):
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    alert = page.locator(".rp [role=alert]")

    def dialog():
        page.once("dialog", lambda d: d.accept())

    def upload(name, content):
        page.get_by_label(name + " file", exact=True).set_input_files(
            dict(
                name="input.yml" if "YAML" in name else "package.json",
                mimeType="text/plain",
                buffer=content,
            )
        )

    def fill(actor, note):
        page.get_by_label("Recorded by").fill(actor)
        page.get_by_label("Reason", exact=True).fill(note)

    def layout(width, name):
        page.set_viewport_size({"width": width, "height": 830})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        page.screenshot(path="tmp/rule-" + name + ".png", full_page=True, animations="disabled")

    def record(actor, note):
        fill(actor, note)
        button("Record decision").click()

    def snapshot():
        dialog()
        with page.expect_download() as event:
            button("Save package").click()
        return event.value.path().read_bytes()

    button("Rules").click()
    button("View R3 approved").wait_for()
    assert "100" in page.locator(".rpScore").inner_text()
    assert "R1" in page.locator(".rpGate").inner_text()
    assert "24" in page.locator(".rpSummary").inner_text()
    page.evaluate("window.scrollTo(0,0)")
    layout(1320, "dashboard")
    if refresh:
        page.screenshot(path="samples/rules/dashboard.png", full_page=True, animations="disabled")
    layout(390, "phone")
    layout(320, "narrow")
    assert page.locator(".rpTable").evaluate("node=>node.scrollWidth<=node.clientWidth")
    assert button("Trace QRadar S7-3-300").evaluate("node=>node.getBoundingClientRect().right<=innerWidth")
    button("View R2 rejected").click()
    page.locator(".rpGate .fail").wait_for()
    assert "80" in page.locator(".rpScore").inner_text()
    button("Quality checks").click()
    assert page.locator(".rpChecks td.fail").count() == 2
    layout(320, "quality")
    page.set_viewport_size({"width": 1280, "height": 860})
    button("Rule diff 2").click()
    assert "lookback" in page.locator(".rpDiff").inner_text()
    assert "5" in page.locator(".rpDiff").inner_text() and "10" in page.locator(".rpDiff").inner_text()
    button("View R3 approved").click()
    page.locator(".rpDiff").get_by_text("sigma / detection / approved", exact=True).wait_for()
    assert "authorized_test" in page.locator(".rpDiff").inner_text()
    with page.expect_download() as file:
        dialog()
        button("Save R3 YAML").click()
    yaml = file.value.path().read_bytes()
    assert yaml.decode() == Path("rules/authentication/r003.yml").read_text(encoding="utf8")
    page.screenshot(path="tmp/rule-diff.png", full_page=True, animations="disabled")
    if refresh:
        page.screenshot(path="samples/rules/diff.png", full_page=True, animations="disabled")
    button("Activity log").click()
    assert (
        page.locator(".rpLog").count() == 3 and "Lab reviewer" in page.locator(".rpLog").first.inner_text()
    )
    button("Impact").click()
    page.get_by_label("Rule baseline").select_option("1")
    page.locator(".rpSummary>div").nth(1).locator("b").get_by_text("0", exact=True).wait_for()
    page.get_by_label("Rule baseline").select_option("2")
    page.locator(".rpSummary>div").nth(1).locator("b").get_by_text("24", exact=True).wait_for()
    page.get_by_label("Rule replay profile").select_option("splunk")
    page.get_by_label("Rule outcome").select_option("improved")
    assert page.locator(".rpTable tbody tr").count() == 2
    page.get_by_label("Find control").fill("S7-3-300")
    assert page.locator(".rpTable tbody tr").count() == 1
    dialog()
    button("Trace Splunk S7-3-300").click()
    page.get_by_role("heading", name="Replay S7-3-300").wait_for()
    page.locator(".ruleList button").last.wait_for()
    assert "MATCH" in page.locator("button.track").first.inner_text()
    page.locator(".ruleList button").last.click()
    assert "BELOW THRESHOLD" in page.locator("button.track").first.inner_text().upper()
    button("Rules").click()
    button("Rule reports").click()
    page.get_by_label("Rule report language").select_option("zh-HK")
    with page.expect_download(timeout=30000) as event:
        button("Rule PDF").click()
    pdf = event.value.path().read_bytes()
    assert pdf.startswith(b"%PDF-") and len(pdf) > 10000
    with page.expect_download() as event:
        button("Rule HTML").click()
    html = event.value.path().read_text(encoding="utf8")
    assert "偵測規則變更覆核" in html and "QRadar" in html and "84" in html
    assert "Lab reviewer" not in html and "S7-3-300" not in html
    preview = browser.new_page(viewport={"width": 320, "height": 750}, java_script_enabled=False)
    preview.set_content(html)
    preview.get_by_role("link", name="跨平台對照測試").click()
    assert preview.locator(":target").get_attribute("id") == "controls"
    assert preview.evaluate("document.documentElement.scrollWidth <= innerWidth")
    preview.close()
    button("Rule reports").click()
    saved = snapshot()
    upload("Open package", b'{"version": 1, "version": 2}')
    alert.wait_for()
    assert "Duplicate" in alert.inner_text()
    button("View R3 approved").wait_for()
    button("New revision").click()
    fill("A", "Change the threshold")
    upload("Import YAML", b"title: broken")
    button("Test draft").click()
    alert.wait_for()
    assert "logsource" in alert.inner_text()
    upload("Import YAML", yaml)
    page.get_by_label("Count threshold").fill("10")
    button("Test draft").click()
    button("Record draft").wait_for()
    assert "Blocked" in page.locator(".rpEditor").inner_text()
    layout(320, "editor")
    page.set_viewport_size({"width": 1280, "height": 860})
    page.get_by_label("Count threshold").fill("11")
    assert button("Record draft").count() == 0
    button("Test draft").click()
    button("Record draft").click()
    button("View R4 draft").wait_for()
    button("Submit for review").click()
    record("A", "Review failures")
    assert button("Approve revision").is_disabled()
    button("Reject revision").click()
    dialog()
    record("B", "Fails incident controls")
    button("View R4 rejected").wait_for()
    button("View R1 superseded").click()
    button("Restore R1 as draft").click()
    fill("A", "Revisit the earlier alert window")
    button("Test draft").click()
    button("Record draft").click()
    button("View R5 draft").wait_for()
    button("Submit for review").click()
    record("A", "Submit restoration")
    button("Approve revision").click()
    record("A", "Self review")
    alert.wait_for()
    assert "distinct" in alert.inner_text()
    record("B", "Passed controls")
    button("View R5 approved").wait_for()
    revised = json.loads(snapshot())
    assert revised["revisions"][-1]["restored_from"] == 1
    assert revised["revisions"][-1]["source"] == revised["revisions"][0]["source"]
    assert revised["revisions"][:3] == json.loads(saved)["revisions"]
    button("Retire rule").click()
    dialog()
    record("B", "End exercise")
    button("View R5 retired").wait_for()
    assert not button("New revision").count()
    dialog()
    upload("Open package", saved)
    button("View R3 approved").wait_for()
    button("Start rule").click()
    fill("Case author", "Start local review")
    upload("Import suite", Path("samples/rules/export-suite.json").read_bytes())
    layout(320, "new")
    page.set_viewport_size({"width": 1280, "height": 860})
    button("Test draft").click()
    page.locator(".rpEditor").get_by_text("8 tests · 0 missed", exact=False).wait_for()
    dialog()
    button("Record draft").click()
    button("View R1 draft").wait_for()
    assert not page.get_by_label("Rule baseline").count()
    dialog()
    button("Reset to training data").click()
    button("View R3 approved").wait_for()
    dialog()
    button("Open in Coverage").click()
    page.locator(".socMatrix").wait_for()
    assert page.locator(".socMatrix td button").count() == 12
    assert "48 of 60" in page.locator(".socScore").inner_text()
    assert "unknown" in page.locator(".socInspector dd").last.inner_text().lower()
    button("Back to investigation").click()
    page.get_by_text("01 Late arrival", exact=True).click()
    page.locator(".metrics").wait_for()

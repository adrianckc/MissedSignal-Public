"""Verify actual transitions, downloads and evidence handoff in the local browser."""

import json
from pathlib import Path

from playwright.sync_api import expect


def check_trends(browser, page, refresh=False):
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def confirm():
        page.once("dialog", lambda dialog: dialog.accept())

    def upload(content):
        page.get_by_label("Open history JSON").set_input_files(
            {"name": "history.json", "mimeType": "application/json", "buffer": content}
        )

    def layout(width):
        page.set_viewport_size({"width": width, "height": 860})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(".trLine span").evaluate_all(
            "items => items.length === 3 && items.every(t => t.getBoundingClientRect().height < 22 && t.getBoundingClientRect().left >= 0)"
        )

    def settled():
        expect(page.locator(".trends")).to_have_attribute("aria-busy", "false", timeout=15000)

    button("Trends").click()
    graph = page.locator(".trGraph")
    graph.wait_for(timeout=15000)
    metrics = graph.locator(".trMetrics b")
    expect(metrics).to_have_text(["91.7%", "8.7%", "102 s"])
    expect(page.locator(".trList button")).to_have_count(10)
    assert "Late visibility" in page.locator(".trAdvice").inner_text()
    page.evaluate("window.scrollTo(0,0)")
    page.mouse.move(2, 2)
    page.screenshot(path="tmp/trends-dashboard.png", full_page=True, animations="disabled")
    if refresh:
        page.screenshot(path="samples/trends/dashboard.png", full_page=True, animations="disabled")
    for w in (390, 320, 768, 1024):
        layout(w)
        if w == 390:
            page.screenshot(path="tmp/trends-phone.png")
    layout(1280)
    button("Delay test · +30 s").click()
    expect(page.locator(".trDelay h3")).to_contain_text("1 of 63")
    assert "14 s" in page.locator(".trDelay tbody").inner_text()
    page.locator(".trDelay").screenshot(path="tmp/trends-delay.png", animations="disabled")
    if refresh:
        page.locator(".trDelay").screenshot(path="samples/trends/delay.png", animations="disabled")
    delay = page.get_by_label("Extra delay in seconds")
    delay.fill("14")
    expect(page.locator(".trDelay h3")).to_contain_text("0 of 63")
    page.get_by_label("Include retained matches").check()
    expect(page.locator(".trDelay tbody tr")).to_have_count(63)
    page.get_by_label("Include retained matches").uncheck()
    delay.fill("15")
    expect(page.locator(".trDelay h3")).to_contain_text("1 of 63")
    layout(320)
    layout(1280)
    delay.fill("14")
    button("Apply to review").click()
    button("Delay test · +14 s").wait_for()
    button("Priority queue · 9").wait_for()
    expect(metrics).to_have_text(["91.7%", "8.7%", "102 s"])
    button("Miss rate").click()
    button("Review 2026-10 · Miss rate 5.6%").press("Enter")
    expect(metrics.nth(0)).to_have_text("96.7%")
    button("Next month").click()
    expect(metrics.nth(0)).to_have_text("91.7%")
    button("Next month").click()
    expect(metrics).to_have_text(["—", "—", "—"])
    assert "No cases" in page.locator(".trMix").inner_text()
    button("Latest").click()
    expect(metrics.nth(0)).to_have_text("91.7%")
    button("Search P95").click()
    button("Latency · 12").click()
    assert page.locator(".trScroll tbody tr").count() == 12
    button("Elastic").click()
    expect(metrics).to_have_text(["100%", "0%", "104 s"])
    assert "Rising delay" in page.locator(".trDetail").inner_text()
    assert "58 s → 104 s" in page.locator(".trCompare").inner_text()
    page.get_by_label("Time zone", exact=True).select_option("Asia/Hong_Kong")
    expect(page.locator(".trControls code")).to_contain_text("HKT")
    button("History & policy").click()
    page.get_by_label("Delay rise (s)").fill("60")
    button("Apply thresholds").click()
    button("Priority queue · 0").wait_for()
    expect(page.locator(".trPanel")).to_have_count(1)
    layout(320)
    page.screenshot(path="tmp/trends-history.png")
    confirm()
    button("Reset to exercise").click()
    expect(metrics).to_have_text(["91.7%", "8.7%", "102 s"])
    layout(1280)
    button("History & policy").click()
    page.get_by_label("Review priority").select_option("P1")
    assert page.locator(".trList button").count() == 3
    page.get_by_label("Find trend rules").fill("SPLUNK")
    assert page.locator(".trList button").count() == 1
    assert "Replay match without recorded alert" in page.locator(".trAdvice").inner_text()
    button("Recurring · 3").click()
    button("Inspect LAB-QRADAR-01 LATE").click()
    expect(page.locator(".trEvidence details")).to_have_count(6)
    page.get_by_label("Find source cases").fill("qradar-9-00")
    assert page.locator(".trEvidence details").count() == 1
    page.locator(".trEvidence summary").first.click()
    confirm()
    button("Replay LAB-qradar-9-00").click()
    page.get_by_role("heading", name="Replay LAB-qradar-9-00").wait_for()
    assert "LATE ARRIVAL" in page.locator("button.track").first.inner_text().upper()
    page.get_by_text("01 Late arrival", exact=True).click()
    page.locator(".metrics").wait_for()
    button("Trends").click()
    expect(page.get_by_label("Find source cases")).to_have_value("qradar-9-00")
    expect(page.locator(".trEvidence details")).to_have_count(1)
    page.get_by_label("Trends profile").select_option("sentinel")
    expect(metrics.nth(0)).to_have_text("80%")
    button("Monthly report").click()
    page.get_by_label("Monthly language").select_option("zh-HK")
    with page.expect_download(timeout=30000) as exported:
        button("Monthly PDF").click()
    pdf = exported.value.path().read_bytes()
    assert pdf.startswith(b"%PDF-") and len(pdf) > 10000
    assert "2026-11-sentinel-zh-HK" in exported.value.suggested_filename
    with page.expect_download() as exported:
        button("Monthly HTML").click()
    text = exported.value.path().read_text(encoding="utf8")
    assert all(s in text for s in ["SOC 偵測工程月報", "2026-11 HKT", "Sentinel", "規則執行失敗"])
    assert all(s not in text for s in ["LAB-", "Splunk", "QRadar"])
    preview = browser.new_page(viewport={"width": 390, "height": 850}, java_script_enabled=False)
    preview.set_default_timeout(6000)
    preview.set_content(text)
    preview.get_by_role("link", name="各 SIEM 的資料延遲").click()
    assert preview.locator(":target").get_attribute("id") == "latency"
    assert preview.evaluate("document.documentElement.scrollWidth <= innerWidth")
    preview.close()
    page.get_by_label("Monthly language").select_option("en")
    page.get_by_label("Monthly audience").select_option("executive")
    with page.expect_download() as exported:
        button("Monthly HTML").click()
    brief = exported.value.path().read_text(encoding="utf8")
    assert "SOC engineering monthly review" in brief and "Rule improvement priorities" not in brief
    button("History & policy").click()
    alert = page.locator(".trends [role=alert]")
    upload(b'{"scope":"BAD","scope":"BAD"}')
    alert.wait_for()
    assert "Duplicate" in alert.inner_text() and metrics.nth(0).inner_text() == "80%"
    upload(Path("samples/trends/starter.json").read_bytes())
    expect(metrics.nth(0)).to_have_text("62.5%")
    assert "15 rule cases" in page.locator(".trPanel").inner_text()
    button("List saved snapshots").click()
    original = page.get_by_label("Investigation source")
    expect(original.locator("option")).to_have_count(3)
    original.select_option(index=2)
    page.get_by_label("History rule ID").fill("LOCAL-A")
    page.get_by_label("History expected outcome").select_option("alert")
    assert not page.get_by_label("I verified complete alert history").is_checked()
    page.get_by_label("I verified complete alert history").check()
    button("Start local history").click()
    expect(metrics.nth(1)).to_have_text("100%")
    button("Add case").wait_for()
    assert "1 rule case" in page.locator(".trPanel").inner_text()
    assert "1 miss regained" in page.locator(".trMix").inner_text()
    page.get_by_label("History rule ID").fill("LOCAL-A")
    button("Add case").click()
    alert.wait_for()
    assert "Duplicate" in alert.inner_text()
    confirm()
    with page.expect_download() as exported:
        button("Save history JSON").click()
    raw = exported.value.path().read_text(encoding="utf8")
    assert "Check receipt times" not in raw and "notes" not in raw
    data = json.loads(raw)
    assert len(data["records"]) == 1 and data["records"][0]["case"]["case_id"] == "LAB-001"
    button("Back to investigation").click()
    page.get_by_text("15 Shared dependency", exact=True).click()
    page.locator(".metrics").wait_for()
    button("Trends").click()
    selected = page.get_by_label("Rule in case")
    selected.select_option(index=1)
    assert page.get_by_label("History rule ID").input_value() == "AZ-sign-in"
    button("Add case").click()
    alert.wait_for()
    assert "scope" in alert.inner_text().lower()
    confirm()
    button("Reset to exercise").click()
    settled()
    button("Start local history").wait_for()
    page.get_by_label("Rule in case").select_option(index=1)
    button("Start local history").click()
    expect(page.get_by_label("Trends profile").locator("option")).to_have_count(2)
    expect(page.locator(".trDetail h2")).to_have_text("AZ-sign-in")
    page.get_by_label("Rule in case").select_option(index=0)
    button("Add case").click()
    expect(page.get_by_label("Trends profile").locator("option")).to_have_count(3)
    button("Remove a case…").click()
    confirm()
    button("Remove selected").click()
    expect(page.get_by_label("Trends profile").locator("option")).to_have_count(2)
    expect(page.locator(".trDetail h2")).to_have_text("QR-login")
    button("Back to investigation").click()
    page.get_by_text("01 Late arrival", exact=True).click()
    page.get_by_label("Time zone", exact=True).select_option("UTC")
    page.locator(".metrics").wait_for()

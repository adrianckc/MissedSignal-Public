"""Download and validate an explicitly scoped packet through the standalone screen."""

from stage_exchange import STUDIES, read_stage, check_study, decode_file


def check_stage(
    page,
    tool,
    tenant="blue-lab",
    subject="demo@example.invalid",
    investigation_id="LAB-008",
):
    scope = page.locator(".stage-export")
    scope.locator("summary").click()
    button = scope.get_by_role("button", name="Download stage JSON")
    assert button.is_disabled()
    if tool in STUDIES:
        scope.get_by_label("Stage investigation").fill(investigation_id)
    for key, value in (("tenant", tenant), ("subject", subject)):
        field = scope.get_by_label("Stage " + key)
        if field.is_editable():
            field.fill(value)
        assert field.input_value() == value
    assert button.is_disabled()
    verify = scope.get_by_label("Stage scope verified")
    verify.check()
    editable = scope.locator("input:not([readonly]):not([type=checkbox])").first
    current = editable.input_value()
    editable.fill("changed")
    assert not verify.is_checked() and button.is_disabled()
    editable.fill(current)
    verify.check()
    size = page.viewport_size
    page.set_viewport_size({"width": 390, "height": 840})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_download() as event:
        button.click()
    raw = event.value.path().read_bytes()
    if tool in STUDIES:
        stage = decode_file(raw.decode("utf8"))
        assert check_study(stage, tenant, subject, investigation_id) == tool
        case = stage["case"]
    else:
        case = read_stage(raw.decode("utf8"), tool, tenant, subject)
    assert case["case_id"] and event.value.suggested_filename == tool + "-stage.json"
    assert not verify.is_checked()
    scope.locator("summary").click()
    page.set_viewport_size(size)
    page.evaluate("window.scrollTo(0,0)")
    return {
        "buffer": raw,
        "name": event.value.suggested_filename,
        "mimeType": "application/json",
    }

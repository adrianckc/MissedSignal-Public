"""Standalone, script-free investigation reports generated from engine results."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import sys
from threading import BoundedSemaphore
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool
from diagnostics import CATALOG
from engine import PROFILES


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "zh-HK"] = "en"
    audience: Literal["full", "executive", "technical"] = "full"
    zone: Literal["UTC", "HKT"] = "UTC"
    masked: StrictBool = True
    local_ai: StrictBool = False


ZH = {
    "EXECUTION_FAILED": ("規則執行失敗", "檢查該次排程執行的錯誤紀錄。"),
    "SUPPRESSED": ("規則受到抑制", "核對抑制時段及設定負責人。"),
    "LATE": ("事件延遲可見", "比較接收及可搜尋時間，再以較長回溯時段重播。"),
    "FIELD_GAP": ("缺少必要欄位", "核對匯出欄位、解析設定及當時的規則版本。"),
    "CLOCK": ("未能核實可搜尋時間", "查證時間來源、時區及事件先後次序。"),
    "COVERAGE": ("未能確認資料覆蓋", "檢查分頁、匯出警告及保留期。"),
    "RUN_UNKNOWN": ("執行狀態不明", "補回相關時段的執行紀錄。"),
    "COUNT": ("未達觸發門檻", "核對事件範圍及計數門檻。"),
    "NO_ALERT": ("重播命中但無告警紀錄", "核對實際規則、排除條件及告警歷史。"),
    "NO_TICKET": ("有告警但未見工單", "核對開單政策及整合服務回應。"),
    "ALERT_UNKNOWN": ("未提供告警結果", "先補回告警數量，再評估有否漏報。"),
}
NOTES_ZH = {
    "A ticket exists. Verify its relationship to this run.": "已有工單，須核實是否與本次執行有關。",
    "Enough rows were visible to match without the late rows.": "即使不計延遲事件，可見事件已達門檻。",
    "A missing export column does not prove a parser failure.": "匯出檔缺少欄位，仍未足以證明解析失敗。",
    "Receipt time used as a proxy.": "以接收時間估算可搜尋時間。",
    "The execution was not verified successful.": "未能確認規則成功執行。",
    "Incomplete evidence for this window.": "此時段的證據並不完整。",
    "Adding all late rows still falls short.": "即使計入所有延遲事件，仍未達門檻。",
    "Alert delivery is unknown.": "未能核實告警是否送達。",
    "A low count may be expected.": "事件數量偏低可能符合預期。",
    "Simulated logic may differ from the production rule.": "模擬邏輯可能與實際運作的規則有別。",
    "Visibility is estimated.": "可搜尋時間為估算值。",
    "Ticket creation may not have been required.": "此告警可能毋須開立工單。",
    "Set trial minutes to compare windows.": "設定試算分鐘數以比較回溯時段。",
    "Previously matched events lost.": "部分原本命中的事件已不再命中。",
    "More repeated event hits. Check deduplication.": "重複命中次數增加，請核對去重設定。",
    "Export coverage unverified.": "未能核實匯出資料的完整性。",
    "Missing fields or visibility evidence.": "缺少欄位或可搜尋時間的證據。",
    "Some executions were not confirmed successful.": "部分執行未能確認成功。",
    "Estimated visibility limits validation.": "以估算時間判斷可見性，限制了驗證成效。",
    "Alert history incomplete.": "告警紀錄並不完整。",
    "Recorded outcomes require separate reconciliation.": "須另行核對實際紀錄與重播結果。",
    "Some late events remain unmatched.": "部分延遲事件仍未命中。",
}
TERMS = {
    "recorded":"已有紀錄", "reproduced":"重播重現", "indicator":"線索",
    "gap":"證據缺口", "disputed":"有反證", "NOT_RUN":"未試算",
    "REGRESSION":"出現漏報", "REVIEW":"需要覆核", "RECOVERED_IN_REPLAY":"重播恢復命中",
    "NEW_MATCHES":"新增命中", "NO_GAIN":"未見改善", "MATCH":"命中",
    "BELOW_THRESHOLD":"未達門檻", "EXECUTION_UNKNOWN":"執行不明", "SUPPRESSED":"受到抑制",
    "LATE_ARRIVAL":"延遲到達", "RUN_FAILED":"執行失敗", "INSUFFICIENT_EVIDENCE":"證據不足",
}
CSS = Path(__file__).with_name("report.css").read_text(encoding="utf8")
PDF_SLOT = BoundedSemaphore(1)
BROWSER_CHANNEL = "msedge" if sys.platform == "win32" else None


def table(headers, rows, css=""):
    head = "".join(f"<th>{escape(str(h))}</th>" for h in headers)
    body = "".join("<tr>"+"".join(f"<td>{escape(str(v))}</td>" for v in row)+"</tr>"
                   for row in rows)
    cls = f' class="{css}"' if css else ""
    return f"<table{cls}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def document(language, title, nav, pages, extra_css=""):
    return (f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">"""
            f'<title>MissedSignal / {escape(title)}</title><style>{CSS}{extra_css}</style></head>'
            f'<body><nav>{nav}</nav><main>{"".join(pages)}</main></body></html>')


def html_report(report, options, selected=None, *, synthetic=False):
    zh = options.language == "zh-HK"
    masked = options.masked
    zone = timezone(timedelta(hours=8 if options.zone == "HKT" else 0))

    def tr(en, hk):
        return hk if zh else en

    def term(key):
        return TERMS.get(key, key) if zh else key.replace("_", " ").title()

    def stamp(value):
        if value is None:
            return tr("Unknown","不明")
        return datetime.fromisoformat(value).astimezone(zone).replace(tzinfo=None).isoformat(" ")

    def notes(items, alerts=None):
        text = []
        for item in items:
            if item == f"{alerts} alert(s) recorded. This cannot establish a missed alert.":
                hk = f"已有 {alerts} 則告警紀錄，未能據此確定漏報。"
            else:
                hk = NOTES_ZH[item]
            text.append(tr(item,hk))
        return "".join(text) if zh else " ".join(text)

    def check(f):
        return ZH[f["code"]] if zh else CATALOG[f["code"]][1:]

    rules = report["diagnostics"]["rules"]
    replays = [report, *report["related_replays"]]
    shared = report["diagnostics"]["shared"]
    names = {r["id"]: (f"R{i:02}" if masked else r["id"]) for i,r in enumerate(rules,1)}
    findings = [f for r in rules for f in r["findings"]]
    risk = Counter(f["level"] for f in findings)
    case = tr("Masked case","已遮蔽案件") if masked else report["case_id"]
    mode = tr("Masked","已遮蔽") if masked else tr("Internal only","只供內部使用")
    profiles = [r["profile"] if not masked else
                r["profile"].lower() if r["profile"].lower() in PROFILES else "custom" for r in rules]
    generated = datetime.now(zone).strftime("%Y-%m-%d %H:%M")
    brand = "MissedSignal" + (tr(" · Synthetic example"," · 模擬案例") if synthetic else "")
    pages, links = [], []

    def chapter(key, title):
        links.append(f'<a href="#{key}">{title}</a>')
        pages.append(f'<article id="{key}"><header><strong>{brand}</strong>'
                     f'<span>{mode} / {options.zone} / v{report["release"]}</span></header>'
                     f'<h1>{title}</h1><p class="meta">{escape(case)} · '
                     f'{tr("Generated","產生時間")} {generated} {options.zone}</p>')

    def callout(content, warn=False):
        css = "box caution" if warn else "box"
        pages.append(f'<div class="{css}">{escape(content)}</div>')

    caution = tr("Offline replay only. Shared patterns do not prove an outage. Confirm delivery and "
                 "business impact separately.", "只反映離線重播結果。共同線索未能證實服務中斷，告警傳送及業務影響仍須另行核實。")
    if options.audience != "technical":
        chapter("overview",tr("Executive summary","管理層摘要"))
        cards = [(len(rules),tr("Rules","規則")), (sum(len(r["runs"]) for r in replays),tr("Runs","執行次數")),
                 (len(findings),tr("Findings","調查發現")), (len(shared),tr("Shared patterns","共同線索"))]
        pages.append('<div class="tiles">'+"".join(f"<div><small>{k}</small><b>{n}</b></div>"
                                                    for n,k in cards)+"</div>")
        pages.append('<p class="lead">'+tr(
            f'Recorded conditions: {risk["recorded"]}. Reproduced delays: {risk["reproduced"]}. '
            f'Indicators: {risk["indicator"]}. Evidence gaps: {risk["gap"]}. Disputed: {risk["disputed"]}.',
            f'紀錄顯示 {risk["recorded"]} 項異常，重播重現 {risk["reproduced"]} 項延遲。'
            f'另有 {risk["indicator"]} 項線索、{risk["gap"]} 項證據缺口，{risk["disputed"]} 項解釋存在反證。')+"</p>")
        pages.append(table(tr(["Rule","Profile","Top finding","Trial"],["規則","平台","首要發現","修復試算"]),
            [(names[r["id"]],p,check(r["findings"][0])[0] if r["findings"] else tr("None flagged","未見線索"),
              term(r["validation"]["verdict"])) for r,p in zip(rules,profiles)]))
        pages.append("<h2>"+tr("Review priorities","建議覆核事項")+"</h2>")
        actions = list(dict.fromkeys(check(f)[1] for f in findings))
        if not actions:
            actions = [tr("Verify telemetry coverage before closing the review.","結案前先核實資料覆蓋。")]
        pages.append("<ol>"+"".join(f"<li>{escape(a)}</li>" for a in actions[:4])+"</ol>")
        if shared:
            s = shared[0]
            ids = ", ".join(names[x["rule"]] for x in s["witnesses"])
            callout(tr(f'First shared pattern: {check(s)[0]} · {ids}. Check the shared component over '
                       f'({stamp(s["start"])}, {stamp(s["end"])}].',
                       f'首個共同線索為「{check(s)[0]}」，涉及 {ids}。請核對共用元件於 ({stamp(s["start"])}, {stamp(s["end"])}] 的狀態。'))
        focus = next((f for f in findings if f["level"]+"/"+f["code"] == selected),None)
        if focus:
            callout(tr("Optional AI priority · ","本機 AI 建議優先覆核 · ")+check(focus)[1])
        callout(caution,True)
        pages.append("</article>")

    aliases = []
    for i, replay in enumerate(replays,1):
        aliases.append({e["id"]:f"R{i:02}-E{j:03}" if masked else e["id"]
                        for j,e in enumerate(replay["timeline"],1)})
    if options.audience != "executive":
        chapter("technical",tr("Technical investigation","技術調查"))
        if options.audience == "technical":
            callout(caution, True)
        for r,p,replay,ids in zip(rules,profiles,replays,aliases):
            label = escape(names[r["id"]]+" / "+p)
            v = r["validation"]
            pages.append(f"<h2>{label}</h2>")
            t, m = replay["threshold"],replay["lookback"]
            complete = replay["import_audit"]["complete"]
            coverage = tr("attested","已聲明完整") if complete else tr("unverified","未確認")
            visibility = tr("estimated","估算") if replay["mode"].startswith("Estimated") else tr("explicit only","只用明確紀錄")
            pages.append('<p class="meta">'+tr(
                f"Window {m} min · Minimum {t} · Coverage {coverage} · Visibility {visibility}",
                f"回溯 {m} 分鐘 · 門檻 {t} · 覆蓋 {coverage} · 可搜尋時間 {visibility}")+"</p>")
            if not r["findings"]:
                pages.append("<p>"+tr("No findings flagged in this replay.","本次重播未見異常線索。")+"</p>")
            for f in r["findings"]:
                title, action = check(f)
                run = replay["runs"][f["run"]-1]
                pages.append(f'<div class="card"><h3>#{f["rank"]} {title} · <span>{term(f["level"])}</span></h3>')
                alerts = run["observed_alerts"] if run["observed_alerts"] is not None else tr("unknown","不明")
                counts = [len(run[k]) for k in ("matched","late","unknown","missing")]
                pages.append("<p>"+tr(f'Run {f["run"]} · {stamp(f["at"])} · Alerts {alerts}',
                                      f'執行 {f["run"]} · {stamp(f["at"])} · 告警 {alerts}')+"</p>")
                pages.append('<p class="context">'+tr(
                    "Visible / late / unknown / missing fields: ","可見 / 延遲 / 不明 / 欄位缺失：")+
                    " / ".join(map(str,counts))+"</p>")
                if f["event_ids"]:
                    pages.append('<code class="context">'+escape(", ".join(ids[k] for k in f["event_ids"]))+"</code>")
                if f["against"]:
                    pages.append("<p>"+tr("Counterevidence: ","反證：")+escape(notes(f["against"],alerts))+"</p>")
                if f["limits"]:
                    pages.append("<p>"+tr("Limits: ","限制：")+escape(notes(f["limits"]))+"</p>")
                pages.append("<p>"+escape(action)+"</p></div>")
            if "minutes" in v:
                minutes = v["minutes"]
                pages.append('<p>'+tr(f"Trial {minutes} min",f"試算 {minutes} 分鐘")+" · "+term(v["verdict"])+" · "+
                    tr("Recovered / lost / repeated: ","恢復 / 漏失 / 重複：")+" / ".join(
                        str(len(v[k])) for k in ("recovered","lost","repeated"))+"</p>")
            else:
                pages.append("<p>"+term(v["verdict"])+"</p>")
            if v["reasons"]:
                pages.append('<p class="context">'+escape(notes(v["reasons"]))+"</p>")
        pages.append("</article>")
        chapter("evidence",tr("Evidence appendix","證據附錄"))
        if not masked:
            pages.append('<code>Input SHA-256 · '+report["input_sha256"]+'</code>')
        pages.append("<p>"+tr("Times use the report zone. Windows exclude the start and include the end.",
                               "所有時間以報告時區顯示。查詢時段不包括起點，包括終點。")+"</p>")
        if shared:
            pages.append("<h2>"+tr("Shared patterns","共同線索")+"</h2>")
            pages.append(table(tr(["Finding","Rules and run numbers","Start","End"],
                                  ["發現","規則及執行編號","開始時間","結束時間"]),
                [(check(s)[0], ", ".join(f'{names[w["rule"]]} #{w["run"]}' for w in s["witnesses"]),
                  stamp(s["start"]), stamp(s["end"])) for s in shared]))
        for r,p,replay,ids in zip(rules,profiles,replays,aliases):
            pages.append("<h2>"+escape(names[r["id"]]+" / "+p)+"</h2>")
            pages.append(table(tr(["Execution","Window end","Prediction","Observed alerts"],
                                  ["執行時間","時段終點","重播預測","實際告警數"]),
                [(stamp(x["at"]), stamp(x["end"]), term(x["prediction"]),
                  x["observed_alerts"] if x["observed_alerts"] is not None else tr("Unknown","不明"))
                 for x in replay["runs"]]))
            pages.append("<h3>"+tr("Event references","事件索引")+"</h3>")
            pages.append(table(tr(["Ref","Event","Receipt","Searchable"],["編號","事件時間","接收時間","可搜尋時間"]),
                [(ids[e["id"]], stamp(e["time"]), stamp(e["ingested"]),stamp(e["available"]))
                 for e in replay["timeline"]]))
        pages.append("</article>")
    nav = "".join(links)
    if any('class="context"' in part for part in pages):
        nav += f'<label><input id="compact" type="checkbox"> {tr("Compact","精簡顯示")}</label>'
    return document(options.language,mode,nav,pages)


def pdf_report(document):
    """Print the same self-contained document in a disposable offline browser."""
    from playwright.sync_api import sync_playwright
    with PDF_SLOT, sync_playwright() as pw:
        browser = pw.chromium.launch(channel=BROWSER_CHANNEL, headless=True)
        try:
            page = browser.new_page(offline=True, java_script_enabled=False)
            page.route("**/*", lambda route: route.abort())
            page.set_content(document)
            return page.pdf(format="A4", print_background=True, prefer_css_page_size=True,
                            display_header_footer=True, header_template="<span></span>",
                            footer_template='<div style="font:9px Arial;width:100%;text-align:center;'
                            'color:#527081">MissedSignal   /   <span class="pageNumber"></span>'
                            '  ·  <span class="totalPages"></span></div>')
        finally:
            browser.close()

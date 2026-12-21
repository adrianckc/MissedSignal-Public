"""Masked, script-free change briefs built from the exact evaluated package."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from reporting import document, table
from rule_checks import CRITERIA

CSS = Path(__file__).with_name("rule_report.css").read_text(encoding="utf8")
PLATFORMS = {
    "qradar": "QRadar",
    "sentinel": "Sentinel",
    "splunk": "Splunk",
    "opensearch": "OpenSearch",
    "arcsight": "ArcSight",
    "sumo": "Sumo Logic",
}
STATES = {
    "draft": ("Draft", "草稿"),
    "review": ("In review", "審批中"),
    "approved": ("Approved", "已批准"),
    "superseded": ("Superseded", "已被取代"),
    "rejected": ("Rejected", "已否決"),
    "retired": ("Retired", "已停用"),
}
ACTIONS = {
    "evidence": (
        "Verify run status, field mappings, explicit visibility and complete exports.",
        "核實執行狀態、欄位對應、實際可搜尋時間及匯出完整性。",
    ),
    "positive": (
        "Investigate every missed incident before accepting the change.",
        "逐一調查漏報原因，再考慮是否接納變更。",
    ),
    "negative": (
        "Reconcile benign matches with the intended scope and approved activity.",
        "核對正常案例的命中是否符合偵測範圍及已批准活動。",
    ),
    "regression": (
        "Compare lost detections and repeated event hits with the approved baseline.",
        "對照獲批基準，核對漏報及重複計算事件的情況。",
    ),
    "metadata": (
        "Complete the missing rule metadata and confirm the intended log source.",
        "補齊規則資料，並確認預期的日誌來源。",
    ),
    "controls": (
        "Supply distinct incident and benign controls for each declared profile.",
        "為每種指定格式補上獨立的異常及正常對照案例。",
    ),
    "improvement": (
        "Recheck changed decisions against the original labels and field provenance.",
        "按原有標籤及欄位來源，覆核判斷有變的案例。",
    ),
    "handoff": (
        "Verify the actual scheduler, field mapping and alert delivery separately.",
        "另行核實實際排程、欄位對應及告警傳送情況。",
    ),
}


def priorities(result):
    """Only these closed-vocabulary keys and aggregate counts may reach a local model."""
    q = result["quality"]["checks"]
    counts = result["summary"]["after"]
    items = {
        "evidence": counts["UNKNOWN"],
        "positive": counts["FN"],
        "negative": counts["FP"],
        "regression": sum(
            1
            for r in result["rows"]
            if r["approved_outcome"]
            and (
                (r["approved_outcome"] in ("TP", "TN") and r["approved_outcome"] != r["outcome"])
                or r["repeats"] > r["approved_repeats"]
            )
        ),
        "metadata": sum(
            not q[k] for k in ("description", "status", "severity", "falsepositives", "technique")
        ),
        "controls": int(not q["controls"]),
        "improvement": result["summary"]["improved"],
        "handoff": 1,
    }
    return {k: v for k, v in items.items() if v}


def change_report(package, result, options, selected=None, *, synthetic=False):
    zh = int(options.language == "zh-HK")

    def tr(en, hk):
        return (en, hk)[zh]

    def state(item):
        return STATES[item["state"]][zh]

    zone = timezone(timedelta(hours=8 if options.zone == "HKT" else 0))

    def timestamp(dt):
        return dt.astimezone(zone).strftime("%Y-%m-%d %H:%M")

    header = "MissedSignal · " + (
        tr("Synthetic exercise", "模擬演練") if synthetic else tr("Local review", "本機覆核")
    )
    title = tr("Rule change review", "偵測規則變更覆核")
    pages, links = [], []
    q = result["quality"]
    b, n = result["baseline"], result["candidate"]
    pair = f"R{b} → R{n}" if b else f"R{n}"
    active = f"R{result['active']}" if result["active"] else tr("None", "無")
    ref = f"R{q['against']}" if q["against"] else tr("Initial version", "首個版本")
    total = result["summary"]
    suite = package.suite
    gate = tr("Passed", "通過") if q["passed"] else tr("Blocked", "未通過")
    message = tr(
        "Offline replay only. A passing check or approval does not establish live protection, "
        "alert delivery or deployment. Actor labels are self-declared.",
        "結果只反映離線重播。即使通過檢查或獲批，亦不能證明已部署、實際防護有效或告警送達。覆核人身份由使用者自行填寫。",
    )
    scope = (
        tr(
            f"{len(suite.tests)} controls encoded across {len(suite.profiles)} profiles. "
            "Repeated encodings of one control are not independent cases.",
            f"{len(suite.tests)} 個對照案例各自轉為 {len(suite.profiles)} 種格式。同一案例的不同格式不算獨立案例。",
        )
        if suite.mode == "portable"
        else tr(
            f"{len(suite.tests)} supplied controls across {len(suite.profiles)} declared export profiles.",
            f"按提供的 {len(suite.tests)} 個對照案例重播，指定範圍涵蓋 {len(suite.profiles)} 種匯出格式。",
        )
    )

    def chapter(key, name):
        links.append(f'<a href="#{key}">{name}</a>')
        pages.append(
            f'<article class="rulebrief" id="{key}"><header><strong>{header}</strong>'
            f"<span>{tr('Masked', '已遮蔽')} / v{result['release']}</span></header>"
            f'<h1>{name}</h1><p class="meta">{pair} · {state(q)} · '
            f"{tr('Active approval', '現行獲批版本')} {active} · "
            f"{timestamp(datetime.now(zone))} {options.zone}</p>"
        )

    def box(text, caution=False):
        cls = "box caution" if caution else "box"
        pages.append(f'<div class="{cls}">{escape(text)}</div>')

    def heading(en, hk):
        pages.append("<h2>" + tr(en, hk) + "</h2>")

    def change_line():
        old = package.revisions[b - 1] if b else None
        new = package.revisions[n - 1]

        def diff(attr):
            return (f"{getattr(old, attr)} → " if old else "") + str(getattr(new, attr))

        edits = Counter(
            (c["path"][:2] == ["sigma", "detection"] and "logic")
            or ("meta" if c["path"][0] == "sigma" else c["path"][0])
            for c in result["changes"]
        )
        pages.append(
            table(
                tr(
                    ["Window (min)", "Count threshold", "Logic edits", "Metadata edits"],
                    ["回溯時段（分鐘）", "計數門檻", "邏輯變更", "規則資料變更"],
                ),
                [[diff("lookback"), diff("threshold"), edits["logic"], edits["meta"]]],
            )
        )
        if edits["text"]:
            pages.append(
                "<p>"
                + tr("YAML text changed without a parsed change.", "YAML 文字有變，解析後的規則內容相同。")
                + "</p>"
            )

    if options.audience != "technical":
        chapter("overview", title)
        tiles = [
            (tr("Quality / 100", "質素分數 / 100"), q["points"]),
            (tr("Checks", "驗證結果"), gate),
            (tr("Improved", "改善"), total["improved"]),
            (tr("Regressed", "退步"), total["regressed"]),
        ]
        pages.append(
            '<div class="tiles">'
            + "".join(f"<div><small>{k}</small><b>{v}</b></div>" for k, v in tiles)
            + "</div>"
        )
        box(
            tr(
                f"{pair} · {total['total']} replays per revision. {scope}",
                f"{pair} · 每版重播 {total['total']} 次。{scope}",
            ),
            not q["passed"],
        )
        heading("Replay outcomes", "重播結果")
        values = [(b, total["before"]), (n, total["after"])]
        pages.append(
            table(
                tr(
                    ["Revision", "Detected", "Missed", "False alarms", "True negatives", "Unknown"],
                    ["版本", "異常命中", "漏報", "誤報", "正常無命中", "未能判定"],
                ),
                [
                    [f"R{number}", *[x[k] for k in ("TP", "FN", "FP", "TN", "UNKNOWN")]]
                    for number, x in values
                    if x
                ],
            )
        )
        heading("What changed", "變更項目")
        change_line()
        pages.append(
            '<p class="context">'
            + tr(
                f"The selected comparison is {pair}. The regression gate uses the last prior approval ({ref}). "
                "Changing the comparison does not change the gate.",
                f"畫面比較 {pair}。退步檢查以當時最近獲批的版本（{ref}）為準，切換比較版本不會改變驗證結果。",
            )
            + "</p>"
        )
        heading("Review priorities", "覆核重點")
        actions = priorities(result)
        pages.append("<ol>" + "".join(f"<li>{ACTIONS[k][zh]}</li>" for k in list(actions)[:3]) + "</ol>")
        if selected in actions:
            box(tr("Local AI selection · ", "本機 AI 選項 · ") + ACTIONS[selected][zh])
        pages.append('<p class="meta">' + message + "</p></article>")

    if options.audience != "executive":
        chapter("controls", tr("Cross-SIEM controls", "跨平台對照測試"))
        pages.append("<p>" + scope + "</p>")
        change_line()
        heading("Results by export profile", "按匯出格式劃分的結果")

        def profile_row(p, s):
            def count(k):
                return (f"{s['before'][k]} → " if s["before"] else "") + str(s["after"][k])

            return [
                PLATFORMS.get(p, p.title()),
                s["total"],
                *[count(k) for k in ("TP", "FN", "FP", "TN", "UNKNOWN")],
                s["improved"],
                s["regressed"],
            ]

        pages.append(
            '<div class="wide">'
            + table(
                tr(
                    ["Profile", "Tests", "TP", "FN", "FP", "TN", "?", "Better", "Worse"],
                    ["格式", "次數", "TP", "FN", "FP", "TN", "?", "改善", "退步"],
                ),
                [profile_row(p, s) for p, s in result["profiles"].items()]
                + [[tr("Total", "合計"), *profile_row("", total)[1:]]],
                "platforms",
            )
            + "</div>"
        )
        pages.append(
            '<p class="context">'
            + tr(
                "TP = incident detected. FN = missed incident. FP = benign match. "
                "TN = benign case rejected. ? = inconclusive. Arrows show earlier and later counts.",
                "TP 為異常命中，FN 為漏報，FP 為誤報，TN 為正常無命中，? 為未能判定。箭嘴左、右分別為變更前及變更後的次數。",
            )
            + "</p>"
        )
        box(
            tr(
                "An improvement corrects a decision. A regression loses a correct decision or increases "
                "repeated event hits. An increase takes precedence. The same label can still hide a timing change.",
                "改善代表判斷回復正確。退步代表失去原本正確的判斷或增加重複命中，後者優先計算。即使分類相同，命中時間亦可能有變。",
            )
        )
        pages.append('<p class="meta">' + message + "</p></article>")

        chapter("quality", tr("Rule quality and history", "規則質素及版本紀錄"))
        box(
            tr(
                f"R{n} · {q['points']}/100 · {gate}. Ten points per check. Minimum {result['minimum']}/100 "
                f"and all required checks must pass. Regression reference: {ref}.",
                f"R{n} · {q['points']}/100 · {gate}。每項 10 分，總分須達 {result['minimum']} 分，並通過所有必要檢查。退步檢查基準為 {ref}。",
            ),
            not q["passed"],
        )
        pages.append(
            table(
                tr(["Criterion", "Policy", "Points"], ["評分項目", "類別", "分數"]),
                [
                    [
                        CRITERIA[k][zh],
                        tr("Required", "必要")
                        if k in result["required"]
                        else tr("Documentation", "規則資料"),
                        "10 / 10" if v else "0 / 10",
                    ]
                    for k, v in q["checks"].items()
                ],
                "criteria",
            )
        )
        pages.append(
            '<p class="context">'
            + tr(
                "The initial revision has no previous approval to regress against. "
                "Documentation checks evaluate presence and recognized values only.",
                "首版沒有先前獲批版本可作退步比較。規則資料檢查只核對有否填寫及指定值是否有效。",
            )
            + "</p>"
        )
        heading("Package history", "版本紀錄")
        history = []
        for item, rev in zip(result["history"], package.revisions, strict=True):
            history.append(
                [
                    f"R{item['number']}",
                    state(item),
                    item["points"],
                    f"R{rev.restored_from}" if rev.restored_from else "-",
                    timestamp(rev.steps[-1].at),
                ]
            )
        pages.append(
            table(
                tr(
                    ["Revision", "Current state", "Score", "Restored", "Last action"],
                    ["版本", "現時狀態", "分數", "還原自", "最後操作"],
                ),
                history,
                "decisions",
            )
        )
        pages.append(
            '<p class="meta">'
            + tr(
                "YAML, values, identifiers, reviewer names, notes and input events are withheld. "
                "Review the visible times, profiles, settings and aggregate outcomes before sharing.",
                "報告省略 YAML、欄位值、識別資料、覆核人姓名、備註及原始事件。分享前請覆核時間、平台、設定及統計結果。",
            )
            + "</p></article>"
        )
    return document(options.language, title, "".join(links), pages, CSS)

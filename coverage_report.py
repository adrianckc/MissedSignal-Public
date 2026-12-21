"""Masked bilingual engineering briefs over the exact same cells as the dashboard."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from assurance import CATALOG, CHECKS, STATES, summarize
from reporting import document, table

ACTIONS = {
    "map": ("Map an applicable rule or document why the target is out of scope.",
            "對應合適規則，或記錄將此項剔出評估範圍的原因。"),
    "tests": ("Supply independent incident and benign cases for the mapped rule.",
              "為已對應的規則補上獨立的異常及正常對照案例。"),
    "scheduler": ("Review failed execution records and rerun after verifying the scheduler.",
                  "覆核執行失敗紀錄，確認排程服務狀態後再重播。"),
    "history": ("Verify execution status and any intentional suppression windows.",
                "核實執行狀態，並確認是否設有預定抑制時段。"),
    "fields": ("Check required export fields and parser mappings before retesting.",
               "核對必要匯出欄位及解析映射後再測試。"),
    "evidence": ("Check export completeness, explicit visibility times and in-window evidence.",
                 "核對匯出完整性、實際可搜尋時間及查詢時段內的事件。"),
    "late": ("Compare event and visibility clocks. Test a longer window and check repeat hits.",
             "比較事件及可搜尋時間。試算較長回溯時段，並核對重複命中。"),
    "miss": ("Reconcile missed incident labels with the rule threshold and window boundaries.",
             "核對未命中的異常案例標籤、規則門檻及時段邊界。"),
    "noise": ("Review benign matches against approved activity and repeat the positive controls.",
              "核對正常案例命中是否源自獲批活動，再覆測應命中的案例。"),
    "mismatch": ("Reconcile recorded alerts with replay decisions, exclusions and delivery logs.",
                 "對照告警紀錄、重播結果、排除條件及傳送紀錄。"),
    "pair": ("Complete both labeled controls for every rule after resolving evidence gaps.",
             "補齊證據後，為每條規則完成異常及正常對照測試。"),
    "alerts": ("Supply alert counts for every run, including a confirmed replay match.",
               "補回每次執行的告警數量，並包括至少一次重播命中。"),
}
LABELS = {
    "verified": ("Passed","通過"), "failed": ("Failed","失敗"),
    "inconclusive": ("Unclear","證據不足"), "untested": ("Untested","未測試"),
    "unmapped": ("Unmapped","未對應"),
    "execution": ("Execution","執行"), "telemetry": ("Evidence","事件證據"),
    "positive": ("Incident","異常命中"), "negative": ("Benign","正常對照"),
    "delivery": ("Alert agreement","告警一致性"),
}
CODES = dict(zip(STATES,("V","F","?","U","–")))
CSS = Path(__file__).with_name("coverage_report.css").read_text(encoding="utf8")
COLORS = dict(zip(STATES,("#74d4bd","#ff958a","#ffd17c","#afc9ff","#c0cad5")))


def navigator_layer(result,language,profile=None):
    """Navigator 4.5 layer. Aggregate exact IDs only and never infer parent coverage."""
    zh = int(language=="zh-HK")
    grouped = defaultdict(list)
    for c in result["cells"]:
        if not profile or c["profile"]==profile:
            grouped[c["technique"]].append(c)
    items = []
    for tech,cells in grouped.items():
        s = summarize(cells)
        status = ("verified" if s["states"]["verified"]==s["targets"] else
                  "failed" if s["states"]["failed"] else "inconclusive" if s["tested"] else
                  "untested" if s["mapped"] else "unmapped")
        item = {"techniqueID":tech,"color":COLORS[status],
                "comment":" · ".join(f'{c["profile"]} / {LABELS[c["state"]][zh]}' for c in cells),
                "metadata":[{"name":("Passed checks","通過項目")[zh],"value":f'{s["passed"]}/{s["required"]}'},
                            {"name":("Unknown checks","未能判定項目")[zh],"value":str(s["unknown"])}]}
        if s["health"] is not None:
            item["score"] = s["health"]
        items.append(item)
    scope = profile or ("All profiles","所有格式")[zh]
    if result.get("synthetic"):
        scope += (" · Synthetic exercise"," · 模擬演練")[zh]
    return {"name":"MissedSignal · "+scope,"domain":"enterprise-attack",
            "versions":{"attack":result["catalog"].split(".")[0],"navigator":"5.3.2","layer":"4.5"},
            "description":("Offline test evidence. Score is the percentage of passed checks. "
                           "Colors flag review status. Only exact technique IDs in scope are scored.",
                           "離線測試證據。分數為通過檢查的百分比，顏色代表覆核狀態。只評估範圍內的指定技術編號。")[zh],
            "layout":{"layout":"side","showID":True,"showName":True,"showAggregateScores":False,
                      "expandedSubtechniques":"annotated"},
            "techniques":items,"legendItems":[{"label":LABELS[k][zh],"color":COLORS[k]} for k in STATES],
            "metadata":[{"name":"Enterprise ATT&CK®","value":result["catalog"]},
                        {"name":"MITRE license","value":CATALOG["license"]}]}


def linked_table(headers, rows, css):
    """Only internally generated anchors. All text still goes through HTML escaping."""
    head = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = []
    for key, fields in rows:
        body.append(f'<tr id="{key}">')
        for field in fields:
            if isinstance(field,tuple):
                style, refs = field
                links = [f'<a href="#{target}">{escape(text)}</a>' if target else escape(text)
                         for text,target in refs]
                body.append(f'<td class="{style}">{" ".join(links)}</td>')
            else:
                body.append(f"<td>{escape(str(field))}</td>")
        body.append("</tr>")
    return f'<table class="{css}"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def coverage_html(result, options, selected=None, *, synthetic=False):
    zh = options.language=="zh-HK"
    def tr(en,hk):
        return hk if zh else en

    def label(k):
        return LABELS[k][int(zh)]

    def action(k):
        return ACTIONS[k][int(zh)]

    def score(s):
        return "—" if s["health"] is None else f'{s["health"]:.1f}'

    summary, cells = result["summary"], result["cells"]
    profiles = list(result["profiles"])
    queue = [cells[i] for i in result["queue"]]
    zone = timezone(timedelta(hours=8 if options.zone=="HKT" else 0))
    now = datetime.now(zone).strftime("%Y-%m-%d %H:%M")
    origin = tr("Synthetic exercise","模擬演練") if synthetic else tr("Local portfolio","本機評估")
    brand = f"MissedSignal · {origin}"
    title = tr("Detection coverage","偵測覆蓋分析")
    meta = (f'MITRE ATT&amp;CK® Enterprise {result["catalog"]} · '
            f'{len(profiles)} {tr("profiles","種格式")} · {now} {options.zone}')
    pages, links = [], []

    def chapter(key,name):
        links.append(f'<a href="#{key}">{name}</a>')
        pages.append(f'<article class="audit" id="{key}"><header><strong>{brand}</strong>'
                     f'<span>{tr("Masked","已遮蔽")} / v{result["release"]}</span></header>'
                     f'<h1>{name}</h1><p class="meta">{meta}</p>')

    def notice(text, caution=False):
        cls = "box caution" if caution else "box"
        pages.append(f'<div class="{cls}">{escape(text)}</div>')

    disclaimer = tr("Offline checks of supplied evidence only. A passing cell applies to its labeled cases. "
                    "No live detection, delivery or platform ranking is implied.",
                    "結果只反映所提供證據的離線檢查。通過只適用於已標註案例，不能證實實際偵測或告警送達，亦不代表平台排名。")
    formula = tr("Health = passed checks ÷ (5 × scoped targets) × 100. Unknown checks earn no credit. "
                 "A dash means no checks could be assessed.",
                 "健康分數 ＝ 通過項目 ÷（5 × 範圍內組合）× 100。未能判定的項目不計分。破折號代表未有可評估的項目。")
    if options.audience!="technical":
        chapter("coverage",title)
        tiles = [(tr("Health / 100","健康分數 / 100"),score(summary)),
                 (tr("Targets","指定組合"),summary["targets"]),
                 (tr("Mapped","已有規則"),summary["mapped"]),
                 (tr("Tested","已測試"),summary["tested"])]
        pages.append('<div class="tiles">'+"".join(f"<div><small>{k}</small><b>{v}</b></div>" for k,v in tiles)+"</div>")
        pages.append('<p class="lead">'+tr(
            f'{summary["states"]["verified"]} of {summary["targets"]} technique and profile pairs passed all five checks. '
            f'{len(queue)} need review across the scope of {summary["rules"]} rules and {summary["tests"]} tests.',
            f'共評估 {summary["rules"]} 條規則及 {summary["tests"]} 個測試。'
            f'{summary["targets"]} 個技術與平台組合中，{summary["states"]["verified"]} 個通過全部五項檢查，{len(queue)} 個需覆核。')+"</p>")
        pages.append(table([label(k) for k in STATES],[[summary["states"][k] for k in STATES]]))
        pages.append("<h2>"+tr("Detection health","偵測健康狀況")+"</h2>")
        pages.append(table(tr(["Check","Pass","Fail","Unknown"],["檢查","通過","失敗","未能判定"]),
            [(label(k),*[sum(c["checks"][k]==v for c in cells) for v in ("pass","fail","unknown")])
             for k in CHECKS]))
        pages.append('<p class="formula">'+formula+"</p>")
        pages.append("<h2>"+tr("Review first","優先覆核")+"</h2>")
        if queue:
            counts = Counter(c["actions"][0] for c in queue)
            pages.append("<ol>"+"".join(f"<li>{action(code)} × {counts[code]}</li>" for code in list(counts)[:4])+"</ol>")
            if selected in counts:
                notice(tr("Local AI suggestion · ","本機 AI 建議 · ")+action(selected))
        else:
            notice(tr("Repeat the checks after a change to rule logic, data or scheduling.",
                      "規則邏輯、資料或排程變更後，請重新檢查。"))
        notice(disclaimer, True)
        pages.append("</article>")

    if options.audience!="executive":
        chapter("matrix",tr("Coverage matrix","覆蓋矩陣"))
        if options.audience=="technical":
            notice(disclaimer,True)
            pages.append('<p class="formula">'+formula+"</p>")
        pages.append('<p class="key">'+" · ".join(f"{CODES[k]} {label(k)}" for k in STATES)+
                     tr(" · / Outside scope"," · / 範圍外")+"</p>")
        by_technique = {}
        for cell in cells:
            by_technique.setdefault(cell["technique"],{})[cell["profile"]]=cell["state"]
        columns = [str(i+1).zfill(2) for i in range(len(profiles))]
        links_to = {(c["technique"],c["profile"]):f"review-{n}" for n,c in enumerate(queue)}
        rows = []
        for n,(tech,states) in enumerate(by_technique.items()):
            row = [f'{tech}  {CATALOG["techniques"][tech]["name"]}']
            for p in profiles:
                state = states.get(p,"out")
                row.append(("passed" if state=="verified" else state,
                            [(CODES.get(state,"/"),links_to.get((tech,p)))]))
            rows.append((f"target-{n}",row))
        pages.append('<div class="matrixwrap">'+linked_table([tr("Technique","技術"),*columns],rows,"grid")+"</div>")
        pages.append("<h2>"+tr("Results by export profile","按匯出格式分析")+"</h2>")
        pages.append(table([tr("Profile","格式"),tr("Health","健康分"),tr("Targets","組合"),
                            *[label(k) for k in STATES]],
                           [[f"{n} {p}",score(s),s["targets"],*[s["states"][k] for k in STATES]]
                            for n,(p,s) in zip(columns,result["profiles"].items())],"profile"))
        pages.append('<p class="formula">'+tr(
            "Each exact technique ID and profile counts once. A sub-technique never credits its parent. "
            "All mapped rules must pass the same check for a target to receive that point.",
            "每個技術編號及格式組合只計一次。子技術不會自動計入上層技術。所有已對應規則須通過同一檢查，該組合方可取得該分。")+"</p></article>")
        if queue:
            chapter("queue",tr("Engineering review","工程覆核清單"))
            pages.append('<p class="key">'+tr(
                "Order follows scope priority, state and failed checks. From left to right, the five checks are execution, evidence, incident, benign and alert agreement.",
                "依次按指定優先級、狀態及失敗項目數目排列。五項檢查由左至右為執行、事件證據、異常命中、正常對照及告警一致性。")+"</p>")
            pages.append('<p class="key">'+tr("P pass · F fail · ? unknown. See the action key below.",
                                               "P 通過 · F 失敗 · ? 未能判定。行動編號見「建議跟進行動」。")+"</p>")
            symbols = {"pass":"P","fail":"F","unknown":"?"}
            used = list(dict.fromkeys(k for c in queue for k in c["actions"]))
            codes = {k:f"A{i:02}" for i,k in enumerate(used,1)}
            rows = [(f"review-{n}", [c["priority"],c["technique"],c["profile"],label(c["state"]),
                     " ".join(symbols[c["checks"][k]] for k in CHECKS),
                     ("keys",[(codes[k],codes[k]) for k in c["actions"]])]) for n,c in enumerate(queue)]
            pages.append(linked_table(tr(["Priority","Technique","Profile","State","Checks","Actions"],
                                  ["優先級","技術","平台","狀態","檢查","行動"]),rows,"review"))
            pages.append("</article>")
            chapter("actions",tr("Recommended actions","建議跟進行動"))
            freq = Counter(a for c in queue for a in c["actions"])
            pages.append(linked_table(tr(["Key","Affected pairs","Verification step"],["編號","涉及組合","核實步驟"]),
                                      [(codes[k],[codes[k],freq[k],action(k)]) for k in used],"advice"))
            pages.append('<p class="formula">'+tr(
                "A pair can require several actions. After review, rerun both labeled controls and compare the evidence before making changes.",
                "同一組合可能需要多項行動。覆核後請重播異常及正常對照案例，比較證據後再決定是否調整規則。")+"</p></article>")

    # Keep the original MITRE notice with every copy, including offline exports.
    pages[-1] = (pages[-1].removesuffix("</article>")+
                 '<details class="license" open><summary>MITRE ATT&amp;CK® · '+
                 tr("License","授權條款")+'</summary><pre>'+escape(CATALOG["license"])+'</pre></details></article>')
    return document(options.language,title,"".join(links),pages,CSS)

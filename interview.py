"""Bilingual speaking notes from the same synthetic replays as the offline demonstration."""

from html import escape
from pathlib import Path

from showcase import exercise

CSS = Path(__file__).with_name("interview.css").read_text(encoding="utf8")


def interview_html(language):
    if language not in ("en", "zh-HK"):
        raise ValueError("Choose en or zh-HK")

    def tr(en, hk):
        return hk if language == "zh-HK" else en

    data = exercise()
    trials = data["profiles"]["qradar"]["trials"]
    title = tr("Interview field guide", "面試示範手冊")

    def page(number, section, heading, deck, content, takeaway):
        return f"""<article>
        <header><strong>MissedSignal</strong><span>v{data["release"]}　 /　 {title}</span></header>
        <div class="label">0{number}　 /　 {section}</div><h1>{heading}</h1><p class="deck">{deck}</p>
        {content}<aside>{takeaway}</aside></article>"""

    def notes(items):
        return "".join(f"<section><b>{name}</b><p>{text}</p></section>" for name, text in items)

    clocks = [
        (data["event"], tr("Sign-in", "登入事件")),
        (data["received"], tr("Receipt", "平台接收")),
        (data["visible"][0][:5], tr("First searchable", "首次可搜尋")),
    ]
    diagram = (
        '<div class="clocks">'
        + "".join(f"<div><strong>{stamp}</strong>{label}</div>" for stamp, label in clocks)
        + "</div>"
    )
    pitch = tr(
        "A sign-in was logged at 10:01. The platform received it at 10:03, yet a successful 10:05 search missed it. I built MissedSignal to replay what a rule could see at each execution. Here, the record became searchable at 10:08. By then it was too old for the next five-minute window. I can test a ten-minute window, check for repeat hits, then ask for delivery logs before proposing a change.",
        "10:01 有一次登入，平台 10:03 已經收到，但 10:05 條規則成功執行都搵唔到。我做 MissedSignal，係想重播每次執行時，條規則實際有機會睇到啲咩。呢個例子入面，事件到 10:08 先可以搜尋。下一輪執行嗰陣，事件已經超出五分鐘時段。我會先試十分鐘，再睇有冇重複命中，最後核對告警送達紀錄，先至建議改規則。",
    )
    first = page(
        1,
        tr("60-SECOND OPENING", "一分鐘開場"),
        tr("Why did the 10:05 run miss?", "點解 10:05 冇偵測到登入？"),
        tr(
            "One synthetic sign-in. Three successful executions. Zero recorded alerts. All times are UTC.",
            "一宗合成登入事件，三次成功執行，實際告警紀錄為零。所有時間均為 UTC。",
        ),
        diagram
        + f"<blockquote>{pitch}</blockquote><h2>{tr('How the evidence moves', '由匯出資料到覆核決定')}</h2>"
        + notes(
            [
                (
                    tr("01　Normalize the export", "01　對應匯出欄位"),
                    tr(
                        "Python adapters map event and receipt clocks across twelve export profiles. Supply search visibility separately. Keep missing clocks unknown.",
                        "Python 轉換器支援十二種匯出設定，分開對應事件時間同接收時間。可搜尋時間要另外提供，資料不足就保留未知狀態。",
                    ),
                ),
                (
                    tr("02　Reconstruct the run", "02　還原執行時段"),
                    tr(
                        "Replay the filter, event-time window, search visibility, execution status and threshold. Compare modeled matches with recorded alerts.",
                        "重播時核對篩選條件、事件時段、可搜尋時間、執行狀態同門檻，再比較重播命中同實際告警。",
                    ),
                ),
                (
                    tr("03　Review the change", "03　覆核建議改動"),
                    tr(
                        "Use the React timeline to explain a miss. Test alternatives against labeled cases and export a masked English or Traditional Chinese report.",
                        "用 React 時間線解釋漏報，透過已標註嘅案例測試改動，再匯出遮蔽識別資料嘅英文或繁體中文報告。",
                    ),
                ),
            ]
        ),
        tr(
            "Scope  /  A local, single-user replay lab. All evidence here is synthetic. No SIEM credentials, rule deployment or model service are required.",
            "範圍　/　單人本機重播工具。示範全部使用合成資料，毋須 SIEM 憑證、部署規則或啟動 AI。",
        ),
    )

    fields = [
        tr("Lookback", "回溯"),
        tr("Delay", "額外延遲"),
        "10:05",
        "10:10",
        "10:15",
        tr("Repeats", "重複命中"),
    ]
    labels = {
        "LATE_ARRIVAL": tr("Late", "未可搜尋"),
        "MATCH": tr("Hit", "命中"),
        "BELOW_THRESHOLD": tr("Outside", "時段外"),
    }
    rows = []
    for minutes, delay in ((5, 0), (10, 0), (20, 0), (10, 120), (10, 121)):
        trial = trials[f"{minutes}/{delay}"]
        cells = [f"{minutes} min", f"+{delay} s"] + [labels[r["result"]] for r in trial["runs"]]
        cells.append(str(trial["repeat_event_hits"]))
        rows.append(
            "<tr>"
            + "".join(
                f'<td class="{"hit" if c == labels["MATCH"] else ""}">{escape(c)}</td>' for c in cells
            )
            + "</tr>"
        )
    matrix = (
        "<table><thead><tr>"
        + "".join(f"<th>{h}</th>" for h in fields)
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )
    second = page(
        2,
        tr("THREE-MINUTE DEMO", "三分鐘操作示範"),
        tr("Change one assumption at a time", "每次只改一個條件"),
        tr(
            "Open /demo or unzip the offline kit and open index.html. Keep the PDF open if screen sharing or JavaScript is restricted.",
            "開啟 /demo，或者解壓離線套件，打開 index.html。如果分享畫面或執行 JavaScript 受限制，就直接用呢頁表格講解。",
        ),
        notes(
            [
                (
                    tr("0:00 – 0:45　Trace the miss", "0:00 – 0:45　追查漏報"),
                    tr(
                        "Switch QRadar to Sentinel and Splunk. Show the changing field names. At 10:05 the event is still invisible. The next query covers (10:05, 10:10] and excludes the 10:01 sign-in.",
                        "由 QRadar 切換至 Sentinel 同 Splunk，指出欄位名稱點樣轉變。10:05 事件仍未可搜尋，下一輪查詢範圍係 (10:05, 10:10]，已經唔包括 10:01 嘅登入。",
                    ),
                ),
                (
                    tr("0:45 – 1:30　Test a change", "0:45 – 1:30　測試改動"),
                    tr(
                        "Select 10 min, then 20 min. One execution matches, then two. There is still just one distinct event. Ask how overlapping searches suppress duplicates.",
                        "選 10 分鐘，再選 20 分鐘。命中由一次增至兩次，但只涉及一宗事件。問清楚平台點樣處理重疊查詢嘅重複命中。",
                    ),
                ),
                (
                    tr("1:30 – 2:15　Find the limit", "1:30 – 2:15　找出臨界點"),
                    tr(
                        "Choose step 03. At +120 s the row is visible exactly at 10:10. Change to +121 s. It misses by one second and has aged out at 10:15.",
                        "選步驟 03。額外延遲 120 秒時，事件剛好喺 10:10 可搜尋。轉去 121 秒就遲咗一秒，到 10:15 亦已經超出時段。",
                    ),
                ),
                (
                    tr("2:15 – 3:00　Make a recommendation", "2:15 – 3:00　提出跟進建議"),
                    tr(
                        "Check indexing delay and clock accuracy. Test benign controls, duplicate handling and delivery before approval. Retain the prior revision for rollback.",
                        "核實索引延遲同時鐘準確度。審批前用正常活動做對照測試，查清楚去重同告警送達情況，保留上一個版本方便還原。",
                    ),
                ),
            ]
        )
        + f"<h2>{tr('Replay results', '重播結果')}</h2>"
        + matrix,
        tr(
            "Rule  /  One successful sign-in is enough. Event time must be in (start, end]. The row must be searchable by execution. All five trials retain zero recorded alerts.",
            "規則　/　一次成功登入就符合門檻。事件時間要落喺 (起點, 終點]，執行當刻已可搜尋。五個試算嘅實際告警紀錄都維持零。",
        ),
    )
    third = page(
        3,
        tr("INTERVIEW Q&A", "面試追問"),
        tr("Defend the decision", "點樣解釋判斷依據？"),
        tr(
            "State the observation first, then the limitation and the evidence you would request next.",
            "先講觀察到嘅事實，再交代限制，最後講清楚下一步要攞咩證據。",
        ),
        notes(
            [
                (
                    tr(
                        "Does a replay hit prove that an alert fired?", "重播命中係咪代表平台真係出咗告警？"
                    ),
                    tr(
                        "No. A hit means the supplied row met the modeled conditions. I would compare the exact rule version, scheduler logs, suppression settings, alert record and ticket audit trail.",
                        "唔代表。命中只表示提供嘅事件符合重播條件。我會核對規則版本、排程執行紀錄、抑制設定、告警紀錄同工單歷程。",
                    ),
                ),
                (
                    tr("Why compare twelve profiles?", "點解要比較十二種匯出設定？"),
                    tr(
                        "The same scenario should survive different encodings. QRadar uses devicetime here, Sentinel uses TimeGenerated and Splunk uses _time. I would verify each real export and its query semantics separately.",
                        "同一個案例換咗格式，重播結果應該一致。示範用 QRadar 嘅 devicetime、Sentinel 嘅 TimeGenerated 同 Splunk 嘅 _time。實際欄位同查詢語義要逐個平台確認。",
                    ),
                ),
                (
                    tr("What if visibility is missing?", "如果缺少可搜尋時間呢？"),
                    tr(
                        "Keep it unknown. If I explicitly test a receipt-time estimate, I label the assumption and ask for indexing evidence. An incomplete export also limits conclusions about absent rows.",
                        "先保留未知狀態。如果選擇用接收時間估算，我會標明假設，再要求提供索引證據。匯出資料唔完整，亦會限制我對缺失事件嘅判斷。",
                    ),
                ),
                (
                    tr("How would you avoid a noisy fix?", "點避免修正之後多咗誤報？"),
                    tr(
                        "Compare incident and benign labels against the approved baseline. Check new false positives, missed controls and repeat hits separately. In the Rules lab, R2 catches two benign scenarios across twelve profiles.",
                        "用事故同正常活動標籤同已批准版本比較，分開檢查新增誤報、漏報同重複命中。Rules 範例嘅 R2 喺十二種設定入面，都錯誤命中同兩個正常情境。",
                    ),
                ),
                (
                    tr("How do you run it safely?", "部署同資料處理有咩限制？"),
                    tr(
                        "I bind the app to loopback and use read-only container storage with temporary space. I check readiness and both report languages. For shared access I would first need identity, isolation, retention controls and operational review.",
                        "只喺本機回環位址開放，容器用唯讀檔案系統同暫存空間。啟動後驗證健康狀態同兩種語言嘅報告。多人使用前，仲要做身份驗證、隔離、保留政策同營運覆核。",
                    ),
                ),
                (
                    tr("Where does AI fit?", "AI 負責邊一部分？"),
                    tr(
                        "AI is off by default. On request, a local model can prioritize an existing check using counts and codes. The replay, verdicts and scores remain deterministic. The offline demo never contacts a model.",
                        "AI 預設關閉。按需要先將統計數字同代碼交俾本機模型，揀一項現有檢查作優先跟進。重播、判斷同評分由程式計算。離線示範唔會連接模型。",
                    ),
                ),
            ]
        ),
        tr(
            "Closing question  /  How does your SOC validate a detection change before rollout, and which records can analysts use to verify alert delivery?",
            "反問面試官　/　你哋 SOC 喺推出規則改動前會點樣驗證？分析員可以用邊啲紀錄核對告警有冇送達？",
        ),
    )
    return f"""<!doctype html><html lang="{language}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>MissedSignal / {title}</title><style>{CSS}</style></head><body>{first}{second}{third}</body></html>"""

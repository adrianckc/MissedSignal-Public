"""Script-free SOC engineering brief. Only derived counts and aliases enter the document."""

from html import escape
from pathlib import Path

from reporting import document, table
from rule_report import PLATFORMS
from trend_labels import catalog

CSS = Path(__file__).with_name("trend_report.css").read_text(encoding="utf8")


def number(value, unit=""):
    if value is None:
        return "—"
    return f"{value:g}{unit}"


def platform(name):
    return PLATFORMS.get(name, name.title())


def health_chart(series, floor, label):
    """The table provides exact values. A missing month breaks the line."""
    svg = [f'<svg class="health" viewBox="0 0 660 136" role="img" aria-label="{escape(label)}">']
    values = [r["health"] for r in series if r["health"] is not None]
    base = max(0, (int(min(values + [floor])) // 10 - 1) * 10)

    def y(value):
        return 103 - 78 * (value - base) / (100 - base)

    for tick in (100, base):
        svg.append(
            f'<path d="M54 {y(tick)}H640" stroke="#ccdbe2"/><text x="26" y="{y(tick) + 4}">{tick}%</text>'
        )
    svg.append(
        f'<path d="M54 {y(floor)}H640" stroke="#b6751b" stroke-dasharray="5 5"/>'
        f'<text x="26" y="{y(floor) + 4}" fill="#995805">{floor}%</text>'
        if floor < 100 and min(y(floor) - y(100), y(base) - y(floor)) > 12
        else ""
    )
    previous = None
    for i, point in enumerate(series):
        x = 96 + i * 100
        value = point["health"]
        svg.append(f'<text x="{x}" y="127">{point["month"]}</text>')
        if value is None:
            svg.append(f'<text x="{x}" y="61">—</text>')
            previous = None
            continue
        at = round(y(value), 2)
        if previous is not None:
            svg.append(f'<path d="M{x - 100} {previous} L{x} {at}" stroke="#077d79" stroke-width="3"/>')
        svg.append(
            f'<circle cx="{x}" cy="{at}" r="4" fill="#077d79"/>'
            f'<text x="{x}" y="{at - 10}" font-weight="bold">{number(value, "%")}</text>'
        )
        previous = at
    return "".join(svg) + "</svg>"


def monthly_report(result, options, selected=None):
    if not options.masked or result["zone"] != options.zone:
        raise ValueError("Use a masked review in the report time zone")
    zh = options.language == "zh-HK"

    def tr(en, hk):
        return hk if zh else en

    labels = catalog(zh)
    actions = labels["actions"]
    series = result["series"]
    now = series[-1]
    counts = now["outcomes"]
    policy = result["policy"]
    extra = policy["test_seconds"]
    scenario = (
        tr(
            f"With search visibility delayed by {extra} s, {now['lost']} of {now['tested']} eligible detections would lose every replay match.",
            f"假設可搜尋時間延遲 {extra} 秒，{now['tested']} 宗可試算的已偵測案例中，{now['lost']} 宗會失去所有重播命中。",
        )
        if now["tested"]
        else tr("No detections qualified for the delay test.", "未有符合延遲試算條件的已偵測案例。")
    )
    total = result["open"]
    priorities = result["priorities"]
    month = result["month"]
    scope = platform(result["profile"]) if result["profile"] else tr("All profiles", "所有匯出格式")
    title = tr("SOC engineering monthly review", "SOC 偵測工程月報")
    source = tr("Synthetic exercise", "模擬演練") if result["synthetic"] else tr("Local review", "本機覆核")
    pages, nav = [], []

    def section(anchor, heading, body):
        nav.append(f'<a href="#{anchor}">{heading}</a>')
        pages.append(
            f'<article id="{anchor}"><header><strong>MissedSignal</strong>'
            f"<span>{source} / {month} {result['zone']} / v{result['release']}</span></header>"
            f'<h1>{heading}</h1><div class="meta">{scope} · {tr("Masked", "已遮罩")} · '
            f"{tr('Last execution per rule case', '每個規則案例按最後執行時間入帳')}</div>{body}</article>"
        )

    if options.audience != "technical":
        cards = [
            (number(now["health"], "%"), tr("Detection health", "偵測健康度")),
            (
                f"{counts['missed']} / {now['miss_base']}" if now["miss_base"] else "—",
                tr("Misses / known positives", "漏報 / 已判定正例"),
            ),
            (number(now["search"]["p95"], " s"), tr("Search P95", "可搜尋延遲 P95")),
            (str(result["repeated"]), tr("Recurring signals", "重複線索")),
        ]
        body = '<div class="tiles">' + "".join(f"<div><b>{v}</b>{k}</div>" for v, k in cards) + "</div>"
        pending = counts["unknown"] + counts["unlabeled"]
        body += (
            '<p class="lead">'
            + tr(
                f"{now['total']} cases · {pending} unresolved or unlabeled · {total} rules to review",
                f"共 {now['total']} 宗案例，{pending} 宗未能判定或未標註，{total} 條規則待覆核。",
            )
            + "</p>"
        )
        heading = tr("Detection health over six months", "近六個月偵測健康度")
        body += f"<h2>{heading}</h2>" + health_chart(series, policy["health_floor"], heading)
        body += table(
            [
                tr("Month", "月份"),
                tr("Cases", "案例"),
                tr("Health", "健康度"),
                tr("Misses", "漏報"),
                tr("Miss rate", "漏報率"),
                tr("Noise", "誤報"),
                tr("Unknown", "未判定"),
                tr("No label", "未標註"),
            ],
            [
                [
                    r["month"],
                    r["total"],
                    number(r["health"], "%"),
                    r["outcomes"]["missed"] if r["miss_base"] else "—",
                    number(r["miss_rate"], "%"),
                    r["outcomes"]["noise"] if r["determined"] else "—",
                    r["outcomes"]["unknown"] if r["total"] else "—",
                    r["outcomes"]["unlabeled"] if r["total"] else "—",
                ]
                for r in series
            ],
            "periods",
        )
        body += (
            '<p class="context">'
            + tr(
                "Health credits verified successes across all labeled cases. Miss rate uses only expected alerts with known outcomes. A dash means no usable denominator. Changes in sample mix can move both rates.",
                "健康度以已核實符合預期的宗數除以所有已標註案例。漏報率只計預期有告警且結果已判定的案例。破折號表示沒有合適分母。樣本組合轉變會影響兩項比率。",
            )
            + "</p>"
        )
        body += (
            "<h2>"
            + tr("What to check first", "優先跟進項目")
            + f"　P1 {priorities['P1']} · P2 {priorities['P2']} · P3 {priorities['P3']}</h2>"
        )
        if not now["total"]:
            body += (
                '<p class="box caution">'
                + tr(
                    "No cases in this month. Check the date and scope.", "本月沒有案例，請核對月份及範圍。"
                )
                + "</p>"
            )
        elif total:
            first = result["rules"][0]
            body += f'<div class="box"><b>{first["alias"]} · {platform(first["profile"])} · {actions[first["action"]][0]}</b><p>{actions[first["action"]][1]}</p></div>'
        else:
            body += '<p class="box">' + actions["monitor"][1] + "</p>"
        if selected in result["actions"] and options.local_ai:
            body += (
                "<p>"
                + tr("Optional local AI suggestion", "本機 AI 選出的建議")
                + " · "
                + actions[selected][1]
                + "</p>"
            )
        body += (
            '<p class="context">'
            + tr(
                f"{now['recovered']} missed cases regained matches in trial replay. Verify actual delivery separately. Results describe the supplied sample only.",
                f"試算重播中有 {now['recovered']} 宗漏報恢復命中。須另行核實告警有否送達。結果只反映所提供的樣本。",
            )
            + "</p>"
        )
        body += '<p class="context">' + scenario + "</p>"
        section("monthly", title, body)

    if options.audience != "executive":
        rules = [r for r in result["rules"] if r["priority"] != "clear"]

        def name(r):
            return r["alias"] + " · " + platform(r["profile"])

        body = (
            "<p>"
            + tr(
                f"{total} rules need review. {priorities['clear']} have no current flags. Tiers order the work, without estimating business severity.",
                f"{total} 條規則待覆核，{priorities['clear']} 條暫無提示。優先級只表示跟進次序，並無評估業務影響。",
            )
            + "</p>"
        )
        if rules:
            body += table(
                [
                    tr("Rule", "規則"),
                    tr("Tier", "優先級"),
                    tr("Reasons", "跟進原因"),
                    tr("Next check", "下一步核查"),
                ],
                [
                    [
                        name(r),
                        r["priority"],
                        " · ".join([labels["flags"][k] for k in r["flags"]] or [actions[r["action"]][0]]),
                        actions[r["action"]][1],
                    ]
                    for r in rules
                ],
                "review",
            )
        body += "<h2>" + tr("Recurring signals", "重複線索") + f"　{series[-3]['month']} – {month}</h2>"
        patterns = [
            [name(r), actions[p["code"]][0], p["cases"], p["days"], p["last"]]
            for r in rules
            for p in r["patterns"]
        ]
        if patterns:
            body += table(
                [
                    tr("Rule", "規則"),
                    tr("Evidence lead", "調查線索"),
                    tr("Cases", "案例"),
                    tr("Days", "日數"),
                    tr("Last seen", "最後出現"),
                ],
                patterns,
                "recurring",
            )
        else:
            body += (
                "<p>"
                + tr("No current pattern meets the recurrence threshold.", "未有線索達到重複出現門檻。")
                + "</p>"
            )
        n = policy["repeat_days"]
        body += (
            '<div class="box caution">'
            + tr(
                f"Recurrence requires the same profile, rule and signal on at least {n} distinct days over three months, including this month. These are leads to investigate. Confirm the cause with the original evidence.",
                f"同一匯出格式、規則及線索須於三個月內至少 {n} 個不同日子出現，且本月仍有紀錄。這些線索有待追查，須以原始證據核實成因。",
            )
            + "</div>"
        )
        section("work", tr("Rule improvement priorities", "規則改善優先次序"), body)

        budget = policy["latency_seconds"]
        body = (
            '<p class="lead">'
            + tr(
                f"{now['events']} in-window rows · {now['over']} searchable after {budget} s · {now['invalid']} reversed clocks excluded",
                f"時段內共 {now['events']} 筆紀錄，{now['over']} 筆超過 {budget} 秒才可搜尋，已略過 {now['invalid']} 筆時間倒置紀錄。",
            )
            + "</p>"
        )

        def pair(d):
            return f"{number(d['p50'])} / {number(d['p95'])}" if d["n"] else "—"

        if result["platforms"]:
            body += table(
                [
                    tr("Profile", "匯出格式"),
                    tr("Rows", "紀錄"),
                    tr("Receipt n", "接收樣本"),
                    tr("P50 / P95 (s)", "P50 / P95 秒"),
                    tr("Search n", "搜尋樣本"),
                    tr("P50 / P95 (s)", "P50 / P95 秒"),
                    tr("Over", "超時"),
                ],
                [
                    [
                        platform(k),
                        d["events"],
                        d["ingest"]["n"],
                        pair(d["ingest"]),
                        d["search"]["n"],
                        pair(d["search"]),
                        d["over"] if d["search"]["n"] else "—",
                    ]
                    for k, d in result["platforms"].items()
                ],
                "delays",
            )
        else:
            body += "<p>" + tr("No recent samples.", "近期沒有樣本。") + "</p>"
        body += (
            '<p class="context">'
            + tr(
                "Both delays start at event time. Each row counts once per rule case. Percentiles use nearest rank and explicit timestamps only. A missing clock supplies no sample.",
                "兩種延遲均由事件發生時計起，每個規則案例內每筆紀錄只計一次。百分位數採最近秩法，只使用明確時間。欠缺時間的紀錄不計入相關樣本。",
            )
            + "</p>"
        )
        body += "<h2>" + tr("Early warnings", "預警項目") + "</h2>"
        warning_flags = ("budget", "drift", "decline", "sensitive")
        warned = [r for r in rules if any(k in warning_flags for k in r["flags"])]
        if warned:
            body += table(
                [
                    tr("Rule", "規則"),
                    tr("Search P95 (s)", "可搜尋 P95 秒"),
                    tr("Health", "健康度"),
                    tr("Warning", "預警"),
                ],
                [
                    [
                        name(r),
                        " → ".join(number(r[p]["search"]["p95"]) for p in ("previous", "current")),
                        " → ".join(number(r[p]["health"], "%") for p in ("previous", "current")),
                        " · ".join(labels["flags"][k] for k in r["flags"] if k in warning_flags),
                    ]
                    for r in warned
                ],
            )
        else:
            body += (
                "<p>"
                + tr(
                    "No delay or month-to-month warning. Check sample counts.",
                    "未有延遲或按月變動預警，請核對樣本數目。",
                )
                + "</p>"
            )
        n, drift, drop, floor = (
            policy[k] for k in ("min_samples", "drift_seconds", "drop_points", "health_floor")
        )
        body += (
            '<div class="box">'
            + tr(
                f"Per rule, use at least {n} known outcomes or delay samples as applicable. Flag health below {floor}% or down ≥{drop} points. Flag search P95 above {budget} s or rising ≥{drift} s to at least 1.5× last month. Skip comparisons across configuration changes or insufficient months.",
                f"每條規則須有至少 {n} 宗已判定結果或相應延遲樣本。健康度低於 {floor}% 或按月跌至少 {drop} 個百分點，可搜尋延遲 P95 超過 {budget} 秒，或增加至少 {drift} 秒並達上月的 1.5 倍，均會觸發提示。設定有變或樣本不足時略過按月比較。",
            )
            + "</div>"
        )
        body += (
            '<p class="context">'
            + scenario
            + " "
            + tr(
                "The test holds execution windows fixed and requires explicit timestamps, complete evidence and alert agreement. It does not change recorded outcomes.",
                "試算固定各次執行時段，只納入時間明確、證據完整且重播與告警紀錄相符的案例。試算不會改動實際結果。",
            )
            + "</p>"
        )
        section("latency", tr("Data latency by SIEM", "各 SIEM 的資料延遲"), body)
    return document(options.language, title + " · " + month, "".join(nav), pages, CSS)

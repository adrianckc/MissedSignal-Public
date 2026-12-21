"""Closed vocabulary shared by monthly briefs, the local dashboard and action selection."""

from diagnostics import CATALOG
from reporting import ZH

FLAGS = {
    "miss": ("Missed alert", "漏報"),
    "noise": ("Unexpected alert", "非預期告警"),
    "repeat": ("Recurring", "重複出現"),
    "low": ("Below health floor", "健康度偏低"),
    "decline": ("Health drop", "健康度下跌"),
    "budget": ("Over delay budget", "延遲超標"),
    "drift": ("Rising delay", "延遲急升"),
    "sensitive": ("Delay test lost a match", "延遲試算中失去命中"),
    "configuration": ("Rule or mapping changed", "規則或對應有變"),
    "sparse": ("Small sample", "樣本偏少"),
    "silent": ("No current cases", "本月缺少案例"),
    "gaps": ("Evidence gaps", "證據不足"),
}
EXTRA = {
    "timing": (
        ("Narrow timing margin", "Replay the affected cases. Check scheduling and overlap before tuning."),
        ("時間餘裕偏低", "重播受影響的案例，調整前先核對排程及重疊時段。"),
    ),
    "NOISE": (
        ("Unexpected alert", "Check the quiet label, alert linkage and intended exclusions."),
        ("非預期告警", "核實正常案例標籤、告警關聯及排除條件。"),
    ),
    "UNEXPLAINED": (
        ("Unexplained miss", "Reconcile the expected alert with the rule and source events."),
        ("漏報原因未明", "核對預期告警、規則條件及原始事件。"),
    ),
    "EVIDENCE": (
        ("Insufficient evidence", "Collect more labeled cases with complete exports and alert history."),
        ("證據不足", "補充已標註的案例、完整匯出及告警紀錄。"),
    ),
    "latency": (
        ("Search delay", "Compare receipt and search delays. Verify the indexing backlog."),
        ("搜尋延遲", "比較接收及可搜尋延遲，再檢查索引積壓情況。"),
    ),
    "configuration": (
        ("Configuration changed", "Separate rule versions and mappings before comparing months."),
        ("設定有變", "先分開不同規則版本及欄位對應，再比較各月數據。"),
    ),
    "health": (
        ("Health warning", "Review failed and unresolved cases against last month’s sample mix."),
        ("健康度預警", "覆核失敗及未能判定的案例，並比較上月的樣本組合。"),
    ),
    "silent": (
        ("Missing month", "Check sampling and export scope before assuming a feed outage."),
        ("本月缺少案例", "核查抽樣及匯出範圍，再判斷資料來源是否中斷。"),
    ),
    "monitor": (
        ("Routine review", "Keep testing with labeled incident and quiet controls."),
        ("例行覆核", "繼續以已標註的異常及正常案例作對照測試。"),
    ),
}


def catalog(zh=False):
    i = int(zh)
    actions = {key: ZH[key] if zh else value[1:] for key, value in CATALOG.items()}
    actions.update({key: value[i] for key, value in EXTRA.items()})
    return {"flags": {key: value[i] for key, value in FLAGS.items()}, "actions": actions}

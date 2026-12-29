# R4 · HOLD

R4 與 R3 各自從相同 main 建立。兩者不可相疊。R4 為未通過的獨立實驗，僅作重現及改善。
Linux Debian 13、CPython 3.12.16、非鎖定依賴、指定 CPU affinity，使用必要檔案重建的測試副本。9 個外置測試及三個模式各 64 個指定測試通過。未完成原生 Windows 或完整正式 CI。
evidence/linux-1.json 含一輪計時和記憶體。linux-2.json 及 linux-3.json 是額外計時，smoke.json 是較早的抽測。1,000 筆有序 × 5 次的 guarded p50 較 main 下降約 28%–35%，但 600 筆尾部逆序 × 5 次的 p50 增加約 76%–85%，有序 5 次的 traced heap 增量亦超過 64 KiB。三輪有其他超標，請查 flags。整合測試與部分效能測試時間重疊，不可視為正式驗收。linux-integration.json 的 CLI 及部分 API 時間超標，需重新隔離驗證。
重現方法見上層 README.md。舊 verify.py 只支援原本測試範圍，須擴充。不要將現有報告當作新 patch 驗收結果。

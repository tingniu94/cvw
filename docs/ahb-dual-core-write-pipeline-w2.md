# 2026-12-22 W2｜AHB Write Look-ahead 異常驗證與回歸

**已執行項目 PASS。** 修正一項 RAM 重複寫入 Bug。135 個 Directed Case（140 個 Epoch）重播通過，完整 F2b **NOT_MET**。Timeout 未實作。未進 W3。沒有將 Directed TB 視為 CPU Fault 或效能驗收。

[完整指令與續跑要求](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/codex-prompt.md) · [完整回覆](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/codex-summary.md) · [測試矩陣](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/test-matrix.csv) · [證據索引](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/evidence-index.json)

下列證據相對 artifacts/ahb-lockstep-write-pipeline/w2-run-001/。分支 ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。W1 在工作區，尚未 Commit。根目錄與本次 Source/測試/文件子樹未找到適用 AGENTS.md。前次版本基準見 W0、W1 報告、3H-4、3I-1、baseline-summary.json。Git 狀態見 start.status 及 final.status。保留所有既有修改，Diff 由研究者保存。

## 目標及路徑

保留 W1 的同 Burst Write continuation、原始 Read Fast Path、Write Fast Response 與五級 CPU。ENABLE_WRITE_PIPELINE 預設 0，開啟須有 INCR8 和 Write Fast Response。rv64gc、BURST_EN=1。首筆保留 4 cycles Startup，無 Prepare Stage、Posted Write 或跨 Burst claim。

- ahbcacheinterface.sv:119–130 的 PreHWDATA 和 BusByteMaskM 是資料暫存器 D 端。CacheableOrFlushCacheM、SelBusBeat、非零 BeatCount 與地址相符、合法 Write SEQ、非 Atomic/CMOZero、無 Flush/Reset 才有效。ebu.sv:125–126 還要求 LSUSelect、!IFUSelect、!LSUDisable、LSUHREADY。post/on-final/wave.fst 另重建 ebu-grant.csv，A/B 合計 14 個有效 Preview 都符合。獨立壓力 TB 直接驅動 Guard 端，該層沒有 EBU grant。真仲裁測試另見 ebu_gate/ebu/arbitration.csv。
- ahb_lockstep_guard.sv:70–135 先以當前 owner_seq 與雙端 WAIT_RESPONSE/req_seq 確認 credit。新候選比對 A/B 控制、資料與遮罩及 a_next_seq=b_next_seq=pair_seq=owner_seq+1。ahb_lockstep_burst_context.sv:41–105 驗證邊界、方向、屬性、expected_addr 和計數。ahb_lockstep_output.sv:110–144,200–239 只在整行合法 RAM、舊 DATA 成功、無 Wait 記錄、F1 許可且完整 MATCH 時接受新 SEQ。舊 Q 到 Edge 驅動 RAM，新 Q 在 Edge 後才生效。既有 Ingress/Pair 的 fast_claim 同步移動序號，避免重複 Pair。
- 缺預覽、BUSY、Skew、Wait 或 Unsupported 走 Saved。有效預覽 mismatch 在當拍阻止新下游接受，sticky_reason 防止 Fallback 漏放。舊合法成功與新 MATCH 解耦。raw 僅核對保存的 Q，不能重寫 Q。若等待中已鎖 fault，舊筆可由一般 RESPONSE/RELEASE 排空。

## 唯一功能修正與失敗證據

在 pre/fail/，把原始 ram_ahb 的 RAM_LATENCY 設為測試參數 2，8 次 M 完成卻有 **24 個 memory.we**。首筆 Cycle 7、8、9 連續寫入，前兩拍 HREADY=0。原始 memwriteD 兼任 Owner Pending 和實體使能，flopenr 在等待中保持，RAM ce=1 造成重複寫入。pre/reset/ 在首筆接受後 Reset 也看到 WE 高，當時 byte mask 為零，未據此宣稱有 bytes 改變。原 RTL 快照 pre/ram_ahb.sv。

~~~text
修正前   HREADY enable → memwriteD ──────────────→ RAM.we
修正後   HREADY enable → writePending ─┬────────→ 地址與讀寫衝突控制
                                      └─ & HREADY & HRESETn → memwriteD → RAM.we
~~~

src/uncore/ram_ahb.sv:50,60–77 的實體使能只在 Data 完成且未 Reset 時有效。RAM 本身回 OKAY。此修改影響所有共用此 Module 的 Top，沒有變更 Single 的零等待排程。fixed/check/ 和 verified/real_latency2/ 重現為 8 完成、8 寫。Latency 1、2、4 均核對。未在任何 Guard 端新增完成脈衝。

## 實測方法與總帳

Verilator 5.036，--assert、--timing，1 ps 時間單位、10 ps 模擬週期。write_stress_tb.sv 使用兩個獨立 AHB Manager、真 Guard 與實際 ram_ahb/ram1p1rwbe。以獨立 Data Owner、真 HREADY & HTRANS[1] 先完成舊筆再接受新筆。fst2vcd 在 #t 更新前採樣，核對 CSV、Address、Control、兩側預覽、raw、M、Sequence、故障與實體 RAM.we/din/bwe/RamAddr。Checker 將預期資料與實際 Port、最終 Array、保留值及 AHB Read 的回傳分別核對。壓力矩陣所有案例都有 Array 比對，未對鎖 fault 的 Guard 強行另發 Read。完整 Write→同址 AHB Readback 由 W1 四組另驗。

- 20,566 個取樣 Edge。740 筆 M 接受中，738 筆完成，Reset 取消 2 筆。A/B 各 737 次回覆，差額是一次已完成 ERROR 在 RESPONSE 中被 Reset 取消。738 筆完成含 701 次 RAM 寫、32 次讀、5 次 ERROR（含 reset4）。未授權接受、未授權寫、重複寫與正常案例誤報均為 0。
- test-matrix.csv 每個 Epoch 一列。down/core/coreB 是該段首地址至最後觀測完成差，故障或取消的短 Prefix 不代表整組 8-beat Latency。saved 含首筆，fallback_seq 扣掉 NONSEQ/SINGLE。prefix 是最終合法 writes，prefix_before_injection、write_on_injection、writes_at_or_after_detection 區分時間。負例標記 negative 針對地址／方向／控制的 Burst 違例，未把每種資料故障都當成合法 AHB。
- 每案 verified/案例名/ 含 config.json、sim.log、wave.fst、trace.csv、edges.csv、owners.csv、physical.csv、result.json、timing.svg。總表見 owner-ledger.csv、physical-write-ledger.csv、fault-summary.json、reset-ledger.csv。Edge 欄位 a/b/m 對應介面，a/t/w/z/b/p/r/e/wd/s 為地址、HTRANS、Write、Size、Burst、Prot、Ready、Resp、Data、Strobe。v/pre/mask 為 Preview。時間單位為 ps，Cycle 由首個記錄 Edge 0 開始。Owner Ledger 用十進位，Physical Ledger 資料和位址為十六進位。

## No-Fault 與邊界

|條件|下游／A 或較早側 cycles|Fast Accept／Saved|
|---|---|---|
|基準|8／12|7／1|
|Beat 0 或 3 等 1、2、4|13／17、14／18、16／20|6／2|
|Beat 7 等 1、2、4|9／13、10／14、12／16|7／1|
|每筆等 1、2、4，外部 Wait 與 RAM_LATENCY 各測|44／48、52／56、68／72|0／8|
|Beat 3 等 32|44／48|6／2|
|A 或 B 先到 1、2、4|8／13、14、16，晚側均 12|7／1|
|單側 BUSY 1、2、4|13／17、14／18、16／20|6／2|
|Beat 1、3、7 單點 Invalid|12／16|6／2|
|全部 Invalid 或非全寬 Preview mask|36／40|0／8|
|WW（相鄰或跳行）、WR、RW、RR|20／24、19／23、20／23、19／22|各 14／2，無跨 Burst|
|四個 SINGLE，HSIZE 0..3|16／20|0／4|

單側 Skew 僅延後首地址，Burst 中另以合法 BUSY 分開到達。等待時檢查地址、控制、寫資料、遮罩與 Output Owner 穩定。新請求以各自已接受的序號配對。integration-latencies.csv 另依序號記錄 236 筆舊 EBU 與 61 筆 Uncore Fallback。uncached_byte_0 為 5／14／14，RAM single_write 1／7／5，uart_single_G 2／11／8（下游／A／B）。這三案 Fast Accept 均為 0，分別一次 Saved。舊案例名稱會重用，勿用 resume-001/grouped-by-label-not-for-timing.csv 的同名首尾差。

## Fault、ERROR 與 Reset

**授權前 63 案。** A/B、Beat 0/3/7、10 欄位共 60 案，另有等待後 Preview mismatch、首筆 raw bit 63、reset5。首筆 Saved 在地址後取 raw，後續取 Preview。Reason 由 bit 0 至 9 對應 ADDRESS、HWRITE、HSIZE、HBURST、HPROT、HTRANS、LOCK、DATA、STROBE、SEQ。SEQ Force Ingress next_seq，並未破壞 Output Q。首筆地址與控制在 3 拍後、首筆 raw 在 2 拍後偵測。一般 SEQ 為 1 拍，等待案例從注入至偵測 3 拍。首中尾合法寫為 0/3/7。Beat 3 地址改變是非法延續，首筆可測合法但不同的對齊地址，DATA 翻位可保持合法匯流排格式。STROBE 缺位、控制不一致與 SEQ 內部錯誤分開看待。沒有把路徑未支援的輸入宣稱為正常交易。

**授權後 24 案。** A/B、Beat 1/3/7、HWDATA/HWSTRB、Wait 0/2。均在 1 拍後偵測。三個位置合法寫為 2/4/8，含已被授權的當筆。未接受後續未授權下游地址。上游可能在舊成功回覆時接到下一地址，該筆隔離至 Reset，不能等同下游接受。共同同值錯誤、Guard 本身、保存後 Q 翻轉、Shared Uncore 內部或取樣間暫態未獲完整保護。已完成的 Prefix 不可撤回。

|案例與 Rising Edge|觀察|
|---|---|
|pre_B_3_DATA C9／105 ps|舊 2 完成且正確寫入，新 3 不送 M。C10 Reason 0x80|
|late_B_3_RAW_DATA_2 C9–14|C9 M 接受 3，C10 raw bit 3 翻轉且進 Wait，C11 鎖 0x80，C12 寫 Q 的 a81a3503ce018403／ff，C14 兩端回覆|
|error3 C10–14|M C10、11 依序 (HRESP,HREADY)=(1,0)、(1,1)，A/B C13、14 同樣兩拍。Owner 3，只有先前三次寫入|
|pre_A_7_STROBE C13–14|C13 結算 6，C14 記 0x100，第八筆被阻止|

兩拍 ERROR 分別指定 0、1、3、7，覆蓋原本可交接的 Edge。對應 M 完成數與雙端回覆數各 1、2、4、8，實體寫 0、1、3、7。錯誤目標被選到獨立 responder，不選 RAM，gate_fault=2。此模型不會寫該目標，無法推論其他 Slave 能撤回已發生的效果，也未驗證 CPU Trap。

|Reset 時機|拉低／首次取樣 ps|Reset 前實際寫入 ps|保留字|
|---|---|---|---:|
|Pair 尚未授權|60／65|無|0|
|接受 0 未完成|80／85|無|0|
|3 完成且 4 同拍接受後|120／125|85、95、105、115|4|
|ERROR 回覆待送|130／135|85、95、105|3|
|Reason 已鎖|120／125|85、95、105|3|

Reset 在目標 Edge 後的 falling edge 拉低，沒有把 Reset 和已計入的握手重算。每次都在兩個 Reset Edge 後、重發前比 RAM 保留內容，隨後以不同資料重新跑 8／12 和 7 次重疊。這是共同 Reset 的取消契約，沒有 Recovery 或 Rollback。ahb_lockstep_pair.sv:28 只有計數，無 Timeout 控制。有限等待最長測 32 拍，TB 觀察窗不等於設計 Timeout。未來須先約定最大合法延遲、逾時原因與在途 Owner 排空策略。

## Regression、失敗與續跑

- 中斷前先實跑 W1 四組，RAM 修改後 post/ 重建重跑。兩輪 metrics 與 W1 相同。Legacy Write 50／56、Read 43／48。原 Optimized 36／40、8／11。Write 兩項 8／12、43／48。全開 8／12、8／11。兩組快寫各 A/B/M 8 接受、8 完成與兩側各 8 回覆、8 正確寫與同址讀回、7 次重疊。
- run_guard.py 連帶實跑 Ingress/Pair/Comparator 3B–E，F1、F2、F3a/b/c 與十個舊 TB 均有 Simulation。Controller D/I 19/6 案，EBU 27 案。兩組真 Uncore 各 61 筆、33 RAM 寫及 1 UART 寫，verify_3g1 PASS。歷史 3H Directed 00/10/01/11 共 56/57/56/57 案，seeded_wait_skew 使用 0x73b1a840，其他按各 Config 或固定向量。見 regression.csv、各層 summary.json。
- 3G-2/3 Legacy Hello 重建 Single／Dual 得 11,588／12,768，Dual 993 筆，驗證通過。3H-4 的 15 組僅對舊 FST/CSV 重新 Replay，沒有重跑完整 15 組 CPU Simulation。3I-1 原 Harness 用 W1 關閉的 00/11，改 RAM 前後各重建一次。每輪 2 clean 與 16 植錯 PASS，2 missed 如預期 NOT_INJECTED RC 3。post/ 相對原始 matrix-summary.csv 的 Cycle、Reason、Owner、Prefix、Release 相符。clean 原 CSV 一致。此為舊功能回歸，不涵蓋新 Pipeline 真核植錯。rv32gc、rv32i、rv64i、rv32imc 等額外 Top 僅 lint。新舊測試均未關閉 Assertions。
- pre/fail 以獨立 Assertion 發現 24/8，原 Simulation 本身 RC 0。matrix1 首輪 89 案未過，86 案因 Checker 把 Reason 與兩拍後才傳到 Output 的 F1 gate 混為同一時間，3 案因 TB 在 ERROR 第一拍過早取消地址。修正後分別要求 sticky reason 不變、gate bit 0 在偵測後兩拍鎖存、第二拍才取消。matrix2 的 131 案通過。額外 Reset 保留及跳行測試第一次 lint 在 final/ 出現兩個 WIDTHEXPAND，明確指定寬度後 final0/1/2/4 均零 Warning。Ruff 已通過。
- 使用額度中斷後在原 Run 續做。重新取得既有 session 的 RC，3B–H、3I-1、3G Hello 和四個新 Build 已結束。未重建已合格項目。原 summary.json 是複製來的 W1 暫存，核對與 baseline-summary.json 完全相同後保存至 resume-001/w1-placeholder.json。缺少的是最終矩陣、稽核及交付文件。resume-001/matrix/ 首次擴充為 135 案時 reset4 未過，因 125 ps 的 ERROR 完成後 130 ps 已 Reset，135 ps 取樣看不到舊 gate。Checker 現在另讀 FST 拉低前一瞬間的狀態。verified/reset4/before-reset.json 驗得 response_pending=1、fault_valid=1、gate_fault=2、owner_seq=3，表內 11.5 為半拍觀測，未當成握手。最終 verified/ 全數通過，保留每輪失敗與修正證據。

[修改清單](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/file-change-summary.md) · [手動操作及重建](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/fault-config.md) · [命令](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/commands.log) · [回歸](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/regression.csv) · [Native](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/native.csv)

**下一步** 等待 W2 審查。未執行新方案的 W3 三 Workload、CPI、Stall、Total Cycles 與實體 STA。10 ps 是模擬週期，新增 RAM WE gating 和 Guard 組合路徑都須進行實體 Timing 檢查，方案 B 保留。沒有變更 Git 歷史。

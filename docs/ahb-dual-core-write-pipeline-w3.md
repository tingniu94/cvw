# 2026-12-23 W3 真 CPU No-Fault 效能及 STA 盤點

**Simulation PASS，STA Pending，完整 F2b NOT_MET。** 目標為同條件比較 Single 與六種雙核，確認 W2 RAM 修正、同 Burst 授權及剩餘成本。全程使用分支 ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac 與未提交 W1/W2 工作區。只有本報告、Meeting Log 及 Run 新證據，未改功能 RTL、Config、TB、Workload，未 Commit。

## 契約與重現

依 [3H-4](ahb-dual-core-step3h-4.md)、[W2](ahb-dual-core-write-pipeline-w2.md)。Single 為 wallypipelinedsoc，Dual 為 wallylockstepsoc 的 core、core_b、Guard 與共用 Uncore。位元依序 ENABLE_READ_PIPELINE、ENABLE_WRITE_FAST_RESPONSE、ENABLE_WRITE_PIPELINE。最後者預設 0，須同時有 ENABLE_INCR8、RAM 支援及 Write Fast Response。參見 testbench/testbench.sv:720–734、src/wally/wallylockstepsoc.sv:133、src/ebu/ahb_lockstep_output.sv:168–169。全部以 rv64gc、BURST_EN=1、RAM_LATENCY=0、原 Reset、各自新程序冷啟動、相同 ELF/Memfile、10 ps 模擬時鐘執行。testbench/common/cpu_performance.svh:63–106 共同 ROI 從 Reset Release 首拍含起，至第一次 common_end=1 前一拍止，每核退休寫 1 至 tohost 0x80001000 且 Owner 排空。未使用 Legacy JSON 或含結束旗標那一拍的終端數字。以每核退休數算 CPI，逐筆比 PC/opcode。Read 和 Dirty 亦與 Single 比退休及架構交易序列。

src/uncore/ram_ahb.sv:56–77 在 Reset 清 writePending，HREADY 高載入當前合法 RAM Write，否則保持。下個有效非寫會清除，連寫可換 Owner。memwriteD=writePending & HREADY & HRESETn；寫入時選 HADDRD 及當拍 HWDATA/HWSTRB。所有組合一致，歷史 Single、000、110 三種模式各三項 cycles 都重現。另建 W2 獨立壓力模型驗證 RAM_LATENCY=2 實體 WE 8 次，SINGLE 的 mask 為 01/03/0f/ff。ERROR 由合規測試 responder 注入，RAM 自身 HRESPRam 固定 0。Reset 不清已寫資料。

## 21 組實測

Stall 為五級 OR。Bus 為 A 或 Single Data Phase wait，Guard 為 summarize_3g3.guard_metrics 的等待類別集合聯集，含下游等待，與 Bus、Stall 可重疊。雙核逐核比對一致。最後兩欄為相對 Single 的額外 cycles 與相對 110 節省的 cycles。百分比及等頻 Speedup 分母見 CSV，Speedup 為基準 cycles 除以該模式 cycles。

|程式|模式|Cycles|每核退休|CPI|Stall|Bus|Guard|M wait|Δ Single|省 110|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Hello Wally|Single|11588|5761|2.011|5500|1253||1253|0|114|
|Hello Wally|000|12768|4117|3.101|8310|5707|5959|705|1180|-1066|
|Hello Wally|100|11702|4186|2.796|7185|4513|4513|728|114|0|
|Hello Wally|010|12768|4117|3.101|8310|5707|5959|705|1180|-1066|
|Hello Wally|110|11702|4186|2.796|7185|4513|4513|728|114|0|
|Hello Wally|011|12768|4117|3.101|8310|5707|5959|705|1180|-1066|
|Hello Wally|111|11702|4186|2.796|7185|4513|4513|728|114|0|
|Read-heavy|Single|584|171|3.415|382|0||0|0|105|
|Read-heavy|000|1984|171|11.602|1782|1400|1645|0|1400|-1295|
|Read-heavy|100|689|171|4.029|487|105|105|0|105|0|
|Read-heavy|010|1984|171|11.602|1782|1400|1645|0|1400|-1295|
|Read-heavy|110|689|171|4.029|487|105|105|0|105|0|
|Read-heavy|011|1984|171|11.602|1782|1400|1645|0|1400|-1295|
|Read-heavy|111|689|171|4.029|487|105|105|0|105|0|
|Dirty Writeback|Single|745|439|1.697|222|2||2|0|293|
|Dirty Writeback|000|1647|439|3.752|1124|904|1051|0|902|-609|
|Dirty Writeback|100|1166|439|2.656|643|423|479|0|421|-128|
|Dirty Writeback|010|1519|439|3.460|996|776|923|0|774|-481|
|Dirty Writeback|110|1038|439|2.364|515|295|351|0|293|0|
|Dirty Writeback|011|1295|439|2.950|772|552|643|0|550|-257|
|Dirty Writeback|111|814|439|1.854|291|71|71|0|69|224|

Hello 每組 37 次 UART 寫入、輸出逐 byte 比對。Single、000、111 的 LSR polling 各 1216、668、691 次。每次輪詢為三條指令，退休差 1644、1575 與輪詢數差一致，等待同一周邊的速度不同。Read-heavy 的 35 個 INCR8 含 32 條目標冷資料線，共 256 個資料 Beat 重算 checksum 528。Dirty 兩次 eviction、六次 cbo.clean，每模式比對 64 筆 WE 與 20,480 bytes RAM。全部 Dual 核對 authorized、accepted、completed、A/B 回覆數、零錯誤與正確資料。

## 逐拍證據

![實測首個 Dirty INCR8](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/timing-diagram.svg)

以 A/B/M 各自 HREADY && HTRANS[1] 接受，既有 Data Owner 遇 HREADY 完成，再換新 Owner。依時間順序比對控制、Data、Mask、Pair、MATCH、F1、Owner、回覆、RAM Port。FST 以 cpu-samples.csv 的 time_ps 取更新前值，核對 AHB CSV、memory.we/addr/din/bwe。表中 M 是實際接受及完成的 Owner。
|Edge|ps|A/B addr|Preview valid|Pair|MATCH / F1|M addr|M data / WE / A+B response|
|---:|---:|---|---|---|---|---|---|
|333|3560|48|0|–|–|–|–|
|334|3570|–|0|–|–|–|–|
|335|3580|–|0|48|–|–|–|
|336|3590|–|0|–|48|–|–|
|337|3600|–|0|–|–|48|–|
|338|3610|49|1|49|49|49|48|
|339|3620|50|1|50|50|50|49|
|340|3630|51|1|51|51|51|50|
|341|3640|52|1|52|52|52|51|
|342|3650|53|1|53|53|53|52|
|343|3660|54|1|54|54|54|53|
|344|3670|55|1|55|55|55|54|
|345|3680|–|0|–|–|–|55|

C333 NONSEQ，C334 CAPTURE_DATA，C335 Pair，C336 Registered MATCH/F1，C337 下游首接受。C338 同時以 0x5a17000000000000、ff 寫 0x80002000 並接受 0x80002008，下一拍寫入 0x5a17000000000001。C345 尾筆完成。8 個 Burst 都是 8/12、7 次，合計 56 次。111 的 21 次 Saved 都是 NONSEQ，91 次 Read Fast、56 次 Write Look-ahead、64 次 Write Fast Response。Hello 另有 UART SINGLE，Read-heavy 無寫入。fallback-reasons.csv 中 Single、fast 為對照類別，NONSEQ_start、path_disabled、UART_SINGLE 才是 Saved。owner-ledger.csv 的 sequence 即交易順序，首筆從零編號。

## 差距與等待

Dirty 110 到 111 的 Write 由 36/40 降至 8/12，節省 8×28=224 cycles，CPI 2.364→1.854，Stall 515→291。Single 745，111 多 69。8×4 拍寫入啟動共 32，13×3 拍讀取啟動共 39，扣掉 Single 在 C323、C652 接受讀取後各 1 拍單埠 RAM 寫轉讀衝突，淨 Read 37。兩者 20 段 Core Gap 相同，沒有額外未分配成本。M Gap 為下一 NONSEQ 接受減上一尾筆完成，含 CPU 工作與啟動，不再疊加。例 C345 上游同步開始下一 Read，C348 下游才接受。Read-heavy 的差距等於 35×3。Hello 與 Read-heavy 沒有適用的 RAM Write Burst，切換 110→111 均不變。

獨立 reg/verified/ 等待測試。wait3_1 於 C9 接受 Beat 3、C10 等待、C11 完成並回覆且上游接 Beat 4。wait_seen 阻止同拍新下游接受以維持 BUSY，C12 捕捉資料、C13 Pair、C14 MATCH/授權、C15 下游接受。單次非尾等待 n 拍成本 n+4，尾拍僅 n，逐筆等待成本 8n+7×4。n=1/2/4 分別為 13/17、14/18、16/20，尾拍 9/13、10/14、12/16，逐筆 44/48、52/56、68/72。實際 RAM_LATENCY 1/2/4 亦相符。

## 驗收與限制

依 [3F F2b](ahb-dual-core-step3f-f2.md) 的依賴與驗收項目逐項核對。

|項目|狀態與界線|
|---|---|
|原 INCR8、BUSY、等待穩定|rv64gc 及 W2 定向範圍 PASS|
|完整 Guard 同 Edge 舊完成與新接受|同 RAM INCR8 的合法 Read/Write SEQ PASS|
|完整 Payload、F1、Ingress Credit、回覆與實體副作用|上述 No-Fault 與 W2 定向案例 PASS|
|Fault、Error、Reset|W2 合成端 PASS。新版 Native 真核 Fault 未驗|
|跨 Burst 新舊 Context、其他寬度及通用 Overlap|未完成，維持 Saved 邊界，不宣稱完整 F2b|
|真 CPU / Uncore|三個 No-Fault Workload PASS。Timeout、Rollback、Recovery 未實作|

Verilator 5.036 --assert，七種正式建置與 Lint、21 次主模擬和 7 次附加 Dirty 監測完成，三份 CSV 前後相同。W1 四模式回歸及 W2 135 案 140 段通過。首次缺 main 與擷取錯誤均保留。STA Pending，不能推論實體執行時間。先取得相同 PVT 與記憶體模型的 Timing，再決定是否研究 Prepare Stage。停止等待審查。

## 重現與索引

在 Repository 根目錄另建未使用目錄，複製本 Run 根層 Python 檔並先建立 cpu/，依序執行 bench.py、trace.py、verify.py、fst.py，各帶 Single 111 110 000 100 010 011，再執行 metrics.py、plot.py。保留 checkpoint；續跑只對缺少的模式或階段下指令，已有失敗目錄須另建新位置。命令預設 D 指向本 Run、P 指向 w2-run-001、T 指向 tests/ahb_lockstep。各 cpu/<mode>/{hello,read,traced}/performance.fst 為原始波形，*-result/ 為核對結果。

[codex-prompt.md](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/codex-prompt.md) · [codex-summary.md](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/codex-summary.md) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/commands.log) · [checkpoint](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/checkpoint) · [config-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/config-manifest.json) · [workload-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/workload-manifest.json) · [performance-summary.csv](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/performance-summary.csv) · [per-burst.csv](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/per-burst.csv) · [edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/edge-table.csv) · [owner-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/owner-ledger.csv) · [physical-write-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/physical-write-ledger.csv) · [file-change-summary.md](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/file-change-summary.md) · [STA.md](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/STA.md) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/evidence-index.json)

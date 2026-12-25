# W5-2 T2 Write First-beat Startup Optimization

## 1. 結論與限制

已測範圍 PASS。Dirty Writeback 的 8 個 Write INCR8 全部使用 T2。Startup 4→2 cycles，Controller Intent 到首筆 Response 5→3 cycles，Downstream/Core-facing 8/12→8/10 cycles。每組保留 7 次 WW Overlap。111RT 實測 776 cycles，較 111R 節省 16 cycles，較 Single 多 31 cycles。適用範圍為 rv64gc、64-bit AHB、BURST_EN=1、RAM_LATENCY=0、完整對齊 RAM INCR8。真 Core Timing Skew Pending，完整 F2b NOT_MET。

## 2. 最小 RTL 修改

ENABLE_WRITE_START 預設 0，CVW_WRITE_START 啟用。R1 與 T2 獨立，T2 需原 Write Fast Response 與 Write Look-ahead。Guard 新增候選、Grant 快照、Raw 比對與單次 claim。Ingress、Dual Ingress 傳遞 capturing_data，SoC 與 Testbench 接入新開關。共 11 個 Source/TB 檔案，另有本 Run 的 Runner、報告及 Meeting Log。

## 3. 新舊架構與 Timing

```text
111R   A/B Ingress → CAPTURE_DATA → Pair → Registered MATCH → F1 → Q → M
111RT  A/B Ingress → CAPTURE_DATA → 保存控制 + Raw Compare ─→ F1 → Q → M
                                  └─ Saved Path → Pair → Registered MATCH ─┘
```

首個 Write Burst 位於 0x80002000。U=C321，3440 ps。U+1=C322 比對 Raw HWDATA 0x5a17000000000000 與 HWSTRB ff，F1 授權。U+2=C323 M 接受 Owner 48。U+3=C324 完成 WE 與 A/B Response，同拍接受 SEQ Owner 49。U+10=C331 尾筆完成。OFF 對應 C324 授權、C325 M 接受、C326 回覆、C333 尾筆。

## 4. Raw Qualification、Owner 與 Credit

U 同緣接受兩側有效 Write，保存控制、序號與 Grant。U+1 需雙側 CAPTURE_DATA、同序、合法 LSU Grant、完整控制及 Raw 相符，無舊 Owner、Credit、Wait、Error 或 Fault。只有 F1 授權才進 WAIT_RESPONSE，Pair 序號只增一次。已知 Mismatch 鎖存隔離，資格不足回 Saved。C322 的下一筆地址 0x80002008 與首筆 Raw 分屬不同 Phase。M 在 C323 仍使用 Q 的首筆地址。

## 5. Directed 與 Fallback

T2 兩組各 43 案通過，另有 W5-1 四組共 344 案。雙向 Synthetic Skew 1/2/4、首中尾 Wait 0/1/2/4、Address Stall、BUSY、IDLE、SINGLE、UART、Partial、HSIZE、非 RAM、未對齊 Line、舊 Owner、wait_seen 均已測。Lock 與跨 1 KiB 的非法範圍由 F1 拒絕。ERROR 兩拍 HRESP/HREADY 1/0、1/1，取消下一筆。Reset 涵蓋 U 前、Raw、授權、Address、Data、Overlap、ERROR Pending。Clean 重啟與 Readback 通過。實體 RAM Ready 後另測兩組各 25 案與 82 個額外 Fault 案。

## 6. 真 CPU Fault 與 WE

W4 OFF、ON 各 52 命中 PASS，另各 1 Not Exercised。每組 24 Native、28 Boundary，44 Pre-authorization、8 Late Raw。四個首筆 HWDATA/HWSTRB Fault 在 ON C322 偵測，C323 取樣到 Fault，目標 M Acceptance、Physical WE、成功回覆均為 0。Late Raw beat 3/7 僅完成合法 Q，Prefix 各為 4/8。每組 188 次合法 Prefix Write，未授權、錯誤、重複 WE 均為 0。R1 Read Boundary 每組另 4 案通過。觀察窗口為鎖存後 16 cycles。

## 7. 真 CPU Workload

|Workload|Single|111R|111RT|111RT 每核 Retired|CPI|Stall|Guard Wait|
|---|---:|---:|---:|---:|---:|---:|---:|
|Hello Wally|11588|11646|11646|4189|2.780|7128|4453|
|Read-heavy|584|619|619|171|3.620|417|35|
|Dirty Writeback|745|792|776|439|1.768|253|33|

111T 的 Dirty 為 798 cycles，證明 T2 可獨立運作。Hello 的 37 筆 UART Write 全為 SINGLE，692 次 polling。R1 保留 79/84 個 Read Burst，3 個 wait_seen 與 2 個 Previous Owner Fallback。Dirty 56 次 WW Overlap、64 次正確 RAM WE、20,480 bytes 全部相符。

## 8. Regression、Build 與 Lint

Verilator 5.036 重新 Build，--timing --assert。W1 四模式，W2 OFF/ON 各 135 案、140 分段，W3 十組 Workload，W4 兩組，W5-1 Directed 與 Read Boundary，3I-1 00、11、11+R1+T2 各 9 PASS、1 Not Exercised。額外 Ingress、Alignment、Compare Ingress、CVW 單筆及 Cache 共五組通過。最終 Lint 無 UNOPTFLAT 或 Driver Conflict。T2 的 claim 僅更新 Register，HREADY 仍由 Ingress 狀態及舊 Response 控制。

## 9. 手動植錯

```bash
D=artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/fault-111RT
bash "$D/manual-t2.sh" build
```

各項命令與 GTKWave 定位見 fault-config.md。已實跑 manual-t2.sh 使用本輪新建 b1 的版本，另獨立執行 gen.py、compile.py。

## 10. Bug、證據與開發紀錄

初次 Runner 缺 cpu 目錄，另有 TB 與 RAM Build 目錄重名、Trace 提前關閉、Replay 將 Saved MATCH 誤計為 T2、SEQ 同緣誤讀舊 Data、Reset 取消後仍查 Raw，以及 Write Intent 遮罩錯誤。修正後重新核對，原始 Log、FST 保留。Git Branch ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。根目錄無 AGENTS.md，僅在 addins/riscv-arch-test-cvw/ 找到子專案版本。未 Commit。

## 11. Pending 與 Meeting 摘要

真 Core Timing Skew、Timeout、Rollback、Recovery、Synthesis、STA、Area、Fmax 與 hierarchical Grant 工具相容性 Pending。完整 F2b NOT_MET。

這次 T2 讓雙核在 Write Address 接受後的下一拍，直接比對兩側 Raw Data 和 Strobe，通過 F1 才保存 Owner Q。首筆 Startup 從四拍降成兩拍，回覆從五拍降成三拍。Dirty Writeback 的八個 Burst 全部符合資格，總計從 792 降至 776 cycles，仍有 56 次 Write Overlap 和 64 次正確 RAM Write。Hello Wally 和 Read-heavy 維持原結果。兩組 W4 各 52 個命中案都通過，首筆 Raw Fault 零寫入，Late Raw 只寫已授權的資料。真 Core Skew 仍待驗證，W5-2 停在本次審查。

## 12. 實作與訊號依賴

- src/ebu/ahb_lockstep_guard.sv:114–134 的 write_start_candidate 要求雙側同緣通過 HREADY 與 HTRANS[1]、HWRITE、空閒資格、無 Pending、Comparator 可接收、無 Fault。U 保存 write_start_q 和 grant_a_q、grant_b_q。Ingress 保存各側控制及 req_seq。這是一個與既有 Address Acceptance 同緣的 Register，沒有額外 Prepare Phase。
- src/ebu/ahb_lockstep_ingress.sv:49–55、73–97 的 capturing_data 由 CAPTURE_DATA 狀態決定。雙側各自採樣 HWDATA/HWSTRB，無論下一筆 HWRITE 或 HTRANS 為何。src/ebu/ahb_lockstep_dual_ingress.sv:101、140 將狀態交給 Guard。原 Pair 的 payload 線路在 OFFER 前也能讀取已註冊的控制。
- Guard 139–162 行在 U+1 比對兩側已保存的 HADDR、HWRITE、HSIZE、HBURST、HPROT、HTRANS、HMASTLOCK，連同當拍 Raw、req_seq、next_seq、pair_seq 與保存的 Grant。合法 LSU 識別為 10、HPROT=3。完整 Line 需 64-byte 對齊、HSIZE=3、HBURST=5、NONSEQ、無 Lock、全 ff Strobe，首尾均在 0x80000000–0x87ffffff。F1 另檢查 1 KiB 範圍。兩側相符但不符合資格時進 OFFER。已知差異由 sticky_reason 鎖存，拒絕新授權。
- Guard 163–193、267、378 行選擇 Command、Assertion 與單次 claim。write_start_match 只選命令，write_start_claim 還需 authorized_dispatch。若 T2 不成立，兩側依原規則保存 Raw，進 OFFER。pair_seq 和 paired_requests 透過 src/ebu/ahb_lockstep_pair.sv:48 推進一次。原 F1 在 src/ebu/ahb_lockstep_burst_context.sv:41–71、79–106 檢查原因與事件，再建立 Context。src/ebu/ahb_lockstep_output.sv:198–248 於授權緣保存 Q。
- src/wally/wallylockstepsoc.sv:133–141 以 RAM 支援及 RAM_LATENCY=0 限定功能。Grant 由實際 EBU Select、Disable、Ready 取得。testbench/testbench.sv:731–736 提供獨立宏。ENABLE_WRITE_PIPELINE 預設 OFF，T2 必須同時具備 INCR8、Write Pipeline 與 Fast Response。
- HREADY 經 buscachefsm.sv:140–143 和 ebu.sv:116–125 形成首筆 HTRANS 及 Grant。U 只更新資格及控制 Register。U+1 的 Raw Compare、F1、Q enable 受已保存的候選及 CAPTURE_DATA 限制。start_ready 在 ahb_lockstep_output.sv:105–107 使用獨立空閒條件。T2 不以 match_ready 驅動候選，start_claim 和 write_start_claim 均不直接控制 HREADY。舊 DATA 的 fast_release 仍由舊 Owner、雙側 Credit、M_HREADY 與 Error 狀態決定。此為 RTL 依賴分析，實體 Timing 尚待驗證。

## 13. 逐拍驗收

U 為 A/B 同緣 HREADY && HTRANS[1]。M 以其自身握手建立 Address Owner。Data 完成要有舊 Owner、HREADY，成功回覆另要求 HRESP=0。先結算舊 Data，再登記新 Address。每個 Edge 的時間為 230 ps + 10 ps × C。這是模擬時間。

|Edge|111R|111RT|
|---|---|---|
|C321|雙側 NONSEQ、保存控制|雙側 NONSEQ、保存控制及 Grant|
|C322|CAPTURE_DATA|CAPTURE_DATA、Raw MATCH、F1、Q|
|C323|Pair|M 接受 Owner 48|
|C324|MATCH、F1、Q|Owner 48 WE、A/B Response、Owner 49 Address|
|C325|M 接受 Owner 48|Owner 49 WE、Owner 50 Address|
|C326|Owner 48 WE、Owner 49 Address|Owner 50 WE、Owner 51 Address|
|尾筆|C333|C331|

C322 的 A/B HREADY=0，M HTRANS=00，沒有 M 接受或 WE。C323 M 地址為 0x80002000。C324 M 地址為 0x80002008，此時寫入的是前一筆 Q。依實際 FST 比對 A/B Raw、M Data、RAM Port 和 Owner。三組雙核 Dirty 共 192 次寫入逐筆通過。111R 和 111RT 的 2,930 筆交易另核對 A/B/M、Authorization、Response 與順序。

|111RT Write Owner|Line|U|Raw/F1|M|首筆 WE|末筆|
|---:|---|---:|---:|---:|---:|---:|
|48|0x80002000|321|322|323|324|331|
|64|0x80003000|357|358|359|360|367|
|72|0x80004000|375|376|377|378|385|
|80|0x80005000|393|394|395|396|403|
|120|0x80002040|664|665|666|667|674|
|136|0x80003040|700|701|702|703|710|
|144|0x80004040|718|719|720|721|728|
|152|0x80005040|736|737|738|739|746|

Controller Intent 取 CacheBusRW[0] Write 或 CacheBusRW[1] Read。205 個雙核 Burst 的雙側 Intent、Issue、Acceptance 全同緣。三個 Workload 的 CPU、Guard、AHB、dual-result.json 與 W5-1 的 111R 各自逐 Byte 比對。111RT 的 Hello、Read-heavy 同樣重現 111R。使用凍結 ELF 與 reset_release_to_retired_tohost_and_drained_v1 ROI。

|Workload|Mode|每核 Retired|CPI|Stall|Guard Wait|Read/Write Burst|Read/Write Overlap|RAM WE|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|Hello Wally|Single|5761|2.011|5500|—|36/0|252/0|0|
|Hello Wally|111R|4189|2.780|7128|4453|36/0|252/0|0|
|Hello Wally|111RT|4189|2.780|7128|4453|36/0|252/0|0|
|Read-heavy|Single|171|3.415|382|—|35/0|245/0|0|
|Read-heavy|111R|171|3.620|417|35|35/0|245/0|0|
|Read-heavy|111RT|171|3.620|417|35|35/0|245/0|0|
|Dirty Writeback|Single|439|1.697|222|—|13/8|93/56|64|
|Dirty Writeback|111R|439|1.804|269|49|13/8|91/56|64|
|Dirty Writeback|111RT|439|1.768|253|33|13/8|91/56|64|
|Dirty Writeback|111T|439|1.818|275|55|13/8|91/56|64|

Dirty 的 31 cycles 差距為 8×2 + 11×1 + 2×3 − 2，最後兩拍為 Single 自身 Write-to-Read 等待。111RT C331 與 C674 有舊 Write Owner，Read 回 Saved。Hello C306、C4543、C11568 有 wait_seen，37 筆 UART Write 為 SINGLE。Read-heavy 35 個 Read 全用 R1，checksum 528。Hello UART 36 bytes 相符。111T 的 Read 為 8/11，Write 為 8/10。

## 14. 測試與問題紀錄

- W2 原始 Runner 保持冷啟動的驗收條件。實體 RAM 在 Reset 後首拍 HREADY=0，冷啟動首筆回 Saved。額外的 +R1_IDLE 讓 RAM Ready 後再提出 Address，採用 T2 的 8/10 契約，沿用原 W2 的 FST、Payload、RAM、Owner、Fault 及 Reset 檢查。兩組各 25 案，另加 82 案，包含首中尾控制及 Raw、Preview、Late Raw。0/1/2/4 Wait 與尾筆交接有獨立資料。4 Wait 時首、中拍為 6 次 Overlap，尾拍保留 7 次。
- Directed 的 t2_zero 與 t2_readback 逐筆核對 8 筆 A/B/M、8 個 WE、8 份雙側回覆與 Readback。舊 Read/Write Owner 完成的同緣新首筆走 Saved。非 RAM、UART、SINGLE 與窄幅存取在 Bus 層涵蓋 Uncacheable 類型，未另建真 CPU 的 Uncacheable ELF。首筆 Grant 差異鎖存 0x400，序號差異 0x200。首筆 SEQ、Lock 等 Protocol Negative 與合法相異 Payload 分開記錄。
- ERROR 由合規 Responder 產生，beat 0/3 的 WE 分別為 0/3。第二拍取消後續 Address。Reset 前後檢查 Owner、Credit 清除與已完成寫入保留。Synthetic Skew 早到側保存、晚到側配對。真 Core 單側延遲仍欠缺能維持雙端 Address/Data Owner 及同緣回覆交接的合規 Shim。
- W4 以本次 Clean Owner Ledger 的 Write Beat 決定 Transaction。每組 52 案逐筆核對 Force、Propagation、Reason、合法 Prefix、RAM Q 和 FST，另有 Transaction 512 未命中。首筆 HWDATA/HWSTRB 的 Reason 0x80/0x100，C322 採樣後鎖存，C323 可見。兩側各有 48 筆舊 Read 完成。B_HWDATA_3 在 C326 授權 Owner 51，C327 Raw 從 0x5a17000000000003 變為 0x5a17000000000023，RAM 寫入合法 Q 0x5a17000000000003/ff 至 0x80002018。C328 起隔離。R1 的 Transaction 9 兩側 HADDR/HPROT 在 C23 偵測，前 8 筆合法完成，零 RAM WE。
- 初始 Runner 缺父目錄、Build 路徑碰撞、Trace 提前關閉。Replay 誤把 Saved MATCH 歸入 T2，改以 Pair Ready 與 FST 確認。SEQ 的 Data 在下一拍核對，Reset 取消後不再取樣已取消的 Data。另修正 Write Intent 遮罩、111T 的 Workload 篩選、CVW TB 的 Source 清單、彙整時機。原始失敗 Log 保留。最終 Lint、Build 與 Simulation 通過。未執行實體分析。
- 手動 Runner 傳入 build 會新建 Binary。此次 gen.py、compile.py 已分別執行，manual-t2.sh 使用本次 b1。另有 manual.sh 和 3I-1 植錯。詳細指令與 GTKWave Signal 位於 fault-config.md。

## 15. Evidence

[codex-prompt.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/codex-prompt.md) · [codex-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/codex-summary.md) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/commands.log) · [checkpoint](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/checkpoint) · [initial-status.txt](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/initial-status.txt) · [final-status.txt](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/final-status.txt) · [initial.diff](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/initial.diff) · [final.diff](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/final.diff) · [before.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/before.json) · [after.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/after.json) · [initial-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/initial-manifest.json) · [source-config-workload-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/source-config-workload-manifest.json) · [file-change-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/file-change-summary.md) · [architecture.svg](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/architecture.svg) · [timing-diagram.svg](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/timing-diagram.svg) · [write-timing.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/write-timing.csv) · [first-beat-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/first-beat-edge-table.csv) · [first-beat-samples.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/first-beat-samples.csv) · [per-burst.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/per-burst.csv) · [controller-intent.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/controller-intent.csv) · [fallback-reasons.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/fallback-reasons.csv) · [performance-summary.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/performance-summary.csv) · [performance-summary.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/performance-summary.json) · [regression.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/regression.csv) · [test-matrix.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/test-matrix.csv) · [t2-directed.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/t2-directed.csv) · [directed-fault-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/directed-fault-ledger.csv) · [ram-ready-matrix.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/ram-ready-matrix.csv) · [activation-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/activation-ledger.csv) · [owner-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/owner-ledger.csv) · [response-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/response-ledger.csv) · [write-owner-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/write-owner-ledger.csv) · [physical-write-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/physical-write-ledger.csv) · [first-read-faults.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/first-read-faults.csv) · [fault-config.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/fault-config.md) · [fault-111RT/manual-t2.sh](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/fault-111RT/manual-t2.sh) · [fault-111RT/cases/A_HWDATA_0/performance.fst](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/fault-111RT/cases/A_HWDATA_0/performance.fst) · [fault-111RT/cases/B_HWDATA_3/performance.fst](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/fault-111RT/cases/B_HWDATA_3/performance.fst) · [cpu/111RT/traced/performance.fst](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/cpu/111RT/traced/performance.fst) · [cpu/111RT/traced-result/physical-replay/ram-bytes.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/cpu/111RT/traced-result/physical-replay/ram-bytes.csv) · [rt/read-pipeline.fst](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/rt/read-pipeline.fst) · [summary.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/summary.json) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/evidence-index.json)

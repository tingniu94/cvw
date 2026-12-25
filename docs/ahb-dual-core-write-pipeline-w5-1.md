# W5-1 R1 First-beat Read Fast Path

## 1. 結論與適用範圍

**R1 在已測範圍通過。** 三個真 CPU Workload 合計 84 個 Read INCR8，79 個符合資格，79 個均實際使用 R1。每個合格 Burst 的 Startup 從 3 降至 1 cycle，Controller Read 意圖到第一筆 Response 從 4 降至 2 cycles。Downstream/Core-facing 為 8/9 cycles，7 次實際 Overlap。5 個 Fallback 保留 8/11。驗收範圍為 rv64gc、64-bit AHB、BURST_EN=1、RAM_LATENCY=0、64-byte 對齊的完整 RAM INCR8。

## 2. RTL、Testbench 與 Feature Flag

`ENABLE_READ_START=0` 預設 OFF。雙核 Testbench 用 `+define+CVW_READ_START` 開啟，111R 為 111 加 R1。Guard 與 Output 共用原 F1、Owner Q、Ingress、Pair 與 Response。SoC 以 hierarchical reference 讀取 EBU 實際 Grant，後期工具支援仍待驗證。Testbench 增加 R1 Directed、逐拍記錄與 RAM Ready 後的 `+R1_IDLE`。另補齊舊 TB 的新 Port。完整清單見 file-change-summary.md。

## 3. 新舊架構與 Qualification

```text
OFF  A/B EBU → Ingress → Pair → Registered MATCH → F1 → Owner Q → M
 ON  A/B EBU → Live Read Compare ────────────────┐
     A/B EBU → Ingress → Pair → Registered MATCH ├→ F1 → Owner Q → M
                  ↑          ↑                  │
                  └── single claim ─────────────┘
     M Data → 舊 Owner / Credit → A/B Response
```

兩側同緣握手，完整比對 HADDR、HTRANS、HWRITE、HSIZE、HBURST、HPROT、HMASTLOCK、Grant 與 next_seq。Read 的 Write lanes 無效。只接受 NONSEQ、INCR8、HSIZE=3、無 Lock、全行位於 RAM 的對齊 Read。Output、Ingress、Comparator、Context 必須空閒，無舊 Credit、Wait、Error 或 Fault。F1 正式授權才可 claim。已發現 Mismatch 優先鎖存。其他未符合資格的 Request 走 Saved Path。

## 4. Read First-beat 逐拍實測

Read-heavy 首筆 IFU，HADDR 0x80000000。C0 為 230 ps，以下取 Rising Edge 前的 Signal。

|Edge|111 OFF|111R ON|
|---|---|---|
|C0|A/B 接受 NONSEQ|A/B 接受 NONSEQ，Live MATCH、F1、保存 Q|
|C1|Pair|M 接受 Owner 0，A/B HREADY=0|
|C2|Registered MATCH、F1|M 完成 Owner 0，A/B 回覆 0x0002829300002297，同拍接受 Owner 1|
|C3|M 接受 Owner 0|完成 Owner 1，接受 Owner 2|
|C4|完成 Owner 0，接受 Owner 1|完成 Owner 2，接受 Owner 3|
|尾筆|C11 完成 Owner 7|C9 完成 Owner 7|

## 5. Owner、Authorization 與 Credit

R1 首筆沿用一次 `fast_claim`，Ingress 保存雙側 Request 進 WAIT_RESPONSE，Pair 序號只推進一次。C2 的 Data Owner 為 0，Address Owner 為 1。獨立重播 2,929 筆雙核交易，核對 A/B/M 接受、F1、Owner、完成及回覆，無重複或提前成功回覆。24 份 Single 與 OFF CSV 和 W3 逐檔一致。

## 6. Wait、Skew、ERROR、Reset

Directed ON 88 案、OFF 84 案通過，FST 各核對 1,433、1,512 個 Edge。首、中、尾 beat 的 0/1/2/4 Wait，雙向 1/2/4 cycles Synthetic Skew、BUSY、IDLE、SINGLE、UART、Partial、RAM 邊界和舊 Owner 均已測。ERROR 兩拍 HRESP/HREADY 為 1/0、1/1，取消下一 Address。Reset 涵蓋授權前、Address、Data、Response、Overlap 與 ERROR Pending，後續 Clean Burst 通過。真 Core Skew 仍 Pending。

## 7. Fault Injection

ON 雙側 20 個首筆 Directed 植錯涵蓋控制、地址、Grant 與 Sequence，另測 Skew Fallback、舊 Read/Write Owner 結算。真 CPU 第 9 筆 Read 在 456 ps Force A/B HADDR 或 HPROT，C23 偵測，C24 取樣到 Fault，Reason 分別為 0x1、0x10。四案都只有前 8 筆合法 Read 完成，目標交易無下游接受、成功回覆或 RAM Write，鎖存後觀察 16 cycles。

## 8. Regression 與 Write 保護

W1 四模式通過。W2 OFF、ON 各 135 案、140 分段通過，非零 RAM_LATENCY 依資格關閉 R1。另以 RAM Ready 後的 RW、RR、WR 確認 R1 及跨 Burst Fallback。3I-1 00、11、11+R1 各 9 PASS、1 Not Exercised。W4 OFF、ON 各 52 個命中案通過，另各 1 未命中。每組 24 Native、28 Boundary，44 Pre-authorization、8 Late Raw。四個首筆 Raw HWDATA/HWSTRB 案均為零 WE，Late Raw 只寫合法 Q 與 Prefix。已測窗口內未授權接受、錯誤或重複寫入均為 0。

## 9. 真 CPU Performance

三模式皆重新 Build 與實跑。以下為模擬 ROI Cycles。

|Workload|Single|111 OFF|111R ON|節省|較 OFF 減少|較 Single 多|
|---|---:|---:|---:|---:|---:|---:|
|Hello Wally|11588|11702|11646|56|0.48%|58|
|Read-heavy|584|689|619|70|10.16%|35|
|Dirty Writeback|745|814|792|22|2.70%|47|

ON 每核 Retired、CPI、Stall 分別為 Hello 4189、2.780、7128，Read-heavy 171、3.620、417，Dirty 439、1.804、269。Dirty 保留 8 個 Write Burst、每組 8/12、56 次 WW Overlap、64 次 Physical WE，20,480 bytes 全部吻合。

## 10. 適用 Burst 與剩餘差距

Read-heavy 35/35，剩餘 35 cycles 即每個 Burst 一拍。Dirty 11/13，C333 與 C684 正在結算舊 Write Owner 55、127，回 Saved。差額為 32+11+6−2=47。Hello 33/36，C306、4543、11568 的 wait_seen=1。UART polling 從 691 增至 692，12-cycle 間隔多兩次、14-cycle 間隔少一次，淨增 10 cycles，故實測 11646。UART 36 bytes 完全一致。

## 11. Build、Lint、Simulation 與修正

Verilator 5.036，`--timing --assert`，最終 Lint、Build、Simulation 通過。初版 UNOPTFLAT 由 F1 events 回到 match_ready 再選命令造成。將 start_ready 改為獨立的空閒狀態判斷，仍由 F1 授權。OFF 初次錯跑 R1 專用 Grant 植錯，修正測點適用範圍。ERROR Driver 第二拍取消 SEQ，重新 Build、Simulation、FST 核對。保留初次失敗資料及分析器修正紀錄。

## 12. 手動植錯

```bash
D=artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/fault-111R
bash "$D/manual.sh"
python3 "$D/inject.py" "$(mktemp -d "$D/read-XXXXXX")/case" --target A --signal HADDR --transaction 9 --bit 6
```

## 13. 開發紀錄與 Git

Branch `ahb-lockstep-step3`，HEAD `4ae526608796a02d882f4854ec2ef9fde43ce2ac`。保留原有工作區，未 Commit。未找到 AGENTS.md。證據位於 `artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/`。

## 14. Pending

真正雙核 Timing Skew、Timeout、Rollback、Recovery、Synthesis、STA、Area、Fmax Pending，完整 F2b NOT_MET。單側 Elastic Shim 需要獨立追蹤兩端 Address/Data Owner、回覆與同拍交接，現有介面尚未驗證此能力。

## 15. Meeting 口頭摘要

這次把符合資格的 Read INCR8 首筆比較和 F1 授權合併到 Core 接受 Address 的同一拍。實測下一拍 Uncore 接受，再下一拍兩核收到資料。三個 Workload 共 79 個 Burst 使用 R1，每組節省兩拍。Read-heavy 從 689 降到 619，Dirty Writeback 從 814 降到 792，Hello Wally 因多一次 UART polling，實測 11646。Write 仍保留 56 次 Overlap 和 64 次正確寫入。W4 的 52 個命中案例重新驗證通過，首筆 Raw Fault 零寫入。真核心單側延遲仍待驗證，這次先交付審查。

## 16. 實作細節與審查定位

- `src/ebu/ahb_lockstep_guard.sv:83–134` 以 start_check 限定可比較的同緣，start_reason 記錄差異，start_match 選擇 Live Command。Read 沿用 read_preview_match 的完整控制與序號比較。start_reason 在 161 行與既有 preview_reason 一起鎖存。若差異成立，U 不發命令，U 後 fault_valid 阻斷 Saved Pair。A/B 都為 Write 時沿用既有 Raw Capture。Guard 198 行合併兩種 claim，308 行選用正確的序號及 Command。
- `src/wally/wallylockstepsoc.sv:133–141` 在支援零等待 Uncore RAM 時開啟選項，Grant 取自各 Core 實際 EBU。LSU 需 LSUSelect、!LSUDisable、LSUHREADY，IFU 由 IFUSelect 表示。兩側相同且為 01/10，HPROT 須分別為 2/3。獨占資格不符回 Saved。Testbench 開關在 `testbench/testbench.sv:731–733`。
- `src/ebu/ahb_lockstep_output.sv:104–107` 的 start_ready 使用空閒狀態、Context 和 Credit。F1 在 `src/ebu/ahb_lockstep_burst_context.sv:41–71` 檢查命令、事件及 READY，F1 成功才發 start_claim。RAM Mask 為 0x07ffffff，地址範圍 0x80000000–0x87ffffff。完整 64-byte Line 首尾在同一 RAM，低 6 位為零，符合 1 KiB 限制。Output 159–161 行驗證 Mask 為連續位元且 BASE 對齊。
- `src/ebu/ahb_lockstep_ingress.sv:49–55,73–88` 以 HREADY && HTRANS[1] 保存 Request，fast_claim 使兩側直接進 WAIT_RESPONSE。Pair 在 `src/ebu/ahb_lockstep_pair.sv:48` 只增一次。Output 198–248 行保存 Owner Q，ADDRESS 保持至 M_HREADY，DATA 完成才能釋放。F1 79–106 行分別計入 Address Acceptance 與 Data Completion。首筆完成與後續 SEQ 同緣時先結算舊 Data，再登記新 Address。
- `src/ebu/buscachefsm.sv:140–143` 的首筆 HTRANS 依賴 HREADY，經 `src/ebu/controllerinput.sv:83–84` 與 `src/ebu/ebu.sv:116–122` 的 mux 送往 Guard。新路徑終止於 F1、Owner Q、Ingress 與 Pair 的 Register enable。首筆 HREADY 由 Ingress EMPTY 狀態提供。start_claim 不驅動 HREADY，原有 DATA fast_release 仍依賴舊 Owner 及雙側 Credit。初版 Lint 的回路為 continuation_legal → events → match_ready → start_check → start_match → command → reasons → continuation_legal。修正後從 start_ready 移除 match_ready 依賴，保留獨立 F1 授權與 Assertion。這是 RTL Dependency 分析，實體 Timing 待後期驗證。

## 17. 逐拍證據與量測方法

U 是 A/B 同緣有效 Address Acceptance。M 以 HREADY && HTRANS[1] 取 Address，Data Completion 要有舊 Owner 且 HREADY。成功回覆另要求 HRESP=0。每個 Edge 先結算舊筆，再建立下一筆。Startup 為 M 首筆接受減 U，Core-facing 從 U 至末筆回覆，Downstream 從 M 首筆接受至 M 末筆完成。Time tick 為 10 ps，僅供 Simulation 定位。

Read-heavy 111R 的 C0/C1/C2 取樣時，Context active 依序為 0/1/1，accepted/completed 為 0/0、0/0、1/0，A/B Credit 為 0/0、1/1、1/1。C2 的 M HADDR 已為 0x80000008，但 HRDATA 仍屬 0x80000000。C9 尾筆 0x80000038 完成。這段可在 230–320 ps 觀察，OFF 尾筆為 340 ps。Directed LSU zero 案 U=C13、135 ps，M=C14、145 ps，回覆=C15、155 ps，尾筆 C22、225 ps。IFU 案 U=C785、7855 ps，M=C786，回覆=C787。

`intent.py` 取 IFU 或 LSU 的 CacheBusRW[1]，追溯首次有效 NONSEQ 前連續 Read 意圖，核對兩側 Grant、EBU mux、HREADY 及接受時間。所有 168 筆 OFF/ON Read Burst 首筆的意圖、Issue、Acceptance 都在同緣。R1 79 筆含 IFU 26、LSU 53。依 FST 的實際限制重算每一筆 eligible，逐筆與 start_claim 比對。首筆未延後 HTRANS 或 Acceptance。原始 CPU 波形由 fst2vcd 辨識更新前值並逐 Edge 對照 CSV。

|Workload|Mode|每核 Retired|CPI|每核 Stall|Reads/Writes|R/W Burst|Read/Write Overlap|RAM WE|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|Hello Wally|Single|5761|2.011|5500|1504/37|36/0|252/0|0|
|Hello Wally|111|4186|2.796|7185|979/37|36/0|252/0|0|
|Hello Wally|111R|4189|2.780|7128|980/37|36/0|252/0|0|
|Read-heavy|Single|171|3.415|382|280/0|35/0|245/0|0|
|Read-heavy|111|171|4.029|487|280/0|35/0|245/0|0|
|Read-heavy|111R|171|3.620|417|280/0|35/0|245/0|0|
|Dirty Writeback|Single|439|1.697|222|104/64|13/8|93/56|64|
|Dirty Writeback|111|439|1.854|291|104/64|13/8|91/56|64|
|Dirty Writeback|111R|439|1.804|269|104/64|13/8|91/56|64|

ROI 為 reset_release_to_retired_tohost_and_drained_v1，包含完成 Edge。CPU、AHB、Guard、Dirty RAM 與控制 CSV 共 24 份和 W3 完全一致。三個 ELF 使用 W3 原檔，SHA-256 寫入 Manifest。Read-heavy checksum 528。Dirty 的 64 次 RAM WE 與 20,480 bytes 逐 Byte 比對，2 個 eviction、6 個 cbo.clean。Read/Write Burst 交接的兩次 Single RAM 等待各一拍，所以 Dirty 的額外 47 cycles 須扣除這兩拍。

Hello 的 UART polling 每次讀 0x10000005，A/B 接收到回覆為 7 cycles，M 為 2 cycles。PC 0x80000230、0x80000234、0x80000238 各多退休一次。以相鄰 polling 的 Address Acceptance 間隔分布核對，12 cycles 從 588 增至 590 次，14 cycles 從 67 減至 66 次。另有一段 284→272 cycles，該段包含 Read 加速。全段逐筆比對保留於 uart-polls.csv。不同 polling 次數會改變 Retired Instructions 和 CPI。

## 18. Directed 與 Fault 覆蓋

`tests/ahb_lockstep/read_pipeline_tb.sv` 的 R1_TESTS 啟用額外案例。獨立 Replay 以各端 pins 建立 Owner Ledger，檢查 Stall 穩定性、Address/Data、讀回值、Write Effect、HRESP、授權與 Credit。Zero-wait IFU/LSU 各 8 筆 A/B/M 接受、8 筆 M 完成、雙側各 8 份回覆，零 WE。Wait 在 beat 0、3、7 各插入 1/2/4 拍，零等待由 zero 案涵蓋。首、中拍 Wait 抑制一次 SEQ Overlap，尾筆仍有 7 次。另測 M Address Stall 與首筆 M_HREADY=0。RAM 最後合法 Line 使用 R1，跨出 RAM 且跨 1 KiB 由 F1 拒絕。Partial、非 RAM、未對齊整行、SINGLE、UART 與 wait_seen 走 Saved。BUSY/IDLE 本身無 claim，接下來合法首筆重新判斷。

雙向 1/2/4 cycles Skew 由早到側保存 Request，晚到側同序配對。兩側不同序號以內部 next_seq Force 植錯。未在真 Core 上延遲 HTRANS 或偽造 HREADY。AHB 延遲介面若先接收上游 Address，必須記錄 Data Phase，並在舊 Response 返回的同一緣正確保存新 Address。若只延遲一側 Ready，可能造成前級與後級對同一筆的 Owner 認知分歧。目前 SoC 直接連接兩個 EBU，尚無通過驗證的單側 Elastic Shim，真 Core Timing Skew Pending。

ERROR 由兩拍合規 Responder 產生。首筆等待兩拍後 M 在 C757/C758 回 ERROR，A/B 在 C760/C761 回 ERROR，第二拍取消 Address。中間 beat 3 及尾筆同樣核對。Reset 在授權前、授權後、M 接受後、Response、Overlap、ERROR Pending 分別清除待處理狀態。重啟的 Clean Burst 核對新序號與回覆。已寫 RAM 內容按 W2 驗證保留。

|Directed Fault 編號 k|欄位|Reason|性質|
|---:|---|---|---|
|0|HADDR +64|0x001|不同合法 Line|
|1|HWRITE|0x002|方向不同|
|2|HSIZE|0x004|不同寬度|
|3|HBURST|0x008|SINGLE 與 INCR8|
|4|HPROT|0x010|控制差異|
|5|HTRANS|0x020|首筆 SEQ，Protocol Negative|
|6|HMASTLOCK|0x040|Wally 不支援的 Lock，Negative|
|7|Grant|0x400|內部 Grant 與 HPROT 不一致|
|8|next_seq|0x200|內部序號差異|
|9|HADDR +8|0x001|未對齊整行的 Fallback 候選|

fault_0_k 為 A，fault_1_k 為 B。首筆比對時的差異在下一拍可見，禁止 F1 授權、M 接收及成功回覆。Saved Path 的 skew_fault、read_tail_fault、tail_fault 附加核對舊 Owner，後兩案僅完成前 8 筆。真 CPU 另於 Transaction 9 測雙側 HADDR、HPROT，對照 Force 前後 FST、Fault Reason、8 筆舊 Response 和 RAM Dump。3I-1 的 11+R1 組保留原 Fault 判定與 Reset Release，Clean 以對應模式的逐筆 Payload、Retirement、RAM 比對，避免把 OFF 的 Cycle 當作 ON 時序。

W4 兩模式各 52 個命中案均讀取本次 Clean Owner Ledger，以 Write Burst、Beat、Address 與 Transaction 定位，Force 後對照 FST、故障傳播與實體 RAM。每組合法 Prefix 共 188 次寫入。A_HWDATA_0 的 Raw 從 OFF C334 移至 ON C322，ON C323 緣後鎖存，C324 可觀察，目標零 WE。B_HWDATA_3 在 ON C328 授權 Owner 51，C329 Raw 受擾，RAM 僅寫已授權 Q 0x5a17000000000003、Mask ff 至 0x80002018，總計四筆合法 Prefix。C330 起禁止新交易。各組另有 Transaction 512 未命中，列 Not Exercised。此保護範圍限於所測單側 Fault、實際觸發點及觀察窗口。共因 Fault、Guard 內部 Q 翻轉和完整 F2b 未驗收。

## 19. 執行與修正紀錄

Verilator 5.036 使用 --timing、--assert、--trace-fst，所有 W1–W4 Regression 均以現行 RTL 重建。W1 四模式檢驗原有組合，R1 ON 由 Directed、W2、W3、W4 與額外 3I-1 覆蓋。W2 在 RAM_LATENCY 1/2/4 時依條件關閉 R1，零等待使用 ON Binary。W2 Reset 後首次 RAM Ready 為 0，原始 RR、RW 走 Saved，另以 +R1_IDLE 讓 RAM Ready 後測首筆。RR 與 RW 的 U=C3、M=C4、尾筆 C12。WR 的首筆 Read 在 C15 與舊 Write 完成重疊，C18 才送 M，保留 Saved。原本 135 個案例與預期均未調整。

- lint-fail-01 保存初次 UNOPTFLAT。修正後的 CPU、Directed、W1、W2、Native Lint/Build 無 Verilator Warning 或 Error。
- r0-initial 保存 OFF 誤用 R1 專屬 Grant 植錯的 timeout。Grant 與 live next_seq 專屬測點列 ON，OFF 保留原有測試與其他控制 Fault。
- r1-error-driver、r0-error-driver 保留第二拍 ERROR 的舊 Driver 波形。修正後再次核對 A/B 取消動作。
- traces.log 的等待程式讀到初版 Lint Log，改為等待 bench2.log。directed-audit.log 的空場景為初始化 Edge，仍在 FST 核對。directed3.log、directed4.log 的 wait_seen 被分析器當成 wait_<beat>_<cycles>，修正名稱分類後 directed5.log 通過。
- commands.log 收錄重建、Simulation 與主要分析指令。Run 內另保留每個 Case 的 command、Log、FST、CSV 或 JSON。原始 Runner 和 W5-1 專用 Runner 分別保存。手動重現請從 Repository Root 使用新的輸出目錄。

## 20. Evidence

[codex-prompt.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/codex-prompt.md) · [codex-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/codex-summary.md) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/commands.log) · [checkpoint](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/checkpoint) · [source-config-workload-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/source-config-workload-manifest.json) · [file-change-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/file-change-summary.md) · [architecture.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/architecture.md) · [timing-diagram.svg](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/timing-diagram.svg) · [read-timing.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/read-timing.csv) · [controller-intent.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/controller-intent.csv) · [first-beat-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/first-beat-edge-table.csv) · [first-beat-samples.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/first-beat-samples.csv) · [per-burst.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/per-burst.csv) · [fallback-reasons.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/fallback-reasons.csv) · [uart-polls.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/uart-polls.csv) · [performance-summary.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/performance-summary.csv) · [performance-summary.json](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/performance-summary.json) · [w3-compare.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/w3-compare.csv) · [test-matrix.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/test-matrix.csv) · [regression.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/regression.csv) · [directed.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/directed.csv) · [owner-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/owner-ledger.csv) · [response-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/response-ledger.csv) · [physical-write-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/physical-write-ledger.csv) · [activation-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/activation-ledger.csv) · [first-read-faults.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/first-read-faults.csv) · [fault-111R/manual.sh](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/fault-111R/manual.sh) · [r1/read-pipeline.fst](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/r1/read-pipeline.fst) · [cpu/111R/read/performance.fst](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/cpu/111R/read/performance.fst) · [cpu/111R/traced/performance.fst](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/cpu/111R/traced/performance.fst) · [cpu/111R/traced-result/physical-replay/ram-bytes.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/cpu/111R/traced-result/physical-replay/ram-bytes.csv) · [summary.json](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/summary.json) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/evidence-index.json)

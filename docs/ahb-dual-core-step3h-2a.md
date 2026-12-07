# Step 3H-2a — Write Pipeline Feasibility Analysis

基準 `ahb-lockstep-step3`／`5ba71a8b7` 加上已驗證的 3H-1b Working Tree。**本輪分析與驗證 PASS，完整 Write-to-Write Overlap 在現行契約下不可行。** 建議 3H-2b 先審查 RAM Write Fast Response，保留完整 Payload 比對、Non-Posted Response、原 CV-Wally AHB Interface、INCR8 與既有 Read Fast Path。功能 RTL 未修改。 [Git preflight](../artifacts/ahb-lockstep-step3h/3h2a-run-001/preflight/git.log) · [3H-1b](ahb-dual-core-step3h-1b.md)

## Write 完整資料流與實體 Side Effect

```mermaid
flowchart LR
    C["A/B D-cache / EBU"] -->|"HREADY ∧ HTRANS[1] Capture Address"| I["Ingress 各側 Owner / CAPTURE_DATA"]
    C -->|"下一 Data Phase HWDATA/HWSTRB"| I
    I -->|"OFFER / pair_ready"| P["Pair / Ordinal"]
    P --> M["Registered Comparator / MATCH"]
    M --> V["F1 Policy / Authorization"]
    V --> O["Output ADDRESS → DATA / owner_seq"]
    O --> U["Shared Uncore RAM 或 APB / UART"]
    U -->|"M_HREADY, M_HRESP, M_HRDATA"| R["RESPONSE → 雙側 Capture → RELEASE"]
    R --> C
```

| 階段 | 實際介面、Owner 與 RTL |
|---|---|
| Cache Writeback | `cachefsm` 由 Dirty Miss 或 CMO 進 `STATE_WRITEBACK`，以 `SelWriteback`、`CacheBusRW[0]` 選 Victim 的資料與位址。 `buscachefsm` 的 `BeatCntEn` 依 HREADY 推進，`FinalBeatCount`／`CacheBusAck` 結束 Writeback。rv64gc 的 512-bit Line 透過 64-bit AHB 為 INCR8。 [cachefsm](../src/cache/cachefsm.sv#L119) · [cache](../src/cache/cache.sv#L161) · [buscachefsm](../src/ebu/buscachefsm.sv#L107) · [rv64gc](../config/rv64gc/config.vh#L128) |
| Address 與 Data phase | EBU 由 IFU/LSU Arbiter 選 `HADDR/HWRITE/HTRANS`，`HWDATA/HWSTRB` 來自 LSU。 `ahbcacheinterface` 的 `wdreg/HWSTRBReg` 由 HREADY 更新；`PreHWDATA` 可來自 Writeback Cache Word 或非 Cache Store，對外 Data 在當筆 Address 被接受後才屬於新 Owner。即使當前 `HADDR/HWRITE` 已顯示下一筆，當拍 `HWDATA/HWSTRB` 仍屬於舊 Data Owner。 [EBU](../src/ebu/ebu.sv#L114) · [AHB cache interface](../src/ebu/ahbcacheinterface.sv#L111) |
| A/B 保存 | 每側在 `HRESETn && HREADY && HTRANS[1]` 寫 `req_addr/req_write/.../req_seq`、推進 `next_seq`，Write 進 `CAPTURE_DATA`。下一 Rising Edge 捕捉 `req_wdata/req_wstrb` 後進 OFFER；此時自己的 HREADY 低，Manager 仍持有該筆。兩側可在不同 Edge 接受，序號由各側真實握手推進。 [Ingress](../src/ebu/ahb_lockstep_ingress.sv#L49) · [Capture](../src/ebu/ahb_lockstep_ingress.sv#L73) · [Dual Ingress](../src/ebu/ahb_lockstep_dual_ingress.sv#L84) |
| Pair／MATCH／F1 | `pair_valid=A_req_valid && B_req_valid`，`pair_valid && pair_ready` 原子提交。Comparator 在該 Edge 保存 A/B Payload、序號與 Reasons，合法者使 `match_valid` 成立。Write 必須比較完整 Address／Control／HWDATA／HWSTRB，理由 bit7 為 Data、bit8 為 Strobe。F1 另外檢查有效類型、alignment、lock、1 KiB、Expected Address 和 Burst metadata，且 Output 有空間才授權。 [Pair](../src/ebu/ahb_lockstep_pair.sv#L20) · [Comparator](../src/ebu/ahb_lockstep_compare.sv#L70) · [Registered MATCH](../src/ebu/ahb_lockstep_compare.sv#L118) · [F1](../src/ebu/ahb_lockstep_burst_context.sv#L40) |
| 下游與完成 | 授權 Edge 把完整 Write 存進 `owner_*`；後續 `address_phase && M_HREADY` 接受新 M Address，`data_phase && M_HREADY` 終結該筆 Data。在活動 INCR8 等待下一授權時送 BUSY。 `fast_release` 要求 `ram_read`，因此即使 `ENABLE_READ_PIPELINE=1`，舊 Write 仍走 RESPONSE。 `A_rsp_valid/B_rsp_valid` 等兩側 `rsp_ready`；兩側先 capture `rsp_rdata/rsp_resp`，再用 `RELEASE_OK` 或 `ERROR_1/2` 回覆，`A_complete/B_complete` 由各側 Pending 與 HREADY 判定。 [Output](../src/ebu/ahb_lockstep_output.sv#L97) · [Owner FSM](../src/ebu/ahb_lockstep_output.sv#L161) · [Ingress Response](../src/ebu/ahb_lockstep_ingress.sv#L101) · [Guard 完成訊號](../src/ebu/ahb_lockstep_guard.sv#L87) |
| 真 RAM 寫入 | `HREADY & HSELRam & HTRANS[1] & HWRITE` 在地址 Edge 寫入 `memwriteD`，並存 `HADDRD`；Data phase 以 `memwriteD` 選舊地址。RAM 每個 `posedge clk` 對 `we && bwe[lane]` 的 Byte 寫入。物理 enable 是 `memwriteD`，未另外 AND 最終 HREADY；若配置使其在 stall 中持續為高，需依實際物理 Edge 計數。本輪真 Uncore gate 核對現行配置的 33 次物理寫入。 [RAM AHB](../src/uncore/ram_ahb.sv#L54) · [Byte RAM](../src/generic/mem/ram1p1rwbe.sv#L123) |
| 真 MMIO 寫入 | AHB/APB Bridge 在 `initTrans` 時保存 `PADDR/PWRITE/PSEL`，以 `PENABLE` 進 Access；`PWDATA/PSTRB` 取該 Data phase 的 payload。具等待握手的通用 APB 寫入以 Access 的 PREADY 結算；目前 UART APB 直接以 `PWRITE && PENABLE && PSEL` 產生 `MEMWb=0`，THR 收資料另需寄存器地址與 DLAB。按真 `MEMWb`、`Din` 與 APB signals 計數，一筆合法 THR write。Error 或共同 Reset 未提供 Rollback。 [Bridge](../src/uncore/ahbapbbridge.sv#L64) · [UART APB](../src/uncore/uart_apb.sv#L51) · [THR](../src/uncore/uartPC16550D.sv#L440) |

## 實測 Baseline

新增 15 個 Write 案例於既有完整 Guard TB，兩種 Read 開關均重跑原 3H-1 Directed 案例，Legacy 39 案、Optimized 40 案。Owner Replay 先以獨立 A/B/M Pins 建帳，核對 A/B/下游 Address、Data、Strobe、HRESP、Stall 與模擬 Byte Memory；Stage Replay 再核對 Pair、Registered MATCH、Authority 與 Response Capture。未授權接受、重複接受、未授權 Write Effect 均為 **0**。下表的 Write Burst metrics 在兩模式相同；Mixed scenario 的 Read 段可維持原有 Read Fast Path。

| 案例 | 下游／A、B Latency（Cycles） | 其他實測 |
|---|---|---|
| SINGLE Zero-wait 全 Strobe | 1／7、7 | RAM effect 1 |
| INCR8 Zero-wait Partial Strobe | **50／56、56** | 0 Overlap、0 Address/Data Wait、BUSY 42、RAM effects 8 |
| INCR8 每 Beat Wait | 62／70、70 | Address Wait 2 在首地址接受前；Data Wait 0/1/2/3/0/1/2/3 共 12；BUSY 51 |
| 連續 Write INCR8 | 每 Burst 50／56、56 | 16 effects、BUSY 84、跨 Burst Overlap 0 |
| A 早／B 早 3 Cycles | 50／59、56 或 56、59 | 每側依自己的 Address Accept 起算 |
| Write→Read、Read→Write、Write INCR8→Read INCR8、Read→Write→Read INCR8 | Write INCR8 仍為 50／56、56 | 回讀與更新後獨立 Byte Memory 相符 |
| MMIO byte Write | 兩拍 Data Wait | 受控模型在 `0x10000000` 寫入 `0x57`，一次 effect；實體 UART 另由 Uncore Gate 驗證 |
| Beat 4 的 Data／Strobe／Address／Control Mismatch | 各完成合法 Prefix 4 筆 | 第五筆無授權、下游接受及 Write Effect；Reason 對應不同欄位 |
| Write HRESP／共同 Reset | ERROR 正確送回兩側；Reset 分別取消未完成 Data 與未交付 Response | ERROR 案例只提交 3 筆合法 Prefix，受控 Slave 對 ERROR Owner 不寫入；共同 Reset 在 Data Edge 前產生 0 次 effect，完成後 Response Pending 時仍保留 1 次已完成 effect |

原定義以首 Address Acceptance 到最後 Data／Core Completion 的 Edge 差計算。同步 Zero-wait 每筆最後 A/B CAPTURE→Pair、Pair→Registered MATCH/F1 授權、授權→下游接受各 1 Cycle；下游完成到兩側完成 2 Cycles。首地址前的 Address Wait 影響 Core-facing，位於 Downstream Burst ROI 之外。本輪真 Uncore Gate 以 Synthetic A/B 驅動 Legacy Guard 與實體 Uncore，FST replay 核對 61 Owners、33 次 RAM 與一次 UART THR effect。Hello 擁有 37 次 UART 寫入與 0 次 RAM 寫入，真 CPU Dirty Writeback Latency **Pending**。 [Legacy metrics](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-0/write-summary-final.json) · [Optimized metrics](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/write-summary-final.json) · [實體 RAM/APB Replay](../artifacts/ahb-lockstep-step3h/3h2a-run-001/uncore/verification/uncore-replay.json)

### 前兩筆 Write 的 Edge Table

Optimized 模式 `write_zero`，pre-edge 觀測。A/B 的 W0 為 `0x80000000`，Data/Strobe=`0xbeef1234/0x01`；W1 為 `0x80000008`，Data/Strobe=`0xbeef1235/0x02`。

| Cycle | A/B Address／Data | Pair／Output／Response |
|---:|---|---|
| 543 | 接受 W0 NONSEQ | M IDLE |
| 544 | W0 Data/Strobe 有效並 Capture | W1 SEQ 可見，沒有上游 Credit |
| 545 | W0 OFFER | Pair W0 |
| 546 | W0 payload 保存 | Registered MATCH／F1 Authorization W0 |
| 547 | W0 Data 仍屬 W0，W1 地址仍等待 | M Accept W0 |
| 548 | 上游尚未完成 W0 | M Complete W0、Write Effect 1、Address phase BUSY |
| 549 | HREADY 仍低 | 兩側 Capture W0 Response |
| 550 | 同拍 W0 上游完成、W1 Address 接受；HWDATA/HWSTRB 仍是 W0 | M BUSY |
| 551 | W1 Data/Strobe 首拍有效並 Capture | M BUSY |
| 552 | W1 OFFER | Pair W1 |
| 553 | W1 payload 保存 | Registered MATCH／F1 Authorization W1 |
| 554 | W1 正等回覆 | M Accept W1 |
| 555 | W1 上游尚未完成 | M Complete W1、Write Effect 1 |
| 556 | HREADY 仍低 | 兩側 Capture W1 Response |
| 557 | W1 上游完成，接受 W2 Address | M BUSY |

[原始 FST](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/read-pipeline.fst) · [前兩筆實測波形](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/waveforms/write_zero.svg) · [完整 Owner Ledger](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/replay/owner-ledger.json)

## 因果證明與方案比較

設舊 Write 的下游完成 Edge 為 `Mdone[i]`，下一筆的首次上游正式地址接受為 `Aaccept[i+1]`，完整可用 Payload 在兩側均進入相應 Data Phase 後才存在。Non-Posted 且原 AHB 共用一條 HREADY，給下一筆 Address Credit 的同一 Edge 也會完成舊 Write；因此 `Mdone[i] ≤ Aaccept[i+1] < payload_sample[i+1] ≤ authorize[i+1] ≤ Maccept[i+1]`。對兩側不同步，完整比對以較晚一側的 Payload 有效時點為下限。即使 Response Fast Path 把第一個不等式縮成同拍，下一筆 Write Data 在該 Edge 之後才由原 EBU 的 HREADY-enable Registers 更新。故 `Maccept[i+1] > Mdone[i]`。實測 W0/W1 為 `548 < 550 < 551 < 552 < 553 < 554`。有限深度 FIFO 只能保存已獲得的合法 Payload，無法改變這個時序下限。

```mermaid
flowchart TD
    R["Read：下一 Address/Control 已可比較"] --> RM["舊 Data Complete 與新合法 SEQ Accept 可同拍"]
    W["Write：下一 Address 可見；當拍資料仍屬舊 Owner"] --> WC["下游確認舊 Write 完成"]
    WC --> WA["A/B 舊 Response 與新 Write Address Credit"]
    WA --> WD["下一 Data Phase：新 HWDATA/HWSTRB 才有效"]
    WD --> WM["完整 A/B MATCH + F1 後才 Dispatch"]
```

下列 Cycle 數皆為**推導**，假定同步、Zero-wait RAM、無 Fault、維持目前量測起訖與其餘 Stage。實測仍是 50／56。

| 方案 | Module／Signal、所需介面 | 契約、效益與風險 |
|---|---|---|
| A. 保留 Write 序列化 | 現有 Ingress／Pair／Comparator／F1／Output，無功能變更 | 保留完整 MATCH 與 Non-Posted，無 Write-to-Write Overlap、節省 0。既有 ERROR/Reset/Owner 行為與 Timing 不變。 |
| B. RAM Write Fast Response | Guard／Output 將舊 RAM Write 的 response eligibility 與 Read continuation 分開，Ingress 仍用原 `fast_release`、`next_seq`、`CAPTURE_DATA`。新增明確 opt-in | 保留完整 MATCH／Non-Posted，原 CPU/EBU/Uncore 介面可保留。將 2 拍 Response 降為 0 時，推導每 Beat 省 2，INCR8 **36／40**、SINGLE 1／5；下游 W→W Overlap 仍 0。要求舊 A/B seq、真 M_HREADY、無 error_seen/HRESP、共同 Reset；新 Address/Mismatch 只觸發保存路徑。Ready 路徑延長但不依賴 live next Write 比對，需檢查組合 Loop 與 STA。 |
| C. Write Capture／Comparator 合併 | Ingress／Dual Ingress／Pair／Comparator，把已合法進 Data Phase 的 live Payload 在 Capture Edge 送入比較，與早到一側保存資料對齊；必要時設擇一 Claim | 可以保留兩項契約與原 CPU，無 W→W Overlap。若省掉 Capture 後等待 Pair 的一拍，單獨推導 **43／48**；和 B 收益可合併至 **29／32**，尚未驗證。新關鍵路徑含 128-bit 級的雙側資料比較、Strobe 與 metadata；若 overlap Saved OFFER，容易重複 Claim。Fault/Reset 後須保持 Owner 原子性。 |
| D. Write→Read 邊界 Overlap | Guard／Output／F1 增加舊 Write 的 Response eligibility 和新 Read NONSEQ 資格；獨立新 Address mux 與舊 Write Data mux；跨 Context 原子交接 | Read 不依賴下一筆 HWDATA，可在亮出新 Read 時比較完整 A/B Control；保留舊 Non-Posted，原 CPU 介面理論可保留。目標單一 W→R 邊界最多省下原先至下游 Read Accept 的排程間隔，取決於是否另做 B 與 REG startup。真單埠 RAM 的 `memwriteD & memread` 可使下一 Data phase 增加 Wait；收益不是固定零等待。必須隔離舊 Write error、Reset 與新 Read Owner。Critical Path 增加 Ready→EBU→新 Address 比對／解碼，先限 RAM。 |
| E. 完整 Payload Buffer／Queue | Guard 內可緩衝已接受的 Write Payload；若要預先取得多筆完整資料，需新的 Manager/EBU 或上層契約 | 現行介面能保存與處理 Backpressure；單一 Non-Posted ingress 每側無法先取得多筆合法 Payload，節省的 W→W Overlap 為 0。若改 Manager 介面，需處理 Queue 順序、Credit、Reset cancel 與 ERROR 回送。 |
| F. Posted Write／先送地址再比資料 | Posted 需改 Response／可見順序；地址先送等同提前分配下游 Write Owner | 會破壞現行 Non-Posted 或完整 MATCH-before-dispatch。真 RAM 可由已接受 Address 登記 `memwriteD`，UART 有不可收回的 THR effect。Data Mismatch 或 ERROR 後無法普遍撤回。排除實作，無可採用的 Cycle 估計。 |

## 跨 Burst 範圍

Read→Read 的共同瓶頸是 F1 舊 Context 尚在第八個 Data Phase、現有只允許 `accepted_count<8` 的 SEQ Fast Accept，仍可研究獨立 Boundary Context。Write→Write 在這個共同瓶頸外還有下一 Payload 的因果下限。Write→Read 的新 Owner 可由 live Address/Control 完整比對，但需要方案 D 的資格、Mux 與 ERROR 優先序；Read→Write 即使舊 Read 快回覆，下一筆 Write Payload 仍須等新上游地址之後。兩個寫入方向的 Boundary 載入也都應分別結算舊 Data 與新 Address 狀態。3H-1b 的合法 Boundary fallback 保留。

## 3H-2b 建議及驗收

建議優先嘗試 B 的好處是保留既有 Capture／Registered MATCH、F1 和下游排程程式。預定檔案為 `src/ebu/ahb_lockstep_guard.sv`、`ahb_lockstep_output.sv` 和 opt-in 的 `src/wally/wallylockstepsoc.sv`；若原本內部 fast release 連線足夠，Ingress／Dual Ingress 只需檢查現有合約，無須加新功能 Port。候選 `ENABLE_RAM_WRITE_FAST_RESPONSE`、RAM Write qualification 與 response-only `fast_release` 是提案名稱，現行 RTL 尚無此參數。Response eligibility 使用合法已接受的舊 Write Owner、範圍、各側 `rsp_ready`/ordinal 與真正 `M_HREADY&&!M_HRESP&&!error_seen`；與 `fast_accept` 的 Read-only continuation 拆開，避免把新 Write 誤當同拍已授權。測試／Replay 預定沿用本輪工具與 3H-1b。

- **PASS** 要求兩版預設 Disable/明確 Enable 分別驗證，原 Legacy 與 Read Zero-wait **8／11、七次 Overlap** 保持，MMIO 回覆與 ERROR／Reset 行為保持。同步 Zero-wait RAM Write 的目標為 Response Distribution **2→0**、SINGLE Core-facing **7→5**、INCR8 **50／56→36／40**；允許合法 Input Wait，逐 Owner 另報 Data Wait、兩側 Skew 與 Burst Latency。Write-to-Write Overlap 保持 0。
- **PASS** 另需完整 A/B metadata/Data/Strobe 比對後才允許 Write 地址送至 Uncore；每個已授權 Owner 的實體 RAM/APB effect 逐筆核對。HRESP 兩階段仍屬舊 Owner；新 Mismatch 不丟已合法完成的 Response，Reset 自己的 Epoch 結算未完成部分，已發生的效應保留。重跑 F1、F2、F3a/b/c、3B～3E、Controller／EBU、3H-1b與本輪全套。Verilator 不產生 UNOPTFLAT／Latch，實體 STA 若尚無工具明列 Pending。
- **FAIL** 包含任何提前成功 Credit、漏比對、未授權或重複 Write、錯配 Owner、遺失舊成功或 ERROR 回覆、Read/Legacy Regression 或上述 Zero-wait 目標失敗。Partial 必須按實測標示，完整 F2b 仍另驗。

真 CPU Workload 建議固定 linker 區域用 64-byte aligned cacheable RAM 測試陣列。依 rv64gc 每 Way 4096 bytes、4 Ways 的組態，取相隔 4 KiB 的五個 Cache Lines 輪流 Store 八個有辨識度的 64-bit 值，形成同 Set Dirty Victim 壓力；另用受控 `cbo.clean` 或 `cbo.flush` 固定觸發線作獨立案例。Benchmark 先 Warm-up，量測期間不呼叫 UART，以 `fence`、固定 `tohost` 與 AHB Drain 驗證終點。需 trace Cache Dirty/Writeback／Guard Owner 與真 RAM 寫入，檢查 INCR8 八個 Address、全八 Byte Lane 以及回讀，且用相同 ELF、rv64gc、Reset 和 ROI 跑兩模式。替換策略與寫回次數由實際 Trace 確認。此 Workload 尚未執行。

## Meeting Summary

- 研究問題是現有 AHB 與 Non-Posted 安全契約容許縮短哪些 Write Stage。上方兩圖可用於 Meeting，分別呈現 Write 端到端資料流，以及 Read/Write Pipeline 的因果差異。
- Zero-wait Write INCR8 實測兩版均 **50／56 Cycles、0 Overlap**。首兩筆波形顯示 W1 Address 與舊 W0 Data 同時存在，但 W1 HWDATA/HWSTRB 要在 W0 Core-facing Completion／W1 Address 接受之後才屬於 W1。
- 首選消除兩拍 Response Distribution，完整 Write MATCH、Non-Posted、Read Fast Path 及 Boundary fallback 保留。Write→Read 與 Capture Stage 合併可再評估。跨 Burst、真 Core Dirty Writeback、Write Pipeline 實作與實體 STA Pending。
- PPT 素材 [前兩筆 Write](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/waveforms/write_zero.svg) · [每 Beat Wait](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/waveforms/write_waits.svg) · [合法 Prefix 後的 Control Mismatch](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/waveforms/write_control_mismatch.svg) · [ERROR 波形](../artifacts/ahb-lockstep-step3h/3h2a-run-001/directed-1/waveforms/write_error.svg) · [真 UART Side Effect CSV](../artifacts/ahb-lockstep-step3h/3h2a-run-001/uncore/verification/uart-apb-ledger.csv)

本輪 Stage Replay 初版預設 Authorization 到 Acceptance 固定一拍，遇實際 Address Stall 觸發 Assertion。修正為核對先後下限並保存實際差值，兩份失敗 Log 與最終結果皆保留。無功能 RTL 變更。實體 STA Pending，完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`。停在 3H-2a 等架構審查。 [本輪 Diff](../artifacts/ahb-lockstep-step3h/3h2a-run-001/step3h2a.patch) · [完整 tracked Diff](../artifacts/ahb-lockstep-step3h/3h2a-run-001/tracked-final.patch)

# Step 3H-1 — Read INCR8 Pipeline Overlap

2026-12-07。基準為 `ahb-lockstep-step3`／`5ba71a8b7`，沿用 [Step 3H-0](ahb-dual-core-step3h-0.md) 的完整 Guard Baseline。Legacy 預設保留，經明確 opt-in 才會啟用 RAM Read INCR8 Fast Path。Read F2b 的 Burst 內部 Zero-wait 驗收通過。完整 F2b 維持 `NOT_MET`、`full_F2_acceptance_complete=false`，跨 Burst、Write Pipeline 與 Physical STA 仍 Pending。

## 架構與修改點

```mermaid
flowchart LR
    AB["Core A/B AHB"] --> S["各側 Saved Ingress"]
    S --> P["Pair / Registered Comparator"]
    P --> V["F1 Validator"]
    V --> O["序列化 Output / 單一 Owner"]
    O --> U["唯一 Shared Uncore"]
    U --> O
    O -->|"保存、Barrier、Release"| S
```

```mermaid
flowchart LR
    AB["Core A/B AHB"] --> S["各側 Ingress / req_seq"]
    S --> P["Saved Pair / Registered Comparator"]
    AB -->|"live address/control"| Q["Preview Compare / next_seq"]
    P --> V["共用 F1 Validator"]
    Q -->|"完整 Read MATCH"| V
    V --> AS["Registered Address 或同拍 SEQ Address"]
    AS -->|"address/control"| U["唯一 Shared Uncore"]
    AS -->|"down_accept 才交接"| D["Data Owner / owner_seq"]
    D -->|"舊 Write Data + Strobe"| U
    U -->|"舊 Owner 的回覆"| R["雙側 Credit / qualified fast release"]
    D --> R
    R -->|"快回覆或 Registered Barrier"| S
```

| Module | 修改 |
|---|---|
| `ahb_lockstep_guard` | 新增預設關閉的 `ENABLE_READ_PIPELINE` 與 `RAM_BASE/RAM_MASK`。 `preview_match` 比對兩側 `HADDR/HWRITE/HSIZE/HBURST/HPROT/HTRANS/HMASTLOCK`，兩側須有有效 Transfer，`next_seq` 須對應 Pair Ordinal，只允許 Read。 `fast_response_ready` 改以兩側既有 `rsp_ready` 與 `req_seq == owner_seq` 授給舊 Owner。原 Registered Comparator 持續比對保存的 Address、Control、Write Data/Strobe，並保留原 Sticky Fault 和逐欄 Reason。 [Guard](../src/ebu/ahb_lockstep_guard.sv#L65) |
| `ahb_lockstep_ingress`、`ahb_lockstep_dual_ingress`、`ahb_lockstep_pair` | 兩側依真實 HREADY Capture、更新 `next_seq`。當 `fast_claim` 同拍成立時，新 Owner 直接進 `WAIT_RESPONSE`，Pair Ordinal 與 Count 同拍增加一次。若只有 `fast_release`，各側可獨立接受下一筆，並維持原 OFFER／CAPTURE_DATA 與 Peer Wait。 [Ingress](../src/ebu/ahb_lockstep_ingress.sv#L40) · [Dual Ingress](../src/ebu/ahb_lockstep_dual_ingress.sv#L96) · [Pair](../src/ebu/ahb_lockstep_pair.sv#L48) |
| `ahb_lockstep_burst_context` | F1 的 Shape、Alignment、1 KiB、Expected Address、SEQ 與固定控制欄位由同一組 `reasons` 檢查。 `continuation_legal` 要求舊 DATA、Read Burst 仍 Active、Accepted<8、無 Fault。同拍 `fast_accept` 與舊 `down_complete` 分別加 Accepted、Completed，更新 Expected Address 並維持 DATA；第八個 Data Completion 關閉舊 Context。 [Validator](../src/ebu/ahb_lockstep_burst_context.sv#L40) |
| `ahb_lockstep_output` | Saved NONSEQ 以原 `EMPTY → ADDRESS → DATA` 發起。DATA Cycle 可以同時存在 `preview_seq` 的已匹配 Address 與 `owner_seq` 的舊 Data。僅真實 `fast_accept` 換入 Data Owner。 `fast_release` 可獨立交付舊 RAM Read Response；若沒有續送則回 EMPTY。Write、其他位址、ERROR 保留原 RESPONSE／RELEASE。 `wait_seen` 鎖住下游 BUSY／IDLE 直到 Stall 解除的 Edge，下一地址由 Saved Path 發起。 [Output 資格及 AHB Mux](../src/ebu/ahb_lockstep_output.sv#L97) · [Output FSM](../src/ebu/ahb_lockstep_output.sv#L147) |
| `wallylockstepsoc` 與 TB | Wrapper 從 P 傳入原 RAM Base/Range，rv64gc 為 `0x80000000`／`0x07ffffff`，資格也檢查整個 INCR8 含最後 Byte。使用 `CVW_READ_PIPELINE` 的 Dual Hello Testbench 可 opt-in。舊 TB 的新 Ports 接 Legacy Const，原 Assertions 繼續生效。雙 Core 被動 Monitor 遇到同拍事件先結算 Data，再登記新 Address。 [Wrapper](../src/wally/wallylockstepsoc.sv#L130) · [TB 開關](../testbench/testbench.sv#L700) · [Monitor](../testbench/common/dualcore_monitor.svh#L71) |

原 `wallypipelinedcore`、Cache、IFU、LSU、EBU、Uncore、Memory Map 與 `rv64gc BURST_EN=1` 均未修改。First Beat 由完整 Saved 路徑授權，正常情況下第 3 Cycle 下游接受。完整 Guard 每次快速接續仍比對兩側實際輸入，預期地址只在 MATCH 與 F1 Policy 皆通過後用於輸出。兩側可能在釋放舊 Data 時已接受不匹配的下一筆；該筆依各側 Handshake 保存，Registered Comparator 產生原 Reason 並 Fail-closed。舊 Data 的 HRDATA/HRESP 依舊 Owner 保持正確。ERROR 第一拍無 Credit，第二拍終結該 Master Data Phase；兩側透過既有 Error States 回覆。若上游在 ERROR_2 還提出 Valid Address，其真實上游接受仍入帳，Sticky Fault 禁止該 Owner 授權。共同 Reset 取消未完成的 Owner 並清 Context；合法 Prefix Write Side Effect 仍保留。

## 完整 Guard 實測

FST 與 CSV 均來自 Assert-enabled Verilator Simulation。先依外部 Bus Pins 重建 A、B、Downstream Handshake，按 Epoch 與 Ordinal 獨立對齊，驗證全部 Address/Control、Write Payload、RAM Byte Effect、Read Data 與 HRESP，最後才比對內部計數與 Owner 事件。SVG 的 pre-edge samples 逐列與 FST 轉換的 VCD 交叉核對。 [Legacy Replay](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-0/replay/summary.json) · [Optimized Replay](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/replay/summary.json)

| 同步 Zero-wait RAM Read INCR8 | Legacy | Optimized |
|---|---:|---:|
| Downstream Burst Latency | 43 | **8** |
| Core-facing Burst Latency A／B | 48／48 | **11／11** |
| Burst 內 Downstream Overlap | 0 | **7** |
| Downstream Address / Data 完成 | 8／8 | 8／8 |
| A/B 回覆完成 | 各 8 | 各 8 |

量測定義沿用 3H-0，以 First Address Acceptance 到 Last Data Completion 的 Cycle 差計算。Optimized 與 Legacy 的第一個 M Address Acceptance 均在 Cycle 16，A/B 均在 Cycle 13 接第一筆。Latency 差異由 Burst 內的七次真實重疊與 Response Fast Release 產生。

| Cycle / ps | A/B 新 Address Acceptance | M 新 Address Acceptance | M 舊 Data Completion | A/B 回覆 Completion |
|---|---|---|---|---|
| 13 / 135 | B0 | — | — | — |
| 14 / 145 | — | — | — | — |
| 15 / 155 | — | —（Saved MATCH 授權 B0） | — | — |
| 16 / 165 | — | B0 NONSEQ | — | — |
| 17 / 175 | B1 | B1 SEQ | B0 | B0 |
| 18 / 185 | B2 | B2 SEQ | B1 | B1 |
| 19 / 195 | B3 | B3 SEQ | B2 | B2 |
| 20 / 205 | B4 | B4 SEQ | B3 | B3 |
| 21 / 215 | B5 | B5 SEQ | B4 | B4 |
| 22 / 225 | B6 | B6 SEQ | B5 | B5 |
| 23 / 235 | B7 | B7 SEQ | B6 | B6 |
| 24 / 245 | — | — | B7 | B7 |

B0 起始位址 `0x80000000`，每 Beat +8 Bytes。首三個 Cycle 的啟動時間來自 Saved Pair、Registered MATCH 與 Registered Dispatch，沒有把 First Acceptance 往後推來美化數字。 [Zero-wait Edge CSV](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/replay/zero-edges.csv)

### Directed cases

| 測項 | 本輪證據 |
|---|---|
| SINGLE、INCR8、Back-to-back、Read→SINGLE、Read→Write INCR8→Read INCR8 | 兩模式 PASS。Optimized 各完整 Zero-wait Read Burst 7 次內部 Overlap，兩連續 Burst 合計 14；Boundary 保守序列化。Write Burst 的八筆 Partial Strobe 均正確，後續 Readback 與獨立 Byte Memory 相符。 |
| A 先、B 先、Burst 中間單側 BUSY、同步 BUSY、非 RAM | 兩模式 PASS。A/B 各自依自己的 HREADY 前進。中段 Skew 或 BUSY 時保留舊回覆與未配對 Owner，恢復後完成。非 RAM 的完整 Burst 走 Legacy，Overlap 0。 |
| First/Middle/Last Beat Data Wait 1/3/2 Cycles、Address Wait 2 Cycles | 兩模式 PASS。Optimized 的 Data Wait 案例實測 5 次 Overlap，經 Stall 的該 Edge 保持 BUSY/IDLE，Raw Wait 與 Address Hold 由 SVA 和 Replay 核對。獨立 Address Wait 後仍有 7 次 Overlap。 |
| First、Middle、Last Address/Control Mismatch；相同但非法的 Expected Address | 兩模式 PASS。故障前分別合法完成 0／4／7／4 筆。Middle Mismatch 與舊 Data Completion 同拍可見；該 Edge 正確交付舊 Owner，兩側新 Address 被實際接受並各自保存；新 Owner 的 M Authorization 與 Acceptance 為 0。 |
| HRESP ERROR、共同 Reset | 兩模式 PASS。下游 ERROR 及 A/B HRESP 各保留 Low-ready/High-ready 兩拍。不 Dispatch ERROR 後的新 Address。Reset 分別取消已授權 Address、已接受 Data、已完成但未交付的 Response；Optimized 另驗證在重疊 Edge 後立即 Reset。下一 Epoch 完整 INCR8 正常完成。 |
| Write Data/Strobe Mismatch、合法 Prefix | 兩模式各完成兩組四筆合法 Prefix Write。待比對失敗的下一筆沒有下游授權、接受或寫入。每模式合計合法寫入 16 次，未授權 Write Side Effect=0，無重複交易。 |

原始波形與實測摘錄： [完整 Optimized FST](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/read-pipeline.fst) · [完整 VCD](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/read-pipeline.vcd) · [八筆 Zero-wait／七次 Overlap](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/zero.svg) · [Wait Hold](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/waits.svg) · [Mismatch 與舊 Completion](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/middle_mismatch.svg) · [完整 Owner Ledger](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/replay/owner-ledger.json)

## Timing 與剩餘範圍

`fast_release` 的條件取自舊 Data Owner、兩側已登記的 `WAIT_RESPONSE`／Ordinal、M_HREADY、M_HRESP、Reset 及 Error 狀態。 `preview_match`、`continuation_legal` 與即時新 Address 不回饋到 `fast_release`。原 rv64gc RAM HREADY 來自 `readyreg`，Uncore 用 delayed Select 產生 HREADY；APB Bridge 的 HRESP 常數為 0。已檢查兩種 Directed Top 與 opt-in 真 SoC 的 Verilator Elaboration/Lint，無 `UNOPTFLAT`、Latch、Warn 或 Error。可能的 Critical Path 為舊 Data Phase HREADY/HRESP → A/B upstream HREADY → EBU Address/Control → Comparator／F1 qualification → M_HTRANS／Uncore decode。Read Data Path 另有 M_HRDATA → Guard bypass mux → Core Cache Input。環境查無 Yosys、OpenSTA、OpenROAD、Vivado 或 Quartus STA，因此 **STA Pending**，沒有實體 Clock Slack 或 Timing Closure 數據。

F2b 在目前階段只接受合法 RAM Read INCR8 的 Burst 內部 Overlap。Write Pipeline、跨 Burst 的舊最後 SEQ Data／新 NONSEQ 同拍與其他 Slave Fast Path 維持 Pending；一般 Wait 後會插入安全的一個 Saved Dispatch，測例顯示其代價。遇到真正 Core 的其他 Workload、Timing Closure 或正式效能變動，留給後續各階段獨立驗收。本階段未進 3H-2、Real-Core Fault Injection、Recovery 或 Rollback。

## Regression 與真雙 Core Smoke

| Gate | 結果 |
|---|---|
| Verilator 5.036 Directed Lint / Build / Assertions / 獨立 Replay | Legacy 24 案、Optimized 25 案全部 PASS，無 Verilator Warning/Error |
| F1 / F2 | F1 103 案 PASS；F2 RV64、RV32、explicit32 各 37 筆合法 Owner，獨立 Replay PASS |
| F3a / F3b / F3c | F3a 1,008 Mismatch／21 Reset，F3b 432 ERROR／18 Reset；F3c 248/248 符合預期，208 個 Exit 0、40 個預期非零 |
| Step 3B～3E | `run_guard.py` 與巢狀 3D／3C／3B 全部 PASS |
| 原 Controller／EBU | Controller 25 案／148 筆，EBU 27 案／236 筆，PASS |
| 真雙 Core Hello Smoke | 兩側 tohost 成功退休並排空、退休序列相同、各 1,016 筆 AHB Owner、UART 37 Register Write／36 Character Bytes、RAM Write 0；獨立重播實測 36 個 Read INCR8、下游 252 次 Overlap，各 Burst 下游 8 Cycles、A/B 各 11 Cycles |

Smoke 使用原 rv64gc／Shared Uncore、凍結 Hello ELF 與原 Wrapper 啟動選項。此數據只驗證該次 Bus 行為與程式正常結束。未用 Smoke 終止 Cycle 計算新 System Overhead，3H-3 與 3H-4 留待獨立驗收。 [Smoke Summary](../artifacts/ahb-lockstep-step3h/3h1-run-001/hello/summary.json) · [Smoke AHB Replay](../artifacts/ahb-lockstep-step3h/3h1-run-001/hello-replay.json) · [Smoke FST](../artifacts/ahb-lockstep-step3h/3h1-run-001/hello/dual/dualcore.fst)

開發時確認 SystemVerilog 的 `.*` 在新增 Port 後仍須有對應識別字，已在原 TB 顯式接 Legacy Const。真雙 Core 的舊被動 Monitor 原先假設 Address、Data 互斥，已將 Completion 的舊 Owner 結算放在 Address 登記之前，並在 Overlap Edge 用 Pair Ordinal 檢查新 Address；RAM 和 UART Physical Write 仍檢查舊 Data Owner。第一版 Directed 測完後補上 Address Stall、中段單側 BUSY Skew、非 RAM、雙側相同但非法的 Validator 案例，保留兩輪原始證據。STA 採工具可用性檢查，無實體 STA 結果。

### 重現與 Git

Run Root 為 `artifacts/ahb-lockstep-step3h/3h1-run-001/`。 `preflight/` 保存修改前 Source、SHA256、Git 狀態與 Diff，`source-snapshot/` 保存交付版。外層 `*.command`、`*.rc`、`*.log` 與 Runner 內各 Build、Lint、Simulation 的實際命令、Return Code、原始 FST/CSV/JSON 均保留。重跑使用新目錄。 [修改前 Git 狀態](../artifacts/ahb-lockstep-step3h/3h1-run-001/preflight/git.log) · [Regression Summary](../artifacts/ahb-lockstep-step3h/3h1-run-001/regression-summary.json) · [本輪 Diff](../artifacts/ahb-lockstep-step3h/3h1-run-001/step3h1.patch) · [完整 tracked Diff](../artifacts/ahb-lockstep-step3h/3h1-run-001/tracked-final.patch) · [最終 Git 檢查](../artifacts/ahb-lockstep-step3h/3h1-run-001/final-git.log)

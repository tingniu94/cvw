# Step 3H-4 — Formal Performance Comparison

**PASS。** 三個 Workload、五種架構共 15 組通過共同 ROI 的獨立 Replay。本階段以 3H-3 已完成的功能 RTL 為基礎。完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`，實體 **STA Pending**。 [完整 Replay JSON](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/comparison.json) · [證據索引](../artifacts/ahb-lockstep-step3h/3h4-run-001/evidence-index.json)

## 架構、輸入與 ROI

| Mode | CPU／AHB 架構 | ENABLE_READ_PIPELINE | ENABLE_WRITE_FAST_RESPONSE |
|---|---|---:|---:|
| Single | `wallypipelinedsoc`，原 `ahb_shared_guard` Combinational Pass-through | N/A | N/A |
| 00 | `wallylockstepsoc`，Legacy Dual Guard | 0 | 0 |
| 10 | `wallylockstepsoc`，Read Pipeline | 1 | 0 |
| 01 | `wallylockstepsoc`，Write Fast Response | 0 | 1 |
| 11 | `wallylockstepsoc`，Read Pipeline ＋ Write Fast Response | 1 | 1 |

- 全組使用 rv64gc、`BURST_EN=1`、同一 Uncore Configuration、相同 Testbench Clock／Reset，以及各 Workload 共用的 ELF、Memory Image 和 `tohost` Address `0x80001000`。Single 架構、Config、EBU 及 Uncore 的 SHA-256 與 3H-0 Baseline 相符。這次重跑的 Single Hello CPU 與 AHB 原始 CSV 均與 Baseline 逐 Byte 相同。四個 Dual Build 取自 3H-3，核對功能 RTL／Configuration／CPU Monitor Hash、原始 Build 命令及各開關後，以相同 Binary 重跑 Read-heavy。Hello／Dirty Dual 使用 3H-3 原始資料重新 Replay；Single 的三個 Workload 均在本輪實測。 [原 Single 架構](../src/wally/wallypipelinedsoc.sv#L80) · [原 Pass-through](../src/ebu/ahb_shared_guard.sv#L37) · [證據索引](../artifacts/ahb-lockstep-step3h/3h4-run-001/evidence-index.json)
- ROI `reset_release_to_retired_tohost_and_drained_v1` 含首次 Reset Release 後觀察的 Rising Edge，直到第一次取樣到 Completion Flag 的 Edge 前。各實體 Core 必須退休對 `tohost` 寫入 1 的 Store，且所有觀測到的 AHB Data Owner 已排空。TB Clock 為 10 ps，僅供 Simulation；Total Cycles 是共同區間長度，CPI 為該長度除以各 Core 自己的退休指令數。Pipeline Stall Union 為該 Core 五個 Pipeline Stall Signal 的逐 Edge OR。 [TB 取樣與終止契約](../testbench/common/cpu_performance.svh#L63) · [3G-3 定義](ahb-dual-core-step3g-3.md)
- **Hello** 使用凍結的 Hello Wally ELF；驗證原 UART 字元序列、37 筆合法 UART Write、`tohost` 與 Owner 排空。**Read-heavy** 使用 Assembly，從 `0x80002000` 起逐一讀 32 條 64-byte 冷 Cache Line，資料為 1 至 32、其餘 Lane 為零。CPU 檢查 Sum 528 後才回報成功。獨立 Replay 另外重算輸入資料、核對 32 個 D-cache Fill 的完整八拍與另外三個取指／程式相關 Read Burst。**Dirty Writeback** 沿用 3H-3 ELF，兩個 Set 各填滿四條 Dirty Line，第五條同 Set Load 各觸發一次 Eviction，剩下六條由 `cbo.clean` 寫回。rv64gc D-cache 為 16 KiB、4 Ways、64 Sets、64 Bytes／Line，故同 Set 地址間距為 4 KiB。 [Read-heavy Source](../tests/ahb_lockstep/workloads/read_heavy.S) · [Read-heavy ELF／Memory Image／Expected](../artifacts/ahb-lockstep-step3h/3h4-run-001/read-workload/) · [凍結 Hello／Dirty 輸入](../artifacts/ahb-lockstep-step3h/3h4-run-001/frozen-inputs/) · [3H-3 Workload](ahb-dual-core-step3h-3.md)

## 共同 ROI 效能

Dual A/B 的退休數、CPI 與下列各 Stall 指標相同。每個 Stall 欄位各自計數。

| Workload | Mode | Total Cycles | Retired／Core | CPI／Core | Stall Union | IFU／LSU Stall | I-cache／D-cache Stall | UART LSR Poll |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Hello | Single | 11,588 | 5,761 | 2.012 | 5,500 | 377／3,869 | 252／110 | 1,216 |
| Hello | 00 | 12,768 | 4,117 | 3.101 | 8,310 | 1,381／6,227 | 1,252／550 | 668 |
| Hello | 10 | 11,702 | 4,186 | 2.796 | 7,185 | 454／6,004 | 327／143 | 691 |
| Hello | 01 | 12,768 | 4,117 | 3.101 | 8,310 | 1,381／6,227 | 1,252／550 | 668 |
| Hello | 11 | 11,702 | 4,186 | 2.796 | 7,185 | 454／6,004 | 327／143 | 691 |
| Read-heavy | Single | 584 | 171 | 3.415 | 382 | 20／330 | 20／330 | N/A |
| Read-heavy | 00 | 1,984 | 171 | 11.602 | 1,782 | 100／1,650 | 100／1,650 | N/A |
| Read-heavy | 10 | 689 | 171 | 4.029 | 487 | 26／429 | 26／429 | N/A |
| Read-heavy | 01 | 1,984 | 171 | 11.602 | 1,782 | 100／1,650 | 100／1,650 | N/A |
| Read-heavy | 11 | 689 | 171 | 4.029 | 487 | 26／429 | 26／429 | N/A |
| Dirty Writeback | Single | 745 | 439 | 1.697 | 222 | 26／190 | 20／190 | N/A |
| Dirty Writeback | 00 | 1,647 | 439 | 3.752 | 1,124 | 106／1,012 | 100／1,012 | N/A |
| Dirty Writeback | 10 | 1,166 | 439 | 2.656 | 643 | 32／605 | 26／605 | N/A |
| Dirty Writeback | 01 | 1,519 | 439 | 3.460 | 996 | 106／884 | 100／884 | N/A |
| Dirty Writeback | 11 | 1,038 | 439 | 2.364 | 515 | 32／477 | 26／477 | N/A |

Latency 使用首個正式 Address Acceptance 至第八筆 Data Completion 的 Edge 差。表內每個數值為 Min＝Max＝Mean，Single Dirty Read 是唯一例外。Single 使用原 Shared AHB 同一介面觀察兩個方向的 Latency，Guard 專屬的 Pair／Authorization／Response Barrier／Peer Wait 為 N/A。

| Workload | Mode | Read／Write INCR8 數 | Read 下游／A、B | Write 下游／A、B | 下游 Overlap／BUSY | 下游 Address／Data Wait | 下游接受數 |
|---|---|---:|---:|---:|---:|---:|---:|
| Hello | Single | 36／0 | 8／8 | N/A | 252／0 | 0／1,253 | 1,541 |
| Hello | 00、01 | 36／0 | 43／48 | N/A | 0／1,260 | 0／705 | 993 |
| Hello | 10、11 | 36／0 | 8／11 | N/A | 252／0 | 0／728 | 1,016 |
| Read-heavy | Single | 35／0 | 8／8 | N/A | 245／0 | 0／0 | 280 |
| Read-heavy | 00、01 | 35／0 | 43／48 | N/A | 0／1,225 | 0／0 | 280 |
| Read-heavy | 10、11 | 35／0 | 8／11 | N/A | 245／0 | 0／0 | 280 |
| Dirty Writeback | Single | 13／8 | 8–9，Mean 8.154（同介面） | 8／8 | 149／0 | 2／2 | 168 |
| Dirty Writeback | 00 | 13／8 | 43／48 | 50／56 | 0／791 | 0／0 | 168 |
| Dirty Writeback | 10 | 13／8 | 8／11 | 50／56 | 91／336 | 0／0 | 168 |
| Dirty Writeback | 01 | 13／8 | 43／48 | 36／40 | 0／679 | 0／0 | 168 |
| Dirty Writeback | 11 | 13／8 | 8／11 | 36／40 | 91／224 | 0／0 | 168 |

- A/B Peer Wait 在全部 Dual 組為 0。各 Saved Owner 的 Pair→Registered MATCH／Pair→Authorization／Authorization→Downstream Acceptance 均為 1／1／1 Cycle；合法 Read SEQ bypass 的 Preview MATCH→Authorization→Acceptance 同拍各為 0。完整各介面的 Wait 與 Latency Min／Max／Mean 保存於 Replay JSON，分類可重疊。比如 Read-heavy Legacy 的 A/B 各有 Address／Data Wait 1,225／1,400 Cycles，Mode 11 為 105／105，兩者下游皆為 0。 [Replay JSON](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/comparison.json)
- Dual Dirty 的 64 筆下游 RAM Write→A/B Response 在 00／10 各為 2 Cycles，在 01／11 各為 0。Hello 的 37 筆 UART Write 在四組均為 2 Cycles。Single 的兩個 9-Cycle Read 是 `0x80006000` 與 `0x80006040`，Replay 各記錄一次 Wait，對應 RAM Write Data 與下一個 Read Address 的衝突。Single 的 149 次 overlap 包含傳統 AHB 混合 Read／Write overlap；下文的寫對寫與跨 Burst 限制適用於 **Dual Guard**。 [Single Dirty Burst CSV](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/Dirty-Single/burst-latency.csv) · [RAM Ready 控制](../src/uncore/ram_ahb.sv#L64)

## Overhead、獨立效益及交互作用

Overhead 分母是 Single Cycles；Reduction 分母是 Legacy 00；Speedup 為 00／11。Read 與 Write 的各自效益為相對 00 的 Cycle Reduction。交互作用以合併節省扣除兩項獨立節省。

| Workload | 00 vs Single | 11 vs Single | 00→11 降幅 | Speedup | Read-only 省 | Write-only 省 | 合計省 | 交互作用 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Hello | +10.18% | +0.98% | 8.35% | 1.091× | 1,066 | 0 | 1,066 | 0 |
| Read-heavy | +239.73% | +17.98% | 65.27% | 2.880× | 1,295 | 0 | 1,295 | 0 |
| Dirty Writeback | +121.07% | +39.33% | 36.98% | 1.587× | 481 | 128 | 609 | 0 |

- **Hello。** 00→11 的 36 個 Read INCR8 各少 37 Core-facing Cycles，Burst Latency 差合計 1,332 Cycles；全系統實測少 1,066 Cycles。Read 加速後，兩版的時間相依 UART LSR Poll 反而增加 23 次，下游 SINGLE Read 同增 23 筆，Data Wait 多 23 拍。退休多 69 條，全部分布於 `0x80000230/234/238` 三個 Poll Loop PC，每個各多 23 次。各組排除三個 PC 後退休序列完全一致，UART 輸出也一致。1,332 與 1,066 間的 266 拍是總帳差額。Poll 的動態工作量、UART Wait 與 Pipeline 相依同時改變，因此這組資料不足以把 266 拍逐項分攤。Single 的 1,216 次 Poll 也使 +0.98% 只代表此完整 Workload 的 Cycle Overhead。
- **Read-heavy。** 五組皆為 171 指令與 280 筆內容相同的 AHB Transaction。35 × (48−11) = 1,295，與 00→11 的 Total Cycles 及 Stall Union 降幅完全一致。11 比 Single 多 105 Cycles，等於 35 × (11−8)。從第一個資料 Burst 的 Owner Table 可見，上游先接受首筆 Address，經 Pair／Registered MATCH 再到下游首個 Acceptance，兩組 11／Single 首尾量測差額來自這條入口路徑。
- **Dirty Writeback。** 五組皆為 439 指令、168 筆相同且同序的 AHB Transaction。Read-only 13 × (48−11) = 481；Write-only 8 × (56−40) = 128，亦等於 64 筆 Response 各少 2 拍。合計 609，與 1,647−1,038 及 Stall Union 減少 609 拍完全吻合。這三個樣本的交互作用為零。 [效益 CSV](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/effects.csv) · [Dirty Breakdown](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/dirty-breakdown.json)

## 正確性、實驗實作與證據

| 項目 | 結果 |
|---|---|
| 3H-3 Dual Build／Lint 與本輪 Single Build／Lint | 五組 PASS，Verilator 5.036，Log 無 `%Warning` |
| 15 組 Simulation／Independent Replay | PASS，CPU、CSR 步進、Core Retirement、AHB Owner 均核對 |
| Hello 正確性 | 全組 UART 輸出一致，37 筆合法 UART Write；差異只見三個 Poll PC |
| Read-heavy 正確性 | 32 條資料 Line 的八拍地址及全部回傳內容正確，Checksum 528，無 Write 或 MMIO Poll |
| Dirty Writeback 正確性 | 每組 8 Burst／64 次實體 RAM Write、20,480 Bytes Expected／Actual 完全一致，2 Eviction＋6 CBO |
| Dual 授權與回覆 | 無 False Mismatch、未授權接受、重複接受、未授權寫入或遺失 Response，所有 Owner 已排空 |
| 歷史 Regression | 重用 3H-3 合格 Build 與既有回歸紀錄。本輪覆蓋新增 Workload、Single RAM Monitor、Replay 和圖表 |
| Python Ruff | `tests/ahb_lockstep` 全目錄通過 |
| 實體 Timing / Fault / Recovery | STA Pending；Real-Core Fault Injection、Recovery／Rollback 尚未執行 |

實作改動集中於量測。 `run_3g3.py` 增加 `--single-only` 以同一 Runner 執行有 Dirty Trace 的 Single。 `dirty_writeback_monitor.svh` 增加 Single 的被動實體 RAM 觀測分支。 `run_3h4.py` 建立並凍結 Read-heavy ELF，驗證 Dual Build 的 Hash，收集五組 Read-heavy。 `replay_3h4.py` 在既有 3G-3／3H-3 Replay 上增加跨架構輸入、退休序列、RAM 資料、完整 AHB Payload 及 Polling 差異驗證。比對時依 Data Owner 選取 Read 的 `HRDATA` 或 Write 的 `HWDATA/HWSTRB`。 `plot_3h4.py` 由獨立 Replay 產生表格和 SVG。實驗中 Ruff 發現複合布林式可簡化；改以是否為 Dual Downstream Port 明確決定 IDLE→NONSEQ Credit 例外。 [Runner](../tests/ahb_lockstep/run_3h4.py) · [Replay](../tests/ahb_lockstep/replay_3h4.py) · [Plot](../tests/ahb_lockstep/plot_3h4.py) · [被動 Monitor](../testbench/common/dirty_writeback_monitor.svh)

- [Raw Evidence，15 組原始 FST／CSV 與 Build／Simulation 命令和 Log](../artifacts/ahb-lockstep-step3h/3h4-run-001/raw-evidence/)
- [Independent Replay，15 組交易帳本、Latency、Stall、RAM Byte CSV](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/)
- [Total Cycles](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/01-total-cycles.svg) · [Normalized Cycles](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/02-normalized-cycles.svg) · [Overhead](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/03-cycle-overhead.svg) · [CPI](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/04-cpi.svg) · [Stall Union](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/05-pipeline-stall.svg) · [INCR8 Latency](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/06-incr8-latency.svg) · [Overlap／BUSY](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/07-overlap-busy.svg) · [獨立效益](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/08-optimization-benefits.svg) · [Dirty Breakdown](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/09-dirty-breakdown.svg)
- [Performance CSV](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/performance.csv) · [Run 根目錄／實際命令及 Return Code](../artifacts/ahb-lockstep-step3h/3h4-run-001/) · [3H-3 Regression](../artifacts/ahb-lockstep-step3h/3h3-run-001/regression-summary.json)

實驗的 10 ps 是固定 TB Clock。實體 Execution Time 需要將 Cycles 乘以各架構經 Timing Closure 支持的 Clock Period，實體 Fmax 要另依 Cell／Memory／PVT、Constraints 與 STA 驗證。Read bypass 需關注下游 HREADY→Core Credit→EBU Address/Control→Preview MATCH/F1→下游 HTRANS 的組合路徑，Write Fast Response 需關注 RAM Completion／成功 HRESP→Owner/Credit→A/B 回覆。實體 STA 仍為 Pending。 [3H-1b Timing 分析](ahb-dual-core-step3h-1b.md) · [3H-2b Timing 分析](ahb-dual-core-step3h-2b.md)

## Step 3H Meeting Summary

### 1. 從 11/26 Meeting 的問題開始

「老師在 11/26 要我先解釋並改善 F2b 的 Downstream Pipeline Overlap。我用同一個 Hello Workload 重現 Legacy 下游 Overlap 為 0。Core 端的 AHB 具備正常流水能力，Guard 卻把每拍依序跑過 Capture、Pair、MATCH、Address、Data 與 Response Barrier。我因此先將讀取及寫入的授權條件分開分析，並保留每種交易的 Owner 與 Credit。」 [3H-0 審查](ahb-dual-core-step3h-0.md) · [F2b 原始紀錄](ahb-dual-core-step3f-f2.md)

```mermaid
flowchart LR
    A[Core A EBU] --> IA[Ingress A<br/>單 Pending Owner]
    B[Core B EBU] --> IB[Ingress B<br/>單 Pending Owner]
    IA --> P[Pair / Alignment]
    IB --> P
    P --> M[Registered Comparator]
    M --> V[F1 Burst Context<br/>授權與 Beat 驗證]
    V --> F[Output FSM<br/>ADDRESS → DATA]
    F --> U[Shared Uncore]
    U --> R[Response Barrier<br/>Capture → RELEASE]
    R --> IA
    R --> IB
```

### 2. 先恢復合法 RAM Read INCR8

「我把目前正在完成的 Data Owner 和候選 Address 分開。下游成功完成舊 RAM Read 時，舊 Owner 必須同時符合 A/B Response Ready 和 Sequence/Credit；這才讓兩側回覆。下一筆 Address 先以 Look-ahead 比對兩側 Address、Control 和 Sequence，再由 F1 驗證是同一個合法 Burst 的下一個 SEQ。只有同一 Edge 的真實 Handshake 才正式接受新 Owner。第一拍仍經完整 Registered MATCH，八拍間恢復七次下游 Overlap。」

```mermaid
flowchart LR
    D[已接受的 Data Owner] --> G[成功 Completion<br/>M_HREADY 且無 ERROR]
    O[A/B 舊 Owner、Sequence 與 Credit] --> R[read_fast_release]
    G --> R
    R --> Q[舊 HRDATA 與 Response 回到 A/B]
    R --> E[Core-facing Credit 啟動 Address Phase]
    E --> L[A/B 下一筆 Look-ahead]
    L --> M[preview_match]
    M --> V[F1 continuation_legal<br/>前拍未 Stall]
    V --> S[fast_accept<br/>新 Address Owner]
    S --> U[Shared Uncore]
```

我另外用 Boundary、Wait、Skew、ERROR／Reset 和 Mismatch 案確認安全 fallback。沒有合格 SEQ 時，新 Address 走 Saved Path。最後一拍之後的下一 Burst 仍會序列化。 [3H-1 實作](ahb-dual-core-step3h-1.md) · [3H-1b Boundary 與 Timing](ahb-dual-core-step3h-1b.md) · [0→7 Overlap，原始 Simulation 波形](../artifacts/ahb-lockstep-step3h/3h1-run-001/directed-final-1/zero.svg)

Read-heavy 資料區第一個 Read INCR8 的實測 Edge。A/B 同步，數值為共同 ROI Cycle Index。Mode 11 在 24–30 每個 Edge 都同時完成舊 Data 並接受新 Address。

| Beat | 地址 | 00 A/B Address | 00 下游 Accept→Complete | 00 A/B Response | 11 A/B Address | 11 下游 Accept→Complete | 11 A/B Response |
|---:|---|---:|---|---:|---:|---|---:|
| 0 | 0x80002000 | 57 | 60→61 | 63 | 20 | 23→24 | 24 |
| 1 | 0x80002008 | 63 | 66→67 | 69 | 24 | 24→25 | 25 |
| 2 | 0x80002010 | 69 | 72→73 | 75 | 25 | 25→26 | 26 |
| 3 | 0x80002018 | 75 | 78→79 | 81 | 26 | 26→27 | 27 |
| 4 | 0x80002020 | 81 | 84→85 | 87 | 27 | 27→28 | 28 |
| 5 | 0x80002028 | 87 | 90→91 | 93 | 28 | 28→29 | 29 |
| 6 | 0x80002030 | 93 | 96→97 | 99 | 29 | 29→30 | 30 |
| 7 | 0x80002038 | 99 | 102→103 | 105 | 30 | 30→31 | 31 |

[首個 Read Burst CSV](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/first-read-burst.csv) · [Read-heavy 11 FST](../artifacts/ahb-lockstep-step3h/3h4-run-001/raw-evidence/Read-heavy-11/performance.fst) · [Read Fast Path 條件](../src/ebu/ahb_lockstep_guard.sv#L69) · [Output 確認與派送](../src/ebu/ahb_lockstep_output.sv#L107)

### 3. 只加快舊 Write Response

「我沿著 AHB Data Phase 逐拍追蹤 Write。下一筆 Address 可以先被看到，它的 Payload 必須等正式接受後才有效。舊 Write 採 Non-Posted Response，所以最早在舊下游真正完成的 Edge，兩個 Core 才能同拍接受新 Address。下一筆的 `HWDATA/HWSTRB` 還要等後續 Data Phase。增加 FIFO 只會儲存已可取得的資料，無法讓合法 Payload 更早出現。」

```mermaid
flowchart LR
    X[已授權 Write Owner<br/>完整 Payload MATCH] --> Y[下游接受 Address]
    Y --> Z[RAM Write Data 真正成功完成]
    Z --> R[write_fast_release<br/>RAM eligibility + A/B Owner/Credit]
    R --> Q[A/B 回覆舊 Write<br/>可同拍接受新上游 Address]
    Q --> W[後續 Data Phase<br/>新 HWDATA/HWSTRB]
    W --> M[Pair → Registered Comparator → F1]
    M --> Y
```

「我只縮短真正完成到 Core 收到回覆的兩拍。只有已授權且被接受的 RAM Write，在 `down_complete`、成功 HRESP、有效 A/B Owner/Credit 與 Fault Policy 都允許時，才走 `write_fast_release`。`down_accept` 與新 Address 派送仍依原規則。MMIO、Error 和不合格 Credit 走既有 Response Path。」 [3H-2a 因果分析](ahb-dual-core-step3h-2a.md) · [3H-2b 實作](ahb-dual-core-step3h-2b.md) · [真 CPU Legacy Write Waveform](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-00/waveforms/victim-write-response.svg) · [真 CPU Optimized Write Waveform](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/victim-write-response.svg)

| Mode／Owner | A/B 接受地址 | Pair | MATCH／授權 | 下游接受 | 實體 RAM Write／下游完成 | A/B 回覆 |
|---|---:|---:|---:|---:|---:|---:|
| 00／48 | 555 | 557 | 558 | 559 | 560 | 562 |
| 00／49 | 562 | 564 | 565 | 566 | 567 | 569 |
| 11／48 | 333 | 335 | 336 | 337 | 338 | 338 |
| 11／49 | 338 | 340 | 341 | 342 | 343 | 343 |

### 4. 真 CPU 與正式比較

「我讓 CPU 寫髒兩組 Set，再觸發兩個 Dirty Victim Eviction，並用六個 `cbo.clean` 完成其餘 Writeback。從 `SetDirty`、`VictimWay/LineDirty`、`SelWriteback/CacheBusRW` 經 LSU／EBU 到 Guard 比對與 RAM `memwriteD`，我追蹤了每個 Owner 與八個 Beat。Single 與四組 Dual 都確認 64 次實體 RAM 寫入與 20 KiB 檢查範圍完全一致。」 [Store／SetDirty 波形](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/store-dirty.svg) · [完整八 Beat 波形](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/full-writeback.svg) · [Dirty 11 實體 RAM Replay](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/Dirty-11/physical-replay/)

```mermaid
flowchart LR
    C[Core A/B Store 與 Load] --> K[D-cache<br/>Dirty / Victim / CBO]
    K --> B[LSU 與 EBU<br/>各自輸出 INCR8]
    B --> G[AHB Guard<br/>配對完整 Payload 並授權]
    G --> U[Shared Uncore<br/>一份合法 INCR8]
    U --> R[Shared RAM<br/>memwriteD、Address、Byte Enable]
    U --> E[同一成功結果回到 A/B]
```

「我以同一 ROI 比較三項 Workload。Fully Optimized 的 Cycle Overhead 是 Hello +0.98%、Read-heavy +17.98%、Dirty Writeback +39.33%。Read-heavy 的 35 個 Burst 省 1,295 拍。Dirty 的 Read 省 481 拍、Write 省 128 拍，合計正好省 609 拍。Hello 會改變 UART 輪詢次數，所以我同時報告 Retirement、輪詢與 Wait，並用固定 Workload 檢驗 Guard 改進。」 [Normalized Cycles 圖](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/02-normalized-cycles.svg) · [Dirty Cycle Breakdown](../artifacts/ahb-lockstep-step3h/3h4-run-001/performance-final/09-dirty-breakdown.svg)

「我會在後續 Step 3I 先以已驗證的確定性 Workload 建立 No-Fault 對照，再規劃可控、單側、Owner 對應的手動 Fault Injection。每案保存注入 Edge、Core、Owner、Detected／Sticky Fault、所有已授權 Prefix 的實際 Side Effect、未授權寫入數與 Response 排空。已完成的合法 Prefix Write 依既有契約保留。完整 F2b 仍為 NOT_MET，Write-to-Write 與跨 Burst Overlap 在本 Dual Guard 為零。Physical STA、Real-Core Fault Injection、Recovery 與 Rollback 仍待後續階段。」

## 2026-12-09 使用者在 WSL 手動重現 Hello Wally

本節資料來自研究者本人執行的三組 Build、Simulation 與 Independent Replay，與本章原本的 3H-4 自動 Run 分開保存。三組 PASS。以下使用共同 ROI `reset_release_to_retired_tohost_and_drained_v1`；退休數與 CPI 以每 Core 計。 [Single 對 Legacy 00](../artifacts/manual-tests/compare-single-00/summary.json) · [Single 對 Optimized 11](../artifacts/manual-tests/compare-single-11/summary.json) · [Legacy 00 Owner Replay](../artifacts/manual-tests/hello-dual-00-001/analysis-001/summary.json) · [Optimized 11 Owner Replay](../artifacts/manual-tests/hello-dual-11-001/analysis-001/summary.json)

| 架構 | Cycles | Retired／Core | CPI／Core | Pipeline Stall Union／Core |
|---|---:|---:|---:|---:|
| Single-Core | 11,588 | 5,761 | 2.011456 | 5,500 |
| Legacy Dual 00 | 12,768 | 4,117 | 3.101287 | 8,310 |
| Optimized Dual 11 | 11,702 | 4,186 | 2.795509 | 7,185 |

### 第一筆 Read INCR8 實測

三組首筆 Address 皆為 `0x80000000`。以 CPU CSV 的實際時間對照 FST 的 HCLK Rising Edge，核對 Edge 前的 AHB Address、Control、Data、Ready 和 Response。Single 依 Shared AHB 的握手與 pending Data Owner 重建 Acceptance／Completion；Dual 另核對 `down_accept/down_complete`。200 ps 起的共同視窗與相同 Zoom 保留原始時間差，沒有把三組 Burst 平移到同一個 Edge。主 Marker 與 Named Marker A 在 First Accept，Named Marker B 在 Last Complete。

| 架構／取樣介面 | First Accept（Cycle／ps） | Last Complete（Cycle／ps） | Latency | Burst 內 Overlap | 全 ROI Overlap |
|---|---:|---:|---:|---:|---:|
| Single／Shared AHB | 0／230 | 8／310 | 8 Cycles | 7 | 252 |
| Legacy 00／Downstream | 3／260 | 46／690 | 43 Cycles | 0 | 0 |
| Optimized 11／Downstream | 3／260 | 11／340 | 8 Cycles | 7 | 252 |

每格為 Address Acceptance → Data Completion（ps）。

| Beat／Address | Single | Legacy 00 | Optimized 11 |
|---|---:|---:|---:|
| 0／`0x80000000` | 230 → 240 | 260 → 270 | 260 → 270 |
| 1／`0x80000008` | 240 → 250 | 320 → 330 | 270 → 280 |
| 2／`0x80000010` | 250 → 260 | 380 → 390 | 280 → 290 |
| 3／`0x80000018` | 260 → 270 | 440 → 450 | 290 → 300 |
| 4／`0x80000020` | 270 → 280 | 500 → 510 | 300 → 310 |
| 5／`0x80000028` | 280 → 290 | 560 → 570 | 310 → 320 |
| 6／`0x80000030` | 290 → 300 | 620 → 630 | 320 → 330 |
| 7／`0x80000038` | 300 → 310 | 680 → 690 | 330 → 340 |

### Save Files 與 Signal Paths

| 群組 | FST Path |
|---|---|
| Clock／Reset | `testbench.dut.HCLK`、`testbench.dut.HRESETn` |
| Single Shared AHB | `testbench.dut.{HADDR,HWRITE,HTRANS,HBURST,HSIZE,HPROT,HRDATA,HWDATA,HWSTRB,HREADY,HRESP}` |
| Dual A/B | `testbench.dut.{A,B}_{HADDR,HWRITE,HTRANS,HBURST,HSIZE,HPROT,HRDATA,HWDATA,HWSTRB,HREADY,HRESP}` |
| Ingress／Pair／Comparator | `testbench.dut.lockstep_guard.{A_pending_valid,B_pending_valid,A_req_valid,B_req_valid,pair_valid,pair_ready,match_valid,match_ready,owner_seq,authorized_dispatch,fault_valid,compare_fault_reason}` |
| Read Pipeline／Response Credit | `testbench.dut.lockstep_guard.{preview_match,fast_accept,fast_release,response_pending,fast_response_ready,A_rsp_ready,B_rsp_ready,A_rsp_valid,B_rsp_valid,A_rsp_capture,B_rsp_capture,A_complete,B_complete}`，另有 `testbench.dut.lockstep_guard.output_backend.read_fast_release` |
| Dual Downstream | `testbench.dut.lockstep_guard.{M_HADDR,M_HWRITE,M_HTRANS,M_HBURST,M_HSIZE,M_HPROT,M_HRDATA,M_HWDATA,M_HWSTRB,M_HREADY,M_HRESP,down_accept,down_complete}` |

`A/B_req_valid` 為 Ingress Offer 的觀察點。Legacy 的 Read Fast Path Signal 在該模式的 FST 仍可觀察；功能關閉時以常數呈現。所有 View 以 HCLK 為首個 Signal，A/B 成對排列，Address／Data 使用 Hex，HTRANS／HBURST 使用 Binary。 [全 Path、Beat 與 FST SHA-256](../artifacts/manual-tests/read-incr8-manual-verification-001.json)

- Single [Full](../artifacts/manual-tests/hello-single-001/single/read-incr8-full.gtkw) · [Meeting](../artifacts/manual-tests/hello-single-001/single/read-incr8-meeting.gtkw)
- Legacy 00 [Full](../artifacts/manual-tests/hello-dual-00-001/dual/read-incr8-full.gtkw) · [Meeting](../artifacts/manual-tests/hello-dual-00-001/dual/read-incr8-meeting.gtkw)
- Optimized 11 [Full](../artifacts/manual-tests/hello-dual-11-001/dual/read-incr8-full.gtkw) · [Meeting](../artifacts/manual-tests/hello-dual-11-001/dual/read-incr8-meeting.gtkw)

完整 F2b 維持 **NOT_MET**，`full_F2_acceptance_complete=false`，實體 **STA Pending**。

以 GTKWave 3.3.116 實際載入六份 Save File，逐一核對顯示清單與排序。六份視窗皆顯示 **200–775 ps**，涵蓋 Legacy 最後一筆 Completion。 [GTKWave 載入驗證 Log](../artifacts/manual-tests/read-incr8-gtkwave-validation-001.log)

# Step 3H-1b — Read Pipeline Boundary / Timing Validation

2026-12-07。基準為 `ahb-lockstep-step3`／`5ba71a8b7` 加上已驗證的 3H-1 Working Tree。變更限於原 Testbench、獨立 Replay、Waveform 與 3G-3 量測工具。功能 RTL 未改動，`ENABLE_READ_PIPELINE` 仍預設關閉。完整 F2b 維持 **NOT_MET**，`full_F2_acceptance_complete=false`。 [3H-0](ahb-dual-core-step3h-0.md) · [3H-1](ahb-dual-core-step3h-1.md) · [3G-3 ROI](ahb-dual-core-step3g-3.md)

## Fast Path 與 Owner

- Wrapper 傳入 `ENABLE_READ_PIPELINE`，Dual TB 可用 `CVW_READ_PIPELINE` 開啟。它控制 `preview_match`、`ram_read` 及 `fast_release`。 `ram_read` 在 Saved Command 授權時計算，要求非 Write、INCR8、首址與計算出的最後 Byte 均在 RAM Window，且算術無溢位。rv64gc RAM 為 `0x80000000..0x87ffffff`；UART Base 為 `0x10000000`。 [Wrapper](../src/wally/wallylockstepsoc.sv#L130) · [TB 開關](../testbench/testbench.sv#L699) · [rv64gc](../config/rv64gc/config.vh#L167) · [RAM qualification](../src/ebu/ahb_lockstep_output.sv#L169)
- `preview_match` 比對 A/B 實際 Address/Control 與 `next_seq`，`continuation_legal` 使用 F1 的對齊、Expected Address、Burst、Size、Prot 等原檢查。僅當 `fast_release && !wait_seen && preview_match && continuation_legal` 時授權續送。A/B 在真實 HREADY Edge 接受 Address，`fast_claim` 才推進 Ingress/Pairs。 `owner_seq` 是同拍舊 Data Owner，`preview_seq` 是新 Address Owner，`down_accept` 發生後才交接。 [Guard](../src/ebu/ahb_lockstep_guard.sv#L65) · [Ingress](../src/ebu/ahb_lockstep_ingress.sv#L73) · [Pair](../src/ebu/ahb_lockstep_pair.sv#L48) · [Validator](../src/ebu/ahb_lockstep_burst_context.sv#L40) · [Output](../src/ebu/ahb_lockstep_output.sv#L105)
- 舊回覆的 Credit 由舊 Owner 決定。兩側須在 `WAIT_RESPONSE`、`req_seq==owner_seq`，且下游是合法 RAM Read DATA、M_HREADY=1、M_HRESP=0、未有 ERROR，才直接回傳舊 M_HRDATA。新候選 Mismatch 仍由實際接受的 Saved Payload 經既有 Registered Comparator 登記 Sticky Fault。Write、SINGLE、MMIO、等待後的下筆 Address 走 Saved 路徑。 [Response Credit](../src/ebu/ahb_lockstep_guard.sv#L69) · [Ingress HREADY](../src/ebu/ahb_lockstep_ingress.sv#L49) · [Comparator](../src/ebu/ahb_lockstep_compare.sv#L118)
- DATA 的 M_HREADY Stall 會設定 `wait_seen`，把已顯示的 BUSY／IDLE 保持到 Stall 結束的 Edge。Saved Address 本身遇 Wait 仍保持有效欄位。ERROR 第一拍禁止 Fast Release，第二拍終結下游舊 Data，再走原雙側 Barrier／ERROR States；共同 Reset 清 Owner、Pending 與 Context。已完成的合法 Write 保留 Side Effect。 [Output Stall/ERROR](../src/ebu/ahb_lockstep_output.sv#L115) · [Response FSM](../src/ebu/ahb_lockstep_output.sv#L177) · [Ingress ERROR](../src/ebu/ahb_lockstep_ingress.sv#L95)

## Boundary 與 Wait 實測

沿用 3H-1 的 A/B 完整 Guard TB、Slave 模型、AHB Assertions 與獨立 Owner Replay。以 `BOUNDARY_TESTS` 加開 11 個案例。舊 24／25 案均重跑，最終 Legacy **35** 案／Optimized **36** 案。 MMIO 用實際 UART LSR 位址測 Guard 到受控 Slave 的切換；真 Uncore 的 APB 與 UART 行為由後述 Hello 驗證。 [Legacy Replay](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-0/replay-audited/summary.json) · [Optimized Replay](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/replay-audited/summary.json)

| 案例 | Optimized 實測 |
|---|---|
| INCR8→INCR8 | 16 個 Owner，兩個 Burst 各七次內部 Overlap，跨 Boundary Overlap 0 |
| INCR8→SINGLE Read、SINGLE Read→INCR8 | 各九個 Owner，內部 Overlap 各七次；SINGLE→INCR8 的下游舊 Complete 到新 Accept 相隔 5 Cycles |
| INCR8→SINGLE Write、Write→INCR8 | SINGLE Write 正確生效一次，Boundary 相隔 4 Cycles；既有 Read→Write INCR8→Read 回讀與 Partial Strobe 保持通過 |
| INCR8→MMIO Read | `0x10000005` 走 Legacy，兩拍受控 MMIO Wait，從舊 Data Complete 到 MMIO Address Accept 為 3 Cycles |
| 1 KiB 合法／非法 | `0x800003c0` 起始 Burst 覆蓋至 `0x800003ff`，接至 `0x80000400`。最後 Data 等待 4 Cycles，兩個 Burst 共 14 次內部 Overlap，跨界仍有 3 Cycle 間隔。`0x800003c8` 起始的越界 Burst 授權及下游接受均為零 |
| 最後合法 Data Completion 與下一筆 Mismatch 同拍 | 舊 B7 與 A/B 回覆完成；A/B 各自接受下一個 NONSEQ，Cycle 646，B 側 HPROT=2、A 側=3；Cycle 648 首次觀察到 Sticky Fault（Reason 0x010）。新 Owner 的下游授權、接受、Write Side Effect 均為 0 |
| 連續 Wait、BUSY、Skew | 每 Beat Wait 為 `[1,2,3,4,1,2,3,4]`，加入 BUSY 與初始 A/B Skew，八筆完成。Seed `0x73b1a840` 產生 `[5,0,1,4,1,1,5,1,0,1,2,3,3,4,3,4]`，加入中途單側 BUSY，十六筆完成 |
| Wait 期間有下一筆 Mismatch | B3 等待 4 Cycles，B4 的兩側不同 Address 在整段 Wait 可見；完成 B3 後才保存 B4 並偵測，合法 Prefix 四筆均完成，B4 未授權 |
| HRESP 第一、中間、最後 Beat | HRESP 第一拍 HREADY=0、第二拍=1，兩側 ERROR 對應同一 Owner；三個案例分別完成 1、4、8 筆下游 Data，後續新 Owner 不授權 |
| Address/Data overlap 時共同 Reset | 保留原 3H-1 定向測試。同拍舊 Data 與新 Address 已發生後重設，舊已完成回覆與新取消 Owner 分開計帳；後續 Epoch 正常完成 |

FST 對應的 Edge CSV 逐 Owner 保存新舊 Context、Address/Response、Fault Reason、注入的 A/B 不同欄位、偵測 Cycle 和實際 Write Effect。兩模式未授權接受、重複接受與未授權 Write Effect 皆為 0。3H-1 的同步 Zero-wait 門檻維持下游 Cycle **8**、A/B 各 **11**、七次內部 Overlap。 [原始 FST](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/read-pipeline.fst) · [1 KiB Boundary 波形](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/waveforms/boundary_1k_legal.svg) · [Boundary Mismatch](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/waveforms/boundary_next_mismatch.svg) · [Wait 與 BUSY](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/waveforms/consecutive_wait_busy.svg) · [Owner Ledger](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/replay-audited/owner-ledger.json)

### 跨 Burst 決策

保留序列化 Boundary Fallback。第八筆 Address 接受後，F1 的 `accepted_count<8` 已為假。最後一筆 DATA 的 Edge，A/B 可同時完成舊 Response 並接受新的上游 NONSEQ，而下游僅完成舊 Data。舊 Context 關閉後，Saved Path 對新 NONSEQ 執行全套起始檢查。跨 Burst 下游 Overlap 實測為 **0／NOT_MET**。 [Validator eligibility](../src/ebu/ahb_lockstep_burst_context.sv#L67) · [Context 更新](../src/ebu/ahb_lockstep_burst_context.sv#L85)

安全擴充至少要能對新 NONSEQ 做完整 Range／Size／1 KiB qualification、以新 metadata 驅動獨立 Address mux，並在同拍原子結算舊 Completed Count、初始化新 Context。現行 Output 的快速握手固定輸出 SEQ，地址與屬性仍取自舊 Context。直接放寬 Accepted Count 會把新 NONSEQ 交給舊 Context。原 EBU 的新 NONSEQ 可依 HREADY 組合產生；加入新 Boundary Decode 與位址算術會擴展同拍路徑。可行候選是 Guard 內獨立保存下一個開始 Context，做完 MATCH/Policy 後再設計 Context 切換，現階段保留這個取捨供 STA 與後續驗證。已取得的證據未要求改 EBU 或 Write Response 契約。

## Timing Dependency 與 STA

```mermaid
flowchart LR
    D["RAM readyreg / delayed HSEL / 舊 Data Owner"] --> R["M_HREADY / M_HRESP / fast_release"]
    R --> A["Ingress A/B HREADY"]
    A --> C["controllerinput / arbitration / buscachefsm"]
    C --> P["A/B HTRANS / Address-Control / preview_match"]
    P --> F["F1 continuation_legal / wait_seen"]
    F --> M["fast_accept / M_HTRANS / M_HADDR"]
    M --> S["Uncore decode / initTrans / nextHREADYRam"]
    S --> Q["Address / Ready / delayed Select flops"]
    H["RAM address register / M_HRDATA"] --> B["Guard bypass data mux / Core"]
```

- RAM HREADY 由 `readyreg` 登記；Uncore 以 `HSELRamD`、`HSELBRIDGED` 等 delayed Select 選 HREADY。當前 `M_HTRANS/M_HADDR` 影響 `initTrans` 與 `nextHREADYRam`，經寄存器才回來。當前 `HSELBRIDGE` 的 HRESP 項在本配置由 Bridge `HRESP=0` 化簡；RAM HRESP=0，其他項使用已登記的 Select。RAM 資料由註冊地址選擇，經 Guard Response bypass mux 回 Core。 [RAM AHB](../src/uncore/ram_ahb.sv#L56) · [RAM 資料](../src/generic/mem/ram1p1rwbe.sv#L111) · [Uncore mux](../src/uncore/uncore.sv#L190) · [Bridge](../src/uncore/ahbapbbridge.sv#L101)
- `controllerinput` 依 HREADY 與 Disable 產生 IFU／LSU Ready；`buscachefsm` 可由 HREADY 與 FinalBeatCount 組合產生 NONSEQ，EBU Arbiter 也讀 HREADY。A/B Address/Control 回到 Guard 後，`preview_match/continuation_legal/fast_accept` 不反饋至當拍 `fast_release`。真 SoC 兩版 Verilator Lint 都通過。 [controllerinput](../src/ebu/controllerinput.sv#L83) · [buscachefsm](../src/ebu/buscachefsm.sv#L139) · [EBU](../src/ebu/ebu.sv#L100) · [Arbiter](../src/ebu/ebufsmarb.sv#L67)
- 查無 Yosys、OpenSTA、Design Compiler、PrimeTime、Vivado、Quartus 或 OpenROAD。Repo 有 SynthDC 的 FREQ／technology、`create_clock`／`report_timing` 與既有 FPGA XDC，但沒有已確認可用的雙 Core Guard Cell Library/PVT、Memory Models、IO Constraints 與指定 Clock Period。未安裝工具、未使用授權服務，也未做 Generic Synthesis。**STA Pending**，Delay、WNS、TNS、Fmax 無量測。 [環境實查](../artifacts/ahb-lockstep-step3h/3h1b-run-001/timing-environment.log) · [DC 流程](../synthDC/scripts/synth.tcl#L121) · [FPGA 流程](../fpga/generator/wally.tcl#L95)

可重現 STA 方案：以兩個同介面 wrapper 綁定同一 rv64gc P 與 `wallylockstepsoc.ENABLE_READ_PIPELINE=0/1`。用本輪 Hello source manifest 取 RTL、排除 TB，維持同一 RAM/APB Model、Memory Mapping、PVT/Liberty、Clock Period、IO Delay/Load/Uncertainty、Reset 與 Generated Clocks。DC 可沿用 Repo clock/報告段落；FPGA 需給同一 target part、Memory Primitive、XDC 與 implementation directives。保存兩版 Setup/Hold WNS/TNS、無約束 path、實際 worst path，再單獨以 readyreg／HSEL flops 經 EBU 與 Guard 到 RAM Address／Select flops 篩查，另量測 HRDATA→兩側 Core Data 回覆路徑。板級 XDC 僅在所選 FPGA 組態適用。

## 初步 Hello Wally 量測方法

`run_3g3.py` 新增 `--dual-only`／`--read-pipeline`，兩版皆新建真雙 Core build。 `cpu_performance.svh` 僅增加被動取樣 `fast_accept`、`preview_match`、`address_owner`，保留原 `owner` 作為 Data Owner。 `summarize_3g3.py` 在同拍分開驗證兩個 Owner，Registered MATCH 與 Preview MATCH 分別統計。兩側 Retirement stream、CSR counter、AHB 排空、資料/Write Payload 與 UART 輸出仍須通過。Legacy 的 4,117 指令檢查保留；Optimized 的變化用 UART Polling 與退休 PC 逐筆驗證。原 Single 比較錨點用 3H-0 的凍結樣本，先核對同一份 ELF/Memfile/Objdump 的 SHA256；本輪 Dual 數據皆重新模擬。共同 ROI `reset_release_to_retired_tohost_and_drained_v1`、rv64gc、10ps 模擬週期、Reset 與 tohost 成功／排空條件一致。

Optimized 的 Core-facing **11** 與 Downstream **8** 的差距是第一筆的 Saved Startup。以完整 Guard 實測 `zero` 案例為例：

| Cycle | 事件 |
|---|---|
| 13 | A/B HREADY 接 B0 NONSEQ，兩側 Capture |
| 14 | Pair 給 Registered Comparator |
| 15 | Registered MATCH 與 F1 Authorization，同拍寫入 Output 的已授權 Address |
| 16 | M_HREADY 接受 B0 NONSEQ，Downstream ROI 開始 |
| 17～23 | 舊 Data Complete、新 SEQ Accept、舊 A/B Response 同拍 |
| 24 | M 與 A/B 同拍完成 B7，兩種 Burst ROI 使用相同結束 Edge |

A/B 接首筆至下游接首筆的三段各一拍。比較與 F1 授權在 Cycle 15 共用一個 Edge，最後一筆的快速 Response 沒有額外尾端 Cycle。 [實測 Zero-wait Edges](../artifacts/ahb-lockstep-step3h/3h1b-run-001/directed-1/replay-audited/zero-edges.csv)

| 共同 3G-3 ROI 指標 | Legacy Dual | Optimized Dual |
|---|---:|---:|
| Total Cycles | 12,768 | 11,702 |
| Retired Instructions／Core | 4,117 | 4,186 |
| CPI／Core | 3.101287 | 2.795509 |
| Pipeline Stall Union／Core | 8,310 | 7,185 |
| UART LSR Poll Count | 668 | 691 |
| RAM Read INCR8 Burst 數 | 36 | 36 |
| INCR8 Downstream Latency | 43 Cycles | 8 Cycles |
| INCR8 Core-facing Latency，A／B 各側 | 48 Cycles | 11 Cycles |
| Downstream Overlap | 0 | 252 |
| Downstream BUSY Cycles | 1,260 | 0 |

Optimized 減少 1,066 Cycles（8.349%）。UART 輪詢增加 23 次；退休增加的 69 筆恰分布於三個 UART Poll Loop PC，各 23 筆。CPI 與 Pipeline Stall 為各模式的實際動態指標，保留工作量差異。此為初步 Hello Evidence，3H-4 正式效能比較仍 Pending。 [比較 JSON](../artifacts/ahb-lockstep-step3h/3h1b-run-001/performance-comparison.json) · [Legacy ROI Replay](../artifacts/ahb-lockstep-step3h/3h1b-run-001/legacy/analysis-001/dual-performance.json) · [Optimized ROI Replay](../artifacts/ahb-lockstep-step3h/3h1b-run-001/optimized/analysis-001/dual-performance.json) · [Legacy FST](../artifacts/ahb-lockstep-step3h/3h1b-run-001/legacy/dual/performance.fst) · [Optimized FST](../artifacts/ahb-lockstep-step3h/3h1b-run-001/optimized/dual/performance.fst)

## Regression、交付與下一階段

| 項目 | 結果 |
|---|---|
| Legacy 35／Optimized 36 Directed | PASS，包含所有原 3H-1 案例及擴充 Boundary／Wait／Fault。Sim Assertions、擴充的 A/B stall pin Replay 與 6 組 FST/VCD 邊緣交叉核對均通過 |
| F1／F2 | PASS，F1 103 Cases；F2 RV64、RV32、explicit32 各 37 筆，獨立 Replay 通過 |
| F3a／F3b／F3c | PASS，F3a 1,008 Mismatch／21 Reset，F3b 432 ERROR／18 Reset，F3c 248/248 符合預期 |
| Step 3B～3E、Controller／EBU | PASS，含原 Legacy Mode 的巢狀 Regression |
| Verilator 5.036 / 同設定 Dual Hello | Lint、Build、Simulation 與 ROI Replay PASS；舊 3G-3 樣本使用新版 Replayer，Summary 逐 Byte 相同 |
| 跨 Burst Overlap | NOT_MET，保留 Boundary fallback |
| Write Pipeline、STA、正式 3H-4 | Pending |

具備進入 3H-2a **Write Pipeline Feasibility 審查**的基準。分析應沿用非 Posted Write 與完整 A/B Address、Control、HWDATA/HWSTRB 授權，分別檢查舊 Write Response 與下一筆 Write Payload 何時可用。跨 Burst 與 STA 的 Pending 各自保留。本輪停止於 3H-1b。

所有證據置於 `artifacts/ahb-lockstep-step3h/3h1b-run-001/`。各 `*.command`、`*.rc`、`*.log` 保存實際執行入口與結果，Runner 子步驟也保留原 Lint／Build／Simulation Log 與 Source Manifest。以下兩個 Dual 命令以 NEW 為新的 Run ID：

```bash
env CCACHE_DISABLE=1 python3 tests/ahb_lockstep/run_3g3.py NEW/legacy --dual-only
env CCACHE_DISABLE=1 python3 tests/ahb_lockstep/run_3g3.py NEW/optimized --dual-only --read-pipeline
python3 tests/ahb_lockstep/summarize_3g3.py NEW/optimized --output NEW/optimized/analysis-001 --single-reference artifacts/ahb-lockstep-step3h/3h0-baseline-run-002
```

Legacy 的 Replay 命令相同，將輸入與輸出中的 `optimized` 換成 `legacy`。 [最終 Regression Summary](../artifacts/ahb-lockstep-step3h/3h1b-run-001/regression-summary.json) · [3H-1b Diff](../artifacts/ahb-lockstep-step3h/3h1b-run-001/step3h1b.patch) · [完整 tracked Diff](../artifacts/ahb-lockstep-step3h/3h1b-run-001/tracked-final.patch) · [RTL SHA256](../artifacts/ahb-lockstep-step3h/3h1b-run-001/source-sha256.json) · [最終 Git 檢查](../artifacts/ahb-lockstep-step3h/3h1b-run-001/final-git.log)

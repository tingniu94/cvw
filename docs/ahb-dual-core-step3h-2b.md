# Step 3H-2b — RAM Write Response-only Fast Path

基準為 `ahb-lockstep-step3`／`5ba71a8b7` 加上 3H-2a 已驗證 Working Tree。新增獨立的 `ENABLE_WRITE_FAST_RESPONSE=0`。本輪只縮短已合法完成的 RAM Write Response。Write Address、Data/Strobe Capture、Registered Comparator、F1 Authorization、下游 Dispatch 及原始 CPU/Cache/EBU/Uncore 介面均沿用原架構。 [3H-2a 分析](ahb-dual-core-step3h-2a.md) · [前置快照](../artifacts/ahb-lockstep-step3h/3h2b-run-001/preflight/git.log)

## 修改前後與授權

```mermaid
flowchart LR
    A["A/B Saved Address + Write Data/Strobe"] --> B["Registered MATCH → F1 → ADDRESS"]
    B --> C["已接受的 DATA Owner / M Completion"]
    C --> D["Legacy / RESPONSE → 雙側 Capture → RELEASE"]
    D --> E["A/B Completion / 可接下一 Address"]
    C --> F["新路徑 / 合法 RAM Write success + old Owner Credit"]
    F --> E
```

- `ahb_lockstep_output.sv` 新增 `ram_write` 與 `cmd_last_write_byte`。僅 Output 保存完整已授權 Write 時，以 `cmd_addr` 至該 Beat 最後 Byte 檢查 RAM Window、地址位寬溢位。Wrapper 從 P 提供 RAM Base/Mask，且具 `P.UNCORE_RAM_SUPPORTED` 才轉送 Write 參數。rv64gc RAM Range 為 `0x80000000..0x87ffffff`，UART 與其他 Slave 走 Legacy。F1 的 Burst/對齊/1 KiB 檢查維持，沒有拆分 INCR8。 [Output 資格保存](../src/ebu/ahb_lockstep_output.sv#L182) · [Wrapper](../src/wally/wallylockstepsoc.sv#L130)
- `write_fast_release` 以真正的 `down_complete = data_phase && M_HREADY` 作為起點。DATA 必須由此前已接受的 ADDRESS 進入；該 Address 來源是 MATCH/F1 已授權的保存 slot。再要求舊 Owner 是合法 RAM Write、兩側等待相符的 Response Ordinal、`!M_HRESP && !error_seen`、無 Comparator／F1／Output Fault。Reset 會使 `data_phase` 無效。比較結果須明確為 1，才啟用快速回覆。 [Output 資格](../src/ebu/ahb_lockstep_output.sv#L104) · [舊 Owner Credit](../src/ebu/ahb_lockstep_guard.sv#L69)
- `read_fast_release` 維持原 Read 條件，並獨立控制 preview metadata 與 `fast_accept`。 `fast_release` 是 Read／Write 快速回覆的 OR；Write 沿用 Ingress 原先的 HRDATA mux 與 HREADY Credit。Write 快速回覆返回 EMPTY，因為沒有 `fast_accept`，也不會送出 `A_rsp_valid/B_rsp_valid` 或登記另一筆下游授權。兩側可以同拍接下筆上游 Address，下一 Data Phase 再用原 `CAPTURE_DATA` 取新 Write Payload。 [Output assertions](../src/ebu/ahb_lockstep_output.sv#L155) · [Output DATA FSM](../src/ebu/ahb_lockstep_output.sv#L196) · [Ingress](../src/ebu/ahb_lockstep_ingress.sv#L73)
- ERROR 第一拍／第二拍、MMIO、快速 Credit 不合格、其他不符合條件的 Owner 均使用原 RESPONSE／RELEASE；已完成的合法 Prefix effect 仍保留。測試以 TB force 暫時阻擋 Output 的 `fast_response_ready`，保留原雙側 `rsp_ready`，獨立驗證可安全 fallback。此 force 僅存在於定向 TB。
- 參數在 `ahb_lockstep_guard.sv`、`ahb_lockstep_output.sv`、`wallylockstepsoc.sv` 預設 0。 `read_pipeline_tb.sv` 擴充四組開關、frontier reset、Credit fallback、MMIO 混合順序與 Size/Prot；`verify_read_pipeline.py` 按 A/B/M Pins 與舊 Owner 驗證回覆。 `uncore_gate_tb.sv`、`run_3g1.py` 與 `verify_3g1.py` 擴充真 Uncore gate 的模式切換與同拍舊 Write 核對。 `wrapper_build_tb.sv` 用於兩開關同時啟用的 SoC Lint。

## Timing

Write 指令側維持 Registered MATCH 與 F1，新增主要路徑是 Uncore 的 Data-phase `M_HREADY/M_HRESP`、已保存 RAM eligibility 與舊 Owner/Credit → `write_fast_release` → A/B HREADY/Response。HREADY 可能影響原 EBU 新 Address/Control，Write release 不取用該新 Address 或 live MATCH。Read 的 preview path 仍只由 `read_fast_release` 進入，且不會在 Write DATA 時啟用。Uncore 的 RAM HREADY 由 `readyreg`、delay select 提供，APB Bridge HRESP 恆為 0；真 SoC Lint 與時序量測分開判定。實體 STA 仍需適用工具、Cell Library/PVT/Memory Model 與 Clock/IO Constraints。 [RAM](../src/uncore/ram_ahb.sv#L63) · [Uncore mux](../src/uncore/uncore.sv#L190) · [3H-1b Timing 方案](ahb-dual-core-step3h-1b.md)

## 實測效能與前兩筆 Write

原 Latency 定義維持第一筆 Address Acceptance 到最末對應 Completion 的 Edge 差。表內 Burst 欄位為下游／A、B 各側 Cycles。

| Read／Write 參數 | Read INCR8 Zero-wait／Overlap | Write SINGLE | Write INCR8 Zero-wait | Write INCR8 逐 Beat Wait |
|---|---|---|---|---|
| 0／0 | 43／48・0 | 1／7 | 50／56 | 62／70 |
| 1／0 | 8／11・7 | 1／7 | 50／56 | 62／70 |
| 0／1 | 43／48・0 | 1／5 | **36／40** | **48／54** |
| 1／1 | 8／11・7 | 1／5 | **36／40** | **48／54** |

Write-to-Write 與跨 Burst Overlap 都為 0。四組同步 Zero-wait 均有八筆 M Address Acceptance、八筆 M Data Completion、A/B 各八筆 Completion、八筆正確 RAM Effect。舊 Write Completion 至 A/B Completion 由 2 降為 0 Cycles。每 Burst 七個 Address 間隔各減 2，故下游 50→36；Core-facing 另省最後一筆的 2，故 56→40。BUSY 42→28，逐 Beat Wait 案的 BUSY 51→37。該案仍含首 Address Wait 2 及 Data Wait `[0,1,2,3,0,1,2,3]`。

同時開啟 Read／Write 時，`write_zero` 的第一筆起始 Cycle 843。資料與 Strobe 分別為 W0 `0xbeef1234/0x01`、W1 `0xbeef1235/0x02`。下表以原始 FST 的 pre-edge 值為準。

| Cycle | A/B 事件 | MATCH／下游事件 |
|---:|---|---|
| 843 | W0 NONSEQ Address 接受 | — |
| 844 | W0 HWDATA/HWSTRB 首拍有效並 Capture | — |
| 845 | W0 Saved OFFER | Pair W0 |
| 846 | A/B 等待舊 Owner | Registered MATCH／F1 Authorization W0 |
| 847 | W1 Address 可見，Data 仍屬 W0 | M Accept W0 |
| 848 | W0 Response 完成並同拍正式接受 W1 Address；Payload 仍屬 W0 | M Complete W0、RAM Effect 一次、`write_fast_release=1`、無新 M Accept |
| 849 | W1 Payload 首拍有效並 Capture | M BUSY |
| 850 | W1 Saved OFFER | Pair W1 |
| 851 | A/B 等待 W1 | Registered MATCH／F1 Authorization W1 |
| 852 | W1 Data 仍屬 W1 | M Accept W1 |
| 853 | W1 Response 完成並同拍正式接受 W2 Address | M Complete W1、RAM Effect 一次、無新 M Accept |

同拍只完成舊 downstream Data 與新 upstream Address，Write-to-Write 下游依賴不變。Valid 下一 Address 有 Mismatch 時，各側握手照實登記，舊 Write 正確完成，新 Owner 仍由完整 Payload MATCH 判斷。 [Optimized 首兩筆波形](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-11/first-two/write_zero.svg) · [Legacy 完整八 Beat](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-00/waveforms/write_zero.svg) · [Optimized 完整八 Beat](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-11/waveforms/write_zero.svg) · [首／中／末 Wait](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-11/waveforms/write_first_wait.svg) · [Mismatch 與 Side Effect](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-11/waveforms/write_address_mismatch.svg)

## Safety、Regression 與真 Shared Uncore

Directed 的 Read／Write 四組分別 56／57／56／57 案。包含原 3H-1 Read、3H-1b Boundary、可重現 Seed `0x73b1a840` 的等待、3H-2a Write Baseline，以及新的 RAM→MMIO、MMIO→RAM、合法 Address/HSIZE/HPROT、Credit fallback、Write Address/Data/Response Reset。逐 Beat Wait Hold、兩階段 HRESP、A/B Skew、Full／Partial Strobe 與 Read→Write／Write→Read 均於完整 Guard 驗證。首／中／末 Write Data Wait 的配置為 `[3,0,0,0,2,0,0,4]`，下游／Core-facing 從 59／65 降到 45／49 Cycles。

- **Owner／Side Effect。** 以外部 A/B/M Pins 重建接受與完成，核對每筆 Owner 的序號、授權、完整 Pulse 順序與 Data/Strobe，並使用獨立 Byte Memory 核對合法 Effect。未授權接受、重複接受與未授權 Write Effect 均為 0。 Credit 不合格與 MMIO 的 Completion→Response 仍為 2；混合兩方向的量測為 RAM 0、MMIO 2。
- **Fault 同拍。** Optimized 的 Cycle 1294，舊 Owner 3 下游完成且 RAM effect、A/B Response 各一次；兩側同拍接受 Address `0x80000020` 與 `0x80000028`，沒有新下游授權或接受。Cycle 1297 Comparator Sticky Fault 顯示 Reason `0x001`，新 Owner 未寫入。Data/Strobe/Control Mismatch 同樣封鎖壞筆，保留合法 Prefix。
- **Reset／Error。** 同拍回覆前 Reset 使 `write_fast_release` 由 1 降為 0（13632 ps FST/VCD），尚未完成的該筆無模型寫入。已完成、Legacy Response Pending 時 Reset 保留寫入效果，清除未交付 Owner。下游合法兩階段 ERROR 走原 Legacy 序列，只有合法 Prefix Write 依舊提交。真 Uncore Gate 的 Reset 覆蓋與實際物理結果另列，控測 Slave ERROR 與未完成 Reset 用於定向測試。 [Reset Wave 驗證](../artifacts/ahb-lockstep-step3h/3h2b-run-001/reset-wave.json) · [ERROR 波形](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-11/waveforms/write_error.svg) · [Credit Fallback 波形](../artifacts/ahb-lockstep-step3h/3h2b-run-001/directed-final-11/waveforms/write_credit_fallback.svg)

真 Uncore 以 Synthetic A/B 驅動 Guard 與原始 rv64gc RAM、APB、UART，比較 Legacy／Write Fast 兩版。獨立 FST Replay 核對 61 Owners、33 次真 RAM Write、1 次 UART THR Write 與等同的最終 RAM SHA256。Write Fast 版的 RAM Write Response 與 M Completion 同拍；UART Write 跟 Legacy 一樣，兩拍後才完成 A/B Response。真 RAM 寫入根據 `memwriteD` 與實際 Memory bytes 驗證，UART 以 `MEMWb`、`PSEL/PENABLE/PWRITE/PWDATA/PSTRB` 與實際 UART Data 核對，確保沒有重複或未授權 effect。 [Legacy 真 Uncore](../artifacts/ahb-lockstep-step3h/3h2b-run-001/uncore-legacy-final/verification/uncore-replay.json) · [Write Fast 真 Uncore](../artifacts/ahb-lockstep-step3h/3h2b-run-001/uncore-optimized-final/verification/uncore-replay.json) · [Write Fast 實體 RAM Ledger](../artifacts/ahb-lockstep-step3h/3h2b-run-001/uncore-optimized-final/verification/ram-side-effects.csv) · [Write Fast UART Ledger](../artifacts/ahb-lockstep-step3h/3h2b-run-001/uncore-optimized-final/verification/uart-apb-ledger.csv)

F1 103、F2 三種 Width 各 37 與獨立 Replay、F3a 1,008 Mismatch／21 Reset、F3b 432 ERROR／18 Reset、F3c 248/248、3B～3E、Controller 25 案與 EBU 27 案均通過。四組 Directed Lint/Build、真 Uncore Lint/Build、兩開關皆開的真 SoC Wrapper Elaboration/Lint，均無 UNOPTFLAT、Latch 或其他 Verilator Warning。實體 **STA Pending**。 [Regression Summary](../artifacts/ahb-lockstep-step3h/3h2b-run-001/regression-summary.json) · [Wrapper Lint](../artifacts/ahb-lockstep-step3h/3h2b-run-001/wrapper-final-lint.log) · [Timing 環境](../artifacts/ahb-lockstep-step3h/3h2b-run-001/timing-environment.log)

### Meeting Summary

- 修改前後以本文件的資料流圖為準。對應 PPT 的原始模擬素材為 Legacy 與 Optimized 八 Beat、首兩筆實測波形、Wait、Mismatch 與 Reset 狀態證據。
- **Write Response-only PASS**，Zero-wait INCR8 50／56→36／40；SINGLE Core-facing 7→5；同 Edge 釋放舊 Owner，接下一上游 Address，下一 Edge 才取該 Owner 的新 HWDATA/HWSTRB。Write-to-Write 與跨 Burst Overlap 維持 0。
- 最早 Stage Replay 將舊 Complete 與新上游 Address Accept 寫成嚴格小於。優化合法同拍，故更正為舊 Complete ≤ 新上游 Accept，仍嚴格要求其後才有新 Payload/Pair／Authorization。初版波形 renderer 也把 Read Enable 預設 1，改讀 FST 取樣。初次真 Uncore 的 simulation 與 replay 通過，但外層 Runner 偵測到平行修改 Wrapper 與 Build Harness，整輪回傳 1。保留原證據，Source 固定後以新目錄重跑，兩版 Runner 與獨立 Replay 均通過。
- 3H-3 建議沿用 3H-2a 規劃的固定 Dirty Victim 或 `cbo.clean` Workload，先確認真 D-cache Writeback INCR8 與實體 RAM bytes，再比較同 ELF／ROI 的 Response 分布。真 CPU Dirty Writeback Integration 與物理 Timing Closure 尚 Pending，本輪停止於 3H-2b。完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`。

[修改前 Snapshot](../artifacts/ahb-lockstep-step3h/3h2b-run-001/preflight/) · [交付 Source SHA256](../artifacts/ahb-lockstep-step3h/3h2b-run-001/source-sha256.json) · [本輪 Diff](../artifacts/ahb-lockstep-step3h/3h2b-run-001/step3h2b.patch) · [完整 tracked Diff](../artifacts/ahb-lockstep-step3h/3h2b-run-001/tracked-final.patch) · [Git Check](../artifacts/ahb-lockstep-step3h/3h2b-run-001/final-git.log)

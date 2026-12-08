# Step 3H-3 — Real Dual-Core Dirty Cache Writeback Integration

以真正 `wallylockstepsoc` 的 Core A/B、AHB Guard 與唯一 Shared Uncore 執行固定 ELF。使用 3G-3 既有 ROI，從 Reset Release 到兩側成功退休 `tohost` Store、所有觀測中 AHB Owner 排空，結束 Edge 不計入。Read 與 Write 開關分別保留，功能 RTL、原始 CPU／Cache／LSU／EBU／Uncore、rv64gc 與 BURST_EN 均未更動。 [3G-3 ROI](ahb-dual-core-step3g-3.md) · [3H-2a](ahb-dual-core-step3h-2a.md) · [3H-2b](ahb-dual-core-step3h-2b.md)

## Workload 與 Geometry

rv64gc D-cache 為 **16 KiB、4 Ways、64 Sets、64 Byte／Line**。每 Way 4 KiB，Set Index 是地址 [11:6]；相距 4 KiB 的對齊 Line 進同一 Set。RAM Window 是 `0x80000000..0x87ffffff`，PMA 的 Uncore RAM region 可 Cache。 `ZICBOM_SUPPORTED=1`，本輪用原 ISA 已支援的 `cbo.clean`。 [rv64gc](../config/rv64gc/config.vh#L100) · [Geometry](../config/rv64gc/config.vh#L128) · [RAM Window](../config/rv64gc/config.vh#L167) · [PMA](../src/mmu/pmachecker.sv#L59) · [LSU Cache instance](../src/lsu/lsu.sv#L358)

`dirty_writeback.S` 從 `0x80000000` 啟動，`tohost` 在 `0x80001000`，ELF 預填零的 Target Region 為 `0x80002000..0x80006fff`。在兩個不同 Set 各 Load 四條同 Set Line、每條 Store 八個不同 64-bit 字，Load 第五條同 Set Line 觸發容量衝突。之後逐條 `cbo.clean` 前四條地址，讓仍留在 Cache 的 Dirty Lines 也實體寫回。最後以 `fence rw,rw`、既有 `tohost` 機制完成，期間沒有 UART、Timer 或 MMIO Polling。期望資料由 `0x5a17000000000000` 按 Store 順序遞增；完整 20 KiB Region 的其他 bytes 預期維持初始零值。 [Assembly](../tests/ahb_lockstep/workloads/dirty_writeback.S) · [Linker](../tests/ahb_lockstep/workloads/dirty_writeback.ld) · [ELF／Image Hashes](../artifacts/ahb-lockstep-step3h/3h3-run-001/workload/sha256.txt) · [Expected RAM](../artifacts/ahb-lockstep-step3h/3h3-run-001/workload/expected-ram.csv)

## 真 CPU → Shared RAM

```mermaid
flowchart LR
    A["真 Core A/B Store"] --> B["D-cache SetDirty → 每 Way DirtyBits"]
    B --> C["同 Set Miss → VictimWay / LineDirty"]
    B --> D["cbo.clean hit / HitLineDirty"]
    C --> E["STATE_WRITEBACK / SelWriteback / CacheBusRW"]
    D --> E
    E --> F["LSU ahbcacheinterface / BeatCount / HWDATA + HWSTRB"]
    F --> G["EBU / A/B INCR8 Address, Data"]
    G --> H["Guard Saved Pair / Registered MATCH / F1"]
    H --> I["Shared RAM memwriteD / HADDRD / Byte Enable"]
    I --> J["舊 Data Owner Completion → A/B Response"]
```

- 普通 Store hit 經 `AnyUpdateHit` 和 `SetDirty` 設置選中 Way 的 `DirtyBits[CacheSetData]`；Miss 時 LRU 優先選未 Valid Way，全滿則依 Replacement State 選 Victim。Dirty Victim 的 `LineDirty` 或 CBO 的 `HitLineDirty` 使 FSM 進 `STATE_WRITEBACK`。 `SelWriteback` 選回寫地址，`CacheBusRW[0]` 將要求交給 LSU bus 介面。 [Dirty FSM](../src/cache/cachefsm.sv#L98) · [SetDirty](../src/cache/cachefsm.sv#L166) · [DirtyBits](../src/cache/cacheway.sv#L166) · [Victim 選擇](../src/cache/cacheLRU.sv#L133) · [Writeback Address mux](../src/cache/cache.sv#L161)
- `buscachefsm` 依 HREADY 更新 BeatCount，首地址 `HTRANS=NONSEQ`，後續 `SEQ`；64-bit AHB 的 `HSIZE=3`，512-bit Line 產生 `HBURST=101`（INCR8）。`ahbcacheinterface` 選定 Cache Word 後以 HREADY-enable 暫存 `HWDATA`／`HWSTRB`，Writeback 使用完整八個 byte lanes。EBU 將兩顆 Core 各自的 AHB 送入 Guard。 [buscachefsm](../src/ebu/buscachefsm.sv#L118) · [HSIZE、Write Data 與 Strobe](../src/ebu/ahbcacheinterface.sv#L96) · [EBU](../src/ebu/ebu.sv#L114)
- Guard 分別 Capture A/B Address 與對應 Write Data，經 Registered MATCH、F1 與下游 Address Acceptance 後，真 `ram_ahb` 以 `memwriteD`、`HADDRD`、`HWDATA`、`HWSTRB` 寫入。Write Fast 模式依舊 Owner 真正完成才回覆，當拍新上游 Address 的 Write Data 要到後續 Data Phase 才有效。 [Ingress](../src/ebu/ahb_lockstep_ingress.sv#L73) · [Comparator](../src/ebu/ahb_lockstep_compare.sv#L70) · [Write Fast](../src/ebu/ahb_lockstep_output.sv#L107) · [真 RAM](../src/uncore/ram_ahb.sv#L54)

## 實作與重現

- `testbench.sv` 將兩個原 Guard 開關傳給真 SoC。 `cpu_performance.svh` 沿用共同 ROI，新增 opt-in 被動 `dirty_writeback_monitor.svh`，記錄 A/B SetDirty、Victim、CMO、CacheBusRW、BeatCount、AHB Control，以及實體 RAM port 和最終 RAM words。Monitor 不驅動任何 CPU 或 Memory 交易。
- `run_3g3.py` 沿用既有 build 與 Perf Runner，支援 Write Fast、已凍結 Source Manifest 及同一 Binary 的 Hello／Dirty ELF；`run_3g1.py` 使用同 manifest 避免 Git 查詢。 `replay_dirty_writeback.py` 重用 3G-3 的 CPU、AHB 與 Guard Replayer，逐 Owner 再對 RAM Port、完整 Addr/Control/Data/Strobe 和最終 bytes。 `render_dirty_writeback.py` 由原始 FST 的 VCD 驗證寫入並產生 Meeting SVG。
- ELF、Disassembly、Memory Image、命令與工具 Log 皆在新 Run。第一次 `elf2hex` 透過 uv 啟動時，預設 Cache 無寫入權；後改用同一 Repo Python 腳本直跑系統 Python。首次退回路徑層級填錯，修正後建成 Image。兩份原失敗 Log 與最後結果保留，未修改 Repo 的 ELF 工具。

## 四模式實測

下表 Latency 為 Downstream／Core-facing A、B 各側。四組均於同一 ROI 完成、A/B 指令序列逐筆相同，每 Core **439** 次退休。每組均為 **13 個 Read INCR8、8 個 Write INCR8**，總計 168 個 Shared Uncore Owner。每個 Write INCR8 有八筆接受、八筆完成與 A/B 各八筆 Response。 [完整結果](../artifacts/ahb-lockstep-step3h/3h3-run-001/regression-summary.json)

| Read／Write | Total Cycles | CPI／Core | Stall Union／Core | Read INCR8 | Write INCR8 | Downstream Overlap | BUSY | Write Response |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0／0 | 1,647 | 3.751708 | 1,124 | 43／48 | 50／56 | 0 | 791 | 2 |
| 1／0 | 1,166 | 2.656036 | 643 | 8／11 | 50／56 | 91 | 336 | 2 |
| 0／1 | 1,519 | 3.460137 | 996 | 43／48 | 36／40 | 0 | 679 | 0 |
| 1／1 | 1,038 | 2.364465 | 515 | 8／11 | 36／40 | 91 | 224 | 0 |

四組 A/B Peer Wait、下游 Address Wait、Data Wait 皆為 0。此 Workload 的 Burst 內下游均 Zero-wait，首筆下游 Write 與定向結果一致。所有 Saved Owner 的 Pair→Authorization／Authorization→Downstream Accept 各 1 Cycle；Read bypass 的 91 個 SEQ 為 0／0，兩個 Read Enabled 模式分別有 77 個 Saved Owner、91 個 bypass。Write-to-Write Overlap 及跨 Burst Overlap 均為 0。 `BUSY` 是下游 `HTRANS=01` 的 Cycle Count。Write Response 各組 64 筆的 min/max 均等於表內值。既有 legacy ROI 的終止點包含原 TB 的額外一拍，量測結果表使用共同 ROI 的 **439** Retirement。 [Mode 11 詳細計數](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/dirty-analysis-002/summary.json)

### 第一個真 Dirty Victim 的實測 Edge

第一筆同 Set Eviction 為 `0x80002000`，Owner 48，四組一致。Mode 11 的第二筆從 `0x80002008` 續送，Owner 49，Data `0x5a17000000000001`。

| Stage | Legacy 00 Cycle | Both 11 Cycle |
|---|---:|---:|
| A/B 接受 Owner 48 NONSEQ | 555 | 333 |
| Pair | 557 | 335 |
| Registered MATCH／F1 Authorization | 558 | 336 |
| M Address Acceptance | 559 | 337 |
| M Data Completion／實體 RAM Write | 560 | 338 |
| A/B Response Completion | 562 | 338 |

Mode 11 在 Cycle 338 完成舊 Data 並接受下一上游 SEQ；下游沒有新 Address Acceptance。Cycle 343 才完成 Owner 49 的實體 RAM Write 與 A/B 回覆。第二個 Eviction 為 `0x80002040`；各組其餘六個 Burst 是 `cbo.clean`。兩種來源都由實際 `CACHE Writeback`、A/B 下游回寫位址與 CMO 狀態識別。 [Legacy Waveform](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-00/waveforms/victim-write-response.svg) · [Optimized Waveform](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/victim-write-response.svg) · [Optimized 全八 Beat](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/full-writeback.svg)

### 實體 Bytes 與故障界限

每組兩顆 Core 各觀察 64 次測試 Store 與 SetDirty。物理 RAM port 的 `memwriteD`、`HADDRD`、`HWDATA`、`HWSTRB` 由獨立 FST Replay 核對每組 **64 次**實體寫入，逐字符合八個 Dirty Lines 的預期 Payload 與全 Strobe。每組最終 **20,480 Bytes** 完全等於預期，四組的 RAM Bytes CSV SHA256 相同。初始化來自凍結 Memory Image，Writeback 是這 64 次實體寫入。成功 `tohost` Store 在最後一筆 Writeback 後退休，仍留在 Cache，不是第 65 次 Shared RAM write。沒有其他 RAM Write 或 UART Write。未授權交易、重複交易、未授權 Side Effect、遺失 Response 和 False Mismatch 均為 0。 [RAM port CSV](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/dirty/physical-writes.csv) · [Expected／Actual Bytes](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/dirty-analysis-002/ram-bytes.csv) · [Owner Ledger](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/dirty-analysis-002/owner-ledger.csv)

首次 Dirty Replay 將任何上一拍 HREADY=0 都當作必須保持前一拍地址。真 CPU 在尚無有效 Address（`HTRANS=IDLE`）且 HREADY 返回時，可依原 `buscachefsm` 組合邏輯同拍出現新 NONSEQ。例如 Read-only 版 Cycle 388 上游 IDLE、HREADY=0，389 為下一讀取 `0x80006000` 的 NONSEQ、HREADY=1。僅 Dirty 的 A/B 路徑加入這個明確例外，既有合法有效 Address、Write Data／Strobe Hold 和下游穩定性檢查保留。首次 Log 保留，修正後四組皆以原始 FST/CSV 重播通過。功能 RTL 未修改。 [首次 Replay Log](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-10/dirty-replay.log) · [FST](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/dirty/performance.fst)

## Regression 與判定

- **PASS**：四組真 SoC Lint／Build／Hello／Dirty Simulation，四組獨立 Owner Replay、64 次實體 RAM Effect 及 FST Wave 核對。Hello 四組均有正確 UART 串流，Read=0 為 12,768 Cycles，Read=1 為 11,702 Cycles，兩個 Write 模式各自相同。Hello 沒有 RAM Dirty Writeback，故 R/W 功能以本固定 Workload 的 64 筆為證據。
- **PASS**：沿用 3H-1／3H-1b／3H-2b Directed Test，四組 56／57／56／57 案，含 3H-2a Write Baseline。另重跑真 Shared Uncore Legacy 與 Write Fast Gate，各 61 筆 Owner、33 RAM 與 1 UART 實體 effect。無 Verilator Build/Lint Warning。功能 RTL 未改，歷史 Unit Tests 不另全量重跑。
- **Step 3H-3 PASS**。完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`。實體 **STA Pending**，跨 Burst／Write-to-Write Overlap 維持 0，Real-Core Fault Injection／Recovery 未進行。

## Meeting Summary

- 我用兩組同 Set 裝填與第五條 cacheable Load 觸發真 Dirty Victim，並透過既有 `cbo.clean` 把剩餘 dirty bytes 寫回。圖中的兩條路徑都由真 Core 發出，Testbench 只觀測。
- 我在四組真 SoC 中各看到 **兩筆 Eviction＋六筆 CBO 的 Writeback INCR8**。每組經獨立 Replay 驗證 64 次實體寫入和 20 KiB 實際 RAM bytes。觀察 `SetDirty → VictimWay/LineDirty → SelWriteback/CacheBusRW → MATCH/Authorization → memwriteD` 可看到因果順序。 [CPU Store／SetDirty 波形](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/store-dirty.svg) · [Legacy 全八 Beat](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-00/waveforms/full-writeback.svg) · [Optimized 全八 Beat](../artifacts/ahb-lockstep-step3h/3h3-run-001/mode-11/waveforms/full-writeback.svg)
- 我在固定 439 Retirement／Core 的 Workload 量到 1,647→1,038 Cycles。Write-only 省 128 Cycles，對應 64 個 Response 各少兩拍；Read-only 的 Burst 內 Overlap 為 91 次。3H-4 建議以同一 ELF、相同共同 ROI 與分離的 Read-heavy、Dirty Writeback、Hello MMIO Workload 做四模式正式比較，並另報 Stall、BUSY 與 Wait。實體 Timing 效益需待 STA。

## 2026-12-09 — 使用者在 WSL 手動重現 Dirty Writeback

本人手動執行本節的 **Legacy 00 與 Optimized 11** Build、Simulation 與 Independent Replay，沿用原 Dirty Writeback ELF。兩組均 PASS。前文的 Codex 自動 Run 獨立保留，其中 **Single Dirty Writeback、Mode 10、Mode 01** 仍屬自動測試。 [Legacy 00 Replay](../artifacts/manual-tests/dirty-dual-00-001/analysis-001/summary.json) · [Optimized 11 Replay](../artifacts/manual-tests/dirty-dual-11-001/analysis-001/summary.json)

| 共同 ROI 指標 | Legacy 00 | Optimized 11 |
|---|---:|---:|
| Cycles | 1,647 | 1,038 |
| Retired／Core | 439 | 439 |
| CPI／Core | 3.751708 | 2.364465 |
| Pipeline Stall Union／Core | 1,124 | 515 |
| Downstream BUSY | 791 | 224 |
| Downstream Read INCR8 | 13 × 43 Cycles | 13 × 8 Cycles |
| Downstream Write INCR8 | 8 × 50 Cycles | 8 × 36 Cycles |
| Write Response Latency | 2 Cycles | 0 Cycles |
| 實體 RAM Write／RAM Bytes Checked | 64／20,480 | 64／20,480 |
| Unauthorized／Duplicates | 0／0 | 0／0 |

首筆地址為 `0x80002000`，`HWDATA=0x5a17000000000000`，`HWSTRB=0xff`。以 CPU CSV 的實際時間核對 FST Rising Edge。握手、`memwriteD`、RAM 位址、資料與 Byte Enable 取 Edge 前值，Write Data Capture 另核對 Edge 後 A/B Ingress 的 `req_wdata/req_wstrb`。全部 64 筆寫入逐筆核對 Owner、Downstream Completion 與實體 Port；再將 Actual RAM Dump 與逐 Byte Replay 比較。兩組的 Write-to-Write Overlap 均為 0。 [逐 Beat、Signal Path、FST SHA-256](../artifacts/manual-tests/write-incr8-manual-verification-001.json)

| Owner 48 事件 | Legacy 00（Cycle／ps） | Optimized 11（Cycle／ps） |
|---|---:|---:|
| 上游 A/B Address Acceptance | 555／5,780 | 333／3,560 |
| Write Data Capture | 556／5,790 | 334／3,570 |
| Pair | 557／5,800 | 335／3,580 |
| MATCH／Authorization | 558／5,810 | 336／3,590 |
| Downstream Address Acceptance | 559／5,820 | 337／3,600 |
| Downstream Data Completion／Physical RAM Write | 560／5,830 | 338／3,610 |
| A/B Core Completion | 562／5,850 | 338／3,610 |

首個 Write INCR8 的 Downstream Acceptance → Completion。每筆 Physical RAM Write 與 Downstream Data Completion 同拍，Legacy 的 A/B Response 晚 2 Cycles，Optimized 與完成同拍。

| Beat／地址 | Legacy 00（Cycle@ps） | Optimized 11（Cycle@ps） |
|---|---|---|
| 0／0x80002000 | 559@5820 → 560@5830 | 337@3600 → 338@3610 |
| 1／0x80002008 | 566@5890 → 567@5900 | 342@3650 → 343@3660 |
| 2／0x80002010 | 573@5960 → 574@5970 | 347@3700 → 348@3710 |
| 3／0x80002018 | 580@6030 → 581@6040 | 352@3750 → 353@3760 |
| 4／0x80002020 | 587@6100 → 588@6110 | 357@3800 → 358@3810 |
| 5／0x80002028 | 594@6170 → 595@6180 | 362@3850 → 363@3860 |
| 6／0x80002030 | 601@6240 → 602@6250 | 367@3900 → 368@3910 |
| 7／0x80002038 | 608@6310 → 609@6320 | 372@3950 → 373@3960 |

### GTKWave 與個人驗證範圍

Meeting View 採相同 Zoom、順序及 Radix，兩組視窗都從各自首筆 Downstream Acceptance 前 50 ps 開始。Marker A／B 對應首筆 Acceptance／最後 Completion。Detail View Named Marker A～G 對應首筆事件表，Mode 11 的 F／G 同時。實際 Fast Response Signal 為 `testbench.dut.lockstep_guard.output_backend.write_fast_release`；RAM 位於 `testbench.dut.uncoregen.uncore.ram.ram`，實體 Port 依 `RamAddr/memwriteD/HWDATA/HWSTRB` 核對。 [RAM Port 接線](../src/uncore/ram_ahb.sv#L69)

- Legacy 00 [Full](../artifacts/manual-tests/dirty-dual-00-001/dirty/write-incr8-full.gtkw) · [Meeting](../artifacts/manual-tests/dirty-dual-00-001/dirty/write-incr8-meeting.gtkw) · [Detail](../artifacts/manual-tests/dirty-dual-00-001/dirty/write-response-detail.gtkw)
- Optimized 11 [Full](../artifacts/manual-tests/dirty-dual-11-001/dirty/write-incr8-full.gtkw) · [Meeting](../artifacts/manual-tests/dirty-dual-11-001/dirty/write-incr8-meeting.gtkw) · [Detail](../artifacts/manual-tests/dirty-dual-11-001/dirty/write-response-detail.gtkw)

本人已完成 Single／Legacy 00／Optimized 11 Hello Wally、Independent Replay、效能比較與 Read INCR8 GTKWave 觀察。另完成本節 Dirty 00／11 與實際 RAM Array 驗證，以及 Native Fault Injection 的手動 WSL 操作與 GTKWave 觀察，可見 Core B HWDATA Bit 3、Reason 0x80 與 gate_fault=001。 [手動 Hello](ahb-dual-core-step3h-4.md) · [手動 Fault](ahb-dual-core-step3i-1.md)

完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`，實體 **STA Pending**；真 Core Timing Skew、Recovery／Rollback 尚未完成。

GTKWave 3.3.116 實際載入六份 Save File，所有顯示路徑與順序均相符。Meeting View 在 Legacy／Optimized 分別為 5,770–6,451／3,550–4,231 ps，首筆下游接受都落於相對起點 +50 ps。第一個 Write Burst 內的 BUSY Gap 合計 42／28 Cycles。 [GTKWave 載入 Log](../artifacts/manual-tests/write-incr8-gtkwave-validation-001.log)

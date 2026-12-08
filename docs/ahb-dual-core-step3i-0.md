# Step 3I-0 — Real-Core Manual Fault Injection Architecture Review

2026-12-08。以研究者提供的版本 `479aa2ac8`、GitHub Actions PASS 為背景。本輪完成架構審查與規劃，實作待審查。正常基準沿用 3H-4 真 CPU Dirty Writeback 的 Mode 00／11。 [3H-4 技術紀錄](ahb-dual-core-step3h-4.md) · [原始比較結果](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/comparison.json)

## F3c 的既有能力與重用範圍

`f3c_fault_tb.sv` 的 `plan`、`inject`、`drive_source`、`present` 產生兩側 Synthetic AHB Source，再接真 Guard。3I-1 可重用嚴格 INI Parsing、位元操作、Reason Mapping、單次 Trigger、結果分類與獨立 Ledger 思路。兩個 Source 的排程、Synthetic Memory 和固定序號屬於 F3c Testbench；真 Core 需以實際 Edge 和真 Shared RAM 的資料重建證據。F3c 正式矩陣 248／248 是 Synthetic 結果。 [F3c 技術紀錄](ahb-dual-core-step3f-f3c.md) · [F3c Testbench](../tests/ahb_lockstep/f3c_fault_tb.sv#L225) · [Parser／Runner](../tests/ahb_lockstep/run_f3c.py#L46) · [F3c Replay](../tests/ahb_lockstep/verify_f3c.py)

| F3c 已實作 | 目前語意 |
|---|---|
| Address | `[address]` 的 `ADDRESS_MODE` 為 `bit_flip`、`replace` 或 `xor_mask`，分別搭配 `ADDRESS_BIT`、`ADDRESS_VALUE`、`ADDRESS_XOR_MASK`。 |
| Data | `[data]` 的 `DATA_MODE` 同樣三種模式，分別搭配 `FAULT_BIT`、`DATA_VALUE`、`XOR_MASK`。只作用於 Write Data。 |
| Control | `[control]` 的 `CONTROL_SIGNAL`、`CONTROL_VALUE` 進行欄位替換。支援 HWRITE、HSIZE、HBURST、HPROT、HTRANS、HMASTLOCK、HWSTRB，最後一項屬於 Write Data Phase。HTRANS=IDLE 被拒絕，Burst 中間改 BUSY 不形成有效 Request，分類為 NOT_INJECTED。 |
| Delay | `[delay] DELAY_CYCLES` 在 Synthetic Source 端延後指定側的未接受 Address。Burst 中用 BUSY，已等待的有效傳輸保持穩定。另有每筆的 `BASE_DELAY_A/B`、Synthetic Slave 的 `DOWNSTREAM_WAIT_CYCLES`。 |
| 位置與目標 | `[fault]` 必填 `FAULT_ENABLE`、`FAULT_TARGET=A/B`、`FAULT_LOCATION=Ingress`、`FAULT_TYPE=Address/Data/Control/Delay`。 `FAULT_BIT` 實際在 `[data]`，`DELAY_CYCLES` 在 `[delay]`。 |
| Trigger | `[trigger] TRIGGER_MODE=transaction/cycle` 搭配 `INJECT_AT_TRANSACTION`／`INJECT_AT_CYCLE`，未選者填 `none`。Synthetic Transaction 為共同 1-based Beat，單 Burst 1–8、mixed 1–16；`INJECT_AT_BEAT` 可核對 1–8。Cycle 為 Reset Release 後 0-based 的目標側原定 Address 提出 Edge，含 Delay 前；無合適候選即 NOT_INJECTED。Write Data 實際作用於該 Address 接受後的 Capture。 |

F3c 設定的 Section、Key 皆區分大小寫。每次最多嘗試一次，等值 Replace 或零 XOR 為 NO_EFFECT，Read 的 Data/Strobe 選擇為 INVALID_TRIGGER。 `[run] WATCHDOG_CYCLES` 是 TB 上限，逾時為 FAIL。Guard 比對失敗會鎖存 `cmp_fault`、`compare_fault_reason`；`fault_valid=cmp_fault||(gate_fault!=0)` 會封鎖 Pair 接手及後續授權。F1 所見的 Comparator 傳遞原因應分開記錄。固定 Burst 未完成時可見 BUSY 和凍結的 Credit；Comparator Fault、Backend 的 `HALTED` State、CPU 停滯是不同觀察項目。現有 Peer Wait 計數未實作硬體 Timeout 判決。 [現有 INI](../tests/ahb_lockstep/fault_config.ini) · [Sticky Comparator](../src/ebu/ahb_lockstep_compare.sv#L94) · [Fault 彙總](../src/ebu/ahb_lockstep_guard.sv#L79) · [Output State](../src/ebu/ahb_lockstep_output.sv#L195)

## 建議接線與 Fast Path 邊界

建議在雙核 wrapper 的兩顆 `wallypipelinedcore` EBU 輸出與唯一 `lockstep_guard` 的 A/B Request Ports 之間，各接一個 TB 專用、可在 elaboration 排除的 Adapter。一般 build 保留原直接接線。啟用 TB build 時 Runtime Disable 等同 bit-exact Pass-through，Response 線依舊由同一 Guard 回原 Core。建議保留既有 `dut.A_*`／`dut.B_*` 作 post-injection，供目前 Guard 監控與 Replay 讀取；新增明確的 `A_RAW_*`／`B_RAW_*` 觀察原 EBU Request。Adapter 讀取原本各側 HREADY 以追蹤 Owner，沒有 Response 驅動權。原 CPU／Cache／IFU／LSU／EBU／Uncore 與 rv64gc `BURST_EN=1` 不需修改。 [真 Core 與 Guard 接線](../src/wally/wallylockstepsoc.sv#L85) · [原 INCR8 參數與 Ports](../src/wally/wallylockstepsoc.sv#L130)

```mermaid
flowchart LR
  subgraph C["兩顆真正 CV-Wally Core"]
    direction TB
    A["Core A／core → EBU"]
    B["Core B／core_b → EBU"]
    A ~~~ B
  end
  subgraph I["可關閉的 TB Adapter"]
    direction TB
    IA["A_RAW_* → A_*"]
    IB["B_RAW_* → B_*"]
    IA ~~~ IB
  end
  subgraph G["ahb_lockstep_guard"]
    direction TB
    S["Ingress A/B → Pair → Registered Comparator"]
    P["post-injection pins → preview_match"]
    V["F1 Burst Context／continuation_legal"]
    O["Output／舊 Data Owner、下一 Address Owner"]
    R["Response Barrier 或 fast_release"]
    S --> V --> O
    P --> V
    O --> R
  end
  U["Shared Uncore／RAM、MMIO"]
  A --> IA
  B --> IB
  IA --> S & P
  IB --> S & P
  O -->|"M_HADDR／HTRANS／HWDATA／HWSTRB"| U
  U -->|"M_HREADY／M_HRESP／M_HRDATA"| O
  R -. A_HREADY／A_HRESP／A_HRDATA .-> A
  R -. B_HREADY／B_HRESP／B_HRDATA .-> B
```

| 路徑 | 必要條件與植錯觀察點 |
|---|---|
| Saved Capture／Registered MATCH | Ingress 在 `HREADY && HTRANS[1]` 保存 post Address/Control 並推進 `next_seq`。被接受的 Write 於 `CAPTURE_DATA` 保存 post `HWDATA/HWSTRB`，此時 live `HWRITE` 可能屬於下一地址。Comparator 比對 Sequence、Address、Control；兩側都是 Write 才比 Data/Strobe，方向不同先記 HWRITE。 |
| Read Preview／F1 | `preview_match` 比兩側 post `HADDR/HWRITE/HSIZE/HBURST/HPROT/HTRANS/HMASTLOCK`、有效 Transfer 與 Sequence。Output 的 F1 Preview Ports 也來自這組 post pins。 `fast_accept` 需 `read_fast_release && !wait_seen && preview_match && continuation_legal`。單側 SEQ Mismatch 不得同拍向下游接受。舊 Read 可正常同拍完成；上游依真 HREADY 接受的新 Address 進 Saved Path，Registered Comparator 隨後記錄原因。 |
| Write Fast Response | `write_fast_release` 只依已授權並接受的舊 RAM Write Owner、真 `down_complete`、成功 HRESP、雙側 Ready/Sequence 與既有 Fault 條件。新 Address 被改時，仍可依法回覆舊 Owner；新 Write 的 Data 必須等新 Address 接受後 capture。Write release 本身不產生下游 `fast_accept`。 |
| Legacy／ERROR Fallback | Preview 不合格的候選走 Saved Path；Response 不符 Fast 條件時依原 Barrier 或 ERROR 路徑處理。保留 `down_accept=address_phase&&M_HREADY`、`down_complete=data_phase&&M_HREADY`，以同拍事件的 Owner 判別是否有新授權。 |

[Ingress Capture](../src/ebu/ahb_lockstep_ingress.sv#L73) · [Comparator Reason](../src/ebu/ahb_lockstep_compare.sv#L72) · [Preview 與 Credit](../src/ebu/ahb_lockstep_guard.sv#L69) · [F1](../src/ebu/ahb_lockstep_burst_context.sv#L67) · [Read／Write Fast 條件](../src/ebu/ahb_lockstep_output.sv#L107)

## 可行的 Phase Overlay 與 Pending 的 Delay

- **Address／Address-phase Control 可行。** 只選 raw 有效候選，從第一次安全的 Address Presentation 起即呈現替換值。用 Address Phase 的 identity 鎖存命中與替換欄位，保持已等待候選的 post Address/Control，至合法握手或 Reset 釋放。不能在 Cycle Trigger 命中時改寫已呈現且 stalled 的有效 Address。對 `HTRANS` 首版只接受保持 valid bit 的 NONSEQ↔SEQ 互換；先以 HSIZE／HPROT 測 Control。建議 HWRITE 只在已驗證的方向錯配案例使用，並由 raw 與 post 的雙 Ledger 分別追蹤 phase，避免把下一筆當成有意義的 Write Data。
- **Data／HWSTRB 可行。** 在 raw Write Address 的實際 Acceptance 綁定 Data Owner；於下一個 Data Phase 起套用替換，包括 Ingress 首次 `CAPTURE_DATA`，多拍 HREADY Stall 中持續持有該 Owner 的替換值。舊 Data Phase 與新 Address 同拍時，先核對舊 Owner 的回覆，再以新 Address 建下一個 Data Tag。以一次 trigger/owner 與多拍 `active` 分別記錄；同值替換為 NO_EFFECT。所有改值需在 Guard 共同分流前完成，禁止讓 Preview 看 raw 而 Saved 看 post。
- **Delay／Timing Skew 首版 Pending。** F3c 可以排程尚未呈現的 Synthetic Request；真 EBU 在 HREADY 返回時可同拍完成舊 Data 並推進新 Address。只把一側 HREADY 壓低、遮蔽其 HTRANS、任意延遲整組訊號或提前提供 Credit 都可能破壞 Owner／Stall 契約，甚至形成 Ready Feedback Loop。若後續採 Elastic Adapter，至少需獨立 Address Slot、已接受 Data Owner／Write Payload、A/B 各自 Completion Credit、Response Buffer 或等效機制，證明 upstream 與 downstream 的握手各只記一次，支援合法 BUSY、ERROR、Reset，且不引入 Posted Response。合法 Skew 的預期是各自到達後 Pair 同一 Sequence，完整成功、無 Mismatch；超過允許等待時間時，先以獨立 TB Peer-Wait Watchdog 回報 TIMEOUT/FAIL，記錄第一個等待 Edge 和阻塞 Owner。硬體 Timeout／Fault Policy 待另案審查。

### 觸發定義及風險

建議 Transaction 模式以某 Reset Epoch 中目標側**原始有效 Address Acceptance** 的 1-based 序號編號，包含取指、Data、MMIO；IDLE/BUSY 不計，也不以退休指令數或 Burst 數取代。候選用「已接受數 + 1」預先比對，接手後才提交序號。Beat 依該通道的 NONSEQ/SEQ reconstruct；`INJECT_AT_BEAT` 是防呆交叉檢查。不同模式先從各自 No-Fault Ledger 選同一 Address／Direction／Burst Beat，核對 A／B 的序號。Cycle 模式以首次 Reset Release 為 0，只命中指定側第一次合法呈現的候選；錯過就 NOT_INJECTED，Data 實際改值可晚一拍，兩個 Edge 分開記錄。

主要風險是原 EBU 的 `HTRANS` 有些情況依 HREADY 形成，還有 Preview→接受的既有同拍路徑。Adapter 選擇不得依賴本拍 `fast_accept`、`preview_match` 或任何可能受 post pins 反饋的 Ready 來決定改值；用既有同步狀態識別候選，HREADY 僅作 edge commit。必要時第一版只開 transaction 觸發，待 Cycle Trigger 的穩定與 No-Fault 原樣重現通過再開放。提交前需檢查 Verilator UNOPTFLAT、Stall Stability、資料 Owner 與實體 STA 的新增路徑。 [原 EBU 傳輸選擇](../src/ebu/buscachefsm.sv#L139) · [現有 Timing 風險](ahb-dual-core-step3h-1b.md)

## 預定手動操作、檔案與觀察

現有 F3c 指令可在 WSL 操作 Synthetic Target。步驟為以 nano 或 VS Code 修改完整 INI，再執行 `python3 tests/ahb_lockstep/run_f3c.py --config tests/ahb_lockstep/fault_config.ini`。3I-1 擬提供另一份完整模板，保留原 Section/Key 拼法；Real-Core 版固定 rv64gc Dirty Writeback，Synthetic 的 BASE_DELAY／Slave Wait 不生效，建議對 Real-Core 移除或拒絕非零值。Mode 選擇採 CLI；以下是 **候選操作介面**。

```bash
cp tests/ahb_lockstep/fault_real_core.ini /tmp/cvw-my-fault.ini
nano /tmp/cvw-my-fault.ini
python3 tests/ahb_lockstep/run_3i1.py --config /tmp/cvw-my-fault.ini --mode 11
# mode 00 = Legacy Dual；mode 11 = Optimized Dual
gtkwave /path/to/new-run/performance.fst /path/to/new-run/real-core-fault.gtkw
```

先用 `FAULT_ENABLE=false` 產生兩組 No-Fault Ledger，以 Address／Direction／Beat 選 Owner。再開啟注入，例如 `FAULT_TARGET=B`、`FAULT_LOCATION=Ingress`、`FAULT_TYPE=Data`、`DATA_MODE=bit_flip`、`FAULT_BIT=3`，於 transaction 模式填該 Write 的 1-based 序號，並設定 `INJECT_AT_CYCLE=none`。Runner 自動配置新 Run ID，保存 INI、Mode、ELF Hash、Source／Build Hash、命令與 Return Code、原始 FST、Summary、逐 Edge Trace、Owner Ledger、RAM Before／After。Hash 相同可重用 Build；每次改設定照常執行 Simulation 與 Replay。

| 3I-1 預計修改／新增 | 用途 |
|---|---|
| `src/wally/wallylockstepsoc.sv`、候選 `testbench/common/ahb_real_core_fault_adapter.sv` | 以 TB 專用 Generate／Compile Define 接入 A/B Request Overlay，關閉時保留原直接接線。Adapter 在 TB Source List 顯式加入。 |
| `testbench/testbench.sv`、`testbench/common/cpu_performance.svh`、`testbench/common/dualcore_monitor.svh`、`testbench/common/dirty_writeback_monitor.svh` | 接線選項與被動記錄；現有 `assert(!dual_fault)`、`dual_require(!dual_fault)` 會在故障時提前結束。新增獨立 Fault Test 終止政策，原正常模式 Assertions 保留。Fault Mode 須驗證預期 Sticky Reason，續觀測已授權 Owner 與實體 RAM，在有界視窗後輸出觀察結果；未命中、意外 Reason、未排空的承諾 Owner 或 Watchdog 逾時均不可代替通過。 |
| 候選 `tests/ahb_lockstep/fault_real_core.ini`、`run_3i1.py`、`replay_real_core_fault.py` | 保存人工作業契約，沿用 F3c Parsing 規則及 3H-4 Runner／Replay 基礎。正常 Replay 仍要求 tohost；Fault Replay 須接受被阻擋的上游 Owner，逐筆核對完整已授權 Prefix 與被阻擋的新 Owner。 |

GTKWave Save File 建議由 Runner 依已驗證的 FST hierarchy 生成：① `testbench.dut` 的 A/B RAW Request；② A/B post `HADDR/HTRANS/HBURST/HSIZE/HWRITE/HPROT/HMASTLOCK/HWDATA/HWSTRB`；③候選 Adapter 的 enable、trigger、active、Phase、Owner Tag、original/injected；④ `dut.lockstep_guard` 的 `pair_valid/pair_ready`、`match_valid/match_ready`、`preview_match`、`fast_accept`、`fast_release`；⑤ `authorized_dispatch/down_accept/down_complete/owner_seq/fault_valid/compare_fault_reason/gate_fault` 與 Validator Reason；⑥ A/B `HREADY/HRESP/HRDATA`、`A_complete/B_complete` 與 Output State；⑦ `dut.uncoregen.uncore.ram.ram` 的 `memwriteD/HADDRD/RamAddr` 及 RAM Port 資料與 Byte Enable。建議標記首次改值、正式接受、Fault Detection 與觀察窗結束。 [現有 Fault 會提前終止的 Monitor](../testbench/common/dualcore_monitor.svh#L55) · [正常 ROI Assertion](../testbench/common/cpu_performance.svh#L89) · [真 RAM Port Monitor](../testbench/common/dirty_writeback_monitor.svh)

## 3I-1 驗收門檻

| 案例 | PASS |
|---|---|
| 無 Fault／Adapter 關閉 | 00 與 11 各比較既有 3H-4。00 維持 1,647 Cycles，11 維持 **1,038 Cycles**；各 439 Retirement／Core、13 Read／8 Write INCR8、64 次真 RAM Write、20,480 Bytes 相符，Owner／Response 正常排空。比較 Adapter 編譯排除與編入但 Runtime Disable。 |
| Address／Write Data／Control Mismatch | 在兩種 Mode 至少各做一次所選 Fault，證明 raw→post 的實際改值、Phase、Cycle、Sequence。Address Reason bit 0、Write Data bit 7、HSIZE bit 2，另建議 HWSTRB bit 8。指定中段 Write 可驗證合法 Prefix；以每筆實體 RAM Address／Data／Strobe 與初始 RAM 對照。被植錯 Owner 的 Authorization、Downstream Acceptance、RAM Effect、成功 Response 都必須為零。 |
| 下一筆合法 RAM Read SEQ 的 Address／Control Mismatch | 11 的 No-Fault 對照該 Beat 原可 `fast_accept`。注入應觀測舊 Owner 合法回覆、候選的 `preview_match=0`、`fast_accept=0`、post 候選進 Saved Path、預期 Registered Reason 與 Sticky Fault。00 同一邏輯 Beat 亦須被偵測。 |
| Write Fast Response 時同拍的新 Address 被植錯 | 在 11 核對舊 Write 實體 Effect 與 A/B Response 都在合法 Completion Edge，並以新 raw/post Address Owner 選擇後續 Data。00 以同一組 Owner 預期核對其原 Response 路徑。新錯誤 Owner 不得取得授權，舊合法 Effect 保留。 |
| Skew | 本版 Pending。後續若納入，合法 Skew 須不改 Payload、不假完成、全部 Owner 有序完成且無 Mismatch，超限分類為獨立 Timeout。 |

每個 Fault Case 的 PASS 需同時具備命中、資料真的改變、預期 Fault Reason、全採樣窗 fail-closed、已承諾交易正確處理，以及實體 RAM 的獨立佐證。以 Trace 分開報告 A/B Response `A_complete/B_complete`、Credit 停滯、Sticky Fault 與 Backend State，不能以 Simulation Halt 推定兩顆 Core 進入架構 Halt。NO_EFFECT、NOT_INJECTED、Timeout、監控提前結束、意外 Reason、合法 Prefix 遺失、重複或未授權 Write 都不符合 Fault PASS。這套範圍只涵蓋 Guard 能觀測到的單側 AHB 差異。 [3H-4 00 基準](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/Dirty-00/summary.json) · [3H-4 11 基準](../artifacts/ahb-lockstep-step3h/3h4-run-001/replay-final/Dirty-11/summary.json)

3I-0 架構審查完成，等待實作方案確認。未執行新的 Simulation 或 Regression。Real-Core Fault Injection、Core RTL 內部植錯、Recovery／Rollback 仍 Pending。完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`，實體 **STA Pending**。

## 2026-12-08 補充 — Verilator Native Fault Injection 前置驗證

本機 `/opt/riscv/bin/verilator` 為 **5.036（2025-04-27，rev v5.036）**。CV-Wally 的 `sim/verilator/Makefile` 一般以 `--binary --trace` 產生 `Vtestbench`，`DEFINE_ARGS`／`PARAM_ARGS` 在 Build 時決定架構。 `sim/verilator/wrapper.c` 只提供 `getenvval` DPI。產生的 `main` 呼叫 `commandArgs`、`eval()`、`eventsPending()`、`nextTimeSlot()`，Runtime 可交付 `+TEST`、`+ElfFile` 等 Plusargs。這條原入口沒有通用的互動 Force 指令。PoC 另以 `--cc --exe --timing --trace-fst` 連結自訂 C++ main 及原 DPI wrapper，使用 3H-3 Source Manifest、原 Dirty ELF、原 Guard 與 Uncore，兩個 Optimized 開關均啟用。 [Makefile](../sim/verilator/Makefile) · [DPI Wrapper](../sim/verilator/wrapper.c) · [PoC Source／Log／FST](../artifacts/ahb-lockstep-step3i/3i-native-poc-001/README.md)

| 方案 | Verilator 5.036 結果及取捨 |
|---|---|
| A. 原定 Adapter | 仍可作為跨 Simulator 的備案，適合需明確 Phase／Owner 控制的情境。須維護額外接線，Delay／Skew 依然需要完整的 Credit／Response 證明。 |
| B. SystemVerilog `force/release` | 小型 PoC 已證明 TB 階層名稱可在 Runtime Plusargs 指定的 Cycle 使用固定值 Force，維持多拍後 Release。選擇不同 Force Value、Cycle 或 Hold 不需重新 Build。Signal 路徑仍須先寫進 TB；5.036 對 Force RHS 的相依與部分 IEEE 語意有已知限制，宜用預先擷取的固定值。 |
| C. `forceable` ＋ C++ | **推薦。** `.vlt` 以 `forceable -module ... -var ...` 在 Build 時針對允許的 Signals 產生 `__VforceEn`、`__VforceVal`。本機 8-bit PoC 驗證 Enable 全位元遮罩、`eval()` 後生效並持續，清除遮罩後 Release。真雙核驗證同一個 Build 可切換 B_HWDATA 與 B_HADDR。產生的內部名稱及 Signal Alias 須由 Build 檢查，`rootp` 成員並非跨版本 ABI。此做法不需修改功能 RTL 或加入可合成 Fault Injection Mux。 |
| D. VPI／其他 Runtime 控制 | 以 `--vpi` 和 `public_flat_rw` 取得小型 PoC Handle。普通 `vpiNoDelay` 改寫可立即讀回，後續 `eval()` 即被原連續驅動覆蓋。對同一 Handle 實測 `vpiForceFlag`／`vpiReleaseFlag` 也只是寫入再被覆蓋，Force Enable 保持為零。此版本的直接 VPI Flag 不適合當成持續 Force。若用 VPI 作名字查詢及觀察，仍應由真正 Force Hook 控制已白名單的注入點。 |

[官方 5.036 SV force/release 限制](https://github.com/verilator/verilator/blob/v5.036/docs/guide/languages.rst) · [官方 5.036 Control File](https://github.com/verilator/verilator/blob/v5.036/docs/guide/exe_verilator.rst) · [官方 5.036 C++／VPI 存取](https://github.com/verilator/verilator/blob/v5.036/docs/guide/connecting.rst)

### 實測

- 小型模型的 SV 與 C++ 各自以同一 Binary 跑 No Fault、Cycle 2 Force 到 Cycle 4 Release，以及改成 Cycle 3／不同 Value／Hold 的 Runtime Run。例如 `link` 被 Force 為 `0xc9`，Consumer `seen=link^0x3c` 連續兩拍為 `0xf5`，Release 後回到 RTL 驅動的 `0x32`。兩組 FST 都可見變化，已用轉出的 VCD 核對。VPI Deposit 與 Flag 測試取得預期的非持續效果。 [小型 Source、命令、Log、FST](../artifacts/ahb-lockstep-step3i/3i-native-poc-001/small/)
- **真雙核 Mode 11，No Fault。** 共同 ROI 獨立 Replay 為 **1,038 Cycles、439 Retirement／Core、8 Write INCR8、64 筆實體 RAM Write**，20,480 Bytes 相符。原 Testbench 同時印出的 1,039／440 是不同終點的歷史 ROI。 [共同 ROI Replay](../artifacts/ahb-lockstep-step3i/3i-native-poc-001/real/clean-replay/summary.json)
- **真雙核 Mode 11，Core B Write Data。** 第一個 Dirty Writeback 的 Address 在 Cycle 333 接受；於 Cycle 334 的 Data Capture 前將 B_HWDATA 由 `0x5a17000000000000` Force 為 `0x5a17000000000008`。Cycle 334／335 的 B HREADY 均低，Force 值保持一致。B Saved Data 為改值，Registered Reason 為 `0x80`。觀察窗內無該筆 Authorization、Downstream Acceptance 或 RAM Write。 [Write Log 與 FST](../artifacts/ahb-lockstep-step3i/3i-native-poc-001/real/runs/write-data/)
- **真雙核 Mode 11，Core B Read SEQ。** 在 Cycle 29 的 Edge 前將 `0x80002008` Force 為 `0x80002108`。同一時刻 Force 前 `preview_match=1`、`fast_accept=1`，Force 後兩者都為 0。Edge 29 的舊 Owner 8 仍完成下游及 A/B Response；新 Address 無下游接受，從同一條修改後接線進 Saved Capture，Registered Reason 為 `0x01`。兩處 Consumer 對這個注入點觀察一致。 [Read Log 與 FST](../artifacts/ahb-lockstep-step3i/3i-native-poc-001/real/runs/read-preview/) · [獨立 CSV／FST 核對](../artifacts/ahb-lockstep-step3i/3i-native-poc-001/check-verified.log)

真 CPU PoC 在首次觀察到 Registered Fault 後停止，避免既有 No-Fault Monitor 的下一拍 fatal。選定兩案發生於首筆實體 Write 之前，故 Fault Trace 的 RAM Write 數為 0；合法 Prefix Write 的保留、持續 Fail-closed、Legacy 00、其他 Fault Type 與真 CPU Release 尚未驗收。第二次同時間的 `eval()` 會使既有 FST Dump 忽略重複時間點，Trace 中改值可於後續採樣點核對；實際施加時間另由 Harness 記錄。正式 Harness 宜在相異時間點採樣或用明確的 Dump 排程，保留原值與改後值。

### 手動操作與 3I-1 方案

目前可直接操作小型模型，以下為可執行的 WSL 範例，FST 輸出到當前目錄。

```bash
p="$PWD/artifacts/ahb-lockstep-step3i/3i-native-poc-001"
out=$(mktemp -d)
(cd "$out" && "$p/small/obj_cpp/Vprobe" +AT=2 +HOLD=2 +VALUE=c9)
gtkwave "$out/cpp.fst"
```

真雙核 PoC 支援 `+FI_SIGNAL=B_HWDATA/B_HADDR`、`+FI_CYCLE`、`+FI_VALUE` 三個 Plusargs。可參照各案的 `sim.command`，從新目錄重跑；PoC 只對已量測的 Phase／Owner 窗口提供驗證。未來 CLI 建議以 `--core A|B --location ingress --type data|address|control --signal ... --bit N|--value HEX --cycle N|--transaction N --duration ... --mode 00|11` 為界面。 `--mode` 選預先 Build 的 Binary，改 Fault 設定不需重建同一 Mode；新增 Force 點或變更 elaboration 需 Build。Duration 應由完整 Owner Phase 及 Stall 安全窗口約束，不能在已呈現且 stalled 的有效 Address 或 Write Data 中途 Release。INI 可作批次輸入。

可重跑已驗證的真雙核 Write Data 案。從 Repository 根目錄執行，沿用同一個 PoC Binary。

```bash
export WALLY="$PWD" RISCV=/opt/riscv
p="$WALLY/artifacts/ahb-lockstep-step3i/3i-native-poc-001"
elf="$WALLY/artifacts/ahb-lockstep-step3h/3h3-run-001/workload/dirty"
out=$(mktemp -d)
mkdir "$out/logs"
(cd "$out" && "$p/real/obj_custom/Vtestbench" +TEST=hello_hello \
  +ElfFile="$elf" +DUAL_TOHOST=80001000 +DIRTY_TRACE \
  +PERFORMANCE_JSON=legacy-performance.json +AHB_MONITOR_LIMIT=0 \
  +UART_LOG=1 +UART_LOG_FILE=logs/uart.out \
  +FI_SIGNAL=B_HWDATA +FI_CYCLE=334 +FI_VALUE=5a17000000000008)
gtkwave "$out/performance.fst"
```

可在自訂 C++ loop 加入 `pause`、`step/run`、`force`、`release`、`continue`，只在決定的 Simulation 安全點處理命令，並重播完整命令紀錄。這是待建的控制介面。Verilator 5.036 提供 Model、Force Hooks 與時間推進 API；GTKWave 讀取 Trace。之後若要注入 Core Internal Signal，可針對獨立訊號擴充 `.vlt` 白名單並重新 Build，先驗證最佳化後的目標、語意及 Consumer。Guard 可能無法觀測某些內部錯誤，仍需獨立的 Architectural State／外部行為驗證。

3I-1 建議改用 **`.vlt` 白名單 ＋ C++ phase-aware Harness ＋ 獨立 Owner/RAM Replay**。保留 3I-0 規劃的兩組 Mode、No-Fault 基準、Write Prefix、真 RAM Side Effect、Stall Stability、Sticky Reason、Response 與有界觀察窗口要求。Delay／Skew、Core Internal Fault、Recovery／Rollback 仍 Pending。完整 F2b 仍 **NOT_MET**，實體 STA Pending。

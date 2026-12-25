# 2026-12-22 W1｜AHB Write Look-ahead

**W1 Directed No-Fault PASS，完整 F2b NOT_MET。** 以 W0 的 192/192 結果為依據，在原 Address Phase 完成新筆比對。HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。開始時已有 docs/meeting-progress-log.md、tests/riscof/config.ini 修改，保留前者歷史並追加，未碰後者。未建立 checkpoint，Diff 由研究者保存。未找到適用的根目錄 AGENTS.md。

基準見 docs/ahb-dual-core-step3h-4.md、docs/ahb-dual-core-step3i-1.md、docs/ahb-dual-core-write-pipeline-w0.md 與 baseline-summary.json。3H-4 的 Single Write 8／8、Dirty 745／1647／1038 和差額 256+37 均為歷史值。W1 使用 rv64gc BURST_EN=1，TB 在兩套真 Controller 前提供合成 Cache 字，IFU 閒置，並未執行 CPU ELF。新參數 ENABLE_WRITE_PIPELINE 預設 0，此時允許原四組 Read／Response 開關。啟用需 ENABLE_INCR8、ENABLE_WRITE_FAST_RESPONSE、合法 RAM mask，Read 任選。SoC 無 Uncore RAM 時關閉 Write 加速。測試巨集 CVW_WRITE_PIPELINE 需併用 CVW_DUAL_CORE 和 CVW_WRITE_FAST_RESPONSE。

## 實測與驗收

|組別 Read／Response／Pipeline|Write 下游／Core|Write 重疊|Read 下游／Core|結果|
|---|---|---|---|---|
|legacy-final 000|50／56|0|43／48|PASS|
|offwrite-final 110|36／40|0|8／11|PASS|
|only-final 011|8／12|7|43／48|PASS|
|on-final 111|8／12|7|8／11|PASS|

Verilator 5.036，--timing --assert，10 ps。四組共 282 個 rising-edge CSV 樣本，逐列以 fst2vcd 在 #t 更新前取值交叉檢查。每一端自行以 HREADY & HTRANS[1] 接受、先前 pending & HREADY 完成，再對照 HRESP、owner、auth、實際 memwriteD、RamAddr、data、strb 和 A/B 回覆。先結算舊筆，再登記新地址。四組各有 8 筆寫及 8 筆讀，實體 Array 直接核對後再經 AHB Read INCR8 回讀。每組寫 A/B/M 接受各 8、M 完成 8、A/B 回覆各 8、授權 8、實體 RAM 寫 8，無重複、未授權或提前回覆。

~~~text
實測相對 Core 首地址的 Edge，序號 0..7
110  Core A/B   0  5 10 15 20 25 30 35
     M Address  4  9 14 19 24 29 34 39
     RAM/回覆   5 10 15 20 25 30 35 40
111  Core A/B   0  5  6  7  8  9 10 11
     M Address  4  5  6  7  8  9 10 11
     RAM/回覆   5  6  7  8  9 10 11 12
~~~

|Cycle／ps|A/B 接受|M 接受|舊 M 完成、RAM 寫與雙回覆|說明|
|---|---|---|---|---|
|3／75|0|—|—|NONSEQ|
|4／85|—|—|—|CAPTURE_DATA，Pre 1 尚無 grant credit|
|5／95|—|—|—|Pair|
|6／105|—|—|—|Registered MATCH，授權 0|
|7／115|—|0|—|下游首地址|
|8／125|1|1|0|舊 Q a5173200cafe8100，新 D a6183301cbff8201|
|9／135|2|2|1|舊 Q a6183301cbff8201，新 D a7193402cd008302|
|10／145|3|3|2|第三筆完成|
|11–14／155–185|4–7|4–7|3–6|連續重疊|
|15／195|—|—|7|最後一次 ff 寫，無第九筆|

Latency 依 Edge 差，15−7=8，15−3=12，Startup 7−3=4。110 對 111 下游減 28／36，Core 減 28／40。相同時鐘下的單 Burst 結果，不能外推 CPI 或實體時間。

## 回歸、問題與重現

- on-final、offwrite-final、legacy-final、only-final、uncore-final、fallback 均 lint/build/sim RC 0。後兩組為現有 uncore_gate_tb，無有效 Preview，Pipeline OFF/ON 各 61 授權、接受、完成及每側回覆，33 RAM 寫、1 UART 寫，含 SINGLE、byte lane 與 MMIO。十個舊 TB 另作 lint，未逐一執行其壓力案例。
- core-final、off-final、single-final 真 Top lint PASS。3I-1 原 native_fault.vlt 和巨集以歷史 lint.command 重驗 PASS，未執行注入。rv32gc lint PASS。rv32i 首次套用專用 CPU Performance/Dirty Monitor 失敗（rv32i/lint.log RC 1），不存在 priv、bus.dcache 階層。改用一般 Single Top，rv32i、rv64i 無 Bus 與 rv32imc 無 Cache 均 PASS。未關閉 Assertions。成功組無 Verilator %Warning，包括 UNOPTFLAT、LATCH、WIDTH、PINMISSING。非 Verilator 的 cp -n 提示與 RTL 無關。
- verify.py 初版沒有更新 VCD 值表，KeyError，修正版 replay.py 讀取 scalar/vector 後通過。初輪另保留在無 -final 的目錄，加入 Guard assertions 後重建。每個 log 首行為完整命令、末行為 RC。raw 在各組 wave.fst、trace.csv 或 uncore-gate.fst、guard-events.csv。完整指令 codex-prompt.md，完整回覆 codex-summary.md，數據 metrics.json，索引 evidence-index.json，均在 artifacts/ahb-lockstep-write-pipeline/w1-run-001/。
- 重現時從 repo 根目錄把 run.py、extra.py、config_lint.py、replay.py 複製到新的空目錄 D，保留歷史 3H-3／4 與 3I-1 命令來源。勿重跑一次性編輯腳本 edit.py。
~~~bash
python3 "$D/run.py" on-final offwrite-final legacy-final only-final uncore-final core-final off-final single-final
python3 "$D/extra.py" native rv32gc fallback guard_tb output_fork_tb ebu_gate_tb controller_gate_tb burst_output_tb read_pipeline_tb f3a_output_tb f3a_mismatch_tb f3b_error_tb f3c_fault_tb
python3 "$D/config_lint.py" rv32i rv64i rv32imc
python3 "$D/replay.py" .
~~~
- Pending，待審查才進 W2。逐 beat 掃 Address/Data Wait、BUSY、A/B skew、grant 切換、Flush、Reset、控制及資料 mismatch、late raw、兩拍 ERROR、尾拍與合法 Prefix，核對 sticky reason、舊回覆、每次實體 we 與最終 bytes。ram_ahb 的 memwriteD 未另乘 HREADY，Wait 下須特別查重複效果。W3 才做真 CPU 三 workload、CPI、Stall、Total Cycles、實體 STA。Recovery／Rollback 未實作。
## 完整架構與資料流

~~~mermaid
flowchart LR
 subgraph A[Core A]
  CA[D-cache A] --> LA[LSU / ahbcacheinterface A] --> EA[EBU A]
  IA[IFU A] --> EA
 end
 subgraph B[Core B]
  CB[D-cache B] --> LB[LSU / ahbcacheinterface B] --> EB[EBU B]
  IB[IFU B] --> EB
 end
 EA -->|AHB A| GA[Ingress A]
 EB -->|AHB B| GB[Ingress B]
 EA -->|WritePreview A + control| CMP
 EB -->|WritePreview B + control| CMP
 subgraph G[ahb_lockstep_guard]
 GA & GB --> PA[Pair] --> REG[Registered Comparator] --> F1[Burst Context F1]
 CMP[Write Preview Comparator] --> F1
 RD[Read Preview] --> F1
 F1 --> OUT[Output FSM + owner registers]
 OUT -->|fast_claim| PA
 OUT -->|fast_claim| GA & GB
 OUT --> R[Response Barrier / fast_release]
 R --> GA & GB
 end
 GA -->|HREADY / HRESP / HRDATA| EA
 GB -->|HREADY / HRESP / HRDATA| EB
 OUT -->|AHB M| U[Shared Uncore]
 U --> RAM[ram_ahb / physical RAM]
 U --> UART[APB / UART]
 U -->|HREADY / HRESP / HRDATA| R
~~~

### Guard 內部每一個 Write continuation

~~~text
舊 owner_seq ── A/B WAIT_RESPONSE + req_seq 相同 ┐
M DATA + HREADY + OK + RAM + 無既有 fault ──────┴─ write_fast_release → A/B HREADY
                                                        │
兩側 LSUSelect & !IFUSelect & !LSUDisable & LSUHREADY    │
  └→ 73-bit WritePreview={valid, PreHWDATA, BusByteMaskM}│
      + mux 後 Address / Control + next_seq / pair_seq  │
            ↓                                           │
    write_preview_match + F1 continuation_legal          │
    + write_line + !wait_seen + 一筆 outstanding ────────┴→ fast_accept
             │                            │                │
             ↓                            ↓                ↓
    M_HTRANS=SEQ / expected_addr    fast_claim         owner_q.D=匹配新資料
    M_HWDATA / HWSTRB=舊 owner_q    Ingress、Pair+1   edge 後新 Q 驅動下一筆
~~~

**資格與順序。** rv64gc 的 buscachefsm.sv:118–166 由 BeatCount（地址）選字，BeatCountDelayed（資料）決定最後一次 CacheBusAck。首筆 NONSEQ 走 CAPTURE_DATA、OFFER、Pair、MATCH_PENDING、F1、ADDRESS、DATA。SEQ 只在 8-beat cache line、非零 BeatCount 符合地址字索引、SelBusBeat、CacheableOrFlushCacheM、無 Atomic/CMOZero/Flush/Reset 時輸出有效候選。EBU 仍依 ebufsmarb.sv:67–107 仲裁，controllerinput.sv:84 以 Disable 限定 LSUHREADY。資料與遮罩來自 wdreg/HWSTRBReg 的 D 端。預覽不改動原 Q 或計數器。

Guard:70–135 比較 HADDR、HWRITE、HSIZE、HBURST、HPROT、HTRANS、HMASTLOCK、data、mask、next_seq，要求 full-width、全遮罩、A/B 下一序號等於 pair_seq 及 owner_seq+1。Output:73–85,110–144,200–229 對首地址記錄整條 line 對齊、末 byte 無溢位及 RAM 範圍。F1:41–71,85–105 檢查 1 KiB、對齊、無 lock、active、DATA、accepted<8、方向與屬性、expected_addr。只有成功釋放且 accepted=completed+1、無 wait_seen、完全匹配並通過 F1 才在 DATA 送 SEQ。舊 Q 在 edge 前保持。新 Q 只鎖 A 的已比較值，方向、size、prot、burst 沿用 F1 已證相同的值。Ingress:69–95 與 Pair:48–51 既有 fast_claim 將新筆置 WAIT_RESPONSE，next_seq、pair_seq、paired_requests 各增一次。第八筆後 validator 結束，不跨 Burst。

**Fallback 與風險。** 缺有效預覽、不同步或等待時不 claim。已經 stalled 的 BUSY 保持過接受 Edge，由 Saved Path 重新建立新請求。SINGLE、UART、Atomic 不走此快路。有效雙預覽 mismatch 使新 claim 失敗，理由 bits 0–9 依原 Comparator 順序鎖存到 sticky_reason，封鎖 Pair 與後續 dispatch，直至共同 reset。舊回覆不依賴當拍新比較。preview_owner 期間兩側 raw 分別與舊 Q 比較，差異記在 bits 7/8，當拍阻止後續新 claim。晚到的 raw 不驅動 RAM，不能撤銷合法 Prefix，也無法保證偵測共同錯值、保存後 Q 本身損壞或取樣間暫態。未驗證 fault 或恢復。

**Timing。** uncore.sv:195–214 使用延遲選擇，ram_ahb.sv:60–75 的 readyreg 提供已註冊 Ready。新 MATCH 不回饋舊 credit，沒有用當拍 fast_accept 反推其許可。仍需 STA 檢查 Cache word mux→比較→F1/HTRANS、M_HREADY→release→EBU grant→比較、raw→比較→claim。Lint 未報 UNOPTFLAT 只代表本次 elaboration。10 ps 為模擬週期。實體時間=各自 cycles × 實體週期。

**方案 B 保留。** 若 STA 不過，考慮 LSU/EBU 和 Guard 間一個帶 valid、epoch、seq、地址、控制、data、mask 的 Prepare Register，獨立預選下一字。Data i、Address i+1、Prepare i+2 同時運行，消耗 credit 後才替換，Flush/Reset/換 grant 必須失效，發送前重驗 F1。若無法藏入首筆 Saved 空檔，啟動多一拍，理想為 8／13。只鎖當前 BeatCount 無法持續補滿，每兩拍一筆將變 15 拍下游。若來源無法穩定才評估 C 的整行 snapshot。兩者均未實作。
## 修改清單

|路徑|原因|
|---|---|
|src/ebu/ahbcacheinterface.sv:49,119–130|匯出 Preview、Read-only 歸零|
|src/lsu/lsu.sv:77,374,386,406；src/ifu/ifu.sv:306|LSU 連線，No-cache/無 Bus 歸零，IFU 空接|
|src/ebu/ebu.sv:49–50,125–126|在 LSU grant 生效時傳送，未變更仲裁|
|src/wally/wallypipelinedcore.sv:40,148,234,268,275；src/wally/wallypipelinedsoc.sv:93；src/wally/wallylockstepsoc.sv:30,89,121–137|Core 引線、Single 空接、雙核獨立插入 Guard|
|src/ebu/ahb_lockstep_guard.sv；src/ebu/ahb_lockstep_burst_context.sv；src/ebu/ahb_lockstep_output.sv|完整比較、sticky reason、F1、Owner 更新與 Assertions|
|testbench/testbench.sv:731–733|CVW_WRITE_PIPELINE opt-in|
|tests/ahb_lockstep/write_pipeline_tb.sv|新增雙 Controller + EBU + 實體 Uncore 測試|
|tests/ahb_lockstep/uncore_gate_tb.sv|新增 WRITE_PIPE 開關及無預覽 fallback|
|tests/ahb_lockstep/ 下的 burst_output_tb.sv、controller_gate_tb.sv、ebu_gate_tb.sv、f3a_mismatch_tb.sv、f3a_output_tb.sv、f3b_error_tb.sv、f3c_fault_tb.sv、guard_tb.sv、output_fork_tb.sv、read_pipeline_tb.sv|對舊實例補明確 tie-off，原檢查保留|
|docs/ahb-dual-core-write-pipeline-w1.md、docs/meeting-progress-log.md、artifacts/ahb-lockstep-write-pipeline/w1-run-001/|新增報告、追加 Meeting、保存本輪證據|

無修改 cache、cachefsm、buscachefsm、ebufsmarb、Ingress、Pair、原本 Registered Comparator、Uncore、CPU 五級、Configuration 或 Native Fault Harness。

## 證據快速入口

[完整指令](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/codex-prompt.md) · [回覆與摘要](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/codex-summary.md) · [索引](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/evidence-index.json) · [實測時序](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/timing-diagram.svg) · [前三筆](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/first-three.csv) · [Owner Ledger](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/owner-ledger.csv) · [RAM Ledger](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/physical-writes.csv)

audit.py 另查四組所有 Write Owner 的等待資料、SEQ 預覽穩定性與啟用組的 Context 計數、預期地址、最後一筆 IDLE。check/ 重播產物逐 Byte 與原件相同。這些結果限於本輪 No-Fault 輸入。

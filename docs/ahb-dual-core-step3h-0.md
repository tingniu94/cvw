# Step 3H-0 — AHB Guard Pipeline Overlap Architecture Audit

2026-12-07。依 2026-11-26 Meeting 的順序，先審查 F2b 的序列化成本。基準是 `ahb-lockstep-step3`、HEAD `5ba71a8b7`。初始 tracked diff 僅有個人 `tests/riscof/config.ini` 的一行，初始 `git diff --check` 通過。完整前置 Git 指令、回傳碼、Verilator 5.036、Python 3.12.3、RISC-V GCC 15.2.0 見 [preflight.log](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/preflight.log)。原有未追蹤 RTL、artifacts、backups、手動 INI 保留。此次變更範圍是文件與被動證據；F2b **NOT_MET**，`full_F2_acceptance_complete=false`。

## 現有 Guard 與序列化原因

```mermaid
flowchart LR
    A["Core A / EBU"] -->|"A_* address + write data"| IA["Ingress A"]
    B["Core B / EBU"] -->|"B_* address + write data"| IB["Ingress B"]
    IA -->|"saved request + ordinal"| P["Pair / ordinal alignment"]
    IB -->|"saved request + ordinal"| P
    P --> C["Registered Comparator"]
    C -->|"saved MATCH"| V["F1 Burst Context"]
    V -->|"authorized_dispatch"| O["Output / 單一 owner"]
    O -->|"M_* address + write data"| U["唯一 Shared Uncore"]
    U -->|"M_HREADY / M_HRDATA / M_HRESP"| O
    O -->|"registered response / A+B barrier"| IA
    O -->|"registered response / A+B barrier"| IB
    IA -->|"A_HREADY / A_HRDATA / A_HRESP"| A
    IB -->|"B_HREADY / B_HRDATA / B_HRESP"| B
```

- Top 的 `core`、`core_b` 走各自 Bus，唯一 `lockstep_guard` 連唯一 `uncoregen.uncore`。Wrapper 同 Clock、Reset、Interrupt、MTIME 與 P，`rv64gc BURST_EN=1`。原始 EBU 在 IFU／LSU 間仲裁，Address Control 依選擇輸出，Write Data/Strobe 由 LSU 驅動。它把 HREADY 經 `controllerinput` 的 Disable 邏輯送回各 FSM，HRESP 目前忽略。Single 正式 Top 含既有 `ahb_shared_guard` pass-through。 [wallylockstepsoc.sv:104](../src/wally/wallylockstepsoc.sv#L104) · [wallylockstepsoc.sv:132](../src/wally/wallylockstepsoc.sv#L132) · [wallylockstepsoc.sv:153](../src/wally/wallylockstepsoc.sv#L153) · [ebu.sv:55](../src/ebu/ebu.sv#L55) · [ebu.sv:100](../src/ebu/ebu.sv#L100) · [controllerinput.sv:83](../src/ebu/controllerinput.sv#L83) · [config.vh:203](../config/rv64gc/config.vh#L203)
- **Output 的兩個事件在邏輯上互斥。** `address_phase = HRESETn && state==ADDRESS`，`data_phase = HRESETn && state==DATA`；`down_accept`／`down_complete` 再各自 AND `M_HREADY`。M_HREADY=0 時皆為 0，為 1 時最多一個為 1。地址及寫入 Data 共用 `owner_*`；FSM 依序 `EMPTY → ADDRESS → DATA → RESPONSE → RELEASE → EMPTY`。未滿八筆的 INCR8 用 `busy_gap` 維持 Burst，而 `BUSY` 無新 Address Owner。 [ahb_lockstep_output.sv:40](../src/ebu/ahb_lockstep_output.sv#L40) · [ahb_lockstep_output.sv:77](../src/ebu/ahb_lockstep_output.sv#L77) · [ahb_lockstep_output.sv:102](../src/ebu/ahb_lockstep_output.sv#L102) · [ahb_lockstep_output.sv:122](../src/ebu/ahb_lockstep_output.sv#L122)
- **F1 Validator 另有單一 Phase 契約。** `cmd_ready` 只在 `READY`，而 Output 的 `consumer_ready` 還要求 `EMPTY && gate_fault==0 && M_HREADY`。`events[8]` 分別要求 Acceptance 在 `ADDRESS`、Completion 在 `DATA`。強行同拍觸發至少一個違規，且兩路 Counter 更新各以互斥的舊 Phase 判定。現有 Burst 最後的 `down_complete` 清 `burst_active`；新 NONSEQ 隨後用同一組 Context Counter 初始化，因此不能同拍直接覆寫。 [ahb_lockstep_burst_context.sv:27](../src/ebu/ahb_lockstep_burst_context.sv#L27) · [ahb_lockstep_burst_context.sv:46](../src/ebu/ahb_lockstep_burst_context.sv#L46) · [ahb_lockstep_burst_context.sv:56](../src/ebu/ahb_lockstep_burst_context.sv#L56) · [ahb_lockstep_burst_context.sv:76](../src/ebu/ahb_lockstep_burst_context.sv#L76) · [ahb_lockstep_output.sv:54](../src/ebu/ahb_lockstep_output.sv#L54)
- **Ingress Credit 決定下一筆何時存在。** 每側有一個 Pending Slot。HREADY 只給 `EMPTY`、`RELEASE_OK`、`ERROR_2`。有 `HTRANS[1]` 才接受，存 `req_*` 並增加 `next_seq`；Read 直接 `OFFER`，Write 先用一拍 `CAPTURE_DATA` 取得舊 Address 的 `HWDATA/HWSTRB`。Pair 兩側 `req_valid` 才成立，沒有另外的 Payload FIFO。Handoff 後各側進 `WAIT_RESPONSE`，不能因為 Request 已交出就發下一個 Credit。 `RELEASE_OK` 同拍可完成舊 Data 和接受新 Address，這正是上游能 Overlap 的原因。 [ahb_lockstep_ingress.sv:48](../src/ebu/ahb_lockstep_ingress.sv#L48) · [ahb_lockstep_ingress.sv:72](../src/ebu/ahb_lockstep_ingress.sv#L72) · [ahb_lockstep_pair.sv:20](../src/ebu/ahb_lockstep_pair.sv#L20) · [ahb_lockstep_dual_ingress.sv:71](../src/ebu/ahb_lockstep_dual_ingress.sv#L71)
- **Comparator、Output 與 Barrier 的逐拍成本。** `reasons` 比對 Ordinal、有效位、七項 Address/Control、以及兩側都是 Write 時的 Data/Strobe。Pair Edge 存 Payload 與結果，下一 Edge 才可能以 `match_valid && match_ready` 授權；Output 再用一拍才進 ADDRESS。舊 Data 完成時 Output 存 `rsp_rdata/rsp_resp`；下一 Edge `A_rsp_valid=B_rsp_valid=response_pending&&A_rsp_ready&&B_rsp_ready` 同時 Capture；再下一 Edge 才見兩側 HREADY 完成。ERROR 另外用 `ERROR_1`／`ERROR_2`。Guard 的 `A_complete/B_complete` 以該側 Pending 與 HREADY 定義。 [ahb_lockstep_compare.sv:66](../src/ebu/ahb_lockstep_compare.sv#L66) · [ahb_lockstep_compare.sv:118](../src/ebu/ahb_lockstep_compare.sv#L118) · [ahb_lockstep_output.sv:106](../src/ebu/ahb_lockstep_output.sv#L106) · [ahb_lockstep_output.sv:134](../src/ebu/ahb_lockstep_output.sv#L134) · [ahb_lockstep_guard.sv:65](../src/ebu/ahb_lockstep_guard.sv#L65)
- **FIFO 只延長已存在的 Queue。** 對相鄰兩筆，現有因果鏈是 `old down_complete < old A/B_complete <= each next upstream accept < next Pair < next authorization < next down_accept`；不移除這個依賴，Output 端無法取得 Overlap 所需的第二個已授權命令。若只移除 F1 阻擋，也無法讓下一次 Pair 提前。F2b 歷史審查與本輪獨立重播都支持這個結論。 [3F F2/F2b](ahb-dual-core-step3f-f2.md) · [F2b 因果重播](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/f2b-replay/summary.json)

## Rising Edge 實測

第一個 RAM Read INCR8 的 Beat 0、1 位址分別為 `0x80000000`、`0x80000008`。表格以 Edge 前訊號決定握手，State 也是 Edge 前值。FST 同時間點的 NBA 結果可能已顯示下一 State。Single 使用 ROI Cycle 0（230 ps）接 Beat 0 NONSEQ，Cycle 1（240 ps）完成 Beat 0 且接 Beat 1 SEQ，Cycle 2（250 ps）完成 Beat 1 且接 Beat 2。其前兩筆 HRDATA 依序為 `0x4201418141014081`、`0x4401438143014281`。

| Dual Cycle / ps | Output | A/B 上游 Address / Data 事件 | Pair / MATCH / Auth | 下游 Address / Data 事件 | Response |
|---|---|---|---|---|---|
| 0 / 230 | EMPTY | 同接 NONSEQ 0 | — | IDLE | — |
| 1 / 240 | EMPTY | SEQ 1 可見，Credit=0 | Pair 0 | IDLE | — |
| 2 / 250 | EMPTY | SEQ 1 未接受 | MATCH / Auth 0 | IDLE | — |
| 3 / 260 | ADDRESS | SEQ 1 未接受 | — | 接 NONSEQ 0 | — |
| 4 / 270 | DATA | Credit=0 | — | BUSY，完成 0 | Output 保存 0 |
| 5 / 280 | RESPONSE | Credit=0 | — | BUSY | A/B Capture 0 |
| 6 / 290 | RELEASE | 同完成 0、同接 SEQ 1 | — | BUSY | A/B 交付 0 |
| 7 / 300 | EMPTY | SEQ 2 可見，Credit=0 | Pair 1 | BUSY | — |
| 8 / 310 | EMPTY | SEQ 2 未接受 | MATCH / Auth 1 | BUSY | — |
| 9 / 320 | ADDRESS | SEQ 2 未接受 | — | 接 SEQ 1 | — |
| 10 / 330 | DATA | Credit=0 | — | BUSY，完成 1 | Output 保存 1 |
| 11 / 340 | RESPONSE | Credit=0 | — | BUSY | A/B Capture 1 |
| 12 / 350 | RELEASE | 同完成 1、同接 SEQ 2 | — | BUSY | A/B 交付 1 |

兩筆 A/B 上游完成各與同一 Owner 的 M_HRDATA 相等。對這筆 Zero-wait Read，Dual 下游每兩次 Address Acceptance 相隔 6 Cycles，末筆 Data 再加 1 Cycle，即 7×6+1=43；上游每 Beat 6 Cycles，所以首筆上游 Accept 到最後 Complete 為 8×6=48。兩輪 FST 解碼各與其 Raw CSV 核對，不從 FST 的 Edge 後 State 推測事件。完整表包含三條 Bus 的 HADDR、HREADY、HTRANS、HRESP、HRDATA 等數值。歷史資料路徑與本輪結果見下節。

## Step 3H-1 候選架構

暫以同步合法 RAM Read INCR8 為範圍，在同一完整 Guard 內保留既有 Registered Path，再增加經完整 Address/Control 比對與 Validator 授權的直接 Read 路徑。第一個 NONSEQ 可用原 Saved MATCH 路徑啟動，已接受且對齊的 Read Owner 才能進 Fast Path。用 Guard 參數限制經驗證的 RAM Range；現有 rv64gc RAM Base 為 `0x80000000`、Range mask 為 `0x07ffffff`，並需確認完整八筆 Address 在同一 RAM Region。 [config.vh:168](../config/rv64gc/config.vh#L168) · [uncore.sv:98](../src/uncore/uncore.sv#L98) · [ram_ahb.sv:54](../src/uncore/ram_ahb.sv#L54)

```mermaid
flowchart LR
    AB["Core A/B AHB"] -->|"live address/control + next ordinal"| Q["Look-ahead compare / 完整 Read 比對"]
    AB -->|"實際 upstream acceptance / 已保存 Write data"| I["A/B ingress ownership + fallback slots"]
    I --> C["Pair / Registered Comparator"]
    Q -->|"候選，尚未接受"| V["共用 Burst Policy / context"]
    C -->|"saved MATCH"| V
    V -->|"已授權的 Address 控制"| AS["Address Slot / hold / bypass"]
    AS -->|"AHB address/control"| U["唯一 Shared Uncore"]
    AS -->|"accept 才移交"| D["Data Owner / epoch, seq, context"]
    D -->|"舊 owner 的 HWDATA/HWSTRB"| U
    U -->|"舊 owner 的 response"| R["雙側 Owner/Credit Gate / response hold"]
    D -->|"ownership"| R
    I -->|"paired old owner + 各側可接下一筆"| R
    R -->|"分側 HREADY/HRDATA/HRESP"| AB
```

### Read 的握手與 Wait

1. **Credit 先於本拍新 Address 比對決定。** 快速成功釋放由已註冊的舊 Data Owner、兩側對應的 Pending/預留容量、Reset、已登記的 Fault、`M_HREADY` 與舊 Owner 的無 ERROR 結果決定。兩側下一地址有空間是必要條件。禁止以本拍 `A/B_HTRANS`、候選 MATCH、即時新 Mismatch 或當拍 Address 選擇反饋到本拍 Credit。Send OK 只表示舊合法 Read 完成。若下一筆因 Skew、Policy 或 Mismatch 無法 Dispatch，已發 Credit 的每側有效 Address 仍須被記錄，進 fallback 或故障隔離。
2. **候選與握手。** Live Address 是暫時的比較輸入。兩側均有有效 transfer、相同預期 ordinal、相同 `HADDR/HWRITE/HSIZE/HBURST/HPROT/HTRANS/HMASTLOCK`、合法同一 RAM Read、現有 Context 允許、兩側本拍都確實可接受且無 Stall Hold 時，才向 M 輸出有效 Address。邏輯上的 MATCH 與 Policy 在同一 Edge 前完成；Read 的 `HWDATA/HWSTRB` 不是 request payload。只有 Edge 上的實際 Events 更新 A/B accepted、down accepted 及 ordinal。直接命中時標記已 Dispatch，禁止把同一 upstream capture 再送 Registered Comparator；每個 Owner 只記一次授權。全程保持完整比較與 Validator；X/Z 或無法確定的資格在可觀測模型中不授權，需以四值模擬或相應驗證另行確認。
3. **Wait 的最小安全處理。** 第一階段只用 bypass 在已知可成交的 RAM Cycle；合法 RAM data-phase HREADY 低時，送並鎖住 BUSY（Burst 未滿）或 IDLE（Burst 末），整組 Address/Control 持續到第一次 HREADY 重新為 1 的取樣 Edge。該 Edge 可釋放舊 Response，任何合法上游新 Address 進 fallback slot，下一拍以後再走保存的路徑。不得因 Ready 當拍恢復就改掉已鎖住的 BUSY/IDLE。已註冊的有效 Address Slot 自身也必須連同 Control 持續到 Accept；正常 Wait 不可撤掉該 Owner。保守 Wait 可能插泡，Zero-wait 目標保持七次。更進一步讓 Wait 仍達 Overlap，需要證明 stall 前已有經授權且可鎖定的 Address，以及 Skew/Fault 時不會把它錯配給上游。
4. **Skew 與無效 transfer。** A/B 任一側尚無對應新有效 Address，不向 M 送新 Transfer；舊共同 Owner 可照常正確釋放。先接受的一側保留自己的序號與 Payload，待另一側到齊才依序比較。兩側都在 BUSY/IDLE 時不建立 Owner；固定 Burst 內合法 BUSY 保留預期下一 SEQ；在 Burst 尚未完成時觀察到確定的不合法中止或錯序，維持 F1 policy reject/fault。測試需區分暫時 skew 與兩側真正有效 Payload 不同。Fallback 的 `CAPTURE_DATA` 仍以各自實際接受的 Write Address 關聯。
5. **ERROR、Fault 與 Reset。** Ready=0 的 ERROR 第一拍不得釋放成功；以舊 Data Owner 保存錯誤並抑制新 bypass，第二拍完成後走既有雙側 ERROR 兩階段，取消尚未接受的後續候選。若 ERROR_2 釋放時仍實際握手接到有效的上游地址（例如原 EBU 忽略 HRESP），須紀錄並隔離這筆接受事件，不能讓它 Dispatch。正常 RAM `HRESPRam=0`；含 ERROR 的定向測試使用符合兩階段回覆的 Slave。若新的 Mismatch 同拍發生，讓已完成的舊合法 Owner 依原結果 Drain，阻擋新 M transfer，記錄上游已接受但隔離的 ordinal。已授權且因一般 Stall 持有的獨立 Address 由既定 AHB 握手處理，不能移交給別的 Owner。共同 Reset 清候選、Address/Data/Response Slots、計數和 Epoch 下的 Pending，Reset 邊界分開記錄 abort/cancel，禁止跨 Epoch 洩漏 Response。同一 Edge 的 ERROR 與正常 Wait 必須可區分。
6. **Ready Loop 與 Critical Path。** 原 `busfsm`、`buscachefsm` 可能由 HREADY 組合產生 NONSEQ，`ebufsmarb` 的選擇亦會讀 HREADY；因此「等新 MATCH 才放 A/B HREADY」會使商業化實作面臨組合迴路，實際原 RTL 已有該相依。RAM HREADY 來自 `readyreg`，Uncore HREADY 用 HREADY-enable 的 delayed select；現行 `USE_SRAM=0` 的 RAM HRDATA 以 `ram1p1rwbe` 的 registered address 選資料，必須保留此資料相位隔離。Fast Path 不延伸至 APB、外部 bus 或其他 Slave，尤其 `uncore.sv:197` 的 APB HRESP 選擇用當前 `HSELBRIDGE`，目前 `ahbapbbridge` 的 HRESP 固定為 0，因此該項預期在現行 Elaboration 可常數化，其他實作需重新檢查。Read bypass 只從「舊 Owner 為 RAM」的已獨立證明結果或具等價隔離的 RAM-side Response 取用，仍需對頂層實際 netlist 跑 SCC、Lint 和 STA。若共用 M_HRESP 無法消除回授，需先證明 RAM-only response isolation 的等價性或禁用 bypass。關鍵路徑至少評估 RAM data/ready → Core/EBU → A/B Address 比對與 Validator → RAM Address/Decode setup，以及 HRDATA → A/B Cache。預先登錄 Context、Range Window、等待 Hold 和各側 Credit Capacity 可減少同拍運算。若時序不過，盲目加一層 Register 可能恢復泡泡，須重做架構審查。 [busfsm.sv:63](../src/ebu/busfsm.sv#L63) · [busfsm.sv:86](../src/ebu/busfsm.sv#L86) · [buscachefsm.sv:119](../src/ebu/buscachefsm.sv#L119) · [buscachefsm.sv:140](../src/ebu/buscachefsm.sv#L140) · [ebufsmarb.sv:69](../src/ebu/ebufsmarb.sv#L69) · [uncore.sv:190](../src/uncore/uncore.sv#L190) · [ram_ahb.sv:63](../src/uncore/ram_ahb.sv#L63) · [ram1p1rwbe.sv:111](../src/generic/mem/ram1p1rwbe.sv#L111) · [ahbapbbridge.sv:104](../src/uncore/ahbapbbridge.sv#L104)

### Address、Data、Response 與 Boundary

- Address Slot 保存本拍候選或已授權且需維持的 `{epoch, seq, context_id, beat_index, address/control}`。只有握手後寫 Data Owner。Data Owner 另外保存 Write Payload 與 Strobe；New Address 的 HWRITE 不可改變舊 Data 的語意。Response Owner 來自完成中的 **舊** Data Owner，`{epoch, seq, HRDATA, HRESP}` 用於兩側核對與必要保存。Fast Path 同拍交付兩側，本拍不能交付時只存一次，保留雙側消費狀態直到交付或共同 Reset。
- 同拍以 Edge 前狀態先計算 Complete 舊 Data，再計算 Accept 新 Address，一次寫 next state。僅 Complete 時 Data Slot 清空，僅 Accept 時載入新 Owner，兩者都有時 Response 讀舊 Owner、Data Slot 替換成新 Owner，兩者皆無時保持。若同拍授權／接受同一筆新 Read，這兩個事件都必須可觀測且不得重登。
- 每個 Epoch 跟蹤 Authorized、Accepted、Completed、各側 Delivered 與 Cancelled。正常 Drain 時同一 Owner 各一次，所有計數相等。In-flight 的 `Accepted − Completed` 等於 Data Slot occupancy（在共同 Reset 結算 abort）。`Authorized − Accepted` 對應未接受的已授權 Address 和已取消的授權。 `Completed − Delivered_A/B` 各對應仍欠該側的 Response。上游各側 `accepted` 另外含已排隊及 fail-closed 隔離 Owner。隔離、ERROR 與 Reset 取消另記，不能靠補記成功使帳平。
- Burst Context 保存 Size、Direction、Prot、下一預期地址、Boundary Check、Accepted/Completed 統計；維持 F1 alignment、lock、合法類型、固定長度、SEQ 遞增及 1 KiB 檢查。最後一個 SEQ 的 Data Owner 帶舊 context_id；若同 Edge 新 NONSEQ 被接受，以舊 Context 完成第八筆，並以新 Context 接第一筆。可用 Address 與 Data 的獨立 Context ID 加 Boundary next-state，必要時用兩個 Context Descriptor。不得以一條 `burst_active` 的更新順序覆寫舊計數。初版可在 Boundary 回到保存路徑，必須用完整 Guard 定向測試確保不混錯，並把 Boundary overlap 另列觀測值。
- 兩側收到相同的 Owner、HRDATA、HRESP；Response Fast Path 以舊 Owner/credit 為資格。若 Capacity 或 Owner 對不上，兩側均不得取用 fast response；保存舊回覆待應答或按 fail-closed 規則處置。這仍保留雙側 Barrier 的語意，只消除正常條件下的 middle capture/release 延遲。

### 預期 Cycle Diagram（設計目標）

```text
Edge                  E0       E1        E2       ...  E7        E8
M 地址接受            B0(N)    B1(S)     B2(S)    ...  B7(S)     —
M 舊資料完成          —        B0        B1       ...  B6        B7
A/B 舊回覆交付        —        B0        B1       ...  B6        B7
A/B 新地址接受        B0*      B1        B2       ...  B7        —
Data Owner after Edge B0       B1        B2       ...  B7        empty
```

`B0*` 在採用 Registered Startup 時已於 E0 前接受，E0 只記錄 M Address；不重收 B0。B1 到 B7 都須在本拍 Address/Control traversal 完成匹配，並與舊 Read Completion 同 Edge。目標為 E0 至 E8 共 8 Cycle Latency、7 次 Burst 內 Overlap，沒有把 Wait、初始化或新舊 Burst 邊界計入七次。相對實測 Downstream 43 Cycles，理想下游節省 35 Cycles；首筆若保留現行 3-cycle downstream 啟動，A/B 理想約 11 Cycles。這是條件推導，Hello 的 CPI/Sys Cycles 需另測，UART Polling 次數可隨匯流排時序改變。

### Write 的授權限制

AHB 的下一筆 Write Address 可以與舊 Write Data 同週期出現；下一筆 Write 的 HWDATA/HWSTRB 只在該 Address 接受後的 Data Phase 有意義。Non-posted 情況，舊 Write 必須等真正下游結果才釋放 upstream ready。此 Edge 才接下一 Write Address，下一 Write 的完整 Payload 尚不存在，無法在同一 Edge 允許該 Write 到 M Address。後端已另有預先授權的 Write 並不能解開連續上游 Write 的因果鏈。初版保留 Write 的 Capture、完整比較、Serialized Dispatch、非 Posted Response；Read→Write、Write→Read 須測試 mux 與 owner 關聯。可提供雙側完整 Payload 提前送出的新介面，或改為 Posted buffering／延後 Side Effect 的新協議，但都改變現有契約，可能改寫 Error／可見順序，且提前送出未授權 Write 明確禁止。已完成的合法寫入仍有永久 Side Effect，Reset／Fault 不會自動 Rollback。Hello 有 UART Write，沒有外部 Write INCR8 樣本。

| 方案 | 可得效益 | 成本與限制 |
|---|---|---|
| 保守序列化 | 已知 Owner、安全路徑、原有時序 | 0 下游 Overlap，Read INCR8 實測 43／48 |
| RAM Read Fast Path | 有機會達到 7 次內部 Overlap，保留非 Posted Write | 增加 live compare、atomic credit、fallback 與時序驗證，首筆與 Wait/Boundary 可有泡泡 |
| 完整 Pipeline 重構 | 獨立 slots、更多通用 Read/Boundary Overlap、對多種 Wait 更有彈性 | 多 Context/Response Queue、全套所有權驗證；現有契約下連續 Write 仍受 Payload 時點限制 |

### 預計修改面

名稱中標記「提案」的 Port/Signal 尚未存在。

| 檔案 | 既有介面／提案 |
|---|---|
| `src/ebu/ahb_lockstep_ingress.sv`、`ahb_lockstep_dual_ingress.sv` | 既有 `req_valid/req_ready`、`rsp_valid/rsp_ready`、`next_seq`。提案加入各側 `fast_release`、`fast_claim`、舊 Owner Tag/Capacity 與可被直接授權的 `next_seq`，並同步 Capture 未 bypass 的已接受 Address。 |
| `src/ebu/ahb_lockstep_compare.sv`、`ahb_lockstep_pair.sv` | 保留 Saved Payload 握手；提案共用 metadata equality 與 Ordinal 規則，對 bypass 新增 `preview_match` 和 `preview_reason`。Pair 的 Ordinal/計數在 fast claim Edge 推進一次，或改由共享發號帳本驅動。 |
| `src/ebu/ahb_lockstep_burst_context.sv` | 原 `cmd_* / down_accept / down_complete`；提案提供純組合 policy qualify 與獨立 Address/Data event tags，處理同拍事件與雙 Context 時序。 |
| `src/ebu/ahb_lockstep_output.sv`、`ahb_lockstep_guard.sv` | 原 `owner_seq` 是單一 Output Owner；提案拆 `address_owner_seq`、`data_owner_seq`、`response_owner_seq` 與各 valid，提供 Fast Path/Fallback arbitration 與 debug event 對映。單一 `owner_seq` 不足以供新版 scoreboard 逐階段核對。 |
| `src/wally/wallylockstepsoc.sv` | 可僅接 Guard 的 opt-in 參數與 P 的 RAM Range；維持 Top AHB Port、原始 Core/Cache/IFU/LSU/EBU/Uncore。若結構隔離需修改原 Uncore 介面，需重新評估 scope 與效益。 |
| `tests/ahb_lockstep/`、`testbench/common/cpu_performance.svh` | 加完整 Guard directed driver、逐 Owner scoreboard、Assertions 與被動 trace；既有 F1/F2/F3c 門檻持續執行。先用 synthetic A/B 經完整 Guard 與受控 RAM 驗證，再跑真正 RAM/Uncore、雙 Core Hello 與原 ROI。 |

## Step 3H-1 驗收

| 測項 | PASS 條件 |
|---|---|
| 同步合法 Zero-wait RAM Read INCR8 | 完整 Guard 上八個連續 M Address Acceptance，NONSEQ + 7 SEQ，8 筆正確 Data Completion，第一 Accept 到最後 Complete=8 Cycles，**恰有 7 次 Burst 內同拍舊 Data Complete／新 Address Accept**，A/B 每筆回覆一致。單獨餵 Backend MATCH 或只計上游 Overlap 不構成證據。 |
| 不同 Wait 與 Skew | 每 Beat Wait 向量至少覆蓋零、1、多拍及最後一拍，例如 `[0,1,3,0,2,4,0,1]`。測 A 先、B 先、同拍、先接受一側後再到齊。監督持有 Address Control、Data/Strobe、舊 Owner、Response、每側 Credit 與 Drain；在公平 Ready 與同 Ordinal 最終到齊時兩側有限週期完成。 |
| BUSY / IDLE / NONSEQ / SEQ | 合法 BUSY 不新增 Owner/計數，IDLE 在 Burst 外不產生 transfer，合法 NONSEQ/SEQ 維持 Burst 與位址。配對完成後的非法類型、對齊、1 KiB 越界或錯序要拒絕。 |
| Back-to-back / Boundary | 兩個 8-beat RAM Read，各自七次內部 Overlap，逐 Owner 不錯配。若實作開啟 Boundary bypass，測舊最後 SEQ Data 與新 NONSEQ 同 Edge 且 context_id 相異；若選保守 Boundary，驗證單元仍須直接覆蓋該同拍 next-state，實機實測獨立報告 Boundary Bubble/Overlap。含 Zero-wait、最後 Data stall、不同 HSIZE/HPROT 與下一筆 Write fallback。 |
| Mismatch / Fault | 在第一／中間／最後 Beat 注入上游 TB Address/Control Mismatch，包含舊 Read Data 正在完成時。新 Owner 的 M 授權、接受、Write Effect 全為零；舊已接受的合法 Owner 回覆恰一次或依 Reset 記錄取消。兩側相同但非法的 Metadata 要由 Validator 阻擋。 |
| Write Regression | SINGLE／INCR8、兩側 Skew、各 Byte Lane、Data 或 Strobe Mismatch、Read/Write 交界、UART 與實際 RAM byte effect。每筆 HWDATA/HWSTRB 對正確已接受的 Address Owner，完整比較前 downstream transfer 與 Side Effect 皆 0，合法 Write 每筆完成一次。 |
| HRESP / Reset | ERROR 第 1/2 拍、同時看到新有效 Address、上游兩階段 ERROR 與共用 Reset；在 candidate、Address Stall、Data Stall、Response Pending 等位置 Reset。不得用錯誤回覆發成功 Credit；不得有 Epoch 間 Response 或立即復活的舊候選。 |
| Assertions / Conservation | `accept -> prior_or_same_edge_auth && equal && policy_legal`。Fast Accept 必須有對應 A/B upstream acceptance。每側 `complete -> pending_owner && correct_response`。每個 `(epoch,seq)` 最多一次 auth/accept/complete/各側 delivery；寫入 side effect 需對應已授權的舊 Data Owner。Set conservation、順序、非 ERROR stall 穩定性、Reset abort、無 orphan/duplicate、兩條路徑的 mux 選擇互斥均須通過。既有與舊單一 Phase 互斥假設綁定的 Assertions，應改成逐 Owner 的等價安全檢查並保留故障案例。 |
| SoC / 工具 | 原 Single 與 Dual Hello 的 UART、tohost、排空、逐 Owner 檢查、既有 Regression 全過。A/B Retirement Stream 對齊；可觀測的真 Core RAM Read INCR8 另報 Overlap 與延遲；實際 Elaboration 無 ready loop，Fast Path 所有路徑滿足選定實體 Clock Constraint。 |

任一安全 Assertion、Owner 帳本、Zero-wait 連續傳輸或七次內部 Overlap 未通過，3H-1 即 FAIL。若 RAM Response 來源隔離、EBU Ready 相依、STA、Skew Capture 或 ERROR/Reset 策略未能成立，保留 F2b NOT_MET 與既有安全路徑。需確認的架構取捨為 RAM Response 隔離方式、Boundary bypass 是否納入初版、Hold 中的持有規則、Fault 隔離如何讀出，以及在 Zero-wait 與實體 Clock Constraint 間是否需改成經驗證的雙 Context 前置方案。Write Pipeline、Recovery、Rollback、Real-Core Fault Injection 不屬本輪。

## Regression 與歷史交叉核對

- F1 五組通過，共 103 個計數案例。測試包括 RV64、RV32、explicit32、Legacy、已 MATCH 但 Validator 阻擋。F2 三寬度各 37 筆合法 Owner 完成，另各 2 次 Policy Reject。每寬度 BUSY 276、Address Stall 31、Data Stall 51、上游 Overlap 2、下游 Overlap 0、Beat Latency 1～5。 [F1 Summary](../artifacts/ahb-lockstep-step3h/3h0-f1-run-001/summary.json) · [F2 Summary](../artifacts/ahb-lockstep-step3h/3h0-f2-run-001/summary.json) · [F2 Replay](../artifacts/ahb-lockstep-step3h/3h0-f2-run-001/replay-summary.json)
- 本輪 F2b 因果重播在每寬度核對 35 條同 Epoch 相鄰 Owner 鏈，舊 Data 完成至下一 Pair 至少 3 Cycles，重現架構阻礙。F2 RV64 的首兩個 Write Owner 顯示舊下游 Accept 10、Complete 11、雙側 Capture 12、雙側 Complete 13，下一筆 B/A Accept 各在 14/16，Pair 18、授權 19、M Accept 20。歷史 2026-11-23 的 RV64 FST 對應舊 Address 105ps、Data 115ps、Response Capture 125ps、A/B Complete 135ps、B/A 新 Accept 145/165ps、Pair 185ps、Auth 195ps、Accept 205ps，顯示同一相依關係。 [本輪 RV64 FST](../artifacts/ahb-lockstep-step3h/3h0-f2-run-001/rv64/burst-output.fst) · [歷史 F2b Waveform](../artifacts/ahb-lockstep-step3f/f2b-run-001/waveform-first-two-owners.png) · [本輪 FST 重播](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/f2-wave/summary.json) · [歷史 FST 重播](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/historic-f2-wave/summary.json)
- 既有 F3c synthetic driver 驗收 248/248 符合預期，208 個 Exit 0、40 個預期非零（Exit 1/2/3/4 分別 1/26/7/6）。保留設定拒絕、未注入、無效果及 Watchdog 的原始訊息，僅驗收器依既有預期分類。已保存 221 份 FST，含有啟用波形的正常與預期負向模擬。既有 Runner 依 Source／幅寬／Verilator 及 Binary SHA256 重用 F3c Build；各案例的 `environment.json` 指向其 Build 證據，不把快取命中算成本輪重新編譯。 [F3c Matrix](../artifacts/ahb-lockstep-step3h/3h0-f3c-run-001/summary.json) · [F3c 歷史紀錄](ahb-dual-core-step3f-f3c.md)
- 補跑歷史 F2b 使用的 Step 3E `run_guard.py`，含其巢狀 3D、3C、3B，驗收 Exit 0。這組涵蓋原 SINGLE 路徑與 Response Fork，INCR8 由 F2 另測。 [Step 3E Summary](../artifacts/ahb-lockstep-step3h/3h0-guard-run-001/summary.json)
- 3G-1 確認原 Uncore 的 RAM/APB 與物理 Write Effects、3G-2 已實測真雙 Core Hello，3G-3 已以同一 Frozen Inputs 與共同退休 tohost/Drain ROI 比較。這次沿用該入口。 [3G-1](ahb-dual-core-step3g-1.md) · [3G-2](ahb-dual-core-step3g-2.md) · [3G-3](ahb-dual-core-step3g-3.md)

## 本輪 3G-3 Baseline 實測

`3h0-baseline-run-001` 在 Dual Build 中因執行服務重啟中斷，保留完整已產生檔案與 Single Simulation，無可用的 Runner 結束碼。正式 `3h0-baseline-run-002` 使用既有 Runner 從頭重跑，Lint、Build、Simulation、Replay、Waveform Crosscheck 均 Exit 0。使用 `CCACHE_DISABLE=1` 避免將編譯寫入 ccache；`MAKEFLAGS=-j4` 的 GNU Make jobserver 在 Verilator 子流程不可用，兩個 Build 退回 `-j1` 並各印一條 Warning。兩組 Build/Lint 的 Verilator Warning/Error 為 0，Assertions 保持啟用。原始逐階段 commands/results/logs 均在 Run 目錄；外層命令與回傳碼在證據目錄。Frozen Inputs SHA256 與歷史 3G-3 一致。

| 指標 | Single | Dual A / B | Dual Downstream |
|---|---:|---:|---:|
| 共同 ROI System Cycles | 11,588 | 12,768（System） | — |
| Retirement / CPI | 5,761 / 2.011456344 | 各 4,117 / 3.101287345 | — |
| Read INCR8 完整 Burst | 36 | 各 36 | 36 |
| Read INCR8 Latency（Cycles） | 8 | 各 48 | 43 |
| Completion／Acceptance 同 Edge | 252 | 各 252 | 0 |
| 全部完成 Owner | 1,541 | 各 993 | 993 |

System Overhead **+10.182947877%（+1,180 Cycles）**。共同 ROI 為觀察 Reset Release 後到成功退休 tohost Store 並排空 AHB 的區間，計入成功 Store 的 Edge。兩組 UART 輸出相同。Dual 較少 UART LSR Polling，CPI 差異涉及工作量，Wait 類別亦重疊；不可把兩者當成純 Comparator 成本。 [實測 Summary](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/analysis-001/summary.json) · [Burst CSV](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/analysis-001/burst-latency.csv) · [逐 Owner AHB CSV](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/analysis-001/ahb-latency.csv)

Output BUSY=1,260，A/B Peer Wait=0/0，Pair／Result Backpressure=0/0，A/B No Credit 各 5,707，Response Barrier Pending=993，Downstream Address/Data Wait=0/705。全部 993 筆 Dual Owner 的 Pair→Registered MATCH、Pair→Authorization、Authorization→Down Accept 均為 1 Cycle，Down Complete→A/B Complete 均為 2 Cycles。八項既有效能驗收皆 PASS；上述 3G-3 Summary 與歷史 Summary 逐 Byte 相同，下游零 Overlap 亦重新量得。 [Guard Wait CSV](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/analysis-001/guard-wait-counters.csv) · [Guard Stage Latency CSV](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/analysis-001/guard-stage-latency.csv)

- 本輪原始 [Single FST](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/single/performance.fst) · [Dual FST](../artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/dual/performance.fst) · [Single 前兩個 Owner](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/current-wave/single-first-two-edges.csv) · [Dual 前兩個 Owner](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/current-wave/dual-first-two-edges.csv)
- 歷史原始 [Single FST](../artifacts/ahb-lockstep-step3g/3g3-run-002/single/performance.fst) · [Dual FST](../artifacts/ahb-lockstep-step3g/3g3-run-002/dual/performance.fst) · [歷史 Waveform 重播](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/historical-wave-003/summary.json)
- FST 重播前兩次用 Reset 初值判斷 ROI，先取到 10ps 的初始上升緣並觸發 CSV Crosscheck。第三次改以共同 ROI 的 Cycle 0 時戳開始，再逐 Edge 驗證 FST 與 CSV 的 Address、Transfer、Ready、Response、Owner 及 Guard Events；本輪與歷史的兩份前兩個 Owner CSV 逐 Byte 相同。 [本輪 FST SHA256 與重播](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/current-wave/summary.json)

### 命令與 Git 紀錄

```bash
env CCACHE_DISABLE=1 MAKEFLAGS=-j4 python3 tests/ahb_lockstep/run_3g3.py artifacts/ahb-lockstep-step3h/3h0-baseline-run-002
python3 tests/ahb_lockstep/summarize_3g3.py artifacts/ahb-lockstep-step3h/3h0-baseline-run-002 --output artifacts/ahb-lockstep-step3h/3h0-baseline-run-002/analysis-001
```

再次執行使用全新的 Run ID 與 Analysis 路徑。證據目錄保存 `*.command`、`*.rc`、`*.log`，各 Runner 目錄保存子命令、結果與 FST/CSV/JSON。測試 Build/Runtime 產出保留在該 Run，F3c 的既有 Binary Cache 由原 Runner 驗證雜湊。 [完整 tracked diff](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/tracked-final.patch) · [本輪文件與分析工具 diff](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/step3h0.patch) · [最終 Git 與 Source 檢查](../artifacts/ahb-lockstep-step3h/3h0-evidence-001/final-git.log)

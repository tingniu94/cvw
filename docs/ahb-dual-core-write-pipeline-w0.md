# 2026-12-22 Step W0｜Write Preview 可行性

**PASS，限現有 No-Fault Dirty 資料與 RTL 的 Owner 對應。** 不需為取得資料增加 Phase。新架構的功能、實體時間與故障覆蓋 Pending。未修改 CPU、RTL、TB、Config、Workload 或驗收標準。

## 基準與範圍

依 docs/ahb-dual-core-step3h-{2a,2b,3,4}.md 及 meeting-progress-log.md。3H-2a 的不可重疊結論適用原外部介面。2b 只加速回覆，3 實測 Dirty，4 的 15 組 Replay PASS。3I-0 提及 479aa2ac8 為提供的背景，3H-4 以 3h4-run-001 和其重用的 3h3-run-001/mode-11 manifest 定位，不推定 commit。當前 HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。兩份 manifest 各 276 項，差異 3／5 項均為 TB 或 runner，詳 sources.json。未查 branch/status/log/diff，未 Commit。根目錄及祖先未找到適用 AGENTS.md，唯一找到的位於無關 addins 子樹。

rv64gc config/rv64gc/config.vh:203 BURST_EN=1。3H-4 frozen-inputs/dirty/dirty，兩次 eviction、六次 CBO。10 ps 模擬週期，reset 於 220 ps 後解除，230 ps 為 ROI cycle 0，至退休 tohost=1 且 Owner 排空的完成旗標首次取樣前。三 workload 五模式數值見 baseline-summary.json。Dirty Single／00／11 共 439 指令每核，745／1647／1038 cycles，CPI 1.697／3.752／2.364，Stall Union 222／1124／515。11 比 Single 多 293，Write 8×(40−8)=256，Read 13×11−(11×8+2×9)=37。11 Read 8／11。完整 F2b NOT_MET。3I-1 和 12/09 紀錄已有部分手動 Real-Core Fault Injection，本輪無注入，新架構、Timing Skew、STA、Recovery/Rollback 仍待驗。

## 擷取與結果

以 repo 根目錄執行，D 應指定新的空目錄並複製 extract.py、report2.py。原始 FST 和 CSV 留在 sources.json 所列路徑。VCD 已用 cmp 核對。
~~~bash
H=artifacts/ahb-lockstep-step3h/3h4-run-001
for m in Single 11; do fst2vcd "$H/raw-evidence/Dirty-$m/performance.fst" > "$D/$m.vcd"; done
python3 "$D/extract.py"
python3 "$D/report2.py"
~~~
擷取 #t 更新前的值，核對 clk 低、reset 已釋放、上游 CSV 與 D-cache 端控制。Single bus 0 即共享匯流排，11 bus 0/1/2=A/B/M。以真 HREADY、有效 HTRANS、Write INCR8 篩地址，11 再對 FST down_accept/down_complete 與 guard-samples。Single 依前拍真接受、當拍 ready 與 RAM.we 驗證完成。每筆比對從 u+1 到回覆的 raw、RamAddr、memwriteD、data、mask 和 physical-writes。edge-table 的 *_owner 為跨八組的 Write 序號 0..63，只標 Write，實際全域序號看 owner_seq 與 a/b_next_seq。空欄代表不適用。Single-detail.csv 和 11-detail.csv 為前三筆逐 edge。首組地址 0x80002000+8i，Di=0x5a17000000000000+i，mask ff。下表每個數列由 beat 0 排至 7。

|事件|Single|11|
|---|---|---|
|Core 接受／已資格化 Pre|315–322 連續|333 338 343 348 353 358 363 368|
|首次 raw|316–323 連續|334 339 344 349 354 359 364 369|
|下游接受|315–322 連續|337 342 347 352 357 362 367 372|
|完成及 RAM.we|316–323 連續|338 343 348 353 358 363 368 373|

Single 315→323，11 下游 3600→3960 ps。11 的 334–338 都呈現 Pre D1、raw D0，直到 338 才接受 A1。335 Pair，336 MATCH/授權，337 下游 A0，338 只完成 D0。339–343 同理。每個 SEQ 最早在前一接受後一個取樣點可見，至接受／raw／下游接受／完成的距離 Single 0/1/0/1、11 4/5/8/9。以合法接受為起點則 11 為 0/1/4/5。無等待只保證同 edge 前組合值，不保證提早整拍或符合實體 setup。ff 為固定值，strobe 的識別靠共同 enable 與結構，未覆蓋部分 mask。

共 400 列，192 筆 Core 預覽全符，兩組各 64 次寫入，Write overlap 56／0。沒有新 Build 或 Simulation。初版 report.py 把全域 seq 當連續寫入序號而 AssertionError，實際各組首序號 48,64,72,80,120,136,144,152。report2.py 改按實體 ledger 核對後 PASS。中斷前探索指令逐條 RC 未留存，恢復後重驗 VCD 並記錄命令。未覆寫舊資料。

**重現修訂**：完整重現請把上方 report2.py 兩處均替換成 replay.py。report2.py 沿用首輪已有的 Single-detail.csv，replay.py 可在新目錄產生兩份詳表。check/ 已獨立重跑，四份 CSV／SVG 產物（總表、兩份詳表、一張圖）逐 Byte 相符。

## 工作紀錄與索引

新增 docs/ahb-dual-core-write-pipeline-w0.md，追加 docs/meeting-progress-log.md，新增 artifacts/ahb-lockstep-write-pipeline/w0-run-001/，用於保存可重播的 Owner 證據及分離候選設計。完整指令與回覆見該目錄 codex-prompt.md、codex-summary.md，摘要見 summary.json，檔案見 evidence-index.json。下一步等待架構確認與 W1 授權。
## Owner 與原始碼定位

以下路徑相對 src，行號依本輪工作目錄。

|檔案與行|邏輯與限制|
|---|---|
|cache/cachefsm.sv 125–139,173–198；cache/cache.sv 145–158,225|STATE_ACCESS dirty miss 或 STATE_WRITEBACK／STATE_FLUSH_WRITEBACK 發出 CacheBusRW[0]，SelVictim、SelWriteback 選 line。SelBusBeat 選 BeatCount 作 WordOffset，從 ReadDataLine 取字。Ack 可立即切到 Fetch，不能沿用上一條 line。|
|lsu/lsu.sv 333–378|DCacheBusAdr、DCacheReadDataWordM、CacheBusRW、DCacheBusAck 連接 D-cache 和 ahbcacheinterface。Stall、LSUFlushW 與 LSUHREADY 作用不同。|
|ebu/ahbcacheinterface.sv 90–128|HADDR=LocalHADDR+8×BeatCount。Cacheable 設 HSIZE=3，HWDATAMux 在 CacheableOrFlushCacheM 選 cache 字，否則選 WriteDataM。PreHWDATA 為組合輸出。swbytemask 由同拍 HSIZE/HADDR 低位產生 BusByteMaskM。wdreg 與 HWSTRBReg 同以 LSUHREADY enable，故 edge e 前的兩個 D 在 e 後同時成為 Q，e+1 取樣可見。enable=0 保持 Q，兩者無 reset 清零保證。|
|ebu/buscachefsm.sv 69–111,118–166|首例首筆 ADR_PHASE(0)→CACHE_WRITEBACK(6)，其後 BeatCount 1..7、HTRANS=SEQ、HWRITE=1、HBURST=5。BeatCountDelayed 標記較後階段，7 配合 HREADY 產生 CacheBusAck。等待中 NextState 保持 Writeback 時 counter 不進，Stall=1 仍可傳輸。Reset 或 Flush 令 FSM 回 ADR_PHASE，Flush 禁止計數，counter reset 另看 NextState，不能假定 Flush 清除所有輸出。尾拍 count 回 0 不能解讀成新 Write。|
|ebu/ebu.sv 106–128；ebu/controllerinput.sv 76–84；ebu/ebufsmarb.sv 67–94|LSUInput 直送控制，LSUHREADY=HREADYIn & ~Disable。雙請求仲裁優先 LSU，IFUReqDelay 可能 disable LSU。LSUSelect 主導地址 mux，HWDATA/HWSTRB 直通 LSU，不受當拍 IFU 地址改變。需驗實際 grant、非 Disable、ready 與有效 transfer。|
|wally/wallypipelinedcore.sv 233,261–273；wally/wallylockstepsoc.sv 116–150|兩個 Core 經各自 EBU 接 Guard，共用單一 Uncore。Single 走 wally/wallypipelinedsoc.sv 80 起與 ebu/ahb_shared_guard.sv 37 起。|
|ebu/ahb_lockstep_ingress.sv 49–106；ahb_lockstep_dual_ingress.sv 73–84,123；ahb_lockstep_pair.sv 21–49（同目錄）|HREADY 且 HTRANS[1] 取 req_seq=next_seq 並遞增，Write 下拍 CAPTURE_DATA→OFFER。Pair 雙有效才交付，pair_seq 在正常交付或 fast_claim 只增一次。|
|ebu/ahb_lockstep_compare.sv 66–90,120–140；ahb_lockstep_guard.sv 69–94|雙 payload 含 seq、控制、data、strb 進 Registered MATCH_PENDING。fast_response_ready 要求兩端 WAIT_RESPONSE 且 req_seq=owner_seq。preview_match 限 Read。|
|ebu/ahb_lockstep_burst_context.sv 41–103；ahb_lockstep_output.sv 73–79,99–143,178–210|F1 檢查對齊、1 KiB、expected_addr、屬性、計數。continuation_legal 要 !saved_write。EMPTY→ADDRESS→DATA，down_accept=address_phase & M_HREADY，down_complete=data_phase & M_HREADY。Write fast_release 只回舊成功，fast_accept 依賴 read_fast_release。現有 fast 分支只換 seq/addr，不能直接開放 Write。ERROR 走 RESPONSE，保留 error_seen。|
|uncore/uncore.sv 190–213；uncore/ram_ahb.sv 56–75|延遲選擇決定 HREADY/HRESP，RAM HRESPRam=0。HREADY 鎖存 HADDRD、memwriteD。RAM ce=1，we=memwriteD，RamAddr、HWDATA、HWSTRB 決定實體效果。we 未再乘 HREADY，Wait 要逐 edge 查重複寫。|
## 新舊架構與時序

~~~text
既有  Cache → Beat mux → wdreg/STRBReg → EBU → A/B Ingress CAPTURE_DATA
                                            → Pair → Compare → F1 → Output → RAM
候選  同一 D 端 → LSU sideband → EBU grant → A/B 完整 Preview MATCH ┐
      既有首筆 Saved/MATCH → RAM DATA 舊 Owner → Response credit ├→ F1 → SEQ
      同一 edge 舊 owner_q → RAM.we，合格新 payload → owner_q.D ┘

相對 Core 首筆接受     0  1  2  3  4  5  6  7  8  9 10 11 12
11 實測 Core          A0             A1             A2
11 實測下游                       A0 D0          A1 D1
A 假設下游地址                    A0 A1 A2 A3 A4 A5 A6 A7
A 假設下游資料                       D0 D1 D2 D3 D4 D5 D6 D7
~~~

A0 到 A7 為 8 筆。實測 11 下游 A7=39，D7=40。候選在首筆仍花 4 cycles 且零等待時為 8／12，7 次重疊。每 Burst 理論省 28，八組共 224，若其他項完全不變才推得 814 cycles。CPU 排程、RAM 讀衝突可能改變，不能當實測。

### A 優先，預設關閉 ENABLE_WRITE_LOOKAHEAD

1. ahbcacheinterface 匯出 pre_data、pre_strb、pre_valid（Writeback、SelBusBeat、無 Flush/Reset），經 lsu、wallypipelinedcore、wallylockstepsoc 接 Guard。EBU 僅引出 LSUSelect/IFUSelect、LSUDisable 或等價 grant，不改仲裁。在實際地址 mux 後核對控制。原 Read 與 Write Response 開關獨立，A 要求 Write Fast Response 已啟用。
2. Guard 另設 write_preview_match。兩端有效、grant、LSUHREADY、實際 A/B 接受，同時逐位相等 HADDR/HWRITE/HSIZE/HBURST/HPROT/HTRANS/HMASTLOCK、64-bit Pre、8-bit mask，要求 mask=ff、size=3、write=1、SEQ、無 lock。a_next_seq=b_next_seq=pair_seq=owner_seq+1（同寬）。未知值拒絕。首筆全 64 B 對齊且完整落 RAM，無溢位，不跨 1 KiB。
3. Output 的 validator mux 增 Write preview，Burst Context 分離 Read/Write continuation。僅 DATA、saved_write、active、accepted=completed+1 且 1..7、expected_addr、原屬性、F1 reasons=0、無任何 fault/inhibit 才給許可。用事件前 context 判斷，禁止反用本拍 events 產生許可。old_ok 只依舊 owner 的真完成、雙端 credit、無 HRESP/error_seen 及健康狀態。write_claim=old_ok & !wait_seen & 雙端合格 MATCH & F1 許可。僅 claim 才能把 BUSY 換 SEQ。因此新增接受蘊含完整 MATCH 和授權。Saved ADDRESS 仍須先前註冊授權。這是設計必要條件，尚無實作證明。
4. 舊 Q 驅動 M_HWDATA/M_HWSTRB 到 edge，舊 Response 同拍消耗。claim 同時使兩個 Ingress 走 fast_claim→WAIT_RESPONSE，Pair 跳過重送，Output DATA→DATA 鎖存已比對 data/strb、addr、seq、trans 與控制。Context 同時加 accepted/completed 並前移 expected_addr。下一拍只用新 Q。第八筆完成結束，無跨 Burst。
5. 無 preview、skew 或先前 Wait 均不 claim。BUSY 若曾 stalled 維持到接受，舊 Response 獨立排空，實際已接上游請求照 CAPTURE_DATA/Saved 比對。具資格的已知 mismatch 必須鎖存 sticky fault 與原因，封鎖該筆含 Saved 重送及後續 dispatch，即使 raw 後來一致也不可漏過。先交付舊回覆再隔離新 owner，錯誤走原兩拍 ERROR，無提前成功。Reset 清 context、valid、credit。
6. 每筆 fast owner 另比較 A/B 下一 Data Phase raw 與保存值，含 strobe 及等待期間。差異報錯並阻止再 claim。這能偵測晚到的 raw fault，無法撤回已接受地址或已完成 Prefix。Raw 不驅動 RAM。共同同值錯誤、保存後 Q 損壞需另做保護。若規格要求 raw 比對先於地址，此方案不符合該因果順序。
7. 最大風險為 Cache mux→雙核比較→F1→HTRANS 及 M_HREADY→release→LSUHREADY/grant→claim。舊成功不得依賴新 MATCH。僅允許已註冊 ready 選擇的 RAM，禁止下游以當拍 HTRANS 回饋 ready。檢查 arb NextState、CacheBusAck 回路，lint、組合依存分析和 STA 未過不得啟用。

### B 與 C

B 在 ahbcacheinterface／Guard 加 PREPARE 或 valid+seq+addr+payload 暫存，等待時預比對，grant 改變、Flush 或 context 失效即作廢，使用前重驗。可切短比較路徑，但持續一拍一筆時 BeatCount 才剛更新，單純多打一拍會有 bubble。若每對相隔兩拍，Latency 為 15，重疊 0。只有能獨立提前選下一字並同步補滿才可能維持 8，需額外選字和 credit 證明。

C 若來源無法穩定才在 Cache 邊界保存每核 512-bit line、base、mask、epoch 與有效位。兩核同版比對後逐拍消耗，仍逐筆做 F1 和 Response。可隔離 line 變動並有機會維持 8，但增加首次取得成本、面積、扇出、失效與一致性驗證。B/C 同守上述 Owner 與錯誤契約。
## 後續驗收（均未執行）

- W1 取得授權後才做 Directed TB。每字不同、相鄰反相、首尾非零，首筆 Saved 路徑不可縮短。獨立 monitor 認 HRESETn & HREADY & HTRANS[1]，前一有效未完成 Owner & HREADY 認完成，另查 HRESP。要求 A/B 各 8 接受及回覆、下游 8 接受 8 完成、同 Burst 相鄰 Write 7 次同 edge 完成及接受、8 次正確實體寫入、無 BUSY/Wait、無重複遺失、最後清空。目標 8／12，差異須逐拍說明。關閉開關重現原路徑。
- Assertions 應涵蓋 claim→雙 grant、完整 MATCH、F1、old_ok、序號一致、無 Wait；accepted−completed∈{0,1}；舊 Q 到 edge 不變；claim 後 Q 等於前拍合格 preview；合法 LSU enable 後 raw 等於前拍 D；stall 保持控制與資料（協定 ERROR 例外）；已知 mismatch 禁止 dispatch 直到 reset；每次 RAM.we 可回溯唯一授權；舊回覆一次且僅一次，無提前成功。
- W2 逐 beat 掃 Wait 長度、BUSY 保持、A/B skew、IFU 搶占、Flush、Reset、每個控制欄位和 data/strobe mismatch、late raw 差異、兩拍 ERROR、尾拍及下一 Burst 隔離。獨立比 RAM.we、byte enable、最終 bytes、合法 Prefix、fault reason、owner 清空或隔離。回歸原四模式、SINGLE、UART、Read Fast Path、真 Uncore、lint 及 combinational loop。TB 不代表真核整合。
- W3 用同版 rv64gc、三個凍結 ELF、相同 Clock/Reset/ROI 重測未改 Single、00/10/01/11 與候選。比 UART 37 寫與 Poll、Read-heavy checksum 528、Dirty 64 寫和 20,480 bytes、退休序列、Total Cycles、每核 CPI=cycles/retired、五級 Stall OR 與各項 Stall、Owner、Latency、Overlap。沿用 3H-4 門檻。相同庫、PVT、約束與負載下比較 STA setup/hold、WNS/TNS、未約束路徑與最小可用週期。Simulation 時長=cycles×10 ps，實體執行時間=cycles×各自可達實體週期。僅在 T新/T舊 < cycles舊/cycles新 才加速。

[實測與候選時序圖](../artifacts/ahb-lockstep-write-pipeline/w0-run-001/timing-diagram.svg) · [證據](../artifacts/ahb-lockstep-write-pipeline/w0-run-001/evidence-index.json)

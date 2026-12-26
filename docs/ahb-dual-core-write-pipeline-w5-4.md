# W5-4｜R0 Read Zero-Startup 實作與安全驗證

2026-12-26 · ahb-lockstep-step3 · f011d16e991a7e0cd1bad294f49f39f218a5eeb9

**W5-4 已測範圍 PASS。** 111RTZ 的 79 個合格 RAM Read INCR8 全部在 U 同緣完成 A/B/M Address Acceptance，U+1 首筆回覆，U+8 尾筆完成。每組 8 次接受、8 次完成、兩側各 8 次回覆及 7 次真正 Overlap。R0 預設 OFF。完整 F2b 維持 NOT_MET。

## 1. 基準與恢復

基準 RTL 為 1c503236c，HEAD f011d16e9 的變更為 Python Runner 的 Ruff 相容性修正。W5-4 在原工作區進行，原先的 W5-3 報告、Meeting Log、舊 Guard、備份及未追蹤資料保留。未找到適用的 AGENTS.md。

WSL I/O Error 後接續原 Run。已核對 381 個 Source、Config、TB、Runner Hash、25 個 Workload 檔案與三個 CPU Binary，均符合 config-manifest.json。舊 Checkpoint 有 NUL，原始 zerooff-final、Ingress、F3a 損毀或中斷，另建 recovery-001。補跑這些套件，並使用完整的 3C–3E 資料重新產生 Summary。748 份非空原始 FST 都可解碼，另有一份空白 FST 已重建。詳細處理與 RC 見 recovery-log.md。恢復後沒有修改功能 RTL 或原 TB。

## 2. F1 與 Signal Dependency

當 HREADY=1 且 HTRANS[1]=1 時，AHB 接受 Address。Data Phase 的完成由前一筆已接受的 Owner 決定。R0 的目標是把第一筆下游 Address 提早一拍，同時維持這兩個階段。

W5-2 的 R1 在 U 以 Live Compare 與 F1 核准命令，保存 Q，下一拍進入 M Address。若直接由原 authorized 驅動 M，會出現 authorized → down_accept → events[8] → cmd_ready → authorized。W5-4 將前置權限與事件核對分開。

- src/ebu/ahb_lockstep_ingress.sv:49–56,74–97 的 EMPTY 由狀態給 HREADY。fast_claim 影響下一狀態。controllerinput.sv:83–84、buscachefsm.sv:140–147、busfsm.sv:86、ebufsmarb.sv:67–94、ebu.sv:116–125 形成 HREADY → HTRANS → EBU mux 和 Grant 的路徑。
- src/wally/wallylockstepsoc.sv:132–151 以原 EBU Select、Disable 與 Ready 取得 Grant。ENABLE_READ_ZERO 限 RAM 支援、RAM_LATENCY=0、BURST_EN、64-bit AHB、EXT_MEM_SUPPORTED=0。testbench/testbench.sv:737–739 提供 CVW_READ_ZERO。
- src/ebu/ahb_lockstep_guard.sv:84–117 的 direct_request 需 ENABLE_READ_ZERO、完整 start_match、previous_ready、無 preview_owner。start_match 依賴 R1 與 Read Pipeline。要求雙側有效、同緣 HREADY、無 Pending、Comparator EMPTY、無 Fault，並逐欄比對 HADDR、HWRITE、HSIZE、HBURST、HPROT、HTRANS、HMASTLOCK、Grant 與 Sequence。限定 NONSEQ、HSIZE=3、INCR8、無 Lock，整個 64-byte Line 對齊且在 0x80000000–0x87ffffff。IFU 01 對應 HPROT=2，LSU 10 對應 HPROT=3。兩側 next_seq 都須等於 pair_seq。
- src/ebu/ahb_lockstep_output.sv:108–110 的 start_ready 另要求 EMPTY、M_HREADY、無 HRESP、Gate Fault、Context Fault、active Context、未結算 Count、舊雙側 Credit、wait_seen 或 error_seen。線路由原 Live Compare 取得 Payload。
- src/ebu/ahb_lockstep_burst_context.sv:43–78 共用原 reasons 判斷 shape、size、lock、alignment、1 KiB boundary、NONSEQ 及 continuation。direct_ready 取自 pre_ready、Context 空閒、accepted=completed、無 end_burst，含 Reset、READY、consumer_ready、Fault 與 compare_fault 檢查。direct_authorized 只讀 direct_request、cmd_valid、direct_ready 與 reasons。一般命令仍用 events==0。events[8] 驗證同緣 down_accept，拒絕缺少握手、同拍舊 Completion 或 fast_accept 等矛盾事件。
- Output:132–154 在 U 緣前以 direct_authorized 選擇完整 M bundle。Read 的 Write Data 和 Strobe 為 0。Output:202–221 與 F1:93–114 根據真實握手保存 Owner Q 並進 DATA，accepted=1、completed=0、expected_addr=base+8。Pair:48–50 推進一次。Guard:201–227 的 Assertions 核對互斥、Payload、Owner、Credit 與 Response。原 fast_accept 仍專屬後續 SEQ。
- src/uncore/uncore.sv:195–214 使用 HSEL*D，ram_ahb.sv:56–76 的 nextHREADYRam 經 readyreg 輸出。ahbapbbridge.sv:64–104 的 PSEL 與 initTransSelD 有 Register，HRESP 固定 0。RAM 與 BootROM 的 HRESP 亦為 0。此 rv64gc 配置的 M Address 無有效組合回授至當拍 M_HREADY/HRESP。Ingress EMPTY 的 HREADY 不依賴新 Claim。後續 fast_release 由舊 Owner、雙 Credit、M 完成及無 ERROR 決定。整體 Verilator Lint 無 UNOPTFLAT 或 Driver Conflict。

## 3. 真 CPU Timing

ROI 由 Reset release 至 tohost Retired 且 Bus drained。C 的 Rising Edge 為 230 + 10×C ps。每緣先結算舊 Data，再登記新 Address。以 Dirty Writeback 的 LSU、0x80002000、Owner 8 為例。

| Rising Edge | 111RT R1 | 111RTZ R0 |
|---|---|---|
| U | C23 A/B、F1、Q | C22，450 ps，A/B/M NONSEQ、F1、Q |
| U+1 | C24 M 接受首筆 | C23，460 ps，Owner 8 回覆與 Owner 9 SEQ |
| U+2 | C25 首筆回覆與 SEQ | C24，470 ps，Owner 9 回覆與 Owner 10 SEQ |
| 尾筆 | C32 | C30，530 ps，Owner 15 完成 |

C22 前的 owner_seq=7 為已結算的舊值，address_owner=pair_seq=8。C23 的兩側 req_seq=owner_seq=8，pair_seq=9，Context 1/0，expected_addr=0x80002008。C23–29 共 7 次 Overlap。C30 緣前 8/7，C31 為 8/8 且雙 Credit 清除。r0-edge-table.csv 保留逐緣實際訊號。三模式共 276 個 Burst 首筆及 2712 筆 UART 交易，Controller Intent、有效 HTRANS、Core Acceptance 同緣。Intent 來自已選擇的 CacheBusRW 或 BusRW。

## 4. Directed Test 與 Fallback

七個配置合計 745 個 Directed 案例通過，含原 528 個 Read／混合案例、129 個 T2 及補跑的 88 個 ZERO=1、R1=0 案例。後者無 R0 Claim。rtz 的 zero 在 C13–21（135–215 ps）完成。各 Case 以 FST 核對 CSV，再按 A/B/M Handshake 重建 Owner、Payload 與回覆。保留原 Stall Stability、ERROR、Context Count Assertions。

- U 遇 M Stall 時，上游已接的 Request 由 Ingress 保存。zero_blocked_4 的 C792–795 保持 M IDLE，C796 F1 授權，C797 M 接受，C798 回覆。previous_ready 禁止在既有 Stall 剛解除時改變 M bundle。
- U+1 Stall 時，wait_0_4 在 C1033 已接首筆，C1034–1037 維持 BUSY，C1038 才回覆，C1041 接受下一筆。首、中、尾 Wait 1/2/4 均通過。
- error_first_wait 的 M 在 C735–736 出現 HRESP/HREADY=1/0、1/1，A/B 在 C738–739 取得兩拍 ERROR。無提前成功回覆。Common Reset 涵蓋 R0 首筆接受後、Data、Overlap、Response 及 ERROR 等階段，重啟重新建立 Owner。
- A/B 雙向 Synthetic Skew 1/2/4、舊 Owner、wait_seen、BUSY、IDLE、SINGLE、UART、不同 HSIZE、Grant、RAM 尾端、未對齊與跨界皆有案例。合法不合格交易走 Saved，非法命令依 F1 規則拒絕。兩側同一錯誤 Grant 的 zero_bad_grant 未使用 R0。
- 每個啟用 R0 的 Directed 配置各有 20 個首筆 Fault，包含 Address、方向、Size、Burst、Prot、Trans、Lock、Grant、Sequence 與對齊。Sequence 使用 Synthetic TB 的 next_seq 注入，未強制 MATCH 或 Fault。目標 M Acceptance 與 WE 皆為零。

## 5. 真 CPU Performance

Verilator 5.036，rv64gc、BURST_EN=1、RAM_LATENCY=0，使用 W5-2 frozen ELF、冷啟動、相同 ROI。以下為中斷前實際 Build 與 Simulation 的結果，恢復後重播。Single、111RT 的 CPU、AHB、Guard CSV 與 W5-2 逐 Byte 一致。

| Workload | Mode | Cycles | Retired/core | CPI | Stall | Guard Wait | UART polling |
|---|---|---:|---:|---:|---:|---:|---:|
| Hello Wally | Single | 11588 | 5761 | 2.011 | 5500 | — | 1216 |
| Hello Wally | 111RT | 11646 | 4189 | 2.780 | 7128 | 4453 | 692 |
| Hello Wally | 111RTZ | 11625 | 4192 | 2.773 | 7104 | 4426 | 693 |
| Read-heavy | Single | 584 | 171 | 3.415 | 382 | — | — |
| Read-heavy | 111RT | 619 | 171 | 3.620 | 417 | 35 | — |
| Read-heavy | 111RTZ | 584 | 171 | 3.415 | 382 | 0 | — |
| Dirty Writeback | Single | 745 | 439 | 1.697 | 222 | — | — |
| Dirty Writeback | 111RT | 776 | 439 | 1.768 | 253 | 33 | — |
| Dirty Writeback | 111RTZ | 765 | 439 | 1.743 | 242 | 22 | — |

Read-heavy 的 35 組全部使用 R0，280 Reads，245 次 Overlap，無 Write，省 35 cycles。Dirty 的 11 組 R0 全部命中，省 11 cycles。C325、C664 有舊 Write Owner 55、127，下一筆 Read 維持 Saved 8/11。8 組 T2 Write 維持 8/10，56 WW、64 正確 Physical WE、20,480 bytes 相符。第一組 Write 在 C315 接受、C316 Raw 比對、C317 M 接受、C318 WE、C325 尾筆。剩餘 20 cycles = 8×2 + 2×3 − 2，最後兩拍為 Single RAM Wait。

Hello 的 33 個 R0 各省 1 cycle，3 個 wait_seen Fallback 在 C295、C4519、C11550。36 組 Read 保留 252 次 Overlap，37 筆 UART Write，36 bytes UART 輸出吻合。111RTZ 在 C10507 提出 polling，C10512 M Data 仍為 0，C10519 再提出，C10524 M Data 為 0x2020202020202020。111RT 在 C10537 提出並於 C10542 讀到就緒。PC 0x80000230、0x80000234、0x80000238 各多一次 Retire。第 32 號 Burst 前 Gap 由 6907 增為 6919，其餘 Gap 相同。多一次 polling 的 7 cycles 與 5 cycles 迴圈間隔解釋全部 12 cycles。11646−33+12=11625，省 21 cycles。W5-3 的 11613 是固定間隔估計。

## 6. Fault Injection 與 Regression

W4 以 Clean Owner、Address、Beat 重新定位，111RT、111RTZ 各 52 個命中案通過。每組 24 Native、28 Boundary，44 Pre-authorization、8 Late Raw，合計各 188 次合法 Prefix Write。另各一個 Transaction 512 未命中，RC 3，列 Not Exercised。activation-ledger.csv 逐案記錄 Requested、Activated、Propagated、Detected、Contained、Force 時間、Reason、M Acceptance、Response 與 WE。

首筆 Read 另各 8 案，A/B 各測 Native LocalHADDR、LSUHBURST 及 Boundary HADDR、HPROT。111RTZ Transaction 9 在 C22 觸發，450 ps 偵測，C23 可見 Sticky Fault。前 8 筆合法完成，目標授權、M Acceptance、成功 Response、WE 都為 0。Native Sequence 未納入本輪真核植錯，Sequence Mismatch 由 Directed TB 驗證。

首筆 Raw HWDATA/HWSTRB 四案均阻止目標 M Acceptance，WE=0。111RTZ 在 C316 偵測，C317 可見 Fault。Late Raw Beat 3/7 只允許合法 Q 及 4/8 筆 Prefix。例 B_HWDATA_3 在 C321 的 Raw 變為 0x5a17000000000023，實際寫入 0x80002018 的資料仍為 0x5a17000000000003、Mask ff。無未授權 Acceptance、錯誤 WE、重複 WE 或丟失合法回覆。觀察窗口 16 cycles。

W1 四模式、W2 三組各 135 案/140 Epoch、額外 25+25+82 案、W3 三模式三 Workload、W4、W5-1、W5-2、3I-1 四組各 9 PASS 與 1 Not Exercised、F1 五組、3B–3E、F3a 通過。test-matrix-recovered.csv 合計 1285 PASS、2 Not Exercised，另以 regression.csv 列出其他套件。手動指令與 GTKWave 操作見 fault-config.md。

## 7. Bug 與修正

最初 CPU Runner 缺少父目錄，Trace Runner 讀取不存在的 bench.log，Replay 留有舊 resp 參照。已修正路徑與資料來源並重做核對。Directed TB 的 reset_address 初版影響 T2 及 R1 OFF，修改為只在 ZERO && R1 的該案例於握手後 Reset。3I-1 首次漏開 CVW_WRITE_PIPELINE，重新 Build。舊 Replay 假設所有 Raw Fault 都在授權前，對 C322 的 Late Raw 得到 Owner 數量差異。改按前一緣 fast_accept、已授權 Q、合法 Prefix、錯誤側與正常側 Payload、當拍無新授權及 RAM 逐 Byte 驗證。保留原始 FAIL、FST、Log 與修正後結果。恢復期間的工具問題另見 recovery-log.md。

## 8. 審查與證據

Run 位於 artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/。architecture.svg、signal-dependency.svg、timing-diagram.svg 為展示圖。cpu/111RTZ/traced/performance.fst 為真核範例，rtz-final/read-pipeline.fst 為 Directed。原始 commands.log 與 recovery-001/commands.log 分別記錄中斷前後的工作。evidence-index.json、summary.json、final.diff、final-status.txt、file-change-summary.md 提供索引與 Git 差異。

真 Core Timing Skew、Timeout、Rollback、Recovery、hierarchical Grant 工具相容性、Synthesis、STA、Area、Fmax 仍 Pending。完整 F2b NOT_MET。W5-4 停止待審。

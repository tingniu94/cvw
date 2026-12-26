# W5-3｜Zero-Startup Read 與 Cross-Burst Overlap

2026-12-26 · ahb-lockstep-step3 · f011d16e991a7e0cd1bad294f49f39f218a5eeb9

**W5-3 唯讀分析完成。建議 W5-4 優先評估 R0 Read。** Read-heavy 的 35 cycles 可逐筆歸因於 R1 Startup。R0 在現有 rv64gc 配置有條件可行，需先處理 F1 的組合回授。Cross-Burst R1 在 Dirty 只有兩個機會，還要同拍結算舊 Write 與新 Read。建議保留 T2，不再縮短首筆 Write。

## 1. 範圍與版本

使用 W5-2 六份既有真 CPU FST 與記錄的 CSV。W5-3 只執行 fst2vcd、Python Replay、RTL 靜態分析與理論模型。無新 Simulation、RTL 修改、STA、Git 寫入或 W5-4 實作。以下 PASS 僅指資料交叉檢查。候選方案的功能、效能與安全性均 Pending。

最近 Commit 依次為 f011d16e9、1c503236c、4ae526608。前者只修改 tests/ahb_lockstep/run_write_stress.py:46，將 zip(rows, rows[1:]) 改成 range(1, len(rows)) 比較相鄰 Epoch，仍取下一筆 ps 減 5。CI 成功由使用者確認，這次以本機 Diff 核對。未找到適用於本次路徑的 AGENTS.md。未追蹤的 src/ebu/ahb_guard.sv 是舊版，W5-2 Single、111RT 的 args.json 均未列入，run_3g1.py:48 及 run_3g3.py:34 明確排除。保留所有備份和未追蹤資料。

W5-2 歷史 HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。當時工作區已包含 W5-2 的修改。比對歷史 Manifest 的 341 個專題檔案，唯一差異為上述 Python Runner。另查 27 個歷史分析 Script、25 個凍結 Workload 檔案與索引的 Waveform、CSV、Ledger。合併核對 446 個路徑，445 個符合原 Hash，Runner 的新 Hash 已記錄。起訖 694 個工作區檔案與補充 Manifest 複核一致。W5-2 使用 Verilator 5.036、rv64gc、BURST_EN=1、RAM_LATENCY=0、10 ps 模擬週期、同一 ROI 與 frozen ELF。111RT 的 Define 與原 args.json 相符。

## 2. Replay 方法

U 是首次接受 NONSEQ 的 Rising Edge。C 的模擬時間為 230 + 10×C ps。fst2vcd 在該時間點讀取 clk=0 的緣前訊號，隨後 clk 上升。每個 Bus 先依舊 Owner 與 HREADY 結算 Data，再依 HREADY && HTRANS[1] 登記 Address。成功要求 HRESP=0。雙核各自重建 A/B/M，檢查 Sequence、Address、Control、Data、Strobe、授權、Completion、Response 與 Physical WE。Single 使用同一條 Core/M Bus。CPU CSV 的 common_end 定義 ROI 結束，核對每核 retire 與 stalls。Burst span 為首筆接受到尾筆完成的 Edge 差。重疊的邊界只計一次。

Controller Intent 以已選取的 IFU/LSU CacheBusRW 或 UART 的 BusRW 讀寫 bit 回溯到首筆請求，另記錄有效 NONSEQ 首次出現與上游握手。184 個 Burst 首筆和 1982 個 UART 交易均確認 Intent、Issue、Acceptance 同緣。這是現有 Controller 訊號觀測範圍，涵蓋 EBU Grant 與總線請求。不能推論更早的 CPU 指令發射時間。各首筆與 UART 的 A/B/M 操作時間保存在 Edge Table。

| Workload | Single | Legacy | 111 | 111R | 111RT |
|---|---:|---:|---:|---:|---:|
| Hello Wally | 11588 | 12768 | 11702 | 11646 | 11646 |
| Read-heavy | 584 | 1984 | 689 | 619 | 619 |
| Dirty Writeback | 745 | 1647 | 814 | 792 | 776 |

Legacy 與 111 為 W3 歷史參考，111R 為 W5-1/W5-2 歷史參考。111 為 Read Fast Path、Write Fast Response、Write Look-ahead，R 加 R1，T 加 T2。W5-3 重播 Single 與 111RT。

| Workload | Single Burst + 其他 | 111RT Burst + 其他 | 差距 | 111RT Retired/core | Stall | Guard Wait |
|---|---:|---:|---:|---:|---:|---:|
| Read-heavy | 280 + 304 | 315 + 304 | 35 | 171 | 417 | 35 |
| Dirty Writeback | 170 + 575 | 201 + 575 | 31 | 439 | 253 | 33 |
| Hello Wally | 288 + 11300 | 330 + 11316 | 58 | 4189 | 7128 | 4453 |

Guard Wait 使用 W5-2 Performance Ledger，另以 A/B 各自 HREADY=0 的拍數複核，Stall 與 Guard Wait 可重疊。CPI 由 Total Cycles 除以每核 Retired。Dirty 776/439=1.768。

## 3. Read-heavy 與 Dirty 的剩餘成本

Read-heavy 的 35 個 INCR8 包含 2 IFU、33 LSU，280 筆 Read、零 Write。每組 Single 8/8，111RT 8/9，7 次真 Overlap。每段 Burst 前間隔與最後 3 cycles 都逐段相等。Single 首筆 C0 同拍 M Acceptance，C1 回覆。111RT 首筆 C0 F1，C1 M Acceptance，C2 回覆。最後一組 Single C573–581，111RT C607–616。差距全部來自 35 次 R1 Startup。245 次 RR，無 M Wait。

Dirty 8 個 T2 Write、11 個 R1 Read、2 個 Saved Read。8×2 + 11×1 + 2×3 − 2 = 31。最後兩拍來自 Single 自身的兩個 RAM Wait。每段 Burst 間隔與最後 3 cycles 都相等。111RT 104 Read、64 Write，91 RR、56 WW、零 M Wait。64 次 Physical WE 的 Owner、RamAddr、memory.addr、din、bwe 逐筆吻合。兩模式的既有 RAM Replay 各 20,480 bytes 相符。

首筆 Write 的 U=C321，A/B 保存 Address，C322 比對 Raw HWDATA/HWSTRB 與保存的 Control，經 F1 寫 Q。C323 M 接受，C324 WE、雙回覆、下一筆 SEQ。C331 尾筆完成。src/ebu/ahbcacheinterface.sv:115–130 將 Raw Data 與 Strobe 延遲一拍，preview_valid 限 SEQ。guard.sv:114–162 以先前 Owner 為準。T2 的兩拍分別用於取得合法 Raw 與授權後的 M Address。縮短到一拍會要求 Raw 比對到 M Write 的同拍路徑，增加未授權 Side Effect 風險。建議保留現行 T2 與首筆 Raw 保護。

### 兩個 Write-to-Read 邊界

| 111RT | C331，3540 ps | C674，6970 ps |
|---|---|---|
| 舊 Owner / 新 Sequence | 55 / 56 | 127 / 128 |
| 舊 M SEQ 接受 | C330 | C673 |
| 舊 Q Address / RAM word index | 0x80002038 / 0x407 | 0x80002078 / 0x40f |
| WE Data / Mask | 0x5a17000000000007 / ff | 0x5a17000000000027 / ff |
| 新 A/B NONSEQ | 0x80006000 | 0x80006040 |
| Pair | C332 | C675 |
| 新 F1 / M Acceptance | C333 / C334 | C676 / C677 |
| M Data、A/B Response、SEQ 1 | C335 | C678 |
| 尾筆 | C342 | C685 |

兩緣均為 LSU CacheBusRW=2，Grant A/B=10，HTRANS=10、HWRITE=0、HSIZE=3、HBURST=5、HPROT=3、HMASTLOCK=0。A/B/M HREADY=1、HRESP=0。a_req_seq=b_req_seq=owner_seq，兩側 next_seq=pair_seq=owner_seq+1。A_rsp_ready、B_rsp_ready、A_complete、B_complete、fast_release、down_complete、memory.we 皆為 1。M_HTRANS=00、M_HWRITE=1，down_accept=0。舊 Q 仍驅動 Write Data。舊 expected_addr 為 0x80002040、0x80002080。preview_owner=1、preview_reason=0，舊 Raw 檢查通過。

F1 仍在 DATA，Context active 且 accepted/completed=8/7，start_ready=0、cmd_ready=0，無新授權。use_preview 對舊 Burst 的 continuation 檢查得到 reasons=0x38，代表 NONSEQ、Address、方向與既有 SEQ 規則不同。events=0，這是合法邊界，沒有 Fault。U+1 舊 Context 8/8，active=0，Ingress OFFER，Pair 成立。U+2 比對後 F1 接受，U+3 M 接受新的 NONSEQ，U+4 首筆 Response 與下一 SEQ 同拍。

Single 的 C323、C652 同緣有舊 WE 和新 M Read，writePending=memread=1。C324、C653 的 HREADYRam=0，保持 SEQ，C325、C654 才完成首筆。src/uncore/ram_ahb.sv:56–76 說明單埠衝突。Cross-Burst R1 若在 U+1 才送 M，U 已完成舊 Write，writePending 會清零。若直接在 U 送 Read，須計入這個 Wait。

## 4. Hello Wally

36 組 Read，33 R1、3 Saved。R1 為 22 IFU、11 LSU。三次 Saved 均為 IFU。每筆新 Read 的 Controller Intent、NONSEQ、A/B 接受同緣。UART 前一筆的 Data Wait 留下 wait_seen，舊 Owner 已經結算。output.sv:105–107,198–239 在正常授權或 fast_release 時清除 wait_seen，慢速 Response 路徑會保留。保留此保護。

| UART Owner | M Wait / M Done / 雙回覆 | IFU Owner / Address | U / F1 / M / Data 與雙回覆 |
|---|---|---|---|
| 88 | 299 / 300 / 302 | 89 / 0x800001c0 | 306 / 308 / 309 / 310 |
| 499 | 4443 / 4444 / 4446 | 500 / 0x800004c0 | 4543 / 4545 / 4546 / 4547 |
| 984 | 11525 / 11526 / 11528 | 985 / 0x80000800 | 11568 / 11570 / 11571 / 11572 |

111RT 有 692 次 UART polling，Address 0x10000005，另有 37 筆 UART SINGLE Write，0x10000003 一次，0x10000000 三十六次。Read 的 Intent、Issue、Acceptance 在 U，M 在 U+3，完成 U+5，雙 Response U+7。Write 分別為 U、U+4、U+6、U+8。例 C532 polling 對應 C535、537、539。C294 Write 對應 C298、300、302。Single 1216 次 polling、37 筆 Write，M 同緣接受，U+2 完成。UART 交易間隔與 Burst 不重疊。

Burst 差距 33×1 + 3×3 = 42。UART 窗口 5140−2506=2634，其他非 Burst 時間 6176−8794=−2618，合計 +16。兩模式 Retired 分別 4189 與 5761，Polling 頻率與輸出時機相關。保留 MMIO 與 SINGLE 原授權，只有 33 組 RAM Read 可列為 R0 候選。

## 5. 理論比較

A 保留 W5-2，B R0，C Cross-Burst R1，D 兩者獨立啟用。每列依原始 Burst 計算時間，保留相鄰間隔，前一筆尾緣重新推算後一筆 U。B 僅縮短原 R1，C 僅在 T2 尾緣與下一 Read 同緣時生效。D 重排後兩個邊界分別落在 C325 與 C662，仍緊接 T2 尾緣，M Address 延至下一拍，模型無新增 RAM Wait。B 的兩個邊界為 C325、C664，C 的為 C331、C672。若實際 Retiming 改變資格、等待或 CPU 行為，須重新計算。

| Workload | 方案 | 候選 R0 / Cross | 節省 | 總 cycles | 相對 Single | 相對 111RT 改善 |
|---|---|---:|---:|---:|---:|---:|
| Read-heavy | A / C | 0 / 0 | 0 | 619 | +35，5.993% | 0% |
| Read-heavy | B / D | 35 / 0 | 35 | 584 | 0 | 5.654% |
| Dirty | A | 0 / 0 | 0 | 776 | +31，4.161% | 0% |
| Dirty | B | 11 / 0 | 11 | 765 | +20，2.685% | 1.418% |
| Dirty | C | 0 / 2 | 4 | 772 | +27，3.624% | 0.515% |
| Dirty | D | 11 / 2 | 15 | 761 | +16，2.148% | 1.933% |
| Hello | A / C | 0 / 0 | 0 | 11646 | +58，0.501% | 0% |
| Hello | B / D | 33 / 0 | 33 | 11613 | +25，0.216% | 0.283% |

B、C、D 皆為條件式估計。Hello 的 11613 只在其他成本不變時成立。若 UART 交易時序相同且 Write 次數不變，實際模型為 11613 + 7×(新 polling 次數−692) + 其他間隔變動 + Burst 資格與 Wait 變動。每多 5 次 polling 就可能抵消 33 cycles。不能沿用固定 polling 當驗收條件。

79 個 R1 的 U 前一緣與 U 均確認 M_HREADY=1。U 的 M_HTRANS=IDLE、writePending=0，無舊 Credit，F1 合法。每個 Workload 的 C0 為 Reset 後特例，HREADYRam=0 但 HSELNoneD 提供 M_HREADY=1，Single 同緣確實接受。其餘 76 筆 HREADYRam=1。初版若額外要求 HREADYRam=1，三個 Workload 各少一個候選。應以 M 握手與 Reset Stability 驗證 C0。

A 修改成本最低。B 增加 EBU 到 Uncore 的組合路徑，F1 回授與時序風險較高。C 不延伸 live Address 到 RAM，但要求舊 Credit 與新 Q 原子交接，控制複雜度高。D 需驗證兩組控制互斥與重新定位的故障，範圍最大。以效益和可分離性優先選 B。若 F1 不能安全隔離回授，停止並維持 W5-2，待審查。

## 6. 證據與重現

Run 目錄為 artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/。原始 FST 在相鄰 w5-2-run-001/cpu/{Single,111RT}/{read,traced,hello}/performance.fst。replay-baseline.csv 為 ROI 與握手統計，first-beat-edge-table.csv 與 uart-edge-table.csv 列出所有首筆，cross-burst-edge-table.csv 保留兩個 Dirty 邊界及三個 Hello Fallback。r0-eligibility.csv 是 79 筆 live 狀態，candidate-bursts.csv 與 theoretical-performance.csv 記錄每個方案。architecture.svg 與 timing-diagram.svg 可直接展示。

重播需以新空目錄保存 wave.py、replay.py、model.py，與 W5-2 同層，依序執行 python3 replay.py、python3 model.py。腳本以獨占建立 CSV，保留原結果。首次分析修正 Single RAM bytes 檔案位置、UART Write 與 RAM WE 的分類，另修正將 live match_valid 誤當 saved_match_valid 的檢查。保留 replay.log、replay2.log、model.log 的分析失敗，以及 replay3.log、model2.log 的成功紀錄。這些是分析工具調整，沒有 RTL 變更。

以下附上完整訊號依賴、架構與驗收提案。

# W5-3 Signal Dependency

## 現有 RTL 與取樣順序

以下以 src/ebu/ahb_lockstep_ 為共同前綴，行號對應 f011d16e9。每個 Rising Edge 先依舊 Data Owner 和 HREADY 結算，再依 HREADY && HTRANS[1] 登記新 Address。HRESP=0 才算成功。對照 W5-2 FST 的 clk 由 0 轉 1 前的訊號值。F1 即 burst_context.sv 的 validator。

```text
A/B Ingress.state Q ──→ A/B_HREADY ──→ controllerinput.HREADYOut
     ↑                                 ├─→ buscachefsm / busfsm.HTRANS
     │                                 └─→ ebufsmarb arbitration / Select
     │                                      ↓
     │                           EBU mux + Grant → A/B H* + Sequence
     │                                   ↓
     │                         start_check / start_reason / start_match
     │                                   ↓
     │                           command → F1 first legality
     │                                   ↓
     │                    R1 → Owner Q → ADDRESS → M_HADDR / HTRANS
     │                    R0 → 授權後的 live mux → M_HADDR / HTRANS
     │                              ↓                  ↓
     │                       Owner / Context D      Uncore decode
     │                              ↓                  ↓
     │                         DATA Q           HSEL*D / RAM readyreg
     │                              ↓                  ↓
     └── fast_release ← 舊 Owner + 雙 Credit + M_HREADY / HRESP
```

- ingress.sv:49–56,74–110。EMPTY、RELEASE_OK、ERROR_2 或 fast_release 才開 HREADY。WAIT_RESPONSE 提供 rsp_ready。fast_claim 只選擇下一個 State。EMPTY 時沒有舊 Data，HREADY=1 代表可以接 Address。guard.sv:71–72,261–262 以兩側 req_seq 與 owner_seq 相符、雙 rsp_ready 確認舊 Credit。A/B_complete 需 pending_valid 與 HREADY。
- src/ebu/controllerinput.sv:69–84 提供 Save/Restore 與 HREADYIn & ~Disable。buscachefsm.sv:140–147 的 ADR_PHASE 與 FinalBeatCount 新請求都會讀 HREADY，busfsm.sv:86 也會。EBU 的 Request 來自 HTRANSOut。ebufsmarb.sv:67–94 依雙 Request、HREADY、FinalBeatD 及 FSM 決定 Select，LSU 優先。ebu.sv:116–125 選 HADDR、HSIZE、HBURST、HTRANS、HWRITE，HPROT 反映 LSUSelect，HMASTLOCK=0。src/wally/wallylockstepsoc.sv:132–149 取得 Grant 與 A/B/M 介面。
- guard.sv:89–111,163–181,237–240,267,378–395 比對 live payload 與序號。raw_pair_ready 來自 compare.sv:66–68 的 EMPTY，saved_match_valid 來自 MATCH_PENDING。match_valid 包含 start_match。compare.sv:71–90 比較 Saved Payload，Read 不讀無意義的 Write lanes。pair.sv:48–50 對 pair_valid && pair_ready 或 fast_claim 推進一次。R0 沿用 start_claim，禁止同拍 Saved Pair 或其他 Claim。
- output.sv:74–86,105–153 由 state、M_HREADY、Fault、Context、Credit、wait_seen、error_seen 形成 start_ready。read_fast_release 依 DATA、ram_read、雙 Credit、M_HREADY、無 ERROR。fast_accept 僅用於合法 SEQ continuation。M_HTRANS 現在由 fast_accept、ADDRESS、BUSY 或 IDLE 決定。當前 R1 在 U 寫 Q，在 U+1 才進行 M Address。
- src/uncore/uncore.sv:100–123,190–214。HREADY 依 HSEL*D，hseldelayreg 只在 HREADY 時更新。RAM 的 memread 影響 nextHREADYRam，經 readyreg 才到 HREADYRam。RAM Read Data 由同步取樣產生，src/generic/mem/ram1p1rwbe.sv:112–132。HRESP 的 HSELBRIDGE 使用即時 Decode，惟 src/uncore/ahbapbbridge.sv:64–104 的 HRESP 固定 0，PSEL 和 initTransSelD 有 Register。RAM 與 BootROM HRESP 為 0。config/rv64gc/config.vh:167–171,186,202–203 關閉 EXT、SDC，RAM_LATENCY=0、BURST_EN=1。此配置下，未發現由當前 M Address 回到 M_HREADY/HRESP 的有效組合路徑。其他配置、外部 Responder 或 TB 若從當前 HTRANS 形成 Ready/Error，需重新檢查。
- src/uncore/ram_ahb.sv:56–76 的 writePending 與 HREADY 控制唯一 WE。HADDRD 保留舊 Write Address。RamAddr 在 writePending 或 Wait 中選 HADDRD。M_HWRITE 代表 Address Phase，不能當 WE 判據。

## R0 必須切斷的回授

burst_context.sv:41–71 的 F1 驗證 shape、lock、size、alignment、1 KiB boundary、NONSEQ，以及 continuation 的 SEQ、expected_addr 和 invariant control。現有 cmd_ready 要求 events==0。直接把 authorized 接去 M 會造成以下閉環，且原本 READY 的 down_accept 會觸發 events[8]。

```text
authorized → M valid → down_accept → events[8] → cmd_ready → authorized
```

**候選設計**在 F1 內共用原 reasons，新增只讀前置狀態的首筆授權。前置條件須包含 HRESETn、phase=READY、無 active、consumer_ready、無 fault、compare_fault、end_burst、舊 DATA 或舊 Address、無其他 dispatch。無 active 時不存在 premature end，無 DATA 時不會有 down_complete 或 fast_accept，無 ADDRESS 時唯一允許的 down_accept 來自本次首筆授權。這些條件由獨立狀態和已註冊的 Fault 取得。保留同拍 live mismatch 禁止條件。不能把 events[8] 整體遮罩。

```text
first policy + prior state + start_match + ready → F1 direct_authorized → M mux
                                               ├→ start_claim / Owner D
                                               └→ 事件檢查 ← 實際 M handshake
                                                       ↓
                                                  Fault Q / SVA
```

分開前置授權與事後事件檢查的組合區塊，避免同一 always_comb 將握手帶回授權。直接模式的 match_ready 和 authorized_dispatch 僅取獨立前置結果，Saved/R1 維持原 cmd_ready。用獨立路徑選擇與互斥條件保證 ownership。事件檢查驗證 direct_authorized、正確 Payload、M_HREADY && M_HTRANS[1] 同拍一一對應。任何不符都鎖存 Fault，並以 Assertion 停止驗證。一般事件仍用舊規則。不得透過 match_ready、inhibit、fast_accept 或共用 command mux 重新引入回授。特別檢查 use_preview 與 continuation_legal 的 fan-in，必要時分開 first 與 continuation operands。

M_HREADY 只參與既有 fast_release 和資格判斷。禁止以 live match、down_accept 或 start_claim 反向判定 EMPTY 的 HREADY。U 必須在 Edge 前完成 M_HADDR、HTRANS、HWRITE、HSIZE、HBURST、HPROT、HMASTLOCK 的授權選擇，Owner Q 在 Edge 後才可供 Data Phase 使用。此路徑可能成為 Critical Path，需以實作後的 Verilator Lint 與實際握手驗證。STA 與 Fmax 留待後期。

# W5-3 候選架構與 W5-4 驗收提案

**建議先評估實作 R0 Read，保留 Cross-Burst R1 為獨立候選。** 現有架構直接接線會有回授，只有 F1 前置資格與事後事件檢查可安全分離，且所有握手、Fault 與回歸門檻通過，才可採用。兩項候選均屬設計提案。

## R0 的資格與授權

以 W5-2 的 R1 start_match 作為必要條件。預計新增預設 OFF 的 ENABLE_READ_ZERO 與 CVW_READ_ZERO。要求 ENABLE_READ_START、ENABLE_READ_PIPELINE、ENABLE_INCR8 及 rv64gc 的 64-bit AHB、BURST_EN=1、UNCORE_RAM_SUPPORTED、RAM_LATENCY=0，限已核對的 Uncore。使 R0 與 T2 可獨立開關。先檢查 Mode、Reset、Fault、Idle、Credit，再檢查雙側合法握手和完整 Payload。

1. A/B 同緣 HREADY && HTRANS[1]，兩側 HTRANS=10、HWRITE=0、HSIZE=3、HBURST=5、HMASTLOCK=0。逐欄比較 HADDR、HTRANS、HWRITE、HSIZE、HBURST、HPROT、HMASTLOCK、Grant、Sequence。IFU 01 配 HPROT=2，LSU 10 配 HPROT=3 且未 Disable、LSUHREADY。兩側 next_seq=pair_seq。Read 不使用 Write Data 作為 Payload。雙側同時有對應的有效交易時保留原 start_reason 與 Sticky Fault 優先序。
2. 起點低 6 bits 為 0，完整 64 bytes 位於 0x80000000–0x87ffffff。檢查末位址無 overflow、F1 1 KiB boundary、shape、lock、alignment、NONSEQ。避免只比較第一個 Address。
3. Ingress EMPTY、無 pending、無 Pair 或 Saved Match、Comparator EMPTY、Output EMPTY、F1 READY、Context inactive 且 accepted=completed、無舊 Owner 或雙側 Credit。無 Preview Owner、Write Pending、其他 dispatch、wait_seen、error_seen、Fault、M_HRESP。當前 M_HREADY=1 且沒有未解除的 Stall。M 的上個 Edge 也須 Ready，Reset 後需證明 Idle 穩定。若不能確認，依舊走 R1 或 Saved。
4. F1 先核准，再用完整 live command 驅動 M 的 Address/Control，M_HTRANS=10。M_HWDATA 與 HWSTRB 維持安全的非寫入值。現有 fast_accept 只表示 SEQ，保留原用途。見 signal-dependency.md 的回授分析。
5. U 的唯一 direct_authorized 同時觸發 start_claim 和 M Acceptance。兩側 req_seq、Owner Q 保存同一 pair_seq，next_seq 與 pair_seq 各前進一次。Ingress 直接 WAIT_RESPONSE，Output 與 F1 進 DATA。Context active=1、accepted=1、completed=0、expected_addr=base+8、step_bytes=8，保存 size、prot、direction，ram_read=1、ram_write=write_line=0。不得先寫 ADDRESS 再用另一分支覆蓋 Count。U 無舊 Data、無 Response。
6. U+1 根據舊 Owner、雙 rsp_ready 與 req_seq、M_HREADY、HRESP=0 回傳 M_HRDATA。若下一 SEQ 通過既有 continuation，才同拍接下一筆。U+8 尾筆完成，Context 8/8 關閉，無額外第九筆。沒有額外 AHB Phase。

| Rising Edge | W5-2 R1 | R0 候選 | Cross-Burst R1 候選 |
|---|---|---|---|
| U | A/B NONSEQ、F1、Q、ADDRESS | A/B NONSEQ、F1、M NONSEQ、Q、DATA 1/0 | 舊 WE 與雙回覆，新 A/B NONSEQ、F1、Q、ADDRESS 0/0 |
| U+1 | M NONSEQ、DATA 1/0 | 首筆 M Data、A/B Response、SEQ 1 | M NONSEQ、DATA 1/0 |
| U+2 | 首筆 Response、SEQ 1 | 第二筆 Response、SEQ 2 | 首筆 Response、SEQ 1 |
| 尾筆 | U+9 | U+8 | U+9 |
| Startup / Intent→Response | 1 / 2 | 0 / 1 | 1 / 2 |
| Downstream / Core-facing | 8 / 9 | 8 / 8 | 8 / 9 |

上表為零等待且後七筆均符合 SEQ 的情況。每個 Burst 需要 7 次真正 M Address 與舊 Data 同緣握手，並核對雙側回覆。

## R0 Wait、Fallback 與 Fault

- U 前或 U 時 M_HREADY=0，禁止 direct_authorized，既有 M bundle 保持穩定，包括 IDLE。空 Ingress 可以接受 A/B 並保存至 OFFER。只有一次 pair_valid && pair_ready，後續走 Saved 比對與 F1。舊 Address 或 BUSY 已提出時繼續依原 State 持有。禁止撤回已提出的有效 transfer。M 有效且 Ready 的同緣才可使用直接模式。
- U 已握手後，U+1 M_HREADY=0 代表 Data Stall。保留 Owner、Credit、Count 與 Address/Control，無成功 Response、無新接受。原 BUSY 保持到 Ready，wait_seen 阻止同拍 fast_accept，後續 SEQ 經 Saved。禁止重新送首筆。若 HRESP=1 且 HREADY=0，原 error_seen 記錄 ERROR 第一拍，第二拍 HRESP=1、HREADY=1 取消後續 HTRANS，走原 RESPONSE → Ingress ERROR_1 / ERROR_2，雙側各一次 Error，禁止成功 Credit 或新授權。
- A/B Skew 時，早到者保存。後到者匹配後才經 Saved Path。IDLE、BUSY、單側有效不構成雙側 Mismatch。有效對應的資料、控制、Grant 或序號不一致要優先阻止授權，原 start_reason、saved_reason 或 Sticky Fault 保留。已鎖存 Fault 阻止後續交易。已授權的舊 Data 必須照原規則結算。Common Reset 清除雙側狀態、Context、Credit 和 Pending。Reset 前已完成的 WE 保留。
- MMIO、UART、SINGLE、Write、非 RAM、Lock、錯誤之 alignment、range、burst、grant 均排除。原合法交易走原路徑，違規命令仍由 F1 拒絕。R0 失去額外資格但 R1 仍合法時保留 R1。真 Core Skew 需合規測試介面才可驗收。

## Cross-Burst R1 獨立候選

優先研究 Write-to-Read。必須同時有舊 DATA、合法 RAM Write INCR8 尾筆、accepted=8、completed=7、write_line、write_fast_release、down_complete、M Ready、無 ERROR、無 Wait、雙 Credit 對應舊 Owner。A/B 新 NONSEQ 同緣有效，next_seq=pair_seq=owner_seq+1，雙 Grant 合法且完整比對。保留舊 Write 的 Late Raw Check 及 preview_reason 全部檢查，包括 U 當拍。Sticky Fault 的 Register 更新晚於這次授權判斷，故必須直接以當拍錯誤阻止新 Claim。

原 use_preview 會讓 F1 以舊 Context 檢查下一筆。需獨立的首筆授權分支，共用 F1 的首筆規則，要求合法舊尾結算與新 Burst 初始條件。舊 continuation_legal 與 fast_accept 都應為 0。新 Read 的授權必須經 F1，不能僅以 old_done 預測。現有 output.sv:170–172 的 write_fast_release 限制 dispatch 等於 fast_accept，應另立互斥的 tail_read_claim 並加入同等或更強的 Ownership Assertion。保留原 down_accept && down_complete 僅用於合法 SEQ 的規則。

U 的 WE、RamAddr、Data、Mask 與雙回覆全部走舊 Q。新 Credit 在同緣更新後才有效，M_HTRANS=00，down_accept=0。舊 Context 必須先驗證 8/8 結算，再由單一 next-state 選擇新 Context ADDRESS 0/0、expected_addr=新 base、saved_write=0。用 Ledger 紀錄舊尾完成，避免以新 Count 覆寫證據。新 Owner Q 和 Ingress 同步換到新序號，pair_seq 只推一次。U+1 M 接受新 Read，U+2 才回覆。若新 Mismatch 或 Late Raw 錯誤，舊合法 WE 與回覆照常，禁止新 Claim 與 M Acceptance，Sticky Fault 鎖存。若 Skew、Wait、ERROR 或非尾筆，走原路徑。

| 邊界 | 初版處理 |
|---|---|
| Write-to-Read | 有兩個真 CPU 案例，U+1 才送 M 避開單埠衝突。 |
| Read-to-Read | 需對舊 Read Data、雙 Credit 與新首筆分開驗證，現有樣本無同緣邊界。 |
| Read-to-Write | 首筆 Write 僅能在 U+1 取得對應 Raw，保留 T2 或 Saved。 |
| Write-to-Write | 舊 WE 與新 Raw 屬不同 Owner，保留原規則。56 次 WW 是 Burst 內 SEQ。 |

## W5-4 最小範圍與驗收

建議僅對 R0 開案。src/ebu/ahb_lockstep_guard.sv 保留完整 start_match，新增路徑互斥與 Claim Assertions。ahb_lockstep_burst_context.sv 分離首筆授權與握手事件，實作 DATA 1/0 原子更新。ahb_lockstep_output.sv 在授權下選完整 M bundle，保持原 SEQ 及舊 Response。src/wally/wallylockstepsoc.sv 與 testbench/testbench.sv 接獨立預設 OFF 參數和 Macro。tests/ahb_lockstep/read_pipeline_tb.sv、write_stress_tb.sv 及新 Run 的 Runner 增加觀測。沿用 Ingress、Pair、Comparator、CPU、EBU、RAM。禁止將新路徑擴到 Write 或跨 Burst。

1. Verilator 5.036 用 --timing --assert 重新 Build、Lint。不壓制 UNOPTFLAT、Driver Conflict 或 Assertions。比對 OFF/ON、R1 OFF、T2 OFF、非零 RAM_LATENCY。若直接模式與原模式無法保持互斥或出現回授，先保存 FAIL 和 FST，停止實作。
2. Assertions 以真實 pins 驗證 direct_authorized 與 A/B/M 握手同緣，完整 Payload 相同，F1 正常核准，無舊 Credit、Pair、down_complete、fast_accept 或 WE。下一拍 owner_seq、req_seq、pair_seq、expected_addr、DATA 1/0 正確。每個 Owner 唯一 M Acceptance、Completion、A/B Response，錯誤或 Wait 無成功 Credit。保留原 start_match 的 R1 斷言，對 R0 增加更強的同緣條件。驗證 Stall Stability、Sticky Fault、合法 Prefix 和無多餘 WE。
3. Directed TB 覆蓋 IFU/LSU、首尾合法 RAM、範圍外、對齊、1 KiB、Lock、MMIO、SINGLE、IDLE/BUSY、Grant、Sequence、A/B 雙向 Skew 1/2/4、M 預先 Stall、首中尾 Wait 0/1/2/4、兩拍 ERROR、Reset 前後及舊 Owner。每組零等待目標 U 同緣 M、U+1 雙 Response、8/8、7 次 Overlap、8 筆正確 Data。量測 Controller Intent，防止隱藏等待。
4. 以新 No-Fault Ledger 的 Owner、Address、Beat、Phase 重定位故障。保留 W5-2 fault-111RT/manual-t2.sh 的 gen.py、compile.py、inject.py 介面及 --target A/B、--signal、--transaction 或 --beat、--bit。新增 R0 Build 參數，重跑首筆 HADDR、HPROT、HTRANS、HWRITE、HSIZE、HBURST、Grant、Sequence、Lock、Saved Fallback、Late Raw。對齊注入前後的 Activation、Propagation、Detection、Containment、Fault Reason、Response 與 WE。未命中標為 Not Exercised。
5. W1 四模式、W2 135 案及 140 Reset 分段、W3 Workloads、W4 OFF/ON 各 52 命中（24 Native、28 Boundary，44 Pre-authorization、8 Late Raw）、3I-1、W5-1 Directed 與 4 個真 Core Read Boundary、W5-2 T2 Directed 和回歸。4 個首筆 Raw Fault 零目標 M Acceptance、零 WE、零成功 Response。8 個 Late Raw 僅合法 Q 和 Prefix，無重複寫入。未授權 M Acceptance 和錯誤 Side Effect 必須為 0。
6. 同版 ELF、ROI、冷啟動、Config 比較 Single、111RT OFF、R0 ON 三個真 CPU Workload。OFF 重現 11588/619/776。ON 逐筆核對 35/11/33 候選與 Fallback。Read-heavy 目標 584，Dirty 目標 765，Hello 重新計算 polling、UART bytes、Retired、Stall、Guard Wait。Dirty 保留 439 Retired/core、8 個 T2、56 WW、64 WE、20,480 bytes 一致。若偏離模型，追蹤每個 Edge 與間隔。未解差異或任何安全失敗列 FAIL。真 Core Skew、Timeout、Rollback、Recovery、工具相容性、實體分析 Pending。完整 F2b NOT_MET。

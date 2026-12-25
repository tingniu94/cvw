# 2026-12-26 W4 — 真雙核 Write Look-ahead 植錯

**111 已測範圍 PASS，真核 Skew Pending，完整 F2b NOT_MET。** 教授安排 Synthesis、STA、Area、Fmax 至後期，這次未安裝工具、未進行 STA。分支 ahb-lockstep-step3、HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac，W1–W3 工作區變更均保留。未 Commit、未進 W5。

[指令](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/codex-prompt.md) · [回覆](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/codex-summary.md) · [完整操作與參數](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/fault-config.md) · [完整矩陣](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/test-matrix.csv) · [證據](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/evidence-index.json)

## 比較範圍及方法

目標是驗證 111 啟用後，真實 CV-Wally Core 內單側錯誤可經原 LSU/EBU 資料路徑抵達 Guard，且不污染共享 RAM。依 W0 的 Owner 對應、W1 的首筆 Saved 和後續 Look-ahead、W2 的 RAM WE 限定、W3 的共同 ROI。3I-1 的 native_fault.vlt 只 Force wallylockstepsoc 內 A/B HADDR、HWDATA、HWSTRB、HPROT，run_3i1.py 只建 00/11，無 Write Look-ahead。本次按位置將原方法列為 Boundary。使用 3I-1 原生 Verilator __VforceEn/Val/Rd 與 DPI 狀態監測。b1/w4.vlt 及 b1/w4.cpp 由 gen.py、compile.py 產生，額外支援四個 Core 內部節點與 73-bit WritePreview 的低 64 位元。未修改 CPU、Guard、既有 TB、Runner、Config 或 Workload。--assert 開啟，使用原 CVW_NATIVE_FAULT 對預期植錯的終止契約。Force 不寫入 Fault、MATCH、Authorization、Ready、Q 或 RAM。此為擇點持續 Force，非暫態翻轉或任意 CPU 節點覆蓋。

- testbench.dut.core 或 core_b 的 lsu.bus.dcache.ahbcacheinterface.LocalHADDR 在加 Beat 偏移前，PreHWDATA 在 Cache 選字後、wdreg 前，genblk3.BusByteMaskM 在 strobe register 前。見 src/ebu/ahbcacheinterface.sv:97–129。第四點為 wallypipelinedcore 內 LSUHBURST 到 EBU 的控制線。未注入 Cache SRAM、CPU 暫存器或 ALU。各案核對 sel_writeback、BeatCount、LSUSelect、IFUSelect 與 Guard 觀察結果。
- EBU 經 LSU grant 資格化 Preview，首筆 NONSEQ 沒有有效 Preview，使用下一 Data Phase 的 Raw。後續 SEQ 可同 Edge 完成舊 Owner、比較並授權下一筆。src/ebu/ahb_lockstep_guard.sv:79–113 比對 Preview 及 Late Raw，src/ebu/ahb_lockstep_output.sv:114–145、221–226 驅動保存的 Owner Q。控制錯誤 LSUHBURST 5→4 會使該側 Preview 無效，進 Saved 後 Comparator 鎖存 0x8。這是違規控制負測，與合法 Skew 分開。
- force-ledger.csv 記錄候選、Force 前後值與 post-eval Detection。analyze.py 用 fst2vcd 取同一 Force 時間更新前和下一 Rising Edge 更新前的值驗 XOR，對照 A/B/M CSV 與實際 Guard Pin。以 HREADY 且 HTRANS[1] 建立 Address Owner，原 Data Owner 等 HREADY 且無 HRESP 才完成，先結算舊資料。按 Owner 序號檢查 W3 參考時序上的實際授權、接受與 A/B 回覆，另驗證實體 memory.we、word address、din、bwe、Owner Q、逐筆預期資料及 20,480 bytes RAM dump。所有 52 案到鎖存後再觀察 16 拍，隔離結論限此窗口。強制值保持至停止，不宣稱程式在 Fault 後可繼續。

## 實測結果

Verilator 5.036，rv64gc、BURST_EN=1、RAM_LATENCY=0、W2 RAM，三個參數皆 1。無隨機刺激，無顯式 Seed。W3 共用 Dirty ELF 與 Reset Release 至 retired tohost 且排空的 ROI。重新跑原 111 Binary，另建 W4 Binary 關閉注入。後者與 W3 的 CPU、AHB、Guard、Dirty、Physical Writes、RAM Array、Dual Result 逐 byte 相同。各核 439 retired，814 cycles，CPI 1.854、Stall 291；168 個 AHB Owner，各側 168 回覆。8 個寫入 Burst 皆 8/12、7 次重疊，共 56 次與 64 次正確 WE，False Mismatch 0。

|位置|訊號|bit|Beat（兩側各一次）|案數|Reason|
|---|---|---:|---|---:|---|
|Native|LocalHADDR|6|0/3/7|6|0x1|
|Native|PreHWDATA|5|0/3/7|6|0x80|
|Native|BusByteMaskM|1|0/3/7|6|0x100|
|Native|LSUHBURST|0|0/3/7|6|0x8|
|Boundary|HADDR|6|0/3/7|6|0x1|
|Boundary|HPROT|2|0/3/7|6|0x10|
|Boundary|HWDATA|5|0/3/7|6|0x80|
|Boundary|HWSTRB|1|0/3/7|6|0x100|
|Boundary|WritePreview|13|3/7|4|0x80|

Requested 53，Activated、Propagated、Detected、Contained 各 52。第 512 筆無候選，RC 3 Not Exercised。44 個授權前案例寫入 0/3/7 筆。8 個 Late Raw 為 HWDATA/HWSTRB Beat 3/7，合法前綴含已授權筆為 4/8。首筆 Raw 是授權前。每個 Fault Case 上游各多接受 1 筆停住，沒有額外下游授權或成功回覆。52 案合計 M 接受、完成、A/B 各回覆皆 2684，RAM WE 188，錯誤或未授權寫入 0。彙總 Owner/WE Ledger 另含 Clean 168/64。Detection 延遲為第一個可見 fault_valid 的 pre-edge 取樣減受影響的 Edge，1/2/3 拍各 32/4/16 案。post-edge 鎖存時點另列，並非提前一拍偵測。

- A_PreHWDATA_3 在 3626 ps Force bit 5，C340（3630 ps）A 預覽低位 03→23，B 仍為 03。C340 完成 Owner 50，Owner 51 未送出，0x80 在 Edge 更新後鎖存。C341 可取樣。只有前三筆合法寫入。
- B_HWDATA_3 的 Owner 51 已於 C340 授權並接受。3636 ps Force，C341 RAM 以 Q 0x5a17000000000003/ff 寫 0x80002018，B Raw 為 0x5a17000000000023。當拍回覆 Owner 51，Owner 52 無下游接受。這一筆已生效，無 Rollback。

[授權前時序](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/audited/A_PreHWDATA_3/timing.svg) · [Late Raw 時序](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/audited/B_HWDATA_3/timing.svg)

## Regression、限制與後續

- b1 Lint、Generate、Build RC 0，未見 Warning/Error。重用核對來源雜湊的 3I-1 舊 00/11 Binary，2 Clean、16 Fault 通過，2 missed RC 3。W2 Synthetic 使用 W3 重建的 W2 Binary 與矩陣 135 案、140 分段 PASS，含 A/B 各延遲 1、2、4 拍。未用合成結果填補真核 Skew。真核缺可延遲單側並正確維持 AHB Owner/Credit 的介面，Pending。
- 第一次彙整誤算總數，collect.py RC 1，保留原碼與 collect-failure.md。aggregate.py 逐側、逐訊號、逐 Beat 驗完整集合與 SVG。沒有調整任何交易或安全預期。手動示範 manual-3Tmabm、probe、tx52、c340 不重複計數。--transaction 52、--cycle 340 與 --beat 3 在 B_PreHWDATA_3 的 Force、AHB、Guard、實體寫入 CSV 一致。
- 兩核同錯、Guard、Q、Shared Uncore 內部故障無獨立黃金硬體比對保障。硬體 Timeout、Recovery、Rollback、通用跨 Burst 與完整 F2b 仍未完成。先審查本次範圍，再決定真核合法 Skew 方案。未進行下一步。

# Step 3I-1 WSL 手動操作

## 進入環境與選擇模式

從 Windows 開啟 PowerShell，輸入 `wsl` 進入既有 Linux 發行版。以下 Bash 命令從 Repository 根目錄執行。本次實驗於既有 WSL Bash 完成。自 Sandbox 反向呼叫 Windows `wsl.exe --status` 受 Vsock 權限限制，PowerShell 啟動流程由操作者端執行。需要本機 Verilator 5.036、Python 3、C++ 編譯器、`fst2vcd`，以及既有 3H-3 Source Manifest 與 Dirty Writeback ELF。 [WSL 呼叫 Log](../artifacts/ahb-lockstep-step3i/3i1-run-001/cli/wsl-status.log)

```bash
cd /home/tingniu94/cvw
python3 tests/ahb_lockstep/run_3i1.py --help
r=artifacts/ahb-lockstep-step3i/3i1-run-001
```

既有 Binary 在 `$r/build-00`、`$r/build-11`。若需重新 Build，選新的父目錄。首次執行某個不存在的 `--build` 目錄也會先 Build。每個 Mode 建一次，後續的 Fault 參數全由 Runtime 指定。

```bash
build_root=$(mktemp -d "$r/manual-build-XXXXXX")
python3 tests/ahb_lockstep/run_3i1.py --mode 00 --build "$build_root/build-00" --build-only --jobs 2
python3 tests/ahb_lockstep/run_3i1.py --mode 11 --build "$build_root/build-11" --build-only --jobs 2
```

## No Fault、手動 Fault 與安全 Release

每次用新 Output Directory。下方使用本次驗證過的 Binary。

```bash
out=$(mktemp -d "$r/manual-XXXXXX")
python3 tests/ahb_lockstep/run_3i1.py --mode 00 --build "$r/build-00" --output "$out/no-fault-00" --no-fault
python3 tests/ahb_lockstep/run_3i1.py --mode 11 --build "$r/build-11" --output "$out/no-fault-11" --no-fault

python3 tests/ahb_lockstep/run_3i1.py --mode 11 --build "$r/build-11" --output "$out/write-data" \
  --fault --target B --location ingress --type data --signal HWDATA --bit 3 --cycle 334 --duration 16 --release stop
python3 tests/ahb_lockstep/run_3i1.py --mode 11 --build "$r/build-11" --output "$out/read-seq" \
  --target B --signal HADDR --value 80002108 --cycle 26
python3 tests/ahb_lockstep/run_3i1.py --mode 11 --build "$r/build-11" --output "$out/release" \
  --target B --signal HWDATA --bit 4 --transaction 53 --release reset
```

- `--transaction` 是目標 Core 的 1-based 有效 Address Acceptance 序號，含取指／資料；Guard Owner 為 0-based。`--cycle` 是共同 ROI 的 0-based Edge，選 Address／HPROT 時必須命中第一次有效呈現，選 HWDATA／HWSTRB 時必須命中該 Write 的首個 Data Edge。兩種 Trigger 擇一。Mode 11 的 Read SEQ 範例於 26 開始，29 才接受。29 已在等待，指定 29 會回報未命中。
- `--signal` 支援 HADDR（56 bit）、HWDATA（64 bit）、HWSTRB（8 bit）、HPROT（4 bit）。`--bit` 從 0 起算，或用 `--value` 指定 Hex 完整替換值。 `--type` 可省略，Runner 由 Signal 判定，或填相符的 `address/data/control`。
- `--duration` 是 Detection 後 8–128 Cycles 的觀察窗，預設 16。 `--release stop` 開始 Force 後保持到結束。 `--release reset` 觀察完才請求 TB Reset，Guard 的 HRESETn 已低且 Reset 滿兩個 Rising Edges 後解除 Force，仍在 Reset 中結束。此模式用於驗證訊號重新由 RTL 驅動。
- Exit Code 0 表示 Simulation 與 Replay 均通過。2 表示設定非法，3 表示無合法命中或未改值。非零的其他結果依 `simulation.rc`、`replay.rc` 與 Log 排查。

## GTKWave 與帳本

```bash
cat "$out/write-data/verification.json"
cat "$out/write-data/force-ledger.csv"
gtkwave --dump="$out/write-data/performance.fst" --save="$out/write-data/native-fault.gtkw"
```

對照 `force-ledger.csv` 的 time_ps 與 Cycle。 `fi_status` bit 0 表示已施加、bit 1 表示 Force Active、bit 2 表示 TB Reset Request；`fi_mask` 是實際改變的 bits，`fi_value` 是 Force Value。這些是 TB 在 Rising Edge 記下的狀態。看 `A_H*`、`B_H*` 的 post-force 值並對照 `FORCE` 上的 original 欄，該欄只保存施加前的即時值。再看 `preview_match`、`fast_accept`、下游握手、`compare_fault_reason`，以及 `memwriteD`。 `fault-owner-replay.csv` 匯總各 Owner 的 A/B 與下游握手，`ram-compare.csv` 可逐 Byte 比較。 [既有可開啟的 FST／Save File](../artifacts/ahb-lockstep-step3i/3i1-run-001/verified/11-read-seq/) · [CLI 實測](../artifacts/ahb-lockstep-step3i/3i1-run-001/cli/)

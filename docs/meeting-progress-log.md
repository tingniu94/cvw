# Meeting progress log

## 2026-11-11 — Performance Baseline Phase 1

Source HEAD `0837d6a98`, branch `ahb-lockstep-step3`. Prior Step 3B remains unchanged. Current uncommitted implementation diff can be reviewed with `git diff -- testbench/testbench.sv`; newly added monitor/test/docs are untracked. No commit or push.

Read-only inspection used `git status --short`, `git branch --show-current`, `git rev-parse HEAD`, `git cat-file -t`, `rg`, `sed`, `cat`, `ls`, `which verilator`. Inspected testbench reset/completion FSM, CSR retirement/counter logic, core stalls, SoC AHB signals, Verilator Makefile, previous Step2 command documentation, and Hello input paths.

Design: passive pre-NBA observer; dynamic S-inclusive/E-exclusive ROI; old AHB data completion before new address acceptance; latency accounting only for complete beats; independent retirement plus CSR diagnostic checks. Full design is in `performance-baseline.md`.

Added draft monitor, directed unit test, and testbench integration. Actual build command is recorded in the design document. Build failed with three WIDTHTRUNC and two INITIALDLY warnings. Log: `artifacts/performance-baseline/run-001/unit-build.log`. Root causes: integer conditions need explicit comparisons; NBA boundary stimuli must be driven from a clocked process rather than an initial block. These fixes have NOT been applied because the user requested stopping on unexpected errors.

Unit tests: not run. Functional verification: Pending. Waveform: Pending. Original/Step2 comparison: Pending. No performance data inferred from historical artifacts.

Preserved pre-existing modified `tests/riscof/config.ini`, artifacts/backups, waveform directory, and untracked Guard/source backup files. Read-only config SHA256 at stop: `865a6f85b2dc335a82bbc2e306bebd3e2050f04d757cbe5f86f2694f3e45a777`.

Next steps: resolve the reported Phase1 warnings, verify directed expectations and missing corner cases (including pending at E and CSR mismatch detection), then run Phase1 tests successfully before creating isolated baselines. Record exact source/instrumentation/config/input hashes and commands; validate loaded-file paths, UART and normal termination; produce JSON/CSV and automatic comparison without changing test conditions to force equality.

Meeting summary: instrumentation design and draft are available for review; no measured performance conclusions yet. The first verification gate exposed simulator timing semantics in the directed test, so Phase2 was intentionally not started.


## 2026-11-11 — Problems & Solutions: warning repair

Read original run-001 failure log. Fixed 3 integer-condition width warnings with full-width comparisons; no narrowing casts. Moved reset/ROI end NBA stimulus from initial into a posedge process with requests prepared at negedge. ROI and counter definitions unchanged. Modified this turn: monitor, unit test, performance-baseline.md, this log. No functional RTL/config changes.

Verilator 5.036, timing/assert enabled, 1ps/1ps. New run-002 preserves all prior artifacts. First build blocked by ccache sandbox write; same build succeeded after escalation, zero warnings. Initial normal launch had wrong relative path (exit127), corrected launch PASS. Exact commands and all problem locations documented in performance-baseline.md.

Normal test: 23 cycles / 20 retired, CPI 1.15, S25/E255ps; all normal scenario/cycle/latency assertions PASS. AHB accepted13/completed12/cancelled1, waits4, latency sum16/min1/max3. Bus-reset cancellation PASS. CSR per-edge cross-check mismatches0 despite injected inhibit/write. Evidence: run-002/unit-normal/performance.json, simulation-run.log, performance_monitor.vcd.

CPU-reset abort branch FAIL at line79 (250ps): assertion still checks the NBA assertion edge instead of waiting for the next pre-edge reset sample. No abort result JSON emitted. Stopped as requested; did not adjust expectation or continue Phase2. Evidence: run-002/unit-abort/simulation.log and performance_monitor.vcd. Next step: review/fix abort assertion timing, then verify complete Phase1 before baselines. Pending-at-E coverage remains an additional outstanding test from prior meeting notes.

Diff whitespace check PASS; config hash unchanged; no commit/push. Original-vs-Step2 performance table remains Pending. Meeting conclusion: build warnings solved; normal directed test validated; Phase1 not fully complete due to abort-test timing failure.


## 2026-11-11 — Problems & Solutions: CPU reset abort repair

Root cause: test checked at250ps, before monitor could sample reset high at255ps. Reset asserted by NBA at245ps, so245ps correctly remains part of the partial ROI. Monitor reset logic requires no change.

Changed only unit test code: assert pre-reset edge behavior, wait until after reset sampling, then check aborted/done, pending cancellation, exact partial counters and beat conservation/latency. Recheck frozen counters across held reset and subsequent release with active stimuli. Updates also made to these two documentation files. Full event schedule and actual commands in performance-baseline.md.

New artifacts run-003. Sandbox build encountered ccache read-only filesystem; identical escalated build PASS zero warnings. Normal PASS, abort PASS, cycle/latency assertions PASS, git diff --check PASS. Normal JSON identical to run-002. Both S25/E255ps,23cycles/20retired. Abort accepted14/completed12/cancelled2/pending0, aborted1, frozen through315ps. Aborted ROI remains invalid for baseline. CSR reset model cleared, monitor partial evidence preserved.

Evidence: unit-build-escalated.log, unit-normal/simulation.log, unit-abort/simulation.log, both performance.json and performance_monitor.vcd under run-003; verification-summary.json records post-checks. No prior artifacts overwritten; config and monitor hashes unchanged. No commit/push, no functional RTL change.

Meeting summary: all existing Phase1 normal/abort tests PASS; NBA reset timing problem solved with testbench synchronization only. Stopped at Phase1 as requested. Phase2 Original/Step2 comparison Pending; dedicated pending-at-normal-E case remains an explicitly documented coverage limitation.

## 2026-11-11 — Pending-end closure and fair Original/Step2 baseline

Requested scope completed. Branch still ahb-lockstep-step3, HEAD0837d6a98; all existing working-tree state preserved. No commit/push, config edits or functional RTL changes.

Step0: added PENDING_END branch to existing directed unit bench. Last beat waits while TestComplete rises in NBA245ps; excluded E255ps presents ready/valid but neither completes nor accepts. Verifies done1/aborted0/pending1, accepted13=completed11+cancelled1+pending1, latency sum15/mean15÷11, and frozen state after E. Normal/Abort/Pending all PASS, zero unit build warnings. New evidence run-004. This resolves the prior coverage limitation.

Preflight: Original be4b5af64c7ad1bb361636ade49bdfeb43bd847d and Step2 8ff5bf2471d51e45a3317768e04aac4bb97d3ee0 have identical testbenches and rv64gc/shared configuration. Common retirement/stall/CSR hierarchy and downstream bus observation point need no adapter. Existing Hello files copied from examples/C/hello, no ELF rebuild. All five files hashed before/after each operation, RAM memfile/addr/lab point at identical shared absolute paths.

Isolation: git archive exports including exact Ethernet submodule into independent run-005 sources, no checkout/Git metadata mutation. Snapshot exact uncommitted monitor/integration/test with hash527ba6cae304931cb87746e12c6cae8be20f956f0daf57f8e789111eb926f6b7. Version manifests record complete source/config/archive hashes. SHA256 checks after runtime PASS. Source commits unmodified except identical testbench instrumentation.

Problems & Solutions: first preparation in run-004 stopped because snapshot boundary omitted one trailing blank line, making strict original-testbench check fail. Inspected unified diff: blank line only. Included insertion trailing blank in extraction; new run-005 prepare PASS. No semantic difference ignored. Unit build had ccache sandbox read-only failure; exact escalated rerun PASS. Baseline builds used approved escalation for same known ccache requirement. No warning suppression or RTL workaround.

Actual driver commands: run_baseline.py RUN prepare, then build --version original/step2 and simulate --version original/step2; verifier verify_waveform.py per runtime and summarize_performance.py RUN. Full shell commands and expanded build/runtime argv/cwd/env are in performance-baseline.md and each version's command JSON. Tools: Verilator5.036, explicit --timing --assert --timescale1ps/1ps, rv64gc, MAKE_VCD1, clock10ps. Unit and baseline build logs have zero warnings/errors.

Measured table:

| Metric | Original | Step2 | Difference / overhead |
|---|---:|---:|---:|
| Cycles | 11589 | 11589 | 0 / 0% |
| Retired | 5762 | 5762 | 0 / 0% |
| CPI | 2.011280805 | 2.011280805 | 0 / 0% |
| Any pipeline stall | 5500 | 5500 | 0 / 0% |
| AHB accepted/completed | 1541/1541 | 1541/1541 | 0 / 0% |
| AHB stall | 1253 | 1253 | 0 / 0% |
| AHB mean/max latency | 1.813108371/2 | 1.813108371/2 | 0 / 0% |

Both UART files byte-identical (Hello Wally and0–9), normal finish, no fatal/timeout. Independent VCD replay confirms S230ps/E116120ps, historical reset/TestComplete timing, all counter metrics, identical ROI transactions and reset/completion transitions. AHB histogram288×1cycle+1253×2cycles=2794 total. Both CSR inhibit/write0 and update mismatches0; mcycle/minstret deltas11589/5762 agree with independent counters. No unexplained performance differences.

Key evidence: run-004 unit logs/JSON/VCD; run-005/{original,step2}/build.log, simulate.log, runtime/testbench.vcd, runtime/logs/uart.out, runtime/performance.json, runtime/waveform-verification.json, runtime/roi-transactions.json; root performance.json, performance.csv, comparison.md, waveform-comparison.json, manifests and instrumentation-working.diff. Scripts saved with artifacts. Full metrics and SHA256 values in performance-baseline.md.

Git review: changed testbench integration; added monitor/unit/three Python tools/two docs. instrumentation-working.diff includes new untracked code so review does not require a commit. Config hash remains865a6f85b2dc335a82bbc2e306bebd3e2050f04d757cbe5f86f2694f3e45a777. git diff --check PASS.

Meeting summary: Phase1 boundary coverage closed, Phase2 fair baseline complete, zero measured overhead for A-only combinational Guard on Hello/rv64gc. Results do not imply physical frequency/area/power or Step3 dual-core performance. No remaining failure in requested scope. Future work: additional workloads/configurations and eventual dual-core integration; these are not claimed complete or required for this baseline.

## 2026-11-11 — Step 3C Dual Ingress + Request Alignment

**完成並驗證 PASS**。本次起點 HEAD `782dbddeee15fdbcd19f898a21302f9edddb5dc9`、branch `ahb-lockstep-step3`；未 commit/push。原 Performance Baseline（Original vs Step2 Hello cycle overhead0%）保留，不重跑、不延伸為 Step3C overhead結論。

Architecture：先核對 Step3A/3B文件、原 ingress RTL、現有 unit/controller測試、performance文件與meeting歷史。Step3B實際每側只有1個pending slot；Read進OFFER，Write下一拍CAPTURE_DATA後才OFFER；req/rsp handshake分離、response沒有epoch/tag。可安全用兩個原樣Ingress加原子ready/valid join延伸，不需要修改CPU/EBU/Guard或Ingress。

新增 `ahb_lockstep_dual_ingress.sv`、`ahb_lockstep_pair.sv`。pair_valid表示兩側完整OFFER，pair_ready只表示consumer credit，不是match/allow。兩側同緣dispatch，兩份saved payload/seq原樣交Step3D；本階段不比較payload，不搜尋相同地址，不合併重複地址。沒有Shared Uncore輸出。兩側獨立response接線只供測試stub／未來Step3E，沒有功能性Response Distribution。

Counter：pre-edge A_req_valid XOR B_req_valid 計 peer wait；分A/B。兩側都valid但pair_ready0只計pair_backpressure。Common reset清零，counter不觸發timeout或issue。Read/Read和Write/Write同到都計0；同到Read/Write有1拍data-capture availability差，不是payload mismatch。沿用既有AHB雙相位與Performance ROI定義。

Directed results：125 cycles、244 counter checks、18 pairs；A/B各accept20、complete17、reset_cancel3，無pending／重複／錯序。18中1對dispatch後reset取消，其餘17對完成；各側另2筆dispatch前取消。Simultaneous Read0、Write0、Aearly1→1、Aearly4→4、Bearly3→3、Write skew2→2；both-valid backpressure5時peer wait0；skew3+backpressure4則分別3與4。測試還涵蓋不同payload照樣handoff、3-bit seq wrap、重複相同地址、A先完成並接受n+1但B仍等n時不錯配，以及四種reset與EMPTY stray response/IDLE/BUSY。

舊 Step3B regression：原unit46cycles、accepted9/dispatched8/completed7/cancelled2；single controller2次完成；cache controller8次完成與cache_ack1。全部build/runtime PASS，32-bit lint PASS，零Warning。原Step3B檔案未修改。

實際主命令：

```bash
python3 tests/ahb_lockstep/run_alignment.py artifacts/ahb-lockstep-step3c/run-002
python3 -m py_compile tests/ahb_lockstep/run_alignment.py tests/ahb_lockstep/summarize_alignment.py
git diff --check
```

Verilator5.036，--binary --trace --timing --assert --timescale1ps/1ps，clock10ps。每個build/lint/simulation/regression/verifier的argv/cwd/exitcode保存於run-002的command/result JSON。初次run-001 ccache遇sandbox唯讀，核准相同命令升權後成功；原log保留。完整最終runner用新run-002，不覆蓋舊證據。

Problems & Solutions：以完整req_valid而非pending_valid辨認Write Data尚未完成；採用原slot持有payload避免新增FIFO或半pair消耗。Testbench首次simulation前靜態校閱發現async counter reset先於reference edge flush，改為reset解除時比較pre-edge、reset edge後比較全零；不修改RTL語意。無測試simulation失敗、無warning suppression。未發現需大幅修改既有架構的不相容。

Evidence：`artifacts/ahb-lockstep-step3c/run-002/summary.json`、alignment-build.log、alignment-simulation.log、verification.log；unit/alignment.vcd、alignment-cycles.csv、pairing-cases.csv；step3b-regression/summary.json與原unit/controller logs/VCD。Waveform windows包括Aearly4 125–195ps、Bearly3 205–265ps、backpressure 465–545ps、asymmetric response 895–995ps、reset 1005–1175ps；GTKWave設定 `docs/waveforms/ahb-lockstep-step3c/alignment.gtkw` 已核對VCD header，未產生GUI截圖。

變更：新增兩個RTL、alignment_tb、runner/summarizer、`docs/ahb-dual-core-step3c.md`、waveform設定；本meeting log只追加。6946個原source/tests/docs/backups/evidence先核對全數hash未變；追加後另檢查舊meeting log前綴不變，其餘舊檔維持hash一致。最終Git diff/status與來源snapshot另保存。config.ini原修改、未追蹤guard/backups與所有舊artifacts保留。

Meeting可報告：雙Ingress可在A/B skew與backpressure下形成正確有序pair；peer wait/backpressure已拆開且有directed實測；原Ingress/controller regression無退步。限制：只有synthetic AHB與test completion，無第二Core、Comparator/Gate、Uncore side effect、timeout/fault policy、真正Response Distribution。32-bit只lint；Verilator二態，不宣稱Formal/STA。Response仍需共同reset flush，任意延遲的stale response不在當前能力內。

下一步：Step3D保存並比較pair payload，match前禁止issue；Step3E處理單份Response保存、pair identity、雙側恰好一次消耗與共同reset。詳細技術與介面契約見新Step3C文件。目前請求範圍無未解決測試錯誤。

## 2026-11-11 — Step 3D Saved-Payload Comparator

**完成並驗證PASS**。起點/最終branch `ahb-lockstep-step3`、HEAD `55ed74182345d855fc02c284d0a9ec794e7de91a`。沒有commit/push、CPU/Uncore/Step2Guard/Step3B/C/Performance功能修改。

Step0證據：重播舊Step3C CSV，1145ps兩側接受、1155ps pair handoff；舊VCD顯示1160ps共同reset，1165ps是ledger reset sampling edge。該pair尚未response所以各取消1筆。每側18handoffs=17complete+1posthandoff取消；20accept=17complete+3cancel，另2筆在handoff前取消，最終pending0。分析保存run-001/step3c-accounting.json與run-002/step3c-reset-waveform.json，無交易遺失，不修改Counter定義。

Architecture：新增一筆registered Comparator result slot，從既有pair_valid/ready接收兩份完整saved payload。pair_ready只依EMPTY credit，不依match；接收後registered MATCH或sticky FAULT。MATCH經match_valid&&match_ready正常交付一次；Fault有獨立fault_valid/reason/A/B snapshots，正常valid永遠0，until common reset。原ingress停WAIT_RESPONSE，不假裝Core已收到成功或Error。真正Output Gate/Uncore master/Response Distribution留Step3E。

比較：addr/write/size/burst/prot/trans/lock完整equality；兩側皆Write才比完整data/strobe，strobe0的data仍比較。Read忽略write lanes，HRDATA/HRESP不在request介面。先檢查A/B local_seq=pair_seq與valid beat；不具同ordinal或IDLE/BUSY不進payload比較而fault。11-bit reason mask可同時記錄多項差異。

實際主命令：

```bash
python3 tests/ahb_lockstep/run_compare.py artifacts/ahb-lockstep-step3d/run-002
python3 -m py_compile tests/ahb_lockstep/run_compare.py tests/ahb_lockstep/summarize_compare.py
git diff --check
```

Verilator5.036，--binary --trace --timing --assert --timescale1ps/1ps，clock10ps；ccache需sandbox外寫入，runner核准升權執行。run-001另保存兩個零warning lint與preflight。完整argv/cwd/exitcode、width matrix與source snapshot都在artifacts；沒有異常build/simulation failure或warning suppression。

Unit實測：56/64/8/32有216cases/7MATCH/209fault；34/32/4/32有158/7/151；32/32/4/8有108/7/101。共482cases、21normal dispatch、461fault零normal dispatch。每width另有1個pending MATCH reset取消，總485accept=21dispatch+461fault+3reset-cancel。全address/data/strobe/seq/size/burst/prot bits皆注入；direction/lock/transfer、Read忽略write lanes、重複地址、multiple reasons、backpressure stable、sticky fault拒收新pair/reset recovery皆PASS。Python以完整saved snapshots重新算mask並重播handshake，不只看success字串。

Integration：原雙ingress+join直接接新Comparator，測Aearly3、Bearly2、同到、Write/backpressure4、重複地址、不同順序heads、reset recovery。8handoff/7normal dispatch，兩側各8accept/7complete/1cancel；fault request沒有normal dispatch、response或completion。Response僅由test stub在成功dispatch後產生，不宣稱功能Response Distribution。

原Step3C regression18pairs、每側20accept/17complete/3cancel一致；nested原Step3B unit/controller/cache tests全部PASS。所有build/runtime/離線核對零Warning，git diff --check PASS。

Problems & Solutions：handoff與completion分開計數的reset差異已證實；為防Mismatch握手無診斷卡死，改用fault接收與成功dispatch分流的安全設計，不改舊interface。Read/Write語意分支避免誤報，完整bit sweep排除高位截斷。No drain/refill bypass，fault不自動清除/重試。沒有需重大架構變更的不相容。

Evidence：`artifacts/ahb-lockstep-step3d/run-002/summary.json`、各width build/simulation logs和runtime compare-cases.csv/compare-events.csv/compare.vcd；integration events/cases/VCD；step3c-regression及nested step3b-regression；source-sha256與command/result JSON。技術文件 `docs/ahb-dual-core-step3d.md` 詳列equations、mask、timing。GTKWave comparator/integration設定已對照VCD header，未產生GUI截圖。關鍵窗口：RV64 addr mismatch385–465ps、highest-data-bit12265–12345ps；integration Write255–345ps、fault455–525ps、reset recovery535–575ps。

變更：新增Comparator RTL、兩個TB、runner/summarizer、新技術文件與兩份waveform設定；本meeting log只追加。7010個既有檔案先建立hash，最終允許本log追加且驗舊prefix，其餘7009不變。config.ini既有修改及untracked backups/artifacts保留，沒有Git設定修改或stash/reset/clean。

Meeting可報告：Saved-Payload Comparator與fail-closed fault已完成、461 faults零成功交付、三種width有實際runtime、舊3B/C無退步。限制：只到matched internal request界面，沒有真實MMIO/Uncore Output Gate或AHB Error Distribution、完整Burst policy、四態注入/Formal/STA。下一步Step3E整合唯一downstream transaction FSM與response identity/雙側consumed/error/reset收尾。當前scope無未解決錯誤。

## 2026-11-11 — Step 3E SINGLE Output Gate + Response Distribution

**SINGLE/NONSEQ版本完成並驗證PASS**，不是完整Burst/SEQ支援。起點/最終Branch `ahb-lockstep-step3`、HEAD `effe1a897de3c6e13dc10fd84c8a00c915f4951f`。沒有commit/push或雙Core/SoC整合，原3B/C/D與Performance定義不改。

Preflight核對實際Ingress one-slot/OFFER/WAIT_RESPONSE、pair原子handoff、Comparator registered MATCH/fault、原AHB/APB bridge的Data phase資料需求。metadata在單一outstanding、共同reset flush下足夠，不需修改原介面。Burst只有metadata無context，故matched Burst/SEQ/Lock不降級、不發有效地址，以sticky policy fault拒絕。未宣稱INCR8執行PASS。

Architecture：新ahb_lockstep_guard.sv串接原3B/C/D與新ahb_lockstep_output.sv。Backend保存owner payload/seq，EMPTY→ADDRESS→DATA→RESPONSE→RELEASE；fault後HALTED。Registered MATCH＋supported才authorized；HREADY接受Address一次後轉DATA，下一Address為IDLE，saved Write Data/Strobe保持，不用live A/B。合法MATCH在bus原先HREADY0時保持Comparator backpressure，避免在stalled IDLE改輸出；unsupported可以不碰bus而fault-receive。

Response：只在自己Data phase完成保存HRDATA/HRESP。Atomic ready barrier等兩側Ingress WAIT_RESPONSE都ready才同拍capture一次，buffer到兩側AHB completion前仍有owner。Normal internal capture後下一edge完成；Error由原Ingress重建兩周期ready0/resp1、ready1/resp1。Downstream error sticky fault不阻擋該筆error replay，只禁止之後normal dispatch。Error release同緣next Address保存為quarantine，等待reset。

Fault/reset：mismatch或unsupported沒有downstream acceptance、side effect或假response；兩側停等共同reset。Downstream Error正常回兩側error後HALT；原EBU忽略HRESP，不宣稱trap或恢復。Reset flush全路徑；若slave已完成寫入，prefix效果保留，不rollback。測試在down完成後reset response buffer再讀RAM，驗證prefix仍在。無tag介面仍要求slave共同reset，任意晚到舊response未支援。

實際命令：

```bash
python3 tests/ahb_lockstep/run_guard.py artifacts/ahb-lockstep-step3e/run-002
python3 -m py_compile tests/ahb_lockstep/run_guard.py tests/ahb_lockstep/summarize_guard.py
git diff --check
```

run-001保存preflight hash及零Warning lint。Verilator5.036、--binary --trace --timing --assert --timescale1ps/1ps、clock10ps。Runner用新不存在目錄，所有argv/cwd/exitcode/source snapshot/hash保存；ccache需sandbox外寫入，核准升權後執行。沒有build、simulation、assertion或離線verification失敗，沒有warning suppression。

Unit runtime實測：56/64/8有36pairs、27authorized、26down accept/25complete、A/B各23complete、A/B cancel16/15，Read/Write effects10/13，Error2。34/32/4與32/32/4各32pairs、23authorized、22down accept/21complete、A/B各19complete、cancel16/15、effects10/9、Error2。每width有3個mismatch和5個unsupported rejects，全部零downstream交易／假成功。

Counter差異都有reset證據：RV64 36pairs=23完整+8拒絕+5reset；27authorized在ADDRESS取消1→26accept，DATA取消1→25downcomplete，response/release取消2→23upcomplete。24次internal fork中1次fork後、AHB release前被reset，不誤算成功。A39accept=23complete+16cancel、B38=23+15，多1筆A是在pairing時reset僅A已接受。

Latency從pre-edge事件與edge index計算，不修改Performance ROI。Pair首次完整available→authorized、handoff→authorized分別記錄；同edge先舊completion再新accept，reset/reject不混入完整latency平均。Zero-wait Read兩側6cycles、Write7；normal downcomplete→upcomplete2，Error3。Aearly3/datawait2的A/B totals11/8；Bearly2/addresswait2/datawait1為9/11；Write addresswait3/datawait4為14/14。

RV64 23完整pairs的min/mean/max：pair→authorized1/1.130435/4，authorized→downaccept1/1.217391/4，downaccept→complete1/2/5，downcomplete→A/B2/2.086957/3。A端total6/8.130435/14，B端6/8.086957/14。全epochs peer wait8、consumer backpressure3、address stall7、data wait24；其中address2/data1是reset前取消的等待。整合response backpressure0，獨立fork test把單側ready拉低3cycles，兩側均不提前消耗，恢復後各一次。所有數據是Guard Unit latency，**不是CPU overhead**；原Hello Step2 overhead0%不被重寫或延伸。

驗證涵蓋simultaneous/Aearly/Bearly、zero/multiwait、完整data width及所有byte lanes/halfword、readback、高Address bit、upstream oldWrite completion與nextRead Address同edge、IDLE/BUSY、Error replay/quarantine、各種mismatch/policy reject、pairing/MATCH/address/data/response/release reset。Slave byte RAM與獨立shadow ledger比對data/status/effect count；Python獨立重播事件與latencies。原Step3D482cases/461faults、原3C18pairs、原3B unit/controller/cache regression全部PASS，零Warning，git diff --check PASS。

Evidence：`artifacts/ahb-lockstep-step3e/run-002/summary.json`；各width build/simulation logs和runtime guard.vcd、guard-events.csv、transactions/cancelled-upstream JSON、latency.json/latency.csv；fork logs/VCD；step3d-regression與nested3C/3B證據。GTKWave guard/fork設定已核對VCD header，未啟動GUI或截圖。重要窗口35–95ps zero-wait Read，605–745ps Write stalls，1625–1775ps release/next Address，1785–1855ps mismatch，2495–2635ps Error，3045–3115ps已完成prefix後reset。

新增兩個RTL、兩個TB、runner/summarizer、新Step3E文件與兩份waveform設定；既有meeting log只追加。7129個舊檔hash先保存，最終驗7128原檔不變與本log舊prefix完整。tests/riscof/config.ini、未追蹤備份、舊artifacts保留，未修改Git設定或stash/reset/clean。

Problems & Solutions：單owner＋明確Address/Data/RSP/release狀態避免把同個HREADY當兩種完成；預存Write Data避免當前HWRITE0丟資料；response buffer/barrier避免A先消耗或B拿錯response；HREADY0之前的IDLE保持用consumer credit安全延後；Error replay不被sticky fault一起擋掉。無重大interface不相容或非預期驗證錯誤。

Meeting可報告：SINGLE Output Gate與真正A/B response路徑完成、match前零下游交易、所有byte lanes/寬度及fault/error/reset有證據、unit latency與backpressure分類清楚、舊3B/C/D無退步。限制：尚無burst/BUSY scheduler、有效downstream多筆pipeline重疊、實際Uncore/雙Core、四態/Formal/STA；不宣稱rollback或CPU recovery。下一步先補burst context與實際Uncore wrapper驗證，再考慮受控SoC整合。

## Step 3F F1 — Burst Context / Validator（2026-11-23）

沿用HEAD 8b4c9a1ef，依確認方向保留原始INCR8；只新增獨立Validator，不改Output Gate、CPU、Cache、EBU、BURST_EN及既有Performance ROI。實作ahb_lockstep_burst_context.sv；新增burst_context_tb.sv、burst_context_compare_tb.sv、run_burst_context.py及docs/ahb-dual-core-step3f.md。

Architecture：Registered MATCH Saved Payload＋consumer credit→Validation→authorized/rejected；READY→ADDRESS→DATA→READY，Burst Context跨8筆保存。NONSEQ建立、SEQ逐筆地址/HSIZE/HWRITE/HBURST/HPROT驗證，Alignment、1KB及Address Overflow檢查，Lock/未支援Burst保留拒絕。ENABLE_INCR8預設0。down_accept與down_complete獨立，不能用裸HREADY；第8筆Address後仍active、accepted8/completed7/index7，最後Data完成才清active。BUSY/IDLE不建立有效命令、不推進Index；end_burst是未來Scheduler明確事件，不把無Request當過早結束。既有Ingress沒有idle/busy token，F2須建立Adapter，本輪不偷偷擴充Ingress。

Fault為Sticky，compare_fault阻止新授權；已授權的舊Data仍可完成記帳。無Rollback／Recovery／真實Error Distribution。未接入Guard，不宣稱F2或真實雙Core完成。

命令：`python3 tests/ahb_lockstep/run_burst_context.py artifacts/ahb-lockstep-step3f/run-007`；`python3 tests/ahb_lockstep/run_guard.py artifacts/ahb-lockstep-step3f/regression-001`；`git diff --check`。完整argv/cwd/toolchain/hash均保存在各執行目錄。Verilator5.036、--binary --timing --trace-fst --assert --timescale1ps/1ps，Clock10ps，Falling Edge驅動/Rising Edge後#1檢查，無NBA Race。

結果：F1 AW56/DW64 32cases、AW34/DW32 30cases、AW32/DW32 30cases、舊模式10cases、真實Comparator接入1case全部PASS，共103。Read/Write所有合法HSIZE、合法1KB尾端、非法地址/Control/Sequence/Alignment/Burst/Lock、提前結束、Reset、credit、最終Data Pending、錯誤Event Ownership均有Assertions。每個完整Burst Epoch授權/接受/完成各8次。Console accepts/completes為raw刺激含刻意孤立錯誤事件，不拿它當合法transaction總數。真實Comparator將相同非法A/B判MATCH後，Validator仍阻止Boundary違規。Step3E及巢狀3D/3C/3B全部PASS，最終所有Build零Warning。

Problems & Solutions：run-001位寬Warning以正確寬度literal/運算修正；run-002 ccache sandbox寫入失敗以獲准外部Build處理；run-003初版PASS後補強全HSIZE及final beat index。run-004 VCD SIGSEGV，debug-001排除單純Stack上限，debug-002 ASAN定位VerilatedVcd::printStr/emitTimeChange null寫入及Timestamp Flush指標問題；run-005註解被解析為directive；run-006 dumpflush未生成有效呼叫，仍crash；改FST完整Waveform後run-007全PASS，未減少測試／Assertions，未改RTL語意或工具安裝。失敗Log、VCD、ASAN資料完整保留。

Evidence：artifacts/ahb-lockstep-step3f/run-007/summary.json、final-verification.json、各組*-build.log/*-simulation.log、source-snapshot/hash、rv64/rv32/explicit32/legacy的burst-context.fst與compare/compare-validator.fst；regression-001/summary.json及巢狀Regression Logs。技術文件包含State/Timing Table、介面責任、限制、命令及Debug過程。最終Git狀態／新增檔案統計另存final-verification.json；既有config.ini修改與backups/artifacts保留，未Commit/Push。

Meeting可報告：F1合法性與Address/Data分離完成，最終Data Pending不可誤認Burst完成，相同非法雙側資料不能繞過檢查；舊3B～3E無退步。下一步待確認後F2串接保守單Outstanding的INCR8/BUSY Backend，再做完整Controller/Uncore測試；本輪停止，不直接實作F2。

## Step 3F F2 — INCR8 Output Gate / BUSY Scheduler（2026-11-23）

Preflight依序執行git branch --show-current、git status --short、git log --oneline -6，確認ahb-lockstep-step3/8b4c9a1ef。既有F1與Meeting Log未提交、config.ini既有修改、未追蹤Artifacts/Backups保留；原始檔與Hash存f2-preflight-001。

F2最小修改Output/Guard加入ENABLE_INCR8預設0；Burst模式把Registered MATCH交原F1驗證，Backend同拍保存Owner Payload。首NONSEQ、後七SEQ、HBURST5，前七筆後以BUSY/下一Expected Address等Peer/Response/Consumer；第八Address後IDLE但保留Pending Data/Response。HWDATA/HWSTRB來自Owner，不依live A/B；M_HREADY沒有直接廣播上游。SINGLE原路徑保留，F1/Ingress/Pair/Comparator/CPU/Cache/EBU/BURST_EN/ROI不變。

Interface限制在實作前已說明：F1單Outstanding，不支援下游Address Acceptance與舊Data Completion同Edge；以BUSY排程避免重疊，不能把0次下游Overlap報PASS。上游Ingress真實同Edge Completion/Acceptance已測2次，包含最後Burst→SINGLE。end_burst接0，由Scheduler確保僅八Address後IDLE，沒有捏造live IDLE/BUSY Token。

實際命令：run_burst_output.py artifacts/ahb-lockstep-step3f/f2-run-004；summarize_burst_output.py同目錄；run_burst_context.py artifacts/ahb-lockstep-step3f/f2-f1-regression-001；run_guard.py artifacts/ahb-lockstep-step3f/f2-regression-001；git diff --check。完整argv、工具版本、cwd、Exit Code、Source Snapshot/Hash保存。Verilator5.036、F2 FST/Timing/Assert、Clock10ps。

結果：AW/DW/SW56/64/8、34/32/4、32/32/4全部PASS。每組4個完整Burst32beats、4個SINGLE、1筆後續Fault前綴，共37次Auth/Down Accept/Down Complete/A Complete/B Complete；Policy Reject2（Boundary/中途地址），另有Comparator Mismatch及無Peer停等。Zero-wait Read/Write與逐Beat Wait Read/Write、Peer Skew±0～3、BUSY/Byte Lane/Strobe/Readback/Response/最後Pending/Data Owner Stability均有Scoreboard與Assertions。Python獨立按Epoch/Owner重播37個唯一Owner。每組BUSY276、Address Stall31、Data Stall51、Upstream Overlap2、Downstream Overlap0、Beat Latency1～5；BUSY包含Fault等待，非CPU Overhead。

Regression：F1 103案例全部PASS；Step3E/3D/3C/3B全部PASS；最終所有Build Warning0。舊Unsupported政策仍在，沒有刪除檢查或將INCR8變SINGLE。

Problems & Solutions：f2-run-001 ccache sandbox寫入失敗，以獲准外部Build重跑；f2-run-002 RV64 Assertions PASS但Python誤將十進位HBURST當二進位字串，修正解析；f2-run-003三組PASS後補強BUSY Credit及最後Burst Completion/下一SINGLE同Edge測試，最終f2-run-004全部PASS。完整失敗Log保留。沿用FST，不停用Assertions，不使用Warning Suppression。

Evidence：f2-run-004/summary.json、replay-summary.json、final-verification.json，各寬度Build/Simulation Logs及runtime guard-events.csv/events.json/transactions.json/beat-ledger.json/burst-output.fst；f2-f1-regression-001/summary.json、f2-regression-001/summary.json與巢狀Regression。完整架構/FSM/限制記於docs/ahb-dual-core-step3f-f2.md，完整本輪最終Codex回覆與進度訊息另存f2-run-004/codex-response.md及codex-progress.md。

Meeting可報告：受控Synthetic INCR8正常路徑接通、保留NONSEQ/SEQ/HBURST、MATCH+Validation前零有效下游交易、逐Beat守恆與A/B Response一致，既有Regression無退步。限制：下游Pipeline不支援；F3完整Mismatch/Error/Reset/Fault Drain/Recovery待做；沒有Rollback、真實Uncore/雙Core或CPU效能驗證。只完成序列化F2範圍，停止等待確認，不進入F3/3G/Fault Injection。無Commit/Push。

## Step 3F F2b — 架構阻礙確認，停止RTL擴充（2026-11-23）

依序核對branch/status/log，HEAD仍8b4c9a1ef，所有既有未提交/未追蹤資料保留。閱讀F1/Output/Guard/Ingress/Pair/Compare、F1/F2文件及f2-run-004 Owner Ledger後，確認阻礙不只Backend互斥FSM：Ingress單Pending Slot，必須在舊Data Complete→Saved Response→Ingress Capture→上游Complete後才能接受下一Address，之後才有Pair/MATCH。下一合法Saved MATCH不能在舊Data完成前取得。F1放寬事件或Backend加FIFO不會改變這條因果鏈；Writes還受下一Data Phase資料可用性與完整MATCH約束。

依使用者補充的「需大改Ingress/Response契約就停止」條件，本輪沒有改RTL或TB，沒有改F1、沒有製造內部同拍pulse或Backend-only正向測試冒充完整Guard。full_F2_acceptance_complete仍false，F2b實際Downstream Overlap仍0，驗收NOT_MET。

重新執行F1 103cases、F2三組各37完整Owners、Step3B～3E全部PASS，Build/Simulation returncode0，Warning/Error0。Python檢查三組各35條同Epoch相鄰Owner依賴，最短下一Pair比舊Data晚3cycles；FSM各state/HREADY組合互斥。RV64實際115ps Owner0 Data Complete、125ps Rsp Capture、135ps上游Complete、145/165ps下一B/A Address、185ps下一Pair、195ps授權、205ps下一DownAccept，不能稱為同Edge重疊。

BUSY序列化主要影響吞吐量，不因無Overlap就必然破壞AHB；原Controller有HREADY等待支援。但真雙Core/實際Uncore Hello未驗證，不能保證SoC完成。保留現狀風險較小；全路徑Overlap需重新審查Ingress Request取得、Write Data MATCH時點、Response Queue/Owner與跨Burst Context，不保證加Buffer可解決，更不能提前假成功。

Evidence：artifacts/ahb-lockstep-step3f/f2b-run-001/，含Source Snapshot/SHA256、原始preflight/commands、f1/f2/step3e新Regression與巢狀Logs/JSON/FST、architecture-analysis.json、三組causal-ledger、FST匯出VCD及兩張真實波形PNG（非GUI截圖）、Script、summary/final verification、RTL Diff、完整Codex回覆與Evidence ZIP。F2技術文件只追加F2b結果，舊Meeting內容保留。每組Unit數據BUSY276/Address Stall31/Data Stall51/Upstream Overlap2/Downstream Overlap0/Beat Latency1～5，不推論CPU CPI。

Problems & Solutions：無RTL Build/Assertion Failure；本輪失敗的是F2b驗收條件，原因為架構依賴，不以PASS隱藏。無matplotlib，使用現有libcairo將真實FST匯出渲染，不更動環境。Meeting應報告功能回歸穩定、Performance與Protocol正確性區分、完整Payload先MATCH與單Pending架構的因果限制。未進入F3/3G/Fault Injection，未Commit/Push。

## Step 3F — Controller Compatibility Gate（2026-11-23）

目標：以兩個原始ahbcacheinterface/buscachefsm實際生成AHB INCR8，驗證既有序列化Guard，而非人工AHB資料或真Core。Preflight Branch/HEAD仍ahb-lockstep-step3/8b4c9a1ef，保留所有F1/F2未提交內容、config.ini修改及Artifacts/Backups。直接include原rv64gc建立完整P，512-bit Line/64-bit AHB/BURST_EN1，兩組READ_ONLY_CACHE=0/1都測。

新增controller_gate_tb.sv、run_controller_gate.py、summarize_controller_gate.py、render_controller_gate.py及docs/ahb-dual-core-step3f-controller-gate.md。沒有修改任何Guard/CPU/Cache/EBU/Controller功能RTL。Cache端激勵只提供CacheBusRW/Adr/ReadDataWord與Uncached BusRW/WriteDataM；AHB Address/HTRANS/HBURST/HWDATA/HWSTRB全由原RTL輸出。

最終controller-gate-run-004：DCache19cases、106個Pair/Auth/DownAccept/DownComplete/A/B Complete；ICache6cases、42個完整Owner，全部PASS。DCache7個Refill＋5個Writeback，A/B各12 Ack；ICache5個Refill，A/B各5 Ack。獨立Python CSV/FST重播確認24份完整Fetch Buffer快照順序，Writeback40個Cache Word/Strobe正確，另8個SINGLE Byte Store覆蓋全部Lane及最後Readback。同步Zero-wait、A/Bearly、每Beat Address/Data Wait、連續R/R、W/R、R/W、Burst後SINGLE皆PASS，無False Mismatch/Unexpected ERROR/Deadlock。

Data/Address分離：Write在Address接受後原wdreg NBA更新，下一Edge由Ingress保存，即使上游Ready0；Scoreboard驗證資料所屬舊Address。CacheAck必須對應Beat7與A/B最後Completion，下游8筆皆已完成；Ack當拍Fetch Buffer用NBA後FST值核對，避免off-by-one。原Controller生成的連續Burst上游同Edge Completion/新NONSEQ接受：DCache3次、ICache1次；下游Overlap0，不修改F2b full_F2_acceptance_complete=false。

Unit數據：DCache Controller總Edge距離1160、Address Stall180、Data Stall223、BUSY615、PeerWait11、最後DataPending Wait40、Latency1～5；ICache429/69/83/239/5/16/1～5。Pair/Consumer Backpressure本測試0，不假稱非零已覆蓋。ZeroWait單Burst Refill49、Writeback57cycles；Aearly Read89、Bearly Write96、連續R/R168、W/R177、R/W178。非CPU CPI，不修改既有ROI。

本輪重新執行F1 103cases、F2三組37Owners、Step3B～3E全部PASS，保存在controller-gate-regression-001；Final兩組Lint/Build/Simulation全部PASS、Warning/Error0，git diff --check PASS。完整命令argv/cwd/version/exitcode/source hash保留。

Problems & Solutions：run-001 mux路徑錯誤修正為generic/mux.sv；run-002兩個TB fd邏輯AND引發WIDTHTRUNC，改fd!=0，未截斷計數；run-003 ccache sandbox Read-only，獲准外部Build，新run-004兩組首次Simulation即PASS。沒有Guard功能修正。PNG Renderer初版縮排SyntaxError僅修正離線Renderer，無重跑或修改測試結果；使用真FST匯出波形、非GUI截圖。

Evidence：controller-gate-run-004的summary/verification/metrics/beat-ledger/ack-fetch-ledger/events/cases/burst-metrics JSON/CSV、完整Logs、Source Snapshot/SHA256、FST、controller-gate.gtkw、三張PNG、Git Diff、完整Codex回覆與Evidence ZIP。Read末筆495/505/525ps為Address/Data/Ack；Stalled Write末筆2905/2955/2975ps，同樣Ack晚2cycles。

Meeting結論：現有方案A在原始Controller層No-Fault可前進，Read/Write均有完整證據，可以安排下一個EBU Compatibility Gate或F3，但未實作下一階段。限制：尚無原Cache SRAM/FSM/EBU/實際Uncore/雙Core/中途Fault/Error/Reset/Flush；不宣稱Step3G PASS。無Commit/Push，原檔/未追蹤資料保留。

Controller Gate最終補強：run-004通過後，TB僅新增4096 Byte Slave Memory/Shadow逐Byte Assertion及Actual/Expected Dump；最終交付改用controller-gate-run-005，兩組重新Lint/Build/Simulation及獨立FST Replay全部PASS、4096 Byte Dump均一致，原交易數與Latency/Wait統計不變。原run-004保留。原Guard/Controller未修改；Regression仍使用相同未改動的F1/F2/3B～3E來源，結果不變。本輪最終完整Codex回覆、Source Hash、Diff與Evidence ZIP位於run-005。

## Step 3F — EBU Compatibility Gate（2026-11-23）

本輪先核對branch/status/log，仍ahb-lockstep-step3/8b4c9a1ef；保留既有未提交/未追蹤資料與config.ini修改。以兩側各原始ebu/ebufsmarb/controllerinput，搭配四個原ahbcacheinterface/buscachefsm（各側IFU readonly、LSU read/write），接現有Guard與Controlled Slave；只從Cache/Uncached上層輸入激勵，未人工覆寫AHB輸出，未改功能RTL或BURST_EN。

仲裁依Source：同時請求LSU優先，IFUSave保存IFU第一地址，Controller live地址可先進；Restore/Disable直到LSU最後Data的對應HREADY/FinalBeatD條件，才將Saved IFU Address對外接受。Scoreboard分開local Controller與EBU外部accept，按HPROT/Sequence保存Owner；資料始終用舊Data Owner，不用live Select誤判。每側7 Save、527 Restore cycles，所有527 cycles Saved/Live IFU地址不同而保存正確；14個Saved Request各只Forward一次。獨立5312列仲裁樣本核對State/NextState、Select、Disable、Ready gating。

最終ebu-gate-run-005：27cases、236 Pair/Auth/DownAccept/DownComplete/A/B Completion全部PASS，Read171/Write65；IFU12 Refill96beats、LSU9 Refill72beats、7 Writeback56beats、Uncached Read3/Write9。A/B各28 Ack（IFU12/LSU16），42份完整Fetch Buffer快照均MATCH，所有Ack晚於最後Down Data2cycles。同Writeback Line8words讀回、八個Byte Lane同Word讀回0x1032547696b8dcfe、全4096 Byte Dump一致。無False Mismatch/Unexpected Error/Watchdog Timeout。

Cases含同步/近同步IFU/LSU、IFU先/LSU先、Replica A/B偏移、Zero/各Beat Wait、IFU/LSU連續Burst、W→R/R→W、Burst→SINGLE。Skew保留兩側相同上層交易順序；不宣稱任意重排都合法MATCH。Response Barrier同步Capture/Completion236次，非零Consumer BP本Gate沒有發生。

Unit數據：總Edge距離2655、Address Stall423、Data Stall530、BUSY1470、PeerWait8、最後DataPending Wait59、Latency1～5；Pair/Consumer BP0/0、下游Overlap0。保留F2b NOT_MET/full_F2_acceptance_complete=false；不是CPU CPI或整合雙Core Overhead。實際both_read Save2595ps、LSU最後DownData3575ps、Saved IFU Address Forward3595ps，PNG/FST有完整FSM切換。

重新執行ebu-gate-regression-001：F1 103、F2三寬度各37、Step3B～3E及Controller Gate19/6cases、106/42Owners全部PASS。最終Lint/Build/Simulation零Warning/Error，git diff --check PASS。命令、工具版本、cwd、returncode、Source Snapshot/Hash保留。Verilator5.036/Timing/Assert/FST、Clock10ps。

Problems & Solutions：run-001新TB IFUReqDelay階層誤寫，修正為ebufsmarb層；run-002一個WIDTHEXPAND以Operand擴寬修正；run-003 ccache sandbox Read-only改獲准外部Build。run-004 26cases/228首次Sim PASS後補明確Memory Readback，run-005 27cases/236全部PASS；未以改條件掩蓋功能失敗、無Guard/原EBU修正。所有舊Run保留，無Warning Suppression。

新增ebu_gate_tb/run_ebu_gate/summarize_ebu_gate/analyze_ebu_arbitration/render_ebu_gate及docs/ahb-dual-core-step3f-ebu-gate.md；沒有修改Controller Gate原測試。Evidence在ebu-gate-run-005，含Logs/Commands、Events/Arbitration/Owner/Ack/Fetch Ledgers、Memory Dumps、FST、GTKWave、三張真實FST PNG（非GUI截圖）、Hash/Diff、Codex完整回覆與ZIP。Meeting可報告：原EBU仲裁與已測No-Fault序列化Guard相容，可安排F3，仍無真Cache/CPU/Uncore/雙Core/中途Fault/Reset驗證。本輪停止，不進F3/3G/Fault Injection；未Commit/Push。


## Step 3F F3a：Mismatch／Fail-Closed／共同 Reset（2026-11-24）

- 基準：`ahb-lockstep-step3`／`0a6d7cbf0`；未修改 Guard 或原始 CPU／Cache／EBU／Controller／BURST_EN，未 Commit／Push。
- 新增 `f3a_mismatch_tb.sv`、`f3a_output_tb.sv`、`run_f3a.py`；技術說明見 `docs/ahb-dual-core-step3f-f3a.md`。
- Full Guard：三寬度各 336 Mismatch（8 個 Beat 位置、Read／Write 有效欄位、A Early／B Early／同步），合計 1008 PASS；正常 Read 不比對 Write Data／Strobe，三組各一完整 Burst PASS。
- 每寬度 7 個共同 Reset PASS；RAM 不清空，Reset 後以新 Sequence 執行合法 INCR8 Read／Write。每寬度 Auth 1317、Accepted 1316、Data Completed 1313、A/B Completed 各 1311；差異明確對應 1 Address／3 Data／2 Response Reset Cancellation，非交易遺失。
- 每寬度 745 個合法 Write Effects；Mismatch 後新增 Write Effects／RAM Byte Changes／Authorization／Acceptance／假成功 Response 皆 0。第 5 Beat 植錯共 72 個 Write 案例，各保留前四筆合法 Write，後續沒有 Side Effect；沒有 Rollback 宣稱。
- Module-Level：6 種公開 inhibit 測試 PASS，共 12 個舊授權 Owner 完成。單 Slot 限制使完整 Guard 的「舊交易 In-Flight 時下一筆 Comparator Mismatch」為 NOT_REACHABLE_IN_CURRENT_ARCHITECTURE，沒有偽造 Full Guard PASS。
- Problems & Solutions：run-001 ccache 沙箱唯讀失敗；run-002 TB 太早要求兩級 Fault 同時鎖存，改以第一拍 Validator、後續 Output Fault 檢查，RTL 不變；run-003 為迭代資料、不作最終 Source Provenance；run-004 加入 Source Snapshot 結束時一致性檢查；run-005 補齊實際 Stall 後 Reset，作為最終證據。原始 Log 全部保留。
- Regression：F1 103 PASS；F2 三寬度各 37 transactions PASS；3B～3E PASS；Controller Gate 25 cases／148 transactions PASS；EBU Gate 27 cases／236 transactions PASS。最終 Lint／Build 及 Regression 0 Warning／0 Error；Ruff py39／py313、Whitespace Check PASS。
- 重現：`python3 tests/ahb_lockstep/run_f3a.py NEW_OUTPUT_DIRECTORY`；完整 Build／Lint／Simulation argv 與 cwd 存於各 `*-command.json`。Regression 指令見技術文件及各 Root Command JSON。
- 證據：`artifacts/ahb-lockstep-step3f/f3a-run-005/`，含 Fault CSV／JSON、逐 Owner Ledger、Memory Before／After、FST、Source SHA256／Snapshot、Summary／Git Diff；Regression 在 `f3a-regression-run-001/`。
- Meeting 重點：現有序列化架構無須 RTL 修補即可通過本輪 Mismatch／Fail-Closed／共同 Reset 測試；測試已分開驗證授權前新交易與已接受舊 Owner 的責任。
- 限制與待辦：F2b 維持 NOT_MET／full_F2_acceptance_complete=false；F3b ERROR／Fault Drain、真實 SoC Reset Coordinator、真雙核心／Shared Uncore、CPU Performance 都 Pending。本輪完成後停止。

## Step 3F F3b：AHB HRESP ERROR Handling（2026-11-24）

- 基準 `ahb-lockstep-step3`／`0a6d7cbf0`；保留未提交 F3a 與全部舊證據。新增 F3b TB／Runner／技術文件，僅局部修改 `ahb_lockstep_output.sv` 的 M_HTRANS 選擇。
- Bug／Root Cause：原始 `busy_gap` 未考慮 error_seen，中途 ERROR 後仍 BUSY，與取消並 HALTED 的政策不一致。run-002 原始 Log／FST 重現；修正為第一 ERROR Edge 鎖存 error_seen 後，在第二 ERROR Cycle 起輸出 IDLE，Owner／Address／Data／Response 不變。
- Verilator run-001 Internal Fault 已定位階層式 Enum 參照，僅改 TB 的 HALTED 狀態觀察，未停用 Assertion；原始診斷完整保留。Ruff RUF002 改 ASCII 冒號，無 Suppression。
- F3b Full Guard：三寬度各 144 ERROR cases／6 Reset cases PASS，合計 432／18。涵蓋 INCR8 Beat 1～8、Read／Write、A/B 三種 Skew、零 Wait／多 Wait／Address Stall、A/B 兩 Cycle ERROR 與 HALTED。
- 每寬度 Authorized=Accepted=768、Data Completed=766、A/B Completed 各 763；差額為兩個未完成 Data、三個未釋放 Response 被共同 Reset 取消，逐 Owner 可追蹤。
- 每寬度合法 Write Effects=441，其中 OKAY=393、已授權 ERROR Commit=48；Fault 後新 Write Side Effect／Authorization／Acceptance／假成功 Response=0。不提交 ERROR 模型 RAM 不變，已完成 Prefix Writes 保留。不是 Rollback。
- Reset 涵蓋 ERROR1 取樣前／後、下游完成後 RESPONSE、上游 ERROR_1／ERROR_2、HALTED；同時清 Guard／Source／Slave Protocol，RAM 保留，Reset 後合法 INCR8 Read／Write PASS。
- Regression：F1 103、F2 三寬度各 37、F3a 1008 Mismatch／21 Reset／6 Module-Level、3B～3E、Controller 25 cases／148 transactions、EBU 27 cases／236 transactions 全 PASS；最終 0 Warning／0 Error，Ruff py39／py313 與 Whitespace Check PASS。
- 實際重現命令：`python3 tests/ahb_lockstep/run_f3b.py NEW_OUTPUT_DIRECTORY`；完整 argv／cwd 在各 Command JSON。證據 Root `artifacts/ahb-lockstep-step3f/f3b-run-003/`；Regression `f3b-regression-run-001/`；設計／時序／Memory 契約見 `docs/ahb-dual-core-step3f-f3b.md`。
- Meeting 重點：Guard 能辨識並保存 ERROR Owner，延後且同步回送 A/B 兩 Cycle ERROR；中途 Burst 合法取消後 Fail-Closed，沒有將 ERROR Write 誤當必然零 Side Effect。
- 限制：EBU HRESP 仍 Presently ignored，CPU Trap／Recovery／真雙核心／Shared Uncore／SoC Reset Coordinator／CPU Performance Pending。F2b NOT_MET／full_F2_acceptance_complete=false 不變；In-Flight 新 Mismatch 的完整 Guard 情境仍不可達。未 Commit／Push，完成後停止，不進入 F3c。


## Step 3F F3c：Manual Fault Injection Tool（2026-11-24）

- 基準 `ahb-lockstep-step3`／`430ef960d`。新增完整英文註解 INI、F3c TB／Runner／驗收 Driver、繁體中文操作文件；未修改 Guard／CPU／Cache／EBU／Configuration。未 Commit／Push。
- 使用者修改 `tests/ahb_lockstep/fault_config.ini`，執行 `python3 tests/ahb_lockstep/run_f3c.py --config tests/ahb_lockstep/fault_config.ini`；標準函式庫 configparser 嚴格驗證，不用 eval 或額外設定檔套件。
- 支援 A/B Data Bit Flip／Replace／XOR、Address 三種模式、七個 Control Signal、Delay。Transaction 共用 1-based 邏輯序號；Cycle 為 Reset Release 後 0-based 的安全 Address 提出時機；Actual Data Capture Cycle 另記錄。未命中不延後套用。
- 明確分開 Requested／Applied／Detected／Fail-Closed；同值／零 XOR 為 NO_EFFECT；Delay=0 為零 Delay 參考，不假稱 Applied；Read Write-Lane Fault 拒絕；HTRANS=IDLE／首筆 BUSY 不支援，中途 BUSY 不建立 Request，回報 NOT_INJECTED。
- 最終矩陣 248/248 符合預期：208 正向執行成功、40 負向維持預期非零 Exit Code。標準 Data 54、Address 54、Control 42、Delay 24、No Fault 29；另有有效 Cycle Trigger／忽略欄位檢查。26 Invalid Config、6 NO_EFFECT、6 NOT_INJECTED、1 動態 Trigger Conflict、1 Watchdog FAIL 均未冒充工具 PASS。
- 額外最高位元／完整寬度 Replace 8/8 PASS，涵蓋 Data 63/31、Address 55/33/31、64/32-bit。所有已偵測 Mismatch 的 Reason 正確、Fail-Closed、未授權 Write Side Effect=0；上／下游 Stall Stability Assertions 與 A/B Response Assertions 保持啟用。
- Problems & Solutions：首次三個 WIDTHEXPAND 用有界 32-bit 中間運算修正；Reset Deassert 同一 Delta 讀 HREADY 過早，加入收斂等待；Runner 初版誤把 Validator reason[7] 的 Comparator Fault 傳遞視為 Policy Reject，修正分類。原始 f3c-run-001～003 與失敗 Build Logs 保留，沒有改 Guard 或壓 Warning。
- Regression 全 PASS：F1 103、F2 三寬度各 37、F3a 1008 Mismatch／21 Reset、F3b 432 ERROR／18 Reset、3B～3E、Controller 25 cases／148 transactions、EBU 27 cases／236 transactions。最終 Lint／Build 無 Warning，Ruff py39／py313、Assertions／Diff Check PASS；刻意 Watchdog 的 Fatal 獨立標為預期負向。
- 證據：`artifacts/ahb-lockstep-step3f/f3c-validation-run-002/`、`f3c-boundary-validation-run-001/`、`f3c-regression-run-001/`；各案例包含 INI、Parsed Config、Injection／Owner／Source／Memory Ledgers、Summary／Log／FST，Binary Cache 以 Source／Tool／Width Hash 驗證。
- 操作與範例見 `docs/ahb-dual-core-step3f-f3c.md`，包含 VS Code、No Fault、B 第五筆 Data Replace、A Delay 3、GTKWave。F2b NOT_MET／full_F2_acceptance_complete=false 保留；既有 In-Flight 不可達情境不改標。真 CoreRTL 植錯、雙核心／Uncore、CPU Performance／Recovery Pending。本輪完成後停止，不進入 F3d。

## Step 3G-1：Real Uncore Gate 與 Dual-Core Wrapper（2026-11-25）

- 基準 `ahb-lockstep-step3`／`be73f8e8d`；保留個人 config.ini、手動 fault_config.ini、未追蹤舊 RTL／備份及所有歷史 Artifacts，未 Commit／Push。
- 新增 `wallylockstepsoc.sv`：真正 core／core_b、原完整 Guard、唯一原始 uncoregen.uncore。同 P／Clock／Reset／Interrupt／MTIME／ExternalStall；A/B HREADY／Response 分開，Clock Outputs 沒有短接。原始 Pipeline／Cache／EBU／Controller／Uncore／rv64gc／BURST_EN 均未修改。
- UNCORE_GATE_PASS：Synthetic A/B 驅動真正 Guard＋真正 Uncore，61 Pair／MATCH／Auth／Accept／DataComplete／AComplete／BComplete，2 Epoch；6個INCR8／48 Beats＋13 SINGLE，RAM Read／Write／Byte Lane／Reset保留資料與APB UART均PASS。
- 物理 RAM Write Effects=33、UART THR接收0x47恰一次、未授權或重複Write=0；BUSY297 Cycles、實際APB Data Stall1、Address Stall0。非零Address Stall與更廣WaitPattern未覆蓋，不製造假HREADY。UART是APB／THR接收驗證，不假稱Serial Frame解碼。
- WRAPPER_BUILD_PASS：Lint／JSON Elaboration／逐Port Check／原Makefile完整Build PASS；AST證明兩顆原始Core同參數、A/B各自接Guard、Guard接唯一Uncore。Wrapper Binary沒有執行，REAL_DUAL_CORE_HELLO_PENDING。
- Single-Core Baseline：原 testbench／wallypipelinedsoc Build與Hello Simulation PASS，使用相同Frozen ELF與載入檔，UART內容正確；沒有更動原wsim行為。
- 新增 Gate／Build Harness／DPI Helper／Runner／FST Replay；Source Manifest只列正式追蹤RTL加新Wrapper，排除未追蹤ahb_guard.sv與舊SoC備份，不刪除舊資料。
- Problems & Solutions：補原Memory getenvval DPI Link；處理UART字元黏接Marker；修正新Wrapper Port宣告筆誤；用JSON取代Deprecated XML，無Warning Suppression。F3c驗收原先依賴使用者目前Delay設定而把Data Case跑成Delay，改驗收Driver明確設定完整基準，保持248案例標準與手動INI不變；原失敗證據全保留。
- Regression：F1 103、F2三寬度各37、F3a 1008 Mismatch／21 Reset、F3b 432 ERROR／18 Reset、3B～3E、Controller25 cases／148、EBU27 cases／236均PASS；F3c修正後248/248符合預期。最終零新增Build Warning／Error，Ruff py39／py313與Diff Check PASS。
- 證據Root `artifacts/ahb-lockstep-step3g/3g1-run-006/`；Gate FST／原始CSV與Memory、verification-002逐A/B／Owner／RAM／UART Replay、Connection Check／Wrapper Build、Single UART／Logs／Inputs SHA256完整保留。Regression見同層regression-run-001與002。命令與限制見 `docs/ahb-dual-core-step3g-1.md`。
- 下一步才做3G-2 DUT選擇、B Retirement／Termination／Cache觀察與真正雙Core Hello。F2b NOT_MET／full_F2_acceptance_complete=false不變；真CPU Performance／Bus Error Trap／Recovery Pending。本輪完成後停止。

## 2026-11-25：Step 3G-2 真正 Dual-Core Hello Wally

- 沿用已通過 3G-1 的真正雙 Core Wrapper，新增 TB Compile-Time 選擇、雙側 Retirement/tohost Monitor、Runner 與 CSV Owner Replay；沒有修改功能 RTL 或 rv64gc/BURST_EN。
- `3g2-run-001` 首次失敗為新增 Monitor 使用 Function Label Map 查不到 Data Symbol tohost，Watchdog 觸發；保留失敗 FST/Log。只以凍結 ELF 的 nm Symbol 修正監看位址，未放寬成功條件。
- `3g2-run-002` 五項 Dual 驗收 PASS：A/B 各退休 4,117、200 Fetch Beats、25 ICache Ack；993 Owner 的 Pair/MATCH/Authorization/Acceptance/Completion/雙側 Response 全數逐筆守恆；兩側退休成功 tohost Store 後正常結束。
- UART 37 Register Writes、36 Character Bytes，與本輪 Single-Core 逐 Byte 一致，沒有重複或未授權 UART Write；本次外部 RAM Write 為 0，不擴大宣稱 Writeback Coverage。
- 本輪 F1/F2/F3a/F3b/F3c/3B～3E/Controller/EBU/Real Uncore/Single 全部重跑 PASS，見 `artifacts/ahb-lockstep-step3g/3g2-regression-run-001/results.json`。Dual Build/Lint 零 Warning/Error，Assertions、Ruff py39/313、Diff Check PASS。
- BUSY 1,260、Data Wait 705 為觀察值，不是 CPU Overhead Benchmark。F2b NOT_MET、full_F2_acceptance_complete=false 保留；CPU Bus Error Trap、Recovery、完整效能比較 Pending。
- 技術文件：`docs/ahb-dual-core-step3g-2.md`。證據：`artifacts/ahb-lockstep-step3g/3g2-run-002/`，逐 Owner Ledger 在 verification。保留個人 config.ini、手動 INI、Artifacts、Backups 與舊未追蹤 RTL；沒有 Commit/Push，停止於 3G-2。

## 2026-11-25：Step 3G-3 Real CPU Performance Measurement

- 基準 `605adc4e6`；只新增被動 Performance Trace、Runner/Replayer、TB Compile-Time Completion 選項，未修改功能 RTL、CPU/Cache/EBU/Uncore/rv64gc/Hello。既有 Single/Dual Flow 預設不變。
- 使用同一 Frozen Hello ELF/Memfile/Labels/Address、Configuration、Clock/Reset、Verilator/Assertions/FST。舊 `reset_release_to_tb_complete_v1` 保留並獨立核對；新共同 `reset_release_to_retired_tohost_and_drained_v1` 明確包含成功退休的 tohost Store，排空後下一 Edge 不計入。
- `3g3-run-001` Build 因 sandbox ccache Read-only 失敗，原證據保留；獲准後於 `3g3-run-002` 使用相同命令重跑。兩組新 Performance Simulation PASS，未放寬檢查。
- 共同 ROI：Single 11588 Cycles/5761 Retirement/CPI 2.011456344；Dual System 12768 Cycles，A/B各4117 Retirement/CPI 3.101287345、Completion Skew=0。mcycle/minstret沒有Inhibit/Write，逐Edge Crosscheck Mismatch=0。
- Cycle Overhead +10.182948%；CPI +54.181191%，但Single多548次UART輪詢，恰好多1644次Retirement，只在三個UART Poll Loop PC有差異，不能把CPI變化當純Comparator成本。
- Pipeline Stall Union 5500→8310（47.463%→65.085%）。Guard Peer Wait=0、Pair/Result Backpressure=0；各側Pending Response Wait=5707、BUSY=1260、下游Data Wait=705，Wait Union=5959，不能直接相加。
- Single AHB Avg 1.813108371；Dual A/B 6.747230614；Dual Downstream 1.709969789。36個完整Read INCR8，Burst Latency為Single8、Dual上游48、Dual下游43；真實CPU Write Burst效能本次無樣本，Pending。
- UART同一份36 Bytes；AHB全部Owner完成無Pending；No-Fault、Assertions、Counter/ROI/Latency驗收全PASS。11組Regression重跑全PASS，Ruff py39/py313與Diff Check PASS。RUF007採Python3.9相容Index Traversal修正，不停用規則。
- 結果：`artifacts/ahb-lockstep-step3g/3g3-run-002/`，最終Replayer為`analysis-003`；Regression：`3g3-regression-run-001/`；文件：`docs/ahb-dual-core-step3g-3.md`。
- F2b NOT_MET、full_F2_acceptance_complete=false；原EBU HRESP Trap/Recovery、其他Workload Benchmark及真正CPU Fault Injection仍Pending。未進入下一階段，未Commit/Push，個人config.ini、手動INI及所有舊資料均保留。

## 2026-12-07 — Step 3H-0 AHB Guard Pipeline Overlap Architecture Audit

- 依 2026-11-26 Meeting 順序，先審查 F2b Downstream Pipeline Overlap。實際基準為 `ahb-lockstep-step3`／`5ba71a8b7`，本輪工作限於架構審查、被動量測與驗收規格。保留個人設定、歷史 Artifacts 與 Backups。
- 新跑 `3h0-baseline-run-002` 的 Single／Dual Hello 為 11,588／12,768 Cycles，System Overhead 10.182947877%。36 個 Read INCR8 的 Single／Dual A/B／Dual Downstream Latency 分別 8／48／43 Cycles，同拍 Overlap 252／各 252／0。Output BUSY 1,260，A/B Peer Wait 0/0，993 個 Dual Owner 的 Down Complete→A/B Complete 均為 2 Cycles。
- 現行 Output ADDRESS/DATA 互斥、F1 Phase 互斥，以及雙側 Ingress 等 Response 釋放才提交下筆 Saved Request，共同造成序列化。F1 103、F2 三寬度各 37、F3c 248/248 符合預期。另重跑 Step 3E 及巢狀 3D／3C／3B，全部通過。F2b 因果重播三寬度各核對 35 條相鄰 Owner，並與本輪及歷史 FST 交叉檢查。
- 3H-1 推薦從合法 RAM Read INCR8 下手，保留完整 A/B 比對與 Validator，依舊 Data Owner 給 Credit，獨立追蹤 Address/Data/Response Owner。同步 Zero-wait 驗收為八筆連續 Address 與七次 Burst 內下游 Overlap。Write 保留完整 Payload 授權及非 Posted 路徑。
- 技術文件見 `docs/ahb-dual-core-step3h-0.md`，原始證據與 Git diff 在 `artifacts/ahb-lockstep-step3h/`。F2b **NOT_MET**，`full_F2_acceptance_complete=false`。本輪停在 3H-0，未修改功能 RTL、未進 Real-Core Fault Injection／Recovery／Rollback、未 Commit／Push。

## 2026-12-07 — Step 3H-1 Read INCR8 Pipeline Overlap

- 在 `ahb-lockstep-step3`／`5ba71a8b7` 實作可切換的 Guard RAM Read INCR8 Fast Path。Legacy 預設保留，原 CPU、EBU、Cache、Uncore 及 rv64gc BURST_EN 未改動。舊合法 Data Owner 先完成，新 Address 經 A/B 完整 Read Control 比對與共用 F1 Policy 才同拍接受。
- 完整 Guard 的同步 Zero-wait 兩模式首筆 Downstream Acceptance 皆為 Cycle 16。Optimized 八筆連續 Acceptance、七次 Burst 內 Overlap、下游／A／B 各八筆正確回覆。Latency 從 Legacy 下游 43、上游各 48 降至 8／各 11 Cycles。
- Directed Legacy 24／Optimized 25 案均通過獨立 Replay。已驗證 Wait、Skew、BUSY、Burst Boundary Fallback、舊合法 Data Completion 與新 Mismatch 同拍、兩階段 ERROR、Reset、Write Data／Strobe Mismatch 與 Prefix Write；無未授權接受、重複交易或未授權 Write Side Effect。
- F1 103、F2 三種寬度各 37、F3a 1,008／21 Reset、F3b 432／18 Reset、F3c 248/248、3B～3E、Controller、EBU Regression 全部 PASS。真雙 Core Hello Smoke PASS，兩側各 1,016 Owner、36 個 RAM Read INCR8 實測 252 次下游 Overlap。
- Verilator Lint 無 UNOPTFLAT、Latch 或 Warning，實體 STA Pending。Read F2b 的 Burst 內 Zero-wait 驗收 PASS；Write Pipeline、跨 Burst Overlap 和其他 Slave Fast Path Pending。完整 F2b 仍 **NOT_MET**，`full_F2_acceptance_complete=false`。
- 技術紀錄 `docs/ahb-dual-core-step3h-1.md`，證據 `artifacts/ahb-lockstep-step3h/3h1-run-001/`。停止於 3H-1，未進 3H-2、未 Commit／Push。

## 2026-12-07 — Step 3H-1b Read Pipeline Boundary／Timing Validation

- 沿用 `ahb-lockstep-step3`／`5ba71a8b7` 的 3H-1 Working Tree。Guard 功能 RTL 保留，擴充原 Testbench、Owner Replay 與被動 3G-3 量測。
- Directed Legacy 35／Optimized 36 案通過。同步 Zero-wait 維持 8／11 Cycles、七次 Burst 內 Overlap。1 KiB、BUSY／Skew、逐 Beat／Seeded Wait、Boundary Mismatch、HRESP 與共同 Reset 通過，未授權接受、重複接受與未授權 Write Side Effect 均為 0。
- 跨 Burst 下游 Overlap 實測仍為 0，保留 Boundary fallback。新上游 NONSEQ 可與舊回覆同拍握手；下一筆 Mismatch 不破壞舊合法 Data。Core-facing 與 Downstream 的三拍差距來自第一次 Ingress／Pair／Registered Dispatch 啟動。
- 同 3G-3 ROI 重新實測 Dual Hello，12,768→11,702 Cycles（−8.349%）；每 Core 退休 4,117→4,186、CPI 3.101287→2.795509、Pipeline Stall Union 8,310→7,185。UART Polling 668→691，下游 Overlap 0→252、BUSY 1,260→0。3H-4 正式比較仍 Pending。
- F1、F2、F3a/b/c、3B～3E、Controller／EBU、3H-1 Directed Regression 全部通過。Verilator Lint 無 UNOPTFLAT／Latch；缺少可用 STA 工具及已確認的雙 Core library／constraints，STA Pending。
- 技術文件 `docs/ahb-dual-core-step3h-1b.md`，證據 `artifacts/ahb-lockstep-step3h/3h1b-run-001/`。完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`。具備 3H-2a Feasibility 審查基準，停在 3H-1b，未進 Write Pipeline 實作、未 Commit／Push。

## 2026-12-07 — Step 3H-2a Write Pipeline Feasibility Analysis

- 保留 3H-1b 功能 RTL 與工作樹。完整 Guard Write Baseline 兩個 Read 設定均為 Zero-wait SINGLE 1／7 Cycles、INCR8 50／56 Cycles（Downstream／Core-facing），Write Burst Overlap 0。含逐 Beat Wait 時實測 62／70 Cycles。
- Legacy 39／Optimized 40 案通過，未授權接受、重複接受及未授權 Write Effect 均為零。另重跑 Legacy Guard＋真 Shared Uncore Gate，獨立 FST Replay 核對 61 Owners、33 次 RAM、1 次 UART THR effect。Hello 沒有真 Core RAM Writeback 樣本。
- 前兩筆 Write 實測舊下游 Complete Cycle 548，上游完成並接受下一地址 550，新 Payload 首拍 551。即使舊 Response 可同拍回覆，Non-Posted AHB 的下一 Write Payload 仍晚於舊 Complete，增加 FIFO 不會改變此相依。
- 建議架構審查後優先評估 RAM Write Response-only Fast Path。目標省 2 Cycles／Beat，推導 INCR8 36／40 Cycles，完整 Payload MATCH 與 Non-Posted 保留。跨 Burst、Write Pipeline、實體 STA Pending，完整 F2b 仍 NOT_MET。
- 技術紀錄 `docs/ahb-dual-core-step3h-2a.md`，證據 `artifacts/ahb-lockstep-step3h/3h2a-run-001/`。停於 3H-2a，未修改功能 RTL、未 Commit／Push。

## 2026-12-07 — Step 3H-2b RAM Write Response-only Fast Path

- 新增獨立、預設關閉的 `ENABLE_WRITE_FAST_RESPONSE`。舊已授權 RAM Write 的下游 Data Completion 成功、兩側 Owner/Credit 合法時同拍回覆 A/B；原 Write Capture、Registered Comparator、F1、Non-Posted 契約與下游派送保持。
- Zero-wait SINGLE 下游 1 Cycle、A/B 7→5。Write INCR8 下游／A/B 各側 50／56→36／40，逐 Beat Wait 案 62／70→48／54。Write-to-Write Overlap 與跨 Burst Overlap 均 0；Read Enabled 仍 8／11、七次 Burst 內 Overlap。
- 四組參數 56／57／56／57 案通過；未授權接受、重複接受、未授權 Write Effect 均為 0。真 Shared Uncore 兩版各 61 Owners、33 RAM／1 UART 實體寫入；RAM 回覆 2→0 Cycles，UART 維持 2。
- F1、F2、F3a/b/c、3B～3E、Controller／EBU、3H-1/1b、3H-2a 與真 Shared Uncore Regression 全通過。真 SoC Verilator Lint 無 UNOPTFLAT 或 Latch，實體 STA Pending。
- 技術紀錄 `docs/ahb-dual-core-step3h-2b.md`、證據 `artifacts/ahb-lockstep-step3h/3h2b-run-001/`。3H-2b PASS，完整 F2b **NOT_MET**，`full_F2_acceptance_complete=false`。停於 3H-2b，未進真 CPU Dirty Writeback、未 Commit／Push。

## 2026-12-07 — Step 3H-3 Real Dual-Core Dirty Cache Writeback Integration

- 我以同一個固定 ELF 在真雙 Core 的兩個 D-cache Set 各寫髒四條 Line，再以第五條同 Set Load 觸發 Dirty Victim；其餘 Dirty Lines 由原 `cbo.clean` 寫回。四組開關共用 rv64gc、Clock、Reset、ELF 與 3G-3 ROI。
- 我量到四組各 13 個 Read INCR8、8 個 Write INCR8，其中 2 個 Eviction、6 個 CBO。每組 64 次實體 RAM Write、20,480 Bytes 完全一致。A/B 各退休 439 指令；未授權、重複及遺失的 Owner／Write Effect 均為零。
- 00／10／01／11 的共同 ROI 為 1,647／1,166／1,519／1,038 Cycles，Stall Union 各為 1,124／643／996／515。Read 開啟時 Burst 8／11 Cycles、下游 91 次 Overlap；Write 開啟時 Burst 36／40 Cycles、64 筆 Write Response 全部同拍。跨 Burst 與 Write-to-Write Overlap 仍為零。
- 四組真 CPU Hello、Dirty ELF、3H-1／1b／2b Directed 與真 Uncore Legacy／Write Fast Gate 通過。完整 F2b NOT_MET，`full_F2_acceptance_complete=false`，物理 STA Pending。技術紀錄、第一人稱 Meeting Summary 與波形見 `docs/ahb-dual-core-step3h-3.md`，原始證據在 `artifacts/ahb-lockstep-step3h/3h3-run-001/`。本輪停在 3H-3。

## 2026-12-07 — Step 3H-4 Formal Performance Comparison

- 我以 3G-3 共同 ROI 比較 Single／00／10／01／11，15 組均通過獨立 Replay。Single Hello CPU 與 AHB CSV 和原 Baseline 逐 Byte 相同。三個 Workload 各自凍結相同 ELF／Memory Image。
- 我量到 Hello 11,588／12,768／11,702／12,768／11,702 Cycles，Read-heavy 584／1,984／689／1,984／689，Dirty Writeback 745／1,647／1,166／1,519／1,038。11 相對 Single 的 Overhead 各為 +0.98%／+17.98%／+39.33%。
- 我用 32 條冷 Cache Line 驗證 Read-heavy 的完整資料及 Checksum 528。Dirty 五組均驗證 64 次實體 RAM Write 與 20,480 Bytes。Dirty 的 609 拍改善可重播為 13×37＋8×16。Hello Legacy→Optimized 多 23 筆 UART LSR Poll、69 條 Poll Loop 指令，UART 輸出完全一致。
- 無 False Mismatch、未授權接受、重複接受、遺失 Response 或未授權 Write Side Effect。Write-to-Write／跨 Burst Dual Overlap 都為 0。完整 F2b NOT_MET，`full_F2_acceptance_complete=false`，實體 STA Pending。
- 技術紀錄與 3H-0 至 3H-4 的完整第一人稱 Meeting Summary 見 `docs/ahb-dual-core-step3h-4.md`；九張 SVG、15 組 FST、CSV、JSON 及命令見 `artifacts/ahb-lockstep-step3h/3h4-run-001/`。本輪止於 3H-4。

## 2026-12-08 — Step 3I-0 Real-Core Manual Fault Injection Architecture Review

- 我確認既有 F3c 的 INI、單次 Trigger、Payload 變換與 Replay 可以重用。F3c 的 248／248 證據來自 Synthetic A/B；真 Core 應從 EBU 到 Guard 之間的可關閉 Adapter 注入，以一組 post-injection pins 同時供 Registered Comparator 與 Read Preview。
- 我規劃先做 Address、Control、Write Data／Strobe，並以真握手保留舊 Owner 的 Response 與合法 RAM Side Effect。真 EBU Timing Skew 需要另外證明 Buffer、Credit 與 Response 契約，暫列 Pending。
- 我會以既有 Dirty Writeback ELF 的 00、11 為基準，保存原始 FST、GTKWave Save File、逐 Owner Replay 與實體 RAM 效果。架構審查已完成，實作待確認。完整 F2b NOT_MET，實體 STA Pending。 [3I-0 技術紀錄](ahb-dual-core-step3i-0.md)

## 2026-12-08 — Step 3I-1 Verilator Native Real-Core Manual Fault Injection

- 我將 Verilator 5.036 的 Force 白名單、C++ Phase-aware Harness 與 Runtime CLI 接到既有真雙核 Testbench。功能 RTL／Configuration 的 SHA-256 維持原值。兩組 No-Fault 重現 1,647／1,038 Cycles、439 Retirement／Core、64 次實體 RAM Write。
- 我以 Legacy／Optimized 各八案驗證 Address、HPROT、HWDATA、HWSTRB。Optimized Read SEQ 從 Cycle 26 呈現起 Force，在 29 接受後由 Registered Comparator 記錄 Fault，舊 Owner 正常回覆。最後 SEQ 案保留 7 筆合法 Prefix，兩組 Release 案在 Reset 中解除並驗證當下 RTL 驅動。
- 正式 Fault Run 的 Owner／RAM Replay、Verilator Lint／Build、Fast Path／真 Uncore 重播及兩種 Ruff Target 均通過。完整 F2b NOT_MET，實體 STA Pending。 [3I-1 技術紀錄](ahb-dual-core-step3i-1.md) · [WSL 操作手冊](ahb-dual-core-step3i-1-wsl.md)

## 2026-12-09 — 本人於 WSL 手動重現 Hello Wally

- 我親自完成 Single-Core／Legacy Dual 00／Optimized Dual 11 的 Build、Simulation 與 Independent Replay，三組均 PASS。共同 ROI 實測為 11,588／12,768／11,702 Cycles，每 Core 退休 5,761／4,117／4,186 條指令，Stall Union 為 5,500／8,310／7,185 Cycles。
- 第一筆 `0x80000000` Read INCR8 的 FST 起迄為 230→310／260→690／260→340 ps，Latency 為 8／43／8 Cycles。Burst 內 Overlap 為 7／0／7，整體下游 Overlap 為 252／0／252。六份 GTKWave View 保留共同時間尺度及各自的實測 Marker。
- 本次用本人手動 Run 的原始 FST 核對，與 3H-4 自動 Run 分開保存。完整 F2b NOT_MET，實體 STA Pending。 [完整紀錄與證據](ahb-dual-core-step3h-4.md)

## 2026-12-09 — 本人手動 Dirty Writeback 與實驗範圍

- 我在 WSL 重跑 Dirty Writeback Legacy 00／Optimized 11，Independent Replay 兩組 PASS。實測 1,647／1,038 Cycles、各 439 Retirement／Core、64 筆實體 RAM Write 與 20,480 Bytes 相符，Unauthorized／Duplicates 均為零。
- 第一筆 0x80002000 Write INCR8 下游為 5,820→6,320／3,600→3,960 ps，Latency 50／36 Cycles。首筆 RAM Write 與 A/B 回覆相差 2／0 Cycles，下游 Write-to-Write Overlap 兩組均為零。 [Dirty 技術紀錄](ahb-dual-core-step3h-3.md)
- 本人已手動完成三種架構的 Hello Wally、Replay、效能比較與 Read INCR8 GTKWave 觀察，並完成 Dirty 00／11 與真 RAM Array 驗證。我也從 WSL 執行 Native Fault Injection 並在 GTKWave 觀察 Core B HWDATA Bit 3、Reason 與 Gate Fault。Single Dirty Writeback、Mode 10、Mode 01 保留為 Codex 自動實驗。完整 F2b NOT_MET、實體 STA Pending，Timing Skew／Recovery 尚未完成。 [Hello 證據](ahb-dual-core-step3h-4.md) · [Fault 證據](ahb-dual-core-step3i-1.md)

## 2026-12-10 — 教授意見（12/22 依研究者說明補記）

研究 AHB Bus Pipeline Optimization，保留 CPU 五級 Pipeline 與獨立 Read Fast Path、Write Fast Response。評估 Core 提早檢查 Write Payload 或 AHB Controller Prepare／Precheck，以改善同 Burst Overlap。

## 2026-12-22 — W0 唯讀可行性

- 依指令核對 3H-2a 至 3H-4，回放真 CPU Dirty FST、CSV 和 RAM.we。Single 與 11 各 64 寫，含 A/B 共 192 筆 Pre 全符，下一拍可見 raw。8／8 與 36／40 cycles，寫對寫重疊 56／0。Dirty 745／1647／1038，差額 293=256+37。
- Owner 分析 PASS。跨 Burst 另有 Read，已改按實體 ledger 驗 seq。優先提議 grant-qualified sideband，理論 8／12、每組重疊 7。F2b NOT_MET，STA、新路徑與 Recovery Pending。3I-1 已有部分人工注入，本次未執行 Build、Simulation 或注入。
- HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac，Git 狀態與 Diff 由本人管理。僅新增 [W0 技術紀錄](ahb-dual-core-write-pipeline-w0.md)、分析證據並追加本頁，供架構審查。等待 W1 授權。
- [完整指令](../artifacts/ahb-lockstep-write-pipeline/w0-run-001/codex-prompt.md) · [完整回覆](../artifacts/ahb-lockstep-write-pipeline/w0-run-001/codex-summary.md) · [證據索引](../artifacts/ahb-lockstep-write-pipeline/w0-run-001/evidence-index.json)

## 2026-12-22 — Step W1 Write Look-ahead RTL 與 No-Fault 驗證

- 依 12/10 教授意見與 W0 結論，新增預設關閉的 ENABLE_WRITE_PIPELINE。只引出 LSU/EBU 資格化 Preview，在 Guard 完整比較、經 F1 授權，首筆保留原路徑，後續同拍完成舊 Owner、保存新資料。保留五級 CPU 和 AHB 兩階段。
- 兩套實際 Controller/EBU 加共用 Uncore 的 Directed TB PASS。四組 FST／CSV 共 282 列，開啟後 Write 從 36／40 到 8／12，Startup 4、重疊 7，每側各 8 回覆、8 實體寫及回讀正確。Read 8／11。Legacy Write 50／56。兩組無 Preview 的 Uncore 回歸各 61 筆含 33 RAM 寫與 1 UART 寫。真 Top 與 3I-1 Native 介面 lint PASS。
- rv32i 專用 Monitor 引用不存在的層級，改用一般 Top lint 通過。初版 VCD 解析漏更新值表，補齊並重播逐 Byte 核對。方案 B 留待 STA 決定。完整 F2b NOT_MET，W2 壓力驗證、真 CPU 效能與 STA Pending。未執行注入或 Recovery。
- HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。保留原修改，Git 由本人管理。詳見 [技術報告及檔案清單](ahb-dual-core-write-pipeline-w1.md)、[完整指令](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/codex-prompt.md)、[完整回覆](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/codex-summary.md)、[證據](../artifacts/ahb-lockstep-write-pipeline/w1-run-001/evidence-index.json)。停在 W1，等待審查。

## 2026-12-22 — W2 Write Look-ahead 異常驗證、額度中斷與續跑

- 目標為維持 W1 零等待 8／12、7 次重疊並驗證錯誤隔離。分支 ahb-lockstep-step3、HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。W1 未 Commit，保留 W0/W1、tests/riscof/config.ini 及既有修改。Git 由本人管理，狀態保存在 start.status、resume-001/start.status、final.status。
- 原 ram_ahb.sv 在 RAM_LATENCY=2 出現 8 完成、24 次 Port WE。將原等待暫存改為 writePending，以 HREADY 和 HRESETn 限定 memwriteD，重跑 8 完成、8 寫。未改 Guard、CPU 或 AHB Phase。新增 tests/ahb_lockstep/write_stress_tb.sv、run_write_stress.py 及 [W2 技術報告](ahb-dual-core-write-pipeline-w2.md)。
- 額度中斷後沿用 w2-run-001。核對成功程序、Log、原始 FST 和未完成產物，保留 matrix1 的 Gate 時點與 ERROR TB 失敗、matrix2 的 131 案成功和早期寬度警告。續跑首輪 reset4 因 Reset 前半拍漏取失敗。增加 FST 半拍取樣後確認原本要求的 gate=2、回覆待送與 Owner 3。沒有取消 Assertions。
- 最終 135 案、140 Epoch PASS。63 授權前、24 Late Raw、4 獨立 ERROR、5 Reset。740 接受、738 完成、兩端各 737 回覆與 701 次合法實體寫，差額為 Reset 取消。3B–H 舊 Directed、真 Uncore、Legacy Hello、3I-1 Native 回歸通過。3H-4 舊 15 組僅 Replay。Timeout 未實作，完整 F2b NOT_MET，W3、STA、Recovery Pending。停止等待審查。
- 在 repo 根目錄執行 bash artifacts/ahb-lockstep-write-pipeline/w2-run-001/manual.sh 重現五案。[完整指令與續跑](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/codex-prompt.md) · [完整回覆](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/codex-summary.md) · [測試矩陣](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/test-matrix.csv) · [證據與重現](../artifacts/ahb-lockstep-write-pipeline/w2-run-001/evidence-index.json)

## 2026-12-23 — Step W3 真 CPU Performance 與 STA 盤點

- 以相同 W2 RAM、rv64gc、凍結 ELF 與 3H-4 共同 ROI 重建 Single 與六種 Dual。分支 ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。保留 W1/W2 未提交修改及既有資料，未 Commit。
- 21 組 No-Fault PASS。Single／110／111 的 Hello 為 11588／11702／11702，Read-heavy 為 584／689／689，Dirty 為 745／1038／814。全開 Dirty 每核 439 條，CPI 1.854、Stall 291，56 次實際同 Burst Write 重疊，64 次 RAM WE。差距為 Write 32、Read 37 拍。W1 四模式及 W2 135 案回歸通過。
- 新增 Run 內 bench.py、trace.py、Replay、FST 及彙整工具以核對新 Write Overlap。保存缺 main、Monitor 開關、HRESP 層級與首筆 Valid 檢查修正紀錄。未改功能 RTL、原 TB 或程式。新增 [W3 報告與重現步驟](ahb-dual-core-write-pipeline-w3.md)。
- 找到 Sky130 Library，缺合成及 STA 工具。先補三組同條件實體 Timing。完整 F2b NOT_MET，新版 Native 植錯、Timeout、Recovery、Rollback Pending。停止待審。
- [完整指令](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/codex-prompt.md) · [完整回覆](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/codex-summary.md) · [測試紀錄與索引](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/evidence-index.json) · [執行指令與 RC](../artifacts/ahb-lockstep-write-pipeline/w3-run-001/commands.log)

## 2026-12-26 — W4 真雙核 Write Look-ahead ON 植錯

教授安排 Synthesis、STA、Area、Fmax 留至後期，未執行或安裝 CAD。目標為確認 111 的 Native 傳播、授權隔離與 Late Raw 保護。分支 ahb-lockstep-step3、HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac，保留 W1–W3 未提交修改，未 Commit。

新增 [W4 技術報告](ahb-dual-core-write-pipeline-w4-native.md) 與 w4-native-run-001 的 VLT、C++、Runner、FST 檢查及 Ledger，原始 RTL、TB、3I-1 不變。重現用 bash artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/manual.sh。OFF 814 cycles、每核 439 retired、56 次重疊、64 次 RAM WE。Native 24、Boundary 28 命中且隔離，另 1 Not Exercised。2684 次下游完成，188 次合法寫，錯誤寫入 0。舊 3I-1 18 PASS、2 未命中，Synthetic 135 案通過。彙整器少計兩案導致總數檢查失敗，改驗完整集合，保留失敗證據。真核 Skew、硬體 Timeout、Recovery、Rollback Pending，完整 F2b NOT_MET。待審查合法延遲方案，未進 W5。

[完整指令](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/codex-prompt.md) · [完整回覆](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/codex-summary.md) · [手動說明](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/fault-config.md) · [證據索引](../artifacts/ahb-lockstep-write-pipeline/w4-native-run-001/evidence-index.json)

## 2026-12-26 — W5-0 First-beat Startup Latency Design Analysis

- Branch ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。Git 由本人管理。保留 W1–W4 工作區及所有舊產物。根目錄無 AGENTS.md。新增技術報告、Run 證據及本段。唯讀分析，無功能 RTL 修改、Simulation、STA 或 Commit。
- 六份 W3 FST 核對 184 個 Burst 和四個 UART 樣本。Read 首筆 3 cycles 啟動、4 cycles 至 Response，Write 4/5。Read-heavy 35×3=105，Dirty 32+39−2=69。24 個首筆 Pre/Mask 與 Raw 一致但 Valid 全 0。初次核對 W4 誤計 53 列，另含 No-Fault，修正為 54 列。額外資格檢查將 0x0 誤作十進位字串 0，改按數值解析後通過。
- 建議 R1，先限空閒零等待 RAM INCR8。理論 Read-heavy 619、Dirty 792。C345/704 舊 Owner 同緣完成先保留 Saved。Write 必須保留四個首筆 Raw Fault 零寫入，後續評估 T2。W5-1 驗收含 52 個命中案、56 WW、64 WE、真核 Skew。Timeout、Rollback、Recovery、真核 Skew、Synthesis、STA、Area、Fmax Pending，完整 F2b NOT_MET。停止待審。
- [技術報告](ahb-dual-core-write-pipeline-w5-0.md) · [完整指令](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/codex-prompt.md) · [Codex 回覆](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/codex-summary.md) · [執行命令](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/commands.log) · [Evidence Index](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/evidence-index.json)

## 2026-12-26 — W5-1 R1 First-beat Read Fast Path

Branch ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。未找到 AGENTS.md。Git 由使用者管理，保留既有工作區，未 Commit。ENABLE_READ_START 預設 OFF。R1 用 Live Read Compare 和原 F1 同緣保存 Owner Q。初版 UNOPTFLAT 改以獨立 idle qualification 解決，修正 OFF 專用測點及 ERROR Driver，保留失敗資料。

Verilator 5.036 重新 Build、Lint、Simulation。79/84 個 Read Burst 使用 R1，Startup 1 cycle，Response 2 cycles，8/9 cycles，7 次 Overlap。Read-heavy C0–C9 為 230–320 ps。Hello 11702→11646，Read-heavy 689→619，Dirty 814→792。Dirty 保留 56 WW、64 WE、20,480 bytes 一致。Directed ON 88、OFF 84，W1 四模式，W2 各 135 案，W4 各 52 命中及 1 未命中，3I-1 每組 9 PASS、1 未命中。另有真 CPU 首筆 HADDR/HPROT 4 案通過。真核 Skew、Timeout、Rollback、Recovery 及實體分析 Pending，完整 F2b NOT_MET。停止待審。

[技術報告](ahb-dual-core-write-pipeline-w5-1.md) · [codex-prompt.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/codex-prompt.md) · [codex-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/codex-summary.md) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/commands.log) · [file-change-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/file-change-summary.md) · [timing-diagram.svg](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/timing-diagram.svg) · [regression.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/regression.csv) · [performance-summary.csv](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/performance-summary.csv) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w5-1-run-001/evidence-index.json)

## 2026-12-26 — W5-2 T2 Write First-beat Startup Optimization

Branch ahb-lockstep-step3，HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。保留原工作區與舊證據，未 Commit。根目錄無 AGENTS.md，僅子專案有。ENABLE_WRITE_START 預設 OFF，U 保存 Grant 與控制，U+1 比對 Raw 並由 F1 授權。修改 Guard、Ingress、Dual Ingress、SoC、Testbench 及相關 TB 共 11 檔。

Verilator 5.036 重新 Build。111RT Dirty 776 cycles，8/8 Write 使用 T2，Startup 2、回覆 3、8/10，56 WW、64 WE、20,480 bytes 相符。Hello 11646，Read-heavy 619。111T Dirty 798。C321–331 為 3440–3540 ps。W1 四模式、W2 各 135 案、W3 十組、W4 各 52 命中、R1 各 4 真核 Read Fault、3I-1 三組通過。首筆 Raw 四案零 WE。修正 Trace、Replay、Intent 與 Build Runner，原始失敗檔保留。真核 Skew、Timeout、Rollback、Recovery、實體分析 Pending，F2b NOT_MET。停止待審。

[技術報告](ahb-dual-core-write-pipeline-w5-2.md) · [codex-prompt.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/codex-prompt.md) · [codex-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/codex-summary.md) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/commands.log) · [file-change-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/file-change-summary.md) · [timing-diagram.svg](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/timing-diagram.svg) · [regression.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/regression.csv) · [performance-summary.csv](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/performance-summary.csv) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w5-2-run-001/evidence-index.json)


## 2026-12-26｜W5-3 Zero-Startup Read 與 Cross-Burst Overlap

W5-2 已由使用者 Commit 與 Push。f011d16e9 為 Python 3.9/3.13 Ruff 修正，CI 由使用者確認。工作目標為核對現有 FST 與設計候選。使用 fst2vcd 與 Python Replay，保留錯誤與修正記錄。報告含各 Edge、Signal Dependency 與驗收條件。

<details>
<summary>完整 Codex 指令</summary>

# Step W5-3：Zero-Startup Read 與 Cross-Burst Overlap 可行性分析

請全程使用繁體中文回覆，保留英文技術名詞、Signal、Module、Source code 與檔案路徑，遵守專題既有規範及適用範圍內的 AGENTS.md。

本次正式授權 W5-3。

本階段僅進行唯讀 RTL 分析、現有 Waveform/Ledger 重播、效能差距分析與架構設計提案。

尚未授權修改功能 RTL 或實作 R0、Cross-Burst Overlap。

本輪專題進度預計在 W5-4 完成一項安全且具有實質效能收益的優化後暫停，整理 Meeting 報告。但必須先完成 W5-3 審查，再決定 W5-4 的實作方向。

依照教授安排：
- 效能以 Single Core 為目標。
- Synthesis、STA、Area、Fmax 留到專題後期。
- 不安裝 CAD Tools。
- 不修改原始 CPU 五級 Pipeline。
- 不新增 AHB Phase。
- 不自行 Commit。
- 不進入 W5-4。

## 1. 確認目前 Git 與專題狀態

先執行：

git branch --show-current
git status --short
git log --oneline -6
git rev-parse HEAD
git show --stat HEAD

最新 Git 狀態：

Repository：
https://github.com/tingniu94/cvw

Branch：
ahb-lockstep-step3

最新 HEAD：
f011d16e9

最近三個 Commit：

f011d16e9 Fix Python 3.9/3.13 Ruff compatibility in write stress runner
1c503236c Complete W5-2 AHB lockstep read and write startup optimization
4ae526608 Complete Step 3I-1 native fault injection and manual CPU validation

W5-2 已由我手動 Commit 與 Push。

GitHub Actions 原本 Python 3.13 因 RUF007 失敗，已修改 run_write_stress.py 的相鄰資料比較方式，保留 Python 3.9 相容性。

使用者已確認 CI 修正成功。

檢查 f011d16e9 的實際 Diff，確認只修改 Python Runner，不影響功能 RTL。

歷史 W5-2 測試證據的 HEAD 為：

4ae526608796a02d882f4854ec2ef9fde43ce2ac

不要因 HEAD 更新而直接判定舊證據失效，應核對 Source、Config、Workload Manifest。

閱讀：
- W0～W5-2 技術報告。
- docs/meeting-progress-log.md。
- W5-0 candidate-design.md。
- W5-1、W5-2 evidence-index.json。
- W5-2 真 CPU FST、CSV、Owner Ledger。
- 最新 Guard、Ingress、Pair、Comparator、Burst Context、F1、Output、EBU 與 RAM RTL。
- 相關 Testbench、Runner 與 Feature Flag。

保留所有 artifacts、backups、未追蹤檔案、歷史資料及原始 Waveform。

確認未追蹤的 src/ebu/ahb_guard.sv 是否仍為目前設計的有效依賴，但不刪除或移動。

Git 由我自行管理。

不得執行：
- git add
- git commit
- git push
- git checkout
- git reset
- git clean
- git stash

## 2. W5-2 最新實測基準

模式：
- 111：Read Fast Path、Write Fast Response、Write Look-ahead。
- 111R：111 + R1 Read Startup。
- 111RT：111R + T2 Write Startup。

| Workload | Single | Legacy | 111 | 111R | 111RT |
|---|---:|---:|---:|---:|---:|
| Hello Wally | 11588 | 12768 | 11702 | 11646 | 11646 |
| Read-heavy | 584 | 1984 | 689 | 619 | 619 |
| Dirty Writeback | 745 | 1647 | 814 | 792 | 776 |

目前 111RT Dirty Writeback：
- 776 cycles。
- 每核 Retired Instructions = 439。
- CPI = 1.768。
- Stall = 253 cycles。
- Guard Wait = 33 cycles。
- 8 個 Write INCR8 Burst。
- 56 次 Write-to-Write Overlap。
- 64 次正確 Physical RAM Write。
- 20,480 bytes RAM 逐 Byte 比對通過。

目前 INCR8：
- Single Read/Write：8/8 cycles。
- R1 Read：8/9 cycles。
- T2 Write：8/10 cycles。
- Saved Read：8/11 cycles。
- Saved Write：8/12 cycles。

R1：
- 79/84 個 Read Burst 使用快速首筆路徑。
- 其餘 5 個 Fallback。

T2：
- Dirty 的 8/8 個 Write Burst 符合資格。
- Startup 4 → 2 cycles。
- 保留每組 7 次 Write Overlap。

W4 Regression：
- OFF/ON 各 52 個命中 Fault 案通過。
- 首筆 4 個 Raw Fault 零 Physical WE。
- 8 個 Late Raw Fault 保留合法 Prefix。
- 無未授權下游接受、錯誤或重複 RAM Write。

完整 F2b 仍為 NOT_MET。

真 Core Timing Skew、Timeout、Rollback、Recovery、STA、Synthesis、Area、Fmax 仍為 Pending。

## 3. W5-3-1：重建剩餘效能差距

使用 W5-2 的真 CPU FST、Controller Intent、per-burst.csv、fallback-reasons.csv、Owner/Response/Physical Write Ledger。

以實際 Rising Edge、AHB Handshake 與 Transaction Owner 重建。

### A. Read-heavy

確認：
- Single = 584 cycles。
- 111RT = 619 cycles。
- 35 個 Read INCR8 Burst。
- 每組額外 1 cycle Startup。
- Burst 以外合計 304 cycles。

確認剩餘 35 cycles 是否全部來自 R1 Startup。

### B. Dirty Writeback

確認：

776 - 745 = 31 cycles

目前分析為：

8×2 + 11×1 + 2×3 - 2 = 31

其中：
- 8 個 T2 Write Burst，各多 2 cycles。
- 11 個 R1 Read Burst，各多 1 cycle。
- 2 個 Saved Read Burst，各多 3 cycles。
- 扣除 Single 原有兩次 Write-to-Read Wait。

使用真 CPU Waveform 驗證以上分解。

尤其追蹤 W5-2 的 C331、C674：

- 舊 Write Owner 完成時間。
- Physical RAM WE。
- A/B Response Credit。
- Context accepted/completed。
- 下一筆 Read NONSEQ。
- 下一筆 Address、Control、Grant、Sequence。
- A/B/M HREADY。
- F1 Authorization。
- 為何無法使用 R1。

### C. Hello Wally

分析：
- 3 個 wait_seen Fallback。
- 692 次 UART polling。
- 37 筆 UART SINGLE Write。
- 是否存在可安全改善的 Startup。

不要將 UART polling 次數假設為固定。

逐一區分：
1. Controller Request Intent。
2. 首次有效 HTRANS。
3. Core-facing Acceptance。
4. M Acceptance。
5. M Completion。
6. A/B Response。

不得藉延後 HTRANS 隱藏 Startup Latency。

優先使用現有同版 Source 的 Waveform 與獨立 Replay。

若證據不足，可使用現有未修改的 Verilator Runner，在新目錄重跑必要代表性基準。

不需要再次執行全部 Regression。

若未重新執行 Simulation，清楚標示使用既有證據，不宣稱為新實測。

## 4. W5-3-2：R0 Read 可行性分析

目前 R1：

U：
A/B 接受 NONSEQ。
Live Compare。
F1 Authorization。
保存 Owner Q。

U+1：
M 接受首筆 Read Address。

U+2：
M 完成首筆 Read。
A/B 收到 Response。
下一筆 SEQ Overlap。

R1 的額外 Startup 為 1 cycle。

研究 R0：

U：
A/B 的完整 Address/Control 比對。
通過 F1 Authorization。
M 在同一個 Rising Edge 合法接受首筆 Read Address。
同步保存正確 Owner。

U+1：
M 完成首筆 Read。
A/B 收到 Response。
下一筆 SEQ Overlap。

理論目標：
- Startup = 0 cycle。
- Request Intent 到首筆 Response = 1 cycle。
- Downstream/Core-facing = 8/8 cycles。
- 保留 7 次 Address/Data Overlap。

### A. 初版 Qualification

只研究：
- RAM Read。
- rv64gc。
- 64-bit AHB。
- BURST_EN=1。
- RAM_LATENCY=0。
- 完整、64-byte 對齊的 INCR8。
- NONSEQ。
- HSIZE=3。
- 相同且合法的 IFU 或 LSU Grant。
- 雙側同緣有效接受。
- 完整 Address/Control/Sequence 相符。
- Ingress、Comparator、Output、Context 空閒。
- 無舊 Owner、Credit、wait_seen、Error 或 Fault。

初版排除：
- MMIO。
- SINGLE。
- 非 RAM。
- Write。
- Lock。
- Timing Skew。
- Cross-Burst。

### B. 具體 RTL 分析

分析是否能在不跳過 F1 的情況下，使：

Live Compare → F1 Authorization → M Address

在同一個 cycle 完成。

必須確認 M Address 在 Rising Edge 前已有效且穩定。

不可使用同一個 Rising Edge 更新後的 Q，假裝 M 已經在該 Rising Edge 接受。

列出完整實際訊號依賴，包括：

HREADY → HTRANS → EBU mux → Comparator → F1 → M_HADDR/HTRANS

以及可能的：

M_HREADY → A/B_HREADY

分析是否產生組合迴路。

必須確保：
- 完整 MATCH 與 Authorization 先於 M Acceptance。
- 不將未授權交易送往 Shared Uncore。
- 不跳過任何既有合法性檢查。
- 不只比較部分欄位。
- 不提前回覆。
- 不重複 Capture、Pair、Authorization、Response。
- 不重複推進 Sequence。
- 不遺失已接受交易。

### C. Wait 與 Fallback

若 M_HREADY=0：

分析：
- Address/Control 如何保持穩定。
- 雙側已接受的 Request 如何保存。
- Direct Path 是否需要轉換至 Saved Path。
- Owner Q、Context、Response Credit 如何更新。
- 是否可能非法撤回已提出的 Address。
- 是否可能重複送出 M Transaction。

R0 不能只在無 Wait 的理想 Waveform 正確。

必須提出 Wait、Skew、ERROR、Reset、Mismatch、Sticky Fault 的安全設計。

若無法證明可行，明確列為不可行或待驗證。

不得為了達到 0 cycle 而修改原 CPU、破壞 AHB 協定或跳過 F1。

本次不進行實作。

## 5. W5-3-3：Cross-Burst R1 可行性分析

研究舊 Write Burst 最後一筆完成時，是否能同拍處理下一個 Read Burst 的首筆比對與授權。

特別使用 Dirty Writeback 的 C331、C674 真 CPU 證據。

候選流程：

U：
- 舊 Write 正確完成。
- Physical RAM WE 使用舊 Owner Q。
- A/B 舊 Response 正確結算。
- 同拍接受新的 Read NONSEQ。
- 比對新 Read Address/Control/Sequence。
- 通過 F1 才保存新 Owner Q。

U+1：
M 接受新 Read Address。

U+2：
M 完成新 Read 首筆。
A/B 收到 Response。

分析：
- 舊 Owner 與新 Owner 如何交接。
- Context accepted/completed 如何更新。
- F1 是否能合法授權新 Burst。
- Sequence 是否正確。
- 舊 Response Credit 不被新 Request 覆蓋。
- 舊 RAM Write Data、Mask、Address 不被新 Owner 污染。
- RAM 單埠 Write-to-Read 衝突。

若新 Read 出現 Mismatch：
- 舊已授權 Write 仍可合法完成。
- 新 Read 不得取得未授權的 M Acceptance。
- Sticky Fault 正確鎖存。

另分析：
- Read-to-Read。
- Read-to-Write。
- Write-to-Read。
- Write-to-Write。

但初版只優先考慮有真 CPU 證據的 Write-to-Read。

不可為跨 Burst 優化而提前授權首筆 Write。

R1 Cross-Burst 與 R0 Read 應可獨立評估，不假設兩者必須同時實作。

Hello Wally 三個 wait_seen Fallback 需另外分析，不直接移除原保護條件。

## 6. W5-3-4：理論效能與風險比較

比較以下方案：

A. 保留 W5-2。
B. R0 Read。
C. Cross-Burst R1。
D. R0 + Cross-Burst 的可能組合。

逐 Workload、逐 eligible Burst 計算：
- Baseline。
- 預計節省 cycles。
- 預計 Total Cycles。
- 相對 Single Core 差距。
- 相對 W5-2 改善。
- 適用條件。
- Fallback。
- 安全性風險。
- 組合路徑風險。
- RTL 修改複雜度。

R0 Read-heavy：

619 - 35 = 584 cycles

前提是 35 個 R1 Read Burst 全部符合 R0 資格，其他成本不變。

R0 Dirty：

776 - 11 = 765 cycles

前提是 11 個原本使用 R1 的 Read Burst 全部符合 R0 資格，其餘成本不變。

Cross-Burst R1 Dirty：

776 - 4 = 772 cycles

前提是兩個 Saved Read Burst 的 Startup 均從 3 降到 1，其他成本不變。

以上是理論目標，不是實測。

不可把兩種優化的收益直接相加，必須考慮實際資格、交易時序與 RAM Wait 變動。

Hello Wally 必須考慮 UART polling 次數變動。

另外說明：
- T2 Write 目前為何仍有 2 cycles Startup。
- 首筆 Raw Write Data 的安全限制。
- 是否值得停止進一步 Write Startup 優化。

本階段不實作 T1 Write。

## 7. W5-4 建議與驗收提案

完成分析後，推薦以下其中一項：

方案 A：
W5-4 實作 R0 Read。

方案 B：
W5-4 實作 Cross-Burst R1。

方案 C：
保留 W5-2，暫停效能優化，整理 Meeting 並規劃後續 Fault Validation。

優先評估 R0，因為 Read-heavy 有機會達到 Single Core 的 584 cycles。

但若：
- 組合迴路風險太高。
- 需要破壞既有 F1。
- 需要修改原 CPU Pipeline。
- 會失去 Fault Containment。
- Owner/Credit 無法安全結算。
- 必須大幅重寫已通過測試的架構。

則不推薦實作。

對推薦方案提出：
1. 最小 RTL 修改範圍。
2. 獨立 Feature Flag，預設 OFF。
3. 新舊架構圖。
4. 逐 Rising Edge Timing Diagram。
5. Signal Dependency Graph。
6. Qualification 與 Fallback。
7. Assertions。
8. Verilator Directed Test。
9. 真雙核心三個 Workload Benchmark。
10. W1～W5-2 Regression。
11. W4 52 個命中 Fault 案。
12. 首筆 Raw Fault 零 WE。
13. Late Raw 合法 Prefix。
14. 手動植錯介面。
15. PASS/FAIL/Pending 驗收門檻。

R0 若實作，必須實際驗證：
- U 緣 M Acceptance。
- U+1 Response。
- 8/8 cycles。
- 7 次真正 Overlap。
- 不提前送未授權交易。

Cross-Burst 若實作，必須驗證：
- 舊 Owner 正確完成。
- 新 Owner 同緣合法保存。
- 新舊 Data/Address/Credit 無錯配。
- 未授權 Side Effect = 0。

以上僅為下一階段提案。

未取得我的授權，不得進入 W5-4。

## 8. 開發紀錄與證據保存

新增：

artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/

若已存在，使用下一個尚未使用的 Run 編號。

保存：
- codex-prompt.md
- codex-summary.md
- commands.log
- initial-status.txt
- final-status.txt
- initial.diff
- final.diff
- source-config-workload-manifest.json
- replay-baseline.csv
- remaining-cost-breakdown.csv
- first-beat-edge-table.csv
- cross-burst-edge-table.csv
- candidate-design.md
- signal-dependency.md
- risk-matrix.csv
- theoretical-performance.csv
- architecture.svg
- timing-diagram.svg
- evidence-index.json
- summary.json

新增技術報告：

docs/ahb-dual-core-write-pipeline-w5-3.md

追加：

docs/meeting-progress-log.md

記錄：
- 日期與 Step。
- 最新 Git Commit。
- GitHub CI 修正。
- 本次工作目標。
- 完整 Codex 指令及回覆。
- 分析方式。
- Waveform 與交易證據。
- 架構候選方案。
- 理論效能。
- 安全性及風險。
- PASS/FAIL/Pending。
- 下一階段建議。

每完成一個子階段立即保存 Checkpoint，避免 Codex 額度中斷造成資料遺失。

不得覆寫、刪除舊 Run。

開始及結束核對 Source Hash，證明未修改功能 RTL、原 TB、Config 或 Workload。

## 9. 最終回覆格式

1. W5-3 結論與分析範圍。
2. 最新 Git 與 CI 狀態。
3. W5-2 剩餘效能差距的實際證據。
4. R0 Read 候選架構與逐拍 Timing。
5. R0 的 HREADY、F1、Owner、Credit 依賴。
6. R0 可行性與組合迴路風險。
7. Cross-Burst R1 候選架構。
8. 真 CPU 兩個 Write-to-Read 邊界證據。
9. 三 Workload 理論效能比較。
10. 推薦 W5-4 方案及理由。
11. RTL 最小修改與 Verilator 驗收提案。
12. Git、開發紀錄與證據位置。
13. 尚未完成項目。
14. 45～60 秒 Meeting 口頭摘要。

完成 W5-3 後停止，等待審查。

不修改功能 RTL。
不進入 W5-4。
不自行 Commit。
不執行 STA。
不捏造測試數據。
不宣稱完整 F2b 已完成。

</details>

<details>
<summary>Codex 回覆與審查摘要</summary>

# W5-3 審查摘要

1. **結論**。完成 W5-2 六份真 CPU FST 的獨立 Replay 與 RTL 分析。建議 W5-4 優先評估 R0 Read，前提是 F1 能在無回授下完成同拍授權。候選方案均待實作驗證。
2. **Git、CI**。ahb-lockstep-step3 的 HEAD 為 f011d16e991a7e0cd1bad294f49f39f218a5eeb9。Diff 僅改 run_write_stress.py 的相鄰 Epoch 比較。CI 成功依使用者確認。歷史 Manifest 唯一差異為該 Runner。舊 ahb_guard.sv 未列入現行 Build。未找到適用的 AGENTS.md。
3. **剩餘成本**。Read-heavy 35 個 R1 各多 1 cycle，Burst 外都是 304。Dirty 8×2+11×1+2×3−2=31，Burst 外都是 575。Hello 差距為 42 個 Burst cycles 與 16 個其他 cycles。Single 與 111RT 的 UART polling 分別為 1216、692，Write 都是 37。
4. **R0**。U 同緣 A/B/M 接受，F1 必須在緣前核准 live Address，U+1 雙 Response 與下一 SEQ，U+8 尾筆。目標 8/8、7 次 Overlap。79 個原 R1 首筆符合既有 Waveform 資格篩選。
5. **Owner 與 Credit**。U 保存 Owner Q、DATA 1/0，兩側 WAIT_RESPONSE。U+1 以舊序號、雙 Credit、M_HREADY 和無 ERROR 判定成功。禁止以新 Claim 控制 EMPTY 的 HREADY。
6. **可行性**。直接接線會形成 authorized → down_accept → events[8] → cmd_ready → authorized。前置授權要使用原 F1 合法性和獨立狀態，握手另作稽核。U 遇 M Stall 保留 M bundle，雙側已接請求走 Saved。U+1 Stall 持有已授權 Owner，禁止重發。
7. **Cross-Burst**。U 以舊 Q 完成 WE 和雙回覆，另以 F1 首筆規則核准新 Read。U+1 才送 M，U+2 回覆。當拍 Mismatch 或 Late Raw 問題禁止新授權，保留舊合法結算。
8. **Dirty 邊界**。C331、C674 分別為 Owner 55→56、127→128，兩拍均有合法 WE 和雙 Credit，Context 8/7，無新 M Acceptance。Single C323、C652 同拍送 Read，下一拍各有一個 RAM Wait。
9. **理論效能**。依序為 Read-heavy、Dirty、Hello。A 保留 619/776/11646，B R0 為 584/765/11613，C Cross 為 619/772/11646，D 兩者為 584/761/11613。Hello 估值假定其他間隔不變，Polling 會影響總量。D 需讓兩個重排邊界仍符合資格。
10. **推薦**。R0 對 Read-heavy 的潛在改善為 5.654%，Cross 僅在 Dirty 節省 4 cycles。保留 T2 與三個 wait_seen Fallback。若無法安全切斷迴路，維持 W5-2。
11. **驗收**。獨立預設 OFF 的 ENABLE_READ_ZERO，最小範圍為 Guard、F1、Output、Top、TB 和 Runner。Verilator 驗證實際握手、Wait、Skew、ERROR、Reset、Sticky Fault、三 Workload 及 W1～W5-2 Regression。重定位 W4 52 命中案，首筆 Raw 四案零 WE，Late Raw 八案僅合法 Prefix。保留手動植錯介面、56 WW、64 WE、20,480 bytes。
12. **紀錄**。docs/ahb-dual-core-write-pipeline-w5-3.md，docs/meeting-progress-log.md，artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/。起訖 Source Hash 一致。只新增報告與分析資料並追加 Meeting Log。
13. **Pending**。R0、Cross、真 Core Timing Skew、Timeout、Rollback、Recovery、Synthesis、STA、Area、Fmax。完整 F2b NOT_MET。W5-3 停止待審。
14. **Meeting 口頭摘要**。這次重播六份真 CPU Waveform，確認 Read-heavy 多出的 35 拍都在首筆 Startup。每組原本多一拍，若 R0 能讓雙核和下游同緣接受，理論上可從 619 回到 Single Core 的 584。最大的風險是 F1 會讀回下游握手，必須先切斷回授並保留完整授權。Dirty 的兩個跨 Burst 邊界都有舊 Write 正在完成，獨立改善只能省四拍。建議下一步先驗證 R0，保持 Write 保護與原有回覆規則，再用真 CPU 和 Fault Injection 決定是否採用。

</details>

[技術報告](ahb-dual-core-write-pipeline-w5-3.md) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/commands.log) · [checkpoint](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/checkpoint) · [initial-status.txt](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/initial-status.txt) · [final-status.txt](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/final-status.txt) · [source-config-workload-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/source-config-workload-manifest.json) · [replay-baseline.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/replay-baseline.csv) · [remaining-cost-breakdown.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/remaining-cost-breakdown.csv) · [first-beat-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/first-beat-edge-table.csv) · [cross-burst-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/cross-burst-edge-table.csv) · [uart-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/uart-edge-table.csv) · [r0-eligibility.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/r0-eligibility.csv) · [candidate-bursts.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/candidate-bursts.csv) · [candidate-design.md](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/candidate-design.md) · [signal-dependency.md](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/signal-dependency.md) · [risk-matrix.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/risk-matrix.csv) · [theoretical-performance.csv](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/theoretical-performance.csv) · [architecture.svg](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/architecture.svg) · [timing-diagram.svg](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/timing-diagram.svg) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/evidence-index.json) · [summary.json](../artifacts/ahb-lockstep-write-pipeline/w5-3-run-001/summary.json)


## 2026-12-26｜W5-4 R0 Read Zero-Startup 與 WSL 中斷後恢復

本次在原 Run 接續工作。已核對 Source、Config、Workload 與 Binary，保留 W5-3 及 W5-4 原始證據。中斷紀錄、補跑 RC、各階段 Checkpoint、分析工具修正與結果見下列連結。

<details>
<summary>完整 W5-4 指令</summary>

# Step W5-4：R0 Read Zero-Startup 實作與安全驗證

請全程使用繁體中文回覆，保留英文技術名詞、Signal、Module、Source code 與檔案路徑，遵守 AGENTS.md（若存在）。

本次正式授權執行 W5-4，僅實作 R0 Read。

不實作 Cross-Burst R1。
不進入 W5-5。
不進一步縮短 Write Startup。
不執行 Synthesis、STA、Area、Fmax。
不安裝 CAD Tools。
不自行 Commit。

## 1. 確認目前專題狀態

先執行：

git branch --show-current
git status --short
git log --oneline -6
git diff --check

預期 Branch：
ahb-lockstep-step3

預期 HEAD：
f011d16e991a7e0cd1bad294f49f39f218a5eeb9

RTL 基準為 1c503236c。
f011d16e9 僅為 Python Runner 的 CI/Ruff 相容性修正。

閱讀：
- AGENTS.md（若存在）
- docs/ahb-dual-core-write-pipeline-w5-0.md
- docs/ahb-dual-core-write-pipeline-w5-1.md
- docs/ahb-dual-core-write-pipeline-w5-2.md
- docs/ahb-dual-core-write-pipeline-w5-3.md
- docs/meeting-progress-log.md
- W5-3 candidate-design.md
- W5-3 signal-dependency.md
- W5-3 risk-matrix.csv
- W5-3 r0-eligibility.csv
- W5-3 evidence-index.json
- W5-2 Benchmark、Fault Matrix、Regression 與手動植錯工具

保留 artifacts/、backups/、未追蹤檔案、原始 FST、測試紀錄與歷史證據。

Git 由我自行管理，不得自行 add、commit、push、checkout、reset、clean 或 stash。

## 2. W5-4 目標

新增 R0 Read Zero-Startup Fast Path。

在符合資格的 RAM INCR8 Read 中，使 A/B/M 在同一 Rising Edge 接受首筆 Address。

新增預設 OFF 的：
- ENABLE_READ_ZERO
- CVW_READ_ZERO

保留：
- 原始 CPU 五級 Pipeline。
- 原始 AHB Address Phase 與 Data Phase。
- rv64gc BURST_EN=1。
- 原始 Cache、IFU、LSU、EBU Arbitration。
- Write Look-ahead。
- Write Fast Response。
- Read Fast Path。
- R1 Read Startup。
- T2 Write Startup。
- W2 RAM Write 修正。

R0 首版適用條件：

- 64-bit RAM INCR8 Read。
- HSIZE=3。
- 完整且 64-byte 對齊的 Burst。
- 首筆 NONSEQ。
- A/B 同緣有效。
- IFU/LSU Grant 合法且相符。
- 完整 Address、Control、Sequence MATCH。
- Ingress、Output、Context 處於合法空閒狀態。
- 無舊 Owner、Pending Response、Outstanding Credit、Wait 或 Fault。
- 下游確實可接受。

不符合資格時安全回退，保留既有正常路徑。

## 3. W5-4A：優先解決 F1 組合回授

W5-3 已確認以下風險：

authorized
→ M valid
→ down_accept
→ events[8]
→ cmd_ready
→ authorized

不得直接把現有 authorized 接到 M_HADDR/HTRANS。

先重新確認最新 Guard、Burst Context/F1、Output、Ingress、Top 與 Uncore RTL。

優先共用原本 F1 的完整合法性檢查，將功能合理分成：

1. Pre-authorization：
根據既有 State、Context、Credit、Live Payload 與完整 MATCH 決定是否允許新交易，不依賴當拍 downstream handshake 所形成的組合回授。

2. Handshake / State Update：
根據實際 A/B/M Acceptance 更新 Owner、Sequence、Context、Response Credit。

必須確認：

- 不省略任何既有 Authorization 檢查。
- 不複製出行為不一致的兩套 F1。
- EMPTY Ingress 的 HREADY 仍由原有狀態決定。
- R0 Claim 不直接回授控制 A/B_HREADY。
- 不存在 M Address 至當拍 M_HREADY/HRESP 的有效組合迴路。
- 不產生 Double Acceptance 或 Owner 錯配。
- 已知 Mismatch 優先封鎖新授權。
- U 遇 Stall 時保持合法 M bundle。
- 若 A/B 已接受、M 未接受，正確保存交易並回退。
- U+1 遇 Stall 時保留合法 Owner 與 Credit。

繪製修改前後 Signal Dependency Diagram，標示 RTL Module、Signal 與行號。

若無法安全分離 F1 授權與實際握手更新，保存分析與 FAIL/Pending 證據，停止等待我的審查。

不得為了達成 Zero-Startup 強制實作不安全的架構。

## 4. W5-4B：R0 RTL 實作與 Timing

最小修改範圍：

- Guard
- Burst Context / F1
- Output
- Top Parameter
- Testbench
- Runner

若需要修改其他功能 RTL，先說明原因，停止等待審查。

U 為 A/B 首筆 NONSEQ Address Acceptance 的 Rising Edge。

預期 R0 Timing：

U 之前：
- 完整 Live Compare。
- 完整 F1 Pre-authorization。
- 選擇合法 M Address。

U：
- A/B/M 同緣接受首筆 Address。
- 保存合法 Owner Q。
- A/B 進入 WAIT_RESPONSE。
- Output/F1 進入 DATA。
- Context accepted=1、completed=0。
- expected_addr=base+8。
- pair_seq 只前進一次。

U+1：
- 首筆 Data Completion。
- A/B 正確收到 Response。
- 接受下一筆合法 SEQ。

U+8：
- 完成尾筆。

零等待驗收目標：
- Downstream latency = 8 cycles。
- Core-facing latency = 8 cycles。
- 每個 INCR8 有 7 次真正 Overlap。
- 8 筆合法 Acceptance。
- 8 筆 Completion。
- A/B 各 8 次 Response。
- Owner、Sequence、Credit 一一對應。

ENABLE_READ_ZERO OFF 時必須維持 W5-2 行為。

## 5. W5-4C：Directed Test

使用 Verilator 執行 Build、Lint、Simulation 與 Assertions。

涵蓋：

- R0 Zero-wait INCR8。
- U、U+1 與後續 Beat 的 Wait。
- Wait 1、2、4 cycles。
- A/B 雙向合法 Timing Skew。
- Address、Control、Sequence Mismatch。
- ERROR 兩拍協定。
- Common Reset。
- RAM 邊界。
- 不合格 R0。
- 舊 Owner、Credit、wait_seen。
- Different Grant、HSIZE。
- IDLE、BUSY、SINGLE、UART。
- Saved Path Fallback。
- 原有 Read、Write 功能。

確認不存在：

- UNOPTFLAT。
- Driver Conflict。
- Combinational Loop。
- 未授權 M Acceptance。
- 重複接受。
- 過早 Response。
- 錯誤或重複 RAM Write。
- 未解釋的 Owner 或 Credit 錯配。

不得關閉 Assertion、跳過 Comparator、強制 Fault Flag、偽造 MATCH 或放寬原有保護。

## 6. W5-4D：真雙核心效能驗證

重新執行真正 CV-Wally CPU，不得只對舊 FST 進行 Replay。

使用與 W5-2 相同 Configuration、ELF、ROI、初始狀態與 RAM_LATENCY=0。

比較三種模式：

- Single
- 111RT（R0 OFF）
- 111RT + R0（可命名 111RTZ）

基準：

| Workload | Single | 111RT | R0 理論目標 |
|---|---:|---:|---:|
| Hello Wally | 11588 | 11646 | 11613 |
| Read-heavy | 584 | 619 | 584 |
| Dirty Writeback | 745 | 776 | 765 |

以上 R0 目標均為 W5-3 理論估計，不能直接列為實測結果。

量測：

- Total Cycles。
- Retired Instructions/core。
- CPI。
- Stall。
- Guard Wait。
- Read/Write Burst Latency。
- Startup Latency。
- Overlap。
- Physical RAM WE。
- UART polling 次數。

核對 Controller Intent、首次有效 HTRANS、A/B/M Acceptance，避免把等待隱藏在有效 Request 出現之前。

W5-3 共找到 79 個可能適用 R0 的原 R1 Read Burst：

- Hello：33。
- Read-heavy：35。
- Dirty：11。

若實測結果與理論不同，逐 Burst、Gap、Wait、Fallback 與 UART polling 說明原因。

不得為了符合預估數字修改 Workload 或監測方式。

Dirty Writeback 必須保留：

- 8/10 Write Burst latency。
- 56 次 Write Overlap。
- 64 次正確 Physical RAM Write。
- 正確 RAM 逐 Byte 比對。

## 7. W5-4E：Fault Injection 與 Regression

沿用 Verilator 與 W4/W5-2 真雙核心植錯介面。

新增 R0 首筆 Read 的代表性 Native Core RTL / Boundary Fault Test，依實際支援的 Signal 驗證 Address、Control、Sequence 等 Mismatch 能在 M Acceptance 前被阻擋。

重新執行 W4 的 52 個已命中案例，R0 ON/OFF 分開記錄。

依最新 Owner、Address、Beat 重新定位注入時機，不直接套用歷史絕對 Cycle。

必須保留：

- 四個首筆 Write Raw Fault 零 WE。
- 八個 Late Raw Fault 僅允許合法 Q 與 Prefix 寫入。
- 未授權 Downstream Acceptance = 0。
- 未授權或錯誤 Physical WE = 0。
- 已授權合法交易正確完成及回覆。

明確區分：

- Requested。
- Activated。
- Propagated。
- Detected。
- Contained。
- Not Exercised。

執行 W1～W5-2 相關 Regression。

保留手動植錯功能，提供實際可複製執行的 Verilator Build、No-Fault、Core A/B Fault、R0 Read Fault、Late Raw Fault 指令與 GTKWave 操作說明。

Synthetic Timing Skew 不得宣稱為真 Core Timing Skew。

未完成項目標示 Pending。

## 8. 開發紀錄與證據保存

新增：

artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/

若已存在，使用下一個尚未使用的編號。

保存：
- codex-prompt.md
- codex-summary.md
- commands.log
- config-manifest.json
- initial/final Git Status
- Git Diff
- Signal Dependency Diagram
- Architecture Diagram
- Timing Diagram
- 原始 FST
- 原始 CSV
- 逐 Edge Table
- Owner Ledger
- Activation Ledger
- Physical Write Ledger
- performance-summary.csv
- per-burst.csv
- controller-intent.csv
- test-matrix.csv
- regression.csv
- fault-config.md
- Build/Lint/Simulation Logs
- file-change-summary.md
- evidence-index.json
- summary.json

新增：

docs/ahb-dual-core-write-pipeline-w5-4.md

追加：

docs/meeting-progress-log.md

保存完整 Codex 指令及回覆、修改原因、原始 FAIL 證據、Bug 與修正過程、實際測試結果與下一步。

每完成一個子階段立即保存 Checkpoint，以免額度中斷造成進度遺失。

## 9. 最終驗收

必須以實際 Verilator Simulation 證明 R0 成功，不得宣稱理論分析為實作 PASS。

若出現：
- Combinational Loop。
- 未授權 M Acceptance。
- 錯誤或重複 WE。
- 過早 Response。
- Owner、Sequence、Credit 錯配。
- 未解釋的效能差異。

列為 FAIL，保存證據並停止等待審查。

如無法安全完成 R0，維持 W5-2 為已驗證基準。

完整 F2b 維持 NOT_MET。

真 Core Timing Skew、Timeout、Rollback、Recovery、Synthesis、STA、Area、Fmax 維持 Pending。

## 10. 最終回覆格式

1. W5-4 結論與驗收範圍。
2. Git 與基準。
3. F1 前置授權與組合迴路解法。
4. 修改的 RTL 與 Testbench。
5. R0 架構圖及逐 Rising Edge Timing。
6. Directed Test 與 Fallback。
7. 三個真 CPU Workload 實測結果。
8. Fault Injection 與手動植錯指令。
9. Build、Lint、Simulation、Regression。
10. Bug 與修正過程。
11. Git Diff、紀錄與證據路徑。
12. 尚未完成項目。
13. 45～60 秒 Meeting 口頭摘要。

完成 W5-4 後停止等待審查。

不進入 W5-5。
不實作 Cross-Burst。
不執行 STA。
不自行 Commit。
不捏造測試結果。

</details>

<details>
<summary>完整恢復指令</summary>

# Step W5-4：WSL 異常中斷後恢復工作

請全程使用繁體中文，保留英文技術名詞，遵循原本 W5-4 指令與驗收標準。

本次授權接續中斷的 W5-4，不是重新開始。

## 1. 中斷與恢復紀錄

2026/12/26 執行 W5-4 期間，Windows C 槽僅剩約 3.4 GB，WSL 發生 Input/output error，導致 Codex 工作中斷。

目前已完成：
- WSL Shutdown。
- ext4.vhdx 完整備份及 SHA-256 驗證。
- Ubuntu 已移至 D:\WSL\Ubuntu-24.04。
- 完整備份已保存在外接 SSD。
- D 槽剩餘 236.17 GB。
- Ubuntu、Git、Verilator、Codex 均可正常啟動。
- 原本未提交的 W5-4 RTL、TB 與 artifacts 均保留。

目前環境：
- Repository：~/cvw
- Branch：ahb-lockstep-step3
- 原基準 HEAD：f011d16e9
- Verilator：5.036
- Codex CLI：0.179.0
- 原有 Run：artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/

## 2. 恢復前檢查

先確認：
- Git Status、HEAD、Git Diff。
- 原有 W5-4 Codex 工作紀錄。
- 既有 Checkpoint、commands.log、Build Log。
- 已完成、未完成及可能因 I/O Error 損毀的測試產物。
- 原始 FST、CSV、Ledger 是否完整且可讀。
- RTL 與 TB 是否符合中斷前的設計進度。
- 是否仍有殘留的 Simulation 或 Build Process。

不得假設中斷前所有測試均已成功。

## 3. 接續原本 W5-4

沿用原本 W5-4 R0 Read 的架構、修改限制與完整驗收標準。

優先利用已驗證且完整的既有證據。

只補跑：
- 中斷時尚未完成的測試。
- 無法證明完整性的測試。
- 因環境異常而失敗的測試。
- 最終 RTL 與既有測試 Binary 不一致的測試。
- 原 W5-4 驗收標準尚未覆蓋的項目。

不得因已有 Log 或 Waveform 檔案就直接判定 PASS。

保留原始失敗與中斷證據。
需要重新 Build 或測試時，使用新的子目錄保存結果，不覆寫原始產物。

## 4. 儲存空間管理

執行大型 Build 或 Regression 前後檢查：

df -h /
df -h /mnt/d

注意 WSL 虛擬磁碟可用容量不等於 Windows D 槽實際可用容量。

若 D 槽剩餘空間低於 30 GB，停止啟動新的大型測試，保存進度並回報。

不自行刪除 artifacts、backups、FST 或歷史測試資料。

不重複產生不必要的大型 Build 產物。

每個子階段完成後立即保存 Checkpoint。

## 5. 開發紀錄

在原本 W5-4 Run 中新增 recovery-log.md，記錄：
- 中斷原因。
- WSL 恢復狀態。
- 中斷前完成的工作。
- 檔案完整性檢查。
- 補跑的測試與原因。
- 實際執行結果與 Return Code。
- Git Diff 與最終驗證結果。

完成 W5-4 後，更新技術報告、Meeting Progress Log、Evidence Index 與 Summary。

## 6. 限制

不自行 Commit、Push、Reset、Clean 或 Stash。
不進入 W5-5。
不新增其他效能優化。
不實作 Cross-Burst R1。
不執行 STA、Synthesis、Area 或 Fmax。
不放寬原本 W5-4 驗收標準。

確認現有進度後，直接接續未完成的 W5-4 工作。
完成後依照原本要求格式回報，停止等待審查。

</details>

<details>
<summary>Codex 回覆與審查摘要</summary>

# W5-4 審查摘要

1. **結論**。R0 在已測範圍 PASS。79 個合格 RAM Read INCR8 全部達到 Startup 0、8/8 cycles、7 次 Overlap。W5-4 接續原 Run，真 CPU 結果來自本輪實際 Simulation，恢復後完成獨立 Replay。
2. **Git**。ahb-lockstep-step3，HEAD f011d16e991a7e0cd1bad294f49f39f218a5eeb9，RTL 基準 1c503236c。381 個 Manifest Hash、25 個 Workload 檔案與三個 CPU Binary 一致。git diff --check 通過。
3. **F1**。direct_authorized 由完整 start_match、direct_ready 和共用 reasons 產生。events[8] 檢查握手，前置授權不讀下游當拍事件。EMPTY HREADY 由 Ingress State 決定，Uncore 使用已取樣 Select 與 RAM readyreg。
4. **修改**。Guard、Burst Context/F1、Output、Top、Testbench、Monitor 與 Replay。ENABLE_READ_ZERO、CVW_READ_ZERO 預設 OFF。恢復期間保留現有 RTL 與 TB。
5. **Timing**。Dirty LSU Owner 8，C22 450 ps A/B/M 同緣接受，C23 回覆與 SEQ 1，C23–29 共 7 次 Overlap，C30 530 ps 尾筆。C31 完成 8/8，雙 Credit 清除。
6. **Directed**。七組 745 案通過。涵蓋 Wait、雙向 Synthetic Skew、ERROR、Reset、Grant、Sequence、邊界及 Fallback。U Stall 保存 Request，U+1 Stall 保留 Owner。
7. **真 CPU**。Single、111RT、111RTZ 依序為 Hello 11588/11646/11625，Read-heavy 584/619/584，Dirty 745/776/765。Hello 多一次 polling，增加 7 cycles 交易與 5 cycles 間隔。Dirty 保留 8/10、56 WW、64 WE、20,480 bytes 一致。
8. **Fault**。W4 OFF/ON 各 52 命中，另各 8 個首筆 Read Fault 通過。首筆 Raw 四案零 WE，Late Raw 八案僅合法 Q 與 Prefix。Transaction 512 未命中。手動指令在 fault-config.md。
9. **Regression**。Verilator 5.036，--timing --assert。W1 四模式、W2 三組各 135 案/140 Epoch、W3、W4、W5-1、W5-2、3I-1、F1、3B–3E、F3a 通過。無 UNOPTFLAT 或 Driver Conflict。
10. **修正**。原 Runner 的路徑、Reset 觸發、Write Pipeline 參數與 Late Raw Replay 已修正。WSL 中斷後重建 zerooff-final、3B 和 F3a，重新驗證 3C–3E。748 份原始非空 FST 可解碼。恢復工具的 import、動態函式與缺失 Result 問題已修正。
11. **紀錄**。docs/ahb-dual-core-write-pipeline-w5-4.md、docs/meeting-progress-log.md、artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/。原始紀錄與 recovery-001 分開保存。D 槽 237→236 GiB。Git 未 Commit。
12. **Pending**。真 Core Timing Skew、Timeout、Rollback、Recovery、hierarchical Grant 工具相容性、Synthesis、STA、Area、Fmax。完整 F2b NOT_MET。W5-4 停止待審。
13. **Meeting 口頭摘要**。W5-4 讓雙核和共用 Bus 在同一個 Rising Edge 接受首筆 Read。79 個合格 Burst 全部達到零 Startup，下一拍回覆，保留七次 Overlap。Read-heavy 回到 Single Core 的 584 cycles，Dirty 降到 765，仍有 64 次正確 RAM Write。Hello 省了 21 拍，因為 UART 多輪詢一次。兩組 W4 各 52 個命中案都通過，首筆 Raw Fault 零寫入。WSL 中斷後已重播原始 Waveform，補跑損毀的測試。真 Core Skew 和完整 F2b 仍待驗證。

</details>

[技術報告](ahb-dual-core-write-pipeline-w5-4.md) · [recovery-log.md](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/recovery-log.md) · [recovery-001/commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/recovery-001/commands.log) · [recovery-001/checkpoint](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/recovery-001/checkpoint) · [recovery-001/inventory.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/recovery-001/inventory.csv) · [commands.log](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/commands.log) · [initial-status.txt](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/initial-status.txt) · [final-status.txt](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/final-status.txt) · [final.diff](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/final.diff) · [file-change-summary.md](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/file-change-summary.md) · [config-manifest.json](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/config-manifest.json) · [architecture.svg](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/architecture.svg) · [signal-dependency.svg](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/signal-dependency.svg) · [timing-diagram.svg](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/timing-diagram.svg) · [recovery-001/r0-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/recovery-001/r0-edge-table.csv) · [first-beat-edge-table.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/first-beat-edge-table.csv) · [controller-intent.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/controller-intent.csv) · [owner-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/owner-ledger.csv) · [response-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/response-ledger.csv) · [physical-write-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/physical-write-ledger.csv) · [performance-summary.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/performance-summary.csv) · [per-burst.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/per-burst.csv) · [activation-ledger.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/activation-ledger.csv) · [test-matrix-recovered.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/test-matrix-recovered.csv) · [regression.csv](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/regression.csv) · [fault-config.md](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/fault-config.md) · [evidence-index.json](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/evidence-index.json) · [summary.json](../artifacts/ahb-lockstep-write-pipeline/w5-4-run-001/summary.json)

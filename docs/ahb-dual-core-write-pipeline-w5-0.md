# W5-0｜First-beat Startup Latency Design Analysis

2026-12-26 · ahb-lockstep-step3 · HEAD 4ae526608796a02d882f4854ec2ef9fde43ce2ac。W3 真 CPU 證據的唯讀重建與 W4 Fault 證據核對已完成。建議先做 R1 Read，僅涵蓋空閒、零等待 RAM INCR8。W5-1 尚待審查。此處的 111 表示 Read Pipeline、Write Fast Response、Write Pipeline 全開。W1–W4 的工作區版本包含 HEAD 以外的修改，依 W3 原始 Config/Workload Manifest 與本次檔案雜湊保留版本資訊。

## 1. 量測契約

依 [3H-4](ahb-dual-core-step3h-4.md)、[W0](ahb-dual-core-write-pipeline-w0.md)、[W1](ahb-dual-core-write-pipeline-w1.md)、[W2](ahb-dual-core-write-pipeline-w2.md)、[W3](ahb-dual-core-write-pipeline-w3.md)、[3I-1](ahb-dual-core-step3i-1.md) 與 [W4](ahb-dual-core-write-pipeline-w4-native.md)。rv64gc、RAM_LATENCY=0、BURST_EN=1。ROI 從 Reset Release 起至 retired tohost 且排空，依 testbench/common/cpu_performance.svh:63–106。C0 為 230 ps，Ck 為 230+10k ps，僅為模擬時間。FST 取 Rising Edge 更新前，對照 cpu-samples、ahb-samples、guard-samples、W3 Edge Table、Owner Ledger 與 Per-burst。Dirty 使用 traced 版本，另兩項讀取原始 read、hello。每個 stream 先結算舊 Data Owner，再檢查 HREADY && HTRANS[1]。按順序核對地址、方向、Data、Strobe、Response 與第二筆及尾筆。未重新模擬。

U 是首次有效 Address/Control 與 EBU Grant 的取樣緣。所有首筆在 U 即接受，111 A/B 同緣 Ingress Capture。Single 在 U 同時接受 M。M 表示下游 Address Acceptance，D 為首筆 Data Completion。每個 INCR8 的 D 同時為上游 Response 和第二筆 A/B/M Address Acceptance，尾筆亦同緣完成並回覆。UART 另列說明。Startup=M−U，完整延遲=Response−首次有效 Edge。另保留 Acceptance−Issue 與最後 Response−U。這些數字是 Edge 差，單位 cycles。若新設計改 HREADY，須另記 Controller 端 Request 意圖以防初始 HTRANS 被延後。3I-1 曾觀察 SEQ 在 C26 提出、C29 接受，故不能把一般 SEQ 的提出時點當成 Acceptance。

[完整首筆表](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/first-beat-edge-table.csv) 含 184 個 Burst 起點及四筆 UART 樣本，空欄為不適用。[逐拍訊號](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/edge-samples.csv) 包含 U−1 至 Response+1 的 FST 取樣。seq 從零開始，W4 注入 Transaction 從一開始。原始 FST 位於 `artifacts/ahb-lockstep-write-pipeline/w3-run-001/cpu/{Single,111}/{traced,read,hello}/performance.fst`。

## 2. 實測時序

![首筆時序](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/timing-diagram.svg)

|相對 Edge|111 Read|111 Write|
|---|---|---|
|U|A/B 接受，保存 Address，進 OFFER|A/B 接受，保存 Address，進 CAPTURE_DATA|
|U+1|Pair handshake，Comparator 保存雙側 Payload 與比對結果|擷取前筆 Raw Data/Strobe，進 OFFER|
|U+2|MATCH_PENDING，match_valid && match_ready，F1 授權，保存 Owner Q|Pair handshake，Comparator 保存結果|
|U+3|ADDRESS，M 接受|MATCH/F1，保存 Owner Q|
|U+4|DATA，M 完成，A/B 回覆，同緣接 SEQ|ADDRESS，M 接受|
|U+5|下一筆 Data|DATA，首筆 WE、A/B 回覆，同緣接 SEQ|

Read 的三拍依序為 Ingress→Pair、Pair→Registered MATCH、F1→ADDRESS。Write 多一拍取得 Raw。Pair 為組合 join，兩側同到時沒有額外 peer wait。MATCH 與 F1 同緣，不能重複加算。M 接受後的 Data Phase 為 AHB 必要間隔，零等待至少一拍，與 Startup 分開。Single 首筆通常 U→U+1，Dirty 兩筆為 U→U+2。111 首筆 Read 4、Write 5。第二筆 SEQ 在 U+1 已可見，但 Stall 時不消耗。A/B 的 HREADY 只在有效 credit 或舊完成時推進。

RTL 定位均相對 src/ebu。ahb_lockstep_ingress.sv:49–55、73–105 控制 credit、next_seq、Capture 與 OFFER。ahb_lockstep_pair.sv:20–24、48–50 在 pair 或 fast_claim 消耗一次 ordinal。ahb_lockstep_compare.sv:66–91、116–142 先驗雙側序號及有效性，再比較全部控制與 Write lanes，鎖存 MATCH_PENDING 或 FAULT。ahb_lockstep_output.sv:70–84、110–149、194–236 以 F1、Owner Q、ADDRESS/DATA 驅動 M，首筆合法 RAM 也使用 fast_release。ahb_lockstep_burst_context.sv:42–75、83–109 分開授權、接受、完成。ahb_lockstep_guard.sv:70–71、82–118、136–141 核對 Response Credit、Preview、Sticky Fault 與完成。src/uncore/ram_ahb.sv:56–77 的 writePending、memwriteD 與 registered HREADY 說明實體寫與寫轉讀衝突。

表格中 Single U/D/尾的 D 同時為第二筆接受。111 U 包含兩側 Grant、Issue、Acceptance、Ingress Capture，Raw 欄為 CAPTURE_DATA，Pair 欄為比較取樣，MATCH/F1 為授權，M 為下游接受，D/第二筆包含兩側 Response。UART 欄 D 僅表示 M 完成。全部 Burst 為 NONSEQ、HSIZE=3、HBURST=5、HMASTLOCK=0，IFU HPROT=2，LSU HPROT=3。

### Dirty Writeback

|Burst|R/W|Address|Grant|Single U/D/尾|111 U|Raw|Pair|MATCH/F1|M|D/第二筆|尾|
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|0|R|0x80000000|IFU|0/1/8|0|–|1|2|3|4|11|
|1|R|0x80002000|LSU|22/23/30|25|–|26|27|28|29|36|
|2|R|0x80003000|LSU|96/97/104|102|–|103|104|105|106|113|
|3|R|0x80004000|LSU|170/171/178|179|–|180|181|182|183|190|
|4|R|0x80005000|LSU|244/245/252|256|–|257|258|259|260|267|
|5|R|0x80000040|IFU|303/304/311|318|–|319|320|321|322|329|
|6|W|0x80002000|LSU|315/316/323|333|334|335|336|337|338|345|
|7|R|0x80006000|LSU|323/325/332|345|–|346|347|348|349|356|
|8|W|0x80003000|LSU|347/348/355|371|372|373|374|375|376|383|
|9|W|0x80004000|LSU|363/364/371|391|392|393|394|395|396|403|
|10|W|0x80005000|LSU|379/380/387|411|412|413|414|415|416|423|
|11|R|0x80002040|LSU|399/400/407|435|–|436|437|438|439|446|
|12|R|0x80003040|LSU|467/468/475|506|–|507|508|509|510|517|
|13|R|0x80004040|LSU|525/526/533|567|–|568|569|570|571|578|
|14|R|0x80005040|LSU|583/584/591|628|–|629|630|631|632|639|
|15|W|0x80002040|LSU|644/645/652|692|693|694|695|696|697|704|
|16|R|0x80006040|LSU|652/654/661|704|–|705|706|707|708|715|
|17|W|0x80003040|LSU|676/677/684|730|731|732|733|734|735|742|
|18|W|0x80004040|LSU|692/693/700|750|751|752|753|754|755|762|
|19|W|0x80005040|LSU|708/709/716|770|771|772|773|774|775|782|
|20|R|0x80001000|LSU|734/735/742|800|–|801|802|803|804|811|

### Read-heavy

|Burst|R/W|Address|Grant|Single U/D/尾|111 U|Raw|Pair|MATCH/F1|M|D/第二筆|尾|
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|0|R|0x80000000|IFU|0/1/8|0|–|1|2|3|4|11|
|1|R|0x80002000|LSU|17/18/25|20|–|21|22|23|24|31|
|2|R|0x80002040|LSU|35/36/43|41|–|42|43|44|45|52|
|3|R|0x80002080|LSU|53/54/61|62|–|63|64|65|66|73|
|4|R|0x800020c0|LSU|71/72/79|83|–|84|85|86|87|94|
|5|R|0x80002100|LSU|89/90/97|104|–|105|106|107|108|115|
|6|R|0x80002140|LSU|107/108/115|125|–|126|127|128|129|136|
|7|R|0x80002180|LSU|125/126/133|146|–|147|148|149|150|157|
|8|R|0x800021c0|LSU|143/144/151|167|–|168|169|170|171|178|
|9|R|0x80002200|LSU|161/162/169|188|–|189|190|191|192|199|
|10|R|0x80002240|LSU|179/180/187|209|–|210|211|212|213|220|
|11|R|0x80002280|LSU|197/198/205|230|–|231|232|233|234|241|
|12|R|0x800022c0|LSU|215/216/223|251|–|252|253|254|255|262|
|13|R|0x80002300|LSU|233/234/241|272|–|273|274|275|276|283|
|14|R|0x80002340|LSU|249/250/257|291|–|292|293|294|295|302|
|15|R|0x80002380|LSU|265/266/273|310|–|311|312|313|314|321|
|16|R|0x800023c0|LSU|281/282/289|329|–|330|331|332|333|340|
|17|R|0x80002400|LSU|297/298/305|348|–|349|350|351|352|359|
|18|R|0x80002440|LSU|313/314/321|367|–|368|369|370|371|378|
|19|R|0x80002480|LSU|329/330/337|386|–|387|388|389|390|397|
|20|R|0x800024c0|LSU|345/346/353|405|–|406|407|408|409|416|
|21|R|0x80002500|LSU|361/362/369|424|–|425|426|427|428|435|
|22|R|0x80002540|LSU|377/378/385|443|–|444|445|446|447|454|
|23|R|0x80002580|LSU|393/394/401|462|–|463|464|465|466|473|
|24|R|0x800025c0|LSU|409/410/417|481|–|482|483|484|485|492|
|25|R|0x80002600|LSU|425/426/433|500|–|501|502|503|504|511|
|26|R|0x80002640|LSU|441/442/449|519|–|520|521|522|523|530|
|27|R|0x80002680|LSU|457/458/465|538|–|539|540|541|542|549|
|28|R|0x800026c0|LSU|473/474/481|557|–|558|559|560|561|568|
|29|R|0x80002700|LSU|489/490/497|576|–|577|578|579|580|587|
|30|R|0x80002740|LSU|505/506/513|595|–|596|597|598|599|606|
|31|R|0x80002780|LSU|521/522/529|614|–|615|616|617|618|625|
|32|R|0x800027c0|LSU|537/538/545|633|–|634|635|636|637|644|
|33|R|0x80000040|IFU|560/561/568|659|–|660|661|662|663|670|
|34|R|0x80001000|LSU|573/574/581|675|–|676|677|678|679|686|

### Hello Wally

|Burst|R/W|Address|Grant|Single U/D/尾|111 U|Raw|Pair|MATCH/F1|M|D/第二筆|尾|
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|0|R|0x80000000|IFU|0/1/8|0|–|1|2|3|4|11|
|1|R|0x80000040|IFU|42/43/50|45|–|46|47|48|49|56|
|2|R|0x80000080|IFU|77/78/85|83|–|84|85|86|87|94|
|3|R|0x800000c0|IFU|103/104/111|112|–|113|114|115|116|123|
|4|R|0x80000100|IFU|132/133/140|144|–|145|146|147|148|155|
|5|R|0x80000780|IFU|155/156/163|170|–|171|172|173|174|181|
|6|R|0x80021040|LSU|169/170/177|187|–|188|189|190|191|198|
|7|R|0x800007c0|IFU|191/192/199|212|–|213|214|215|216|223|
|8|R|0x80000380|IFU|207/208/215|231|–|232|233|234|235|242|
|9|R|0x800003c0|IFU|237/238/245|264|–|265|266|267|268|275|
|10|R|0x80000300|IFU|264/265/272|294|–|295|296|297|298|305|
|11|R|0x800001c0|IFU|289/290/297|328|–|329|330|331|332|339|
|12|R|0x80020fc0|LSU|303/304/311|345|–|346|347|348|349|356|
|13|R|0x80020f80|LSU|315/316/323|360|–|361|362|363|364|371|
|14|R|0x80000700|IFU|329/330/337|377|–|378|379|380|381|388|
|15|R|0x80020f40|LSU|343/344/351|394|–|395|396|397|398|405|
|16|R|0x80000740|IFU|359/360/367|413|–|414|415|416|417|424|
|17|R|0x80000440|IFU|377/378/385|434|–|435|436|437|438|445|
|18|R|0x80020f00|LSU|393/394/401|453|–|454|455|456|457|464|
|19|R|0x80020ec0|LSU|411/412/419|474|–|475|476|477|478|485|
|20|R|0x80000480|IFU|428/429/436|494|–|495|496|497|498|505|
|21|R|0x800008c0|LSU|442/443/450|511|–|512|513|514|515|522|
|22|R|0x80000240|IFU|458/459/466|530|–|531|532|533|534|541|
|23|R|0x80020dc0|LSU|472/473/480|547|–|548|549|550|551|558|
|24|R|0x80000200|IFU|484/485/492|562|–|563|564|565|566|573|
|UART|R|0x10000005|LSU|499/501/501|580|–|581|582|583|585|585|
|UART|W|0x10000000|LSU|508/510/510|594|595|596|597|598|600|600|
|25|R|0x800004c0|IFU|4492/4493/4500|4591|–|4592|4593|4594|4595|4602|
|26|R|0x80000a40|LSU|4507/4508/4515|4609|–|4610|4611|4612|4613|4620|
|27|R|0x800005c0|IFU|4520/4521/4528|4625|–|4626|4627|4628|4629|4636|
|28|R|0x80000600|IFU|4546/4547/4554|4654|–|4655|4656|4657|4658|4665|
|29|R|0x80000640|IFU|4559/4560/4567|4670|–|4671|4672|4673|4674|4681|
|30|R|0x800006c0|IFU|4575/4576/4583|4689|–|4690|4691|4692|4693|4700|
|31|R|0x80000680|IFU|4593/4594/4601|4710|–|4711|4712|4713|4714|4721|
|32|R|0x80000800|IFU|11516/11517/11524|11618|–|11619|11620|11621|11622|11629|
|33|R|0x80001040|LSU|11533/11534/11541|11638|–|11639|11640|11641|11642|11649|
|34|R|0x800002c0|IFU|11561/11562/11569|11669|–|11670|11671|11672|11673|11680|
|35|R|0x80001000|LSU|11577/11578/11585|11688|–|11689|11690|11691|11692|11699|


UART LSR 0x10000005 與首字 H 的 THR 0x10000000 各有 1 拍 APB Wait。Single C499→501、C508→510，111 C580→585→587、C594→600→602，後兩拍為 RESPONSE、RELEASE。SINGLE 回 Saved。Hello 的 36 個 Read Burst 增加 108 cycles，其餘區間淨增 6。LSR polling 1216→691 次，退休 5761→4186，不能固定輪詢次數推定新實測。

## 3. Read-heavy 與 Dirty 的差額

Read-heavy 兩模式各 280 Reads、0 Writes，35 組 INCR8。IFU 兩組 0x80000000、0x80000040，LSU 32 組資料線 0x80002000 至 0x800027c0，另 0x80001000 一組。全部 35 組首筆符合保守 R1 觀測條件。Single 280+304=584，111 385+304=689。34 個 Core Gap 逐一一致，首筆 C0、尾段 3 拍。下游 Wait、Peer Wait、Pair/Comparator Backpressure 均為 0。245 次 SEQ overlap，35×3=105 全由首筆三個 Register 邊界解釋。Stall 382→487，Bus Wait 0→105，兩者重疊，不能相加。

Dirty Single 170+575=745，111 239+575=814。20 個 Core Gap 逐一相等。8×4+13×3−2=69，Single 的 C323、C652 正好承接上一筆 Write，單埠 RAM 各多一拍。111 在 C345、C704 仍有舊 Owner 55、127，Context 8/7，兩側 rsp_ready=1，fast_release=1。下一個 Read 在同緣接受，F1 在下一拍才回 READY。首版 R1 排除此兩組，其他 11 組可候選。空閒時 owner_seq 舊值僅代表歷史，不能據此推論 Pending。Hello C328、4591、11618 仍有上一筆 wait_seen=1，保守排除，剩 33 組。若另證明跨交易清除舊 Wait 安全，可再評估。

## 4. 首筆 Write Preview

ahbcacheinterface.sv:97–115、121–130 以 BeatCount 選字、以 HSIZE/HADDR 產生 BusByteMaskM，兩者是 wdreg/HWSTRBReg 的 D 端。buscachefsm.sv:118–147 在 HREADY 推進 BeatCount，初始 NONSEQ 也依賴 HREADY。原 preview_valid 要求 SEQ 且 BeatCount 非零。ebu.sv:116–132 要求 LSUSelect、非 IFUSelect、非 LSUDisable、LSUHREADY。controllerinput.sv:83–84 與 ebufsmarb.sv:67–94 決定仲裁及 Ready。src/lsu/lsu.sv:374、386，src/wally/wallypipelinedcore.sv:234、268，src/wally/wallylockstepsoc.sv:121–137 傳遞 Preview。

[24 個首筆樣本](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/preview-availability.csv) 包含 Single 8、111 A/B 各 8。全部 U 緣為 LSU Grant、BeatCount=0、SelBusBeat=1、CacheableOrFlushCacheM=1、無 Flush/Atomic/CMOZero，地址一致，Pre 與 Mask 均等於 U+1 Raw 和 Ledger，111 的 Owner Q 亦一致。U−1 有 18 個樣本資料已相同，但全為 IDLE 且沒有 LSU Grant。其餘 6 個樣本資料仍不同。原首筆 Valid 全 0，故僅能在 U 緣研究新資格。FST 支持 Edge 對應，組合穩定時間與 setup margin 尚待後期驗證。

Dirty C333 兩側 Pre=0x5a17000000000000、Mask=ff，C334 Raw 為該字，Pre 已換成下一字。當時 local preview_valid=1，但 LSUHREADY=0，EBU 的 WritePreview 為零。C338 才有首個有效 SEQ Preview，且 RAM 以首筆 Q 寫入。Single C315→316 亦有相同首筆資料，並於 C316 接受 SEQ。故資料對應來自原 Controller 行為，Stall 延長的是後續 SEQ 等候。首筆 C333 無舊 Pending，F1 在 C336 授權後建立 Context，C337 接受，C338 完成。現行 preview_owner 只在 fast_accept 的 Write 設立，首筆 Raw 由 Saved Comparator 保護。

## 5. 候選與安全性

[新舊 Block Diagram、逐拍與 Module 設計](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/candidate-design.md) · [A–M 風險矩陣](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/risk-matrix.csv)。R1 只在 U 緣合併完整 Read 比對、F1 與 Q，保留 M ADDRESS 和 DATA。T2/T3 先保存再合併 Pair 與 F1。T2 Write 直接用 U+1 的 Raw 與已保存控制做完整比較。W2 在 U 先比 Preview，再於 U+1 驗證 Raw 後授權。W1 理論上限在 U+1 送 M，原先由 Saved Path 攔下的四個首筆 Raw Fault 將失去零寫入保護。W4 A/B HWDATA、HWSTRB Beat 0 均於 3566 ps Force，C334 才影響 Raw，C335 緣後鎖存，C336 可觀測。若 M 在 C334 接受，C335 的 RAM WE 已由 writePending 決定。即使 Q 正確仍違反原 Fault 隔離。要保留原標準，首筆須先驗 Raw。續筆原本 Late Raw 仍以 Q 寫合法 Prefix，禁止新 claim。

Fallback 僅限未取得資格且無已知 Mismatch。已有差異須鎖存 reason，禁止新的 M 接受，不能利用 Fallback 遺忘錯誤。舊 Response 依獨立 credit 完成。新路徑不可由 HTRANS 回推初始 HREADY。已授權但遇 Wait 須維持地址及 Q，不能重新走 Saved 重送。Reset 抑制 WE，Error 不得給成功 Response。W4 52 命中含 44 pre、8 late，另 1 Not Exercised，矩陣有獨立 No-Fault 列。首次核對誤計 53 列，修正為 54 列後通過。原注入窗口為鎖存後 16 拍，未證明任意時點、共同錯誤或 Q 損壞。

## 6. 理論效能

[完整三組估計](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/theoretical-performance.csv)。公式為 111 cycles 減逐筆符合資格的 Startup 差，假設其他工作、Gap、Wait、退休與 polling 固定。Overhead 相對 Single，改善為節省 cycles 除以 111。Dirty 已用 814 起算，Single 兩拍衝突只在比較 745 時反映一次。

|方案|R/W Startup|Dirty 節省|Dirty Total|Overhead|改善|
|---|---|---:|---:|---:|---:|
|111|3/4|0|814|9.26%|0|
|R1|1/4|22|792|6.31%|2.70%|
|W2 或 T2 Write|3/2|16|798|7.11%|1.97%|
|T2/T3|2/3|19|795|6.71%|2.33%|
|T2/T2|2/2|27|787|5.64%|3.32%|
|R1＋T2 Write|1/2|38|776|4.16%|4.67%|
|另含兩筆 tail 預比較|1/2，tail 2|40|774|3.89%|4.91%|
|R0 上限|0/4|33|781|4.83%|4.05%|
|全部 1，隔離不符|1/1|50|764|2.55%|6.14%|

R1 Read-heavy 35×2=70，619 cycles，較 Single 多 5.99%，較 111 減少 10.16%。Hello 33×2=66，固定 polling 時為 11636，額外 0.41%，減少 0.56%。Write 候選在這兩組沒有適用 Burst。上述皆為估計，實體 Performance 仍取決於 Clock Period。

## 7. W5-1 驗收提案

優先 R1，保留 Write Saved 與 SEQ。最小範圍為 ahb_lockstep_guard、dual_ingress、ingress、pair、compare、burst_context、output 的首筆路徑與獨立 Testbench。先用 feature flag OFF 重建 111，再測 ON。目標 U→M=1、U→Response=2、INCR8 Core-facing=9，M=8。若組合邏輯難以收斂，保留 T2 Read 備案。

1. Directed Testbench 逐拍覆蓋 Reset 後首筆、IFU/LSU、同緣與 A/B 各先到、同址連續、序號 wrap、不同 Grant、舊尾筆、BUSY/IDLE、SINGLE、MMIO、Partial Strobe、非法形狀及跨界。對每筆核對雙側接受、唯一 F1、唯一 M、兩側完成與合法 Q。對 Wait 0/1/2/4、ERROR、各 Phase Reset 注入，核對無重發、無提前成功、舊 Response 不受新 Fault 影響。
2. A/B 分別注入首筆 Address、Control、Grant、序號、有效性與新路徑內部候選錯誤，區分未命中與已傳播。預授權差異須零 M、零 WE、零成功回覆。保留 W4 52 命中逐案驗收，按事件和 Owner 重定位，不能沿用固定 ps。原四個首筆 Raw 案必須零寫入。8 個 Late Raw 只允許已授權 Prefix。沿用 16 拍隔離觀測並覆核 RAM dump。
3. W1 四模式、W2 135 案、3I-1、W3 共同 ROI、W4 Native/Boundary 回歸。核對 56 個真正 WW overlap、64 個實體 WE、20,480 bytes、每核退休及 PC/opcode。驗證真核 Skew 的先到側與晚到側，區分合成 Skew 和真 CPU 證據。失配時禁止新 issue，無限等待與 Timeout 另案處理。
4. 真 CPU 比較逐筆 Issue、Acceptance、M、Response、尾筆與 ROI，另記 HTRANS 出現前的 Controller 意圖。Read-heavy checksum 528，Dirty 寫入順序與內容，Hello UART 逐 byte 與 polling 分布。完整結果以新實測為準。若資格分布改變，重新計算可節省範圍。

真 Core Timing Skew、Timeout、Rollback、Recovery、Synthesis、STA、Area、Fmax 維持 Pending，完整 F2b NOT_MET。W5-0 只交付分析，無 RTL 變更、Simulation、Commit 或 Push。無新增截圖，展示用 SVG 與原始 FST 路徑見上方。

[Evidence Index](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/evidence-index.json) · [命令](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/commands.log) · [Checkpoint](../artifacts/ahb-lockstep-write-pipeline/w5-0-run-001/checkpoint) · [Meeting Log](meeting-progress-log.md)

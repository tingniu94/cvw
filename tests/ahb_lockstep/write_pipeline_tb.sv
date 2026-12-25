// SPDX-License-Identifier: Apache-2.0 WITH SHL-2.1
// Two cache bus controllers, two EBUs and one physical shared Uncore.
module write_pipeline_tb #(parameter bit WRITE_FAST=1, PIPE=1, READ_FAST=1);
  import cvw::*;
  `include "config.vh"
  `include "parameter-defs.vh"
  localparam integer AW=P.PA_BITS,DW=P.AHBW,SW=DW/8;
  logic HCLK=0,HRESETn=0;
  always #5 HCLK=~HCLK;
  logic [AW-1:0] addr[2];
  logic [DW-1:0] wd[2],rd[2];
  logic [SW-1:0] strb[2];
  logic wr[2],lock[2],ready[2],resp[2],pending[2],req_valid[2];
  logic [2:0] size[2],burst[2];logic [3:0] prot[2];logic [1:0] trans[2];
  logic [AW-1:0] M_HADDR;
  logic [DW-1:0] M_HWDATA,M_HRDATA;
  logic [SW-1:0] M_HWSTRB;
  logic M_HWRITE,M_HMASTLOCK,M_HREADY,M_HRESP;
  logic [2:0] M_HSIZE,M_HBURST;
  logic [3:0] M_HPROT;logic [1:0] M_HTRANS;
  logic fault_valid;logic [10:0] compare_fault_reason;logic [2:0] gate_fault;
  logic [7:0] owner_seq;
  logic pair_valid,pair_ready,match_valid,match_ready,authorized_dispatch,policy_reject;
  logic down_accept,down_complete,address_phase,data_phase,response_pending;
  logic a_complete,b_complete,a_capture,b_capture;
  logic [63:0] pairing_wait_cycles,a_peer_wait_cycles,b_peer_wait_cycles,pair_backpressure_cycles,paired_requests;
  logic [DW+SW:0] preview[2],local_preview[2];
  ahb_lockstep_guard #(.ADDR_WIDTH(AW),.DATA_WIDTH(DW),.STRB_WIDTH(SW),.SEQ_WIDTH(8),.ENABLE_INCR8(1),
    .ENABLE_WRITE_PIPELINE(PIPE),.ENABLE_READ_PIPELINE(READ_FAST),
    .ENABLE_WRITE_FAST_RESPONSE(WRITE_FAST),.RAM_BASE(AW'(P.UNCORE_RAM_BASE)),
    .RAM_MASK(AW'(P.UNCORE_RAM_RANGE))) dut(
    .A_grant(2'b10), .B_grant(2'b10),
    .A_WritePreview(preview[0]), .B_WritePreview(preview[1]),
    .HCLK,.HRESETn,
    .A_HADDR(addr[0]),
    .A_HWDATA(wd[0]),
    .A_HWSTRB(strb[0]),
    .A_HWRITE(wr[0]),
    .A_HMASTLOCK(lock[0]),
    .A_HSIZE(size[0]),
    .A_HBURST(burst[0]),
    .A_HPROT(prot[0]),
    .A_HTRANS(trans[0]),
    .A_HRDATA(rd[0]),
    .A_HREADY(ready[0]),
    .A_HRESP(resp[0]),
    .A_pending_valid(pending[0]),
    .A_req_valid(req_valid[0]),
    .B_HADDR(addr[1]),
    .B_HWDATA(wd[1]),
    .B_HWSTRB(strb[1]),
    .B_HWRITE(wr[1]),
    .B_HMASTLOCK(lock[1]),
    .B_HSIZE(size[1]),
    .B_HBURST(burst[1]),
    .B_HPROT(prot[1]),
    .B_HTRANS(trans[1]),
    .B_HRDATA(rd[1]),
    .B_HREADY(ready[1]),
    .B_HRESP(resp[1]),
    .B_pending_valid(pending[1]),
    .B_req_valid(req_valid[1]),
    .M_HADDR,.M_HWDATA,.M_HWSTRB,.M_HWRITE,.M_HMASTLOCK,.M_HREADY,.M_HRESP,
    .M_HSIZE,.M_HBURST,.M_HPROT,.M_HTRANS,.M_HRDATA,.fault_valid,.compare_fault_reason,.gate_fault,
    .owner_seq,.pair_valid,.pair_ready,.match_valid,.match_ready,.authorized_dispatch,.policy_reject,
    .down_accept,.down_complete,.address_phase,.data_phase,.response_pending,
    .A_complete(a_complete),.B_complete(b_complete),.A_rsp_capture(a_capture),.B_rsp_capture(b_capture),
    .pairing_wait_cycles,.a_peer_wait_cycles,.b_peer_wait_cycles,.pair_backpressure_cycles,.paired_requests
  );
  uncore #(P) actual_uncore(
    .HCLK,.HRESETn,.TIMECLK(1'b0),
    .HADDR(M_HADDR),.HWDATA(M_HWDATA),.HWSTRB(M_HWSTRB),.HWRITE(M_HWRITE),
    .HSIZE(M_HSIZE),.HBURST(M_HBURST),.HPROT(M_HPROT),.HTRANS(M_HTRANS),.HMASTLOCK(M_HMASTLOCK),
    .HRDATAEXT(64'b0),.HREADYEXT(1'b1),.HRESPEXT(1'b0),.HRDATA(M_HRDATA),.HREADY(M_HREADY),.HRESP(M_HRESP),.HSELEXT(),
    .MTimerInt(),.MSwInt(),.MExtInt(),.SExtInt(),.MTIME_CLINT(),
    .GPIOIN(32'b0),.GPIOOUT(),.GPIOEN(),.UARTSin(1'b1),.UARTSout(),
    .SPIIn(1'b0),.SPIOut(),.SPICS(),.SPICLK(),.SDCIn(1'b1),.SDCCmd(),.SDCCS(),.SDCCLK(),.PWMGPIO());
  localparam logic [AW-1:0] BASE=AW'(P.UNCORE_RAM_BASE);
  function automatic logic [63:0] pattern(input logic [2:0] index);
    return 64'ha517_3200_cafe_8100 + 64'(index)*64'h0101_0101_0101_0101;
  endfunction
  logic [1:0] request=0;
  logic ack[2];
  for(genvar g=0;g<2;g++) begin: replica
    logic [2:0] beat,sz,bs;
    logic [AW-1:0] ca;
    logic [DW-1:0] data;
    logic [SW-1:0] mask;
    logic [1:0] tr;
    logic write_op,grant_ready;
    ahbcacheinterface #(.P(P),.BEATSPERLINE(8),.AHBWLOGBWPL(3),.LINELEN(512),
      .LLENPOVERAHBW(P.LLEN/P.AHBW),.READ_ONLY_CACHE(0)) controller(
      .HCLK,.HRESETn,.HREADY(grant_ready),.HTRANS(tr),.HWRITE(write_op),
      .HSIZE(sz),.HBURST(bs),.HRDATA(rd[g]),.HADDR(ca),.HWDATA(data),.HWSTRB(mask),
      .WritePreview(local_preview[g]),.CacheBusAdr(BASE),.CacheReadDataWordM(pattern(beat)),
      .CacheableOrFlushCacheM(1'b1),.Cacheable(1'b1),.CacheBusRW(ack[g] ? 2'b00 : request),
      .CacheBusAck(ack[g]),.FetchBuffer(),.BeatCount(beat),.SelBusBeat(),.PAdr(BASE),
      .WriteDataM('0),.BusRW('0),.BusAtomic(1'b0),.Size(3'd3),.BusCMOZero(1'b0),
      .Stall(1'b1),.Flush(1'b0),.BusStall(),.BusCommitted());
    ebu #(.P(P)) bus_arb(
      .LSUWritePreview(local_preview[g]),.WritePreview(preview[g]),
      .clk(HCLK),.reset(!HRESETn),.IFUHTRANS('0),.IFUHSIZE('0),.IFUHBURST('0),
      .IFUHADDR('0),.IFUHREADY(),.LSUHTRANS(tr),.LSUHWRITE(write_op),.LSUHSIZE(sz),
      .LSUHBURST(bs),.LSUHADDR(ca),.LSUHWDATA(data),.LSUHWSTRB(mask),
      .LSUHREADY(grant_ready),.HCLK(),.HRESETn(),.HREADY(ready[g]),.HRESP(resp[g]),
      .HADDR(addr[g]),.HWDATA(wd[g]),.HWSTRB(strb[g]),.HWRITE(wr[g]),.HSIZE(size[g]),
      .HBURST(burst[g]),.HPROT(prot[g]),.HTRANS(trans[g]),.HMASTLOCK(lock[g]));
  end
  integer fd,cycle=0;
  logic m_pending=0;
  wire ma=M_HREADY && M_HTRANS[1];
  wire mc=M_HREADY && m_pending;
  wire we=actual_uncore.ram.ram.memwriteD;
  always @(posedge HCLK) if(HRESETn) begin
    if(M_HREADY) m_pending<=M_HTRANS[1];
    assert(!fault_valid && !M_HRESP && !resp[0] && !resp[1]) else $fatal;
    assert(ma==down_accept && mc==down_complete) else $fatal;
    assert(ready[0]==ready[1] && ack[0]==ack[1]) else $fatal;
    $fwrite(fd,"%0d,%0t,%d",cycle,$time,request);
    for(int j=0;j<2;j++)
      $fwrite(fd,",%h,%b,%b,%b,%b,%h,%h,%b,%h,%h,%h",addr[j],trans[j],wr[j],
        ready[j],resp[j],wd[j],strb[j],preview[j][72],local_preview[j][71:8],local_preview[j][7:0],rd[j]);
    $fdisplay(fd,",%h,%b,%b,%b,%b,%h,%h,%h,%b,%b,%b,%b,%b,%b,%d,%d,%d,%d,%d,%b,%b,%b,%h,%b,%d,%d,%h,%h,%h",
      M_HADDR,M_HTRANS,M_HWRITE,M_HREADY,M_HRESP,M_HWDATA,M_HWSTRB,M_HRDATA,
      dut.preview_match,dut.fast_release,dut.fast_accept,down_accept,down_complete,authorized_dispatch,
      owner_seq,dut.a_next_seq,dut.b_next_seq,dut.output_backend.context_accepted,dut.output_backend.context_completed,
      a_complete,b_complete,we,actual_uncore.ram.ram.RamAddr,match_valid,paired_requests,dut.pair_seq,
      dut.output_backend.owner_wdata,dut.output_backend.owner_strb,dut.output_backend.expected_addr);
    cycle++;
    assert(cycle<200) else $fatal(1,"timeout");
  end
  task automatic run_line(input logic [1:0] kind);
    request=kind;
    do @(posedge HCLK); while(!ack[0]);
    @(negedge HCLK);request=0;
    repeat(3) @(negedge HCLK);
    assert(!m_pending && !pending[0] && !pending[1]) else $fatal;
  endtask
  initial begin
    $dumpfile("wave.fst");$dumpvars;
    fd=$fopen("trace.csv","w");
    $fdisplay(fd,"cycle,ps,kind,aa,at,aw,ar,ae,awd,as,av,ap,aps,ard,ba,bt,bw,br,be,bwd,bs,bv,bp,bps,brd,ma,mt,mw,mr,me,mwd,ms,mrd,match,release,fast,accept,complete,auth,owner,an,bn,accepted,completed,ac,bc,we,ram_addr,registered_match,pairs,pair_seq,saved_data,saved_mask,expected_addr");
    repeat(4) @(negedge HCLK);
    HRESETn=1;
    repeat(3) @(negedge HCLK);
    run_line(1);
    for(int i=0;i<8;i++)
      assert(actual_uncore.ram.ram.memory.ram.RAM[i]===pattern(3'(i))) else $fatal(1,"physical RAM[%d]",i);
    run_line(2);
    assert(paired_requests==16) else $fatal;
    $fclose(fd);
    $display("W1_RAM_ARRAY_PASS pairs=%0d",paired_requests);
    $finish;
  end
endmodule

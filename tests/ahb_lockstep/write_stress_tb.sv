// SPDX-License-Identifier: Apache-2.0 WITH SHL-2.1
// Two AHB managers, real Guard and RAM with selectable wait and error responses.
module write_stress_tb #(parameter integer NATIVE_LAT=0, parameter bit R1=0, T2=0, ZERO=0);
  localparam bit PIPE=1,READ_FAST=1,WRITE_FAST=1;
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
    .ENABLE_WRITE_START(T2 && NATIVE_LAT==0),
    .ENABLE_READ_ZERO(ZERO && NATIVE_LAT==0),.ENABLE_READ_START(R1 && NATIVE_LAT==0),.ENABLE_WRITE_PIPELINE(PIPE),.ENABLE_READ_PIPELINE(READ_FAST),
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
  localparam logic [AW-1:0] BASE=AW'(P.UNCORE_RAM_BASE);
  function automatic cvw_t with_latency(input cvw_t cfg);
    cvw_t temp;
    temp=cfg;
    temp.RAM_LATENCY=NATIVE_LAT;
    return temp;
  endfunction
  localparam cvw_t RP=with_latency(P);
  integer kind=0,side=0,beat=3,bitno=0,wait_n=0,wait_beat=-1,err=-1;
  integer skew=0,busy=0,reset_at=0,plan=0,invalid=-1,cycle=0,epoch=0,fd;
  integer issued=0,remaining=0,slave_seq=-1;
  logic slave_valid=0,second=0,ram_ready;
  wire is_error=slave_valid && slave_seq==err && remaining==0;
  assign M_HRESP=is_error;
  assign M_HREADY=ram_ready && remaining==0 && (!is_error || second);
  // Route the chosen error address to a two-cycle error slave instead of RAM.
  ram_ahb #(.P(RP),.RANGE(4095)) ram(
    .HCLK,.HRESETn,.HSELRam(issued!=err),.HADDR(M_HADDR),.HWRITE(M_HWRITE),
    .HREADY(M_HREADY),.HTRANS(M_HTRANS),.HWDATA(M_HWDATA),.HWSTRB(M_HWSTRB),
    .HREADRam(M_HRDATA),.HRESPRam(),.HREADYRam(ram_ready));
  always @(posedge HCLK or negedge HRESETn) begin
    if(!HRESETn) begin
      issued<=0;remaining<=0;slave_valid<=0;slave_seq<=-1;second<=0;
    end else if(M_HREADY) begin
      slave_valid<=M_HTRANS[1];second<=0;
      if(M_HTRANS[1]) begin
        slave_seq<=issued;issued<=issued+1;
        remaining<=(issued==wait_beat || wait_beat==-2) ? wait_n : 0;
      end
    end else if(remaining>0) remaining<=remaining-1;
    else if(is_error) second<=1;
  end
  function automatic logic [63:0] word_data(input integer n);
    return 64'ha517_3200_cafe_8100+64'(n)*64'h0101_0101_0101_0101+64'(epoch);
  endfunction
  integer idx[2],held[2],gaps[2],tick,total;
  bit inj,aborted;
  task automatic drive(input integer j);
    integer n;
    bit active;
    n=idx[j];
    active=n<total && (j!=side || tick>=skew) && !aborted;
    addr[j]=BASE+AW'(n)*8+((plan==6 && n>=8) ? 56'd64 : 56'd0);
    size[j]=3;prot[j]=3;burst[j]=5;lock[j]=0;
    wr[j]=plan==6 || plan==0 || plan==1 || (plan==2 && n<8) || (plan==3 && n>=8) || plan==5;
    trans[j]=active ? (n%8==0 ? 2'b10 : 2'b11) : 0;
    if(plan==5) begin
      burst[j]=0;size[j]=3'(n%4);prot[j]=4'b0011;
      trans[j]=active ? 2'b10 : 0;
    end
    if(n==beat && j==side && gaps[j]<busy && active) trans[j]=1;
    // Cancel only on the second ERROR cycle, after sampling ERROR_1.
    if(resp[j] && ready[j]) trans[j]=0;
    wd[j]=held[j]<0 ? 0 : word_data(held[j]);
    strb[j]=plan==5 ? 8'((1<<(1<<(held[j]%4)))-1) : 8'hff;
    preview[j]={wr[j] && trans[j]==3 && invalid!=n && invalid!=-2,word_data(n),8'hff};
    if(n==invalid && invalid>=0) preview[j][72]=0;
    if(invalid==-3) preview[j][7:0]=8'h0f;
    if(j==side && kind>0 && n==beat && trans[j][1] && !aborted) begin
      case(kind)
        1: addr[j]^=56'd1<<bitno;
        2: wr[j]=!wr[j];
        3: size[j]^=3'd1<<bitno;
        4: burst[j]^=3'd1<<bitno;
        5: prot[j]^=4'd1<<bitno;
        6: trans[j]^=2'b01;
        7: lock[j]=!lock[j];
        8: preview[j][8+bitno]=!preview[j][8+bitno];
        9: preview[j][bitno]=!preview[j][bitno];
        10: begin
          if(j==0) force dut.ingress_pair.ingress_a.next_seq=8'(beat)^(8'd1<<bitno);
          else force dut.ingress_pair.ingress_b.next_seq=8'(beat)^(8'd1<<bitno);
        end
        default: ;
      endcase
      if(kind<=10) inj=1;
    end
    if(j==side && held[j]==beat && (kind==11 || kind==12)) begin
      if(kind==11) wd[j]^=64'd1<<bitno;
      else strb[j]^=8'd1<<bitno;
      inj=1;
    end
  endtask
  task automatic sample;
    $fwrite(fd,"%0d,%0t,%0d,%b,%b",cycle,$time,epoch,HRESETn,inj);
    for(int j=0;j<2;j++)
      $fwrite(fd,",%h,%b,%b,%d,%d,%h,%b,%b,%h,%h,%b,%h,%h,%h",addr[j],trans[j],wr[j],
        size[j],burst[j],prot[j],ready[j],resp[j],wd[j],strb[j],preview[j][72],preview[j][71:8],preview[j][7:0],rd[j]);
    $fdisplay(fd,",%h,%b,%b,%d,%d,%h,%b,%b,%h,%h,%h,%b,%b,%b,%b,%b,%b,%d,%d,%d,%d,%b,%b,%b,%h,%h,%h,%b,%h,%h,%b,%b,%b,%b,%d,%d,%b,%b,%b",
      M_HADDR,M_HTRANS,M_HWRITE,M_HSIZE,M_HBURST,M_HPROT,M_HREADY,M_HRESP,M_HWDATA,M_HWSTRB,M_HRDATA,
      match_valid,dut.preview_match,dut.fast_release,dut.fast_accept,authorized_dispatch,down_accept,
      owner_seq,dut.a_next_seq,dut.b_next_seq,dut.pair_seq,a_complete,b_complete,ram.memory.we,
      ram.RamAddr,ram.memory.din,ram.memory.bwe,fault_valid,compare_fault_reason,gate_fault,
      data_phase,response_pending,dut.fast_response_ready,down_complete,dut.output_backend.context_accepted,
      dut.output_backend.context_completed,pending[0],pending[1],ram_ready);
    cycle++;
  endtask
  task automatic run_epoch;
    bit trigger;
    total=plan==0 ? 8 : plan==5 ? 4 : 16;
    aborted=0;inj=0;
    for(int j=0;j<2;j++) begin idx[j]=0;held[j]=-1;gaps[j]=0;end
    for(tick=0;tick<2;tick++) begin
      for(int j=0;j<2;j++) begin trans[j]=0;preview[j]=0;end
      @(posedge HCLK);sample();@(negedge HCLK);
    end
    // Check retention after both reset edges, before issuing the next epoch.
    if(epoch==1)
      for(int k=0;k<24;k++) $display("RETAIN %0d %h",k,ram.memory.ram.RAM[k]);
    HRESETn=1;
    // Optional idle edge lets the registered RAM ready rise after reset.
    if((R1 || T2) && $test$plusargs("R1_IDLE")) begin
      @(posedge HCLK);sample();@(negedge HCLK);
    end
    for(tick=0;tick<150;tick++) begin
      inj=0;drive(0);drive(1);
      @(posedge HCLK);sample();
      trigger=(reset_at==1 && match_valid==0 && pair_valid) ||
        (reset_at==2 && M_HTRANS[1] && M_HREADY && issued==0) ||
        (reset_at==3 && M_HTRANS[1] && M_HREADY && issued==4) ||
        (reset_at==4 && M_HRESP && M_HREADY && slave_valid) || (reset_at==5 && fault_valid);
      for(int j=0;j<2;j++) if(ready[j]) begin
        if(resp[j]) aborted=1;
        held[j]=trans[j][1] ? idx[j] : -1;
        if(trans[j][1]) idx[j]++;
        if(trans[j]==1) gaps[j]++;
      end
      @(negedge HCLK);
      if(trigger) begin
        if(reset_at==4) assert(response_pending) else $fatal(1,"not in RESPONSE");
        $display("RESET phase=%0d time=%0t pending=%b response=%b fault=%b",reset_at,$time,data_phase,response_pending,fault_valid);
        HRESETn=0;
        return;
      end
    end
  endtask
  initial begin
    void'($value$plusargs("KIND=%d",kind));
    void'($value$plusargs("SIDE=%d",side));
    void'($value$plusargs("BEAT=%d",beat));
    void'($value$plusargs("BIT=%d",bitno));
    void'($value$plusargs("WAIT=%d",wait_n));
    void'($value$plusargs("WAIT_BEAT=%d",wait_beat));
    void'($value$plusargs("ERR=%d",err));
    void'($value$plusargs("SKEW=%d",skew));
    void'($value$plusargs("BUSY=%d",busy));
    void'($value$plusargs("RESET=%d",reset_at));
    void'($value$plusargs("PLAN=%d",plan));
    void'($value$plusargs("INVALID=%d",invalid));
    $dumpfile("wave.fst");$dumpvars;
    fd=$fopen("trace.csv","w");
    $fdisplay(fd,"cycle,ps,epoch,rst,inj,aa,at,aw,az,ab,ap,ar,ae,awd,as,av,apre,amask,ard,ba,bt,bw,bz,bb,bp,br,be,bwd,bs,bv,bpre,bmask,brd,ma,mt,mw,mz,mb,mp,mr,me,mwd,ms,mrd,match,preview,release,fast,auth,accept,owner,an,bn,pair,ac,bc,we,ramaddr,ramdata,rammask,fault,reason,gate,dp,rsp,credit,complete,accepted,completed,pa,pb,ramready");
    for(int k=0;k<24;k++) ram.memory.ram.RAM[k]=0;
    @(negedge HCLK);run_epoch();
    if(reset_at!=0) begin
      assert(!HRESETn) else $fatal(1,"reset trigger missed");
      kind=0;err=-1;epoch=1;reset_at=0;run_epoch();
    end
    for(int k=0;k<24;k++) $display("RAM %0d %h",k,ram.memory.ram.RAM[k]);
    $fclose(fd);$finish;
  end
endmodule

// SPDX-License-Identifier: Apache-2.0 WITH SHL-2.1
// Full Guard AHB driver and edge trace for independent owner replay.
module read_pipeline_tb;
  parameter integer AW=56,DW=64,SW=DW/8;
  parameter bit ZERO=0, T2=0, R1=0, R1_TESTS=0;
  parameter bit PIPE=1, WRITE_FAST=0;
  parameter bit BOUNDARY_TESTS=0, WRITE_TESTS=0;
  localparam logic [31:0] WAIT_SEED=32'h73b1_a840;
  localparam logic [AW-1:0] BASE=AW'(32'h8000_0000);
  logic HCLK=0,HRESETn=0;
  always #5 HCLK=~HCLK;
  typedef struct packed {
    logic [AW-1:0] addr;
    logic wr;
    logic [2:0] size,burst;
    logic [3:0] prot;
    logic [1:0] trans;
    logic lock;
    logic [DW-1:0] data;
    logic [SW-1:0] strb;
  } request_t;
  request_t plan[2][32];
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
  logic [1:0] grant_override[2];
  logic [1:0] grant[2];
  for(genvar i=0;i<2;i++)
    assign grant[i]=grant_override[i]!=0 ? grant_override[i] : prot[i][0] ? 2'b10 : 2'b01;
  bit write_tests_active;
  logic [DW+SW:0] preview[2];
  for(genvar j=0;j<2;j++) begin
    assign preview[j]={T2 && write_tests_active && wr[j] && trans[j]==3,plan[j][upstream_index[j]].data,
                       plan[j][upstream_index[j]].strb};
  end
  ahb_lockstep_guard #(.ENABLE_WRITE_START(T2),.ENABLE_WRITE_PIPELINE(T2),.ENABLE_READ_ZERO(ZERO),.ENABLE_READ_START(R1),.ADDR_WIDTH(AW),.DATA_WIDTH(DW),.STRB_WIDTH(SW),.SEQ_WIDTH(8),.ENABLE_INCR8(1),
    .ENABLE_READ_PIPELINE(PIPE),.ENABLE_WRITE_FAST_RESPONSE(WRITE_FAST),.RAM_BASE(BASE),.RAM_MASK(AW'(32'h07ff_ffff))) dut(
    .A_grant(grant[0]), .B_grant(grant[1]),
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
  logic slave_pending,slave_write,slave_error,error_second;
  logic [AW-1:0] slave_addr;
  int accepted_by_slave,wait_left;
  int waits[32],error_beat=-1;
  bit stop_slave;
  logic [DW-1:0] memory[256];
  int trace_fd, start_fd, write_fd;
  int cycle;
  string scenario;
  int upstream_index[2],delivered[2];
  bit upstream_pending[2];
  bit sampled_ready[2],sampled_error[2],sampled_fault;

  assign M_HREADY=HRESETn && !stop_slave && wait_left==0 && (!slave_error||error_second);
  assign M_HRESP=HRESETn && slave_pending && slave_error && wait_left==0;
  assign M_HRDATA=slave_pending ? memory[slave_addr[10:3]] : '0;

  always @(posedge HCLK or negedge HRESETn) begin
    if(!HRESETn) begin
      slave_pending<=0;slave_write<=0;slave_error<=0;error_second<=0;
      slave_addr<='0;accepted_by_slave<=0;wait_left<=0;
    end else if(M_HREADY) begin
      if(slave_pending && slave_write && !M_HRESP)
        for(int lane=0;lane<SW;lane++) if(M_HWSTRB[lane])
          memory[slave_addr[10:3]][lane*8+:8]<=M_HWDATA[lane*8+:8];
      slave_pending<=M_HTRANS[1];
      slave_error<=M_HTRANS[1] && accepted_by_slave==error_beat;
      error_second<=0;
      if(M_HTRANS[1]) begin
        slave_addr<=M_HADDR;slave_write<=M_HWRITE;
        wait_left<=waits[accepted_by_slave];
        accepted_by_slave<=accepted_by_slave+1;
      end
    end else if(wait_left>0) wait_left<=wait_left-1;
    else if(M_HRESP) error_second<=1;
  end

  // Record the values sampled by both managers and the Slave before NBA.
  always @(posedge HCLK) begin
    $fdisplay(trace_fd,"%0d,%0t,%s,%b,%b,%b,%b,%b,%b,%h,%h,%h,%h,%h,%h,%h,%h,%b,%b,%b,%b,%b,%b,%b,%b,%0d,%0d,%0d,%0d,%b,%h,%h,%b,%b,%b,%b,%b,%b,%b,%b,%b,%h,%h,%h,%h,%b,%b,%h,%h,%h,%h,%h,%h,%h,%h,%h,%h,%b,%b,%b,%b,%b,%b,%b,%b,%b",
      cycle,$time,scenario,HRESETn,ready[0],ready[1],M_HREADY,resp[0],resp[1],
      rd[0],rd[1],M_HRDATA,addr[0],addr[1],M_HADDR,wd[0],wd[1],
      trans[0],trans[1],M_HTRANS,wr[0],wr[1],M_HWRITE,M_HRESP,
      dut.preview_match,owner_seq,dut.pair_seq,dut.output_backend.context_accepted,
      dut.output_backend.context_completed,dut.fast_accept,M_HWDATA,M_HWSTRB,
      authorized_dispatch,down_accept,down_complete,a_complete,b_complete,fault_valid,
      dut.fast_release,address_phase,data_phase,strb[0],strb[1],compare_fault_reason,
      gate_fault,response_pending,slave_pending,burst[0],burst[1],M_HBURST,
      size[0],size[1],M_HSIZE,prot[0],prot[1],M_HPROT,lock[0],lock[1],M_HMASTLOCK,
      slave_write && slave_pending && M_HREADY && !M_HRESP,
      req_valid[0],req_valid[1],pair_valid&&pair_ready,match_valid,a_capture,b_capture);
    if(T2)
      $fdisplay(write_fd,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",cycle,
        dut.write_start_q,dut.write_start_claim,dut.write_start_reason,
        dut.A_capturing_data,dut.B_capturing_data,dut.grant_a_q,dut.grant_b_q,
        dut.output_backend.start_ready);
    if(R1_TESTS)
      $fdisplay(start_fd,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",
        cycle,dut.start_claim,dut.start_check,dut.start_reason,grant[0],grant[1],
        dut.a_next_seq,dut.b_next_seq,dut.a_req_seq,dut.b_req_seq,
        dut.A_rsp_ready,dut.B_rsp_ready,dut.output_backend.wait_seen,dut.direct_authorized);
    cycle++;
  end

  wire [AW+DW+SW+14-1:0] master_bundle=
    {M_HADDR,M_HWRITE,M_HSIZE,M_HBURST,M_HPROT,M_HTRANS,M_HMASTLOCK,M_HWDATA,M_HWSTRB};
  assert property (@(posedge HCLK) disable iff(!HRESETn)
    !M_HREADY && !M_HRESP |=> $stable(master_bundle));
  assert property (@(posedge HCLK) disable iff(!HRESETn)
    M_HRESP && !M_HREADY |=> M_HRESP && M_HREADY && !M_HTRANS[1]);
  assert property (@(posedge HCLK) disable iff(!HRESETn)
    dut.output_backend.context_accepted<=8 && dut.output_backend.context_completed<=dut.output_backend.context_accepted);

  task automatic add_burst(input int start,input logic [AW-1:0] address,input bit write);
    for(int side=0;side<2;side++)
      for(int beat=0;beat<8;beat++) begin
        plan[side][start+beat]='{address+AW'(8*beat),write,3'd3,3'b101,4'h3,
          beat==0 ? 2'b10 : 2'b11,1'b0,DW'(32'hbeef_1234+beat),SW'(1<<beat)};
      end
  endtask

  task automatic add_single(input int index,input logic [AW-1:0] address,input bit write);
    for(int side=0;side<2;side++)
      plan[side][index]='{address,write,3'd3,3'b000,4'h3,2'b10,1'b0,DW'(32'h0012_3456),SW'('hf0)};
  endtask

  task automatic begin_case(input string name);
    @(negedge HCLK);
    HRESETn=0;scenario=name;stop_slave=0;error_beat=-1;
    for(int i=0;i<32;i++) waits[i]=0;
    for(int side=0;side<2;side++) begin
      grant_override[side]=0;
      upstream_index[side]=0;delivered[side]=0;upstream_pending[side]=0;
      addr[side]='0;wd[side]='0;strb[side]='0;wr[side]=0;lock[side]=0;
      size[side]=0;burst[side]=0;prot[side]=0;trans[side]=0;
    end
    repeat(2) @(negedge HCLK);
    HRESETn=1;
  endtask

  // A manager advances its address stream only on its own sampled HREADY.
  // Reset phases: 1 ADDRESS, 2 DATA, 3 buffered RESPONSE, 4 bypass overlap.
  task automatic run_case(input int count,input int a_delay,input int b_delay,
      input int busy_before,input bit expect_fault,input int reset_phase=0,
      input int address_wait=0,input int skew_beat=-1,input int skew_side=0);
    request_t candidate;
    bit busy_used[2];
    bit resetting,address_stalled;
    int stall_left;
    address_stalled=0;
    stall_left=0;
    busy_used='{default:0};
    for(int step=0;step<400;step++) begin
      resetting=0;
      for(int side=0;side<2;side++) begin
        if(upstream_pending[side]) begin
          wd[side]=plan[side][upstream_index[side]-1].data;
          strb[side]=plan[side][upstream_index[side]-1].strb;
        end
        candidate='0;
        if(upstream_index[side]<count && step>=(side==0 ? a_delay : b_delay)) begin
          candidate=plan[side][upstream_index[side]];
          if((upstream_index[side]==busy_before ||
              (upstream_index[side]==skew_beat && side==skew_side)) && !busy_used[side]) candidate.trans=2'b01;
        end
        // Cancel the next address on the second ERROR cycle.
        if(resp[side] && ready[side]) candidate.trans=2'b00;
        {addr[side],wr[side],size[side],burst[side],prot[side],trans[side],lock[side]}=
          {candidate.addr,candidate.wr,candidate.size,candidate.burst,candidate.prot,candidate.trans,candidate.lock};
      end
      #1;
      if(address_wait>0 && !address_stalled && (ZERO && (scenario.substr(0,11)=="zero_blocked" || scenario=="address_wait") ? step==0 : address_phase && !data_phase)) begin
        address_stalled=1;
        stall_left=address_wait;
      end
      stop_slave=stall_left>0 || (R1_TESTS && scenario=="blocked_start" && step==0);
      if(stall_left>0) stall_left--;
      #1;
      case(reset_phase)
        1: resetting=ZERO && R1 && scenario=="reset_address" ? step==0 : address_phase;
        2: resetting=data_phase;
        3: resetting=response_pending;
        4: resetting=dut.fast_accept;
        5: resetting=step==0;
        6: resetting=dut.A_capturing_data && dut.B_capturing_data;
        7: resetting=dut.write_start_claim;
        default: ;
      endcase
      if(resetting) begin
        // Observe the in-flight event at a falling edge before cancellation.
        $display("RESET_CASE %s phase=%0d time=%0t",scenario,reset_phase,$time);
        // Reset after the next observed handshake for the overlap case.
        if(reset_phase==4 || reset_phase==7 || (ZERO && R1 && reset_phase==1 && scenario=="reset_address")) begin @(posedge HCLK); #1; end
        HRESETn=0;
        repeat(2) @(negedge HCLK);
        assert(!pending[0] && !pending[1] && !address_phase && !data_phase && !response_pending)
          else $fatal(1,"reset retained an owner");
        return;
      end
      @(posedge HCLK);
      for(int side=0;side<2;side++) begin
        sampled_ready[side]=ready[side];
        sampled_error[side]=resp[side];
      end
      sampled_fault=fault_valid;
      @(negedge HCLK);
      for(int side=0;side<2;side++) if(sampled_ready[side]) begin
        if(upstream_pending[side]) delivered[side]++;
        upstream_pending[side]=trans[side][1];
        if(trans[side][1]) upstream_index[side]++;
        if(trans[side]==2'b01) busy_used[side]=1;
      end
      if(expect_fault && sampled_fault && !response_pending && !data_phase &&
         (error_beat<0 || (sampled_ready[0]&&sampled_ready[1]&&sampled_error[0]&&sampled_error[1]))) begin
        $display("FAULT_CASE %s accepted=%0d delivered_A=%0d delivered_B=%0d",scenario,accepted_by_slave,delivered[0],delivered[1]);
        return;
      end
      if(!expect_fault && reset_phase==0 && delivered[0]==count && delivered[1]==count) begin
        assert(!sampled_fault && accepted_by_slave==count) else $fatal(1,"unexpected fault/count");
        return;
      end
    end
    $fatal(1,"timeout in %s",scenario);
  endtask

  task automatic run_boundary_tests;
    logic [31:0] rng;
    begin_case("single_read_burst");add_single(0,BASE+128,0);add_burst(1,BASE,0);
    run_case(9,0,0,-1,0);
    begin_case("burst_single_write");add_burst(0,BASE,0);add_single(8,BASE+192,1);
    run_case(9,0,0,-1,0);
    begin_case("burst_mmio_read");add_burst(0,BASE,0);add_single(8,AW'(32'h1000_0005),0);
    for(int side=0;side<2;side++) plan[side][8].size=0;
    waits[8]=2;run_case(9,0,0,-1,0);
    begin_case("boundary_1k_legal");add_burst(0,BASE+960,0);add_burst(8,BASE+1024,0);
    waits[7]=4;run_case(16,0,0,-1,0);
    begin_case("boundary_1k_reject");add_burst(0,BASE+968,0);
    $display("INJECTION %s cross_1KiB addr=%h size=%0d",scenario,plan[0][0].addr,plan[0][0].size);
    run_case(8,0,0,-1,1);
    begin_case("boundary_next_mismatch");add_burst(0,BASE,0);add_burst(8,BASE+128,0);
    plan[1][8].prot^=1;
    $display("INJECTION %s beat=8 B HPROT=%h",scenario,plan[1][8].prot);
    run_case(16,0,0,-1,1);
    begin_case("consecutive_wait_busy");add_burst(0,BASE,0);
    for(int beat=0;beat<8;beat++) waits[beat]=beat%4+1;
    run_case(8,0,2,4,0);
    begin_case("seeded_wait_skew");add_burst(0,BASE,0);add_burst(8,BASE+128,0);
    rng=WAIT_SEED;
    $display("WAIT_SEED %s %h",scenario,rng);
    for(int beat=0;beat<16;beat++) begin
      rng=rng*32'd1664525+32'd1013904223;
      waits[beat]=int'(rng[31:28])%6;
    end
    run_case(16,3,0,-1,0,0,0,6,1);
    begin_case("wait_next_mismatch");add_burst(0,BASE,0);
    waits[3]=4;plan[1][4].addr+=8;
    $display("INJECTION %s beat=4 B HADDR=%h old_beat_wait=%0d",scenario,plan[1][4].addr,waits[3]);
    run_case(8,0,0,-1,1);
    begin_case("error_first_wait");add_burst(0,BASE,0);waits[0]=2;error_beat=0;
    $display("INJECTION %s slave HRESP beat=%0d",scenario,error_beat);
    run_case(8,0,0,-1,1);
    begin_case("error_last_wait");add_burst(0,BASE,0);add_burst(8,BASE+128,0);
    waits[7]=3;error_beat=7;
    $display("INJECTION %s slave HRESP beat=%0d",scenario,error_beat);
    run_case(16,0,0,-1,1);
  endtask

  task automatic run_write_tests;
    begin_case("write_single");add_single(0,BASE,1);
    for(int side=0;side<2;side++) plan[side][0].strb='1;
    run_case(1,0,0,-1,0);
    begin_case("write_zero");add_burst(0,BASE,1);run_case(8,0,0,-1,0);
    begin_case("write_waits");add_burst(0,BASE,1);
    for(int beat=0;beat<8;beat++) waits[beat]=beat%4;
    run_case(8,0,0,-1,0,0,2);
    begin_case("write_first_wait");add_burst(0,BASE,1);
    waits[0]=3;waits[4]=2;waits[7]=4;run_case(8,0,0,-1,0);
    begin_case("write_back_to_back");add_burst(0,BASE,1);add_burst(8,BASE+128,1);
    run_case(16,0,0,-1,0);
    begin_case("write_single_read");add_single(0,BASE,1);add_single(1,BASE,0);
    run_case(2,0,0,-1,0);
    begin_case("read_single_write");add_single(0,BASE,0);add_single(1,BASE,1);
    run_case(2,0,0,-1,0);
    begin_case("write_read_bursts");add_burst(0,BASE,1);add_burst(8,BASE,0);
    run_case(16,0,0,-1,0);
    begin_case("write_mmio");add_single(0,AW'(32'h1000_0000),1);
    for(int side=0;side<2;side++) begin
      plan[side][0].size=0;plan[side][0].strb=1;plan[side][0].data=DW'(8'h57);
    end
    waits[0]=2;run_case(1,0,0,-1,0);
    begin_case("write_a_early");add_burst(0,BASE,1);run_case(8,0,3,-1,0);
    begin_case("write_b_early");add_burst(0,BASE,1);run_case(8,3,0,-1,0);
    begin_case("write_address_mismatch");add_burst(0,BASE,1);
    plan[1][4].addr+=8;run_case(8,0,0,-1,1);
    begin_case("write_control_mismatch");add_burst(0,BASE,1);
    plan[1][4].prot^=1;run_case(8,0,0,-1,1);
    begin_case("write_error");add_burst(0,BASE,1);
    error_beat=3;waits[3]=2;run_case(8,0,0,-1,1);
    begin_case("write_reset_data");add_burst(0,BASE,1);run_case(8,0,0,-1,0,2);
    begin_case("write_reset_response");add_burst(0,BASE,1);
    force dut.output_backend.fast_response_ready=1'b0;
    run_case(8,0,0,-1,0,3);
    release dut.output_backend.fast_response_ready;
    begin_case("write_credit_fallback");add_single(0,BASE,1);
    force dut.output_backend.fast_response_ready=1'b0;
    run_case(1,0,0,-1,0);
    release dut.output_backend.fast_response_ready;
    begin_case("write_reset_address");add_burst(0,BASE,1);run_case(8,0,0,-1,0,1);
    begin_case("write_ram_mmio");add_single(0,BASE,1);add_single(1,AW'(32'h1000_0000),1);
    run_case(2,0,0,-1,0);
    begin_case("write_mmio_ram");add_single(0,AW'(32'h1000_0000),1);add_single(1,BASE,1);
    run_case(2,0,0,-1,0);
    begin_case("write_metadata");add_single(0,BASE+12,1);
    for(int side=0;side<2;side++) begin
      plan[side][0].size=2;plan[side][0].prot=7;
    end
    run_case(1,0,0,-1,0);
  endtask

  task automatic run_start_tests;
    if(ZERO) begin
      for(int n=1;n<=4;n*=2) begin
        begin_case($sformatf("zero_blocked_%0d",n));add_burst(0,BASE,0);
        run_case(8,0,0,-1,0,0,n);
      end
      begin_case("zero_bad_grant");add_burst(0,BASE,0);
      grant_override[0]=1;grant_override[1]=1;
      run_case(8,0,0,-1,0);
    end
    begin_case("ifu");add_burst(0,BASE,0);
    for(int i=0;i<8;i++) for(int j=0;j<2;j++) plan[j][i].prot=2;
    run_case(8,0,0,-1,0);
    for(int n=1;n<=4;n*=2) begin
      for(int j=0;j<2;j++) begin
        begin_case($sformatf("skew_%0d_%0d",j,n));add_burst(0,BASE,0);
        run_case(8,j==0?n:0,j==1?n:0,-1,0);
      end
      for(int i=0;i<=7;i+=i==0?3:4) begin
        begin_case($sformatf("wait_%0d_%0d",i,n));add_burst(0,BASE,0);waits[i]=n;
        run_case(8,0,0,-1,0);
      end
    end
    begin_case("partial");add_burst(0,BASE,0);
    for(int i=0;i<8;i++) for(int j=0;j<2;j++) begin
      plan[j][i].size=2;plan[j][i].addr=BASE+AW'(4*i);
    end
    run_case(8,0,0,-1,0);
    begin_case("unaligned_line");add_burst(0,BASE+8,0);run_case(8,0,0,-1,0);
    begin_case("ram_last");add_burst(0,BASE+AW'(32'h07ff_ffc0),0);run_case(8,0,0,-1,0);
    begin_case("ram_end_cross");add_burst(0,BASE+AW'(32'h07ff_fff8),0);run_case(8,0,0,-1,1);
    begin_case("uart");add_single(0,AW'(32'h1000_0005),0);
    for(int j=0;j<2;j++) plan[j][0].size=0;
    run_case(1,0,0,-1,0);
    begin_case("write_read");add_burst(0,BASE,1);add_burst(8,BASE+128,0);
    run_case(16,0,0,-1,0);
    begin_case("tail_fault");add_burst(0,BASE,1);add_burst(8,BASE+128,0);
    plan[1][8].addr+=64;run_case(16,0,0,-1,1);
    begin_case("skew_fault");add_burst(0,BASE,0);plan[0][0].addr+=64;
    run_case(8,0,2,-1,1);
    begin_case("blocked_start");add_burst(0,BASE,0);run_case(8,0,0,-1,0);
    begin_case("wait_seen");add_single(0,BASE+128,0);add_burst(1,BASE,0);
    waits[0]=2;run_case(9,0,0,-1,0);
    begin_case("busy_first");add_burst(0,BASE,0);run_case(8,0,0,0,0);
    begin_case("idle_first");add_burst(0,BASE,0);run_case(8,2,2,-1,0);
    begin_case("read_tail_fault");add_burst(0,BASE,0);add_burst(8,BASE+128,0);
    plan[0][8].size=2;run_case(16,0,0,-1,1);
    begin_case("reset_error");add_burst(0,BASE,0);error_beat=0;
    run_case(8,0,0,-1,0,3);
    begin_case("reset_before");add_burst(0,BASE,0);run_case(8,0,0,-1,0,5);
    begin_case("restart");add_burst(0,BASE,0);run_case(8,0,0,-1,0);
    for(int j=0;j<2;j++) for(int k=0;k<10;k++) begin
      // Grant and live next_seq are R1-only fault points.
      if(!R1 && (k==7 || k==8)) continue;
      begin_case($sformatf("fault_%0d_%0d",j,k));add_burst(0,BASE,0);
      case(k)
        0: plan[j][0].addr+=64;
        1: plan[j][0].wr=1;
        2: plan[j][0].size=2;
        3: plan[j][0].burst=0;
        4: plan[j][0].prot^=4'h4;
        5: plan[j][0].trans=3;
        6: plan[j][0].lock=1;
        7: grant_override[j]=1;
        8: if(j==0) force dut.a_next_seq=8'd1; else force dut.b_next_seq=8'd1;
        9: plan[j][0].addr+=8;
      endcase
      run_case(8,0,0,-1,1);
      release dut.a_next_seq;
      release dut.b_next_seq;
    end
  endtask

  task automatic add_write(input int index,input logic [AW-1:0] address);
    add_burst(index,address,1);
    for(int i=0;i<8;i++) for(int j=0;j<2;j++)
      plan[j][index+i].strb='1;
  endtask

  task automatic run_t2_tests;
    write_tests_active=1;
    begin_case("t2_zero");add_write(0,BASE);run_case(8,0,0,-1,0);
    begin_case("t2_readback");add_burst(0,BASE,0);run_case(8,0,0,-1,0);
    for(int n=1;n<=4;n*=2) begin
      for(int j=0;j<2;j++) begin
        begin_case($sformatf("t2_skew_%0d_%0d",j,n));add_write(0,BASE);
        run_case(8,j==0?n:0,j==1?n:0,-1,0);
      end
      for(int i=0;i<=7;i+=i==0?3:4) begin
        begin_case($sformatf("t2_wait_%0d_%0d",i,n));add_write(0,BASE);
        waits[i]=n;run_case(8,0,0,-1,0);
      end
    end
    begin_case("t2_busy");add_write(0,BASE);run_case(8,0,0,3,0);
    begin_case("t2_idle");add_write(0,BASE);run_case(8,2,2,-1,0);
    begin_case("t2_addr_wait");add_write(0,BASE);run_case(8,0,0,-1,0,0,4);
    begin_case("t2_read_write");add_burst(0,BASE,0);add_write(8,BASE+128);run_case(16,0,0,-1,0);
    begin_case("t2_write_write");add_write(0,BASE);add_write(8,BASE+128);run_case(16,0,0,-1,0);
    begin_case("t2_wait_seen");add_single(0,BASE+128,0);add_write(1,BASE);
    waits[0]=2;run_case(9,0,0,-1,0);
    begin_case("t2_partial");add_write(0,BASE);
    for(int j=0;j<2;j++) plan[j][0].strb=8'h0f;
    run_case(8,0,0,-1,0);
    begin_case("t2_size");add_write(0,BASE);
    for(int i=0;i<8;i++) for(int j=0;j<2;j++) begin
      plan[j][i].size=2;plan[j][i].addr=BASE+AW'(4*i);plan[j][i].strb=8'h0f;
    end
    run_case(8,0,0,-1,0);
    begin_case("t2_align");add_write(0,BASE+8);run_case(8,0,0,-1,0);
    begin_case("t2_nonram");add_write(0,BASE-AW'(128));run_case(8,0,0,-1,0);
    begin_case("t2_single");add_single(0,BASE,1);run_case(1,0,0,-1,0);
    begin_case("t2_uart");add_single(0,AW'(32'h1000_0000),1);
    for(int j=0;j<2;j++) begin plan[j][0].size=0;plan[j][0].strb=1;end
    run_case(1,0,0,-1,0);
    begin_case("t2_lock");add_write(0,BASE);
    for(int j=0;j<2;j++) plan[j][0].lock=1;
    run_case(8,0,0,-1,1);
    begin_case("t2_cross");add_write(0,BASE+AW'(32'h07ff_fff8));run_case(8,0,0,-1,1);
    begin_case("t2_grant");add_write(0,BASE);grant_override[0]=1;run_case(8,0,0,-1,1);
    begin_case("t2_grant_b");add_write(0,BASE);grant_override[1]=1;run_case(8,0,0,-1,1);
    begin_case("t2_error0");add_write(0,BASE);error_beat=0;run_case(8,0,0,-1,1);
    begin_case("t2_error3");add_write(0,BASE);error_beat=3;run_case(8,0,0,-1,1);
    for(int j=1;j<=7;j++) begin
      begin_case($sformatf("t2_reset_%0d",j));add_write(0,BASE);
      if(j==3) error_beat=0;
      run_case(8,0,0,-1,0,j);
    end
    begin_case("t2_clean");add_write(0,BASE);run_case(8,0,0,-1,0);
  endtask

  initial begin
    if(T2) begin
      write_fd=$fopen("write-start.csv","w");
      $fdisplay(write_fd,"cycle,q,claim,reason,capa,capb,ga,gb,idle");
    end
    if(R1_TESTS) begin
      start_fd=$fopen("start.csv","w");
      $fdisplay(start_fd,"cycle,start,check,reason,ag,bg,an,bn,aq,bq,credit_a,credit_b,wait_seen,direct");
    end
    trace_fd=$fopen("read-pipeline.csv","w");
    assert(trace_fd!=0) else $fatal;
    $fdisplay(trace_fd,"cycle,time_ps,case,resetn,ar,br,mr,ae,be,ad,bd,md,aa,ba,ma,awd,bwd,at,bt,mt,aw,bw,mw,me,match,owner,next,accepted,completed,fast,mwd,ms,auth,accept,complete,ac,bc,fault,release,ap,dp,as,bs,reason,gate,response,slave_pending,aburst,bburst,mburst,asize,bsize,msize,aprot,bprot,mprot,alock,block,mlock,write_effect,a_offer,b_offer,pair,registered_match,a_capture,b_capture");
    $dumpfile("read-pipeline.fst");$dumpvars;
    for(int i=0;i<256;i++) memory[i]=DW'(32'hfeed_0000+i);
    begin_case("single");add_single(0,BASE,0);run_case(1,0,0,-1,0);
    begin_case("zero");add_burst(0,BASE,0);run_case(8,0,0,-1,0);
    begin_case("back_to_back");add_burst(0,BASE,0);add_burst(8,BASE+128,0);run_case(16,0,0,-1,0);
    begin_case("read_single");add_burst(0,BASE,0);add_single(8,BASE+128,0);run_case(9,0,0,-1,0);
    begin_case("read_write_read");add_burst(0,BASE,0);add_burst(8,BASE+128,1);add_burst(16,BASE+128,0);run_case(24,0,0,-1,0);
    begin_case("a_early");add_burst(0,BASE,0);run_case(8,0,3,-1,0);
    begin_case("b_early");add_burst(0,BASE,0);run_case(8,3,0,-1,0);
    begin_case("busy");add_burst(0,BASE,0);run_case(8,0,0,3,0);
    begin_case("waits");add_burst(0,BASE,0);waits[0]=1;waits[3]=3;waits[7]=2;run_case(8,0,0,-1,0);
    begin_case("address_wait");add_burst(0,BASE,0);run_case(8,0,0,-1,0,0,2);
    begin_case("middle_skew_a");add_burst(0,BASE,0);run_case(8,0,0,-1,0,0,0,3,0);
    begin_case("middle_skew_b");add_burst(0,BASE,0);run_case(8,0,0,-1,0,0,0,3,1);
    begin_case("non_ram");add_burst(0,BASE-AW'(128),0);run_case(8,0,0,-1,0);
    begin_case("validator_reject");add_burst(0,BASE,0);
    plan[0][4].addr+=8;plan[1][4].addr+=8;run_case(8,0,0,-1,1);
    begin_case("first_mismatch");add_burst(0,BASE,0);plan[1][0].prot=1;run_case(8,0,0,-1,1);
    begin_case("middle_mismatch");add_burst(0,BASE,0);plan[1][4].addr+=8;run_case(8,0,0,-1,1);
    begin_case("last_mismatch");add_burst(0,BASE,0);plan[1][7].wr=1;run_case(8,0,0,-1,1);
    begin_case("write_mismatch");add_burst(0,BASE+256,1);plan[1][4].strb='0;run_case(8,0,0,-1,1);
    begin_case("data_mismatch");add_burst(0,BASE+256,1);plan[1][4].data='0;run_case(8,0,0,-1,1);
    begin_case("error");add_burst(0,BASE,0);error_beat=3;run_case(8,0,0,-1,1);
    begin_case("reset_address");add_burst(0,BASE,0);run_case(8,0,0,-1,0,1);
    begin_case("reset_data");add_burst(0,BASE,0);run_case(8,0,0,-1,0,2);
    begin_case("reset_response");add_single(0,BASE,0);run_case(1,0,0,-1,0,3);
    if(PIPE) begin
      begin_case("reset_overlap");add_burst(0,BASE,0);run_case(8,0,0,-1,0,4);
    end
    begin_case("post_reset_clean");add_burst(0,BASE,0);run_case(8,0,0,-1,0);
    if(BOUNDARY_TESTS) run_boundary_tests();
    if(WRITE_TESTS) run_write_tests();
    if(R1_TESTS) begin
      run_start_tests();
    end
    if(T2) begin
      run_t2_tests();
      $fclose(write_fd);
    end
    if(R1_TESTS) $fclose(start_fd);
    $fclose(trace_fd);
    $display("READ_PIPELINE_DIRECTED_DONE PIPE=%0d",PIPE);
    $finish;
  end
endmodule

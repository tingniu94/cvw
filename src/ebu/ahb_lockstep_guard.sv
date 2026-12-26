// SPDX-License-Identifier: Apache-2.0 WITH SHL-2.1
// Dual AHB manager comparison and shared Uncore dispatch.
module ahb_lockstep_guard #(
  parameter integer ADDR_WIDTH=56,DATA_WIDTH=64,
  parameter integer STRB_WIDTH=DATA_WIDTH/8,SEQ_WIDTH=32,
  parameter bit ENABLE_READ_ZERO=0, ENABLE_WRITE_START=0, ENABLE_READ_START=0, ENABLE_INCR8=0, ENABLE_READ_PIPELINE=0, ENABLE_WRITE_FAST_RESPONSE=0, ENABLE_WRITE_PIPELINE=0,
  parameter logic [ADDR_WIDTH-1:0] RAM_BASE='0, RAM_MASK='0
)(
  input logic HCLK, HRESETn,
  input logic [1:0] A_grant,B_grant,
  input logic [DATA_WIDTH+STRB_WIDTH:0] A_WritePreview,B_WritePreview,
  input logic [ADDR_WIDTH-1:0] A_HADDR,
  input logic [DATA_WIDTH-1:0] A_HWDATA,
  input logic [STRB_WIDTH-1:0] A_HWSTRB,
  input logic A_HWRITE, A_HMASTLOCK,
  input logic [2:0] A_HSIZE, A_HBURST,
  input logic [3:0] A_HPROT,
  input logic [1:0] A_HTRANS,
  output logic [DATA_WIDTH-1:0] A_HRDATA,
  output logic A_HREADY, A_HRESP,
  output logic A_pending_valid, A_req_valid,
  input logic [ADDR_WIDTH-1:0] B_HADDR,
  input logic [DATA_WIDTH-1:0] B_HWDATA,
  input logic [STRB_WIDTH-1:0] B_HWSTRB,
  input logic B_HWRITE, B_HMASTLOCK,
  input logic [2:0] B_HSIZE, B_HBURST,
  input logic [3:0] B_HPROT,
  input logic [1:0] B_HTRANS,
  output logic [DATA_WIDTH-1:0] B_HRDATA,
  output logic B_HREADY, B_HRESP,
  output logic B_pending_valid, B_req_valid,
  output logic [ADDR_WIDTH-1:0] M_HADDR,
  output logic [DATA_WIDTH-1:0] M_HWDATA,
  output logic [STRB_WIDTH-1:0] M_HWSTRB,
  output logic M_HWRITE,M_HMASTLOCK,
  output logic [2:0] M_HSIZE,M_HBURST,
  output logic [3:0] M_HPROT,
  output logic [1:0] M_HTRANS,
  input logic [DATA_WIDTH-1:0] M_HRDATA,
  input logic M_HREADY,M_HRESP,
  output logic fault_valid,
  output logic [10:0] compare_fault_reason,
  output logic [2:0] gate_fault,
  output logic [SEQ_WIDTH-1:0] owner_seq,
  output logic pair_valid,pair_ready,match_valid,match_ready,
  output logic authorized_dispatch,policy_reject,down_accept,down_complete,
  output logic address_phase,data_phase,response_pending,
  output logic A_complete,B_complete,A_rsp_capture,B_rsp_capture,
  output logic [63:0] pairing_wait_cycles,a_peer_wait_cycles,b_peer_wait_cycles,
  output logic [63:0] pair_backpressure_cycles,paired_requests
);
  typedef struct packed {
    logic [SEQ_WIDTH-1:0] seq;
    logic [ADDR_WIDTH-1:0] addr;
    logic write;
    logic [2:0] size,burst;
    logic [3:0] prot;
    logic [1:0] trans;
    logic lock;
    logic [DATA_WIDTH-1:0] wdata;
    logic [STRB_WIDTH-1:0] wstrb;
  } request_t;
  request_t paired_a,paired_b,saved_a,saved_b;
  logic [SEQ_WIDTH-1:0] pair_seq,result_seq;
  logic raw_pair_ready,cmp_fault;
  logic A_rsp_valid,B_rsp_valid,A_rsp_ready,B_rsp_ready,rsp_resp;
  logic [DATA_WIDTH-1:0] rsp_rdata, saved_rsp_rdata;
  logic fast_release,fast_accept,fast_response_ready,preview_match;
  logic [SEQ_WIDTH-1:0] a_next_seq,b_next_seq,a_req_seq,b_req_seq;

  assign fast_response_ready=A_rsp_ready && B_rsp_ready &&
    a_req_seq==owner_seq && b_req_seq==owner_seq;
  // Reads have no write payload. Capture any non-bypassed upstream address
  // normally so the registered comparator preserves exact fault reasons.
  logic read_preview_match,write_preview_match,check_preview,preview_owner;
  logic [10:0] saved_reason,preview_reason,sticky_reason;
  logic [DATA_WIDTH-1:0] pre_data_a,pre_data_b;
  logic [STRB_WIDTH-1:0] pre_mask_a,pre_mask_b;
  logic valid_a,valid_b;
  assign {valid_a,pre_data_a,pre_mask_a}=A_WritePreview;
  assign {valid_b,pre_data_b,pre_mask_b}=B_WritePreview;
  // Old response credit is independent of the new comparison.
  logic start_ready,start_check,start_match,start_claim,saved_match_valid;
  logic direct_request,direct_authorized,previous_ready;
  always_ff @(posedge HCLK or negedge HRESETn)
    if(!HRESETn) previous_ready<=1;
    else previous_ready<=M_HREADY;
  // A stalled IDLE bundle must stay stable through the first ready edge.
  assign direct_request=ENABLE_READ_ZERO && start_match && previous_ready && !preview_owner;
  logic [10:0] start_reason;
  request_t command;

  // Both addresses must be accepted on this edge. Never feed the decision
  // back into upstream HREADY. A skewed side keeps its ordinary saved token.
  assign start_check=ENABLE_READ_START && ENABLE_INCR8 && ENABLE_READ_PIPELINE &&
    DATA_WIDTH==64 && start_ready && raw_pair_ready && !fault_valid &&
    !A_pending_valid && !B_pending_valid && A_HREADY && B_HREADY &&
    A_HTRANS[1] && B_HTRANS[1] && (!A_HWRITE || !B_HWRITE);
  always_comb begin
    start_reason='0;
    if(start_check) begin
      start_reason[0]=A_HADDR!=B_HADDR;
      start_reason[1]=A_HWRITE!=B_HWRITE;
      start_reason[2]=A_HSIZE!=B_HSIZE;
      start_reason[3]=A_HBURST!=B_HBURST;
      start_reason[4]=A_HPROT!=B_HPROT;
      start_reason[5]=A_HTRANS!=B_HTRANS;
      start_reason[6]=A_HMASTLOCK!=B_HMASTLOCK;
      start_reason[9]=a_next_seq!=pair_seq || b_next_seq!=pair_seq;
      start_reason[10]=A_grant!=B_grant;
    end
  end
  assign start_match=start_check && start_reason==0 && read_preview_match &&
    A_HTRANS==2'b10 && A_HBURST==3'b101 && A_HSIZE==3 && !A_HMASTLOCK &&
    A_HADDR[5:0]==0 && (A_HADDR & ~RAM_MASK)==RAM_BASE &&
    ((A_HADDR | ADDR_WIDTH'(63)) & ~RAM_MASK)==RAM_BASE &&
    ((A_grant==2'b01 && A_HPROT==4'h2) || (A_grant==2'b10 && A_HPROT==4'h3));
  // U records the eligibility of this pair of accepted Write addresses.
  // The Ingress slots hold the controls until their Raw data phase at U+1.
  logic write_start_q, write_start_match, write_start_claim;
  logic A_capturing_data, B_capturing_data;
  logic [1:0] grant_a_q, grant_b_q;
  logic [10:0] write_start_reason;
  wire write_start_candidate=ENABLE_WRITE_START && ENABLE_INCR8 &&
    ENABLE_WRITE_PIPELINE && ENABLE_WRITE_FAST_RESPONSE && DATA_WIDTH==64 &&
    start_ready && raw_pair_ready && !fault_valid && !A_pending_valid && !B_pending_valid &&
    A_HREADY && B_HREADY && A_HTRANS[1] && B_HTRANS[1] && A_HWRITE && B_HWRITE;

  always_ff @(posedge HCLK or negedge HRESETn)
    if(!HRESETn) begin
      write_start_q<=0;
      grant_a_q<='0;
      grant_b_q<='0;
    end else begin
      write_start_q<=write_start_candidate;
      if(write_start_candidate) begin
        grant_a_q<=A_grant;
        grant_b_q<=B_grant;
      end
    end

  // A new address may already be visible. Compare saved controls only,
  // and sample the actual data lanes of the two pending Write owners.
  always_comb begin
    write_start_reason='0;
    if(write_start_q && A_capturing_data && B_capturing_data) begin
      write_start_reason[0]=paired_a.addr!=paired_b.addr;
      write_start_reason[1]=paired_a.write!=paired_b.write;
      write_start_reason[2]=paired_a.size!=paired_b.size;
      write_start_reason[3]=paired_a.burst!=paired_b.burst;
      write_start_reason[4]=paired_a.prot!=paired_b.prot;
      write_start_reason[5]=paired_a.trans!=paired_b.trans;
      write_start_reason[6]=paired_a.lock!=paired_b.lock;
      write_start_reason[7]=A_HWDATA!=B_HWDATA;
      write_start_reason[8]=A_HWSTRB!=B_HWSTRB;
      write_start_reason[9]=a_req_seq!=pair_seq || b_req_seq!=pair_seq ||
        a_next_seq!=pair_seq+1'b1 || b_next_seq!=pair_seq+1'b1;
      write_start_reason[10]=grant_a_q!=grant_b_q;
    end
  end
  assign write_start_match=write_start_q && A_capturing_data && B_capturing_data &&
    start_ready && raw_pair_ready && !fault_valid && write_start_reason==0 &&
    grant_a_q==2'b10 && grant_b_q==2'b10 && paired_a.prot==4'h3 &&
    paired_a.write && paired_a.trans==2'b10 && paired_a.burst==3'b101 &&
    paired_a.size==3 && !paired_a.lock && (&A_HWSTRB) && (&B_HWSTRB) &&
    paired_a.addr[5:0]==0 && (paired_a.addr & ~RAM_MASK)==RAM_BASE &&
    ((paired_a.addr | ADDR_WIDTH'(63)) & ~RAM_MASK)==RAM_BASE;
  assign write_start_claim=write_start_match && authorized_dispatch;
  assign match_valid=saved_match_valid || start_match || write_start_match;
  assign start_claim=start_match && authorized_dispatch;
  always_comb begin
    command=saved_a;
    if(write_start_match) begin
      command=paired_a;
      command.wdata=A_HWDATA;
      command.wstrb=A_HWSTRB;
    end
    if(start_match) begin
      command='0;
      command.seq=pair_seq;
      command.addr=A_HADDR;
      command.size=A_HSIZE;
      command.burst=A_HBURST;
      command.prot=A_HPROT;
      command.trans=A_HTRANS;
    end
  end
  if(ENABLE_WRITE_START) begin : write_start_checks
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      write_start_match |-> write_start_claim && !pair_valid && !saved_match_valid &&
        !start_claim && !fast_accept && !down_accept && !A_HREADY && !B_HREADY);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      write_start_claim |=> address_phase && owner_seq==$past(pair_seq) &&
        pair_seq==$past(pair_seq)+1'b1 && A_rsp_ready && B_rsp_ready &&
        a_req_seq==owner_seq && b_req_seq==owner_seq &&
        M_HADDR==$past(paired_a.addr) && M_HWDATA==$past(A_HWDATA) &&
        M_HWSTRB==$past(A_HWSTRB) && !A_complete && !B_complete);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      (|write_start_reason) |=> fault_valid && !authorized_dispatch && !down_accept);
  end
  if(ENABLE_READ_START) begin : start_checks
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      start_match |-> start_claim && !pair_valid && !fast_accept && !saved_match_valid &&
        (down_accept==direct_authorized));
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      start_claim |=> owner_seq==$past(pair_seq) && a_req_seq==owner_seq && b_req_seq==owner_seq &&
        A_rsp_ready && B_rsp_ready && ($past(direct_authorized) ? data_phase : address_phase));
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      start_claim && !direct_authorized |=> !A_complete && !B_complete);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      (|start_reason) |=> fault_valid && !authorized_dispatch && !down_accept);
  end
  if(ENABLE_READ_ZERO) begin : zero_checks
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      direct_request |-> direct_authorized && start_claim && down_accept &&
        M_HREADY && M_HTRANS==2'b10 && !M_HWRITE && !down_complete &&
        !A_complete && !B_complete && !A_rsp_ready && !B_rsp_ready &&
        !fault_valid && !policy_reject && !write_start_claim &&
        {M_HADDR,M_HWRITE,M_HSIZE,M_HBURST,M_HPROT,M_HTRANS,M_HMASTLOCK}==
        {A_HADDR,A_HWRITE,A_HSIZE,A_HBURST,A_HPROT,A_HTRANS,A_HMASTLOCK});
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      direct_authorized |=> pair_seq==$past(pair_seq)+1'b1 &&
        output_backend.context_active && output_backend.context_accepted==1 &&
        output_backend.context_completed==0 && output_backend.expected_addr==$past(A_HADDR)+ADDR_WIDTH'(8));
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      direct_authorized |=> !M_HREADY || M_HRESP || (down_complete && A_complete && B_complete));
  end

  assign check_preview=ENABLE_WRITE_PIPELINE && fast_release && M_HWRITE &&
    M_HBURST==5 && valid_a && valid_b && A_HTRANS[1] && B_HTRANS[1];
  always_comb begin
    preview_reason='0;
    if(check_preview) begin
      preview_reason[0]=A_HADDR!=B_HADDR;
      preview_reason[1]=A_HWRITE!=B_HWRITE;
      preview_reason[2]=A_HSIZE!=B_HSIZE;
      preview_reason[3]=A_HBURST!=B_HBURST;
      preview_reason[4]=A_HPROT!=B_HPROT;
      preview_reason[5]=A_HTRANS!=B_HTRANS;
      preview_reason[6]=A_HMASTLOCK!=B_HMASTLOCK;
      preview_reason[7]=pre_data_a!=pre_data_b;
      preview_reason[8]=pre_mask_a!=pre_mask_b;
      preview_reason[9]=a_next_seq!=pair_seq || b_next_seq!=pair_seq || pair_seq!=owner_seq+1'b1;
    end
    // Late raw pins are diagnostic only. The RAM consumes the saved Q.
    if(preview_owner) begin
      preview_reason[7] |= A_HWDATA!=M_HWDATA || B_HWDATA!=M_HWDATA;
      preview_reason[8] |= A_HWSTRB!=M_HWSTRB || B_HWSTRB!=M_HWSTRB;
    end
  end
  always_ff @(posedge HCLK or negedge HRESETn)
    if(!HRESETn) begin sticky_reason<='0; preview_owner<=0; end
    else begin
      sticky_reason<=sticky_reason | preview_reason | start_reason | write_start_reason;
      if(down_complete) preview_owner<=fast_accept && M_HWRITE;
    end
  assign compare_fault_reason=saved_reason | sticky_reason;
  assign write_preview_match=check_preview && preview_reason==0 && A_HWRITE &&
    A_HTRANS==2'b11 && A_HBURST==5 && A_HSIZE==3'($clog2(STRB_WIDTH)) && &pre_mask_a;
  assign preview_match=read_preview_match || write_preview_match;
  assign read_preview_match=ENABLE_READ_PIPELINE && A_HTRANS[1] && B_HTRANS[1] &&
    a_next_seq==pair_seq && b_next_seq==pair_seq && !A_HWRITE &&
    {A_HADDR,A_HWRITE,A_HSIZE,A_HBURST,A_HPROT,A_HTRANS,A_HMASTLOCK} ==
    {B_HADDR,B_HWRITE,B_HSIZE,B_HBURST,B_HPROT,B_HTRANS,B_HMASTLOCK};
  assign rsp_rdata=fast_release ? M_HRDATA : saved_rsp_rdata;

  if(ENABLE_READ_PIPELINE || ENABLE_WRITE_FAST_RESPONSE) begin : credit_checks
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      fast_release |-> A_complete && B_complete && down_complete && !M_HRESP);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      fast_accept |-> A_HREADY && B_HREADY && !fault_valid && !pair_valid);
  end
  if(ENABLE_WRITE_PIPELINE) begin : write_claim_checks
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      fast_accept && M_HWRITE |-> write_preview_match && fast_release &&
        A_HREADY && B_HREADY && A_complete && B_complete && M_HREADY &&
        !M_HRESP && A_WritePreview==B_WritePreview && pair_seq==owner_seq+1'b1);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      (|preview_reason) |-> !fast_accept && !down_accept);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      (|sticky_reason) |-> fault_valid && !authorized_dispatch && !down_accept);
  end
  assign fault_valid=(|sticky_reason)||cmp_fault||(gate_fault!=0);
  assign pair_ready=raw_pair_ready&&!fault_valid;
  assign A_complete=HRESETn&&A_pending_valid&&A_HREADY;
  assign B_complete=HRESETn&&B_pending_valid&&B_HREADY;
  assign A_rsp_capture=A_rsp_valid&&A_rsp_ready;
  assign B_rsp_capture=B_rsp_valid&&B_rsp_ready;
  ahb_lockstep_dual_ingress #(.ADDR_WIDTH(ADDR_WIDTH),.DATA_WIDTH(DATA_WIDTH),
    .STRB_WIDTH(STRB_WIDTH),.SEQ_WIDTH(SEQ_WIDTH)) ingress_pair(
    .HCLK,.HRESETn,.fast_release,.fast_claim(fast_accept || start_claim || write_start_claim),
    .A_capturing_data,.B_capturing_data,
    .a_next_seq,.b_next_seq,.a_req_seq,.b_req_seq,
    .A_HADDR,
    .A_HWDATA,
    .A_HWSTRB,
    .A_HWRITE,
    .A_HMASTLOCK,
    .A_HSIZE,
    .A_HBURST,
    .A_HPROT,
    .A_HTRANS,
    .A_HRDATA,
    .A_HREADY,
    .A_HRESP,
    .A_pending_valid,
    .A_req_valid,
    .A_rsp_valid,
    .A_rsp_ready,
    .A_rsp_rdata(rsp_rdata),.A_rsp_resp(rsp_resp),
    .B_HADDR,
    .B_HWDATA,
    .B_HWSTRB,
    .B_HWRITE,
    .B_HMASTLOCK,
    .B_HSIZE,
    .B_HBURST,
    .B_HPROT,
    .B_HTRANS,
    .B_HRDATA,
    .B_HREADY,
    .B_HRESP,
    .B_pending_valid,
    .B_req_valid,
    .B_rsp_valid,
    .B_rsp_ready,
    .B_rsp_rdata(rsp_rdata),.B_rsp_resp(rsp_resp),
    .pair_a_seq(paired_a.seq),
    .pair_a_addr(paired_a.addr),
    .pair_a_write(paired_a.write),
    .pair_a_size(paired_a.size),
    .pair_a_burst(paired_a.burst),
    .pair_a_prot(paired_a.prot),
    .pair_a_trans(paired_a.trans),
    .pair_a_lock(paired_a.lock),
    .pair_a_wdata(paired_a.wdata),
    .pair_a_wstrb(paired_a.wstrb),
    .pair_b_seq(paired_b.seq),
    .pair_b_addr(paired_b.addr),
    .pair_b_write(paired_b.write),
    .pair_b_size(paired_b.size),
    .pair_b_burst(paired_b.burst),
    .pair_b_prot(paired_b.prot),
    .pair_b_trans(paired_b.trans),
    .pair_b_lock(paired_b.lock),
    .pair_b_wdata(paired_b.wdata),
    .pair_b_wstrb(paired_b.wstrb),
    .pair_valid,.pair_ready,.pair_seq,.paired_requests,.pairing_wait_cycles,
    .a_peer_wait_cycles,.b_peer_wait_cycles,.pair_backpressure_cycles
  );
  ahb_lockstep_compare #(.ADDR_WIDTH(ADDR_WIDTH),.DATA_WIDTH(DATA_WIDTH),
    .STRB_WIDTH(STRB_WIDTH),.SEQ_WIDTH(SEQ_WIDTH)) comparator(
    .HCLK,.HRESETn,.pair_valid(pair_valid&&!fault_valid),
    .pair_ready(raw_pair_ready),.pair_seq,
    .pair_a_seq(paired_a.seq),
    .pair_a_addr(paired_a.addr),
    .pair_a_write(paired_a.write),
    .pair_a_size(paired_a.size),
    .pair_a_burst(paired_a.burst),
    .pair_a_prot(paired_a.prot),
    .pair_a_trans(paired_a.trans),
    .pair_a_lock(paired_a.lock),
    .pair_a_wdata(paired_a.wdata),
    .pair_a_wstrb(paired_a.wstrb),
    .pair_b_seq(paired_b.seq),
    .pair_b_addr(paired_b.addr),
    .pair_b_write(paired_b.write),
    .pair_b_size(paired_b.size),
    .pair_b_burst(paired_b.burst),
    .pair_b_prot(paired_b.prot),
    .pair_b_trans(paired_b.trans),
    .pair_b_lock(paired_b.lock),
    .pair_b_wdata(paired_b.wdata),
    .pair_b_wstrb(paired_b.wstrb),
    .saved_a_seq(saved_a.seq),
    .saved_a_addr(saved_a.addr),
    .saved_a_write(saved_a.write),
    .saved_a_size(saved_a.size),
    .saved_a_burst(saved_a.burst),
    .saved_a_prot(saved_a.prot),
    .saved_a_trans(saved_a.trans),
    .saved_a_lock(saved_a.lock),
    .saved_a_wdata(saved_a.wdata),
    .saved_a_wstrb(saved_a.wstrb),
    .saved_b_seq(saved_b.seq),
    .saved_b_addr(saved_b.addr),
    .saved_b_write(saved_b.write),
    .saved_b_size(saved_b.size),
    .saved_b_burst(saved_b.burst),
    .saved_b_prot(saved_b.prot),
    .saved_b_trans(saved_b.trans),
    .saved_b_lock(saved_b.lock),
    .saved_b_wdata(saved_b.wdata),
    .saved_b_wstrb(saved_b.wstrb),
    .match_valid(saved_match_valid),.match_ready,.fault_valid(cmp_fault),
    .fault_reason(saved_reason),.result_seq
  );
  ahb_lockstep_output #(.ADDR_WIDTH(ADDR_WIDTH),.DATA_WIDTH(DATA_WIDTH),
    .STRB_WIDTH(STRB_WIDTH),.SEQ_WIDTH(SEQ_WIDTH),.ENABLE_INCR8(ENABLE_INCR8),
    .ENABLE_WRITE_PIPELINE(ENABLE_WRITE_PIPELINE),.ENABLE_READ_PIPELINE(ENABLE_READ_PIPELINE),.ENABLE_WRITE_FAST_RESPONSE(ENABLE_WRITE_FAST_RESPONSE),
    .RAM_BASE(RAM_BASE),.RAM_MASK(RAM_MASK)) output_backend(
    .HCLK,.HRESETn,.preview_data(pre_data_a),.preview_strb(pre_mask_a),.inhibit(cmp_fault || (|sticky_reason)),.match_valid,.match_ready,.start_ready,.match_seq((start_match || write_start_match) ? pair_seq : result_seq),
    .fast_release,.fast_accept,.fast_response_ready,.preview_match,.direct_request,.direct_authorized,
    .preview_seq(pair_seq),.preview_addr(A_HADDR),.preview_write(A_HWRITE),
    .preview_lock(A_HMASTLOCK),.preview_size(A_HSIZE),.preview_burst(A_HBURST),
    .preview_trans(A_HTRANS),.preview_prot(A_HPROT),
    .cmd_addr(command.addr),
    .cmd_write(command.write),
    .cmd_lock(command.lock),
    .cmd_size(command.size),
    .cmd_burst(command.burst),
    .cmd_trans(command.trans),
    .cmd_prot(command.prot),
    .cmd_wdata(command.wdata),
    .cmd_wstrb(command.wstrb),
    .M_HADDR,.M_HWDATA,.M_HWSTRB,.M_HWRITE,.M_HMASTLOCK,
    .M_HSIZE,.M_HBURST,.M_HPROT,.M_HTRANS,.M_HRDATA,.M_HREADY,.M_HRESP,
    .A_rsp_valid,.B_rsp_valid,.A_rsp_ready,.B_rsp_ready,.rsp_rdata(saved_rsp_rdata),.rsp_resp,
    .A_complete,.B_complete,.owner_seq,.gate_fault,
    .authorized_dispatch,.policy_reject,.down_accept,.down_complete,
    .address_phase,.data_phase,.response_pending
  );
endmodule

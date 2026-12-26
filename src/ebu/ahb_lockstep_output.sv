// SPDX-License-Identifier: Apache-2.0 WITH SHL-2.1
// AHB-Lite master with optional same-edge read continuation.
// Common reset must flush the slave too; accepted side effects cannot roll back.
module ahb_lockstep_output #(
  parameter integer ADDR_WIDTH=56, DATA_WIDTH=64,
  parameter integer STRB_WIDTH=DATA_WIDTH/8, SEQ_WIDTH=32,
  parameter bit ENABLE_INCR8=0, ENABLE_READ_PIPELINE=0, ENABLE_WRITE_FAST_RESPONSE=0, ENABLE_WRITE_PIPELINE=0,
  parameter logic [ADDR_WIDTH-1:0] RAM_BASE='0, RAM_MASK='0
)(
  input logic HCLK,HRESETn,inhibit,
  input logic [DATA_WIDTH-1:0] preview_data,
  input logic [STRB_WIDTH-1:0] preview_strb,
  input logic preview_match, fast_response_ready,
  input logic [ADDR_WIDTH-1:0] preview_addr,
  input logic [SEQ_WIDTH-1:0] preview_seq,
  input logic preview_write,preview_lock,
  input logic [2:0] preview_size,preview_burst,
  input logic [1:0] preview_trans,
  input logic [3:0] preview_prot,
  output logic fast_release,fast_accept,
  input logic match_valid,
  input logic direct_request,
  output logic direct_authorized,
  output logic match_ready,start_ready,
  input logic [SEQ_WIDTH-1:0] match_seq,
  input logic [ADDR_WIDTH-1:0] cmd_addr,
  input logic cmd_write,cmd_lock,
  input logic [2:0] cmd_size,cmd_burst,
  input logic [1:0] cmd_trans,
  input logic [3:0] cmd_prot,
  input logic [DATA_WIDTH-1:0] cmd_wdata,
  input logic [STRB_WIDTH-1:0] cmd_wstrb,
  output logic [ADDR_WIDTH-1:0] M_HADDR,
  output logic [DATA_WIDTH-1:0] M_HWDATA,
  output logic [STRB_WIDTH-1:0] M_HWSTRB,
  output logic M_HWRITE,M_HMASTLOCK,
  output logic [2:0] M_HSIZE,M_HBURST,
  output logic [3:0] M_HPROT,
  output logic [1:0] M_HTRANS,
  input logic [DATA_WIDTH-1:0] M_HRDATA,
  input logic M_HREADY,M_HRESP,
  output logic A_rsp_valid,B_rsp_valid,
  input logic A_rsp_ready,B_rsp_ready,
  output logic [DATA_WIDTH-1:0] rsp_rdata,
  output logic rsp_resp,
  input logic A_complete,B_complete,
  output logic [SEQ_WIDTH-1:0] owner_seq,
  // sticky: bit0 unsupported request, bit1 downstream error, bit2 release skew
  output logic [2:0] gate_fault,
  output logic authorized_dispatch,policy_reject,down_accept,down_complete,
  output logic address_phase,data_phase,response_pending
);
  typedef enum logic [2:0] {EMPTY,ADDRESS,DATA,RESPONSE,RELEASE,HALTED} state_t;
  state_t state;
  localparam integer MAX_SIZE=$clog2(DATA_WIDTH/8);
  logic supported,owner_write,error_seen,a_finished,b_finished;
  logic [ADDR_WIDTH-1:0] owner_addr;
  logic [DATA_WIDTH-1:0] owner_wdata;
  logic [STRB_WIDTH-1:0] owner_strb;
  logic [2:0] owner_size;
  logic [3:0] owner_prot;
  logic [2:0] owner_burst;
  logic [1:0] owner_trans;
  logic context_fault,context_active,busy_gap;
  logic [3:0] context_accepted,context_completed;
  logic saved_authorization,continuation_legal,ram_read,ram_write,wait_seen;
  logic use_preview,write_line;
  logic read_fast_release,write_fast_release;
  logic [ADDR_WIDTH:0] cmd_last_write_byte;
  logic [ADDR_WIDTH:0] cmd_last_byte;
  logic [ADDR_WIDTH-1:0] expected_addr;
  generate if(ENABLE_INCR8) begin : burst_mode
    ahb_lockstep_burst_context #(.ADDR_WIDTH(ADDR_WIDTH),.DATA_WIDTH(DATA_WIDTH),
      .ENABLE_INCR8(ENABLE_INCR8),.ENABLE_WRITE_PIPELINE(ENABLE_WRITE_PIPELINE)) validator(
      .HCLK,.HRESETn,.cmd_valid(match_valid),
      .consumer_ready((state==EMPTY)&&(gate_fault==0)&&M_HREADY),
      .cmd_ready(match_ready),.authorized(saved_authorization),.rejected(policy_reject),
      .cmd_addr(use_preview ? preview_addr : cmd_addr),
      .cmd_write(use_preview ? preview_write : cmd_write),
      .cmd_lock(use_preview ? preview_lock : cmd_lock),
      .cmd_size(use_preview ? preview_size : cmd_size),
      .cmd_burst(use_preview ? preview_burst : cmd_burst),
      .cmd_trans(use_preview ? preview_trans : cmd_trans),
      .cmd_prot(use_preview ? preview_prot : cmd_prot),
      .fast_accept,.continuation_legal,.direct_request,.direct_authorized,
      .down_accept,.down_complete,.end_burst(1'b0),.compare_fault(inhibit),
      .fault(context_fault),.fault_reason(),.burst_active(context_active),
      .beat_pending(),.waiting_data(),.beat_index(),.accepted_count(context_accepted),
      .completed_count(context_completed),.expected_addr);
  end else begin : single_mode
    assign direct_authorized=0;
    assign context_fault=0;
    assign context_active=0;
    assign context_accepted=0;
    assign context_completed=0;
    assign continuation_legal=0;
    assign expected_addr='0;
    assign match_ready=HRESETn&&(state==EMPTY)&&!inhibit&&(gate_fault==0)&&
      (M_HREADY||!supported);
    assign saved_authorization=match_valid&&match_ready&&supported;
    assign policy_reject=match_valid&&match_ready&&!supported;
  end endgenerate
  // Keep an unfinished fixed burst open, including fail-closed fault waits.
  // No ninth BUSY after address 8. Context still tracks its pending data.
  assign busy_gap=ENABLE_INCR8 && context_active && (context_accepted<8) && !address_phase;

  // Only registered ownership and idle F1 state qualify a new first beat.
  assign start_ready=HRESETn && state==EMPTY && !inhibit && gate_fault==0 &&
    M_HREADY && !context_fault && !context_active && context_accepted==context_completed &&
    !wait_seen && !error_seen && !M_HRESP && !A_rsp_ready && !B_rsp_ready;

  assign supported=(cmd_burst==3'b000)&&(cmd_trans==2'b10)&&!cmd_lock &&
    (cmd_size<=3'(MAX_SIZE)) &&
    ((cmd_addr & ((ADDR_WIDTH'(1)<<cmd_size)-ADDR_WIDTH'(1)))=='0);
  // Do not change even IDLE bus outputs across a pre-existing HREADY stall.
  // Unsupported metadata can be fault-received without changing the bus.
  // Credit for the old owner is independent of the live next candidate.
  assign read_fast_release=ENABLE_READ_PIPELINE && data_phase && ram_read && fast_response_ready &&
    M_HREADY && !M_HRESP && !error_seen;
  // DATA is reachable only from a matched, authorized and accepted address.
  // This path returns the old owner's success independently of any new claim.
  assign write_fast_release=(ENABLE_WRITE_FAST_RESPONSE && down_complete && ram_write &&
    owner_write && fast_response_ready && !M_HRESP && !error_seen &&
    !inhibit && !context_fault && gate_fault==0) === 1'b1;
  assign fast_release=read_fast_release || write_fast_release;
  // A stalled BUSY is held through its accepting edge; the new upstream
  // request then takes the saved path. The fast address never enters a wait.
  assign use_preview=read_fast_release || (ENABLE_WRITE_PIPELINE && write_fast_release && write_line);
  assign fast_accept=(use_preview && preview_seq==owner_seq+1'b1 &&
    context_accepted==context_completed+1'b1 && !wait_seen && preview_match && continuation_legal) === 1'b1;
  assign authorized_dispatch=saved_authorization || fast_accept;
  assign address_phase=HRESETn&&((state==ADDRESS)||fast_accept||direct_authorized);
  assign cmd_last_byte={1'b0,cmd_addr}+((({{ADDR_WIDTH{1'b0}},1'b1}<<cmd_size)<<3)-1'b1);
  assign cmd_last_write_byte={1'b0,cmd_addr}+(({{ADDR_WIDTH{1'b0}},1'b1}<<cmd_size)-1'b1);
  assign data_phase=HRESETn&&(state==DATA);
  assign response_pending=HRESETn&&(state==RESPONSE);
  // After sampling ERROR cycle 1 (HRESP=1,HREADY=0), cancel the
  // remaining burst in cycle 2. Keep the old data owner/control intact;
  // error_seen stays set through response release/HALTED until common reset.
  // AHB-Lite permits this HTRANS change despite the preceding ERROR stall.
  assign M_HTRANS=!HRESETn ? 2'b00 : direct_authorized ? cmd_trans :
                  fast_accept ? 2'b11 : address_phase ? owner_trans :
                  error_seen ? 2'b00 : busy_gap ? 2'b01 : 2'b00;
  assign M_HADDR=direct_authorized ? cmd_addr : (fast_accept || busy_gap) ? expected_addr : owner_addr;
  // This is the NEXT (IDLE) address direction during the old write data phase.
  assign M_HWRITE=direct_authorized ? cmd_write : ENABLE_INCR8 ? owner_write : address_phase&&owner_write;
  assign M_HSIZE=direct_authorized ? cmd_size : owner_size;
  assign M_HBURST=direct_authorized ? cmd_burst : ENABLE_INCR8 ? owner_burst : 3'b000;
  assign M_HPROT=direct_authorized ? cmd_prot : owner_prot;
  assign M_HMASTLOCK=direct_authorized && cmd_lock;
  assign M_HWDATA=direct_authorized ? '0 : owner_wdata;
  assign M_HWSTRB=!direct_authorized && owner_write ? owner_strb : '0;
  assign down_accept=address_phase&&M_HREADY;
  assign down_complete=data_phase&&M_HREADY;
  // Neither consumer can consume alone. Ingress ready is state-based and
  // independent of valid, so this barrier creates no combinational ready loop.
  assign A_rsp_valid=response_pending&&A_rsp_ready&&B_rsp_ready;
  assign B_rsp_valid=A_rsp_valid;

  if(ENABLE_READ_PIPELINE || ENABLE_WRITE_PIPELINE) begin : read_checks
    initial assert(ENABLE_INCR8 && RAM_MASK!='0 &&
      (RAM_MASK & (RAM_MASK+1'b1))=='0 && (RAM_BASE & RAM_MASK)=='0) else $fatal;
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      (down_accept && down_complete) |-> fast_accept && preview_seq==owner_seq+1'b1);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      fast_accept |-> preview_match && continuation_legal && (context_accepted==context_completed+1'b1));
  end

  if(ENABLE_WRITE_FAST_RESPONSE) begin : write_checks
    initial assert(RAM_MASK!='0 && (RAM_MASK & (RAM_MASK+1'b1))=='0 &&
      (RAM_BASE & RAM_MASK)=='0) else $fatal;
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      write_fast_release |-> down_complete && !A_rsp_valid && !B_rsp_valid &&
      (down_accept==fast_accept) && (authorized_dispatch==fast_accept) &&
      (!fast_accept || ENABLE_WRITE_PIPELINE));
  end
  if(ENABLE_WRITE_PIPELINE) begin : pipeline_checks
    initial assert(ENABLE_INCR8 && ENABLE_WRITE_FAST_RESPONSE) else $fatal;
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      fast_accept && owner_write |-> write_fast_release && write_line && !wait_seen &&
        !M_HRESP && down_complete && down_accept && preview_write && &preview_strb);
    assert property (@(posedge HCLK) disable iff(!HRESETn)
      fast_accept && owner_write |=> data_phase && owner_seq==$past(preview_seq) &&
        owner_wdata==$past(preview_data) && owner_strb==$past(preview_strb));
  end

  initial begin
    assert((DATA_WIDTH==32 || DATA_WIDTH==64) && STRB_WIDTH==DATA_WIDTH/8)
      else $fatal(1,"Unsupported output data/strobe width");
  end
  always_ff @(posedge HCLK or negedge HRESETn) begin
    if(!HRESETn) begin
      state<=EMPTY;owner_seq<='0;owner_addr<='0;owner_write<=0;
      owner_wdata<='0;owner_strb<='0;owner_size<='0;owner_prot<='0;
      owner_burst<=0;owner_trans<=2'b10;
      error_seen<=0;a_finished<=0;b_finished<=0;
      write_line<=0;ram_read<=0;ram_write<=0;wait_seen<=0;
      rsp_rdata<='0;rsp_resp<=0;gate_fault<=0;
    end else begin
      if(ENABLE_INCR8 && context_fault) gate_fault[0]<=1;
      case(state)
        EMPTY: if(match_valid&&match_ready) begin
          owner_seq<=match_seq;
          if(policy_reject) begin gate_fault[0]<=1;state<=HALTED;end
          else begin
            owner_addr<=cmd_addr;owner_write<=cmd_write;owner_size<=cmd_size;
            owner_prot<=cmd_prot;owner_wdata<=cmd_wdata;owner_strb<=cmd_wstrb;
            owner_burst<=cmd_burst;owner_trans<=cmd_trans;
            error_seen<=0;a_finished<=0;b_finished<=0;
            wait_seen<=0;
            ram_read<=ENABLE_READ_PIPELINE && !cmd_write && cmd_burst==3'b101 &&
              (cmd_addr & ~RAM_MASK)==RAM_BASE && !cmd_last_byte[ADDR_WIDTH] &&
              (cmd_last_byte[ADDR_WIDTH-1:0] & ~RAM_MASK)==RAM_BASE;
            if(cmd_trans==2'b10)
              write_line<=cmd_write && cmd_burst==5 && cmd_size==3'(MAX_SIZE) &&
                cmd_addr[MAX_SIZE+2:0]=='0 && (cmd_addr & ~RAM_MASK)==RAM_BASE &&
                !cmd_last_byte[ADDR_WIDTH] && (cmd_last_byte[ADDR_WIDTH-1:0] & ~RAM_MASK)==RAM_BASE;
            ram_write<=ENABLE_WRITE_FAST_RESPONSE && cmd_write &&
              (cmd_addr & ~RAM_MASK)==RAM_BASE && !cmd_last_write_byte[ADDR_WIDTH] &&
              (cmd_last_write_byte[ADDR_WIDTH-1:0] & ~RAM_MASK)==RAM_BASE;
            state<=direct_authorized && down_accept ? DATA : ADDRESS;
          end
        end
        ADDRESS: if(M_HREADY) state<=DATA;
        DATA: begin
          if(M_HRESP) error_seen<=1;
          if(!M_HREADY) wait_seen<=1;
          if(fast_release) begin
            wait_seen<=0;
            if(fast_accept) begin
              owner_seq<=preview_seq;
              owner_addr<=expected_addr;
              if(owner_write) begin
                owner_wdata<=preview_data;
                owner_strb<=preview_strb;
                owner_trans<=preview_trans;
              end
            end else state<=EMPTY;
          end else if(M_HREADY) begin
            rsp_rdata<=M_HRDATA;rsp_resp<=M_HRESP||error_seen;
            if(M_HRESP||error_seen) gate_fault[1]<=1;
            state<=RESPONSE;
          end
        end
        RESPONSE: if(A_rsp_ready&&B_rsp_ready) state<=RELEASE;
        RELEASE: begin
          if(A_complete) a_finished<=1;
          if(B_complete) b_finished<=1;
          if(A_complete!=B_complete) gate_fault[2]<=1;
          if((a_finished||A_complete)&&(b_finished||B_complete)) begin
            if(gate_fault!=0 || A_complete!=B_complete) state<=HALTED;
            else state<=EMPTY;
          end
        end
        HALTED: state<=HALTED;
        default: begin gate_fault[2]<=1;state<=HALTED;end
      endcase
    end
  end
endmodule

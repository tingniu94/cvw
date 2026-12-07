// Passive pre-edge observations, enabled only for the dirty-writeback ELF.
  bit dirty_trace;
  integer dirty_fd, physical_fd, controls_fd;
  initial begin
    dirty_trace=$test$plusargs("DIRTY_TRACE");
    if(dirty_trace) begin
      dirty_fd=$fopen("dirty.csv","w");
      physical_fd=$fopen("physical-writes.csv","w");
      controls_fd=$fopen("bus-controls.csv","w");
      $fdisplay(dirty_fd,"cycle,side,pc,retire,store_addr,set_dirty,line_dirty,victim,hit,sel_writeback,cache_rw,cmo,bus_addr,beat,cache_ack");
      $fdisplay(physical_fd,"cycle,owner,addr,data,strb,fast_response");
      $fdisplay(controls_fd,"cycle,aprot,bprot,mprot,alock,block,mlock");
    end
  end
  `define DIRTY_OBSERVE(C,I) \
    $fdisplay(dirty_fd,"%0d,%0d,%h,%b,%h,%b,%b,%h,%h,%b,%b,%h,%h,%0d,%b", \
      g3_cycle,I,g3_pc[I],g3_retire[I],g3_store_addr[I], \
      dut.C.lsu.bus.dcache.dcache.SetDirty,dut.C.lsu.bus.dcache.dcache.LineDirty, \
      dut.C.lsu.bus.dcache.dcache.VictimWay,dut.C.lsu.bus.dcache.dcache.HitWay, \
      dut.C.lsu.bus.dcache.dcache.SelWriteback,dut.C.lsu.bus.dcache.CacheBusRW, \
      dut.C.lsu.bus.dcache.CacheCMOpM,dut.C.lsu.bus.dcache.DCacheBusAdr, \
      dut.C.lsu.bus.dcache.BeatCount,dut.C.lsu.bus.dcache.DCacheBusAck);
  always @(posedge clk) if(dirty_trace && !reset && g3_seen_reset && !g3_trace_done) begin
    `DIRTY_OBSERVE(core,0)
`ifdef CVW_DUAL_CORE
    `DIRTY_OBSERVE(core_b,1)
    $fdisplay(controls_fd,"%0d,%h,%h,%h,%b,%b,%b",g3_cycle,dut.A_HPROT,dut.B_HPROT,HPROT,
      dut.A_HMASTLOCK,dut.B_HMASTLOCK,HMASTLOCK);
    if(dut.uncoregen.uncore.ram.ram.memwriteD)
      $fdisplay(physical_fd,"%0d,%0d,%h,%h,%h,%b",g3_cycle,dual_owner,
        dut.uncoregen.uncore.ram.ram.HADDRD,HWDATA,HWSTRB,dut.lockstep_guard.output_backend.write_fast_release);
`else
    $fdisplay(controls_fd,"%0d,0,0,%h,0,0,%b",g3_cycle,HPROT,HMASTLOCK);
    if(dut.uncoregen.uncore.ram.ram.memwriteD)
      $fdisplay(physical_fd,"%0d,-1,%h,%h,%h,0",g3_cycle,
        dut.uncoregen.uncore.ram.ram.HADDRD,HWDATA,HWSTRB);
`endif
  end
  `undef DIRTY_OBSERVE
  task automatic dirty_dump_ram;
    integer fd, index;
    fd=$fopen("actual-ram.csv","w");
    $fdisplay(fd,"addr,data");
    for(int offset=0;offset<'h5000;offset+=8) begin
      index=('h2000+offset)/8;
      $fdisplay(fd,"%h,%h",32'h80002000+offset,dut.uncoregen.uncore.ram.ram.memory.ram.RAM[index]);
    end
    $fclose(fd);
  endtask

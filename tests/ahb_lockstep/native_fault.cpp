#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include "Vtestbench.h"
#include "Vtestbench___024root.h"
#include "verilated.h"

#define DUT(s) rtl.testbench__DOT__dut__DOT__##s
#define TAP(side, sig) Tap{&DUT(side##_##sig), &DUT(side##_##sig##__VforceRd), &DUT(side##_##sig##__VforceEn), &DUT(side##_##sig##__VforceVal)}

static int status, transaction;
static uint64_t force_value, force_mask;
extern "C" int native_fi_status() { return status; }
extern "C" int native_fi_transaction() { return transaction; }
extern "C" uint64_t native_fi_value() { return force_value; }
extern "C" uint64_t native_fi_mask() { return force_mask; }

struct Tap {
    void *raw, *post, *enable, *value;
    unsigned width = 0;
    uint64_t get(void *ptr) const {
        return width > 8 ? *static_cast<uint64_t*>(ptr) : *static_cast<uint8_t*>(ptr);
    }
    void put(void *ptr, uint64_t val) const {
        if (width > 8) *static_cast<uint64_t*>(ptr) = val;
        else *static_cast<uint8_t*>(ptr) = val;
    }
};

struct Port {
    bool ready, write;
    unsigned trans;
};

struct Sequence {
    unsigned accepted = 0;
    unsigned data_owner = 0;
    bool data_fresh = false;
    bool write = false;
    bool addr_stalled = false;
};

int main(int argc, char **argv) {
    std::string signal, target;
    int requested_transaction = -1, requested_cycle = -1, bit = -1, observe = 16;
    uint64_t value = 0;
    bool reset_release = false;
    for (int i=1; i<argc; ++i) {
        const std::string arg(argv[i]);
        if (arg.rfind("+FI_SIGNAL=", 0) == 0) signal = arg.substr(11);
        if (arg.rfind("+FI_TARGET=", 0) == 0) target = arg.substr(11);
        if (arg.rfind("+FI_TX=", 0) == 0) requested_transaction = std::stoi(arg.substr(7));
        if (arg.rfind("+FI_CYCLE=", 0) == 0) requested_cycle = std::stoi(arg.substr(10));
        if (arg.rfind("+FI_BIT=", 0) == 0) bit = std::stoi(arg.substr(8));
        if (arg.rfind("+FI_VALUE=", 0) == 0) value = std::stoull(arg.substr(10), nullptr, 16);
        if (arg.rfind("+FI_OBSERVE=", 0) == 0) observe = std::stoi(arg.substr(12));
        if (arg == "+FI_RESET_RELEASE") reset_release = true;
    }
    const bool inject = !signal.empty();
    const bool data = signal == "HWDATA" || signal == "HWSTRB";
    VerilatedContext ctx;
    ctx.commandArgs(argc, argv);
    ctx.traceEverOn(true);
    Vtestbench top(&ctx, "");
    auto &rtl = *top.rootp;
    Tap tap{};
    auto select = [&](const char* name, unsigned width, Tap a, Tap b) {
        if (signal == name) { tap = target == "A" ? a : b; tap.width = width; }
    };
    select("HADDR", 56, TAP(A,HADDR), TAP(B,HADDR));
    select("HWDATA", 64, TAP(A,HWDATA), TAP(B,HWDATA));
    select("HWSTRB", 8, TAP(A,HWSTRB), TAP(B,HWSTRB));
    select("HPROT", 4, TAP(A,HPROT), TAP(B,HPROT));
    if (inject && !tap.width) return 2;

    const unsigned side = target == "B";
    const auto port = [&]() -> Port {
        if (side) return {bool(DUT(B_HREADY)), bool(DUT(B_HWRITE)), DUT(B_HTRANS)};
        return {bool(DUT(A_HREADY)), bool(DUT(A_HWRITE)), DUT(A_HTRANS)};
    };
    Sequence seq;
    uint64_t origin = 0, apply_tick = 0, detection_tick = 0;
    bool seen_reset = false, applied = false, active = false, released = false;
    unsigned reset_edges = 0;
    FILE *ledger = std::fopen("force-ledger.csv","w");
    if (!ledger) return 2;
    std::fputs("event,time_ps,cycle,transaction,target,signal,original,force_value,changed_mask,post,reason,hresetn\n",ledger);
    auto log = [&](const char *event, uint64_t tick, const char *raw, uint64_t post) {
        std::fprintf(ledger,"%s,%llu,%lld,%d,%s,%s,%s,%016llx,%016llx,%016llx,%x,%u\n",
            event,(unsigned long long)tick,(long long)((tick-origin+5)/10),transaction,target.c_str(),
            signal.c_str(),raw,(unsigned long long)force_value,(unsigned long long)force_mask,
            (unsigned long long)post,DUT(compare_fault_reason),DUT(HRESETn));
        std::fflush(ledger);
    };
    int result = 5;
    while (!ctx.gotFinish() && ctx.time() < 20000) {
        const uint64_t tick = ctx.time();
        const bool rising = tick > 0 && tick % 10 == 0 && !rtl.testbench__DOT__clk;
        if (!DUT(HRESETn) && tick > 10) seen_reset = true;
        if (seen_reset && DUT(HRESETn) && rising) {
            if (!origin) origin=tick;
            const Port p=port();
            if (p.ready && (p.trans & 2)) {
                ++seq.accepted;
                seq.data_owner=seq.accepted;
                seq.write=p.write;
                seq.data_fresh=true;
            } else {
                seq.data_fresh=false;
            }
            seq.addr_stalled=!p.ready && (p.trans & 2);
            if (active) {
                if (tap.get(tap.post)!=force_value) return 4;
                log("EDGE_ACTIVE", tick, "", tap.get(tap.post));
            }
        }
        if ((status & 4) && rising && !DUT(HRESETn)) ++reset_edges;
        top.eval();
        if (inject && origin && !applied && tick % 10 == 5 && DUT(HRESETn)) {
            const auto p=port();
            const int candidate=data ? seq.data_owner : seq.accepted+1;
            const int upcoming=(tick-origin+5)/10;
            const bool eligible=data ? seq.data_fresh && seq.write : (p.trans & 2) && !seq.addr_stalled;
            const bool trigger=requested_cycle>=0 ? upcoming==requested_cycle : candidate==requested_transaction;
            if (trigger && eligible) {
                const auto original=tap.get(tap.post);
                force_value=bit>=0 ? original ^ (1ULL<<bit) : value;
                force_mask=original ^ force_value;
                transaction=candidate;
                if (!force_mask) { std::puts("NO_EFFECT"); return 3; }
                char before[24];
                std::snprintf(before,sizeof before,"%016llx",(unsigned long long)original);
                // Separate timing slots let the existing FST capture both the raw and forced samples.
                ctx.time(tick+1);
                tap.put(tap.value,force_value);
                tap.put(tap.enable,tap.width==64 ? UINT64_MAX : (1ULL<<tap.width)-1);
                status=3;
                top.eval();
                if (tap.get(tap.post)!=force_value) return 4;
                applied=active=true;
                apply_tick=tick+1;
                log("FORCE", apply_tick, before, tap.get(tap.post));
            }
        }
        if (active && DUT(fault_valid) && !detection_tick) {
            detection_tick=tick;
            log("DETECTED",tick,"",tap.get(tap.post));
        }
        if (detection_tick && !DUT(fault_valid) && !(status & 4)) return 4;
        if (active && detection_tick && tick>=detection_tick+10ULL*observe) {
            if (!reset_release) { log("STOP_HELD",tick,"",tap.get(tap.post)); result=0; break; }
            status|=4;
        }
        if (active && reset_edges>=2) {
            const auto raw=tap.get(tap.raw);
            ctx.time(tick+1);
            tap.put(tap.enable,0);
            status&=~2;
            top.eval();
            if (DUT(HRESETn) || raw!=tap.get(tap.post) || tap.get(tap.enable)!=0 || force_value==raw) return 4;
            log("RELEASE_IN_RESET",tick+1,"",tap.get(tap.post));
            active=false;
            released=true;
        }
        if (released && reset_edges>=3) { result=0; break; }
        if (!top.eventsPending()) break;
        ctx.time(top.nextTimeSlot());
    }
    top.final();
    if (inject && !applied) {
        std::puts("NOT_INJECTED: 指定位置沒有符合 Phase 的有效候選");
        result=3;
    } else if (!inject && ctx.gotFinish()) result=0;
    if (inject && result==0) {
        FILE *ram=std::fopen("fault-actual-ram.csv","w");
        if (!ram) return 2;
        std::fputs("addr,data\n",ram);
        const auto &words=DUT(uncoregen__DOT__uncore__DOT__ram__DOT__ram__DOT__memory__DOT__ram__DOT__RAM);
        for (unsigned offset=0x2000; offset<0x7000; offset+=8)
            std::fprintf(ram,"%08x,%016llx\n",0x80000000U+offset,(unsigned long long)words[offset/8]);
        std::fclose(ram);
    }
    std::fclose(ledger);
    return result;
}

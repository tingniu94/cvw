"""W2: run a new immutable case directory, reconstruct bus owners and audit the RAM port."""

import argparse
import csv
import json
import shlex
import subprocess
from pathlib import Path

FIELDS = [
    "NONE",
    "ADDRESS",
    "HWRITE",
    "HSIZE",
    "HBURST",
    "HPROT",
    "HTRANS",
    "LOCK",
    "DATA",
    "STROBE",
    "SEQ",
    "RAW_DATA",
    "RAW_STROBE",
]
WIDTH = [1, 56, 1, 3, 3, 4, 1, 1, 64, 8, 8, 64, 8]
BASE = 0x80000000


def write(p, rows, cols):
    with p.open("x") as f:
        out = csv.DictWriter(f, cols)
        out.writeheader()
        out.writerows(rows)


def wave(p, rows):
    scope = []
    names = {}
    values = {}
    seen = 0

    def get(k):
        return int(values[names[k]], 2)

    # Capture the final pre-reset half-cycle even when no further rising edge exists.
    reset_ps = next(
        (int(rows[i]["ps"]) - 5 for i in range(1, len(rows)) if rows[i - 1]["epoch"] != rows[i]["epoch"]),
        None,
    )
    before_reset = {}
    times = {int(r["ps"]): r for r in rows}
    for l in subprocess.check_output(["fst2vcd", str(p / "wave.fst")]).decode().splitlines():
        a = l.split()
        if not a:
            continue
        if l.startswith("$scope"):
            scope.append(a[2])
        elif l.startswith("$upscope"):
            scope.pop()
        elif l.startswith("$var"):
            names[".".join(scope[1:] + [a[4]])] = a[3]
        elif l[0] in "01xz":
            values[a[0][1:]] = l[0]
        elif l[0] == "b":
            values[a[1]] = a[0][1:]
        elif l[0] == "#" and int(l[1:]) == reset_ps:
            assert get("HCLK") == 1 and get("HRESETn") == 1
            before_reset = {
                k: get(k)
                for k in (
                    "response_pending",
                    "fault_valid",
                    "gate_fault",
                    "compare_fault_reason",
                    "data_phase",
                    "owner_seq",
                )
            }
            before_reset["ps"] = reset_ps
            (p / "before-reset.json").write_text(json.dumps(before_reset, indent=2))
        elif l[0] == "#" and int(l[1:]) in times:
            r = times[int(l[1:])]
            seen += 1
            assert not get("HCLK") and get("HRESETn") == int(r["rst"])
            for i, b in enumerate("abm"):
                for col, n, m, base in [
                    ("a", "addr", "ADDR", 16),
                    ("r", "ready", "READY", 2),
                    ("e", "resp", "RESP", 2),
                    ("t", "trans", "TRANS", 2),
                    ("w", "wr", "WRITE", 2),
                    ("z", "size", "SIZE", 10),
                    ("b", "burst", "BURST", 10),
                    ("p", "prot", "PROT", 16),
                    ("wd", "wd", "WDATA", 16),
                    ("s", "strb", "WSTRB", 16),
                ]:
                    assert get("M_H" + m if i == 2 else f"{n}[{i}]") == int(r[b + col], base), (
                        r["cycle"],
                        b,
                        col,
                    )
                if i < 2:
                    assert get(f"preview[{i}]") == (
                        int(r[b + "v"]) << 72 | int(r[b + "pre"] + r[b + "mask"], 16)
                    )
            for k, v, radix in [
                ("we", "ram.memory.we", 2),
                ("ramaddr", "ram.RamAddr", 16),
                ("ramdata", "ram.memory.din", 16),
                ("rammask", "ram.memory.bwe", 16),
                ("owner", "owner_seq", 10),
                ("reason", "compare_fault_reason", 16),
                ("auth", "authorized_dispatch", 2),
                ("fast", "dut.fast_accept", 2),
            ]:
                assert get(v) == int(r[k], radix), (k, r["cycle"])
    assert seen == len(rows)
    return before_reset


def diagram(p, rows):
    rows = rows[
        : next(
            (
                i + 4
                for i, r in reversed(list(enumerate(rows)))
                if r["we"] == "1"
                or r["complete"] == "1"
                or r["ac"] == "1"
                or (r["inj"] == "1" and r["fault"] == "0")
                or r["rst"] == "0"
            ),
            10,
        )
    ]
    width = 175 + len(rows) * 27
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="370" font-family="monospace" font-size="13"><rect width="100%" height="100%" fill="#f4f7fb"/>'
    ]

    def label(x, y, t):
        s.append(f'<text x="{x}" y="{y}" fill="#143450">{t}</text>')

    label(10, 21, p.name + "   |   rising edge / owner #")
    for j, (k, title) in enumerate(
        [
            ("cycle", "Cycle"),
            ("a_addr", "A accept"),
            ("b_addr", "B accept"),
            ("ma_owner", "M accept"),
            ("mc_owner", "M complete"),
            ("ac_owner", "A response"),
            ("bc_owner", "B response"),
            ("we_owner", "RAM write"),
            ("stall", "M wait"),
            ("event", "Event"),
            ("epoch", "Epoch"),
        ]
    ):
        y = 50 + 27 * j
        label(10, y, title)
        for i, r in enumerate(rows):
            x = 151 + 27 * i
            t = r[k]
            if t != "-":
                color = (
                    "#ffaba3"
                    if k == "event"
                    else "#ffdb92"
                    if k == "we_owner"
                    else "#a1ded0"
                    if k in ("ma_owner", "mc_owner")
                    else "#cee1f9"
                )
                s.append(f'<rect x="{x}" y="{y - 15}" width="25" height="21" fill="{color}"/>')
                label(x + 3, y, t)
    label(10, 357, "R reset   I inject   F fault   E error   W wait")
    (p / "timing.svg").write_text("".join(s) + "</svg>")


def check(p, q):
    rows = list(csv.DictReader((p / "trace.csv").open()))
    before_reset = wave(p, rows)
    ram = [0] * 24
    physical = []
    owners = []
    reports = []

    def iv(r, k):
        return int(r[k])

    def hx(r, k):
        return int(r[k], 16)

    for ep in range(1 + bool(q["RESET"])):
        rr = [r for r in rows if iv(r, "epoch") == ep]
        if ep:
            retained = [
                int(l.split()[2], 16)
                for l in (p / "sim.log").read_text().splitlines()
                if l.startswith("RETAIN ")
            ]
            assert retained == ram
        kind = 0 if ep else q["KIND"]
        beat = q["BEAT"]
        plan = q["PLAN"]
        err = -1 if ep else q["ERR"]
        reset = q["RESET"] if not ep else 0
        total = 8 if plan == 0 else 4 if plan == 5 else 16
        injected = detect = None
        reason = gate = 0
        over = fast = auth = 0
        accepted = {b: [] for b in "abm"}
        done = {b: [] for b in "abm"}
        old = dict.fromkeys("abm")
        prev = None
        effects = 0
        auth_times = []
        waits = 0
        for r in rr:
            t = iv(r, "cycle")
            r.update(
                {
                    k: "-"
                    for k in [
                        "a_addr",
                        "b_addr",
                        "ma_owner",
                        "mc_owner",
                        "ac_owner",
                        "bc_owner",
                        "we_owner",
                        "stall",
                        "event",
                        "a_data",
                        "b_data",
                        "m_data",
                    ]
                }
            )
            if not iv(r, "rst"):
                r["event"] = "R"
                assert all(
                    not iv(r, k)
                    for k in [
                        "we",
                        "pa",
                        "pb",
                        "ac",
                        "bc",
                        "dp",
                        "rsp",
                        "auth",
                        "accept",
                        "complete",
                        "ar",
                        "br",
                        "fault",
                        "an",
                        "bn",
                        "pair",
                        "accepted",
                        "completed",
                    ]
                )
                continue
            if iv(r, "inj") and injected is None:
                injected = t
                r["event"] = "I"
            if iv(r, "fault"):
                if detect is None:
                    detect = t
                    r["event"] = "F"
                    reason = hx(r, "reason")
                    gate = hx(r, "gate")
                # Compare reason is sticky immediately. F1 registers compare_fault,
                # then Output registers context_fault one edge later.
                assert hx(r, "reason") == reason and not iv(r, "auth") and not iv(r, "accept")
                assert hx(r, "gate") == (int(t >= detect + 2) if kind else 2)
            else:
                assert detect is None
            if iv(r, "me") or iv(r, "ae"):
                r["event"] = "E"
            if iv(r, "auth"):
                assert iv(r, "match") + iv(r, "fast") == 1 and auth == len(accepted["m"])
                auth += 1
                auth_times.append(t)
            if not iv(r, "mr") and old["m"] is not None:
                waits += 1
                r["stall"] = "W"
            if prev:
                for b in "abm":
                    if not iv(prev, b + "r") and not iv(prev, b + "e"):
                        if prev[b + "t"][0] == "1" or b == "m":
                            for k in ["a", "t", "w", "b", "z", "p"]:
                                assert prev[b + k] == r[b + k], (t, b, k)
                        if old[b] is not None:
                            for k in ["wd", "s"]:
                                assert prev[b + k] == r[b + k], (t, b, k)
                        if b == "m":
                            assert prev["owner"] == r["owner"]
            for b in "mab":
                i = old[b]
                ready = iv(r, b + "r")
                a = bool(ready and r[b + "t"][0] == "1")
                c = bool(ready and i is not None)
                if i is not None:
                    r[b + "_data"] = i
                if b == "m":
                    assert iv(r, "accept") == a and iv(r, "complete") == c and iv(r, "dp") == (i is not None)
                    if i is not None:
                        assert iv(r, "owner") == i
                    if a and c:
                        assert (
                            not iv(r, "me")
                            and len(accepted[b]) % 8 != 0
                            and iv(r, "fast")
                            and iv(r, "credit")
                        )
                        over += 1
                    if iv(r, "fast"):
                        assert a and c and iv(r, "preview")
                        fast += 1
                    assert iv(r, "we") == bool(c and owners[-1]["write"] and not iv(r, "me")), (t, "RAM WE")
                else:
                    assert iv(r, b + "c") == c
                if c:
                    assert i == len(done[b])
                    h = owners[sum(len(x["M"]) for x in reports) + i]
                    slot = (h["address"] - BASE) // 8
                    if b == "m":
                        h["completion"] = t
                        h["error"] = iv(r, "me")
                        assert iv(r, "me") == (i == err)
                        if h["write"]:
                            assert hx(r, "mwd") == h["data"] and hx(r, "ms") == h["mask"]
                            if iv(r, "we"):
                                assert (hx(r, "ramaddr"), hx(r, "ramdata"), hx(r, "rammask")) == (
                                    h["address"],
                                    h["data"],
                                    h["mask"],
                                )
                                mask = sum(255 << (8 * j) for j in range(8) if h["mask"] >> j & 1)
                                ram[slot] = (ram[slot] & ~mask) | (h["data"] & mask)
                                physical.append(
                                    dict(
                                        epoch=ep,
                                        seq=i,
                                        cycle=t,
                                        ps=r["ps"],
                                        address=r["ramaddr"],
                                        data=r["ramdata"],
                                        mask=r["rammask"],
                                    )
                                )
                                effects += 1
                                r["we_owner"] = i
                        else:
                            assert hx(r, "mrd") == ram[slot]
                    else:
                        assert h["completion"] <= t and h["error"] == iv(r, b + "e")
                        if not h["write"]:
                            assert hx(r, b + "rd") == ram[slot]
                        h[b + "Response"] = t
                    done[b].append(t)
                    old[b] = None
                    r[b + "c_owner"] = i
                if a:
                    i = len(accepted[b])
                    assert i < total
                    accepted[b].append(t)
                    old[b] = i
                    if b != "m":
                        r[b + "_addr"] = i
                        continue
                    assert auth == i + 1 and iv(r, "pair" if iv(r, "fast") else "owner") == i
                    w = plan in (0, 1, 5, 6) or (plan == 2 and i < 8) or (plan == 3 and i >= 8)
                    size = i % 4 if plan == 5 else 3
                    address = BASE + 8 * (i + 8 if plan == 6 and i >= 8 else i)
                    assert (hx(r, "ma"), iv(r, "mw"), iv(r, "mz"), iv(r, "mb"), r["mt"], hx(r, "mp")) == (
                        address,
                        int(w),
                        size,
                        0 if plan == 5 else 5,
                        "10" if i % 8 == 0 or plan == 5 else "11",
                        3,
                    )
                    owners.append(
                        dict(
                            epoch=ep,
                            seq=i,
                            write=int(w),
                            address=address,
                            data=0xA5173200CAFE8100 + i * 0x0101010101010101 + ep,
                            mask=(1 << (1 << size)) - 1,
                            authorization=auth_times[i],
                            accept=t,
                            fast=iv(r, "fast"),
                        )
                    )
                    r["ma_owner"] = i
            prev = r
        for i, at in enumerate(accepted["m"]):
            h = owners[len(owners) - len(accepted["m"]) + i]
            for b in "ab":
                h[b + "Accept"] = accepted[b][i]
                assert accepted[b][i] <= h["authorization"] <= at
                if h["fast"]:
                    assert accepted[b][i] == at
        for b in "mab":
            pairs = [(iv(r, "cycle"), iv(r, b + "r")) for r in rr if iv(r, b + "e") and iv(r, "rst")]
            if err >= 0 and (not reset or b == "m"):
                assert len(pairs) == 2 and pairs[0][1] == 0 and pairs[1] == (pairs[0][0] + 1, 1)
            else:
                assert not pairs
        assert auth == len(accepted["m"]) and fast == over
        if reset:
            assert [len(accepted["m"]), len(done["m"]), effects, len(done["a"]), len(done["b"])] == {
                1: [0, 0, 0, 0, 0],
                2: [1, 0, 0, 0, 0],
                3: [5, 4, 4, 4, 4],
                4: [4, 4, 3, 3, 3],
                5: [3, 3, 3, 3, 3],
            }[reset]
        else:
            n = beat + int(kind >= 11 and beat > 0) if kind else err + 1 if err >= 0 else total
            assert len(accepted["m"]) == n and all(len(v) == n for v in done.values()), (n, accepted, done)
            assert old["m"] is None
            if not kind and err < 0:
                assert all(len(v) == total for v in accepted.values()) and not any(
                    iv(rr[-1], k) for k in ["pa", "pb", "dp", "rsp"]
                )
                assert iv(rr[-1], "pair") == iv(rr[-1], "an") == iv(rr[-1], "bn") == total
                if (
                    plan == 0
                    and not any(q[k] for k in ["WAIT", "SKEW", "BUSY", "NATIVE"])
                    and q["INVALID"] == -1
                ):
                    assert (done["m"][-1] - accepted["m"][0], done["a"][-1] - accepted["a"][0], over) == (
                        8,
                        12,
                        7,
                    )
            if q["WAIT"]:
                assert waits == q["WAIT"] * (8 if q["WAIT_BEAT"] == -2 else 1)
            if q["NATIVE"]:
                assert waits == 8 * q["NATIVE"]
            if q["SKEW"]:
                assert abs(accepted["a"][0] - accepted["b"][0]) == q["SKEW"]
            if q["BUSY"]:
                assert (
                    sum(r["ab"[q["SIDE"]] + "t"] == "01" and iv(r, "ab"[q["SIDE"]] + "r") for r in rr)
                    == q["BUSY"]
                )
            if q["INVALID"] in (-2, -3):
                assert fast == 0
        if not reset:
            assert iv(rr[-1], "accepted") == (
                1 if plan == 5 else (len(accepted["m"]) - 1) % 8 + 1 if accepted["m"] else 0
            )
            assert iv(rr[-1], "completed") == iv(rr[-1], "accepted")
        if kind:
            assert (
                injected is not None
                and detect is not None
                and reason == 1 << ([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 7, 8][kind - 1])
                and not gate
            ), (reason, gate, detect)
        elif err >= 0:
            if reset == 4:
                assert before_reset["response_pending"] == before_reset["fault_valid"] == 1
                assert before_reset["owner_seq"] == err and not before_reset["data_phase"]
                assert detect is None and int(rr[-1]["me"]) and int(rr[-1]["mr"])
                detect = int(rr[-1]["cycle"]) + 0.5
                gate = before_reset["gate_fault"]
                reason = before_reset["compare_fault_reason"]
            assert gate == 2 and not reason
        else:
            assert detect is None
        reports.append(
            dict(
                M=accepted["m"],
                epoch=ep,
                inject=injected,
                detect=detect,
                latency=None if injected is None else detect - injected,
                reason=hex(reason),
                gate=gate,
                acceptA=len(accepted["a"]),
                acceptB=len(accepted["b"]),
                acceptM=len(accepted["m"]),
                complete=len(done["m"]),
                responsesA=len(done["a"]),
                responsesB=len(done["b"]),
                physical=effects,
                prefix=effects,
                overlap=over,
                fast=fast,
                saved=auth - fast,
                wait=waits,
                down=done["m"][-1] - accepted["m"][0] if done["m"] else None,
                core=done["a"][-1] - accepted["a"][0] if done["a"] else None,
                coreB=done["b"][-1] - accepted["b"][0] if done["b"] else None,
            )
        )
    actual = [int(l.split()[2], 16) for l in (p / "sim.log").read_text().splitlines() if l.startswith("RAM ")]
    assert actual == ram, (actual, ram)
    write(p / "edges.csv", rows, rows[0].keys())
    write(
        p / "owners.csv",
        owners,
        "epoch seq write address data mask authorization accept fast aAccept bAccept completion error aResponse bResponse".split(),
    )
    write(p / "physical.csv", physical, "epoch seq cycle ps address data mask".split())
    diagram(p, rows)
    (p / "result.json").write_text(json.dumps(reports, indent=2))
    return reports


def run(binary, p, args):
    p.mkdir(parents=True)
    q = dict(
        KIND=0,
        SIDE=0,
        BEAT=3,
        BIT=0,
        WAIT=0,
        WAIT_BEAT=-1,
        SKEW=0,
        BUSY=0,
        ERR=-1,
        RESET=0,
        PLAN=0,
        INVALID=-1,
        NATIVE=0,
    )
    q.update(args)
    (p / "config.json").write_text(json.dumps(q, indent=2))
    cmd = [str(binary.resolve())] + [f"+{k}={v}" for k, v in q.items() if k != "NATIVE"]
    with (p / "sim.log").open("x") as f:
        print(shlex.join(cmd), file=f, flush=True)
        rc = subprocess.call(cmd, cwd=p, stdout=f, stderr=subprocess.STDOUT)
        print("RC", rc, file=f)
    assert rc == 0
    return check(p, q)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--binary", type=Path, required=True)
    cli.add_argument("--target", choices=["A", "B"], default="A")
    cli.add_argument("--signal", choices=FIELDS, default="NONE")
    cli.add_argument("--beat", type=int, choices=range(8), default=3)
    cli.add_argument("--bit", type=int, default=0)
    cli.add_argument("--skew", type=int, choices=range(0, 9), default=0)
    cli.add_argument("--wait", type=int, choices=range(0, 9), default=0)
    a = cli.parse_args()
    k = FIELDS.index(a.signal)
    if not 0 <= a.bit < WIDTH[k] or (k in (8, 9) and a.beat == 0):
        cli.error("invalid bit or no preview on first beat")
    if a.wait and k and not (k in (11, 12) and a.beat > 0):
        cli.error("a blocked pre-authorization fault cannot reach that downstream wait")
    if k in (11, 12) and a.beat > 0 and a.skew:
        cli.error("late raw requires a preview owner")
    print(
        run(
            a.binary,
            a.output,
            dict(
                KIND=k,
                SIDE=int(a.target == "B"),
                BEAT=a.beat,
                BIT=a.bit,
                SKEW=a.skew,
                WAIT=a.wait,
                WAIT_BEAT=a.beat,
            ),
        )
    )

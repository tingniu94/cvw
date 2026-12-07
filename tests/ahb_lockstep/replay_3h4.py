"""Independently replay the five-mode 3G-3 ROI and check workload results."""
import argparse
import json
from collections import Counter
from pathlib import Path

from replay_dirty_writeback import expected_words, replay
from run_3h4 import HELLO_UART, MODES, sha
from summarize_3g3 import COMMON, bus_metrics, cpu_metrics, dump, guard_metrics, read_csv, stats, write_csv

WORKLOADS = ('Hello', 'Read-heavy', 'Dirty Writeback')
DOWN = 'downstream'


def check_ram(runtime, output, writes):
    expected = expected_words()
    shadow = dict.fromkeys(expected, 0)
    physical = read_csv(runtime / 'physical-writes.csv')
    assert len(physical) == len(writes) == 64
    for row, txn in zip(physical, writes):
        addr, data, strobe = (int(row[k], 16) for k in ('addr', 'data', 'strb'))
        assert (addr, data, strobe) == tuple(int(txn[k], 16) for k in ('address', 'wdata', 'strb'))
        assert int(row['cycle']) == txn['completion'], (row, txn)
        assert strobe == 255 and shadow[addr] == 0 and data == expected[addr]
        shadow[addr] = data
    actual = {int(r['addr'], 16): int(r['data'], 16) for r in read_csv(runtime / 'actual-ram.csv')}
    assert actual == expected == shadow
    cache = {(r['side'], int(r['cycle'])): r for r in read_csv(runtime / 'dirty.csv')}
    first = [w for w in writes if int(w['address'], 16) % 64 == 0]
    sources = []
    for txn in first:
        edge = txn['acceptance']
        row = cache['0', edge]
        assert row['sel_writeback'] == '1' and int(row['cache_rw'], 2) & 1
        assert int(row['bus_addr'], 16) == int(txn['address'], 16)
        assert int(row['cmo'], 16) in (0, 2)
        if row['cmo'] == '0':
            assert row['line_dirty'] == '1'
        sources.append({'address': txn['address'], 'kind': 'eviction' if row['cmo'] == '0' else 'cbo.clean'})
    assert len(sources) == 8 and Counter(r['kind'] for r in sources) == {'eviction': 2, 'cbo.clean': 6}
    write_csv(output / 'ram-bytes.csv', [
        {'addr': hex(addr + lane), 'expected': (word >> (8*lane)) & 255,
         'actual': (actual[addr] >> (8*lane)) & 255} for addr, word in expected.items() for lane in range(8)
    ])
    return sources


def collect(runtime, output, workload, mode, read_expected):
    output.mkdir()
    dual = mode != 'Single'
    cpu = read_csv(runtime / 'cpu-samples.csv')
    cores = [[r for r in cpu if int(r['core']) == i] for i in range(1 + int(dual))]
    ends = [next(int(r['cycle']) for r in core if r['common_end'] == '1') for core in cores]
    end = ends[0]
    assert all(e == end for e in ends)
    kind = 'dual' if dual else 'single'
    stalls, ledger, bursts = [], [], []
    core_metrics = [cpu_metrics(core, end, stalls, kind) for core in cores]
    retired = [[(r['pc'], r['instruction']) for r in core[:end] if r['retire'] == '1'] for core in cores]
    assert all(core == retired[0] for core in retired)
    ahb = read_csv(runtime / 'ahb-samples.csv')
    names = ('A', 'B', DOWN) if dual else ('single',)
    buses = {name: bus_metrics([r for r in ahb if int(r['bus']) == index], end, kind, name, ledger, bursts,
                               idle_release=name != DOWN)
             for index, name in enumerate(names)}
    guard = guard_metrics(read_csv(runtime / 'guard-samples.csv'), end, ledger, ahb) if dual else None
    downstream = [r for r in ledger if r['bus'] == names[-1]]
    writes = [r for r in downstream if r['write']]
    for index in range(len(downstream) - 1):
        old, new = downstream[index], downstream[index + 1]
        if new['acceptance'] == old['completion'] and dual:
            assert not old['write'] and not new['write'] and old['burst_index'] is not None
            assert old['burst_index'] == new['burst_index'], (index, old, new)
    signals = {(int(r['bus']), int(r['cycle'])): r for r in ahb}
    write_responses = []
    if dual:
        result = json.loads((runtime / 'dual-result.json').read_text())
        assert result['status'] == 'PASS' and not int(result['compare_reason'], 16) and not int(result['gate_reason'], 16)
        assert all(result[k] == len(downstream) for k in ('authorized', 'accepted', 'completed', 'a_completed', 'b_completed'))
        downstream_samples = (r for r in ahb if r['bus'] == '2' and int(r['cycle']) < end)
        assert not any(r['resp'] == '1' for r in downstream_samples)
        upstream = [[r for r in ledger if r['bus'] == bus] for bus in names[:2]]
        for a, b, txn in zip(*upstream, downstream):
            samples = [signals[i, r['acceptance']] for i, r in enumerate((a, b, txn))]
            assert all(len({r[key] for r in samples}) == 1 for key in ('addr', 'trans', 'burst', 'size', 'write'))
            assert max(a['acceptance'], b['acceptance']) <= txn['pair'] <= txn['match'] <= txn['authorization'] <= txn['acceptance']
            assert txn['completion'] <= a['completion'] == b['completion']
            txn.update(a_accept=a['acceptance'], b_accept=b['acceptance'],
                       a_complete=a['completion'], b_complete=b['completion'])
            if txn['write']:
                assert not txn['fast_accept'] and max(a['acceptance'], b['acceptance']) + 1 < txn['pair']
                write_responses.append(a['completion'] - txn['completion'])
    uart = (runtime / 'logs/uart.out').read_bytes()
    assert uart == (HELLO_UART if workload == 'Hello' else b'')
    polls = sum(not r['write'] and int(r['address'], 16) == 0x10000005 for r in downstream)
    victims = []
    if workload == 'Hello':
        assert len(writes) == 37 and all(0x10000000 <= int(r['address'], 16) < 0x10000100 for r in writes)
        if dual:
            assert result['ram_writes'] == 0 and result['uart_writes'] == 37
    elif workload == 'Read-heavy':
        assert not writes and not polls
        if dual:
            assert result['ram_writes'] == result['uart_writes'] == 0
        expected = {int(addr, 16): value for addr, value in read_expected['lines'].items()}
        selected = [r for r in downstream if min(expected) <= int(r['address'], 16) < max(expected) + 64]
        assert len(selected) == len(expected) * 8
        fills = [b for b in bursts if b['bus'] == names[-1] and b['first_address'] in expected]
        assert [b['first_address'] for b in fills] == list(expected) and all(not b['write'] for b in fills)
        for addr, value in expected.items():
            line = [r for r in selected if addr <= int(r['address'], 16) < addr + 64]
            assert [int(r['address'], 16) for r in line] == list(range(addr, addr + 64, 8))
            assert [int(r['rdata'], 16) for r in line] == [value] + [0]*7
        assert sum(int(r['rdata'], 16) for r in selected) == read_expected['checksum']
    else:
        assert not polls
        assert sum(b['write'] for b in bursts if b['bus'] == names[-1]) == 8
        if dual:
            replay(runtime, output / 'physical-replay', read_fast=mode[0] == '1',
                   write_fast=mode[1] == '1', dirty=True)
            victims = json.loads((output / 'physical-replay/summary.json').read_text())['dirty_bursts']
        else:
            victims = check_ram(runtime, output, writes)
    burst_metrics = {bus: {access: stats([b['latency'] for b in bursts if b['bus'] == bus and b['write'] == wr])
                           for access, wr in (('read', 0), ('write', 1))} for bus in names}
    report = {
        'status': 'PASS', 'mode': mode, 'workload': workload, 'roi': COMMON, 'clock_period_ps': 10,
        'cycles': end, 'cores': core_metrics, 'uart_lsr_polls': polls if workload == 'Hello' else None,
        'uart_writes': len(writes) if workload == 'Hello' else 0,
        'buses': buses, 'burst_metrics': burst_metrics, 'guard': guard,
        'write_response_cycles': stats(write_responses) if dual else None,
        'workload_check': {'expected_checksum_and_replayed': read_expected['checksum']} if workload == 'Read-heavy'
        else {'physical_ram_writes': len(writes), 'ram_bytes_checked': 20480, 'victims': victims}
        if workload == 'Dirty Writeback' else {'uart_matches': True},
        'unauthorized_acceptance': 0 if dual else None, 'duplicates': 0, 'lost_response': 0,
        'unauthorized_write_effect': 0, 'source': str(runtime), 'waveform': str(runtime / 'performance.fst'),
    }
    write_csv(output / 'transactions.csv', [{k: r.get(k) for k in sorted(set().union(*(r.keys() for r in ledger)))}
                                            for r in ledger])
    write_csv(output / 'burst-latency.csv', bursts)
    write_csv(output / 'stalls.csv', stalls)
    dump(output / 'summary.json', report)
    def architectural_bus_item(txn):
        payload = (txn['wdata'], txn['strb']) if txn['write'] else (txn['rdata'],)
        return txn['address'], txn['size'], txn['write'], payload

    architectural_bus = [architectural_bus_item(r) for r in downstream]
    return report, retired[0], architectural_bus


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('prior', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run, prior, output = args.run.resolve(), args.prior.resolve(), args.output.resolve()
    output.mkdir()
    reports, inputs, polling = {}, {}, {}
    read_expected = json.loads((run / 'read-workload/expected.json').read_text())
    for workload in WORKLOADS:
        reports[workload] = {}
        for mode in MODES:
            build = run / 'new-single' if mode == 'Single' else prior / f'mode-{mode}'
            if workload == 'Hello':
                runtime, elf = build / ('single' if mode == 'Single' else 'dual'), build / 'inputs/hello'
            elif workload == 'Read-heavy':
                runtime, elf = run / f'read-{mode}', run / 'read-workload/read_heavy'
            else:
                runtime, elf = build / 'dirty', prior / 'workload/dirty'
            if workload == 'Read-heavy':
                actual = run / f'read-{mode}-command.json'
            else:
                name = 'dirty' if workload == 'Dirty Writeback' else ('single' if mode == 'Single' else 'dual')
                actual = build / f'{name}-simulation-command.json'
            argv = json.loads(actual.read_text())['argv']
            assert f'+ElfFile={elf}' in argv
            host, = [int(arg.split('=', 1)[1], 16) for arg in argv if arg.startswith('+DUAL_TOHOST=')]
            assert host == 0x80001000
            assert json.loads(actual.with_name(actual.name.replace('-command', '-result')).read_text())['returncode'] == 0
            assert (runtime / 'performance.fst').stat().st_size > 0
            hashes = {'elf': sha(elf), 'memfile': sha(elf.with_suffix('.memfile'))}
            report, retired, bus = collect(runtime, output / f'{workload.split()[0]}-{mode}', workload, mode, read_expected)
            reports[workload][mode] = report
            if mode == 'Single':
                inputs[workload] = hashes
                reference = retired
                reference_bus = bus
                ref_polls = report['uart_lsr_polls']
            else:
                assert hashes == inputs[workload]
                if workload == 'Hello':
                    base, other = Counter(reference), Counter(retired)
                    diff = {pc: other[pc] - base[pc] for pc in base.keys() | other.keys() if other[pc] != base[pc]}
                    assert all(int(pc[0], 16) in (0x80000230, 0x80000234, 0x80000238)
                               and count == report['uart_lsr_polls'] - ref_polls for pc, count in diff.items())
                    poll_pcs = {0x80000230, 0x80000234, 0x80000238}
                    assert [r for r in reference if int(r[0], 16) not in poll_pcs] == [
                        r for r in retired if int(r[0], 16) not in poll_pcs]
                    polling[mode] = {pc[0]: delta for pc, delta in diff.items()}
                else:
                    assert retired == reference and bus == reference_bus, (workload, mode)
    dump(output / 'comparison.json', {'status': 'PASS', 'roi': COMMON, 'inputs': inputs,
         'hello_polling_pc_delta': polling, 'workloads': reports, 'F2b': 'NOT_MET',
         'full_F2_acceptance_complete': False, 'physical_sta': 'Pending'})


if __name__ == '__main__':
    main()

"""Replay real dual-core AHB and actual RAM port writes in the existing 3G-3 ROI."""
import argparse
import json
from collections import Counter
from pathlib import Path

from summarize_3g3 import COMMON, bus_metrics, cpu_metrics, dump, guard_metrics, read_csv, stats, write_csv

RAM_BASE = 0x80002000
RAM_SIZE = 0x5000
PATTERN = 0x5A17000000000000


def expected_words():
    words = dict.fromkeys(range(RAM_BASE, RAM_BASE + RAM_SIZE, 8), 0)
    for group in range(2):
        for line in range(4):
            for beat in range(8):
                addr = RAM_BASE + group * 64 + line * 4096 + beat * 8
                words[addr] = PATTERN + group * 32 + line * 8 + beat
    return words


def latency_histogram(bursts, bus, write):
    return dict(sorted(Counter(r['latency'] for r in bursts if r['bus'] == bus and r['write'] == write).items()))


def replay(runtime, output, *, read_fast, write_fast, dirty):
    output.mkdir()
    cpu = read_csv(runtime / 'cpu-samples.csv')
    cores = [[row for row in cpu if int(row['core']) == idx] for idx in range(2)]
    end = next(int(r['cycle']) for r in cores[0] if r['common_end'] == '1')
    assert all(next(int(r['cycle']) for r in core if r['common_end'] == '1') == end for core in cores)
    stalls, transactions, bursts = [], [], []
    core_stats = [cpu_metrics(rows, end, stalls, 'dual') for rows in cores]
    retirements = [[(r['pc'], r['instruction']) for r in rows[:end] if r['retire'] == '1'] for rows in cores]
    assert retirements[0] == retirements[1]
    ahb = read_csv(runtime / 'ahb-samples.csv')
    buses = {name: bus_metrics([r for r in ahb if int(r['bus']) == bus], end, 'dual',
                               name, transactions, bursts, idle_release=dirty and bus < 2)
             for bus, name in enumerate(('A', 'B', 'downstream'))}
    overlap = buses['downstream']['same_edge_completion_acceptance']
    assert (overlap > 0) == read_fast
    guard_rows = read_csv(runtime / 'guard-samples.csv')
    guard = guard_metrics(guard_rows, end, transactions, ahb)
    real = json.loads((runtime / 'dual-result.json').read_text())
    assert real['status'] == 'PASS' and not int(real['compare_reason'], 16) and not int(real['gate_reason'], 16)
    streams = {bus: [r for r in transactions if r['bus'] == bus] for bus in buses}
    a, b, m = (streams[s] for s in ('A', 'B', 'downstream'))
    assert real['accepted'] == len(a) == len(b) == len(m)
    samples = {(int(r['bus']), int(r['cycle'])): r for r in ahb}
    payload_fields = ('addr', 'trans', 'burst', 'size', 'write')
    monitor_controls = ({int(r['cycle']): r for r in read_csv(runtime / 'bus-controls.csv')} if dirty else {})
    owners = []
    write_cycles = {int(r['cycle']) for r in ahb if r['bus'] == '2' and r['write'] == '1' and
                    r['ready'] == '1' and int(r['trans'], 2) & 2}
    assert not any(int(r['cycle']) in write_cycles and r['complete'] == '1' for r in guard_rows)
    for index, (up_a, up_b, down) in enumerate(zip(a, b, m)):
        edge_a, edge_b, edge_m = (r['acceptance'] for r in (up_a, up_b, down))
        sample_a, sample_b, sample_m = (samples[i, edge] for i, edge in enumerate((edge_a, edge_b, edge_m)))
        assert all(sample_a[f] == sample_b[f] == sample_m[f] for f in payload_fields)
        if dirty:
            for suffix in ('prot', 'lock'):
                assert monitor_controls[edge_a]['a'+suffix] == monitor_controls[edge_b]['b'+suffix] == (
                    monitor_controls[edge_m]['m'+suffix])
        assert max(edge_a, edge_b) <= down['pair'] <= down['match'] <= down['authorization'] <= edge_m
        assert down['completion'] <= up_a['completion'] == up_b['completion'] < end
        if down['write']:
            assert max(edge_a, edge_b)+1 < down['pair'] < down['match'] <= down['authorization'] < edge_m
            assert not down['fast_accept']
            assert guard_rows[down['authorization']]['match_valid'] == guard_rows[down['authorization']]['match_ready'] == '1'
        owners.append({**down, 'owner': index, 'trans': sample_m['trans'], 'burst': int(sample_m['burst']),
                       'a_accept': edge_a, 'b_accept': edge_b, 'a_complete': up_a['completion'],
                       'b_complete': up_b['completion'], 'response_latency': up_a['completion'] - down['completion']})
    physical, victims = [], []
    if dirty:
        assert real['uart_writes'] == 0
        cache_rows = read_csv(runtime / 'dirty.csv')
        cache = {(int(r['side']), int(r['cycle'])): r for r in cache_rows}
        for side in range(2):
            stores = [r for r in cache_rows if int(r['side']) == side and r['retire'] == '1' and
                      r['set_dirty'] == '1' and RAM_BASE <= int(r['store_addr'], 16) < RAM_BASE+RAM_SIZE]
            assert len(stores) == 64, (side, len(stores))
        physical = read_csv(runtime / 'physical-writes.csv')
        writes = [row for row in owners if row['write']]
        assert real['ram_writes'] == len(physical) == len(writes) == 64
        seen = set()
        expected = expected_words()
        shadow = dict.fromkeys(expected, 0)
        for row, owner in zip(physical, writes):
            addr, data, strb = (int(row[f], 16) for f in ('addr', 'data', 'strb'))
            assert int(row['owner']) == owner['owner'] not in seen
            seen.add(owner['owner'])
            assert int(row['cycle']) == owner['completion']
            assert addr == int(owner['address'], 16)
            assert data == int(owner['wdata'], 16) == expected[addr]
            assert strb == int(owner['strb'], 16) == 255
            assert owner['burst'] == 5 and owner['size'] == 3
            assert (row['fast_response'] == '1') == write_fast
            assert owner['response_latency'] == (0 if write_fast else 2)
            shadow[addr] = data
            if owner['trans'] == '10':
                first = [cache[s, owner[p+'_accept']] for s, p in enumerate(('a', 'b'))]
                assert all(int(c['bus_addr'], 16) == addr and c['sel_writeback'] == '1' and
                           int(c['cache_rw'], 2) & 1 for c in first)
                assert all(c['cmo'] == first[0]['cmo'] for c in first)
                if first[0]['cmo'] == '0':
                    assert all(c['line_dirty'] == '1' for c in first)
                else:
                    assert int(first[0]['cmo'], 16) == 2
                victims.append({'address': hex(addr), 'kind': 'eviction' if first[0]['cmo'] == '0' else 'cbo.clean',
                                'a_cycle': owner['a_accept'], 'b_cycle': owner['b_accept'],
                                'owner': owner['owner'], 'a_victim': first[0]['victim'],
                                'b_victim': first[1]['victim']})
        assert len(victims) == 8 and sum(v['kind'] == 'eviction' for v in victims) == 2
        actual = {int(r['addr'], 16): int(r['data'], 16) for r in read_csv(runtime / 'actual-ram.csv')}
        assert shadow == expected == actual
        write_csv(output / 'ram-bytes.csv', [
            {'addr': hex(addr+offset), 'expected': (word >> (8*offset)) & 255,
             'actual': (actual[addr] >> (8*offset)) & 255}
            for addr, word in expected.items() for offset in range(8)])
    else:
        assert real['ram_writes'] == 0 and real['uart_writes'] == 37
    write_csv(output / 'owner-ledger.csv', owners)
    write_csv(output / 'burst-latency.csv', bursts)
    write_csv(output / 'stalls.csv', stalls)
    dump(output / 'summary.json', {
        'status': 'PASS', 'roi': COMMON, 'cycles': end, 'read_fast': read_fast, 'write_fast': write_fast,
        'cores': core_stats, 'bus_metrics': buses, 'guard': guard, 'dirty_bursts': victims,
        'latency_histograms': {bus: {key: latency_histogram(bursts, bus, wr)
                                    for key, wr in [('read', 0), ('write', 1)]} for bus in buses},
        'write_response': stats([o['response_latency'] for o in owners if o['write']]),
        'physical_ram_writes': real['ram_writes'], 'uart_writes': real['uart_writes'],
        'ram_bytes_checked': RAM_SIZE if dirty else 0, 'unauthorized': 0, 'duplicates': 0,
        'F2b': 'NOT_MET', 'full_F2_acceptance_complete': False,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--mode', choices=['00', '10', '01', '11'], required=True)
    parser.add_argument('--hello', action='store_true')
    args = parser.parse_args()
    replay(args.runtime, args.output, read_fast=args.mode[0]=='1', write_fast=args.mode[1]=='1', dirty=not args.hello)


if __name__ == '__main__':
    main()

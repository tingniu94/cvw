"""Independently reconstruct AHB owners from pre-edge pins and authorization events."""
import argparse
import csv
import json
from itertools import groupby
from pathlib import Path

NORMAL = {
    'single': 1, 'zero': 8, 'back_to_back': 16, 'read_single': 9, 'read_write_read': 24,
    'a_early': 8, 'b_early': 8, 'busy': 8, 'waits': 8, 'address_wait': 8,
    'middle_skew_a': 8, 'middle_skew_b': 8, 'non_ram': 8, 'post_reset_clean': 8,
}
FAULTS = {
    'first_mismatch': (0, 1 << 4), 'middle_mismatch': (4, 1),
    'last_mismatch': (7, 2), 'write_mismatch': (4, 1 << 8), 'data_mismatch': (4, 1 << 7),
    'validator_reject': (4, 0), 'error': (4, 0),
}
BOUNDARY_NORMAL = {
    'single_read_burst': 9, 'burst_single_write': 9, 'burst_mmio_read': 9,
    'boundary_1k_legal': 16, 'consecutive_wait_busy': 8, 'seeded_wait_skew': 16,
}
BOUNDARY_FAULTS = {
    'boundary_1k_reject': (0, 0), 'boundary_next_mismatch': (8, 1 << 4),
    'wait_next_mismatch': (4, 1), 'error_first_wait': (1, 0), 'error_last_wait': (8, 0),
}
WRITE_NORMAL = {
    'write_single': 1, 'write_zero': 8, 'write_waits': 8, 'write_back_to_back': 16,
    'write_single_read': 2, 'read_single_write': 2, 'write_read_bursts': 16,
    'write_mmio': 1, 'write_a_early': 8, 'write_b_early': 8,
    'write_first_wait': 8, 'write_credit_fallback': 1, 'write_ram_mmio': 2, 'write_mmio_ram': 2, 'write_metadata': 1,
}
WRITE_FAULTS = {
    'write_address_mismatch': (4, 1), 'write_control_mismatch': (4, 16), 'write_error': (4, 0),
}
WRITE_RESET = {'write_reset_address': (1, 0, 0, 0), 'write_reset_data': (1, 1, 0, 0), 'write_reset_response': (1, 1, 1, 0)}
ERROR_CASES = {'write_error', 'error', 'error_first_wait', 'error_last_wait'}
BUS_FIELDS = {
    'a': ('aa', 'at', 'aburst', 'aw', 'asize', 'aprot', 'alock'),
    'b': ('ba', 'bt', 'bburst', 'bw', 'bsize', 'bprot', 'block'),
    'm': ('ma', 'mt', 'mburst', 'mw', 'msize', 'mprot', 'mlock'),
}


def flag(row, field):
    return row[field] == '1'


def pins(row, side):
    addr, trans, burst, write, size, prot, lock = (row[key] for key in BUS_FIELDS[side])
    return int(addr, 16), int(trans, 2), int(burst, 16), int(write), int(size, 16), int(prot, 16), int(lock)


def replay_case(name, rows, memory, write_fast=False):
    upstream = {'a': [], 'b': []}
    pending = {'a': None, 'b': None}
    downstream, authorizations, timeline = [], [], []
    data_owner = None
    burst_left = 0
    expected_addr = None
    stalled = None
    upstream_stalled = {'a': None, 'b': None}
    writes = overlap = errors = boundary_overlap = 0
    for row in rows:
        if not flag(row, 'resetn'):
            continue
        cycle = int(row['cycle'])
        master = pins(row, 'm')
        bus = (*master, row['mwd'], row['ms'])
        if stalled is not None:
            assert stalled == bus, (name, cycle, 'changed across stall')
        stalled = bus if not flag(row, 'mr') and not flag(row, 'me') else None
        complete = data_owner is not None and flag(row, 'mr')
        accept = master[1] >= 2 and flag(row, 'mr')
        assert flag(row, 'accept') == accept and flag(row, 'complete') == complete, (name, cycle)
        assert flag(row, 'slave_pending') == (data_owner is not None)
        assert int(row['completed']) <= int(row['accepted']) <= 8
        assert flag(row, 'dp') == (data_owner is not None)
        data_index = data_owner['ordinal'] if data_owner is not None else None
        if data_owner is not None:
            assert int(row['owner']) == data_index
        if data_owner is not None and data_owner['pins'][3]:
            ram = 0x80000000 <= data_owner['pins'][0] < 0x88000000
            expected_fast = write_fast and ram and complete and not flag(row, 'me') and name not in (
                'write_credit_fallback', 'write_reset_response')
            assert flag(row, 'release') == expected_fast, (name, cycle)
            if expected_fast:
                assert flag(row, 'ac') and flag(row, 'bc') and not accept and not flag(row, 'auth')
        if complete:
            data_owner.update(complete=cycle, response=row['md'], error=flag(row, 'me'))
            addr, _, _, write, *_ = data_owner['pins']
            index = (addr >> 3) & 255
            assert flag(row, 'write_effect') == (bool(write) and not flag(row, 'me'))
            assert int(row['md'], 16) == memory[index]
            if write:
                assert (int(row['mwd'], 16), int(row['ms'], 16)) == data_owner['write_payload']
                if not flag(row, 'me'):
                    mask = sum(255 << (8 * lane) for lane in range(8) if int(row['ms'], 16) & (1 << lane))
                    memory[index] = (memory[index] & ~mask) | (int(row['mwd'], 16) & mask)
                    writes += 1
            errors += int(flag(row, 'me'))
            data_owner = None
        else:
            assert not flag(row, 'write_effect')
        for side in ('a', 'b'):
            previous = pending[side]
            ready = flag(row, side + 'r')
            controls = pins(row, side)
            if upstream_stalled[side] is not None:
                assert controls == upstream_stalled[side], (name, cycle, side, 'changed valid stalled address')
            upstream_stalled[side] = (
                controls if not ready and not flag(row, side + 'e') and controls[1] >= 2 else None
            )
            assert flag(row, side + 'c') == (previous is not None and ready)
            if previous is not None and previous['pins'][3]:
                payload = int(row[side + 'wd'], 16), int(row[side + 's'], 16)
                assert previous.setdefault('write_payload', payload) == payload
            if not ready:
                continue
            if previous is not None:
                real = downstream[previous['ordinal']]
                assert 'complete' in real and real['complete'] <= cycle
                assert flag(row, side + 'e') == real['error']
                if not previous['pins'][3]:
                    assert row[side + 'd'] == real['response']
                previous['complete'] = cycle
            pending[side] = None
            if controls[1] >= 2:
                item = {'ordinal': len(upstream[side]), 'pins': controls, 'accept': cycle}
                upstream[side].append(item)
                pending[side] = item
        if flag(row, 'auth'):
            assert not flag(row, 'fault')
            ordinal = len(authorizations)
            earlier, peer = upstream['a'][ordinal], upstream['b'][ordinal]
            assert earlier['pins'] == peer['pins'], (name, cycle, 'authorized different metadata')
            if earlier['pins'][3]:
                assert earlier['write_payload'] == peer['write_payload']
            authorizations.append(cycle)
        if accept:
            ordinal = len(downstream)
            assert ordinal < len(authorizations) and data_owner is None
            a, b = upstream['a'][ordinal], upstream['b'][ordinal]
            assert master == a['pins'] == b['pins']
            addr, trans, burst, write, size, *_ = master
            assert trans == (3 if burst_left else 2)
            if burst_left:
                assert addr == expected_addr and burst == 5
                burst_left -= 1
            elif burst == 5:
                assert addr >> 10 == (addr + (8 << size) - 1) >> 10
                burst_left = 7
            expected_addr = addr + (1 << size) if burst_left else None
            direct = row.get('direct') == '1'
            tag = 'next' if flag(row, 'fast') or direct else 'owner'
            assert int(row[tag]) == ordinal
            if flag(row, 'fast'):
                assert complete and flag(row, 'match') and flag(row, 'release')
                assert not write and a['accept'] == b['accept'] == authorizations[ordinal] == cycle
                assert data_index + 1 == ordinal
            elif direct:
                assert not complete and not write and trans == 2 and size == 3 and burst == 5
                assert addr % 64 == 0 and 0x80000000 <= addr <= 0x87ffffc0
                assert a['accept'] == b['accept'] == authorizations[ordinal] == cycle
                assert flag(row, 'registered_match') and not flag(row, 'pair')
            else:
                assert authorizations[ordinal] < cycle
            data_owner = {'ordinal': ordinal, 'pins': master, 'authorize': authorizations[ordinal], 'accept': cycle}
            if write:
                payload = int(row['mwd'], 16), int(row['ms'], 16)
                assert payload == a['write_payload'] == b['write_payload']
                data_owner['write_payload'] = payload
            downstream.append(data_owner)
        overlap += int(accept and complete)
        boundary_overlap += int(accept and complete and master[1] == 2)
        timeline.append({**row, 'address_owner': len(downstream)-1 if accept else '', 'data_owner': data_index})
    stats = {'authorized': len(authorizations), 'accepted': len(downstream),
             'completed': sum('complete' in beat for beat in downstream), 'overlap': overlap,
             'writes': writes, 'errors': errors, 'boundary_overlap': boundary_overlap, 'up_accept': [len(upstream[s]) for s in ('a', 'b')],
             'up_complete': [sum('complete' in beat for beat in upstream[s]) for s in ('a', 'b')]}
    normal, faults = NORMAL | BOUNDARY_NORMAL | WRITE_NORMAL, FAULTS | BOUNDARY_FAULTS | WRITE_FAULTS
    if name in normal:
        count = normal[name]
        assert not any(flag(r, 'fault') for r in rows)
        assert stats['authorized'] == stats['accepted'] == stats['completed'] == count
        assert stats['up_accept'] == stats['up_complete'] == [count, count]
    elif name in faults:
        count, reason = faults[name]
        assert stats['accepted'] == stats['completed'] == count
        assert stats['up_complete'] == [count, count]
        assert len(authorizations) == count
        assert any(flag(r, 'fault') and int(r['reason'], 16) == reason for r in rows)
        if name in ERROR_CASES:
            for signal in ('me', 'ae', 'be'):
                ready = {'me': 'mr', 'ae': 'ar', 'be': 'br'}[signal]
                response = [r[ready] for r in rows if flag(r, signal)]
                assert response == ['0', '1'], (signal, response)
            assert errors == 1
        if name in ('validator_reject', 'boundary_1k_reject'):
            assert any(int(r['gate'], 16) & 1 for r in rows)
    else:
        auth, addr, data, delivered = {
            'reset_address': (1, int(any(r.get('direct') == '1' for r in rows)), 0, 0), 'reset_data': (1, 1, 0, 0),
            'reset_response': (1, 1, 1, 0), 'reset_overlap': (2, 2, 1, 1),
            **WRITE_RESET,
        }[name]
        assert (stats['authorized'], stats['accepted'], stats['completed'], stats['up_complete']) == (
            auth, addr, data, [delivered, delivered]), (name, stats)
        assert any(not flag(r, 'resetn') and int(r['accepted']) == int(r['completed']) == 0 for r in rows)
    for row in rows:
        if not flag(row, 'resetn'):
            assert not any(flag(row, x) for x in ('accept', 'complete', 'auth', 'ac', 'bc', 'ap', 'dp', 'response'))
    if name in BOUNDARY_NORMAL or name in BOUNDARY_FAULTS:
        stats['wait_cycles_by_owner'] = [
            beat['complete'] - beat['accept'] - 1 for beat in downstream
        ]
        stats['boundaries'] = []
        for index in range(1, len(downstream)):
            old, beat = downstream[index - 1], downstream[index]
            if beat['pins'][1] == 2:
                stats['boundaries'].append({
                    'new_owner': beat['ordinal'], 'new_address': hex(beat['pins'][0]),
                    'new_accept': beat['accept'], 'old_complete': old['complete'],
                    'downstream_gap': beat['accept'] - old['complete'],
                    'upstream_gap': [upstream[s][beat['ordinal']]['accept'] -
                                     upstream[s][old['ordinal']]['complete'] for s in ('a', 'b')],
                })
    if name in faults:
        detection = next(r for r in rows if flag(r, 'fault'))
        stats['fault'] = {
            'first_fault_cycle': int(detection['cycle']),
            'compare_reason': detection['reason'], 'gate_fault': detection['gate'],
            'observed_write_effects': writes,
            'rejected_upstream_owners': {s: upstream[s][count:] for s in ('a', 'b')},
            'slave_error_low_ready_cycles': [int(r['cycle']) for r in rows
                                             if flag(r, 'me') and not flag(r, 'mr')],
        }
    if name == 'zero':
        stats['address_edges'] = [beat['accept'] for beat in downstream]
        stats['downstream_latency'] = downstream[-1]['complete'] - downstream[0]['accept']
        stats['core_facing_latency'] = [upstream[s][-1]['complete'] - upstream[s][0]['accept'] for s in ('a', 'b')]
    return stats, {'upstream': upstream, 'downstream': downstream}, timeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--optimized', action='store_true')
    parser.add_argument('--boundary-tests', action='store_true')
    parser.add_argument('--write-tests', action='store_true')
    parser.add_argument('--write-fast', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    out = args.output or args.run / 'replay'
    out.mkdir()
    memory = [0xfeed0000 + idx for idx in range(256)]
    summaries, ledgers, selected = {}, {}, {}
    with (args.run / 'read-pipeline.csv').open() as stream:
        for name, group in groupby(csv.DictReader(stream), lambda row: row['case']):
            rows = list(group)
            if not name:
                continue
            summaries[name], ledgers[name], timeline = replay_case(name, rows, memory, args.write_fast)
            if name in ('zero', 'waits', 'middle_mismatch') or name in BOUNDARY_NORMAL or name in BOUNDARY_FAULTS or name.startswith('write_'):
                selected[name] = timeline
    expected = NORMAL.keys() | FAULTS.keys() | {'reset_address', 'reset_data', 'reset_response'}
    if args.boundary_tests:
        expected |= BOUNDARY_NORMAL.keys() | BOUNDARY_FAULTS.keys()
        assert summaries['burst_single_write']['writes'] == 1
        assert summaries['burst_mmio_read']['writes'] == 0
        seed = 0x73b1a840
        rng, waits = seed, []
        for _ in range(16):
            rng = (rng * 1664525 + 1013904223) & 0xffffffff
            waits.append((rng >> 28) % 6)
        assert summaries['seeded_wait_skew']['wait_cycles_by_owner'] == waits
        summaries['seeded_wait_skew']['seed'] = hex(seed)
        assert summaries['consecutive_wait_busy']['wait_cycles_by_owner'] == [1, 2, 3, 4] * 2
        assert any(flag(r, 'dp') and not flag(r, 'mr') and r['mt'] == '01'
                   for r in selected['consecutive_wait_busy'])
        assert any(flag(r, 'dp') and not flag(r, 'mr') and r['aa'] != r['ba']
                   for r in selected['wait_next_mismatch'])
        assert all(case['boundary_overlap'] == 0 for case in summaries.values())
        if args.optimized:
            assert any(flag(r, 'complete') and flag(r, 'ac') and flag(r, 'bc')
                       and pins(r, 'a')[1] == 2 and pins(r, 'b')[1] == 2
                       and int(r['owner']) == 7 and not flag(r, 'accept') and not flag(r, 'match')
                       for r in selected['boundary_next_mismatch'])
    if args.write_tests:
        expected |= WRITE_NORMAL.keys() | WRITE_FAULTS.keys() | WRITE_RESET.keys()
        extension = {'write_first_wait', 'write_credit_fallback', 'write_ram_mmio', 'write_mmio_ram', 'write_metadata', 'write_reset_address'}
        if not summaries.keys() & (extension - {'write_first_wait'}):
            expected -= extension
        elif 'write_first_wait' in summaries:
            samples = selected['write_first_wait']
            assert sum(not flag(r, 'mr') and flag(r, 'dp') for r in samples) == 9
        else:
            expected.remove('write_first_wait')
        for name in WRITE_NORMAL.keys() & summaries.keys():
            assert summaries[name]['writes'] == (1 if name in ('write_single_read', 'read_single_write') else
                                                  8 if name == 'write_read_bursts' else WRITE_NORMAL[name])
        assert summaries['write_error']['writes'] == 3
        assert summaries['write_reset_data']['writes'] == 0
        assert summaries['write_reset_response']['writes'] == 1
    if args.write_fast:
        assert any(flag(r, 'ac') and flag(r, 'bc') and flag(r, 'complete') and flag(r, 'release')
                   and pins(r, 'a')[0] != pins(r, 'b')[0] for r in selected['write_address_mismatch'])
    assert summaries.keys() == expected | ({'reset_overlap'} if args.optimized else set())
    zero = summaries['zero']
    assert zero['overlap'] == (7 if args.optimized else 0)
    if args.optimized:
        assert zero['downstream_latency'] == 8
        assert zero['address_edges'] == list(range(zero['address_edges'][0], zero['address_edges'][0]+8))
        assert summaries['back_to_back']['overlap'] == 14
        assert summaries['non_ram']['overlap'] == 0
        assert any(flag(r, 'ac') and flag(r, 'bc') and flag(r, 'complete') and
                   not flag(r, 'match') and pins(r, 'a')[0] != pins(r, 'b')[0]
                   for r in selected['middle_mismatch'])
    assert summaries['read_write_read']['writes'] == 8
    assert summaries['write_mismatch']['writes'] == summaries['data_mismatch']['writes'] == 4
    for name, timeline in selected.items():
        with (out / (name + '-edges.csv')).open('x') as stream:
            writer = csv.DictWriter(stream, fieldnames=timeline[0])
            writer.writeheader()
            writer.writerows(timeline)
    for name, contents in [('summary', {'status': 'PASS', 'optimized': args.optimized, 'write_fast': args.write_fast,
                                       'unauthorized_accepts': 0, 'unauthorized_write_effects': 0,
                                       'cases': summaries}), ('owner-ledger', ledgers)]:
        (out / (name + '.json')).write_text(json.dumps(contents, indent=2) + '\n')


if __name__ == '__main__':
    main()

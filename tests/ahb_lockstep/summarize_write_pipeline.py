"""Derive Write stage timing from independently replayed Owners and Edge CSVs."""
import argparse
import csv
import json
from pathlib import Path


def summarize(run):
    replay = run / 'replay'
    independent = json.loads((replay / 'summary.json').read_text())
    optimized_write = independent.get('write_fast', False)
    ledgers = json.loads((replay / 'owner-ledger.json').read_text())
    cases = {}
    for name, ledger in ledgers.items():
        if not name.startswith('write_') and name not in ('read_single_write', 'read_write_read'):
            continue
        with (run / 'read-pipeline.csv').open() as stream:
            rows = [r for r in csv.DictReader(stream) if r['case'] == name and r['resetn'] == '1']
        edges = {int(r['cycle']): r for r in rows}
        case = independent['cases'][name]
        writes = []
        bursts = []
        down = ledger['downstream']
        for d in down:
            if not d['pins'][3]:
                continue
            i, auth, accept = (d[key] for key in ('ordinal', 'authorize', 'accept'))
            upstream = [ledger['upstream'][side][i] for side in ('a', 'b')]
            up_addr = [u['accept'] for u in upstream]
            pair = max(up_addr) + 2
            assert edges[pair]['pair'] == '1'
            assert edges[auth]['registered_match'] == '1'
            assert auth >= pair + 1 and accept >= auth + 1
            entry = {
                'owner': i, 'address': hex(d['pins'][0]), 'upstream_address_accept': up_addr,
                'first_valid_write_data_edge': [cycle + 1 for cycle in up_addr],
                'ingress_capture_edge': [cycle + 1 for cycle in up_addr],
                'payload': d['write_payload'], 'pair': pair, 'registered_match': auth,
                'authorization': auth, 'downstream_accept': accept, 'downstream_complete': d.get('complete'),
                'upstream_complete': [u.get('complete') for u in upstream],
            }
            for side, cycle in zip(('a', 'b'), up_addr):
                assert edges[cycle + 2][side + '_offer'] == '1'
            if 'complete' in d:
                completion = d['complete']
                entry['response_capture'] = completion + 1 if completion + 1 in edges and (
                    edges[completion + 1]['a_capture'] == edges[completion + 1]['b_capture'] == '1') else None
                entry['data_wait'] = completion - accept - 1 - int(d['error'])
                entry['error_low_ready_cycles'] = int(d['error'])
                entry['effect'] = edges[completion]['write_effect'] == '1'
                entry['response_distribution'] = [u['complete'] - completion if 'complete' in u else None
                                                  for u in upstream]
            if i and down[i - 1]['pins'][3]:
                old_complete = down[i - 1]['complete']
                assert old_complete <= min(up_addr) < pair < auth < accept
                if not optimized_write:
                    assert old_complete < min(up_addr)
                entry['previous_write_complete'] = old_complete
            writes.append(entry)
            if d['pins'][1:3] == [2, 5] and i + 7 < len(down) and 'complete' in down[i + 7]:
                last = down[i + 7]
                bursts.append({
                    'first_owner': i, 'downstream_latency': last['complete'] - accept,
                    'core_facing_latency': [ledger['upstream'][side][i + 7]['complete'] - up_addr[j]
                                            for j, side in enumerate(('a', 'b'))],
                })
        cases[name] = {
            'bus_metrics': case, 'bursts': bursts, 'write_ledger': writes,
            'busy_cycles': sum(r['mt'] == '01' for r in rows),
            'address_wait': sum(r['mr'] == '0' and int(r['mt'], 2) >= 2 for r in rows),
            'ram_write_effects': sum(w.get('effect', False) and 0x80000000 <= int(w['address'], 16) < 0x88000000
                                     for w in writes),
            'mmio_model_write_effects': sum(w.get('effect', False) and w['address'] == '0x10000000' for w in writes),
            'single_latency': {'downstream': writes[0]['downstream_complete'] - writes[0]['downstream_accept'],
                               'core_facing': [writes[0]['upstream_complete'][i] - writes[0]['upstream_address_accept'][i]
                                               for i in range(2)]} if name == 'write_single' else None,
        }
    zero = cases['write_zero']
    assert zero['bus_metrics']['overlap'] == 0 and zero['ram_write_effects'] == 8
    delay = 0 if optimized_write else 2
    assert all(w['response_distribution'] == [delay, delay] for w in zero['write_ledger'])
    assert zero['bursts'] == [{'first_owner': 0, 'downstream_latency': 36 if optimized_write else 50,
                               'core_facing_latency': [40 if optimized_write else 56]*2}]
    if optimized_write:
        for name in ('write_credit_fallback', 'write_mmio'):
            assert cases[name]['write_ledger'][0]['response_distribution'] == [2, 2]
        for name, expected in [('write_ram_mmio', [[0, 0], [2, 2]]), ('write_mmio_ram', [[2, 2], [0, 0]])]:
            assert [w['response_distribution'] for w in cases[name]['write_ledger']] == expected
    assert cases['write_mmio']['mmio_model_write_effects'] == 1
    return {'status': 'PASS', 'optimized_read_enabled': independent['optimized'], 'optimized_write_enabled': optimized_write,
            'full_F2_acceptance_complete': False, 'F2b': 'NOT_MET', 'cases': cases}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    print(json.dumps(summarize(parser.parse_args().run), indent=2))

"""Validate selected real CPU waveforms against FST-derived VCD and render SVG."""
import argparse
from html import escape
from pathlib import Path

from summarize_3g3 import read_csv

TOP = 'testbench.dut.'
GUARD = TOP + 'lockstep_guard.'
RAM = TOP + 'uncoregen.uncore.ram.ram.'
CACHE = 'lsu.bus.dcache.dcache.'
SIGNALS = {
    'A SetDirty': TOP+'core.'+CACHE+'SetDirty',
    'B SetDirty': TOP+'core_b.'+CACHE+'SetDirty',
    'A Store Address': TOP+'core.lsu.IEUAdrM',
    'A VictimWay': TOP+'core.'+CACHE+'VictimWay',
    'A LineDirty': TOP+'core.'+CACHE+'LineDirty',
    'A SelWriteback': TOP+'core.'+CACHE+'SelWriteback',
    'A CacheBusRW': TOP+'core.lsu.bus.dcache.CacheBusRW',
    'A HADDR': TOP+'A_HADDR', 'B HADDR': TOP+'B_HADDR',
    'A HTRANS': TOP+'A_HTRANS', 'B HTRANS': TOP+'B_HTRANS',
    'A HBURST': TOP+'A_HBURST', 'B HBURST': TOP+'B_HBURST',
    'A HREADY': TOP+'A_HREADY', 'B HREADY': TOP+'B_HREADY',
    'A HWDATA': TOP+'A_HWDATA', 'B HWDATA': TOP+'B_HWDATA',
    'M HADDR': GUARD+'M_HADDR', 'M HTRANS': GUARD+'M_HTRANS',
    'M HREADY': GUARD+'M_HREADY', 'M HRESP': GUARD+'M_HRESP',
    'M HWDATA': GUARD+'M_HWDATA', 'M HWSTRB': GUARD+'M_HWSTRB',
    'Registered MATCH': GUARD+'match_valid', 'Authorization': GUARD+'authorized_dispatch',
    'Address Accept': GUARD+'down_accept', 'Data Complete': GUARD+'down_complete',
    'A Complete': GUARD+'A_complete', 'B Complete': GUARD+'B_complete',
    'Data Owner': GUARD+'owner_seq', 'Write Fast Response': GUARD+'output_backend.write_fast_release',
    'RAM memwriteD': RAM+'memwriteD', 'RAM HADDRD': RAM+'HADDRD',
}


def read_wave(path, wanted):
    scopes, signals, widths, values, result = [], {}, {}, {}, {}
    tick = None
    needed = set(SIGNALS.values())
    with path.open() as stream:
        for line in stream:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == '$scope':
                scopes.append(parts[2])
            elif parts[0] == '$upscope':
                scopes.pop()
            elif parts[0] == '$var':
                name = '.'.join([*scopes, parts[4]])
                if name in needed:
                    signals[name], widths[name] = parts[3], int(parts[2])
            elif parts[0] == '$enddefinitions':
                break
        assert signals.keys() == needed, needed-signals.keys()
        codes = set(signals.values())
        for line in stream:
            line = line.strip()
            if line.startswith('#'):
                tick = int(line[1:])
                if tick in wanted:
                    result[tick] = {k: values.get(signals[v]) for k, v in SIGNALS.items()}
            elif line.startswith('b'):
                bits, code = line[1:].split()
                if code in codes and all(b in '01' for b in bits):
                    values[code] = int(bits, 2)
            elif line and line[0] in '01' and line[1:] in codes:
                values[line[1:]] = int(line[0])
    assert result.keys() == wanted
    return result, {k: widths[v] for k,v in SIGNALS.items()}


def render(path, title, cycles, samples, widths):
    x0, col, y0, pitch = 230, 111, 68, 24
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{x0+col*len(cycles)+8}" height="{y0+pitch*len(SIGNALS)+10}">',
           '<rect width="100%" height="100%" fill="#111923"/>',
           '<g font-family="monospace" font-size="12" fill="#e9f0f4">',
           f'<text x="14" y="23" font-size="17">{escape(title)}</text>',
           '<text x="14" y="44">FST pre-edge samples. Green = physical RAM write.</text>']
    for j,c in enumerate(cycles):
        x=x0+j*col
        fill='#225148' if samples[c]['RAM memwriteD'] else '#1b2735'
        svg.extend([f'<rect x="{x}" y="52" width="{col-1}" height="{pitch*len(SIGNALS)+18}" fill="{fill}"/>',
                    f'<text x="{x+4}" y="64">{c}</text>'])
    for i,key in enumerate(SIGNALS):
        y=y0+i*pitch
        svg.append(f'<text x="14" y="{y+13}">{escape(key)}</text>')
        for j,c in enumerate(cycles):
            x=x0+j*col
            v=samples[c][key]
            if widths[key] == 1 and v is not None:
                level=y+(4 if v else 17)
                svg.append(f'<path d="M{x+4} {level}H{x+col-5}" stroke="#8bd9ff" stroke-width="2"/>')
            else:
                label = '-' if v is None else f'{v:x}'
                svg.append(f'<text x="{x+4}" y="{y+13}" font-size="10">{label}</text>')
    svg.append('</g></svg>')
    path.write_text('\n'.join(svg)+'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('analysis', type=Path)
    parser.add_argument('vcd', type=Path)
    parser.add_argument('--wave-output', type=Path)
    args = parser.parse_args()
    output = args.wave_output or args.analysis
    if args.wave_output:
        output.mkdir()
    cpu = read_csv(args.runtime/'cpu-samples.csv')
    time = {int(r['cycle']): int(r['time_ps']) for r in cpu if r['core']=='0'}
    stores = [int(r['cycle']) for r in read_csv(args.runtime/'dirty.csv') if r['side']=='0' and
              r['retire']=='1' and r['set_dirty']=='1' and int(r['store_addr'],16)==0x80002000]
    writes = read_csv(args.runtime/'physical-writes.csv')
    a = [r for r in read_csv(args.analysis/'owner-ledger.csv') if r['write']=='1']
    first_store = stores[0]
    first = a[0]
    start = int(first['a_accept'])
    end = int(a[1]['a_complete'])
    windows = {'store-dirty': range(first_store-2,first_store+5),
               'victim-write-response': range(start-3,end+2),
               'full-writeback': range(start-2,int(a[7]['a_complete'])+2)}
    cycles = set().union(*windows.values(), (int(r['cycle']) for r in writes))
    values, widths = read_wave(args.vcd, {time[c] for c in cycles})
    samples = {c:values[time[c]] for c in cycles}
    for row in writes:
        sample = samples[int(row['cycle'])]
        assert sample['RAM memwriteD'] and sample['Data Complete']
        for name, field in [('RAM HADDRD','addr'), ('M HWDATA','data'), ('M HWSTRB','strb')]:
            assert sample[name] == int(row[field],16), (name,row)
        assert sample['Write Fast Response'] == int(row['fast_response'])
    assert samples[first_store]['A SetDirty'] == samples[first_store]['B SetDirty'] == 1
    for name,window in windows.items():
        render(output/(name+'.svg'), '3H-3 '+name+' / cycle', window, samples, widths)
    print(f'FST_REPLAY_PASS physical_writes={len(writes)}')


if __name__ == '__main__':
    main()

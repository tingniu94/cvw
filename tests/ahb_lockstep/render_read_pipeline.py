"""Check replay edges against the FST-derived VCD and draw measured signal traces."""
import argparse
import csv
from html import escape
from pathlib import Path

# (CSV column, signal, radix); all values are samples before the rising edge.
PINS = [('aa', 'A_HADDR', 16), ('at', 'A_HTRANS', 2), ('aburst', 'A_HBURST', 16),
        ('aw', 'A_HWRITE', 2), ('aprot', 'A_HPROT', 16), ('ar', 'A_HREADY', 2), ('ad', 'A_HRDATA', 16), ('ae', 'A_HRESP', 2),
        ('ba', 'B_HADDR', 16), ('bt', 'B_HTRANS', 2), ('bburst', 'B_HBURST', 16),
        ('bw', 'B_HWRITE', 2), ('bprot', 'B_HPROT', 16), ('br', 'B_HREADY', 2), ('bd', 'B_HRDATA', 16), ('be', 'B_HRESP', 2),
        ('ma', 'M_HADDR', 16), ('mt', 'M_HTRANS', 2), ('mr', 'M_HREADY', 2),
        ('md', 'M_HRDATA', 16), ('me', 'M_HRESP', 2),
        ('owner', 'owner_seq', 10), ('next', 'pair_seq', 10),
        ('accepted', 'output_backend.context_accepted', 10),
        ('completed', 'output_backend.context_completed', 10),
        ('match', 'preview_match', 2), ('auth', 'authorized_dispatch', 2),
        ('accept', 'down_accept', 2), ('complete', 'down_complete', 2),
        ('release', 'fast_release', 2), ('fast', 'fast_accept', 2), ('fault', 'fault_valid', 2),
        ('ac', 'A_complete', 2), ('bc', 'B_complete', 2), ('reason', 'compare_fault_reason', 16)]


def pre_edges(path, rows):
    prefix = 'read_pipeline_tb.dut.'
    names = {prefix + signal for _, signal, _ in PINS}
    names.update(prefix + n for n in ('HCLK', 'ENABLE_READ_PIPELINE'))
    wanted = {int(row['time_ps']): row for row in rows}
    scope, codes, values = [], {}, {}
    before, timestamp = {}, None
    with path.open() as stream:
        for line in stream:
            words = line.split()
            if not words:
                continue
            token = words[0]
            if token == '$scope':
                scope.append(words[2])
            elif token == '$upscope':
                scope.pop()
            elif token == '$var':
                name = '.'.join(scope+[words[4]])
                if name in names:
                    codes[name] = words[3]
            elif token == '$enddefinitions':
                assert codes.keys() == names, names-codes.keys()
                break
        clock = codes[prefix+'HCLK']
        n = 0
        for line in stream:
            line = line.strip()
            if not line:
                continue
            if line.startswith('#'):
                if timestamp in wanted:
                    row = wanted[timestamp]
                    assert before[clock] == 0 and values[clock] == 1, timestamp
                    row['enabled'] = str(before[codes[prefix+'ENABLE_READ_PIPELINE']])
                    for column, signal, radix in PINS:
                        value = int(row[column], radix)
                        assert before[codes[prefix+signal]] == value, (timestamp, signal, value)
                    n += 1
                timestamp = int(line[1:])
                before = values.copy()
            elif line.startswith('b'):
                bits, code = line[1:].split()
                if all(bit in '01' for bit in bits):
                    values[code] = int(bits, 2)
            elif line[0] in '01':
                values[line[1:]] = int(line[0])
    assert n == len(rows)
    return n


def render(path, title, rows):
    columns = [('address_owner', 'Address Owner accepted', 10),
               ('data_owner', 'Data Owner in flight', 10),
               *PINS, ('enabled', 'ENABLE_READ_PIPELINE', 2)]
    start, step, top, pitch = 249, 120, 96, 24
    width, height = start+step*len(rows)+8, top+pitch*len(columns)+15
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
           '<rect width="100%" height="100%" fill="#111923"/>',
           '<g font-family="monospace" fill="#e9f0f4" font-size="12">',
           f'<text x="14" y="24" font-size="16">{escape(title)}</text>',
           '<text x="14" y="46">FST-verified pre-edge samples. Green = accept + complete.</text>']
    for index, row in enumerate(rows):
        x = start+index*step
        bg = '#215447' if row['accept'] == row['complete'] == '1' else '#192735'
        if row['mr'] == '0':
            bg = '#493725'
        svg.extend([f'<rect x="{x}" y="59" width="{step-1}" height="{height-64}" fill="{bg}"/>',
                    f'<text x="{x+8}" y="79">{row["cycle"]} / {row["time_ps"]} ps</text>'])
    for i, (column, label, radix) in enumerate(columns):
        y = top+i*pitch
        svg.append(f'<text x="14" y="{y+13}">{escape(label)}</text>')
        for index, row in enumerate(rows):
            x = start+index*step
            raw = row.get(column, '1')
            value = raw.lstrip('0') or '0'
            value = ('0x'+value) if radix == 16 else raw or '-'
            if radix == 2 and len(raw) == 1:
                high = y+(5 if raw == '1' else 17)
                svg.append(f'<path d="M{x+4} {high}H{x+step-4}" stroke="#8bd9ff" stroke-width="2"/>')
            else:
                svg.append(f'<text x="{x+5}" y="{y+13}">{escape(value)}</text>')
    svg.extend(['</g>', '</svg>'])
    path.write_text('\n'.join(svg)+'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--scenario', action='append')
    parser.add_argument('--stage', default='3H-1')
    parser.add_argument('--replay-dir', type=Path)
    parser.add_argument('--wave-output', type=Path)
    parser.add_argument('--write-signals', action='store_true')
    parser.add_argument('--full-write-burst', action='store_true')
    args = parser.parse_args()
    if args.write_signals:
        PINS.extend([
            ('awd', 'A_HWDATA', 16), ('bwd', 'B_HWDATA', 16), ('mwd', 'M_HWDATA', 16),
            ('as', 'A_HWSTRB', 16), ('bs', 'B_HWSTRB', 16), ('ms', 'M_HWSTRB', 16),
            ('a_offer', 'A_req_valid', 2), ('b_offer', 'B_req_valid', 2),
            ('registered_match', 'match_valid', 2),
            ('a_capture', 'A_rsp_capture', 2), ('b_capture', 'B_rsp_capture', 2),
        ])
    if args.wave_output:
        args.wave_output.mkdir()
    for scenario in args.scenario or ('zero', 'waits', 'middle_mismatch'):
        with ((args.replay_dir or args.run / 'replay') / (scenario+'-edges.csv')).open() as stream:
            rows = list(csv.DictReader(stream))
        pre_edges(args.run / 'read-pipeline.vcd', rows)
        if scenario == 'waits':
            # Show the three-cycle middle stall, its release, and the next accept.
            index = next(i for i, row in enumerate(rows) if row['mr'] == '0' and row['owner'] == '3')
            rows = rows[index-2:index+9]
        elif scenario == 'middle_mismatch':
            index = next(i for i, row in enumerate(rows) if row['complete'] == '1' and
                         row['ac'] == '1' and row['aa'] != row['ba'])
            rows = rows[index-3:index+5]
        if scenario == 'write_zero' and not args.full_write_burst:
            first = next(i for i, row in enumerate(rows) if row['ar'] == '1' and row['at'] == '10')
            rows = rows[first:first+15]
        render((args.wave_output or args.run) / (scenario+'.svg'), 'Step '+args.stage+' / '+scenario, rows)
        print(scenario, len(rows), 'displayed rising edges')


if __name__ == '__main__':
    main()

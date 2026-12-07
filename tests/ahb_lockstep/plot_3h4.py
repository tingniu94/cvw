"""Export formal performance tables and presentation SVGs from independent replay."""
import argparse
import csv
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

from replay_3h4 import DOWN
from run_3h4 import MODES
from summarize_3g3 import dump, write_csv

COLORS = ('#475569', '#b45309', '#0369a1', '#7e22ce', '#047857')


def render(path, title, unit, panels, *, digits=0, palette=COLORS):
    """Draw labeled horizontal bars with a common signed scale across panels."""
    values = [value for _, rows in panels for _, value, _ in rows if value is not None]
    lo, hi = min(0, *values), max(0, *values)
    magnitude = max(abs(lo), abs(hi), .01)
    increment = 10 ** math.floor(math.log10(magnitude))
    step = increment / 2 if magnitude < 3 * increment else increment
    lo, hi = math.floor(lo / step) * step, math.ceil(hi / step) * step
    width, left, right = 1040, 228, 920
    height = 92 + sum(42 + 26 * len(rows) for _, rows in panels)

    def x(value):
        return left + (value - lo) / (hi - lo) * (right - left)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
             '<g font-family="system-ui, sans-serif" fill="#14263c">']

    def label(px, py, value, size, *, bold=False, align='start'):
        weight = '700' if bold else '400'
        parts.append(f'<text x="{px:.2f}" y="{py}" font-size="{size}" '
                     f'font-weight="{weight}" text-anchor="{align}">{escape(str(value))}</text>')

    label(32, 43, title, 27, bold=True)
    label(32, 69, f'{unit} • 3G-3 common ROI • verified simulation', 15)
    y = 126
    for header, rows in panels:
        label(32, y - 16, header, 18, bold=True)
        for tick in range(round(lo / step), round(hi / step) + 1):
            px = x(tick * step)
            parts.append(f'<line x1="{px:.2f}" x2="{px:.2f}" y1="{y-13}" '
                         f'y2="{y+26*len(rows)-10}" stroke="{ "#73839a" if tick == 0 else "#dce4ed"}"/>')
            label(px, y+26*len(rows)+5, f'{tick * step:g}', 11, align='middle')
        for name, value, color in rows:
            label(32, y+5, name, 14)
            if value is None:
                label(left+8, y+5, 'N/A', 13)
            else:
                start, end = sorted((x(0), x(value)))
                parts.append(f'<rect x="{start:.2f}" y="{y-8}" width="{end-start:.2f}" '
                             f'height="16" fill="{palette[color]}" rx="2"/>')
                label(end+8 if value >= 0 else start-8, y+5, f'{value:,.{digits}f}', 13,
                      align='start' if value >= 0 else 'end')
            y += 26
        y += 42
    parts.extend(['</g>', '</svg>'])
    path.write_text('\n'.join(parts) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('comparison', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    workloads = json.loads(args.comparison.read_text())['workloads']
    output = args.output
    output.mkdir()
    effects, flat = {}, []
    for work, modes in workloads.items():
        s, l, r, w, o = (modes[m]['cycles'] for m in MODES)
        effects[work] = {'legacy_overhead_percent': (l-s)*100/s, 'optimized_overhead_percent': (o-s)*100/s,
                         'reduction_percent': (l-o)*100/l, 'speedup': l/o, 'read_saved_cycles': l-r,
                         'write_saved_cycles': l-w, 'combined_saved_cycles': l-o,
                         'interaction_saved_cycles': r+w-l-o}
        for mode in MODES:
            row = modes[mode]
            port = row['buses'].get(DOWN, row['buses'].get('single'))
            for index, core in enumerate(row['cores']):
                flat.append({'workload': work, 'mode': mode, 'core': 'AB'[index], 'cycles': row['cycles'],
                             'normalized_to_single': row['cycles']/s, 'retired': core['retired_instructions'],
                             'cpi': core['cpi'], **core['stalls'], 'uart_lsr_polls': row['uart_lsr_polls'],
                             'downstream_overlap': port['same_edge_completion_acceptance'],
                             'downstream_busy': port['busy_cycles'], 'address_wait': port['address_wait_cycles'],
                             'data_wait': port['data_wait_cycles'],
                             'peer_wait': row['guard']['pairing_wait_cycles'] if row['guard'] else None})
    write_csv(output / 'performance.csv', flat)
    dump(output / 'effects.json', effects)
    write_csv(output / 'effects.csv', [{'workload': work, **values} for work, values in effects.items()])

    def by_mode(metric):
        return [(work, [(mode, metric(modes, mode), i) for i, mode in enumerate(MODES)])
                for work, modes in workloads.items()]

    def draw(name, title, unit, panels, **kwargs):
        render(output / f'{name}.svg', title, unit, panels, **kwargs)

    draw('01-total-cycles', 'Total system cycles', 'Cycles', by_mode(lambda m, k: m[k]['cycles']))
    draw('02-normalized-cycles', 'Cycles normalized to Single-Core', 'Single = 1.00x',
         by_mode(lambda m, k: m[k]['cycles']/m['Single']['cycles']), digits=2)
    draw('03-cycle-overhead', 'Dual-Core cycle overhead vs Single-Core', '% of Single-Core cycles',
         [(w, [('Legacy 00', e['legacy_overhead_percent'], 1), ('Optimized 11', e['optimized_overhead_percent'], 4)])
          for w, e in effects.items()], digits=2)
    assert all(all(c['cpi'] == row['cores'][0]['cpi'] and c['stalls'] == row['cores'][0]['stalls']
                   for c in row['cores']) for modes in workloads.values() for row in modes.values())
    draw('04-cpi', 'Cycles per retired instruction', 'Cycles / instruction per core (A = B)',
         by_mode(lambda m, k: m[k]['cores'][0]['cpi']), digits=2)
    draw('05-pipeline-stall', 'Pipeline stall union', 'Cycles per core (A = B)',
         by_mode(lambda m, k: m[k]['cores'][0]['stalls']['pipeline_any']))
    burst_panels = []
    for work, modes in workloads.items():
        for access in ('read', 'write'):
            rows = []
            for i, mode in enumerate(MODES):
                b = modes[mode]['burst_metrics']
                if mode == 'Single':
                    rows.append((f'{mode} shared AHB', b['single'][access]['average'], i))
                else:
                    rows.extend([(f'{mode} downstream', b[DOWN][access]['average'], i),
                                 (f'{mode} A/B core-facing', b['A'][access]['average'], i)])
            if any(value is not None for _, value, _ in rows):
                burst_panels.append((f'{work} · {access}', rows))
    draw('06-incr8-latency', 'INCR8 burst latency', 'Mean cycles from first accepted address to final completion',
         burst_panels, digits=2)
    draw('07-overlap-busy', 'Downstream overlap and BUSY', 'Overlap edges / BUSY cycles',
         [(work, [(f'{mode} {label}',
                   row['buses'].get(DOWN, row['buses'].get('single'))[key], i)
                  for i, (mode, row) in enumerate(modes.items())
                  for label, key in (('Overlap', 'same_edge_completion_acceptance'), ('BUSY', 'busy_cycles'))])
          for work, modes in workloads.items()])
    draw('08-optimization-benefits', 'Independent read and write benefits', 'Cycles saved relative to 00',
         [(w, [('Read only 10', e['read_saved_cycles'], 2), ('Write only 01', e['write_saved_cycles'], 3),
               ('Both 11', e['combined_saved_cycles'], 4), ('Interaction', e['interaction_saved_cycles'], 0)])
          for w, e in effects.items()])
    dirty = workloads['Dirty Writeback']
    read = dirty['00']['burst_metrics']['A']['read']
    write = dirty['00']['burst_metrics']['A']['write']
    d = effects['Dirty Writeback']
    saving_r = read['count'] * (read['average'] - dirty['10']['burst_metrics']['A']['read']['average'])
    saving_w = write['count'] * (write['average'] - dirty['01']['burst_metrics']['A']['write']['average'])
    assert saving_r == d['read_saved_cycles'] and saving_w == d['write_saved_cycles']
    breakdown = {'read_cycles': saving_r, 'write_cycles': saving_w, 'combined_cycles': saving_r + saving_w}
    dump(output / 'dirty-breakdown.json', breakdown)
    draw('09-dirty-breakdown', 'Dirty Writeback cycle breakdown', 'Cycles saved relative to 00',
         [('Equal retirement and traffic in all five modes',
           [(f'{read["count"]} Read INCR8', saving_r, 2), (f'{write["count"]} Write INCR8', saving_w, 3),
            ('Combined', saving_r + saving_w, 4)])])
    with (output / 'performance.csv').open() as stream:
        assert len(list(csv.DictReader(stream))) == 27


if __name__ == '__main__':
    main()

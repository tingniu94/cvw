"""Compare native Force, physical AHB owners, RAM port and RAM dump."""
import argparse
import json
import math
import subprocess
import tempfile
from collections import deque
from pathlib import Path

from replay_dirty_writeback import RAM_BASE, RAM_SIZE, expected_words, replay
from run_3i1 import PRIOR
from summarize_3g3 import dump, read_csv, write_csv

PINS = ('addr','trans','burst','size','write')
FIELDS = {'HADDR': ('addr', 0x1), 'HWDATA': ('wdata', 0x80),
          'HWSTRB': ('strb', 0x100), 'HPROT': ('prot', 0x10)}


def stream(rows):
    owners = []
    pending = previous = None
    for r in rows:
        edge = int(r['cycle'])
        if previous and previous['ready']=='0' and int(previous['trans'],2)&2:
            assert all(previous[k]==r[k] for k in PINS), (previous,r)
        previous=r
        if pending is not None:
            if pending['write']=='1':
                data=(r['wdata'],r['strb'])
                assert pending.setdefault('payload',data)==data, (pending,r)
            if r['ready']=='1':
                assert r['resp']=='0'
                pending.update(completion=edge, rdata=r['rdata'])
                pending=None
        if r['ready']=='1' and int(r['trans'],2)&2:
            pending={**{k:r[k] for k in PINS}, 'accept':edge, 'owner':len(owners)}
            owners.append(pending)
    return owners


TB = 'testbench.'
DUT = TB+'dut.'
GUARD = DUT+'lockstep_guard.'
RAM = DUT+'uncoregen.uncore.ram.ram.'


def ports(*pins):
    return tuple(DUT+f'{side}_{pin}' for pin in pins for side in 'AB')


FULL_VIEW = (
    ('Clock / Reset', (DUT+'HCLK', DUT+'HRESETn', TB+'fi_test_reset')),
    ('Address / Control', ports('HADDR','HWRITE','HTRANS','HBURST','HSIZE','HPROT')),
    ('Data / Response', ports('HWDATA','HWSTRB','HRDATA','HREADY','HRESP')),
    ('Fault Injection', tuple(TB+pin for pin in ('fi_status','fi_value','fi_mask','fi_transaction'))
     + (GUARD+'owner_seq',)),
    ('Comparator / Authorization', tuple(GUARD+pin for pin in (
        'owner_seq','match_valid','match_ready','authorized_dispatch','preview_match',
        'fast_accept','fault_valid','compare_fault_reason','gate_fault','A_complete','B_complete'))),
    ('Downstream', tuple(GUARD+pin for pin in (
        'M_HADDR','M_HWRITE','M_HTRANS','M_HBURST','M_HWDATA','M_HWSTRB','M_HREADY',
        'down_accept','down_complete'))),
    ('Physical RAM Effect', tuple(RAM+pin for pin in ('memwriteD','HADDRD','RamAddr','HWDATA','HWSTRB'))),
)
MEETING_VIEW = (
    ('Clock', (DUT+'HCLK',)),
    ('Core A / B', ports('HADDR','HWRITE','HWDATA','HREADY')),
    ('Fault Injection', (TB+'fi_status',)),
    ('Detection / Dispatch', tuple(GUARD+pin for pin in (
        'fault_valid','compare_fault_reason','gate_fault','authorized_dispatch','down_accept','M_HTRANS'))),
    ('Physical RAM Effect', (RAM+'memwriteD',)),
)


def save_wave_views(path, found, integer_paths, force_hooks, start, stop, force_tick, detect_tick):
    bins = {'HTRANS','HBURST','M_HTRANS','M_HBURST','gate_fault','fi_status'}
    for name, groups in (('full',FULL_VIEW),('meeting',MEETING_VIEW)):
        if name=='full' and force_hooks:
            groups=tuple((title, signals+tuple(force_hooks) if title=='Fault Injection' else signals)
                         for title,signals in groups)
        # GTKWave 3.3 uses a 200-pixel frame at the default zoom base of 2.
        zoom=-math.log2(max(1,(stop-start)/5))
        markers=[detect_tick,force_tick,detect_tick]+[-1]*24
        lines=[f'[dumpfile] "{path.resolve() / "performance.fst"}"',
               f'[timestart] {start}', '[size] 1660 880', '[sst_width] 160',
               '[signals_width] 410', '[sst_expanded] 0',
               f'*{zoom:.6f} '+ ' '.join(map(str,markers))]
        for title, signals in groups:
            if title!='Clock':
                lines.extend(('@800200',f'-{title}'))
            for signal in signals:
                width=found[signal]
                short=signal.rsplit('.',1)[-1]
                lines.extend(('@28' if not width or short in bins else '@22', signal+('' if signal in integer_paths else width)))
            if title!='Clock':
                lines.extend(('@1000200',f'-{title}'))
        (path/f'native-fault-{name}.gtkw').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    old=path/'native-fault.gtkw'
    if not old.exists():
        old.write_text((path/'native-fault-full.gtkw').read_text(),encoding='utf-8')


def wave(path):
    requested={pin for _,pins in FULL_VIEW for pin in pins}
    requested.update((TB+'clk',))
    scope, found, codes, integer_paths = [], {}, {}, set()
    force_rows=read_csv(path/'force-ledger.csv')
    force=next((row for row in force_rows if row['event']=='FORCE'),None)
    checks={}
    if force:
        signal=f'testbench.dut.{force["target"]}_{force["signal"]}'
        for event, key, name in [('FORCE','post',signal),('DETECTED','reason',
                                  'testbench.dut.lockstep_guard.compare_fault_reason'),
                                 ('RELEASE_IN_RESET','post',signal)]:
            for row in force_rows:
                if row['event']==event:
                    checks[int(row['time_ps'])]=(name,int(row[key],16))
    detected=next((row for row in force_rows if row['event']=='DETECTED'),None)
    force_tick=int(force['time_ps']) if force else -1
    detect_tick=int(detected['time_ps']) if detected else -1
    with tempfile.TemporaryFile(mode='w+t') as vcd:
        subprocess.run(['fst2vcd','-f',str(path/'performance.fst')],stdout=vcd,check=True)
        vcd.seek(0)
        for line in vcd:
            parts=line.split()
            if not parts:
                continue
            if parts[0]=='$scope':
                scope.append(parts[2])
            elif parts[0]=='$upscope':
                scope.pop()
            elif parts[0]=='$var':
                key='.'.join([*scope,parts[4]])
                if key in requested or parts[4].endswith(('__VforceEn','__VforceVal')):
                    found[key]=parts[5] if parts[5].startswith('[') else ''
                    codes[key]=parts[3]
                    if parts[1] in ('integer','int','longint','shortint','byte'):
                        integer_paths.add(key)
            elif parts[0]=='$enddefinitions':
                break
        assert requested <= codes.keys(), sorted(requested-codes.keys())
        assert codes[TB+'clk']==codes[DUT+'HCLK']
        selected={codes[name] for name,_ in checks.values()}
        clock,reset=codes[DUT+'HCLK'],codes[DUT+'HRESETn']
        selected.update((clock,reset))
        state,observed={},{}
        rise_before,rise_after=deque(maxlen=4),[]
        tick=0
        for line in vcd:
            line=line.strip()
            if line.startswith('#'):
                new=int(line[1:])
                for sample,(name,_) in checks.items():
                    if tick<=sample<new:
                        observed[sample]=state[codes[name]]
                tick=new
            elif line[:1]=='b' or line[:1] in ('0','1'):
                bits,code=line[1:].split() if line[0]=='b' else (line[0],line[1:])
                if code in selected and all(bit in '01' for bit in bits):
                    value=int(bits,2)
                    if code==clock and state.get(code)==0 and value:
                        if tick<force_tick:
                            rise_before.append(tick)
                        if tick>=detect_tick and len(rise_after)<5:
                            rise_after.append(tick)
                    state[code]=value
        for sample,(name,_) in checks.items():
            if sample>=tick:
                observed[sample]=state[codes[name]]
        assert observed=={t:v for t,(_,v) in checks.items()}, (observed,checks)
    start=rise_before[0] if rise_before else 0
    stop=rise_after[-1] if detected and rise_after else tick
    force_hooks=sorted(key for key in found if key.endswith(('__VforceEn','__VforceVal')))
    save_wave_views(path,found,integer_paths,force_hooks,start,stop,force_tick,detect_tick)
    for name,value in (('wave-force-check.json',observed),('wave-signals.json',found)):
        if not (path/name).exists():
            dump(path/name,value)
    (path/'wave-view-index.json').write_text(json.dumps({
        'start':start,'end_reference':stop,'injection':force_tick,'detection':detect_tick,
        'native_force_hooks':force_hooks, 'signals':found,
    },indent=2)+'\n',encoding='utf-8')


def no_fault(path, mode):
    replay(path,path/'independent',read_fast=mode=='11',write_fast=mode=='11',dirty=True)
    prior=PRIOR/f'mode-{mode}'/'dirty'
    for file in ('cpu-samples.csv','ahb-samples.csv','guard-samples.csv','bus-controls.csv',
                 'physical-writes.csv','actual-ram.csv'):
        assert (path/file).read_bytes()==(prior/file).read_bytes(), file
    return {'status':'PASS','mode':mode,'matches_original_csv':True}


def fault(path, request):
    records=read_csv(path/'force-ledger.csv')
    force, = [r for r in records if r['event']=='FORCE']
    detected, = [r for r in records if r['event']=='DETECTED']
    end=records[-1]['event']
    assert end==('RELEASE_IN_RESET' if request['release']=='reset' else 'STOP_HELD') or (
        request['release']=='reset' and any(r['event']=='RELEASE_IN_RESET' for r in records))
    if request['release']=='reset':
        release, = [r for r in records if r['event']=='RELEASE_IN_RESET']
        assert release['hresetn']=='0' and release['force_value']!=release['post']
    timeline=[r for r in records if r['event']=='EDGE_ACTIVE']
    assert all(r['post']==force['force_value'] for r in timeline)
    assert len([r for r in timeline if int(r['reason'],16)])>=request['duration']
    cycle, owner=int(force['cycle']),int(force['transaction'])-1
    field, reason=FIELDS[request['signal']]
    original,value,mask,post=(int(force[f],16) for f in ('original','force_value','changed_mask','post'))
    assert value==post and original^value==mask and mask
    assert mask==1<<request['bit'] if request['bit'] is not None else value==request['value']
    assert int(detected['reason'],16)==reason
    rows=read_csv(path/'ahb-samples.csv')
    guard=read_csv(path/'guard-samples.csv')
    side='AB'.index(request['target'])
    ports=[[r for r in rows if r['bus']==str(i) and r['hresetn']=='1'] for i in range(3)]
    a,b,m=map(stream,ports)
    assert len(m)==owner and len(a)==len(b)==owner+1, (owner,len(a),len(b),len(m))
    assert sum(int(r['auth']) for r in guard)==owner
    assert all(r['auth']==r['accept']==r['complete']=='0' for r in guard
               if int(r['cycle'])>int(detected['cycle']))
    assert all('completion' not in owners[owner] for owners in (a,b))
    assert all('completion' in d for d in m)
    controls={int(r['cycle']):r for r in read_csv(path/'bus-controls.csv')}
    for i,(x,y,d) in enumerate(zip(a,b,m)):
        assert all(x[k]==y[k]==d[k] for k in PINS)
        assert x['completion']==y['completion']>=d['completion']
        assert d['rdata']==x['rdata']==y['rdata'] if d['write']=='0' else (
            x['payload']==y['payload']==d['payload'])
        assert i==d['owner']
    t=next(r for r in ports[side] if int(r['cycle'])==cycle)
    seen=int(controls[cycle]['ab'[side]+'prot'] if field=='prot' else t[field],16)
    assert seen==value
    local=(a,b)[side][owner]
    if field in ('wdata','strb'):
        assert cycle==local['accept']+1 and local['write']=='1'
    else:
        assert cycle<=local['accept']
        previous=next((r for r in ports[side] if int(r['cycle'])==cycle-1),None)
        assert previous is None or previous['ready']=='1' or not (int(previous['trans'],2)&2)
        for row in ports[side]:
            edge=int(row['cycle'])
            if cycle<=edge<=local['accept']:
                assert int(row['trans'],2)&2
                assert int(controls[edge]['ab'[side]+'prot'] if field=='prot' else row[field],16)==value
        matching=next(r for r in guard if int(r['cycle'])==local['accept'])
        assert matching['fast_accept']=='0' and matching['preview_match']=='0'
    assert all(int(r['reason'],16)==reason for r in timeline
               if detection_cycle(detected)<int(r['cycle']) and r['hresetn']=='1')
    initial=[int(word,16) for word in (PRIOR/'workload/dirty.memfile').read_text().splitlines()]
    expected={addr:initial[(addr-0x80000000)//8] if (addr-0x80000000)//8<len(initial) else 0
              for addr in range(RAM_BASE,RAM_BASE+RAM_SIZE,8)}
    writes=read_csv(path/'physical-writes.csv')
    prefix=[d for d in m if d['write']=='1']
    assert len(writes)==len(prefix)
    canonical=expected_words()
    for w,d in zip(writes,prefix):
        addr=int(w['addr'],16)
        data,strobe=map(lambda s:int(s,16),d['payload'])
        assert int(w['owner'])==d['owner'] and int(w['cycle'])==d['completion']
        assert addr==int(d['addr'],16) and data==int(w['data'],16)==canonical[addr]
        assert strobe==int(w['strb'],16)==255
        expected[addr]=data
    actual={int(r['addr'],16):int(r['data'],16) for r in read_csv(path/'fault-actual-ram.csv')}
    assert actual==expected
    write_csv(path/'ram-compare.csv',[{'addr':hex(addr+i),'expected':(word>>(8*i))&255,
                                     'actual':(actual[addr]>>(8*i))&255}
                                    for addr,word in expected.items() for i in range(8)])
    joined=[{'owner':x['owner'],'a_addr':x['addr'],'b_addr':y['addr'],'a_accept':x['accept'],
             'b_accept':y['accept'],'a_complete':x.get('completion'),'b_complete':y.get('completion'),
             'down_accept':m[i]['accept'] if i<len(m) else None,
             'down_complete':m[i]['completion'] if i<len(m) else None} for i,(x,y) in enumerate(zip(a,b))]
    write_csv(path/'fault-owner-replay.csv',joined)
    return {'status':'PASS','mode':request['mode'],'cycle':cycle,'detect_cycle':detection_cycle(detected),
            'accept_cycle':local['accept'],'detect_latency':detection_cycle(detected)-cycle,'reason':hex(reason),'owner':owner,
            'transaction':owner+1,'physical_prefix_writes':len(writes),'ram_bytes':RAM_SIZE,
            'release':request['release'],'observation_cycles':request['duration']}


def detection_cycle(record):
    return int(record['cycle'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--wave-only',action='store_true',help='使用既有 FST 與 Ledger 產生 Views')
    args=parser.parse_args()
    path=args.path
    if args.wave_only:
        wave(path)
        return
    request=json.loads((path/'request.json').read_text())
    report=fault(path,request) if request['injection'] else no_fault(path,request['mode'])
    wave(path)
    dump(path/'verification.json',report)
    print(json.dumps(report))


if __name__=='__main__':
    main()

"""Measure identical frozen Hello inputs with real single and dual CPU RTL."""
import argparse
import hashlib
import subprocess
from pathlib import Path

from run_3g1 import ROOT, dump, execute, rtl_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--dual-only', action='store_true')
    modes.add_argument('--single-only', action='store_true')
    parser.add_argument('--read-pipeline', action='store_true')
    parser.add_argument('--write-fast', action='store_true')
    parser.add_argument('--source-manifest', type=Path, help='Reuse an explicit manifest without querying Git')
    parser.add_argument('--dirty-elf', type=Path, help='Run a prepared dirty-writeback ELF after Hello')
    args = parser.parse_args()
    if args.dirty_elf and not (args.dual_only or args.single_only):
        parser.error('--dirty-elf requires --dual-only or --single-only')
    run = args.output.resolve()
    run.mkdir(parents=True, exist_ok=False)
    if args.source_manifest:
        import json
        manifest = json.loads(args.source_manifest.read_text())['rtl_and_bench']
        rtl = [name for name in manifest if name.startswith('src/')]
    else:
        rtl = rtl_sources(subprocess.check_output(['git', 'ls-files', 'src'], cwd=ROOT, text=True).splitlines())
    bench = ['testbench/testbench.sv'] + sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'testbench/common').glob('*.sv'))
    ethernet = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'addins/verilog-ethernet').rglob('*.sv'))
    sources = rtl + bench + ethernet
    assert 'src/ebu/ahb_guard.sv' not in sources
    support = ['testbench/common/dualcore_monitor.svh', 'testbench/common/cpu_performance.svh',
               'testbench/common/dirty_writeback_monitor.svh', 'tests/ahb_lockstep/run_3g3.py', 'sim/verilator/Makefile', 'sim/verilator/wrapper.c']
    support += sorted(str(p.relative_to(ROOT)) for directory in ['config/rv64gc', 'config/shared'] for p in (ROOT / directory).glob('*.vh'))
    snapshot = run / 'source-snapshot'
    for name in sources + support:
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources + support}
    dump(run / 'source-sha256.json', hashes)
    dump(run / 'source-manifest.json', {'rtl_and_bench': sources, 'support': support})
    environment = {'verilator': subprocess.check_output(['verilator', '--version'], text=True).strip()}
    if args.source_manifest:
        environment['source_manifest'] = str(args.source_manifest.resolve())
    else:
        for key, command in {'head': ['rev-parse', 'HEAD'], 'branch': ['branch', '--show-current'],
                             'status': ['status', '--short']}.items():
            environment[key] = subprocess.check_output(['git', *command], cwd=ROOT, text=True).strip()
    dump(run / 'environment.json', environment)
    dump(run / 'protected-sha256.json', {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in
        ['tests/riscof/config.ini', 'tests/ahb_lockstep/fault_config.ini']})
    inputs = run / 'inputs'
    inputs.mkdir()
    for suffix in ['', '.memfile', '.objdump', '.objdump.addr', '.objdump.lab']:
        (inputs / ('hello' + suffix)).write_bytes((ROOT / ('examples/C/hello/hello' + suffix)).read_bytes())
    dump(run / 'inputs-sha256.json', {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs.iterdir()})
    text = subprocess.check_output(['riscv64-unknown-elf-nm', '-n', str(inputs / 'hello')], text=True)
    (run / 'elf-symbols.txt').write_text(text)
    symbols = [int(line.split()[0], 16) for line in text.splitlines() if len(line.split()) == 3 and line.split()[2] == 'tohost']
    assert len(symbols) == 1 and symbols[0]
    paths = [str(ROOT / name) for name in sources]
    for mode in (['dual'] if args.dual_only else ['single'] if args.single_only else ['single', 'dual']):
        defines = '+define+CVW_CPU_PERFORMANCE' + ('+CVW_DUAL_CORE' if mode == 'dual' else '')
        if mode == 'dual' and args.read_pipeline:
            defines += '+CVW_READ_PIPELINE'
        if mode == 'dual' and args.write_fast:
            defines += '+CVW_WRITE_FAST_RESPONSE'
        if args.dirty_elf:
            defines += '+CVW_DIRTY_TRACE'
        lint = ['verilator', '--lint-only', '--timing', '--assert', '--relative-includes', '--timescale', '1ps/1ps', '--top-module', 'testbench',
                '-I' + str(ROOT / 'config/rv64gc'), '-I' + str(ROOT / 'config/shared'), defines, '-GMAKE_VCD=1'] + paths
        execute(run, mode + '-lint', lint)
        command = ['make', '-C', str(ROOT / 'sim/verilator'), 'WALLYCONF=rv64gc', 'TESTBENCH=testbench',
                   'SOURCES=' + ' '.join(paths), 'DEFINE_ARGS=' + defines, 'PARAM_ARGS=MAKE_VCD=1', 'WORKDIR=' + str(run / ('work-' + mode)),
                   'VERILATOR_FLAGS=--assert --timing --trace-fst --no-trace-top --stats --timescale 1ps/1ps']
        execute(run, mode + '-build', command)
        runtime = run / mode
        (runtime / 'logs').mkdir(parents=True)
        execute(run, mode + '-simulation', [str(run / ('work-' + mode) / 'Vtestbench'), '+TEST=hello_hello', '+ElfFile=' + str(inputs / 'hello'),
            '+DUAL_TOHOST=' + format(symbols[0], 'x'), '+PERFORMANCE_JSON=legacy-performance.json',
            '+AHB_MONITOR_LIMIT=0', '+UART_LOG=1', '+UART_LOG_FILE=logs/uart.out'], runtime)
        assert (runtime / 'logs/uart.out').read_bytes() == b'Hello Wally!\n\r0 1 2 3 4 5 6 7 8 9 \n\r'
        if args.dirty_elf:
            elf = args.dirty_elf.resolve()
            symbol_text = subprocess.check_output(['riscv64-unknown-elf-nm', '-n', str(elf)], text=True)
            tohost = [line.split()[0] for line in symbol_text.splitlines() if line.endswith(' tohost')]
            assert len(tohost) == 1
            dirty_runtime = run / 'dirty'
            (dirty_runtime / 'logs').mkdir(parents=True)
            execute(run, 'dirty-simulation', [str(run / ('work-' + mode) / 'Vtestbench'), '+TEST=hello_hello',
                    '+ElfFile=' + str(elf), '+DUAL_TOHOST=' + tohost[0], '+DIRTY_TRACE',
                    '+PERFORMANCE_JSON=legacy-performance.json', '+AHB_MONITOR_LIMIT=0',
                    '+UART_LOG=1', '+UART_LOG_FILE=logs/uart.out'], dirty_runtime)
    for name, digest in hashes.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, 'Source changed'
    print('Completed Hello collection; run summarize_3g3.py for independent counter verification')


if __name__ == '__main__':
    main()

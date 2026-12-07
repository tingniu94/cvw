"""Build one deterministic Read-heavy image and run it on the five recorded builds."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from run_3g1 import ROOT, dump, execute

MODES = ('Single', '00', '10', '01', '11')
HELLO_UART = b'Hello Wally!\n\r0 1 2 3 4 5 6 7 8 9 \n\r'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('prior', type=Path)
    args = parser.parse_args()
    run, prior = args.run.resolve(), args.prior.resolve()
    image = run / 'read-workload'
    image.mkdir()
    for name in ('read_heavy.S', 'dirty_writeback.ld'):
        shutil.copyfile(ROOT / 'tests/ahb_lockstep/workloads' / name, image / name)
    execute(run, 'read-image-build', ['riscv64-unknown-elf-gcc', '-march=rv64gc', '-mabi=lp64d',
            '-nostdlib', '-static', '-Wl,--build-id=none', '-T', 'dirty_writeback.ld',
            '-o', 'read_heavy', 'read_heavy.S'], image)
    execute(run, 'read-disassembly', ['riscv64-unknown-elf-objdump', '-d', '-S', 'read_heavy'], image)
    shutil.copyfile(run / 'read-disassembly.log', image / 'read_heavy.objdump')
    execute(run, 'read-function-labels', [str(ROOT / 'bin/extractFunctionRadix.sh'), 'read_heavy.objdump'], image)
    execute(run, 'read-memory-image', [sys.executable, str(ROOT / 'bin/elf2hex'),
            'read_heavy', 'read_heavy.memfile'], image)
    execute(run, 'read-symbols', ['riscv64-unknown-elf-nm', '-n', 'read_heavy'], image)
    host, = [line.split()[0] for line in (run / 'read-symbols.log').read_text().splitlines()
             if line.endswith(' tohost')]
    dump(image / 'expected.json', {'checksum': 528, 'lines': {hex(0x80002000 + i*64): i+1 for i in range(32)}})
    dump(run / 'read-input-sha256.json', {file.name: sha(file) for file in sorted(image.iterdir())})
    manifests = {}
    for mode in MODES[1:]:
        build = prior / f'mode-{mode}'
        hashes = json.loads((build / 'source-sha256.json').read_text())
        for name, digest in hashes.items():
            if name.startswith(('src/', 'config/', 'addins/')) or name in (
                'testbench/testbench.sv', 'testbench/common/cpu_performance.svh', 'sim/verilator/wrapper.c'
            ):
                assert sha(ROOT / name) == digest, (mode, name)
        manifests[mode] = {'build': str(build), 'binary_sha256': sha(build / 'work-dual/Vtestbench'),
                           'command': str(build / 'dual-build-command.json'),
                           'source_hashes': str(build / 'source-sha256.json')}
    dump(run / 'reused-dual-builds.json', manifests)
    for mode in MODES[1:] + MODES[:1]:
        build, kind = (run / 'new-single', 'single') if mode == 'Single' else (prior / f'mode-{mode}', 'dual')
        runtime = run / f'read-{mode}'
        (runtime / 'logs').mkdir(parents=True)
        execute(run, f'read-{mode}', [str(build / f'work-{kind}/Vtestbench'), '+TEST=hello_hello',
                f'+ElfFile={image / "read_heavy"}', f'+DUAL_TOHOST={host}', '+PERFORMANCE_JSON=legacy-performance.json',
                '+AHB_MONITOR_LIMIT=0', '+UART_LOG=1', '+UART_LOG_FILE=logs/uart.out'], runtime)


if __name__ == '__main__':
    main()

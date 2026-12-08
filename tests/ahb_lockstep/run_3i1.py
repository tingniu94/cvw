"""Run phase-aware Verilator native faults from the WSL command line."""
import argparse
import hashlib
import json
import os
import shlex
import subprocess
from pathlib import Path

from run_3g1 import ROOT

TESTS = ROOT / 'tests/ahb_lockstep'
PRIOR = ROOT / 'artifacts/ahb-lockstep-step3h/3h3-run-001'
WIDTHS = {'HADDR': 56, 'HWDATA': 64, 'HWSTRB': 8, 'HPROT': 4}
TYPES = {'HADDR': 'address', 'HWDATA': 'data', 'HWSTRB': 'control', 'HPROT': 'control'}


def run(out, name, cmd, cwd, *, env=None):
    (out / f'{name}.command').write_text(f'cd {shlex.quote(str(cwd))}\n{shlex.join(map(str, cmd))}\n')
    with (out / f'{name}.log').open('w') as stream:
        rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, check=False).returncode
    (out / f'{name}.rc').write_text(f'{rc}\n')
    if rc:
        print(f'{name}: rc={rc}, 請查看 {out / (name + ".log")}')
    return rc


def build(mode, out, jobs):
    out.mkdir(parents=True)
    manifest = json.loads((PRIOR / f'mode-{mode}/source-manifest.json').read_text())
    sources = [ROOT / name for name in manifest['rtl_and_bench']]
    inputs = [TESTS / 'native_fault.vlt', TESTS / 'native_fault.cpp', ROOT / 'sim/verilator/wrapper.c']
    flags = ['--timing', '--assert', '--relative-includes', '--trace-fst', '--no-trace-top',
             '--timescale', '1ps/1ps', '--top-module', 'testbench', '-GMAKE_VCD=1',
             '-I'+str(ROOT/'config/rv64gc'), '-I'+str(ROOT/'config/shared')]
    defines = '+define+CVW_CPU_PERFORMANCE+CVW_DUAL_CORE+CVW_DIRTY_TRACE+CVW_NATIVE_FAULT'
    if mode == '11':
        defines += '+CVW_READ_PIPELINE+CVW_WRITE_FAST_RESPONSE'
    obj = out / 'obj'
    env = {**os.environ, 'WALLY': str(ROOT), 'CCACHE_DISABLE': '1'}
    (out/'source-sha256.json').write_text(json.dumps({
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in list(dict.fromkeys(sources + inputs + [ROOT / name for name in manifest['support']]))
        if p.is_file()
    }, indent=2)+'\n')
    (out/'verilator-version.txt').write_text(subprocess.check_output(['verilator','--version'],text=True))
    for name, cmd in (
        ('lint', ['verilator', '--lint-only', *flags, defines, inputs[0], *sources]),
        ('generate', ['verilator', '--cc', '--exe', *flags, defines, '--Mdir', obj, *inputs, *sources]),
        ('build', ['make', '-j', str(jobs), '-C', obj, '-f', 'Vtestbench.mk', 'OPT_FAST=-O0']),
    ):
        if rc := run(out, name, cmd, ROOT, env=env):
            return rc
    (out/'mode.txt').write_text(mode+'\n')
    return 0


def validate(parser, args):
    requested = any(x is not None for x in (args.signal, args.type, args.target, args.bit, args.value,
                                            args.transaction, args.cycle))
    if args.no_fault and requested:
        parser.error('--no-fault 不能搭配注入參數')
    if not requested:
        if args.fault or args.release == 'reset':
            parser.error('Fault 或 Reset Release 需設定注入參數')
        return False
    if not args.signal or not args.target:
        parser.error('植錯必須設定 --signal 與 --target')
    if args.type is not None and args.type != TYPES[args.signal]:
        parser.error('Fault Type 與 Signal 不相符')
    if (args.bit is None) == (args.value is None):
        parser.error('請選擇 --bit 或 --value')
    if (args.cycle is None) == (args.transaction is None):
        parser.error('請選擇 --cycle 或 --transaction')
    if args.bit is not None and not 0 <= args.bit < WIDTHS[args.signal]:
        parser.error('Bit 超出 Signal Bit Width')
    if args.value is not None and not 0 <= args.value < 2**WIDTHS[args.signal]:
        parser.error('Value 超出 Signal Bit Width')
    if args.cycle is not None and not 0 <= args.cycle <= 1700:
        parser.error('Cycle 必須為 0 到 1700')
    if args.transaction is not None and not 1 <= args.transaction <= 512:
        parser.error('Transaction 必須為 1 到 512')
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('00','11'), required=True)
    parser.add_argument('--build', type=Path, required=True, help='指定 Mode 專用的 Build 目錄')
    parser.add_argument('--build-only', action='store_true')
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--output', type=Path, help='新的執行目錄')
    enable = parser.add_mutually_exclusive_group()
    enable.add_argument('--no-fault', action='store_true')
    enable.add_argument('--fault', action='store_true')
    parser.add_argument('--target', choices=('A','B'))
    parser.add_argument('--location', choices=('ingress',), default='ingress')
    parser.add_argument('--type', choices=('address','data','control'))
    parser.add_argument('--signal', choices=WIDTHS)
    parser.add_argument('--bit', type=int)
    parser.add_argument('--value', type=lambda s: int(s,16), help='Hex Force Value')
    parser.add_argument('--cycle', type=int, help='0-based 共同 ROI Edge / 對應指定 Phase')
    parser.add_argument('--transaction', type=int, help='1-based 目標側 Address Acceptance 序號')
    parser.add_argument('--duration', type=int, default=16, help='Detection 後觀察 Cycles, Force 保持到安全邊界')
    parser.add_argument('--release', choices=('stop','reset'), default='stop')
    args = parser.parse_args()
    inject = validate(parser,args)
    if not 8 <= args.duration <= 128:
        parser.error('Duration 必須介於 8 和 128 Cycles')
    if not args.build_only and not args.output:
        parser.error('請指定 --output')
    if args.build_only and inject:
        parser.error('--build-only 只負責建立 Binary')
    build_dir = args.build.resolve()
    if not build_dir.exists():
        if rc := build(args.mode,build_dir,args.jobs):
            return rc
    if not (build_dir/'mode.txt').is_file() or (build_dir/'mode.txt').read_text().strip() != args.mode:
        parser.error('Binary 未完成或與 --mode 不符, 請使用新的 Build 目錄')
    if args.build_only:
        return 0
    out = args.output.resolve()
    (out/'logs').mkdir(parents=True)
    elf = PRIOR/'workload/dirty'
    env = {**os.environ,'WALLY':str(ROOT),'RISCV':os.environ.get('RISCV','/opt/riscv')}
    cmd = ['env', f'WALLY={ROOT}', f'RISCV={env["RISCV"]}', str(build_dir/'obj/Vtestbench'),
           '+TEST=hello_hello',f'+ElfFile={elf}','+DUAL_TOHOST=80001000','+DIRTY_TRACE',
           '+PERFORMANCE_JSON=legacy-performance.json','+AHB_MONITOR_LIMIT=0','+UART_LOG=1',
           '+UART_LOG_FILE=logs/uart.out']
    if inject:
        cmd += [f'+FI_SIGNAL={args.signal}',f'+FI_TARGET={args.target}',f'+FI_OBSERVE={args.duration}']
        cmd += [f'+FI_TX={args.transaction}'] if args.cycle is None else [f'+FI_CYCLE={args.cycle}']
        cmd += [f'+FI_BIT={args.bit}'] if args.bit is not None else [f'+FI_VALUE={args.value:x}']
        if args.release=='reset':
            cmd.append('+FI_RESET_RELEASE')
    meta = {**vars(args), 'injection':inject,'elf_sha256':hashlib.sha256(elf.read_bytes()).hexdigest()}
    (out/'request.json').write_text(json.dumps(meta, default=str, indent=2)+'\n')
    if rc := run(out,'simulation',cmd,out,env=env):
        print((out/'simulation.log').read_text().splitlines()[-1])
        return rc
    return run(out,'replay',['python3',str(TESTS/'replay_3i1.py'),str(out)],ROOT)


if __name__ == '__main__':
    raise SystemExit(main())

"""Command-line interface for netpulse."""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from . import __version__
from .config import EXAMPLE, load_config, parse_target, positive_seconds
from .formatters import FORMATS, format_report
from .probes import run_probes


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='netpulse', description='Check HTTP, TLS, TCP and DNS health.')
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init', help='create an example JSON configuration')
    init.add_argument('-f', '--file', default='targets.json', help='output path (default: targets.json)')
    check = commands.add_parser('check', help='check URLs and/or configured targets',
                                formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    check.add_argument('targets', nargs='*', help='http(s)://URL, tcp://host:port or dns://host')
    check.add_argument('-f', '--file', help='JSON configuration file')
    check.add_argument('--format', choices=FORMATS, default='table', help='output format')
    check.add_argument('--concurrency', type=int, default=10, help='maximum simultaneous probes')
    check.add_argument('--timeout', type=float, default=5, help='default per-target timeout in seconds')
    check.add_argument('--warn-cert-days', type=int, default=14, help='TLS expiry warning threshold')
    check.add_argument('--watch', type=float, metavar='SECONDS', help='delay between repeated checks')
    check.add_argument('--no-color', action='store_true', help='disable ANSI colors')
    return parser


async def _check(args, targets) -> int:
    plain = args.no_color or not sys.stdout.isatty() or 'NO_COLOR' in os.environ
    while True:
        report = await run_probes(targets, args.concurrency, args.timeout, args.warn_cert_days)
        print(format_report(report, args.format, plain).rstrip('\n'), flush=True)
        if args.watch is None:
            return int(report.failed > 0)
        await asyncio.sleep(args.watch)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'init':
            with Path(args.file).open('x', encoding='utf-8') as out:
                json.dump(EXAMPLE, out, indent=2)
                out.write('\n')
            print(f'Created {args.file}')
            return 0
        if args.concurrency < 1 or args.warn_cert_days < 0:
            parser.error('require --concurrency >= 1 and --warn-cert-days >= 0')
        positive_seconds(args.timeout)
        if args.watch is not None:
            positive_seconds(args.watch)
        targets = load_config(args.file) if args.file is not None else []
        targets.extend(parse_target(url) for url in args.targets)
        if not targets:
            parser.error('provide targets or -f FILE')
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    try:
        return asyncio.run(_check(args, targets))
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())

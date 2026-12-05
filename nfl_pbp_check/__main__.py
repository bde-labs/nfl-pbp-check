from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from . import COLUMNS, check_rows


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='nfl-pbp-check')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--columns')
    parser.add_argument('files', nargs='+')
    args = parser.parse_args(argv)
    expected = COLUMNS
    if args.columns is not None:
        try:
            content = Path(args.columns).read_text(encoding='utf-8')
            lines = content.splitlines()
            if not lines or '\ufeff' in content or any(not s or s != s.strip() for s in lines) or len(lines) != len(set(lines)):
                raise ValueError('invalid column list')
            expected = tuple(lines)
        except (OSError, UnicodeError, ValueError) as exc:
            print(f'columns file {args.columns}: {exc}', file=sys.stderr)
            return 2
    inputs = []
    previous_limit = csv.field_size_limit()
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            break
        except OverflowError:
            limit //= 10
    try:
        for filename in args.files:
            try:
                with open(filename, encoding='utf-8', newline='') as f:
                    reader = csv.reader(f, strict=True)
                    header = next(reader, None)
                    if not header: raise ValueError('missing or blank header')
                    rows = list(reader)
                inputs.append((filename, header, rows))
            except (OSError, UnicodeError, ValueError, csv.Error) as exc:
                print(f'input file {filename}: {exc}', file=sys.stderr)
                return 2
    finally:
        csv.field_size_limit(previous_limit)
    findings = []
    for filename, header, rows in inputs:
        findings.extend(dict(file=filename, **item) for item in check_rows(header, rows, expected))
    summary = dict(files=len(inputs), errors=sum(f['severity'] == 'error' for f in findings), warnings=sum(f['severity'] == 'warning' for f in findings), info=sum(f['severity'] == 'info' for f in findings))
    if args.json:
        print(json.dumps(dict(files=args.files, findings=findings, summary=summary), indent=2))
    else:
        for f in findings:
            print(f"{f['file']}:{f['row']} {f['check']} {f['severity']}: {f['message']}")
        print('summary: ' + ' '.join(f'{k}={v}' for k, v in summary.items()))
    return int(summary['errors'] > 0)


def main(argv: list[str] | None = None) -> int:
    try:
        return run(argv)
    except SystemExit as exc:
        return int(exc.code)
    except Exception as exc:
        print(f'internal error: {exc}', file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())

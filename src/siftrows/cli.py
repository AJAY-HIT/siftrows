import argparse
import sys
from pathlib import Path

from .audit import analyze


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a local UTF-8 CSV before modeling.")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--target", help="Classification label column")
    parser.add_argument("-o", "--output", type=Path, action="append", default=[],
                        help="Write .html, .pdf or .json. Repeat for multiple formats.")
    parser.add_argument("--fail-on-findings", action="store_true")
    parser.add_argument("--force", action="store_true", help="Replace existing report files")
    args = parser.parse_args(argv)
    try:
        outputs = set()
        for path in args.output:
            if path.suffix.lower() not in {".json", ".html", ".pdf"}:
                raise ValueError("Report must use .json, .html or .pdf.")
            if not path.parent.is_dir():
                raise ValueError(f"Output parent must be an existing directory: {path.parent}")
            if path.resolve() == args.csv.resolve() or (path.exists() and path.samefile(args.csv)):
                raise ValueError("Cannot overwrite the input file.")
            if path.resolve() in outputs or path.is_symlink() or (path.exists() and not args.force):
                raise ValueError(f"Output already exists, is a link or is repeated: {path}")
            if path.exists() and not path.is_file():
                raise ValueError(f"Output must be a regular file: {path}")
            # Writing through a hard link would also overwrite its other names.
            if path.is_file() and path.stat().st_nlink > 1:
                raise ValueError(f"Output has multiple hard links: {path}")
            outputs.add(path.resolve())
        report = analyze(args.csv, target=args.target)
        for path in args.output:
            getattr(report, "export_" + path.suffix[1:].lower())(path)
        print(f"{report.data['rows']} rows | {len(report.findings)} findings | score {report.score}/100")
        for finding in report.findings:
            print(f"{finding['check']} {ascii(finding['columns'])}: {finding['detail']}")
        return 1 if report.findings and args.fail_on_findings else 0
    except (OSError, ValueError) as exc:
        print(f"siftrows: {exc}", file=sys.stderr)
        return 2

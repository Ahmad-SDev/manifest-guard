from __future__ import annotations

import argparse
import sys

from . import __version__
from .loader import LoadError, load
from .report import FORMATS
from .rules import ERROR, RULES, check
from .workloads import collect


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="manifest-guard",
        description="Catch risky Kubernetes manifests before they reach the cluster.",
    )
    parser.add_argument("paths", nargs="*", help="files or folders to check, or - to read stdin")
    parser.add_argument("--format", choices=sorted(FORMATS), default="text")
    parser.add_argument(
        "--fail-on",
        choices=["error", "warning", "never"],
        default="error",
        help="lowest severity that makes the exit code 1 (default: error)",
    )
    parser.add_argument("--disable", default="", help="comma-separated rule IDs to skip, e.g. MG007,MG008")
    parser.add_argument("--list-rules", action="store_true", help="print the rules and exit")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def should_fail(severities: set[str], fail_on: str) -> bool:
    if fail_on == "never":
        return False
    if fail_on == "warning":
        return bool(severities)
    return ERROR in severities


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.list_rules:
        for rule in RULES:
            print(f"{rule.id}  {rule.severity:7}  {rule.title}")
        return 0

    if not args.paths:
        print("manifest-guard: give at least one file, folder or -", file=sys.stderr)
        return 2

    try:
        docs = load(args.paths)
    except LoadError as exc:
        print(f"manifest-guard: {exc}", file=sys.stderr)
        return 2

    disabled = {part.strip().upper() for part in args.disable.split(",") if part.strip()}
    workloads = collect(docs)
    findings = check(workloads, disabled)

    print(FORMATS[args.format](findings, len(workloads)))
    return 1 if should_fail({f.severity for f in findings}, args.fail_on) else 0


if __name__ == "__main__":
    sys.exit(main())

"""Command line entry point for testgaps."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .abi import ArtifactError, filter_contracts, find_contract, load_contracts
from .scan import Report, scan
from .sources import SourceError, read_sources

EXIT_OK = 0
EXIT_GAPS = 1
EXIT_USAGE = 2


def render(report: Report, threshold: Optional[float]) -> str:
    lines = [
        f"{report.contracts} contract(s), {report.functions} external function(s), "
        f"{report.covered} called by a test, {report.uncovered} not called",
        f"surface covered: {report.coverage_percent}%",
        "",
    ]
    if report.gaps:
        width = max(len(gap.contract) for gap in report.gaps)
        for gap in report.gaps:
            kind = "view" if gap.is_getter else "state changing"
            lines.append(f"  {gap.contract.ljust(width)}  {gap.signature}  [{kind}]  {gap.selector}")
        lines.append("")
        lines.append("a function nothing calls is a function nothing proves")
    else:
        lines.append("every external function is called by at least one test")
    if report.excluded:
        lines.append("")
        lines.append(f"excluded on purpose ({len(report.excluded)}):")
        for gap in report.excluded:
            lines.append(f"  {gap.contract}  {gap.signature}")
    if threshold is not None:
        lines.append("")
        if report.coverage_percent >= threshold:
            lines.append(f"{report.coverage_percent}% is at or above the {threshold}% required")
        else:
            lines.append(f"{report.coverage_percent}% is below the {threshold}% required")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        prog="testgaps",
        description="Which external and public functions of a Foundry project no test ever calls.",
        epilog="Examples:\n"
               "  testgaps\n"
               "  testgaps --out out --sources test script\n"
               "  testgaps --contract Vault --fail-under 80\n"
               "  testgaps --json\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--out", default="out", help="Foundry build output directory (default: out)")
    p.add_argument("--sources", nargs="+", default=["test"],
                   help="directories holding the tests (default: test)")
    p.add_argument("--contract", help="only this contract, by name")
    p.add_argument("--include-tests", action="store_true",
                   help="also read test contracts, whose cheatcode surface is not your code")
    p.add_argument("--include-deps", action="store_true",
                   help="also read contracts built from lib/")
    p.add_argument("--exclude", action="append", metavar="NAME",
                   help="a function name or signature that is allowed to have no test, repeatable")
    p.add_argument("--fail-under", type=float, metavar="PERCENT",
                   help="exit 1 when the covered percentage is below this")
    p.add_argument("--json", action="store_true", help="machine readable output")
    p.add_argument("--version", action="version", version=f"testgaps {__version__}")
    args = p.parse_args(argv)

    try:
        loaded = load_contracts(Path(args.out))
        if args.contract:
            contracts = find_contract(loaded, args.contract)
        else:
            contracts = find_contract(
                filter_contracts(loaded, args.include_tests, args.include_deps), None
            )
        sources = read_sources([Path(directory) for directory in args.sources])
    except ArtifactError as exc:
        print(f"testgaps: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except SourceError as exc:
        print(f"testgaps: {exc}", file=sys.stderr)
        return EXIT_USAGE

    exclude = set()
    for value in args.exclude or []:
        exclude.add(value.strip())

    report = scan(contracts, sources, exclude)

    if args.json:
        payload = report.as_dict()
        payload["fail_under"] = args.fail_under
        payload["ok"] = (args.fail_under is None or report.coverage_percent >= args.fail_under)
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(render(report, args.fail_under))

    if args.fail_under is not None and report.coverage_percent < args.fail_under:
        return EXIT_GAPS
    return EXIT_OK

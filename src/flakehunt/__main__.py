"""flakehunt command line interface."""
from __future__ import annotations

import argparse

from . import audit, passes, render_json, render_text


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="flakehunt", description="Flaky test quarantine and CI cost governor")
    p.add_argument("--runs", required=True, help="directory of JUnit XML files")
    p.add_argument("--quarantine", help="optional JSON list of already quarantined tests")
    p.add_argument("--slow-threshold", type=float, default=5.0)
    p.add_argument("--fail-rate", type=float, default=0.5)
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.add_argument("--fail-on", choices=("none", "critical", "high", "medium", "low", "info"), default="high")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = audit(args.runs, args.quarantine, args.slow_threshold, args.fail_rate)
    print(render_json(report) if args.format == "json" else render_text(report))
    if report.errors:
        return 2
    return 0 if passes(report, args.fail_on) else 1


if __name__ == "__main__":
    raise SystemExit(main())

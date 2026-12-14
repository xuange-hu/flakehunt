"""flakehunt - flaky test quarantine and CI cost governor.

Zero dependency. Reads JUnit XML from consecutive CI runs, detects tests that
flip between pass and fail, quantifies rerun cost, and proposes a minimal
quarantine list. Every finding carries the run file and test identity.
"""
from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

SEVERITIES = ("critical", "high", "medium", "low", "info")
SEV_ORDER = {s: i for i, s in enumerate(SEVERITIES)}


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: str
    why: str


RULES: tuple[Rule, ...] = (
    Rule("FH001", "flaky test", "high", "test both passed and failed across observed runs"),
    Rule("FH002", "slow test", "medium", "single test exceeded the wall-clock budget"),
    Rule("FH003", "quarantined test still running", "critical", "quarantined test still consumes CI time"),
    Rule("FH004", "high failure rate", "high", "test failed in at least half of observed runs"),
)
RULE_BY_ID = {r.id: r for r in RULES}


@dataclass(frozen=True)
class Finding:
    source: str
    line: int
    rule: str
    title: str
    severity: str
    why: str
    evidence: str

    def as_dict(self) -> dict:
        return {
            "source": self.source, "line": self.line, "rule": self.rule,
            "title": self.title, "severity": self.severity, "why": self.why,
            "evidence": self.evidence,
        }


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    runs: int = 0
    tests: int = 0
    quarantine: list[str] = field(default_factory=list)
    wasted_seconds: float = 0.0

    def sorted(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: (SEV_ORDER[f.severity], f.source, f.rule, f.evidence))

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.severity] = out.get(f.severity, 0) + 1
        return out

    def as_dict(self) -> dict:
        return {
            "findings": [f.as_dict() for f in self.sorted()],
            "finding_count": len(self.findings),
            "counts": self.counts(),
            "runs": self.runs,
            "tests": self.tests,
            "quarantine": self.quarantine,
            "wasted_seconds": round(self.wasted_seconds, 3),
            "notes": self.notes,
            "errors": self.errors,
        }


def _test_id(case: ET.Element) -> str:
    cls = case.get("classname", "")
    name = case.get("name", "")
    return f"{cls}.{name}" if cls else name


def _status(case: ET.Element) -> str:
    if case.find("failure") is not None or case.find("error") is not None:
        return "fail"
    if case.find("skipped") is not None:
        return "skip"
    return "pass"


def _seconds(case: ET.Element) -> float:
    try:
        return float(case.get("time", "0") or 0)
    except ValueError:
        return 0.0


def load_runs(directory: str) -> tuple[dict[str, dict[str, tuple[str, float]]], list[str]]:
    """Read every *.xml JUnit report in a directory."""
    runs: dict[str, dict[str, tuple[str, float]]] = {}
    errors: list[str] = []
    try:
        names = sorted(n for n in os.listdir(directory) if n.lower().endswith(".xml"))
    except OSError as exc:
        return {}, [f"{directory}: {exc}"]
    for name in names:
        path = os.path.join(directory, name)
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as exc:
            errors.append(f"{name}: {exc}")
            continue
        cases: dict[str, tuple[str, float]] = {}
        for case in root.iter("testcase"):
            cases[_test_id(case)] = (_status(case), _seconds(case))
        runs[name] = cases
    return runs, errors


def audit(runs_dir: str, quarantine_path: str | None = None,
          slow_threshold: float = 5.0, fail_rate: float = 0.5) -> Report:
    report = Report()
    runs, errors = load_runs(runs_dir)
    report.errors.extend(errors)
    report.runs = len(runs)

    quarantined: set[str] = set()
    if quarantine_path:
        try:
            with open(quarantine_path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                data = data.get("quarantine", [])
            if isinstance(data, list):
                quarantined = {str(x) for x in data}
        except (OSError, ValueError) as exc:
            report.errors.append(f"{quarantine_path}: {exc}")

    history: dict[str, list[tuple[str, float, str]]] = {}
    for run_name, cases in runs.items():
        for test_id, (status, seconds) in cases.items():
            history.setdefault(test_id, []).append((status, seconds, run_name))
    report.tests = len(history)

    def add(rule_id: str, test_id: str, evidence: str) -> None:
        rule = RULE_BY_ID[rule_id]
        src = evidence.split(" ")[0] if evidence else "runs"
        report.findings.append(Finding(src, 0, rule.id, rule.title,
                                       rule.severity, rule.why, evidence[:200]))

    for test_id, observations in sorted(history.items()):
        statuses = [o[0] for o in observations]
        max_time = max((o[1] for o in observations), default=0.0)
        failures = statuses.count("fail")
        evidence = f"{test_id} statuses={','.join(statuses)} max_time={max_time:.3f}s"
        if "pass" in statuses and "fail" in statuses:
            add("FH001", test_id, f"{observations[0][2]} {evidence}")
            report.wasted_seconds += sum(o[1] for o in observations if o[0] != "pass")
        if max_time > slow_threshold:
            add("FH002", test_id, evidence)
        if failures and failures / len(statuses) >= fail_rate:
            add("FH004", test_id, evidence)
        if test_id in quarantined:
            add("FH003", test_id, f"{observations[0][2]} {test_id} quarantined but observed in CI")

    report.quarantine = sorted(
        test_id for test_id, obs in history.items()
        if "pass" in [o[0] for o in obs] and "fail" in [o[0] for o in obs]
    )
    if not report.findings:
        report.notes.append("no flakiness or cost defect observed; absence of findings is not proof of stability")
    report.notes.append("two runs are the minimum signal; more runs reduce false positives")
    if report.errors:
        report.notes.append(f"{len(report.errors)} run file(s) could not be parsed; see errors")
    return report


def render_text(report: Report) -> str:
    lines = [
        "flakehunt report",
        f"  runs        : {report.runs}",
        f"  tests       : {report.tests}",
        f"  findings    : {len(report.findings)}",
        f"  wasted      : {report.wasted_seconds:.3f}s",
    ]
    for f in report.sorted():
        lines.append(f"  [{f.severity:<8}] {f.rule} {f.source} {f.title}")
        lines.append(f"             evidence: {f.evidence}")
    lines.append(f"  quarantine  : {', '.join(report.quarantine) or '(none)'}")
    for n in report.notes:
        lines.append(f"  note: {n}")
    for e in report.errors:
        lines.append(f"  error: {e}")
    return "\n".join(lines)


def render_json(report: Report) -> str:
    return json.dumps(report.as_dict(), indent=2, ensure_ascii=False)


def passes(report: Report, fail_on: str | None) -> bool:
    if not fail_on or fail_on == "none":
        return True
    order = {s: i for i, s in enumerate(SEVERITIES)}
    limit = order.get(fail_on, len(SEVERITIES))
    return all(order[f.severity] > limit for f in report.findings)

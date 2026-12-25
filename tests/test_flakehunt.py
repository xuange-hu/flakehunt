"""flakehunt tests: flakiness detection, cost accounting, quarantine, dual-format."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flakehunt import audit, passes, render_json, render_text  # noqa: E402


def junit(case_name: str, status: str, seconds: str = "0.1") -> str:
    body = "pass"
    if status == "fail":
        body = '<failure message="boom">stack</failure>'
    elif status == "skip":
        body = "<skipped/>"
    return (f'<testsuite name="s"><testcase classname="tests.demo" '
            f'name="{case_name}" time="{seconds}">{body}</testcase></testsuite>')


def setup(tmp_path: Path, statuses: list[tuple[str, str, str]]):
    for idx, (name, status, seconds) in enumerate(statuses):
        (tmp_path / f"run-{idx}.xml").write_text(junit(name, status, seconds), encoding="utf-8")
    return str(tmp_path)


def test_clean_runs(tmp_path):
    report = audit(setup(tmp_path, [("test_ok", "pass", "0.1"), ("test_ok", "pass", "0.2")]))
    assert not report.findings
    assert any("not proof of stability" in n for n in report.notes)


def test_flaky_test(tmp_path):
    report = audit(setup(tmp_path, [("test_flaky", "pass", "0.1"), ("test_flaky", "fail", "2.0")]))
    assert "FH001" in {f.rule for f in report.findings}
    assert "tests.demo.test_flaky" in report.quarantine


def test_slow_test(tmp_path):
    report = audit(setup(tmp_path, [("test_slow", "pass", "9.0")]), slow_threshold=5.0)
    assert "FH002" in {f.rule for f in report.findings}


def test_quarantined_still_running(tmp_path):
    q = tmp_path / "quarantine.json"
    q.write_text(json.dumps({"quarantine": ["tests.demo.test_a"]}), encoding="utf-8")
    report = audit(setup(tmp_path, [("test_a", "pass", "0.1")]), str(q))
    assert "FH003" in {f.rule for f in report.findings}


def test_high_failure_rate(tmp_path):
    report = audit(setup(tmp_path, [("test_bad", "fail", "1.0"), ("test_bad", "fail", "1.0")]))
    assert "FH004" in {f.rule for f in report.findings}


def test_wasted_seconds_accounted(tmp_path):
    report = audit(setup(tmp_path, [("test_f", "pass", "0.5"), ("test_f", "fail", "3.0")]))
    assert report.wasted_seconds >= 3.0


def test_malformed_xml_is_error(tmp_path):
    (tmp_path / "broken.xml").write_text("not xml", encoding="utf-8")
    report = audit(str(tmp_path))
    assert report.errors and report.runs == 0


def test_text_json_and_gate(tmp_path):
    report = audit(setup(tmp_path, [("test_f", "pass", "0.1"), ("test_f", "fail", "1.0")]))
    payload = json.loads(render_json(report))
    assert [f["rule"] for f in payload["findings"]] == [f.rule for f in report.sorted()]
    assert all(f.rule in render_text(report) for f in report.findings)
    assert not passes(report, "high")

def test_missing_input_exits_two(tmp_path):
    import importlib
    cli = importlib.import_module("flakehunt.__main__")
    assert cli.main(['--runs', str(tmp_path / "missing-input")]) == 2

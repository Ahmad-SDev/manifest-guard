from __future__ import annotations

import json

from .rules import ERROR, Finding


def _summary(findings: list[Finding], workload_count: int) -> str:
    if not findings:
        return f"No problems found in {workload_count} workload(s)."
    errors = sum(f.severity == ERROR for f in findings)
    warnings = len(findings) - errors
    return f"{errors} error(s), {warnings} warning(s) in {workload_count} workload(s)."


def text(findings: list[Finding], workload_count: int) -> str:
    lines = [
        f"{f.workload.path}:{f.line}  {f.severity.upper():7}  {f.rule}  {f.workload.ref}: {f.message}"
        for f in findings
    ]
    lines.append(_summary(findings, workload_count))
    return "\n".join(lines)


def github(findings: list[Finding], workload_count: int) -> str:
    # Workflow commands turn each finding into an inline annotation on the pull request.
    lines = [
        f"::{f.severity} file={f.workload.path},line={f.line},title={f.rule}::{f.workload.ref}: {f.message}"
        for f in findings
    ]
    lines.append(_summary(findings, workload_count))
    return "\n".join(lines)


def as_json(findings: list[Finding], workload_count: int) -> str:
    return json.dumps(
        {
            "workloads": workload_count,
            "findings": [
                {
                    "rule": f.rule,
                    "severity": f.severity,
                    "workload": f.workload.ref,
                    "file": f.workload.path,
                    "line": f.line,
                    "message": f.message,
                }
                for f in findings
            ],
        },
        indent=2,
    )


FORMATS = {"text": text, "github": github, "json": as_json}

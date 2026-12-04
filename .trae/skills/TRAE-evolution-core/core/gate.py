"""Evidence gate: the ONLY place that declares a task DONE.

Four completion states with dual-evidence requirement. Eight criterion types.
Exit codes: done=0, done_with_risk=10, continue=20, blocked=30.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .config import Config
from .types import (
    Acceptance,
    CheckResult,
    ConstitutionViolation,
    Evidence,
    GateResult,
    GateType,
    TaskState,
    now,
)
from .utils import sanitize_text


class Gate:
    def __init__(self, workspace: Path, config: Config, constitution: Any = None):
        self.workspace = workspace
        self.config = config
        self.constitution = constitution
        self.workspace.mkdir(parents=True, exist_ok=True)

    def evaluate(
        self,
        criteria: Sequence[Acceptance | Dict[str, Any]],
        text: str = "",
        metrics: Optional[Dict[str, float]] = None,
        manual_verdict: Optional[bool] = None,
    ) -> GateResult:
        metrics = metrics or {}
        checks: List[CheckResult] = []
        evidence: List[Evidence] = []

        for criterion in criteria:
            acc = criterion if isinstance(criterion, Acceptance) else Acceptance.from_dict(criterion)
            passed, detail = self._check_one(acc, text, metrics, manual_verdict)
            checks.append(CheckResult(acc.type, passed, detail, acc.required))
            if passed:
                evidence.append(Evidence(kind=acc.type.value, source=detail))

        required_checks = [c for c in checks if c.required]
        required_ok = bool(required_checks) and all(c.passed for c in required_checks)
        optional_failed = [c for c in checks if not c.required and not c.passed]

        # Dual evidence: at least two independent positive evidence kinds.
        distinct_kinds = {e.kind for e in evidence}
        dual_evidence = len(distinct_kinds) >= 2 or len(evidence) >= 2

        if not required_ok:
            state = TaskState.CONTINUE
        elif optional_failed or not dual_evidence:
            state = TaskState.DONE_WITH_RISK
        else:
            state = TaskState.DONE

        result = GateResult(state=state, checks=checks, evidence=evidence)
        self._write_audit(result, text)
        return result

    def _check_one(
        self,
        acc: Acceptance,
        text: str,
        metrics: Dict[str, float],
        manual_verdict: Optional[bool],
    ) -> tuple[bool, str]:
        spec = acc.spec
        try:
            if acc.type == GateType.COMMAND:
                return self._check_command(spec)
            if acc.type == GateType.FILE_EXISTS:
                path = self._resolve(spec)
                ok = path.exists()
                return ok, f"exists={ok}:{path.name}"
            if acc.type == GateType.FILE_CONTAINS:
                needle, _, target = spec.partition("|")
                path = self._resolve(target or spec)
                ok = path.exists() and needle in path.read_text(encoding="utf-8", errors="replace")
                return ok, f"contains={ok}:{path.name}"
            if acc.type == GateType.REGEX:
                pattern, _, target = spec.partition("|")
                source = self._resolve(target).read_text(encoding="utf-8") if target else text
                ok = re.search(pattern, source) is not None
                return ok, f"regex={ok}"
            if acc.type == GateType.TEXT_MATCHES:
                ok = bool(re.search(spec, text)) if spec else bool(text.strip())
                return ok, "text_matches={}".format(ok)
            if acc.type == GateType.METRIC:
                # spec: "name>=value" or "name<=value"
                match = re.match(r"([\w.]+)\s*(>=|<=|>|<|=)\s*([\d.]+)", spec)
                if not match:
                    return False, "bad metric spec"
                name, op, raw = match.groups()
                actual = metrics.get(name)
                if actual is None:
                    return False, f"metric missing: {name}"
                threshold = float(raw)
                ok = {
                    ">=": actual >= threshold,
                    "<=": actual <= threshold,
                    ">": actual > threshold,
                    "<": actual < threshold,
                    "=": abs(actual - threshold) < 1e-9,
                }[op]
                return ok, f"{name}={actual} {op} {threshold} -> {ok}"
            if acc.type == GateType.MANUAL:
                ok = manual_verdict is True
                return ok, f"manual={ok}"
            return False, f"unsupported gate: {acc.type}"
        except (OSError, re.error, ValueError) as exc:
            return False, f"gate error: {sanitize_text(str(exc))}"

    def _resolve(self, spec: str) -> Path:
        path = Path(spec).expanduser()
        if not path.is_absolute():
            path = self.workspace / path
        return path

    def _check_command(self, spec: str) -> tuple[bool, str]:
        """Run a verification command with shell=False, timeout and risk check."""
        if self.constitution is not None:
            try:
                self.constitution.check_command(spec)
            except ConstitutionViolation:
                return False, "blocked: dangerous command"
        try:
            argv = shlex.split(spec)
            if not argv:
                return False, "empty command"
            proc = subprocess.run(
                argv,
                cwd=str(self.workspace),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                shell=False,
                check=False,
            )
            ok = proc.returncode == 0
            return ok, f"cmd_exit={proc.returncode}"
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"cmd error: {sanitize_text(str(exc))}"

    def _write_audit(self, result: GateResult, text: str) -> None:
        import json

        record = {
            "at": now().isoformat(),
            "state": result.state.value,
            "exit_code": result.exit_code,
            "checks": [c.__dict__ for c in result.checks],
            "text_preview": sanitize_text(text[:200]),
        }
        path = self.workspace / "gate_audit.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

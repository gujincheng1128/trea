"""Six-stage closed loop + resumable pipeline state + budget guards + 4-state completion."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .config import Config
from .types import Acceptance, Complexity, GateResult, PhaseRecord, PipelineState, TaskResult, TaskState
from .utils import atomic_write_json, classify_complexity, read_json

PHASES = ["observe", "reuse", "execute", "reflect", "deposit", "flow"]


class Workflow:
    def __init__(self, workspace: Path, config: Config, gate: Any, constitution: Any):
        self.config = config
        self.gate = gate
        self.constitution = constitution
        self.state_path = workspace / "pipeline_state.json"
        self.workspace = workspace

    def _new_state(self, task_id: str) -> PipelineState:
        return PipelineState(
            schema=2,
            task_id=task_id,
            phases=[PhaseRecord(name=p) for p in PHASES],
        )

    def _load_state(self, task_id: str) -> PipelineState:
        data = read_json(self.state_path, None)
        if isinstance(data, dict) and data.get("task_id") == task_id and data.get("schema") == 2:
            try:
                return PipelineState(
                    schema=2,
                    task_id=str(data["task_id"]),
                    phases=[PhaseRecord(**p) for p in data.get("phases", [])],
                    verdict=str(data.get("verdict", "")),
                    last_output=str(data.get("last_output", "")),
                )
            except (TypeError, KeyError):
                pass
        return self._new_state(task_id)

    def _persist(self, state: PipelineState) -> None:
        atomic_write_json(
            self.state_path,
            {
                "schema": state.schema,
                "task_id": state.task_id,
                "phases": [p.__dict__ for p in state.phases],
                "verdict": state.verdict,
                "last_output": state.last_output,
                "updated_at": state.updated_at.isoformat(),
            },
        )

    def run(
        self,
        task: str,
        criteria: Sequence[Acceptance | Dict[str, Any]],
        execute: Callable[[str], str],
        task_id: Optional[str] = None,
        resume: bool = True,
        metrics: Optional[Dict[str, float]] = None,
    ) -> TaskResult:
        """Execute the six stages with budget guards; resumes from pipeline_state.json.

        `execute` is injected by the host; core never shells out implicitly.
        `metrics` feeds metric-type acceptance criteria (e.g. coverage>=80).
        """
        task_id = task_id or hashlib.sha256(task.encode("utf-8")).hexdigest()[:12]
        state = self._load_state(task_id) if resume else self._new_state(task_id)
        complexity = classify_complexity(task)
        max_rounds = int(self.config.get("max_rounds", 10))
        max_tool_calls = int(self.config.get("max_tool_calls", 50))
        max_runtime = float(self.config.get("max_runtime_seconds", 3600))
        started = time.monotonic()
        tool_calls = 0
        rounds = 0
        completed_names: List[str] = [p.name for p in state.phases if p.status == "done"]
        output = state.last_output  # resume keeps real evidence for the gate

        while rounds < max_rounds and time.monotonic() - started < max_runtime:
            rounds += 1
            pending = state.next_pending()
            if pending is None:
                break
            if complexity == Complexity.LOW.value and pending.name in ("observe", "reuse"):
                pending.status = "done"
                completed_names.append(pending.name)
                self._persist(state)
                continue
            pending.status = "running"
            pending.attempts += 1
            self._persist(state)
            try:
                if pending.name == "execute":
                    if tool_calls >= max_tool_calls:
                        state.verdict = "BLOCKED:tool_budget"
                        self._persist(state)
                        return TaskResult(state=TaskState.BLOCKED, message=state.verdict, phases_completed=completed_names)
                    tool_calls += 1
                    output = execute(task)
                    state.last_output = output
                    self.constitution.check_path(self.workspace, write=False)
                elif pending.name == "observe":
                    self.constitution.enforce(task)
                # reflect / deposit / flow are orchestrated by Engine after gate
                pending.status = "done"
                completed_names.append(pending.name)
                self._persist(state)
            except Exception as exc:  # noqa: BLE001 - host executor may raise anything
                pending.status = "failed"
                state.verdict = f"FAIL:{type(exc).__name__}"
                self._persist(state)
                if isinstance(exc, (PermissionError, TimeoutError)):
                    return TaskResult(state=TaskState.BLOCKED, message=str(exc), phases_completed=completed_names)
                return TaskResult(state=TaskState.CONTINUE, message=str(exc), phases_completed=completed_names)

        if not state.is_complete():
            return TaskResult(
                state=TaskState.BLOCKED if rounds >= max_rounds else TaskState.CONTINUE,
                message="budget exhausted or phases pending",
                phases_completed=completed_names,
            )

        # Gate decides completion; workflow never declares DONE itself.
        gate_result: GateResult = self.gate.evaluate(criteria, text=output, metrics=metrics)
        state.verdict = gate_result.state.value.upper()
        self._persist(state)
        return TaskResult(
            state=gate_result.state,
            phases_completed=completed_names,
            message=f"gate_exit={gate_result.exit_code}",
        )

    def status(self) -> Dict[str, Any]:
        data = read_json(self.state_path, {})
        if not isinstance(data, dict):
            return {"task_id": "", "verdict": "", "phases": []}
        return {
            "task_id": data.get("task_id", ""),
            "verdict": data.get("verdict", ""),
            "phases": [p.get("name") for p in data.get("phases", []) if p.get("status") == "done"],
        }

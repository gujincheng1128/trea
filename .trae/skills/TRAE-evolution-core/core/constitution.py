"""Constitution governance: 5-level risk, command/path interception, audit, guarded write/rollback."""

from __future__ import annotations

import fnmatch
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .config import Config
from .types import (
    ConstitutionAction,
    ConstitutionViolation,
    RollbackError,
    RiskLevel,
    now,
)
from .utils import atomic_write_json, sanitize_dict, sanitize_text


class Constitution:
    def __init__(self, workspace: Path, config: Config):
        self.workspace = workspace
        self.config = config
        self.audit_path = workspace / "constitution.jsonl"
        self.backup_root = workspace / ".rollback"
        self.workspace.mkdir(parents=True, exist_ok=True)

    # -------- command interception -------- #
    def check_command(self, command: str) -> ConstitutionAction:
        banned = [str(x) for x in self.config.get("constitution.banned_commands", [])]
        lowered = command.lower().strip()
        for pattern in banned:
            if pattern.lower() in lowered or fnmatch.fnmatch(lowered, pattern.lower()):
                violation = ConstitutionViolation(
                    f"banned command pattern: {pattern}", RiskLevel.CRITICAL
                )
                self.audit("command", command, ConstitutionAction.BLOCK, violation.risk)
                raise violation
        action = ConstitutionAction.AUDIT
        self.audit("command", command, action, RiskLevel.LOW)
        return action

    # -------- path interception -------- #
    def check_path(self, path: Path | str, write: bool = True) -> ConstitutionAction:
        candidate = Path(path).expanduser()
        text = str(candidate).lower().replace("\\", "/")
        protected = [str(x).lower() for x in self.config.get("constitution.protected_paths", [])]
        for pattern in protected:
            if text == pattern or text.startswith(pattern.rstrip("/") + "/"):
                violation = ConstitutionViolation(
                    f"protected path: {candidate}", RiskLevel.CRITICAL
                )
                self.audit("path", str(candidate), ConstitutionAction.BLOCK, violation.risk)
                raise violation
        if write and not self._within_workspace(candidate):
            violation = ConstitutionViolation(
                f"write outside workspace: {candidate}", RiskLevel.HIGH
            )
            self.audit("path", str(candidate), ConstitutionAction.BLOCK, violation.risk)
            raise violation
        action = ConstitutionAction.AUDIT if write else ConstitutionAction.ALLOW
        self.audit("path", str(candidate), action, RiskLevel.LOW)
        return action

    def _within_workspace(self, path: Path) -> bool:
        try:
            path.resolve().relative_to(self.workspace.resolve())
            return True
        except ValueError:
            return False

    # -------- risk level -------- #
    def classify_risk(self, text: str) -> RiskLevel:
        patterns: Dict[RiskLevel, Tuple[str, ...]] = {
            RiskLevel.CRITICAL: (r"rm\s+-rf\s+/", r"mkfs", r"diskpart", r"format\s+c:"),
            RiskLevel.HIGH: (r"drop\s+table", r"delete\s+from", r"sudo\s+rm", r"chmod\s+777"),
            RiskLevel.MEDIUM: (r"\b(?:medical|金融|投资|医疗|法律)\b.*\b建议\b", r"api[_-]?key"),
            RiskLevel.LOW: (r"\bwarn\b", r"\bcaution\b"),
        }
        for level in (RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW):
            for pattern in patterns[level]:
                if re.search(pattern, text, re.IGNORECASE):
                    return level
        return RiskLevel.SAFE

    def requires_approval(self, risk: RiskLevel) -> bool:
        levels = self.config.get("constitution.require_approval_for", ["medium", "high"])
        return risk.value in levels or risk == RiskLevel.CRITICAL

    def enforce(self, text: str) -> Dict[str, Any]:
        """Return risk verdict; raises for critical regardless of approval flag."""
        risk = self.classify_risk(text)
        self.audit("content", text[:200], ConstitutionAction.AUDIT, risk)
        if risk == RiskLevel.CRITICAL:
            raise ConstitutionViolation("critical risk action rejected", risk)
        return {
            "risk": risk.value,
            "requires_approval": self.requires_approval(risk),
            "action": ConstitutionAction.DRY_RUN.value if self.requires_approval(risk) else ConstitutionAction.ALLOW.value,
        }

    # -------- guarded write / rollback -------- #
    def guarded_write(self, path: Path, content: str) -> str:
        """Backup before write, atomically replace, return a rollback token."""
        target = Path(path).expanduser()
        self.check_path(target, write=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        token = f"rb_{now().strftime('%Y%m%d%H%M%S%f')}"
        backup_dir = self.backup_root / token
        backup_dir.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.copy2(str(target), str(backup_dir / target.name))
        meta = {"token": token, "target": str(target), "had_original": target.exists(), "at": now().isoformat()}
        atomic_write_json(backup_dir / "meta.json", meta)
        fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=str(target.parent))
        try:
            with __import__("os").fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                __import__("os").fsync(handle.fileno())
            __import__("os").replace(tmp, str(target))
        except BaseException:
            try:
                __import__("os").unlink(tmp)
            except OSError:
                pass
            raise
        self.audit("write", str(target), ConstitutionAction.AUDIT, RiskLevel.LOW)
        return token

    def rollback(self, token: str) -> bool:
        meta_path = self.backup_root / token / "meta.json"
        if not meta_path.exists():
            raise RollbackError(f"unknown rollback token: {token}")
        with meta_path.open("r", encoding="utf-8") as handle:
            meta = json.load(handle)
        target = Path(meta["target"])
        backup = meta_path.parent / target.name
        try:
            if meta.get("had_original") and backup.exists():
                shutil.copy2(str(backup), str(target))
            elif target.exists():
                target.unlink()
        except OSError as exc:
            raise RollbackError(f"rollback failed: {exc}") from exc
        self.audit("rollback", str(target), ConstitutionAction.AUDIT, RiskLevel.MEDIUM)
        return True

    # -------- audit -------- #
    def audit(self, kind: str, subject: str, action: ConstitutionAction, risk: RiskLevel) -> None:
        record = {
            "at": now().isoformat(),
            "kind": kind,
            "subject": sanitize_text(str(subject))[:300],
            "action": action.value,
            "risk": risk.value,
        }
        with self.audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(sanitize_dict(record), ensure_ascii=False) + "\n")

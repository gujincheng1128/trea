# -*- coding: utf-8 -*-
"""ConstitutionGuard：三域规则、路径/命令拦截、审计与写前回滚。

设计取舍：
- 规则是“默认拒绝 + 白名单根目录”，而不是黑名单穷举；
- 拒绝时给出可读原因与命中规则，便于上层转人工审批；
- 所有拦截都写审计日志，支持写入前备份与一键回滚。
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .types import GovernanceError
from .utils import atomic_write, now_iso

_PATH_ACTIONS = {"write", "edit", "delete", "move", "copy", "mkdir", "deploy"}
_COMMAND_ACTIONS = {"bash", "shell", "exec", "run"}


@dataclass
class Decision:
    allowed: bool
    action: str
    target: str = ""
    domain: str = "general"
    reason: str = ""
    rule: str = ""
    needs_approval: bool = False
    ts: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class Constitution:
    def __init__(self, config: Config):
        self.config = config
        self.section = config.section("constitution")
        self.enabled = bool(self.section.get("enabled", True))
        self.auto_approve = bool(self.section.get("auto_approve", False))
        self.audit_enabled = bool(self.section.get("audit", True))
        self.home = config.home
        self.audit_path = self.home / "logs" / "constitution.jsonl"
        self.backup_dir = self.home / ".backups"
        self._deny_cmd = [re.compile(p, re.IGNORECASE) for p in self.section.get("deny_commands", [])]
        self._domains: Dict[str, Any] = self.section.get("domains", {}) or {}

    # ------------------------------------------------------------------
    # 决策
    # ------------------------------------------------------------------
    def check(self, action: str, target: str = "", domain: str = "general",
              text: str = "") -> Decision:
        action = (action or "").strip().lower()
        domain = domain if domain in self._domains else "general"

        if not self.enabled:
            return self._record(Decision(True, action, target, domain, "宪法检查已禁用", "disabled"))

        # 1) 域规则：deny 优先
        domain_rules = self._domains.get(domain, {})
        haystack = f"{action} {target} {text}".lower()
        for bad in domain_rules.get("deny", []):
            if str(bad).lower() and str(bad).lower() in haystack:
                return self._record(Decision(
                    False, action, target, domain,
                    f"域 {domain} 禁止操作: {bad}", f"domain_deny:{bad}",
                ))
        allow = [str(x).lower() for x in domain_rules.get("allow", [])]
        if allow and action not in allow:
            return self._record(Decision(
                False, action, target, domain,
                f"域 {domain} 未授权动作: {action}", "domain_not_allowed",
            ))

        # 2) 命令拦截
        if action in _COMMAND_ACTIONS:
            for pattern in self._deny_cmd:
                if pattern.search(target or text):
                    return self._record(Decision(
                        False, action, target, domain,
                        f"命中危险命令规则: {pattern.pattern}", "dangerous_command",
                    ))
            return self._record(Decision(True, action, target, domain, "命令未命中危险规则", "command_ok"))

        # 3) 路径拦截（写/删/移动）
        if action in _PATH_ACTIONS and target:
            path_decision = self._check_path(action, target, domain)
            return self._record(path_decision)

        return self._record(Decision(True, action, target, domain, "未命中限制规则", "default_allow"))

    def _check_path(self, action: str, target: str, domain: str) -> Decision:
        try:
            path = Path(target).expanduser()
            resolved = path.resolve(strict=False)
        except (OSError, ValueError, RuntimeError) as exc:
            return Decision(False, action, target, domain, f"路径非法: {exc}", "invalid_path")

        for denied in self.section.get("deny_paths", []):
            try:
                if resolved.is_relative_to(Path(str(denied)).expanduser().resolve(strict=False)):
                    return Decision(False, action, target, domain,
                                    f"目标位于受保护目录: {denied}", "protected_path")
            except (OSError, ValueError):
                continue

        roots = [str(p) for p in self.section.get("allow_roots", [])] or ["~"]
        for root in roots:
            try:
                root_path = Path(root).expanduser().resolve(strict=False)
                if resolved.is_relative_to(root_path):
                    return Decision(True, action, target, domain, f"位于白名单根目录 {root}", "path_allowed")
            except (OSError, ValueError):
                continue

        if self.auto_approve:
            return Decision(True, action, target, domain, "auto_approve 放行", "path_auto_approved")
        return Decision(False, action, target, domain,
                        "目标不在白名单根目录内，需人工审批", "needs_approval", True)

    def _record(self, decision: Decision) -> Decision:
        decision.ts = now_iso()
        if self.audit_enabled:
            try:
                self.audit_path.parent.mkdir(parents=True, exist_ok=True)
                line = json.dumps(decision.to_dict(), ensure_ascii=False)
                with open(self.audit_path, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(line + "\n")
            except OSError:
                # 审计失败不应阻断主流程，但决策本身保持原样
                pass
        return decision

    def require(self, action: str, target: str = "", domain: str = "general",
                text: str = "") -> Decision:
        decision = self.check(action, target, domain, text)
        if not decision.allowed:
            raise GovernanceError(f"{decision.reason} (rule={decision.rule})")
        return decision

    # ------------------------------------------------------------------
    # 写前备份 / 回滚
    # ------------------------------------------------------------------
    def guarded_write(self, path: str | Path, content: str, domain: str = "general") -> Optional[str]:
        target = Path(path).expanduser().resolve(strict=False)
        self.require("write", str(target), domain)
        token = None
        if target.exists() and target.is_file():
            token = self._backup(target)
        atomic_write(target, content)
        return token

    def _backup(self, target: Path) -> str:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        token = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{target.name}"
        dest = self.backup_dir / token
        shutil.copy2(target, dest)
        meta = {"token": token, "source": str(target), "ts": now_iso()}
        (self.backup_dir / f"{token}.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return token

    def rollback(self, token: str) -> bool:
        if not token:
            return False
        meta_path = self.backup_dir / f"{token}.json"
        data_path = self.backup_dir / token
        if not meta_path.exists() or not data_path.exists():
            raise GovernanceError(f"找不到备份: {token}")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            target = Path(meta["source"])
            atomic_write(target, data_path.read_text(encoding="utf-8"))
            return True
        except (OSError, KeyError, json.JSONDecodeError) as exc:
            raise GovernanceError(f"回滚失败 {token}: {exc}") from exc

    def list_backups(self, limit: int = 20) -> List[Dict[str, Any]]:
        if not self.backup_dir.exists():
            return []
        metas = sorted(self.backup_dir.glob("*.json"), key=lambda p: p.name, reverse=True)
        out = []
        for meta in metas[:limit]:
            try:
                out.append(json.loads(meta.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return out

    def audit_tail(self, limit: int = 20) -> List[Dict[str, Any]]:
        if not self.audit_path.exists():
            return []
        try:
            lines = self.audit_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for line in lines[-max(1, limit):]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

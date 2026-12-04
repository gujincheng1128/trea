"""
宪法约束系统 - 安全验证 + 权限白名单 + 操作审计

三定律：
1. 安全第一 - 写入前检查路径白名单
2. 数据不丢失 - trash > rm，操作可回滚
3. 主动但不打扰 - 尊重用户专注时间
"""

import os
import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass
from enum import Enum


class PermissionLevel(Enum):
    """权限级别"""

    FULL = "full"  # 完全访问
    READWRITE = "readwrite"  # 读写，不可删除
    READONLY = "readonly"  # 只读
    DENIED = "denied"  # 拒绝


class OperationType(Enum):
    """操作类型"""

    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    EXECUTE = "execute"


@dataclass
class AuditRecord:
    """审计记录"""

    timestamp: str
    operation: str
    path: str
    allowed: bool
    reason: str


class Constitution:
    """宪法约束系统"""

    def __init__(self):
        # 权限白名单 (统一路径配置 v3.0)
        self.whitelist = {
            # === 主工作区 ===
            "D:/AiSof/Dumate/.qianfan": PermissionLevel.FULL,
            "D:/AiSof/Dumate/工作区": PermissionLevel.FULL,
            # === 技能库 ===
            "D:/AiSof/skill": PermissionLevel.FULL,
        }

        # 安静时段
        self.quiet_hours = {
            "start": 23,  # 23:00
            "end": 8,  # 08:00
        }

        # 审计日志
        self.audit_log: List[AuditRecord] = []

        # 危险操作关键词
        self.dangerous_patterns = [
            "rm -rf",
            "del /s",
            "format",
            "drop table",
            "truncate",
            "delete from",
            "mkfs",
            "dd if=",
        ]

    def check_permission(self, path: str, operation: OperationType) -> Tuple[bool, str]:
        """检查权限

        Args:
            path: 目标路径
            operation: 操作类型

        Returns:
            (是否允许, 原因)
        """
        # 规范化路径
        normalized_path = self._normalize_path(path)

        # 检查白名单
        for whitelist_path, level in self.whitelist.items():
            normalized_whitelist = self._normalize_path(whitelist_path)

            if normalized_path.startswith(normalized_whitelist):
                # 在白名单中
                if level == PermissionLevel.FULL:
                    return True, "白名单完全访问"
                elif level == PermissionLevel.READWRITE:
                    if operation in [OperationType.READ, OperationType.WRITE]:
                        return True, "白名单读写权限"
                    else:
                        return False, "白名单禁止删除操作"
                elif level == PermissionLevel.READONLY:
                    if operation == OperationType.READ:
                        return True, "白名单只读权限"
                    else:
                        return False, "白名单禁止写操作"

        # 不在白名单中
        return False, "路径不在白名单中，需要用户确认"

    def check_safety(self, command: str) -> Tuple[bool, str]:
        """检查命令安全性

        Args:
            command: 要执行的命令

        Returns:
            (是否安全, 原因)
        """
        command_lower = command.lower()

        for pattern in self.dangerous_patterns:
            if pattern in command_lower:
                return False, f"检测到危险操作: {pattern}"

        return True, "命令安全"

    def check_quiet_hours(self) -> bool:
        """检查是否在安静时段

        Returns:
            是否在安静时段
        """
        now = datetime.now()
        hour = now.hour

        if self.quiet_hours["start"] <= hour or hour < self.quiet_hours["end"]:
            return True

        return False

    def record_audit(self, operation: str, path: str, allowed: bool, reason: str):
        """记录审计日志"""
        record = AuditRecord(
            timestamp=datetime.now().isoformat(),
            operation=operation,
            path=path,
            allowed=allowed,
            reason=reason,
        )
        self.audit_log.append(record)

    def get_audit_log(self, limit: int = 100) -> List[Dict]:
        """获取审计日志"""
        return [
            {
                "timestamp": r.timestamp,
                "operation": r.operation,
                "path": r.path,
                "allowed": r.allowed,
                "reason": r.reason,
            }
            for r in self.audit_log[-limit:]
        ]

    def add_to_whitelist(
        self, path: str, level: PermissionLevel = PermissionLevel.FULL
    ):
        """添加路径到白名单"""
        normalized = self._normalize_path(path)
        self.whitelist[normalized] = level

    def remove_from_whitelist(self, path: str):
        """从白名单移除路径"""
        normalized = self._normalize_path(path)
        if normalized in self.whitelist:
            del self.whitelist[normalized]

    def get_whitelist(self) -> Dict[str, str]:
        """获取白名单列表"""
        return {path: level.value for path, level in self.whitelist.items()}

    def _normalize_path(self, path: str) -> str:
        """规范化路径"""
        # 统一斜杠方向
        normalized = path.replace("\\", "/")
        # 移除末尾斜杠
        normalized = normalized.rstrip("/")
        # 转小写（Windows不区分大小写）
        normalized = normalized.lower()
        return normalized

    def validate_operation(
        self, operation: str, path: str = None, command: str = None
    ) -> Tuple[bool, str]:
        """验证操作

        综合检查权限和安全性

        Args:
            operation: 操作类型
            path: 目标路径（可选）
            command: 要执行的命令（可选）

        Returns:
            (是否允许, 原因)
        """
        # 检查命令安全性
        if command:
            is_safe, safety_reason = self.check_safety(command)
            if not is_safe:
                self.record_audit(operation, path or "", False, safety_reason)
                return False, safety_reason

        # 检查路径权限
        if path:
            op_type = self._map_operation_type(operation)
            is_allowed, permission_reason = self.check_permission(path, op_type)

            self.record_audit(operation, path, is_allowed, permission_reason)

            if not is_allowed:
                return False, permission_reason

        return True, "操作验证通过"

    def _map_operation_type(self, operation: str) -> OperationType:
        """映射操作类型"""
        operation_lower = operation.lower()

        if "read" in operation_lower or "get" in operation_lower:
            return OperationType.READ
        elif (
            "write" in operation_lower
            or "create" in operation_lower
            or "update" in operation_lower
        ):
            return OperationType.WRITE
        elif "delete" in operation_lower or "remove" in operation_lower:
            return OperationType.DELETE
        elif "execute" in operation_lower or "run" in operation_lower:
            return OperationType.EXECUTE
        else:
            return OperationType.READ  # 默认只读


# 全局实例
_constitution = None


def get_constitution() -> Constitution:
    """获取宪法实例"""
    global _constitution
    if _constitution is None:
        _constitution = Constitution()
    return _constitution


def check_permission(path: str, operation: str = "read") -> Tuple[bool, str]:
    """检查权限的便捷函数"""
    constitution = get_constitution()
    op_type = constitution._map_operation_type(operation)
    return constitution.check_permission(path, op_type)


def validate_operation(
    operation: str, path: str = None, command: str = None
) -> Tuple[bool, str]:
    """验证操作的便捷函数"""
    constitution = get_constitution()
    return constitution.validate_operation(operation, path, command)


if __name__ == "__main__":
    # 测试
    constitution = Constitution()

    # 测试权限检查
    test_paths = [
        ("D:/AiSof/Dumate/工作区/test.txt", "write"),
        ("C:/Windows/System32", "write"),
        ("D:/AiSof/skill/test.py", "delete"),
    ]

    for path, operation in test_paths:
        allowed, reason = constitution.check_permission(
            path, constitution._map_operation_type(operation)
        )
        print(f"\n路径: {path}")
        print(f"操作: {operation}")
        print(f"允许: {allowed}")
        print(f"原因: {reason}")

    # 测试安全检查
    test_commands = [
        "ls -la",
        "rm -rf /",
        "python script.py",
    ]

    for cmd in test_commands:
        is_safe, reason = constitution.check_safety(cmd)
        print(f"\n命令: {cmd}")
        print(f"安全: {is_safe}")
        print(f"原因: {reason}")

    # 测试安静时段
    is_quiet = constitution.check_quiet_hours()
    print(f"\n安静时段: {is_quiet}")

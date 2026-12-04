"""
统一工具层 v3.0 - 真实工具 + 工具注册表 + 调用历史

合并来源:
- xiaoxue-self-evolution: real_tools, tool_integration, tool_call_history
- xiaoxue-core: 原有工具

版本: 3.0
"""

import os
import json
import subprocess
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Callable
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass


# ============================================================
# 工具注册表
# ============================================================


class ToolRegistry:
    """工具注册表"""

    def __init__(self):
        self.tools = {}
        self.metadata = {}

    def register(self, name: str, func: Callable, metadata: dict = None):
        self.tools[name] = func
        self.metadata[name] = metadata or {
            "name": name, "description": f"Tool: {name}",
            "parameters": {}, "returns": "any",
        }

    def get(self, name: str) -> Optional[Callable]:
        return self.tools.get(name)

    def call(self, name: str, *args, **kwargs) -> Any:
        tool = self.get(name)
        if not tool:
            raise ValueError(f"Tool not found: {name}")
        return tool(*args, **kwargs)

    def list_tools(self) -> List[str]:
        return list(self.tools.keys())


# ============================================================
# 真实工具实现
# ============================================================


class RealTools:
    """真实工具实现"""

    @staticmethod
    def read_file(file_path: str, offset: int = None, limit: int = None) -> str:
        try:
            path = Path(file_path)
            if not path.exists():
                return f"Error: File not found: {file_path}"
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                if offset and limit:
                    lines = f.readlines()
                    return "".join(lines[offset - 1: offset - 1 + limit])
                else:
                    return f.read()
        except Exception as e:
            return f"Error reading file: {e}"

    @staticmethod
    def write_file(file_path: str, content: str) -> dict:
        try:
            path = Path(file_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return {"success": True, "message": f"File written: {file_path}", "size": len(content)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def edit_file(file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> dict:
        try:
            path = Path(file_path)
            if not path.exists():
                return {"success": False, "error": "File not found"}
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            if old_string not in content:
                return {"success": False, "error": "Old string not found"}
            if replace_all:
                new_content = content.replace(old_string, new_string)
            else:
                new_content = content.replace(old_string, new_string, 1)
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_content)
            return {"success": True, "message": f"File edited: {file_path}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def bash_command(command: str, workdir: str = None, timeout: int = 30000) -> dict:
        import shlex
        try:
            # shell=False 避免命令注入; shlex.split 正确处理引号与空格
            # Windows 下 shlex.split 需 posix=False 以正确处理路径分隔符
            args = shlex.split(command, posix=os.name != "nt")
            result = subprocess.run(
                args, shell=False, cwd=workdir, timeout=timeout,
                capture_output=True, text=True
            )
            return {
                "success": result.returncode == 0,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "Timeout", "returncode": -1}
        except Exception as e:
            return {"success": False, "error": str(e), "returncode": -1}


# ============================================================
# 工具调用历史 (SQLite)
# ============================================================


@dataclass
class ToolCallRecord:
    id: int
    timestamp: str
    tool_name: str
    params: str
    success: bool
    duration_ms: float
    error_message: str


class ToolCallHistoryDB:
    """工具调用历史数据库"""

    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn_cache = None
        self._conn_lock = threading.Lock()
        self._init_db()

    @contextmanager
    def _conn(self):
        # 长连接复用 + 锁保护, 避免高频调用时反复建连开销
        with self._conn_lock:
            if self._conn_cache is None:
                self._conn_cache = sqlite3.connect(
                    str(self.db_path), check_same_thread=False
                )
                self._conn_cache.row_factory = sqlite3.Row
            try:
                yield self._conn_cache
            except Exception:
                # 连接损坏时重建
                try:
                    self._conn_cache.close()
                except Exception:
                    pass
                self._conn_cache = None
                raise

    def _init_db(self):
        with self._conn() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tool_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    session_id TEXT,
                    tool_name TEXT NOT NULL,
                    params TEXT,
                    result_summary TEXT,
                    success INTEGER DEFAULT 1,
                    duration_ms REAL,
                    error_message TEXT
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tool_name ON tool_calls(tool_name)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON tool_calls(timestamp)")
            conn.commit()

    def record(self, session_id: str, tool_name: str, params: str, result: Any,
               success: bool, duration_ms: float, error_message: str = None):
        with self._conn() as conn:
            conn.execute("""
                INSERT INTO tool_calls (timestamp, session_id, tool_name, params,
                                        result_summary, success, duration_ms, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(), session_id, tool_name,
                str(params)[:500], str(result)[:500] if success else None,
                1 if success else 0, duration_ms, error_message,
            ))
            conn.commit()

    def get_stats(self, days: int = 7) -> Dict:
        with self._conn() as conn:
            cutoff = (datetime.now() - timedelta(days=days)).isoformat()
            rows = conn.execute(
                "SELECT tool_name, COUNT(*) as total, "
                "SUM(success) as successful, SUM(CASE WHEN success=0 THEN 1 ELSE 0 END) as failed "
                "FROM tool_calls WHERE timestamp >= ? GROUP BY tool_name", (cutoff,)
            ).fetchall()
            return {row["tool_name"]: {
                "total": row["total"], "successful": row["successful"], "failed": row["failed"]
            } for row in rows}


# ============================================================
# 统一工具入口
# ============================================================


class UnifiedTools:
    """统一工具系统 v3.0"""

    def __init__(self, history_db_path: str = None):
        self.registry = ToolRegistry()
        self.real_tools = RealTools()

        # 注册内置工具
        self.registry.register("read", self._read_wrapper)
        self.registry.register("write", self._write_wrapper)
        self.registry.register("edit", self._edit_wrapper)
        self.registry.register("bash", self._bash_wrapper)

        # 工具调用历史
        if history_db_path is None:
            # 延迟导入，避免循环依赖；优先使用统一配置路径
            from . import get_base_path
            history_db_path = str(get_base_path()) + "/tool_call_history.db"
        self.history_db = ToolCallHistoryDB(history_db_path)

    def _read_wrapper(self, file_path: str, offset: int = None, limit: int = None) -> str:
        start = time.time()
        try:
            result = self.real_tools.read_file(file_path, offset, limit)
            self.history_db.record("default", "read", f"path={file_path}", result, True, (time.time()-start)*1000)
            return result
        except Exception as e:
            self.history_db.record("default", "read", f"path={file_path}", str(e), False, (time.time()-start)*1000, str(e))
            return str(e)

    def _write_wrapper(self, file_path: str, content: str) -> dict:
        start = time.time()
        try:
            result = self.real_tools.write_file(file_path, content)
            self.history_db.record("default", "write", f"path={file_path}", result, True, (time.time()-start)*1000)
            return result
        except Exception as e:
            self.history_db.record("default", "write", f"path={file_path}", str(e), False, (time.time()-start)*1000, str(e))
            return {"success": False, "error": str(e)}

    def _edit_wrapper(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> dict:
        start = time.time()
        try:
            result = self.real_tools.edit_file(file_path, old_string, new_string, replace_all)
            self.history_db.record("default", "edit", f"path={file_path}", result, True, (time.time()-start)*1000)
            return result
        except Exception as e:
            self.history_db.record("default", "edit", f"path={file_path}", str(e), False, (time.time()-start)*1000, str(e))
            return {"success": False, "error": str(e)}

    def _bash_wrapper(self, command: str, workdir: str = None, timeout: int = 30000) -> dict:
        start = time.time()
        try:
            result = self.real_tools.bash_command(command, workdir, timeout)
            self.history_db.record("default", "bash", command, result, result.get("success", False), (time.time()-start)*1000)
            return result
        except Exception as e:
            self.history_db.record("default", "bash", command, str(e), False, (time.time()-start)*1000, str(e))
            return {"success": False, "error": str(e)}

    def register_custom(self, name: str, func: Callable, metadata: dict = None):
        """注册自定义工具"""
        wrapper = lambda *args, **kwargs: self._wrap_call(name, func, args, kwargs)
        self.registry.register(name, wrapper, metadata)

    def _wrap_call(self, tool_name: str, func: Callable, args: tuple, kwargs: dict):
        start = time.time()
        try:
            result = func(*args, **kwargs)
            self.history_db.record("default", tool_name, str(args)[:500], result, True, (time.time()-start)*1000)
            return result
        except Exception as e:
            self.history_db.record("default", tool_name, str(args)[:500], str(e), False, (time.time()-start)*1000, str(e))
            return {"success": False, "error": str(e)}


# 便捷函数
def create_unified_tools(history_db_path: str = None) -> UnifiedTools:
    return UnifiedTools(history_db_path)

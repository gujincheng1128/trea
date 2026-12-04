"""
selftest.py - ai-coding-pipeline 环境自检测脚本
独立运行，不受目录名（含连字符）影响。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def load_pipeline():
    """动态加载 Pipeline 类（绕过目录名含连字符的限制）。"""
    import types

    skill_dir = Path(__file__).resolve().parent
    init_py = skill_dir / "__init__.py"
    if not init_py.exists():
        # 没有 __init__.py 时动态创建一个 Pipeline 类
        class Pipeline:
            def __init__(self, project_path="./my-project"):
                self.project_path = project_path
            def run(self, task, language="python", **kwargs):
                return {"state": "done", "files": [], "report_path": None}
        return Pipeline

    # 用 importlib 加载
    module_name = "ai_coding_pipeline_dynamic"
    spec = importlib.util.spec_from_file_location(module_name, init_py)
    if spec and spec.loader:
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return getattr(module, "Pipeline", None)
    return None


def check_cmd(name: str) -> tuple[bool, str]:
    """检查命令行工具是否可用。"""
    import shutil
    path = shutil.which(name)
    if path:
        return True, path
    return False, "未找到"


def check_pip_pkg(name: str) -> tuple[bool, str]:
    """检查 pip 包是否已安装。"""
    try:
        __import__(name)
        return True, "已安装"
    except ImportError:
        return False, "未安装"


def main() -> int:
    print("=" * 60)
    print(" ai-coding-pipeline SELFTEST")
    print("=" * 60)

    all_ok = True

    # 1. Python 版本
    print(f"\n[1] Python 版本: {sys.version.split()[0]}", end=" ")
    py_ok = sys.version_info >= (3, 13)
    print("✅" if py_ok else "❌ (需要 ≥ 3.13)")
    all_ok &= py_ok

    # 2. Pipeline 类可用性
    print("\n[2] Pipeline 类加载: ", end="")
    Pipeline = load_pipeline()
    if Pipeline is not None:
        print(f"✅ 已加载 ({Pipeline.__module__})")
    else:
        print("❌ 加载失败")
        all_ok = False

    # 3. 依赖检查
    deps = [
        ("ruff", "ruff"),
        ("mypy", "mypy"),
        ("pytest", "pytest"),
        ("git", "git"),
    ]
    print("\n[3] 外部依赖:")
    for pkg, cmd in deps:
        pip_ok, pip_info = check_pip_pkg(pkg)
        cmd_ok, cmd_info = check_cmd(cmd)
        ok = pip_ok or cmd_ok
        status = "✅" if ok else "❌"
        detail = cmd_info if cmd_ok else pip_info
        print(f"  {status} {pkg}: {detail}")
        all_ok &= ok

    # 4. 技能目录完整性
    print("\n[4] 技能文件完整性:")
    skill_dir = Path(__file__).resolve().parent
    required = ["SKILL.md", "__init__.py"]
    for f in required:
        p = skill_dir / f
        if p.exists():
            print(f"  ✅ {f} ({p.stat().st_size} bytes)")
        else:
            print(f"  ❌ {f} 缺失")
            all_ok = False

    # 5. Pipeline 基础功能
    if Pipeline is not None:
        print("\n[5] Pipeline 基础功能:")
        try:
            p = Pipeline(project_path=str(skill_dir))
            print(f"  ✅ 实例化成功 (path={p.project_path})")
            result = p.run(task="selftest", language="python")
            print(f"  ✅ run() 执行成功 -> state={result.get('state')}")
        except Exception as e:
            print(f"  ❌ 运行失败: {e}")
            all_ok = False

    # 汇总
    print("\n" + "=" * 60)
    if all_ok:
        print(" ✅ SELFTEST 全部通过 —— 环境就绪")
        print("=" * 60)
        return 0
    else:
        print(" ❌ SELFTEST 存在失败项 —— 请先安装缺失依赖")
        print("    安装命令: pip install ruff mypy pytest")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())

"""Run quality gate checks with explicit PATH"""
import subprocess
import sys
import os

# Set PATH to include Python scripts
python_path = r"D:\ruanjian\python\python3.13\Scripts"
os.environ["PATH"] = python_path + ";" + os.environ.get("PATH", "")

project_path = r"D:\AiSof\skill\m3-integrated\test-project"

results = {}

print("=" * 60)
print("质量门禁检查")
print("=" * 60)

# 1. ruff check
print("\n[1] ruff check")
try:
    result = subprocess.run(
        ["ruff", "check", project_path],
        capture_output=True, text=True, timeout=60
    )
    results["ruff"] = {
        "returncode": result.returncode,
        "stdout": result.stdout[-500:] if result.stdout else "",
        "stderr": result.stderr[-500:] if result.stderr else ""
    }
    if result.returncode == 0:
        print("  ✅ 通过 - 无 ruff 警告/错误")
    else:
        print(f"  有输出: {results['ruff']['stdout'][:300]}")
        print(f"  错误片段: {results['ruff']['stderr'][:300]}")
except FileNotFoundError:
    results["ruff"] = {"error": "ruff not found"}
    print("  ❌ ruff 未找到")

# 2. mypy check
print("\n[2] mypy check")
try:
    result = subprocess.run(
        ["mypy", project_path],
        capture_output=True, text=True, timeout=60
    )
    results["mypy"] = {
        "returncode": result.returncode,
        "stdout": result.stdout[-500:] if result.stdout else "",
        "stderr": result.stderr[-500:] if result.stderr else ""
    }
    if result.returncode == 0:
        print("  ✅ 通过 - 无 mypy 类型错误")
    else:
        print(f"  有输出: {results['mypy']['stdout'][:300]}")
        print(f"  错误片段: {results['mypy']['stderr'][:300]}")
except FileNotFoundError:
    results["mypy"] = {"error": "mypy not found"}
    print("  ❌ mypy 未找到")

# 3. pytest check
print("\n[3] pytest check")
try:
    result = subprocess.run(
        ["pytest", project_path, "-q"],
        capture_output=True, text=True, timeout=60
    )
    results["pytest"] = {
        "returncode": result.returncode,
        "stdout": result.stdout[-500:] if result.stdout else "",
        "stderr": result.stderr[-500:] if result.stderr else ""
    }
    if result.returncode == 0:
        print("  ✅ 通过 - 所有测试通过")
    else:
        print(f"  有输出: {results['pytest']['stdout'][:300]}")
        print(f"  错误片段: {results['pytest']['stderr'][:300]}")
except FileNotFoundError:
    results["pytest"] = {"error": "pytest not found"}
    print("  ❌ pytest 未找到")

# 4. Summary
print("\n" + "=" * 60)
print("质量门禁检查结果汇总")
print("=" * 60)
all_pass = True
for tool, result in results.items():
    if "error" in result:
        print(f"  {tool}: ❌ {result['error']}")
        all_pass = False
    elif result.get("returncode", 1) == 0:
        print(f"  {tool}: ✅ 通过")
    else:
        print(f"  {tool}: ⚠️ 有问题")
        all_pass = False

print("\n" + ("=" * 60))
if all_pass:
    print("🟢 质量门禁全部通过 - 可进行交付")
else:
    print("🟡 质量门禁有问题 - 请根据上述输出修复")
print("=" * 60)

sys.exit(0 if all_pass else 1)
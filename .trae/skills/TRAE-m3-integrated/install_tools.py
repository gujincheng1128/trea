"""Install acceptance tools for m3-integrated"""
import subprocess
import sys

tools = ["ruff", "mypy", "pytest"]

print("开始安装验收工具...")
for tool in tools:
    print(f"\n正在安装 {tool}...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", tool],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print(f"  ✅ {tool} 安装成功")
    else:
        print(f"  ❌ {tool} 安装失败")
        print(f"  错误: {result.stderr[-200:]}")

print("\n" + "=" * 50)
print("安装完成")
print("=" * 50)
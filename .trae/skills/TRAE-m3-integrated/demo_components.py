"""Simple demonstration of m3-integrated components"""
from m3_integrated import M3Integrated, CodingEngine, MemorySystemSafe
import os

project_path = r"D:\AiSof\skill\m3-integrated\test-project"
os.makedirs(project_path, exist_ok=True)

print("=" * 60)
print("M3-INTEGRATED 组件演示")
print("=" * 60)

# 1. 创建 M3Integrated 实例
m3 = M3Integrated(project_path=project_path)
print(f"\n1. M3Integrated 初始化成功 (project_path: {m3.project_path})")

# 2. 检查核心属性
print(f"\n2. 核心属性:")
print(f"   - coding_engine: {hasattr(m3, 'coding_engine')}")
print(f"   - memory_system: {hasattr(m3, 'memory_system')}")
print(f"   - debug_engine: {hasattr(m3, 'debug_engine')}")

# 3. 检查 MemorySystemSafe
memory = MemorySystemSafe(project_path=project_path)
print(f"\n3. MemorySystemSafe 创建成功")
print(f"   - 目录: {memory.project_path}")

# 4. 尝试写入记忆
try:
    entry = memory.store(
        content="演示：m3-integrated 组件测试",
        tags=["demo", "integration"],
        importance=8,
    )
    print(f"   - 记忆存储成功: ID={entry.id}, 重要性={entry.importance}")
except Exception as e:
    print(f"   - 记忆存储模式: {type(e).__name__}: {str(e)[:80]}")

# 5. 列出目录结构
print(f"\n3. 项目目录结构:")
if os.path.exists(project_path):
    for item in sorted(os.listdir(project_path)):
        item_path = os.path.join(project_path, item)
        if os.path.isdir(item_path):
            print(f"   [目录] {item}")
        else:
            size = os.path.getsize(item_path) if os.path.getsize(item_path) < 1000 else f"{os.path.getsize(item_path)/1024:.1f}KB"
            print(f"   [文件] {item} ({size})")

print("\n" + "=" * 60)
print("组件演示完成")
print("=" * 60)
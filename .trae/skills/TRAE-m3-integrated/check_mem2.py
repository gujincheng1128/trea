"""Check MemorySystemSafe store method"""
import sys
sys.path.insert(0, r"D:\AiSof\skill\m3-integrated")

from pathlib import Path
from m3_integrated import MemorySystemSafe
import inspect

base = Path(r"D:\AiSof\skill\m3-integrated\test-project")
memory = MemorySystemSafe(base=base, fast_mode=False)

print("MemorySystemSafe.store 签名:")
print(inspect.signature(memory.store))

# 尝试不同的 store 调用方式
try:
    # 尝试无参数
    result = memory.store()
    print(f"\nstore() 无参成功: {result}")
except Exception as e:
    print(f"\nstore() 无参失败: {type(e).__name__}: {e}")

try:
    # 尝试传入字符串内容
    result = memory.store("演示内容")
    print(f"store('内容')成功: {result}")
except Exception as e:
    print(f"store('内容')失败: {type(e).__name__}: {e}")

try:
    # 尝试传入字典
    result = memory.store({"content": "演示内容"})
    print(f"store({{'content': ...}})成功: {result}")
except Exception as e:
    print(f"store({{'content': ...}})失败: {type(e).__name__}: {e}")

# 尝试 other_methods
print(f"\nmemory 属性: {dir(memory)}")
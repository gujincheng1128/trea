"""Check MemorySystemSafe initialization with correct params"""
import sys
sys.path.insert(0, r"D:\AiSof\skill\m3-integrated")

from pathlib import Path
from m3_integrated import MemorySystemSafe
import inspect

print("MemorySystemSafe.__init__ 签名:")
print(inspect.signature(MemorySystemSafe.__init__))

base = Path(r"D:\AiSof\skill\m3-integrated\test-project")

# 尝试不同的初始化方式
try:
    memory = MemorySystemSafe(base=base, fast_mode=False)
    print("\n带 base 参数初始化成功")
    
    # 尝试存储记忆
    entry = memory.store(
        content="演示：m3-integrated 组件测试",
        tags=["demo", "integration"],
        importance=8,
    )
    print(f"记忆存储成功: ID={entry.id}, 重要性={entry.importance}")
except Exception as e:
    print(f"\n初始化/存储失败: {type(e).__name__}: {e}")

# 尝试 fast_mode=True
try:
    memory2 = MemorySystemSafe(base=base, fast_mode=True)
    print("fast_mode=True 初始化成功")
except Exception as e:
    print(f"fast_mode=True 失败: {type(e).__name__}: {e}")
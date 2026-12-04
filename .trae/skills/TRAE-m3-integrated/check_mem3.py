"""Check MemorySystemStore with MemoryEntry"""
import sys
sys.path.insert(0, r"D:\AiSof\skill\m3-integrated")

from pathlib import Path
from m3_integrated import MemorySystemSafe, MemoryEntry
import json

base = Path(r"D:\AiSof\skill\m3-integrated\test-project")
memory = MemorySystemSafe(base=base, fast_mode=False)

# 创建 MemoryEntry
entry = MemoryEntry(
    content="演示：m3-integrated 组件测试",
    tags=["demo", "integration"],
    importance=8,
    layer="HOT",
)

print(f"MemoryEntry 创建成功: ID={entry.id}")

# 存储记忆
result = memory.store(entry)
print(f"存储结果: {result}")

# 回忆记忆
recalled = memory.recall("演示", k=5)
print(f"回忆结果: {recalled}")

# 统计
stats = memory.stats()
print(f"统计信息: {stats}")
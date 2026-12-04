"""Check full workflow with MemoryEntry and MemorySystemSafe"""
import sys
sys.path.insert(0, r"D:\AiSof\skill\m3-integrated")

from pathlib import Path
from m3_integrated import MemorySystemSafe, MemoryEntry
import json

base = Path(r"D:\AiSof\skill\m3-integrated\test-project")
memory = MemorySystemSafe(base=base, fast_mode=False)

# 创建 MemoryEntry - layer 是必需的第一个参数
entry = MemoryEntry(
    layer="HOT",
    content="演示：m3-integrated 组件测试",
    tags=["demo", "integration"],
    importance=8,
)

print(f"MemoryEntry 创建成功: layer={entry.layer}, content={entry.content[:20]}...")

# 存储记忆
result = memory.store(entry)
print(f"存储结果: {result}")

# 回忆记忆
recalled = memory.recall("演示", k=3)
print(f"回忆了 {len(recalled)} 条记忆")

# 批量写入
entries = [
    MemoryEntry(layer="WARM", content="决策1", tags=["tdd"], importance=7),
    MemoryEntry(layer="COLD", content="配置变更", tags=["setup"], importance=6),
]
memory.batch_write(entries)
print(f"批量写入了 {len(entries)} 条记忆")

# 统计
stats = memory.stats()
print(f"存储统计: {json.dumps(stats, ensure_ascii=False, indent=2)}")

print("\n✅ 内存系统演示完成")
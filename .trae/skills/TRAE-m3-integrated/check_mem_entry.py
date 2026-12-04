"""Check MemoryEntry initialization"""
import sys
sys.path.insert(0, r"D:\AiSof\skill\m3-integrated")

from pathlib import Path
from m3_integrated import MemoryEntry
import inspect

print("MemoryEntry.__init__ 签名:")
print(inspect.signature(MemoryEntry.__init__))

# 尝试不同的初始化方式
try:
    entry = MemoryEntry(content="测试内容", tags=["tag1"], importance=8, layer="HOT")
    print(f"\n完整参数初始化成功")
    print(f"  dir: {dir(entry)[:10]}")
except Exception as e:
    print(f"\n完整参数失败: {type(e).__name__}: {e}")

try:
    entry = MemoryEntry("测试内容")
    print(f"最简初始化成功")
    print(f"  dir: {dir(entry)[:10]}")
except Exception as e:
    print(f"最简初始化失败: {type(e).__name__}: {e}")
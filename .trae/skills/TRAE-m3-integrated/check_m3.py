"""Check M3Integrated attributes"""
from m3_integrated import M3Integrated
import os

project_path = r"D:\AiSof\skill\m3-integrated\test-project"
os.makedirs(project_path, exist_ok=True)

m3 = M3Integrated(project_path=project_path)

print("M3Integrated 实例属性:")
for attr in dir(m3):
    if not attr.startswith("__"):
        print(f"  - {attr}")

# Try to find the right way to run tasks
print("\n可用的运行方法:")
for attr in dir(m3):
    if "run" in attr.lower() or "code" in attr.lower() or "task" in attr.lower():
        if not attr.startswith("__"):
            print(f"  - {attr}")
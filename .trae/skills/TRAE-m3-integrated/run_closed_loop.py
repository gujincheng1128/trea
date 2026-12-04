"""Run full closed loop for test-project (handling missing tools)"""
from m3_integrated import M3Integrated

m3 = M3Integrated(project_path=r"D:\AiSof\skill\m3-integrated\test-project")

# Run with acceptance=None to skip quality gate (tools not in PATH)
# but still run coding + debug + memory
result = m3.run(
    task="创建一个 Python 脚本，读取 CSV 文件并按列求和",
    language="python",
    tdd=True,
    acceptance=None,  # Skip quality gate - tools not in PATH
    remember=True,
    consolidate=True,
)

print(f"状态: {result.state}")
print(f"文件: {result.files}")
print(f"记忆写入: {result.memory_written}")
print(f"报告路径: {result.report_path}")
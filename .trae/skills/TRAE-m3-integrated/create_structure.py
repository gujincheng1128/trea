"""Create the http-error-resilience directory structure"""
import os

base_dir = r"D:\AiSof\skill\m3-integrated"
he_dir = os.path.join(base_dir, "http-error-resilience")
scripts_dir = os.path.join(he_dir, "scripts")

# 创建目录
os.makedirs(he_dir, exist_ok=True)
os.makedirs(scripts_dir, exist_ok=True)

print(f"Created: {he_dir}")
print(f"Created: {scripts_dir}")

# 检查是否存在源文件
source_skill_md = r"D:\trae\Trae\.trae-cn\dot-trae-cn\skills\http-error-resilience\SKILL.md"
source_resilient = os.path.join(r"D:\trae\Trae\.trae-cn\dot-trae-cn\skills\http-error-resilience\scripts", "resilient_fetch.py")

# 复制文件
if os.path.isfile(source_skill_md):
    dest_skill_md = os.path.join(he_dir, "SKILL.md")
    with open(source_skill_md, "r", encoding="utf-8") as sf:
        content = sf.read()
    with open(dest_skill_md, "w", encoding="utf-8") as df:
        df.write(content)
    print(f"Copied: SKILL.md -> {dest_skill_md}")
else:
    print(f"⚠️ 源文件不存在: {source_skill_md}")

if os.path.isfile(source_resilient):
    dest_resilient = os.path.join(scripts_dir, "resilient_fetch.py")
    with open(source_resilient, "r", encoding="utf-8") as sf:
        content = sf.read()
    with open(dest_resilient, "w", encoding="utf-8") as df:
        df.write(content)
    print(f"Copied: resilient_fetch.py -> {dest_resilient}")
else:
    print(f"⚠️ 源文件不存在: {source_resilient}")

# 验证结构
print("\n--- 验证结构 ---")
print(f"he_dir exists: {os.path.isdir(he_dir)}")
print(f"scripts_dir exists: {os.path.isdir(scripts_dir)}")
print(f"SKILL.md exists: {os.path.isfile(os.path.join(he_dir, 'SKILL.md'))}")
print(f"resilient_fetch.py exists: {os.path.isfile(os.path.join(scripts_dir, 'resilient_fetch.py'))}")
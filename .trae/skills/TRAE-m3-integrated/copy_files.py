"""Copy http-error-resilience files to m3-integrated"""
import os, shutil

base = r"D:\AiSof\skill\m3-integrated"
he_dir = os.path.join(base, "http-error-resilience")
scripts_dir = os.path.join(he_dir, "scripts")

# 创建目录（已由上一步完成）
# os.makedirs(he_dir, exist_ok=True)
# os.makedirs(scripts_dir, exist_ok=True)

# 源路径
src_skill_md = r"D:\trae\Trae\.trae-cn\dot-trae-cn\skills\http-error-resilience\SKILL.md"
src_resilient = os.path.join(r"D:\trae\Trae\.trae-cn\dot-trae-cn\skills\http-error-resilience\scripts", "resilient_fetch.py")

# 复制 SKILL.md
if os.path.isfile(src_skill_md):
    dst = os.path.join(he_dir, "SKILL.md")
    with open(src_skill_md, "r", encoding="utf-8") as sf:
        content = sf.read()
    with open(dst, "w", encoding="utf-8") as df:
        df.write(content)
    print("Copied SKILL.md to " + dst)
else:
    print("Source SKILL.md not found: " + src_skill_md)

# 复制 resilient_fetch.py
if os.path.isfile(src_resilient):
    dst = os.path.join(scripts_dir, "resilient_fetch.py")
    with open(src_resilient, "r", encoding="utf-8") as sf:
        content = sf.read()
    with open(dst, "w", encoding="utf-8") as df:
        df.write(content)
    print("Copied resilient_fetch.py to " + dst)
else:
    print("Source resilient_fetch.py not found: " + src_resilient)

# 验证
print("\nVerification:")
sk_md_path = os.path.join(he_dir, "SKILL.md")
rf_path = os.path.join(scripts_dir, "resilient_fetch.py")
print("SKILL.md exists: " + str(os.path.isfile(sk_md_path)))
print("resilient_fetch.py exists: " + str(os.path.isfile(rf_path)))
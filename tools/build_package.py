# -*- coding: utf-8 -*-
"""打服务器版部署包：保留目录结构，文件名按 UTF-8 写入。"""
import os
import zipfile

SRC = r"D:\ruanjian\xxyfxxt-server"
OUT = r"D:\ruanjian\教育督导中心信息员评教分析平台-服务器版.zip"
ROOT = "xxyfxxt-server"

SKIP_DIRS = {".venv", "data", "logs", "__pycache__", ".pytest_cache", ".git", "tests", "tools"}
TOP_FILES = [
    "app.py", "auth.py", "engine.py", "exporter.py", "imports.py", "ai.py", "kb.py",
    "report.py", "rules.py", "store.py", "template.py", "wsgi.py",
    "requirements.txt", "requirements-server.txt", "start.bat", "start.sh",
    "start-server.bat", "README.md", "README-服务器版.md", "LICENSE",
    ".gitignore", "config.example.json", "信息员评教反馈导入模板.xlsx",
]

items = [(f, f) for f in TOP_FILES]
for d in ("templates", "static", "docs"):
    for base, dirs, files in os.walk(os.path.join(SRC, d)):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(base, f)
            items.append((os.path.relpath(p, SRC), os.path.relpath(p, SRC)))

missing = [s for s, _ in items if not os.path.exists(os.path.join(SRC, s))]
if missing:
    print("MISSING", missing)
    items = [(s, a) for s, a in items if os.path.exists(os.path.join(SRC, s))]

if os.path.exists(OUT):
    os.remove(OUT)
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for src, arc in items:
        z.write(os.path.join(SRC, src), ROOT + "/" + arc.replace("\\", "/"))
print("ok", len(items), "files", round(os.path.getsize(OUT) / 1024 / 1024, 2), "MB")

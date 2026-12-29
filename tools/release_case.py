"""Repackage the historical case without machine-specific scripts and local paths."""
from pathlib import Path
import hashlib
import csv
import io
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED
from openpyxl import load_workbook
import posixpath

base = "精筛_20261224/"
source, target = map(Path, sys.argv[1:])
if source.resolve() == target.resolve():
    sys.exit("请选择不同的目标文件")
target.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(source) as z, ZipFile(target, "w", ZIP_DEFLATED) as out:
    for name in z.namelist():
        if not name.startswith(("专利/", "旧库复用/", "工作记录/全文/", base)) and name != "从这里开始.md":
            continue
        if "程序/" in name or "~$" in name or ".." in Path(name).parts:
            continue
        data = z.read(name)
        if name.endswith(".txt"):
            data = re.sub(r"旧库网页解析来源 [^\n]+", "来源为旧库网页解析文本", data.decode()).encode()
        if name.endswith(".md"):
            data = data.decode().replace("外层“数据”及“工作记录”保留首轮来源。", "本发行包只保留复核必需的文件。").encode()
        if re.search(rb"/home/|/root/|/mnt/c/|192\.168\.110\.", data):
            sys.exit("需要检查路径 " + name)
        out.writestr(name, data)
with ZipFile(target) as z:
    assert z.testzip() is None
    lines = z.read(base+"数据/原件校验.tsv").decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(lines), delimiter="\t"))
    assert len(rows) == 86
    for r in rows:
        filename = posixpath.normpath(base + r["文件"])
        assert hashlib.sha256(z.read(filename)).hexdigest() == r["SHA256"]
    book = load_workbook(io.BytesIO(z.read(base+"FDM精筛与实施例.xlsx")))
    for ws in book:
        for line in ws:
            for cell in line:
                if cell.hyperlink and not cell.hyperlink.target.startswith("https:"):
                    assert posixpath.normpath(base+cell.hyperlink.target) in z.namelist()
print("86份原件和工作簿相对路径核验通过", hashlib.sha256(target.read_bytes()).hexdigest())

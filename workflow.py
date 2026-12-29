"""Reproducible patent intake. Screening and dose interpretation stay human-reviewed."""
import argparse
from datetime import datetime, timezone
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
HOSTS = {"patentimages.storage.googleapis.com", "image-ppubs.uspto.gov",
         "patents.google.com", "data.epo.org"}
STATUS = ["公开号", "状态", "来源", "页数", "SHA256", "备注"]


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write(path, headers, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(headers)
        w.writerows(rows)
    tmp.replace(path)


def init(root, demo):
    root.mkdir(parents=True, exist_ok=False)
    for name in ("pdf", "text", "inbox"):
        (root / name).mkdir()
    for f in (BASE / ("examples" if demo else "templates")).glob("*.tsv"):
        shutil.copyfile(f, root / f.name)
    print("已创建", root)


def publications(root):
    result = {}
    for row in read(root / "patents.tsv"):
        pub = re.sub(r"\s+", "", row["公开号"]).upper()
        if not re.fullmatch(r"[A-Z]{2}\d{4,15}[A-Z]\d?", pub):
            raise ValueError(f"请填完整公开号和版本代码：{pub!r}")
        row["公开号"] = pub
        if pub in result and row != result[pub]:
            raise ValueError(f"同号存在不同条目，请先合并：{pub}")
        result[pub] = row
    if not result:
        raise ValueError("patents.tsv 还没有公开号")
    return result


def page(pub):
    return f"https://patents.google.com/patent/{pub}/" + ("zh" if pub.startswith("CN") else "en")


def download(url):
    if urlparse(url).username or urlparse(url).scheme != "https" or urlparse(url).hostname not in HOSTS:
        raise ValueError("来源须为支持的 HTTPS 专利站点，其他来源请使用 inbox")
    with requests.get(url, timeout=(30, 75), allow_redirects=False, stream=True) as r:
        if r.status_code != 200:
            raise ValueError(f"HTTP {r.status_code} {urlparse(url).hostname}")
        data = bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            if len(data) > 128 * 1024 * 1024:
                raise ValueError("单次下载超过128 MiB，请改用 inbox")
        return bytes(data)


def fetch(pub, direct):
    if direct:
        url = direct
    elif pub.startswith("US") and re.fullmatch(r"US(?:\d{11}A1|\d{7,8}B[12])", pub):
        url = "https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/" + pub[2:-2]
    else:
        tag = BeautifulSoup(download(page(pub)), "html.parser").select_one('meta[name="citation_pdf_url"]')
        if not tag:
            raise ValueError("未找到原件链接，请补 PDF直链 或本地 PDF")
        url = tag["content"]
    return download(url), url


def command(*args, data=None):
    r = subprocess.run(args, input=data, capture_output=True, timeout=120,
                       env={**os.environ, "LC_ALL": "C", "OMP_THREAD_LIMIT": "1"})
    if r.returncode:
        raise ValueError(str(args[0]) + " " + r.stderr.decode(errors="replace")[:180])
    return r.stdout


def ocr(pdf, i, lang):
    image = command("pdftoppm", "-singlefile", "-f", str(i), "-scale-to", "2650", "-png", pdf)
    return command("tesseract", "stdin", "stdout", "-l", lang, data=image).decode()


def inspect(pdf, pub, full):
    info = command("pdfinfo", pdf).decode(errors="replace")
    n = int(re.search(r"Pages:\s+(\d+)", info)[1])
    pages = command("pdftotext", "-layout", pdf, "-").decode().split("\f")[:n]
    pages += [""] * (n - len(pages))
    for first in (pages[0], None):
        if first is None:
            first = ocr(pdf, 1, "eng")
        top = re.sub("[^A-Z0-9]", "", first.upper())
        if re.search(re.escape(pub) + r"(?!\d)", top):
            break
    else:
        raise ValueError("首页未识别出完整公开号，请人工核对版本")
    if full:
        for j, s in enumerate(pages):
            if len(s.strip()) < 40:
                pages[j] = ocr(pdf, j+1, "chi_sim+eng" if pub.startswith("CN") else "eng")
    return n, "\n".join(f"=== PDF {i} ===\n{s}" for i,s in enumerate(pages, 1)), sum(len(s.strip()) < 40 for s in pages)


def collect(root, full, offline):
    docs = publications(root)
    out = root / "status.tsv"
    previous = {r["公开号"]: r for r in read(out)} if out.exists() else {}
    failed = 0
    for pub, row in docs.items():
        pdf = root / "pdf" / (pub + ".pdf")
        inbox = root / "inbox" / pdf.name
        txt = root / "text" / (pub + ".txt")
        prev = previous.get(pub, {})
        url = ""
        try:
            if pdf.exists():
                data, url = pdf.read_bytes(), prev.get("来源", "本地缓存")
                if prev.get("SHA256") and hashlib.sha256(data).hexdigest() != prev["SHA256"]:
                    raise ValueError("缓存哈希改变，请检查原件")
            elif inbox.exists():
                data, url = inbox.read_bytes(), "inbox/" + inbox.name
            elif offline:
                raise ValueError("离线模式，未找到本地原件")
            else:
                time.sleep(3)
                data, url = fetch(pub, row.get("PDF直链", "").strip())
            if not data.startswith(b"%PDF"):
                raise ValueError("内容不是PDF")
            digest = hashlib.sha256(data).hexdigest()
            if (pdf.exists() and txt.exists() and digest == prev.get("SHA256") and
                    prev.get("状态") == "已核号" and (not full or prev.get("备注","").startswith("OCR模式"))):
                print(pub, "沿用缓存")
                continue
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                temp = Path(tmp) / pdf.name
                temp.write_bytes(data)
                n, text, thin = inspect(temp, pub, full)
                temp.replace(pdf)
                txt.write_text(text, encoding="utf-8")
            note = ("OCR模式" if full else "文字层模式") + f"，少于40字的页面 {thin}/{n}"
            previous[pub] = dict(zip(STATUS, [pub,"已核号",url,n,digest,note]))
        except Exception as e:
            failed += 1
            previous[pub] = dict(zip(STATUS, [pub,"待核",url,"",prev.get("SHA256",""),str(e)[:300]]))
        with (root / "attempts.tsv").open("a", encoding="utf-8", newline="") as log:
            writer = csv.writer(log, delimiter="\t")
            if log.tell() == 0:
                writer.writerow(["UTC时间", *STATUS])
            writer.writerow([datetime.now(timezone.utc).isoformat(), *[previous[pub][h] for h in STATUS]])
        write(out, STATUS, [[previous[k][h] for h in STATUS] for k in docs if k in previous])
        print(pub, previous[pub]["状态"], previous[pub]["备注"], flush=True)
    return int(bool(failed))


def report(root):
    docs = publications(root)
    status = root / "status.tsv"
    receipts = {r["公开号"]:r for r in read(status)} if status.exists() else {}
    book = Workbook()
    book.remove(book.active)

    def sheet(name, headers, rows):
        ws = book.create_sheet(name)
        ws.append(headers)
        for r in rows:
            ws.append(r)
        for i, row in enumerate(ws, 1):
            ws.row_dimensions[i].height = 28 if i == 1 else 63
            for cell in row:
                cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="center")
                cell.font = Font(name="Microsoft YaHei", size=10, bold=i==1,
                                 color="FFFFFF" if i==1 else "18364C")
                cell.fill = PatternFill("solid", fgColor="175C65" if i==1 else ("EDF6F7" if i%2==0 else "FFFFFF"))
                if i>1 and name=="DOC" and cell.column in (5,6,7) and cell.value:
                    cell.hyperlink = cell.value
                    cell.style = "Hyperlink"
        for j, h in enumerate(headers,1):
            ws.column_dimensions[get_column_letter(j)].width = 47 if h in ("题名","备注","工艺及对象","解释边界","观察","实际表达式","网页") else 27
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions

    lines = []
    for pub, r in docs.items():
        st = receipts.get(pub,{})
        pdf, txt = "pdf/"+pub+".pdf", "text/"+pub+".txt"
        ok = st.get("状态") == "已核号"
        if ok and (not (root/pdf).exists() or hashlib.sha256((root/pdf).read_bytes()).hexdigest() != st["SHA256"]):
            raise ValueError(f"{pub} 缺失或哈希不符")
        lines.append([pub,r.get("题名",""),r.get("检索来源",""),st.get("状态","未下载"),
                      pdf if ok else "",txt if ok and (root/txt).exists() else "",page(pub),st.get("备注","")])
    sheet("DOC", ["公开号","题名","检索来源","状态","PDF","文本","网页","备注"], lines)
    keys = set()
    screened = set()
    for name in ["SMP工艺","FML投料","EVD结果","对照结论","DOC筛选","检索式","种子状态","引证回查"]:
        path = root / (name+".tsv")
        with path.open(encoding="utf-8-sig",newline="") as f:
            headers = next(csv.reader(f,delimiter="\t"))
        rows = read(path)
        for r in rows:
            if None in r or None in r.values():
                raise ValueError(f"{name} 有列数不符的行")
            if "公开号" in r and r["公开号"] not in docs:
                raise ValueError(f"{name} 公开号不在清单：{r['公开号']}")
            if name == "DOC筛选":
                if r["公开号"] in screened or r["代表公开号"] not in docs:
                    raise ValueError("筛选记录重复，或代表公开号不在清单：" + r["公开号"])
                screened.add(r["公开号"])
            if "样品键" in r:
                key = r["样品键"]
                if name=="SMP工艺":
                    if not key or key in keys:
                        raise ValueError("空白或重复样品键："+key)
                    keys.add(key)
                elif key not in keys:
                    raise ValueError(f"{name} 样品键未登记：{key}")
        sheet(name, headers, [list(r.values()) for r in rows])
    book.save(root / "report.xlsx")
    print(root / "report.xlsx", "公开号",len(lines),"样品",len(keys))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("init","collect","report"):
        sub = commands.add_parser(name)
        sub.add_argument("root", type=Path)
        if name=="init":
            sub.add_argument("--demo",action="store_true")
        if name=="collect":
            sub.add_argument("--ocr", action="store_true", help="OCR pages with little text")
            sub.add_argument("--offline",action="store_true")
    opt = cli.parse_args()
    try:
        if opt.action=="init":
            init(opt.root,opt.demo)
        elif opt.action=="collect":
            sys.exit(collect(opt.root,opt.ocr,opt.offline))
        else:
            report(opt.root)
    except (OSError, ValueError, KeyError) as err:
        sys.exit(str(err))

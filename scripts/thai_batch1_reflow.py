"""
Thai_Sanskrit_Etymology_Batch1 — reflow + mv to 04_reflowed。

born-digital 泰語論文，文字層已整潔。主要任務：
  1. 英文行尾連字符 rejoin（Kowit、Kusuma 的英文段落）
  2. 去掉 PDF 頁眉行末數字混入正文
  3. 合并被 PDF 強換行打斷的英文段落句子
  泰文段落本身不需要 reflow（泰文無空格，pypdf 抽出已是整行）。

用法：
  .venv/bin/python scripts/thai_batch1_reflow.py
"""

import re
import shutil
import json
import time
from pathlib import Path

SRC_BASE  = Path.home() / "Claude/ocr/03_ocr_raw/Thai_Sanskrit_Etymology_Batch1"
DST_BASE  = Path.home() / "Claude/ocr/04_reflowed/Thai_Sanskrit_Etymology_Batch1"

BOOKS = [
    "01_Sanskrit_Loanwords_Thai",
    "02_Research_Pali_Sanskrit",
    "03_Huso_Loanword_Frameworks",
    "04_Paper_Pali_Sanskrit",
    "05_Samasa_Thai_Grammar",
    "06_Kowit_Semantic_Change",
    "07_Pali_Sanskrit_Royal",
    "08_Applied_Kusuma",
]

# 這幾本有英文正文，需要連字符 rejoin
ENGLISH_HEAVY = {"06_Kowit_Semantic_Change", "08_Applied_Kusuma"}


def is_structural(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if s.startswith(('#', '|', '>', '```', '![')):
        return True
    if s in ('---', '***', '___'):
        return True
    if re.match(r'^[-*+] ', s):
        return True
    if re.match(r'^\*{3}\S', s):
        return True
    # HTML 表格行
    if re.match(r'^<(table|tr|td|th|/)', s, re.I):
        return True
    # 頁碼 comment
    if re.match(r'^<!-- ', s):
        return True
    return False


def reflow_page(text: str, english_heavy: bool) -> str:
    """對單頁內容做 reflow。"""
    if not english_heavy:
        # 泰文：只做最輕量清理，保留所有換行
        lines = []
        for line in text.splitlines():
            # 去掉行末孤立頁碼（純數字行）
            s = line.strip()
            if re.match(r'^~?\s*\d+\s*~?$', s):
                continue
            lines.append(line)
        return "\n".join(lines)

    # 英文：做連字符 rejoin + 段落合并
    lines = text.splitlines()
    out = []
    buf = ""
    for line in lines:
        if is_structural(line):
            if buf:
                out.append(buf.strip())
                buf = ""
            out.append(line)
            continue
        stripped = line.strip()
        if not stripped:
            if buf:
                out.append(buf.strip())
                buf = ""
            out.append("")
            continue
        # 英文行尾連字符
        if buf.endswith("-") and re.search(r'[a-zA-Z]-$', buf):
            buf = buf[:-1] + stripped
        elif buf:
            buf += " " + stripped
        else:
            buf = stripped
    if buf:
        out.append(buf.strip())
    return "\n".join(out)


def process_book(slug: str):
    src_dir = SRC_BASE / slug
    dst_dir = DST_BASE / slug
    dst_pages = dst_dir / "pages"
    dst_pages.mkdir(parents=True, exist_ok=True)

    eng = slug in ENGLISH_HEAVY
    src_pages = src_dir / "pages"
    files = sorted(src_pages.glob("page_*.md"))
    n = len(files)
    print(f"  {slug}  {n}頁  {'英文reflow' if eng else '泰文輕清理'}")

    for f in files:
        text = f.read_text(encoding="utf-8")
        result = reflow_page(text, eng)
        (dst_pages / f.name).write_text(result, encoding="utf-8")

    # 複製其他文件（provenance.json、images/）
    for item in src_dir.iterdir():
        if item.name == "pages":
            continue
        dst_item = dst_dir / item.name
        if item.is_dir():
            if not dst_item.exists():
                shutil.copytree(item, dst_item)
        else:
            shutil.copy2(item, dst_item)

    print(f"    → {dst_dir}")


def main():
    print(f"\n[Thai_Batch1 Reflow] 開始")
    t0 = time.time()
    for slug in BOOKS:
        process_book(slug)
    elapsed = time.time() - t0
    print(f"\n全部完成，耗時 {elapsed:.1f}s")
    print(f"輸出: {DST_BASE}")


if __name__ == "__main__":
    main()

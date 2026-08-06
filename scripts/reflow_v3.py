#!/usr/bin/env python3
"""
reflow_v3.py — Pipeline v3 reflow 驅動

讀 03_ocr_raw/<book>/pages/page_*.md，用 reflow_text.unwrap_paragraphs
段內合並 + 去連字符，寫到 04_reflowed/<book>/pages/。原始 OCR md 存到
04_reflowed/<book>/pages_raw/。images/ 由調用方 mv。

用法：reflow_v3.py 03_ocr_raw/<book> 04_reflowed/<book>
"""
import sys, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from reflow_text import unwrap_paragraphs

src = Path(sys.argv[1]).resolve()
dst = Path(sys.argv[2]).resolve()
src_pages = src / "pages"
dst_pages = dst / "pages"
dst_raw = dst / "pages_raw"
dst_pages.mkdir(parents=True, exist_ok=True)
dst_raw.mkdir(parents=True, exist_ok=True)

mds = sorted(src_pages.glob("page_*.md"))
n = 0
for md in mds:
    raw = md.read_text()
    (dst_raw / md.name).write_text(raw)            # 保留原始 OCR
    (dst_pages / md.name).write_text(unwrap_paragraphs(raw))
    n += 1
print(f"reflowed {n} pages: {src_pages} -> {dst_pages}")

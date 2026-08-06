"""
Thai_Sanskrit_Etymology_Batch1 — 7 篇 born-digital 文字層抽取。

直接從 PDF 文字層抽取，無 OCR，$0 成本。
每頁輸出到 pages/page_NNN.md，結構與現有 pipeline 一致。

用法：
  .venv/bin/python scripts/thai_batch1_extract.py
"""

import json
import re
import time
from pathlib import Path

from pypdf import PdfReader

BATCH_DIR = Path.home() / "Claude/ocr/02_triaged/Thai_Sanskrit_Etymology_Batch1"
OUT_BASE  = Path.home() / "Claude/ocr/03_ocr_raw/Thai_Sanskrit_Etymology_Batch1"

# 7 篇 born-digital（Kusuma 另走 Azure）
BOOKS = [
    ("01_Sanskrit_Loanwords_Thai",  "01_Sanskrit_Loanwords_Thai.pdf"),
    ("02_Research_Pali_Sanskrit",   "02_Research_Pali_Sanskrit_Thai.pdf"),
    ("03_Huso_Loanword_Frameworks", "03_Huso_Loanword_Frameworks.pdf"),
    ("04_Paper_Pali_Sanskrit",      "04_Paper_Pali_Sanskrit_Thai.pdf"),
    ("05_Samasa_Thai_Grammar",      "05_Samasa_Thai_Grammar.pdf"),
    ("06_Kowit_Semantic_Change",    "06_Kowit_Semantic_Change.pdf"),
    ("07_Pali_Sanskrit_Royal",      "07_Pali_Sanskrit_Old_Thai_Royal.pdf"),
]


def clean_page(text: str, page_num: int) -> str:
    """基本清理：去行末多餘空格，保留自然換行，加頁碼標記。"""
    lines = []
    for line in text.splitlines():
        line = line.rstrip()
        if line:
            lines.append(line)
    body = "\n".join(lines).strip()
    return f"<!-- page {page_num} -->\n{body}" if body else f"<!-- page {page_num} -->"


def process_book(slug: str, pdf_name: str):
    pdf_path = BATCH_DIR / pdf_name
    out_dir  = OUT_BASE / slug
    pages_dir = out_dir / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(str(pdf_path))
    n = len(reader.pages)
    print(f"\n{'='*60}")
    print(f"  {slug}  ({n} 頁)")
    print(f"{'='*60}")

    empty = 0
    for i, page in enumerate(reader.pages, 1):
        out_file = pages_dir / f"page_{i:04d}.md"
        if out_file.exists():
            print(f"  p{i:04d} SKIP (已存在)")
            continue
        text = page.extract_text() or ""
        content = clean_page(text, i)
        out_file.write_text(content, encoding="utf-8")
        if not text.strip():
            empty += 1
            print(f"  p{i:04d} (空頁)")
        elif i % 20 == 0 or i == n:
            # IAST 信號
            iast = set(re.findall(r'[āīūṛṝḷṅñṭḍṇśṣṃḥ]', text))
            print(f"  p{i:04d}/{n}  iast={len(iast)>0}  chars={len(text.strip())}")

    # provenance.json
    prov = {
        "book": slug,
        "source_pdf": pdf_name,
        "book_type": "research_article_thai",
        "level": "A",
        "total_pages": n,
        "empty_pages": empty,
        "pipeline": [{
            "step": "text_extraction",
            "engine": "pypdf_layer",
            "date": time.strftime("%Y-%m-%d"),
            "pages_processed": n,
            "cost_usd": 0.0,
            "actor": "claude-session",
            "note": "born-digital PDF text layer extraction, no OCR"
        }],
        "totals": {"cost_estimated_usd": 0.0, "is_estimated": False},
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (out_dir / "provenance.json").write_text(
        json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"  → 完成：{n} 頁，空頁 {empty}，輸出 {out_dir}")


def main():
    print(f"\n[Thai_Batch1 文字層抽取] 開始，共 {len(BOOKS)} 篇")
    t0 = time.time()
    for slug, pdf in BOOKS:
        process_book(slug, pdf)
    elapsed = time.time() - t0
    print(f"\n全部完成，耗時 {elapsed:.1f}s，輸出 {OUT_BASE}")


if __name__ == "__main__":
    main()

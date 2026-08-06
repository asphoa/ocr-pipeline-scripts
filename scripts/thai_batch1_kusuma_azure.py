"""
Thai_Sanskrit_Etymology_Batch1 — 08_Applied_Sanskrit_Kusuma（57 頁）
Azure Document Intelligence OCR。

文字層亂碼（字體編碼壞），需真正 OCR。
每頁渲染 PNG → Azure prebuilt-layout → markdown。
可中斷續跑（已存在的 page_NNN.md 自動跳過）。

用法：
  .venv/bin/python scripts/thai_batch1_kusuma_azure.py
  測試 1 頁：PAGE_START=1 PAGE_END=1 .venv/bin/python scripts/thai_batch1_kusuma_azure.py
"""

import json
import os
import time
from pathlib import Path

import pymupdf
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.core.credentials import AzureKeyCredential

# ── 讀 .env ──────────────────────────────────────────────────────────────────
_env_file = Path(__file__).parent.parent / ".env"
for _line in _env_file.read_text(encoding="utf-8").splitlines():
    _line = _line.strip()
    if _line and not _line.startswith("#") and "=" in _line:
        _k, _v = _line.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip())

ENDPOINT = os.environ["AZURE_DI_ENDPOINT"]
KEY      = os.environ["AZURE_DI_KEY"]

BATCH_DIR = Path.home() / "Claude/ocr/02_triaged/Thai_Sanskrit_Etymology_Batch1"
PDF_PATH  = BATCH_DIR / "08_Applied_Sanskrit_Kusuma.pdf"
OUT_DIR   = Path.home() / "Claude/ocr/03_ocr_raw/Thai_Sanskrit_Etymology_Batch1/08_Applied_Kusuma"
PAGES_DIR = OUT_DIR / "pages"
IMG_DIR   = OUT_DIR / "images"
LOG_FILE  = Path(__file__).parent / "thai_batch1_kusuma_azure.log"

PAGES_DIR.mkdir(parents=True, exist_ok=True)
IMG_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START  = int(os.getenv("PAGE_START", "1"))
PAGE_END    = int(os.getenv("PAGE_END", "57"))
DPI_SCALE   = 3.0      # ~216 DPI
MAX_RETRIES = 3
RETRY_SLEEP = 5
DELAY       = 1.0      # 節流

client = DocumentIntelligenceClient(ENDPOINT, AzureKeyCredential(KEY))


def log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def azure_ocr_page(img_bytes: bytes) -> str:
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            poller = client.begin_analyze_document(
                "prebuilt-layout",
                AnalyzeDocumentRequest(bytes_source=img_bytes),
                output_content_format="markdown",
            )
            result = poller.result()
            return result.content or ""
        except Exception as e:
            log(f"    ERR attempt {attempt}: {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_SLEEP)
    return ""


def main():
    doc = pymupdf.open(str(PDF_PATH))
    total = len(doc)
    log(f"Kusuma Azure OCR 開始：{total} 頁，範圍 p{PAGE_START}–p{PAGE_END}")

    done = skipped = failed = 0
    for i in range(PAGE_START - 1, min(PAGE_END, total)):
        pg_num = i + 1
        out_md = PAGES_DIR / f"page_{pg_num:04d}.md"
        img_png = IMG_DIR / f"page_{pg_num:04d}.png"

        if out_md.exists():
            log(f"  p{pg_num:04d} SKIP")
            skipped += 1
            continue

        # 渲染 PNG
        mat = pymupdf.Matrix(DPI_SCALE, DPI_SCALE)
        pix = doc[i].get_pixmap(matrix=mat, alpha=False)
        img_bytes = pix.tobytes("png")
        img_png.write_bytes(img_bytes)

        # Azure OCR
        content = azure_ocr_page(img_bytes)
        if content:
            md = f"<!-- page {pg_num} -->\n{content.strip()}"
            out_md.write_text(md, encoding="utf-8")
            done += 1
            log(f"  p{pg_num:04d}/{total}  chars={len(content.strip())}")
        else:
            out_md.write_text(f"<!-- page {pg_num} -->", encoding="utf-8")
            failed += 1
            log(f"  p{pg_num:04d} FAILED (空輸出)")

        time.sleep(DELAY)

    # provenance.json
    prov = {
        "book": "08_Applied_Kusuma",
        "source_pdf": "08_Applied_Sanskrit_Kusuma.pdf",
        "book_type": "research_article_thai",
        "level": "A",
        "total_pages": total,
        "pipeline": [{
            "step": "ocr",
            "engine": "azure_di_prebuilt_layout",
            "date": time.strftime("%Y-%m-%d"),
            "pages_processed": done,
            "pages_skipped": skipped,
            "pages_failed": failed,
            "cost_estimated_usd": round(total * 0.005, 3),
            "actor": "claude-session",
            "note": "字體編碼壞，文字層不可用，走 Azure image OCR"
        }],
        "totals": {"cost_estimated_usd": round(total * 0.005, 3), "is_estimated": True},
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (OUT_DIR / "provenance.json").write_text(
        json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"\n完成：done={done} skip={skipped} fail={failed}，輸出 {OUT_DIR}")


if __name__ == "__main__":
    main()

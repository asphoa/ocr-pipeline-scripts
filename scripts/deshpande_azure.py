"""
Deshpande "A Sanskrit Primer" (1997) — Azure Document Intelligence OCR。
471 頁，Class B（拉丁 74% + 天城體 24%）。

每頁渲染 PNG → Azure prebuilt-layout → markdown。
可中斷續跑（已存在的 page_NNN.md 自動跳過）。

用法：
  全跑：.venv/bin/python scripts/deshpande_azure.py
  測試單頁：PAGE_START=50 PAGE_END=50 .venv/bin/python scripts/deshpande_azure.py
"""

import os
import time
from pathlib import Path

import pymupdf
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.core.credentials import AzureKeyCredential

# ── .env 載入 ────────────────────────────────────────────────────────────────
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

ENDPOINT = os.environ["AZURE_DI_ENDPOINT"]
KEY      = os.environ["AZURE_DI_KEY"]

PDF_PATH = Path.home() / "Claude/ocr/01_inputs/core_texts/A Sanskrit Primer (Deshpande M.M.) (z-library.sk, 1lib.sk, z-lib.sk).pdf"
ROOT     = Path.home() / "Claude/ocr/03_working/core_texts/Deshpande_Sanskrit_Primer"
RAW_DIR  = ROOT / "raw"
IMG_DIR  = ROOT / "images"
LOG_FILE = Path.home() / "Claude/ocr/scripts/deshpande_azure.log"

RAW_DIR.mkdir(parents=True, exist_ok=True)
IMG_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = int(os.getenv("PAGE_START", "1"))
PAGE_END   = int(os.getenv("PAGE_END", "471"))

DPI_SCALE   = 3.0   # 216 DPI；Azure 對 200 DPI 起足够
MAX_RETRIES = 3
RETRY_SLEEP = 5
DELAY       = 1     # 每頁間隔（節流）

client = DocumentIntelligenceClient(ENDPOINT, AzureKeyCredential(KEY))


def log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def page_to_png(doc, page_idx: int) -> bytes:
    mat = pymupdf.Matrix(DPI_SCALE, DPI_SCALE)
    pix = doc[page_idx].get_pixmap(matrix=mat)
    return pix.tobytes("png")


def azure_ocr(img_bytes: bytes) -> str:
    for attempt in range(MAX_RETRIES):
        try:
            poller = client.begin_analyze_document(
                "prebuilt-layout",
                AnalyzeDocumentRequest(bytes_source=img_bytes),
                output_content_format="markdown",
            )
            return poller.result().content or ""
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                log(f"  重試 {attempt+1}/{MAX_RETRIES}（等 {RETRY_SLEEP}s）：{e}")
                time.sleep(RETRY_SLEEP)
            else:
                raise


def main():
    doc = pymupdf.open(str(PDF_PATH))
    total = len(doc)
    log(f"=== Deshpande Primer Azure OCR 開跑 ===")
    log(f"PDF 共 {total} 頁，目標 {PAGE_START}–{PAGE_END}")

    done = skipped = 0
    failed = []

    for page_no in range(PAGE_START, PAGE_END + 1):
        idx = page_no - 1
        out_file = RAW_DIR / f"page_{page_no:04d}.md"
        img_file = IMG_DIR / f"page_{page_no:04d}.png"

        if out_file.exists():
            skipped += 1
            continue

        try:
            img = page_to_png(doc, idx)
            img_file.write_bytes(img)
            text = azure_ocr(img)
            out_file.write_text(text, encoding="utf-8")
            done += 1
            if done % 20 == 0:
                log(f"進度：{page_no}/{PAGE_END}（新做 {done}，跳過 {skipped}）")
        except Exception as e:
            log(f"❌ 第 {page_no} 頁失敗：{e}")
            failed.append(page_no)

        time.sleep(DELAY)

    doc.close()
    log(f"=== 完成 ===")
    log(f"新轉錄 {done} 頁，跳過已存在 {skipped} 頁")
    if failed:
        log(f"失敗頁面：{failed}")


if __name__ == "__main__":
    main()

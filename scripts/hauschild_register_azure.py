"""
Hauschild Register zur AiG — Azure DI 補跑（替代 Vertex 失敗頁）。
已有 247 頁，需補 248–260（共 13 頁）。
"""
import os
import time
from pathlib import Path

import pymupdf
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.core.credentials import AzureKeyCredential

_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

ENDPOINT = os.environ["AZURE_DI_ENDPOINT"]
KEY      = os.environ["AZURE_DI_KEY"]

PDF_PATH   = Path.home() / "Claude/ocr/01_inputs/IE/04_吠陀語法與文獻/Hauschild_Register_zur_AiG.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Hauschild_Register/gemini"
IMAGE_DIR  = Path.home() / "Claude/ocr/03_working/Hauschild_Register/images"
LOG_FILE   = Path.home() / "Claude/ocr/scripts/hauschild_register_azure.log"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = int(os.getenv("PAGE_START", "1"))
PAGE_END   = int(os.getenv("PAGE_END", "260"))

DPI_SCALE   = 4.0
MAX_RETRIES = 3
RETRY_SLEEP = 5
DELAY       = 1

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
    log(f"=== Hauschild Register Azure 補跑 ===")
    log(f"PDF 共 {total} 頁，目標 {PAGE_START}–{PAGE_END}")

    done = skipped = 0
    failed = []

    for page_no in range(PAGE_START, PAGE_END + 1):
        idx = page_no - 1
        out_file = OUTPUT_DIR / f"page_{page_no:03d}.md"
        img_file = IMAGE_DIR / f"page_{page_no:03d}.png"

        if out_file.exists():
            skipped += 1
            continue

        try:
            img = page_to_png(doc, idx)
            img_file.write_bytes(img)
            text = azure_ocr(img)
            out_file.write_text(text, encoding="utf-8")
            done += 1
            if done % 5 == 0:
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

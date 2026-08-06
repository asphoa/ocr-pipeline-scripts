#!/usr/bin/env python3
"""
flat_page_azure.py — 整頁壓平 → Azure DI 整頁 OCR

用途：MRC 多層 PDF（如 Assimil「le sanskrit sans peine」）按塊裁切會把
彩色層 + 文字遮罩層重複 OCR 出重影亂碼。改成把每頁 composite 渲染成
單張 300 DPI PNG，整頁送 Azure prebuilt-layout，重影消失、閱讀順序正確。
純掃描 PDF（如 TYS）同樣適用。

用法：
  .venv/bin/python scripts/flat_page_azure.py \
      --pdf 02_triaged/assimil/le_sanskrit_sans_peine_dec.pdf \
      --out 03_ocr_raw/assimil --book-id assimil_lssp [--dpi 300] \
      [--page-start 1] [--page-end 844]

斷點續跑：已存在 pages/page_NNNN.md 的頁自動跳過。
依賴 ocr/.env 的 AZURE_DI_ENDPOINT / AZURE_DI_KEY；含 Azure 網絡調用，
沙箱內可跑（Azure 在白名單），但 .env 讀取需繞沙箱或已在環境裡。
"""
import argparse, os, sys, time, io
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ── 讀 .env ───────────────────────────────────────────────────────────────
_ENV = ROOT / ".env"
if _ENV.exists():
    for _l in _ENV.read_text().splitlines():
        if "=" in _l and not _l.strip().startswith("#"):
            _k, _v = _l.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

import fitz  # PyMuPDF
from azure.core.credentials import AzureKeyCredential
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest

ENDPOINT = os.environ["AZURE_DI_ENDPOINT"]
KEY = os.environ["AZURE_DI_KEY"]
_client = DocumentIntelligenceClient(ENDPOINT, AzureKeyCredential(KEY))


def azure_ocr_bytes(img_bytes: bytes, retries: int = 3) -> str:
    """整頁圖 → Azure prebuilt-layout markdown。"""
    last = None
    for attempt in range(1, retries + 1):
        try:
            poller = _client.begin_analyze_document(
                "prebuilt-layout",
                AnalyzeDocumentRequest(bytes_source=img_bytes),
                output_content_format="markdown",
            )
            return poller.result().content
        except Exception as e:
            last = e
            time.sleep(2 * attempt)
    return f"[AZURE ERR after {retries}] {last}"


def render_flat(page: fitz.Page, dpi: int) -> bytes:
    """整頁 composite 渲染成 PNG bytes（壓平所有圖層）。"""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return pix.tobytes("png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--book-id", default=None)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--page-start", type=int, default=1)
    ap.add_argument("--page-end", type=int, default=10**9)
    ap.add_argument("--save-png", action="store_true",
                    help="同時把壓平 PNG 存到 out/images/（默認不存省空間）")
    args = ap.parse_args()

    pdf = Path(args.pdf).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    book = args.book_id or pdf.stem
    pages_dir = out / "pages"
    img_dir = out / "images"
    pages_dir.mkdir(parents=True, exist_ok=True)
    if args.save_png:
        img_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(pdf)
    total = doc.page_count
    p0 = max(1, args.page_start)
    p1 = min(total, args.page_end)

    def log(m):
        print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)

    log(f"=== {book} ===  {pdf.name}  pages {p0}-{p1}/{total}  dpi={args.dpi}")
    done = skipped = 0
    for i in range(p0 - 1, p1):
        pno = i + 1
        md_path = pages_dir / f"page_{pno:04d}.md"
        if md_path.exists() and md_path.stat().st_size > 0:
            skipped += 1
            continue
        page = doc[i]
        png = render_flat(page, args.dpi)
        if args.save_png:
            (img_dir / f"page_{pno:04d}.png").write_bytes(png)
        txt = azure_ocr_bytes(png)
        md_path.write_text(f"<!-- page {pno} -->\n{txt}\n")
        done += 1
        if done % 10 == 0 or pno == p1:
            log(f"  p{pno:04d}/{p1}  寫出 {len(txt)} chars  (done={done} skip={skipped})")
    log(f"完成：OCR {done} 頁，跳過 {skipped} 頁 → {pages_dir}")


if __name__ == "__main__":
    main()

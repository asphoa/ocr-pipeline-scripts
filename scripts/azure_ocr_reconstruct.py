#!/usr/bin/env python3
"""
Read MinerU middle.json, crop each layout region from the PDF,
send to Azure Document Intelligence, skip page_number regions,
output combined Markdown. Supports checkpoint/resume.
"""

import json
import os
import time
from pathlib import Path

import fitz  # PyMuPDF
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.core.credentials import AzureKeyCredential

# ── Load .env ─────────────────────────────────────────────────────────────────
_env_file = Path(__file__).parent / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

# ── Config ────────────────────────────────────────────────────────────────────
ENDPOINT = os.environ["AZURE_DI_ENDPOINT"]
KEY      = os.environ["AZURE_DI_KEY"]

JSON_PATH      = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/01_mineru_raw/A Sanskrit Primer/auto/A Sanskrit Primer_middle.json")
PDF_PATH       = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/01_mineru_raw/A Sanskrit Primer/auto/A Sanskrit Primer_origin.pdf")
OUT_PATH       = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer.md")
CHECKPOINT_DIR = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/.checkpoints")

SKIP_TYPES  = {"page_number"}
CROP_DPI    = 200
SCALE       = CROP_DPI / 72.0
PAD         = 4
BLOCK_DELAY = 3    # seconds between block submissions
MAX_RETRIES = 3
RETRY_SLEEP = 5

# ── Azure ─────────────────────────────────────────────────────────────────────
client = DocumentIntelligenceClient(ENDPOINT, AzureKeyCredential(KEY))


def azure_ocr_bytes(img_bytes: bytes) -> str:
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
                print(f"    [warn] {e}, retrying in {RETRY_SLEEP}s…", flush=True)
                time.sleep(RETRY_SLEEP)
            else:
                print(f"    [error] failed after {MAX_RETRIES} attempts: {e}", flush=True)
                return ""
    return ""


def crop_region(page: fitz.Page, bbox: list) -> bytes:
    x0, y0, x1, y1 = bbox
    x0 = max(0, x0 - PAD);  y0 = max(0, y0 - PAD)
    x1 = min(page.rect.width, x1 + PAD);  y1 = min(page.rect.height, y1 + PAD)
    pix = page.get_pixmap(matrix=fitz.Matrix(SCALE, SCALE), clip=fitz.Rect(x0, y0, x1, y1), colorspace=fitz.csRGB)
    return pix.tobytes("png")


def process_block(page: fitz.Page, block: dict) -> str:
    btype = block.get("type", "")

    if btype == "image":
        parts = []
        for sub in block.get("blocks", []):
            for line in sub.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("type") == "image":
                        parts.append(f"![image]({span.get('image_path', '')})\n")
        return "\n".join(parts)

    bbox = block.get("bbox")
    if not bbox:
        return ""

    img_bytes = crop_region(page, bbox)
    text = azure_ocr_bytes(img_bytes).strip()

    if text and btype == "title":
        level = min(block.get("level") or 1, 4)
        lines = text.splitlines()
        lines[0] = "#" * level + " " + lines[0].lstrip("#").strip()
        text = "\n".join(lines)

    return text


# ── Checkpoint helpers ────────────────────────────────────────────────────────
def checkpoint_path(page_idx: int) -> Path:
    return CHECKPOINT_DIR / f"page_{page_idx:04d}.json"

def save_checkpoint(page_idx: int, parts: list):
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint_path(page_idx).write_text(json.dumps(parts, ensure_ascii=False), encoding="utf-8")

def load_all_checkpoints(pages_data: list) -> list:
    out = []
    for page_info in pages_data:
        p = checkpoint_path(page_info["page_idx"])
        if p.exists():
            parts = json.loads(p.read_text(encoding="utf-8"))
            if parts:
                out.append("\n\n".join(parts))
    return out


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    print("Loading JSON…", flush=True)
    with open(JSON_PATH, encoding="utf-8") as f:
        data = json.load(f)

    pages_data = data["pdf_info"]
    total_pages = len(pages_data)
    print(f"Total pages: {total_pages}", flush=True)

    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(PDF_PATH))

    for page_info in pages_data:
        page_idx = page_info["page_idx"]

        if checkpoint_path(page_idx).exists():
            print(f"Page {page_idx + 1}/{total_pages} — skipping (done)", flush=True)
            continue

        blocks = [b for b in page_info.get("para_blocks", []) if b.get("type") not in SKIP_TYPES]

        if not blocks:
            save_checkpoint(page_idx, [])
            continue

        page = doc[page_idx]
        print(f"Page {page_idx + 1}/{total_pages} — {len(blocks)} blocks", flush=True)

        page_parts = []
        for bi, block in enumerate(blocks):
            if bi > 0:
                time.sleep(BLOCK_DELAY)
            btype = block.get("type", "")
            print(f"  block {bi+1}/{len(blocks)} type={btype}", end=" ", flush=True)
            text = process_block(page, block)
            print(f"→ {len(text)} chars", flush=True)
            if text:
                page_parts.append(text)

        save_checkpoint(page_idx, page_parts)

    doc.close()

    print("\nAssembling output…", flush=True)
    out_parts = load_all_checkpoints(pages_data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("\n\n---\n\n".join(out_parts), encoding="utf-8")
    print(f"Done. Written to {OUT_PATH}", flush=True)


if __name__ == "__main__":
    main()

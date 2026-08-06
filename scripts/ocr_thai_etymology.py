"""
Thai-Indian Etymology OCR sub-project (12 books, ~1,754 pages).

Per [[project-corpus-routing]] Plan B+ T-class: Vertex Gemini 2.5 Flash.
Thai academic books on Pali/Sanskrit etymology + loanwords in Thai.

Order: smallest first → validate pipeline early; if quality looks bad on
small books we kill before the 1025p dictionary.

Resume-safe: skips existing page_NNNN.md files. Concurrent within-book.
"""
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
import pymupdf
from google import genai
from google.genai import types

load_dotenv()
client = genai.Client(
    vertexai=True,
    project=os.getenv("GCP_PROJECT", "project-89be3322-1873-4418-b5f"),
    location=os.getenv("GCP_LOCATION", "us-central1"),
)

MODEL = "gemini-2.5-flash"
ROOT = Path.home() / "Claude/ocr"
ORIG = ROOT / "original_books"
WORK = ROOT / "working/thai_etymology"
LOG_FILE = ROOT / "scripts/ocr_thai_etymology.log"

BOOKS = [
    # (path, expected pages — for ordering)
    (ORIG / "Sombat/690215 All E Books-20260518T040223Z/04_Pali/631228 History of Pali Literature 02 บาลีคืออะไร อิทธิพลต่อภาษาไทย.pdf", 7),
    (ORIG / "Sombat/690519 Paper on Pali Sanskrit in Thai language.pdf", 17),
    (ORIG / "Sombat/Kowit The Puzzle of Words Discovering Semantic Change 22-8-68 (Final version).pdf", 19),
    (ORIG / "Sombat/RI23-59-Samasa in Thai Language.pdf", 19),
    (ORIG / "Sombat/690519 Sanskrit Loan words in Thai language.pdf", 20),
    (ORIG / "Sombat/690519 Pali Sanskrit in Old Thai Royal literature.pdf", 26),
    (ORIG / "Sombat/690519 Applied Sanskrit for Thai by Kusuma Raksamani.pdf", 57),
    (ORIG / "Sombat/690215 All E Books-20260518T040223Z/04_Pali/Highlighted 05 ภาษาศาสตร์ ว่าด้วยภาษาบาลี เสฐียรพงศ์ วรรณปก.pdf", 86),
    (ORIG / "Sombat/690519 Research on Pali Sanskrit in Thai language.pdf", 109),
    (ORIG / "core_texts/Bandhumetha - บาลีสันสกฤตในภาษาไทย.pdf", 168),
    (ORIG / "Sombat/690215 All E Books-20260518T040223Z/04_Pali/660503 บาลี-สันสกฤตวิจารณ์ เล่มหนึ่ง โดย พระมหาญาณธวัช ญาณทฺธโช.pdf", 201),
    (ORIG / "Sombat/690215 All E Books-20260518T040223Z/04_Pali/651124 ปทานุกรม (บาลี ไทย อังกฤษ สันสกฤต) ฉบับกรมพระจันทบุรีนฤนาถ.pdf", 1025),
]

PROMPT = """您是泰文-巴利-梵语对照学术 OCR 专家。逐字转录此页全部文字，输出 Markdown。

## 字符规则（严格）

**泰文：** 完整保留所有泰文字符、声调符号、元音附标、标点 ๆ ฯ ๛ « »
**IAST 拉丁转写：** 长音 ā ī ū ē ō；点下 ṭ ḍ ṇ ṣ ḥ ṃ；附下点 ṛ ḷ ṝ ḹ；鼻化/腭化 ñ ś ṅ
**天城体：** 原样保留所有 U+0900–U+097F 字符，不转写
**希腊/拉丁/古教会斯拉夫：** 保留原样，含所有重音和气息符号
**特殊：** 上标小字 ¹²³、° 、~ 、§ 保留

## Markdown 格式
- 标题 # ## ###
- 粗体 **…** / 斜体 *…*（梵巴词形通常斜体）
- 表格用 markdown table 对齐（四语词典类）
- 词条 lemma 用 ***粗斜体***
- 页眉/页脚（书名、页码）不转录
- 文件首行：`<!-- page N -->`

## 禁止
- 不修正"奇怪"拼写（古巴利、稀有梵语形保持原样）
- 不规范化任何附符
- 不补充或省略原文
- 不确定字符标 ⟨?⟩
- 不加开场白、解释、说明
- 不要 ```markdown 包裹

只输出转录文字。"""


def log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)


def page_to_png(doc, idx: int, dpi_scale: float = 3.0) -> bytes:
    page = doc[idx]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi_scale, dpi_scale))
    return pix.tobytes("png")


def transcribe(image_bytes: bytes, max_retries: int = 3) -> str:
    last_err = None
    for attempt in range(max_retries):
        try:
            r = client.models.generate_content(
                model=MODEL,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    types.Part.from_text(text=PROMPT),
                ],
            )
            return r.text or ""
        except Exception as e:
            last_err = e
            wait = 2 ** (attempt + 1)
            log(f"    retry {attempt+1}/{max_retries} after {wait}s: {type(e).__name__}: {e}")
            time.sleep(wait)
    raise RuntimeError(f"failed after {max_retries} retries: {last_err}")


def process_one_page(args):
    doc_path, idx, raw_dir, img_dir = args
    page_num = idx + 1
    out = raw_dir / f"page_{page_num:04d}.md"
    if out.exists() and out.stat().st_size > 10:
        return ("skipped", page_num, None)
    try:
        # pymupdf docs are not thread-safe — open per-task
        doc = pymupdf.open(str(doc_path))
        img = page_to_png(doc, idx, dpi_scale=3.0)
        doc.close()
        (img_dir / f"page_{page_num:04d}.png").write_bytes(img)
        text = transcribe(img)
        out.write_text(text, encoding="utf-8")
        return ("done", page_num, None)
    except Exception as e:
        return ("failed", page_num, f"{type(e).__name__}: {e}")


def process_book(pdf_path: Path, workers: int = 4):
    if not pdf_path.exists():
        log(f"NOT FOUND: {pdf_path}")
        return
    stem = pdf_path.stem
    book_dir = WORK / stem
    raw_dir = book_dir / "raw"
    img_dir = book_dir / "images"
    raw_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(str(pdf_path))
    total = len(doc)
    doc.close()
    log(f"=== {stem[:70]} ({total} pages) ===")

    tasks = [(pdf_path, i, raw_dir, img_dir) for i in range(total)]
    counts = {"done": 0, "skipped": 0, "failed": 0}
    failed_pages = []

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(process_one_page, t): t[1] for t in tasks}
        for fut in as_completed(futures):
            status, page_num, err = fut.result()
            counts[status] += 1
            if status == "failed":
                failed_pages.append((page_num, err))
            tot_processed = counts["done"] + counts["skipped"] + counts["failed"]
            if tot_processed % 20 == 0 or tot_processed == total:
                log(f"    {tot_processed}/{total} (done {counts['done']}, skip {counts['skipped']}, fail {counts['failed']})")

    log(f"  → done {counts['done']}, skipped {counts['skipped']}, failed {counts['failed']}")
    if failed_pages:
        log(f"  failed pages: {[p for p, _ in failed_pages[:10]]}{'...' if len(failed_pages) > 10 else ''}")


def main():
    log("=== Thai-Indian Etymology OCR sub-project ===")
    log(f"Books: {len(BOOKS)}, total ~{sum(p for _, p in BOOKS)} pages")
    WORK.mkdir(parents=True, exist_ok=True)
    for i, (pdf, _) in enumerate(BOOKS, 1):
        log(f"\n[{i}/{len(BOOKS)}] {pdf.name[:70]}")
        try:
            process_book(pdf, workers=4)
        except Exception as e:
            log(f"  BOOK CRASHED: {e}")
            log(traceback.format_exc())
    log("\n=== ALL DONE ===")


if __name__ == "__main__":
    main()

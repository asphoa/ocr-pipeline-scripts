"""
Wackernagel-Debrunner Altindische Grammatik Band II,1
(Einleitung zur Wortlehre + Nominalkomposition + Nachträge, 1905 / 1957 2. Auflage)
440 頁、德語 Antiqua + 行內斜體 IAST/希臘文，typography-faithful 政策
共用 prompt 來自 wackernagel_grammar_prompt.py
用法：
  全跑：.venv/bin/python scripts/wackernagel_bandII1.py
  測試單頁：PAGE_START=150 PAGE_END=150 .venv/bin/python scripts/wackernagel_bandII1.py
"""

import os
import sys
import time
from pathlib import Path
from dotenv import load_dotenv
import pymupdf
from google import genai
from google.genai import types

sys.path.insert(0, str(Path(__file__).parent))
from wackernagel_grammar_prompt import PROMPT

load_dotenv()
client = genai.Client(
    vertexai=True,
    project=os.getenv("GCP_PROJECT", "project-89be3322-1873-4418-b5f"),
    location=os.getenv("GCP_LOCATION", "us-central1"),
)

PDF_PATH   = Path.home() / "Claude/ocr/01_inputs/IE/04_吠陀語法與文獻/Wackernagel_Bd_II_1_Nominalkomposition.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Wackernagel_BandII1/gemini"
IMAGE_DIR  = Path.home() / "Claude/ocr/03_working/Wackernagel_BandII1/images"
LOG_FILE   = Path.home() / "Claude/ocr/scripts/wackernagel_bandII1.log"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = int(os.getenv("PAGE_START", "1"))
PAGE_END   = int(os.getenv("PAGE_END", "440"))


def log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def page_to_image(doc, page_idx: int, dpi_scale: float = 4.0) -> bytes:
    page = doc[page_idx]
    mat = pymupdf.Matrix(dpi_scale, dpi_scale)
    pix = page.get_pixmap(matrix=mat)
    return pix.tobytes("png")


def transcribe_with_retry(image_bytes: bytes, max_retries: int = 3) -> str:
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-pro",
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    types.Part.from_text(text=PROMPT),
                ],
            )
            return response.text
        except Exception as e:
            wait = 2 ** (attempt + 1)
            log(f"  重試 {attempt+1}/{max_retries}（等 {wait}s）：{e}")
            time.sleep(wait)
    raise RuntimeError(f"重試 {max_retries} 次失敗")


def main():
    doc = pymupdf.open(str(PDF_PATH))
    total = len(doc)
    log(f"=== Wackernagel Bd. II.1 開跑 ===")
    log(f"PDF 共 {total} 頁，目標 {PAGE_START}–{PAGE_END}")

    done = 0
    skipped = 0
    failed = []

    for page_1based in range(PAGE_START, PAGE_END + 1):
        idx = page_1based - 1
        out_file = OUTPUT_DIR / f"page_{page_1based:03d}.md"
        img_file = IMAGE_DIR / f"page_{page_1based:03d}.png"

        if out_file.exists():
            skipped += 1
            continue

        try:
            img = page_to_image(doc, idx, dpi_scale=4.0)
            img_file.write_bytes(img)
            text = transcribe_with_retry(img)
            out_file.write_text(text, encoding="utf-8")
            done += 1
            if done % 10 == 0:
                log(f"進度：{page_1based}/{PAGE_END}（新做 {done}，跳過 {skipped}）")
        except Exception as e:
            log(f"❌ 第 {page_1based} 頁失敗：{e}")
            failed.append(page_1based)

        time.sleep(2)

    doc.close()
    log(f"=== 完成 ===")
    log(f"新轉錄 {done} 頁，跳過已存在 {skipped} 頁")
    if failed:
        log(f"失敗頁面：{failed}")
    else:
        log("無失敗頁")


if __name__ == "__main__":
    main()

"""
Mayrhofer EWAia Band II 全本 Gemini 轉錄
865 頁、單欄、IAST+希臘+PIE 重建混排
用法：.venv/bin/python scripts/mayrhofer_bandII.py
特性：
- resume 邏輯：已存在的 page_NNN.md 跳過
- 失敗重試 3 次（exponential backoff）
- 進度日誌：scripts/mayrhofer_bandII.log
"""

import os
import time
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

PDF_PATH   = Path.home() / "Claude/ocr/01_inputs/IE/05_Mayrhofer_詞源辭書/Mayrhofer_EWAia_Band_II.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandII/gemini"
IMAGE_DIR  = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandII/images"
LOG_FILE   = Path.home() / "Claude/ocr/scripts/mayrhofer_bandII.log"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = 1
PAGE_END   = 865

PROMPT = """你是印歐語言學專家，正在轉錄 Manfred Mayrhofer 的 *Etymologisches Wörterbuch des Altindoarischen* (EWAia, Band II, 1996) 之內頁。這是德語詞源辭書，每個詞條給出梵語形式、印歐語比較、語源學討論。

請看圖像，逐字轉錄所有文字，輸出 Markdown。

## 字符識別規則（必須嚴格遵守）

**IAST 變音符：**
- 長音：ā ī ū ḹ ṝ（macron）
- 點下：ṭ ḍ ṇ ṣ ḥ ṃ ṛ ḷ
- 鼻化/腭化：ñ ś ṅ
- 吠陀重音：á é í ó ú（acute）, à è ì ò ù（grave/svarita）
- 組合：ā́（macron + acute）、ī̆（macron + breve，吐火羅常見）、ī̃（macron + tilde）— 必須準確還原組合

**PIE 重建形式：**
- 開頭星號 `*` 必須保留
- 上標必須用 Unicode 上標：ʰ ʷ ⁱ ʲ ⁿ ʸ
- 喉音必須用下標數字：h₁ h₂ h₃
- 例：`*pgʰn(h)ūH-`、`*a-gʰn-ī̆ja-`、`*peh₂-`、`*h₃Engʰ-`

**希臘字母：**
- 直接用 Unicode 希臘字母：γόνος、ἀφνειός、ἄγχω、Ζεύς
- 保留所有重音和氣息符號

**Mayrhofer 特殊符號：**
- `°` 是「續寫佔位符」，必須保留（不要寫成 `"` 或 `'`）
- `~` 表示對比關係，保留
- 上標小字（如 `JAV¹`、`AÑC¹`、`AiGr I²`）必須用上標數字保留

**德語特殊字符：**
- ä ö ü ß 必須保留，不要換成 ae oe ue ss
- ǫ ъ ь（古教會斯拉夫語）保留原樣

## Markdown 格式

- **詞條（lemma）** 用粗體斜體：`***ágra-***`
- *書目縮寫和外語詞* 用斜體：`*RV*、*AV*、*AiGr II 2,61*、*lat. uncus*`
- 普通德語敘述用羅馬體
- 縮排的補充段落保持原縮排（用兩個空格表示）
- 詞條與詞條之間用空行分隔
- 頁眉（如 "45" 和 "ágra- - agrimá-"）不要轉錄
- 頁碼單獨列在文件開頭：`<!-- page N -->`

## 絕對禁止

- 不得「修正」任何看起來奇怪的拼寫（PIE 重建形式、阿維斯陀語形、稀有梵語形）
- 不得規範化任何符號（h₂ 不可寫成 h、ā 不可寫成 a、ī̆ 不可寫成 ī）
- 不得補充或省略原文內容 — 每一行、每一個引文編號都必須轉錄
- 不確定的符號用 `⟨?⟩` 標記，絕不猜測
- 不要加任何說明、開場白、解釋

只輸出轉錄文字。"""


def log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)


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
    log(f"=== Band II 開跑 ===")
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

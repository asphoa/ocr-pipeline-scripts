"""
Hauschild: Register zur Altindischen Grammatik von Jakob Wackernagel
und Albert Debrunner (1964)
260 頁、三欄索引（lemma + 卷碼/頁碼/行碼引用列表），typography-faithful 政策
獨立 prompt（與語法卷不同——這是索引，不是論述文體）
用法：
  全跑：.venv/bin/python scripts/hauschild_register.py
  測試單頁：PAGE_START=100 PAGE_END=100 .venv/bin/python scripts/hauschild_register.py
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

PDF_PATH   = Path.home() / "Claude/ocr/01_inputs/IE/04_吠陀語法與文獻/Hauschild_Register_zur_AiG.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Hauschild_Register/gemini"
IMAGE_DIR  = Path.home() / "Claude/ocr/03_working/Hauschild_Register/images"
LOG_FILE   = Path.home() / "Claude/ocr/scripts/hauschild_register.log"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = int(os.getenv("PAGE_START", "1"))
PAGE_END   = int(os.getenv("PAGE_END", "260"))

PROMPT = """你是印歐語言學專家，正在轉錄 Richard Hauschild 的 *Register zur Altindischen Grammatik von Jakob Wackernagel und Albert Debrunner* (Göttingen, Vandenhoeck & Ruprecht, 1964) 之內頁。這是一份德語編寫的索引，每一個條目（entry）是「斜體梵語詞元 + 卷代碼-頁碼-行碼引用列表」。

請看圖像，逐字轉錄所有實質內容，輸出 Markdown。

## ⚠️ 字符保真規則（最高優先級）

本書與 Wackernagel-Debrunner AiG 同套排版慣例：syllabic/retroflex/anusvāra 全部用點下 (dot below)，不用環下 (ring below)。

對照表：

| ṛ U+1E5B | ḷ U+1E37 | ḹ U+1E39 | ṝ U+1E5D | ṃ U+1E43 | ḥ U+1E25 | ṇ U+1E47 | ṭ U+1E6D | ḍ U+1E0D | ṣ U+1E63 | ṅ U+1E45 | ñ U+00F1 | ś U+015B |

**⛔ 絕對禁止輸出 U+0325 (COMBINING RING BELOW)。** 若被訓練成自動套用 v1.1 規範把 ṛ 改為 r̥（r + U+0325）——關閉那個行為。書上是 ṛ 就輸出 ṛ。

不加 `[[lang]]` 語言標籤；希臘字直接打 Unicode（極罕見於本書）。可修正明顯 OCR 錯誤；**不得**規範化奇怪拼法。

## 三欄閱讀順序（**極重要**）

本書版面為**三欄**並列。閱讀順序：**先讀完左欄全部（由上至下），再讀中欄全部（由上至下），最後讀右欄全部（由上至下）**。**絕對不要在欄之間交錯讀**，否則整頁次序會亂。每欄較窄、條目短，注意不要把長 entry 的續行誤判為下一條。

## 索引條目結構

每一個條目（entry）的結構：
```
*斜體詞元*  [卷代碼] [頁碼][. 頁碼][; 卷代碼 頁碼 ...]
```

例：
- `*tathāvidha-* b 68. 119` → Bd II.1 第 68 頁與 119 頁
- `*tathya-* a 695. 834. 839` → Bd I 三處
- `*tad* (Adv.), *tad-*, *-tad* a 627. 631. 643. 647. 715. 729; ...` → 多形式並列、跨多卷

**卷代碼（不要轉譯，照印原字母）：**
- `ig` = Renou *Introduction générale*
- `a` = Bd. I
- `aa` = Nachträge zu Bd. I
- `b` = Bd. II,1
- `bb` = Nachträge zu Bd. II,1
- `c` = Bd. II,2
- `d` = Bd. III

## Markdown 格式（每個 entry 一段）

```
*lemma* ref-list
```

連續多個 entry 之間用空行分隔。若一個 entry 的 ref-list 在原書中跨多行（書中以縮排表示續行），轉錄時 reflow 成單行；保留原 `.` `,` `;` 等內部分隔符。

## 詞元（lemma）的特殊形式

- 名詞：`*tathāvidha-*`（後 `-` 表示帶尾綴連接）、`*tad*` 純詞
- 尾綴：`*-tad*`、`*-as*`（前置 `-`）
- 前綴：`*tad-*`、`*ud-*`
- 動詞詞根：若書印 `√form` 保留 `√`
- 多形式並列：每個形式都用 `*...*` 包

## 頁眉處理

每頁最頂端橫帶含：左 = 首詞元（如 "tathāvidha"）、中 = 頁碼（如 "102"）、右 = 末詞元（如 "tamām"）。**整條頁眉不轉錄為內容**；只在檔首寫：

```
<!-- page N -->
<!-- range: first_lemma–last_lemma -->
```

## 字符規則

- 斜體 `*...*`
- 數字、`.` `,` `;` `(` `)` `→` `=` 等標點按印保留
- 德語 ä ö ü ß 保留原樣
- 上標（如書印 `²`、`a²` 標示某書次版本）→ 用 Unicode 上標 `²` 或 `<sup>2</sup>`
- 不確定字符用 `⟨?⟩`

## 絕對禁止

- **不得跨欄交錯閱讀**——左欄完，再中欄，最後右欄
- 不得規範化任何符號（ṛ 不換 r̥、ñ 不換 n）
- 不得補充或省略原文——每一個 entry、每一個 ref 都必須轉錄
- 不確定的字符用 `⟨?⟩`，絕不猜測
- 不要加任何說明、開場白、解釋

只輸出轉錄文字。"""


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
    log(f"=== Hauschild Register 開跑 ===")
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

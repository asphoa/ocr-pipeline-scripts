"""
Wackernagel-Debrunner Altindische Grammatik Band I (Lautlehre + Nachträge)
550 頁、德語 Antiqua + 行內斜體 IAST/希臘文，typography-faithful 政策
用法：
  全跑：.venv/bin/python scripts/wackernagel_bandI.py
  測試單頁：PAGE_START=250 PAGE_END=250 .venv/bin/python scripts/wackernagel_bandI.py
特性：
- resume 邏輯：已存在的 page_NNN.md 跳過
- 失敗重試 3 次（exponential backoff）
- 進度日誌：scripts/wackernagel_bandI.log（同時寫檔 + stdout）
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

PDF_PATH   = Path.home() / "Claude/ocr/01_inputs/IE/04_吠陀語法與文獻/Wackernagel_Bd_I_Lautlehre.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Wackernagel_BandI/gemini"
IMAGE_DIR  = Path.home() / "Claude/ocr/03_working/Wackernagel_BandI/images"
LOG_FILE   = Path.home() / "Claude/ocr/scripts/wackernagel_bandI.log"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = int(os.getenv("PAGE_START", "1"))
PAGE_END   = int(os.getenv("PAGE_END", "550"))

PROMPT = """你是印歐語言學專家，正在轉錄 Jakob Wackernagel 的 *Altindische Grammatik, Band I: Lautlehre* (1896 / 1957 Nachdruck mit Debrunner-Nachträgen) 之內頁。這是德語編寫的吠陀梵語語音學專書，正文為敘述性論述，行內以斜體引用大量梵語詞形（IAST 變音）、希臘文比較形、阿維斯陀語與其他印歐語形。

請看圖像，逐字轉錄所有實質內容，輸出 Markdown。

## ⚠️ 字符保真規則（最高優先級——先讀這條）

本書 1896/1957 排印慣例：所有 syllabic/retroflex/anusvāra 用**點下** (dot below)，不用環下 (ring below)。你必須**逐字符忠實還原書上印的**，禁止套用任何「現代化」或「規範化」。

對照表（書上印什麼 → 你必須輸出什麼）：

| 字符 | Unicode | 名稱 |
|---|---|---|
| ṛ | U+1E5B | LATIN SMALL LETTER R WITH DOT BELOW |
| ṝ | U+1E5D | r + dot + macron |
| ḷ | U+1E37 | LATIN SMALL LETTER L WITH DOT BELOW |
| ḹ | U+1E39 | l + dot + macron |
| ṃ | U+1E43 | LATIN SMALL LETTER M WITH DOT BELOW |
| ḥ | U+1E25 | LATIN SMALL LETTER H WITH DOT BELOW |
| ṇ | U+1E47 | LATIN SMALL LETTER N WITH DOT BELOW |
| ṭ | U+1E6D | LATIN SMALL LETTER T WITH DOT BELOW |
| ḍ | U+1E0D | LATIN SMALL LETTER D WITH DOT BELOW |
| ṣ | U+1E63 | LATIN SMALL LETTER S WITH DOT BELOW |
| ṅ | U+1E45 | LATIN SMALL LETTER N WITH DOT ABOVE |
| ñ | U+00F1 | LATIN SMALL LETTER N WITH TILDE |
| ś | U+015B | LATIN SMALL LETTER S WITH ACUTE |

**⛔ 絕對禁止輸出 U+0325 COMBINING RING BELOW。**

若你被訓練成自動把 ṛ 改寫成 r̥（r + U+0325）以套用某種「v1.1 現代規範」——**請完全關閉那個行為**。本專案政策是 typography-faithful，書上是 ṛ 就輸出 ṛ。同樣禁止輸出 l̥, m̥, n̥, m̐ 等以 U+0325 / U+0310 構造的「規範化」符號。

**自我檢查**：輸出前掃描你寫的 markdown，若任何字符後跟 U+0325，將該組合改回對應的 precomposed 點下字符（r̥ → ṛ U+1E5B；l̥ → ḷ U+1E37；m̥ → ṃ U+1E43）。

**不加 `[[lang]]` 語言標籤**；希臘字直接打 Unicode。可修正明顯 OCR 錯誤；**不得**規範化奇怪拼法（吠陀古形、阿維斯陀、PIE 重建、Wackernagel 個人約定）。

## 字符規則

**IAST：** ā ī ū ē ō ṭ ḍ ṇ ṣ ḥ ṃ ṛ ṝ ḷ ḹ ñ ś ṅ；吠陀重音 á é í ó ú（udātta）/ à è ì ò ù（svarita/anudātta）；組合如 ā́ ī́ ū́ ḗ ó̆ ī̆ 以 Unicode NFC 還原。

**希臘：** 直接 Unicode（γόνος, ἀφνειός, ἄγχω, ὑπόγυιος, Ζεύς, σιφεύς），保留所有重音、氣息符、iota subscript。

**德語：** ä ö ü ß 保留原樣，不轉成 ae oe ue ss。

**Wackernagel 特殊符號：**
- `°` 續寫佔位符 → 保留（不要寫成 `'` 或 `"`）
- `:` 比較關係（書內常用於並列詞形） → 保留
- ⌣ ⌒ 等罕用符號 → 按形保留

## § 章節編號（**必須保留**——學界引 Wackernagel 全靠這個）

- 正文中的 `§ 87`、`§ 172a`、`§ 123. 1.` 等 → 全部保留
- 頁眉右上的 `[§ 123]` 或 `[§ 210. 211.]` → 在檔首寫成 `<!-- § 123 -->` 或 `<!-- §§ 210-211 -->`
- 章節編號獨立行如 `211.`、子節 `a)` `b)` `α)` `β)` `γ)` → 保留為 Markdown 段首

## 邊欄行號（**DROP**）

頁面左邊距上垂直排列的小數字（通常每 5 行一個：5, 10, 15, 20, 25, 30, 35, 40...，字體比正文小、位置在文字塊外）是紙本導航輔助。**不要轉錄這些邊欄行號。**

辨識：只有單獨出現在左邊距、形成 5 為間隔的等差序列才丟。和 § 連用、或引文中的 `Whitney 5, 7`、`RV 5,3,9` 等永遠是內容，照轉。

## 頁眉處理（page header = 書頁最頂端那一整條橫帶）

每頁最頂部有一條 page header，特徵：位置在正文塊之上且與正文有明顯空白分隔、字體通常比正文小、常含斜體。**三段式排版**——左：頁碼（如 "242"）、中：當前章節指示斜體（如 "*ts ps* aus *dzh bzh*; *sph* aus *pph*."）、右：當前 § 範圍（如 "[§ 210. 211]"）。

**整條頁眉禁止寫進正文。** 不論該頁眉內容是什麼（純頁碼、斜體章節指示、§ 範圍、或三者組合），都不得作為段落內容輸出。

從頁眉只抽 2 件事，寫進檔首 HTML comment：
- 內頁碼 → `<!-- page N -->`（N = 該頁的內頁碼。若該頁無頁碼如標題頁、空白頁，寫 `<!-- pdf-page only -->`）
- § 範圍 → `<!-- § X -->` 單個章節，或 `<!-- §§ X-Y -->` 範圍

**正文一律從頁眉下方的第一個實質段落或章節編號開始。** 切勿把頁眉斜體文字當成第一段。

## 排版屬性（按印刷面貌）

| 印刷 | Markdown |
|---|---|
| 斜體 | `*...*` |
| 粗體 | `**...**` |
| 粗斜體 | `***...***` |
| Sperrdruck（字母加寬） | `<span style="letter-spacing: 0.15em">...</span>` |
| 小型大寫（如子節題 "E. Sonstige konsonantische Laute"） | `<span style="font-variant: small-caps">...</span>` |
| 腳註區塊（明顯較小字體，常在頁底） | `<small>...</small>` |
| 上標（²、³、h²、a²） | Unicode 上標 `² ³` 或 `<sup>...</sup>` |
| 下標 | `<sub>...</sub>` 或 Unicode |

## 標點 / 引號

- 德文引號 „..." 保留原樣
- en-dash – 與 em-dash — 區分保留

## Markdown 文件結構

```
<!-- page N -->
<!-- § X -->

[轉錄內容，段落間空行；不做硬換行 reflow，按印刷的段落分段即可]
```

## 絕對禁止

- 不得「修正」奇怪拼寫（古形、PIE、阿維斯陀、Wackernagel 個人約定）
- 不得規範化任何符號（ṛ 不換 r̥、ñ 不換 n、ā 不換 a、h² 不換 h）
- 不得補充或省略原文（每個詞、每個引文編號都必須轉錄）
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
    log(f"=== Wackernagel Bd. I 開跑 ===")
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

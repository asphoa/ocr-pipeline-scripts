"""
Mayrhofer EWAia Band I 質量試驗（pages 100-105）
高 DPI 渲染 + Gemini 2.5 Pro 視覺轉錄
用法：python mayrhofer_test.py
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

PDF_PATH   = Path.home() / "Claude/ocr/01_inputs/IE/05_Mayrhofer_詞源辭書/Mayrhofer_EWAia_Band_I.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Mayrhofer_test/gemini"
IMAGE_DIR  = Path.home() / "Claude/ocr/03_working/Mayrhofer_test/images"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

PAGE_START = 100  # 1-based, inclusive
PAGE_END   = 105  # 1-based, inclusive

PROMPT = """你是印歐語言學專家，正在轉錄 Manfred Mayrhofer 的 *Etymologisches Wörterbuch des Altindoarischen* (EWAia, Band I, 1992) 之內頁。這是德語詞源辭書，每個詞條給出梵語形式、印歐語比較、語源學討論。

請看圖像，逐字轉錄所有文字，輸出 Markdown。

## 字符識別規則（必須嚴格遵守）

**IAST 變音符：**
- 長音：ā ī ū ḹ ṝ（macron）
- 點下：ṭ ḍ ṇ ṣ ḥ ṃ ṛ ḷ
- 鼻化/腭化：ñ ś
- 吠陀重音：á é í ó ú（acute）, à è ì ò ù（grave/svarita）
- 組合：ā́（macron + acute）、ī̆（macron + breve，吐火羅常見）、ī̃（macron + tilde）— 必須準確還原組合

**PIE 重建形式：**
- 開頭星號 `*` 必須保留
- 上標必須用 Unicode 上標：ʰ ʷ ⁱ ʲ ⁿ
- 喉音必須用下標數字：h₁ h₂ h₃
- 例：`*pgʰn(h)ūH-`、`*a-gʰn-ī̆ja-`、`*peh₂-`

**希臘字母：**
- 直接用 Unicode 希臘字母：γόνος、ἀφνειός、ἄγχω、Ζεύς
- 保留所有重音和氣息符號

**德語特殊字符：**
- ä ö ü ß 必須保留，不要換成 ae oe ue ss

## Markdown 格式

- **詞條（lemma）** 用粗體斜體：`***ágra-***`
- *書目縮寫和外語詞* 用斜體：`*RV*、*AV*、*AiGr II 2,61*、*lat. uncus*`
- 普通德語敘述用羅馬體
- 釋義詞條的解釋部分（如 "n. Spitze, äußerstes Ende"）保留斜體標記
- 縮排的補充段落保持原縮排（用兩個空格表示）
- 詞條與詞條之間用空行分隔
- 頁眉（如 "45" 和 "ágra- - agrimá-"）不要轉錄
- 頁碼單獨列在文件開頭：`<!-- page N -->`

## 絕對禁止

- 不得「修正」任何看起來奇怪的拼寫（PIE 重建形式、阿維斯陀語形、稀有梵語形）
- 不得規範化任何符號（h₂ 不可寫成 h、ā 不可寫成 a、ī̆ 不可寫成 ī）
- 不得補充原文沒有的內容
- 不確定的符號用 `⟨?⟩` 標記，絕不猜測
- 不要加任何說明、開場白、解釋

只輸出轉錄文字。"""


def page_to_image(doc, page_idx: int, dpi_scale: float = 4.0) -> bytes:
    """高 DPI 渲染，保留 diacritic 細節。dpi_scale=4 ≈ 288 DPI"""
    page = doc[page_idx]
    mat = pymupdf.Matrix(dpi_scale, dpi_scale)
    pix = page.get_pixmap(matrix=mat)
    return pix.tobytes("png")


def transcribe_page(image_bytes: bytes) -> str:
    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
            types.Part.from_text(text=PROMPT),
        ],
    )
    return response.text


def main():
    doc = pymupdf.open(str(PDF_PATH))
    print(f"PDF 共 {len(doc)} 頁，測試範圍 {PAGE_START}–{PAGE_END}")

    for page_1based in range(PAGE_START, PAGE_END + 1):
        idx = page_1based - 1
        img = page_to_image(doc, idx, dpi_scale=4.0)

        # 保存圖像供肉眼對照
        img_file = IMAGE_DIR / f"page_{page_1based:03d}.png"
        img_file.write_bytes(img)

        out_file = OUTPUT_DIR / f"page_{page_1based:03d}.md"
        if out_file.exists():
            print(f"跳過第 {page_1based} 頁（已存在）")
            continue

        print(f"轉錄第 {page_1based} 頁 ...", end=" ", flush=True)
        try:
            text = transcribe_page(img)
            out_file.write_text(text, encoding="utf-8")
            print(f"✓ ({len(text)} 字符)")
        except Exception as e:
            print(f"❌ {e}")
        time.sleep(2)

    doc.close()
    print(f"\n完成。結果：{OUTPUT_DIR}/")
    print(f"圖像：{IMAGE_DIR}/")


if __name__ == "__main__":
    main()

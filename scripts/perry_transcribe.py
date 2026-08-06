"""
Perry 1936 A Sanskrit Primer 视觉转录脚本
扫描版PDF → 正确IAST + 梵文罗马化
用法：python perry_transcribe.py

基於 goto_transcribe.py 改編。Perry Primer 是教學用書，
1936 年版本，由 Columbia University Press 出版，主要內容
為梵文語法教學，例詞、變格表、習題等。
"""

import os
import time
import base64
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

PDF_PATH   = Path.home() / "Claude/ocr/archive/test_pdfs/A Sanskrit Primer.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Perry_A_Sanskrit_Primer/pages"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROMPT = """你是梵文文法专家，正在转录 Perry 1936 A Sanskrit Primer（Columbia University Press 第二版重印本）。

这本书是 1936 年扫描版 PDF，请看图像，逐字转录所有文字。

关键符号识别规则（必须严格遵守）：
1. IAST 长音：ā ī ū（带横线），不能写成 a i u
2. 鼻音和喉音：ṅ ñ ṇ ṃ ḥ — 各有点位置不同，不能混淆
3. 卷舌音：ṭ ḍ ṇ ṣ — 下点
4. 颚音：ś（c-cedilla 形）和 ṣ（卷舌 s）不同
5. 元音 ṛ ḷ（带下点），与子音 r l 不同
6. 字段编号（如 §103、115、§347 等）必须保留原样
7. 重音符号：á é ó 罕见但可能出现于例詞
8. 表格保持表格结构（用 markdown 表格或对齐空格）
9. 习题练习按原书编号

绝对禁止：
- 不得规范化任何符号（ā 不能写成 a）
- 不得补充或推断任何内容
- 不得改变任何语言学术语或词形的拼写
- 不得改写、改述、或"修正"原文内容
- 不得跳过任何字、词、注释、脚注

输出格式：
- 保留原文段落结构
- 章节标题用 # ## ### 等 markdown 标记，按原书层级
- 例詞、词形变化表照原样转录（含标号）
- 脚注单独成段，前加 [fn. N]
- 页眉页脚不转录（"A Sanskrit Primer" 这类）
- 只输出转录文字，不加任何解释"""

def page_to_image(doc, page_num: int) -> bytes:
    """把PDF页面渲染成高清PNG"""
    page = doc[page_num]
    mat = pymupdf.Matrix(3, 3)  # 3x = ~216 dpi
    pix = page.get_pixmap(matrix=mat)
    return pix.tobytes("png")

def transcribe_page(image_bytes: bytes, page_num: int) -> str:
    """用Gemini 2.5 Pro转录单页"""
    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=[
            types.Part.from_bytes(
                data=image_bytes,
                mime_type="image/png"
            ),
            types.Part.from_text(text=PROMPT)
        ]
    )
    return response.text

def main():
    doc = pymupdf.open(str(PDF_PATH))
    total = len(doc)
    print(f"共 {total} 页")

    for page_num in range(total):
        out_file = OUTPUT_DIR / f"page_{page_num+1:03d}.md"
        if out_file.exists():
            print(f"跳过第{page_num+1}页（已存在）")
            continue

        print(f"转录第 {page_num+1}/{total} 页...", end=" ", flush=True)
        try:
            img = page_to_image(doc, page_num)
            text = transcribe_page(img, page_num)
            out_file.write_text(text, encoding="utf-8")
            print(f"✓ ({len(text)} 字符)")
        except Exception as e:
            print(f"❌ {e}")
        time.sleep(2)

    doc.close()
    print(f"\n完成，结果在 {OUTPUT_DIR}/")

if __name__ == "__main__":
    main()

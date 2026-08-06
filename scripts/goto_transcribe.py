"""
Goto 2013 视觉转录脚本
自定义字体PDF → 正确IAST + 希腊字母 + PIE符号
用法：python goto_transcribe.py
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

PDF_PATH   = Path.home() / "Claude/ocr/archive/test_pdfs/Goto_2013_OIA_Morphology.pdf"
OUTPUT_DIR = Path.home() / "Claude/ocr/03_working/Goto_2013/pages"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROMPT = """你是印欧语言学专家，正在转录一本关于古印度-雅利安语形态学的学术著作（Goto 2013）。

这本书使用自定义字体，屏幕上显示正常但PDF文字层已损坏。请看图像，逐字转录所有文字。

关键符号识别规则（必须严格遵守）：
1. 喉音符号：h₁ h₂ h₃ 必须带下标数字，根据语言学上下文判断哪个喉音
2. IAST长音：ā ī ū（带横线），不能写成 a i u
3. 重音符号：á é ó（急重音），à（抑音/independent svarita）
4. 组合符号：ā́（长音+重音），这在吠陀材料里很常见
5. 希腊字母：直接用Unicode希腊字母转录（Ζεύς、Διός等）
6. PIE重建形式：星号 * 开头，保留所有上下标
7. 梵文IAST：ṭ ḍ ṇ ṣ ś ṃ ḥ ṛ ḷ 等，不能用普通字母替代
8. 不确定的符号：用 ⟨?⟩ 标记，绝不猜测

绝对禁止：
- 不得规范化任何符号（h₂ 不能写成 h，ā 不能写成 a）
- 不得补充或推断任何内容
- 不得改变任何语言学术语的拼写

输出格式：
- 保留原文段落结构
- 脚注单独成段，前加 [fn. N]
- 页眉页脚不转录
- 只输出转录文字，不加任何解释"""

def page_to_image(doc, page_num: int) -> bytes:
    """把PDF页面渲染成高清PNG"""
    page = doc[page_num]
    mat = pymupdf.Matrix(3, 3)  # 3x缩放 = 约216dpi，清晰度足够
    pix = page.get_pixmap(matrix=mat)
    return pix.tobytes("png")

def transcribe_page(image_bytes: bytes, page_num: int) -> str:
    """用Gemini 2.5 Pro转录单页"""
    image_b64 = base64.standard_b64encode(image_bytes).decode()
    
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
    print(f"\n测试完成，结果在 {OUTPUT_DIR}/")
    print("检查质量后再决定是否全书处理")

if __name__ == "__main__":
    main()
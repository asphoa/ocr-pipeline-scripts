"""
Gemini Flash 校对脚本 — 针对梵文OCR三类系统性错误
用法：python proofread.py --input ./test_output --output ./proofread_output
"""

import os
import time
import argparse
from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(
    vertexai=True,
    project=os.getenv("GCP_PROJECT", "project-89be3322-1873-4418-b5f"),
    location=os.getenv("GCP_LOCATION", "us-central1"),
)

SYSTEM_PROMPT = """你是梵文学术文本的校对专家。你的任务是修复OCR扫描产生的三类系统性错误，不做其他任何修改。

三类需要修复的错误：

1. 特殊符号乱码：OCR把IAST变音符号识别成乱码。规则：
   - $ ¿ ₹ @ 等符号出现在梵文转写语境中，根据上下文判断应该是哪个IAST字符
   - 常见替换：ṣ（舌叶擦音）、ṭ（舌叶塞音）、ḍ（浊舌叶音）、ṇ（舌叶鼻音）、ś（腭擦音）
   - 例：$ → ṣ，₹ → ṛ（当在梵文词中时）

2. 页码混入正文：页面顶部或底部的单独数字行（如单独一行只有"4"或"19"）是页码，删除。
   但保留正文中引用段落编号的数字（如"§ 92"、"p. 27"）。

3. 表格结构崩溃：declension表格、conjugation表格的列变成了散行。
   在崩溃的表格前后加上注释标记：<!-- TABLE_NEEDS_REVIEW --> 供人工处理。

绝对规则：
- 不改动任何英文正文
- 不改动已经正确的IAST字符（ā ī ū ṃ ḥ等）
- 不改动天城体字符
- 不补充任何内容，只修复明确的错误
- 不确定的地方保留原文，在后面加 [?]

直接输出修复后的文本，不要任何解释。"""

def proofread_chunk(text: str) -> str:
    """用Gemini Flash校对一个文本块"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=f"{SYSTEM_PROMPT}\n\n以下是需要校对的OCR文本：\n\n{text}"
    )
    return response.text

def proofread_file(input_path: Path, output_path: Path, chunk_size: int = 150):
    """
    分块处理文件，避免超出context限制
    chunk_size: 每块行数
    """
    lines = input_path.read_text(encoding="utf-8").splitlines()
    total = len(lines)
    chunks = [lines[i:i+chunk_size] for i in range(0, total, chunk_size)]
    
    print(f"  共{total}行，分{len(chunks)}块处理")
    
    result_parts = []
    for i, chunk in enumerate(chunks, 1):
        print(f"    块 {i}/{len(chunks)}...", end=" ", flush=True)
        try:
            text = "\n".join(chunk)
            corrected = proofread_chunk(text)
            result_parts.append(corrected)
            print("✓")
        except Exception as e:
            print(f"❌ {e}")
            result_parts.append("\n".join(chunk))  # 失败时保留原文
        time.sleep(1)  # 避免触发rate limit
    
    output_path.write_text("\n".join(result_parts), encoding="utf-8")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)
    out_path.mkdir(parents=True, exist_ok=True)

    files = sorted(in_path.glob("*.md"))
    print(f"找到 {len(files)} 个文件")

    for i, f in enumerate(files, 1):
        out_file = out_path / f.name
        if out_file.exists():
            print(f"[{i}/{len(files)}] 跳过: {f.name}")
            continue
        print(f"[{i}/{len(files)}] 校对: {f.name}")
        proofread_file(f, out_file)
        print(f"  ✅ → {out_file.name}")

if __name__ == "__main__":
    main()

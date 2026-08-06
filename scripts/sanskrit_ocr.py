"""
梵文批量 OCR — Azure Document Intelligence SDK 1.0.x（逐页版）
用法：python sanskrit_ocr.py --input ./test_pdfs --output ./test_output
"""

import os
import time
import argparse
from pathlib import Path
from dotenv import load_dotenv
import pymupdf
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import DocumentContentFormat
from azure.core.credentials import AzureKeyCredential

load_dotenv()

ENDPOINT = os.getenv("AZURE_DI_ENDPOINT")
KEY      = os.getenv("AZURE_DI_KEY")


def ocr_pdf(client: DocumentIntelligenceClient, pdf_path: Path) -> str:
    """逐页处理，避免超时"""
    doc = pymupdf.open(str(pdf_path))
    total = len(doc)
    print(f"  共 {total} 页，逐页处理中...")

    all_text = []
    for i, page in enumerate(doc):
        mat = pymupdf.Matrix(2, 2)
        pix = page.get_pixmap(matrix=mat)
        img_bytes = pix.tobytes("png")

        try:
            poller = client.begin_analyze_document(
                "prebuilt-read",
                body=img_bytes,
                content_type="image/png",
                output_content_format=DocumentContentFormat.MARKDOWN,
            )
            result = poller.result()
            all_text.append(result.content or "")
            print(f"    页 {i+1}/{total} ✓")
        except Exception as e:
            print(f"    页 {i+1}/{total} ❌ {e}")
            all_text.append(f"\n<!-- 页{i+1}识别失败: {e} -->\n")

        time.sleep(0.5)

    doc.close()
    return "\n\n---\n\n".join(all_text)


def batch_ocr(input_dir: str, output_dir: str, delay: float = 1.5):
    client = DocumentIntelligenceClient(ENDPOINT, AzureKeyCredential(KEY))
    in_path  = Path(input_dir)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    pdfs = sorted(in_path.glob("*.pdf"))
    print(f"找到 {len(pdfs)} 个 PDF")

    for i, pdf in enumerate(pdfs, 1):
        out_file = out_path / f"{pdf.stem}.md"

        if out_file.exists():
            print(f"[{i}/{len(pdfs)}] 跳过（已存在）: {pdf.name}")
            continue

        print(f"[{i}/{len(pdfs)}] 处理中: {pdf.name}")
        try:
            text = ocr_pdf(client, pdf)
            out_file.write_text(text, encoding="utf-8")
            print(f"  ✅ 已保存 → {out_file.name}  ({len(text)} 字符)")
        except Exception as e:
            print(f"  ❌ 失败: {e}")
            (out_path / f"{pdf.stem}.ERROR").write_text(str(e))

        if i < len(pdfs):
            time.sleep(delay)

    print(f"\n完成。结果在 {out_path}/")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",  required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--delay",  type=float, default=1.5)
    args = parser.parse_args()
    batch_ocr(args.input, args.output, args.delay)


if __name__ == "__main__":
    main()
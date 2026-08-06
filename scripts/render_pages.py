#!/usr/bin/env python3
"""把 PDF 每頁 composite 渲染成 PNG（300 DPI，壓平所有圖層），供異源互校的
Sonnet-vision 第二引擎 + Opus 裁決使用。不做 OCR。

用法：
  python scripts/render_pages.py --pdf <in.pdf> --out 03_ocr_raw/<book>/images \
     [--dpi 300] [--page-start 1] [--page-end 221]
"""
import argparse, sys
from pathlib import Path
import fitz  # PyMuPDF


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--page-start", type=int, default=1)
    ap.add_argument("--page-end", type=int, default=10**9)
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    d = fitz.open(a.pdf)
    end = min(a.page_end, d.page_count)
    done = skip = 0
    for n in range(a.page_start, end + 1):
        f = out / ("page_%04d.png" % n)
        if f.exists() and f.stat().st_size > 0:
            skip += 1
            continue
        pix = d[n - 1].get_pixmap(dpi=a.dpi, alpha=False)
        f.write_bytes(pix.tobytes("png"))
        done += 1
        if done % 25 == 0:
            print("  rendered %d (last p%04d)" % (done, n), flush=True)
    print("完成：渲染 %d 頁，跳過 %d 頁 → %s" % (done, skip, out), flush=True)


if __name__ == "__main__":
    main()

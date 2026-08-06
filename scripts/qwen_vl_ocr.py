#!/usr/bin/env python3
"""本地 MLX-VLM OCR（異源互校本地引擎）——通用 runner，跑 dots.mocr 或 Qwen3-VL。

對每頁 PNG 忠實轉寫天城體 + 英文/IAST，輸出純文本到 <out>/page_NNNN.md。
不做翻譯、不加講解。

⚠ 必須繞沙箱跑（MLX 用 Metal/蘋果 GPU，沙箱裡崩潰）。

用法：
  HF_HOME=~/Claude/.cache/huggingface \
  .venv/bin/python scripts/qwen_vl_ocr.py \
     --model mlx-community/dots.mocr-8bit \
     --images 03_ocr_raw/spoken_sanskrit/images \
     --out 03_ocr_raw/spoken_sanskrit/engine_dots \
     [--page-start 1] [--page-end 221] [--max-tokens 2048] [--max-side 1536]
"""
import argparse, os, sys, glob, re
from pathlib import Path

MODEL = "mlx-community/Qwen3-VL-8B-Instruct-8bit"  # 默認，可 --model 覆蓋

PROMPT = (
    "You are a faithful OCR transcriber. Transcribe ALL text in this scanned "
    "page EXACTLY as printed, preserving reading order line by line.\n"
    "- Devanagari (Sanskrit): transcribe precisely, including conjunct "
    "consonants and all vowel signs (matras), anusvara, visarga, virama.\n"
    "- Roman text (English / IAST transliteration with diacritics like ā ī ū "
    "ṛ ṃ ḥ ṭ ḍ ṇ ś ṣ): transcribe exactly, keep the diacritics.\n"
    "- Keep page numbers and headers. Do NOT translate. Do NOT explain. Do NOT "
    "add any commentary, notes, or markdown fences. Output only the transcription."
)


def page_num(p):
    m = re.search(r"(\d+)", Path(p).stem)
    return int(m.group(1)) if m else -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--tag", default=None, help="輸出 engine 標籤；缺省取 model 末段")
    ap.add_argument("--images", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--page-start", type=int, default=1)
    ap.add_argument("--page-end", type=int, default=10**9)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--max-side", type=int, default=1536,
                    help="降採樣長邊上限（300DPI 整頁過大會爆 Metal 緩衝）")
    a = ap.parse_args()

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rescaled = out / ".rescaled"; rescaled.mkdir(exist_ok=True)
    from PIL import Image

    def prep(ip):
        im = Image.open(ip)
        w, h = im.size
        m = max(w, h)
        if m <= a.max_side:
            return ip
        s = a.max_side / m
        im = im.convert("RGB").resize((int(w * s), int(h * s)), Image.LANCZOS)
        rp = rescaled / Path(ip).name
        im.save(rp)
        return str(rp)
    imgs = sorted(glob.glob(os.path.join(a.images, "page_*.png")), key=page_num)
    imgs = [p for p in imgs if a.page_start <= page_num(p) <= a.page_end]
    if not imgs:
        print("no images in range"); sys.exit(1)

    tag = a.tag or a.model.rstrip("/").split("/")[-1]
    from mlx_vlm import load, generate
    from mlx_vlm.prompt_utils import apply_chat_template
    print("loading %s ..." % a.model, flush=True)
    model, processor = load(a.model)
    cfg = model.config

    done = skip = 0
    failed = []
    for ip in imgs:
        n = page_num(ip)
        fout = out / ("page_%04d.md" % n)
        if fout.exists() and fout.stat().st_size > 0:
            skip += 1; continue
        formatted = apply_chat_template(processor, cfg, PROMPT, num_images=1)
        try:
            res = generate(model, processor, formatted, [prep(ip)],
                           max_tokens=a.max_tokens, temperature=0.0, verbose=False)
        except Exception as e:
            # mlx_vlm 流式解碼器遇 token 邊界截斷的多字節字符會炸(2026-06-12 實證,
            # tokenizer_utils.add_token UnicodeDecodeError)——單頁失敗記錄後繼續,別毒死整批
            failed.append(n)
            print("  p%04d  FAILED %s: %s" % (n, type(e).__name__, str(e)[:100]), flush=True)
            continue
        text = res.text if hasattr(res, "text") else str(res)
        fout.write_text("<!-- page %d  engine=%s -->\n%s\n" % (n, tag, text.strip()))
        done += 1
        print("  p%04d  %d chars  (done=%d skip=%d)" % (n, len(text), done, skip), flush=True)
    print("完成：Qwen OCR %d 頁，跳過 %d 頁，失敗 %d 頁 %s → %s"
          % (done, skip, len(failed), failed if failed else "", out), flush=True)


if __name__ == "__main__":
    main()

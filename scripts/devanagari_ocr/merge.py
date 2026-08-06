"""綜合 dots 初稿 + agy 視覺校 + DeepSeek 語言校 → merged/。用法：python merge.py <BOOK>"""
import os
import sys
import glob

BOOK = sys.argv[1] if len(sys.argv) > 1 else None
if not BOOK:
    sys.exit("用法：python merge.py <BOOK>")
BASE = f"/Users/asphodelus/Claude/ocr/03_ocr_raw/{BOOK}"
TXT = BASE + "/pages_txt"
AGY, SON, DS = BASE + "/reviews/agy", BASE + "/reviews/sonnet", BASE + "/reviews/deepseek"
MERGED = BASE + "/merged"
os.makedirs(MERGED, exist_ok=True)


def rd(p):
    return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else None


n = 0
for tp in sorted(glob.glob(TXT + "/*.txt")):
    name = os.path.basename(tp).replace(".txt", "")
    dots = open(tp, encoding="utf-8").read().strip()
    if len(dots) < 60:
        continue
    agy = rd(f"{AGY}/{name}.md") or "（agy 未審）"
    son = rd(f"{SON}/{name}.md") or "（Sonnet 未審）"
    ds = rd(f"{DS}/{name}.md") or "（DeepSeek 未審）"
    md = (
        f"# {name}\n\n## dots OCR 初稿（~95%，主稿）\n\n{dots}\n\n"
        f"---\n## agy 視覺校訂（Gemini，對照原圖）\n\n{agy}\n\n"
        f"---\n## Sonnet 視覺校訂（Claude，對照原圖）\n\n{son}\n\n"
        f"---\n## DeepSeek 語言校訂（純梵語知識，無圖印證）\n\n{ds}\n\n"
        f"> 校改：多路都指出＝高可信優先採；僅 agy/Sonnet(有圖)多半可採；"
        f"僅 DeepSeek(無圖)需對原圖核實(會脑補)；四源皆偏看 final/ 的 Opus 裁定。\n"
    )
    open(f"{MERGED}/{name}.md", "w", encoding="utf-8").write(md)
    n += 1
print(f"綜合 {n} 頁 → {MERGED}（含 agy/Sonnet/DeepSeek 三審，Opus 裁定見 final/）")

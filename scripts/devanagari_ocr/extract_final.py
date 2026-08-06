"""從 final/*.md 提取每頁「逐行定稿全文」段，合併成全本定稿。
用法：python extract_final.py <BOOK>
輸出：03_ocr_raw/<BOOK>/<BOOK>_定稿.txt
"""
import os
import sys
import glob
import re

BOOK = sys.argv[1] if len(sys.argv) > 1 else None
if not BOOK:
    sys.exit("用法：python extract_final.py <BOOK>")
B = f"/Users/asphodelus/Claude/ocr/03_ocr_raw/{BOOK}"
FINAL = B + "/final"

out = []
miss = 0
for fp in sorted(glob.glob(FINAL + "/*.md")):
    name = os.path.basename(fp).replace(".md", "")
    txt = open(fp, encoding="utf-8").read()
    # 找「定稿全文」標題後的第一個 ``` 代碼塊
    # Opus 自由格式：章節編號(四/五)與定稿排版(代碼塊/引用塊/純文本)都會變
    body = None
    seg = re.split(r"定稿全文[^\n]*\n", txt, maxsplit=1)
    if len(seg) > 1:
        after = seg[1]
        cb = re.search(r"```[a-z]*\n?(.*?)```", after, re.S)
        if cb:                                    # a) ```代碼塊```
            body = cb.group(1).strip()
        else:
            bq = [re.sub(r"^\s*>\s?", "", ln) for ln in after.split("\n")
                  if ln.lstrip().startswith(">")]
            if bq:                                # b) > 引用塊
                body = "\n".join(bq).strip()
            else:                                 # c) 純文本，取到下個 ##/---/⚠
                body = re.split(r"\n(?:##|---|⚠ )", after, maxsplit=1)[0].strip()
    if not body:
        body = f"(未找到定稿全文段，請查 final/{name}.md)"
        miss += 1
        print(f"  未抽到：{name}", flush=True)
    out.append(f"=== {name} ===\n{body}")

dst = f"{B}/{BOOK}_定稿.txt"
open(dst, "w", encoding="utf-8").write("\n\n".join(out) + "\n")
print(f"合併 {len(out)} 頁定稿 → {dst}（{miss} 頁未抽到定稿段，需查對應 final）")

#!/usr/bin/env python3
"""把 final/ 逐頁終稿按書彙總成乾淨私人數字版（Markdown）。

reflow 規則（保守，私人參考版優先安全）：
  · 底部頁碼（最後一行僅數字/羅馬數字）→ 抽成頁標記 <!-- p.N -->，不混入正文
  · 正文段落（多行長句、無列表/填空/天城體網格特徵）→ 合併硬換行成一段一行
  · 結構塊（練習編號 1./填空 ....../表格/天城體格/標題）→ 原樣保留
  · [BLANK PAGE]/[空白頁]/[插圖頁] → 標一行佔位
輸出：04_clean/Sombat2/<book>.md
"""
import re
from pathlib import Path

ROOT = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2")
OUT  = Path("/Volumes/Zeit/Claude/ocr/04_clean/Sombat2")
OUT.mkdir(parents=True, exist_ok=True)
BOOKS = {
    "krishna1": "Story of Krishna — Part 1", "krishna2": "Story of Krishna — Part 2",
    "rama1": "Story of Rāma — Part 1", "rama2": "Story of Rāma — Part 2",
    "mbh1": "Stories from the Mahābhārata — 1", "mbh2": "Stories from the Mahābhārata — 2",
    "mbh3": "Stories from the Mahābhārata — 3",
}
DEVA = re.compile(r"[ऀ-ॿ]")
PAGENUM = re.compile(r"^[\s]*([0-9]{1,3}|[ivxlcdm]{1,7})[\s]*$", re.I)
LIST_MK = re.compile(r"^\s*(\d{1,2}[.)]|[•\-*–]\s|\([a-z0-9]+\))")
BLANK_MK = re.compile(r"\[(BLANK PAGE|空白頁|空白页|插圖頁|插图頁|插圖|Picture|插图)", re.I)


def is_prose_block(lines):
    """判斷一個塊是否爲可合併的散文（非結構化）。
    結構信號（列表/填空/天城體）一票否決；否則看「多數行夠長」——
    散文每行硬換行都偏長,標題頁/表格多爲短行。"""
    if len(lines) < 2:
        return False
    for ln in lines:
        s = ln.strip()
        if LIST_MK.match(s) or "...." in s or "．．" in s or DEVA.search(s):
            return False
    long_lines = sum(1 for ln in lines if len(ln.strip()) > 50)
    return long_lines >= max(2, len(lines) * 0.5)


def reflow_page(text):
    lines = text.rstrip("\n").split("\n")
    # 抽底部頁碼
    pnum = None
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and PAGENUM.match(lines[-1]):
        pnum = lines.pop().strip()
        while lines and not lines[-1].strip():
            lines.pop()
    # 空白/插圖頁
    body = "\n".join(lines).strip()
    if not body or BLANK_MK.search(body):
        marker = "*— 插圖／空白頁 —*" if body else "*— 空白頁 —*"
        if body and not BLANK_MK.search(body):
            marker = body
        return marker, pnum
    # 按空行分塊,prose 合併,其餘保留
    blocks, cur = [], []
    for ln in lines:
        if ln.strip():
            cur.append(ln)
        else:
            if cur:
                blocks.append(cur); cur = []
    if cur:
        blocks.append(cur)
    out = []
    for blk in blocks:
        if is_prose_block(blk):
            out.append(" ".join(x.strip() for x in blk))
        else:
            out.append("\n".join(blk))
    return "\n\n".join(out), pnum


def main():
    for book, title in BOOKS.items():
        fdir = ROOT / book / "final"
        pages = sorted(fdir.glob("page_*.txt"))
        doc = [f"# {title}\n", f"> 私人清理數字版（OCR 雙源異源互校+Opus 終判）。版權屬原書，僅供個人學習參考。\n"]
        for pf in pages:
            n = pf.stem.split("_")[1]
            body, pnum = reflow_page(pf.read_text(encoding="utf-8"))
            label = pnum if pnum else f"scan {int(n)}"
            doc.append(f"\n<!-- p.{label} (scan {int(n)}) -->\n")
            doc.append(body)
        (OUT / f"{book}.md").write_text("\n".join(doc) + "\n", encoding="utf-8")
        print(f"{book}: {len(pages)} 頁 → {OUT/(book+'.md')}")
    print(f"\n完成,7 本清理版在 {OUT}")


if __name__ == "__main__":
    main()

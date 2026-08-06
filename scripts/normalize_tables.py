#!/usr/bin/env python3
"""規範化 04_clean/Sombat2/*.md 的表格,讓站點 markdown 渲染器(html=False)正常渲染：
  ① <br>/<br/> → 「 · 」（cell 內「形 · 釋義」可讀；渲染器不放行 HTML 故 <br> 會顯字面）
  ② <table>...</table> HTML → markdown 管道表(bs4 解析,首行作表頭+補分隔行)
  ③ 缺分隔行的管道表(連續 |行 但第二行非 |---|) → 補分隔行
就地改寫。
"""
import re
from pathlib import Path
from bs4 import BeautifulSoup

CLEAN = Path("/Volumes/Zeit/Claude/ocr/04_clean/Sombat2")
SEP_RE = re.compile(r"^\|[\s\-:|]+\|\s*$")
PIPE_RE = re.compile(r"^\s*\|.*\|\s*$")


def table_to_md(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    t = soup.find("table")
    if not t:
        return html
    rows = t.find_all("tr")
    out, ncol = [], 0
    for i, tr in enumerate(rows):
        cells = [c.get_text(" ", strip=True).replace("|", "\\|") for c in tr.find_all(["th", "td"])]
        if not cells:
            continue
        ncol = max(ncol, len(cells))
        out.append("| " + " | ".join(cells) + " |")
        if i == 0:
            out.append("| " + " | ".join(["---"] * len(cells)) + " |")
    return "\n".join(out)


def fix_headerless(text: str) -> str:
    """連續管道行但缺分隔行 → 在首行後插分隔行。"""
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        if PIPE_RE.match(lines[i]) and not SEP_RE.match(lines[i]):
            # 收一段連續管道行
            j = i
            while j < len(lines) and PIPE_RE.match(lines[j]):
                j += 1
            block = lines[i:j]
            if len(block) >= 2 and not SEP_RE.match(block[1]):
                ncol = block[0].count("|") - 1
                out.append(block[0])
                out.append("|" + "---|" * max(1, ncol))
                out.extend(block[1:])
            else:
                out.extend(block)
            i = j
        else:
            out.append(lines[i]); i += 1
    return "\n".join(out)


tot_tbl = tot_br = 0
for f in sorted(CLEAN.glob("*.md")):
    txt = f.read_text(encoding="utf-8")
    tot_br += len(re.findall(r"<br\s*/?>", txt))
    txt = re.sub(r"<br\s*/?>", " · ", txt)
    n = len(re.findall(r"<table", txt))
    tot_tbl += n
    txt = re.sub(r"<table.*?</table>", lambda m: table_to_md(m.group(0)), txt, flags=re.S | re.I)
    txt = fix_headerless(txt)
    f.write_text(txt, encoding="utf-8")
    print(f"  {f.stem}: <table>×{n}")
print(f"\n轉換 <table> {tot_tbl} 個、<br>→· {tot_br} 個")

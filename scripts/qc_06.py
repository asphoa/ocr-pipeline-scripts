#!/usr/bin/env python3
"""QC for 06_completed: completeness + Devanagari preservation + truncation check.

比對 04_reflowed 輸入 vs 06_completed 輸出：
- 完整性：每頁都在
- 天城體保全：每頁天城體字符多重集近似一致（escalated/誤改頁會偏離 → 標出抽查）
- 截斷嫌疑：輸出比輸入正文短很多
"""
import sys, re, unicodedata
from pathlib import Path
from collections import Counter

DEVA = re.compile(r'[ऀ-ॿ]')

def deva_chars(t):
    # 只數天城體字母/符號（去 NFC 規範化干擾）
    t = unicodedata.normalize('NFC', t)
    return Counter(c for c in t if DEVA.match(c))

def latin_len(t):
    return len(re.sub(r'\s+', '', re.sub(r'<!--.*?-->', '', t)))

def qc(name, src_dir, out_dir, total):
    src = Path(src_dir); out = Path(out_dir)
    missing, deva_div, trunc = [], [], []
    for p in range(1, total + 1):
        fn = f"page_{p:04d}.md"
        of = out / fn
        if not of.exists() or of.stat().st_size == 0:
            missing.append(p); continue
        sf = src / fn
        if not sf.exists():
            continue
        st = sf.read_text(); ot = of.read_text()
        sc, oc = deva_chars(st), deva_chars(ot)
        s_tot = sum(sc.values())
        if s_tot >= 8:
            # 多重集差異總量
            diff = sum((sc - oc).values()) + sum((oc - sc).values())
            ratio = diff / max(s_tot, 1)
            if ratio > 0.15 and diff > 6:
                deva_div.append((p, s_tot, sum(oc.values()), round(ratio, 2)))
        # 截斷：輸出拉丁正文 < 輸入的 55%（且輸入夠長）
        sl, ol = latin_len(st), latin_len(ot)
        if sl > 400 and ol < sl * 0.55:
            trunc.append((p, sl, ol))
    print(f"\n===== {name} ({total} pp) =====")
    print(f"  missing       : {len(missing)} {missing[:30]}")
    print(f"  deva divergent: {len(deva_div)} (page, src_deva, out_deva, diff_ratio)")
    for r in deva_div[:40]:
        print(f"      p{r[0]}: {r[1]}->{r[2]} ratio={r[3]}")
    print(f"  trunc suspect : {len(trunc)} (page, src_len, out_len)")
    for r in trunc[:40]:
        print(f"      p{r[0]}: {r[1]}->{r[2]}")
    return missing, deva_div, trunc

base = Path("/Users/asphodelus/Claude/ocr")
qc("ASSIMIL (FR)", base/"04_reflowed/assimil/pages", base/"06_completed/assimil/pages", 844)
qc("ASSIMIL (EN)", base/"04_reflowed/assimil/pages", base/"06_completed/assimil/pages_en", 844)
qc("TYS", base/"04_reflowed/tys/pages", base/"06_completed/tys/pages", 427)

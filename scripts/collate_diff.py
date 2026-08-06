#!/usr/bin/env python3
"""異源互校 diff 模塊。

把 Azure（engine 1，markdown）與 Sonnet-vision（engine 2，純轉寫）兩份文本
歸一化後算相似度，定位分歧頁。供 collate workflow 路由：相似度 >= 閾值 → 收
Azure 版；< 閾值 → Opus+原圖裁決。

歸一化：去 html 註釋/markdown 結構/反斜槓轉義/點引導符，只留天城體 + 拉丁字母
+ 數字，拉丁轉小寫。相似度用字符 bigram Dice 係數；另算天城體 token 的 Jaccard
作第二信號（天城體掉字/誤認最敏感）。

CLI 自測：python scripts/collate_diff.py --e1 <azure.md> --e2 <engine2.md>
"""
import argparse, re, unicodedata
from pathlib import Path

DEVA = r"ऀ-ॿ"
_HTMLCOMMENT = re.compile(r"<!--.*?-->", re.S)
_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_KEEP = re.compile(r"[%s a-zA-Z0-9]" % DEVA)


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = _HTMLCOMMENT.sub(" ", s)
    s = _TAG.sub(" ", s)                 # <table> <tr> <td> ...
    s = s.replace("\\", " ")             # markdown 轉義 \. \-
    s = re.sub(r"\.{2,}", " ", s)        # 點引導符 ...
    s = "".join(ch for ch in s if _KEEP.match(ch))
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def deva_tokens(s: str):
    return set(re.findall(r"[%s]+" % DEVA, s))


def bigrams(s: str):
    s = s.replace(" ", "")
    return [s[i:i + 2] for i in range(len(s) - 1)]


def dice(a: str, b: str) -> float:
    ba, bb = bigrams(a), bigrams(b)
    if not ba and not bb:
        return 1.0
    if not ba or not bb:
        return 0.0
    from collections import Counter
    ca, cb = Counter(ba), Counter(bb)
    inter = sum((ca & cb).values())
    return 2 * inter / (len(ba) + len(bb))


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def compare(e1_text: str, e2_text: str) -> dict:
    n1, n2 = normalize(e1_text), normalize(e2_text)
    d = dice(n1, n2)
    t1, t2 = deva_tokens(n1), deva_tokens(n2)
    j = jaccard(t1, t2)
    return {
        "dice": round(d, 4),
        "deva_jaccard": round(j, 4),
        "deva_only_e1": sorted(t1 - t2)[:20],   # Azure 有、vision 無（可能 Azure 誤認）
        "deva_only_e2": sorted(t2 - t1)[:20],   # vision 有、Azure 無（可能 Azure 掉字）
        "len1": len(n1), "len2": len(n2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", required=True)
    ap.add_argument("--e2", required=True)
    a = ap.parse_args()
    r = compare(Path(a.e1).read_text(), Path(a.e2).read_text())
    import json
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

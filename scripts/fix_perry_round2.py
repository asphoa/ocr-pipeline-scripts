#!/usr/bin/env python3
"""
Perry 第二輪修復：清理 PageHeader / PageFooter 注釋。

9 處單字母/章節標記頁眉 → 直接刪除
1 處含實際詞條內容的頁眉（line 1740）→ 合并到正文
"""

import re
from pathlib import Path

SRC = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer_proofread.md")

text = SRC.read_text(encoding="utf-8")
orig_len = len(text)

# ── 特殊處理：line 1740 — 詞條被切斷，合并 PageHeader 內容 ───────────────
# 原始：
#   [[sa]]तृ + [[sa]]अव ([[sa]]avatarati) descend.
#
#   <!-- PageHeader="[[sa]]नी + [[sa]]उप ([[sa]]upanayati) introduce," -->
#
#   consecrate.
#
#   [[sa]]नी + [[sa]]परि ([[sa]]pariṇayati) lead about; marry.
#
# 修復為：
#   [[sa]]तृ + [[sa]]अव ([[sa]]avatarati) descend.
#
#   [[sa]]नी + [[sa]]उप ([[sa]]upanayati) introduce, consecrate.
#
#   [[sa]]नी + [[sa]]परि ([[sa]]pariṇayati) lead about; marry.
broken = (
    '<!-- PageHeader="[[sa]]नी + [[sa]]उप ([[sa]]upanayati) introduce," -->\n'
    '\n'
    'consecrate.'
)
fixed = '[[sa]]नी + [[sa]]उप ([[sa]]upanayati) introduce, consecrate.'
if broken in text:
    text = text.replace(broken, fixed)
    print(f"修復1完成：line 1740 詞條合并")
else:
    print(f"修復1未匹配：請手動檢查")

# ── 通用清理：所有 PageHeader / PageFooter 注釋 ───────────────────────────
pattern = re.compile(r'\n*<!--\s*Page(?:Header|Footer)="[^"]*"\s*-->\n*')
text, n = pattern.subn('\n\n', text)
print(f"修復2完成：{n} 處 PageHeader/PageFooter 注釋清理")

# ── 連續三個以上空行壓縮為兩個 ─────────────────────────────────────────
text = re.sub(r'\n{3,}', '\n\n', text)

SRC.write_text(text, encoding="utf-8")
print(f"\n總體：{orig_len:,} → {len(text):,} 字符（{len(text) - orig_len:+,}）")

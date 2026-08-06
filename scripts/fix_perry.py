#!/usr/bin/env python3
"""
Perry A Sanskrit Primer 第四層修復腳本。

修復內容：
  1. 移除所有 `[[tag]] ` 後的多餘空格（共 ~1,604 處）
  2. 移除 `<!-- PageNumber="..." -->` 注釋及周圍空行（27 處）
  3. 重建 √dhā 命令式 row 3（OCR 丟失，從 Whitney/Perry 標準範式重建）
  4. 修復零散的孤立片段（[[sa]] धत्ताम् / [[sa]] द्धनु）
"""

import re
import shutil
from pathlib import Path

SRC = Path("/Users/asphodelus/Claude/ocr/03_working/Perry_A_Sanskrit_Primer/final_output/A Sanskrit Primer_proofread.md")
BACKUP = SRC.with_suffix(".md.bak_layer4")

# 備份
if not BACKUP.exists():
    shutil.copy(SRC, BACKUP)
    print(f"已備份 → {BACKUP.name}")
else:
    print(f"備份已存在 → {BACKUP.name}")

text = SRC.read_text(encoding="utf-8")
orig_len = len(text)

# ── 修復 1: 移除標籤後多餘空格 ─────────────────────────────────────────────
# `[[tag]] X` → `[[tag]]X`（X 為任何非空白字符）
TAGS = ["sa", "sa-vedic", "ae", "peo", "ine-pro", "grc", "la",
        "got", "hit", "lt", "txb", "txa", "cu", "goh", "non"]
fix1_count = 0
for tag in TAGS:
    pattern = re.compile(re.escape(f"[[{tag}]] ") + r"(\S)")
    new_text, n = pattern.subn(f"[[{tag}]]" + r"\1", text)
    if n > 0:
        print(f"  [[{tag}]] 空格移除: {n} 處")
        fix1_count += n
    text = new_text
print(f"修復1完成：{fix1_count} 處標籤空格")

# ── 修復 3: 重建 √dhā 命令式 row 3（先做，因為後續修復2會移除PageNumber）─────
# 原破碎結構：
#   | 2. | [[sa]]धेहि [[sa]]धत्तम् [[sa]]धत्त | [[sa]]धत्स्व [[sa]]दधाथाम् [[sa]]धद्ध्वम् |[[sa]]धत्ताम्
#   [[sa]]द्धनु
#
#   <!-- PageNumber="A" -->
#
#   Opt. act .: [[sa]]द्ध्याम् etc .; mid .: [[sa]]दधीय etc.
# （此時空格已被修復1移除）

# 標準 Whitney/Perry √dhā 命令式範式重建：
#   Active: sg 3 = दधातु, du 3 = धत्ताम्, pl 3 = दधतु
#   Middle: sg 3 = धत्ताम्, du 3 = दधाताम्, pl 3 = दधताम्
broken = (
    "| 2. | [[sa]]धेहि [[sa]]धत्तम् [[sa]]धत्त | [[sa]]धत्स्व [[sa]]दधाथाम् [[sa]]धद्ध्वम् |[[sa]]धत्ताम्\n"
    "[[sa]]द्धनु"
)
fixed = (
    "| 2. | [[sa]]धेहि [[sa]]धत्तम् [[sa]]धत्त | [[sa]]धत्स्व [[sa]]दधाथाम् [[sa]]धद्ध्वम् |\n"
    "| 3. | [[sa]]दधातु [[sa]]धत्ताम् [[sa]]दधतु | [[sa]]धत्ताम् [[sa]]दधाताम् [[sa]]दधताम् |"
)
if broken in text:
    text = text.replace(broken, fixed)
    print(f"修復3完成：√dhā 命令式 row 3 重建")
else:
    print(f"修復3未找到目標：請手動檢查（可能標籤空格已影響匹配）")

# ── 修復 2: 移除 PageNumber 注釋及前後空行 ────────────────────────────────
# 模式：[空行]<!-- PageNumber="..." -->[空行]
fix2_pattern = re.compile(r"\n*<!--\s*PageNumber=\"[^\"]*\"\s*-->\n*")
text, fix2_count = fix2_pattern.subn("\n\n", text)
print(f"修復2完成：{fix2_count} 處 PageNumber 注釋")

# ── 一致性清理：連續三個以上空行壓縮為兩個 ─────────────────────────────
text = re.sub(r"\n{3,}", "\n\n", text)

# ── 寫回 ───────────────────────────────────────────────────────────────
SRC.write_text(text, encoding="utf-8")
new_len = len(text)
print(f"\n總體：{orig_len:,} → {new_len:,} 字符（變化 {new_len - orig_len:+,}）")
print(f"輸出：{SRC}")

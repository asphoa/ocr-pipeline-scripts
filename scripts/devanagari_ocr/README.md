# 天城體古籍 OCR 可複用管線（dots ＋ agy ＋ DeepSeek）

2026-06-14 固化（Meghaduta 全本實證）。**主引擎 dots.ocr，agy 視覺校＋DeepSeek 語言印證 → ~99%+。**

## ⚠️ 適用範圍
- **單欄天城體古籍**（詩/注/散文）。dots 整頁模式對單欄最優。
- **雙欄**（如 Pancatantra）dots 整頁會漏/漂移——須先切欄成單欄圖再跑（本管線不含切欄）。
- 跑前先抽查 3~5 頁確認單欄（見對應 TRIAGE）。

## 跑一本書（把 `Meghaduta` 換成你的書名 `$BOOK`）

```bash
BOOK=Meghaduta
PDF="/Users/asphodelus/Claude/ocr/01_inputs/core_texts/某書.pdf"
PY=~/Claude/ocr/.venv/bin/python
MODAL="env -u ALL_PROXY -u all_proxy ~/Claude/ocr/.venv/bin/modal"
D=~/Claude/ocr/scripts/devanagari_ocr

# 1. PDF → PNG（200dpi），存 $TMPDIR/${BOOK}_png
bash $D/pdf_to_png.sh "$PDF" "$BOOK"

# 2. 上傳 PNG 到 Modal Volume（固定 volume deva-png，每本覆蓋）
#    注意：首次該 volume 不存在會報錯，先跑一次步驟3讓它 create，再上傳；或 modal volume create deva-png
$MODAL volume put --force deva-png /tmp/claude-501/${BOOK}_png /pages

# 3. dots OCR（Modal L4 vLLM）→ 03_ocr_raw/$BOOK/dots + pages_txt
BOOK=$BOOK $MODAL run $D/dots_modal.py

# 4. agy 視覺校（Gemini，逐頁，斷點續，遇額度停報換號）
bash $D/agy_review.sh "$BOOK"

# 5. DeepSeek 語言印證（逐頁，斷點續，帶網絡重試）
$PY $D/deepseek_review.py "$BOOK"

# 6. 綜合 → 03_ocr_raw/$BOOK/merged（dots＋雙路校訂＋校改原則）
$PY $D/merge.py "$BOOK"
```

## 7-8. Claude 審校與裁定（在 Claude Code 會話內，非 bash 腳本）

agy/DeepSeek（步驟 4-5）跑完後，在 Claude Code 會話內補兩步——Sonnet/Opus 無獨立 API，用 Max 訂閱的 Agent subagent：

- **7. Sonnet 視覺審**：`Agent(subagent_type=claude, model=sonnet)`，prompt 給原圖（`/tmp/claude-501/${BOOK}_png/p-NN.png`）＋dots 文本（`pages_txt/p-NN.txt`），審校找 OCR 錯 → 寫 `reviews/sonnet/p-NN.md`。與 agy 不同模型、交叉提召回。
- **8. Opus 裁定**：主會話(Opus)或 `Agent(model=opus)`，綜合 dots＋agy＋Sonnet＋DeepSeek＋看原圖＋文本學，逐處最終判斷 → `final/p-NN.md`。三證鐵定採、有圖獨指多採、無圖獨指核實、四源皆偏用經典文本學補正、駁回錯誤懷疑。

（全本 90 頁逐頁 spawn subagent 量大；可用 Workflow 編排，或先抽樣＋對 merged 標出的疑點頁重點裁。）

## 9. 合併全本定稿

全部 final 跑完後：`python extract_final.py <BOOK>` → 輸出 `<BOOK>_定稿.txt`。
自動從各頁 final 抽「定稿全文」段，兼容 Opus 的三種排版（```代碼塊``` / `>` 引用塊 / 純文本），⚠ 文本學標注 inline 保留。未抽到的頁會打印頁名供手查。

## 校改原則（人工照 merged/ ＋ final/ 精校 ~99%+）
- **多路都指出的錯（agy/Sonnet/DeepSeek 二證以上）** → 高可信，優先採。
- **僅 agy 或 Sonnet（有圖）指出** → 多半可採。
- **僅 DeepSeek（無圖）指出** → 對原圖核實再改（它會脑補，如把 सौवतीत 編成 शरदवतीत）。
- **四源皆偏/分歧** → 看 Opus 裁定（文本學補正，標 ⚠ 須核精校本）。

## 坑（已固化進腳本）
- 繞沙箱進程 `$TMPDIR≠/tmp/claude-501`——腳本用寫死絕對路徑。
- Modal volume 要先存在再 put（否則 not found）。
- DeepSeek requests 必 catch 網絡異常重試。
- agy 勿用 `--dangerously-skip-permissions`（CLAUDE.md 禁、classifier 攔）。
- agy 賬號 kangjiayue 主／khan.asphodelus 備，額度盡 `/logout` 串行換班。

相關記憶：`devanagari-ocr-dots-and-crosscheck`。

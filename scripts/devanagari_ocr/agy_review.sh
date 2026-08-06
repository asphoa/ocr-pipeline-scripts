#!/bin/bash
# agy(Gemini 視覺) 逐頁審 dots。用法：bash agy_review.sh <BOOK>
# 斷點續；遇 agy 空輸出(額度耗盡)停下 STOP_NEED_RELOGIN。
BOOK="$1"
[ -z "$BOOK" ] && { echo "用法：agy_review.sh <BOOK>"; exit 1; }
BASE=/Users/asphodelus/Claude/ocr/03_ocr_raw/$BOOK
PNG_DIR=/tmp/claude-501/${BOOK}_png
TXT_DIR=$BASE/pages_txt
OUT_DIR=$BASE/reviews/agy
WORK=/tmp/claude-501/agy_work_$BOOK
mkdir -p "$OUT_DIR"
PROMPT='You are a senior Sanskrit grammarian and philologist. The image page.png is a page from a Devanagari edition of a classical Sanskrit text with commentary. The file ocr.txt is an OCR transcription of that page. Carefully compare the OCR text against the image and list every concrete OCR error: wrong/dropped/added Devanagari akshara, broken or wrong conjuncts (samyukta), wrong vowel signs (matra), wrong sibilant, wrong nasal, mis-split or mis-joined words. For each error give: OCR reading then correct reading from image, with short context. If the page has no real text (cover/blank), reply "NO TEXT". Output ONLY the concise error list.'

done=0; skipped=0
for png in "$PNG_DIR"/p-*.png; do
  name=$(basename "$png" .png)
  out="$OUT_DIR/$name.md"
  [ -f "$out" ] && { skipped=$((skipped+1)); continue; }
  txt="$TXT_DIR/$name.txt"
  [ -f "$txt" ] || continue
  chars=$(wc -m < "$txt" | tr -d ' ')
  if [ "$chars" -lt 60 ]; then echo "skip $name (少字 $chars)"; skipped=$((skipped+1)); continue; fi
  rm -rf "$WORK"; mkdir -p "$WORK"
  cp "$png" "$WORK/page.png"; cp "$txt" "$WORK/ocr.txt"
  ( cd "$WORK" && ~/.local/bin/agy -p "$PROMPT" --add-dir . ) > "$out" 2>"$WORK/err.log"
  sz=$(wc -c < "$out" | tr -d ' ')
  if [ "$sz" -lt 80 ]; then
    echo "FAIL $name (agy 輸出 ${sz}B，疑額度耗盡):"; tail -3 "$WORK/err.log"
    rm -f "$out"; echo "STOP_NEED_RELOGIN"; break
  fi
  done=$((done+1)); echo "✓ $name ($done)"
done
echo "BATCH_END done=$done skipped=$skipped"

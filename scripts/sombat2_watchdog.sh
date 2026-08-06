#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Sombat 2 OCR 看門狗
#   在用戶自己的 Terminal 裏啓動（不是 Claude Code 子進程 → 會話重置殺不到）：
#     nohup caffeinate -ims bash <本腳本> >> <log> 2>&1 &
#   循環跑 OCR：
#     · 全部 1278 頁完成        → 退出 0
#     · Gemini 配額耗盡(rc=42)   → 睡 30 分鐘等刷新後自動重試
#     · agy token 過期(rc=43)    → 停下，提醒人工重新登錄
#     · 一輪零進展且非配額問題    → 退出 0 並報「卡住」，等人工檢査
#   外層由 caffeinate 包裹，跑期間 Mac/外置盤不休眠。
# ─────────────────────────────────────────────────────────────────────────────
set -u
# stdin 接 /dev/null：啓動它的終端一旦關閉，fd 0 會變壞，下一輪 fork 出的 python
# 在 init_sys_streams 階段就崩（Errno 9 Bad file descriptor），被誤判成「頁卡住」而停。
# 接 /dev/null 後本看門狗及其 python 子進程都有恆有效的 fd 0，終端關了也不怕。
exec < /dev/null
# ⚠ macOS 系統 bash 是 3.2，在 UTF-8 locale 下會把「緊跟變量的全寬標點」首字節吞進變量名
#   （裸寫 $TOTAL） → 變量名變成 "TOTAL␦" → set -u 報 unbound variable，腳本退出 1）。
#   修法：變量緊鄰中文/全寬標點時一律用 ${VAR} 大括號界定。已驗 bash 3.2 + UTF-8 下 OK。

PY=/Volumes/Zeit/Claude/ocr/.venv/bin/python
SCRIPT=/Volumes/Zeit/Claude/ocr/scripts/sombat2_gemini_ocr.py
MERGED_GLOB="/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2/*/gemini_merged"
TOTAL=1278            # krishna1 176 + krishna2 204 + rama1 142 + rama2 152 + mbh1 188 + mbh2 200 + mbh3 216
QUOTA_WAIT=1800       # 配額耗盡後等待秒數（30 分鐘）

ts()           { date "+%Y-%m-%d %H:%M:%S"; }
count_merged() { find $MERGED_GLOB -name 'page_*.txt' 2>/dev/null | wc -l | tr -d ' '; }

# ── 防雙實例並跑（macOS 無 flock，用 pidfile + kill -0）──
LOCKFILE=/tmp/sombat2_ocr.pid
if [ -f "$LOCKFILE" ] && kill -0 "$(cat "$LOCKFILE" 2>/dev/null)" 2>/dev/null; then
    echo "[$(ts)] 已有看門狗實例(PID $(cat "$LOCKFILE"))在跑，本實例退出。"
    exit 0
fi
echo $$ > "$LOCKFILE"
trap 'rm -f "$LOCKFILE"' EXIT

echo "[$(ts)] ======== Sombat2 OCR 看門狗啓動 ========"

while true; do
    # 外置盤掉了(常因休眠/盤臨時卸載)就等它回來,別退出——這樣休眠不會殺看門狗,
    # 盤回來後自動續跑(避免把空目錄誤判爲「全失敗」)。
    if [ ! -d /Volumes/Zeit ]; then
        echo "[$(ts)] 外置盤 Zeit 未掛載(休眠?),等 60s 看它回來…"
        sleep 60
        continue
    fi
    before=$(count_merged)
    if [ "${before}" -ge "${TOTAL}" ]; then
        echo "[$(ts)] 全部 ${TOTAL} 頁已完成，看門狗退出。"
        exit 0
    fi

    echo "[$(ts)] -- 啓動 OCR 一輪（當前 ${before}/${TOTAL}）--"
    "$PY" -u "$SCRIPT" --book all
    rc=$?
    after=$(count_merged)
    echo "[$(ts)] -- 本輪結束 rc=${rc}，進度 ${before} -> ${after} / ${TOTAL} --"

    if [ "${after}" -ge "${TOTAL}" ]; then
        echo "[$(ts)] 全部完成，看門狗退出。"
        exit 0
    fi

    if [ "${rc}" -eq 43 ]; then
        echo "[$(ts)] [!] agy token 過期，需人工重新登錄。看門狗停下，登錄後重新跑本命令。"
        exit 0
    fi

    if [ "${rc}" -eq 42 ]; then
        echo "[$(ts)] Gemini 配額耗盡，睡 $((QUOTA_WAIT/60)) 分鐘後重試…"
        sleep "${QUOTA_WAIT}"
        continue
    fi

    if [ "${after}" -le "${before}" ]; then
        echo "[$(ts)] 本輪零進展且非配額問題，疑有 $((TOTAL-after)) 頁卡住，停下待人工檢査。"
        exit 0
    fi

    echo "[$(ts)] 本輪有進展，30 秒後續下一輪。"
    sleep 30
done

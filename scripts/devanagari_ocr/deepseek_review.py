"""DeepSeek v4-pro 逐頁語言印證 dots。用法：python deepseek_review.py <BOOK>
斷點續；帶網絡重試。"""
import os
import sys
import glob
import time
import requests

BOOK = sys.argv[1] if len(sys.argv) > 1 else None
if not BOOK:
    sys.exit("用法：python deepseek_review.py <BOOK>")
TOKEN = open(os.path.expanduser("~/.deepseek_key"), encoding="utf-8").read().strip()
BASE = f"/Users/asphodelus/Claude/ocr/03_ocr_raw/{BOOK}"
SRC, DST = f"{BASE}/pages_txt", f"{BASE}/reviews/deepseek"
os.makedirs(DST, exist_ok=True)

PROMPT_HEAD = (
    "你是資深梵語語文學家。下面是一頁古典梵語文本（天城體，可能含注疏）的 OCR 文本，"
    "可能含 OCR 錯誤。僅憑梵語語言知識（不看原圖）找出明顯錯誤：不存在的詞形、錯誤連字、"
    "變格/動詞形錯、明顯訛字。逐條列「OCR讀法 → 疑似正確」附簡短理由。只列較有把握的；"
    "若無明顯錯誤回「無明顯錯誤」。\n\n"
)


def review(text):
    for attempt in range(4):
        try:
            r = requests.post(
                "https://api.deepseek.com/chat/completions",
                headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
                json={"model": "deepseek-v4-pro",
                      "messages": [{"role": "user", "content": PROMPT_HEAD + text}],
                      "temperature": 0.0},
                timeout=300,
            )
            if r.status_code != 200:
                if r.status_code == 429:
                    time.sleep(20); continue
                return None, f"{r.status_code}"
            return r.json()["choices"][0]["message"]["content"], None
        except Exception as e:
            if attempt < 3:
                time.sleep(10); continue
            return None, f"net:{type(e).__name__}"
    return None, "retry exhausted"


done = skipped = failed = 0
for tp in sorted(glob.glob(SRC + "/*.txt")):
    name = os.path.basename(tp).replace(".txt", "")
    out = f"{DST}/{name}.md"
    if os.path.exists(out):
        skipped += 1; continue
    text = open(tp, encoding="utf-8").read()
    if len(text.strip()) < 60:
        skipped += 1; continue
    content, err = review(text)
    if err:
        print(f"FAIL {name}: {err}", flush=True); failed += 1; continue
    open(out, "w", encoding="utf-8").write(content)
    done += 1; print(f"✓ {name} ({done})", flush=True)
print(f"DONE done={done} skipped={skipped} failed={failed}", flush=True)

#!/usr/bin/env python3
"""
Sombat 2 梵語讀本 Gemini OCR（方案 A：全頁預防性拆半）
=======================================================
流程：PDF → 整頁 PNG (300 DPI)
      → 拆上下兩半 (0-58% / 42-100%，16% 重疊)
      → agy Gemini 3.5 Flash (High) 分別轉寫兩半
      → 去重疊合併
      → 每頁輸出 .txt

用法：
  python scripts/sombat2_gemini_ocr.py [--book <id>] [--pages <range>] [--no-resume]

  book id：
    krishna1  (176 頁)   krishna2  (204 頁)
    rama1     (142 頁)   rama2     (152 頁)
    mbh1      (188 頁)   mbh2      (200 頁)   mbh3 (216 頁)
  範例：
    --book krishna1 --pages 1-10
    --book all
"""
import argparse
import difflib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image
import fitz  # PyMuPDF

# ── 路徑設置 ──────────────────────────────────────────────────────────────
INPUT_DIR = Path("/Volumes/Zeit/Claude/ocr/01_inputs/Sombat 2")
OUT_DIR   = Path("/Volumes/Zeit/Claude/ocr/03_ocr_raw/Sombat2")
AGY       = Path("/Users/asphodelus/.local/bin/agy")

# ── agy 參數 ──────────────────────────────────────────────────────────────
AGY_MODEL   = "Gemini 3.5 Flash (High)"
AGY_TIMEOUT = "280s"
AGY_SUBPROCESS_TIMEOUT = 320  # Python subprocess timeout（秒）
QUOTA_FAIL_THRESHOLD = 6       # 連續這麼多頁「全賬號空返回」→ 判定配額耗盡，以退出碼 42 退出
                               # （看門狗據此等配額刷新後自動重啓，而非空轉幾百頁全標失敗）

_consec_fail = 0               # 連續失敗頁計數（跨書，全局）
_saw_signin  = False           # 當前失敗串中是否出現過「需重新登錄」(token 過期 ≠ 配額)

# 賬號輪換：每個是有 ~/.gemini/ 的 HOME 目錄（兩號輪換跑，要更多額度）
AGY_ACCOUNTS = [
    "/Users/asphodelus",
    "/Users/asphodelus/Claude/agy-accounts/khan",  # 鑰匙串「Keychain Not Found」已修：
    #   khan/Library/Keychains symlink→真登錄串(/Users/asphodelus/Library/Keychains),
    #   agy 用 HOME=khan 跑時即找得到登錄鑰匙串存 antigravity 令牌,不再彈框。
    # "/Users/asphodelus/Claude/agy-accounts/school",
]

# ── 圖書清單 ──────────────────────────────────────────────────────────────
BOOKS = {
    "krishna1": "680803 Story of Krishna Part 1.pdf",
    "krishna2": "680803 Story of Krishna Part 2.pdf",
    "rama1":    "680803 Story of Rama Part 1.pdf",
    "rama2":    "680803 Story of Rama Part 2.pdf",
    "mbh1":     "STORIES  FROM  THE  MAHABHARATA 1.pdf",
    "mbh2":     "STORIES  FROM  THE  MAHABHARATA 2.pdf",
    "mbh3":     "STORIES  FROM  THE  MAHABHARATA 3.pdf",
}

# ── 分割比例 ──────────────────────────────────────────────────────────────
TOP_FRAC    = 0.58   # 上半到 58% 位置
BOT_START   = 0.42   # 下半從 42% 位置開始（16% 重疊保障）

# ── OCR 提示詞 ────────────────────────────────────────────────────────────
OCR_PROMPT = (
    "Transcribe ALL text visible in the image exactly as printed. "
    "Preserve section headings, paragraph structure, numbering, and indentation. "
    "Include Sanskrit (Devanagari script) and IAST diacritics faithfully. "
    "Do NOT stop early — transcribe until the very bottom edge of this image. "
    "Output ONLY the transcription, no commentary or explanation. @{filename}"
)


# ── 渲染 ──────────────────────────────────────────────────────────────────
def render_page(pdf_path: Path, page_num: int, out_dir: Path, dpi: int = 300) -> Path:
    """渲染 PDF 第 page_num 頁為 PNG（從 1 計頁）。"""
    out = out_dir / f"page_{page_num:04d}.png"
    if out.exists() and out.stat().st_size > 0:
        return out
    doc = fitz.open(str(pdf_path))
    pix = doc[page_num - 1].get_pixmap(dpi=dpi, alpha=False)
    out.write_bytes(pix.tobytes("png"))
    doc.close()
    return out


# ── 拆半 ──────────────────────────────────────────────────────────────────
def is_blank_page(png_path: Path, threshold: float = 8.0) -> bool:
    """若頁面像素標準差低於 threshold，認定為空白頁/純插圖頁。"""
    im = Image.open(png_path).convert("L")  # 灰度
    # 縮小到 200x300 快速取樣
    small = im.resize((200, 300), Image.LANCZOS)
    buf = small.tobytes()
    n = len(buf)
    if n == 0:
        return False
    mean = sum(buf) / n
    variance = sum((p - mean) ** 2 for p in buf) / n
    return variance ** 0.5 < threshold


def split_page(png_path: Path, split_dir: Path) -> tuple:
    """把整頁 PNG 拆成上下兩半，返回 (top_path, bot_path)。"""
    stem = png_path.stem
    top_path = split_dir / f"{stem}_top.png"
    bot_path = split_dir / f"{stem}_bot.png"
    if top_path.exists() and bot_path.exists():
        return top_path, bot_path
    im = Image.open(png_path)
    w, h = im.size
    im.crop((0, 0, w, int(h * TOP_FRAC))).save(str(top_path))
    im.crop((0, int(h * BOT_START), w, h)).save(str(bot_path))
    return top_path, bot_path


# ── agy OCR ───────────────────────────────────────────────────────────────
_current_account = 0  # 全局輪換指針


def run_agy(img_path: Path) -> str:
    """對單張圖跑 agy Gemini OCR。空返回時輪換賬號。返回轉寫文本（失敗返回 ""）。"""
    global _current_account, _saw_signin
    img_dir  = str(img_path.parent)
    img_name = img_path.name
    prompt   = OCR_PROMPT.format(filename=img_name)

    for attempt in range(len(AGY_ACCOUNTS)):
        acc_idx = (_current_account + attempt) % len(AGY_ACCOUNTS)
        home    = AGY_ACCOUNTS[acc_idx]
        env     = os.environ.copy()
        env["HOME"] = home

        try:
            result = subprocess.run(
                [str(AGY), "--add-dir", img_dir,
                 "--model", AGY_MODEL,
                 "--print-timeout", AGY_TIMEOUT,
                 "-p", prompt],
                capture_output=True, text=True, env=env,
                stdin=subprocess.DEVNULL,
                timeout=AGY_SUBPROCESS_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            print(f"    [agy] {home} 超時", file=sys.stderr)
            continue

        out = result.stdout.strip()
        if out:
            _current_account = acc_idx  # 記住最後成功的賬號
            return strip_monologue(out)

        # 空返回：判斷原因
        if "sign in" in result.stderr.lower():
            print(f"    [agy] {home} token 過期，需重新登錄", file=sys.stderr)
            _saw_signin = True
        else:
            print(f"    [agy] {home} 空返回（額度疑似耗盡），換下一賬號", file=sys.stderr)
            _current_account = (acc_idx + 1) % len(AGY_ACCOUNTS)

    return ""


# ── 文本清理 ──────────────────────────────────────────────────────────────
_MONOLOGUE_PREFIXES = (
    "I will ", "I'll ", "I am ", "I need ", "I can ",
    "Let me ", "Here is ", "Here's ", "Now I ", "Now let",
    "The image", "Looking at", "Based on",
)

def strip_monologue(text: str) -> str:
    """去掉 agy 在輸出正文前說的「I will list... / I will view...」旁白行。"""
    lines = text.strip().splitlines()
    start = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if any(stripped.startswith(p) for p in _MONOLOGUE_PREFIXES):
            start = i + 1
        else:
            break
    return "\n".join(lines[start:]).strip()


def _wordseq(text: str) -> list:
    """提取詞序列（小寫）用於重疊比對，忽略格式符號。"""
    return [w.lower() for w in re.findall(r'\w+', text) if len(w) > 1]


# ── 合併上下半 ────────────────────────────────────────────────────────────
def merge_halves(top_text: str, bot_text: str) -> str:
    """把上下兩半的 OCR 文本去重疊後合併。

    上半包含 0-58%、下半包含 42-100%；重疊區（42-58%）出現在
    top 末尾和 bot 開頭。先去掉 agy 旁白，再用詞級別比對找重疊點
    （行換行不同、markdown 格式不同都不影響），最後以字符位置拼接。
    """
    top_text = strip_monologue(top_text)
    bot_text = strip_monologue(bot_text)

    if not top_text.strip():
        return bot_text
    if not bot_text.strip():
        return top_text

    top_words = _wordseq(top_text)
    bot_words = _wordseq(bot_text)

    # 在 top 末尾 300 詞 與 bot 開頭 200 詞中找最長共同詞序列
    # （重疊區 16% 頁高，在密集長頁可能超過 100 詞，需足夠大的窗口）
    LOOK_BOT = 200
    LOOK_TOP = 300
    top_tail = top_words[max(0, len(top_words) - LOOK_TOP):]
    bot_head  = bot_words[:LOOK_BOT]

    sm = difflib.SequenceMatcher(None, top_tail, bot_head, autojunk=False)
    best_size = 0
    best_bot_word_end = 0
    for _, b, size in sm.get_matching_blocks():
        if size > best_size:
            best_size = size
            best_bot_word_end = b + size  # bot 詞序列中重疊段的結束位置

    if best_size >= 5:
        # 把 best_bot_word_end（詞索引）轉換成 bot_text 的字符位置
        word_i = 0
        cut_char = len(bot_text)
        for m in re.finditer(r'\w+', bot_text):
            if len(m.group()) <= 1:
                continue
            word_i += 1
            if word_i > best_bot_word_end:
                cut_char = m.start()
                break
        # 往回找該詞所在行的行首（避免行換行截斷句子）
        prev_nl = bot_text.rfind('\n', 0, cut_char)
        line_start = prev_nl + 1 if prev_nl >= 0 else 0
        bot_tail = bot_text[line_start:]
        return top_text.rstrip() + "\n\n" + bot_tail.lstrip()
    else:
        # 找不到重疊（可能是圖片頁/全 Devanagari）：直接拼接
        return top_text.rstrip() + "\n\n" + bot_text.lstrip()


# ── 主流程 ────────────────────────────────────────────────────────────────
def ocr_book(book_id: str, page_start: int = 1, page_end: int = 10**9, resume: bool = True):
    global _consec_fail, _saw_signin
    pdf_path = INPUT_DIR / BOOKS[book_id]
    if not pdf_path.exists():
        print(f"[錯誤] PDF 不存在: {pdf_path}", file=sys.stderr)
        return

    # 輸出目錄
    book_dir   = OUT_DIR / book_id
    pages_dir  = book_dir / "pages_png"
    split_dir  = book_dir / "pages_split"
    raw_dir    = book_dir / "gemini_raw"
    merged_dir = book_dir / "gemini_merged"
    for d in [pages_dir, split_dir, raw_dir, merged_dir]:
        d.mkdir(parents=True, exist_ok=True)

    # 總頁數
    doc = fitz.open(str(pdf_path))
    total = doc.page_count
    doc.close()
    end = min(page_end, total)

    print(f"\n[{book_id}] PDF: {pdf_path.name}，共 {total} 頁，本次跑 {page_start}–{end}")

    done = skip = fail = 0
    t_start = time.time()

    for pnum in range(page_start, end + 1):
        merged_out = merged_dir / f"page_{pnum:04d}.txt"
        if resume and merged_out.exists() and merged_out.stat().st_size > 0:
            skip += 1
            continue

        # ① 渲染
        png = render_page(pdf_path, pnum, pages_dir)

        # ② 空白頁偵測（插圖頁、版權頁、空白頁）
        if is_blank_page(png):
            merged_out.write_text(f"[BLANK PAGE {pnum}]\n", encoding="utf-8")
            skip += 1
            print(f"  p{pnum:04d} 空白/純插圖頁，跳過")
            continue

        # ③ 拆半
        top_png, bot_png = split_page(png, split_dir)

        # ④ OCR 上半（可斷點續）
        top_raw = raw_dir / f"page_{pnum:04d}_top.txt"
        if resume and top_raw.exists() and top_raw.stat().st_size > 0:
            top_text = top_raw.read_text(encoding="utf-8")
        else:
            print(f"  p{pnum:04d}/top ", end="", flush=True)
            t0 = time.time()
            top_text = run_agy(top_png)
            print(f"{time.time()-t0:.0f}s  ({len(top_text)} chars)")
            top_raw.write_text(top_text, encoding="utf-8")

        if not top_text:
            print(f"  p{pnum:04d} 上半 OCR 失敗，跳過", file=sys.stderr)
            fail += 1
            _consec_fail += 1
            if _consec_fail >= QUOTA_FAIL_THRESHOLD:
                if _saw_signin:
                    print(
                        f"\n[{book_id}] 連續 {_consec_fail} 頁失敗且出現 token 過期 → "
                        f"agy 需重新登錄，退出（碼 43）。看門狗將停下等人工 agy 登錄。",
                        file=sys.stderr,
                    )
                    sys.exit(43)
                print(
                    f"\n[{book_id}] 連續 {_consec_fail} 頁全賬號空返回 → 判定 Gemini "
                    f"配額耗盡，退出（碼 42），交看門狗等刷新後自動續跑。",
                    file=sys.stderr,
                )
                sys.exit(42)
            continue
        _consec_fail = 0      # 拿到一頁正文即重置連敗計數
        _saw_signin  = False  # 與連敗一同重置：反映「當前」失敗串而非歷史

        # ④ OCR 下半（可斷點續）
        bot_raw = raw_dir / f"page_{pnum:04d}_bot.txt"
        if resume and bot_raw.exists() and bot_raw.stat().st_size > 0:
            bot_text = bot_raw.read_text(encoding="utf-8")
        else:
            print(f"  p{pnum:04d}/bot ", end="", flush=True)
            t0 = time.time()
            bot_text = run_agy(bot_png)
            print(f"{time.time()-t0:.0f}s  ({len(bot_text)} chars)")
            bot_raw.write_text(bot_text, encoding="utf-8")

        # ⑤ 合併
        if bot_text:
            merged = merge_halves(top_text, bot_text)
        else:
            print(f"  p{pnum:04d} 下半失敗，保留上半結果")
            merged = top_text
        merged_out.write_text(merged, encoding="utf-8")
        done += 1

        if done % 10 == 0:
            elapsed = time.time() - t_start
            rate = elapsed / done
            remaining = (end - pnum) * rate
            print(
                f"[{book_id}] 進度 p{pnum}/{end}，"
                f"已完成 {done}，跳過 {skip}，失敗 {fail}，"
                f"估剩 {remaining/3600:.1f}h"
            )

    elapsed = time.time() - t_start
    print(
        f"\n[{book_id}] 完成！處理 {done}，跳過 {skip}，失敗 {fail}，"
        f"用時 {elapsed/60:.1f} 分鐘"
    )
    print(f"  輸出: {merged_dir}")


# ── CLI ───────────────────────────────────────────────────────────────────
def parse_pages(s: str) -> tuple:
    if s.lower() == "all":
        return 1, 10**9
    if "-" in s:
        a, b = s.split("-", 1)
        return int(a), int(b)
    return int(s), int(s)


def main():
    ap = argparse.ArgumentParser(description="Sombat 2 Gemini OCR（拆半方案）")
    ap.add_argument("--book", choices=list(BOOKS.keys()) + ["all"], default="all",
                    help="書目 id 或 all（默認 all）")
    ap.add_argument("--pages", default="all", help="頁碼範圍，如 1-50 或 all")
    ap.add_argument("--no-resume", action="store_true", help="忽略已有結果重跑")
    a = ap.parse_args()

    page_start, page_end = parse_pages(a.pages)
    resume = not a.no_resume
    books = list(BOOKS.keys()) if a.book == "all" else [a.book]

    for book_id in books:
        ocr_book(book_id, page_start, page_end, resume)


if __name__ == "__main__":
    main()

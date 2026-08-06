"""
core_texts OCR batch — Phase 1 main (B+C class via Vertex Gemini).
A class (3 books, ~530 pages) handled separately via Azure.

Per-book model assignment per [[project-corpus-routing]] §4:
  - Mayrhofer family / IAST-heavy C → Pro
  - Western Sanskrit textbooks B (Devanagari + Latin mixed) → Pro
  - Thai-dominant academic books (>30% Thai) → Flash
  - Modern English narrative → Flash

Excluded (deduplicates / off-topic):
  - Grammaire de la langue védique-Louis Renou.pdf (31MB low-quality dup)
  - The Meghaduta Of Kalidasa Kale.pdf (14MB low-quality dup)
  - Orberg Lingua Latina (Latin pedagogy, not Sanskrit)
  - Bandhumetha (already OCR'd in thai_etymology)
"""
import os
import time
import threading
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
import pymupdf
from google import genai
from google.genai import types

load_dotenv()
client = genai.Client(
    vertexai=True,
    project=os.getenv("GCP_PROJECT", "project-89be3322-1873-4418-b5f"),
    location=os.getenv("GCP_LOCATION", "us-central1"),
)

_tls = threading.local()
_client_generation = 0
_gen_lock = threading.Lock()

def get_client():
    """每線程持有自己的 client；當全局 generation 升高時本地重建。"""
    gen = _client_generation
    if not hasattr(_tls, 'client') or getattr(_tls, 'gen', None) != gen:
        _tls.client = genai.Client(
            vertexai=True,
            project=os.getenv("GCP_PROJECT", "project-89be3322-1873-4418-b5f"),
            location=os.getenv("GCP_LOCATION", "us-central1"),
        )
        _tls.gen = gen
    return _tls.client

def rebuild_client():
    """Bump generation; each worker thread lazily rebuilds its own client on next get_client()."""
    global _client_generation
    with _gen_lock:
        _client_generation += 1
        new_gen = _client_generation
    log(f"    [client] generation bumped → {new_gen}")


QUOTA_BACKOFF = [60, 180, 600]
CONN_BACKOFF  = [10, 30, 120]

def classify_error(e: Exception) -> str:
    """Return one of: 'quota' | 'conn' | 'fatal'."""
    msg  = str(e)
    name = type(e).__name__
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        return "quota"
    if ("400" in msg or "INVALID_ARGUMENT" in msg or "PERMISSION_DENIED" in msg
            or "403" in msg or "404" in msg or "NOT_FOUND" in msg):
        return "fatal"
    if ("Connection refused" in msg or "Errno 61" in msg
            or "bad record mac" in msg.lower() or "SSL" in name
            or "token" in msg.lower() or "Unauthorized" in msg or "401" in msg
            or name in ("ConnectError", "ConnectionError", "SSLError", "ReadTimeout", "RemoteProtocolError")):
        return "conn"
    return "conn"


_pause_event = threading.Event()
_pause_event.set()
_breaker_lock = threading.Lock()
_breaker_recent_fails = 0
_breaker_threshold = 12
_breaker_pause_sec = 300
_breaker_fail_times = deque()
_breaker_window_sec = 30
_breaker_window_threshold = 8

def breaker_record(success: bool) -> bool:
    """Track fails; return True iff circuit just tripped (caller should pause)."""
    global _breaker_recent_fails
    with _breaker_lock:
        if success:
            _breaker_recent_fails = 0
            _breaker_fail_times.clear()
            return False
        _breaker_recent_fails += 1
        now = time.time()
        _breaker_fail_times.append(now)
        while _breaker_fail_times and now - _breaker_fail_times[0] > _breaker_window_sec:
            _breaker_fail_times.popleft()
        window_fails = len(_breaker_fail_times)
        trip = (_breaker_recent_fails >= _breaker_threshold
                or window_fails > _breaker_window_threshold)
        if trip and _pause_event.is_set():
            log(f"  !! circuit breaker: consecutive={_breaker_recent_fails}, window30s={window_fails} → pausing {_breaker_pause_sec}s + rebuilding client")
            _pause_event.clear()
            return True
        return False

def breaker_pause_and_resume():
    """Sleep the pause window, rebuild client, reopen the gate."""
    global _breaker_recent_fails
    time.sleep(_breaker_pause_sec)
    rebuild_client()
    with _breaker_lock:
        _breaker_recent_fails = 0
        _breaker_fail_times.clear()
    _pause_event.set()
    log(f"  >> circuit breaker: resumed after {_breaker_pause_sec}s")


ROOT = Path.home() / "Claude/ocr"
ORIG = ROOT / "original_books"
WORK = ROOT / "working/core_texts"
LOG_FILE = ROOT / "scripts/ocr_core_texts.log"

CT = ORIG / "core_texts"

# (path, model)  — order: smallest first to validate quickly
BOOKS = [
    # Mayrhofer family (Pro, IAST-heavy)
    (CT / "Mayrhofer, Manfred - Sanskrit grammar.-Univ Of Alabama Press (1972).pdf", "gemini-2.5-pro"),
    (CT / "Sanskrit-Grammatik _ mit sprachvergleichenden Erläuterungen - Manfred Mayrhofer.pdf", "gemini-2.5-pro"),
    # Western Sanskrit textbooks (Pro, mixed Devanagari + Latin)
    (CT / "Stenzler - Elementarbuch der Sanskritsprache (1868).pdf", "gemini-2.5-pro"),
    (CT / "Buhler - Leitfaden fur den Elementarcursus des Sanskrit (1883).pdf", "gemini-2.5-pro"),
    (CT / "Lanman - A Sanskrit Reader (1884).pdf", "gemini-2.5-pro"),
    (CT / "Goldman - Devavanipravesika An Introduction to Sanskrit (UC Berkeley).pdf", "gemini-2.5-pro"),
    (CT / "Kalidasa Meghaduta 1947 - M. R. Kale.pdf", "gemini-2.5-pro"),
    # C-Pro: Vedic, Cambridge, Epigraphy
    (CT / "Grammaire de la langue védique-Renou, Louis.pdf", "gemini-2.5-pro"),
    (CT / "660512 The Cambridge Introduction to Sanskrit A M Ruppel.pdf", "gemini-2.5-pro"),
    (CT / "Indian Epigraphy_A Guide to the Study of Inscriptions in Sanskrit Prakrit and the other Indo Aryan Languages_SA Research_Richard Salomon.pdf", "gemini-2.5-pro"),
    # Modern English narrative (Flash)
    (CT / "Pancatantra The Book of Indias Folk Wisdom by Patrick Olivelle (z-lib.org).pdf", "gemini-2.5-flash"),
    # Thai-dominant (Flash) — sorted small to large
    (CT / "SKT_11-15 แบบเรียนภาษาสันสกฤต (บทที่ 11-15).pdf", "gemini-2.5-flash"),
    (CT / "SKT_6-10 แบบเรียนภาษาสันสกฤต (บทที่ 6-10).pdf", "gemini-2.5-flash"),
    (CT / "SKT_16-20 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 16-20).pdf", "gemini-2.5-flash"),
    (CT / "SKT_31-34 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 31-34).pdf", "gemini-2.5-flash"),
    (CT / "SKT_21-25 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 21-25).pdf", "gemini-2.5-flash"),
    (CT / "SKT_1-5 แบบเรียนภาษาสันสกฤต (บทที่ 1-5).pdf", "gemini-2.5-flash"),
    (CT / "SKT_26-30 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 26-30).pdf", "gemini-2.5-flash"),
    (CT / "620909 BeginningSanskrit1 ระวี จันทร์ส่อง.pdf", "gemini-2.5-flash"),
    (CT / "สันสกฤตพื้นฐาน (มจร - Phra Thep?).pdf", "gemini-2.5-flash"),
    (CT / "ประวัติวรรณคดีสันสกฤต.pdf", "gemini-2.5-flash"),
]

PROMPT_PRO = """您是多语种学术文本 OCR 专家（梵语、巴利、印欧比较语言学）。逐字转录此页内容，输出 Markdown。

## 字符规则（严格）

**保留原样：**
- 天城体（U+0900–U+097F）—不转写
- 泰文（U+0E00–U+0E7F）
- 希腊（α–ω 含重音、气息符）
- IAST 附符：长音 ā ī ū ē ō；点下 ṭ ḍ ṇ ṣ ḥ ṃ；附下点 ṛ ḷ ṝ ḹ；鼻化/腭化 ñ ś ṅ
- 古德/英语：ä ö ü ß
- 吠陀重音：á é í ó ú（acute）、à è ì ò ù（grave）、ā́（组合）
- PIE 重建：开头 *，上标 ʰ ʷ ⁱ ʲ ⁿ ʸ，喉音下标 h₁ h₂ h₃
- 上标小字 ¹²³、° ~ § 保留

## Markdown 格式
- 标题 # ## ###；表格 markdown table；列表保层级
- 词条 lemma 用 ***粗斜体***
- *引文/外语词* 用斜体
- 页眉/页脚（书名、页码）不转录
- 文件首行：`<!-- page N -->`

## 禁止
- 不修正"奇怪"拼写（古巴利、稀有梵语、PIE 重建形）
- 不规范化任何附符（ā 不可写成 a、ṛ 不可写成 r、h₂ 不可写成 h）
- 不补充或省略原文
- 不确定字符标 ⟨?⟩
- 不加开场白、解释、说明
- 不要 ```markdown 包裹

只输出转录文字。"""

PROMPT_FLASH = """您是泰文-梵巴语言学学术 OCR 专家。逐字转录此页全部文字，输出 Markdown。

## 字符规则（严格）

**泰文：** 完整保留所有泰文字符、声调符号、元音附标、标点 ๆ ฯ ๛
**IAST：** 长音 ā ī ū ē ō；点下 ṭ ḍ ṇ ṣ ḥ ṃ；附下点 ṛ ḷ ṝ ḹ；鼻化/腭化 ñ ś ṅ
**天城体：** 原样保留所有 U+0900–U+097F 字符，不转写
**希腊/拉丁：** 保留原样，含重音和气息符号
**上标小字：** ¹²³、° 、~ 、§ 保留

## Markdown 格式
- 标题 # ## ###；表格 markdown table
- 粗体 **…** / 斜体 *…*；词条 ***粗斜体***
- 页眉/页脚（书名、页码）不转录
- 文件首行：`<!-- page N -->`

## 禁止
- 不修正"奇怪"拼写
- 不规范化任何附符
- 不补充或省略原文
- 不确定字符标 ⟨?⟩
- 不加开场白、解释、说明
- 不要 ```markdown 包裹

只输出转录文字。"""


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def page_to_png(doc, idx: int, dpi_scale: float = 3.0) -> bytes:
    page = doc[idx]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi_scale, dpi_scale))
    return pix.tobytes("png")


def transcribe(image_bytes: bytes, model: str, max_retries: int = 3) -> str:
    prompt = PROMPT_PRO if "pro" in model else PROMPT_FLASH
    last_err = None
    for attempt in range(max_retries):
        _pause_event.wait()  # block while circuit breaker is tripped
        try:
            r = get_client().models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    types.Part.from_text(text=prompt),
                ],
            )
            return r.text or ""
        except Exception as e:
            last_err = e
            kind = classify_error(e)
            if kind == "fatal":
                log(f"    fatal {type(e).__name__}: {e}")
                raise
            elif kind == "quota":
                wait = QUOTA_BACKOFF[min(attempt, len(QUOTA_BACKOFF) - 1)]
                log(f"    quota retry {attempt+1}/{max_retries} after {wait}s: {e}")
            else:  # conn / unknown
                wait = CONN_BACKOFF[min(attempt, len(CONN_BACKOFF) - 1)]
                log(f"    conn retry {attempt+1}/{max_retries} after {wait}s: {type(e).__name__}: {e}")
                rebuild_client()
            time.sleep(wait)
    raise RuntimeError(f"failed after {max_retries} retries: {last_err}")


def process_one_page(args):
    pdf_path, idx, raw_dir, img_dir, model = args
    page_num = idx + 1
    out = raw_dir / f"page_{page_num:04d}.md"
    if out.exists() and out.stat().st_size > 10:
        return ("skipped", page_num, None)
    try:
        doc = pymupdf.open(str(pdf_path))
        img = page_to_png(doc, idx, dpi_scale=3.0)
        doc.close()
        (img_dir / f"page_{page_num:04d}.png").write_bytes(img)
        text = transcribe(img, model)
        out.write_text(text, encoding="utf-8")
        return ("done", page_num, None)
    except Exception as e:
        return ("failed", page_num, f"{type(e).__name__}: {e}")


def process_book(pdf_path: Path, model: str, workers: int = 4):
    if not pdf_path.exists():
        log(f"NOT FOUND: {pdf_path}")
        return
    stem = pdf_path.stem
    book_dir = WORK / stem
    raw_dir = book_dir / "raw"
    img_dir = book_dir / "images"
    raw_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(str(pdf_path))
    total = len(doc)
    doc.close()
    log(f"=== [{model.split('-')[-1]}] {stem[:65]} ({total}p) ===")

    tasks = [(pdf_path, i, raw_dir, img_dir, model) for i in range(total)]
    counts = {"done": 0, "skipped": 0, "failed": 0}
    failed_pages = []

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(process_one_page, t): t[1] for t in tasks}
        for fut in as_completed(futures):
            status, page_num, err = fut.result()
            counts[status] += 1
            if status == "failed":
                failed_pages.append((page_num, err))
                if breaker_record(success=False):
                    breaker_pause_and_resume()
            elif status == "done":
                breaker_record(success=True)
            tot_processed = counts["done"] + counts["skipped"] + counts["failed"]
            if tot_processed % 20 == 0 or tot_processed == total:
                log(f"    {tot_processed}/{total} (done {counts['done']}, skip {counts['skipped']}, fail {counts['failed']})")

    log(f"  → done {counts['done']}, skipped {counts['skipped']}, failed {counts['failed']}")
    if failed_pages:
        log(f"  failed: {[p for p, _ in failed_pages[:10]]}{'...' if len(failed_pages) > 10 else ''}")


def main():
    log("=== core_texts OCR batch (B+C class) ===")
    log(f"Books: {len(BOOKS)}")
    WORK.mkdir(parents=True, exist_ok=True)
    for i, (pdf, model) in enumerate(BOOKS, 1):
        log(f"\n[{i}/{len(BOOKS)}] {pdf.name[:65]}")
        try:
            process_book(pdf, model, workers=4)
        except Exception as e:
            log(f"  BOOK CRASHED: {e}")
            log(traceback.format_exc())
    log("\n=== ALL DONE ===")


if __name__ == "__main__":
    main()

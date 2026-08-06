#!/usr/bin/env python3
"""
mineru_block_ocr.py — 通用「MinerU 版面分析 → 按塊裁切 → Azure OCR」流水線

這是 ~/Claude/CLAUDE.md 規定的 OCR 標準流程的可複用實現：
所有**非 born-digital** PDF 在 OCR 前必先過 MinerU 版面分析（本地、無雲端費用），
再按版面塊逐塊裁切送 Azure，而**不是**把整頁渲染圖直接餵 Azure。

> 為什麼必須這樣：整頁送 Azure 會讓混排表格（梵語羅馬化詞根 + 泰文轉寫 +
> 借詞三層擠在一格）大量串格亂碼，整行被水印遮蓋而丟失。Kusuma 一書就是
> 跳過 MinerU 直接整頁送 Azure 導致的（2026-05-29 政策修正起因）。

born-digital（有可用文字層）PDF 直接抽文字層，跳過 MinerU 與 Azure，零成本。

────────────────────────────────────────────────────────────────────────────
用法
────────────────────────────────────────────────────────────────────────────
  # 標準（非 born-digital，跑 MinerU + Azure 按塊 OCR）
  .venv/bin/python scripts/mineru_block_ocr.py \
      --pdf 02_triaged/SomeBatch/09_Foo.pdf \
      --out 03_ocr_raw/SomeBatch/09_Foo \
      --book-id 09_Foo --lang en

  # 測試 3 頁
  .venv/bin/python scripts/mineru_block_ocr.py --pdf ... --out ... \
      --page-start 1 --page-end 3

  # 強制 OCR（即便偵測到文字層也走 MinerU+Azure，用於文字層亂碼的書）
  ... --force-ocr

注意：本腳本內部調用 `mineru`，需綁定本地端口 → **必須繞沙箱跑**
（Claude Code 中以 dangerouslyDisableSandbox:true 執行）。
見 ~/Claude/CLAUDE.md「需要繞沙箱的工具清單」。
"""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import pymupdf as fitz
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.core.credentials import AzureKeyCredential

# ── 讀 .env（位於 ocr/.env，即本腳本上兩層）────────────────────────────────────
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
try:
    if _ENV_FILE.exists():
        for _line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())
except PermissionError:
    # 沙箱會攔 .env（denylist）；繞沙箱跑時可正常讀。--help / born-digital 路徑用不到。
    pass

# ── 常量 ──────────────────────────────────────────────────────────────────────
SKIP_TYPES   = {"page_number", "discarded", "page_footnote"}  # 永遠不送 OCR 的版面塊
TABLE_TYPES  = {"table", "image", "interline_equation"}        # --skip-tables 時略過、原位留標記
CROP_DPI     = 200          # 裁切塊渲染解析度
CROP_SCALE   = CROP_DPI / 72.0
PAD          = 4            # bbox 外擴像素（PDF 坐標）
FULLPAGE_DPI = 216          # 整頁參考圖（供下游 Opus 校正比對），3x @72
BLOCK_DELAY  = 1.0          # 塊間節流（秒）
MAX_RETRIES  = 3
RETRY_SLEEP  = 5
BORN_GARBAGE_RATIO = 0.05   # 文字層控制字符比例 > 此值視為亂碼（非真 born-digital）


# ── 日誌 ──────────────────────────────────────────────────────────────────────
def make_logger(log_file: Path):
    def log(msg: str):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with log_file.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    return log


# ── born-digital 偵測 ─────────────────────────────────────────────────────────
def detect_born_digital(pdf_path: Path) -> dict:
    """抽樣判斷 PDF 是否有可用文字層。返回 {born_digital, has_text_layer, garbage_pages, sampled}。"""
    doc = fitz.open(str(pdf_path))
    n = len(doc)
    if n <= 10:
        idx = list(range(n))
    else:
        mid = n // 2
        idx = sorted({1, mid - 5, mid, mid + 5, n - 2})
        idx = [i for i in idx if 0 <= i < n]

    has_text = True
    garbage = 0
    for i in idx:
        text = doc[i].get_text()
        if not text.strip():
            has_text = False
            continue
        ctrl = sum(1 for c in text
                   if unicodedata.category(c).startswith("C") and c not in "\n\r\t ") / max(len(text), 1)
        if ctrl > BORN_GARBAGE_RATIO:
            garbage += 1
    doc.close()

    born = has_text and garbage == 0
    return {"born_digital": born, "has_text_layer": has_text,
            "garbage_pages": garbage, "sampled": idx, "total_pages": n}


# ── born-digital 路徑：直接抽文字層 ───────────────────────────────────────────
def extract_text_layer(pdf_path: Path, pages_dir: Path, log, p_start: int, p_end: int) -> int:
    doc = fitz.open(str(pdf_path))
    total = len(doc)
    done = 0
    for i in range(p_start - 1, min(p_end, total)):
        pg = i + 1
        out_md = pages_dir / f"page_{pg:04d}.md"
        if out_md.exists():
            continue
        text = doc[i].get_text("text").strip()
        out_md.write_text(f"<!-- page {pg} -->\n{text}", encoding="utf-8")
        done += 1
        log(f"  p{pg:04d}/{total}  文字層 chars={len(text)}")
    doc.close()
    return done


# ── MinerU 版面分析 ───────────────────────────────────────────────────────────
def run_mineru(pdf_path: Path, mineru_dir: Path, lang: str, log) -> Path | None:
    """跑 mineru pipeline backend（純本地），返回 middle.json 路徑；已存在則直接複用。"""
    mineru_dir.mkdir(parents=True, exist_ok=True)
    existing = list(mineru_dir.glob("**/*_middle.json"))
    if existing:
        log(f"  [MinerU] 復用既有版面分析：{existing[0]}")
        return existing[0]

    # mineru 常是 shell alias，子進程 PATH 看不到 → 優先用與本 python 同目錄的二進制
    cand = Path(sys.executable).parent / "mineru"
    mineru_bin = str(cand) if cand.exists() else shutil.which("mineru")
    if not mineru_bin:
        log("  [MinerU] ✗ 找不到 mineru 二進制（venv/bin 與 PATH 皆無）—— 無法繼續（這是強制步驟）")
        return None

    cmd = [mineru_bin, "-p", str(pdf_path), "-o", str(mineru_dir), "-b", "pipeline", "-l", lang]
    log(f"  [MinerU] {' '.join(cmd)}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log(f"  [MinerU] ✗ stderr: {r.stderr[:800]}")
        return None
    found = list(mineru_dir.glob("**/*_middle.json"))
    if not found:
        log("  [MinerU] ✗ 跑完但找不到 *_middle.json")
        return None
    log(f"  [MinerU] ✓ {found[0]}")
    return found[0]


# ── Azure 按塊 OCR ────────────────────────────────────────────────────────────
def azure_ocr_bytes(client, img_bytes: bytes, log) -> str:
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            poller = client.begin_analyze_document(
                "prebuilt-layout",
                AnalyzeDocumentRequest(bytes_source=img_bytes),
                output_content_format="markdown",
            )
            return (poller.result().content or "").strip()
        except Exception as e:
            log(f"      ERR attempt {attempt}: {e}")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_SLEEP)
    return ""


# ── Tesseract 按塊 OCR（本地、免費）─────────────────────────────────────────────
# 註：homebrew tesseract/leptonica 打不開 $TMPDIR 與 /tmp/claude* 路徑（見 CLAUDE.md），
#     故裁切 PNG 必須 stage 到 ~/Claude 下的真實路徑。
def make_tesseract_ocr(tess_work: Path, tessdata: str, lang: str, log):
    # 直接 subprocess 調 tesseract 二進制、讀 ~/Claude 下 stage 的 PNG。
    # 不走 pytesseract —— 它會把圖寫到 $TMPDIR，踩 leptonica 讀 tmp 失敗的坑（見 CLAUDE.md）。
    tess_bin = shutil.which("tesseract") or "/opt/homebrew/bin/tesseract"
    tess_work.mkdir(parents=True, exist_ok=True)
    png = tess_work / "_block.png"
    out_base = tess_work / "_block_out"
    env = os.environ.copy()
    if tessdata:
        env["TESSDATA_PREFIX"] = tessdata

    def ocr(img_bytes: bytes) -> str:
        png.write_bytes(img_bytes)
        cmd = [tess_bin, str(png), str(out_base), "-l", lang, "--psm", "6"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, env=env)
            if r.returncode != 0:
                log(f"      Tesseract ERR: {r.stderr.strip()[:200]}")
                return ""
            txt = out_base.with_suffix(".txt")
            return txt.read_text(encoding="utf-8").strip() if txt.exists() else ""
        except Exception as e:
            log(f"      Tesseract ERR: {e}")
            return ""
    return ocr


# ── 設備自動偵測（本地 torch 引擎用）─────────────────────────────────────────────
def pick_device(requested: str | None, log) -> str:
    """選 torch 設備：用戶指定優先，否則 mps（Apple Silicon）→ cpu。"""
    if requested:
        return requested
    try:
        import torch
        if torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


# ── Surya OCR（本地 VLM，自帶行檢測＋識別，吃整塊圖）─────────────────────────────
# Surya 對天城體較強，作為 Qwen3-VL 之外的第二本地 VLM 交叉驗證難頁。
# 不沾 Google。模型權重首次調用自動下載到 HF_HOME。
def make_surya_ocr(device: str | None, log):
    dev = pick_device(device, log)
    # Surya 默認把模型緩存寫 ~/Library/Caches/datalab（沙箱外，會 PermissionError）→
    # 重定向到 ~/Claude/.cache/datalab。首次下載走 models.datalab.to（非沙箱白名單），
    # 故首次跑 surya 需繞沙箱；模型緩存後可在沙箱內跑。
    os.environ.setdefault("MODEL_CACHE_DIR",
                          os.path.expanduser("~/Claude/.cache/datalab/models"))
    log(f"  [Surya] 加載模型中（device={dev}）…首次會下載權重")
    from PIL import Image
    from surya.foundation import FoundationPredictor
    from surya.recognition import RecognitionPredictor
    from surya.detection import DetectionPredictor

    foundation = FoundationPredictor(device=dev)
    rec = RecognitionPredictor(foundation)
    det = DetectionPredictor(device=dev)
    log("  [Surya] ✓ 模型就緒")

    def ocr(img_bytes: bytes) -> str:
        try:
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            preds = rec([img], det_predictor=det)
            lines = [tl.text for tl in preds[0].text_lines if tl.text]
            return "\n".join(lines).strip()
        except Exception as e:
            log(f"      Surya ERR: {e}")
            return ""
    return ocr


# ── Vedic TrOCR（行級，帶重音吠陀天城體 → ISO 15919 拉丁轉寫）────────────────────
# yzk/trocr-large-printed-vedic（東大 2025，WSC-CSDH）。**行級**模型：吃單行圖。
# 故 --engine trocr 走 line-level 裁切（process_block 按 MinerU 行 bbox 逐行送）。
# 重音符 F1 僅 0.69 → 下游務必逐符對圖覆核（見 CLAUDE.md「逐個變音符對圖」紀律）。
def make_trocr_ocr(model_id: str, device: str | None, log,
                   processor_fallback: str = "microsoft/trocr-large-printed"):
    dev = pick_device(device, log)
    log(f"  [TrOCR] 加載 {model_id}（device={dev}）…")
    import torch
    from PIL import Image
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel

    # yzk/trocr-large-printed-vedic 倉庫只含權重，無 processor/tokenizer →
    # 回退用基座 microsoft/trocr-large-printed 的 processor。
    try:
        proc = TrOCRProcessor.from_pretrained(model_id)
    except Exception:
        log(f"  [TrOCR] 模型倉庫無 processor，回退 {processor_fallback}")
        proc = TrOCRProcessor.from_pretrained(processor_fallback)
    model = VisionEncoderDecoderModel.from_pretrained(model_id).to(dev).eval()
    log("  [TrOCR] ✓ 模型就緒")

    def ocr(img_bytes: bytes) -> str:
        try:
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            pv = proc(images=img, return_tensors="pt").pixel_values.to(dev)
            with torch.no_grad():
                ids = model.generate(pv, max_new_tokens=128)
            return proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        except Exception as e:
            log(f"      TrOCR ERR: {e}")
            return ""
    return ocr


def crop_region(page: fitz.Page, bbox, scale: float) -> bytes:
    x0, y0, x1, y1 = bbox
    x0 = max(0, x0 - PAD); y0 = max(0, y0 - PAD)
    x1 = min(page.rect.width, x1 + PAD); y1 = min(page.rect.height, y1 + PAD)
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale),
                          clip=fitz.Rect(x0, y0, x1, y1), colorspace=fitz.csRGB)
    return pix.tobytes("png")


def process_block(ocr_fn, page: fitz.Page, block: dict, log, line_level: bool = False) -> str:
    btype = block.get("type", "")
    # MinerU 偵測到的純圖片塊：留佔位，不送 OCR
    if btype == "image":
        return "![image](embedded)\n"
    if line_level and block.get("lines"):
        # 行級引擎（如 Vedic TrOCR）：按 MinerU 行 bbox 逐行裁切送 OCR，再換行拼接
        parts = []
        for ln in block["lines"]:
            lb = ln.get("bbox")
            if not lb:
                continue
            t = ocr_fn(crop_region(page, lb, CROP_SCALE))
            if t:
                parts.append(t)
        text = "\n".join(parts)
    else:
        bbox = block.get("bbox")
        if not bbox:
            return ""
        text = ocr_fn(crop_region(page, bbox, CROP_SCALE))
    if text and btype == "title":
        level = min(block.get("level") or 1, 4)
        lines = text.splitlines()
        lines[0] = "#" * level + " " + lines[0].lstrip("#").strip()
        text = "\n".join(lines)
    return text


def save_fullpage(page: fitz.Page, img_path: Path):
    """整頁參考圖（供下游 Opus 圖像校正比對用）。"""
    if img_path.exists():
        return
    pix = page.get_pixmap(matrix=fitz.Matrix(FULLPAGE_DPI / 72.0, FULLPAGE_DPI / 72.0), alpha=False)
    img_path.write_bytes(pix.tobytes("png"))


def block_ocr(middle_json: Path, pdf_for_crop: Path, pages_dir: Path, img_dir: Path,
              ocr_fn, log, p_start: int, p_end: int, skip_tables: bool,
              block_delay: float = BLOCK_DELAY, line_level: bool = False) -> tuple[int, int]:
    data = json.loads(middle_json.read_text(encoding="utf-8"))
    pages = data["pdf_info"]
    total = len(pages)
    doc = fitz.open(str(pdf_for_crop))
    done = 0
    ocr_blocks = 0   # 實際送 Azure 的塊數（= 計費頁數）

    for pinfo in pages:
        pidx = pinfo["page_idx"]
        pg = pidx + 1
        if pg < p_start or pg > p_end:
            continue
        out_md = pages_dir / f"page_{pg:04d}.md"
        if out_md.exists():
            log(f"  p{pg:04d} SKIP（已存在）")
            continue

        page = doc[pidx]
        save_fullpage(page, img_dir / f"page_{pg:04d}.png")

        blocks = [b for b in pinfo.get("para_blocks", []) if b.get("type") not in SKIP_TYPES]
        n_tab = sum(1 for b in blocks if b.get("type") in TABLE_TYPES)
        log(f"  p{pg:04d}/{total} — {len(blocks)} 塊"
            + (f"（含 {n_tab} 表格/圖 → 略過留標記）" if skip_tables and n_tab else ""))

        parts = []
        sent = 0
        for bi, blk in enumerate(blocks):
            btype = blk.get("type", "")
            if skip_tables and btype in TABLE_TYPES:
                # 原位留標記，不送 OCR（範式表等密集天城體交給原書）
                label = {"table": "範式表", "image": "圖", "interline_equation": "公式"}.get(btype, "內容")
                parts.append(f"> 〔{label}略過：見原書 p.{pg}〕")
                continue
            if sent > 0 and block_delay > 0:
                time.sleep(block_delay)
            t = process_block(ocr_fn, page, blk, log, line_level=line_level)
            sent += 1
            ocr_blocks += 1
            if t:
                parts.append(t)
        body = "\n\n".join(parts)
        out_md.write_text(f"<!-- page {pg} -->\n{body}", encoding="utf-8")
        done += 1
        log(f"  p{pg:04d}  寫出 {len(body)} chars，送 OCR {sent} 塊")

    doc.close()
    return done, ocr_blocks


# ── provenance ────────────────────────────────────────────────────────────────
def write_provenance(out_dir: Path, book_id: str, pdf_path: Path, det: dict,
                     mode: str, done: int):
    total = det["total_pages"]
    LOCAL_ENGINES = ("tesseract", "surya", "trocr")
    is_local = any(x in mode for x in LOCAL_ENGINES)
    cost = 0.0 if (mode == "born_digital" or is_local) else round(total * 0.005, 3)
    if mode == "born_digital":
        engine = "pdf_text_layer"
    elif "tesseract" in mode:
        engine = "mineru_layout + tesseract_best"
    elif "surya" in mode:
        engine = "mineru_layout + surya_ocr (local VLM)"
    elif "trocr" in mode:
        engine = "mineru_line + trocr_vedic (ISO15919)"
    else:
        engine = "mineru_layout + azure_di_prebuilt_layout"
    prov = {
        "book": book_id,
        "source_pdf": pdf_path.name,
        "born_digital_detection": det,
        "mode": mode,
        "pipeline": [{
            "step": "ocr",
            "engine": engine,
            "date": time.strftime("%Y-%m-%d"),
            "pages_processed": done,
            "cost_estimated_usd": cost,
            "actor": "mineru_block_ocr.py",
            "note": ("born-digital，直接抽文字層，零成本"
                     if mode == "born_digital"
                     else "MinerU 版面分析後按塊裁切送 Azure（合規流程，非整頁送 OCR）"),
        }],
        "totals": {"cost_estimated_usd": cost, "is_estimated": True},
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (out_dir / "provenance.json").write_text(
        json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")


# ── main ──────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="MinerU 版面分析 → 按塊裁切 → Azure OCR")
    ap.add_argument("--pdf", required=True, help="輸入 PDF 路徑")
    ap.add_argument("--out", required=True, help="輸出目錄（含 pages/ images/ mineru/）")
    ap.add_argument("--book-id", default=None, help="書 ID（預設取 PDF 檔名）")
    ap.add_argument("--lang", default="en", help="MinerU OCR 語言提示（預設 en）")
    ap.add_argument("--page-start", type=int, default=1)
    ap.add_argument("--page-end", type=int, default=10**9)
    ap.add_argument("--force-ocr", action="store_true",
                    help="即使偵測到乾淨文字層也強制走 MinerU+Azure（文字層亂碼時用）")
    ap.add_argument("--skip-tables", action="store_true",
                    help="略過 table/image/公式塊（原位留標記），只 OCR 正文。"
                         "適合範式表密集、表格內容他處已有、只需正文的書（如語法書）")
    ap.add_argument("--engine", choices=["azure", "tesseract", "surya", "trocr"], default="azure",
                    help="按塊 OCR 引擎：azure（雲端，天城體較強）／tesseract（本地免費，英文為主書）"
                         "／surya（本地 VLM，天城體較強，難頁交叉驗證）／"
                         "trocr（本地行級，帶重音吠陀天城體 → ISO 15919，專線）")
    ap.add_argument("--tessdata", default=None,
                    help="Tesseract traineddata 目錄（建議指向 tessdata_best）")
    ap.add_argument("--tess-lang", default="eng+san",
                    help="Tesseract 語言（默認 eng+san）")
    ap.add_argument("--trocr-model", default="yzk/trocr-large-printed-vedic",
                    help="TrOCR 模型 ID（默認 Vedic 重音模型）")
    ap.add_argument("--device", default=None,
                    help="torch 設備：mps（Apple Silicon）／cpu／cuda（默認自動偵測）")
    args = ap.parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    out_dir  = Path(args.out).expanduser().resolve()
    book_id  = args.book_id or pdf_path.stem
    if not pdf_path.exists():
        sys.exit(f"✗ 找不到 PDF：{pdf_path}")

    pages_dir  = out_dir / "pages"
    img_dir    = out_dir / "images"
    mineru_dir = out_dir / "mineru"
    for d in (pages_dir, img_dir):
        d.mkdir(parents=True, exist_ok=True)
    log = make_logger(out_dir / "ocr.log")

    log(f"=== {book_id} ===  PDF={pdf_path.name}")
    det = detect_born_digital(pdf_path)
    log(f"  born-digital 偵測：{det['born_digital']}  "
        f"(文字層={det['has_text_layer']}, 亂碼頁={det['garbage_pages']}/{len(det['sampled'])})")

    p_start, p_end = args.page_start, args.page_end

    if det["born_digital"] and not args.force_ocr:
        log("  → born-digital，直接抽文字層（跳過 MinerU + Azure，零成本）")
        done = extract_text_layer(pdf_path, pages_dir, log, p_start, p_end)
        write_provenance(out_dir, book_id, pdf_path, det, "born_digital", done)
        log(f"完成（文字層）：{done} 頁 → {out_dir}")
        return

    # 非 born-digital（或 --force-ocr）：強制走 MinerU → 按塊 Azure
    if args.force_ocr and det["born_digital"]:
        log("  → --force-ocr：偵測到文字層但仍走 MinerU+Azure（文字層疑似亂碼）")
    else:
        log("  → 非 born-digital：強制先做 MinerU 版面分析，再按塊送 Azure")

    middle = run_mineru(pdf_path, mineru_dir, args.lang, log)
    if middle is None:
        sys.exit("✗ MinerU 失敗，中止（不退化為整頁 OCR —— 那正是政策禁止的）")

    # 用 MinerU 輸出的 origin.pdf（座標已對齊）裁切；找不到則退回原 PDF
    origin = list(mineru_dir.glob("**/*_origin.pdf"))
    pdf_for_crop = origin[0] if origin else pdf_path
    if origin:
        log(f"  裁切基準：{origin[0].name}")

    # 按引擎建立 ocr_fn
    line_level = False
    if args.engine == "tesseract":
        tessdata = args.tessdata or str(Path(__file__).resolve().parent.parent / "tessdata_best")
        log(f"  引擎：Tesseract（lang={args.tess_lang}, tessdata={tessdata}）")
        ocr_fn = make_tesseract_ocr(out_dir / ".tess_work", tessdata, args.tess_lang, log)
        engine_tag = "tesseract"
    elif args.engine == "surya":
        log("  引擎：Surya OCR（本地 VLM，塊級）")
        ocr_fn = make_surya_ocr(args.device, log)
        engine_tag = "surya"
    elif args.engine == "trocr":
        log("  引擎：Vedic TrOCR（本地，行級，→ ISO 15919）")
        ocr_fn = make_trocr_ocr(args.trocr_model, args.device, log)
        engine_tag = "trocr"
        line_level = True
    else:
        ENDPOINT = os.environ["AZURE_DI_ENDPOINT"]
        KEY      = os.environ["AZURE_DI_KEY"]
        client   = DocumentIntelligenceClient(ENDPOINT, AzureKeyCredential(KEY))
        log("  引擎：Azure DI prebuilt-layout")
        ocr_fn = lambda img: azure_ocr_bytes(client, img, log)
        engine_tag = "azure"

    if args.skip_tables:
        log("  → --skip-tables：table/image/公式塊原位留標記，只 OCR 正文")
    delay = BLOCK_DELAY if args.engine == "azure" else 0.0  # 雲端限流；本地引擎無需
    done, ocr_blocks = block_ocr(middle, pdf_for_crop, pages_dir, img_dir,
                                 ocr_fn, log, p_start, p_end, args.skip_tables, delay,
                                 line_level=line_level)
    prose = "_prose_only" if args.skip_tables else ""
    mode = f"mineru_block_{engine_tag}{prose}"
    write_provenance(out_dir, book_id, pdf_path, det, mode, done)
    if engine_tag == "azure":
        log(f"完成（MinerU+Azure 按塊）：{done} 頁，送 OCR {ocr_blocks} 塊"
            f"（≈Azure 計費頁，估 ${ocr_blocks * 0.005:.2f}）→ {out_dir}")
    else:
        names = {"tesseract": "Tesseract", "surya": "Surya", "trocr": "Vedic-TrOCR"}
        log(f"完成（MinerU+{names.get(engine_tag, engine_tag)} 按塊）：{done} 頁，"
            f"送 OCR {ocr_blocks} 塊（本地，$0）→ {out_dir}")


if __name__ == "__main__":
    main()

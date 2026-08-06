#!/usr/bin/env python3
"""
統一 OCR 流水線。

用法：
  python3 ocr_pipeline.py --detect              # 探測所有書的 PDF 類型，不處理
  python3 ocr_pipeline.py --tier 1              # 處理 Tier 1 全部書
  python3 ocr_pipeline.py --book skt_1_5        # 處理指定書
  python3 ocr_pipeline.py --dry-run --tier 1    # 試運行，只打印計劃

三種 PDF 類型（自動判斷）：
  Type A: 生成型 PDF，Unicode 可直接抽取（pymupdf 抽文字）
  Type B: 生成型 PDF，自定義字體編碼（pymupdf 渲染圖片 → Gemini Pro 視覺）
  Type C: 掃描型 PDF（MinerU 佈局分析 → Azure 天城文 + Gemini 其餘 → 合並 → 校對）

輸出結構：
  sanskrit_research/[book_id]/
    metadata.json
    01_mineru_raw/   (Type C)
    02_ocr/          每頁 .md
    03_proofread/    Gemini 校對後
    04_final/        人工最終核查後
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import fitz  # PyMuPDF

# ── 路徑配置 ───────────────────────────────────────────────────────────────────
BOOKS_ROOT   = Path("/Users/asphodelus/Claude/ocr/01_inputs")
OUTPUT_ROOT  = Path("/Users/asphodelus/Claude/ocr/03_working")
SCRIPTS_DIR  = Path(__file__).parent

# Vertex AI 設定（使用 GCP ADC，費用走 GCP 帳單/Free Trial $288）
GCP_PROJECT  = os.environ.get("GCP_PROJECT", "gen-lang-client-0545131754")
GCP_LOCATION = os.environ.get("GCP_LOCATION", "us-central1")

_env = SCRIPTS_DIR / ".env"
if _env.exists():
    for _l in _env.read_text().splitlines():
        _l = _l.strip()
        if _l and not _l.startswith("#") and "=" in _l:
            k, v = _l.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


# ── 書目註冊表（按 Tier 組織）─────────────────────────────────────────────────
CORE = BOOKS_ROOT / "core_texts"

BOOK_REGISTRY = {
    # ── Tier 1：教學核心教材 ───────────────────────────────────────────────────
    "skt_1_5": {
        "tier": 1, "pages": 57,
        "path": CORE / "SKT_1-5 แบบเรียนภาษาสันสกฤต (บทที่ 1-5).pdf",
        "label": "Busayakul SKT บทที่ 1-5",
        "lang": ["th", "sa"],
    },
    "skt_6_10": {
        "tier": 1, "pages": 35,
        "path": CORE / "SKT_6-10 แบบเรียนภาษาสันสกฤต (บทที่ 6-10).pdf",
        "label": "Busayakul SKT บทที่ 6-10",
        "lang": ["th", "sa"],
    },
    "skt_11_15": {
        "tier": 1, "pages": 32,
        "path": CORE / "SKT_11-15 แบบเรียนภาษาสันสกฤต (บทที่ 11-15).pdf",
        "label": "Busayakul SKT บทที่ 11-15",
        "lang": ["th", "sa"],
    },
    "skt_16_20": {
        "tier": 1, "pages": 46,
        "path": CORE / "SKT_16-20 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 16-20).pdf",
        "label": "Busayakul SKT บทที่ 16-20",
        "lang": ["th", "sa"],
    },
    "skt_21_25": {
        "tier": 1, "pages": 54,
        "path": CORE / "SKT_21-25 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 21-25).pdf",
        "label": "Busayakul SKT บทที่ 21-25",
        "lang": ["th", "sa"],
    },
    "skt_26_30": {
        "tier": 1, "pages": 67,
        "path": CORE / "SKT_26-30 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 26-30).pdf",
        "label": "Busayakul SKT บทที่ 26-30",
        "lang": ["th", "sa"],
    },
    "skt_31_34": {
        "tier": 1, "pages": 48,
        "path": CORE / "SKT_31-34 แบบเรียนภาษาสันสกฤต - ศ.วิสุทธ์ (บทที่ 31-34).pdf",
        "label": "Busayakul SKT บทที่ 31-34",
        "lang": ["th", "sa"],
    },
    "bandhumetha": {
        "tier": 1, "pages": 168,
        "path": CORE / "Bandhumetha - บาลีสันสกฤตในภาษาไทย.pdf",
        "label": "Bandhumetha — บาลีสันสกฤตในภาษาไทย",
        "lang": ["th", "sa", "pi"],
    },
    "sanskrit_phuenthan": {
        "tier": 1, "pages": 374,
        "path": CORE / "สันสกฤตพื้นฐาน (มจร - Phra Thep?).pdf",
        "label": "สันสกฤตพื้นฐาน (มจร)",
        "lang": ["th", "sa"],
    },
    "prawat_wannakhadi": {
        "tier": 1, "pages": 378,
        "path": CORE / "ประวัติวรรณคดีสันสกฤต.pdf",
        "label": "ประวัติวรรณคดีสันสกฤต",
        "lang": ["th", "sa"],
    },
    # ── Tier 2：基礎語法參考 ───────────────────────────────────────────────────
    "ruppel": {
        "tier": 2,
        "path": CORE / "Ruppel - The Cambridge Introduction to Sanskrit.pdf",
        "label": "Ruppel — Cambridge Introduction to Sanskrit",
        "lang": ["en", "sa"],
    },
    "goldman": {
        "tier": 2,
        "path": CORE / "Goldman - Devavanipravesika An Introduction to Sanskrit (UC Berkeley).pdf",
        "label": "Goldman — Devavāṇīpraveśikā",
        "lang": ["en", "sa"],
    },
    "lanman": {
        "tier": 2,
        "path": CORE / "Lanman - A Sanskrit Reader (1884).pdf",
        "label": "Lanman — A Sanskrit Reader (1884)",
        "lang": ["en", "sa"],
    },
}


# ── PDF 類型探測 ───────────────────────────────────────────────────────────────
_GARBAGE_RATIO_THRESHOLD = 0.35  # 亂碼字符比例超過此值 → Type B
_MIN_CHARS_PER_PAGE      = 50    # 低於此值 → 掃描版 Type C

_PRIVATE_USE = re.compile(r'[-]')   # 私用區字符（自定義字體特征）


def _is_garbage(text: str) -> float:
    """返回私用區 + 問號字符的比例（高 → 自定義字體亂碼）"""
    if not text:
        return 0.0
    bad = len(_PRIVATE_USE.findall(text)) + text.count('�')
    return bad / len(text)


def detect_pdf_type(pdf_path: Path) -> str:
    """
    探測 PDF 類型：
      "A" — 生成型，Unicode 可直接使用
      "B" — 生成型，自定義字體編碼（亂碼）
      "C" — 掃描型（圖片）
    """
    try:
        doc = fitz.open(str(pdf_path))
        sample_pages = min(3, len(doc))
        total_chars = 0
        total_garbage = 0

        for i in range(sample_pages):
            text = doc[i].get_text()
            total_chars += len(text.strip())
            total_garbage += len(_PRIVATE_USE.findall(text)) + text.count('�')

        if sample_pages == 0 or total_chars < _MIN_CHARS_PER_PAGE * sample_pages:
            return "C"  # 掃描版，幾乎抽不出字

        ratio = total_garbage / max(total_chars, 1)
        if ratio > _GARBAGE_RATIO_THRESHOLD:
            return "B"  # 私用區字符超標 → 自定義字體
        return "A"

    except Exception as e:
        print(f"  [warn] detect_pdf_type error: {e}", flush=True)
        return "C"  # 保守判斷為掃描版


# ── 輸出目錄輔助 ───────────────────────────────────────────────────────────────
def book_output_dir(book_id: str) -> Path:
    return OUTPUT_ROOT / book_id


def layer_dir(book_id: str, layer: str) -> Path:
    d = book_output_dir(book_id) / layer
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_meta(book_id: str) -> dict:
    meta_path = book_output_dir(book_id) / "metadata.json"
    if meta_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    return {}


def save_meta(book_id: str, meta: dict):
    book_output_dir(book_id).mkdir(parents=True, exist_ok=True)
    meta_path = book_output_dir(book_id) / "metadata.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


# ── Type A：生成型 PDF，直接抽文字 ────────────────────────────────────────────
def process_type_a(book_id: str, pdf_path: Path, dry_run: bool):
    print(f"  [Type A] pymupdf 直接抽取 → Gemini Flash 校對")
    if dry_run:
        return

    out = layer_dir(book_id, "02_ocr")
    doc = fitz.open(str(pdf_path))
    for i, page in enumerate(doc):
        page_file = out / f"page_{i+1:04d}.md"
        if page_file.exists():
            continue
        text = page.get_text()
        page_file.write_text(text, encoding="utf-8")

    print(f"  Layer 02_ocr 完成，共 {len(doc)} 頁")
    # TODO: 調用 Gemini Flash 校對（復用 proofread_primer.py 邏輯）
    print(f"  [TODO] 03_proofread：調用 proofread_gemini()")


# ── Type B：生成型 PDF，自定義字體 ─────────────────────────────────────────────
def process_type_b(book_id: str, pdf_path: Path, dry_run: bool):
    print(f"  [Type B] pymupdf 渲染圖片 → Gemini 2.5 Pro 視覺辨讀")
    if dry_run:
        return

    import google.genai as genai
    from google.genai import types as gtypes

    client = genai.Client(vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION)
    out = layer_dir(book_id, "02_ocr")
    doc = fitz.open(str(pdf_path))
    total = len(doc)

    for i, page in enumerate(doc):
        page_file = out / f"page_{i+1:04d}.md"
        if page_file.exists():
            print(f"  page {i+1}/{total} — skip", flush=True)
            continue

        mat = fitz.Matrix(2.0, 2.0)  # 2× 放大，改善辨識率
        pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
        img_bytes = pix.tobytes("png")

        prompt = (
            "This is a scanned page from a Sanskrit/Pali linguistics book. "
            "Transcribe ALL text accurately using IAST for Sanskrit, preserving "
            "Devanagari script where present. Mark any unreadable word with ⟨?⟩. "
            "IMPORTANT: Do NOT preserve PDF column line breaks. "
            "Output flowing paragraphs — join mid-sentence breaks into natural prose. "
            "Preserve intentional breaks: verse lines, table rows, numbered items, headings. "
            "Output plain text only, no commentary."
        )

        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model="gemini-2.5-pro",
                    contents=[
                        gtypes.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                        prompt,
                    ],
                    config=gtypes.GenerateContentConfig(temperature=0.05),
                )
                page_file.write_text(resp.text, encoding="utf-8")
                print(f"  page {i+1}/{total} — ok", flush=True)
                break
            except Exception as e:
                if attempt < 2:
                    print(f"  page {i+1} retry ({e})", flush=True)
                    time.sleep(10)
                else:
                    page_file.write_text(f"⟨?⟩ [OCR failed: {e}]", encoding="utf-8")
                    print(f"  page {i+1} FAILED: {e}", flush=True)


# ── Type C：掃描型 PDF ─────────────────────────────────────────────────────────
def run_mineru(pdf_path: Path, output_dir: Path) -> bool:
    """調用 mineru CLI（3.x），pipeline backend 纯本地，不走在线服务。返回是否成功。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["mineru", "-p", str(pdf_path), "-o", str(output_dir), "-b", "pipeline", "-l", "en"]
    print(f"  [MinerU] {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  [MinerU] stderr: {result.stderr[:500]}", flush=True)
        return False
    return True


_DEVANAGARI = re.compile(r'[ऀ-ॿ]')


def _devanagari_density(text: str) -> float:
    if not text:
        return 0.0
    return len(_DEVANAGARI.findall(text)) / max(len(text), 1)


# ── Tesseract 免費 OCR ────────────────────────────────────────────────────────
_TESS_LANG_MAP = {
    "th": "tha", "sa": "san", "pi": "san",
    "en": "eng", "la": "lat", "de": "deu",
}
# 若 Tesseract 置信度 >= 此值且天城文 < 2% → 免費輸出可信，無需 API 呼叫
TESS_CONF_THRESHOLD = 82.0
# 若 Tesseract 置信度 >= 此值 → 頁面足夠「簡單」，只需輕量校對（無需重跑 Gemini OCR）
TESS_SIMPLE_THRESHOLD = 90.0


def _tess_langs(book_langs: list) -> str:
    langs = [_TESS_LANG_MAP.get(l, l) for l in book_langs]
    if "eng" not in langs:
        langs.append("eng")
    seen, result = set(), []
    for l in langs:
        if l not in seen:
            seen.add(l); result.append(l)
    return "+".join(result)


def run_tesseract_ocr(image_bytes: bytes, lang_str: str) -> tuple:
    """
    免費 Tesseract OCR。返回 (text, mean_confidence)。
    mean_confidence 為 0-100；返回 0 表示無可辨識文字。
    """
    import tempfile
    import pytesseract
    from PIL import Image

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(image_bytes)
        tmp = f.name
    try:
        img  = Image.open(tmp)
        text = pytesseract.image_to_string(img, lang=lang_str, config="--oem 1 --psm 3")
        data = pytesseract.image_to_data(
            img, lang=lang_str, config="--oem 1 --psm 3",
            output_type=pytesseract.Output.DICT,
        )
        confs = [c for c in data["conf"] if isinstance(c, (int, float)) and c >= 0]
        mean_conf = sum(confs) / len(confs) if confs else 0.0
        return text.strip(), mean_conf
    finally:
        os.unlink(tmp)


# ── Azure Document Intelligence ───────────────────────────────────────────────
def run_azure_ocr(image_bytes: bytes) -> str:
    """送 Azure Document Intelligence Read 模型，返回純文字。"""
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.core.credentials import AzureKeyCredential

    endpoint = os.environ.get("AZURE_DI_ENDPOINT")
    key      = os.environ.get("AZURE_DI_KEY")
    if not endpoint or not key:
        raise EnvironmentError("AZURE_DI_ENDPOINT / AZURE_DI_KEY 未設置")

    c = DocumentIntelligenceClient(endpoint, AzureKeyCredential(key))
    poller = c.begin_analyze_document("prebuilt-read", image_bytes, content_type="image/png")
    result = poller.result()
    return "\n".join(p.content for p in result.pages[0].lines)


def run_gemini_ocr(image_bytes: bytes, use_pro: bool = False) -> str:
    """送 Gemini Flash/Pro 視覺辨讀，返回純文字。費用走 Vertex AI / GCP 帳單。"""
    import google.genai as genai
    from google.genai import types as gtypes

    client = genai.Client(vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION)
    model  = "gemini-2.5-pro" if use_pro else "gemini-2.5-flash"
    prompt = (
        "Transcribe all text from this image. For Sanskrit use IAST; preserve Devanagari "
        "where present. Mark unreadable characters/words with ⟨?⟩. "
        "Do NOT preserve PDF column line breaks — output flowing paragraphs. "
        "Preserve verse lines, table rows, numbered items, and headings as separate lines. "
        "Output text only, no commentary."
    )
    resp = client.models.generate_content(
        model=model,
        contents=[
            gtypes.Part.from_bytes(data=image_bytes, mime_type="image/png"),
            prompt,
        ],
        config=gtypes.GenerateContentConfig(temperature=0.05),
    )
    return resp.text


def process_type_c(book_id: str, pdf_path: Path, dry_run: bool):
    """
    掃描型 PDF 流程：
      1. MinerU 全文 OCR + 佈局分析（若 mineru 未安裝則跳過）
      2. 逐頁圖像 → 天城文密度探測 → Azure / Gemini Pro / Gemini Flash
         - 有 MinerU 草稿：用草稿估算密度（快）
         - 無草稿：先跑 Gemini Flash，按實際輸出密度決定是否升級
      3. 合并每頁 → 02_ocr/
      4. 重排行（消除硬換行）→ 02b_reflow/
      5. Gemini 校對 → 03_proofread/（TODO）
    """
    import shutil
    print(f"  [Type C] 掃描型 PDF 流程開始", flush=True)

    ocr_dir = layer_dir(book_id, "02_ocr")

    if dry_run:
        print(f"  dry-run: 跳過實際處理", flush=True)
        return

    # ── Step 1: MinerU（可選）────────────────────────────────────────────────
    mineru_draft_text = ""
    if shutil.which("mineru"):
        mineru_dir = layer_dir(book_id, "01_mineru_raw")
        mineru_md  = list(mineru_dir.glob("**/*.md"))
        if not mineru_md:
            ok = run_mineru(pdf_path, mineru_dir)
            if ok:
                mineru_md = list(mineru_dir.glob("**/*.md"))
        if mineru_md:
            mineru_draft_text = mineru_md[0].read_text(encoding="utf-8", errors="ignore")
            print(f"  MinerU 草稿已載入（{len(mineru_draft_text)} 字符）", flush=True)
        else:
            print(f"  [warn] MinerU 執行失敗，降級為純 Gemini Vision", flush=True)
    else:
        print(f"  [info] mineru 未安裝，跳過 Step 1（直接 Gemini Vision OCR）", flush=True)

    # ── Step 2 & 3: 逐頁圖像 OCR ─────────────────────────────────────────────
    doc             = fitz.open(str(pdf_path))
    total           = len(doc)
    azure_available = bool(os.environ.get("AZURE_DI_ENDPOINT") and os.environ.get("AZURE_DI_KEY"))
    book_info       = BOOK_REGISTRY.get(book_id, {})
    tess_lang_str   = _tess_langs(book_info.get("lang", ["en"]))

    for i, page in enumerate(doc):
        page_file = ocr_dir / f"page_{i+1:04d}.md"
        if page_file.exists():
            print(f"  page {i+1}/{total} — skip", flush=True)
            continue

        mat       = fitz.Matrix(2.0, 2.0)
        pix       = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
        img_bytes = pix.tobytes("png")

        # ── Step 2a: Tesseract 免費初判 ───────────────────────────────────
        tess_text, tess_conf = run_tesseract_ocr(img_bytes, tess_lang_str)
        deva_density         = _devanagari_density(tess_text)

        # ── Step 2b: 工具選擇（分級）─────────────────────────────────────
        # 判斷優先順序：
        #   1. Tesseract 置信度高 + 幾乎無天城文 → 免費，輕量校對即可
        #   2. 天城文 > 5% + Azure 可用          → Azure（最佳天城文識別）
        #   3. 天城文 > 2%（無 Azure）            → Gemini Pro（升級）
        #   4. 其餘（Tesseract 置信度低）          → Gemini Flash（標準）
        if tess_conf >= TESS_CONF_THRESHOLD and deva_density < 0.02:
            method = "tesseract"
            is_simple = tess_conf >= TESS_SIMPLE_THRESHOLD
        elif deva_density > 0.05 and azure_available:
            method = "azure"
            is_simple = False
        elif deva_density > 0.02:
            method = "gemini-pro"
            is_simple = False
        else:
            method = "gemini-flash"
            is_simple = False

        label = {
            "tesseract":   f"Tesseract {'[simple]' if is_simple else ''}",
            "azure":       "Azure",
            "gemini-pro":  "Gemini Pro",
            "gemini-flash":"Gemini Flash",
        }[method]
        print(
            f"  page {i+1}/{total} — {label} "
            f"(conf={tess_conf:.0f} deva={deva_density:.1%})",
            flush=True,
        )

        for attempt in range(3):
            try:
                if method == "tesseract":
                    text = tess_text  # 已有結果，無需再呼叫 API
                elif method == "azure":
                    text = run_azure_ocr(img_bytes)
                elif method == "gemini-pro":
                    text = run_gemini_ocr(img_bytes, use_pro=True)
                else:
                    text = run_gemini_ocr(img_bytes, use_pro=False)

                # 保存 OCR 輸出，並附加元數據行（方便 03_proofread 選擇校對強度）
                meta_line = f"\n<!-- ocr_method={method} tess_conf={tess_conf:.0f} simple={is_simple} -->\n"
                page_file.write_text(text + meta_line, encoding="utf-8")
                break
            except Exception as e:
                if attempt < 2:
                    print(f"  page {i+1} retry ({e})", flush=True)
                    time.sleep(10)
                else:
                    page_file.write_text(f"⟨?⟩ [OCR failed: {e}]", encoding="utf-8")
                    print(f"  page {i+1} FAILED: {e}", flush=True)

    print(f"  Layer 02_ocr 完成，{total} 頁", flush=True)

    # ── Step 4: 合并所有頁並重排行（消除 PDF 硬換行）────────────────────────
    sys.path.insert(0, str(SCRIPTS_DIR))
    from reflow_text import unwrap_paragraphs

    reflow_dir  = layer_dir(book_id, "02b_reflow")
    all_pages   = sorted(ocr_dir.glob("page_*.md"))
    combined    = "\n\n---\n\n".join(p.read_text(encoding="utf-8") for p in all_pages)
    reflowed    = unwrap_paragraphs(combined)
    reflow_file = reflow_dir / "combined.md"
    reflow_file.write_text(reflowed, encoding="utf-8")
    orig_lines  = len(combined.split('\n'))
    new_lines   = len(reflowed.split('\n'))
    print(f"  Layer 02b_reflow 完成：{orig_lines} 行 → {new_lines} 行", flush=True)

    # TODO: 調用 Gemini 校對 → 03_proofread
    print(f"  [TODO] 03_proofread：調用 proofread_book(book_id)", flush=True)


# ── 主流程 ────────────────────────────────────────────────────────────────────
def process_book(book_id: str, dry_run: bool):
    info = BOOK_REGISTRY.get(book_id)
    if not info:
        print(f"[error] 書目 '{book_id}' 未找到", flush=True)
        return

    pdf_path = info["path"]
    if not pdf_path.exists():
        print(f"[error] PDF 不存在: {pdf_path}", flush=True)
        return

    print(f"\n{'='*60}", flush=True)
    print(f"書目: {info['label']}  [{book_id}]", flush=True)
    print(f"PDF:  {pdf_path.name}  ({info.get('pages', '?')} 頁)", flush=True)

    meta = load_meta(book_id)
    if "pdf_type" not in meta:
        pdf_type = detect_pdf_type(pdf_path)
        meta["pdf_type"] = pdf_type
        meta["label"]    = info["label"]
        meta["source"]   = str(pdf_path)
        if not dry_run:
            save_meta(book_id, meta)
    else:
        pdf_type = meta["pdf_type"]

    print(f"類型: Type {pdf_type}", flush=True)

    if pdf_type == "A":
        process_type_a(book_id, pdf_path, dry_run)
    elif pdf_type == "B":
        process_type_b(book_id, pdf_path, dry_run)
    else:
        process_type_c(book_id, pdf_path, dry_run)

    if not dry_run:
        meta["status"] = "ocr_done"
        save_meta(book_id, meta)


def cmd_detect():
    """只探測 PDF 類型，不處理"""
    print(f"{'書目 ID':<25} {'類型':<8} {'頁數':<8} 說明")
    print("-" * 70)
    for book_id, info in BOOK_REGISTRY.items():
        pdf_path = info["path"]
        if not pdf_path.exists():
            print(f"{book_id:<25} {'(無檔案)':<8} {info.get('pages','?'):<8}")
            continue
        meta = load_meta(book_id)
        if "pdf_type" in meta:
            t = meta["pdf_type"]
        else:
            t = detect_pdf_type(pdf_path)
            save_meta(book_id, {**meta, "pdf_type": t, "label": info["label"]})
        print(f"{book_id:<25} Type {t}   {info.get('pages','?'):<8} {info['label']}")


def main():
    parser = argparse.ArgumentParser(description="統一 OCR 流水線")
    parser.add_argument("--tier",    type=int,  help="處理指定 Tier 的所有書")
    parser.add_argument("--book",    type=str,  help="處理指定書（書目 ID）")
    parser.add_argument("--detect",  action="store_true", help="只探測類型，不處理")
    parser.add_argument("--dry-run", action="store_true", help="試運行，不寫入文件")
    args = parser.parse_args()

    if args.detect:
        cmd_detect()
        return

    if args.book:
        process_book(args.book, dry_run=args.dry_run)
        return

    if args.tier:
        books = [bid for bid, info in BOOK_REGISTRY.items() if info["tier"] == args.tier]
        if not books:
            print(f"Tier {args.tier} 沒有書目", flush=True)
            return
        print(f"Tier {args.tier}：共 {len(books)} 本書", flush=True)
        for book_id in books:
            process_book(book_id, dry_run=args.dry_run)
        return

    parser.print_help()


if __name__ == "__main__":
    main()

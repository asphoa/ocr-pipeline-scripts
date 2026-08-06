#!/usr/bin/env python3
"""PaddleOCR-VL-1.6 AI Studio 免費 API 批量調用（每模型 3000 頁/天，完整 pipeline）。

用法：
  python paddle_vl_api.py <檔案或目錄> [輸出目錄] [profile]

profile（依材料選，2026-06-13 實驗驗證的最優配置）：
  cjk   — 中文豎排古籍：完整 pipeline 解版面（默認推薦）
  deva  — 單欄天城體：關 layout 整頁模式 + temp0 + repetitionPenalty（防語言漂移幻覺）
  raw   — 最小默認（會重複/漂移幻覺，僅對照用）
不傳則默認 cjk。

Token：環境變量 PADDLEOCR_AISTUDIO_TOKEN → ~/.aistudio_token（勿硬編碼/入 git）。

材料適用性（實驗結論）：
  - 中文豎排古籍：可用（豎排順序對、印章識別、繁體 ~95%）。
  - 單欄天城體（詩/注）：僅機器初稿 ~85%、須人工校。
  - 雙欄天城體：本工具不適用（分塊漂移波斯文 / 整頁漏+印地語漂移）→ 須先切欄成單欄圖。
"""
import json
import os
import sys
import time
import glob

import requests

JOB_URL = "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"
MODEL = "PaddleOCR-VL-1.6"
EXTS = (".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")

PROFILES = {
    # 中文豎排古籍：完整 pipeline 切塊解版面+閱讀順序，繁體字準
    "cjk": {
        "useLayoutDetection": True,
        "useSealRecognition": True,
        "temperature": 0.0, "topP": 0.8, "repetitionPenalty": 1.3,
    },
    # 單欄天城體：關 layout 保語境，防 Devanagari 漂移幻覺成波斯/阿拉伯文
    "deva": {
        "useLayoutDetection": False,
        "useDocOrientationClassify": True, "useDocUnwarping": True,
        "temperature": 0.0, "topP": 0.8, "repetitionPenalty": 1.3,
        "promptLabel": "ocr",
    },
    "raw": {},
}


def get_token():
    t = os.environ.get("PADDLEOCR_AISTUDIO_TOKEN")
    if t:
        return t.strip()
    p = os.path.expanduser("~/.aistudio_token")
    if os.path.exists(p):
        return open(p, encoding="utf-8").read().strip()
    sys.exit("未找到 token：設 PADDLEOCR_AISTUDIO_TOKEN 或寫 ~/.aistudio_token")


TOKEN = get_token()
HEADERS = {"Authorization": f"bearer {TOKEN}"}


def submit(path, opt):
    if path.startswith("http"):
        h = {**HEADERS, "Content-Type": "application/json"}
        r = requests.post(JOB_URL, json={"fileUrl": path, "model": MODEL,
                                         "optionalPayload": opt}, headers=h)
    else:
        with open(path, "rb") as f:
            r = requests.post(JOB_URL, headers=HEADERS,
                              data={"model": MODEL, "optionalPayload": json.dumps(opt)},
                              files={"file": f})
    if r.status_code != 200:
        print(f"  提交失敗 {r.status_code}: {r.text[:300]}", flush=True)
        return None
    return r.json()["data"]["jobId"]


def poll(job_id):
    while True:
        r = requests.get(f"{JOB_URL}/{job_id}", headers=HEADERS)
        r.raise_for_status()
        d = r.json()["data"]
        st = d["state"]
        if st == "done":
            ep = d.get("extractProgress", {})
            print(f"  完成 {ep.get('extractedPages','?')} 頁", flush=True)
            return d["resultUrl"]["jsonUrl"]
        if st == "failed":
            print(f"  失敗：{d.get('errorMsg')}", flush=True)
            return None
        if st == "running":
            ep = d.get("extractProgress", {})
            print(f"  running {ep.get('extractedPages','?')}/{ep.get('totalPages','?')}",
                  flush=True)
        time.sleep(5)


def save_results(jsonl_url, out_dir, stem):
    resp = requests.get(jsonl_url)
    resp.raise_for_status()
    os.makedirs(out_dir, exist_ok=True)
    page = 0
    for line in resp.text.strip().split("\n"):
        if not line.strip():
            continue
        result = json.loads(line)["result"]
        for res in result["layoutParsingResults"]:
            with open(os.path.join(out_dir, f"{stem}_p{page:04d}.md"), "w",
                      encoding="utf-8") as f:
                f.write(res["markdown"]["text"])
            page += 1
    return page


def process(path, out_dir, opt):
    stem = os.path.splitext(os.path.basename(path))[0]
    print(f"→ {os.path.basename(path)}", flush=True)
    jid = submit(path, opt)
    if not jid:
        return 0
    url = poll(jid)
    if not url:
        return 0
    n = save_results(url, out_dir, stem)
    print(f"  ✓ {n} 頁 → {out_dir}", flush=True)
    return n


def main():
    if len(sys.argv) < 2:
        sys.exit("用法：python paddle_vl_api.py <檔案或目錄> [輸出目錄] [profile=cjk|deva|raw]")
    target = sys.argv[1]
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "paddle_vl_api_out"
    profile = sys.argv[3] if len(sys.argv) > 3 else "cjk"
    if profile not in PROFILES:
        sys.exit(f"未知 profile：{profile}（可選 {list(PROFILES)}）")
    opt = PROFILES[profile]
    if target.startswith("http"):
        files = [target]
    elif os.path.isdir(target):
        files = sorted(f for f in glob.glob(os.path.join(target, "*"))
                       if f.lower().endswith(EXTS))
    else:
        files = [target]
    if not files:
        sys.exit("無可處理檔案")
    print(f"共 {len(files)} 檔 → {out_dir}　profile={profile} {opt}", flush=True)
    total = 0
    for f in files:
        total += process(f, out_dir, opt)
    print(f"全部完成：{total} 頁", flush=True)


if __name__ == "__main__":
    main()

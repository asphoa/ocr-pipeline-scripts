"""
Mayrhofer Band I 校對進度初始化
建立 review_progress.json：1–865 頁全填 todo，從 anomalies.md 讀出高風險頁標 priority=high

用法：.venv/bin/python scripts/review_init.py
可重複跑——已存在的 done 條目不會被覆蓋，只重算 priority。
"""

import json
import re
import time
from pathlib import Path

ROOT       = Path.home() / "Claude/ocr/03_working/Mayrhofer_BandI"
PROGRESS   = ROOT / "review_progress.json"
ANOMALIES  = ROOT / "anomalies.md"
GEMINI_DIR = ROOT / "gemini"
TOTAL_PAGES = 865


def parse_anomaly_priority():
    """讀 anomalies.md，返回 {page_num: issue_count}"""
    if not ANOMALIES.exists():
        return {}
    text = ANOMALIES.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"### Page (\d+)（(\d+) 個異常）", text):
        out[int(m.group(1))] = int(m.group(2))
    return out


def main():
    # 讀已有進度（如果存在）
    existing = {}
    if PROGRESS.exists():
        existing = json.loads(PROGRESS.read_text(encoding="utf-8"))
        print(f"讀到 {len(existing)} 條既有進度")

    anomalies = parse_anomaly_priority()
    print(f"從 anomalies.md 讀到 {len(anomalies)} 頁高風險標記")

    # Gemini 已生成的頁清單
    gemini_pages = set()
    if GEMINI_DIR.exists():
        for f in GEMINI_DIR.glob("page_*.md"):
            try:
                gemini_pages.add(int(f.stem.split("_")[1]))
            except ValueError:
                pass

    progress = {}
    for p in range(1, TOTAL_PAGES + 1):
        key = f"page_{p:03d}"
        prev = existing.get(key, {})
        # done 狀態保留不覆蓋
        if prev.get("status") == "done":
            progress[key] = prev
            continue

        anomaly_count = anomalies.get(p, 0)
        priority = "high" if anomaly_count >= 2 else ("medium" if anomaly_count == 1 else "normal")
        gemini_ready = p in gemini_pages

        progress[key] = {
            "status": "todo",
            "gemini_ready": gemini_ready,
            "anomaly_count": anomaly_count,
            "priority": priority,
        }

    PROGRESS.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")
    high = sum(1 for v in progress.values() if v.get("priority") == "high")
    medium = sum(1 for v in progress.values() if v.get("priority") == "medium")
    done = sum(1 for v in progress.values() if v.get("status") == "done")
    ready = sum(1 for v in progress.values() if v.get("gemini_ready"))
    print(f"\n寫入 {PROGRESS}")
    print(f"  done={done}, todo={TOTAL_PAGES-done}")
    print(f"  priority: high={high}, medium={medium}, normal={TOTAL_PAGES-high-medium}")
    print(f"  Gemini 已就緒：{ready}/{TOTAL_PAGES}")


if __name__ == "__main__":
    main()

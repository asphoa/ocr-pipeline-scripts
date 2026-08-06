#!/usr/bin/env python3
"""彙總所有書的 provenance.json → PROVENANCE_INDEX.json + .md

輸出：
  ~/Claude/ocr/PROVENANCE_INDEX.json
  ~/Documents/Obsidian/Asphodelus/000_Claude/PROVENANCE_INDEX.md
"""
import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime

OCR = Path.home() / "Claude/ocr"
COMPLETED = OCR / "06_completed"
OBSIDIAN_INDEX = Path.home() / "Documents/Obsidian/Asphodelus/000_Claude/PROVENANCE_INDEX.md"
JSON_INDEX = OCR / "PROVENANCE_INDEX.json"


def main():
    books = []
    for d in sorted(COMPLETED.iterdir()):
        if not d.is_dir():
            continue
        prov_file = d / "provenance.json"
        if not prov_file.exists():
            continue
        prov = json.loads(prov_file.read_text(encoding="utf-8"))
        books.append(prov)

    if not books:
        print("✗ 沒找到 provenance.json")
        return

    # 統計
    total_cost = sum(b["totals"]["cost_estimated_usd"] for b in books)
    total_pages = sum(b["total_pages"] for b in books)

    by_engine = defaultdict(lambda: {"pages": 0, "cost": 0.0})
    by_type = defaultdict(lambda: {"books": 0, "cost": 0.0, "pages": 0})
    by_level = defaultdict(int)

    for b in books:
        by_type[b["book_type"]]["books"] += 1
        by_type[b["book_type"]]["cost"] += b["totals"]["cost_estimated_usd"]
        by_type[b["book_type"]]["pages"] += b["total_pages"]
        by_level[b.get("level", "?")] += 1
        for step in b["pipeline"]:
            engine = step.get("engine", "unknown")
            by_engine[engine]["cost"] += step.get("cost_estimated_usd") or 0
            by_engine[engine]["pages"] += step.get("pages_processed") or step.get("pages_reviewed") or 0

    # JSON
    index_json = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "total_books": len(books),
        "total_pages": total_pages,
        "total_cost_estimated_usd": round(total_cost, 2),
        "by_engine": {k: {"pages": v["pages"], "cost_usd": round(v["cost"], 2)} for k, v in by_engine.items()},
        "by_book_type": {k: {"books": v["books"], "pages": v["pages"], "cost_usd": round(v["cost"], 2)} for k, v in by_type.items()},
        "by_level": dict(by_level),
        "books": [
            {
                "name": b["book"],
                "type": b["book_type"],
                "level": b.get("level"),
                "pages": b["total_pages"],
                "cost_estimated_usd": b["totals"]["cost_estimated_usd"],
            }
            for b in books
        ],
    }
    JSON_INDEX.write_text(json.dumps(index_json, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✓ {JSON_INDEX}")

    # Markdown
    md_lines = [
        f"---",
        f"type: provenance-index",
        f"generated: {index_json['generated']}",
        f"total_books: {len(books)}",
        f"total_cost_estimated_usd: {round(total_cost, 2)}",
        f"---",
        "",
        f"# 📊 OCR Pipeline Provenance Index",
        "",
        f"> 所有成本是**估算值**（按 [`RATES.json`](../../Claude/ocr/RATES.json) × 處理頁數）。",
        f"> 實際支付額可能不同（取決於 token 使用、優惠 credit 等）。",
        f"> 詳細每本書見對應 `06_completed/<book>/provenance.json`。",
        "",
        f"## 總覽",
        "",
        f"- **書數**：{len(books)}",
        f"- **總頁數**：{total_pages:,}",
        f"- **估算總成本**：**${round(total_cost, 2)}** USD",
        "",
        f"### 按 OCR 引擎切",
        "",
        f"| 引擎 | 處理頁數 | 估算成本 |",
        f"|---|---:|---:|",
    ]
    for engine, v in sorted(by_engine.items(), key=lambda x: -x[1]["cost"]):
        md_lines.append(f"| `{engine}` | {v['pages']:,} | ${round(v['cost'], 2)} |")

    md_lines += [
        "",
        f"### 按書類型切",
        "",
        f"| 類型 | 書數 | 頁數 | 估算成本 |",
        f"|---|---:|---:|---:|",
    ]
    for typ, v in sorted(by_type.items(), key=lambda x: -x[1]["cost"]):
        md_lines.append(f"| `{typ}` | {v['books']} | {v['pages']:,} | ${round(v['cost'], 2)} |")

    md_lines += [
        "",
        f"### 按 Level 切（質量等級）",
        "",
        f"- **Level S** (終稿)：{by_level.get('S', 0)} 本",
        f"- **Level A** (anomaly review 完整)：{by_level.get('A', 0)} 本",
        f"- **Level B** (pipeline 完成，待 Opus full review)：{by_level.get('B', 0)} 本",
        "",
        f"## 全書列表（按估算成本降序）",
        "",
        f"| 書 | 類型 | Level | 頁數 | 估算成本 |",
        f"|---|---|:---:|---:|---:|",
    ]
    for b in sorted(books, key=lambda x: -x["totals"]["cost_estimated_usd"]):
        md_lines.append(
            f"| {b['book']} | `{b['book_type']}` | {b.get('level', '?')} | "
            f"{b['total_pages']:,} | ${b['totals']['cost_estimated_usd']} |"
        )

    md_lines += [
        "",
        f"## 費率參考",
        "",
        f"見 `~/Claude/ocr/RATES.json`。簡要：",
        f"- Vertex Gemini 2.5 Pro：OCR ~$0.025/頁",
        f"- Azure DI prebuilt-layout：$0.005/頁",
        f"- Opus image review：~$0.10/頁",
        f"- Opus anomaly review：~$0.05/flagged 頁",
        "",
        f"## 注意事項",
        "",
        f"1. 所有成本是**估算**，標 `cost_estimated_usd`。真實 token usage 大部分沒記錄。",
        f"2. Vertex 已於 2026-05-25 永久禁用（用戶決定）。後續 OCR 改 Azure / Opus。",
        f"3. Opus 圖像 API（Anthropic）成本是 Claude Code 工作的核心，按用戶 Max 20 月費分攤實際單頁成本不適用此估算。",
    ]

    OBSIDIAN_INDEX.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"✓ {OBSIDIAN_INDEX}")
    print()
    print(f"=== 總計 ===")
    print(f"  書數：{len(books)}")
    print(f"  頁數：{total_pages:,}")
    print(f"  估算總成本：${round(total_cost, 2)} USD")


if __name__ == "__main__":
    main()

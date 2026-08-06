#!/usr/bin/env python3
"""四源異源互校共識路由。

對每頁，讀各引擎的轉寫（Azure / dots.mocr / Qwen3-VL / Sonnet-vision），歸一化後
兩兩算相似度（collate_diff.compare）。找「互相一致」的最大簇：
  - 簇大小 >= --min-agree（默認 3）→ 共識通過，收簇內代表版（Azure 在簇內優先，
    因其 markdown 結構最好；否則取簇內 medoid）。
  - 否則 → 爭議頁，列入 Opus 裁決隊列。

產出：
  <out>/pages/page_NNNN.md     共識通過頁的代表文本（爭議頁此步不寫，待 Opus）
  <out>/consensus_report.json  每頁 status / 一致引擎 / 相似度矩陣 / 選用源
  <out>/contested.txt          爭議頁號（每行一個），供 Opus 裁決 workflow 消費

用法：
  python scripts/collate_consensus.py \
     --engines 03_ocr_raw/spoken_sanskrit/pages:azure \
               03_ocr_raw/spoken_sanskrit/engine_dots:dots \
               03_ocr_raw/spoken_sanskrit/engine_qwen:qwen \
               03_ocr_raw/spoken_sanskrit/engine_sonnet:sonnet \
     --out 05_anomaly_reviewed/spoken_sanskrit \
     --pages 1-221 --threshold 0.82 --min-agree 3
"""
import argparse, json, sys
from pathlib import Path
from itertools import combinations

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collate_diff import normalize, dice  # noqa: E402

# 收最終文本時的源優先級（結構好的在前）
PREFER = ["azure", "dots", "sonnet", "qwen"]


def parse_pages(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-"); out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def load_page(engine_dir, n):
    f = Path(engine_dir) / ("page_%04d.md" % n)
    if not f.exists():
        return None
    t = f.read_text()
    return t if t.strip() else None


def largest_cluster(names, norms, thr):
    """貪心找最大簇：兩兩相似度 >= thr 視為同簇（用連通分量近似）。"""
    idx = list(range(len(names)))
    # 鄰接
    adj = {i: set() for i in idx}
    sims = {}
    for i, j in combinations(idx, 2):
        s = dice(norms[i], norms[j])
        sims[(i, j)] = round(s, 4)
        if s >= thr:
            adj[i].add(j); adj[j].add(i)
    # 連通分量
    seen, comps = set(), []
    for i in idx:
        if i in seen:
            continue
        stack, comp = [i], []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x); comp.append(x)
            stack += [y for y in adj[x] if y not in seen]
        comps.append(comp)
    best = max(comps, key=len)
    return best, sims


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", nargs="+", required=True,
                    help="每項 'dir:name'")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--threshold", type=float, default=0.82)
    ap.add_argument("--min-agree", type=int, default=3)
    a = ap.parse_args()

    engines = []
    for e in a.engines:
        d, _, nm = e.rpartition(":")
        engines.append((nm, d))

    out = Path(a.out); (out / "pages").mkdir(parents=True, exist_ok=True)
    pages = parse_pages(a.pages)
    report, contested = {}, []
    n_consensus = n_contested = n_partial = 0

    for n in pages:
        raws, names, norms = [], [], []
        for nm, d in engines:
            t = load_page(d, n)
            if t is not None:
                raws.append(t); names.append(nm); norms.append(normalize(t))
        if len(names) < a.min_agree:
            # 源不夠，無法達成 min-agree → 直接爭議（交 Opus）
            contested.append(n)
            report[str(n)] = {"status": "contested", "reason": "sources<%d" % a.min_agree,
                              "available": names}
            n_contested += 1; continue

        cluster, sims = largest_cluster(names, norms, a.threshold)
        agree_names = [names[i] for i in cluster]
        if len(cluster) >= a.min_agree:
            # 取代表：PREFER 順序裏第一個在簇內的
            pick = None
            for p in PREFER:
                if p in agree_names:
                    pick = p; break
            pick = pick or agree_names[0]
            txt = raws[names.index(pick)]
            hdr = "<!-- page %d  consensus=%d/%d agree=%s pick=%s -->\n" % (
                n, len(cluster), len(names), "+".join(agree_names), pick)
            (out / "pages" / ("page_%04d.md" % n)).write_text(hdr + txt.strip() + "\n")
            report[str(n)] = {"status": "consensus", "agree": agree_names,
                              "pick": pick, "n_sources": len(names),
                              "sims": {f"{names[i]}~{names[j]}": s
                                       for (i, j), s in sims.items()}}
            n_consensus += 1
        else:
            contested.append(n)
            report[str(n)] = {"status": "contested", "available": names,
                              "max_cluster": agree_names,
                              "sims": {f"{names[i]}~{names[j]}": s
                                       for (i, j), s in sims.items()}}
            n_contested += 1

    (out / "consensus_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1))
    (out / "contested.txt").write_text("\n".join(str(n) for n in contested) + "\n")
    print("共識通過 %d 頁，爭議（交 Opus）%d 頁 → %s" % (n_consensus, n_contested, out))
    print("爭議頁：", contested[:40], "..." if len(contested) > 40 else "")


if __name__ == "__main__":
    main()

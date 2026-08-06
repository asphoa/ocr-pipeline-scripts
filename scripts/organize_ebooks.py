#!/usr/bin/env python3
"""
整理 690215 All E Books 集合。

步驟：
1. 把所有编号批次（All E Books, 2, 3, …26）中的重复文件移到 00_Duplicates
   （同文件名保留「编号最小的批次」中的那份）
2. 把非重复文件按主题类别移到对应文件夹
3. 空批次文件夹不动，供人工核查后删除

用法：
  python organize_ebooks.py --dry-run   # 只打印计划，不实际移动
  python organize_ebooks.py             # 执行
"""

import os
import re
import shutil
import argparse
from pathlib import Path
from collections import defaultdict

BASE = Path("/Users/asphodelus/Claude/ocr/01_inputs/Sombat/690215 All E Books-20260518T040223Z")
DUP_DIR = BASE / "00_Duplicates"

# ── 类别关键词规则（按文件名匹配，不区分大小写）──────────────────────────────
CATEGORIES = {
    "01_Sanskrit_Grammar": [
        "siddhanta kaumidi", "cambridge introduction to sanskrit", "ruppel",
        "ashtadhyayi", "unadi", "laghu siddhanta", "dhaturupa", "dhatu path",
        "dhatu rupa", "panini", "paninian", "vyakarana", "vyakara",
        "sanskrit grammar", "grammatik", "grammaire", "grammar",
        "leitfaden", "elementar", "whitney", "kaumudi",
        "ไวยากรณ์สันสกฤต", "สมาสจักร", "skt-meter", "meter",
        "chandas", "prosody", "laghu in hindi",
    ],
    "02_Sanskrit_Literature": [
        "ramayana", "ramayan", "mahabharata", "pancatantra", "meghaduta",
        "kalidasa", "vetala", "vikram", "kathasaritsagara", "dashavatara",
        "ratnavali", "karandavyuha", "buddhacarita", "buddha charita",
        "bain", "nalan", "abhijnanashakuntala", "sakuntala",
        "valmiki", "bharata", "ramakien", "วรรณคดีสันสกฤต",
        "literature sanskrit", "sanskrit literature",
        "hitopadesha", "hitopadesa", "warder", "indian literature",
        "2015.218", "2015.221", "2015.553", "2015.102",
        "ksemendra", "chanakya",
    ],
    "03_Vedic": [
        "rigveda", "rig veda", "atharvaveda", "samaveda", "yajurveda",
        "brahmana", "aranyaka", "vedic", "วรรณคดีพระเวท", "พระเวท",
        "veda ",
    ],
    "04_Pali": [
        "pali", "บาลี", "theravada", "theravadin", "dipavamsa", "mahavamsa",
        "milindapanha", "dhammapada", "abhidhamm", "visuddhimagga",
        "nettipakarana", "kaccayana", "เนตติ", "อภิธรรม", "บาฬี",
        "วุตโตทัย", "กัจจายน", "สนทนาบาลี", "สนทนาบาฬี",
        "อภิธาน", "ปริตฺต", "pali language", "pali literature",
        "geiger", "วชิรสารัตถสังคหะ", "ทีปวงศ์", "จูฬคันถวงศ์",
        "วิสุทธิมรรค", "visuddhimagga",
    ],
    "05_Buddhism": [
        "buddhism", "buddhist", "พุทธ", "buddha", "mahayana", "vajrayana",
        "tibetan", "zen", "shingon", "lotus sutra", "pure land",
        "bodhisattva", "nagarjuna", "chandrakirti", "dharmakirti",
        "vasubandhu", "dignaga", "candrakirti",
        "madhyamika", "madhyamaka", "prajnaparamita", "gandavyuha",
        "พระนาคารชุน", "พุทธธรรม", "พระพุทธรูป",
        "heart sutra", "nattier", "mara", "atisa", "bodhicharya",
        "sombat other meaning", "cetana", "nirvana",
        "ชุมนุมพระสูตรมหายาน", "พระสูตร",
    ],
    "06_Hinduism": [
        "hinduism", "hindu", "vishnu", "shiva", "brahma", "purana",
        "bhagavata", "bhagavad", "bhagavadgita", "gita", "upanishad",
        "vedanta", "shankaracharya", "ramanuja", "vaishnavism",
        "shaivism", "tantra", "agama",
        "วิษณุ", "พระวิษณุ", "ปุราณะ", "กุวลยานันทะ",
        "temple building", "hindu temple",
    ],
    "07_Indian_Philosophy": [
        "nyaya", "vaisesika", "vaisheshika", "samkhya", "yoga sutra",
        "mimamsa", "nyaya bindu", "pramana", "logic",
        "indian philosophy", "philosophy of india", "survey of indian",
        "darshana", "darshan", "sarvadarshana",
        "ปรัชญาอินเดีย", "ตรรกศาสตร์", "ตรรกบท", "ตรรกวิทยา",
        "hetubandhu", "hetuvidya", "argumentative indian",
    ],
    "08_Epigraphy": [
        "epigraph", "inscription", "จารึก",
        "khmer", "angkor", "phimai",
        "epigraphy", "paleography",
        "tibetan burmese chinese inscriptions", "bukit inscription",
        "ประชุมศิลาจารึก",
    ],
    "09_Thai_Materials": [
        "สังข์ศิลป์ไชย์", "ประวัติศาสตร์ชาติไทย",
        "ล้านนา", "ทวารวดี", "สุวรรณภูมิ", "ล้านช้าง",
        "เชียงใหม่", "ลำพูน", "อีสาน",
        "วรรณคดีไทย", "วรรณคดีลาว", "จามเทวี", "ชินกาล",
        "มจร", "มหาจุฬา", "ธรรมศาสตร์",
        "ดาราศาสตร์กับวิถีชีวิต", "ศรีธนญชัย", "ว่าน",
        "ขวัญ", "ผีลานนา", "สยาม mapped", "กำเนิดสยาม",
        "รุ่งโรจน์ ธรรม", "ชาญณรงค์", "วิเคราะห์วรรณกรรมกลอน",
        "ประวัติศาสตร์ไทย",
    ],
    "10_Indology_General": [
        "wonder that was india", "basham",
        "indian civilization", "south asia", "southeast asia",
        "อารยธรรม", "ประวัติวรรณคดีสันสกฤต",
        "nusantara", "language of the gods", "pollock",
        "argumentative indian", "myths and legends of india",
        "freedom movement", "history of india",
    ],
    "11_Jainism": [
        "jain", "jaina", "mahavira",
    ],
    "12_Linguistics": [
        "linguistics", "comparative", "indo-european", "indo european",
        "historical linguistics", "language history",
        "translation theor", "linguistic theory",
        "ภาษาศาสตร์", "genette", "paratexts",
        "language of the gods",
    ],
    "13_Dictionaries_Reference": [
        "dictionary", "encyclopedia", "encyclopaedia", "kosha",
        "lexicon", "thesaurus", "พจนานุกรม", "ศัพท์วิเคราะห์",
    ],
    "14_Misc_Admin": [
        "รายชื่อ", "course descrip", "มคอ", "google drive ของภาค",
        "einstein", "relativity",
    ],
}

# 不处理的扩展名（网页组件、图片等）
SKIP_EXT = {".js", ".css", ".php", ".png", ".jpg", ".jpeg", ".svg",
            ".ico", ".gif", ".webp", ".xml", ".gz", ".torrent",
            ".mp3", ".mht", ".html", ".htm", ".download"}


def batch_order(folder_name: str) -> int:
    """把 'All E Books', 'All E Books 2', … 转成排序用的数字"""
    m = re.search(r"(\d+)$", folder_name)
    return int(m.group(1)) if m else 1


def classify(filename: str) -> str:
    name_lower = filename.lower()
    for cat, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw.lower() in name_lower:
                return cat
    return "99_Uncategorized"


def collect_all_files(base: Path):
    """
    返回 { filename: [Path, Path, …] }，列表按 batch 编号排序。
    跳过非学术文件扩展名。
    """
    result = defaultdict(list)
    # 按 batch 编号排序文件夹
    batch_dirs = sorted(
        [d for d in base.iterdir() if d.is_dir() and d.name.startswith("690215 All E Books")],
        key=lambda d: batch_order(d.name),
    )
    for batch in batch_dirs:
        for f in batch.rglob("*"):
            if not f.is_file():
                continue
            if f.name.startswith("."):
                continue
            if f.suffix.lower() in SKIP_EXT:
                continue
            result[f.name].append(f)
    # 对每组，按 batch 编号排序
    for name in result:
        result[name].sort(key=lambda p: batch_order(p.parts[len(base.parts)]))
    return result


def main(dry_run: bool):
    print(f"Base: {BASE}")
    print(f"Dry run: {dry_run}\n")

    files = collect_all_files(BASE)

    unique_count = 0
    dup_count = 0
    move_plan = []  # (src, dst)

    for name, paths in files.items():
        keeper = paths[0]
        dups = paths[1:]

        # keeper → 按类别移到目标文件夹
        cat = classify(name)
        dest_dir = BASE / cat
        dest = dest_dir / name
        if keeper != dest:
            move_plan.append(("KEEP", keeper, dest))
        unique_count += 1

        # duplicates → 00_Duplicates
        for dup in dups:
            # 保留子文件夹结构以便追溯来源
            rel = dup.relative_to(BASE)
            dup_dest = DUP_DIR / rel
            move_plan.append(("DUP", dup, dup_dest))
            dup_count += 1

    print(f"唯一文件: {unique_count}")
    print(f"重复副本: {dup_count}")
    print()

    if dry_run:
        print("── DRY RUN：以下是移动计划（前 60 条）──")
        for tag, src, dst in move_plan[:60]:
            print(f"  [{tag}] {src.name}")
            print(f"        → {dst.relative_to(BASE)}")
        if len(move_plan) > 60:
            print(f"  … 还有 {len(move_plan) - 60} 条操作")
        return

    # ── 实际执行 ─────────────────────────────────────────────────────────────
    errors = []
    for tag, src, dst in move_plan:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                # 目标已有同名文件，在文件名上加 _dup_N
                stem, suffix = dst.stem, dst.suffix
                n = 1
                while dst.exists():
                    dst = dst.parent / f"{stem}_dup_{n}{suffix}"
                    n += 1
            shutil.move(str(src), str(dst))
        except Exception as e:
            errors.append((src, dst, e))
            print(f"  ERROR: {src.name}: {e}")

    print(f"完成。移动 {len(move_plan) - len(errors)} 个文件，失败 {len(errors)} 个。")
    if errors:
        for src, dst, e in errors:
            print(f"  FAILED: {src} → {dst}: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不移动文件")
    args = parser.parse_args()
    main(dry_run=args.dry_run)

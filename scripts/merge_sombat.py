#!/usr/bin/env python3
"""
Merge Sombat 2/ into Sombat/ and deduplicate by SHA-256.

User pre-backed-up externally (confirmed 2026-05-19) → direct rm, no safety folder.

Priority for which copy to KEEP when same hash:
  lower penalty = keep
    +100 if path contains "00_Duplicates"
    +50  if path contains "99_Uncategorized"
    +1   per path depth (prefer shallow)
    +20  if filename ends with " (1).pdf" etc. (likely duplicate marker)
"""
import hashlib
import os
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path("/Users/asphodelus/Claude/ocr/01_inputs")
SOMBAT = ROOT / "Sombat"
SOMBAT2 = ROOT / "Sombat 2"
REPORT = SOMBAT / "MERGE_REPORT.md"

# Explicit deletions per user decision
EXPLICIT_DELETE = [
    "Higher/(4) highersanskritgr00kaleuoft ([1961]).pdf",  # IA version, poor quality
]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def keep_score(path: Path) -> int:
    """Lower = prefer to keep."""
    s = str(path)
    score = 0
    if "00_Duplicates" in s:
        score += 100
    if "99_Uncategorized" in s:
        score += 50
    score += len(path.parts)  # depth
    if re.search(r"\(\d+\)\.(pdf|epub)$", path.name, re.I):
        score += 20  # filename has "(1).pdf" duplicate marker
    return score


def find_files(root: Path):
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".pdf", ".epub"):
            yield p


def main():
    log = []
    log.append(f"# Sombat Merge & Dedup Report\n")
    log.append(f"Run: 2026-05-19\n")

    # --- Phase 1: Merge Sombat 2 → Sombat ---
    log.append("## Phase 1: Merge Sombat 2 → Sombat\n")
    if SOMBAT2.exists():
        moved = 0
        renamed = []
        for src in SOMBAT2.rglob("*"):
            if not src.is_file():
                continue
            rel = src.relative_to(SOMBAT2)
            dst = SOMBAT / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                # collision — append _from_sombat2 suffix
                stem, suf = dst.stem, dst.suffix
                dst = dst.with_name(f"{stem}_from_sombat2{suf}")
                renamed.append((src, dst))
            shutil.move(str(src), str(dst))
            moved += 1
        log.append(f"- Moved {moved} files from `Sombat 2/` to `Sombat/`\n")
        if renamed:
            log.append(f"- Collisions resolved by renaming:\n")
            for s, d in renamed:
                log.append(f"  - `{s.name}` → `{d.name}`\n")
        # Remove empty Sombat 2
        try:
            for d in sorted(SOMBAT2.rglob("*"), reverse=True):
                if d.is_dir():
                    d.rmdir()
            SOMBAT2.rmdir()
            log.append("- Removed empty `Sombat 2/` directory\n")
        except OSError as e:
            log.append(f"- Could not remove Sombat 2: {e}\n")
    else:
        log.append("- `Sombat 2/` already absent — skipping merge\n")

    # --- Phase 2: Explicit deletes (user-approved) ---
    log.append("\n## Phase 2: Explicit deletions (user-approved)\n")
    for rel in EXPLICIT_DELETE:
        p = SOMBAT / rel
        if p.exists():
            size_mb = p.stat().st_size / 1024 / 1024
            p.unlink()
            log.append(f"- DELETED `{rel}` ({size_mb:.1f} MB) — IA scan, poor quality\n")
        else:
            log.append(f"- `{rel}` not found (already deleted?)\n")

    # --- Phase 3: Hash dedup ---
    log.append("\n## Phase 3: Hash-based deduplication\n")
    print("Hashing files (this takes a minute)...", flush=True)
    hash_map = defaultdict(list)
    for p in find_files(SOMBAT):
        hash_map[sha256(p)].append(p)

    deleted_count = 0
    freed_bytes = 0
    dupe_groups = 0
    log.append(f"- Unique hashes after merge: {len(hash_map)}\n")
    log.append(f"- Total files: {sum(len(v) for v in hash_map.values())}\n\n")
    log.append("### Dedup operations\n\n")
    log.append("| Kept | Deleted (count) | Size each (MB) |\n")
    log.append("|---|---|---|\n")

    for h, paths in hash_map.items():
        if len(paths) == 1:
            continue
        dupe_groups += 1
        paths_sorted = sorted(paths, key=keep_score)
        keep = paths_sorted[0]
        dupes = paths_sorted[1:]
        size_mb = keep.stat().st_size / 1024 / 1024
        log.append(
            f"| `{keep.relative_to(SOMBAT)}` | {len(dupes)} | {size_mb:.1f} |\n"
        )
        for d in dupes:
            freed_bytes += d.stat().st_size
            d.unlink()
            deleted_count += 1

    # --- Phase 4: Cleanup empty dirs ---
    log.append(f"\n## Phase 4: Remove empty directories\n")
    empties = 0
    # multiple passes since deleting deepest first may free parents
    for _ in range(5):
        for d in sorted(
            (p for p in SOMBAT.rglob("*") if p.is_dir()),
            key=lambda x: -len(x.parts),
        ):
            try:
                d.rmdir()
                empties += 1
            except OSError:
                pass
    log.append(f"- Removed {empties} empty directories\n")

    # --- Summary ---
    log.append(f"\n## Summary\n\n")
    log.append(f"| Metric | Value |\n|---|---|\n")
    log.append(f"| Duplicate groups found | {dupe_groups} |\n")
    log.append(f"| Files deleted | {deleted_count} |\n")
    log.append(f"| Space freed | {freed_bytes / 1024**3:.2f} GB |\n")

    # Final file count
    final_files = sum(1 for _ in find_files(SOMBAT))
    log.append(f"| Final unique PDF/epub files | {final_files} |\n")

    REPORT.write_text("".join(log))
    print(f"\nReport written: {REPORT}")
    print(f"Deleted {deleted_count} duplicate files, freed {freed_bytes / 1024**3:.2f} GB")
    print(f"Final unique file count: {final_files}")


if __name__ == "__main__":
    main()

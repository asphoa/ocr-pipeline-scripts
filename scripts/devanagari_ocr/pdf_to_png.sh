#!/bin/bash
# PDF → PNG（200dpi）。用法：bash pdf_to_png.sh <PDF路徑> <BOOK名>
PDF="$1"; BOOK="$2"
[ -z "$PDF" ] || [ -z "$BOOK" ] && { echo "用法：pdf_to_png.sh <PDF> <BOOK>"; exit 1; }
D="/tmp/claude-501/${BOOK}_png"
mkdir -p "$D"
pdftoppm -png -r 200 "$PDF" "$D/p"
echo "提取 $(ls "$D"/*.png 2>/dev/null | wc -l | tr -d ' ') 頁 → $D"

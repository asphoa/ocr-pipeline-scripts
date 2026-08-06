#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
泰文 OCR 第二來源 — 走 opentyphoon.ai 官方免費托管 API（typhoon-ocr 1.5），不需要本地部署/GPU。
用於 ocr-verification-pipeline Skill 泰文路由表的 Layer A 第二源。

已知限制：官方速率限制 2 req/s、20 req/min，屬「研究展示」性質免費服務，非高吞吐生產保證；
批次跑量時務必節流，不要並發炸開（見 RateLimit 類，預設抓 15 req/min 留餘裕）。

實測（260802）：長段泰文正文逐字正確；但含梵巴術語音譯的詞（如 สุญฺญตา 帶 ฺ phinthu 符號）會掉符號，
屬已知弱點，這類段落建議照路由表規則額外複核，不要單源信任。

用法:
    python typhoon_ocr_call.py <image_or_pdf_path> [--page N]
    或當函式庫: from typhoon_ocr_call import ocr
"""
import os
import sys
import time
import threading
import argparse

KEY_FILE = os.path.expanduser("~/.typhoon_key")


class RateLimiter:
    """令牌桶，預設 15 req/min（低於官方 20 req/min 上限留餘裕）。"""
    def __init__(self, rate_per_min=15):
        self.rate = rate_per_min / 60.0
        self.capacity = max(1.0, rate_per_min / 4.0)
        self.tokens = self.capacity
        self.last = time.monotonic()
        self.lock = threading.Lock()

    def acquire(self):
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
                self.last = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    return
                wait = (1 - self.tokens) / self.rate
            time.sleep(wait)


_limiter = RateLimiter()


def ocr(path, page_num=1):
    """對單一圖片/PDF頁跑 Typhoon OCR，回傳 markdown 文字。線程安全（內建節流）。"""
    os.environ.setdefault("TYPHOON_OCR_API_KEY", open(KEY_FILE).read().strip())
    from typhoon_ocr import ocr_document
    _limiter.acquire()
    return ocr_document(pdf_or_image_path=path, page_num=page_num)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--page", type=int, default=1)
    args = ap.parse_args()
    print(ocr(args.path, args.page))

#!/usr/bin/env python3
"""抓取汉典 zdic.net 各字的「基本解释 / 详细解释 / 说文解字 / 康熙字典 / 音韵方言」
原始页面，供 build_zdic_text.py 生成页面用的 zdic_text.js。

数据只抓页面内字库（gesture3d.html 的 ORACLE_GLYPHS_INLINE）里有的单字。
原始 HTML 存到 data/zdic_text/<字>.html —— 与字形源数据一样只作本地构建输入，
不纳入仓库（体积大，且 zdic 内容的再分发条款待核实）。

用法：
  python3 crawl_zdic_text.py            # 跳过已抓过的文件，可断点续抓
  python3 crawl_zdic_text.py --force    # 全部重抓

抓取细节（实测）：
  · 必须直连 https://zdic.net/hans/<URL编码（百分号后大写）> 并带 Referer；
    带 www 或百分号小写会被 nginx 403。
  · 单线程、每个请求间隔 0.5s，遇 429/403 退避重试，避免给站点添压力。
"""
import argparse
import os
import re
import subprocess
import time
import urllib.parse

base = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(base, "gesture3d.html")
OUT_DIR = os.path.join(base, "data/zdic_text")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15")


def page_chars():
    html = open(PAGE, encoding="utf-8").read()
    m = re.search(r"<script>window\.ORACLE_GLYPHS_INLINE = \[(.*?)\];</script>", html, re.S)
    if not m:
        raise SystemExit("未找到 gesture3d.html 里的 ORACLE_GLYPHS_INLINE")
    return re.findall(r"ch: '([^']+)'", m.group(1))


def fetch(ch):
    url = "https://zdic.net/hans/" + urllib.parse.quote(ch).upper()
    cmd = [
        "curl", "-sL", "--max-time", "30",
        "-A", UA,
        "-H", "Referer: https://www.zdic.net/",
        "-H", "Accept-Language: zh-CN,zh;q=0.9",
        url, "-w", "\n@@HTTP:%{http_code}@@",
    ]
    out = subprocess.run(cmd, capture_output=True).stdout
    m = re.search(rb"\n@@HTTP:(\d+)@@\s*$", out)
    code = int(m.group(1)) if m else 0
    body = out[:m.start()] if m else out
    return code, body


def valid(body):
    return b'id="jbjs"' in body or b'id="xxjs"' in body or b'<title>' in body and "汉典" in body.decode("utf-8", "ignore")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--delay", type=float, default=0.5)
    args = ap.parse_args()

    chars = page_chars()
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"字库共 {len(chars)} 字；输出目录 {os.path.relpath(OUT_DIR, base)}")
    ok = skipped = fail = 0
    failed = []
    for i, ch in enumerate(chars, 1):
        path = os.path.join(OUT_DIR, ch + ".html")
        if not args.force and os.path.isfile(path) and os.path.getsize(path) > 2000:
            skipped += 1
            continue
        body = b""
        code = 0
        for attempt in range(4):
            code, body = fetch(ch)
            if code == 200 and valid(body) and len(body) > 2000:
                break
            time.sleep(1.5 * (attempt + 1))
        if code == 200 and valid(body) and len(body) > 2000:
            with open(path, "wb") as f:
                f.write(body)
            ok += 1
        else:
            fail += 1
            failed.append((ch, code, len(body)))
            print(f"  ✘ {ch} http={code} size={len(body)}", flush=True)
        if i % 25 == 0 or i == len(chars):
            print(f"  [{i}/{len(chars)}] 新抓 {ok} · 跳过 {skipped} · 失败 {fail}", flush=True)
        time.sleep(args.delay)

    print(f"完成：新抓 {ok}，跳过 {skipped}，失败 {fail}")
    if failed:
        print("失败清单：", failed[:50])


if __name__ == "__main__":
    main()

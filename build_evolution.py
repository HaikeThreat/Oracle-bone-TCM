#!/usr/bin/env python3
"""生成字形流变数据：libs/glyph_evolution.js

数据来源（本地保存的抓取结果，未纳入仓库）：
  data/script_glyphs_zdic/  汉典 zdic.net 各书体字形（主数据源）
  data/script_glyphs/       甲骨文AI协同平台「字体流变」字形（补充 zdic 缺失的书体）

处理规则：
  · 只取页面字库（gesture3d.html 内 ORACLE_GLYPHS_INLINE）里有的 1066 个字；
  · 每个字的金文 / 篆书 / 隶书各取一个代表字形（优先 zdic，缺失时用 jgwlbq 补）；
  · 去掉 zdic 的水印浅色路径（fill 以 #f 开头）以及 jgwlbq 的非主色路径；
  · 路径坐标四舍五入到整数（400/130 画布下误差远小于显示像素），压缩体积；
  · 字形在页面上以 currentColor 填充渲染，输出为独立 JS，由甲骨厅按需加载。

用法：python3 build_evolution.py
"""
import json
import os
import re
from collections import defaultdict

base = os.path.dirname(os.path.abspath(__file__))
ZDIC_JSON = os.path.join(base, "data/script_glyphs_zdic/glyphs.json")
ZDIC_DIR = os.path.join(base, "data/script_glyphs_zdic")
JGW_JSON = os.path.join(base, "data/script_glyphs/glyphs.json")
JGW_DIR = os.path.join(base, "data/script_glyphs")
PAGE = os.path.join(base, "gesture3d.html")
OUT = os.path.join(base, "glyph_evolution.js")

SCRIPTS = [("jinwen", "金文"), ("zhuanshu", "篆书"), ("lishu", "隶书")]

NUM_RE = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
TOKEN_RE = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def round_path(d):
    """把 path d 中的小数坐标四舍五入为整数，保持路径语法合法。"""
    out = []
    prev_alpha = True
    for tok in TOKEN_RE.findall(d):
        if tok.isalpha():
            out.append(tok)
            prev_alpha = True
        else:
            v = int(round(float(tok)))
            s = str(v)
            if prev_alpha:
                out.append(s)
            else:
                out.append(" " + s)
            prev_alpha = False
    return "".join(out)


def parse_svg(path):
    """返回 (viewBox, [d, ...])。仅保留深色（字形）路径，丢弃浅色水印/透明路径。

    注意：多条路径必须各自保留为独立 <path>，不能拼成一条 —— 笔画之间方向
    相反时合并会互相抵销（如「心」隶书会只剩半笔）。
    """
    s = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r'viewBox="([^"]+)"', s)
    vb = m.group(1) if m else "0 0 400 400"
    # <style> 里的 class 填充色（jgwlbq 用）
    cls_fill = dict(re.findall(r"\.([A-Za-z0-9_-]+)\s*\{\s*fill:\s*([^;}\s]+)", s))
    keep = []
    group_fill = None
    for t in re.finditer(r"</?g\b[^>]*>|<path\b[^>]*>", s, re.S):
        seg = t.group(0)
        if seg.startswith("</g"):
            group_fill = None
            continue
        if seg.startswith("<g"):
            mf = re.search(r'fill="([^"]*)"', seg)
            group_fill = mf.group(1) if mf else None
            continue
        dm = re.search(r'\sd="([^"]+)"', seg, re.S)
        if not dm:
            continue
        fill = None
        mf = re.search(r'fill="([^"]*)"', seg)
        mc = re.search(r'class="([^"]*)"', seg)
        if mf:
            fill = mf.group(1)
        elif mc:
            for c in mc.group(1).split():
                if c in cls_fill:
                    fill = cls_fill[c]
                    break
        if fill is None:
            fill = group_fill
        if fill:
            f = fill.strip().lower()
            if f in ("none", "transparent"):
                continue
            if f.startswith("#f") or f.startswith("#e") or f.startswith("#d"):
                continue  # 浅色：汉典水印 / 辅助白底
        keep.append(round_path(dm.group(1)))
    return vb, keep


def main():
    html = open(PAGE, encoding="utf-8").read()
    m = re.search(r"<script>window\.ORACLE_GLYPHS_INLINE = \[(.*?)\];</script>", html, re.S)
    if not m:
        raise SystemExit("未找到 gesture3d.html 里的 ORACLE_GLYPHS_INLINE")
    chars = re.findall(r"ch: '([^']+)'", m.group(1))
    print(f"页面字库字数：{len(chars)}")

    zmap = defaultdict(list)
    jmap = defaultdict(list)
    if os.path.isfile(ZDIC_JSON):
        for it in json.load(open(ZDIC_JSON, encoding="utf-8"))["items"]:
            zmap[(it["ch"], it["script"])].append(it)
    if os.path.isfile(JGW_JSON):
        for it in json.load(open(JGW_JSON, encoding="utf-8"))["items"]:
            jmap[(it["ch"], it["script"])].append(it)

    data = {}
    stats = {sc: {"zdic": 0, "jgw": 0} for sc, _ in SCRIPTS}
    no_script = 0
    for ch in chars:
        row = {}
        for sc, _label in SCRIPTS:
            file = None
            src = None
            if zmap.get((ch, sc)):
                it = zmap[(ch, sc)][0]
                file = os.path.join(ZDIC_DIR, it["file"])
                src = "zdic"
            elif jmap.get((ch, sc)):
                it = jmap[(ch, sc)][0]
                file = os.path.join(JGW_DIR, it["file"])
                src = "jgw"
            if not file or not os.path.isfile(file):
                continue
            vb, ds = parse_svg(file)
            if not ds:
                continue
            row[sc] = {"v": vb, "p": ds}
            stats[sc][src] += 1
        if row:
            data[ch] = row
        else:
            no_script += 1

    js = "/* 字形流变字形数据（金文 / 篆书 / 隶书），由 build_evolution.py 生成，勿手改。\n" \
         "   来源：汉典 zdic.net 字源字形 + 甲骨文AI协同平台「字体流变」（补充）。 */\n" \
         "window.GLYPH_EVOLUTION=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
    open(OUT, "w", encoding="utf-8").write(js)
    print(f"✔ 写入 {os.path.relpath(OUT, base)}：{len(js) / 1024 / 1024:.2f} MB（{len(data)} 字）")
    for sc, label in SCRIPTS:
        print(f"  {label}：{stats[sc]['zdic'] + stats[sc]['jgw']} 字（zdic {stats[sc]['zdic']} + jgw 补 {stats[sc]['jgw']}）")
    print(f"  无任何后世书体数据的字：{no_script}")


if __name__ == "__main__":
    main()

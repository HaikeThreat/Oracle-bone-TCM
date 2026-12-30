#!/usr/bin/env python3
"""生成字形流变数据：glyph_evolution.js（仓库根目录，非 libs/）

数据来源（本地保存的抓取结果，未纳入仓库）：
  data/script_glyphs_zdic/  汉典 zdic.net 各书体字形（主数据源）
  data/script_glyphs/       甲骨文AI协同平台「字体流变」字形（补充 zdic 缺失的书体）

处理规则：
  · 只取页面字库（gesture3d.html 内 ORACLE_GLYPHS_INLINE）里有的 1066 个字；
  · 每个字的金文 / 篆书 / 隶书各取一个代表字形（优先 zdic，缺失时用 jgwlbq 补）；
  · 去掉 zdic 的水印浅色路径（fill 以 #f 开头）以及 jgwlbq 的非主色路径；
  · 路径坐标四舍五入到整数（400/130 画布下误差远小于显示像素），压缩体积；
  · 字形在页面上以 currentColor 填充渲染，输出为独立 JS，由甲骨厅按需加载；
  · 汉典部分金文是「拓片扫描矢量化」（整块拓片作底、字口镂空）：优先改选干净样本
    （jgwlbq 或汉典同字的其它样本）；两边都无干净摹本的 19 个字已离线修复为干净矢量笔画
    （repair_jinwen_rubbing.py → data/jinwen_repaired.json），直接作为普通字形输出；
    仅当修复数据缺失某字时才退回标 inv=1 由页面反相兜底。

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
REPAIRED_JSON = os.path.join(base, "data/jinwen_repaired.json")

SCRIPTS = [("jinwen", "金文"), ("zhuanshu", "篆书"), ("lishu", "隶书")]

# ── 汉典金文中的「拓片型」字形 ────────────────────────────────────────────
# 汉典部分金文 SVG 是拓片扫描矢量化：整块黑色拓片作为填充路径，字口（笔画）是镂空。
# 直接 currentColor 填充会显示成一块金色拓片、粒子也采到底块。处理：
#   · JGW_PREFER_JINWEN：jgwlbq 有干净摹本 → 改用 jgwlbq；
#   · ZDIC_ALT_JINWEN：jgwlbq 没有，但汉典同一字的其它金文样本里有干净摹本 → 改用那一件；
#   · REPAIRED_JINWEN：两边都没有干净摹本的 19 字，已由 repair_jinwen_rubbing.py 离线修复为
#     连贯、无噪点的矢量笔画（data/jinwen_repaired.json），不再标 inv；
#   · RUBBING_INVERT_JINWEN：上述字在修复数据缺失时的兜底，仍用汉典拓片标 inv=1 按字口反相。
# 名单来自逐个光栅化检查汉典金文 SVG（高覆盖率、四角贴边、多噪点孔）并人工复核。
RUBBING_JINWEN = set("囟云示奏醜丞教烕律雪磬柏问焛带竽麋熊凿玨香雀履每㦰臭吝疋冕危郭廾步丩乂豸厷亘甘")
JGW_PREFER_JINWEN = set("云丞教律雪柏雀臭步甘")
ZDIC_ALT_JINWEN = {
    "囟": "囟_33_E71B.svg",
    "示": "示_34_EF0D.svg",
    "问": "问_31_E537.svg",
    "带": "带_37_E728.svg",
    "麋": "麋_38_E14A.svg",
    "履": "履_34_F24A.svg",
    "每": "每_31_E2DB.svg",
    "冕": "冕_33_E052.svg",
    "乂": "乂_32_F355.svg",
    "厷": "厷_31_E5B7.svg",
}
RUBBING_INVERT_JINWEN = set("奏醜烕磬焛竽熊凿玨香㦰吝疋危郭廾丩豸亘")
assert RUBBING_JINWEN == JGW_PREFER_JINWEN | set(ZDIC_ALT_JINWEN) | RUBBING_INVERT_JINWEN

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

    repaired_jinwen = {}
    if os.path.isfile(REPAIRED_JSON):
        repaired_jinwen = json.load(open(REPAIRED_JSON, encoding="utf-8"))

    data = {}
    stats = {sc: {"zdic": 0, "jgw": 0} for sc, _ in SCRIPTS}
    stats["repaired_jinwen"] = 0
    no_script = 0
    for ch in chars:
        row = {}
        for sc, _label in SCRIPTS:
            if sc == "jinwen" and ch in repaired_jinwen:
                ent = repaired_jinwen[ch]
                if ent and ent.get("v") and ent.get("p"):
                    row[sc] = {"v": ent["v"], "p": list(ent["p"])}
                    stats["repaired_jinwen"] += 1
                    continue
            file = None
            src = None
            is_inv = False
            if sc == "jinwen" and ch in JGW_PREFER_JINWEN and jmap.get((ch, sc)):
                it = jmap[(ch, sc)][0]
                file = os.path.join(JGW_DIR, it["file"])
                src = "jgw"
            elif sc == "jinwen" and ch in ZDIC_ALT_JINWEN:
                want = ZDIC_ALT_JINWEN[ch]
                it = next((x for x in zmap.get((ch, sc), [])
                           if os.path.basename(x["file"]) == want), None)
                if it:
                    file = os.path.join(ZDIC_DIR, it["file"])
                    src = "zdic"
                else:
                    print(f"  ⚠ {ch} 指定的干净金文样本 {want} 不存在，退回默认样本")
            if not file and zmap.get((ch, sc)):
                it = zmap[(ch, sc)][0]
                file = os.path.join(ZDIC_DIR, it["file"])
                src = "zdic"
                if sc == "jinwen" and ch in RUBBING_INVERT_JINWEN:
                    is_inv = True
            elif not file and jmap.get((ch, sc)):
                it = jmap[(ch, sc)][0]
                file = os.path.join(JGW_DIR, it["file"])
                src = "jgw"
            if not file or not os.path.isfile(file):
                continue
            vb, ds = parse_svg(file)
            if not ds:
                continue
            entry = {"v": vb, "p": ds}
            if is_inv:
                entry["inv"] = 1
                stats["inv"] = stats.get("inv", 0) + 1
            row[sc] = entry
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
        extra = f" + 修复矢量 {stats['repaired_jinwen']}" if sc == "jinwen" and stats.get("repaired_jinwen") else ""
        print(f"  {label}：{stats[sc]['zdic'] + stats[sc]['jgw'] + (stats.get('repaired_jinwen', 0) if sc == 'jinwen' else 0)} 字"
              f"（zdic {stats[sc]['zdic']} + jgw 补 {stats[sc]['jgw']}{extra}）")
    print(f"  无任何后世书体数据的字：{no_script}")
    print(f"  拓片型金文离线修复矢量：{stats.get('repaired_jinwen', 0)} 字；仍走反相兜底：{stats.get('inv', 0)} 字")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""把 crawl_zdic_text.py 抓到的汉典页面解析成页面用的 zdic_text.js。

输入：data/zdic_text/<字>.html（本地抓取副本，不入库）
输出：zdic_text.js（window.GLYPH_ZDIC = {...}，由甲骨厅按需加载）

取用汉典页面的以下板块（均为页面公开呈现的内容）：
  · 头部字头信息：拼音 / 注音 / 部首 / 笔画 / 统一码 / 字形结构 / 字形分析
  · 基本解释（#jbjs）
  · 详细解释（#xxjs，含书证、例如；「常用词组」不收）
  · 说文解字 + 说文解字注（#swjz）
  · 康熙字典（#kxzd）
  · 音韵方言（#yyfy）
不取：国语辞典、组词、成语、笔顺/五笔/仓颉等输入法编码（与展项无关，且压缩体积）。

用法：python3 build_zdic_text.py
"""
import json
import os
import re
import sys

from lxml import html as LH

base = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(base, "data/zdic_text")
PAGE = os.path.join(base, "gesture3d.html")
OUT = os.path.join(base, "zdic_text.js")


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def by_id(doc, idv):
    try:
        return doc.get_element_by_id(idv)
    except KeyError:
        return None


def els_by_cls(root, cls):
    return [e for e in root.iter() if isinstance(e.tag, str) and cls in (e.get("class") or "").split()]


def first_cls(root, cls):
    for e in root.iter():
        if isinstance(e.tag, str) and cls in (e.get("class") or "").split():
            return e
    return None


def txt(el, skip_cls=()):
    """取元素文本：跳过指定 class 的子树（如英文释义标注 encs）。"""
    if el is None:
        return ""
    parts = []
    def walk(e):
        if isinstance(e.tag, str) and any(c in (e.get("class") or "").split() for c in skip_cls):
            if e.tail:
                parts.append(e.tail)
            return
        if e.text:
            parts.append(e.text)
        for c in e:
            walk(c)
            if c.tail:
                parts.append(c.tail)
    walk(el)
    return norm("".join(parts))


def parse_meta(doc):
    meta = {}
    for row in els_by_cls(doc, "meta-row"):
        cur = None
        for child in row:
            if not isinstance(child.tag, str):
                continue
            cls = (child.get("class") or "").split()
            if "meta-badge" in cls:
                cur = norm(child.text_content())
            elif cur is not None:
                val = norm(child.text_content())
                if val:
                    meta[cur] = (meta[cur] + " " + val).strip() if meta.get(cur) else val
    m = {}
    mapping = [("py", "拼音"), ("zy", "注音"), ("bs", "部首"), ("bw", "部外"), ("zb", "总笔画"),
               ("uni", "统一码"), ("jg", "字形结构"), ("fx", "字形分析")]
    for k, label in mapping:
        v = meta.get(label, "")
        if k == "uni":
            v = re.sub(r"^CJK\s*", "", v)
            if v and not v.startswith("U+"):
                v = "U+" + v
        if v:
            m[k] = v
    return m


def parse_jbjs(doc):
    root = by_id(doc, "sense-jbjs")
    if root is None:
        return []
    readings = els_by_cls(root, "jbjs-reading") or [root]
    out = []
    for rd in readings:
        py = txt(first_cls(rd, "jbjs-reading__py"))
        zy = txt(first_cls(rd, "jbjs-reading__zy"))
        items = []
        for li in els_by_cls(rd, "jbjs-item"):
            d = txt(first_cls(li, "jbjs-item__def"))
            e = txt(first_cls(li, "jbjs-item__eg"))
            if d or e:
                items.append([d, e] if e else [d])
        if items:
            row = {"i": items}
            if py: row["py"] = py
            if zy: row["zy"] = zy
            out.append(row)
    return out


def parse_xxjs(doc):
    root = by_id(doc, "sense-xxjs")
    if root is None:
        return []
    readings = els_by_cls(root, "xxjs-reading") or [root]
    out = []
    for rd in readings:
        py = txt(first_cls(rd, "xxjs-reading__py"))
        pos_list = []
        for sec in els_by_cls(rd, "xxjs-pos-section"):
            badge = txt(first_cls(sec, "xxjs-pos-badge"))
            items = []
            for li in els_by_cls(sec, "xxjs-item"):
                d = txt(first_cls(li, "xxjs-item__def"), skip_cls=("encs",))
                # 去掉行内英文词性/对译括注，如「同本义 [heart]」「[decayed tooth;dental caries]」
                d = re.sub(r"\s*\[[^\[\]]*[A-Za-z][^\[\]]*\]", "", d).strip()
                cites = []
                for ci in els_by_cls(li, "xxjs-citation__item"):
                    ct = txt(first_cls(ci, "xxjs-citation__text"))
                    cs = txt(first_cls(ci, "xxjs-citation__source"))
                    cn = txt(first_cls(ci, "xxjs-citation__note"))
                    if ct or cs:
                        cites.append([ct, cs, cn])
                also = txt(first_cls(li, "xxjs-also__text"))
                if d or cites or also:
                    it = {"d": d}
                    if cites: it["c"] = cites
                    if also: it["e"] = also
                    items.append(it)
            if items:
                pos_list.append({"p": badge, "i": items})
        if pos_list:
            row = {"p": pos_list}
            if py: row["py"] = py
            out.append(row)
    return out


def parse_swjz(doc):
    root = by_id(doc, "swjz")
    if root is None:
        return []
    out = []
    for blk in els_by_cls(root, "dict-ancient"):
        h = txt(first_cls(blk, "dict-sub-title"))
        ps = []
        for p in blk.iter("p"):
            t = txt(p)
            if t:
                ps.append(t)
        if h or ps:
            out.append({"h": h, "p": ps})
    return out


def parse_kxzd(doc):
    root = by_id(doc, "kxzd")
    if root is None:
        return []
    out = []
    for blk in els_by_cls(root, "dict-ancient"):
        ref_el = first_cls(blk, "dict-ancient__ref")
        ref = txt(ref_el)
        ps = []
        for p in blk.iter("p"):
            if p is ref_el:
                continue
            t = txt(p)
            if t:
                ps.append(t)
        if ref or ps:
            b = {}
            if ref: b["r"] = ref
            if ps: b["p"] = ps
            out.append(b)
    return out


def parse_yyfy(doc):
    root = by_id(doc, "yyfy")
    if root is None:
        return []
    out = []
    for r in els_by_cls(root, "phon-defs__row"):
        lab = txt(first_cls(r, "phon-defs__label"))
        val = txt(first_cls(r, "phon-defs__value"))
        if lab and val:
            out.append([lab, val])
    return out


def parse_ety(xx):
    for rd in xx:
        for pos in rd["p"]:
            for it in pos["i"]:
                d = it.get("d", "")
                if re.match(r"^[（(]", d) and re.search(r"本义|甲骨文|小篆|形声|会意|象形|指事", d) and len(d) <= 300:
                    s = d.strip()
                    if s.startswith("(") and s.endswith(")"):
                        s = s[1:-1]
                    elif s.startswith("（") and s.endswith("）"):
                        s = s[1:-1]
                    s = s.replace("本义:", "本义：").replace("本义;", "本义：")
                    return s
    return ""


def parse_page(path):
    doc = LH.parse(path).getroot()
    m = parse_meta(doc)
    jb = parse_jbjs(doc)
    xx = parse_xxjs(doc)
    sw = parse_swjz(doc)
    kx = parse_kxzd(doc)
    yy = parse_yyfy(doc)
    rec = {}
    if m: rec["m"] = m
    if jb: rec["jb"] = jb
    if xx: rec["xx"] = xx
    if sw: rec["sw"] = sw
    if kx: rec["kx"] = kx
    if yy: rec["yy"] = yy
    ety = parse_ety(xx)
    if ety: rec["ety"] = ety
    return rec


def main():
    html = open(PAGE, encoding="utf-8").read()
    mm = re.search(r"<script>window\.ORACLE_GLYPHS_INLINE = \[(.*?)\];</script>", html, re.S)
    if not mm:
        sys.exit("未找到 gesture3d.html 里的 ORACLE_GLYPHS_INLINE")
    chars = re.findall(r"ch: '([^']+)'", mm.group(1))
    files = set(os.listdir(RAW_DIR)) if os.path.isdir(RAW_DIR) else set()
    data, missing, empty = {}, [], []
    for ch in chars:
        p = os.path.join(RAW_DIR, ch + ".html")
        if not os.path.isfile(p):
            missing.append(ch)
            continue
        try:
            rec = parse_page(p)
        except Exception as e:
            print(f"  ⚠ 解析失败 {ch}: {e}")
            empty.append(ch)
            continue
        if rec:
            data[ch] = rec
        else:
            empty.append(ch)
    header = (
        "/* 汉典字书释义（基本解释 / 详细解释 / 说文解字 / 康熙字典 / 音韵方言），\n"
        "   由 build_zdic_text.py 从 crawl_zdic_text.py 抓取的 zdic.net 页面解析生成，勿手改。\n"
        "   来源：汉典 zdic.net；再分发授权待核实，以原书为准。 */\n"
    )
    js = header + "window.GLYPH_ZDIC=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
    open(OUT, "w", encoding="utf-8").write(js)
    stats = {"m": 0, "jb": 0, "xx": 0, "sw": 0, "kx": 0, "yy": 0, "ety": 0}
    for r in data.values():
        for k in stats:
            if k in r: stats[k] += 1
    print(f"✔ 写入 {os.path.relpath(OUT, base)}：{len(js) / 1024 / 1024:.2f} MB（{len(data)} 字）")
    print("  板块覆盖：", stats)
    print(f"  未抓到原页：{len(missing)} 字；解析为空：{len(empty)} 字")
    if missing:
        print("  未抓样本：", "".join(missing[:30]))


if __name__ == "__main__":
    main()

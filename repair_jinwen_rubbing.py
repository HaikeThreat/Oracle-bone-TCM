#!/usr/bin/env python3
"""修复汉典金文中「拓片作底、字口镂空」导致的反相断笔与噪点（19 字）。

背景：
  汉典部分金文 SVG 是整块拓片矢量化为深色路径、字口笔画作为内部镂空子路径。
  直接取反（gesture3d.html 的 invertRubbingData）有两个问题：
    1) 笔画镂空一旦在拓片边缘与外部连通，边缘泛洪会把整条笔画吞掉 → 断笔/只剩碎点；
    2) 拓片底上的细小孔洞被当成笔画保留，墨底侵入笔画的窄桥又把笔画冲断 → 噪点与断笔。

修复策略（离线完成，输出标准矢量路径，页面无需 inv 反相）：
  · vector 模式：用 fontTools 精确解析每条复合路径的子路径，构建嵌套包含树；
    人工核定的笔画洞子路径保留，其内部小岛按面积区分（小岛=墨底侵入造成的断点，丢弃以接通笔画；
    大岛=「口」/腹内留白等真实内孔，保留）。再经轻度形态学接笔、平滑去毛刺、剔除孤立小碎点后矢量化。
  · seal 模式（竽/磬/㦰/郭等笔画通到拓片边缘的字）：先对拓片墨底做圆盘闭运算封住边缘笔画出口，
    形成平滑实心外轮廓 R_solid，再取 R_solid & ~ink 并按面积去小噪洞、按核定序号保留连通块，
    避免硬矩形裁切留下直线切口或泛洪漏空。
  · 去毛刺与精细矢量化（两种模式共用）：圆盘开运算削掉窄颈小杈/毛刺 → 多轮「高斯模糊 + 0.5 阈值」
    水平集曲率流平滑（抹平笔画两侧凹凸鼓包与锯齿，不挪动直笔中心线）→ 在线性插值等高线
    （连续标量场 Marching Squares，消除像素阶梯）上做 RDP + 两轮 Chaikin 圆角简化，输出顺滑路径。

输出：data/jinwen_repaired.json  { ch: {"v": viewBox, "p": [path_d]} }
由 build_evolution.py 自动读取并替换对应金文条目。

依赖：fontTools、numpy、Pillow
用法：/usr/bin/python3 repair_jinwen_rubbing.py
"""
import json
import math
import os
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw
from fontTools.svgLib.path.parser import parse_path
from fontTools.pens.recordingPen import RecordingPen

BASE = os.path.dirname(os.path.abspath(__file__))
ZDIC_DIR = os.path.join(BASE, "data", "script_glyphs_zdic")
OUT_JSON = os.path.join(BASE, "data", "jinwen_repaired.json")

S = 3                 # 光栅分辨率倍数（1200×1200 处理 400×400 画布）
R_SEAL_ISTHMUS = 4    # 拓片边缘预封闭半径（单位：400 画布坐标）


# ── 19 字修复参数（全部经人工逐字光栅化核对）─────────────────────────────────
# vector: file=汉典金文 SVG 文件名，keep=保留的洞子路径 ID（组内序号:子路径序号），
#         min_island=洞内保留为内孔留白的最小面积（小于它的岛视为墨底侵入噪点而丢弃），
#         rb=圆盘闭运算接笔半径，fi=笔画内部填平的小孔面积上限（勿超过要保留的内孔），
#         ro=去毛刺开运算圆盘半径（400 画布单位，削窄颈小杈），su=曲率流平滑高斯有效 sigma（单位），
#         sit=曲率流平滑迭代轮数，hb=横向闭运算接笔半径。
# seal:   file=汉典金文 SVG 文件名，ranks=预清理后按面积降序保留的连通块序号，其余同上。
REPAIR_SPECS = {
    "奏": dict(mode="vector", file="奏_38_E4B4.svg", keep=["0:1", "0:2", "0:3"], min_island=1500,
               rb=2.5, fi=500, ro=2.8, su=2.1, sit=3),
    "醜": dict(mode="vector", file="醜_37_F645.svg", keep=["0:1", "0:2", "0:3"], min_island=1500,
               rb=2.5, fi=300, ro=1.4, su=1.4, sit=2),
    "烕": dict(mode="vector", file="烕_38_E22E.svg", keep=["0:2", "0:3"], min_island=1500,
               rb=3.0, fi=500, ro=1.5, su=1.5, sit=2),
    "磬": dict(mode="seal", file="磬_37_F771.svg", ranks=[0, 1],
               r_seal=12, min_hole=160, dil=1.8, rb=3.5, fill_in=120, ro=1.6, su=1.6, sit=2),
    "焛": dict(mode="vector", file="焛_38_E207.svg", keep=["0:1", "0:2", "0:3", "0:4", "0:5", "0:6", "0:7", "0:8"],
               min_island=2500, rb=2.5, fi=200, ro=1.4, su=1.4, sit=2),
    "竽": dict(mode="seal", file="竽_36_E2FB.svg", ranks=[0, 1, 3, 4, 5, 6],
               r_seal=12, min_hole=220, rb=3.0, fill_in=250, ro=1.4, su=1.4, sit=2),
    "熊": dict(mode="vector", file="熊_38_E1F3.svg", keep=["0:1", "0:2"], min_island=3500,
               rb=4.0, fi=3500, ro=2.0, su=1.8, sit=2),
    "凿": dict(mode="vector", file="凿_39_E534.svg", keep=["0:2", "0:3", "0:4", "0:5"], min_island=1500,
               rb=3.0, fi=400, ro=1.6, su=1.5, sit=2),
    "玨": dict(mode="vector", file="玨_35_E2E2.svg", keep=["0:3", "0:4", "0:5"], min_island=3000,
               rb=3.0, fi=400, ro=1.5, su=1.5, sit=2),
    "香": dict(mode="vector", file="香_37_E2FF.svg", keep=["0:1"], min_island=1500,
               rb=2.5, fi=200, ro=1.6, su=1.6, sit=2),
    "㦰": dict(mode="seal", file="㦰_38_F219.svg", ranks=[0, 1, 2, 3, 4],
               r_seal=14, min_hole=250, rb=4.0, fill_in=150, ro=1.4, su=1.4, sit=2),
    "吝": dict(mode="vector", file="吝_35_E6DC.svg", keep=["0:1", "0:2", "0:3"], min_island=500,
               rb=2.5, fi=250, ro=1.3, su=1.3, sit=2),
    "疋": dict(mode="vector", file="疋_35_EC1C.svg", keep=["0:1", "0:2", "0:3"], min_island=3000,
               rb=4.5, fi=600, ro=1.6, su=1.6, sit=2, vbridge=True),
    "危": dict(mode="vector", file="危_37_F768.svg", keep=["0:1"], min_island=3000,
               rb=2.5, fi=600, ro=1.4, su=1.5, sit=2),
    "郭": dict(mode="seal", file="郭_36_F407.svg", ranks=[0, 1, 2],
               r_seal=14, min_hole=300, rb=2.5, fill_in=150, ro=1.4, su=1.4, sit=2),
    "廾": dict(mode="vector", file="廾_35_EF26.svg", keep=["0:1", "0:2"], min_island=1500,
               rb=1.5, fi=0, ro=1.0, su=1.1, sit=2),
    "丩": dict(mode="vector", file="丩_35_ECDD.svg", keep=["0:1", "0:2"], min_island=1500,
               rb=3.0, fi=0, ro=1.3, su=1.3, sit=2),
    "豸": dict(mode="vector", file="豸_37_F7EF.svg", keep=["0:1", "0:2", "0:4", "0:6", "0:7"], min_island=1500,
               rb=2.5, fi=200, ro=1.4, su=1.4, sit=2, hb=5),
    "亘": dict(mode="vector", file="亘_39_E156.svg", keep=["0:1"], min_island=1500,
               rb=3.0, fi=0, ro=1.5, su=1.5, sit=2),
}


# ── SVG 子路径解析与嵌套关系（fontTools 保证与浏览器 Path2D 解析一致）──────────
def parse_subpaths(d, curve_steps=12):
    pen = RecordingPen()
    parse_path(d, pen)
    groups, cur = [], []
    for op, args in pen.value:
        if op == "moveTo" and cur:
            groups.append(cur)
            cur = []
        cur.append((op, args))
    if cur:
        groups.append(cur)

    def area(pts):
        a = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1
        return a / 2.0

    out = []
    for cmds in groups:
        poly = []
        x = y = sx = sy = 0.0
        for op, args in cmds:
            if op == "moveTo":
                x, y = args[0]
                sx, sy = x, y
                poly.append((x, y))
            elif op == "lineTo":
                x, y = args[0]
                poly.append((x, y))
            elif op == "curveTo":
                (x1, y1), (x2, y2), (nx, ny) = args
                for k in range(1, curve_steps + 1):
                    t = k / curve_steps
                    mt = 1 - t
                    poly.append((mt**3 * x + 3 * mt * mt * t * x1 + 3 * mt * t * t * x2 + t**3 * nx,
                                 mt**3 * y + 3 * mt * mt * t * y1 + 3 * mt * t * t * y2 + t**3 * ny))
                x, y = nx, ny
            elif op == "qCurveTo":
                pts = [p for p in args if p is not None]
                if pts:
                    x, y = pts[-1]
                    poly.append((x, y))
            elif op == "closePath":
                if poly and (abs(poly[-1][0] - sx) > 1e-6 or abs(poly[-1][1] - sy) > 1e-6):
                    poly.append((sx, sy))
                x, y = sx, sy
        if poly:
            out.append({"poly": poly, "area": area(poly), "abs_a": abs(area(poly))})
    return out


def is_dark_fill(fill):
    if not fill:
        return False
    f = fill.strip().lower()
    if f in ("none", "transparent"):
        return False
    if f.startswith(("#f", "#e", "#d")):
        return False
    return True


def load_dark_subpaths(svg_path):
    """读取深色（拓片）路径，支持 <g fill> 继承，跳过汉典浅色水印（#fafafb/#fcfafa）。"""
    root = ET.parse(svg_path).getroot()
    groups = []  # 每个 <path> 一组子路径

    def walk(el, inherited):
        tag = el.tag.split("}")[-1]
        f = el.get("fill", inherited)
        if tag == "path":
            d = el.get("d")
            if d and is_dark_fill(f):
                subs = parse_subpaths(d)
                if subs:
                    groups.append(subs)
        for ch in el:
            walk(ch, f)

    walk(root, None)
    flat = []
    for gi, grp in enumerate(groups):
        for si, r in enumerate(grp):
            r["id"] = f"{gi}:{si}"
            r["g"], r["s"] = gi, si
            flat.append(r)

    def point_in_poly(pt, poly):
        px, py = pt
        inside = False
        j = len(poly) - 1
        for i in range(len(poly)):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi):
                inside = not inside
            j = i
        return inside

    # 包含树：父路径 = 面积更大且包含代表点的最小面积子路径
    parent = [-1] * len(flat)
    for i, r in enumerate(flat):
        poly = r["poly"]
        ymid = (min(p[1] for p in poly) + max(p[1] for p in poly)) / 2.0
        xs = []
        for k in range(len(poly)):
            x1, y1 = poly[k]
            x2, y2 = poly[(k + 1) % len(poly)]
            if (y1 > ymid) != (y2 > ymid):
                xs.append(x1 + (ymid - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        cands = []
        if len(xs) >= 2:
            cands.append(((xs[0] + xs[-1]) / 2.0, ymid))
        cands.append(poly[0])
        cands.append((sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)))
        rp = next((c for c in cands if point_in_poly(c, poly)), poly[0])
        best, best_a = -1, float("inf")
        for j, pr in enumerate(flat):
            if i != j and pr["abs_a"] > r["abs_a"] * 1.001 and pr["abs_a"] < best_a and point_in_poly(rp, pr["poly"]):
                best, best_a = j, pr["abs_a"]
        parent[i] = best
    children = [[] for _ in flat]
    for i, p in enumerate(parent):
        if p != -1:
            children[p].append(i)
    return flat, children


# ── 光栅化与形态学（纯 numpy，圆盘/矩形核严格对称）─────────────────────────────
def render_nonzero(polys_list, size_px):
    """按 SVG nonzero 绕数规则光栅化多边形集合到布尔数组（True=墨迹）。
    每个元素 (polys) 为独立 <path> 的子路径多边形列表。"""
    im = Image.new("L", (size_px, size_px), 0)
    # 用高精度图像分别按非零规则填充：Pillow 单 path 多子路径需用 winding 规则。
    # 这里用扫描线绕数法精确计算（避免 Pillow 默认 even-odd 差异）。
    # 收集所有边（全部路径合并后用 nonzero，与 Path2D 单独 nonzero 后叠加效果一致，因墨迹为并集）
    edges = []
    for grp in polys_list:
        for poly in grp:
            pts = [((px) * S, (py) * S) for px, py in poly]
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                if y1 != y2:
                    edges.append((x1, y1, x2, y2))
    out = np.zeros((size_px, size_px), dtype=bool)
    if not edges:
        return out
    ys = sorted(set([e[1] for e in edges] + [e[3] for e in edges]))
    for py in range(size_px):
        yc = py + 0.5
        xs = []
        for x1, y1, x2, y2 in edges:
            if (y1 <= yc < y2):
                xs.append((x1 + (yc - y1) * (x2 - x1) / (y2 - y1), 1))
            elif (y2 <= yc < y1):
                xs.append((x1 + (yc - y1) * (x2 - x1) / (y2 - y1), -1))
        if not xs:
            continue
        xs.sort()
        w = 0
        prev = None
        for x, dw in xs:
            if w != 0 and prev is not None and x > prev:
                xa = max(0, int(math.ceil(prev - 0.5)))
                xb = min(size_px - 1, int(math.floor(x - 0.5)))
                if xb >= xa:
                    out[py, xa:xb + 1] = True
            w += dw
            prev = x
    return out


def _h_count(M, w):
    if w <= 0:
        return M.astype(np.int32)
    H, W = M.shape
    P = np.zeros((H, W + 2 * w + 1), dtype=np.int32)
    P[:, w:w + W] = M.astype(np.int32)
    cs = np.hstack([np.zeros((H, 1), dtype=np.int32), np.cumsum(P, axis=1, dtype=np.int32)])
    return cs[:, 2 * w + 1:2 * w + 1 + W] - cs[:, 0:W]


def dilate_disk(M, r):
    r = int(round(r))
    if r <= 0:
        return M.copy()
    offs = [(dy, int(math.floor(math.sqrt(r * r - dy * dy)))) for dy in range(-r, r + 1)]
    hdils = {dx: _h_count(M, dx) > 0 for dx in set(dx for _, dx in offs)}
    H, W = M.shape
    out = np.zeros_like(M)
    for dy, dx in offs:
        hd = hdils[dx]
        if dy == 0:
            out |= hd
        elif dy < 0:
            out[-dy:, :] |= hd[:H + dy, :]
        else:
            out[:H - dy, :] |= hd[dy:, :]
    return out


def erode_disk(M, r):
    return ~dilate_disk(~M, r)


def close_disk(M, r):
    return erode_disk(dilate_disk(M, r), r)


def open_disk(M, r):
    return dilate_disk(erode_disk(M, r), r)


def dilate_box(M, rx, ry):
    def mx1d(arr, r, axis):
        if r <= 0:
            return arr
        pad = np.pad(arr, [(r, r) if i == axis else (0, 0) for i in range(arr.ndim)], mode="constant", constant_values=False)
        return np.lib.stride_tricks.sliding_window_view(pad, 2 * r + 1, axis=axis).max(axis=-1)
    return mx1d(mx1d(M, int(ry), 0), int(rx), 1)


def close_box(M, rx, ry):
    return ~dilate_box(~dilate_box(M, rx, ry), rx, ry)


def _box_blur_axis(arr, r, axis):
    if r <= 0:
        return arr
    n = arr.shape[axis]
    pad_w = [(0, 0), (0, 0)]
    pad_w[axis] = (r, r + 1)
    P = np.pad(arr, pad_w, mode="constant")
    cs = np.concatenate([np.zeros([1 if i == axis else arr.shape[i] for i in range(arr.ndim)]), np.cumsum(P, axis=axis)], axis=axis)
    hi = [slice(None), slice(None)]
    lo = [slice(None), slice(None)]
    hi[axis] = slice(2 * r + 1, 2 * r + 1 + n)
    lo[axis] = slice(0, n)
    return (cs[tuple(hi)] - cs[tuple(lo)]) / (2 * r + 1)


def gaussian_blur(M, sigma):
    img = M.astype(np.float64)
    r = max(1, int(round(sigma * 0.85)))
    for _ in range(3):
        img = _box_blur_axis(img, r, 1)
        img = _box_blur_axis(img, r, 0)
    return img


def gauss_u(M, sigma_units):
    """按 400 画布单位指定的有效高斯 sigma 平滑（三次箱式卷积近似：r=round(sigma_units*S)，有效 sigma≈r 像素）。"""
    return gaussian_blur(M, sigma_units * S / 0.85)


def rle_components(M, connectivity=8):
    H, W = M.shape
    labels = np.zeros((H, W), dtype=np.int32)
    prev_runs = []
    parent = [0]
    next_label = 0

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for y in range(H):
        row = M[y]
        padded = np.concatenate(([False], row, [False]))
        diff = np.diff(padded.astype(np.int8))
        starts = np.where(diff == 1)[0]
        ends = np.where(diff == -1)[0]
        cur_runs = []
        p_idx = 0
        for s, e in zip(starts.tolist(), ends.tolist()):
            lab = None
            if connectivity == 4:
                while p_idx < len(prev_runs) and prev_runs[p_idx][1] <= s:
                    p_idx += 1
                j = p_idx
                while j < len(prev_runs) and prev_runs[j][0] < e:
                    pl = find(prev_runs[j][2])
                    if lab is None:
                        lab = pl
                    elif pl != find(lab):
                        parent[pl] = find(lab)
                    j += 1
            else:
                while p_idx < len(prev_runs) and prev_runs[p_idx][1] < s:
                    p_idx += 1
                j = p_idx
                while j < len(prev_runs) and prev_runs[j][0] <= e:
                    pl = find(prev_runs[j][2])
                    if lab is None:
                        lab = pl
                    elif pl != find(lab):
                        parent[pl] = find(lab)
                    j += 1
            if lab is None:
                next_label += 1
                lab = next_label
                parent.append(lab)
            labels[y, s:e] = lab
            cur_runs.append((s, e, lab))
        prev_runs = cur_runs
    counts = np.bincount(labels.ravel(), minlength=next_label + 1)
    uniq_roots = sorted(set(find(i) for i in range(1, next_label + 1)))
    old2new = np.zeros(next_label + 1, dtype=np.int32)
    for new_i, rt in enumerate(uniq_roots, start=1):
        old2new[rt] = new_i
    for old in range(1, next_label + 1):
        old2new[old] = old2new[find(old)]
    L = old2new[labels]
    sizes = np.bincount(L.ravel(), minlength=len(uniq_roots) + 1)
    return L, sizes


def fill_holes_filter(M, predicate):
    """predicate(area_px) 为真的内部封闭背景孔洞被填为前景。"""
    L, sizes = rle_components(~M, connectivity=4)
    border = set(L[0, :].tolist()) | set(L[-1, :].tolist()) | set(L[:, 0].tolist()) | set(L[:, -1].tolist())
    border.discard(0)
    out = M.copy()
    for lab in range(1, len(sizes)):
        if lab not in border and predicate(sizes[lab]):
            out[L == lab] = True
    return out


def slab_solid(ink, r_seal_u):
    c = close_disk(ink, int(round(r_seal_u * S)))
    L, sizes = rle_components(c, 4)
    mx = sizes[1:].max()
    main = np.isin(L, [i for i in range(1, len(sizes)) if sizes[i] >= 0.25 * mx])
    return fill_holes_filter(main, lambda a: True)


# ── Marching Squares + Chaikin + RDP 矢量化 ───────────────────────────────────
def marching_squares(mask):
    f = mask.astype(np.uint8)
    H, W = f.shape
    edges = {}
    ys, xs = np.nonzero(f)
    for y, x in zip(ys.tolist(), xs.tolist()):
        neighbors = [
            (y - 1, x, (x, y), (x + 1, y)),
            (y, x + 1, (x + 1, y), (x + 1, y + 1)),
            (y + 1, x, (x + 1, y + 1), (x, y + 1)),
            (y, x - 1, (x, y + 1), (x, y)),
        ]
        for ny, nx, a, b in neighbors:
            if 0 <= ny < H and 0 <= nx < W and f[ny, nx]:
                continue
            edges.setdefault(a, []).append(b)
    contours = []
    visited = set()
    for start in list(edges.keys()):
        for b0 in list(edges[start]):
            if (start, b0) in visited:
                continue
            poly = [start]
            ca, cb = start, b0
            steps = 0
            while steps < 500000:
                steps += 1
                visited.add((ca, cb))
                poly.append(cb)
                nxts = [n for n in edges.get(cb, []) if (cb, n) not in visited]
                if not nxts:
                    break
                nxt = nxts[0]
                if len(nxts) > 1:
                    dx0, dy0 = cb[0] - ca[0], cb[1] - ca[1]
                    best_dot = -10**9
                    for cand in nxts:
                        dot = (cand[0] - cb[0]) * dx0 + (cand[1] - cb[1]) * dy0
                        if dot > best_dot:
                            best_dot, nxt = dot, cand
                ca, cb = cb, nxt
                if ca == start and cb == b0:
                    break
            if len(poly) > 3:
                if poly[-1] == poly[0]:
                    poly.pop()
                contours.append([(px - 0.5, py - 0.5) for px, py in poly])
    return contours


def signed_area(pts):
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def chaikin(pts):
    out = []
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        out.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
        out.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
    return out


def rdp_closed(pts, eps):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        x0, y0 = pts[i0]
        x1, y1 = pts[i1]
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        d2 = []
        for px, py in pts[i0 + 1:i1]:
            d2.append((px - x0) ** 2 + (py - y0) ** 2 if L2 < 1e-12 else ((px - x0) * dy - (py - y0) * dx) ** 2 / L2)
        imax = max(range(len(d2)), key=lambda k: d2[k])
        if d2[imax] > eps * eps:
            idx = i0 + 1 + imax
            keep[idx] = True
            stack.append((i0, idx))
            stack.append((idx, i1))
    return [p for p, k in zip(pts, keep) if k]


def point_in_poly(pt, poly):
    px, py = pt
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def ms_float(field, level=0.5):
    """连续标量场的线性插值 Marching Squares，返回闭合多边形环（像素坐标）。
    直接在原图像素间线性插值等值点，避免二值像素追踪产生的阶梯折角。"""
    H, W = field.shape
    ys, xs = np.where(field >= level)
    if not len(ys):
        return []
    y0, y1 = max(0, int(ys.min()) - 2), min(H - 2, int(ys.max()) + 2)
    x0, x1 = max(0, int(xs.min()) - 2), min(W - 2, int(xs.max()) + 2)
    rows = field.tolist()

    adj = {}

    def link(ka, kb):
        adj.setdefault(ka, [])
        if kb not in adj[ka]:
            adj[ka].append(kb)

    for y in range(y0, y1 + 1):
        r0, r1 = rows[y], rows[y + 1]
        for x in range(x0, x1 + 1):
            v0, v1, v2, v3 = r0[x], r0[x + 1], r1[x + 1], r1[x]
            b0, b1, b2, b3 = v0 > level, v1 > level, v2 > level, v3 > level
            if b0 == b1 and b1 == b2 and b2 == b3:
                continue
            T, Rt, B, L = (0, x, y), (1, x + 1, y), (0, x, y + 1), (1, x, y)
            idx = (1 if b0 else 0) | (2 if b1 else 0) | (4 if b2 else 0) | (8 if b3 else 0)
            pairs = {
                1: [(L, T)], 2: [(T, Rt)], 3: [(L, Rt)], 4: [(Rt, B)],
                6: [(T, B)], 7: [(L, B)], 8: [(B, L)], 9: [(B, T)],
                11: [(B, Rt)], 12: [(Rt, L)], 13: [(Rt, T)], 14: [(T, L)],
            }.get(idx)
            if idx == 5:
                pairs = [(T, Rt), (B, L)] if (v0 + v1 + v2 + v3) * 0.25 > level else [(L, T), (Rt, B)]
            elif idx == 10:
                pairs = [(L, T), (Rt, B)] if (v0 + v1 + v2 + v3) * 0.25 > level else [(T, Rt), (B, L)]
            for ka, kb in pairs:
                link(ka, kb)
                link(kb, ka)

    def edge_pt(k):
        kind, gx, gy = k
        if kind == 0:
            va, vb = rows[gy][gx], rows[gy][gx + 1]
            t = 0.5 if abs(vb - va) < 1e-12 else (level - va) / (vb - va)
            return (gx + min(1.0, max(0.0, t)), gy)
        va, vb = rows[gy][gx], rows[gy + 1][gx]
        t = 0.5 if abs(vb - va) < 1e-12 else (level - va) / (vb - va)
        return (gx, gy + min(1.0, max(0.0, t)))

    visited_edges = set()
    loops = []
    for s in list(adj.keys()):
        for nb in adj[s]:
            ek = (min(s, nb), max(s, nb))
            if ek in visited_edges:
                continue
            loop_keys = [s]
            prev, cur = s, nb
            visited_edges.add(ek)
            steps = 0
            while steps < 1000000:
                steps += 1
                loop_keys.append(cur)
                nxts = [n for n in adj.get(cur, []) if n != prev and (min(cur, n), max(cur, n)) not in visited_edges]
                if not nxts:
                    break
                nxt = nxts[0]
                visited_edges.add((min(cur, nxt), max(cur, nxt)))
                prev, cur = cur, nxt
                if cur == s:
                    break
            if len(loop_keys) >= 4:
                loops.append([edge_pt(k) for k in loop_keys])
    return loops


def orient_loops(loops):
    """按包含深度交替外环/内环方向，保证 nonzero 填充时内孔正确镂空。"""
    areas = [abs(signed_area(l)) for l in loops]
    order = sorted(range(len(loops)), key=lambda i: -areas[i])
    parent = [-1] * len(loops)
    for ii in range(len(order)):
        i = order[ii]
        pt = loops[i][0]
        for jj in range(ii):
            j = order[jj]
            if point_in_poly(pt, loops[j]):
                parent[i] = j
                break
    out = []
    for i in range(len(loops)):
        depth, p = 0, parent[i]
        while p != -1:
            depth += 1
            p = parent[p]
        l = loops[i]
        a = signed_area(l)
        if (depth % 2 == 0 and a < 0) or (depth % 2 == 1 and a > 0):
            l = list(reversed(l))
        out.append(l)
    return out


def smooth_clean_mask(st, ro, su, sit, fi):
    """去毛刺开运算 + 多轮水平集曲率流平滑 + 内部小孔填平 + 剔除孤立小碎点。"""
    st = gauss_u(st, 0.8) >= 0.5
    if ro > 0:
        st = open_disk(st, ro * S)
    for _ in range(sit):
        st = gauss_u(st, su) >= 0.5
    if fi > 0:
        st = fill_holes_filter(st, lambda a: a <= fi * S * S)
    L, sz = rle_components(st, 8)
    mx = sz[1:].max() if len(sz) > 1 else 1
    keep = np.zeros(len(sz), dtype=bool)
    for i in range(1, len(sz)):
        if sz[i] >= max(80 * S * S, 0.025 * mx):
            keep[i] = True
    return keep[L]


def strokes_to_entry(st, su):
    field = gauss_u(st, su * 0.55)
    polys = []
    for c in orient_loops(ms_float(field, 0.5)):
        c = rdp_closed(c, 0.42 * S)
        if len(c) < 3:
            continue
        c = rdp_closed(chaikin(chaikin(c)), 0.18 * S)
        if len(c) < 3:
            continue
        polys.append([((x + 0.5) / S, (y + 0.5) / S) for x, y in c])
    allx = [p[0] for c in polys for p in c]
    ally = [p[1] for c in polys for p in c]
    x0, x1, y0, y1 = min(allx), max(allx), min(ally), max(ally)
    size = max(x1 - x0, y1 - y0) * 1.12
    vx, vy = (x0 + x1) / 2 - size / 2, (y0 + y1) / 2 - size / 2
    vb = f"{vx:.1f} {vy:.1f} {size:.1f} {size:.1f}"
    d = " ".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in c) + "Z" for c in polys)
    return {"v": vb, "p": [d]}


def repair_one(ch, spec):
    svg_path = os.path.join(ZDIC_DIR, "jinwen", spec["file"])
    fi = spec.get("fi", spec.get("fill_in", 0))
    if spec["mode"] == "vector":
        flat, children = load_dark_subpaths(svg_path)
        keep_set = set(spec["keep"])
        polys_list = []
        for idx, r in enumerate(flat):
            if r["id"] not in keep_set:
                continue
            grp = [r["poly"]]
            for ci in children[idx]:
                cr = flat[ci]
                if cr["abs_a"] >= spec["min_island"]:
                    grp.append(cr["poly"])
            polys_list.append(grp)
        st = render_nonzero(polys_list, 1200)
        if spec.get("rb", 0) > 0:
            st = close_disk(st, spec["rb"] * S)
        if spec.get("hb", 0):
            st = close_box(st, spec["hb"] * S, 2 * S)
        if spec.get("vbridge"):
            st = close_box(st, 2 * S, 5 * S)
    else:
        # seal 模式：直接光栅化原始深色路径为 ink
        flat, _ = load_dark_subpaths(svg_path)
        # 按原始 <path> 分组重渲染，避免跨 <path> 的负面积子路径互相抵销
        by_g = {}
        for r in flat:
            by_g.setdefault(r["g"], []).append(r["poly"])
        ink = render_nonzero(list(by_g.values()), 1200)
        R = slab_solid(ink, spec["r_seal"])
        holes = R & ~ink
        L, sz = rle_components(holes, 8)
        comps = []
        for i in range(1, len(sz)):
            if sz[i] >= spec["min_hole"] * (S * S):
                comps.append((sz[i], i))
        comps.sort(reverse=True)
        ids = [cid for rk, (_, cid) in enumerate(comps) if rk in spec["ranks"]]
        st = np.isin(L, ids)
        if spec.get("dil", 0) > 0:
            st = dilate_disk(st, spec["dil"] * S)
        if spec.get("rb", 0) > 0:
            st = close_disk(st, spec["rb"] * S)

    st = smooth_clean_mask(st, spec["ro"], spec["su"], spec["sit"], fi)
    return strokes_to_entry(st, spec["su"])


def main():
    result = {}
    for ch in "奏醜烕磬焛竽熊凿玨香㦰吝疋危郭廾丩豸亘":
        entry = repair_one(ch, REPAIR_SPECS[ch])
        result[ch] = entry
        print(f"  {ch}: viewBox={entry['v']}  d 长度 {len(entry['p'][0])} 字符")
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"✔ 已写入 {os.path.relpath(OUT_JSON, BASE)}（{os.path.getsize(OUT_JSON)/1024:.1f} KB，{len(result)} 字）")


if __name__ == "__main__":
    main()

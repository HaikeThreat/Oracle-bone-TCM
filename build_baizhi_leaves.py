#!/usr/bin/env python3
"""重构白芷 GLB 的叶片（拼接式：茎/花/根/叶鞘字节级保留，只换 leaf/vein/leafUpper/veinUpper）。

设计对照真实白芷参考照片：
  * 小叶卵状披针形、先端渐尖、基部楔形，轮廓干净标致；
  * 叶缘细小、规律、前掠的锯齿（高分辨率网格采样，避免"剪刀乱剪"的粗齿）；
  * 去除深裂（不再出现"一片像两片"的缺刻）；
  * 叶面平滑：浅 V 形中脉槽 + 轻微拱曲 + 小幅叶尖下垂，去掉高频褶皱与大扭转；
  * 三级叶轴缩短，小羽片近基着生、叶柄极短；
  * 新鲜翠绿色顶点色 + 较低粗糙度（健康微光泽），替代暗哑枯萎感。

用法: python3 build_baizhi_leaves.py [输入.glb] [输出.glb]
默认读写 libs/baizhi_model.glb。改完跑 build_model_fallback.py baizhi 同步回退包。
"""
import array
import json
import math
import os
import random
import struct
import sys
import zlib
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, 'libs', 'baizhi_model.glb')
DST = sys.argv[2] if len(sys.argv) > 2 else SRC
random.seed(20261130)

COMPS = {5126: 'f', 5125: 'I', 5123: 'H', 5121: 'B'}
NUMS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def parse_glb(path):
    buf = open(path, 'rb').read()
    off = 12
    g = bin_data = None
    while off < len(buf):
        ln, ty = struct.unpack_from('<II', buf, off)
        if ty == 0x4E4F534A:
            g = json.loads(buf[off + 8:off + 8 + ln])
        else:
            bin_data = buf[off + 8:off + 8 + ln]
        off += 8 + ln
    return g, bin_data


def accessor(g, bin_data, i):
    a = g['accessors'][i]
    bv = g['bufferViews'][a['bufferView']]
    s = (bv.get('byteOffset', 0)) + a.get('byteOffset', 0)
    n = a['count'] * NUMS[a['type']]
    ar = array.array(COMPS[a['componentType']])
    ar.frombytes(bin_data[s:s + n * ar.itemsize])
    return ar


def mesh_arrays(g, bin_data, mi):
    p = g['meshes'][mi]['primitives'][0]
    out = {}
    for name, ai in p['attributes'].items():
        a = g['accessors'][ai]
        out[name] = (accessor(g, bin_data, ai), a['componentType'], a['type'], a.get('min'), a.get('max'))
    idx = accessor(g, bin_data, p['indices'])
    out['indices'] = (idx, g['accessors'][p['indices']]['componentType'], 'SCALAR', None, None)
    return out


def positions(arrs):
    a = arrs['POSITION'][0]
    return list(zip(a[0::3], a[1::3], a[2::3]))


def components(pos, idx):
    parent = list(range(len(pos)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for t in range(0, len(idx), 3):
        r0, r1, r2 = find(idx[t]), find(idx[t + 1]), find(idx[t + 2])
        if r1 != r0:
            parent[r1] = r0
        if r2 != r0:
            parent[r2] = r0
    comp = defaultdict(list)
    for i in range(len(pos)):
        comp[find(i)].append(i)
    return list(comp.values())


# ── 向量 / 几何 ─────────────────────────────────────────────────────────────
def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    return math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)


def unit(a):
    L = norm(a) or 1.0
    return (a[0] / L, a[1] / L, a[2] / L)


def jitter(c, amt):
    return tuple(min(1.0, max(0.0, v + random.uniform(-amt, amt))) for v in c)


class Builder:
    def __init__(self):
        self.pos = []
        self.col = []
        self.idx = []

    def vert(self, p, c):
        self.pos.extend(p)
        self.col.extend(c)
        return len(self.pos) // 3 - 1

    def tri(self, a, b, c):
        self.idx.extend((a, b, c))

    def tube(self, p0, p1, r0, r1, c, sides=6):
        ax = sub(p1, p0)
        L = norm(ax)
        if L < 1e-9:
            return
        ax = scale(ax, 1 / L)
        u = cross(ax, (0, 1, 0))
        if norm(u) < 1e-6:
            u = cross(ax, (1, 0, 0))
        u = unit(u)
        v = cross(ax, u)
        rings = []
        for t, r in ((0, r0), (1, r1)):
            base = lerp(p0, p1, t)
            ring = []
            for k in range(sides):
                a = k / sides * math.tau
                ring.append(self.vert(add(base, add(scale(u, math.cos(a) * r), scale(v, math.sin(a) * r))), c))
            rings.append(ring)
        for k in range(sides):
            k2 = (k + 1) % sides
            self.tri(rings[0][k], rings[0][k2], rings[1][k2])
            self.tri(rings[0][k], rings[1][k2], rings[1][k])

    def cap(self, ring, c):
        c = tuple(c)
        ctr = [0.0, 0.0, 0.0]
        for i in ring:
            for k in range(3):
                ctr[k] += self.pos[i * 3 + k]
        ctr = tuple(v / len(ring) for v in ctr)
        ci = self.vert(ctr, c)
        for k in range(len(ring)):
            self.tri(ci, ring[k], ring[(k + 1) % len(ring)])

    def tube_path(self, pts, r0, r1, c, sides=6, start_ring=None):
        n = len(pts)
        if n < 2:
            return []
        if start_ring:
            sides = len(start_ring)
            ctr = [sum(self.pos[i * 3 + k] for i in start_ring) / sides for k in range(3)]
            r0 = sum(math.dist(self.pos[i * 3:i * 3 + 3], ctr) for i in start_ring) / sides
            u = unit(sub(self.pos[start_ring[0] * 3:start_ring[0] * 3 + 3], ctr))
        rings = []
        for i, p in enumerate(pts):
            if i == 0 and start_ring:
                rings.append(list(start_ring))
                continue
            r = r0 + (r1 - r0) * (i / (n - 1))
            tang = unit(sub(pts[min(i + 1, n - 1)], pts[max(i - 1, 0)]))
            if start_ring:
                u = unit(sub(u, scale(tang, sum(a * b for a, b in zip(u, tang)))))
            else:
                u = cross(tang, (0, 1, 0))
                if norm(u) < 1e-6:
                    u = cross(tang, (1, 0, 0))
                u = unit(u)
            v = cross(tang, u)
            ring = []
            for k in range(sides):
                a = k / sides * math.tau
                ring.append(self.vert(add(p, add(scale(u, math.cos(a) * r), scale(v, math.sin(a) * r))), c))
            rings.append(ring)
        for i in range(n - 1):
            for k in range(sides):
                k2 = (k + 1) % sides
                self.tri(rings[i][k], rings[i][k2], rings[i + 1][k2])
                self.tri(rings[i][k], rings[i + 1][k2], rings[i + 1][k])
        return rings

    def finalize(self):
        n = len(self.pos) // 3
        nrm = [0.0] * (n * 3)
        P = self.pos
        for t in range(0, len(self.idx), 3):
            a, b, c = self.idx[t] * 3, self.idx[t + 1] * 3, self.idx[t + 2] * 3
            e1 = (P[b] - P[a], P[b + 1] - P[a + 1], P[b + 2] - P[a + 2])
            e2 = (P[c] - P[a], P[c + 1] - P[a + 1], P[c + 2] - P[a + 2])
            nx = e1[1] * e2[2] - e1[2] * e2[1]
            ny = e1[2] * e2[0] - e1[0] * e2[2]
            nz = e1[0] * e2[1] - e1[1] * e2[0]
            for k in (a, b, c):
                nrm[k] += nx
                nrm[k + 1] += ny
                nrm[k + 2] += nz
        for i in range(n):
            k = i * 3
            L = math.sqrt(nrm[k] ** 2 + nrm[k + 1] ** 2 + nrm[k + 2] ** 2) or 1.0
            nrm[k] /= L
            nrm[k + 1] /= L
            nrm[k + 2] /= L
        return nrm


def roll_vec(v, u, ang):
    c, s = math.cos(ang), math.sin(ang)
    d = sum(a * b for a, b in zip(u, v))
    return unit(add(add(scale(v, c), scale(cross(u, v), s)), scale(u, d * (1 - c))))


SAG_K = 0.16


def sag_pts(A, B, load, segs=6):
    d = sub(B, A)
    L = norm(d)
    if L < 1e-9:
        return [A, B]
    u = scale(d, 1 / L)
    horiz = math.sqrt(max(0.0, 1 - u[1] * u[1]))
    sag = SAG_K * load * horiz * L * random.uniform(0.7, 1.3)
    return [add(add(A, scale(d, i / segs)), (0, -sag * (i / segs) ** 2, 0))
            for i in range(segs + 1)]


def curve_sample(pts, t):
    n = len(pts) - 1
    x = min(max(t, 0.0), 1.0) * n
    i = int(x)
    if i >= n:
        return pts[n]
    return lerp(pts[i], pts[i + 1], x - i)


# ── 新鲜叶色（线性空间）─────────────────────────────────────────────────────
COL_LEAF = (0.072, 0.220, 0.048)
COL_LEAF_LIGHT = (0.140, 0.325, 0.095)
COL_LEAF_TIP = (0.118, 0.295, 0.075)
COL_LEAF_YOUNG = (0.100, 0.258, 0.052)
COL_VEIN = (0.270, 0.400, 0.155)
COL_PETIOLE = (0.095, 0.248, 0.068)


def leaflet(blade, vein, base, u, up, L, W, col, fine=False):
    """卵状披针形小叶：干净轮廓 + 细小规律前掠锯齿 + 平滑叶面 + 浅中脉槽。"""
    u = unit(u)
    w0 = unit(cross(up, u))
    n0 = unit(cross(u, w0))
    phase = random.uniform(0, math.tau)
    twist = random.uniform(-0.10, 0.10)
    nteeth = max(12, int(round(L * 62)))
    amp = 0.05

    def surf(t, s):
        tc = min(max(t, 0.001), 0.999)
        wp = math.sin(math.pi * tc ** 0.78) ** 0.9
        f = (t * nteeth + phase) % 1
        saw = f / 0.7 if f < 0.7 else 1 - (f - 0.7) / 0.3
        half = W * 0.5 * wp * (1 + amp * abs(s) ** 1.5 * (saw - 0.5))
        ang = twist * t
        ca, sa = math.cos(ang), math.sin(ang)
        w = add(scale(w0, ca), scale(n0, sa))
        n = add(scale(n0, ca), scale(w0, -sa))
        p = add(base, add(scale(u, L * t), scale(w, half * s)))
        p = add(p, scale(n, W * 0.075 * s * s * wp + W * 0.012 * math.sin(t * 2.6 + phase) * s))
        return add(p, (0, L * 0.045 * math.sin(math.pi * t) - L * 0.12 * t * t, 0))

    NU = min(132, max(40, int(L * 200)))
    NV = 10
    grid = []
    for i in range(NU + 1):
        t = i / NU
        row = []
        for j in range(NV + 1):
            s = j / NV * 2 - 1
            mid = max(0.0, 1 - abs(s) / 0.16)
            c = lerp(col, COL_LEAF_LIGHT, mid * 0.55)
            c = lerp(c, COL_LEAF_TIP, 0.22 * t * t)
            mottle = 0.005 * math.sin(t * 7 + phase) * math.sin(s * 3 + phase * 1.3)
            c = jitter(c, 0.007)
            c = tuple(min(1.0, max(0.0, v + mottle)) for v in c)
            row.append(blade.vert(surf(t, s), c))
        grid.append(row)
    for i in range(NU):
        for j in range(NV):
            blade.tri(grid[i][j], grid[i][j + 1], grid[i + 1][j + 1])
            blade.tri(grid[i][j], grid[i + 1][j + 1], grid[i + 1][j])

    def nrm(t):
        ang = twist * t
        return add(scale(n0, math.cos(ang)), scale(w0, -math.sin(ang)))

    nseg = 6
    pts = [add(surf(i / nseg, 0), scale(nrm(i / nseg), 0.0014)) for i in range(nseg + 1)]
    for a, b2 in zip(pts, pts[1:]):
        vein.tube(a, b2, 0.0026, 0.0020, jitter(COL_VEIN, 0.02), sides=4)
    lat = (0.20, 0.36, 0.52, 0.68, 0.82) if fine else (0.16, 0.30, 0.44, 0.58, 0.72, 0.85)
    for t in lat:
        for s in (-0.90, 0.90):
            nk = 5
            vp = [add(surf(t + 0.12 * k / (nk - 1), s * k / (nk - 1)),
                      scale(nrm(t + 0.12 * k / (nk - 1)), -0.0011))
                  for k in range(nk)]
            for a, b2 in zip(vp, vp[1:]):
                vein.tube(a, b2, 0.0012, 0.0008, jitter(COL_VEIN, 0.02), sides=3)


def divided_leaflet(blade, vein, pet, base, ld, L, W, start_ring=None, simple=False, col=None):
    """短三级叶轴 + 近基着生的小羽片（叶柄极短）+ 较大的顶生小羽片。"""
    col = col or COL_LEAF
    ld = unit(ld)
    w = unit(cross((0, 1, 0), ld))
    if norm(w) < 1e-5:
        w = (1, 0, 0)
    if simple:
        bd = unit(add(ld, (0, random.uniform(-0.20, 0.30), 0)))
        leaflet(blade, vein, base, bd, roll_vec((0, 1, 0), bd, random.uniform(-0.6, 0.6)),
                L * 0.95, W * 1.30, jitter(col, 0.010), fine=False)
        return
    R = add(base, scale(ld, L * 0.5))
    sub_pts = sag_pts(base, R, 0.4)
    sub_rings = pet.tube_path(sub_pts, 0.0032, 0.0022, jitter(COL_PETIOLE, 0.02), sides=4,
                              start_ring=start_ring)
    pet.cap(sub_rings[-1], COL_PETIOLE)
    Rc = sub_pts[-1]
    for t in (0.30,):
        for side in (-1, 1):
            bse = add(curve_sample(sub_pts, t), scale(w, side * 0.003))
            pd = unit(add(scale(ld, 0.50), add(scale(w, side * 0.85),
                                               (0, random.uniform(-0.25, 0.35), 0))))
            tip = add(bse, scale(pd, 0.008))
            pet.tube(bse, tip, 0.0018, 0.0014, jitter(COL_PETIOLE, 0.02), sides=3)
            plen = W * 1.55 * (1 - 0.10 * t)
            leaflet(blade, vein, tip, pd, roll_vec((0, 1, 0), pd, random.uniform(-0.7, 0.7)),
                    plen, plen * 0.52, jitter(col, 0.010), fine=(plen < 0.20))
    pd = unit(add(ld, (0, random.uniform(-0.22, 0.35), 0)))
    leaflet(blade, vein, Rc, pd, roll_vec((0, 1, 0), pd, random.uniform(-0.6, 0.6)),
            W * 1.95, W * 0.62, jitter(col, 0.010), fine=False)


def compound_leaf(blade, vein, pet, node, az, size, rs, stemk=1.0,
                  el=None, lenk=1.0, npairs=4, col=None):
    col = col or COL_LEAF
    if el is None:
        el = random.uniform(8, 40)
    el = math.radians(el)
    d = (math.cos(el) * math.cos(az), math.sin(el), math.cos(el) * math.sin(az))
    P0 = add(node, scale(d, rs * 0.2))
    P1 = add(P0, add(scale(d, 0.18 * size * stemk * lenk), (0, -0.01 * size, 0)))
    pet_pts = sag_pts(P0, P1, 1.5)
    pet_rings = pet.tube_path(pet_pts, 0.016 * size, 0.011 * size, jitter(COL_PETIOLE, 0.02))
    P1c = pet_pts[-1]
    dr = unit(add(d, (0, -0.02, 0)))
    R1 = add(P1c, scale(dr, 0.26 * size * stemk * lenk))
    rach_pts = sag_pts(P1c, R1, 1.2)
    rach_rings = pet.tube_path(rach_pts, 0.011 * size, 0.005 * size, jitter(COL_PETIOLE, 0.02),
                               start_ring=pet_rings[-1])
    R1c = rach_pts[-1]
    lat = unit(cross((0, 1, 0), dr))
    simple_ids = set(random.sample(range(npairs * 2 + 1), 2)) if npairs >= 3 else set()
    for i in range(npairs):
        t = 0.08 + 0.82 * i / max(1, npairs - 1)
        for side in (-1, 1):
            jy = random.uniform(-0.02, 0.02) * size
            ta = unit(sub(curve_sample(rach_pts, min(1.0, t + 0.02)),
                          curve_sample(rach_pts, max(0.0, t - 0.02))))
            bse = add(curve_sample(rach_pts, t), scale(ta, jy))
            ld = unit(add(scale(dr, 0.50), add(scale(lat, side * 0.87),
                                               (0, random.uniform(-0.30, 0.42), 0))))
            ld = unit(add(ld, scale(cross(dr, ld), random.uniform(-0.12, 0.12))))
            tip = add(bse, scale(ld, 0.02 * size))
            side_rings = pet.tube_path(sag_pts(bse, tip, 0.35), 0.004 * size, 0.003 * size,
                                       jitter(COL_PETIOLE, 0.02), sides=4)
            divided_leaflet(blade, vein, pet, tip, ld,
                            0.31 * size * lenk * (1 - 0.22 * t), 0.18 * size * lenk * (1 - 0.15 * t),
                            start_ring=side_rings[-1],
                            simple=(i * 2 + (0 if side < 0 else 1)) in simple_ids, col=col)
    ld = unit(add(dr, (0, random.uniform(-0.25, 0.40), 0)))
    ld = unit(add(ld, scale(cross(dr, ld), random.uniform(-0.15, 0.15))))
    divided_leaflet(blade, vein, pet, R1c, ld, 0.26 * size * lenk, 0.165 * size * lenk,
                    start_ring=rach_rings[-1], simple=(npairs * 2) in simple_ids, col=col)


# ── 材质贴图 ────────────────────────────────────────────────────────────────
def _png(w, h, rows):
    def chunk(typ, data):
        return (struct.pack('>I', len(data)) + typ + data
                + struct.pack('>I', zlib.crc32(typ + data) & 0xffffffff))
    raw = b''.join(b'\x00' + r for r in rows)
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def _tile_noise(seed):
    rnd = random.Random(seed)

    def make(grid):
        vals = [rnd.random() for _ in range(grid * grid)]

        def at(u, v):
            x, y = u * grid, v * grid
            x0, y0 = int(x) % grid, int(y) % grid
            x1, y1 = (x0 + 1) % grid, (y0 + 1) % grid
            fx, fy = x - int(x), y - int(y)
            sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
            a, b = vals[y0 * grid + x0], vals[y0 * grid + x1]
            c, d = vals[y1 * grid + x0], vals[y1 * grid + x1]
            top = a + (b - a) * sx
            return top + ((c + (d - c) * sx) - top) * sy
        return at
    return make


def make_material_maps(N=256):
    vn = _tile_noise(7)
    n4, n8, n16, n32, n64 = vn(4), vn(8), vn(16), vn(32), vn(64)

    def height(u, v):
        return 0.5 * n16(u, v) + 0.3 * n32(u, v) + 0.2 * n64(u, v)
    H = [[height(x / N, y / N) for x in range(N)] for y in range(N)]
    strength = 1.6
    base_rows, norm_rows, mr_rows, leaf_rows = [], [], [], []
    for y in range(N):
        br, nr, mr, lr = bytearray(), bytearray(), bytearray(), bytearray()
        for x in range(N):
            u, v = x / N, y / N
            m = 0.96 + 0.04 * n4(u, v)
            b = int(max(0, min(1, m)) * 255)
            br += bytes((b, b, b))
            dx = (H[y][(x + 1) % N] - H[y][(x - 1) % N]) * strength
            dy = (H[(y + 1) % N][x] - H[(y - 1) % N][x]) * strength
            inv = 1 / math.sqrt(dx * dx + dy * dy + 1)
            nr += bytes((int((-dx * inv * .5 + .5) * 255),
                         int((-dy * inv * .5 + .5) * 255),
                         int((inv * .5 + .5) * 255)))
            r = 0.72 + 0.10 * (n8(u, v) - .5) * 2 + 0.05 * (n32(u, v) - .5) * 2
            r = max(0.5, min(0.92, r))
            mr += bytes((0, int(r * 255), 0))
            rl = 0.55 + 0.10 * (n8(u, v) - .5) * 2 + 0.04 * (n32(u, v) - .5) * 2
            rl = max(0.42, min(0.70, rl))
            lr += bytes((0, int(rl * 255), 0))
        base_rows.append(bytes(br))
        norm_rows.append(bytes(nr))
        mr_rows.append(bytes(mr))
        leaf_rows.append(bytes(lr))
    return (_png(N, N, base_rows), _png(N, N, norm_rows),
            _png(N, N, mr_rows), _png(N, N, leaf_rows))


def uv_for(name, pos):
    S = 28.0
    uv = array.array('f')
    flat = name in ('leaf', 'vein', 'leafUpper', 'veinUpper')
    vert = name in ('stem', 'sheath', 'root', 'rootScar')
    for i in range(0, len(pos), 3):
        x, y, z = pos[i], pos[i + 1], pos[i + 2]
        if flat:
            px, py = x, z
        elif vert:
            px, py = x + z, y
        else:
            px, py = x, y
        uv.append((px * S) % 1.0)
        uv.append((py * S) % 1.0)
    return uv


def write_glb(path, g, mesh_data):
    blobs = []
    offset = 0
    views = []
    accessors = []

    def emit(ar, comp, typ, target, minmax=None):
        nonlocal offset
        raw = ar.tobytes()
        pad = (-len(raw)) % 4
        views.append({'buffer': 0, 'byteOffset': offset, 'byteLength': len(raw), 'target': target})
        blobs.append(raw + b'\0' * pad)
        offset += len(raw) + pad
        n = NUMS[typ]
        count = len(ar) // n
        a = {'bufferView': len(views) - 1, 'componentType': comp, 'count': count, 'type': typ}
        if minmax:
            a['min'], a['max'] = minmax
        elif typ == 'VEC3' and comp == 5126:
            xs, ys, zs = ar[0::3], ar[1::3], ar[2::3]
            a['min'] = [min(xs), min(ys), min(zs)]
            a['max'] = [max(xs), max(ys), max(zs)]
        accessors.append(a)
        return len(accessors) - 1

    meshes = []
    for mi, md in enumerate(mesh_data):
        attrs = {}
        for name in ('POSITION', 'NORMAL', 'COLOR_0'):
            ar, comp, typ, mn, mx = md[name]
            attrs[name] = emit(ar, comp, typ, 34962, [mn, mx] if mn is not None else None)
        mname = g['meshes'][mi]['name']
        attrs['TEXCOORD_0'] = emit(uv_for(mname, md['POSITION'][0]), 5126, 'VEC2', 34962)
        ar, comp, typ, _, _ = md['indices']
        indices = emit(ar, comp, typ, 34963)
        meshes.append({
            'name': mname,
            'primitives': [{'attributes': attrs, 'indices': indices,
                            'material': g['meshes'][mi]['primitives'][0]['material'], 'mode': 4}],
        })
    images, textures = [], []
    for png in make_material_maps():
        pad = (-len(png)) % 4
        views.append({'buffer': 0, 'byteOffset': offset, 'byteLength': len(png)})
        blobs.append(png + b'\0' * pad)
        offset += len(png) + pad
        images.append({'bufferView': len(views) - 1, 'mimeType': 'image/png'})
        textures.append({'sampler': 0, 'source': len(images) - 1})
    samplers = [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}]
    bin_blob = b''.join(blobs)
    out = {
        'asset': g.get('asset', {'version': '2.0'}),
        'scene': 0,
        'scenes': g['scenes'],
        'nodes': g['nodes'],
        'meshes': meshes,
        'materials': g['materials'],
        'images': images,
        'textures': textures,
        'samplers': samplers,
        'accessors': accessors,
        'bufferViews': views,
        'buffers': [{'byteLength': len(bin_blob)}],
    }
    for m in meshes:
        if m['name'] in ('leaf', 'vein', 'leafUpper', 'veinUpper'):
            mat = g['materials'][m['primitives'][0]['material']]
            mat.setdefault('pbrMetallicRoughness', {})['roughnessTexture'] = {'index': 3}
    jb = json.dumps(out, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    jb += b' ' * ((-len(jb)) % 4)
    bb = bin_blob + b'\0' * ((-len(bin_blob)) % 4)
    total = 12 + 8 + len(jb) + 8 + len(bb)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, total))
        f.write(struct.pack('<II', len(jb), 0x4E4F534A))
        f.write(jb)
        f.write(struct.pack('<II', len(bb), 0x004E4942))
        f.write(bb)
    return total


def pack(b):
    nrm = b.finalize()
    return {
        'POSITION': (array.array('f', b.pos), 5126, 'VEC3', None, None),
        'NORMAL': (array.array('f', nrm), 5126, 'VEC3', None, None),
        'COLOR_0': (array.array('f', b.col), 5126, 'VEC3', None, None),
        'indices': (array.array('I', b.idx), 5125, 'SCALAR', None, None),
    }


def centerline(pos, ids, nb=48):
    ys = [pos[i][1] for i in ids]
    y0, y1 = min(ys), max(ys)
    bins = [[] for _ in range(nb)]
    for i in ids:
        b = min(nb - 1, int((pos[i][1] - y0) / (y1 - y0 + 1e-9) * nb))
        bins[b].append(i)
    pts = []
    for b in bins:
        if b:
            pts.append((sum(pos[i][1] for i in b) / len(b),
                        sum(pos[i][0] for i in b) / len(b),
                        sum(pos[i][2] for i in b) / len(b)))
    pts.sort()
    for _ in range(3):
        sm = []
        for i in range(len(pts)):
            w = pts[max(0, i - 2):min(len(pts), i + 3)]
            sm.append((sum(p[0] for p in w) / len(w), sum(p[1] for p in w) / len(w),
                       sum(p[2] for p in w) / len(w)))
        pts = sm

    def at(y):
        if y <= pts[0][0]:
            return (pts[0][1], y, pts[0][2])
        if y >= pts[-1][0]:
            return (pts[-1][1], y, pts[-1][2])
        for k in range(len(pts) - 1):
            if pts[k][0] <= y <= pts[k + 1][0]:
                t = (y - pts[k][0]) / (pts[k + 1][0] - pts[k][0] + 1e-9)
                return (pts[k][1] + (pts[k + 1][1] - pts[k][1]) * t, y,
                        pts[k][2] + (pts[k + 1][2] - pts[k][2]) * t)
        return (pts[-1][1], y, pts[-1][2])
    return at, y1


def stem_radius(y, y0, y1, nodes):
    r = 0.042 * (1 - 0.55 * (y - y0) / (y1 - y0 + 1e-9)) + 0.005
    for (yn, amp) in nodes:
        r *= 1 + amp * math.exp(-((y - yn) / 0.035) ** 2)
    return r


def main():
    g, bin_data = parse_glb(SRC)
    names = [m['name'] for m in g['meshes']]
    arrs = {n: mesh_arrays(g, bin_data, i) for i, n in enumerate(names)}

    stem_pos = positions(arrs['stem'])
    stem_idx = arrs['stem']['indices'][0]
    comps = components(stem_pos, stem_idx)
    main_ids = max(comps, key=lambda ids: max(stem_pos[i][1] for i in ids) - min(stem_pos[i][1] for i in ids))
    node_at, top_y = centerline(stem_pos, main_ids)
    y0 = min(stem_pos[i][1] for i in main_ids)

    leaf_spec = [(0.19, 1.50, 20, 1.15), (0.37, 1.55, 16, 1.10),
                 (0.55, 1.50, 18, 1.00), (0.75, 1.42, 25, 0.85),
                 (1.35, 1.00, 22, 0.90)]
    leaf_nodes = [(y, 0.7 + i * 2.4, s, el, lk) for i, (y, s, el, lk)
                  in enumerate(leaf_spec) if y > y0 + 0.08]
    nodes = [(y, 0.03) for (y, _, _, _, _) in leaf_nodes]
    blade, veinB = Builder(), Builder()
    bladeTop, veinTop = Builder(), Builder()
    for i, (y, az, s, el, lk) in enumerate(leaf_nodes):
        nd = node_at(y)
        rs = stem_radius(y, y0, top_y, nodes)
        upper = y > 1.0
        el = el + random.uniform(7, 10)
        tb, tv = (bladeTop, veinTop) if upper else (blade, veinB)
        col = COL_LEAF_YOUNG if upper else COL_LEAF
        compound_leaf(tb, tv, tb, nd, az, s, rs, stemk=0.75, el=el, lenk=lk,
                      npairs=(2 if upper else 3), col=col)
    # 枝生小叶：着生点/方向取自原模型几何（第 4 层侧枝上），保持原位
    br_base = (-0.032, 1.758, -0.271)
    br_dir = unit(sub((-0.101, 1.785, -0.171), br_base))
    br_az = math.atan2(br_dir[2], br_dir[0])
    compound_leaf(bladeTop, veinTop, bladeTop, br_base, br_az, 0.55, 0.012,
                  stemk=0.75, el=2, lenk=0.85, npairs=2, col=COL_LEAF_YOUNG)

    for m in g['materials']:
        m['pbrMetallicRoughness'] = {'baseColorFactor': [1, 1, 1, 1],
                                     'metallicFactor': 0.0, 'roughnessFactor': 0.95}
        m['doubleSided'] = True

    mesh_data = []
    for n in names:
        if n == 'leaf':
            mesh_data.append(pack(blade))
        elif n == 'vein':
            mesh_data.append(pack(veinB))
        elif n == 'leafUpper':
            mesh_data.append(pack(bladeTop))
        elif n == 'veinUpper':
            mesh_data.append(pack(veinTop))
        else:
            mesh_data.append(arrs[n])
    for n, md in zip(names, mesh_data):
        print('%-9s verts=%7d tris=%7d' % (n, len(md['POSITION'][0]) // 3, len(md['indices'][0]) // 3))
    size = write_glb(DST, g, mesh_data)
    print('已写出 %s（%d 字节）' % (DST, size))


if __name__ == '__main__':
    main()
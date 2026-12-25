#!/usr/bin/env python3
"""重构白芷 GLB 的叶片与根（拼接式：茎/花/叶鞘字节级保留，换 leaf/vein/leafUpper/veinUpper/root/rootScar）。

设计对照真实白芷参考照片：
  * 小叶卵状披针形：基部圆楔形、最宽处偏下、先端长渐尖、左右略不对称，部分顶生小叶 3 裂；
  * 叶缘细小、规律、前掠的锯齿（高分辨率网格采样，避免"剪刀乱剪"的粗齿）；
  * 叶面脉间隆起、略显粗糙，浅 V 形中脉槽 + 轻微拱曲 + 小幅叶尖下垂；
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
        self._tip_pitch = []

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
# 第四根茎（从下往上，y=0.75）小叶上仰偏置：只微调方向，不改叶片形状。
FOURTH_DROOP = 0.35
# 尖端第三节（顶生三级叶轴）额外重力 sag：让 tip 茎比中段更弯一点，叶片弯度不变。
TIP_BEND = 1.2
# 整株下垂：每片复叶各自成簇，按重力弧下沉（离茎越远沉得越多），再给每枚小叶一个
# 绕叶基的下撇角，叶尖垂下、彼此叠压。下部老叶更垂，上部嫩叶更挺。
ARC_K = 0.18                 # 下部大叶的重力弧
ARC_K_YOUNG = 0.10           # 上部嫩叶
ARC_K_BRANCH = 0.07          # 枝生小叶
LEAF_PITCH_DEG = 14.0        # 下部大叶每枚小叶的下撇角
LEAF_PITCH_YOUNG_DEG = 8.0
LEAF_PITCH_BRANCH_DEG = 6.0


def gravity_arc(builder, node, k):
    """对整簇（茎+叶）施加连续重力弧：水平离茎越远下沉越多（二次），茎尖自然弯。"""
    P = builder.pos
    for i in range(0, len(P), 3):
        dx = P[i] - node[0]
        dz = P[i + 2] - node[2]
        P[i + 1] -= k * (dx * dx + dz * dz)


def merge_builder(dst, src):
    off = len(dst.pos) // 3
    dst.pos.extend(src.pos)
    dst.col.extend(src.col)
    dst.idx.extend(i + off for i in src.idx)


def pitch_down(builder, start, end, pivot, direction, ang):
    """把 [start, end) 的顶点绕 pivot 下撇 ang：轴为水平面内垂直于叶片朝向的单位向量。"""
    hx, hz = direction[0], direction[2]
    n = math.sqrt(hx * hx + hz * hz)
    if n < 1e-6:
        hx, hz = 1.0, 0.0
    else:
        hx, hz = hx / n, hz / n
    ax, ay, az = hz, 0.0, -hx
    c, s = math.cos(ang), math.sin(ang)
    P = builder.pos
    for i in range(start, end, 3):
        x, y, z = P[i] - pivot[0], P[i + 1] - pivot[1], P[i + 2] - pivot[2]
        dot = ax * x + ay * y + az * z
        cx, cy, cz = ay * z - az * y, az * x - ax * z, ax * y - ay * x
        P[i] = pivot[0] + x * c + cx * s + ax * dot * (1 - c)
        P[i + 1] = pivot[1] + y * c + cy * s + ay * dot * (1 - c)
        P[i + 2] = pivot[2] + z * c + cz * s + az * dot * (1 - c)


def apply_tip_pitch(bld, node, k):
    """重力弧之后再逐枚下撇叶尖；圆心随弧同步下沉。"""
    for start, end, pivot, dirv, ang in bld._tip_pitch:
        px, py, pz = pivot
        py -= k * ((px - node[0]) ** 2 + (pz - node[2]) ** 2)
        pitch_down(bld, start, end, (px, py, pz), dirv, ang)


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
# COL_LEAF 仅用于主干分出的 4 个大叶；上部小叶用 COL_LEAF_YOUNG。
COL_LEAF = (0.108, 0.268, 0.052)
COL_LEAF_LIGHT = (0.185, 0.370, 0.095)
COL_LEAF_TIP = (0.160, 0.335, 0.078)
COL_LEAF_YOUNG = (0.138, 0.305, 0.058)
COL_VEIN = (0.220, 0.330, 0.125)
COL_PETIOLE = (0.150, 0.310, 0.090)


def leaflet(blade, vein, base, u, up, L, W, col, fine=False):
    """卵状披针形小叶：基部圆楔形、最宽处偏下、尖端长渐尖、左右略不对称；
    细小规律前掠锯齿，脉间叶肉隆起（叶面粗糙）。"""
    u = unit(u)
    w0 = unit(cross(up, u))
    n0 = unit(cross(u, w0))
    phase = random.uniform(0, math.tau)
    twist = random.uniform(-0.10, 0.10)
    asym = random.uniform(-0.09, 0.09)
    nteeth = max(12, int(round(L * 62)))
    amp = 0.05
    A, B = 0.92, 1.55                      # 轮廓指数：最宽处 A/(A+B)≈0.37，尖端长渐尖
    wmax = (A / (A + B)) ** A * (1 - A / (A + B)) ** B
    lat = (0.20, 0.36, 0.52, 0.68, 0.82) if fine else (0.16, 0.30, 0.44, 0.58, 0.72, 0.85)
    VEIN_RUN = 0.12 / 0.90                 # 侧脉从主脉斜出到 s=±0.9，沿小叶长度走 0.12

    def bulge(tv):
        """脉间隆起：tv 沿侧脉不变，脉上为 0，两条侧脉之间最高。"""
        for a, b in zip(lat, lat[1:]):
            if a <= tv < b:
                return math.sin(math.pi * (tv - a) / (b - a))
        return 0.0

    def surf(t, s):
        tc = min(max(t, 0.001), 0.999)
        wp = (tc ** A * (1 - tc) ** B) / wmax
        f = (t * nteeth + phase) % 1
        saw = f / 0.7 if f < 0.7 else 1 - (f - 0.7) / 0.3
        half = W * 0.5 * wp * (1 + asym * (1 if s > 0 else -1)) * (1 + amp * abs(s) ** 1.5 * (saw - 0.5))
        ang = twist * t
        ca, sa = math.cos(ang), math.sin(ang)
        w = add(scale(w0, ca), scale(n0, sa))
        n = add(scale(n0, ca), scale(w0, -sa))
        p = add(base, add(scale(u, L * t), scale(w, half * s)))
        lift = W * 0.075 * s * s * wp + W * 0.012 * math.sin(t * 2.6 + phase) * s
        lift += W * 0.024 * bulge(t - VEIN_RUN * abs(s)) * abs(s) ** 0.7 * wp    # 脉间叶肉隆起，叶面粗糙
        p = add(p, scale(n, lift))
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
    pts = [add(surf(0.97 * i / nseg, 0), scale(nrm(0.97 * i / nseg), 0.0007))
           for i in range(nseg + 1)]
    for i, (a, b2) in enumerate(zip(pts, pts[1:])):
        r0 = 0.0021 + (0.0009 - 0.0021) * i / nseg
        r1 = 0.0021 + (0.0009 - 0.0021) * (i + 1) / nseg
        vein.tube(a, b2, r0, r1, jitter(COL_VEIN, 0.02), sides=4)
    for t in lat:
        for s in (-0.90, 0.90):
            nk = 5

            def vpt(f):
                tt = t + 0.12 * f
                return add(surf(tt, s * f), scale(nrm(tt), -0.0001))

            # 靠近尖端叶片变窄：侧脉若仍按 ±0.9 走到底，会先外凸再收回中脉，
            # 两侧的脉在尖端并成"两股"。按外移量单调递增截断（段数不变）。
            reach, prev = 1.0, 0.0
            for k in range(1, nk):
                f = k / (nk - 1)
                d = math.dist(vpt(f), surf(t + 0.12 * f, 0))
                if d < prev:
                    reach = (k - 1) / (nk - 1)
                    break
                prev = d
            reach = max(reach, 1.0 / (nk - 1))
            vp = [vpt(reach * k / (nk - 1)) for k in range(nk)]
            # 尖端那一对侧脉：叶片已经很窄，画出来只是贴着中脉的两根短须，不画。
            # 随机抽样次数与画不画无关，保证后面的叶片排列不变。
            draw = (min(max(t, 0.001), 0.999) ** A * (1 - min(max(t, 0.001), 0.999)) ** B) / wmax >= 0.30
            for i, (a, b2) in enumerate(zip(vp, vp[1:])):
                r0 = 0.0013 + (0.0008 - 0.0013) * i / (nk - 1)
                r1 = 0.0013 + (0.0008 - 0.0013) * (i + 1) / (nk - 1)
                c = jitter(COL_VEIN, 0.02)
                if draw:
                    vein.tube(a, b2, r0, r1, c, sides=3)


def divided_leaflet(blade, vein, pet, base, ld, L, W, start_ring=None, simple=False, col=None,
                    droop=0.0, tipbend=0.0, tip_pitch=0.0):
    """短三级叶轴 + 近基着生的小羽片（叶柄极短）+ 较大的顶生小羽片。"""
    col = col or COL_LEAF
    ld = unit(ld)
    w = unit(cross((0, 1, 0), ld))
    if norm(w) < 1e-5:
        w = (1, 0, 0)

    def yb(v):
        return v * (1 - 0.6 * droop) - 0.10 * droop

    if simple:
        bd = unit(add(ld, (0, yb(random.uniform(-0.20, 0.30)), 0)))
        b0, v0 = len(blade.pos), len(vein.pos)
        # 单片舟状小叶：长宽比与其它小叶一致
        leaflet(blade, vein, base, bd, roll_vec((0, 1, 0), bd, random.uniform(-0.6, 0.6)),
                L * 1.30, W * 0.72, jitter(col, 0.010), fine=False)
        if tip_pitch:
            blade._tip_pitch.append((b0, len(blade.pos), base, bd, tip_pitch))
            vein._tip_pitch.append((v0, len(vein.pos), base, bd, tip_pitch))
        return
    R = add(base, scale(ld, L * 0.5))
    sub_pts = sag_pts(base, R, 0.4 + tipbend)
    sub_rings = pet.tube_path(sub_pts, 0.0032, 0.0022, jitter(COL_PETIOLE, 0.02), sides=4,
                              start_ring=start_ring)
    pet.cap(sub_rings[-1], COL_PETIOLE)
    Rc = sub_pts[-1]
    for t in (0.30,):
        for side in (-1, 1):
            bse = add(curve_sample(sub_pts, t), scale(w, side * 0.003))
            pd = unit(add(scale(ld, 0.50), add(scale(w, side * 0.85),
                                               (0, yb(random.uniform(-0.25, 0.35)), 0))))
            tip = add(bse, scale(pd, 0.008))
            pet.tube(bse, tip, 0.0018, 0.0014, jitter(COL_PETIOLE, 0.02), sides=3)
            plen = W * 1.55 * (1 - 0.10 * t)
            b0, v0 = len(blade.pos), len(vein.pos)
            leaflet(blade, vein, tip, pd, roll_vec((0, 1, 0), pd, random.uniform(-0.7, 0.7)),
                    plen, plen * 0.52, jitter(col, 0.010), fine=(plen < 0.20))
            if tip_pitch:
                blade._tip_pitch.append((b0, len(blade.pos), tip, pd, tip_pitch))
                vein._tip_pitch.append((v0, len(vein.pos), tip, pd, tip_pitch))
    pd = unit(add(ld, (0, yb(random.uniform(-0.22, 0.35)), 0)))
    b0, v0 = len(blade.pos), len(vein.pos)
    up = roll_vec((0, 1, 0), pd, random.uniform(-0.6, 0.6))
    leaflet(blade, vein, Rc, pd, up, W * 1.95, W * 0.62, jitter(col, 0.010))
    if random.random() < 0.35:                 # 部分顶生小叶 3 裂：两侧各一枚裂片
        lw = unit(cross(up, pd))
        for side in (-1, 1):
            ang = math.radians(random.uniform(48, 62)) * side
            bd = unit(add(scale(pd, math.cos(ang)), scale(lw, math.sin(ang))))
            lb = add(Rc, scale(pd, W * 1.95 * random.uniform(0.14, 0.22)))
            leaflet(blade, vein, lb, bd, up, W * 1.95 * random.uniform(0.60, 0.70),
                    W * 0.62 * 0.66, jitter(col, 0.010))
    if tip_pitch:
        blade._tip_pitch.append((b0, len(blade.pos), Rc, pd, tip_pitch))
        vein._tip_pitch.append((v0, len(vein.pos), Rc, pd, tip_pitch))


def compound_leaf(blade, vein, pet, node, az, size, rs, stemk=1.0,
                  el=None, lenk=1.0, npairs=4, col=None, droop=0.0, tipbend=0.0,
                  tip_pitch=0.0):
    col = col or COL_LEAF
    if el is None:
        el = random.uniform(8, 40)
    el = math.radians(el)
    d = (math.cos(el) * math.cos(az), math.sin(el), math.cos(el) * math.sin(az))

    def yb(v):
        return v * (1 - 0.6 * droop) - 0.10 * droop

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
                                               (0, yb(random.uniform(-0.30, 0.42)), 0))))
            ld = unit(add(ld, scale(cross(dr, ld), random.uniform(-0.12, 0.12))))
            tip = add(bse, scale(ld, 0.02 * size))
            side_rings = pet.tube_path(sag_pts(bse, tip, 0.35), 0.004 * size, 0.003 * size,
                                       jitter(COL_PETIOLE, 0.02), sides=4)
            divided_leaflet(blade, vein, pet, tip, ld,
                            0.31 * size * lenk * (1 - 0.22 * t), 0.18 * size * lenk * (1 - 0.15 * t),
                            start_ring=side_rings[-1],
                            simple=(i * 2 + (0 if side < 0 else 1)) in simple_ids, col=col,
                            droop=droop)
    ld = unit(add(dr, (0, yb(random.uniform(-0.25, 0.40)), 0)))
    ld = unit(add(ld, scale(cross(dr, ld), random.uniform(-0.15, 0.15))))
    divided_leaflet(blade, vein, pet, R1c, ld, 0.26 * size * lenk, 0.165 * size * lenk,
                    start_ring=rach_rings[-1], simple=(npairs * 2) in simple_ids, col=col,
                    droop=droop, tipbend=tipbend, tip_pitch=tip_pitch)


# ── 根：表面质感照实物照片，粗细沿用 git 里的长圆锥轮廓 ─────────────────────
# 表面不是平滑波纹，也不是浅色片上划几道黑线，而是凸起的浅色皱棱（窄而亮、蜿蜒分叉）
# 落在较暗的沟底上，另有浅色皮孔小点，整体哑光灰黄 —— 这几项来自实物照片。
ROOT_TOP = 0.130              # 根顶 y：藏在茎筒里一小截，露出来的那一段才是可见根头
ROOT_LEN = 1.230              # 根尖在 y = -1.100
ROOT_BEND = (0.045, -0.016)   # 根尖相对根颈的自然微弯（x, z）
ROOT_RELIEF = 0.016          # 粗起伏做进轮廓的量（相对半径）：实物轮廓只是缓缓起伏
ROOT_TIP_KEEP = 0.010        # 末段额外留的粗度：根尖不再削成针尖
ROOT_TIP_LEN = 0.045         # 根尖收圆段的长度（世界单位）
# 顶点色（线性反照率）：照片 p05/p50/p95 折算到查看器光照下，再整体往早期那版深棕靠
# 一档（_ROOT_TONE=0 是照片的浅灰黄，1 是早期的深棕；取 0.65，偏深棕但不到原来那么深）
_ROOT_TONE = 0.65
COL_ROOT = lerp((0.288, 0.156, 0.046), (0.112, 0.066, 0.030), _ROOT_TONE)        # 平均
COL_ROOT_RIDGE = lerp((0.330, 0.200, 0.080), (0.170, 0.108, 0.055), _ROOT_TONE)  # 棱顶
COL_ROOT_CREV = lerp((0.218, 0.112, 0.032), (0.052, 0.030, 0.014), _ROOT_TONE)   # 沟底
COL_ROOT_LENT = lerp((0.44, 0.33, 0.19), (0.150, 0.100, 0.055), _ROOT_TONE)      # 皮孔
COL_ROOT_SCAR = lerp((0.085, 0.045, 0.020), (0.062, 0.037, 0.018), _ROOT_TONE)   # 根痕/须根断痕

_RC = random.Random(2024)     # 根顶点色抖动（独立随机源，不占叶片的序列）
_RQ = random.Random(909)      # 须根/根痕位置
_R_N8 = _R_N16 = None
ROOT_LENT = []
ROOT_GROOVE = []
ROOT_LUMP = []
_ROOT_NOISE = None


def _rj(c, amt):
    return tuple(min(1.0, max(0.0, v + _RC.uniform(-amt, amt))) for v in c)


def _root_noise():
    """根表面噪声：几何与法线贴图共用同一组，大皱沟在两处才对得上。"""
    global _ROOT_NOISE, _R_N8, _R_N16
    if _ROOT_NOISE is None:
        f = _tile_noise(21)
        _R_N8, _R_N16 = f(8), f(16)
        g = _tile_noise(57)
        _ROOT_NOISE = (g(24), g(48), g(96), g(192))
    return _ROOT_NOISE


def _root_warp(u, t):
    """鳞片坐标的低频扭曲：走向顺根长但蜿蜒、杂乱。返回不取模的坐标。"""
    wu = (0.018 * (_R_N8(u, t * 2.0) - 0.5) + 0.007 * (_R_N16(u, t * 4.0) - 0.5)) * 2
    wt = (0.012 * (_R_N8((u * 2) % 1, t * 3.0) - 0.5) + 0.005 * (_R_N16(u, t * 5.0) - 0.5)) * 2
    return u + wu, t + wt


def root_axis(t):
    # 顺直微弯：根颈固定在茎基正下方，越往下越偏向一侧（t² 相当于定曲率圆弧）
    k = t * t
    return (0.0114 + ROOT_BEND[0] * k, ROOT_TOP - ROOT_LEN * t, -0.0062 + ROOT_BEND[1] * k)


def root_radius(t):
    """长圆锥：根颈 0.042 放粗到 t=0.32 处的 0.145，再一路收细到根尖。
    末段不削成针尖：留一点粗度、收细快慢不齐，最后一小段收成圆头。"""
    if t < 0.32:
        return 0.042 + 0.103 * math.sin(min(1.0, t / 0.32) * math.pi / 2) ** 1.2
    s = 1.0 - (t - 0.32) / 0.68                      # 距根尖的剩余比例
    r = 0.004 + 0.141 * s ** 1.35 + ROOT_TIP_KEEP * max(0.0, 1.0 - s / 0.6) ** 2
    if s < 0.6:                                      # 末段粗细不齐：不是一根匀速削尖的锥
        r *= 1.0 + (1.0 - s / 0.6) * (0.09 * math.sin(t * 61.0 + 1.3) + 0.06 * math.sin(t * 97.0 + 4.1)
                                          + 0.03 * math.sin(t * 143.0 + 0.7))
    return r


def _wrap_d(a, b):
    d = (a - b) % math.tau
    return d - math.tau if d > math.pi else d


def _wrinkle(u, t):
    """粗起伏（做进几何与顶点色）：宽而浅的纵向棱，走向顺根长但蜿蜒。
    细皱棱与细沟在 _root_maps 里用同一组噪声另算，网格分辨不了那么细。"""
    uw, t2 = _root_warp(u, t)
    a1, a2, _, _ = _root_noise()
    return a1(uw, t2 * 0.55) + 0.22 * (a2(uw, t2 * 0.90) - 0.5)


def root_surf(t, phi):
    """返回 (位置, 半径, 起伏 -1..1, 皮孔度, 中频变化)，供主根网格与根痕贴面共用。"""
    r = root_radius(t)
    u = (phi / math.tau) % 1.0
    lob = (0.026 * math.sin(5 * phi + 2.7 * t + 0.6 * math.sin(t * 5.0))
           + 0.014 * math.sin(9 * phi - 3.4 * t + 1.3)
           + 0.007 * math.sin(17 * phi + 6.0 * t))
    disp = min(1.0, max(-1.0, (_wrinkle(u, t) - 0.5) * 2.2)) * (0.75 + 0.25 * min(1.0, t / 0.10))
    var = _R_N16((u * 2) % 1, (t * 4) % 1)
    lump = 0.0
    for tl, pl, amp, wl, wt in ROOT_LUMP:
        dt = (t - tl) / wt
        if abs(dt) < 3:
            dp = _wrap_d(phi, pl) / wl
            lump += amp * math.exp(-(dp * dp + dt * dt))
    lent = 0.0
    for tl, pl, amp, wl, wt in ROOT_LENT:
        dt = (t - tl) / wt
        if abs(dt) < 3:
            dp = _wrap_d(phi, pl) / wl
            lent += amp * math.exp(-(dp * dp + dt * dt))
    groove = 0.0
    for pg, wander, width, depth in ROOT_GROOVE:
        dp = _wrap_d(phi, pg + wander * math.sin(t * 4.0 + pg)) / width
        groove -= depth * math.exp(-dp * dp)
    nz = 0.008 * (_R_N16((u * 3) % 1, (t * 6) % 1) - 0.5) * 2
    R = r * (1 + lob + ROOT_RELIEF * disp + lump + lent + groove + nz)
    d = (1.0 - t) * ROOT_LEN
    if d < ROOT_TIP_LEN * 1.5:        # 根尖收口：圆头两侧收得不一样快，不是正圆球头
        dd = d * (1.0 + 0.30 * math.cos(phi - 0.9) + 0.10 * math.cos(2.0 * phi + 1.7))
        if dd < ROOT_TIP_LEN:
            R *= (dd / ROOT_TIP_LEN) ** 0.5
    ax = root_axis(t)
    p = (ax[0] + math.cos(phi) * R, ax[1], ax[2] + math.sin(phi) * R)
    relief = min(1.0, max(-1.0, disp - 0.8 * min(1.0, -groove / 0.026)))
    return p, R, relief, min(1.0, lent / 0.04), var


def root_color(rel, var, lentf, t, phi):
    """顶点色随起伏走：沟底深、棱顶浅；对齐实物照片的灰黄色。"""
    k = 0.5 + 0.38 * rel
    if k < 0.5:
        c = lerp(COL_ROOT_CREV, COL_ROOT, k * 2.0)
    else:
        c = lerp(COL_ROOT, COL_ROOT_RIDGE, (k - 0.5) * 2.0)
    # 棱与棱之间深浅不一：有的皱棱发白、有的偏褐（围绕平均色对称，不改整体亮度）
    c = tuple(v * (0.92 + 0.16 * var) for v in c)
    c = lerp(c, COL_ROOT_LENT, lentf * 0.85)
    # 大块深浅斑驳：实物表面不是均匀一片
    m = (0.88 + 0.24 * _R_N8((phi / math.tau) % 1.0, (t * 2.0) % 1.0)) / _root_alb_mean()
    return _rj(tuple(v * mm for v, mm in zip(c, m)), 0.006)


# 根顶端横切面：白色粉质木部、棕色形成层环、皮部油点、外圈棕色栓皮。
# 不画放射纹，也不画径向裂纹，切面保持干净。
ROOT_CUT_DOTS = []


def root_cut_color(rho, phi):
    c = (0.82, 0.78, 0.66) if rho < 0.70 else (0.75, 0.71, 0.58)
    # 中心小髓
    if rho < 0.05:
        c = lerp(c, (0.58, 0.48, 0.32), (1 - rho / 0.05) * 0.7)
    # 形成层环：略微起伏，不是完美同心圆
    rc = 0.705 + 0.018 * math.sin(7 * phi + 0.9) + 0.010 * math.sin(13 * phi - 0.4)
    d = abs(rho - rc)
    if d < 0.045:
        c = lerp(c, (0.13, 0.065, 0.018), (1 - d / 0.045) ** 0.6 * 0.98)
    # 皮部/木部油点
    for dr, dp, amp, sig in ROOT_CUT_DOTS:
        dd = _wrap_d(phi, dp) / sig
        drr = (rho - dr) / sig
        if abs(dd) < 3 and abs(drr) < 3:
            c = lerp(c, (0.27, 0.13, 0.025), amp * math.exp(-(dd * dd + drr * drr)))
    # 外圈栓皮
    if rho > 0.91:
        t = min(1.0, (rho - 0.91) / 0.09)
        c = lerp(c, (0.060, 0.033, 0.015), t ** 0.8)
    return tuple(min(1.0, max(0.0, v)) for v in c)


def slice_cap(b, center, outs, ytop, tint=(1.0, 1.0, 1.0)):
    """高密度圆盘切面：外圈由 outs 给定，颜色用 root_cut_color。
    tint 抵消整块切面所采纹素的底色（见 uv_for），贴图乘上去之后才是切面该有的颜色。"""
    NA, NC = 256, 48
    c0 = center

    def col(rho, phi):
        return tuple(v * k for v, k in zip(root_cut_color(rho, phi), tint))

    center_i = b.vert((c0[0], ytop, c0[2]), col(0.0, 0.0))
    rings = []
    for j in range(1, NC + 1):
        rho = j / NC
        row = []
        for k in range(NA):
            phi = k / NA * math.tau
            p = outs[k]
            q = (c0[0] + (p[0] - c0[0]) * rho, ytop, c0[2] + (p[2] - c0[2]) * rho)
            row.append(b.vert(q, col(rho, phi)))
        rings.append(row)
    for k in range(NA):
        b.tri(center_i, rings[0][(k + 1) % NA], rings[0][k])
    for j in range(NC - 1):
        for k in range(NA):
            k2 = (k + 1) % NA
            b.tri(rings[j][k], rings[j][k2], rings[j + 1][k2])
            b.tri(rings[j][k], rings[j + 1][k2], rings[j + 1][k])


def root_cut_cap(b, tint=(1.0, 1.0, 1.0)):
    """根顶端的横切面，直接并进 root 网格，与根侧共用同一材质：局部特写与整株是同一块根。"""
    c0 = root_axis(0.0)
    NA = 256
    outs = [root_surf(0.0, k / NA * math.tau)[0] for k in range(NA)]
    slice_cap(b, c0, outs, ROOT_TOP + 0.00015, tint)


def wrinkled_tube(b, pts, r0, r1, col, sides=12, lobk=4, loba=0.05):
    """带纵向棱脊的扫掠管：侧根/支根不是光滑圆柱。"""
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        t = i / (n - 1)
        tang = unit(sub(pts[min(i + 1, n - 1)], pts[max(i - 1, 0)]))
        u = cross(tang, (0, 1, 0))
        if norm(u) < 1e-6:
            u = cross(tang, (1, 0, 0))
        u = unit(u)
        v = cross(tang, u)
        r = r0 + (r1 - r0) * t
        ring = []
        for k in range(sides):
            a = k / sides * math.tau
            rr = r * (1 + loba * math.sin(lobk * a + t * 3.0)
                      + 0.03 * math.sin(t * 46 + a * 2)
                      + 0.015 * math.sin(t * 90 + a))
            ring.append(b.vert(add(p, add(scale(u, math.cos(a) * rr),
                                          scale(v, math.sin(a) * rr))),
                               _rj(col, 0.008)))
        rings.append(ring)
    for i in range(n - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            b.tri(rings[i][k], rings[i][k2], rings[i + 1][k2])
            b.tri(rings[i][k], rings[i + 1][k2], rings[i + 1][k])
    b.cap(rings[-1], col)
    return rings


def build_root():
    global ROOT_LENT, ROOT_GROOVE, ROOT_LUMP, ROOT_CUT_DOTS
    _root_noise()
    rr = random.Random(77)
    ROOT_LENT = [(rr.uniform(0.05, 0.96), rr.uniform(0, math.tau),
                  rr.uniform(0.022, 0.045), rr.uniform(0.045, 0.085),
                  rr.uniform(0.0040, 0.0080)) for _ in range(60)]
    ROOT_GROOVE = [(rr.uniform(0, math.tau), rr.uniform(0.10, 0.22),
                    rr.uniform(0.050, 0.080), rr.uniform(0.016, 0.026))
                   for _ in range(6)]
    ROOT_LUMP = [(0.40, 0.65, 0.032, 0.55, 0.050), (0.60, 3.70, 0.026, 0.50, 0.045),
                 (0.78, 2.20, 0.020, 0.60, 0.050)]
    rd = random.Random(91)
    ROOT_CUT_DOTS = ([(rd.uniform(0.74, 0.92), rd.uniform(0, math.tau),
                       rd.uniform(0.16, 0.30), rd.uniform(0.040, 0.060))
                      for _ in range(150)]
                     + [(rd.uniform(0.12, 0.62), rd.uniform(0, math.tau),
                         rd.uniform(0.05, 0.12), rd.uniform(0.030, 0.050))
                        for _ in range(60)])
    root, scar = Builder(), Builder()
    NT, NR = 280, 240
    # 根尖收圆那一小段加密采样，圆头才不会被网格分辨率削成小尖
    ts = [i / NT * 0.96 for i in range(NT)] + [0.96 + 0.04 * j / 24 for j in range(25)]
    grid = []
    for t in ts:
        row = []
        for k in range(NR):
            phi = k / NR * math.tau
            p, R, rel, lentf, rnd = root_surf(t, phi)
            row.append(root.vert(p, root_color(rel, rnd, lentf, t, phi)))
        grid.append(row)
    for i in range(len(grid) - 1):
        for k in range(NR):
            k2 = (k + 1) % NR
            root.tri(grid[i][k], grid[i][k2], grid[i + 1][k2])
            root.tri(grid[i][k], grid[i + 1][k2], grid[i + 1][k])
    # 横切面整块采同一处纹素：顶点色按「贴图均值 / 该处底色」折算，贴图乘上去后
    # 等于 root_cut_color × 均值 —— 与早期那版横切面的明暗一致，只是不再沿半径拉出条纹
    _, cap_alb = _root_flat_texel()
    root_cut_cap(root, tuple(m / a for m, a in zip(_root_alb_mean(), cap_alb)))
    root.cap(grid[-1], COL_ROOT_CREV)

    # 支根：上部一条较壮的分叉 + 中部一条细支根；起点埋入主根、表面带棱脊
    for (t0, phi0, ln, r0, r1, side) in ((0.40, 0.65, 0.26, 0.026, 0.0018, 1),
                                        (0.60, 3.70, 0.17, 0.018, 0.0015, -1)):
        base = root_surf(t0, phi0)[0]
        ax = root_axis(t0)
        base = sub(base, scale(unit(sub(base, ax)), 0.012))
        d = unit((math.cos(phi0) * 0.7, -0.75, math.sin(phi0) * 0.7))
        pts = [add(add(base, scale(d, ln * s)),
                   (0, -0.10 * ln * s * s, 0.02 * side * math.sin(s * 3)))
               for s in [i / 14 for i in range(15)]]
        wrinkled_tube(root, pts, r0, r1,
                      lerp(COL_ROOT, COL_ROOT_CREV, 0.35), sides=14, lobk=5, loba=0.09)
    # 须根：下半部几条细根，微弯、末端收尖；起点埋入主根保证相连
    for j in range(8):
        t0 = _RQ.uniform(0.62, 0.94)
        phi0 = _RQ.uniform(0, math.tau)
        base = root_surf(t0, phi0)[0]
        ax = root_axis(t0)
        base = sub(base, scale(unit(sub(base, ax)), 0.008))
        ln = _RQ.uniform(0.09, 0.16)
        d = unit((math.cos(phi0) * 0.7, -0.75, math.sin(phi0) * 0.7))
        pts = [add(add(base, scale(d, ln * s)),
                   (0.015 * (math.sin(s * 4 + j) - math.sin(j)), -0.03 * ln * s * s,
                    0.015 * (math.cos(s * 3 + j) - math.cos(j))))
               for s in [i / 10 for i in range(11)]]
        wrinkled_tube(root, pts, 0.006, 0.0014, _rj(COL_ROOT_CREV, 0.008),
                      sides=6, lobk=3, loba=0.05)

    # 根痕网格：横向皮孔痕（贴面、边缘渐隐的暗色短条）+ 须根断痕 + 芦头环痕
    for (tl, pl, wl, wt, tilt) in [(_RQ.uniform(0.08, 0.95), _RQ.uniform(0, math.tau),
                                   _RQ.uniform(0.06, 0.10), _RQ.uniform(0.0035, 0.006),
                                   _RQ.uniform(-0.35, 0.35))
                                  for _ in range(34)]:
        patch = []
        for i in range(7):
            row = []
            for j in range(4):
                fu, fv = i / 6 * 2 - 1, j / 3 * 2 - 1
                phi = pl + fu * wl + tilt * fv * wt * 6
                t = tl + fv * wt + tilt * fu * 0.002
                p, R, rel, lentf, rnd = root_surf(t, phi)
                ax = root_axis(t)
                rad = unit(sub(p, ax))
                fade = max(0.0, (1 - fu * fu) * (1 - fv * fv)) ** 0.7
                base_c = root_color(rel, rnd, lentf, t, phi)
                c = lerp(base_c, COL_ROOT_SCAR, 0.62 * fade)
                row.append(scar.vert(add(p, scale(rad, 0.0007 * fade)), _rj(c, 0.004)))
            patch.append(row)
        for i in range(6):
            for j in range(3):
                scar.tri(patch[i][j], patch[i][j + 1], patch[i + 1][j + 1])
                scar.tri(patch[i][j], patch[i + 1][j + 1], patch[i + 1][j])
    for j in range(8):
        t0 = _RQ.uniform(0.3, 0.9)
        phi0 = _RQ.uniform(0, math.tau)
        base = root_surf(t0, phi0)[0]
        ax = root_axis(t0)
        d = unit(sub(base, ax))
        tip = add(base, scale(d, 0.010))
        scar.tube(base, tip, 0.0045, 0.0028, _rj(COL_ROOT_SCAR, 0.008), sides=5)
    for tl in (0.030, 0.062, 0.094):
        pl = _RQ.uniform(0, math.tau)
        patch = []
        for i in range(9):
            row = []
            for j in range(3):
                fu, fv = i / 8 * 2 - 1, j / 2 * 2 - 1
                phi = pl + fu * 0.55
                t = tl + fv * 0.003
                p, R, rel, lentf, rnd = root_surf(t, phi)
                ax = root_axis(t)
                fade = max(0.0, (1 - fu * fu) * (1 - fv * fv)) ** 0.7
                c = lerp(root_color(rel, rnd, lentf, t, phi), COL_ROOT_CREV, 0.55 * fade)
                row.append(scar.vert(add(p, scale(unit(sub(p, ax)), 0.0006 * fade)),
                                     _rj(c, 0.004)))
            patch.append(row)
        for i in range(8):
            for j in range(2):
                scar.tri(patch[i][j], patch[i][j + 1], patch[i + 1][j + 1])
                scar.tri(patch[i][j], patch[i + 1][j + 1], patch[i + 1][j])
    return root, scar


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
            xi, yi = math.floor(x), math.floor(y)
            x0, y0 = xi % grid, yi % grid
            x1, y1 = (x0 + 1) % grid, (y0 + 1) % grid
            fx, fy = x - xi, y - yi
            sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
            a, b = vals[y0 * grid + x0], vals[y0 * grid + x1]
            c, d = vals[y1 * grid + x0], vals[y1 * grid + x1]
            top = a + (b - a) * sx
            return top + ((c + (d - c) * sx) - top) * sy
        at.vals, at.grid = vals, grid
        return at
    return make


_ROOT_MAPS = None
_ROOT_ALB_MEAN = 1.0
_ROOT_FLAT_UV = (0.0, 0.0)
_ROOT_FLAT_ALB = (1.0, 1.0, 1.0)


def _root_flat_texel():
    """横切面统一采样的纹素 (u, v) 与该处的线性底色。"""
    _root_maps()
    return _ROOT_FLAT_UV, _ROOT_FLAT_ALB


def _root_alb_mean():
    """底色贴图的平均值：顶点色按 1/均值 提亮，贴图压暗后整体亮度才不变。"""
    _root_maps()
    return _ROOT_ALB_MEAN


def _root_maps(RN=1024):
    """根专用法线/粗糙度/底色贴图：与几何同源的皱棱 + 更细的三层皱棱 + 粉质细粒
    + 皮孔点。u 绕轴可平铺，v 沿根长；用 numpy 一次算完。"""
    global _ROOT_MAPS
    if _ROOT_MAPS is not None:
        return _ROOT_MAPS
    import numpy as np
    _root_noise()
    # 扭曲坐标在低频网格上取样后双线性插值（扭曲本身是低频的）
    G = 129
    wp = np.array([[_root_warp(i / (G - 1), j / (G - 1)) for i in range(G)] for j in range(G)])
    u = (np.arange(RN) + 0.5) / RN
    v = (np.arange(RN) + 0.5) / RN
    gx_ = u * (G - 1)
    gy_ = v * (G - 1)
    x0 = np.clip(np.floor(gx_).astype(int), 0, G - 2)
    y0 = np.clip(np.floor(gy_).astype(int), 0, G - 2)
    fx, fy = (gx_ - x0)[None, :], (gy_ - y0)[:, None]

    def bil(A):
        a = A[y0[:, None], x0[None, :]]
        b = A[y0[:, None], x0[None, :] + 1]
        c = A[y0[:, None] + 1, x0[None, :]]
        d = A[y0[:, None] + 1, x0[None, :] + 1]
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

    U, V = bil(wp[:, :, 0]), bil(wp[:, :, 1])

    def vnoise(cl, A, B):
        vals = np.array(cl.vals).reshape(cl.grid, cl.grid)
        x, y = A * cl.grid, B * cl.grid
        ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
        fxx, fyy = x - ix, y - iy
        ix %= cl.grid
        iy %= cl.grid
        jx, jy = (ix + 1) % cl.grid, (iy + 1) % cl.grid
        sx, sy = fxx * fxx * (3 - 2 * fxx), fyy * fyy * (3 - 2 * fyy)
        top = vals[iy, ix] + (vals[iy, jx] - vals[iy, ix]) * sx
        return top + ((vals[jy, ix] + (vals[jy, jx] - vals[jy, ix]) * sx) - top) * sy

    def ridge(cl, A, B, w):
        return np.exp(-((vnoise(cl, A, B) - 0.5) / w) ** 2)

    a1, a2, a3, a4 = _root_noise()
    # 细沟：窄而暗，把浅色棱面切开。绕周 48 格两组 + 24 格一组长沟，沟窄而密；
    # 叠一层高频扰动再取等值线，沟才是断续、蜿蜒的一小段，而不是从头贯到尾
    n1 = (vnoise(a2, U, V * 0.60) + 0.32 * (vnoise(a3, U, V * 1.10) - 0.5)
          + 0.12 * (vnoise(a4, U, V * 1.90) - 0.5))
    n2 = (vnoise(a2, U + 0.37, V * 0.95 + 0.21) + 0.32 * (vnoise(a3, U + 0.61, V * 1.30 + 0.13) - 0.5)
          + 0.12 * (vnoise(a4, U + 0.53, V * 2.10 + 0.29) - 0.5))
    n3 = (vnoise(a1, U + 0.71, V * 0.42 + 0.47) + 0.32 * (vnoise(a3, U + 0.19, V * 0.90 + 0.33) - 0.5)
          + 0.12 * (vnoise(a4, U + 0.83, V * 1.70 + 0.61) - 0.5))
    # 横向细皱：实物下半段能看到几道横向/斜向的收缩纹（绕周 12 格、沿根长 36 格）
    n4 = vnoise(a1, U * 0.5, V * 1.5) + 0.24 * (vnoise(a3, U * 0.5 + 0.43, V * 2.6 + 0.17) - 0.5)
    # 沟的宽窄随位置变化：有的沟粗而深，有的只是一道细纹
    wv = 0.62 + 0.76 * vnoise(a1, U + 0.13, V * 2.3 + 0.71)
    c1 = np.exp(-((n1 - 0.5) / (0.070 * wv)) ** 2)
    c2 = np.exp(-((n2 - 0.5) / (0.070 * wv)) ** 2)
    c3 = np.exp(-((n3 - 0.5) / (0.055 * wv)) ** 2)
    c4 = np.exp(-((n4 - 0.5) / (0.060 * wv)) ** 2)
    # 粗沟：绕周 12 格、沿根长 8 格 —— 部位视图的小尺寸下也看得出的主皱沟
    n5 = (vnoise(a1, U * 0.5 + 0.23, V * 0.3333 + 0.57)
          + 0.30 * (vnoise(a2, U * 0.5 + 0.31, V * 0.90 + 0.11) - 0.5))
    c5 = np.exp(-((n5 - 0.5) / (0.055 * wv)) ** 2)
    amp = 0.45 + 0.75 * vnoise(_R_N8, U, V * 1.5)     # 疏密变化：有的地段沟密，有的大片平缓
    # 断段遮罩：沟不是从头贯到尾，而是在一段段之间淡出
    seg = np.clip((vnoise(a2, U + 0.29, V * 1.7 + 0.40) - 0.34) / 0.26, 0, 1)
    cr = (np.maximum(np.maximum(np.maximum(np.maximum(c1, 0.70 * c2), 0.60 * c3),
                                0.65 * c4), 0.62 * c5)
          * (0.45 + 0.55 * amp) * (0.25 + 0.75 * seg))
    core = np.exp(-((n1 - 0.5) / 0.042) ** 2) * seg      # 最深的几道沟心
    # 粉质白点：实物棱面上零星的白色小粉点
    fleck = np.clip((vnoise(a4, U, V * 1.0) - 0.76) / 0.14, 0, 1) * amp
    grain = np.random.default_rng(77).random((RN, RN))
    grain = (grain + np.roll(grain, 1, 0) + np.roll(grain, 1, 1)
             + np.roll(grain, (1, 1), (0, 1))) / 4      # 粉质细粒
    H = -0.55 * cr + 0.10 * grain
    dash = np.zeros((RN, RN))
    rd = random.Random(1234)
    for _ in range(90):                                  # 皮孔：横向小凸点
        u0, v0 = rd.uniform(0, 1), rd.uniform(0.04, 0.96)
        wu, wv, amp = rd.uniform(0.006, 0.012), rd.uniform(0.004, 0.008), rd.uniform(0.30, 0.60)
        xa, xb = int((u0 - 3 * wu) * RN), int((u0 + 3 * wu) * RN)
        ya, yb = max(0, int((v0 - 3 * wv) * RN)), min(RN, int((v0 + 3 * wv) * RN))
        if ya >= yb:
            continue
        cols = np.arange(xa, xb)
        du = (((cols + 0.5) / RN - u0 + 0.5) % 1 - 0.5) / wu
        dv = ((np.arange(ya, yb) + 0.5) / RN - v0) / wv
        blob = amp * np.exp(-(du[None, :] ** 2 + dv[:, None] ** 2))
        H[ya:yb, cols % RN] += blob
        dash[ya:yb, cols % RN] = np.maximum(dash[ya:yb, cols % RN], blob)
    R_AMP = 0.0016                                      # 沟只有 3~4 像素宽，起伏量要小，斜率才不饱和
    rad = np.array([max(0.03, root_radius(float(t))) for t in v])
    du_w = math.tau * rad / RN * 2                       # 按世界尺度求斜率：根由粗到细强度一致
    dv_w = ROOT_LEN / RN * 2
    Hp = np.pad(H, ((1, 1), (0, 0)), mode='edge')
    dx = (np.roll(H, -1, axis=1) - np.roll(H, 1, axis=1)) / du_w[:, None] * R_AMP
    dy = (Hp[2:] - Hp[:-2]) / dv_w * R_AMP
    inv = 1 / np.sqrt(dx * dx + dy * dy + 1)
    nrm = np.stack([-dx * inv * .5 + .5, -dy * inv * .5 + .5, inv * .5 + .5], axis=-1)
    nrm = np.clip(nrm * 255 + 0.5, 0, 255).astype(np.uint8)
    rough = np.clip(0.92 + 0.04 * (grain - .5) * 2 + 0.04 * cr, 0.84, 0.97)
    rgh = np.zeros((RN, RN, 3), np.uint8)
    rgh[:, :, 1] = (rough * 255 + 0.5).astype(np.uint8)
    # 底色贴图（乘在顶点色上）：查看器光照以环境光为主，法线贴图的明暗很淡，
    # 细沟必须靠底色才看得清。沟里压暗，皮孔处不减暗。
    # 反照率按线性值算，再编码成 sRGB 写 PNG：沟底与棱面的明暗比才不会被解码放大
    mottle = 0.94 + 0.12 * vnoise(a4, U, V * 1.3)        # 粉质斑驳：棱面不是光板
    base = (0.90 - 0.58 * cr - 0.26 * core) * (0.95 + 0.10 * grain) * mottle
    alb = (base[:, :, None] + fleck[:, :, None] * np.array([0.06, 0.14, 0.26])
           + 0.22 * dash[:, :, None])
    alb = np.clip(alb, 0, 1)
    global _ROOT_ALB_MEAN
    _ROOT_ALB_MEAN = alb.reshape(-1, 3).mean(axis=0)   # 顶点色按 1/均值 提亮，贴图压暗后整体亮度不变
    # 横切面统一采样点：法线最平、底色最接近平均值的纹素。整块切面采同一处，
    # 贴图才不会沿半径拉出一圈放射纹；顶点色再按这里的底色反算。
    global _ROOT_FLAT_UV, _ROOT_FLAT_ALB
    tilt = np.abs(nrm[:, :, 0].astype(np.float32) + nrm[:, :, 1].astype(np.float32) - 255.0) / 255.0
    score = tilt + 4.0 * np.abs(alb - _ROOT_ALB_MEAN).sum(axis=-1)
    j, i = np.unravel_index(np.argmin(score), score.shape)
    _ROOT_FLAT_UV = ((i + 0.5) / RN, (j + 0.5) / RN)
    _ROOT_FLAT_ALB = tuple(float(x) for x in alb[j, i])
    enc = np.where(alb <= 0.0031308, alb * 12.92, 1.055 * np.power(alb, 1 / 2.4) - 0.055)
    rgb = np.clip(enc * 255 + 0.5, 0, 255).astype(np.uint8)
    _ROOT_MAPS = ([nrm[j].tobytes() for j in range(RN)],
                  [rgh[j].tobytes() for j in range(RN)],
                  [rgb[j].tobytes() for j in range(RN)])
    return _ROOT_MAPS


def _leaf_net(seed, cells):
    """可平铺的细网脉：抖动网格 Voronoi，返回 (到细胞边界的距离, 细胞随机值)。"""
    rnd = random.Random(seed)
    px = [rnd.random() for _ in range(cells * cells)]
    py = [rnd.random() for _ in range(cells * cells)]
    pv = [rnd.random() for _ in range(cells * cells)]

    def at(u, v):
        x, y = u * cells, v * cells
        xi, yi = math.floor(x), math.floor(y)
        f1 = f2 = 1e9
        cid = 0
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                cx, cy = xi + dx, yi + dy
                k = (cy % cells) * cells + (cx % cells)
                ex, ey = cx + px[k] - x, cy + py[k] - y
                d = ex * ex + ey * ey
                if d < f1:
                    f1, f2, cid = d, f1, k
                elif d < f2:
                    f2 = d
        return math.sqrt(f2) - math.sqrt(f1), pv[cid]
    return at


def make_material_maps(N=256):
    vn = _tile_noise(7)
    n4, n8, n16, n32, n64 = vn(4), vn(8), vn(16), vn(32), vn(64)
    netA, netB = _leaf_net(101, 9), _leaf_net(202, 21)

    def height(u, v):
        return 0.5 * n16(u, v) + 0.3 * n32(u, v) + 0.2 * n64(u, v)

    def leaf_surface(u, v):
        """叶面：粗细两级细网脉（脉上低、脉间高）加少量低频起伏。返回 (高度, 粗糙度)。"""
        ea, ca = netA(u, v)
        eb, cb = netB(u, v)
        ga = min(1.0, ea / 0.10)
        gb = min(1.0, eb / 0.14)
        ga = ga * ga * (3 - 2 * ga)
        gb = gb * gb * (3 - 2 * gb)
        h = 0.55 * ga + 0.30 * gb + 0.10 * (ca - 0.5) + 0.05 * (cb - 0.5)
        h += 0.12 * (n8(u, v) - 0.5)
        rl = 0.61 + 0.06 * (n8(u, v) - .5) * 2 + 0.04 * (n32(u, v) - .5) * 2
        rl -= 0.15 * (1 - ga) + 0.08 * (1 - gb)      # 细脉比叶肉稍光滑
        return h, max(0.38, min(0.74, rl))

    H = [[height(x / N, y / N) for x in range(N)] for y in range(N)]
    HL = [[leaf_surface(x / N, y / N) for x in range(N)] for y in range(N)]
    strength = 1.6
    lstrength = 0.60
    base_rows, norm_rows, mr_rows, leaf_rows, leafnorm_rows = [], [], [], [], []
    for y in range(N):
        br, nr, mr, lr, lnr = bytearray(), bytearray(), bytearray(), bytearray(), bytearray()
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
            rl = HL[y][x][1]
            lr += bytes((0, int(rl * 255), 0))
            ldx = (HL[y][(x + 1) % N][0] - HL[y][(x - 1) % N][0]) * lstrength
            ldy = (HL[(y + 1) % N][x][0] - HL[(y - 1) % N][x][0]) * lstrength
            linv = 1 / math.sqrt(ldx * ldx + ldy * ldy + 1)
            lnr += bytes((int((-ldx * linv * .5 + .5) * 255),
                          int((-ldy * linv * .5 + .5) * 255),
                          int((linv * .5 + .5) * 255)))
        base_rows.append(bytes(br))
        norm_rows.append(bytes(nr))
        mr_rows.append(bytes(mr))
        leaf_rows.append(bytes(lr))
        leafnorm_rows.append(bytes(lnr))
    # 根专用贴图（鳞片皱沟 + 皮孔点，u 向可平铺）由 _root_maps 单独生成：1024²
    rnorm_rows, rrough_rows, ralb_rows = _root_maps(1024)
    return (_png(N, N, base_rows), _png(N, N, norm_rows),
            _png(N, N, mr_rows), _png(N, N, leaf_rows),
            _png(1024, 1024, rnorm_rows), _png(1024, 1024, rrough_rows),
            _png(1024, 1024, ralb_rows), _png(N, N, leafnorm_rows))


def uv_for(name, pos):
    S = 28.0
    uv = array.array('f')
    flat = name in ('leaf', 'vein', 'leafUpper', 'veinUpper')
    vert = name in ('stem', 'sheath')
    cyl = name in ('root', 'rootScar')
    for i in range(0, len(pos), 3):
        x, y, z = pos[i], pos[i + 1], pos[i + 2]
        if flat:
            px, py = x, z
        elif cyl:
            if y > ROOT_TOP:                      # 根顶横切面：整块采同一处纹素
                uv.extend(_root_flat_texel()[0])
                continue
            # 柱面展开：u 绕轴（可平铺）、v 沿根长，皱沟贴图方向才跟根走
            t = min(max((ROOT_TOP - y) / ROOT_LEN, 0.0), 1.0)
            ax = root_axis(t)
            px = (math.atan2(z - ax[2], x - ax[0]) / math.tau) % 1.0
            py = t
            uv.append(px)
            uv.append(py)
            continue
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
            pbr = g['materials'][m['primitives'][0]['material']].setdefault('pbrMetallicRoughness', {})
            pbr['roughnessTexture'] = {'index': 3}
            if m['name'] in ('leaf', 'leafUpper'):
                pbr['normalTexture'] = {'index': 7}     # 叶面细网脉法线（叶脉细管用不到）
        elif m['name'] in ('root', 'rootScar'):
            # 根：专用皱沟法线 + 高粗糙度（哑光土质），去掉塑料高光。
            # normalTexture 必须放进 pbrMetallicRoughness：查看器按 md.normalTexture
            # 读取（md=pbr），放在材质顶层会被忽略而回退到通用 256² 法线，特写发糊。
            mat = g['materials'][m['primitives'][0]['material']]
            pbr = mat.setdefault('pbrMetallicRoughness', {})
            pbr['normalTexture'] = {'index': 4}
            pbr['roughnessTexture'] = {'index': 5}
            pbr['baseColorTexture'] = {'index': 6}
            mat.pop('normalTexture', None)   # 顶层那份是查看器读不到的死键，留着只会误导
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
        col = COL_LEAF_YOUNG if upper else COL_LEAF
        fourth = abs(y - 0.75) < 1e-6
        droop = FOURTH_DROOP if fourth else 0.0
        arc_k = ARC_K_YOUNG if upper else ARC_K
        pitch = math.radians(LEAF_PITCH_YOUNG_DEG if upper else LEAF_PITCH_DEG)
        # 每片叶先单独成簇，才能各自按自己的着生点做重力弧，弯完再并回主 builder。
        tb, tv = Builder(), Builder()
        compound_leaf(tb, tv, tb, nd, az, s, rs, stemk=0.75, el=el, lenk=lk,
                      npairs=(2 if upper else 3), col=col, droop=droop,
                      tipbend=(0.0 if upper else TIP_BEND), tip_pitch=pitch)
        gravity_arc(tb, nd, arc_k)
        gravity_arc(tv, nd, arc_k)
        apply_tip_pitch(tb, nd, arc_k)
        apply_tip_pitch(tv, nd, arc_k)
        dst_b, dst_v = (bladeTop, veinTop) if upper else (blade, veinB)
        merge_builder(dst_b, tb)
        merge_builder(dst_v, tv)
    # 枝生小叶：着生点/方向取自原模型几何（第 4 层侧枝上），保持原位
    br_base = (-0.032, 1.758, -0.271)
    br_dir = unit(sub((-0.101, 1.785, -0.171), br_base))
    br_az = math.atan2(br_dir[2], br_dir[0])
    br_b, br_v = Builder(), Builder()
    compound_leaf(br_b, br_v, br_b, br_base, br_az, 0.55, 0.012,
                  stemk=0.75, el=2, lenk=0.85, npairs=2, col=COL_LEAF_YOUNG,
                  tip_pitch=math.radians(LEAF_PITCH_BRANCH_DEG))
    gravity_arc(br_b, br_base, ARC_K_BRANCH)
    gravity_arc(br_v, br_base, ARC_K_BRANCH)
    apply_tip_pitch(br_b, br_base, ARC_K_BRANCH)
    apply_tip_pitch(br_v, br_base, ARC_K_BRANCH)
    merge_builder(bladeTop, br_b)
    merge_builder(veinTop, br_v)
    # 根在叶之后生成：不消耗叶的随机序列，叶片几何与上一版完全一致
    rootB, scarB = build_root()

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
        elif n == 'root':
            mesh_data.append(pack(rootB))
        elif n == 'rootScar':
            mesh_data.append(pack(scarB))
        else:
            mesh_data.append(arrs[n])
    for n, md in zip(names, mesh_data):
        print('%-9s verts=%7d tris=%7d' % (n, len(md['POSITION'][0]) // 3, len(md['indices'][0]) // 3))
    size = write_glb(DST, g, mesh_data)
    print('已写出 %s（%d 字节）' % (DST, size))


if __name__ == '__main__':
    main()
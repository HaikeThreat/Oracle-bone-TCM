#!/usr/bin/env python3
# ============================================================
#  deploy.py —— 生成「上传就绪」的站点目录
#  用法： python3 deploy.py [输出目录]        默认 dist/
#
#  为什么不直接上传整个仓库：
#   · libs/ 共约 186MB，但运行时只按需加载其中一部分（大头是三七 9.2MB / 白芷 58MB 两个 GLB
#     与手势模型）；另外有个 AYJGW.ttf（4.1MB）
#     纯粹是构建时才用的完整字体（页面内嵌的是 base64 子集），传上去毫无用处。
#   · data/、*.py、docs/、.git/ 都不该出现在站点根目录（会被直接下载）。
#
#  ⚠ 有几类文件「没被请求」但**必须保留**，脚本会显式校验它们存在：
#   · hands_solution_wasm_bin.{js,wasm}（非 SIMD）—— 旧浏览器 fallback，
#     libs/hands.js 会探测 SIMD 支持后在两个变体间二选一，删了就有一批浏览器跑不起来。
#   · hand_landmark_lite.tflite —— modelComplexity:0 时用的备用模型。
#   · sanqi_model_fallback.js —— file:// 或 GLB 请求失败时，三七写实模型的后备副本。
# ============================================================
import os
import shutil
import sys

base = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(base, "dist")

# 站点根文件
ROOT_FILES = ["index.html", "gesture3d.html",
              # 甲骨厅字形流变数据（金文/篆书/隶书，约 5.7MB；放根目录以启用 nginx 的 gzip）
              "glyph_evolution.js",
              # 甲骨厅汉典字书释义（字义/说文/康熙/音韵，由 build_zdic_text.py 生成）
              "zdic_text.js"]

# 网页 icon 统一放在 icons/，页面用 <link rel="icon"> 声明；
# favicon.ico 额外在站点根再放一份，兼容不读 HTML、直接请求 /favicon.ico 的客户端
ICON_FILES = ["favicon.ico",
              "favicon-20261201.png",
              "apple-touch-icon-20261201.png",
              "apple-touch-icon-1024-20261201.png"]

# 运行时需要 + 必须保留的 fallback（见上方说明）
LIB_FILES = [
    "three.min.js",
    "hands.js",
    "hands.binarypb",
    "hands_solution_simd_wasm_bin.js",
    "hands_solution_simd_wasm_bin.wasm",
    "hands_solution_packed_assets.data",
    "hands_solution_packed_assets_loader.js",
    "hand_landmark_full.tflite",
    # —— 以下为 fallback，体积不小但删不得 ——
    "hands_solution_wasm_bin.js",
    "hands_solution_wasm_bin.wasm",
    "hand_landmark_lite.tflite",
    # 中药展厅：三七 / 白芷写实模型 + file:// / GLB 失败时的脚本内嵌后备
    # （后备只在 GLB 请求失败时动态加载，HTTP 正常访问不会下载）
    "sanqi_model.glb",
    "sanqi_model_fallback.js",
    "baizhi_model.glb",
    "baizhi_model_fallback.js",
    # 部位特写右侧的化学结构式线稿
    "struct_aconitine.png",
    "struct_rg1.png",
    "struct_quercetin.png",
    "struct_imperatorin.png",
    "struct_orig_aconitine.png",
    "struct_orig_rg1.png",
    "struct_orig_quercetin.png",
    "struct_orig_imperatorin.png",
    "structure_data.js",
    "structure_points_v2.js",
    # 甲骨厅新版 UI 层（gesture3d.html 引入；中药厅不启用）
    "touch-ui.css",
    "touch-ui.js",
    # 汉典释义生僻字兜底字体（花園明朝 HanaMinA/B 子集，只有缺字时浏览器才下载）
    "zdic_fallback_a.woff2",
    "zdic_fallback_b.woff2",
    "zdic_fallback_LICENSE.txt",
]

missing = [f for f in ROOT_FILES if not os.path.isfile(os.path.join(base, f))]
missing += [f for f in LIB_FILES if not os.path.isfile(os.path.join(base, "libs", f))]
missing += [f for f in ICON_FILES if not os.path.isfile(os.path.join(base, "icons", f))]
if missing:
    sys.exit("缺少必需文件: " + " ".join(missing))

if os.path.exists(out):
    shutil.rmtree(out)
os.makedirs(os.path.join(out, "libs"))
os.makedirs(os.path.join(out, "icons"))

total = 0
for f in ROOT_FILES:
    src = os.path.join(base, f)
    shutil.copy2(src, os.path.join(out, f))
    total += os.path.getsize(src)
for f in LIB_FILES:
    src = os.path.join(base, "libs", f)
    shutil.copy2(src, os.path.join(out, "libs", f))
    total += os.path.getsize(src)
for f in ICON_FILES:
    src = os.path.join(base, "icons", f)
    shutil.copy2(src, os.path.join(out, "icons", f))
    total += os.path.getsize(src)
shutil.copy2(os.path.join(base, "icons", "favicon.ico"), os.path.join(out, "favicon.ico"))

# 许可与来源声明一并随站点发布（公开部署时应可查）
extra = 0
for f in ("LICENSE", "THIRD-PARTY-NOTICE.md", "README.md"):
    p = os.path.join(base, f)
    if os.path.isfile(p):
        shutil.copy2(p, os.path.join(out, f))
        extra += 1

print(f"✔ 已生成站点目录: {out}")
print(f"  文件 {len(ROOT_FILES) + len(LIB_FILES) + len(ICON_FILES) + 1 + extra} 个，合计 {total / 1024 / 1024:.1f} MB")
print(f"  （仓库 libs/ 为 {sum(os.path.getsize(os.path.join(base,'libs',f)) for f in os.listdir(os.path.join(base,'libs')) if os.path.isfile(os.path.join(base,'libs',f))) / 1024 / 1024:.1f} MB，"
      f"未纳入 AYJGW.ttf —— 它仅供 build_glyphs.py 构建时子集化）")
print()
print("  下一步：把该目录内容上传到服务器站点根，并按 README「部署」一节配置 nginx")
print("  （务必配 HTTPS —— 非 localhost 的 HTTP 下浏览器不提供摄像头）")

# 第三方组件声明 / Third-Party Notices

本仓库的代码按 [MIT License](LICENSE) 发布，但包含以下第三方组件，各自按其许可发布：

## Three.js（已确认可再分发）

- 文件：`libs/three.min.js`
- 版权：Copyright © 2010-2023 Three.js Authors
- 许可：MIT — <https://github.com/mrdoob/three.js/blob/dev/LICENSE>

## MediaPipe Hands（已确认可再分发）

- 文件：`libs/hands.js`、`libs/hands_solution_packed_assets*`、
  `libs/hands_solution_simd_wasm_bin.*`、`libs/hand_landmark_full.tflite`、
  `libs/hand_landmark_lite.tflite`、`libs/hands.binarypb`
- 版权：Google LLC
- 许可：Apache License 2.0 — <https://www.apache.org/licenses/LICENSE-2.0>

## Noto Serif SC（扉页中文字体子集）

- 文件：`index.html` 内嵌的 WOFF2 子集（仅收录扉页用字）
- 版权：Copyright © Google Inc. / Adobe
- 许可：SIL Open Font License 1.1 — <https://scripts.sil.org/OFL>
- 说明：用于保证 iPad / 电脑 / 手机 Safari 上扉页中文（馆名、欢迎您、展厅名等）字形一致。

## 化学结构式线稿

- 文件：`libs/struct_aconitine.png`、`libs/struct_rg1.png`、
  `libs/struct_quercetin.png`、`libs/struct_imperatorin.png`
- 来源：PubChem（NCBI）公开化合物记录中的 2D 结构图（CID 245005 / 441923 /
  5280343 / 10212），已转为透明背景线稿用于展馆部位特写。
- 说明：这些是化学结构数据库中的标准骨架图，仅用于本站教学展示。

## 三七写实模型 ⚠ 来源/授权待确认

- 文件：`libs/sanqi_model.glb`（约 9.2MB）及自动生成的 `libs/sanqi_model_fallback.js`
- 说明：中药展厅的三七写实模型（约 150k 三角面，2K PBR 贴图）。
- 状态：项目包未记录原始来源与许可信息；公开部署前需向模型提供方核实再分发授权。

## AYJGW 甲骨文字体 ⚠ 许可待确认

- 文件：`gesture3d.html` 内嵌子集；完整源字体 `libs/AYJGW.ttf` **不随仓库分发**
- 版权：Copyright © AYSY.JKX, 2003（字体名"乔老师甲骨字替换"）
- 状态：字体内嵌许可信息为空，正在与版权方确认再分发授权。
  为避免扩大分发范围，完整 TTF 已从公开仓库移除（页面仅保留必需的子集）；
  重建字库需自行获取该字体并放到 `libs/AYJGW.ttf`。

## 字形流变字形数据（金文 / 篆书 / 隶书）⚠ 许可待确认

- 文件：`glyph_evolution.js`（约 5.7MB，由 `build_evolution.py` 生成）
- 来源：汉典 zdic.net「字源字形」各书体字形（主数据源）；
  甲骨文AI协同平台（jgwlbq.org.cn）「字体流变」字形（补齐汉典缺的少量书体）
- 状态：原始抓取数据仅本地保存、未随仓库分发；汉典数据说明注明
  「公开再分发前请核实其使用条款」，公开部署前需核实再分发授权。

## 汉典字书释义（字义 / 说文解字 / 康熙字典 / 音韵方言）⚠ 许可待确认

- 文件：`zdic_text.js`（由 `build_zdic_text.py` 生成；原始抓取页面 `data/zdic_text/`
  仅本地保存、未随仓库分发）
- 来源：汉典 zdic.net 各字页面的「基本解释 / 详细解释 / 说文解字 / 康熙字典 /
  音韵方言」板块（由 `crawl_zdic_text.py` 抓取）。其中《说文解字》（东汉·许慎）、
  《说文解字注》（清·段玉裁）、《康熙字典》（清·张玉书等）原书属公版古籍，
  本站引用的是汉典的整理排录文本（含句读、异体字转写等）。
- 状态：页面文本内容的再分发条款待核实，公开部署前需确认，或改用可公开再分发
  的底本（如维基文库）重新录入。

## 甲骨文字表数据 ⚠ 许可待确认

- 文件：`data/oracle_glyphs_full.json`、`data/curated_glyphs.json`
  （`curated_glyphs.json` 中部分条目的 tag/intro 与平台文案一致，视同继承该来源；
   原先单独存在的 `data/intros.json` 已被它完全覆盖，故合并删除，避免同一份数据两处维护）
- 来源：甲骨文AI协同平台（jgwlbq.org.cn）"甲骨文合并字表"已释字数据
- 状态：数据使用条款待与平台方核实。

## 漢典生僻字兜底字体（花園明朝 HanaMinA / HanaMinB 子集）

- 文件：`libs/zdic_fallback_a.woff2`（约 1KB）、`libs/zdic_fallback_b.woff2`（约 340KB）；
  许可全文见 `libs/zdic_fallback_LICENSE.txt`
- 来源：GlyphWiki Project 的「花園明朝」HanaMinA / HanaMinB（<https://fonts.jp/hanazono/>，
  Debian `fonts-hanazono` 20170904 版），按 `build_zdic_text.py` 所用释义文本里系统字体
  缺失的 1549 个生僻汉字（CJK 扩展 B 等）做子集化，字体族名改为 `ZRareHanA/B`。
- 许可：Hanazono Font License 或 SIL Open Font License 1.1（双许可，可自由再分发与修改）。
  仅用于汉典《康熙字典》《说文解字》等释义中的生僻字显示，浏览器在主字体缺字时才下载。

/* ============================================================================
   博物馆中药 × 甲骨触控台 · Touch UI v2 控制器
   ----------------------------------------------------------------------------
   · 只做展示层与状态（左侧档案 / 右侧证据 Tab / 选择弹层 / 细节观察 / 复位）
   · 复用现有：HERB_INFO、HERB_LITERATURE、MED_INFO、WORKSHOP_FLOW、PART_INFO、
     ORACLE_GLYPHS、activateHerb/setHerb/setSection/sampleGlyph3D/openProcessingView
   · 不修改 Three.js 场景、模型、路由参数与数据接口
   ========================================================================== */
(function () {
  'use strict';
  if (window.__TUI_V2__) return;
  window.__TUI_V2__ = true;

  var $ = function (id) { return document.getElementById(id); };
  var isFn = function (n) { return typeof window[n] === 'function'; };
  var has = function (n) { try { return typeof eval(n) !== 'undefined'; } catch (e) { return false; } };
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function fmtQuote(q) {
    // 「…」原文金色高亮；保留换行
    return esc(q).replace(/「[^」]*」/g, function (m) { return '<em>' + m + '</em>'; });
  }

  /* ------------------------------------------------------------------ 配置 */
  var HERB_LIST = [
    { id: 'sanqi',   seal: '三', name: '三七',       latin: 'Panax notoginseng',   desc: '化瘀止血 · 活血定痛' },
    { id: 'xue',     seal: '雪', name: '雪上一枝蒿', latin: 'Aconitum brachypodum', desc: '祛风除湿 · 有大毒，不可自行服用', toxic: true },
    { id: 'baizhi',  seal: '芷', name: '白芷',       latin: 'Angelica dahurica',   desc: '散风除湿 · 通窍止痛' },
    { id: 'renshen', seal: '参', name: '人参',       latin: 'Panax ginseng',       desc: '大补元气 · 复脉固脱' }
  ];
  // 警示卡文案：来自任务书定稿与项目既有条目（不新增剂量/医学结论）
  var TUI_META = {
    sanqi:   { originCn: '五加科人参属 · 干燥根及根茎', warnLabel: '基原提示', warn: '土三七与今之三七基原不同，不可混用；用量与禁忌遵药典及医师指导。', warnCls: '' },
    xue:     { originCn: '毛茛科乌头属 · 干燥块根',     warnLabel: '毒性警示', warn: '有大毒，不可自行服用。内服须炮制并遵医嘱；外用亦须严格控量。', warnCls: '', idShort: '纺锤形 · 断面粉性' },
    baizhi:  { originCn: '伞形科当归属 · 干燥根',       warnLabel: '使用注意', warn: '阴虚血热者慎用；不宜与藜芦同用。用量与用法遵药典及医师指导。', warnCls: 'calm', idShort: '圆锥形 · 棕色油点', compact: true },
    renshen: { originCn: '五加科人参属 · 干燥根及根茎', warnLabel: '使用注意', warn: '不宜与藜芦、五灵脂同用。用量与用法遵医嘱。', warnCls: 'calm',
      // 人参条目文字较长：chip 取同源短词、「鉴别」取同条短句，保证左栏一屏内完整可读
      chips: ['微温', '归脾、肺、心、肾经'], idShort: '特异香气 · 点状树脂道', compact: true }
  };
  // 研究 Tab 只使用项目已有成分资料（PART_INFO / STRUCT 图），缺失处如实留空
  var TUI_RESEARCH = {
    sanqi:  { formula: 'Rg1  C42H72O14\nRb1  C54H92O23', note: '三七皂苷类成分；图为《中药学》指标成分结构资料。' },
    xue:    { formula: 'C34H47NO11  乌头碱 Aconitine', note: '二萜类生物碱；结构图取自项目既有成分资料。' },
    baizhi: { formula: 'C16H14O4  欧前胡素 Imperatorin', note: '呋喃香豆素类成分；结构图取自项目既有成分资料。' }
  };

  var KIOSK = false;
  try { KIOSK = /[?&]kiosk=1\b/.test(location.search); } catch (e) {}
  var LOWQ = false;
  try { LOWQ = /[?&]quality=low\b/.test(location.search) || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); } catch (e) {}

  /* ---------------------------------------------------------------- 工具函数 */
  function toast(msg) {
    var el = $('herbToast');
    if (!el) return;
    el.textContent = msg;
    el.style.opacity = '1';
    el.style.transform = 'translate(-50%, 0)';
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.style.opacity = '0'; el.style.transform = 'translate(-50%, 10px)'; }, 2600);
  }
  function setState(st) {
    if (document.body.dataset.state !== st) document.body.dataset.state = st;
  }
  function updatePageState() {
    if (!document.body.classList.contains('tui')) return;
    var overlay = document.querySelector('.tui-overlay.open') || ($('tuiObserve') && $('tuiObserve').classList.contains('open'));
    setState(overlay ? 'focus' : 'browse');
  }
  function curHerbInfo() {
    try { return (typeof HERB_INFO !== 'undefined' && HERB_INFO[HERB]) || null; } catch (e) { return null; }
  }
  function curHerbName() { try { return typeof HERB !== 'undefined' ? HERB : 'sanqi'; } catch (e) { return 'sanqi'; } }

  /* ============================================================ 1. 底部 dock */
  function buildDock() {
    if ($('tuiDock')) return;
    var d = document.createElement('nav');
    d.id = 'tuiDock';
    d.setAttribute('aria-label', '展项操作');
    d.innerHTML =
      '<button class="tui-dock-btn" id="tuiDockGesture" type="button"><span class="dot"></span>手势控制</button>' +
      '<button class="tui-dock-btn" id="tuiDockFs" type="button"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>全屏</button>' +
      '<button class="tui-dock-btn primary" id="tuiDockPicker" type="button" aria-haspopup="dialog">药材 · <span class="cur">三七</span><span class="caret">▾</span></button>';
    document.body.appendChild(d);
    $('tuiDockGesture').addEventListener('click', function () {
      if (isFn('toggleCamera')) { try { window.toggleCamera(); } catch (e) {} }
      setTimeout(syncCam, 350);
    });
    $('tuiDockFs').addEventListener('click', function () {
      var b = $('btnFs'); if (b) b.click();
    });
    $('tuiDockPicker').addEventListener('click', function () {
      if (document.body.classList.contains('herb-mode')) openPicker(); else openGlyphPicker();
    });
    syncCam();
  }
  function syncCam() {
    var on = false;
    try { on = (typeof cam !== 'undefined' && cam && cam.on); } catch (e) {}
    ['tuiDockGesture', 'tuiGesture'].forEach(function (id) {
      var b = $(id); if (b) b.classList.toggle('on', !!on);
    });
  }
  function updateDock() {
    var b = $('tuiDockPicker'); if (!b) return;
    var herbMode = document.body.classList.contains('herb-mode');
    if (herbMode) {
      var info = curHerbInfo();
      b.innerHTML = '药材 · <span class="cur">' + esc(info ? info.name : '三七') + '</span><span class="caret">▾</span>';
      b.setAttribute('aria-label', '选择药材');
    } else {
      var g = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null;
      b.innerHTML = '字形 · <span class="cur">' + esc(g && g.ch ? g.ch : '心') + '</span><span class="caret">▾</span>';
      b.setAttribute('aria-label', '选择甲骨字形');
    }
  }

  /* ============================================================ 2. 顶部栏 */
  function buildTopbar() {
    if ($('tuiTopbar')) return;
    var h = document.createElement('header');
    h.id = 'tuiTopbar';
    // 左上角不再放返回按钮，仅保留展厅/当前字面包屑
    h.innerHTML =
      '<div id="tuiCrumb"><b id="tuiCrumbHall">本草厅</b><i>·</i><span id="tuiCrumbItem">三七</span></div>';
    document.body.appendChild(h);
  }
  function updateCrumb() {
    var herbMode = document.body.classList.contains('herb-mode');
    var hall = $('tuiCrumbHall'), item = $('tuiCrumbItem');
    if (!hall || !item) return;
    if (herbMode) {
      hall.textContent = '本草厅';
      var info = curHerbInfo(); item.textContent = info ? info.name : '三七';
    } else {
      hall.textContent = '甲骨厅';
      var g = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null;
      item.textContent = g && g.ch ? g.ch : '心';
    }
  }

  /* ============================================================ 3. 左侧药物档案 */
  function tuiChips(info, meta) {
    if (meta && meta.chips && meta.chips.length) {
      return meta.chips.map(function (t) { return { t: t, cls: '' }; });
    }
    var chips = (info.chips || []);
    var bad = chips.some(function (c) { return /…|\.\.\./.test(c[1] || ''); });
    if (!bad && chips.length) {
      return chips.map(function (c) { return { t: c[1], cls: c[0] === 'toxic' ? 'toxic' : '' }; });
    }
    // 数据里 chip 被截断（如人参）→ 从同源 rows 重新取短词，不另造内容
    var rows = info.rows || [];
    var get = function (k) { var r = rows.filter(function (x) { return x[0] === k; })[0]; return r ? String(r[2] || '').replace(/[。；;]/g, '') : ''; };
    var nature = get('性味'), mer = get('归经'), out = [];
    var parts = nature.split(/[，,]/).map(function (s) { return s.trim(); }).filter(Boolean);
    if (parts.length > 1) { out.push(parts[parts.length - 1]); }
    if (mer) out.push(mer);
    if (parts.length > 1) out.push(parts.slice(0, parts.length - 1).join(' · '));
    if (!out.length && nature) out.push(nature);
    return out.map(function (t) { return { t: t, cls: '' }; });
  }
  function leftRowsHtml(info, meta) {
    var rows = (info.rows || []).filter(function (r) { return ['性味', '归经', '功效', '鉴别'].indexOf(r[0]) >= 0; });
    if (!rows.length) rows = (info.rows || []).slice(0, 4);
    return rows.map(function (r) {
      var useShort = !!(meta && r[0] === '鉴别' && meta.idShort);
      var v = useShort ? meta.idShort : r[2];
      var small = useShort ? '' : ((meta && meta.compact && r[0] === '功效') ? '' : r[3]);
      return '<div class="tui-row"><div class="k">' + esc(r[0]) + '</div><div class="v">' + esc(v) +
        (small ? '<small>' + esc(small) + '</small>' : '') + '</div></div>';
    }).join('');
  }
  function tuiRenderHerbCard() {
    if (!document.body.classList.contains('tui')) return;   // 中药厅已回到原版界面
    var box = $('hcBody'); if (!box) return;
    var herb = curHerbName();
    var info = curHerbInfo();
    if (!info) { box.innerHTML = '<div class="tui-eyebrow"><span class="cn">药物档案</span><span class="en">HERB PROFILE</span></div><div class="tui-empty">当前药材资料待补充。</div>'; return; }
    var meta = TUI_META[herb] || {};
    var originCn = meta.originCn || info.origin || '';
    var chips = tuiChips(info, meta);
    box.innerHTML =
      '<div class="tui-eyebrow"><span class="cn">药物档案</span><span class="en">HERB PROFILE</span></div>' +
      '<h1 class="tui-h1' + (String(info.name || '').length >= 5 ? ' long' : '') + '">' + esc(info.name) + '</h1>' +
      '<div class="tui-pinyin">' + esc(info.en || '') + '</div>' +
      '<div class="tui-latin">' + esc(info.latin || '') + '</div>' +
      '<div class="tui-chips">' + chips.map(function (c) { return '<span class="tui-chip ' + c.cls + '">' + esc(c.t) + '</span>'; }).join('') + '</div>' +
      '<div class="tui-origin">' + esc(originCn) + '<span class="en">' + esc(info.originEn || '') + '</span></div>' +
      '<div class="tui-divider"></div>' +
      '<div class="tui-rows">' + leftRowsHtml(info, meta) + '</div>' +
      (meta.warn ? '<div class="tui-notice ' + (meta.warnCls || '') + '"><b>' + esc(meta.warnLabel || '提示') + '：</b>' + esc(meta.warn) + '</div>' : '') +
      '<button class="tui-cta" id="tuiCtaObserve" type="button"><span>进入细节观察</span><span class="arrow">→</span></button>';
    var cta = $('tuiCtaObserve');
    if (cta) cta.addEventListener('click', function () { openObserve('section'); });
    var card = $('herbCard'); if (card) { card.classList.add('tui-panel'); card.classList.remove('folded'); }
  }
  function updateHerbTop() {
    // 旧的中央标题（#label）继续由原脚本更新；新层只同步面包屑与右栏
    updateCrumb(); updateDock();
  }

  /* ============================================================ 4. 右侧本草证据 */
  var tabState = { herb: '古籍', oracle: '字义' };
  function booksOf(herb) {
    var lit = (typeof HERB_LITERATURE !== 'undefined' && HERB_LITERATURE[herb]) || null;
    if (!lit) return [];
    return ['diannan', 'bencao', 'clinical'].filter(function (k) { return lit[k]; }).map(function (k) { return lit[k]; });
  }
  function bookMeta(title) {
    var t = String(title || '');
    if (t.indexOf('本草纲目') >= 0) return '明 · 李时珍';
    if (t.indexOf('滇南本草') >= 0) return '明 · 兰茂';
    if (t.indexOf('神农本草经') >= 0) return '先秦至汉 · 佚名';
    return '教材与文献';
  }
  function evidenceTabHtml(herb, info, tab) {
    if (tab === '古籍') {
      var books = booksOf(herb);
      if (!books.length) return '<div class="tui-book"><h3>古籍文献<small>待补充</small></h3><p class="tui-src">本项目尚未录入该药材的古籍引文。</p></div>';
      return books.map(function (b, i) {
        var isClinical = (b.title || '').indexOf('临床') >= 0;
        if (isClinical) {
          return '<article class="tui-clinical"><h3>' + esc(b.title) + '</h3><p>' + esc(b.quote || '') + '</p>' +
            (b.note ? '<p class="foot">' + esc(b.note) + '。科普展示不替代诊疗。</p>' : '') + '</article>';
        }
        return '<article class="tui-book"><h3>' + esc(b.title) + '<span>' + esc(bookMeta(b.title)) + '</span></h3>' +
          '<p class="tui-quote">' + fmtQuote(b.quote || '') + '</p>' +
          (b.note ? '<p class="tui-src">' + esc(b.note) + '</p>' : '') + '</article>';
      }).join('');
    }
    if (tab === '炮制') {
      var flow = [];
      try { flow = (typeof WORKSHOP_FLOW !== 'undefined' && WORKSHOP_FLOW[herb]) || []; } catch (e) {}
      var procRows = [];
      ((info.tabs || []).filter(function (t) { return t.k === '炮制'; })[0] || {}).rows &&
        (procRows = ((info.tabs || []).filter(function (t) { return t.k === '炮制'; })[0] || {}).rows || []);
      var html = '';
      if (flow.length) {
        html += '<p class="tui-lead">' + esc(info.name) + '的炮制工艺流程。点击任一步骤，在中央 3D 标本上观看对应工序。</p>';
        html += '<ol class="tui-steps">' + flow.map(function (s, i) {
          return '<li><button class="tui-step" type="button" data-icon="' + esc(s.icon) + '">' +
            '<span class="num">' + (i + 1) + '</span><b>' + esc(s.zh || s.k) + '<em>' + esc(s.en || '') + '</em></b>' +
            '<p>' + esc(s.why || '') + '</p><span class="go">在 3D 中观看 →</span></button></li>';
        }).join('') + '</ol>';
        html += '<div class="tui-notice calm"><b>观看提示：</b>进入 3D 炮制演示后，可用部位卡关闭本页返回全株。演示动画不自动播放声音。</div>';
      } else {
        html += '<p class="tui-lead">' + esc(info.name) + '的炮制要点（据《中药学》教材整理）。</p>';
        if (procRows.length) {
          html += '<div class="tui-book"><h3>炮制与用法<small>Processing</small></h3>' + procRows.map(function (r) {
            return '<p class="tui-quote" style="margin-bottom:10px">' + esc(r[0]) + '　' + esc(r[2]) + '</p>';
          }).join('') + '</div>';
        }
        html += '<div class="tui-notice calm"><b>素材说明：</b>该药材的 3D 炮制分步演示尚未制作，当前仅提供教材文字与操作要点，不播放替代动画。</div>';
      }
      return html;
    }
    if (tab === '观察') {
      var hasSec = !!OBS_SPEC[herb] && !!OBS_SPEC[herb].section;
      var obs = [
        ['切', '切面', 'Cross-section', hasSec ? '结构示意图' : '素材待补充', 'section'],
        ['微', '显微', 'Microscopy', '素材待补充', 'micro'],
        ['品', '品种对比', 'Comparison', '素材待补充', 'compare'],
        ['部', '部位', 'Parts', '根及根茎等', 'parts']
      ];
      return '<p class="tui-lead">在观察页中查看' + esc(info.name) + '的切面、显微、品种与药用部位资料；标注位置由项目数据给出。</p>' +
        '<div class="tui-obslinks">' + obs.map(function (o) {
          return '<button class="tui-obsrow" type="button" data-obs="' + o[4] + '"><span class="ic">' + o[0] + '</span>' +
            '<span><b>' + o[1] + '</b><i>' + o[2] + '</i></span><span class="state">' + o[3] + ' →</span></button>';
        }).join('') + '</div>' +
        '<button class="tui-cta" id="tuiCtaObserve2" type="button"><span>进入细节观察</span><span class="arrow">→</span></button>' +
        '<div class="tui-notice jade"><b>素材说明：</b>无真实照片的栏目以「素材待补充」明示，不使用 AI 图或错误物种图片代替鉴定图。</div>';
    }
    if (tab === '研究') {
      var rs = TUI_RESEARCH[herb];
      var targetPart = '';
      try { var mi = (typeof MED_INFO !== 'undefined' && MED_INFO[herb]) || null; if (mi && mi.text) targetPart = mi.text; } catch (e) {}
      if (!targetPart) targetPart = String((TUI_META[herb] || {}).originCn || info.origin || '').split('·').pop().trim() || '药用部位';
      var idNote = (info.rows && (info.rows.filter(function (r) { return r[0] === '鉴别'; })[0] || [])[2]) || '';
      var html = '<div class="tui-book"><h3>研究对象<small>Target part</small></h3><p class="tui-quote">' + esc(targetPart) + '</p>' +
        (idNote ? '<p class="tui-src">药材鉴别要点：' + esc(idNote) + '</p>' : '') +
        '<p class="tui-src">现代研究资料所涉部位主要为药用部位，不套用于叶、果等其他部位。</p></div>';
      if (rs) {
        html += '<div class="tui-research-formula"><div class="f-txt">' + esc(rs.formula) + '</div>' +
          '<img src="' + esc(structImgUrl(herb)) + '" alt="指标成分结构示意" loading="lazy" onerror="this.style.display=\'none\'"></div>';
        html += '<div class="tui-book"><h3>指标成分<small>Compounds</small></h3><p class="tui-src">' + esc(rs.note) + '</p></div>';
      } else {
        html += '<div class="tui-book"><h3>指标成分<small>Compounds</small></h3><p class="tui-src">该药材的现代研究成分资料尚未录入（待补充），此处不生成或推断任何成分结论。</p></div>';
      }
      return html + '<div class="tui-notice calm"><b>证据边界：</b>以上为科普展示所用的成分结构资料，不构成疗效结论；科普内容不替代医师诊断与用药。</div>';
    }
    return '';
  }
  function structImgUrl(herb) {
    try {
      if (typeof structureFileFor === 'function' && typeof structureAssetUrl === 'function') {
        return structureAssetUrl(structureFileFor(herb, 'root'), false);
      }
    } catch (e) {}
    return 'libs/struct_rg1.png';
  }
  function tuiRenderEvidence() {
    if (!document.body.classList.contains('tui')) return;   // 中药厅已回到原版界面
    var box = $('lcBody'); if (!box) return;
    var card = $('literatureCard'); if (card) { card.classList.add('tui-panel'); card.style.top = ''; card.style.maxHeight = ''; }
    var herb = curHerbName(), info = curHerbInfo();
    var tab = tabState.herb;
    var tabs = [['古籍', '古籍'], ['炮制', '炮制'], ['观察', '观察'], ['研究', '研究']];
    var html = '<div class="tui-eyebrow"><span class="cn">本草证据</span><span class="en">HERB EVIDENCE</span></div>' +
      '<div class="tui-tabs" role="tablist">' + tabs.map(function (t) {
        return '<button class="tui-tab' + (tab === t[0] ? ' on' : '') + '" type="button" role="tab" data-tab="' + t[0] + '" aria-selected="' + (tab === t[0]) + '">' + t[1] + '</button>';
      }).join('') + '</div>' +
      '<div class="tui-scroll" id="tuiEvidenceScroll">' + (info ? evidenceTabHtml(herb, info, tab) : '<div class="tui-empty">证据资料待补充。</div>') + '</div>';
    box.innerHTML = html;
    box.querySelectorAll('.tui-tab').forEach(function (b) {
      b.addEventListener('click', function () { tabState.herb = b.dataset.tab; tuiRenderEvidence(); });
    });
    box.querySelectorAll('.tui-step').forEach(function (b) {
      b.addEventListener('click', function () { tuiRunProcess(b.dataset.icon, b); });
    });
    box.querySelectorAll('.tui-obsrow').forEach(function (b) {
      b.addEventListener('click', function () { openObserve(b.dataset.obs); });
    });
    var c2 = $('tuiCtaObserve2'); if (c2) c2.addEventListener('click', function () { openObserve('section'); });
  }
  function tuiRunProcess(icon, btn) {
    var herb = curHerbName();
    var flow = [];
    try { flow = (typeof WORKSHOP_FLOW !== 'undefined' && WORKSHOP_FLOW[herb]) || []; } catch (e) {}
    if (!flow.length) { toast('该药材的 3D 炮制分步演示待补充，详见教材要点。'); return; }
    var step = flow.filter(function (s) { return s.icon === icon; })[0] || flow[0];
    if (btn) { var all = document.querySelectorAll('.tui-step.on'); all.forEach(function (x) { x.classList.remove('on'); }); btn.classList.add('on'); }
    try {
      if (typeof openProcessingView === 'function') openProcessingView(step.icon);
      setState('focus');
    } catch (e) { toast('无法启动炮制演示，请稍后重试。'); }
  }

  /* ============================================================ 5. 药材选择弹层 */
  function ensureOverlay(id, inner) {
    var ov = $(id);
    if (ov) return ov;
    ov = document.createElement('div');
    ov.id = id; ov.className = 'tui-overlay'; ov.setAttribute('aria-hidden', 'true');
    ov.innerHTML = inner;
    document.body.appendChild(ov);
    return ov;
  }
  function openPicker() {
    var ov = $('tuiPickerModal');
    if (!ov) {
      ov = ensureOverlay('tuiPickerModal',
        '<div class="tui-scrim" data-close="1"></div>' +
        '<section class="tui-picker" role="dialog" aria-modal="true" aria-labelledby="tuiPickerTitle">' +
          '<header class="tui-picker-head"><h2 class="tui-picker-title" id="tuiPickerTitle">选择药材<span>HERB LIST</span></h2>' +
          '<button class="tui-round" type="button" data-close="1" aria-label="关闭">×</button></header>' +
          '<div class="tui-picker-grid" id="tuiPickerGrid"></div>' +
          '<footer class="tui-picker-foot"><span>选择后切换至对应标本页，并重置视角与选中部位</span>' +
          '<button class="tui-link" type="button" id="tuiCatBtn">中药分类 · 21 类 →</button></footer>' +
        '</section>');
      ov.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-close')) closePicker();
      });
      $('tuiCatBtn').addEventListener('click', function () {
        closePicker();
        var hp = $('hpLibrary');
        if (hp) hp.click();
      });
    }
    var cur = curHerbName();
    $('tuiPickerGrid').innerHTML = HERB_LIST.map(function (h) {
      return '<button class="tui-opt' + (h.id === cur ? ' on' : '') + '" type="button" data-herb="' + h.id + '">' +
        '<span class="tui-seal">' + h.seal + '</span>' +
        '<span class="tui-opt-main"><span class="tui-opt-name">' + esc(h.name) + '</span>' +
        '<span class="tui-opt-latin">' + esc(h.latin) + '</span>' +
        '<span class="tui-opt-desc' + (h.toxic ? ' toxic' : '') + '">' + esc(h.desc) + '</span></span></button>';
    }).join('');
    $('tuiPickerGrid').querySelectorAll('.tui-opt').forEach(function (b) {
      b.addEventListener('click', function () { pickHerb(b.dataset.herb); });
    });
    openOverlay(ov);
    var first = ov.querySelector('.tui-opt.on') || ov.querySelector('.tui-opt'); if (first) first.focus();
  }
  function pickHerb(id) {
    closePicker();
    var h = HERB_LIST.filter(function (x) { return x.id === id; })[0];
    try {
      if (isFn('setHerb')) window.setHerb(id);
    } catch (e) { console.warn('[tui] setHerb failed', e); }
    resetPartSelection();
    if (h) toast('已切换至 · ' + h.name);
  }
  function resetPartSelection() {
    try {
      if (isFn('resetHerbView')) window.resetHerbView();
      if (isFn('resetHerbZoom')) window.resetHerbZoom();
    } catch (e) {}
  }
  function closePicker() {
    closeOverlay($('tuiPickerModal'));
  }
  function openOverlay(ov) {
    if (!ov) return;
    if (ov._closeTimer) { clearTimeout(ov._closeTimer); ov._closeTimer = 0; }
    ov._onClosed = null;
    ov.classList.remove('closing');
    ov.classList.add('open');
    ov.setAttribute('aria-hidden', 'false');
    updatePageState();
  }
  function closeOverlay(ov, onClosed) {
    if (!ov || !ov.classList.contains('open')) return;
    ov.classList.remove('open');
    ov.classList.add('closing');
    ov.setAttribute('aria-hidden', 'true');
    clearTimeout(ov._closeTimer);
    ov._onClosed = (typeof onClosed === 'function') ? onClosed : null;
    ov._closeTimer = setTimeout(function () {
      ov.classList.remove('closing');
      ov._closeTimer = 0;
      var cb = ov._onClosed; ov._onClosed = null;
      if (cb) { try { cb(); } catch (e) { console.warn('[tui] overlay onClosed', e); } }
    }, 340);   // 与 tuiFadeOut .28s / tuiSink .30s 对齐并留一点余量，让退场动画走完整
    updatePageState();
  }

  /* ============================================================ 6. 字形选择弹层（甲骨厅） */
  // 字库 1062 项一次全量建 DOM 会在开场动画期间造成掉帧：改为分批渲染（每批 36 项，
  // 滚到底自动续载）+ 事件委托（只绑一个 click），首屏先渲染 3 批（108 项）保证一定可滚动。
  var glyphGridList = [];
  var glyphGridShown = 0;
  var glyphGridQuery = null;
  var GLYPH_CHUNK = 36;
  var GLYPH_FIRST_MIN = 108;
  function glyphOptHtml(g, cur) {
    return '<button class="tui-gopt' + (cur && cur.ch === g.ch ? ' on' : '') + '" type="button" data-ch="' + esc(g.ch) + '">' +
      '<span class="gg">' + esc(glyphCharOf(g)) + '</span><span class="gn">' + esc(g.ch) + '</span></button>';
  }
  function appendGlyphGridChunk() {
    var grid = $('tuiGlyphGrid'); if (!grid || glyphGridShown >= glyphGridList.length) return;
    var cur = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null;
    var end = Math.min(glyphGridList.length, glyphGridShown + GLYPH_CHUNK);
    grid.insertAdjacentHTML('beforeend', glyphGridList.slice(glyphGridShown, end).map(function (g) { return glyphOptHtml(g, cur); }).join(''));
    glyphGridShown = end;
  }
  // 打开后若首屏可滚动余量不足 200px（或临界溢出），继续补批直到能顺畅滚动。
  // 必须留余量：首屏测量若只超出十几像素，等甲骨字体就绪/动画结束行高收缩后又会变成不可滚动。
  function fillGlyphGridToScroll() {
    var ov = $('tuiGlyphModal'); if (!ov || !ov.classList.contains('open')) return;
    var grid = $('tuiGlyphGrid'); if (!grid) return;
    var pk = ov.querySelector('.tui-picker'); if (!pk) return;
    var guard = 0;
    while (glyphGridShown < glyphGridList.length && pk.clientHeight > 0 &&
           pk.scrollHeight < pk.clientHeight + 200 && guard++ < 60) appendGlyphGridChunk();
  }
  function syncGlyphGridSelection() {
    var grid = $('tuiGlyphGrid'); if (!grid) return;
    var cur = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null;
    grid.querySelectorAll('.tui-gopt').forEach(function (b) {
      b.classList.toggle('on', !!(cur && b.dataset.ch === cur.ch));
    });
  }
  function openGlyphPicker() {
    var ov = $('tuiGlyphModal');
    if (!ov) {
      ov = ensureOverlay('tuiGlyphModal',
        '<div class="tui-scrim" data-close="1"></div>' +
        '<section class="tui-picker" role="dialog" aria-modal="true" aria-labelledby="tuiGlyphTitle">' +
          '<header class="tui-picker-head"><h2 class="tui-picker-title" id="tuiGlyphTitle">选择甲骨字形<span>ORACLE GLYPHS</span></h2>' +
          '<button class="tui-round" type="button" data-close="1" aria-label="关闭">×</button></header>' +
          '<input class="tui-glyph-search" id="tuiGlyphSearch" type="search" placeholder="搜索：字 / 拼音 / 释义（如 心、xin、脏腑）" autocomplete="off">' +
          '<div class="tui-glyph-grid" id="tuiGlyphGrid"></div>' +
          '<footer class="tui-picker-foot"><span>仅列出项目内置甲骨文字形库中已收录的字形；未收录者不作甲骨字展示</span></footer>' +
        '</section>');
      ov.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-close')) closeGlyphPicker();
      });
      $('tuiGlyphSearch').addEventListener('input', function () { renderGlyphGrid(this.value); });
      var gridEl = $('tuiGlyphGrid');
      gridEl.addEventListener('click', function (e) {
        var b = e.target && e.target.closest ? e.target.closest('.tui-gopt') : null;
        if (!b || !gridEl.contains(b)) return;
        var ch = b.dataset.ch;
        var spec = glyphGridList.filter(function (g) { return g.ch === ch; })[0];
        if (!spec) return;
        // 先让弹层退场动画完整跑完，再切换字形/重绘面板 —— 否则选字时的粒子重算与
        // 面板重绘发生在退场动画中途，会让退出看起来卡顿、不完整。
        closeGlyphPicker(function () {
          try {
            // sampleGlyph3D 的包装器会统一触发面板重绘（同一帧内多次调用会合并）
            if (typeof sampleGlyph3D === 'function') sampleGlyph3D(spec, false, true);
          } catch (err) { console.warn('[tui] sampleGlyph3D failed', err); }
        });
      });
      var pickerEl = ov.querySelector('.tui-picker');
      pickerEl.addEventListener('scroll', function () {
        if (pickerEl.scrollTop + pickerEl.clientHeight >= pickerEl.scrollHeight - 240) appendGlyphGridChunk();
      }, { passive: true });
      // 鼠标滚轮兜底：即便某次临界状态下未产生 scroll 事件，向下滚动接近底部也主动续载
      pickerEl.addEventListener('wheel', function (e) {
        if (e.deltaY > 0 && pickerEl.scrollHeight - pickerEl.scrollTop - pickerEl.clientHeight < 480) appendGlyphGridChunk();
      }, { passive: true });
    }
    var s = $('tuiGlyphSearch'); if (s) s.value = '';
    var pk = ov.querySelector('.tui-picker');
    var gridEl = $('tuiGlyphGrid');
    // 上次渲染的就是默认全量列表且节点还在 → 复用现有 DOM，只同步选中态：
    // 重建上百个字形按钮会让开场第一帧变卡（浏览器还要重新排版/光栅化字形）。
    if (gridEl && gridEl.firstElementChild && glyphGridQuery === '') {
      syncGlyphGridSelection();
    } else {
      renderGlyphGrid('');
    }
    if (pk) pk.scrollTop = 0;
    openOverlay(ov);
    fillGlyphGridToScroll();
    // 首次打开时自定义甲骨字体可能尚未就绪、上浮动画也未结束：在字体与动画稳定后复查补批，
    // 防止初次测得的临界溢出在布局稳定后消失、导致停在首屏批次数且滚轮划不动。
    [80, 400, 900, 1800].forEach(function (ms) {
      setTimeout(function () { fillGlyphGridToScroll(); }, ms);
    });
    if (document.fonts && document.fonts.ready && !openGlyphPicker._fontHooked) {
      openGlyphPicker._fontHooked = true;
      document.fonts.ready.then(function () { fillGlyphGridToScroll(); });
    }
    // 搜索框聚焦等到开场动画走完，避免动画途中触发键盘/滚动导致卡顿
    if (s) setTimeout(function () { try { s.focus(); } catch (e) {} }, 560);
  }
  function renderGlyphGrid(q) {
    var grid = $('tuiGlyphGrid'); if (!grid) return;
    var all = [];
    try { all = (typeof ORACLE_GLYPHS !== 'undefined' && ORACLE_GLYPHS) || []; } catch (e) {}
    var cur = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null;
    var qq = String(q || '').trim().toLowerCase();
    var pool = all.filter(function (g) { return !g.hidden; });
    var list;
    if (!qq) {
      list = pool;   // 默认列出完整字库（与旧版字形面板一致），不再只显示精选字
    } else {
      list = pool.filter(function (g) {
        return (g.ch && String(g.ch).toLowerCase().indexOf(qq) >= 0) || (g.py && g.py.indexOf(qq) >= 0) || (g.intro && g.intro.indexOf(qq) >= 0) || (g.tag && g.tag.indexOf(qq) >= 0);
      });
    }
    glyphGridList = list;
    glyphGridShown = 0;
    glyphGridQuery = qq;
    if (!list.length) { grid.innerHTML = '<div class="tui-empty" style="grid-column:1/-1">未找到匹配的字形。请尝试其它关键词。</div>'; return; }
    var end = Math.min(list.length, GLYPH_FIRST_MIN);
    grid.innerHTML = list.slice(0, end).map(function (g) { return glyphOptHtml(g, cur); }).join('');
    glyphGridShown = end;
  }
  function glyphCharOf(g) {
    try { return g && g.code ? String.fromCodePoint(parseInt(g.code.slice(1), 16)) : (g ? g.ch : ''); } catch (e) { return g ? g.ch : ''; }
  }

  /* ---------------------------------------------------- 字形流变数据（按需加载）
     glyph_evolution.js（站点根目录，nginx 对其启用 gzip）由 build_evolution.py 生成：
     金文 / 篆书 / 隶书 各取一个代表字形（汉典为主、甲骨文AI协同平台补缺）。只在甲骨厅加载。 */
  var evoState = 0;
  function ensureEvolution() {
    if (window.GLYPH_EVOLUTION) return;
    if (evoState === 1) return;
    evoState = 1;
    var s = document.createElement('script');
    s.src = 'glyph_evolution.js?v=2';
    s.async = true;
    s.onload = function () {
      evoState = 2;
      try {
        if (document.body.classList.contains('tui') && !document.body.classList.contains('herb-mode')) scheduleOracleRender();
      } catch (e) {}
    };
    s.onerror = function () { evoState = 0; console.warn('[tui] 字形流变数据加载失败'); };
    (document.head || document.body).appendChild(s);
  }
  function evoData(ch) {
    var all = window.GLYPH_EVOLUTION || null;
    return (all && ch && all[ch]) || null;
  }
  /* ---------------------------------------------------- 汉典字书释义（按需加载）
     zdic_text.js（站点根目录）由 build_zdic_text.py 从 crawl_zdic_text.py 抓取的
     汉典页面解析生成：基本解释 / 详细解释 / 说文解字 / 康熙字典 / 音韵方言。
     与字形流变数据一样，只在甲骨厅加载；加载完成后自动重绘当前字的面板。 */
  var zdicState = 0;   // 0 未开始 · 1 加载中 · 2 已就绪 · 3 加载失败
  function ensureZdicText() {
    if (window.GLYPH_ZDIC) { zdicState = 2; return; }
    if (zdicState === 1 || zdicState === 2) return;
    if (zdicState === 3) return;   // 失败后不在每次重绘时反复重试；刷新页面可再试
    zdicState = 1;
    var s = document.createElement('script');
    s.src = 'zdic_text.js?v=1';
    s.async = true;
    s.onload = function () {
      zdicState = 2;
      try {
        if (document.body.classList.contains('tui') && !document.body.classList.contains('herb-mode')) scheduleOracleRender();
      } catch (e) {}
    };
    s.onerror = function () { zdicState = 3; console.warn('[tui] 汉典字书释义数据加载失败'); };
    (document.head || document.body).appendChild(s);
  }
  function zdicData(ch) {
    var all = window.GLYPH_ZDIC || null;
    return (all && ch && all[ch]) || null;
  }
  function zdicLoadingHtml() {
    if (window.GLYPH_ZDIC) return null;
    if (zdicState === 0) ensureZdicText();
    if (zdicState === 3) return '<div class="tui-empty">汉典字书释义数据加载失败，请刷新页面重试。</div>';
    return '<div class="tui-empty">正在载入汉典字书释义…</div>';
  }
  function zdicMissingHtml(g) {
    var load = zdicLoadingHtml(); if (load) return load;
    return '<div class="tui-empty">暂无「' + esc(g.ch) + '」的汉典字书释义（字书数据仅收录项目字形库中的字）。</div>';
  }
  function zdicSectionHtml(g, d, section) {
    var load = zdicLoadingHtml(); if (load) return load;
    return '<div class="tui-empty">汉典「' + esc(g.ch) + '」页未收' + esc(section) + '内容。</div>';
  }
  function curScript() {
    try { return (typeof curGlyphScript !== 'undefined' && curGlyphScript) || 'oracle'; } catch (e) { return 'oracle'; }
  }
  // 流变字形的 SVG 内容：普通字形直接填路径；拓片型（ev.inv）用反相蒙版
  // （evoInvMaskURL 来自 gesture3d.html，返回白色字口笔画 PNG，靠 CSS mask 取 currentColor 着色）
  function evoGlyphInner(ev, key) {
    if (ev.inv) {
      var url = (typeof evoInvMaskURL === 'function') ? evoInvMaskURL(ev, key) : '';
      if (url) return '<i class="evo-inv" aria-hidden="true" style="-webkit-mask-image:url(' + url + ');mask-image:url(' + url + ')"></i>';
    }
    var paths = ev.p.map(function (d) { return '<path d="' + esc(d) + '"/>'; }).join('');
    return '<svg viewBox="' + esc(ev.v || '0 0 400 400') + '" aria-hidden="true" focusable="false">' + paths + '</svg>';
  }
  function evoNodeHtml(ch, key, label) {
    var ev = evoData(ch) && evoData(ch)[key];
    if (!ev || !ev.p || !ev.p.length) return '';
    var cur = curScript() === key;
    return '<button type="button" class="node' + (cur ? ' cur' : '') + '" data-script="' + key + '" title="点击：粒子聚形为' + esc(label) + '">' +
      '<span class="g evo">' + evoGlyphInner(ev, ch + ':' + key) + '</span>' +
      '<span class="l">' + esc(label) + '</span></button>';
  }
  function evoAxisHtml(g, rec) {
    var ch = g && g.ch ? g.ch : '';
    var cur = curScript();
    var html = '';
    if (rec) html += '<button type="button" class="node' + (cur === 'oracle' ? ' cur' : '') + '" data-script="oracle" title="点击：粒子聚形为甲骨文"><span class="g">' + esc(glyphCharOf(g)) + '</span><span class="l">甲骨</span></button>';
    html += evoNodeHtml(ch, 'jinwen', '金文');
    html += evoNodeHtml(ch, 'zhuanshu', '篆书');
    html += evoNodeHtml(ch, 'lishu', '隶书');
    html += '<button type="button" class="node' + (cur === 'kaishu' ? ' cur' : '') + '" data-script="kaishu" title="点击：粒子聚形为楷书"><span class="g regular">' + esc(ch) + '</span><span class="l">楷书</span></button>';
    return '<div class="tui-evo">' + html + '</div>';
  }
  // 非甲骨书体的方框简介：优先取《说文解字》本条（与「说文」Tab 同一份数据），
  // 没有说文条目时退回汉典本义 / 基本解释；都取不到才退回来源说明。
  function shuowenBrief(zd) {
    if (!zd) return null;
    var sw = zd.sw || [];
    for (var i = 0; i < sw.length; i++) {
      var b = sw[i], h = b.h || '';
      if (h.indexOf('说文解字') === 0 && h.indexOf('说文解字注') !== 0 && b.p && b.p.length) {
        var full = b.p.join(' ');
        var m = full.match(/^[^。]*。[^。]*。/);
        var q = m ? m[0] : (full.length > 42 ? full.slice(0, 42) + '…' : full);
        var loc = '';
        var hm = h.match(/【([^】]+)】.*【([^】]+)】/);
        if (hm) loc = hm[1] + ' · ' + hm[2];
        return { q: q.trim(), full: full, src: '《说文》' + (loc ? ' · ' + loc : '') };
      }
    }
    if (zd.ety) return { q: zd.ety, full: zd.ety, src: '汉典 · 详细解释' };
    if (zd.jb && zd.jb[0] && zd.jb[0].i && zd.jb[0].i[0]) {
      var d = zd.jb[0].i[0][0] || '';
      if (d) return { q: d, full: d, src: '汉典 · 基本解释' };
    }
    return null;
  }
  function briefMetaHtml(title, brief, fallback) {
    if (brief) {
      return '<b>' + esc(title) + '</b>' +
        '<span class="gb-brief" title="' + esc(brief.full) + '">' + esc(brief.q) + '</span>' +
        '<small class="gb-brief-src">' + esc(brief.src) + '</small>';
    }
    return '<b>' + esc(title) + '</b>' + esc(fallback || '取自字形流变资料');
  }
  // 左上字形方框：随当前粒子书体切换显示的字形（甲骨 / 金文 / 篆书 / 隶书 / 楷书）
  function glyphBoxHtml(g, rec, isText, zd) {
    var sc = curScript();
    var labels = { jinwen: '金文', zhuanshu: '篆书', lishu: '隶书' };
    if (labels[sc]) {
      var ev = evoData(g.ch) && evoData(g.ch)[sc];
      if (ev && ev.p && ev.p.length) {
        return '<div class="tui-glyphbox"><button type="button" class="gb-glyph evo gb-replay" title="点击重新聚形" aria-label="重新聚形">' + evoGlyphInner(ev, g.ch + ':' + sc) + '</button>' +
          '<div class="gb-meta">' + briefMetaHtml(labels[sc] + '字形', shuowenBrief(zd)) + '</div></div>';
      }
    }
    if (sc === 'kaishu') {
      var kch = [...String(g.ch || '')][0] || '';
      var kMeta = isText
        ? '<b>未见可靠甲骨著录</b>现代楷书示意<br>非商代甲骨字形'
        : briefMetaHtml('楷书字形', shuowenBrief(zd));
      return '<div class="tui-glyphbox"><button type="button" class="gb-glyph modern gb-replay" title="点击重新聚形" aria-label="重新聚形">' + esc(isText ? g.ch : kch) + '</button>' +
        '<div class="gb-meta">' + kMeta + '</div></div>';
    }
    // 甲骨字形：与其它书体统一，方框里显示《说文》本条（不再显示码位/待核校那几行）
    if (!isText) {
      return '<div class="tui-glyphbox"><button type="button" class="gb-glyph gb-replay' + (rec ? '' : ' modern') + '" title="点击重新聚形" aria-label="重新聚形">' +
        esc(rec ? glyphCharOf(g) : g.ch) + '</button>' +
        '<div class="gb-meta">' + briefMetaHtml('甲骨字形', shuowenBrief(zd), '字形取自项目字库') + '</div></div>';
    }
    // 楷体示意字（字库未收）：没有甲骨字形与说文条目，保留如实说明
    return '<div class="tui-glyphbox"><button type="button" class="gb-glyph modern gb-replay" title="点击重新聚形" aria-label="重新聚形">' + esc(g.ch) + '</button>' +
      '<div class="gb-meta"><b>未见可靠甲骨著录</b>现代楷书示意<br>非商代甲骨字形</div></div>';
  }
  // 点击流变书体节点：粒子目标换成该书的字形并立刻聚形一次（与「重新聚形」同一节奏）
  function pickGlyphScript(script) {
    var ok = false;
    try { ok = (typeof setGlyphScript === 'function') ? setGlyphScript(script) : false; } catch (e) { console.warn('[tui] setGlyphScript failed', e); }
    if (!ok) { toast('该字形暂时无法聚形'); return; }
    try { tuiReplayGather(); } catch (e) {}
  }

  /* ---------------------------------------------------- 汉典字书释义渲染（右栏） */
  function zdicReadHtml(rd, multi) {
    if (!(multi || rd.py || rd.zy)) return '';
    return '<p class="tui-zd-read">' + esc(rd.py || '') + (rd.zy ? ' <i>' + esc(rd.zy) + '</i>' : '') + '</p>';
  }
  function zdicYiyiHtml(g) {
    var d = zdicData(g.ch);
    if (!d) return zdicMissingHtml(g);
    var h = '';
    if (d.jb && d.jb.length) {
      h += '<div class="tui-book"><h3>基本解释<small>汉典</small></h3>';
      d.jb.forEach(function (rd) {
        h += zdicReadHtml(rd, d.jb.length > 1);
        h += '<ol class="tui-zd-defs">' + (rd.i || []).map(function (it) {
          var s = '<li><span class="d">' + esc(it[0] || '') + '</span>';
          if (it[1]) s += '<span class="eg"><b>例</b>' + esc(it[1]) + '</span>';
          return s + '</li>';
        }).join('') + '</ol>';
      });
      h += '</div>';
    }
    if (d.xx && d.xx.length) {
      h += '<div class="tui-book"><h3>详细解释<small>本义 · 书证</small></h3>';
      d.xx.forEach(function (rd) {
        h += zdicReadHtml(rd, d.xx.length > 1);
        (rd.p || []).forEach(function (pos) {
          if (pos.p) h += '<div class="tui-zd-pos"><span class="badge">' + esc(pos.p) + '</span></div>';
          h += '<ol class="tui-zd-defs">' + (pos.i || []).map(function (it) {
            var s = '<li>' + (it.d ? '<span class="d">' + esc(it.d) + '</span>' : '');
            (it.c || []).forEach(function (c) {
              s += '<span class="cite">' + esc(c[0] || '') + (c[1] ? ' —— ' + esc(c[1]) : '') +
                (c[2] ? ' <i>' + esc(c[2]) + '</i>' : '') + '</span>';
            });
            if (it.e) s += '<span class="eg"><b>例</b>' + esc(it.e) + '</span>';
            return s + '</li>';
          }).join('') + '</ol>';
        });
      });
      h += '</div>';
    }
    if (!h) return zdicSectionHtml(g, d, '字义');
    h += '<p class="tui-zd-source">来源：汉典 zdic.net「基本解释 / 详细解释」。释义为字书汇编，具体以原书为准。</p>';
    return h;
  }
  function zdicShuowenHtml(g) {
    var d = zdicData(g.ch);
    if (!d) return zdicMissingHtml(g);
    if (!d.sw || !d.sw.length) return zdicSectionHtml(g, d, '说文解字');
    var notes = [], sw = [], dz = [];
    d.sw.forEach(function (b) {
      if (!b.h) notes.push(b);
      else if (b.h.indexOf('说文解字注') === 0) dz.push(b);
      else sw.push(b);
    });
    var h = '';
    // 字形信息（汉典头部：部首/笔画/Unicode/结构/字形分析）放在「说文」Tab 开头
    var m = d.m || {};
    var mRows = [];
    var bits = [];
    if (m.bs) bits.push(m.bs + '部');
    if (m.bw !== undefined && m.bw !== '' && m.bw !== '0') bits.push('部外 ' + m.bw + ' 画');
    if (m.zb) bits.push('总笔画 ' + m.zb);
    if (m.uni) bits.push(m.uni);
    if (bits.length) mRows.push(['部首笔画', bits.join(' · ')]);
    if (m.jg) mRows.push(['字形结构', m.jg]);
    if (m.fx) mRows.push(['字形分析', m.fx]);
    if (mRows.length) {
      h += '<div class="tui-book"><h3>字形分析<small>汉典</small></h3><div class="tui-zd-kv">' +
        mRows.map(function (r) { return '<div class="k">' + esc(r[0]) + '</div><div class="v">' + esc(r[1]) + '</div>'; }).join('') +
        '</div></div>';
    }
    notes.forEach(function (b) {
      (b.p || []).forEach(function (p) { h += '<p class="tui-src">' + esc(p) + '</p>'; });
    });
    function blkList(list, title) {
      var s = '';
      list.forEach(function (b) {
        if (b.h && b.h !== title) s += '<h4 class="tui-zd-h">' + esc(b.h) + '</h4>';
        (b.p || []).forEach(function (p) { s += '<p class="tui-quote">' + esc(p) + '</p>'; });
      });
      return s;
    }
    if (sw.length) {
      h += '<div class="tui-book"><h3>说文解字<small>东汉 · 许慎</small></h3>' + blkList(sw, '说文解字') + '</div>';
    }
    if (dz.length) {
      h += '<div class="tui-book"><h3>说文解字注<small>清 · 段玉裁</small></h3>' + blkList(dz, '说文解字注') + '</div>';
    }
    if (!h) return zdicSectionHtml(g, d, '说文解字');
    h += '<div class="tui-notice calm"><b>说明：</b>《说文解字》分析的是小篆字形，段注为清代学者的引申考证，不能直接等同于甲骨文字形。</div>';
    h += '<p class="tui-zd-source">来源：汉典 zdic.net「说文解字」；以原书为准。</p>';
    return h;
  }
  function zdicKangxiHtml(g) {
    var d = zdicData(g.ch);
    if (!d) return zdicMissingHtml(g);
    if (!d.kx || !d.kx.length) return zdicSectionHtml(g, d, '康熙字典');
    var h = '';
    d.kx.forEach(function (b) {
      var hasP = b.p && b.p.length;
      if (b.r && /^[（(].*未收录/.test(b.r) && !hasP) {
        h += '<p class="tui-src">' + esc(b.r) + '</p>';
        return;
      }
      if (!b.r && !hasP) return;
      h += '<div class="tui-book"><h3>康熙字典<small>清 · 张玉书等</small></h3>';
      if (b.r) h += '<p class="tui-zd-ref">' + esc(b.r) + '</p>';
      (b.p || []).forEach(function (p) { h += '<p class="tui-zd-para">' + esc(p) + '</p>'; });
      h += '</div>';
    });
    if (!h) return zdicSectionHtml(g, d, '康熙字典');
    h += '<p class="tui-zd-source">来源：汉典 zdic.net「康熙字典」；以原书为准。</p>';
    return h;
  }
  function zdicYinyunHtml(g) {
    var d = zdicData(g.ch);
    if (!d) return zdicMissingHtml(g);
    if (!d.yy || !d.yy.length) return zdicSectionHtml(g, d, '音韵方言');
    var rows = [];
    if (d.m && d.m.py) rows.push(['拼音', d.m.py]);
    if (d.m && d.m.zy) rows.push(['注音', d.m.zy]);
    d.yy.forEach(function (r) { rows.push(r); });
    var body = rows.map(function (r) {
      return '<div class="k">' + esc(r[0]) + '</div><div class="v">' + esc(r[1]) + '</div>';
    }).join('');
    return '<div class="tui-book"><h3>音韵方言<small>汉典</small></h3><div class="tui-zd-kv">' + body + '</div></div>' +
      '<p class="tui-zd-source">来源：汉典 zdic.net「音韵方言」；国际音标、中古音／上古音为学界拟音，仅供参考。</p>';
  }
  function closeGlyphPicker(onClosed) {
    closeOverlay($('tuiGlyphModal'), onClosed);
  }

  /* ============================================================ 7. 甲骨厅面板 */
  function buildOraclePanels() {
    if ($('tuiOracleLeft')) return;
    var l = document.createElement('aside');
    l.id = 'tuiOracleLeft'; l.className = 'tui-panel tui-left'; l.setAttribute('aria-label', '字形档案');
    var r = document.createElement('aside');
    r.id = 'tuiOracleRight'; r.className = 'tui-panel tui-right'; r.setAttribute('aria-label', '字书证据');
    document.body.appendChild(l); document.body.appendChild(r);
  }
  function oracleTabHtml(g, tab) {
    if (tab === '字义') return zdicYiyiHtml(g);
    if (tab === '说文') return zdicShuowenHtml(g);
    if (tab === '康熙') return zdicKangxiHtml(g);
    if (tab === '音韵') return zdicYinyunHtml(g);
    return '';
  }
  // 字库条目的自动占位文案（「甲骨文『X』，共 N 画。字形释义待学者详释。」等）
  // 这类条目改用汉典的字形本义 / 基本解释补位，不再展示占位句。
  function autoIntro(g) {
    var s = String((g && g.intro) || '').trim();
    var tag = String((g && g.tag) || '');
    if (!s) return true;
    if (/共\d+画|待学者详释|释义待考|暂无明确释义/.test(s)) return true;
    if (/^甲骨文·/.test(tag) && /^甲骨文『/.test(s)) return true;
    return false;
  }
  // 同一帧内的多次面板重绘请求合并成一次（sampleGlyph3D → showLabel 包装器会连续触发），
  // 避免点击字形时同步重绘多遍造成掉帧/卡顿。
  var oracleRenderRaf = 0;
  function scheduleOracleRender() {
    if (oracleRenderRaf) return;
    oracleRenderRaf = requestAnimationFrame(function () {
      oracleRenderRaf = 0;
      try {
        if (document.body.classList.contains('tui') && !document.body.classList.contains('herb-mode')) tuiRenderOracle();
      } catch (e) {}
    });
  }
  /* 右栏标签下划线的惯性滑动：欠阻尼弹簧（略有过冲与余速），
     连续点击时从当前速度/位置接着走；尊重系统的“减少动态效果”设置。 */
  var tabInkRaf = 0;
  function tabInkGeom(ink, btn) {
    var hr = ink.parentNode.getBoundingClientRect(), br = btn.getBoundingClientRect();
    var inset = br.height * 24 / 64;   // 与原 ::after 的 left/right: 24u 一致（标签高 64u）
    return { x: br.left - hr.left + inset, w: Math.max(0, br.width - inset * 2) };
  }
  function tabInkApply(ink, x, w) {
    ink.style.width = w.toFixed(2) + 'px';
    ink.style.transform = 'translate3d(' + x.toFixed(2) + 'px,0,0)';
  }
  function placeTabInk(ink, btn) {
    if (!ink || !btn) return;
    if (tabInkRaf) { cancelAnimationFrame(tabInkRaf); tabInkRaf = 0; }
    var t = tabInkGeom(ink, btn);
    ink._x = t.x; ink._w = t.w; ink._vx = 0; ink._vw = 0;
    ink._tx = t.x; ink._tw = t.w;
    tabInkApply(ink, t.x, t.w);
  }
  function slideTabInk(ink, btn) {
    if (!ink || !btn) return;
    var t = tabInkGeom(ink, btn);
    if ((window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) || typeof ink._x !== 'number') {
      placeTabInk(ink, btn); return;
    }
    ink._tx = t.x; ink._tw = t.w;
    if (tabInkRaf) cancelAnimationFrame(tabInkRaf);
    var last = performance.now();
    var k = 180, c = 17.5;
    var step = function (now) {
      var dt = Math.min(0.032, Math.max(0.001, (now - last) / 1000));
      last = now;
      var n = Math.max(1, Math.ceil(dt * 120)), h = dt / n;   // 固定子步，帧率不同手感一致
      for (var i = 0; i < n; i++) {
        ink._vx += (-k * (ink._x - ink._tx) - c * ink._vx) * h;
        ink._vw += (-k * (ink._w - ink._tw) - c * ink._vw) * h;
        ink._x += ink._vx * h; ink._w += ink._vw * h;
      }
      tabInkApply(ink, ink._x, ink._w);
      if (Math.abs(ink._x - ink._tx) < 0.12 && Math.abs(ink._vx) < 0.5 &&
          Math.abs(ink._w - ink._tw) < 0.12 && Math.abs(ink._vw) < 0.5) {
        ink._x = ink._tx; ink._w = ink._tw; ink._vx = 0; ink._vw = 0;
        tabInkApply(ink, ink._tx, ink._tw);
        tabInkRaf = 0; return;
      }
      tabInkRaf = requestAnimationFrame(step);
    };
    tabInkRaf = requestAnimationFrame(step);
  }
  function tuiRenderOracle() {
    if (!document.body.classList.contains('tui')) return;
    if (document.body.classList.contains('herb-mode')) return;
    var g = null;
    try { g = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null; } catch (e) {}
    if (!g) g = { ch: '心', py: 'xin', tag: '', intro: '', code: '' };
    var enMap = window.ORACLE_GLYPH_EN || {};
    var en = enMap[g.ch] || '';
    var isText = g.mode === 'text';
    var left = $('tuiOracleLeft'), right = $('tuiOracleRight');
    if (!left || !right) return;
    var rec = !isText && g.code;
    var zd = zdicData(g.ch);
    if (!zd) zdicLoadingHtml();   // 未加载时触发按需加载；加载完自动重绘
    var py = (zd && zd.m && zd.m.py) ? zd.m.py : (g.py || '');
    var tagGood = g.tag && !/^甲骨文·/.test(g.tag);
    // 释形：67 个精选字的项目人工润色说明保留；其余字优先改用汉典的「字形本义」
    // （详细解释开头的构形/本义注）或「基本解释」首条，不再展示「共 N 画」占位句。
    var rawIntro = String(g.intro || '').trim();
    var shixingKey = '释形', shixingTxt = '', shixingSub = '';
    if (g.curated && rawIntro) {
      shixingTxt = rawIntro;
    } else if (isText) {
      shixingKey = '释形'; shixingTxt = '该字为楷体示意，未收录甲骨字形档案。';
    } else if (zd && zd.ety) {
      shixingKey = '本义'; shixingTxt = zd.ety; shixingSub = '据汉典 zdic.net「详细解释」';
    } else if (zd && zd.jb && zd.jb[0] && zd.jb[0].i && zd.jb[0].i[0]) {
      shixingKey = '字义'; shixingTxt = zd.jb[0].i[0][0] || ''; shixingSub = '据汉典 zdic.net「基本解释」';
    } else if (!window.GLYPH_ZDIC && zdicState !== 3) {
      shixingTxt = rawIntro && !autoIntro(g) ? rawIntro : '正在载入汉典字书释义…';
    } else if (rawIntro && !autoIntro(g)) {
      shixingTxt = rawIntro;
    } else if (window.GLYPH_ZDIC) {
      shixingKey = '字义'; shixingTxt = '汉典该字页未附可读释义。';
    } else {
      shixingKey = '字义'; shixingTxt = '汉典字书释义加载失败。';
    }
    var notices = isText
      ? '<div class="tui-notice"><b>未见可靠甲骨著录：</b>当前显示的是楷体字形，不能作为商代甲骨字形使用。</div>'
      : '<div class="tui-notice calm"><b>学术口径：</b>未录入的字不作甲骨展示；金文、篆书、隶书等后世字形只作演变节点，不能倒推为商代甲骨字形。</div>';
    left.innerHTML =
      '<div class="tui-eyebrow"><span class="cn">字形档案</span><span class="en">GLYPH PROFILE</span></div>' +
      '<h1 class="tui-h1">' + esc(g.ch) + '</h1>' +
      '<div class="tui-pinyin">' + esc(py || '') + (en ? (py ? ' · ' + esc(en) : esc(en)) : '') + '</div>' +
      '<div class="tui-chips"><span class="tui-chip">' + (isText ? '楷体示意' : '甲骨文已收录') + '</span>' + (tagGood ? '<span class="tui-chip">' + esc(g.tag) + '</span>' : '') + '</div>' +
      glyphBoxHtml(g, rec, isText, zd) +
      '<div class="tui-divider"></div>' +
      evoAxisHtml(g, rec) +
      '<div class="tui-divider"></div>' +
      '<div class="tui-rows oracle-rows">' +
        '<div class="tui-row"><div class="k">' + esc(shixingKey) + '</div><div class="v">' + esc(shixingTxt || '暂无释义。') +
        (shixingSub ? '<small>' + esc(shixingSub) + '</small>' : '') + '</div></div>' +
      '</div>' +
      notices;

    var tabs = [['字义', '字义 · 汉典'], ['说文', '说文解字'], ['康熙', '康熙字典'], ['音韵', '音韵方言']];
    var tab = tabState.oracle;
    var tabNames = tabs.map(function (t) { return t[0]; });
    if (tabNames.indexOf(tab) < 0) { tab = tabState.oracle = '字义'; }
    right.innerHTML = '<div class="tui-eyebrow"><span class="cn">字书证据</span><span class="en">TEXTUAL NOTES</span></div>' +
      '<div class="tui-tabs" role="tablist">' + tabs.map(function (t) {
        return '<button class="tui-tab' + (tab === t[0] ? ' on' : '') + '" type="button" role="tab" data-otab="' + t[0] + '" title="' + t[1] + '" aria-label="' + t[1] + '" aria-selected="' + (tab === t[0]) + '">' + t[0] + '</button>';
      }).join('') + '<span class="tui-tab-ink" aria-hidden="true"></span></div>' +
      '<div class="tui-scroll" id="tuiOracleScroll">' + oracleTabHtml(g, tab) + '</div>';
    var tabInk = right.querySelector('.tui-tab-ink');
    right.querySelectorAll('.tui-tab').forEach(function (b) {
      b.addEventListener('click', function () {
        var nt = b.dataset.otab;
        if (nt === tabState.oracle) return;
        tabState.oracle = nt;
        right.querySelectorAll('.tui-tab').forEach(function (x) {
          var on = x === b;
          x.classList.toggle('on', on);
          x.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        var sc = $('tuiOracleScroll');
        if (sc) { sc.innerHTML = oracleTabHtml(g, nt); sc.scrollTop = 0; }
        slideTabInk(tabInk, b);
      });
    });
    placeTabInk(tabInk, right.querySelector('.tui-tab.on'));
    // 点击左上字形方框里的大字 → 重新聚形（替代原底部「重新聚形」按钮）
    left.querySelectorAll('.gb-glyph.gb-replay').forEach(function (b) {
      b.addEventListener('click', function () {
        var ok = tuiReplayGather();
        toast(ok ? '正在重新聚形…' : '聚形演示暂时不可用');
        b.classList.remove('spin');
        void b.offsetWidth;   // 重排以重新触发同一动画
        b.classList.add('spin');
      });
    });
    left.querySelectorAll('.tui-evo .node[data-script]').forEach(function (b) {
      b.addEventListener('click', function () { pickGlyphScript(b.dataset.script); });
    });
    updateCrumb(); updateDock();
  }
  /* 聚形演示（点击左上字形 / 点击流变书体节点）：驱动现有待机聚形节奏
     （聚形 → 保持 → 散开），并锁住本轮不换字 */
  function tuiReplayGather() {
    try {
      if (document.body.classList.contains('herb-mode')) return false;
      var first = (typeof AMBIENT_FIRST_IDLE !== 'undefined') ? AMBIENT_FIRST_IDLE : 45;
      var gatherS = (typeof AMBIENT_GATHER_SECS !== 'undefined') ? AMBIENT_GATHER_SECS : 1.6;
      var holdS = (typeof AMBIENT_HOLD_SECS !== 'undefined') ? AMBIENT_HOLD_SECS : 4;
      var disS = (typeof AMBIENT_DISPERSE_SECS !== 'undefined') ? AMBIENT_DISPERSE_SECS : 2;
      var gapS = (typeof AMBIENT_GAP_SECS !== 'undefined') ? AMBIENT_GAP_SECS : 3;
      // 待机巡字的触发条件是 noInput（无摄像头手、无鼠标虚拟手、无捏合锁）。
      // 用户在画布上点过/拖过之后 mouse 虚拟手会一直保持 active，导致主循环每帧
      // 把 ambientIdle 清 0，这里点「重新聚形」永远不生效 —— 先释放残留的虚拟手与锁。
      try {
        if (typeof virtualHand !== 'undefined' && virtualHand) {
          virtualHand.active = false; virtualHand.down = false;
        }
      } catch (e) {}
      try { if (typeof gatherLock !== 'undefined') gatherLock = false; } catch (e) {}
      // 每次重新聚形都从正面开始：待机自转的累加角不回零的话，成字一瞬会直接
      // 跳到之前累积的角度（可能是侧视），看不到所选书体的正脸。
      try { if (typeof ambientYaw !== 'undefined') ambientYaw = 0; } catch (e) {}
      try { if (typeof points !== 'undefined' && points && points.rotation) points.rotation.set(0, 0, 0); } catch (e) {}
      ambientIdle = first + 0.02;           // 立即进入待机聚形节奏
      // 从聚形阶段起点重新开始（若正处在保持/散开阶段，也要先复位相位才有反应）
      try { ambientPhase = 0; ambientSwitched = false; } catch (e) {}
      clearInterval(tuiReplayGather._iv); clearTimeout(tuiReplayGather._to);
      tuiReplayGather._iv = setInterval(function () {
        try { if (ambient) ambientSwitched = true; } catch (e) {}   // 本轮不轮到下一个字
      }, 50);
      tuiReplayGather._to = setTimeout(function () {
        clearInterval(tuiReplayGather._iv);
        try { ambientIdle = 0; ambientSwitched = false; } catch (e) {}
      }, (gatherS + holdS + disS + gapS) * 1000 + 200);
      return true;
    } catch (e) { return false; }
  }

  /* ============================================================ 8. 细节观察二级页 */
  var OBS_SPEC = {
    sanqi: {
      section: {
        title: '三七根横切面', sub: 'Radix Notoginseng · Cross-section', schematic: true,
        desc: '三七主根横切面教学示意：外为木栓层与皮部，形成层环略呈波状，木质部宽广，导管与射线相间径向排列，断面呈放射状纹理，习称「菊花心」。',
        source: '结构示意图 · 非显微实拍 · 据《中药学》《中国药典》三七性状与鉴别描述绘制',
        annotations: [
          { no: 1, name: '木栓层', plain: '根表面的保护组织，由数列木栓细胞构成。', x: 14, y: 57, lx: 15, ly: 25 },
          { no: 2, name: '皮部', plain: '木栓层以内、形成层以外的部分；树脂道散在。', x: 27, y: 68, lx: 23, ly: 86 },
          { no: 3, name: '形成层环', plain: '皮部与木质部的分界，环状可见。', x: 41, y: 75, lx: 44, ly: 91 },
          { no: 4, name: '木质部', plain: '宽广，导管径向排列呈放射状（菊花心）。', x: 66, y: 36, lx: 76, ly: 17 },
          { no: 5, name: '射线', plain: '自内向外径向排列的薄壁细胞列，构成放射状纹理。', x: 61, y: 54, lx: 82, ly: 55 }
        ]
      }
    }
  };
  var OBS_MODES = [['section', '切面'], ['micro', '显微'], ['compare', '品种'], ['parts', '部位']];
  var obsSt = { open: false, herb: 'sanqi', mode: 'section', item: null, zoom: 1, tx: 0, ty: 0, annotOn: true, infoTab: 'section' };
  function partEntries(herb) {
    var out = [];
    try {
      var mi = (typeof MED_INFO !== 'undefined' && MED_INFO[herb]) || null;
      if (mi) out.push({ id: 'root', name: mi.text || '药用部位', en: mi.en || '', medicinal: true, desc: mi.desc || '', rows: mi.rows || [] });
      var fl = (typeof MED_FLOWER !== 'undefined' && MED_FLOWER[herb]) || null;
      if (fl) out.push({ id: 'flower', name: fl.text, en: fl.en || '', medicinal: false, desc: fl.desc || '', rows: fl.rows || [] });
      var ex = (typeof MED_EXTRA !== 'undefined' && MED_EXTRA[herb]) || null;
      if (ex) ['leaf', 'stem'].forEach(function (k) {
        if (ex[k]) out.push({ id: k, name: ex[k].text, en: ex[k].en || '', medicinal: false, desc: ex[k].desc || '', rows: ex[k].rows || [] });
      });
    } catch (e) {}
    if (!out.length) {
      var info = curHerbInfo();
      var rows = info ? (info.rows || []).slice() : [];
      out.push({ id: 'root', name: (TUI_META[herb] && TUI_META[herb].originCn) || '药用部位', en: info ? (info.latin || '') : '', medicinal: true,
        desc: (info ? (info.rows.filter(function (r) { return r[0] === '性状'; })[0] || [])[2] || '' : ''), rows: rows });
    }
    return out;
  }
  function obsItems() {
    var herb = obsSt.herb, spec = OBS_SPEC[herb] || {};
    if (obsSt.mode === 'section') {
      if (spec.section) return [{ kind: 'schematic', id: 'section', title: spec.section.title, sub: spec.section.sub, data: spec.section }];
      return [];
    }
    if (obsSt.mode === 'parts') {
      return partEntries(herb).map(function (p, i) { return { kind: 'part', id: p.id, title: p.name.replace(/（.*?）/g, ''), sub: p.en || '', data: p, index: i }; });
    }
    return [];
  }
  function ensureObserve() {
    var ov = $('tuiObserve'); if (ov) return ov;
    ov = document.createElement('section');
    ov.id = 'tuiObserve'; ov.setAttribute('aria-hidden', 'true');
    ov.innerHTML =
      '<div class="ob-bg" aria-hidden="true"></div>' +
      '<header class="ob-head">' +
        '<button class="tui-round" id="tuiObBack" type="button" aria-label="返回药材主页"><svg viewBox="0 0 12 20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="width:20px;height:20px"><path d="M10 1 L2 10 L10 19"/></svg></button>' +
        '<h1>细节观察</h1><div class="ob-crumb" id="tuiObCrumb"></div>' +
        '<div class="ob-tabs" id="tuiObTabs" role="tablist"></div>' +
      '</header>' +
      '<div class="ob-main">' +
        '<div class="ob-viewer" id="tuiObViewer"><div id="tuiObStageWrap" style="display:flex;align-items:center;justify-content:center;width:100%;height:100%"></div>' +
          '<div class="ob-zoom" id="tuiObZoom"><button type="button" data-zoom="out" aria-label="缩小">−</button><span class="zval" id="tuiObZVal">100%</span><button type="button" data-zoom="in" aria-label="放大">+</button><button type="button" data-zoom="reset">适应</button><button type="button" data-zoom="annot" id="tuiObAnnotBtn">标注</button></div>' +
        '</div>' +
        '<aside class="ob-info" id="tuiObInfo"></aside>' +
      '</div>' +
      '<div class="ob-rail" id="tuiObRail"></div>';
    document.body.appendChild(ov);
    $('tuiObBack').addEventListener('click', closeObserve);
    $('tuiObZoom').addEventListener('click', function (e) {
      var b = e.target.closest('[data-zoom]'); if (!b) return;
      var z = b.dataset.zoom;
      if (z === 'in') obsSt.zoom = Math.min(2.5, obsSt.zoom + 0.25);
      else if (z === 'out') obsSt.zoom = Math.max(1, obsSt.zoom - 0.25);
      else if (z === 'reset') { obsSt.zoom = 1; obsSt.tx = 0; obsSt.ty = 0; }
      else if (z === 'annot') obsSt.annotOn = !obsSt.annotOn;
      applyObsZoom();
    });
    // 拖拽平移（仅放大后）
    var drag = null;
    var viewer = $('tuiObViewer');
    viewer.addEventListener('pointerdown', function (e) {
      if (obsSt.zoom <= 1 || e.target.closest('button')) return;
      drag = { x: e.clientX, y: e.clientY, tx: obsSt.tx, ty: obsSt.ty };
      viewer.classList.add('zoomed');
      try { viewer.setPointerCapture(e.pointerId); } catch (err) {}
    });
    viewer.addEventListener('pointermove', function (e) {
      if (!drag) return;
      var max = 300 * (obsSt.zoom - 1) + 40;
      obsSt.tx = Math.max(-max, Math.min(max, drag.tx + (e.clientX - drag.x)));
      obsSt.ty = Math.max(-max, Math.min(max, drag.ty + (e.clientY - drag.y)));
      applyObsZoom();
    });
    var end = function () { drag = null; viewer.classList.remove('zoomed'); };
    viewer.addEventListener('pointerup', end); viewer.addEventListener('pointercancel', end);
    return ov;
  }
  function openObserve(mode) {
    var ov = ensureObserve();
    obsSt.herb = curHerbName();
    obsSt.mode = (mode === 'section' && !(OBS_SPEC[obsSt.herb] || {}).section) ? 'micro' : (mode || 'section');
    obsSt.zoom = 1; obsSt.tx = 0; obsSt.ty = 0; obsSt.annotOn = true; obsSt.item = null;
    ov.classList.add('open'); ov.setAttribute('aria-hidden', 'false');
    document.body.classList.add('tui-observe-open');
    renderObserve();
    updatePageState();
  }
  function closeObserve() {
    closePicker(); closeGlyphPicker();
    var ov = $('tuiObserve'); if (ov) { ov.classList.remove('open'); ov.setAttribute('aria-hidden', 'true'); }
    document.body.classList.remove('tui-observe-open');
    updatePageState();
  }
  function renderObserve() {
    var herb = obsSt.herb, info = curHerbInfo();
    var herbName = info ? info.name : herb;
    $('tuiObCrumb').innerHTML = '当前标本 · <b>' + esc(herbName) + '</b>';
    $('tuiObTabs').innerHTML = OBS_MODES.map(function (m) {
      return '<button class="ob-tab' + (obsSt.mode === m[0] ? ' on' : '') + '" type="button" data-mode="' + m[0] + '">' + m[1] + '</button>';
    }).join('');
    $('tuiObTabs').querySelectorAll('.ob-tab').forEach(function (b) {
      b.addEventListener('click', function () { obsSt.mode = b.dataset.mode; obsSt.zoom = 1; obsSt.tx = 0; obsSt.ty = 0; obsSt.item = null; renderObserve(); });
    });
    var items = obsItems();
    if (obsSt.item == null || !items.some(function (x) { return x.id === obsSt.item; })) {
      obsSt.item = items.length ? items[0].id : null;
    }
    renderObserveViewer(items);
    renderObserveInfo(items);
    renderObserveRail(items);
    applyObsZoom();
  }
  function obsCurrentItem(items) { return items.filter(function (x) { return x.id === obsSt.item; })[0] || null; }
  function renderObserveViewer(items) {
    var wrap = $('tuiObStageWrap'); var cur = obsCurrentItem(items);
    var viewer = $('tuiObViewer');
    viewer.classList.toggle('annot-off', !obsSt.annotOn);
    if (!cur) {
      var modeLabel = (OBS_MODES.filter(function (m) { return m[0] === obsSt.mode; })[0] || [])[1];
      var titleTxt = {'micro': '显微粉末 · 素材待补充', 'compare': '品种对比 · 素材待补充', 'section': '切面 · 素材待补充', 'parts': '部位 · 素材待补充'}[obsSt.mode];
      var bodyTxt = obsSt.mode === 'micro'
        ? '本项目尚未录入该药材的显微实拍（含倍率、染色与比例尺）。为避免误导，此处不生成或借用其它物种的显微图。'
        : (obsSt.mode === 'compare' ? '该药材尚无经授权的品种对比实拍（需统一倍率、光照与背景）。此处不借用其它药材或品种的图片。' : (obsSt.mode === 'section' ? '该药材的切面实拍或结构示意图尚未制作；此处不作 AI 生成的切面替代鉴定图。' : '该药材的部位资料待补充。'));
      wrap.innerHTML = '<div class="ob-empty"><div class="em-ic">' + (modeLabel || '料').slice(0, 1) + '</div><span class="ob-tag">MATERIAL PENDING · 素材待补充</span><h3>' + esc(titleTxt) + '</h3><p>' + esc(bodyTxt) + '</p></div>';
      return;
    }
    if (cur.kind === 'schematic') {
      var d = cur.data;
      wrap.innerHTML = '<div class="ob-stage" id="tuiObStage">' + sectionSVG() +
        d.annotations.map(function (a) {
          return '<button class="ob-pin" type="button" data-no="' + a.no + '" style="left:' + a.x + '%;top:' + a.y + '%" aria-label="' + esc(a.name) + '">' + a.no + '</button>';
        }).join('') +
        d.annotations.map(function (a) {
          return '<div class="ob-pin-label" data-lno="' + a.no + '" style="left:' + a.lx + '%;top:' + a.ly + '%">' + a.no + '　' + esc(a.name) + '</div>';
        }).join('') + '</div>';
      wrap.querySelectorAll('.ob-pin').forEach(function (pin) {
        pin.addEventListener('click', function () { selectObsAnnotation(+pin.dataset.no); });
        pin.addEventListener('pointerenter', function () { highlightObsAnnotation(+pin.dataset.no, false); });
        pin.addEventListener('pointerleave', function () { highlightObsAnnotation(+pin.dataset.no, false, true); });
      });
      return;
    }
    if (cur.kind === 'part') {
      var p = cur.data; var info = curHerbInfo();
      wrap.innerHTML = '<div class="ob-stage" id="tuiObStage" style="width:min(72%, 470px);display:flex;align-items:center;justify-content:center">' +
        '<div style="width:100%;aspect-ratio:1/1;border-radius:50%;border:1px solid rgba(216,184,120,.22);background:radial-gradient(ellipse 60% 60% at 50% 46%, rgba(216,184,120,.14), rgba(10,15,12,.2) 70%, transparent);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:calc(14*var(--t-u));padding:calc(30*var(--t-u))">' +
        '<div style="font-family:var(--t-serif);font-size:calc(64*var(--t-u));color:var(--t-gold);line-height:1;letter-spacing:.08em">' + esc(partSeal(p)) + '</div>' +
        '<div style="font-size:calc(17*var(--t-u));color:var(--t-paper3);font-family:var(--t-serif);font-style:italic;text-align:center">' + esc(p.en || '') + '</div>' +
        '<div style="margin-top:calc(6*var(--t-u));font-size:calc(15*var(--t-u));color:var(--t-paper2);padding:calc(6*var(--t-u)) calc(16*var(--t-u));border:1px solid var(--t-gold-soft);border-radius:999px">' + (p.medicinal ? '药用部位' : '非药用部位') + '</div></div></div>';
      return;
    }
  }
  function sectionSVG() {
    // 教学示意图：木栓层 / 皮部 / 形成层环 / 放射状木质部与射线（非显微实拍）
    var cx = 500, cy = 500, R = 392, i, a, r, path = '';
    var pts = [];
    for (i = 0; i < 72; i++) {
      a = i / 72 * Math.PI * 2;
      r = R * (1 + 0.022 * Math.sin(a * 3 + 1.2) + 0.012 * Math.sin(a * 7 + 0.4));
      pts.push((cx + Math.cos(a) * r).toFixed(1) + ',' + (cy + Math.sin(a) * r).toFixed(1));
    }
    path = 'M' + pts.join(' L') + ' Z';
    var s = '<svg viewBox="0 0 1000 1000" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="三七根横切面结构示意图">' +
      '<defs>' +
      '<radialGradient id="obG1" cx="50%" cy="48%" r="62%"><stop offset="0%" stop-color="#e3d3ac"/><stop offset="42%" stop-color="#d3bd8f"/><stop offset="74%" stop-color="#b79562"/><stop offset="94%" stop-color="#7d5e37"/><stop offset="100%" stop-color="#4d3820"/></radialGradient>' +
      '<radialGradient id="obG2" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#c7ae7e"/><stop offset="62%" stop-color="#bda172"/><stop offset="100%" stop-color="#a88a5c"/></radialGradient>' +
      '<radialGradient id="obG3" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#8f7347" stop-opacity=".55"/><stop offset="88%" stop-color="#8f7347" stop-opacity=".12"/><stop offset="100%" stop-color="#8f7347" stop-opacity="0"/></radialGradient>' +
      '<clipPath id="obClip"><path d="' + path + '"/></clipPath>' +
      '</defs>' +
      '<ellipse cx="520" cy="530" rx="440" ry="430" fill="rgba(0,0,0,.35)"/>' +
      '<path d="' + path + '" fill="url(#obG1)" stroke="#3d2c18" stroke-width="9"/>' +
      '<g clip-path="url(#obClip)">' +
        '<circle cx="500" cy="500" r="330" fill="url(#obG2)" opacity=".92"/>' +
        '<circle cx="500" cy="500" r="240" fill="url(#obG3)"/>';
    // 放射纹（射线 + 导管）
    for (i = 0; i < 190; i++) {
      a = i / 190 * Math.PI * 2 + 0.008 * Math.sin(i * 2.3);
      var r0 = 46 + (i % 7) * 4, r1 = 300 + (i % 11) * 5;
      var x0 = cx + Math.cos(a) * r0, y0 = cy + Math.sin(a) * r0;
      var x1 = cx + Math.cos(a) * r1, y1 = cy + Math.sin(a) * r1;
      s += '<line x1="' + x0.toFixed(1) + '" y1="' + y0.toFixed(1) + '" x2="' + x1.toFixed(1) + '" y2="' + y1.toFixed(1) + '" stroke="' + (i % 5 === 0 ? 'rgba(72,50,26,.5)' : 'rgba(110,82,46,.3)') + '" stroke-width="' + (i % 5 === 0 ? 2 : 1.1) + '"/>';
    }
    // 同心环：形成层环（波状）+ 皮部树脂道
    s += '<circle cx="500" cy="500" r="332" fill="none" stroke="rgba(70,46,22,.55)" stroke-width="5" stroke-dasharray="1800 90"/>' +
         '<circle cx="500" cy="500" r="322" fill="none" stroke="rgba(244,228,184,.22)" stroke-width="2"/>' +
         '<circle cx="500" cy="500" r="300" fill="none" stroke="rgba(255,240,205,.16)" stroke-width="2"/>';
    for (i = 0; i < 26; i++) {
      a = i / 26 * Math.PI * 2 + 0.11;
      var rr = 356 + 10 * Math.sin(i * 3.1);
      var px = cx + Math.cos(a) * rr, py = cy + Math.sin(a) * rr;
      s += '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + (4.5 + (i % 3)) + '" fill="rgba(88,56,24,.6)" stroke="rgba(255,236,190,.25)" stroke-width="1.2"/>';
    }
    // 中心髓部
    s += '<circle cx="500" cy="500" r="42" fill="rgba(120,90,50,.4)"/><circle cx="500" cy="500" r="20" fill="rgba(70,46,22,.4)"/>' +
      '</g>' +
      '<path d="' + path + '" fill="none" stroke="rgba(255,236,196,.18)" stroke-width="3"/>' +
      '</svg>';
    return s;
  }
  function renderObserveInfo(items) {
    var box = $('tuiObInfo'); var cur = obsCurrentItem(items);
    var info = curHerbInfo(); var herbName = info ? info.name : '';
    var partList = partEntries(obsSt.herb);
    var html = '<div class="oi-scroll" id="tuiObInfoScroll">';
    if (!cur) {
      var titles = { micro: '显微', compare: '品种对比', section: '切面', parts: '部位' };
      html += '<div class="oi-block"><div class="oi-kicker">' + esc(herbName) + ' · ' + esc(titles[obsSt.mode] || '') + '</div><h2>素材待补充</h2>' +
        '<p class="oi-desc">该栏目暂无经核实的实拍或结构素材。为保证科普严谨，页面不生成、不借用其它物种的图片，不以示意图冒充实拍鉴定图。</p>' +
        '<p class="oi-note">素材建议：由馆方或合作单位提供统一倍率、光照与背景的实拍照片，长边 ≥ 3000 px；切面/显微请附比例尺、染色与倍率信息；标注坐标以百分比记录于数据文件。</p></div>';
      html += '<div class="oi-block"><div class="oi-kicker">当前可查看</div><h2>药用部位与说明</h2>' +
        partList.map(function (p) { return '<p class="oi-row" style="margin-top:10px"><b>' + (p.medicinal ? '药用' : '非药用') + '</b><span>' + esc(String(p.name).replace(/（.*?）/g, '')) + '<small>' + esc(p.en || '') + '</small></span></p>'; }).join('') +
        '<p class="oi-note">可切换至「部位」Tab 查看各部位说明。</p></div>';
    } else if (cur.kind === 'schematic') {
      var d = cur.data;
      html += '<div class="oi-block"><div class="oi-kicker">' + esc(herbName) + ' · 切面 · 结构示意图</div><h2>' + esc(d.title) + '</h2><div class="oi-sub">' + esc(d.sub) + '</div>' +
        '<p class="oi-desc">' + esc(d.desc) + '</p><p class="oi-note">' + esc(d.source) + '</p></div>' +
        '<div class="oi-block"><div class="oi-kicker">结构标注 · ANNOTATIONS</div><div class="oi-annot">' +
        d.annotations.map(function (a) {
          return '<button type="button" data-ano="' + a.no + '"><span class="no">' + a.no + '</span><span><b>' + esc(a.name) + '</b><small>' + esc(a.plain) + '</small></span></button>';
        }).join('') + '</div><p class="oi-note">点击图上编号或此处条目，可双向高亮；放大后拖动可平移查看细节。</p></div>';
      html += '<div class="oi-block"><div class="oi-kicker">读图提示</div><p class="oi-desc" style="font-size:calc(16*var(--t-u))">断面灰绿、黄绿或灰白色，质坚实，木部微呈放射状——「铜皮铁骨 · 菊花心」是三七的性状鉴别要点。图仅为教学示意，不替代实物鉴定。</p></div>';
    } else if (cur.kind === 'part') {
      var p = cur.data;
      var idx = items.map(function (x) { return x.id; }).indexOf(cur.id);
      if (idx < 0) idx = 0;
      html += '<div class="oi-block"><div class="oi-kicker">' + esc(herbName) + ' · 部位 ' + (idx + 1) + ' / ' + partList.length + '</div><h2>' + esc(p.name) + '</h2><div class="oi-sub">' + esc(p.en || '') + '</div>' +
        '<div style="margin-top:10px"><span class="tui-chip' + (p.medicinal ? '' : ' toxic') + '">' + (p.medicinal ? '药用部位' : '非药用部位') + '</span>' +
        (p.medicinal ? '' : '<span style="margin-left:10px;font-size:calc(15*var(--t-u));color:#df9a8d">不作《中国药典》药用部位使用</span>') + '</div>' +
        '<p class="oi-desc">' + esc(p.desc) + '</p></div>';
      if (p.rows && p.rows.length) {
        html += '<div class="oi-block"><div class="oi-kicker">部位信息 · PART INFO</div><div class="oi-rows">' + p.rows.map(function (r) {
          return '<div class="oi-row"><b>' + esc(r[0]) + '</b><span>' + esc(r[2]) + (r[3] ? '<small>' + esc(r[3]) + '</small>' : '') + '</span></div>';
        }).join('') + '</div></div>';
      }
      if (!p.medicinal) html += '<div class="oi-block" style="border-color:rgba(200,106,90,.3);background:rgba(200,106,90,.06)"><div class="oi-kicker" style="color:#e29a8d">注意</div><p class="oi-desc" style="font-size:calc(16*var(--t-u));color:#e6c9c2">该部位为非药用部位，不得套用根及根茎类药材的成分、剂量与功效，也不能替代药用部位使用。</p></div>';
    }
    html += '</div><div class="oi-actions">' +
      '<button class="oi-btn" type="button" id="tuiObPrev">‹ 上一项</button>' +
      (cur && cur.kind === 'part' && p_isMedicinal(cur) ? '<button class="oi-btn primary" type="button" id="tuiOb3D">在 3D 中查看</button>' : '') +
      '<button class="oi-btn" type="button" id="tuiObNext">下一项 ›</button></div>';
    box.innerHTML = html;
    box.querySelectorAll('.oi-annot button').forEach(function (b) {
      b.addEventListener('click', function () { selectObsAnnotation(+b.dataset.ano); });
    });
    var prev = $('tuiObPrev'), next = $('tuiObNext');
    var step = function (dir) {
      var its = obsItems(); if (!its.length) return;
      var i = its.findIndex(function (x) { return x.id === obsSt.item; });
      i = (i + dir + its.length) % its.length;
      obsSt.item = its[i].id; obsSt.zoom = 1; obsSt.tx = 0; obsSt.ty = 0; renderObserve();
    };
    if (prev) prev.addEventListener('click', function () { step(-1); });
    if (next) next.addEventListener('click', function () { step(1); });
    var b3d = $('tuiOb3D');
    if (b3d) b3d.addEventListener('click', function () {
      closeObserve();
      try { if (typeof selectMedPart === 'function') selectMedPart('root'); } catch (e) {}
    });
  }
  function p_isMedicinal(cur) { return cur && cur.data && cur.data.medicinal; }
  function partSeal(p) {
    if (!p) return '药';
    if (p.id === 'root') return '根';
    if (p.id === 'flower') return /果/.test(p.name || '') ? '果' : '花';
    if (p.id === 'leaf') return '叶';
    if (p.id === 'stem') return '茎';
    return String(p.name || '药').slice(0, 1);
  }
  function renderObserveRail(items) {
    var rail = $('tuiObRail');
    // 素材缩略轨：同一切面页给出各栏目入口
    var tiles = [];
    OBS_MODES.forEach(function (m) { tiles.push({ mode: m[0], label: m[1] }); });
    var curModeLabel = (OBS_MODES.filter(function (m) { return m[0] === obsSt.mode; })[0] || [])[1];
    var html = '<span class="rail-label">' + esc(curModeLabel) + '轨道</span>';
    // 当前栏目内的素材
    if (!items.length) {
      html += '<div class="ob-tile on" style="cursor:default"><div class="tt"><span class="seal">料</span><div><b>素材待补充</b><small>MATERIAL PENDING</small></div></div><div class="td"><span class="badge">暂缺</span>待馆方提供核实素材</div></div>';
    } else {
      items.forEach(function (it) {
        var seal = it.kind === 'schematic' ? '切' : String(it.title).slice(0, 1);
        var sub = it.kind === 'schematic' ? '结构示意图' : (it.data.medicinal ? '药用部位' : '非药用部位');
        var badge = it.kind === 'schematic' ? '示意' : (it.data.medicinal ? '药用' : '非药用');
        html += '<button class="ob-tile' + (it.id === obsSt.item ? ' on' : '') + '" type="button" data-item="' + esc(it.id) + '"><div class="tt"><span class="seal">' + esc(seal) + '</span><div><b>' + esc(it.title) + '</b><small>' + esc(it.sub || '') + '</small></div></div>' +
          '<div class="td"><span class="badge">' + badge + '</span>' + esc(sub) + '</div></button>';
      });
    }
    // 其它栏目占位入口（让轨道始终可切换）
    OBS_MODES.forEach(function (m) {
      if (m[0] === obsSt.mode) return;
      html += '<button class="ob-tile" type="button" data-gomode="' + m[0] + '"><div class="tt"><span class="seal">' + m[1].slice(0, 1) + '</span><div><b>' + m[1] + '</b><small>' + ({ micro: 'Microscopy', compare: 'Comparison', parts: 'Parts', section: 'Cross-section' }[m[0]]) + '</small></div></div><div class="td">切换查看 →</div></button>';
    });
    rail.innerHTML = html;
    rail.querySelectorAll('[data-item]').forEach(function (b) {
      b.addEventListener('click', function () { obsSt.item = b.dataset.item; obsSt.zoom = 1; obsSt.tx = 0; obsSt.ty = 0; renderObserve(); });
    });
    rail.querySelectorAll('[data-gomode]').forEach(function (b) {
      b.addEventListener('click', function () { obsSt.mode = b.dataset.gomode; obsSt.zoom = 1; obsSt.tx = 0; obsSt.ty = 0; obsSt.item = null; renderObserve(); });
    });
  }
  function applyObsZoom() {
    var st = $('tuiObStage');
    if (st) st.style.transform = 'translate(' + obsSt.tx.toFixed(1) + 'px,' + obsSt.ty.toFixed(1) + 'px) scale(' + obsSt.zoom.toFixed(2) + ')';
    var zv = $('tuiObZVal'); if (zv) zv.textContent = Math.round(obsSt.zoom * 100) + '%';
    var viewer = $('tuiObViewer'); if (viewer) viewer.classList.toggle('annot-off', !obsSt.annotOn);
    var ab = $('tuiObAnnotBtn'); if (ab) { ab.style.color = obsSt.annotOn ? 'var(--t-gold)' : ''; ab.textContent = obsSt.annotOn ? '标注开' : '标注关'; }
    var v = $('tuiObViewer'); if (v) v.classList.toggle('zoomed', obsSt.zoom > 1);
  }
  function highlightObsAnnotation(no, scroll, off) {
    document.querySelectorAll('.ob-pin').forEach(function (p) { p.classList.toggle('on', !off && +p.dataset.no === no); });
    document.querySelectorAll('.ob-pin-label').forEach(function (l) { l.style.opacity = (!off && +l.dataset.lno === no) ? '1' : ''; l.classList.toggle('on', !off && +l.dataset.lno === no); });
    document.querySelectorAll('.oi-annot button').forEach(function (b) { b.classList.toggle('on', !off && +b.dataset.ano === no); });
  }
  function selectObsAnnotation(no) {
    highlightObsAnnotation(no, true, false);
    var b = document.querySelector('.oi-annot button[data-ano="' + no + '"]');
    if (b && b.scrollIntoView) { try { b.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) {} }
  }

  /* ==================================================== 8b. 背景辉光（canvas 随机抖动） */
  /* L0 / L2 / shade 原为 CSS 渐变。极暗渐变光栅化到 8bit 时浏览器会加有序抖动（Bayer），
     在暗场呈规则斜向编织纹；量化在最后一步，blur 消不掉。这里逐像素合成后加随机
     抖动，随机噪点不成相干图案。颜色停靠点与原 CSS 渐变一致。 */
  function initGlow() {
    var host = $('tuiBg'); if (!host) return;
    var SHADE_BASE = [
      { linear: true, st: [[0, 4, 6, 10, .42], [.18, 4, 6, 10, .04], [.44, 4, 6, 10, 0], [.72, 4, 6, 10, .06], [1, 4, 6, 10, .6]] },
      { cx: .50, cy: .50, rx: 1.12, ry: 1.12, st: [[.58, 0, 0, 0, 0], [1, 0, 0, 0, .5]] }
    ];
    var SHADE_FOCUS = [
      { linear: true, st: [[0, 4, 6, 10, .5], [.20, 4, 6, 10, .08], [.44, 4, 6, 10, 0], [.72, 4, 6, 10, .1], [1, 4, 6, 10, .68]] },
      { cx: .50, cy: .50, rx: 1.12, ry: 1.12, st: [[.52, 0, 0, 0, 0], [1, 0, 0, 0, .58]] }
    ];
    var layers = [
      { el: host.querySelector('.bg-l0'), specs: [
        { cx: .50, cy: .42, rx: .44, ry: .50, st: [[0, 58, 42, 22, .42], [.40, 22, 18, 12, .30], [.78, 4, 6, 10, 0]] },
        { cx: .50, cy: .52, rx: .92, ry: .92, st: [[0, 12, 15, 18, 1], [.48, 7, 9, 10, 1], [1, 4, 6, 10, 1]] }
      ] },
      { el: host.querySelector('.bg-l2'), specs: [
        { cx: .50, cy: .44, rx: .36, ry: .44, st: [[0, 255, 214, 150, .09], [.46, 255, 200, 130, .035], [.74, 0, 0, 0, 0]] }
      ] },
      { el: host.querySelector('.bg-shade') }
    ];
    var shade = layers[2];
    var LUT_N = 4096;

    // 预乘 alpha 查表（与 CSS 渐变一致，避免向透明黑塌陷）。t 只依赖 sqrt(A[x]+B[y])，
    // 查表把逐像素的停靠点搜索换成一次索引；4096 级的取整误差远小于 1/255。
    function buildLut(sp, tMax) {
      var lut = new Float64Array(LUT_N * 4), st = sp.st, n = st.length, i, k;
      for (i = 0; i < LUT_N; i++) {
        var t = tMax * i / (LUT_N - 1), a, b, u = 0, o = i * 4;
        if (t <= st[0][0]) { a = st[0]; b = a; }
        else if (t >= st[n - 1][0]) { a = st[n - 1]; b = a; }
        else {
          for (k = 1; k < n; k++) {
            if (t <= st[k][0]) { a = st[k - 1]; b = st[k]; u = (t - a[0]) / (b[0] - a[0]); break; }
          }
        }
        lut[o] = a[1] * a[4] + (b[1] * b[4] - a[1] * a[4]) * u;
        lut[o + 1] = a[2] * a[4] + (b[2] * b[4] - a[2] * a[4]) * u;
        lut[o + 2] = a[3] * a[4] + (b[3] * b[4] - a[3] * a[4]) * u;
        lut[o + 3] = a[4] + (b[4] - a[4]) * u;
      }
      return lut;
    }

    function paint(L, specs, tag) {
      var el = L.el; if (!el) return;
      var bw = el.offsetWidth, bh = el.offsetHeight;
      if (!bw || !bh) return;
      var sel = 'canvas.bg-glow-cv[data-v="' + tag + '"]';
      var cv = el.querySelector(sel);
      if (!cv) { cv = document.createElement('canvas'); cv.className = 'bg-glow-cv'; cv.dataset.v = tag; el.appendChild(cv); }
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      var W = Math.max(1, Math.round(bw * dpr)), H = Math.max(1, Math.round(bh * dpr));
      if (cv.width === W && cv.height === H && cv.dataset.painted === '1') return;
      cv.width = W; cv.height = H;
      var ctx = cv.getContext('2d'); if (!ctx) return;
      var img = ctx.createImageData(W, H), d = img.data;
      var ng = specs.length, g, x, y;
      // t² = A[x] + B[y]，逐行逐列预计算；线性渐变只随 y 变，整行共用一个索引
      var ax = [], by = [], tEnd2 = [], aEnd = [], luts = [], ksc = [], maxOff = [], isLin = [], rowOff = [];
      for (g = 0; g < ng; g++) {
        var sp = specs[g], A = new Float64Array(W), B = new Float64Array(H), q, mA = 0, mB = 0;
        if (sp.linear) {
          for (y = 0; y < H; y++) { q = (y + .5) / H; B[y] = q * q; }
          mB = B[H - 1];
        } else {
          for (x = 0; x < W; x++) { q = ((x + .5) / W - sp.cx) / sp.rx; A[x] = q * q; }
          for (y = 0; y < H; y++) { q = ((y + .5) / H - sp.cy) / sp.ry; B[y] = q * q; }
          mA = A[0] > A[W - 1] ? A[0] : A[W - 1];
          mB = B[0] > B[H - 1] ? B[0] : B[H - 1];
        }
        ax.push(A); by.push(B); isLin.push(!!sp.linear); rowOff.push(0);
        var last = sp.st[sp.st.length - 1];
        tEnd2.push(last[0] * last[0]); aEnd.push(last[4]);
        var tMax = Math.sqrt(mA + mB) || 1;
        luts.push(buildLut(sp, tMax)); ksc.push((LUT_N - 1) / tMax); maxOff.push((LUT_N - 1) * 4);
      }
      for (y = 0; y < H; y++) {
        for (g = 0; g < ng; g++) {
          if (!isLin[g]) continue;
          var ro = (Math.sqrt(by[g][y]) * ksc[g] | 0) * 4;
          rowOff[g] = ro > maxOff[g] ? maxOff[g] : ro;
        }
        var j = y * W * 4;
        for (x = 0; x < W; x++, j += 4) {
          var ar = 0, ag = 0, ab = 0, aa = 0;
          for (g = ng - 1; g >= 0; g--) {
            var off;
            if (isLin[g]) off = rowOff[g];
            else {
              var tt = ax[g][x] + by[g][y];
              if (aEnd[g] === 0 && tt >= tEnd2[g]) continue;   // 末端全透明，此外无贡献
              off = (Math.sqrt(tt) * ksc[g] | 0) * 4;
              if (off > maxOff[g]) off = maxOff[g];
            }
            var Lu = luts[g], sa = Lu[off + 3], ia = 1 - sa;
            ar = Lu[off] + ar * ia; ag = Lu[off + 1] + ag * ia; ab = Lu[off + 2] + ab * ia; aa = sa + aa * ia;
          }
          var n = Math.random() - .5;
          if (aa >= .999) {
            d[j] = ar + n < 0 ? 0 : ar + n > 255 ? 255 : Math.round(ar + n);
            d[j + 1] = ag + n < 0 ? 0 : ag + n > 255 ? 255 : Math.round(ag + n);
            d[j + 2] = ab + n < 0 ? 0 : ab + n > 255 ? 255 : Math.round(ab + n);
            d[j + 3] = 255;
          } else if (aa <= 0) {
            d[j] = 0; d[j + 1] = 0; d[j + 2] = 0; d[j + 3] = 0;
          } else {
            var inv = 1 / aa;
            d[j] = Math.round(ar * inv); d[j + 1] = Math.round(ag * inv); d[j + 2] = Math.round(ab * inv);
            var al = Math.round(aa * 255 + n);
            d[j + 3] = al < 0 ? 0 : al > 255 ? 255 : al;
          }
        }
      }
      ctx.putImageData(img, 0, 0);
      cv.dataset.painted = '1';
    }

    // L3 边缘纹样：角度 / 周期 / 线宽 / 环半径与原 CSS 渐变逐一对齐（长度单位 CSS px）
    var L3_RINGS = [
      { cx: .12, cy: .30, r0: .21, rm: .2115, r1: .215, a: .55 },
      { cx: .90, cy: .70, r0: .27, rm: .2715, r1: .275, a: .40 }
    ];
    var L3_MAIN = [
      { deg: 122, period: 112, lo: 46, hi: 47, a: .30 },
      { deg: 64, period: 197, lo: 83, hi: 84, a: .22 }
    ];
    var L3_SUB = [{ deg: 28, period: 290, lo: 130, hi: 131, a: .28 }];

    // 纹样全是同色 (216,184,120)，只需累积 alpha。线按像素在渐变轴上的跨度做覆盖率
    // 抗锯齿（1px 硬边会走样），末端统一加随机抖动，避免量化出规则图案。
    function paintLines(el, rings, lines) {
      if (!el) return;
      var bw = el.offsetWidth, bh = el.offsetHeight;
      if (!bw || !bh) return;
      // :scope > 限定直接子级：.bg-l3 内还嵌着 b/c 两层，各自的 canvas 不能串用
      var cv = el.querySelector(':scope > canvas.bg-glow-cv');
      if (!cv) { cv = document.createElement('canvas'); cv.className = 'bg-glow-cv'; el.appendChild(cv); }
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      var W = Math.max(1, Math.round(bw * dpr)), H = Math.max(1, Math.round(bh * dpr));
      if (cv.width === W && cv.height === H && cv.dataset.painted === '1') return;
      cv.width = W; cv.height = H;
      var ctx = cv.getContext('2d'); if (!ctx) return;
      var img = ctx.createImageData(W, H), d = img.data;
      var i, x, y;

      // CSS 渐变角 0deg 朝上、顺时针：轴 n=(sin,-cos)，渐变线过中心，长 |bw·nx|+|bh·ny|
      var ln = [];
      for (i = 0; i < lines.length; i++) {
        var s = lines[i], th = s.deg * Math.PI / 180;
        var nx = Math.sin(th), ny = -Math.cos(th);
        var len = Math.abs(bw * nx) + Math.abs(bh * ny);
        ln.push({
          nx: nx / dpr, ny: ny / dpr, p: s.period, lo: s.lo, hi: s.hi, a: s.a,
          c: len / 2 - (bw * nx + bh * ny) / 2,
          h: (Math.abs(nx) + Math.abs(ny)) / (2 * dpr)   // 半个设备像素在渐变轴上的 CSS px 跨度
        });
      }
      var rg = [];
      for (i = 0; i < rings.length; i++) {
        var r = rings[i], rcx = r.cx * bw, rcy = r.cy * bh;
        var fx = bw * Math.max(r.cx, 1 - r.cx), fy = bh * Math.max(r.cy, 1 - r.cy);
        var far = Math.sqrt(fx * fx + fy * fy) || 1;
        var A = new Float64Array(W), B = new Float64Array(H), q;
        for (x = 0; x < W; x++) { q = (x + .5) / dpr - rcx; A[x] = q * q; }
        for (y = 0; y < H; y++) { q = (y + .5) / dpr - rcy; B[y] = q * q; }
        rg.push({ A: A, B: B, inv: 1 / far, r0: r.r0, rm: r.rm, r1: r.r1, a: r.a,
                  lo2: r.r0 * r.r0 * far * far, hi2: r.r1 * r.r1 * far * far });
      }
      var nl = ln.length, nr = rg.length, rowS = new Float64Array(nl);
      for (y = 0; y < H; y++) {
        for (i = 0; i < nl; i++) {
          var L = ln[i], g0 = .5 * L.nx + (y + .5) * L.ny + L.c;
          rowS[i] = g0 - Math.floor(g0 / L.p) * L.p;
        }
        var j = y * W * 4;
        for (x = 0; x < W; x++, j += 4) {
          var aa = 0, k, t2, rr, v;
          for (i = nl - 1; i >= 0; i--) {          // CSS 里首个背景在最上层，故倒序叠加
            var Ln = ln[i], sv = rowS[i];
            rowS[i] = sv + Ln.nx;
            if (rowS[i] >= Ln.p) rowS[i] -= Ln.p; else if (rowS[i] < 0) rowS[i] += Ln.p;
            var cov = (Math.min(sv + Ln.h, Ln.hi) - Math.max(sv - Ln.h, Ln.lo)) / (2 * Ln.h);
            if (cov > 0) { v = Ln.a * (cov > 1 ? 1 : cov); aa += v * (1 - aa); }
          }
          for (k = nr - 1; k >= 0; k--) {
            var R = rg[k];
            t2 = R.A[x] + R.B[y];
            if (t2 < R.lo2 || t2 > R.hi2) continue;
            rr = Math.sqrt(t2) * R.inv;
            v = rr < R.rm ? R.a * (rr - R.r0) / (R.rm - R.r0) : R.a * (R.r1 - rr) / (R.r1 - R.rm);
            if (v > 0) aa += v * (1 - aa);
          }
          if (aa <= 0) { d[j] = 0; d[j + 1] = 0; d[j + 2] = 0; d[j + 3] = 0; continue; }
          var al = Math.round(aa * 255 + Math.random() - .5);
          d[j] = 216; d[j + 1] = 184; d[j + 2] = 120;
          d[j + 3] = al < 0 ? 0 : al > 255 ? 255 : al;
        }
      }
      ctx.putImageData(img, 0, 0);
      cv.dataset.painted = '1';
    }

    function paintAll() {
      paint(layers[0], layers[0].specs, 'a');
      paint(layers[1], layers[1].specs, 'a');
      paint(shade, SHADE_BASE, 'base');
      paint(shade, SHADE_FOCUS, 'focus');
      paintLines(host.querySelector('.bg-l3'), L3_RINGS, L3_MAIN);
      paintLines(host.querySelector('.bg-l3-b'), [], L3_SUB);
      paintLines(host.querySelector('.bg-l3-c'), [], L3_SUB);
      syncShade();
    }
    var tid = 0;
    window.addEventListener('resize', function () { clearTimeout(tid); tid = setTimeout(paintAll, 180); });
    // shade 的 focus 变体（原 CSS 的 focus 覆盖规则）预先画好，切换只改显隐，不重绘
    function syncShade() {
      if (!shade.el) return;
      var focus = document.body.dataset.state === 'focus';
      var a = shade.el.querySelector('canvas[data-v="base"]');
      var b = shade.el.querySelector('canvas[data-v="focus"]');
      if (a) a.style.display = focus ? 'none' : '';
      if (b) b.style.display = focus ? '' : 'none';
    }
    new MutationObserver(syncShade).observe(document.body, { attributes: true, attributeFilter: ['data-state'] });
    paintAll();
    window.__tuiGlowRepaint = paintAll;
  }

  /* ============================================================ 9. 动态背景尘埃 */
  function initDust() {
    var cv = $('tuiDust'); if (!cv) return;
    var ctx = cv.getContext('2d'); if (!ctx) return;
    var W = 0, H = 0, dpr = 1, ps = [], raf = 0, last = 0, paused = false;
    var reduce = false;
    try { reduce = matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
    function count() { var herb = document.body.classList.contains('herb-mode'); return herb ? (LOWQ ? 30 : 70) : (LOWQ ? 40 : 90); }
    function resize() {
      dpr = Math.min(2, window.devicePixelRatio || 1);
      W = window.innerWidth; H = window.innerHeight;
      cv.width = Math.max(1, Math.round(W * dpr)); cv.height = Math.max(1, Math.round(H * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      sync();
    }
    function sync() {
      var n = count();
      while (ps.length < n) ps.push(spawn());
      if (ps.length > n) ps.length = n;
    }
    function spawn() {
      return { x: Math.random() * (W || 1920), y: Math.random() * (H || 1080), r: 0.8 + Math.random() * 2.2, vy: 6 + Math.random() * 16, sw: 6 + Math.random() * 22, ph: Math.random() * 6.28, a: 0.14 + Math.random() * 0.5, tw: 0.6 + Math.random() * 1.8 };
    }
    function frame(now) {
      raf = requestAnimationFrame(frame);
      if (!last) last = now;
      var dt = Math.min(0.05, (now - last) / 1000); last = now;
      if (document.hidden || paused || reduce) return;
      var herb = document.body.classList.contains('herb-mode');
      var focus = document.body.dataset.state === 'focus';
      ctx.clearRect(0, 0, W, H);
      for (var i = 0; i < ps.length; i++) {
        var p = ps[i];
        p.y -= p.vy * dt; p.x += Math.sin(now / 1000 * 0.4 + p.ph) * p.sw * dt;
        if (p.y < -10) { p.y = H + 10; p.x = Math.random() * W; }
        if (p.x < -20) p.x = W + 20; else if (p.x > W + 20) p.x = -20;
        var a = p.a * (focus ? 0.3 : 1) * (0.65 + 0.35 * Math.sin(now / 1000 * p.tw + p.ph));
        var col = herb ? '228,196,140' : '216,184,120';
        ctx.beginPath();
        ctx.fillStyle = 'rgba(' + col + ',' + a.toFixed(3) + ')';
        ctx.arc(p.x, p.y, p.r, 0, 6.2832);
        ctx.fill();
      }
    }
    window.addEventListener('resize', resize);
    document.addEventListener('visibilitychange', function () { last = 0; });
    resize();
    if (!reduce) raf = requestAnimationFrame(frame);
    else { sync(); }
    window.__tuiDust = function (v) { paused = !v; };
    window.__tuiDustState = function () { return { count: ps.length, paused: paused, reduce: reduce, raf: raf }; };
  }

  /* ============================================================ 10. 待机复位（kiosk） */
  var IDLE_MS = 60000, CD_SECS = 10;
  var idleState = { last: performance.now(), countdown: 0, cdEnd: 0, timer: 0, on: false };
  function ensureIdleUi() {
    var el = $('tuiIdle'); if (el) return el;
    el = document.createElement('div'); el.id = 'tuiIdle'; el.setAttribute('role', 'alertdialog'); el.setAttribute('aria-label', '即将返回待机首页');
    el.innerHTML = '<div class="idle-card"><div class="idle-num" id="tuiIdleNum">10</div>' +
      '<div class="idle-txt"><b>即将返回待机首页</b><small>继续触摸屏幕即可取消 · Touch to stay</small></div>' +
      '<button class="idle-btn" id="tuiIdleStay" type="button">继续浏览</button></div>';
    document.body.appendChild(el);
    $('tuiIdleStay').addEventListener('click', function () { resetIdle(); });
    return el;
  }
  function idlePlaying() {
    try {
      if (typeof PROCESS3D !== 'undefined' && PROCESS3D.active) return true;
      if (document.body.classList.contains('process3d-active')) return true;
    } catch (e) {}
    return false;
  }
  function startCountdown() {
    idleState.countdown = CD_SECS;
    idleState.cdEnd = performance.now() + CD_SECS * 1000;
    var el = ensureIdleUi(); el.classList.add('open');
    $('tuiIdleNum').textContent = String(CD_SECS);
  }
  function hideCountdown() { var el = $('tuiIdle'); if (el) el.classList.remove('open'); idleState.countdown = 0; }
  function resetIdle() {
    idleState.last = performance.now();
    if (idleState.countdown > 0) hideCountdown();
  }
  function tickIdle() {
    if (!KIOSK || !idleState.on) return;
    var now = performance.now();
    if (idlePlaying()) { idleState.last = now; if (idleState.countdown > 0) hideCountdown(); return; }
    if (idleState.countdown > 0) {
      var rem = Math.max(0, (idleState.cdEnd - now) / 1000);
      idleState.countdown = rem;
      var el = $('tuiIdleNum'); if (el) el.textContent = String(Math.max(0, Math.ceil(rem)));
      if (rem <= 0) {
        idleState.on = false; hideCountdown();
        document.body.dataset.state = 'reset';
        var home = (location.protocol === 'file:' ? 'index.html' : (location.pathname.replace(/[^/]*$/, '') || '/')) + '?attract=1&kiosk=1';
        setTimeout(function () { try { location.href = home; } catch (e) {} }, 600);
      }
      return;
    }
    if (now - idleState.last >= IDLE_MS) { startCountdown(); }
  }
  function initIdle() {
    if (!KIOSK) return;
    idleState.on = true;
    var evs = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'mousedown', 'mousemove'];
    evs.forEach(function (ev) { document.addEventListener(ev, resetIdle, { capture: true, passive: true }); });
    idleState.timer = setInterval(tickIdle, 250);
    window.__tuiIdle = { state: idleState, reset: resetIdle, testStart: function () { if (KIOSK) startCountdown(); }, force: function () { if (KIOSK) idleState.last = performance.now() - IDLE_MS; } };
  }

  /* ============================================================ 11. 接入 / 包装 */
  var origRenderHerbCard = null, origRenderHerbLiterature = null, origShowLabel = null;
  function installWrappers() {
    if (window.__tuiWrapped) return; window.__tuiWrapped = true;
    origRenderHerbCard = window.renderHerbCard;
    origRenderHerbLiterature = window.renderHerbLiterature;
    origShowLabel = window.showLabel;
    window.renderHerbCard = function () {
      try {
        if (typeof LIBRARY_STATE !== 'undefined' && LIBRARY_STATE.on) return origRenderHerbCard.apply(this, arguments);
        if (document.body.classList.contains('herb-mode') || !document.body.classList.contains('tui')) return origRenderHerbCard.apply(this, arguments);
      } catch (e) {}
      return tuiRenderHerbCard();
    };
    window.renderHerbLiterature = function () {
      try {
        if (typeof LIBRARY_STATE !== 'undefined' && LIBRARY_STATE.on) return origRenderHerbLiterature.apply(this, arguments);
        if (document.body.classList.contains('herb-mode') || !document.body.classList.contains('tui')) return origRenderHerbLiterature.apply(this, arguments);
      } catch (e) {}
      return tuiRenderEvidence();
    };
    if (typeof origShowLabel === 'function') {
      window.showLabel = function () {
        var r = origShowLabel.apply(this, arguments);
        try { if (!document.body.classList.contains('herb-mode')) scheduleOracleRender(); } catch (e) {}
        return r;
      };
    }
    var wrapAfter = function (name, after) {
      var orig = window[name]; if (typeof orig !== 'function') return;
      window[name] = function () {
        var r = orig.apply(this, arguments);
        try { after.apply(this, arguments); } catch (e) { console.warn('[tui] after ' + name, e); }
        return r;
      };
    };
    wrapAfter('activateHerb', function () {
      syncMode();
      if (document.body.classList.contains('herb-mode')) return;   // 中药厅：原版界面，不再重绘新面板
      tuiRenderHerbCard(); tuiRenderEvidence(); updateCrumb(); updateDock(); updateHerbTop();
      // 左栏主按钮/警示区已重建，滚动条归零
      var rows = document.querySelector('#herbCard .tui-rows'); if (rows) rows.scrollTop = 0;
    });
    wrapAfter('setSection', function () {
      syncMode();
      if (!document.body.classList.contains('herb-mode')) { tuiRenderOracle(); updateCrumb(); updateDock(); }
    });
    wrapAfter('sampleGlyph3D', function () { if (!document.body.classList.contains('herb-mode')) scheduleOracleRender(); });
    wrapAfter('toggleCamera', function () { setTimeout(syncCam, 30); });
    wrapAfter('setHerb', function (name) {
      if (document.body.classList.contains('herb-mode')) return;   // 中药厅：原 setHerb → activateHerb 已由原脚本刷新
      syncMode(); updateDock();
      tabState.herb = '古籍';
      tuiRenderHerbCard(); tuiRenderEvidence(); updateCrumb(); updateDock();
    });
  }
  function syncMode() {
    var herbMode = document.body.classList.contains('herb-mode');
    // 新版 UI 层仅服务甲骨厅；中药厅保留/恢复原版界面（body 上不加 tui → 新组件样式与脚本全部让位）
    document.body.classList.toggle('tui', !herbMode);
    document.body.dataset.hall = herbMode ? 'herb' : 'oracle';
    if (herbMode) { document.title = '溯源本草'; api.closeOracleOverlays(); }
    else { document.title = '智解甲骨'; api.closeHerbOverlays(); }
    var g = (typeof curGlyph3D !== 'undefined' && curGlyph3D) || null;
    document.body.dataset.glyph = g && g.ch ? g.ch : '';
    if (!herbMode) { ensureEvolution(); ensureZdicText(); var d = $('tuiDockPicker'); if (d) d.setAttribute('aria-label', '选择甲骨字形'); if (window.__tuiGlowRepaint) window.__tuiGlowRepaint(); }
    updateCrumb(); updateDock(); updatePageState();
  }

  /* ============================================================ 12. 对外 API 与初始化 */
  var api = {
    openPicker: openPicker, closePicker: closePicker, openObserve: openObserve, closeObserve: closeObserve,
    openGlyphPicker: openGlyphPicker, closeGlyphPicker: closeGlyphPicker,
    renderOracle: function () { try { tuiRenderOracle(); } catch (e) {} },
    renderHerb: function () { try { tuiRenderHerbCard(); tuiRenderEvidence(); updateCrumb(); updateDock(); } catch (e) {} },
    setTab: function (t) { tabState.herb = t; tuiRenderEvidence(); },
    closeOracleOverlays: function () {
      if (document.body.classList.contains('herb-mode')) return;
    },
    closeHerbOverlays: function () {
      closeOverlay($('tuiPickerModal'));
    },
    state: function () {
      return {
        hall: document.body.dataset.hall, state: document.body.dataset.state, herb: curHerbName(),
        pickerOpen: !!document.querySelector('.tui-overlay.open'),
        observeOpen: !!($('tuiObserve') && $('tuiObserve').classList.contains('open')),
        kiosk: KIOSK, lowq: LOWQ, tab: tabState.herb
      };
    }
  };
  window.TUI = api;

  function boot() {
    if (!document.body) return false;
    if (!(typeof HERB_INFO !== 'undefined' && typeof activateHerb === 'function')) return false;
    if (document.body.classList.contains('tui')) return true;
    // 初始：中药厅不启用新版 UI 层；甲骨厅启用（后续 syncMode 会随板块切换）
    document.body.classList.toggle('tui', !document.body.classList.contains('herb-mode'));
    if (KIOSK) document.body.classList.add('kiosk');
    if (document.body.classList.contains('part-open')) document.body.classList.remove('tui-observe-open');
    // 甲骨厅使用新版顶栏（左上返回 + 面包屑，右上不再放重复的「手势控制 / 全屏」）
    // 与新版底部胶囊 dock（手势控制 / 全屏 / 字形选择）；尺寸已缩到与原版底栏一致。
    buildTopbar();
    buildDock();
    buildOraclePanels();
    // 窗口尺寸变化时，标签下划线按像素定位需要跟着重新对齐
    window.addEventListener('resize', function () {
      var r = $('tuiOracleRight'); if (!r) return;
      var ink = r.querySelector('.tui-tab-ink'), btn = r.querySelector('.tui-tab.on');
      if (ink && btn) placeTabInk(ink, btn);
    });
    // 本草厅恢复原版底栏后，原「药材 ▾」按钮改为打开新版药材选择弹层（原 #herbPop 保持隐藏）
    var origHerbBtn = $('btnHerbs');
    if (origHerbBtn) origHerbBtn.addEventListener('click', function (e) {
      if (!document.body.classList.contains('tui')) return;   // 原版面：交给原「药材 ▾」下拉逻辑
      e.preventDefault(); e.stopImmediatePropagation();
      openPicker();
    }, true);
    // 原左下「‹ 展厅」返回：先处理新层（观察页 / 弹层 / kiosk 参数），其余交给原返回逻辑
    var origBack = $('btnBack');
    if (origBack) origBack.addEventListener('click', function (e) {
      var ob = $('tuiObserve');
      if (ob && ob.classList.contains('open')) { e.preventDefault(); e.stopImmediatePropagation(); closeObserve(); return; }
      var ov = document.querySelector('.tui-overlay.open');
      if (ov) { e.preventDefault(); e.stopImmediatePropagation(); closeOverlay(ov); return; }
      if (KIOSK) {
        e.preventDefault(); e.stopImmediatePropagation();
        var home = (location.protocol === 'file:' ? 'index.html' : (location.pathname.replace(/[^/]*$/, '') || '/'));
        try { location.replace(home + (home.indexOf('?') >= 0 ? '&' : '?') + 'kiosk=1'); } catch (err) { location.href = home; }
      }
    }, true);
    installWrappers();
    syncMode();
    tuiRenderHerbCard(); tuiRenderEvidence(); tuiRenderOracle(); updateCrumb(); updateDock();
    initGlow();
    initDust();
    initIdle();
    if (KIOSK) {
      document.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    }
    // 全局键盘：Esc 关闭弹层 / 观察页
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      var open = document.querySelector('.tui-overlay.open');
      if (open) { closeOverlay(open); return; }
      if ($('tuiObserve') && $('tuiObserve').classList.contains('open')) closeObserve();
    });
    // 旧的分类弹层等打开时 -> 让背景进入聚焦态
    var mo = new MutationObserver(function () {
      updatePageState();
      var t = document.body.classList.contains('herb-mode');
      document.body.dataset.hall = t ? 'herb' : 'oracle';
    });
    mo.observe(document.body, { attributes: true, attributeFilter: ['class', 'data-state'] });
    updatePageState();
    // 新版 UI 已接管并完成首屏渲染：解除甲骨厅加载前遮罩
    document.documentElement.classList.remove('mode-oracle-pending');
    return true;
  }

  // 脚本在 body 末尾同步执行：若主脚本已就绪则立即接管，否则轮询等待（最多 ~12s）
  var tries = 0;
  (function wait() {
    if (boot()) return;
    if (++tries > 600) { console.warn('[tui] boot timeout'); return; }
    setTimeout(wait, 20);
  })();

  // 诊断信息（自测用）
  window.addEventListener('load', function () { setTimeout(function () { try { api.renderHerb(); api.renderOracle(); } catch (e) {} }, 1200); });
})();

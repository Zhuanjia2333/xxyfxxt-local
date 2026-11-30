/* 奖状版式设计器：所见即所得，拖动/缩放/吸附辅助线，可加文字、图片、线条，多套版式与预设 */
(function () {
  const MMPX = 96 / 25.4;
  const PAGE = { landscape: [297, 210], portrait: [210, 297] };
  // 字体栈只用单引号，避免写进 style="..." 时把属性截断
  const FONT_STACK = {
    STKaiti: "'STKaiti','KaiTi','楷体',serif",
    SimSun: "'SimSun','宋体',serif",
    SimHei: "'SimHei','黑体',sans-serif",
    "Microsoft YaHei": "'Microsoft YaHei','微软雅黑',sans-serif",
    STXingkai: "'STXingkai','华文行楷','STKaiti','KaiTi',serif",
    LiSu: "'LiSu','隶书','STKaiti',serif",
    FangSong: "'FangSong','仿宋',serif",
  };
  const KIND_LABEL = { text: "文字", image: "图片", line: "线条" };
  const SAMPLE = { 姓名: "张同学", 学号: "2025000001", 学院: "文旅学院",
    学年: "2026-2027学年第一学期", 奖项: "优秀学生信息员", 得分: "93.0",
    等级: "优秀", 日期: "2026年11月30日" };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fill = (tpl) => String(tpl ?? "").replace(/\{\{\s*([^{}]+?)\s*\}\}/g, (m, k) =>
    (SAMPLE[k] != null ? SAMPLE[k] : m));
  const fillHtml = (tpl) => esc(fill(tpl)).replace(esc(SAMPLE.姓名), `<b class="nm">${esc(SAMPLE.姓名)}</b>`);
  function setIn(o, path, v) {
    const ks = path.split("."); const last = ks.pop();
    const t = ks.reduce((a, k) => (a[k] = a[k] || {}), o); t[last] = v;
  }
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const r1 = (v) => Math.round(v * 10) / 10;

  async function renderCertDesigner(host, opt = {}) {
    const api = window.__api || ((p, o) => fetch(p, o).then((r) => r.json()));
    host.innerHTML = `<div class="cd-loading muted">正在载入版式…</div>`;
    let pack;
    try { pack = await api("/api/cert-styles"); } catch (e) {
      host.innerHTML = `<div class="cd-loading err">版式加载失败：${esc(e.message)}</div>`; return;
    }
    const LABELS = pack.labels || {}, ORDER = pack.order || [], FONTS = pack.fonts || [],
      ALIGNS = pack.aligns || [], PRESETS = pack.presets || [];
    let rows = pack.rows || [];
    let cur = (rows.find((r) => r.is_default) || rows[0] || {}).id;
    let lay = clone((rows.find((r) => r.id === cur) || {}).data || pack.defaults);
    if (!Array.isArray(lay.extras)) lay.extras = [];
    let sel = "title", tab = "block", hist = [], future = [];

    host.innerHTML = `
    <div class="cd-toolbar">
      <select class="input" id="cd-style"></select>
      <button class="btn" id="cd-save">保存</button>
      <button class="btn ghost" id="cd-preset">套用预设</button>
      <button class="btn ghost" id="cd-undo" title="撤销 Ctrl+Z">撤销</button>
      <button class="btn ghost" id="cd-redo" title="重做 Ctrl+Shift+Z">重做</button>
      <button class="btn" id="cd-preview">预览 / 打印样本</button>
      <span class="cd-grow"></span>
      <span class="cd-msg small muted" id="cd-msg"></span>
    </div>
    <div class="cd-toolbar cd-toolbar-2">
      <span class="cd-tag">加元素</span>
      <button class="btn ghost small" id="cd-add-text">文字</button>
      <button class="btn ghost small" id="cd-add-img">图片</button>
      <button class="btn ghost small" id="cd-add-line">线条</button>
      <input type="file" id="cd-newimg" accept="image/*" hidden>
      <span class="cd-tag">版式</span>
      <button class="btn ghost small" id="cd-new">新建</button>
      <button class="btn ghost small" id="cd-copy">另存为</button>
      <button class="btn ghost small" id="cd-rename">重命名</button>
      <button class="btn ghost small" id="cd-default">设为默认</button>
      <button class="btn ghost small" id="cd-del">删除</button>
    </div>
    <div class="cd-wrap">
      <div class="cd-stage" id="cd-stage">
        <div class="cd-canvas" id="cd-canvas">
          <div class="cd-page" id="cd-page">
            <i class="cd-frame" id="cd-frame"></i>
            <i class="cd-frame-in" id="cd-frame-in"></i>
            <i class="cd-cn tl"></i><i class="cd-cn tr"></i><i class="cd-cn bl"></i><i class="cd-cn br"></i>
            <i class="cd-guide v" id="cd-gv"></i>
            <div class="cd-inner" id="cd-inner"></div>
          </div>
        </div>
        <div class="cd-tip small muted">拖动移动、拖右下角改宽度；方向键微调，Delete 删除自定义块，Ctrl+Z 撤销</div>
      </div>
      <aside class="cd-panel" id="cd-panel"></aside>
    </div>`;

    const $ = (x) => host.querySelector(x);
    const pageEl = $("#cd-page"), canvasEl = $("#cd-canvas"), frameEl = $("#cd-frame"),
      frameInEl = $("#cd-frame-in"), innerEl = $("#cd-inner"), stageEl = $("#cd-stage"),
      panelEl = $("#cd-panel"), msgEl = $("#cd-msg"), styleSel = $("#cd-style"),
      gvEl = $("#cd-gv");

    const curRow = () => rows.find((r) => r.id === cur) || {};
    const extraOf = (k) => lay.extras.find((e) => e.id === k);
    const boxOf = (k) => lay.blocks[k] || extraOf(k) || null;
    function labelOf(k) {
      if (LABELS[k]) return LABELS[k];
      const e = extraOf(k);
      if (!e) return k;
      const n = lay.extras.filter((x) => x.kind === e.kind).indexOf(e) + 1;
      return (KIND_LABEL[e.kind] || "元素") + n;
    }
    function msg(t, err) {
      msgEl.textContent = t || "";
      msgEl.style.color = err ? "#b4453c" : "";
      clearTimeout(msgEl._h);
      if (t) msgEl._h = setTimeout(() => { msgEl.textContent = ""; }, 2600);
    }
    function fillSelect() {
      styleSel.innerHTML = rows.map((r) =>
        `<option value="${r.id}" ${r.id === cur ? "selected" : ""}>${esc(r.name)}${r.is_default ? "（默认）" : ""}</option>`).join("");
    }

    /* ---------- 撤销 ---------- */
    function snap() {
      hist.push(JSON.stringify(lay));
      if (hist.length > 60) hist.shift();
      future = [];
    }
    function undo() {
      if (!hist.length) return msg("没有可撤销的操作", true);
      future.push(JSON.stringify(lay));
      lay = JSON.parse(hist.pop());
      if (!Array.isArray(lay.extras)) lay.extras = [];
      paint(); renderPanel(); msg("已撤销");
    }
    function redo() {
      if (!future.length) return msg("没有可重做的操作", true);
      hist.push(JSON.stringify(lay));
      lay = JSON.parse(future.pop());
      if (!Array.isArray(lay.extras)) lay.extras = [];
      paint(); renderPanel(); msg("已重做");
    }

    /* ---------- 画布 ---------- */
    function frameBorder() {
      const f = lay.frame, w = Math.max(0.5, Number(f.width) || 3);
      if (f.type === "none") return "none";
      if (f.type === "double") return `${Math.max(3, w)}pt double ${f.color}`;
      return `${w}pt solid ${f.color}`;
    }
    function blockHtml(k) {
      const b = lay.blocks[k];
      if (!b || !b.show) return "";
      const pos = `left:${b.x}%;top:${b.y}%;width:${b.w}%;transform:rotate(${b.rot}deg);opacity:${b.op}`;
      const handle = `<i class="cd-handle" data-resize="${k}"></i>`;
      if (k === "seal") {
        if (b.image) {
          return `<div class="cd-blk cd-seal" data-key="${k}" style="${pos}">`
            + `<img class="cd-seal-img" src="${esc(b.image)}" alt="">${handle}</div>`;
        }
        const shape = b.shape === "circle"
          ? "border-radius:50%;aspect-ratio:1/1" : "border-radius:2mm";
        return `<div class="cd-blk cd-seal" data-key="${k}" style="${pos}">`
          + `<div class="cd-seal-in" style="${shape};border:1.6pt solid ${b.color};color:${b.color};`
          + `font-family:${FONT_STACK[b.font] || FONT_STACK.SimSun};font-size:${b.size}pt">${esc(b.text || "")}</div>`
          + `${handle}</div>`;
      }
      const css = `${pos};font-family:${FONT_STACK[b.font] || FONT_STACK.STKaiti};font-size:${b.size}pt;`
        + `color:${b.color};text-align:${b.align};letter-spacing:${b.ls}px;line-height:${b.lh};`
        + `font-weight:${b.bold ? 700 : 400}`;
      let body;
      if (k === "body") {
        body = String(b.text || "").split("\n").filter((x) => x.trim() !== "")
          .map((p) => `<p>${fillHtml(p)}</p>`).join("");
      } else {
        body = fillHtml(b.text);
      }
      return `<div class="cd-blk" data-key="${k}" style="${css}">${body}${handle}</div>`;
    }
    function extraHtml(e) {
      if (!e || !e.show) return "";
      const pos = `left:${e.x}%;top:${e.y}%;width:${e.w}%;transform:rotate(${e.rot}deg);opacity:${e.op}`;
      const handle = `<i class="cd-handle" data-resize="${e.id}"></i>`;
      if (e.kind === "image") {
        return `<div class="cd-blk cd-imgblk" data-key="${e.id}" style="${pos}">`
          + (e.src ? `<img src="${esc(e.src)}" style="object-fit:${e.fit}" alt="">`
            : `<div class="cd-ph">点右侧上传图片</div>`) + `${handle}</div>`;
      }
      if (e.kind === "line") {
        return `<div class="cd-blk cd-lineblk" data-key="${e.id}" style="${pos}">`
          + `<i style="border-top:${e.thickness}pt ${e.dash} ${e.color}"></i>${handle}</div>`;
      }
      const css = `${pos};font-family:${FONT_STACK[e.font] || FONT_STACK.STKaiti};font-size:${e.size}pt;`
        + `color:${e.color};text-align:${e.align};letter-spacing:${e.ls}px;line-height:${e.lh};`
        + `font-weight:${e.bold ? 700 : 400}`;
      return `<div class="cd-blk" data-key="${e.id}" style="${css}">${fillHtml(e.text)}${handle}</div>`;
    }
    function paint() {
      const [W, H] = PAGE[lay.page.orient] || PAGE.landscape;
      pageEl.style.width = W + "mm";
      pageEl.style.height = H + "mm";
      pageEl.style.background = lay.page.bg;
      pageEl.style.backgroundImage = lay.page.bg_image ? `url("${lay.page.bg_image}")` : "none";
      pageEl.style.backgroundSize = lay.page.bg_fit;
      pageEl.style.backgroundPosition = "center";
      pageEl.style.backgroundRepeat = "no-repeat";
      frameEl.style.inset = lay.frame.gap + "mm";
      frameEl.style.border = frameBorder();
      frameInEl.style.display = lay.frame.inner ? "block" : "none";
      frameInEl.style.inset = (Number(lay.frame.gap) + 2.2) + "mm";
      frameInEl.style.borderColor = lay.frame.inner_color;
      host.querySelectorAll(".cd-cn").forEach((n) => {
        n.style.display = (lay.frame.corner === "bracket" && lay.frame.type !== "none") ? "block" : "none";
        n.style.borderColor = lay.frame.inner_color;
        n.style.inset = "auto";
        if (n.classList.contains("tl")) { n.style.left = (Number(lay.frame.gap) + 2.2) + "mm"; n.style.top = (Number(lay.frame.gap) + 2.2) + "mm"; }
        if (n.classList.contains("tr")) { n.style.right = (Number(lay.frame.gap) + 2.2) + "mm"; n.style.top = (Number(lay.frame.gap) + 2.2) + "mm"; }
        if (n.classList.contains("bl")) { n.style.left = (Number(lay.frame.gap) + 2.2) + "mm"; n.style.bottom = (Number(lay.frame.gap) + 2.2) + "mm"; }
        if (n.classList.contains("br")) { n.style.right = (Number(lay.frame.gap) + 2.2) + "mm"; n.style.bottom = (Number(lay.frame.gap) + 2.2) + "mm"; }
      });
      innerEl.style.inset = lay.page.margin + "mm";
      innerEl.innerHTML = ORDER.filter((k) => k !== "seal").map(blockHtml).join("")
        + lay.extras.map(extraHtml).join("") + blockHtml("seal");
      const sn = innerEl.querySelector(`.cd-blk[data-key="${sel}"]`);
      if (sn) sn.classList.add("sel");
      fit();
    }
    function fit() {
      const [W, H] = PAGE[lay.page.orient] || PAGE.landscape;
      const avail = stageEl.clientWidth - 32;
      const sc = Math.min(1, avail / (W * MMPX));
      pageEl.style.transform = `scale(${sc})`;
      pageEl.style.transformOrigin = "top left";
      canvasEl.style.width = (W * MMPX * sc) + "px";
      canvasEl.style.height = (H * MMPX * sc) + "px";
      stageEl.style.minHeight = (H * MMPX * sc + 56) + "px";
    }
    window.addEventListener("resize", () => { if (document.body.contains(host)) fit(); });

    /* ---------- 拖动 / 缩放 ---------- */
    innerEl.addEventListener("pointerdown", (e) => {
      const handle = e.target.closest(".cd-handle");
      const blk = e.target.closest(".cd-blk");
      if (!blk) { sel = "page"; tab = "page"; renderPanel(); paint(); return; }
      e.preventDefault();
      const key = blk.dataset.key;
      const box = boxOf(key);
      if (!box) return;
      if (sel !== key) { sel = key; paint(); }
      renderPanel();
      const rect = innerEl.getBoundingClientRect();
      const sx = e.clientX, sy = e.clientY;
      const ox = box.x, oy = box.y, ow = box.w;
      const resizing = !!handle;
      snap();
      const move = (ev) => {
        const dx = (ev.clientX - sx) / rect.width * 100;
        const dy = (ev.clientY - sy) / rect.height * 100;
        if (resizing) {
          box.w = r1(Math.max(1, Math.min(110, ow + dx)));
        } else {
          let nx = ox + dx;
          const center = Math.abs(nx + box.w / 2 - 50) < 1.4;
          if (center) { nx = 50 - box.w / 2; gvEl.style.display = "block"; }
          else gvEl.style.display = "none";
          box.x = r1(Math.max(-20, Math.min(102, nx)));
          box.y = r1(Math.max(-18, Math.min(112, oy + dy)));
        }
        blk.style.left = box.x + "%";
        blk.style.top = box.y + "%";
        blk.style.width = box.w + "%";
        syncPos();
      };
      const up = () => {
        document.removeEventListener("pointermove", move);
        document.removeEventListener("pointerup", up);
        gvEl.style.display = "none";
        paint();
      };
      document.addEventListener("pointermove", move);
      document.addEventListener("pointerup", up);
    });

    /* ---------- 键盘 ---------- */
    document.addEventListener("keydown", (e) => {
      if (!document.body.contains(host)) return;
      const inField = /input|textarea|select/i.test(e.target.tagName || "");
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        if (inField) return;
        e.preventDefault();
        if (e.shiftKey) redo(); else undo();
        return;
      }
      if (inField) return;
      if ((e.key === "Delete" || e.key === "Backspace") && extraOf(sel)) {
        e.preventDefault();
        snap();
        lay.extras = lay.extras.filter((x) => x.id !== sel);
        sel = "title"; paint(); renderPanel();
        return;
      }
      const box = boxOf(sel);
      if (!box) return;
      const step = e.shiftKey ? 1 : 0.2;
      const map = { ArrowLeft: ["x", -step], ArrowRight: ["x", step], ArrowUp: ["y", -step], ArrowDown: ["y", step] };
      const m = map[e.key];
      if (!m) return;
      e.preventDefault();
      snap();
      box[m[0]] = r1(Math.max(-20, Math.min(112, box[m[0]] + m[1])));
      paint(); syncPos();
    });

    /* ---------- 右侧面板 ---------- */
    const ctlText = (path, val, rows_) =>
      `<textarea class="input" data-k="${path}" data-t="text" rows="${rows_ || 2}">${esc(val)}</textarea>`;
    const ctlInput = (path, val) => `<input class="input" data-k="${path}" data-t="text" value="${esc(val)}">`;
    const ctlRange = (path, val, lo, hi, step) =>
      `<div class="cd-range"><input type="range" min="${lo}" max="${hi}" step="${step || 0.5}" data-k="${path}" data-t="num" value="${Number(val)}">`
      + `<input class="input num cd-rn" type="number" min="${lo}" max="${hi}" step="${step || 0.5}" data-k="${path}" data-t="num" value="${Number(val)}"></div>`;
    const ctlColor = (path, val) => `<input class="input cd-color" type="color" data-k="${path}" data-t="color" value="${val}">`;
    const ctlSelect = (path, val, opts) => `<select class="input" data-k="${path}" data-t="select">${opts.map(([v, t]) =>
      `<option value="${esc(v)}" ${String(v) === String(val) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    const ctlBool = (path, val, text) =>
      `<label class="cd-check"><input type="checkbox" data-k="${path}" data-t="bool" ${Number(val) ? "checked" : ""}> ${esc(text)}</label>`;
    const R = (label, inner) => `<div class="cd-row"><span>${label}</span><div>${inner}</div></div>`;

    function pagePanel() {
      const p = lay.page, f = lay.frame;
      return `
        <div class="cd-block-title">纸张</div>
        ${R("方向", ctlSelect("page.orient", p.orient, [["landscape", "A4 横向"], ["portrait", "A4 纵向"]]))}
        ${R("底色", ctlColor("page.bg", p.bg))}
        ${R("内边距", ctlRange("page.margin", p.margin, 4, 40, 0.5))}
        ${R("底图", `<div class="cd-file"><input type="file" id="cd-bg" accept="image/*" hidden>
          <button class="btn ghost small" id="cd-bg-btn">${p.bg_image ? "更换底图" : "上传底图"}</button>
          ${p.bg_image ? `<button class="btn ghost small" id="cd-bg-del">清除</button>` : ""}</div>`)}
        ${p.bg_image ? R("铺法", ctlSelect("page.bg_fit", p.bg_fit, [["cover", "铺满裁切"], ["contain", "完整显示"]])) : ""}
        <div class="cd-block-title mt16">边框</div>
        ${R("线型", ctlSelect("frame.type", f.type, [["double", "双线"], ["single", "单线"], ["none", "不画边框"]]))}
        ${R("颜色", ctlColor("frame.color", f.color))}
        ${R("线宽", ctlRange("frame.width", f.width, 0.5, 8, 0.5))}
        ${R("距边", ctlRange("frame.gap", f.gap, 0, 40, 0.5))}
        ${R("内框", `<div>${ctlBool("frame.inner", f.inner, "加一圈细内框")}
          <div class="mt8">${ctlColor("frame.inner_color", f.inner_color)}</div></div>`)}
        ${R("角饰", ctlSelect("frame.corner", f.corner, [["bracket", "四角角线"], ["none", "不加"]]))}
        ${R("落款日期", ctlInput("page.date_text", p.date_text || ""))}
        <div class="cd-hint small muted">日期留空则打印当天；正文里用 <code>{{日期}}</code> 引用。</div>`;
    }

    function chipsHtml(active) {
      const base = ORDER.map((x) =>
        `<button class="chipbtn ${x === active ? "on" : ""}" data-pick="${x}">${esc(LABELS[x] || x)}</button>`).join("");
      const ex = lay.extras.map((e) =>
        `<button class="chipbtn ${e.id === active ? "on" : ""}" data-pick="${e.id}">${esc(labelOf(e.id))}</button>`).join("");
      return `<div class="cd-chips">${base}${ex}</div>`;
    }

    function blockPanel() {
      const k = sel === "page" ? "" : sel;
      if (!k) {
        return `${chipsHtml("")}
          <div class="cd-empty muted">先在上方选一个文字块，或直接在左侧画布上点选。<br>纸张方向、底纹、边框在「纸张与边框」里调。</div>`;
      }
      const b = lay.blocks[k] || extraOf(k);
      const exObj = extraOf(k);
      const showPath = exObj ? `extras.${lay.extras.indexOf(exObj)}.show` : `blocks.${k}.show`;
      const aligned = `<div class="cd-quick">
        <button class="btn ghost small" data-quick="cx">水平居中</button>
        <button class="btn ghost small" data-quick="lx">靠左</button>
        <button class="btn ghost small" data-quick="rx">靠右</button>
        <button class="btn ghost small" data-quick="full">铺满宽</button>
      </div>`;
      const head = `${chipsHtml(k)}
        <div class="cd-now">当前：<b>${esc(labelOf(k))}</b>
          <span>${ctlBool(showPath, b.show, "显示")}</span></div>`;
      if (exObj) return extraPanel(k, b, head, aligned);
      if (k === "seal") {
        return head + aligned + `
          ${R("文案", ctlInput(`blocks.${k}.text`, b.text))}
          ${R("形状", ctlSelect(`blocks.${k}.shape`, b.shape, [["circle", "圆章"], ["square", "方章"]]))}
          ${R("字号", ctlRange(`blocks.${k}.size`, b.size, 5, 24, 0.5))}
          ${R("颜色", ctlColor(`blocks.${k}.color`, b.color))}
          ${R("印章图", `<div class="cd-file"><input type="file" id="cd-seal-img" accept="image/*" hidden>
            <button class="btn ghost small" id="cd-seal-btn">${b.image ? "更换图片" : "上传印章图（PNG 透明底最佳）"}</button>
            ${b.image ? `<button class="btn ghost small" id="cd-seal-del">改回文字章</button>` : ""}</div>`)}
          ${R("旋转", ctlRange(`blocks.${k}.rot`, b.rot, -180, 180, 1))}
          ${R("不透明", ctlRange(`blocks.${k}.op`, b.op, 0.1, 1, 0.02))}
          ${R("位置", posCtl(k))}
          ${R("宽度", ctlRange(`blocks.${k}.w`, b.w, 5, 60, 0.5))}`;
      }
      return head + aligned + `
        ${R("内容", ctlText(`blocks.${k}.text`, b.text, k === "body" ? 5 : 2))}
        ${R("字体", ctlSelect(`blocks.${k}.font`, b.font, FONTS))}
        ${R("字号", ctlRange(`blocks.${k}.size`, b.size, 6, 90, 0.5))}
        ${R("颜色", ctlColor(`blocks.${k}.color`, b.color))}
        ${R("对齐", ctlSelect(`blocks.${k}.align`, b.align, ALIGNS))}
        ${R("行距", ctlRange(`blocks.${k}.lh`, b.lh, 1, 4, 0.05))}
        ${R("字距", ctlRange(`blocks.${k}.ls`, b.ls, -3, 30, 0.5))}
        ${R("加粗", ctlBool(`blocks.${k}.bold`, b.bold, "加粗"))}
        ${R("旋转", ctlRange(`blocks.${k}.rot`, b.rot, -180, 180, 1))}
        ${R("位置", posCtl(k))}
        ${R("宽度", ctlRange(`blocks.${k}.w`, b.w, 5, 110, 0.5))}
        ${k === "body" ? `<div class="cd-hint small muted">正文变量：<code>{{姓名}}</code> <code>{{学号}}</code> <code>{{学院}}</code> <code>{{学年}}</code> <code>{{奖项}}</code> <code>{{得分}}</code> <code>{{日期}}</code>；分段用回车。</div>` : ""}`;
    }

    function extraPanel(k, e, head, aligned) {
      const p = `extras.${lay.extras.indexOf(e)}`;
      const common = `
        ${R("位置", posCtl(k, p))}
        ${R("宽度", ctlRange(`${p}.w`, e.w, 1, 110, 0.5))}
        ${R("旋转", ctlRange(`${p}.rot`, e.rot, -180, 180, 1))}
        ${R("不透明", ctlRange(`${p}.op`, e.op, 0.1, 1, 0.02))}`;
      const foot = `<div class="row mt12"><button class="btn ghost small" data-del-extra="${esc(k)}">删除这个${esc(KIND_LABEL[e.kind])}</button></div>`;
      if (e.kind === "image") {
        return head + aligned + `
          ${R("图片", `<div class="cd-file"><input type="file" id="cd-ex-img" accept="image/*" hidden>
            <button class="btn ghost small" id="cd-ex-btn">${e.src ? "更换图片" : "上传图片"}</button></div>`)}
          ${R("铺法", ctlSelect(`${p}.fit`, e.fit, [["contain", "完整显示"], ["cover", "填满裁切"]]))}
          ${common}${foot}`;
      }
      if (e.kind === "line") {
        return head + aligned + `
          ${R("颜色", ctlColor(`${p}.color`, e.color))}
          ${R("粗细", ctlRange(`${p}.thickness`, e.thickness, 0.3, 8, 0.1))}
          ${R("线型", ctlSelect(`${p}.dash`, e.dash, [["solid", "实线"], ["dashed", "虚线"], ["dotted", "点线"]]))}
          ${common}${foot}`;
      }
      return head + aligned + `
        ${R("内容", ctlText(`${p}.text`, e.text, 3))}
        ${R("字体", ctlSelect(`${p}.font`, e.font, FONTS))}
        ${R("字号", ctlRange(`${p}.size`, e.size, 6, 90, 0.5))}
        ${R("颜色", ctlColor(`${p}.color`, e.color))}
        ${R("对齐", ctlSelect(`${p}.align`, e.align, ALIGNS))}
        ${R("行距", ctlRange(`${p}.lh`, e.lh, 1, 4, 0.05))}
        ${R("字距", ctlRange(`${p}.ls`, e.ls, -3, 30, 0.5))}
        ${R("加粗", ctlBool(`${p}.bold`, e.bold, "加粗"))}
        ${common}
        <div class="cd-hint small muted">同样支持变量：<code>{{姓名}}</code> <code>{{学号}}</code> <code>{{学院}}</code> <code>{{学年}}</code> <code>{{日期}}</code></div>${foot}`;
    }

    function posCtl(k, path) {
      const b = boxOf(k);
      const p = path || `blocks.${k}`;
      return `<div class="cd-pos">
        <label>横 <input class="input num" type="number" step="0.5" data-k="${p}.x" data-t="num" value="${b.x}"></label>
        <label>纵 <input class="input num" type="number" step="0.5" data-k="${p}.y" data-t="num" value="${b.y}"></label></div>`;
    }
    function syncPos() {
      const e = extraOf(sel);
      const p = e ? `extras.${lay.extras.indexOf(e)}` : `blocks.${sel}`;
      ["x", "y", "w"].forEach((f) => {
        panelEl.querySelectorAll(`[data-k="${p}.${f}"]`).forEach((n) => { n.value = boxOf(sel)[f]; });
      });
    }
    function renderPanel() {
      panelEl.innerHTML = `
        <div class="cd-seg">
          <button data-tab="block" class="${tab === "block" ? "on" : ""}">元素</button>
          <button data-tab="page" class="${tab === "page" ? "on" : ""}">纸张与边框</button>
        </div>
        <div class="cd-panel-body">${tab === "page" ? pagePanel() : blockPanel()}</div>`;
      bindPanel();
    }
    function bindPanel() {
      panelEl.querySelectorAll("[data-pick]").forEach((x) => x.addEventListener("click", () => {
        sel = x.dataset.pick; renderPanel(); paint();
      }));
      panelEl.querySelectorAll("[data-tab]").forEach((x) => x.addEventListener("click", () => {
        tab = x.dataset.tab; renderPanel();
      }));
      panelEl.querySelectorAll("[data-quick]").forEach((x) => x.addEventListener("click", () => {
        const b = boxOf(sel); if (!b) return;
        snap();
        const q = x.dataset.quick;
        if (q === "cx") b.x = r1(50 - b.w / 2);
        if (q === "lx") b.x = 0;
        if (q === "rx") b.x = r1(100 - b.w);
        if (q === "full") { b.x = 0; b.w = 100; }
        paint(); renderPanel();
      }));
      const del = panelEl.querySelector("[data-del-extra]");
      if (del) del.addEventListener("click", () => {
        snap();
        lay.extras = lay.extras.filter((x) => x.id !== sel);
        sel = "title"; paint(); renderPanel();
      });
      const bgBtn = panelEl.querySelector("#cd-bg-btn");
      if (bgBtn) bgBtn.addEventListener("click", () => panelEl.querySelector("#cd-bg").click());
      const bgInput = panelEl.querySelector("#cd-bg");
      if (bgInput) bgInput.addEventListener("change", () => upload(bgInput, (url) => { lay.page.bg_image = url; paint(); renderPanel(); }));
      const bgDel = panelEl.querySelector("#cd-bg-del");
      if (bgDel) bgDel.addEventListener("click", () => { lay.page.bg_image = ""; paint(); renderPanel(); });
      const sealBtn = panelEl.querySelector("#cd-seal-btn");
      if (sealBtn) sealBtn.addEventListener("click", () => panelEl.querySelector("#cd-seal-img").click());
      const sealInput = panelEl.querySelector("#cd-seal-img");
      if (sealInput) sealInput.addEventListener("change", () => upload(sealInput, (url) => { lay.blocks.seal.image = url; paint(); renderPanel(); }));
      const sealDel = panelEl.querySelector("#cd-seal-del");
      if (sealDel) sealDel.addEventListener("click", () => { lay.blocks.seal.image = ""; paint(); renderPanel(); });
      const exBtn = panelEl.querySelector("#cd-ex-btn");
      if (exBtn) exBtn.addEventListener("click", () => panelEl.querySelector("#cd-ex-img").click());
      const exInput = panelEl.querySelector("#cd-ex-img");
      if (exInput) exInput.addEventListener("change", () => upload(exInput, (url) => {
        const e = extraOf(sel); if (e) e.src = url;
        paint(); renderPanel();
      }));
    }
    async function upload(input, done) {
      const f = input.files && input.files[0];
      if (!f) return;
      const fd = new FormData(); fd.append("file", f);
      msg("上传中…");
      try {
        const r = await api("/api/cert-asset", { method: "POST", body: fd });
        if (r && r.url) { done(r.url); msg("图片已上传"); }
        else msg((r && r.error) || "上传失败", true);
      } catch (e) { msg("上传失败：" + e.message, true); }
    }
    let lastSnap = 0;
    function applyInput(t) {
      const path = t.dataset.k;
      if (!path) return;
      const kind = t.dataset.t || "text";
      let v = t.value;
      if (kind === "num") { v = Number(v); if (Number.isNaN(v)) return; }
      if (kind === "bool") v = t.checked ? 1 : 0;
      const now = Date.now();
      if (now - lastSnap > 700) { snap(); lastSnap = now; }
      if (path.startsWith("extras.")) {
        const [, idx, field] = path.split(".");
        const e = lay.extras[Number(idx)];
        if (!e) return;
        e[field] = v;
      } else {
        setIn(lay, path, v);
      }
      if (t.type === "range") {
        panelEl.querySelectorAll(`[data-k="${path}"].cd-rn`).forEach((n) => { n.value = v; });
      }
      paintKeepSel();
    }
    panelEl.addEventListener("input", (e) => applyInput(e.target));
    panelEl.addEventListener("change", (e) => {
      const t = e.target;
      if (t.dataset.k && (t.tagName === "SELECT" || t.type === "checkbox" || t.type === "color")) applyInput(t);
    });
    function paintKeepSel() {
      const keep = sel;
      paint();
      sel = keep;
      innerEl.querySelectorAll(".cd-blk").forEach((n) => {
        if (n.dataset.key === sel) n.classList.add("sel");
      });
    }

    /* ---------- 自定义元素 ---------- */
    function addExtra(kind) {
      snap();
      const id = kind[0] + Math.random().toString(36).slice(2, 6);
      const base = { id, kind, show: 1, x: 25, y: 45, w: kind === "line" ? 50 : 30, rot: 0, op: 1 };
      if (kind === "text") Object.assign(base, {
        text: "双击右侧改文字", font: "STKaiti", size: 14, color: "#23313f",
        bold: 0, align: "left", ls: 0, lh: 1.8 });
      if (kind === "image") Object.assign(base, { src: "", fit: "contain" });
      if (kind === "line") Object.assign(base, { color: "#B9A177", thickness: 0.8, dash: "solid" });
      lay.extras.push(base);
      sel = id; tab = "block";
      paint(); renderPanel();
      if (kind === "image") $("#cd-newimg").click();
      return id;
    }
    $("#cd-add-text").addEventListener("click", () => addExtra("text"));
    $("#cd-add-img").addEventListener("click", () => addExtra("image"));
    $("#cd-add-line").addEventListener("click", () => addExtra("line"));
    $("#cd-newimg").addEventListener("change", (e) => {
      upload(e.target, (url) => {
        const e2 = extraOf(sel); if (e2) e2.src = url;
        e.target.value = "";
        paint(); renderPanel();
      });
    });

    /* ---------- 顶部操作 ---------- */
    styleSel.addEventListener("change", () => {
      cur = Number(styleSel.value);
      lay = clone(curRow().data);
      if (!Array.isArray(lay.extras)) lay.extras = [];
      hist = []; future = [];
      sel = "title"; tab = "block";
      paint(); renderPanel(); msg("已切换到「" + curRow().name + "」");
    });
    const post = (body) => api("/api/cert-styles", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    async function reload(keepId) {
      pack = await api("/api/cert-styles");
      rows = pack.rows || [];
      cur = keepId && rows.some((r) => r.id === keepId) ? keepId
        : (rows.find((r) => r.is_default) || rows[0]).id;
      lay = clone(curRow().data);
      if (!Array.isArray(lay.extras)) lay.extras = [];
      hist = []; future = [];
      fillSelect(); paint(); renderPanel();
    }
    $("#cd-save").addEventListener("click", async () => {
      try {
        const r = await post({ id: cur, name: curRow().name, data: lay });
        rows = rows.map((x) => (x.id === r.id ? { ...x, data: r.data, name: r.name } : x));
        msg("已保存");
      } catch (e) { msg("保存失败：" + e.message, true); }
    });
    $("#cd-undo").addEventListener("click", undo);
    $("#cd-redo").addEventListener("click", redo);
    $("#cd-preset").addEventListener("click", () => {
      if (!PRESETS.length) return msg("后端没有返回预设", true);
      const box = document.createElement("div");
      box.className = "cd-modal";
      box.innerHTML = `<div class="cd-modal-in">
        <div class="cd-modal-hd"><b>套用预设版式</b><button class="btn ghost small" data-close>关闭</button></div>
        <div class="cd-presets">${PRESETS.map((p, i) =>
          `<button class="cd-preset-item" data-p="${i}"><b>${esc(p.name)}</b><span>${esc(p.desc || "")}</span></button>`).join("")}</div>
        <div class="cd-modal-tip small muted">套用后当前排版会被替换（可撤销），确认满意再点「保存」。</div>
      </div>`;
      host.appendChild(box);
      box.addEventListener("click", (e) => {
        if (e.target === box || e.target.closest("[data-close]")) box.remove();
        const it = e.target.closest("[data-p]");
        if (it) {
          snap();
          lay = clone(PRESETS[Number(it.dataset.p)].data);
          if (!Array.isArray(lay.extras)) lay.extras = [];
          box.remove(); sel = "title"; paint(); renderPanel(); msg("已套用预设，记得保存");
        }
      });
    });
    $("#cd-new").addEventListener("click", async () => {
      const name = prompt("新版式名称", "新奖状版式");
      if (!name) return;
      try {
        const r = await post({ name, data: pack.defaults, make_default: 0 });
        await reload(r.id); msg("已新建版式");
      } catch (e) { msg("新建失败：" + e.message, true); }
    });
    $("#cd-copy").addEventListener("click", async () => {
      const name = prompt("另存为", curRow().name + "（副本）");
      if (!name) return;
      try {
        const r = await post({ name, data: lay });
        await reload(r.id); msg("已另存");
      } catch (e) { msg("另存失败：" + e.message, true); }
    });
    $("#cd-rename").addEventListener("click", async () => {
      const name = prompt("重命名", curRow().name);
      if (!name) return;
      try { await post({ id: cur, name, data: lay }); await reload(cur); msg("已重命名"); }
      catch (e) { msg(e.message, true); }
    });
    $("#cd-default").addEventListener("click", async () => {
      try {
        await api(`/api/cert-styles/${cur}/default`, { method: "POST" });
        await reload(cur); msg("已设为默认，打印默认用这套");
      } catch (e) { msg(e.message, true); }
    });
    $("#cd-del").addEventListener("click", async () => {
      if (!confirm(`删除版式「${curRow().name}」？`)) return;
      try {
        await api(`/api/cert-styles/${cur}`, { method: "DELETE" });
        await reload(null); msg("已删除");
      } catch (e) { msg(e.message, true); }
    });
    $("#cd-preview").addEventListener("click", () => {
      const w = window.open(`/api/certificates?batch=${opt.batch || 0}&preview=1&style=${cur}`, "_blank");
      if (!w) msg("浏览器拦截了弹出窗口，请允许后重试", true);
    });

    fillSelect();
    paint();
    renderPanel();
  }

  window.renderCertDesigner = renderCertDesigner;
})();

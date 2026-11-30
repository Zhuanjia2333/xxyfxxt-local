/* 教育督导中心信息员评教分析平台 —— 前端（无构建依赖，原生 JS） */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x, d = 1) => (x == null || Number.isNaN(x)) ? "—" : (x * 100).toFixed(d) + "%";
const num = (x, d = 1) => (x == null || Number.isNaN(x)) ? "—" : Number(x).toFixed(d);
const int = (x) => (x == null ? "—" : Number(x).toLocaleString("zh-CN"));

const PAGES = {
  overview: ["概览", "本批次判定结果与主要指标", "admin,supervisor,college,station"],
  import: ["数据导入", "上传反馈系统导出表", "admin,supervisor"],
  records: ["判定明细", "逐条结论与判定依据", "admin,supervisor,college,station"],
  colleges: ["学院分析", "全校学院对比与排名", "admin,supervisor,college,station"],
  informants: ["信息员考核", "六维赋分与院内排名", "admin,supervisor"],
  exam: ["学院考核", "可核验得分与台账分", "admin,supervisor,college"],
  export: ["报表导出", "Excel 台账与分析报告", "admin,supervisor,college"],
  files: ["制度文件", "现行评定与考核依据", "admin,supervisor,college,station,informant"],
  certs: ["奖状颁发", "优秀信息员荣誉证书打印", "admin,supervisor"],
  notices: ["公告", "上级发布的通知与工作安排", "admin,supervisor,college,station,informant"],
  chat: ["数据问答", "本期数据与制度口径", "admin,supervisor"],
  roster: ["名册管理", "教师、信息员、站长、任课关系与班级台账", "admin,supervisor,college"],
  users: ["账号管理", "账号、角色与初始密码", "admin,supervisor,college"],
  rules: ["规则配置", "判定阈值、比例与分值", "admin,supervisor"],
  formopts: ["填报选项", "评教表单的下拉候选与学期设置", "admin,supervisor"],
  settings: ["系统设置", "问答接口、展示与版权说明", "admin"],
  audit: ["操作日志", "数据改动记录与回溯", "admin"],
  my: ["我的反馈", "本人履职情况与无效条目", "informant,station"],
  submit: ["继续评教", "信息员与站长提交随堂评教", "informant,station"],
  account: ["我的账户", "本人信息与登录密码", "admin,supervisor,college,informant,station"],
};
const BUILTIN_ROLES = ["admin", "supervisor", "college", "informant", "station"];

const S = {
  state: { batches: [], settings: null, org: "" },
  batch: null, sum: null, notices: [],
  me: null,
  rec: { page: 1, size: 20, valid: "", college: "", reason: "", q: "", data: null },
  chat: { loaded: false, sending: false },
  page: "overview",
  scope: { mode: "batch", ay: "", term: "", start: "", end: "" },
  scopeOpts: { years: [], date_from: "", date_to: "", records: 0, batches: 0 },
  roster: { tab: "teachers", data: { teachers: [], informants: [], teaching: [], classes: [], pending: [] } },
};

/* ---------------------------------------------------------------- 基础 */
function scopeQuery() {
  const s = S.scope;
  if (s.mode === "batch") return "";
  const p = new URLSearchParams({ scope: s.mode });
  if (s.ay) p.set("ay", s.ay);
  if (s.term) p.set("term", s.term);
  if (s.start) p.set("start", s.start);
  if (s.end) p.set("end", s.end);
  return (p.toString() ? "?" + p.toString() : "");
}
function scopedUrl(path) {
  if (!path.startsWith("/api/batches/") && !path.startsWith("/api/chat")) return path;
  const q = scopeQuery();
  if (!q) return path;
  return path + (path.includes("?") ? "&" + q.slice(1) : q);
}
async function api(path, opt = {}) {
  path = scopedUrl(path);
  const res = await fetch(path, opt);
  const ct = res.headers.get("content-type") || "";
  if (!ct.includes("application/json")) {
    if (res.status === 401) { location.href = "/login"; throw new Error("请先登录"); }
    if (!res.ok) throw new Error(`请求失败（${res.status}）`);
    return res;
  }
  const data = await res.json();
  if (res.status === 401) { location.href = "/login"; throw new Error("请先登录"); }
  if (!res.ok) throw new Error(data.error || `请求失败（${res.status}）`);
  return data;
}
function can(page) {
  const me = S.me || {};
  if (page === "account") return true;
  const role = me.role || "";
  if (!BUILTIN_ROLES.includes(role)) {
    const p = Array.isArray(me.pages) ? me.pages : (me.pages === "*" ? ["*"] : []);
    return p.includes("*") || p.includes(page);
  }
  const roles = (PAGES[page] || [])[2] || "admin,supervisor";
  return roles.split(",").includes(role);
}
function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast on" + (isErr ? " err" : "");
  clearTimeout(t._h); t._h = setTimeout(() => t.className = "toast" + (isErr ? " err" : ""), 2600);
}
function levelBadge(lv) {
  const cls = { "优秀": "ok", "良好": "info", "合格": "plain", "基本合格": "warn", "不合格": "bad" }[lv] || "plain";
  return `<span class="badge ${cls}"><i class="dot-ok"></i>${esc(lv)}</span>`;
}
function gradeBadge(g) {
  const cls = { "A-优质": "ok", "B-合格": "info", "C-基本合格": "warn", "D-无效": "bad" }[g] || "plain";
  return `<span class="badge ${cls}">${esc(g)}</span>`;
}
function bar(v, cls = "") {
  const w = Math.max(0, Math.min(100, (v || 0) * 100));
  const tone = cls || (v >= 0.9 ? "" : v >= 0.75 ? "low" : "bad");
  return `<div class="mini-bar ${tone}"><i style="width:${w}%"></i></div>`;
}
function openDrawer(title, html) {
  $("#drawer-title").textContent = title;
  $("#drawer-body").innerHTML = html;
  $("#drawer").classList.add("on"); $("#drawer-mask").classList.add("on");
}
function closeDrawer() { $("#drawer").classList.remove("on"); $("#drawer-mask").classList.remove("on"); }

/* ---------------------------------------------------------------- 启动 */
function applyRoleChrome() {
  const me = S.me || {}, role = me.role || "";
  const custom = !BUILTIN_ROLES.includes(role);
  const pages = Array.isArray(me.pages) ? me.pages : (me.pages === "*" ? ["*"] : []);
  $$(".nav a[data-page]").forEach(el => {
    let ok;
    if (el.dataset.page === "account") ok = true;
    else if (custom) ok = pages.includes("*") || pages.includes(el.dataset.page);
    else ok = (el.dataset.roles || "").split(",").includes(role);
    el.classList.toggle("role-hidden", !ok);
  });
  $$(".nav .group").forEach(gEl => {
    let n = gEl.nextElementSibling, any = false;
    while (n && n.tagName === "A") {
      if (!n.classList.contains("role-hidden")) any = true;
      n = n.nextElementSibling;
    }
    gEl.classList.toggle("role-hidden", !any);
  });
  const name = (S.me && S.me.name) || "";
  $("#user-name").textContent = name;
  $("#user-role").textContent = (S.me && S.me.role_name) || "";
  $("#user-avatar").textContent = name.slice(-1) || "员";
}

async function boot() {
  const me = await api("/api/auth/me");
  S.me = me.user;
  applyRoleChrome();
  await loadNoticeBadge();
  const staff = S.me.role !== "informant";
  if (staff) {
    S.state = await api("/api/state");
    try { S.scopeOpts = await api("/api/scope/options"); } catch (e) { /* 忽略 */ }
    const savedScope = localStorage.getItem("scope_json");
    if (savedScope) { try { Object.assign(S.scope, JSON.parse(savedScope)); } catch (e) { /* 忽略 */ } }
    const qs = new URLSearchParams(location.search);
    if (qs.get("scope")) {
      S.scope = { mode: qs.get("scope"), ay: qs.get("ay") || "", term: qs.get("term") || "",
        start: qs.get("start") || "", end: qs.get("end") || "" };
    }
    renderBatchSelect();
    renderScopeSelect();
    const saved = localStorage.getItem("batch_id");
    const id = (S.state.batches.find(b => String(b.id) === saved) || S.state.batches[0] || {}).id;
    if (id) await setBatch(id, false);
    else if (S.scope.mode !== "batch") await loadSummary();
  } else {
    ["#scope-pick", ".batch-pick", "#btn-export-top"].forEach(sel => {
      const el = $(sel); if (el) el.style.display = "none";
    });
  }
  const hash = (location.hash || "").slice(1);
  S.page = (PAGES[hash] && can(hash)) ? hash : (staff ? "overview" : "my");
  await render();
  bindGlobal();
  if (S.me.must_change) openPw(true);
}

function openPw(force = false) {
  const mask = $("#pw-mask");
  $("#pw-old").value = ""; $("#pw-new").value = ""; $("#pw-new2").value = "";
  $("#pw-msg").textContent = "";
  $("#pw-title").textContent = force ? "首次登录：设置新密码" : "修改密码";
  $("#pw-hint").textContent = force
    ? "初始密码与账号相同，为保障数据安全，请设置至少 8 位的新密码。"
    : "新密码至少 8 位，建议字母加数字。";
  $("#pw-cancel").style.display = force ? "none" : "";
  mask.hidden = false;
}

async function savePw() {
  const old = $("#pw-old").value, nw = $("#pw-new").value, nw2 = $("#pw-new2").value;
  const msg = $("#pw-msg");
  if (!old) return (msg.textContent = "请输入原密码");
  if (nw.length < 8) return (msg.textContent = "新密码至少 8 位");
  if (nw !== nw2) return (msg.textContent = "两次输入的新密码不一致");
  try {
    await api("/api/auth/password", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ old, new: nw }) });
    S.me.must_change = false;
    $("#pw-mask").hidden = true;
    toast("密码已更新");
  } catch (e) { msg.textContent = e.message; }
}
function shortTerm(b) {
  const t = b.term || "";
  const m = t.match(/^(\d{4})-(\d{4})学年第([一二])学期/);
  if (m) return `${m[1]}-${m[2]}-${m[3] === "一" ? 1 : 2}`;
  if (/^\d{4}-\d{4}$/.test(t)) return t;
  return t || b.name || "";
}
function batchLabel(b) {
  return `${shortTerm(b)}　${int(b.records)}条`;
}
function renderBatchSelect() {
  const sel = $("#batch-select");
  const cur = S.batch;
  sel.innerHTML = (S.state.batches.length ? "" : `<option value="">— 未导入数据 —</option>`) +
    S.state.batches.map(b => `<option value="${b.id}" ${String(b.id) === String(cur) ? "selected" : ""}>${esc(batchLabel(b))}</option>`).join("");
  $("#batch-count").textContent = S.state.batches.length;
  sel.disabled = S.scope.mode !== "batch" || !S.state.batches.length;
}
function renderScopeSelect() {
  const sel = $("#scope-select");
  const o = S.scopeOpts || { years: [] };
  const opts = [`<option value="batch">当前批次</option>`];
  opts.push(`<option value="all">全部数据（${int(o.records || 0)}条）</option>`);
  (o.years || []).forEach(y => {
    opts.push(`<optgroup label="${esc(y.ay)}学年">`);
    opts.push(`<option value="ay:${esc(y.ay)}">${esc(y.ay)} 全年（${int(y.records)}条）</option>`);
    (y.terms || []).forEach(t => {
      opts.push(`<option value="term:${esc(y.ay)}:${t.tn}">${esc(y.ay)}-${t.tn}（${int(t.records)}条）</option>`);
    });
    opts.push(`</optgroup>`);
  });
  opts.push(`<option value="custom">自定义日期段…</option>`);
  sel.innerHTML = opts.join("");
  const s = S.scope;
  const key = s.mode === "ay" ? `ay:${s.ay}` : s.mode === "term" ? `term:${s.ay}:${s.term}` : s.mode;
  sel.value = key;
  if (sel.value !== key) { s.mode = "batch"; sel.value = "batch"; }
  const custom = $("#scope-custom");
  custom.hidden = s.mode !== "custom";
  $("#scope-start").value = s.start || (o.date_from || "");
  $("#scope-end").value = s.end || (o.date_to || "");
  $("#scope-pick").classList.toggle("is-agg", s.mode !== "batch");
  const bp = $(".batch-pick");
  if (bp) bp.style.display = s.mode === "batch" ? "" : "none";
  renderBatchSelect();
}
function scopeLabel() {
  const s = S.scope;
  if (s.mode === "all") return "全部数据累计";
  if (s.mode === "ay") return `${s.ay}学年`;
  if (s.mode === "term") return `${s.ay}学年第${s.term === "2" ? "二" : "一"}学期`;
  if (s.mode === "custom") return "自定义日期段";
  return "";
}
async function refreshScopeOpts() {
  try { S.scopeOpts = await api("/api/scope/options"); } catch (e) { /* 忽略 */ }
  renderScopeSelect();
}
async function loadSummary() {
  const bid = S.batch || 0;
  S.sum = await api(`/api/batches/${bid}/summary`);
}
/* 名册等基础数据改动后置空汇总，下次进入相关页面自动重取，避免页面停留在旧数据 */
function markDataDirty() { S.sum = null; }
async function ensureSum() {
  if (S.sum) return;
  if (!S.batch && S.scope.mode === "batch") return;
  try { await loadSummary(); } catch (e) { /* 无数据时按空态处理 */ }
}
async function applyScope(patch) {
  Object.assign(S.scope, patch);
  localStorage.setItem("scope_json", JSON.stringify(S.scope));
  const p = new URLSearchParams();
  if (S.scope.mode !== "batch") {
    p.set("scope", S.scope.mode);
    ["ay", "term", "start", "end"].forEach(k => { if (S.scope[k]) p.set(k, S.scope[k]); });
  }
  const q = p.toString();
  try { history.replaceState(null, "", location.pathname + (q ? "?" + q : "") + location.hash); } catch (e) { /* 忽略 */ }
  renderScopeSelect();
  try {
    await loadSummary();
    S.rec = { page: 1, size: 20, valid: "", college: "", reason: "", q: "", data: null };
    S.chat.loaded = false;
    await render();
  } catch (err) { toast(err.message, true); }
}
async function setBatch(id, rerender = true) {
  S.batch = id; localStorage.setItem("batch_id", id);
  await loadSummary();
  S.rec = { page: 1, size: 20, valid: "", college: "", reason: "", q: "", data: null };
  S.chat.loaded = false;
  renderBatchSelect();
  if (rerender) await render();
}
function bindGlobal() {
  document.addEventListener("click", e => {
    if (e.target.closest("#ov-ticker")) { location.hash = "#notices"; }
  });
  $("#batch-select").addEventListener("change", async e => {
    if (!e.target.value) return;
    try { await setBatch(e.target.value); toast("已切换批次"); } catch (err) { toast(err.message, true); }
  });
  $("#scope-select").addEventListener("change", async e => {
    const v = e.target.value;
    if (v === "batch") return applyScope({ mode: "batch", ay: "", term: "", start: "", end: "" });
    if (v === "all") return applyScope({ mode: "all", ay: "", term: "", start: "", end: "" });
    if (v === "custom") {
      const o = S.scopeOpts || {};
      const start = S.scope.start || o.date_from || "", end = S.scope.end || o.date_to || "";
      return applyScope({ mode: "custom", ay: "", term: "", start, end });
    }
    if (v.startsWith("ay:")) return applyScope({ mode: "ay", ay: v.slice(3), term: "", start: "", end: "" });
    if (v.startsWith("term:")) {
      const [, ay, tn] = v.split(":");
      return applyScope({ mode: "term", ay, term: tn, start: "", end: "" });
    }
  });
  $("#scope-apply").addEventListener("click", async () => {
    const start = $("#scope-start").value, end = $("#scope-end").value;
    if (!start || !end) return toast("请选择起止日期", true);
    if (start > end) return toast("起始日期不能晚于结束日期", true);
    await applyScope({ mode: "custom", start, end });
    toast("已按自定义日期段统计");
  });
  $("#btn-export-top").addEventListener("click", () => {
    if (!S.batch && S.scope.mode === "batch") return toast("请先导入数据", true);
    location.href = scopedUrl(`/api/batches/${S.batch || 0}/export.xlsx`);
  });
  $("#drawer-close").addEventListener("click", closeDrawer);
  $("#drawer-mask").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeDrawer(); });
  window.addEventListener("hashchange", () => {
    const p = location.hash.slice(1);
    if (PAGES[p] && p !== S.page) { S.page = p; render(); }
  });
  $$(".nav a").forEach(a => a.addEventListener("click", () => {
    $$(".nav a").forEach(x => x.classList.remove("active")); a.classList.add("active");
  }));
  $("#btn-logout").addEventListener("click", async () => {
    try { await api("/api/auth/logout", { method: "POST" }); } catch (e) { /* 忽略 */ }
    location.href = "/login";
  });
  $("#pw-cancel").addEventListener("click", () => { $("#pw-mask").hidden = true; });
  $("#pw-save").addEventListener("click", savePw);
}

/* ---------------------------------------------------------------- 渲染入口 */
async function render() {
  $$(".nav a").forEach(a => a.classList.toggle("active", a.dataset.page === S.page));
  const navAct = $(".nav a.active");
  if (navAct) {
    const nav = navAct.closest(".nav");
    const ar = navAct.getBoundingClientRect(), nr = nav.getBoundingClientRect();
    if (ar.top < nr.top || ar.bottom > nr.bottom) navAct.scrollIntoView({ block: "nearest" });
  }
  const [t, c] = PAGES[S.page] || PAGES.overview;
  const sl = scopeLabel();
  $("#page-title").textContent = t;
  $("#page-crumb").textContent = (S.scope.mode !== "batch" && sl) ? `${sl}累计口径` : c;
  const v = $("#view");
  if (!can(S.page)) {
    v.innerHTML = `<div class="card card-pad"><b>没有该页面的访问权限。</b><div class="muted small mt8">当前角色：${esc((S.me || {}).role_name || "")}</div></div>`;
    return;
  }
  v.innerHTML = `<div class="muted small">正在加载…</div>`;
  try {
    if (S.page === "my") return renderMy(v);
    if (S.page === "submit") return renderSubmit(v);
    if (S.page === "users") return renderUsers(v);
    if (S.page === "roster") return renderRoster(v);
    if (S.page === "import") return renderImport(v);
    if (S.page === "settings") return renderSettings(v);
    if (S.page === "audit") return renderAudit(v);
    if (S.page === "rules") return renderRules(v);
    if (S.page === "formopts") return renderFormOpts(v);
    if (S.page === "account") return renderAccount(v);
    if (S.page === "chat") return renderChat(v);
    if (S.page === "notices") return renderNotices(v);
    if (S.page === "files") return renderFiles(v);
    if (S.page === "certs") return renderCerts(v);
    await ensureSum();
    if (!S.sum) return renderEmpty(v);
    if (S.page === "overview") return renderOverview(v);
    if (S.page === "records") return renderRecords(v);
    if (S.page === "colleges") return renderColleges(v);
    if (S.page === "informants") return renderInformants(v);
    if (S.page === "exam") return renderExam(v);
    if (S.page === "export") return renderExport(v);
  } catch (e) {
    v.innerHTML = `<div class="card card-pad"><b>加载失败：</b>${esc(e.message)}</div>`;
  }
}
function renderEmpty(v) {
  v.innerHTML = `<div class="card empty">
    <div class="ic"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 7h16v13H4z"/><path d="M4 7l8-4 8 4"/><path d="M9 12h6M9 16h4"/></svg></div>
    <div style="font-size:16px;font-weight:600;color:var(--navy)">尚未导入反馈数据</div>
    <div class="mt8 muted">上传反馈系统导出的 Excel 原表，平台按当前规则逐条判定并生成报表。</div>
    <div class="mt18"><a class="btn primary" href="#import">导入数据</a></div>
  </div>`;
}

/* ---------------------------------------------------------------- 概览 */
function renderOverview(v) {
  const m = S.sum.metrics, c = S.sum.colleges, reasons = S.sum.reasons || [];
  const mineCol = (S.me || {}).role === "college" ? (S.me.college || "") : "";
  const scopeBanner = mineCol
    ? `<div class="scope-note">本学院视角：<b>${esc(mineCol)}</b>。指标按本学院信息员报送的反馈统计（与学院考核同口径）；本院任课教师被评情况见「报表导出」附表。学院排名与全校有效率可在「学院分析」查看。</div>`
    : "";
  const lv = m.levels || {};
const ist0 = S.sum.informant_stats || {};
const lvN = k => (S.sum.informants || []).filter(r => (r.status || "在册") === "在册" && r.submitted !== false && r.level === k).length;
  const zero = m.zero_persons || 0;
  const highAll = c.slice().sort((a, b) => (b.rate || 0) - (a.rate || 0));
  const high = mineCol ? highAll.filter(r => r.college === mineCol) : highAll;
  const ownInfo = (S.sum.informants || []);
  const total = m.records || 1;
  const gradeBar = `
    <div style="display:flex;height:26px;border-radius:7px;overflow:hidden;border:1px solid #e4e9ef">
      ${[["A-优质", "#2c6fa8"], ["B-合格", "#79a9cf"], ["C-基本合格", "#ddb673"], ["D-无效", "#c8786c"]].map(([k, col]) => {
        const val = m[k[0]] || (k === "D-无效" ? m.D : 0) || 0;
        return `<div title="${k} ${val}条" style="width:${val / total * 100}%;background:${col}"></div>`;
      }).join("")}
    </div>
    <div class="legend mt12">
      <span><i style="background:#2c6fa8"></i>A—优质 ${int(m.A)} 条</span>
      <span><i style="background:#79a9cf"></i>B—合格 ${int(m.B)} 条</span>
      <span><i style="background:#ddb673"></i>C—基本合格 ${int(m.C)} 条</span>
      <span><i style="background:#c8786c"></i>D—无效 ${int(m.D)} 条</span>
    </div>`;
  const donut = donutChart(reasons.map(r => ({ label: r.name, value: r.count })), "无效占比", pct(1 - (m.rate || 0), 0));
  const risk = [
    { l: "早于上课时间提交", v: `${int(m.early)} 条`, d: `占 ${pct(m.early_rate)}，属未听课先填报`, s: m.early_rate > .15 ? "bad" : "warn" },
    { l: "整段与他人相同≥3次", v: `${int(m.dup_rows)} 条`, d: `涉及 ${int(m.dup_persons)} 人，单条最高重复 ${int(m.dup_max)} 次`, s: "bad" },
    { l: "全部反馈无效的信息员", v: `${int(zero)} 人`, d: "需约谈、限期整改或按程序更换", s: zero ? "bad" : "ok" },
    { l: "集中突击填报", v: pct(m.batch_share), d: "单日≥10条且占个人总量≥50%", s: m.batch_share > .2 ? "warn" : "ok" },
    { l: "同课程重复同一文本", v: `${int(m.self_dup)} 条`, d: "同一信息员对同课重复提交", s: "warn" },
  ];
  const sl = scopeLabel();
  v.innerHTML = `${tickerHtml()}${scopeBanner}
  ${sl ? `<div class="scope-note">统计范围：<b>${esc(sl)}</b>${m.date_from ? `　提交时间 ${esc(m.date_from)} 至 ${esc(m.date_to)}` : ""}　共 ${int(m.records)} 条反馈、${int(m.informants)} 名信息员</div>` : ""}
  <div class="kpis">
    <div class="kpi"><div class="lab">${sl ? "统计范围内" : "本期"}反馈总量</div><div class="val">${int(m.records)}<small>条</small></div>
      <div class="foot">有效 <b>${int(m.valid)}</b> · 无效 <b>${int(m.invalid)}</b></div></div>
    <div class="kpi accent"><div class="lab">有效反馈率</div><div class="val">${pct(m.rate)}</div>
      <div class="foot">判定口径：六项硬性无效＋质量分≥${S.sum.metrics.min_score || 45}</div></div>
    <div class="kpi"><div class="lab">参与评教信息员</div><div class="val">${int(m.informants)}<small>人</small></div>
      <div class="foot">名册在册 <b>${int(ist0.active || m.informants)}</b> 人${ist0.no_record ? ` · 未提交 ${int(ist0.no_record)} 人` : ""} · ${int(m.classes)} 个班级 · ${int(m.colleges)} 个学院</div></div>
    <div class="kpi"><div class="lab">优秀信息员候选</div><div class="val">${int(lvN("优秀"))}<small>人</small></div>
      <div class="foot">良好 ${int(lvN("良好"))} · 合格 ${int(lvN("合格"))} · 不合格 ${int(lvN("不合格"))}${ist0.no_record ? ` · 未提交 ${int(ist0.no_record)}` : ""}${ist0.left ? ` · 离册 ${int(ist0.left)}` : ""}</div></div>
  </div>

  <div class="grid g2 mt18">
    <div class="card">
      <div class="card-h"><h3>${mineCol ? "本学院有效率" : "信息员学院有效率"}</h3>
        <div class="desc">${mineCol ? "本院口径 · 全校排名见「学院分析」" : "按有效率降序 · 点击查看"}</div></div>
      <div class="card-pad">
        <div class="bars">
          ${high.map(r => `<div class="b-row" data-college="${esc(r.college)}" style="cursor:pointer">
            <span title="${esc(r.college)}">${esc(r.college)}</span>
            <div class="track ${r.rate >= .9 ? "" : r.rate >= .75 ? "warn" : "bad"}"><i style="width:${(r.rate || 0) * 100}%"></i></div>
            <span class="val">${pct(r.rate)}</span></div>`).join("")}
        </div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>无效反馈主因</h3><div class="desc">共 ${int(m.invalid)} 条 · 一条只计一次主因</div></div>
      <div class="card-pad" style="display:flex;gap:22px;align-items:center;flex-wrap:wrap">
        <div style="width:190px;flex:0 0 190px">${donut}</div>
        <div style="flex:1;min-width:200px">
          ${reasons.slice(0, 6).map((r, i) => `<div class="row between" style="padding:6px 0;border-bottom:1px dashed var(--line-soft)">
            <span class="small"><i style="display:inline-block;width:8px;height:8px;border-radius:3px;background:${DONUT_COLORS[i % DONUT_COLORS.length]};margin-right:7px"></i>${esc(r.name)}</span>
            <span class="small" style="font-variant-numeric:tabular-nums"><b>${int(r.count)}</b> <span class="muted">${pct(r.share)}</span></span></div>`).join("")}
        </div>
      </div>
    </div>
  </div>

  <div class="grid g2 mt18">
    <div class="card">
      <div class="card-h"><h3>质量等级结构</h3><div class="desc">A/B/C 计入有效，D 为无效</div></div>
      <div class="card-pad">${gradeBar}
        <div class="divider"></div>
        <div class="row between small"><span class="muted">平均质量分</span><b>${num(((S.sum.colleges.find(r => r.self) || {}).avgscore ??
          (S.sum.colleges.reduce((s, r) => s + (r.avgscore || 0) * r.records, 0)) / total))} 分</b></div>
        <div class="row between small mt8"><span class="muted">7 日内提交率</span><b>${pct(m.within7_rate)}</b></div>
        <div class="row between small mt8"><span class="muted">人均有效条数</span><b>${num(mineCol
          ? ownInfo.reduce((s2, r) => s2 + (r.valid || 0), 0) / Math.max(1, ownInfo.length)
          : m.valid / Math.max(1, m.informants))} 条</b></div>
        <div class="row between small mt8"><span class="muted">A级占有效反馈</span><b>${pct(m.A / Math.max(1, m.valid))}</b></div>
        <div class="row between small mt8"><span class="muted">早于上课提交</span><b>${pct(m.early_rate)}</b></div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>风险提示</h3><div class="desc">本期数据</div></div>
      <div class="card-pad" style="padding-top:10px">
        ${risk.map(r => `<div class="row between" style="padding:9px 0;border-bottom:1px solid var(--line-soft)">
          <div><div style="font-size:13px">${r.l}</div><div class="small muted">${r.d}</div></div>
          <span class="badge ${r.s === "bad" ? "bad" : r.s === "warn" ? "warn" : "ok"}">${r.v}</span></div>`).join("")}
      </div>
    </div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>判定口径</h3><div class="desc">可在「规则配置」调整</div></div>
    <div class="card-pad small muted" style="line-height:1.9">
      ${(() => {
        const r = (S.state.settings || {}).rules || {}, j = r.judge || {};
        return `有效字数≥${j.min_chars ?? 15}；教学要素≥${j.min_cats ?? 1} 类；与他人整段相同≥${j.dup_invalid ?? 3} 次；质量分≥${j.min_score ?? 45}。任一不满足即判无效。`;
      })()}
      <br>学院归属取源表「学生信息员学院」。
    </div>
  </div>`;

  $$(".b-row", v).forEach(el => el.addEventListener("click", () => {
    const r = S.sum.colleges.find(x => x.college === el.dataset.college);
    if (r) collegeDrawer(r);
  }));
}

const DONUT_COLORS = ["#1f4e79", "#3f86c4", "#79a9cf", "#a9c6dd", "#ddb673", "#c8786c", "#8b9aa8"];
function donutChart(items, centerLabel = "无效占比", centerValue = "") {
  const total = items.reduce((s, x) => s + x.value, 0) || 1;
  const top = items.slice(0, 6);
  const rest = total - top.reduce((s, x) => s + x.value, 0);
  if (rest > 0) top.push({ label: "其他", value: rest });
  let a0 = -Math.PI / 2, paths = "";
  top.forEach((x, i) => {
    const a1 = a0 + (x.value / total) * Math.PI * 2;
    const large = (a1 - a0) > Math.PI ? 1 : 0;
    const r = 46, cx = 55, cy = 55;
    const p0 = [cx + r * Math.cos(a0), cy + r * Math.sin(a0)];
    const p1 = [cx + r * Math.cos(a1), cy + r * Math.sin(a1)];
    paths += `<path d="M${p0[0]},${p0[1]} A${r},${r} 0 ${large} 1 ${p1[0]},${p1[1]} L${cx},${cy} Z" fill="${DONUT_COLORS[i % DONUT_COLORS.length]}" opacity=".95"/>`;
    a0 = a1;
  });
  return `<svg viewBox="0 0 110 110" style="width:100%;max-width:190px;display:block;margin:0 auto">${paths}
    <circle cx="55" cy="55" r="27" fill="#fff"/>
    <text x="55" y="51" text-anchor="middle" font-size="9" fill="#8794a3">${esc(centerLabel)}</text>
    <text x="55" y="67" text-anchor="middle" font-size="15" font-weight="700" fill="#1f4e79">${esc(centerValue)}</text></svg>`;
}

/* ---------------------------------------------------------------- 导入 */
function renderImport(v) {
  v.innerHTML = `
  <div class="grid g2">
    <div class="card">
      <div class="card-h"><h3>上传反馈数据</h3><div class="desc">.xls / .xlsx，≤64MB</div></div>
      <div class="card-pad">
        <div class="drop" id="drop">
          <div class="ic"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 16V5m0 0l-4 4m4-4l4 4"/><path d="M4 18h16"/></svg></div>
          <b>选择文件或拖拽到此处</b>
          <div class="small muted mt8">表头可不在首行，平台按名称识别字段</div>
          <div class="small mt12" id="pick-name" style="color:var(--navy-3)"></div>
          <input type="file" id="file" accept=".xls,.xlsx,.xlsm" hidden>
        </div>
        <div class="grid g2 mt18">
          <div class="field"><label>学期（可留空）</label>
            <input class="input" id="term" placeholder="留空则按提交时间自动归档"></div>
          <div class="field"><label>批次名称（可空）</label>
            <input class="input" id="name" placeholder="如 2026-2027-1 期中"></div>
        </div>
        <div class="hint mt12">导入后系统按「提交时间」自动归入学年与学期（9—次年1月为第一学期，2—8月为第二学期），记录长期留存；做分析时可把多批次按学年、学期或自选日期段合并统计。</div>
        <div class="row mt18"><button class="btn primary" id="btn-upload" disabled>导入并判定</button>
          <span class="small muted" id="upload-hint">请先选择文件</span></div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>导入模板</h3><div class="desc">.xlsx</div></div>
      <div class="card-pad">
        <div class="row between" style="align-items:flex-start">
          <div style="min-width:0">
            <b>信息员评教反馈数据标准模板</b>
            <div class="small muted mt8">含「学生信息员学院」下拉与填写示例，一行一条反馈。</div>
          </div>
          <a class="btn primary" href="/static/import-template.xlsx" download="信息员评教反馈导入模板.xlsx">下载模板</a>
        </div>
        <div class="hint mt12">模板含「填写说明」「反馈数据」「学院名单」「填写示例」四个工作表；正式填报只需在「反馈数据」逐行填写。</div>
        <div class="divider"></div>
        <div class="small muted" style="line-height:1.9">
          必填字段：学期、信息员姓名、信息员学号、学生信息员学院、任课教师姓名、任课教师工号、课程、上课时间、评价内容（主观题）、提交时间；若源表带「上课地点」列，会一并读取并在明细中展示。<br>
          回复内容可空。学院须填信息员本人所属学院，不能填任课教师单位。
        </div>
      </div>
    </div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>已导入批次</h3>
      <div class="row" style="gap:10px;align-items:center">
        <span class="desc">${S.state.batches.length} 个批次</span>
        <button class="btn sm" id="btn-recalc-all">按当前规则重算全部</button>
      </div></div>
    <div class="table-wrap">
      <table class="data"><thead><tr><th>批次</th><th>学年 · 学期</th><th class="num">记录数</th><th class="num">有效率</th><th>提交时间范围</th><th>导入时间</th><th class="center">操作</th></tr></thead>
      <tbody>${S.state.batches.length ? S.state.batches.map(b => `<tr>
        <td class="cell-strong">${esc(b.name)}</td><td>${esc(b.term || "—")}</td>
        <td class="num">${int(b.records)}</td><td class="num">${pct(b.rate)}</td>
        <td class="muted small">${esc(b.date_from || "—")} ~ ${esc(b.date_to || "—")}</td>
        <td class="muted small">${esc(b.created_at)}</td>
        <td class="center"><button class="btn sm" data-open="${b.id}">打开</button>
          <button class="btn sm" data-recalc="${b.id}" title="按当前规则重算该批次">重算</button>
          <button class="btn sm danger" data-del="${b.id}">删除</button></td></tr>`).join("")
        : `<tr><td colspan="7" class="muted" style="text-align:center;padding:30px">暂无批次，先上传一份数据</td></tr>`}</tbody>
      </table>
    </div>
  </div>`;

  const drop = $("#drop"), file = $("#file");
  let picked = null;
  drop.addEventListener("click", () => file.click());
  ["dragover", "dragenter"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => { if (e.dataTransfer.files[0]) pick(e.dataTransfer.files[0]); });
  file.addEventListener("change", () => { if (file.files[0]) pick(file.files[0]); });
  function pick(f) {
    picked = f;
    $("#pick-name").textContent = `${f.name}　${(f.size / 1024).toFixed(0)} KB`;
    $("#btn-upload").disabled = false; $("#upload-hint").textContent = "文件已就绪";
  }
  $("#btn-upload").addEventListener("click", async () => {
    if (!picked) return;
    const fd = new FormData();
    fd.append("file", picked); fd.append("term", $("#term").value.trim()); fd.append("name", $("#name").value.trim());
    const btn = $("#btn-upload"); btn.disabled = true; btn.textContent = "判定中…";
    $("#upload-hint").textContent = "正在解析与判定";
    try {
      const r = await api("/api/batches", { method: "POST", body: fd });
      S.state = await api("/api/state");
      await refreshScopeOpts();
      await setBatch(r.id);
      toast(`导入成功：${int(r.metrics.records)} 条，归入 ${r.name}，有效率 ${pct(r.metrics.rate)}`);
    } catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = "导入并判定"; }
  });
  $$("[data-open]", v).forEach(b => b.addEventListener("click", async () => {
    try {
      await setBatch(Number(b.dataset.open), false);
      toast("已切换批次");
      location.hash = "#overview";
      await render();
    } catch (e) { toast(e.message, true); }
  }));
  $("#btn-recalc-all").addEventListener("click", async () => {
    if (!S.state.batches.length) return toast("暂无批次", true);
    if (!confirm("按当前「规则配置」重算全部已导入批次？")) return;
    try {
      const r = await api("/api/recalc", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      toast(`重算完成：成功 ${r.ok} 个${(r.failed || []).length ? `，失败 ${r.failed.length} 个` : ""}`);
      S.state = await api("/api/state");
      await refreshScopeOpts();
      if (S.batch) await loadSummary();
      await renderImport(v);
    } catch (e) { toast(e.message, true); }
  });
  $$("[data-recalc]", v).forEach(b => b.addEventListener("click", async () => {
    try {
      await api("/api/recalc", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ batch_id: Number(b.dataset.recalc) }) });
      toast("已按当前规则重算该批次");
      S.state = await api("/api/state");
      await refreshScopeOpts();
      await renderImport(v);
    } catch (e) { toast(e.message, true); }
  }));
  $$("[data-del]", v).forEach(b => b.addEventListener("click", async () => {
    if (!confirm("删除该批次及其缓存？原始上传文件也会删除。")) return;
    try {
      await api(`/api/batches/${b.dataset.del}`, { method: "DELETE" });
      S.state = await api("/api/state");
      if (String(S.batch) === b.dataset.del) { S.batch = null; S.sum = null; localStorage.removeItem("batch_id"); }
      await refreshScopeOpts();
      if (S.scope.mode !== "batch") await loadSummary();
      renderBatchSelect(); await render();
    } catch (e) { toast(e.message, true); }
  }));
}

/* ---------------------------------------------------------------- 判定明细 */
async function renderRecords(v) {
  const f = S.rec;
  const fac = (f.data || {}).facets || {};
  const grades = fac.grades && fac.grades.length ? fac.grades : ["A-优质", "B-合格", "C-基本合格", "D-无效"];
  v.innerHTML = `
  <div class="card">
    <div class="filters">
      <div class="seg" id="seg-valid">
        ${["全部", "有效", "无效"].map(x => `<button data-v="${x === "全部" ? "" : x}" class="${(f.valid || "") === (x === "全部" ? "" : x) ? "on" : ""}">${x}</button>`).join("")}
      </div>
      <select class="input" id="f-college"><option value="">全部学院</option>
        ${(S.sum.colleges || []).map(c => `<option ${f.college === c.college ? "selected" : ""}>${esc(c.college)}</option>`).join("")}</select>
      <select class="input" id="f-grade"><option value="">全部等级</option>
        ${grades.map(g => `<option ${f.grade === g ? "selected" : ""}>${esc(g)}</option>`).join("")}</select>
      <select class="input" id="f-reason"><option value="">全部无效主因</option>
        ${(S.sum.reasons || []).map(r => `<option ${f.reason === r.name ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select>
      <input class="input" id="f-q" placeholder="搜索姓名 / 教师 / 课程 / 内容" style="flex:1;min-width:170px" value="${esc(f.q)}">
    </div>
    <div class="filters" style="border-top:1px dashed var(--line-soft)">
      <span class="small muted">提交日期</span>
      <input class="input" type="date" id="f-d1" style="max-width:150px" value="${esc(f.d1)}">
      <span class="small muted">至</span>
      <input class="input" type="date" id="f-d2" style="max-width:150px" value="${esc(f.d2)}">
      <input class="input" id="f-iname" style="max-width:130px" placeholder="信息员姓名" value="${esc(f.iname)}">
      <input class="input" id="f-tname" style="max-width:130px" placeholder="任课教师" value="${esc(f.tname)}">
      <input class="input" id="f-course" style="max-width:150px" placeholder="课程名称" value="${esc(f.course)}" list="f-course-list">
      <datalist id="f-course-list">${(fac.courses || []).slice(0, 300).map(c => `<option value="${esc(c)}">`).join("")}</datalist>
      <button class="btn" id="f-reset">重置</button>
      <span class="small muted" style="margin-left:auto" id="rec-count"></span>
    </div>
    <div class="table-wrap"><table class="data compact">
      <thead><tr><th style="min-width:106px">信息员学院</th><th style="min-width:60px">信息员</th><th style="min-width:62px">任课教师</th>
        <th style="min-width:76px">课程</th><th style="min-width:104px">上课时间</th><th style="min-width:88px">上课地点</th>
        <th class="center" style="min-width:52px">结论</th><th class="center" style="min-width:82px">等级</th>
        <th class="num" style="min-width:54px">质量分</th><th style="min-width:106px">无效主因</th>
        <th style="min-width:246px">反馈内容</th><th style="min-width:42px"></th></tr></thead>
      <tbody id="rec-body"><tr><td colspan="12" class="muted" style="text-align:center;padding:34px">加载中…</td></tr></tbody>
    </table></div>
    <div class="row between" style="padding:12px 18px;border-top:1px solid var(--line-soft)">
      <span class="small muted" id="rec-page-info"></span>
      <div class="row" id="pager"></div>
    </div>
  </div>`;

  $$("#seg-valid button").forEach(b => b.addEventListener("click", () => { S.rec.valid = b.dataset.v; S.rec.page = 1; renderRecords(v); }));
  $("#f-college").addEventListener("change", e => { S.rec.college = e.target.value; S.rec.page = 1; loadRecords(); });
  $("#f-grade").addEventListener("change", e => { S.rec.grade = e.target.value; S.rec.page = 1; loadRecords(); });
  $("#f-reason").addEventListener("change", e => { S.rec.reason = e.target.value; S.rec.page = 1; loadRecords(); });
  ["f-d1", "f-d2"].forEach(id => $("#" + id).addEventListener("change", e => {
    S.rec[id === "f-d1" ? "d1" : "d2"] = e.target.value; S.rec.page = 1; loadRecords();
  }));
  let t; $("#f-q").addEventListener("input", e => { clearTimeout(t); t = setTimeout(() => { S.rec.q = e.target.value.trim(); S.rec.page = 1; loadRecords(); }, 320); });
  ["f-iname", "f-tname", "f-course"].forEach(id => {
    let h; const key = id === "f-iname" ? "iname" : id === "f-tname" ? "tname" : "course";
    $("#" + id).addEventListener("input", e => {
      clearTimeout(h); h = setTimeout(() => { S.rec[key] = e.target.value.trim(); S.rec.page = 1; loadRecords(); }, 320);
    });
  });
  $("#f-reset").addEventListener("click", () => {
    S.rec = { ...S.rec, page: 1, valid: "", college: "", grade: "", reason: "", q: "",
      d1: "", d2: "", iname: "", tname: "", course: "" };
    renderRecords(v);
  });
  await loadRecords();
}

async function loadRecords() {
  const f = S.rec;
  const qs = new URLSearchParams({ page: f.page, size: f.size, valid: f.valid, college: f.college,
    reason: f.reason, grade: f.grade || "", q: f.q, d1: f.d1 || "", d2: f.d2 || "",
    iname: f.iname || "", tname: f.tname || "", course: f.course || "" });
  const d = await api(`/api/batches/${S.batch || 0}/records?${qs}`);
  f.data = d;
  $("#rec-count").textContent = `筛选结果 ${int(d.total)} 条`;
  $("#rec-body").innerHTML = d.rows.length ? d.rows.map((r, i) => `<tr>
    <td class="small nowrap">${esc(r.college)}</td><td class="nowrap">${esc(r.name)}</td><td class="small nowrap">${esc(r.teacher)}</td>
    <td class="small">${esc(r.course)}</td><td class="small muted time" title="${esc(r.class_time)}">${esc(shortTime(r.class_time))}</td><td class="small muted">${esc(r.class_place || "—")}</td>
    <td class="center">${r.valid === "有效" ? '<span class="badge ok">有效</span>' : '<span class="badge bad">无效</span>'}</td>
    <td class="center">${gradeBadge(r.grade)}</td><td class="num">${r.score}</td>
    <td class="small reason">${r.valid === "有效" ? '<span class="muted">—</span>' : esc(r.main_reason)}</td>
    <td class="small"><div class="text-clip" title="${esc(r.text)}">${esc(r.text)}</div></td>
    <td class="nowrap"><span class="linkish small" data-detail="${i}">详情</span></td></tr>`).join("")
    : `<tr><td colspan="12" class="muted" style="text-align:center;padding:34px">没有符合条件的记录</td></tr>`;
  // 详情按当前页行序取数，避免翻页后索引越界（此前用全局序号导致第二页起点击无反应）
  $$("#rec-body [data-detail]").forEach(el => el.addEventListener("click", () => {
    const row = d.rows[Number(el.dataset.detail)];
    if (row) recordDrawer(row); else toast("该行数据已刷新，请重试", true);
  }));
  const pages = Math.max(1, Math.ceil(d.total / d.size));
  $("#rec-page-info").textContent = `第 ${d.page} / ${pages} 页，每页 ${d.size} 条`;
  $("#pager").innerHTML = `
    <button class="btn sm" ${d.page <= 1 ? "disabled" : ""} data-p="-1">上一页</button>
    <button class="btn sm" ${d.page >= pages ? "disabled" : ""} data-p="1">下一页</button>`;
  $$("#pager [data-p]").forEach(b => b.addEventListener("click", () => { S.rec.page = Math.min(pages, Math.max(1, S.rec.page + Number(b.dataset.p))); loadRecords(); }));
}

function shortTime(t) {
  const m = String(t || "").match(/^(\d{4}-\d{2}-\d{2})，第(\d+)周/);
  return m ? `${m[1]} 第${m[2]}周` : String(t || "");
}
function recordDrawer(r) {
  openDrawer("反馈详情", `<div class="row between">
      <div>${r.valid === "有效" ? '<span class="badge ok">有效反馈</span>' : '<span class="badge bad">无效反馈</span>'} ${gradeBadge(r.grade)}</div>
      <b style="font-size:20px;color:var(--navy)">${r.score}<span class="small muted"> 分</span></b></div>
    <div class="divider"></div>
    <dl class="kv">
      <dt>信息员学院</dt><dd>${esc(r.college)}</dd>
      <dt>信息员</dt><dd>${esc(r.name)}（${esc(r.sid)}）</dd>
      <dt>任课教师</dt><dd>${esc(r.teacher)}</dd>
      <dt>课程</dt><dd>${esc(r.course)}</dd>
      <dt>上课时间</dt><dd>${esc(r.class_time)}</dd>
      <dt>上课地点</dt><dd>${esc(r.class_place || "—")}</dd>
      <dt>提交时间</dt><dd>${esc(r.submit_time)} ${r.gap == null ? "" : `<span class="muted small">（间隔 ${r.gap} 天）</span>`}</dd>
      <dt>有效字数</dt><dd>${r.nchar} 字　<span class="muted small">触及要素：${esc(r.cats || "无")}</span></dd>
      <dt>判定说明</dt><dd>${esc(r.reason || "—")}</dd>
    </dl>
    <div class="mt18 small muted">反馈原文</div>
    <div class="quote mt8">${esc(r.text)}</div>
    <div class="hint mt18">判定依据：《学生信息员随堂评教反馈有效性判定办法（试行）》第二条。</div>`);
}

function collegeDrawer(r) {
  openDrawer(r.college, `<div class="row between"><div>${levelBadge(r.level)}</div>
      <div class="small muted">考核可核验 ${num(r.verify)} / ${S.sum.metrics.limits?.verify ?? 62}</div></div>
    <div class="divider"></div>
    <dl class="kv">
      <dt>信息员 / 记录</dt><dd>${r.informants} 人 / ${int(r.records)} 条</dd>
      <dt>有效条数</dt><dd>${int(r.valid)}（有效率 ${pct(r.rate)}）</dd>
      <dt>人均有效</dt><dd>${num(r.per_capita)} 条</dd>
      <dt>模板重复率</dt><dd>${pct(r.duprate)}</dd>
      <dt>零有效人数</dt><dd>${r.zero} 人</dd>
      <dt>7日内提交率</dt><dd>${pct(r.week7)}</dd>
      <dt>集中突击占比</dt><dd>${pct(r.batch)}</dd>
    </dl>
    <div class="divider"></div>
    <div class="small muted">考核维度得分（${S.sum.metrics.limits?.verify ?? 62} 分可核验）</div>
    <div class="bars mt8">
      ${[["2.1 人均有效", r.k21, 10], ["2.2 按时提交", r.k22, 9], ["2.3 集中突击", r.k23, 9],
        ["3.1 有效率", r.k31, 15], ["3.2 无效占比", r.k32, 8], ["3.3 模板重复", r.k33, 7], ["3.4 零有效", r.k34, 4]]
        .map(([l, val, max]) => `<div class="b-row"><span class="small">${l}</span>
          <div class="track ${val / max >= .8 ? "" : val / max >= .5 ? "warn" : "bad"}"><i style="width:${val / max * 100}%"></i></div>
          <span class="val small">${num(val)}/${max}</span></div>`).join("")}
    </div>
    <div class="hint mt18">当前合计 ${num(r.total)} 分（含台账 ${num(r.ledger)}、加分 ${num(r.bonus)}）。台账分与加分的录入见“学院考核”。</div>`);
}

/* ---------------------------------------------------------------- 学院分析 */
function renderColleges(v) {
  const rows = S.sum.colleges;
  const isCol = !!((S.me || {}).role === "college");
  const selfRow = rows.find(r => r.self);
  const avg = rows.reduce((s, r) => s + r.rate, 0) / rows.length;
  const best = rows.slice().sort((a, b) => b.rate - a.rate)[0];
  const worst = rows.slice().sort((a, b) => a.rate - b.rate)[0];
  v.innerHTML = `
  <div class="kpis">
    <div class="kpi accent"><div class="lab">${isCol ? "本学院有效率" : "全校有效率"}</div>
      <div class="val">${pct(isCol && selfRow ? selfRow.rate : S.sum.metrics.rate)}</div>
      <div class="foot">有效 ${int(isCol && selfRow ? selfRow.valid : S.sum.metrics.valid)} / ${int(isCol && selfRow ? selfRow.records : S.sum.metrics.records)} 条</div></div>
    <div class="kpi"><div class="lab">院内平均有效率</div><div class="val">${pct(avg)}</div>
      <div class="foot">${rows.length} 个学院简单平均</div></div>
    <div class="kpi"><div class="lab">有效率最高</div><div class="val" style="font-size:19px;line-height:1.5">${esc(best.college)}</div>
      <div class="foot">${pct(best.rate)} · ${int(best.records)} 条</div></div>
    <div class="kpi"><div class="lab">有效率最低</div><div class="val" style="font-size:19px;line-height:1.5">${esc(worst.college)}</div>
      <div class="foot">${pct(worst.rate)} · 需重点帮扶</div></div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>学院反馈质量对比</h3><div class="desc">点击行查看考核维度分解</div></div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th class="num">全校排名</th><th>信息员所属学院</th><th class="num">在册/已报</th><th class="num">提交</th><th class="num">有效</th>
        <th style="min-width:120px">有效率</th><th class="num">模板重复率</th><th class="num">零有效</th>
        <th class="num">7日内提交</th><th class="num">人均有效</th><th class="num">平均质量分</th><th class="num">可核验(${S.sum.metrics.limits?.verify ?? 62})</th><th class="center">等次</th></tr></thead>
      <tbody>${rows.map(r => `<tr class="linkish" data-c="${esc(r.college)}"${r.self ? ' style="background:#f4f8fc"' : ""}>
        <td class="num muted">${r.rank || ""}</td>
        <td class="cell-strong">${esc(r.college)}${r.self ? ' <span class="badge ok">本院</span>' : ""}</td><td class="num">${r.roster} / ${r.informants}</td><td class="num">${int(r.records)}</td>
        <td class="num">${int(r.valid)}</td>
        <td><div class="row" style="gap:8px;flex-wrap:nowrap">${bar(r.rate)}<span class="small">${pct(r.rate)}</span></div></td>
        <td class="num">${pct(r.duprate)}</td><td class="num">${r.zero}</td><td class="num">${pct(r.week7)}</td>
        <td class="num">${num(r.per_capita)}</td><td class="num">${num(r.avgscore)}</td>
        <td class="num">${num(r.verify)}</td><td class="center">${levelBadge(r.level)}</td></tr>`).join("")}</tbody>
    </table></div>
  </div>

  <div class="grid g2 mt18">
    <div class="card"><div class="card-h"><h3>模板重复率</h3><div class="desc">整段相同/模板句占比</div></div>
      <div class="card-pad"><div class="bars">${rows.slice().sort((a, b) => b.duprate - a.duprate).map(r =>
        `<div class="b-row"><span class="small">${esc(r.college)}</span>
          <div class="track ${r.duprate <= .1 ? "" : r.duprate <= .2 ? "warn" : "bad"}"><i style="width:${Math.min(100, r.duprate * 100 * 2.4)}%"></i></div>
          <span class="val">${pct(r.duprate)}</span></div>`).join("")}</div></div></div>
    <div class="card"><div class="card-h"><h3>7 日内提交率</h3><div class="desc">课后 7 日内</div></div>
      <div class="card-pad"><div class="bars">${rows.slice().sort((a, b) => b.week7 - a.week7).map(r =>
        `<div class="b-row"><span class="small">${esc(r.college)}</span>
          <div class="track ${r.week7 >= .7 ? "" : r.week7 >= .4 ? "warn" : "bad"}"><i style="width:${(r.week7 || 0) * 100}%"></i></div>
          <span class="val">${pct(r.week7)}</span></div>`).join("")}</div></div></div>
  </div>`;
  $$("[data-c]", v).forEach(tr => tr.addEventListener("click", () => {
    const r = S.sum.colleges.find(x => x.college === tr.dataset.c); if (r) collegeDrawer(r);
  }));
}

/* ---------------------------------------------------------------- 信息员 */
function renderInformants(v) {
  const rows = S.sum.informants || [];
  const ist = S.sum.informant_stats || {};
  const active = ist.active != null ? ist.active : rows.filter(r => (r.status || "在册") === "在册").length;
  const noRec = ist.no_record != null ? ist.no_record : rows.filter(r => r.submitted === false).length;
  const sub = rows.filter(r => r.submitted !== false && (r.n || 0) > 0);
  const avgScore = sub.length ? sub.reduce((s, r) => s + (r.score || 0), 0) / sub.length : 0;
  const cnt = lv => rows.filter(r => (r.status || "在册") === "在册" && r.submitted !== false && r.level === lv).length;
  v.innerHTML = `
  <div class="kpis">
    <div class="kpi"><div class="lab">在册信息员</div><div class="val">${int(active)}<small>人</small></div>
      <div class="foot">覆盖 ${int(S.sum.metrics.classes)} 个班级 · ${int(S.sum.metrics.courses)} 门课程${noRec ? ` · 未提交 ${noRec} 人` : ""}</div></div>
    <div class="kpi accent"><div class="lab">优秀候选</div><div class="val">${int(cnt("优秀"))}<small>人</small></div>
      <div class="foot">名额按 ${pct(S.sum.metrics.quota_rate || .15, 0)} 测算共 ${int(S.sum.metrics.quota_sum)} 个</div></div>
    <div class="kpi"><div class="lab">平均综合得分</div><div class="val">${num(avgScore)}</div>
      <div class="foot">满分 100 分 · 六维指标，仅计有提交者</div></div>
    <div class="kpi"><div class="lab">不合格</div><div class="val">${int(cnt("不合格"))}<small>人</small></div>
      <div class="foot">全部无效 ${int(S.sum.metrics.zero_persons)} 人${noRec ? ` · 本期未提交 ${noRec} 人` : ""}${ist.left ? ` · 离册 ${ist.left} 人未计入` : ""}</div></div>
  </div>

  <div class="card mt18">
    <div class="filters">
      <select class="input" id="i-college"><option value="">全部学院</option>
        ${S.sum.colleges.map(c => `<option>${esc(c.college)}</option>`).join("")}</select>
      <div class="seg" id="i-level">${["全部", "优秀", "良好", "合格", "不合格"].map((x, i) =>
        `<button data-l="${i ? x : ""}" class="${i ? "" : "on"}">${x}</button>`).join("")}</div>
      <input class="input" id="i-q" placeholder="搜索姓名或学号" style="min-width:180px">
      <span class="small muted" id="i-count" style="margin-left:auto"></span>
    </div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th class="center">院内排名</th><th>姓名</th><th>信息员学院</th><th class="num">提交</th><th class="num">有效</th>
        <th style="min-width:110px">有效率</th><th class="num">覆盖课程</th><th class="num">有效均分</th>
        <th class="num">模板重复率</th><th style="min-width:110px">综合得分</th><th class="center">等级</th><th></th></tr></thead>
      <tbody id="i-body"></tbody></table></div>
  </div>`;
  let st = { college: "", level: "", q: "" };
  function paint() {
    const list = rows.filter(r => (!st.college || r.college === st.college) && (!st.level || r.level === st.level) &&
      (!st.q || r.name.includes(st.q) || String(r.sid).includes(st.q))).sort((a, b) => b.score - a.score);
    $("#i-count").textContent = `${list.length} 人`;
    $("#i-body").innerHTML = list.map(r => {
      const off = (r.status || "在册") !== "在册";
      const tags = `${off ? ` <span class="badge warn">${esc(r.status)}</span>` : ""}` +
        `${r.in_roster === false ? ` <span class="badge bad">未入册</span>` : ""}` +
        `${r.submitted === false ? ` <span class="badge plain">本期未提交</span>` : ""}`;
      return `<tr${off ? ` style="opacity:.62"` : ""}>
      <td class="center muted small">${r.rank ? `${r.rank}/${r.quota}` : "—"}</td>
      <td class="cell-strong">${esc(r.name)}${tags}</td>
      <td class="small">${esc(r.college)}</td>
      <td class="num">${r.submitted === false ? "—" : r.n}</td><td class="num">${r.submitted === false ? "—" : r.valid}</td>
      <td><div class="row" style="gap:8px;flex-wrap:nowrap">${bar(r.rate)}<span class="small">${r.submitted === false ? "—" : pct(r.rate)}</span></div></td>
      <td class="num">${r.course}</td><td class="num">${r.submitted === false ? "—" : num(r.valid_score)}</td>
      <td class="num">${r.submitted === false ? "—" : pct(r.duprate)}</td>
      <td><div class="row" style="gap:8px;flex-wrap:nowrap"><div class="mini-bar ${r.score >= 85 ? "" : r.score >= 60 ? "low" : "bad"}" style="width:64px;flex:0 0 64px"><i style="width:${r.score}%"></i></div><span class="small">${num(r.score)}</span></div></td>
      <td class="center">${off ? `<span class="badge plain">不参与考核</span>` : r.submitted === false ? `<span class="badge plain">未提交</span>` : levelBadge(r.level)}</td>
      <td><span class="linkish small" data-i="${esc(r.sid)}">详情</span></td></tr>`;
    }).join("") ||
      `<tr><td colspan="12" class="muted" style="text-align:center;padding:30px">没有符合条件的信息员</td></tr>`;
    $$("[data-i]", $("#i-body")).forEach(el => el.addEventListener("click", () =>
      informantDrawer(rows.find(x => String(x.sid) === el.dataset.i))));
  }
  $("#i-college").addEventListener("change", e => { st.college = e.target.value; paint(); });
  $$("#i-level button").forEach(b => b.addEventListener("click", () => {
    $$("#i-level button").forEach(x => x.classList.remove("on")); b.classList.add("on");
    st.level = b.dataset.l; paint();
  }));
  $("#i-q").addEventListener("input", e => { st.q = e.target.value.trim(); paint(); });
  paint();
}

function informantDrawer(r) {
  if (!r) return;
  const iw = (((S.state.settings || {}).rules || {}).informant || {}).weights || {};
  const dims = [["履职数量与覆盖", r.s1, iw.coverage ?? 20], ["反馈有效性", r.s2, iw.rate ?? 28],
    ["内容质量", r.s3, iw.quality ?? 24], ["原创性", r.s4, iw.orig ?? 16],
    ["建设性", r.s5, iw.constr ?? 8], ["规范性", r.s6, iw.norm ?? 4]];
  openDrawer(`${r.name} · ${r.college}`, `<div class="row between"><div>${levelBadge(r.level)}
      <span class="badge plain">院内第 ${r.rank} 名 / 名额 ${r.quota}</span></div>
      <b style="font-size:22px;color:var(--navy)">${num(r.score)}<span class="small muted"> 分</span></b></div>
    <div class="divider"></div>
    <dl class="kv">
      <dt>学号</dt><dd>${esc(r.sid)}</dd>
      <dt>提交 / 有效</dt><dd>${r.n} 条 / ${r.valid} 条（有效率 ${pct(r.rate)}）</dd>
      <dt>覆盖课程</dt><dd>${r.course} 门 · 覆盖 ${r.week} 个教学周</dd>
      <dt>有效均分</dt><dd>${num(r.valid_score)} 分</dd>
      <dt>模板重复率</dt><dd>${pct(r.duprate)}</dd>
      <dt>建议占比</dt><dd>${pct(r.constr)}</dd>
      <dt>早于上课比例</dt><dd>${pct(r.early)}</dd>
    </dl>
    <div class="divider"></div>
    <div class="small muted">六维赋分明细</div>
    <div class="bars mt8">${dims.map(([l, val, max]) => `<div class="b-row"><span class="small">${l}</span>
      <div class="track ${val / max >= .8 ? "" : val / max >= .5 ? "warn" : "bad"}"><i style="width:${val / max * 100}%"></i></div>
      <span class="val small">${num(val)}/${max}</span></div>`).join("")}</div>
    <div class="hint mt18">优秀须同时满足：综合得分≥${(() => {
      const ex = (((S.state.settings || {}).rules || {}).informant || {}).excellent || {};
      return `${ex.score ?? 85}、有效率≥${ex.rate ?? 85}%、有效条数≥${ex.valid ?? 10}`;
    })()}，并在本院名额内。等级最终以学院推荐、复核公示为准。</div>`);
}

/* ---------------------------------------------------------------- 操作日志 */
const AUDIT = { page: 1, size: 20, q: "", action: "", uname: "", from: "", to: "", ok: "", revertible: false, data: null, meta: { actions: [], users: [] } };

function batchNameOf(id) {
  const b = (S.state.batches || []).find(x => String(x.id) === String(id));
  return b ? (b.name || shortTerm(b)) : `#${id}`;
}

async function loadAudit() {
  const p = new URLSearchParams();
  p.set("page", AUDIT.page); p.set("size", AUDIT.size);
  ["q", "action", "uname", "from", "to", "ok"].forEach(k => { if (AUDIT[k]) p.set(k, AUDIT[k]); });
  if (AUDIT.revertible) p.set("revertible", "1");
  try { AUDIT.data = await api("/api/audit?" + p.toString()); }
  catch (e) { toast(e.message, true); AUDIT.data = { total: 0, page: 1, size: AUDIT.size, rows: [] }; }
  return AUDIT.data;
}

async function renderAudit(v) {
  if (!AUDIT.meta.actions.length) {
    try { AUDIT.meta = await api("/api/audit/meta"); } catch (e) { /* 元数据缺失不影响列表 */ }
  }
  const d = await loadAudit();
  const pages = Math.max(1, Math.ceil(d.total / d.size));
  const opt = (list, cur) => `<option value="">全部</option>` + list.map(x => `<option ${x === cur ? "selected" : ""}>${esc(x)}</option>`).join("");
  v.innerHTML = `
  <div class="card card-pad">
    <div class="row between" style="flex-wrap:wrap;gap:10px">
      <div><h3 style="margin:0;font-size:16px;color:var(--navy)">数据改动记录</h3>
        <div class="small muted mt8">系统自动记录各类写操作的原始值与结果值；带快照的记录可一键回溯。共 <b>${d.total}</b> 条。</div></div>
      <button class="btn sm" id="au-refresh">刷新</button>
    </div>
    <div class="row mt18" style="gap:12px;flex-wrap:wrap;align-items:flex-end">
      <div class="field" style="margin:0"><label>起始日期</label><input class="input" id="au-from" type="date" value="${esc(AUDIT.from)}" style="width:150px"></div>
      <div class="field" style="margin:0"><label>截止日期</label><input class="input" id="au-to" type="date" value="${esc(AUDIT.to)}" style="width:150px"></div>
      <div class="field" style="margin:0;min-width:150px"><label>操作人</label><input class="input" id="au-uname" value="${esc(AUDIT.uname)}" placeholder="账号或角色" list="au-users"></div>
      <datalist id="au-users">${AUDIT.meta.users.map(u => `<option value="${esc(u)}"></option>`).join("")}</datalist>
      <div class="field" style="margin:0;min-width:190px"><label>操作类型</label><select class="input" id="au-action">${opt(AUDIT.meta.actions, AUDIT.action)}</select></div>
      <div class="field" style="margin:0"><label>结果</label><select class="input" id="au-ok" style="width:100px">
        <option value="" ${AUDIT.ok === "" ? "selected" : ""}>全部</option>
        <option value="1" ${AUDIT.ok === "1" ? "selected" : ""}>成功</option>
        <option value="0" ${AUDIT.ok === "0" ? "selected" : ""}>失败</option></select></div>
      <div class="field" style="margin:0;flex:1;min-width:180px"><label>关键词</label><input class="input" id="au-q" value="${esc(AUDIT.q)}" placeholder="动作、对象、账号、请求参数"></div>
      <label class="row small" style="gap:6px;align-items:center;padding-bottom:9px;cursor:pointer"><input type="checkbox" id="au-rv" ${AUDIT.revertible ? "checked" : ""}>只看可回溯</label>
      <button class="btn primary" id="au-search">查询</button>
      <button class="btn" id="au-reset">重置</button>
    </div>
  </div>

  <div class="card mt18">
    <div class="table-wrap"><table class="data">
      <thead><tr><th style="min-width:140px">时间</th><th>操作人</th><th style="min-width:180px">操作</th><th>对象</th>
        <th>批次</th><th class="center">结果</th><th class="center">回溯</th><th class="center"></th></tr></thead>
      <tbody>${d.rows.length ? d.rows.map(r => `<tr>
        <td class="small muted">${esc(String(r.ts || "").slice(0, 19))}</td>
        <td class="small"><div class="cell-strong">${esc(r.uname || "—")}</div>${r.role && roleName(r.role) !== r.uname ? `<div class="muted">${esc(roleName(r.role))}</div>` : ""}</td>
        <td class="small"><div class="cell-strong">${esc(r.action || r.path)}</div><div class="muted">${esc(r.method)} ${esc(r.path)}</div></td>
        <td class="small">${esc(r.target_label || r.target_table || "—")}</td>
        <td class="small muted">${r.batch_id ? esc(batchNameOf(r.batch_id)) : "—"}</td>
        <td class="center">${r.ok ? `<span class="badge ok">成功</span>` : `<span class="badge bad">失败 ${r.status || ""}</span>`}</td>
        <td class="center small">${r.reverted ? `<span class="badge plain">已回溯</span>` : r.revertible ? `<span class="badge info">可回溯</span>` : `<span class="muted">—</span>`}</td>
        <td class="center"><button class="btn sm" data-au="${r.id}">详情</button></td></tr>`).join("")
        : `<tr><td colspan="8" class="center muted" style="padding:26px">没有符合条件的记录</td></tr>`}</tbody>
    </table></div>
    <div class="card-pad row between" style="border-top:1px solid var(--line-soft)">
      <div class="small muted">第 ${d.page} / ${pages} 页，每页 ${d.size} 条</div>
      <div class="row" style="gap:8px">
        <button class="btn sm" id="au-prev" ${d.page <= 1 ? "disabled" : ""}>上一页</button>
        <button class="btn sm" id="au-next" ${d.page >= pages ? "disabled" : ""}>下一页</button>
      </div>
    </div>
  </div>`;

  const readFilters = () => {
    AUDIT.from = $("#au-from", v).value; AUDIT.to = $("#au-to", v).value;
    AUDIT.uname = $("#au-uname", v).value.trim(); AUDIT.action = $("#au-action", v).value;
    AUDIT.ok = $("#au-ok", v).value; AUDIT.q = $("#au-q", v).value.trim();
    AUDIT.revertible = $("#au-rv", v).checked;
  };
  const go = (page) => { readFilters(); AUDIT.page = page; renderAudit(v); };
  $("#au-search", v).addEventListener("click", () => go(1));
  $("#au-q", v).addEventListener("keydown", e => { if (e.key === "Enter") go(1); });
  $("#au-reset", v).addEventListener("click", () => {
    Object.assign(AUDIT, { page: 1, q: "", action: "", uname: "", from: "", to: "", ok: "", revertible: false });
    renderAudit(v);
  });
  $("#au-refresh", v).addEventListener("click", () => renderAudit(v));
  $("#au-prev", v).addEventListener("click", () => go(Math.max(1, AUDIT.page - 1)));
  $("#au-next", v).addEventListener("click", () => go(AUDIT.page + 1));
  $$("[data-au]", v).forEach(b => b.addEventListener("click", () => auditDetail(b.dataset.au, v)));
}

function roleName(r) {
  return ({ admin: "系统管理员", supervisor: "督导中心", college: "学院", informant: "信息员", station: "站长" })[r] || (r || "");
}

function jsonBlock(o) {
  if (o == null || o === "") return `<div class="small muted">无（该操作无同类快照）</div>`;
  let txt = o;
  try { txt = typeof o === "string" ? o : JSON.stringify(o, null, 2); } catch (e) { txt = String(o); }
  return `<pre class="small" style="margin:0;background:#f5f8fb;border:1px solid var(--line-soft);border-radius:8px;padding:10px 12px;max-height:210px;overflow:auto;white-space:pre-wrap;word-break:break-all;line-height:1.6">${esc(txt)}</pre>`;
}

async function auditDetail(id, v) {
  let d;
  try { d = await api(`/api/audit/${id}`); } catch (e) { return toast(e.message, true); }
  const row = (k, val) => `<div class="row small" style="gap:8px;padding:3px 0"><span class="muted" style="min-width:70px">${k}</span><span>${esc(val || "—")}</span></div>`;
  const mask = document.createElement("div");
  mask.className = "modal-mask";
  mask.innerHTML = `<div class="modal modal-lg" style="max-height:90vh;display:flex;flex-direction:column">
    <div class="modal-h" style="display:flex;align-items:center;justify-content:space-between;gap:10px">
      <h3>${esc(d.action || "操作详情")}${d.target_label ? ` · ${esc(d.target_label)}` : ""}</h3>
      <button class="btn sm" data-x>关闭</button></div>
    <div class="modal-b" style="overflow:auto">
      <div class="row" style="gap:26px;flex-wrap:wrap">
        <div>${row("时间", String(d.ts || "").slice(0, 19))}${row("操作人", d.uname ? `${d.uname}${d.role ? "（" + roleName(d.role) + "）" : ""}` : "—")}${row("来源 IP", d.ip)}</div>
        <div>${row("请求", `${d.method} ${d.path}`)}${row("结果", d.ok ? `成功（${d.status}）` : `失败（${d.status}）`)}
          ${row("对象", `${d.target_table || ""}${d.target_label ? " · " + d.target_label : ""}`)}${row("批次", d.batch_id ? batchNameOf(d.batch_id) : "—")}</div>
      </div>
      <div class="mt18"><div class="small cell-strong" style="margin-bottom:6px">请求参数</div>${jsonBlock(d.payload)}</div>
      <div class="mt18"><div class="small cell-strong" style="margin-bottom:6px">改动前</div>${jsonBlock(d.before_json)}</div>
      <div class="mt18"><div class="small cell-strong" style="margin-bottom:6px">改动后</div>${jsonBlock(d.after_json)}</div>
      ${d.note ? `<div class="small muted mt18">备注：${esc(d.note)}</div>` : ""}
    </div>
    <div class="modal-f">
      ${d.revertible && !d.reverted ? `<button class="btn danger" data-rv>回溯到改动前</button>` : ""}
      <button class="btn" data-x>关闭</button></div></div>`;
  document.body.appendChild(mask);
  const close = () => mask.remove();
  mask.querySelectorAll("[data-x]").forEach(b => b.addEventListener("click", close));
  mask.addEventListener("click", e => { if (e.target === mask) close(); });
  const rv = mask.querySelector("[data-rv]");
  if (rv) {
    rv.addEventListener("click", async () => {
      if (!rv._armed) {
        rv._armed = true; rv.textContent = "再次点击确认回溯";
        setTimeout(() => { if (!rv) return; rv._armed = false; rv.textContent = "回溯到改动前"; }, 4000);
        return;
      }
      try {
        const r = await api(`/api/audit/${d.id}/revert`, { method: "POST" });
        toast(r.message || "已回溯"); close(); renderAudit(v);
      } catch (e) { toast(e.message, true); }
    });
  }
}

/* ---------------------------------------------------------------- 学院考核 */
const LED_ENTRY = { batch: null };
function renderExam(v) {
  const rows = S.sum.colleges;
  const lim = S.sum.metrics.limits || {};
  const cp = (((S.state.settings || {}).rules || {}).college || {});
  const VMAX = lim.verify ?? 62, CMAX = lim.current ?? 84, SUS = lim.suspended ?? 22;
  const LED = lim.ledger ?? 16, BON = lim.bonus ?? 5;
  const cw = cp.weights || {}, ct = cp.targets || {}, tol = cp.tolerances || {}, zpts = cp.zero_points || [4, 2, 1];
  const avg = rows.reduce((s, r) => s + (r.verify || 0), 0) / rows.length;
  const agg = S.scope.mode !== "batch";
  const ro = (S.me || {}).role === "college";
  const canEdit = ["admin", "supervisor"].includes((S.me || {}).role);
  const batches = S.state.batches || [];
  const ledBid = (batches.some(b => String(b.id) === String(LED_ENTRY.batch)) ? LED_ENTRY.batch : (S.batch || (batches[0] || {}).id));
  v.innerHTML = `
  ${ro ? `<div class="scope-note">本学院视角：<b>${esc(S.me.college || "")}</b>。本页展示全校学院考核排名，台账分由督导中心录入，学院账号只读。</div>` : ""}
  <div class="kpis">
    <div class="kpi accent"><div class="lab">可核验项平均</div><div class="val">${num(avg)}<small>/${VMAX}</small></div>
      <div class="foot">得分率 ${pct(avg / VMAX)}</div></div>
    <div class="kpi"><div class="lab">最高</div><div class="val" style="font-size:19px;line-height:1.5">${esc(rows[0]?.college || "—")}</div>
      <div class="foot">${num(rows[0]?.verify)} 分 · 当期合计 ${num(rows[0]?.current)}/${CMAX}</div></div>
    <div class="kpi"><div class="lab">最低</div><div class="val" style="font-size:19px;line-height:1.5">${esc(rows[rows.length - 1]?.college || "—")}</div>
      <div class="foot">${num(rows[rows.length - 1]?.verify)} 分 · 需重点帮扶</div></div>
    <div class="kpi"><div class="lab">暂缓计分</div><div class="val">${SUS}<small>分</small></div>
      <div class="foot">配备率 ${(cp.suspended || {}).equip ?? 12} ＋ 回复率 ${(cp.suspended || {}).reply ?? 10}，按满分统一计</div></div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>考核试算（可核验 ${VMAX} ＋ 台账 ${LED} ＋ 加分 ${BON}）</h3>
      <div class="desc">${agg ? "累计口径仅试算可核验分；台账分与加分可在下方录入区任选批次补录" : "按信息员所属学院归集；台账分、加分可在下方录入区任选批次补录"}</div></div>
    ${canEdit && batches.length ? `<div class="card-pad" style="background:#f6f9fc;border-bottom:1px solid var(--line-soft)">
      <div class="row" style="gap:12px;flex-wrap:wrap;align-items:flex-end">
        <div class="field" style="margin:0;min-width:210px"><label>录入批次</label>
          <select class="input" id="led-batch">${batches.map(b => `<option value="${b.id}" ${String(b.id) === String(ledBid) ? "selected" : ""}>${esc(shortTerm(b))}</option>`).join("")}</select></div>
        <div class="field" style="margin:0;min-width:170px"><label>学院</label>
          <select class="input" id="led-college">${rows.map(r => `<option>${esc(r.college)}</option>`).join("")}</select></div>
        <div class="field" style="margin:0"><label>台账分（0—${LED}）</label>
          <input class="input" id="led-pts" type="number" min="0" max="${LED}" step="0.5" value="0" style="width:100px"></div>
        <div class="field" style="margin:0"><label>加分（0—${BON}）</label>
          <input class="input" id="led-bon" type="number" min="0" max="${BON}" step="0.5" value="0" style="width:92px"></div>
        <div class="field" style="margin:0;flex:1;min-width:190px"><label>备注（可空）</label>
          <input class="input" id="led-note" placeholder="如：整改台账材料核验通过"></div>
        <button class="btn primary" id="led-save">保存台账</button>
      </div>
      <div class="hint mt8">可任选批次补录或修正，不限于当前查看批次；台账分与加分仅督导中心、系统管理员可录入，每次改动均记入「操作日志」，可查询、可回溯。</div>
    </div>` : ""}
    <div class="table-wrap"><table class="data">
      <thead><tr><th class="center">排名</th><th>学院</th><th class="num">在册/已报</th><th style="min-width:120px">可核验(${VMAX})</th>
        <th class="num">当期合计(${CMAX})</th><th class="center">台账(${LED})</th><th class="center">加分(${BON})</th>
        <th class="num">试算总分</th><th class="center">等次</th>${canEdit ? "<th></th>" : ""}</tr></thead>
      <tbody>${rows.map((r, i) => `<tr data-row="${esc(r.college)}">
        <td class="center muted">${i + 1}</td><td class="cell-strong">${esc(r.college)}</td><td class="num" title="名册在册 ${r.roster} 人，本期已报送 ${r.informants} 人">${r.roster} / ${r.informants}</td>
        <td><div class="row" style="gap:8px;flex-wrap:nowrap"><div class="mini-bar ${(r.verify || 0) / VMAX >= .8 ? "" : (r.verify || 0) / VMAX >= .5 ? "low" : "bad"}" style="width:86px"><i style="width:${(r.verify || 0) / VMAX * 100}%"></i></div><span class="small">${num(r.verify)}</span></div></td>
        <td class="num">${num(r.current)}</td>
        <td class="center">${num(r.ledger)}</td>
        <td class="center">${num(r.bonus)}</td>
        <td class="num"><b>${num(r.total)}</b></td><td class="center">${levelBadge(r.level)}</td>
        ${canEdit ? `<td>${batches.length ? `<button class="btn sm" data-pick="${esc(r.college)}">录入</button>` : `<span class="small muted">—</span>`}</td>` : ""}</tr>`).join("")}</tbody>
    </table></div>
    <div class="card-pad small muted" style="border-top:1px solid var(--line-soft)">
      台账 ${LED} 分＝名单备案 ${(cp.ledger || {}).roster ?? 4}＋培训 ${(cp.ledger || {}).training ?? 4}＋整改台账 ${(cp.ledger || {}).closing ?? 5}＋结果运用 ${(cp.ledger || {}).apply ?? 3}，需学院报送材料后核验；加分 ${BON} 分由学院申报、督导中心认定。总分上限 ${VMAX + SUS + LED + BON}。
    </div>
  </div>

  <div class="grid mt18">
    <div class="card"><div class="card-h"><h3>扣分项分解</h3><div class="desc">各维度得分（满分）</div></div>
      <div class="table-wrap"><table class="data">
        <thead><tr><th>学院</th><th class="num">2.1 人均有效</th><th class="num">2.2 按时</th><th class="num">2.3 突击</th>
          <th class="num">3.1 有效率</th><th class="num">3.2 无效占比</th><th class="num">3.3 重复</th><th class="num">3.4 零有效</th></tr></thead>
        <tbody>${rows.map(r => `<tr><td class="small cell-strong">${esc(r.college)}</td>
          <td class="num">${num(r.k21)}</td><td class="num">${num(r.k22)}</td><td class="num">${num(r.k23)}</td>
          <td class="num">${num(r.k31)}</td><td class="num">${num(r.k32)}</td><td class="num">${num(r.k33)}</td><td class="num">${num(r.k34)}</td></tr>`).join("")}</tbody>
      </table></div></div>
    <div class="card"><div class="card-h"><h3>赋分规则</h3><div class="desc">扣完为止，同一事实不重复扣分</div></div>
      <div class="card-pad small" style="line-height:1.95">
        <div class="row between"><span>2.1 人均有效条数</span><b>${cw.per_capita ?? 10} 分</b></div><div class="muted">≥${ct.per_capita ?? 20} 条得满分，差满 ${tol.per_capita ?? 20} 条扣完</div>
        <div class="row between mt8"><span>2.2 按时提交率（7 日内）</span><b>${cw.ontime ?? 9} 分</b></div><div class="muted">≥${((ct.ontime ?? .9) * 100).toFixed(0)}% 得满分，差满 ${((tol.ontime ?? .45) * 100).toFixed(0)} 个百分点扣完</div>
        <div class="row between mt8"><span>2.3 集中突击占比</span><b>${cw.batch ?? 9} 分</b></div><div class="muted">≤${((ct.batch ?? .1) * 100).toFixed(0)}% 得满分，超满 ${((tol.batch ?? .45) * 100).toFixed(0)} 个百分点扣完</div>
        <div class="row between mt8"><span>3.1 有效率</span><b>${cw.rate ?? 15} 分</b></div><div class="muted">≥${((ct.rate ?? .95) * 100).toFixed(0)}% 得满分，差满 ${((tol.rate ?? .3) * 100).toFixed(0)} 个百分点扣完</div>
        <div class="row between mt8"><span>3.2 无效占比 / 3.3 重复率</span><b>${cw.invalid ?? 8} / ${cw.dup ?? 7} 分</b></div><div class="muted">≤${((ct.invalid ?? .05) * 100).toFixed(0)}% / ≤${((ct.dup ?? .1) * 100).toFixed(0)}% 得满分，按幅度扣分</div>
        <div class="row between mt8"><span>3.4 零有效信息员</span><b>${cw.zero ?? 4} 分</b></div><div class="muted">0 人 ${zpts[0]} 分、1 人 ${zpts[1]} 分，每增 1 人再扣 ${zpts[2]} 分</div>
      </div></div>
  </div>`;

  if (canEdit && batches.length) {
    const bs = $("#led-batch", v), cs = $("#led-college", v), pts = $("#led-pts", v), bon = $("#led-bon", v), note = $("#led-note", v);
    const loadVal = async () => {
      if (!bs.value || !cs.value) return;
      try {
        const d = await api(`/api/batches/${bs.value}/colleges`);
        const r = (d.rows || []).find(x => x.college === cs.value) || {};
        pts.value = r.ledger ?? 0; bon.value = r.bonus ?? 0; note.value = r.note || "";
      } catch (e) { toast(e.message, true); }
    };
    bs.addEventListener("change", () => { LED_ENTRY.batch = bs.value; loadVal(); });
    cs.addEventListener("change", loadVal);
    $$("[data-pick]", v).forEach(btn => btn.addEventListener("click", () => {
      cs.value = btn.dataset.pick; loadVal();
      cs.scrollIntoView({ block: "center", behavior: "smooth" });
      setTimeout(() => pts.focus(), 260);
    }));
    $("#led-save", v).addEventListener("click", async () => {
      const led = Number(pts.value || 0), bnv = Number(bon.value || 0);
      if (!(led >= 0 && led <= LED)) return toast(`台账分应在 0—${LED} 之间`, true);
      if (!(bnv >= 0 && bnv <= BON)) return toast(`加分应在 0—${BON} 之间`, true);
      try {
        const r = await api(`/api/batches/${bs.value}/ledger`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ college: cs.value, ledger: led, bonus: bnv, note: note.value }),
        });
        LED_ENTRY.batch = bs.value;
        toast(`已保存到「${bs.options[bs.selectedIndex].text}」`);
        if (String(bs.value) === String(S.batch) && S.scope.mode === "batch" && r.rows) {
          S.sum.colleges = r.rows; renderExam(v);
        }
      } catch (e) { toast(e.message, true); }
    });
    loadVal();
  }
}

/* ---------------------------------------------------------------- 导出 */
let previewLoaded = false;
async function renderExport(v) {
  const sl = scopeLabel();
  const tpls = [
    { k: "full", n: "完整台账（7 表）", d: "说明口径、学院汇总、信息员一览、无效清单、逐条判定、无效主因、学院考核试算" },
    { k: "brief", n: "学院简报（3 表）", d: "说明口径、学院汇总、学院考核试算，适合交学院与会议通报" },
    { k: "informant", n: "信息员考核单（2 表）", d: "说明口径、信息员一览，适合信息员评定与公示" },
    { k: "detail", n: "明细核查单（3 表）", d: "说明口径、无效清单、逐条判定，适合逐条核查与申诉" },
  ];
  const extra = (S.me || {}).role === "college" ? "本院版本另附「08 本院任课教师被评」" : "";
  v.innerHTML = `
  ${sl ? `<div class="scope-note">当前统计范围：<b>${esc(sl)}</b>，导出台账与分析报告均按此口径生成（不含量化台账分）。</div>` : ""}
  <div class="grid g3">
    <div class="card card-pad">
      <div class="badge info">Excel 工作簿</div>
      <h3 style="margin:12px 0 6px;font-size:16px;color:var(--navy)">按模板导出分析台账</h3>
      <div class="field"><label>选择模板</label>
        <select class="input" id="xlsx-tpl">${tpls.map(t => `<option value="${t.k}">${esc(t.n)}</option>`).join("")}</select></div>
      <div class="small muted mt8" id="xlsx-tpl-desc">${esc(tpls[0].d)}${extra ? "；" + esc(extra) : ""}</div>
      <button class="btn primary mt18" id="dl-xlsx">下载 .xlsx</button>
    </div>
    <div class="card card-pad">
      <div class="badge plain">分析报告 · Word</div>
      <h3 style="margin:12px 0 6px;font-size:16px;color:var(--navy)">学期分析报告（.docx）</h3>
      <div class="small muted">六部分结构：总体、无效结构、学院比较、信息员履职、考核试算、问题建议；可直接在 Word 里改。</div>
      <button class="btn primary mt18" id="dl-docx">下载 .docx</button>
    </div>
    <div class="card card-pad">
      <div class="badge plain">分析报告 · 打印</div>
      <h3 style="margin:12px 0 6px;font-size:16px;color:var(--navy)">直接打印</h3>
      <div class="small muted">打开排版好的打印视图并调起系统打印对话框，可选打印机、纸张与份数。</div>
      <button class="btn mt18" id="btn-print">直接打印</button>
    </div>
  </div>

  <div class="card mt18">
    <div class="card-pad row between" style="gap:16px;align-items:center">
      <div style="min-width:0">
        <div class="badge plain">源数据</div>
        <h3 style="margin:10px 0 6px;font-size:16px;color:var(--navy)">逐条源数据导出</h3>
        <div class="small muted">不经过汇总，按当前统计范围（学院账号仅本院）导出上报原字段：信息员、学院、教师、课程、上课时间、评价原文、提交时间等，便于复核与二次分析。</div>
      </div>
      <button class="btn" id="dl-source" style="flex:0 0 auto">下载源数据 .xlsx</button>
    </div>
  </div>

  ${(() => {
    const m0 = S.sum.metrics || {};
    const cols = (S.sum.colleges || []).filter(r => !r.self).slice()
      .sort((a, b) => (b.rate || 0) - (a.rate || 0)).slice(0, 10);
    const rs = (S.sum.reasons || []).slice(0, 6);
    const trend = ((S.state && S.state.batches) || []).slice(0, 8).reverse();
    const useTrend = trend.length >= 2;
    const lineData = useTrend
      ? trend.map(b => ({ label: (b.name || "").slice(0, 6), value: (b.rate || 0) * 100, text: pct(b.rate) }))
      : cols.slice().reverse().map(r => ({ label: (r.college || "").slice(0, 4), value: r.avgscore || 0, text: `${(r.avgscore || 0).toFixed(1)}分` }));
    const lineTitle = useTrend ? "批次有效率趋势" : "各学院平均质量分";
    const lineDesc = useTrend ? `最近 ${trend.length} 个批次` : "按有效率降序排列的学院序列";
    const gradeItems = [
      { label: "A 优质", value: m0.A || 0, color: "#2c6fa8" },
      { label: "B 合格", value: m0.B || 0, color: "#79a9cf" },
      { label: "C 基本合格", value: m0.C || 0, color: "#ddb673" },
      { label: "D 无效", value: m0.D || 0, color: "#c8786c" },
    ];
    return `<div class="grid g2 mt18">
      <div class="card"><div class="card-h"><h3>各学院有效率</h3><div class="desc">按有效率降序</div></div>
        <div class="card-pad">${hBarChart(cols.map(r => ({ label: r.college, value: (r.rate || 0) * 100, text: pct(r.rate) })))}</div></div>
      <div class="card"><div class="card-h"><h3>无效原因构成</h3><div class="desc">共 ${int(m0.invalid)} 条无效反馈</div></div>
        <div class="card-pad">${donutChart(rs.map(r => ({ label: r.name, value: r.count })), "无效占比", pct(1 - (m0.rate || 0), 0))}</div></div>
      <div class="card"><div class="card-h"><h3>质量等级分布</h3><div class="desc">按条数</div></div>
        <div class="card-pad">${vBarChart(gradeItems)}</div></div>
      <div class="card"><div class="card-h"><h3>${lineTitle}</h3><div class="desc">${lineDesc}</div></div>
        <div class="card-pad">${lineChart(lineData)}</div></div>
    </div>`;
  })()}

  <div class="card mt18">
    <div class="card-h"><h3>报告预览</h3><div class="desc">与 Word、打印内容一致，随台账分实时更新</div></div>
    <div class="card-pad"><div class="md" id="md-preview">加载中…</div></div>
  </div>`;

  const sel = $("#xlsx-tpl");
  sel.addEventListener("change", () => {
    const t = tpls.find(x => x.k === sel.value) || tpls[0];
    $("#xlsx-tpl-desc").textContent = t.d + (extra ? "；" + extra : "");
  });
  $("#dl-xlsx").addEventListener("click", () => location.href = scopedUrl(`/api/batches/${S.batch || 0}/export.xlsx?template=${sel.value}`));
  $("#dl-docx").addEventListener("click", () => location.href = scopedUrl(`/api/batches/${S.batch || 0}/report?format=docx`));
  $("#dl-source").addEventListener("click", () => location.href = scopedUrl(`/api/batches/${S.batch || 0}/export.xlsx?template=source`));
  $("#btn-print").addEventListener("click", () => {
    const w = window.open(scopedUrl(`/api/batches/${S.batch || 0}/report?format=print`), "_blank");
    if (!w) toast("浏览器拦截了弹出窗口，请允许本页面弹出窗口后重试", true);
  });
  try {
    const d = await api(`/api/batches/${S.batch || 0}/report/preview`);
    $("#md-preview").innerHTML = mdToHtml(d.md);
  } catch (e) { $("#md-preview").textContent = "预览失败：" + e.message; }
}

function mdInline(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function mdToHtml(md) {
  const lines = md.split("\n");
  let out = "", inTable = false;
  for (let line of lines) {
    if (line.startsWith("|")) {
      const cells = line.replace(/\|/g, "\u0001").split("\u0001").slice(1, -1).map(s => s.trim());
      if (cells.every(c => /^[-: ]+$/.test(c))) continue;
      if (!inTable) { out += "<table><thead><tr>" + cells.map(c => `<th>${mdInline(c)}</th>`).join("") + "</tr></thead><tbody>"; inTable = true; }
      else out += "<tr>" + cells.map(c => `<td>${mdInline(c)}</td>`).join("") + "</tr>";
      continue;
    }
    if (inTable) { out += "</tbody></table>"; inTable = false; }
    if (line.startsWith("## ")) out += `<h2>${mdInline(line.slice(3))}</h2>`;
    else if (line.startsWith("# ")) out += `<h1>${mdInline(line.slice(2))}</h1>`;
    else if (line.startsWith("> ")) out += `<blockquote>${mdInline(line.slice(2))}</blockquote>`;
    else if (/^\d+\.\s/.test(line)) out += `<p style="margin:6px 0">${mdInline(line)}</p>`;
    else if (line.trim()) out += `<p style="margin:8px 0">${mdInline(line)}</p>`;
  }
  if (inTable) out += "</tbody></table>";
  return out;
}

/* ---------------------------------------------------------------- 公告 */
const AUD_LABEL = { all: "全校", college: "二级学院账号", informant: "学生信息员", station: "站长" };
function audText(n) {
  const a = n.audience || "all";
  if (a === "all") return "全校";
  return `${AUD_LABEL[a] || a}${n.target_college ? " · " + n.target_college : " · 全部"}`;
}

async function loadNoticeBadge() {
  try {
    const d = await api("/api/notices");
    S.notices = d.rows || [];
    const el = $("#notice-count");
    if (el) { el.textContent = S.notices.length; el.style.display = S.notices.length ? "" : "none"; }
  } catch (e) { /* 公告不影响主流程 */ }
}

function tickerHtml() {
  const rows = (S.notices || []).slice(0, 6);
  if (!rows.length) return "";
  const one = rows.map(n => `<span class="tick${n.urgent ? " urgent" : ""}">${n.urgent ? '<b>加急</b>' : ""}${esc(n.title)}</span>`).join('<i class="tick-sep"></i>');
  return `<div class="ticker" id="ov-ticker" title="点击查看全部公告">
    <span class="t-label">公告</span>
    <div class="t-view"><div class="t-run"><span class="t-half">${one}</span><span class="t-half">${one}</span></div></div>
    <span class="t-more">全部 ›</span></div>`;
}

async function renderNotices(v) {
  const d = await api("/api/notices");
  const rows = d.rows || [];
  S.notices = rows;
  const role = (S.me || {}).role || "";
  const audienceOpts = role === "college" ? ["informant", "station"] : ["all", "college", "informant", "station"];
  const colleges = d.colleges || [];
  const canPost = d.can_post;
  v.innerHTML = `
  <div class="card">
    <div class="card-h"><h3>公告</h3><div class="desc">按“上级→下级”发布；加急公告在概览顶部优先滚动</div></div>
    <div class="card-pad">
      ${canPost ? `
      <div class="field"><label>标题 *</label><input class="input" id="n-title" placeholder="如：关于开展本学期第二次随堂评教的通知"></div>
      <div class="row mt12" style="align-items:flex-end;gap:14px">
        <div class="field" style="flex:1;min-width:220px"><label>发布对象 *</label><select class="input" id="n-aud">${audienceOpts.map(a => `<option value="${a}">${AUD_LABEL[a]}</option>`).join("")}</select></div>
        <div class="field" id="n-target-wrap" style="flex:1;min-width:220px"><label>发送范围</label>
          <select class="input" id="n-target"><option value="">全部（全校范围）</option>${colleges.map(c => `<option value="${esc(c)}">仅 ${esc(c)}</option>`).join("")}</select></div>
        <label class="check" style="height:38px;margin-bottom:1px"><input type="checkbox" id="n-urgent"> 加急公告（置顶滚动显示）</label>
      </div>
      ${role === "college" ? `<div class="hint mt8">学院账号只能发本学院：信息员或站长。</div>` : ""}
      <div class="field mt12"><label>正文 *</label><textarea class="input" id="n-body" rows="4" placeholder="写清时间、对象、要求与联系人"></textarea></div>
      <div class="row mt12"><button class="btn primary" id="n-post">发布公告</button>
        <span class="small muted">发布后下级账号在「公告」页与概览顶部可见</span></div>` :
      `<div class="small muted">公告由督导中心、二级学院或系统管理员发布，这里可以查阅与本账号相关的通知。</div>`}
    </div>
  </div>
  <div class="card mt18">
    <div class="card-h"><h3>公告列表</h3><div class="desc">共 ${rows.length} 条${d.urgent_count ? ` · 加急 ${d.urgent_count} 条` : ""}</div></div>
    <div class="card-pad" id="n-list"></div>
  </div>
  <div class="modal-mask" id="n-mask" hidden>
    <div class="modal modal-lg">
      <div class="modal-h" style="display:flex;align-items:center;justify-content:space-between">
        <h3 id="n-mask-title">公告</h3>
        <button class="btn sm" id="n-mask-x">关闭</button>
      </div>
      <div class="modal-b" id="n-mask-body"></div>
    </div>
  </div>`;
  $("#n-list").innerHTML = rows.length ? rows.map(n => `
    <div class="notice-item${n.urgent ? " urgent" : ""}">
      <div class="row between" style="align-items:flex-start;gap:12px">
        <div style="min-width:0">
          <div style="font-weight:600;color:var(--navy);font-size:14.5px">
            ${n.urgent ? '<span class="badge bad" style="margin-right:8px">加急</span>' : ""}${esc(n.title)}</div>
          <div class="small muted mt8">${esc(n.from_name || "")}${(() => { const lb = ({admin:"系统管理员",supervisor:"督导中心",college:"二级学院"})[n.from_role] || n.from_role; return (n.from_name && n.from_name === lb) || n.from_role === "college" ? "" : "（" + esc(lb) + "）"; })()} · ${esc(n.created_at)}</div>
        </div>
        <div class="row" style="gap:8px;align-items:center;flex-wrap:wrap">
          <span class="badge plain">${esc(audText(n))}</span>
          <button class="btn sm" data-nview="${n.id}">查看</button>
          ${(role === "admin" || role === "supervisor" || (role === "college" && n.from_role === "college" && n.from_college === (S.me.college || ""))) ? `<button class="btn sm danger" data-ndel="${n.id}">删除</button>` : ""}
        </div>
      </div>
      <div class="mt12" style="white-space:pre-wrap;line-height:1.9;font-size:13.5px;color:var(--ink-2)">${esc(n.body)}</div>
    </div>`).join("") : `<div class="muted" style="text-align:center;padding:28px">暂无公告</div>`;

  const audSel = $("#n-aud"), scopeRow = $("#n-target-wrap");
  const nmask = $("#n-mask"), nbody = $("#n-mask-body"), ntitle = $("#n-mask-title");
  const closeNotice = () => { if (nmask) { nmask.hidden = true; nbody.innerHTML = ""; } };
  if (nmask) {
    $("#n-mask-x").addEventListener("click", closeNotice);
    nmask.addEventListener("click", e => { if (e.target === nmask) closeNotice(); });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && !nmask.hidden) closeNotice(); });
    $$("[data-nview]", v).forEach(b => b.addEventListener("click", () => {
      const n = rows.find(x => String(x.id) === String(b.dataset.nview));
      if (!n) return;
      const lb = ({ admin: "系统管理员", supervisor: "督导中心", college: "二级学院" })[n.from_role] || n.from_role || "";
      ntitle.textContent = n.title || "公告";
      nbody.innerHTML = `
        <div class="small muted" style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:14px">
          <span>发布：${esc(n.from_name || lb)}${n.from_name === lb ? "" : `（${esc(lb)}）`}</span>
          <span>时间：${esc(n.created_at || "")}</span>
          <span>对象：${esc(audText(n))}</span>
          ${n.urgent ? '<span class="badge bad">加急</span>' : ""}
        </div>
        <div style="white-space:pre-wrap;line-height:2;font-size:14px;color:var(--ink-2)">${esc(n.body || "")}</div>`;
      nmask.hidden = false;
    }));
  }  if (audSel && scopeRow) {
    const sync = () => { scopeRow.style.display = audSel.value === "all" ? "none" : ""; };
    audSel.addEventListener("change", sync); sync();
  }
  const post = $("#n-post");
  if (post) post.addEventListener("click", async () => {
    const body = { title: $("#n-title").value.trim(), body: $("#n-body").value.trim(),
      audience: $("#n-aud").value, urgent: $("#n-urgent") && $("#n-urgent").checked ? 1 : 0,
      target_college: $("#n-target") ? $("#n-target").value : "" };
    if (!body.title || !body.body) return toast("标题与正文都要填", true);
    try {
      await api("/api/notices", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      toast("公告已发布");
      await loadNoticeBadge();
      await renderNotices(v);
    } catch (e) { toast(e.message, true); }
  });
  $$("[data-ndel]", v).forEach(b => b.addEventListener("click", async () => {
    if (!confirm("确认删除这条公告？")) return;
    try { await api(`/api/notices/${b.dataset.ndel}`, { method: "DELETE" }); toast("已删除");
      await loadNoticeBadge(); await renderNotices(v); }
    catch (e) { toast(e.message, true); }
  }));
}

/* ---------------------------------------------------------------- 制度文件 */
const RULE_LABELS = {
  judge: { min_chars: "有效字数下限", min_cats: "教学要素维度下限", dup_invalid: "整段相同判无效次数",
    min_score: "质量分下限", role_invalid: "教师口吻判无效" },
  quality: { len: "篇幅", cat: "要素维度", spec: "具体性", orig: "原创性", norm: "规范性" },
  informant: { coverage: "覆盖", rate: "有效率", quality: "质量", orig: "原创", constr: "建设性", norm: "规范" },
  college: { per_capita: "人均报送量", ontime: "按时提交率", batch: "突击填报", rate: "有效率",
    invalid: "无效率", dup: "模板重复率", zero: "零有效人数" },
};
const COLLEGE_TARGET_LABELS = { per_capita: "人均报送量（条）", ontime: "按时提交率", batch: "突击填报比例",
  rate: "有效率", invalid: "无效率", dup: "模板重复率" };

function kvTable(obj, labels, extra = "") {
  const ks = Object.keys(labels || {}).filter(k => k in obj)
    .concat(Object.keys(obj).filter(k => !(k in (labels || {}))));
  return `<table class="data"><thead><tr><th>项目</th><th class="num">执行值</th>${extra}</tr></thead><tbody>
    ${ks.map(k => { const v = obj[k]; return `<tr><td>${esc((labels || {})[k] || k)}</td><td class="num">${typeof v === "number" ? (Number.isInteger(v) ? v : v.toFixed(3)) : esc(String(v))}</td></tr>`; }).join("")}
  </tbody></table>`;
}

async function renderFiles(v) {
  const d = await api("/api/docs");
  const rows = d.rows || [];
  const can = d.can_upload;
  const badge = s => (s === "正式" ? "good" : (s === "送审稿" ? "plain" : "info"));
  v.innerHTML = `
  <div class="card">
    <div class="card-h" style="display:flex;align-items:center;justify-content:space-between;gap:12px">
      <div><h3>制度文件</h3><div class="desc">现行评定与考核依据，共 ${rows.length} 份</div></div>
      ${can ? `<button class="btn primary" id="doc-new">新建制度文件</button>` : ""}
    </div>
    <div class="card-pad">
      <div class="doc-list">
        ${rows.length ? rows.map(x => `
        <div class="doc-item">
          <div class="doc-main">
            <div class="doc-title">${esc(x.title)}</div>
            <div class="doc-sum">${esc(x.summary || "")}</div>
            <div class="doc-meta">
              <span class="badge ${badge(x.status)}">${esc(x.status)}</span>
              ${x.doc_no ? `<span>${esc(x.doc_no)}</span>` : ""}
              ${x.issued_at ? `<span>${esc(x.issued_at)} 施行</span>` : ""}
              ${x.updated_at ? `<span>更新于 ${esc(x.updated_at.slice(0, 10))}</span>` : ""}
            </div>
          </div>
          <div class="doc-act">
            ${x.has_file ? `<button class="btn sm primary" data-view="${x.key}" data-title="${esc(x.title)}">查看</button><a class="btn sm" href="${x.url}?dl=1">下载</a>` : `<span class="small muted">待上传</span>`}
            ${can ? `<button class="btn sm" data-up="${x.key}">上传文件</button>
              <button class="btn sm" data-edit="${x.key}">编辑</button>` : ""}
          </div>
        </div>`).join("") : `<div class="muted" style="padding:24px 0">暂未收录制度文件。系统管理员与督导中心可点右上角「新建制度文件」录入。</div>`}
      </div>
    </div>
  </div>
  <input type="file" id="doc-file" accept=".pdf,.docx,.doc" style="display:none">
  <div class="modal-mask" id="doc-mask" hidden>
    <div class="modal modal-lg">
      <div class="modal-h" style="display:flex;align-items:center;justify-content:space-between">
        <h3 id="doc-mask-title">制度文件</h3>
        <button class="btn sm" id="doc-mask-x">关闭</button>
      </div>
      <div class="modal-b doc-preview" id="doc-mask-body"></div>
    </div>
  </div>
  <div class="modal-mask" id="doc-new-mask" hidden>
    <div class="modal" style="max-width:760px">
      <div class="modal-h" style="display:flex;align-items:center;justify-content:space-between">
        <h3 id="doc-new-title">新建制度文件</h3>
        <button class="btn sm" id="doc-new-x">关闭</button>
      </div>
      <div class="modal-b" style="padding:16px 20px">
        <div class="grid g2">
          <div class="field"><label>文件标题 *</label><input class="input" id="dn-title" placeholder="如：学生信息员工作管理办法（试行）"></div>
          <div class="field"><label>文件编码（可空）</label><input class="input" id="dn-key" placeholder="英文小写，留空自动生成"></div>
        </div>
        <div class="field mt8"><label>内容摘要</label><input class="input" id="dn-summary" placeholder="一句话说明文件用途"></div>
        <div class="grid g3 mt8">
          <div class="field"><label>状态</label><select class="input" id="dn-status">
            <option>试行</option><option>正式</option><option>送审稿</option><option>废止</option></select></div>
          <div class="field"><label>文号（可空）</label><input class="input" id="dn-no" placeholder="如：泸职院教督〔2026〕3号"></div>
          <div class="field"><label>施行日期（可空）</label><input class="input" type="date" id="dn-issued"></div>
        </div>
        <div class="grid g2 mt8">
          <div class="field"><label>排序（数字小的在前）</label><input class="input" type="number" id="dn-sort" min="0" max="999" value="50"></div>
          <div class="field"><label>正文文件（Word / PDF，可稍后上传）</label><input class="input" type="file" id="dn-file" accept=".pdf,.docx,.doc"></div>
        </div>
        <div class="hint mt8">新建后立即出现在列表中，信息员、站长、学院账号均可查看与下载；正文可在保存时一并上传，也可先建条目后再「上传文件」。</div>
      </div>
      <div class="modal-f" style="display:flex;justify-content:space-between;gap:10px;padding:12px 20px;border-top:1px solid var(--line-soft)">
        <button class="btn ghost" id="doc-new-del" style="display:none">删除此文件</button>
        <div class="row" style="gap:8px"><button class="btn" id="doc-new-cancel">取消</button>
          <button class="btn primary" id="doc-new-save">保存</button></div>
      </div>
    </div>
  </div>`;

  const mask = $("#doc-mask"), maskBody = $("#doc-mask-body"), maskTitle = $("#doc-mask-title");
  const closeMask = () => { mask.hidden = true; maskBody.innerHTML = ""; };
  $("#doc-mask-x").addEventListener("click", closeMask);
  mask.addEventListener("click", e => { if (e.target === mask) closeMask(); });
  document.addEventListener("keydown", function onEsc(e) {
    if (e.key !== "Escape") return;
    if (!mask.hidden) closeMask();
    const nm = $("#doc-new-mask");
    if (nm && !nm.hidden) nm.hidden = true;
  });
  $$("[data-view]", v).forEach(b => b.addEventListener("click", async () => {
    maskTitle.textContent = b.dataset.title || "制度文件";
    maskBody.innerHTML = `<div class="muted" style="padding:26px">正在打开…</div>`;
    mask.hidden = false;
    try {
      const d = await api(`/api/docs/${b.dataset.view}/preview`);
      if (d.type === "pdf") {
        maskBody.innerHTML = `<iframe src="${d.url}#view=FitH" style="width:100%;height:74vh;border:0;display:block"></iframe>`;
      } else {
        maskBody.innerHTML = `<div class="doc-html">${d.html}</div>`;
      }
    } catch (e) {
      maskBody.innerHTML = `<div class="muted" style="padding:26px">${esc(e.message)}</div>`;
    }
  }));

  if (!can) return;

  /* 新建 / 编辑 */
  const newMask = $("#doc-new-mask");
  let editingKey = "";
  const openNew = (row) => {
    editingKey = row ? row.key : "";
    $("#doc-new-title").textContent = row ? "编辑制度文件" : "新建制度文件";
    $("#dn-title").value = row ? row.title : "";
    $("#dn-key").value = row ? row.key : "";
    $("#dn-key").disabled = !!row;
    $("#dn-summary").value = row ? (row.summary || "") : "";
    $("#dn-status").value = row ? (row.status || "试行") : "试行";
    $("#dn-no").value = row ? (row.doc_no || "") : "";
    $("#dn-issued").value = row ? (row.issued_at || "") : "";
    $("#dn-sort").value = row ? (row.sort ?? 50) : 50;
    $("#dn-file").value = "";
    $("#doc-new-del").style.display = row ? "" : "none";
    newMask.hidden = false;
  };
  const closeNew = () => { newMask.hidden = true; };
  $("#doc-new").addEventListener("click", () => openNew(null));
  $("#doc-new-x").addEventListener("click", closeNew);
  $("#doc-new-cancel").addEventListener("click", closeNew);
  newMask.addEventListener("click", e => { if (e.target === newMask) closeNew(); });
  $$("[data-edit]", v).forEach(b => b.addEventListener("click", () => {
    openNew(rows.find(x => x.key === b.dataset.edit));
  }));
  $("#doc-new-save").addEventListener("click", async () => {
    const title = ($("#dn-title").value || "").trim();
    if (!title) return toast("请填写文件标题", true);
    const btn = $("#doc-new-save");
    btn.disabled = true;
    try {
      if (editingKey) {
        await api(`/api/docs/${editingKey}`, { method: "PUT", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title, summary: $("#dn-summary").value.trim(), status: $("#dn-status").value,
            doc_no: $("#dn-no").value.trim(), issued_at: $("#dn-issued").value,
            sort: Number($("#dn-sort").value || 50) }) });
        toast("已保存");
      } else {
        const fd = new FormData();
        fd.append("title", title);
        fd.append("key", $("#dn-key").value.trim());
        fd.append("summary", $("#dn-summary").value.trim());
        fd.append("status", $("#dn-status").value);
        fd.append("doc_no", $("#dn-no").value.trim());
        fd.append("issued_at", $("#dn-issued").value);
        fd.append("sort", String(Number($("#dn-sort").value || 50)));
        const f = $("#dn-file").files[0];
        if (f) fd.append("file", f);
        await api("/api/docs", { method: "POST", body: fd });
        toast("制度文件已新建");
      }
      closeNew();
      renderFiles(v);
    } catch (e) { toast(e.message, true); }
    btn.disabled = false;
  });
  $("#doc-new-del").addEventListener("click", async () => {
    if (!editingKey) return;
    if (!confirm("删除该制度文件条目？正文文件会一并删除，且不可恢复。")) return;
    try {
      await api(`/api/docs/${editingKey}`, { method: "DELETE" });
      toast("已删除"); closeNew(); renderFiles(v);
    } catch (e) { toast(e.message, true); }
  });

  /* 上传正文 */
  const inp = $("#doc-file");
  let pendingKey = "";
  $$("[data-up]", v).forEach(b => b.addEventListener("click", () => {
    pendingKey = b.dataset.up; inp.value = ""; inp.click();
  }));
  inp.addEventListener("change", async () => {
    const f = inp.files[0];
    if (!f) return;
    const docNo = prompt("文号（可留空）", "");
    if (docNo === null) return;
    const issued = prompt("施行日期，如 2026-12-01（可留空）", "");
    if (issued === null) return;
    const fd = new FormData();
    fd.append("file", f);
    fd.append("status", "正式");
    fd.append("doc_no", docNo);
    fd.append("issued_at", issued);
    try {
      await api(`/api/docs/${pendingKey}/upload`, { method: "POST", body: fd });
      toast("正式版已上传");
      renderFiles(v);
    } catch (e) { toast(e.message, true); }
  });
}

/* ---------------------------------------------------------------- 优秀信息员奖状 */
const CERT_DEFAULT = {
  title: "优秀学生信息员", subtitle: "荣 誉 证 书", issuer: "泸州职业技术学院 · 教育督导中心",
  accent: "#8a1f1f", frame: "#1F4E79", title_size: 44, body_size: 14,
  border: "double", seal_text: "教育督导中心（盖章）", show_seal: 1, show_score: 1, date_text: "",
};

async function renderCerts(v) {
  if (!S.batch) return renderEmpty(v);
  await ensureSum();
  const g = (S.sum && S.sum.informants) || [];
  const best = g.filter(r => r.level === "优秀").slice().sort((a, b) => (b.score || 0) - (a.score || 0));
  const term = (S.sum && (S.sum.metrics.term || "")) || "";
  v.innerHTML = `
  <div class="card">
    <div class="card-h"><h3>奖状版式</h3><div class="desc">左侧预览就是打印效果：拖动文字块移动、拖右下角改宽度，右侧调字体/颜色/边框/印章；可存多套版式与预设</div></div>
    <div class="card-pad"><div id="cd-host"><div class="muted">正在载入版式…</div></div></div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>优秀学生信息员荣誉证书</h3><div class="desc">A4 一人一页，按所选版式生成后调起打印</div></div>
    <div class="card-pad">
      <div class="scope-note" style="margin-bottom:14px">当前批次：<b>${esc(term || "—")}</b>，优秀名额 ${int((S.sum.metrics || {}).quota_sum)} 名，实际评为优秀 ${best.length} 人。</div>
      ${best.length ? `
      <div class="row between" style="margin-bottom:8px">
        <label class="check"><input type="checkbox" id="c-all" checked> 全选</label>
        <span class="small muted">不勾选则打印全部优秀人员</span>
      </div>
      <div class="table-wrap" style="max-height:420px;overflow:auto"><table class="data">
        <thead><tr><th style="width:44px" class="center">选择</th><th>姓名</th><th>学号</th><th>学院</th><th class="num">综合得分</th></tr></thead>
        <tbody>${best.map(r => `<tr>
          <td class="center"><input type="checkbox" class="c-pick" data-sid="${esc(r.sid)}" checked></td>
          <td class="cell-strong">${esc(r.name)}</td><td class="small">${esc(r.sid)}</td>
          <td class="small">${esc(r.college)}</td><td class="num">${num(r.score)}</td></tr>`).join("")}</tbody>
      </table></div>
      <div class="row mt18"><button class="btn primary" id="c-print">按所选版式打印</button>
        <span class="small muted">一人一页，纸张选 A4、横向、边距选“无”，背景图形需勾选可打印</span></div>`
      : `<div class="muted" style="padding:20px 0">当前范围内没有评为优秀的信息员，请先在「信息员考核」核对名额与得分。</div>`}
    </div>
  </div>`;

  const all = $("#c-all");
  if (all) all.addEventListener("change", () => $$(".c-pick", v).forEach(x => x.checked = all.checked));
  const btn = $("#c-print");
  if (btn) btn.addEventListener("click", () => {
    const sids = $$(".c-pick", v).filter(x => x.checked).map(x => x.dataset.sid);
    const sid = $("#cd-style");
    const q = scopeQuery();
    const url = `/api/certificates?batch=${S.batch || 0}${sids.length ? "&sids=" + encodeURIComponent(sids.join(",")) : ""}${sid ? "&style=" + encodeURIComponent(sid.value) : ""}${q && q.startsWith("?scope") ? "&" + q.slice(1) : q ? "&" + q.slice(1) : ""}`;
    const w = window.open(url, "_blank");
    if (!w) toast("浏览器拦截了弹出窗口，请允许后重试", true);
  });

  if (window.renderCertDesigner) await window.renderCertDesigner($("#cd-host"), { batch: S.batch }).catch(() => {});
}

/* ---------------------------------------------------------------- 问答 */
const SUGGESTIONS = [
  "本期整体有效率如何？哪些学院偏低？",
  "无效反馈的主要原因是什么？",
  "优秀信息员的候选名单和名额怎么定？",
  "学院考核得分怎么算？本期谁靠后？",
  "英语、体育等合班课怎么判重复？",
  "下阶段整改应该抓哪几件事？",
];
async function renderChat(v) {
  v.innerHTML = `
  <div class="grid" style="grid-template-columns:minmax(0,1fr) 300px;gap:18px;align-items:start">
    <div class="card chat">
      <div class="card-h"><h3>数据问答</h3><div class="desc" id="chat-engine">本期数据与制度口径</div></div>
      <div class="chat-body" id="chat-body"></div>
      <div class="chat-input">
        <div class="chips" id="sugs">${SUGGESTIONS.map(s => `<button class="chip">${esc(s)}</button>`).join("")}</div>
        <div class="box"><textarea id="q" rows="1" placeholder="输入问题，回车发送（Shift+Enter 换行）"></textarea>
          <button class="btn primary" id="send">发送</button></div>
        <div class="small muted mt8">依据：本期数据、制度条款与当前规则参数。</div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>本期数据摘要</h3></div>
      <div class="card-pad small" style="line-height:1.95">
        <div class="row between"><span class="muted">记录 / 有效</span><b>${int(S.sum.metrics.records)} / ${int(S.sum.metrics.valid)}</b></div>
        <div class="row between mt8"><span class="muted">有效率</span><b>${pct(S.sum.metrics.rate)}</b></div>
        <div class="row between mt8"><span class="muted">参与评教 / 学院</span><b>${int(S.sum.metrics.informants)} 人 / ${S.sum.metrics.colleges} 院</b></div>
        <div class="row between mt8"><span class="muted">在册信息员</span><b>${int((S.sum.informant_stats || {}).active || S.sum.metrics.informants)} 人</b></div>
        <div class="row between mt8"><span class="muted">零有效信息员</span><b>${int(S.sum.metrics.zero_persons)} 人</b></div>
        <div class="row between mt8"><span class="muted">早于上课提交</span><b>${pct(S.sum.metrics.early_rate)}</b></div>
        <div class="divider"></div>
        <div class="muted">可查询</div>
        <div class="mt8">· 有效率、无效原因、学院与信息员排名<br>· 判定标准、评优指标、考核扣分<br>· 整改重点与材料准备</div>
      </div>
    </div>
  </div>`;

  const body = $("#chat-body");
  async function loadHistory() {
    if (S.chat.loaded) return;
    const h = await api(`/api/chat/${S.batch || 0}/history`);
    if (!h.rows.length) {
      body.innerHTML = `<div class="msg"><div class="avatar">答</div><div class="bubble">可查询本期有效率、无效原因、学院与信息员排名，以及判定和考核口径。</div></div>`;
    } else {
      body.innerHTML = h.rows.map(renderMsg).join("");
      body.scrollTop = body.scrollHeight;
    }
    S.chat.loaded = true;
  }
  await loadHistory();
  $$("#sugs .chip").forEach(c => c.addEventListener("click", () => { $("#q").value = c.textContent; send(); }));
  $("#send").addEventListener("click", send);
  $("#q").addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  });
  $("#q").addEventListener("input", e => { e.target.style.height = "auto"; e.target.style.height = Math.min(120, e.target.scrollHeight) + "px"; });

  async function send() {
    const q = $("#q").value.trim();
    if (!q || S.chat.sending) return;
    S.chat.sending = true; $("#send").disabled = true; $("#q").value = "";
    body.insertAdjacentHTML("beforeend", `<div class="msg user"><div class="avatar">我</div><div class="bubble">${esc(q)}</div></div>`);
    body.insertAdjacentHTML("beforeend", `<div class="msg" id="thinking"><div class="avatar">答</div><div class="bubble muted">正在检索本期数据…</div></div>`);
    body.scrollTop = body.scrollHeight;
    try {
      const r = await api("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ batch_id: S.batch || 0, question: q }),
      });
      $("#thinking")?.remove();
      body.insertAdjacentHTML("beforeend", renderMsg({ role: "assistant", content: r.answer, sources: r.sources, engine: r.engine, notice: r.notice }));
      $("#chat-engine").textContent = r.engine?.startsWith("ai") ? "外部接口作答 · " + r.engine.slice(3) : "本地规则问答";
      body.scrollTop = body.scrollHeight;
    } catch (e) {
      $("#thinking")?.remove();
      toast(e.message, true);
    } finally {
      S.chat.sending = false; $("#send").disabled = false;
    }
  }
}
function renderMsg(m) {
  if (m.role === "user") return `<div class="msg user"><div class="avatar">我</div><div class="bubble">${esc(m.content)}</div></div>`;
  const src = (m.sources || []).map(s => s === "本期数据" ? `<span class="badge plain">本期数据</span>` : `<span class="badge info">制度条款 ${esc(s.replace("kb-", ""))}</span>`).join("");
  return `<div class="msg"><div class="avatar">答</div><div style="min-width:0"><div class="bubble">${esc(m.content)}</div>
    <div class="meta">${src}${m.notice ? `<span class="muted">${esc(m.notice)}</span>` : ""}<span class="muted">${esc(m.at || "刚刚")}</span></div></div></div>`;
}

/* ---------------------------------------------------------------- 设置 */
async function renderSettings(v) {
  const st = await api("/api/state");
  const s = st.settings, ai = s.ai || {}, ui = s.ui || {};
  v.innerHTML = `
  <div class="settings-grid">
    <div>
      <div class="card">
        <div class="card-h"><h3>问答接口（可选）</h3><div class="desc">兼容 OpenAI 格式</div></div>
        <div class="card-pad">
          <div class="field"><label>接口地址</label>
            <input class="input" id="s-base" value="${esc(ai.base_url || "")}" placeholder="https://api.openai.com/v1"></div>
          <div class="field"><label>API Key</label>
            <input class="input" id="s-key" type="password" value="${esc(ai.api_key || "")}" placeholder="留空则使用本地口径问答"></div>
          <div class="grid g2">
            <div class="field"><label>模型名称</label><input class="input" id="s-model" value="${esc(ai.model || "gpt-4o-mini")}"></div>
            <div class="field"><label>温度</label><input class="input" id="s-temp" type="number" step="0.1" min="0" max="1" value="${ai.temperature ?? 0.2}"></div>
          </div>
          <div class="row mt12"><button class="btn" id="s-test">测试连接</button>
            <span class="small muted" id="s-test-msg">未测试</span></div>
          <div class="row mt12" style="gap:10px;align-items:center">
            <button class="btn sm" id="s-balance">查询余额</button>
            <span class="small" id="s-balance-msg">—</span></div>
          <div class="hint">兼容 OpenAI 格式接口。Key 仅保存在本机 config.json；余额查询支持 DeepSeek（返回金额，不回显 Key）。</div>
        </div>
      </div>

      <div class="card mt18">
        <div class="card-h"><h3>展示与版权说明</h3><div class="desc">用于页面标题、登录页与页脚</div></div>
        <div class="card-pad">
          <div class="field"><label>系统名称</label><input class="input" id="u-system" value="${esc(ui.system_name || "")}"></div>
          <div class="field"><label>单位名称</label><input class="input" id="u-org" value="${esc(ui.org_name || "")}"></div>
          <div class="field"><label>版权说明（页脚）</label>
            <input class="input" id="u-copyright" value="${esc(ui.copyright || "")}" placeholder="如：© 2026 泸州职业技术学院 教育督导中心　版权所有"></div>
          <div class="field"><label>备案号</label>
            <input class="input" id="u-icp" value="${esc(ui.icp || "")}" placeholder="如：蜀ICP备2026XXXXXX号；未获批可先留空，获批后填入"></div>
          <div class="field"><label>技术支持（页脚）</label>
            <input class="input" id="u-tech" value="${esc(ui.tech || "")}" placeholder="技术支持：四川梵卓文化传媒有限责任公司　技术员：唐皓渝"></div>
          <div class="field"><label>登录页公告</label>
            <textarea class="input" id="u-notice" rows="3" placeholder="留空则不显示。可写使用说明、值班电话等。">${esc(ui.notice || "")}</textarea></div>
          <div class="hint">保存后刷新页面生效；空值表示不显示。判定阈值、优秀比例、考核分值在「规则配置」页调整。</div>
        </div>
      </div>
    </div>

    <div>
      <div class="card">
        <div class="card-h"><h3>保存</h3></div>
        <div class="card-pad">
          <button class="btn primary" id="s-save" style="width:100%">保存设置</button>
          <div class="hint mt12">保存后生效。判定与考核参数在「规则配置」调整。</div>
          <div class="divider"></div>
          <div class="small muted">当前问答模式</div>
          <div class="mt8"><span class="badge ${ai.configured ? "ok" : "plain"}">${ai.configured ? "外部接口已启用" : "本地口径问答"}</span></div>
        </div>
      </div>
      <div class="card mt18">
        <div class="card-h"><h3>数据与隐私</h3></div>
        <div class="card-pad small muted" style="line-height:1.9">
          所有数据保存在本机 <span style="font-family:var(--mono)">data/</span> 目录，不上传云端。<br>
          接入外部接口时，仅发送数据摘要、制度条款与问题，不发送姓名、学号。<br>
          <span style="font-family:var(--mono)">config.json</span> 已加入 .gitignore。
        </div>
      </div>
      <div class="card mt18">
        <div class="card-h"><h3>关于</h3></div>
        <div class="card-pad small muted" style="line-height:1.9">
          教育督导中心信息员评教分析平台（本地版）<br>
          数据口径依据《学生信息员随堂评教反馈有效性判定办法（试行）》《优秀学生信息员评定办法（试行）》《二级学院学生信息员管理考核标准（试行）》。
        </div>
      </div>
    </div>
  </div>`;

  $("#s-test").addEventListener("click", async () => {
    const payload = { ai: { base_url: $("#s-base").value.trim(), api_key: $("#s-key").value.trim(), model: $("#s-model").value.trim() } };
    $("#s-test-msg").textContent = "测试中…";
    try {
      const r = await api("/api/settings/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      $("#s-test-msg").textContent = r.message;
      toast(r.ok ? "接口连通" : r.message, !r.ok);
    } catch (e) { $("#s-test-msg").textContent = e.message; toast(e.message, true); }
  });
  $("#s-balance").addEventListener("click", async () => {
    const box = $("#s-balance-msg");
    box.textContent = "查询中…"; box.style.color = "";
    try {
      const r = await api("/api/settings/balance");
      if (!r.ok) { box.textContent = r.message || "查询失败"; box.style.color = "#b9554a"; return; }
      const infos = r.balance_infos || [];
      const sym = (cur) => cur === "CNY" ? "¥" : (cur === "USD" ? "$" : cur + " ");
      box.innerHTML = `<b style="color:var(--navy)">可用余额 ${infos.map(i => sym(i.currency) + Number(i.total_balance).toFixed(2)).join(" / ")}</b>`
        + (infos.length ? `<span class="muted">（${infos.map(i => `充值 ${sym(i.currency)}${Number(i.topped_up_balance).toFixed(2)} · 赠送 ${sym(i.currency)}${Number(i.granted_balance).toFixed(2)}`).join("；")}）</span>` : "")
        + (r.is_available === false ? ' <span class="badge bad">余额不足</span>' : " ");
    } catch (e) { box.textContent = e.message; box.style.color = "#b9554a"; }
  });
  $("#s-save").addEventListener("click", async () => {
    const payload = {
      ai: { base_url: $("#s-base").value.trim(), api_key: $("#s-key").value.trim(), model: $("#s-model").value.trim(), temperature: Number($("#s-temp").value || 0.2) },
      ui: { org_name: $("#u-org").value.trim(), system_name: $("#u-system").value.trim(),
            copyright: $("#u-copyright").value.trim(), notice: $("#u-notice").value.trim(),
            icp: $("#u-icp").value.trim(), tech: $("#u-tech").value.trim() },
    };
    try {
      const r = await api("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      toast("设置已保存"); S.state.settings = r.settings;
    } catch (e) { toast(e.message, true); }
  });
}


/* ---------------------------------------------------------------- 规则配置 */
const RULE_SECTIONS = [
  {
    title: "一、有效 / 无效判定", desc: "低于门槛即判无效",
    items: [
      { p: "judge.min_chars", l: "有效字数下限（字）", kind: "num", min: 3, max: 100, hint: "不含标点空格；建议 15" },
      { p: "judge.min_cats", l: "教学要素维度下限（类）", kind: "num", min: 0, max: 5, hint: "0=不要求；1=至少命中 1 类（现行）" },
      { p: "judge.dup_invalid", l: "整段相同判无效次数", kind: "num", min: 2, max: 20, hint: "与他人逐字相同达该次数即无效，现行 3 次" },
      { p: "judge.min_score", l: "质量分下限（分）", kind: "num", min: 0, max: 100, hint: "低于该分判无效，现行 45" },
      { p: "judge.role_invalid", l: "教师口吻直接判无效", kind: "bool", hint: "命中“我的教学/我后续需”等表述" },
    ],
  },
  {
    title: "二、单条反馈质量分", desc: "合计建议 100，按比例缩放",
    items: [
      { p: "quality.weights.len", l: "篇幅（分）", kind: "num", step: 1 },
      { p: "quality.weights.cat", l: "要素维度（分）", kind: "num", step: 1 },
      { p: "quality.weights.spec", l: "具体性（分）", kind: "num", step: 1 },
      { p: "quality.weights.orig", l: "原创性（分）", kind: "num", step: 1 },
      { p: "quality.weights.norm", l: "规范性（分）", kind: "num", step: 1 },
      { p: "quality.grade.A", l: "A 级分数线", kind: "num", step: 1, hint: "≥该分为优质" },
      { p: "quality.grade.B", l: "B 级分数线", kind: "num", step: 1 },
      { p: "quality.grade.C", l: "C 级分数线", kind: "num", step: 1, hint: "低于 C 为无效" },
      { p: "quality.len_brackets", l: "篇幅分档（字数:得分）", kind: "pairs", wide: true, hint: "如 8:0, 15:6, 25:11, 40:16, 60:19, 10000:20" },
      { p: "quality.cat_points", l: "要素维度得分（0—5 类）", kind: "list", wide: true, hint: "逗号分隔，依次对应命中 0/1/2/3/4/5 类" },
      { p: "quality.spec_points.course", l: "点出课程名（分）", kind: "num" },
      { p: "quality.spec_points.detail", l: "具体细节（分）", kind: "num" },
      { p: "quality.spec_points.concrete", l: "含数字/实例（分）", kind: "num" },
      { p: "quality.spec_points.long", l: "长文本（分）", kind: "num" },
      { p: "quality.orig.dup_soft", l: "轻度重复原创分", kind: "num", hint: "与他人相同 2 次时取该分" },
      { p: "quality.orig.tpl_high", l: "高模板句占比分", kind: "num" },
      { p: "quality.orig.tpl_mid", l: "中模板句占比分", kind: "num" },
      { p: "quality.orig.self_dup_penalty", l: "同课程自重复扣分", kind: "num" },
      { p: "quality.norm.trunc_penalty", l: "语句未完成扣分", kind: "num" },
      { p: "quality.norm.long_text", l: "“长文本”起算字数", kind: "num" },
    ],
  },
  {
    title: "三、信息员评优", desc: "六维合计 100；名额＝学院人数×比例",
    items: [
      { p: "informant.weights.coverage", l: "数量覆盖（分）", kind: "num" },
      { p: "informant.weights.rate", l: "有效性（分）", kind: "num" },
      { p: "informant.weights.quality", l: "内容质量（分）", kind: "num" },
      { p: "informant.weights.orig", l: "原创性（分）", kind: "num" },
      { p: "informant.weights.constr", l: "建设性（分）", kind: "num" },
      { p: "informant.weights.norm", l: "规范性（分）", kind: "num" },
      { p: "informant.excellent.score", l: "优秀：综合得分≥", kind: "num", min: 0, max: 100 },
      { p: "informant.excellent.rate", l: "优秀：有效率≥（%）", kind: "num", min: 0, max: 100 },
      { p: "informant.excellent.valid", l: "优秀：有效条数≥", kind: "num", min: 0 },
      { p: "informant.good", l: "良好分数线", kind: "num", min: 0, max: 100 },
      { p: "informant.pass", l: "合格分数线", kind: "num", min: 0, max: 100 },
      { p: "informant.fail_rate", l: "不合格：有效率＜（%）", kind: "num", min: 0, max: 100 },
      { p: "informant.quota_rate", l: "优秀名额比例（%）", kind: "pct", min: 1, max: 50, hint: "每学年由督导中心发文确定，现行按 15% 示例" },
      { p: "informant.min_per_college", l: "每院保底获奖人数", kind: "num", min: 0, max: 20, step: 1, hint: "本院校内排名前 N 且达良好线即按优秀计，0=不保底" },
      { p: "informant.coverage_points.valid", l: "有效条数分档", kind: "list", wide: true, hint: "对应 1/3/6/10/15/20 条，如 1,3,5,7,9,10" },
      { p: "informant.coverage_points.course", l: "课程门数分档", kind: "list", wide: true, hint: "对应 1/2/4/6/8 门，如 1,2,4,5,6" },
      { p: "informant.coverage_points.week", l: "覆盖周次分档", kind: "list", wide: true, hint: "对应 1/4/7/10 周，如 1,2,3,4" },
    ],
  },
  {
    title: "四、学院考核", desc: "可核验＋暂缓＋台账＋加分；按分值占比映射",
    items: [
      { p: "college.weights.per_capita", l: "2.1 人均有效（分）", kind: "num" },
      { p: "college.weights.ontime", l: "2.2 按时提交（分）", kind: "num" },
      { p: "college.weights.batch", l: "2.3 集中突击（分）", kind: "num" },
      { p: "college.weights.rate", l: "3.1 有效率（分）", kind: "num" },
      { p: "college.weights.invalid", l: "3.2 无效占比（分）", kind: "num" },
      { p: "college.weights.dup", l: "3.3 模板重复（分）", kind: "num" },
      { p: "college.weights.zero", l: "3.4 零有效（分）", kind: "num" },
      { p: "college.targets.per_capita", l: "2.1 目标：人均有效（条）", kind: "num", step: 1, hint: "达标得满分，每少 1 条按容差扣分" },
      { p: "college.targets.ontime", l: "2.2 目标：7日内提交率（%）", kind: "pct" },
      { p: "college.targets.batch", l: "2.3 目标：突击占比≤（%）", kind: "pct" },
      { p: "college.targets.rate", l: "3.1 目标：有效率≥（%）", kind: "pct" },
      { p: "college.targets.invalid", l: "3.2 目标：无效占比≤（%）", kind: "pct" },
      { p: "college.targets.dup", l: "3.3 目标：重复率≤（%）", kind: "pct" },
      { p: "college.tolerances.per_capita", l: "2.1 容差（条）", kind: "num", hint: "差满该值扣完该项" },
      { p: "college.tolerances.ontime", l: "2.2 容差（百分点）", kind: "pct" },
      { p: "college.tolerances.batch", l: "2.3 容差（百分点）", kind: "pct" },
      { p: "college.tolerances.rate", l: "3.1 容差（百分点）", kind: "pct" },
      { p: "college.tolerances.invalid", l: "3.2 容差（百分点）", kind: "pct" },
      { p: "college.tolerances.dup", l: "3.3 容差（百分点）", kind: "pct" },
      { p: "college.zero_points", l: "3.4 零有效扣分（0人/1人/每增1人）", kind: "list", wide: true, hint: "如 4,2,1" },
      { p: "college.suspended.equip", l: "1.1 配备率（暂缓，分）", kind: "num" },
      { p: "college.suspended.reply", l: "4.1 回复率（暂缓，分）", kind: "num" },
      { p: "college.ledger.roster", l: "台账：名册（分）", kind: "num" },
      { p: "college.ledger.training", l: "台账：培训（分）", kind: "num" },
      { p: "college.ledger.closing", l: "台账：学期收口（分）", kind: "num" },
      { p: "college.ledger.apply", l: "台账：结果运用（分）", kind: "num" },
      { p: "college.bonus", l: "加分上限（分）", kind: "num" },
      { p: "college.grade.excellent", l: "等次：优秀≥", kind: "num" },
      { p: "college.grade.good", l: "等次：良好≥", kind: "num" },
      { p: "college.grade.pass", l: "等次：合格≥", kind: "num" },
      { p: "college.grade.basic", l: "等次：基本合格≥", kind: "num" },
    ],
  },
];

function rgGet(o, path) {
  return path.split(".").reduce((a, k) => (a == null ? a : a[k]), o);
}
function rgSet(o, path, val) {
  const ks = path.split("."), last = ks.pop();
  let t = o;
  ks.forEach(k => { if (t[k] == null || typeof t[k] !== "object") t[k] = {}; t = t[k]; });
  t[last] = val;
}
function rfId(p) { return "rf-" + p.replace(/\./g, "-"); }
function rfField(f, rules) {
  const v = rgGet(rules, f.p), id = rfId(f.p);
  let inner = "";
  if (f.kind === "bool") {
    inner = `<label class="check"><input type="checkbox" id="${id}" ${v ? "checked" : ""}> 启用</label>`;
  } else if (f.kind === "pairs") {
    inner = `<input class="input" id="${id}" value="${esc((v || []).map(p => p[0] + ":" + p[1]).join(", "))}">`;
  } else if (f.kind === "list") {
    inner = `<input class="input" id="${id}" value="${esc((v || []).join(", "))}">`;
  } else if (f.kind === "pct") {
    inner = `<input class="input" id="${id}" type="number" step="1" value="${Number((v * 100).toFixed(2))}">`;
  } else {
    inner = `<input class="input" id="${id}" type="number" step="${f.step || 0.1}" ${f.min != null ? `min="${f.min}"` : ""} ${f.max != null ? `max="${f.max}"` : ""} value="${esc(v)}">`;
  }
  return `<div class="field ${f.wide ? "wide" : ""}"><label>${esc(f.l)}</label>${inner}${f.hint ? `<div class="hint">${esc(f.hint)}</div>` : ""}</div>`;
}
function rfRead(f, rules) {
  const el = $("#" + rfId(f.p));
  if (!el) return;
  if (f.kind === "bool") return rgSet(rules, f.p, el.checked);
  if (f.kind === "pairs") {
    const pairs = el.value.split(",").map(x => x.trim()).filter(Boolean).map(x => {
      const [a, b] = x.split(":").map(t => Number(t.trim()));
      return [a, b];
    }).filter(p => p.length === 2 && !Number.isNaN(p[0]) && !Number.isNaN(p[1]));
    return rgSet(rules, f.p, pairs);
  }
  if (f.kind === "list") {
    return rgSet(rules, f.p, el.value.split(",").map(x => Number(x.trim())).filter(x => !Number.isNaN(x)));
  }
  const n = Number(el.value);
  if (Number.isNaN(n)) return;
  rgSet(rules, f.p, f.kind === "pct" ? n / 100 : n);
}

async function renderRules(v) {
  const data = await api("/api/rules");
  S.rules = data.rules;
  const rules = data.rules, map = data.college_map || {};
  v.innerHTML = `
  <div class="settings-grid">
    <div>
      ${RULE_SECTIONS.map((sec, i) => `
      <div class="card mt18">
        <div class="card-h"><h3>${esc(sec.title)}</h3><div class="desc">${esc(sec.desc)}</div></div>
        <div class="card-pad">
          <div class="grid g2">${sec.items.map(f => rfField(f, rules)).join("")}</div>
        </div>
      </div>`).join("")}
      ${(() => {
        return `<div class="card mt18">
        <div class="card-h"><h3>五、评教表单选项</h3><div class="desc">已移至独立页面，便于查找</div></div>
        <div class="card-pad">
          <div class="row between" style="gap:16px;flex-wrap:wrap">
            <div class="small" style="flex:1;min-width:240px">信息员、站长填报时的节次、周次、地点候选与学期起始日，现统一在「填报选项」页维护，本页只管判定与考核参数。</div>
            <a class="btn primary" href="#formopts">前往填报选项</a>
          </div>
        </div>
      </div>`;
      })()}
    </div>

    <div>
      <div class="card">
        <div class="card-h"><h3>保存与应用</h3></div>
        <div class="card-pad">
          <label class="check" style="margin-bottom:12px"><input type="checkbox" id="r-recalc" checked> 保存后按新规则重算全部已导入批次</label>
          <button class="btn primary" id="r-save" style="width:100%">保存并应用</button>
          <div class="row mt12" style="gap:8px">
            <button class="btn sm" id="r-export">导出规则 JSON</button>
            <button class="btn sm" id="r-import">导入 JSON</button>
            <button class="btn sm ghost" id="r-reset">恢复默认</button>
          </div>
          <div class="row mt8" style="gap:8px">
            <button class="btn sm primary" id="r-parse" style="width:100%">导入制度文件，自动识别参数</button>
          </div>
          <div class="hint mt8">上传修订后的制度文件（Word / PDF / Excel / 文本），自动读取其中的数值参数，识别结果核对后再保存，避免逐项手工修改。</div>
          <input type="file" id="r-file" accept=".json,application/json" style="display:none">
          <input type="file" id="r-parse-file" accept=".docx,.pdf,.xlsx,.xlsm,.csv,.txt,.md" style="display:none">
          <div class="modal-mask" id="rp-mask" hidden>
            <div class="modal" style="max-width:720px">
              <div class="modal-h" style="display:flex;align-items:center;justify-content:space-between">
                <h3>识别结果</h3>
                <button class="btn sm" id="rp-x">关闭</button>
              </div>
              <div class="modal-b" id="rp-body" style="max-height:66vh;overflow:auto"></div>
              <div class="modal-f" style="display:flex;justify-content:flex-end;gap:8px;padding:12px 18px;border-top:1px solid var(--line-soft)">
                <button class="btn sm" id="rp-cancel">取消</button>
                <button class="btn sm primary" id="rp-apply">填入表单</button>
              </div>
            </div>
          </div>
          <div id="r-msg" class="hint mt12">保存后写入本机 config.json。</div>
          <div class="divider"></div>
          <div class="small muted">快速核对</div>
          <div class="hint" id="r-preview"></div>
        </div>
      </div>
      <div class="card mt18">
        <div class="card-h"><h3>当前口径摘要</h3></div>
        <div class="card-pad small" style="line-height:1.95" id="r-summary"></div>
      </div>
    </div>
  </div>`;

  const refreshPreview = () => {
    const r = {};
    RULE_SECTIONS.forEach(sec => sec.items.forEach(f => rfRead(f, r)));
    const merged = deepMerge(JSON.parse(JSON.stringify(rules)), r);
    const wq = merged.quality.weights, wi = merged.informant.weights, wc = merged.college.weights;
    $("#r-preview").innerHTML =
      `质量分权重合计 <b>${Object.values(wq).reduce((a, b) => a + Number(b), 0)}</b>；` +
      `信息员六维合计 <b>${Object.values(wi).reduce((a, b) => a + Number(b), 0)}</b>；` +
      `学院可核验合计 <b>${Object.values(wc).reduce((a, b) => a + Number(b), 0)}</b>；` +
      `总分 <b>${Object.values(wc).reduce((a, b) => a + Number(b), 0) + Number(merged.college.suspended.equip) + Number(merged.college.suspended.reply) + Object.values(merged.college.ledger).reduce((a, b) => a + Number(b), 0)}</b>（不含加分）。`;
  };
  const deepMerge = (a, b) => {
    const out = JSON.parse(JSON.stringify(a));
    Object.keys(b || {}).forEach(k => {
      if (b[k] && typeof b[k] === "object" && !Array.isArray(b[k])) out[k] = deepMerge(out[k] || {}, b[k]);
      else out[k] = b[k];
    });
    return out;
  };
  const collect = () => {
    const patch = {};
    RULE_SECTIONS.forEach(sec => sec.items.forEach(f => rfRead(f, patch)));
    return deepMerge(rules, patch);
  };
  $$("#view input").forEach(el => el.addEventListener("change", refreshPreview));
  refreshPreview();

  const fmSave = $("#fm-save");
  if (fmSave) fmSave.addEventListener("click", async () => {
    const lines = (id) => ($("#" + id).value || "").split(/\r?\n/).map(x => x.trim()).filter(Boolean);
    const form = {
      periods: lines("fm-periods"),
      weeks: Math.max(1, Math.min(30, Number($("#fm-weeks").value || 20))),
      term_start: $("#fm-start").value,
      allow_free: $("#fm-free").checked,
      places: lines("fm-places"),
    };
    if (!form.periods.length) return toast("节次选项至少保留一行", true);
    fmSave.disabled = true; const old = fmSave.textContent; fmSave.textContent = "保存中…";
    try {
      await api("/api/form-options", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ form }) });
      S.state = await api("/api/state");
      $("#fm-msg").textContent = "已保存，信息员、站长下次打开填报页即生效";
      toast("评教表单选项已保存");
    } catch (e) { toast(e.message, true); }
    fmSave.disabled = false; fmSave.textContent = old;
  });

  $("#r-save").addEventListener("click", async () => {
    const next = collect();
    const btn = $("#r-save"); btn.disabled = true; btn.textContent = "保存中…";
    try {
      const r = await api("/api/rules", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rules: next, recalc: $("#r-recalc").checked }),
      });
      const rec = r.recalc || {};
      const warn = (r.warnings || []).length ? `；提示：${r.warnings.join("；")}` : "";
      $("#r-msg").innerHTML = `已保存。${rec.ok != null ? `重算成功 ${rec.ok} 个批次${(rec.failed || []).length ? `，失败 ${rec.failed.length} 个` : ""}` : "未重算历史批次"}${esc(warn)}`;
      toast(`规则已保存${rec.ok != null ? `，重算 ${rec.ok} 个批次` : ""}`);
      S.state = await api("/api/state");
      if (S.batch || S.scope.mode !== "batch") await loadSummary();
      renderBatchSelect();
    } catch (e) { toast(e.message, true); $("#r-msg").textContent = e.message; }
    btn.disabled = false; btn.textContent = "保存并应用";
  });

  $("#r-reset").addEventListener("click", async () => {
    if (!confirm("恢复为三份试行制度的默认参数？已导入批次需要重新计算才会变化。")) return;
    try {
      await api("/api/rules/reset", { method: "POST" });
      toast("已恢复默认参数");
      if ($("#r-recalc") && $("#r-recalc").checked) {
        const rc = await api("/api/recalc", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        toast(`已恢复默认并重算 ${rc.ok} 个批次`);
      }
      S.state = await api("/api/state");
      if (S.batch || S.scope.mode !== "batch") await loadSummary();
      await renderRules(v);
    } catch (e) { toast(e.message, true); }
  });

  $("#r-export").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(collect(), null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "rules-config.json"; a.click();
    URL.revokeObjectURL(a.href); toast("已导出 rules-config.json");
  });

  /* 制度文件自动识别参数 */
  let rpFound = [];
  const rpMask = $("#rp-mask"), rpBody = $("#rp-body");
  const rpClose = () => { rpMask.hidden = true; };
  $("#rp-x").addEventListener("click", rpClose);
  $("#rp-cancel").addEventListener("click", rpClose);
  rpMask.addEventListener("click", e => { if (e.target === rpMask) rpClose(); });
  $("#r-parse").addEventListener("click", () => { const f = $("#r-parse-file"); f.value = ""; f.click(); });
  $("#r-parse-file").addEventListener("change", async e => {
    const f = e.target.files[0]; if (!f) return;
    const btn = $("#r-parse"), old = btn.textContent;
    btn.disabled = true; btn.textContent = "识别中…";
    try {
      const fd = new FormData(); fd.append("file", f);
      const d = await api("/api/rules/parse", { method: "POST", body: fd });
      rpFound = d.found || [];
      if (!rpFound.length) {
        rpBody.innerHTML = `<div class="muted" style="padding:18px 4px">未识别到可对应的参数（共读取 ${int(d.chars)} 字）。请确认文件是否为制度正文，或直接在页面手工调整。</div>`;
      } else {
        rpBody.innerHTML = `<div class="hint" style="margin-bottom:10px">《${esc(f.name)}》共读取 ${int(d.chars)} 字，识别到 ${rpFound.length} 项，核对后填入表单：</div>
        <table class="tbl"><thead><tr><th style="width:30px"><input type="checkbox" id="rp-all" checked></th>
          <th>参数</th><th style="width:86px">识别值</th><th>原文依据</th></tr></thead><tbody>
        ${rpFound.map((x, i) => `<tr>
          <td><input type="checkbox" class="rp-ck" data-i="${i}" checked></td>
          <td>${esc(x.label)}</td>
          <td><b>${esc(x.kind === "pct" ? x.value + "%" : x.value)}</b></td>
          <td class="small muted">…${esc(x.evidence)}…</td></tr>`).join("")}
        </tbody></table>`;
        $("#rp-all").addEventListener("change", ev => $$(".rp-ck").forEach(c => { c.checked = ev.target.checked; }));
      }
      rpMask.hidden = false;
    } catch (err) { toast(err.message, true); }
    btn.disabled = false; btn.textContent = old;
  });
  $("#rp-apply").addEventListener("click", () => {
    if (!rpFound.length) return rpClose();
    let n = 0;
    $$(".rp-ck").forEach(ck => {
      if (!ck.checked) return;
      const x = rpFound[Number(ck.dataset.i)];
      const el = $("#" + rfId(x.path));
      if (!el) return;
      el.value = x.value;
      n++;
      el.style.borderColor = "#2c6fa8"; el.style.background = "#f2f8ff";
      setTimeout(() => { el.style.borderColor = ""; el.style.background = ""; }, 2600);
    });
    refreshPreview(); rpClose();
    toast(`已填入 ${n} 项，核对无误后点击「保存并应用」`);
  });

  $("#r-import").addEventListener("click", () => $("#r-file").click());
  $("#r-file").addEventListener("change", async e => {
    const f = e.target.files[0]; if (!f) return;
    try {
      const obj = JSON.parse(await f.text());
      if (!confirm("导入后将覆盖当前参数并立即生效，是否继续？")) return;
      const r = await api("/api/rules", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rules: obj.rules || obj, recalc: true }) });
      toast(`已导入规则，重算 ${(r.recalc || {}).ok || 0} 个批次`);
      await renderRules(v);
    } catch (err) { toast("导入失败：" + err.message, true); }
    e.target.value = "";
  });

  // 摘要卡
  const gate = rules.informant.excellent;
  $("#r-summary").innerHTML = `
    有效：字数≥${rules.judge.min_chars}、要素≥${rules.judge.min_cats} 类、整段相同≥${rules.judge.dup_invalid} 次判无效、质量分≥${rules.judge.min_score}。<br>
    等级：A≥${rules.quality.grade.A}、B≥${rules.quality.grade.B}、C≥${rules.quality.grade.C}，其余无效。<br>
    优秀：得分≥${gate.score}、有效率≥${gate.rate}%、有效≥${gate.valid} 条，名额 ${(rules.informant.quota_rate * 100).toFixed(0)}%，每院保底 ${rules.informant.min_per_college ?? 0} 名。<br>
    学院：可核验 ${Object.values(rules.college.weights).reduce((a, b) => a + Number(b), 0)} 分＋暂缓 ${Number(rules.college.suspended.equip) + Number(rules.college.suspended.reply)} 分＋台账 ${Object.values(rules.college.ledger).reduce((a, b) => a + Number(b), 0)} 分；等次 ${rules.college.grade.excellent}/${rules.college.grade.good}/${rules.college.grade.pass}/${rules.college.grade.basic}。`;
}

/* ================================================================ 填报选项（评教下拉候选） */
async function renderFormOpts(v) {
  const st = S.state && S.state.ui ? S.state : await api("/api/state");
  S.state = st;
  const f = ((st.settings || {}).ui || {}).form || {};
  const periods = (f.periods && f.periods.length ? f.periods
    : ["第1-2节", "第3-4节", "第5-6节", "第7-8节", "第9-10节", "第11-12节"]).join("\n");
  v.innerHTML = `
  <div class="scope-note">本页维护信息员、站长填报评教时使用的下拉候选。改动保存后，下一次打开「继续评教」即生效，不影响已提交的历史记录。</div>
  <div class="card mt18">
    <div class="card-h"><h3>节次、周次与地点</h3><div class="desc">管理员与督导中心可维护</div></div>
    <div class="card-pad">
      <div class="grid g2">
        <div class="field"><label>节次选项（一行一个）</label>
          <textarea class="input" id="fm-periods" rows="7">${esc(periods)}</textarea>
          <div class="hint">如 第1-2节、第3-4节；按学校作息维护，填报页按此顺序生成下拉。</div></div>
        <div>
          <div class="field"><label>周次上限</label>
            <input class="input" type="number" id="fm-weeks" min="1" max="30" value="${esc(f.weeks || 20)}">
            <div class="hint">按 1—该值生成周次下拉，默认 20。</div></div>
          <div class="field"><label>学期起始日（用于自动算周次）</label>
            <input class="input" type="date" id="fm-start" value="${esc(f.term_start || "2026-09-07")}">
            <div class="hint">选日期后系统按此推算“第几周”，可再手动改。</div></div>
          <label class="check mt8"><input type="checkbox" id="fm-free" ${f.allow_free === false ? "" : "checked"}> 允许不在候选内时直接手填</label>
        </div>
      </div>
      <div class="field mt12"><label>常用地点（一行一个，可留空）</label>
        <textarea class="input" id="fm-places" rows="5" placeholder="如：弘礼楼4204">${esc((f.places || []).join("\n"))}</textarea>
        <div class="hint">这里维护的地点排在候选最前；历史填写过的地点仍会自动累积。</div></div>
      <div class="row mt12" style="gap:12px"><button class="btn primary" id="fm-save">保存选项</button>
        <span class="small muted" id="fm-msg">保存后，信息员与站长下次打开填报页即生效</span></div>
    </div>
  </div>`;
  const btn = $("#fm-save");
  btn.addEventListener("click", async () => {
    const lines = (id) => ($("#" + id).value || "").split(/\r?\n/).map(x => x.trim()).filter(Boolean);
    const form = {
      periods: lines("fm-periods"),
      weeks: Math.max(1, Math.min(30, Number($("#fm-weeks").value || 20))),
      term_start: $("#fm-start").value,
      allow_free: $("#fm-free").checked,
      places: lines("fm-places"),
    };
    if (!form.periods.length) return toast("节次选项至少保留一行", true);
    btn.disabled = true; const old = btn.textContent; btn.textContent = "保存中…";
    try {
      await api("/api/form-options", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form) });
      const ui = ((S.state || {}).settings || {}).ui || {};
      ui.form = form; S.state.settings = { ...(S.state.settings || {}), ui };
      $("#fm-msg").textContent = "已保存，填报页下次打开即生效";
      toast("填报选项已保存");
    } catch (e) { toast(e.message, true); $("#fm-msg").textContent = e.message; }
    btn.disabled = false; btn.textContent = old;
  });
}

/* ================================================================ 我的账户 */
async function renderAccount(v) {
  const me = (await api("/api/auth/me")).user || {};
  S.me = me;
  applyRoleChrome();
  v.innerHTML = `
  <div class="grid g2">
    <div class="card">
      <div class="card-h"><h3>本人信息</h3><div class="desc">姓名、手机号可自行修改，账号与角色由管理员维护</div></div>
      <div class="card-pad">
        <dl class="kv">
          <dt>登录账号</dt><dd>${esc(me.username || "—")}</dd>
          <dt>角色</dt><dd>${esc(me.role_name || "—")}</dd>
          <dt>所属学院</dt><dd>${esc(me.college || "—")}</dd>
          <dt>最近登录</dt><dd>${esc(me.last_login || "—")}</dd>
        </dl>
        <div class="divider"></div>
        <div class="grid g2">
          <div class="field"><label>姓名</label><input class="input" id="ac-name" value="${esc(me.name || "")}"></div>
          <div class="field"><label>手机号（可空）</label><input class="input" id="ac-phone" value="${esc(me.phone || "")}"></div>
        </div>
        <div class="row mt12"><button class="btn primary" id="ac-save">保存个人信息</button>
          <span class="small muted" id="ac-msg"></span></div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>修改密码</h3><div class="desc">至少 8 位，建议字母加数字</div></div>
      <div class="card-pad">
        <div class="field"><label>原密码</label><input class="input" type="password" id="ac-old" autocomplete="current-password"></div>
        <div class="field"><label>新密码</label><input class="input" type="password" id="ac-new" autocomplete="new-password"></div>
        <div class="field"><label>确认新密码</label><input class="input" type="password" id="ac-new2" autocomplete="new-password"></div>
        <div class="row mt12"><button class="btn primary" id="ac-pw">修改密码</button>
          <span class="small muted" id="ac-pw-msg"></span></div>
        <div class="hint mt12">忘记密码请联系系统管理员或督导中心重置；重置后初始密码为本人账号。</div>
      </div>
    </div>
  </div>`;

  $("#ac-save").addEventListener("click", async () => {
    const name = ($("#ac-name").value || "").trim(), phone = ($("#ac-phone").value || "").trim();
    if (name.length < 2) return toast("姓名至少 2 个字", true);
    try {
      const r = await api("/api/auth/profile", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, phone }) });
      S.me = r.user; applyRoleChrome();
      $("#ac-msg").textContent = "已保存";
      toast("个人信息已保存");
    } catch (e) { toast(e.message, true); }
  });

  $("#ac-pw").addEventListener("click", async () => {
    const old = $("#ac-old").value, nw = $("#ac-new").value, nw2 = $("#ac-new2").value;
    if (nw.length < 8) return toast("新密码至少 8 位", true);
    if (nw !== nw2) return toast("两次输入的新密码不一致", true);
    try {
      await api("/api/auth/password", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ old, new: nw }) });
      $("#ac-old").value = $("#ac-new").value = $("#ac-new2").value = "";
      $("#ac-pw-msg").textContent = "密码已更新";
      toast("密码已修改");
    } catch (e) { toast(e.message, true); }
  });
}

/* ================================================================ 信息员：我的反馈 / 继续评教 */
async function renderMy(v) {
  const d = await api("/api/my/summary");
  const _mr = await api("/api/my/records?size=200");
  const mineRows = _mr.rows || [];
  const info = d.info || {};
  const rate = d.rate == null ? "—" : pct(d.rate);
  const terms = (d.terms || []).map(t => `<span class="badge plain">${esc(t.label)} ${int(t.records)} 条</span>`).join(" ");
  const inv = d.invalid_rows || [];
  const college = d.college_board || [];
  const cls = d.class_board || [];
  v.innerHTML = `
  ${S.me.must_change ? `<div class="scope-note">首次登录请先修改密码，避免账号被盗用。</div>` : ""}
  <div class="kpis">
    <div class="kpi"><div class="lab">累计提交</div><div class="val">${int(d.records)}<small>条</small></div>
      <div class="foot">有效 <b>${int(d.valid)}</b> · 无效 <b>${int(d.invalid)}</b></div></div>
    <div class="kpi accent"><div class="lab">有效率</div><div class="val">${rate}</div>
      <div class="foot">按《有效性判定办法》逐条判定</div></div>
    <div class="kpi"><div class="lab">学院排名</div><div class="val">${d.college_rank || "—"}<small>${d.college_total ? " / " + d.college_total : ""}</small></div>
      <div class="foot">${esc(info.college || S.me.college || "—")}</div></div>
    <div class="kpi"><div class="lab">班级排名</div><div class="val">${d.class_rank || "—"}<small>${d.class_total ? " / " + d.class_total : ""}</small></div>
      <div class="foot">${esc(info.class_name || "未设置班级")}</div></div>
  </div>

  <div class="grid g2 mt18">
    <div class="card">
      <div class="card-h"><h3>我的履职概括</h3><div class="desc">页面提交 ${int(d.submitted || 0)} 条，待归集 ${int(d.pending || 0)} 条</div></div>
      <div class="card-pad">
        <div class="row between"><span>综合等级</span><span>${levelBadge(d.level || "—")}${d.score != null ? ` <b>${num(d.score)}</b> 分` : ""}</span></div>
        <div class="row between mt12"><span>覆盖学期</span><span class="small muted">${terms || "—"}</span></div>
        <div class="hint mt12">排名按全部已导入数据计算；等级与优秀评定以督导中心公布的学期/学年结果为准。</div>
        <div class="mt18"><a class="btn primary" href="#submit">继续评教</a></div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>本院通报</h3><div class="desc">各学院有效率</div></div>
      <div class="table-wrap"><table class="data">
        <thead><tr><th>学院</th><th class="num">反馈数</th><th class="num">有效率</th></tr></thead>
        <tbody>${college.length ? college.map(r => `<tr${r.college === (info.college || S.me.college) ? ' style="background:#f4f8fc"' : ""}>
          <td class="small">${esc(r.college)}</td><td class="num">${int(r.records)}</td><td class="num">${pct(r.rate)}</td></tr>`).join("")
          : `<tr><td colspan="3" class="muted" style="text-align:center;padding:24px">暂无数据</td></tr>`}</tbody>
      </table></div>
    </div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>本班通报</h3><div class="desc">${esc(info.class_name || "未设置班级")} · 同班信息员对比</div></div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>信息员</th><th class="num">提交</th><th class="num">有效</th><th class="num">有效率</th><th class="num">综合得分</th><th class="center">等级</th></tr></thead>
      <tbody>${cls.length ? cls.map(r => `<tr${r.self ? ' style="background:#f4f8fc"' : ""}>
        <td class="cell-strong">${esc(r.name)}${r.self ? "（我）" : ""}</td><td class="num">${int(r.n)}</td>
        <td class="num">${int(r.valid)}</td><td class="num">${pct(r.rate)}</td><td class="num">${num(r.score)}</td>
        <td class="center">${levelBadge(r.level)}</td></tr>`).join("")
        : `<tr><td colspan="6" class="muted" style="text-align:center;padding:24px">暂无同班数据</td></tr>`}</tbody>
    </table></div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>我的评教明细</h3>
      <div class="desc">共 ${mineRows.length} 条 · 含本人提交的评价原文，点「查看」可看完整内容</div></div>
    <div class="table-wrap"><table class="data compact">
      <thead><tr><th>学期</th><th>课程</th><th>任课教师</th><th>上课时间</th><th>上课地点</th>
        <th>提交时间</th><th class="center">结论</th><th class="center">等级</th><th class="num">质量分</th><th></th></tr></thead>
      <tbody>${mineRows.length ? mineRows.map((r, i) => `<tr>
        <td class="small muted nowrap">${esc(r.term || "—")}</td>
        <td class="cell-strong small">${esc(r.course)}</td>
        <td class="small">${esc(r.teacher)}</td>
        <td class="small muted">${esc(r.class_time)}</td>
        <td class="small muted">${esc(r.class_place || "—")}</td>
        <td class="small muted nowrap">${esc(r.submit_time)}</td>
        <td class="center">${r.status === "待归集" ? '<span class="badge info">待归集</span>'
          : (r.valid === "有效" ? '<span class="badge ok">有效</span>' : '<span class="badge bad">无效</span>')}</td>
        <td class="center">${r.grade ? gradeBadge(r.grade) : '<span class="muted">—</span>'}</td>
        <td class="num">${r.score == null ? "—" : num(r.score)}</td>
        <td class="nowrap"><span class="linkish small" data-mine="${i}">查看</span></td></tr>`).join("")
        : `<tr><td colspan="10" class="muted" style="text-align:center;padding:24px">还没有评教记录</td></tr>`}</tbody>
    </table></div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>我的无效条目</h3><div class="desc">无效条目单独汇总，原文可在上面「评教明细」里查看</div></div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>课程</th><th>任课教师</th><th>上课时间</th><th>提交时间</th><th>无效主因</th><th class="num">质量分</th></tr></thead>
      <tbody>${inv.length ? inv.map(r => `<tr><td class="cell-strong">${esc(r.course)}</td><td>${esc(r.teacher)}</td>
        <td class="small muted">${esc(r.class_time)}</td><td class="small muted">${esc(r.submit_time)}</td>
        <td><span class="badge bad">${esc(r.reason || "无效")}</span></td><td class="num">${r.score == null ? "—" : num(r.score)}</td></tr>`).join("")
        : `<tr><td colspan="6" class="muted" style="text-align:center;padding:24px">没有无效记录，履职情况良好</td></tr>`}</tbody>
    </table></div>
  </div>`;

  $$("[data-mine]").forEach(el => el.addEventListener("click", () => myRecordDrawer(mineRows[Number(el.dataset.mine)])));
}

function myRecordDrawer(r) {
  if (!r) return;
  const badge = r.status === "待归集" ? '<span class="badge info">待归集</span>'
    : (r.valid === "有效" ? '<span class="badge ok">有效反馈</span>' : '<span class="badge bad">无效反馈</span>');
  openDrawer("我的评教记录", `<div class="row between">
      <div>${badge} ${r.grade ? gradeBadge(r.grade) : ""} ${r.main_reason ? `<span class="badge bad">${esc(r.main_reason)}</span>` : ""}</div>
      <b style="font-size:20px;color:var(--navy)">${r.score == null ? "—" : num(r.score)}<span class="small muted"> 分</span></b></div>
    <div class="divider"></div>
    <dl class="kv">
      <dt>学期</dt><dd>${esc(r.term || "—")}</dd>
      <dt>课程</dt><dd>${esc(r.course)}</dd>
      <dt>任课教师</dt><dd>${esc(r.teacher)}</dd>
      <dt>上课时间</dt><dd>${esc(r.class_time || "—")}</dd>
      <dt>上课地点</dt><dd>${esc(r.class_place || "—")}</dd>
      <dt>提交时间</dt><dd>${esc(r.submit_time || "—")}</dd>
      <dt>有效字数</dt><dd>${int(r.nchar)} 字</dd>
      <dt>判定说明</dt><dd>${esc(r.reason || (r.status === "待归集" ? "待督导中心归集判定" : (r.valid === "有效" ? "判定有效，已计入履职数据" : "判定无效"))) }</dd>
    </dl>
    <div class="mt18 small muted">我的评价原文</div>
    <div class="quote mt8">${esc(r.text || "（无）")}</div>`);
}

/* ---------------------------------------------------------------- 可搜索下拉（能选能写） */
function comboMarkup(id, ph) {
  return `<div class="combo" id="${id}-wrap">
    <input class="input" id="${id}" autocomplete="off" placeholder="${esc(ph)}">
    <span class="combo-caret"></span>
    <div class="combo-list" id="${id}-list" hidden></div>
  </div>`;
}

function _cNorm(s) { return String(s || "").toLowerCase().replace(/[\s·.．\-—_（）()：:，,、]/g, ""); }

function _cScore(q, s) {
  const a = _cNorm(q), b = _cNorm(s);
  if (!a) return 1;
  if (b === a) return 120;
  if (b.startsWith(a)) return 100;
  if (b.includes(a)) return 88;
  const setA = new Set(a), setB = new Set(b);
  let hit = 0; setA.forEach(ch => { if (setB.has(ch)) hit++; });
  if (!hit) return 0;
  const r = hit / setA.size * 0.62 + hit / setB.size * 0.38;
  return r * 70;                       // 形近/部分重合的弱匹配
}

/* items: 字符串数组，或 {v, label, sub, ...} 对象数组；返回 {get, set, selected} */
function bindCombo(id, items, opts = {}) {
  const input = $("#" + id), list = $("#" + id + "-list");
  const data = (items || []).map(x => typeof x === "string" ? { v: x, label: x } : x);
  let cur = -1, shown = [], selected = null, openedByFocus = false;
  const emptyText = opts.empty || "没有候选，直接输入即可";

  const render = (q) => {
    const scored = q
      ? data.map(it => ({ it, s: _cScore(q, it.label || it.v) })).filter(x => x.s >= 26).sort((a, b) => b.s - a.s)
      : data.map(it => ({ it, s: 1 }));
    shown = scored.slice(0, 8).map(x => x.it);
    cur = -1;
    list.innerHTML = shown.length
      ? shown.map((it, i) => `<div class="combo-item" data-i="${i}">${esc(it.label || it.v)}${it.sub ? `<span class="sub">${esc(it.sub)}</span>` : ""}</div>`).join("")
        + `<div class="combo-empty">没有合适的？继续输入将按手写内容保存</div>`
      : `<div class="combo-empty">${esc(emptyText)}</div>`;
    list.hidden = false;
  };
  const pick = (it) => {
    selected = it;
    input.value = it.v;
    list.hidden = true;
    openedByFocus = false;
    if (opts.onPick) opts.onPick(it);
  };
  const highlight = () => {
    $$(".combo-item", list).forEach(el => el.classList.toggle("on", Number(el.dataset.i) === cur));
  };

  input.addEventListener("focus", () => {
    if (list.hidden) { render(input.value.trim() === (selected?.v || "") ? "" : input.value.trim()); openedByFocus = true; }
  });
  // 已聚焦时再次点击：展开/收起切换，不必先点到别处
  input.addEventListener("click", () => {
    if (openedByFocus) { openedByFocus = false; return; }   // 刚由 focus 展开，保留展开状态
    if (list.hidden) render(input.value.trim() === (selected?.v || "") ? "" : input.value.trim());
    else list.hidden = true;
  });
  input.addEventListener("input", () => { selected = null; if (opts.onInput) opts.onInput(); render(input.value.trim()); });
  input.addEventListener("keydown", e => {
    if (list.hidden) return;
    if (e.key === "ArrowDown") { e.preventDefault(); cur = Math.min(shown.length - 1, cur + 1); highlight(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); cur = Math.max(0, cur - 1); highlight(); }
    else if (e.key === "Enter") { if (cur >= 0 && shown[cur]) { e.preventDefault(); pick(shown[cur]); } }
    else if (e.key === "Escape") { list.hidden = true; }
  });
  list.addEventListener("mousedown", e => {
    const el = e.target.closest(".combo-item");
    if (el) { e.preventDefault(); pick(shown[Number(el.dataset.i)]); }
  });
  document.addEventListener("click", e => { if (!e.target.closest("#" + id + "-wrap")) list.hidden = true; });

  return { input, get: () => input.value.trim(), selected: () => selected, set: v => { input.value = v || ""; } };
}

function _pad2(n) { return String(n).padStart(2, "0"); }

function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${_pad2(d.getMonth() + 1)}-${_pad2(d.getDate())}`;
}

function weekdayCN(iso) {
  const d = new Date(String(iso || "") + "T00:00:00");
  if (isNaN(d.getTime())) return "";
  return "星期" + "日一二三四五六"[d.getDay()];
}

/* 按学期起始日推算第几周 */
function weekOfTerm(iso, start) {
  if (!iso || !start) return 0;
  const a = new Date(String(start) + "T00:00:00"), b = new Date(String(iso) + "T00:00:00");
  if (isNaN(a.getTime()) || isNaN(b.getTime())) return 0;
  const days = Math.floor((b - a) / 86400000);
  if (days < 0) return 0;
  return Math.floor(days / 7) + 1;
}

function weekSub() { return ""; }

function buildClassTime(date, week, period) {
  if (!date) return "";
  return [date, week, weekdayCN(date), period].filter(Boolean).join(" ");
}

/* 把历史/导入的上课时间拆成 日期、星期、周次、节次 */
function splitClassTime(s) {
  const t = String(s || "").trim();
  const out = { date: "", wd: "", week: "", period: "" };
  if (!t) return out;
  const dm = t.match(/(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})/);
  if (dm) {
    const y = Number(dm[1]), mo = Number(dm[2]), da = Number(dm[3]);
    const d = new Date(y, mo - 1, da);
    if (!isNaN(d.getTime())) {
      out.wd = "星期" + "日一二三四五六"[d.getDay()];
      out.date = `${mo}月${da}日`;
    }
  } else {
    const w2 = t.match(/星期([一二三四五六日天])/);
    if (w2) out.wd = "星期" + (w2[1] === "天" ? "日" : w2[1]);
  }
  const wk = t.match(/第\s*(\d+)\s*周/);
  if (wk) out.week = `第${wk[1]}周`;
  // 先去掉日期本身，避免 “2026-11-13” 被当成节次范围
  const rest = t.replace(/(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})\s*日?/, " ")
    .replace(/星期[一二三四五六日天]/, " ");
  const okRange = (a, b) => a >= 1 && a <= 12 && b >= a && b <= 12;
  const p1 = rest.match(/(\d{1,2})\s*[-~—－至]\s*(\d{1,2})\s*节/);
  const p2 = rest.match(/(\d{1,2})\s*[-~—－至]\s*(\d{1,2})(?!\d)/);
  const p3 = rest.match(/第?\s*(\d{1,2})\s*节/);
  if (p1 && okRange(Number(p1[1]), Number(p1[2]))) out.period = `${Number(p1[1])}-${Number(p1[2])}节`;
  else if (p2 && okRange(Number(p2[1]), Number(p2[2]))) out.period = `${Number(p2[1])}-${Number(p2[2])}节`;
  else if (p3 && Number(p3[1]) >= 1 && Number(p3[1]) <= 12) out.period = `${Number(p3[1])}节`;
  // 逗号分隔的历史写法，末段常为教室
  const place = t.split(/[，,;；]/).map(x => x.trim()).filter(x =>
    x && /(楼|室|馆|厅|场|机房|教室|中心)/.test(x) && !/第\s*\d+\s*周|星期|\d{1,2}\s*[-~—－至]/.test(x));
  if (place.length) out.place = place[place.length - 1];
  return out;
}

/* 上课时间候选：历史填写 + 近 10 天常见节次 */
function timeCandidates(history) {
  const out = new Set(history || []);
  const periods = ["第1-2节", "第3-4节", "第5-6节", "第7-8节", "第9-10节"];
  const now = new Date();
  for (let d = 0; d < 10; d++) {
    const dt = new Date(now.getTime() - d * 86400000);
    const s = `${dt.getFullYear()}-${_pad2(dt.getMonth() + 1)}-${_pad2(dt.getDate())}`;
    periods.forEach(p => out.add(`${s} ${p}`));
  }
  return Array.from(out);
}

async function renderSubmit(v) {
  const isStation = (S.me || {}).role === "station";
  const rec = await api("/api/my/records?size=200");
  const rows = (rec.rows || []).slice(0, 100);
  const opt = await api("/api/my/options");
  const teachers = (opt.teachers || []).map(t => ({ v: t.n, label: t.n, sub: `${t.t}${t.c ? " · " + t.c : ""}`, tid: t.t, college: t.c }));
  const courses = (opt.courses || []).map(c => ({ v: c, label: c }));
  const times = timeCandidates(opt.times).map(t => ({ v: t, label: t }));
  const places = (opt.places || []).map(p => ({ v: p, label: p }));

  v.innerHTML = `
  <div class="grid g2">
    <div class="card">
      <div class="card-h"><h3>${isStation ? "站长报送评教" : "提交随堂评教"}</h3><div class="desc">下拉可选，找不到就直接输入；提交后不可修改</div></div>
      <div class="card-pad">
        <div class="grid g2">
          <div class="field"><label>课程名称 *</label>${comboMarkup("f-course", "输入或选择课程，如 导游业务")}</div>
          <div class="field"><label>任课教师 *</label>${comboMarkup("f-teacher", "输入或选择教师姓名")}
            <div class="small muted" id="f-tidhint" style="margin-top:4px">工号由系统按姓名自动匹配</div></div>
        </div>
        <div class="grid g2 mt12">
          <div class="field"><label>上课日期 *</label><input type="date" class="input" id="f-date" value="${todayISO()}">
            <div class="small muted" id="f-wdhint" style="margin-top:4px">选择日期后自动带出星期与周次</div></div>
          <div class="field"><label>周次 *</label>${comboMarkup("f-week", "如 第12周")}</div>
        </div>
        <div class="grid g2 mt12">
          <div class="field"><label>节次 *</label>${comboMarkup("f-period", "如 第3-4节")}</div>
          <div class="field"><label>上课地点 *</label>${comboMarkup("f-place", "如 弘礼楼4204")}</div>
        </div>
        <div class="field mt12"><label>评价内容 * <span class="muted small" id="f-count">0 字</span></label>
          <textarea class="input" id="f-content" rows="7" placeholder="请写清本节课的教学内容、讲解方式、课堂组织与您的收获，不少于 15 字。"></textarea></div>        <div class="row mt18"><button class="btn primary" id="f-submit">提交反馈</button>
          <span class="small muted">提交后进入待归集队列，由督导中心归集判定</span></div>
        <div class="hint mt12">本平台只接收本人提交；站长报送的记录归入所属二级学院统计，由督导中心统一归集判定；已提交内容不能修改，如确需更正请联系督导中心。</div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>我的提交记录</h3><div class="desc">共 ${int(rec.total || rows.length)} 条（含已导入判定的记录）</div></div>
      <div class="table-wrap"><table class="data">
        <thead><tr><th>课程</th><th>任课教师</th><th>日期</th><th>节次</th><th>周次</th><th>地点</th><th>提交时间</th><th class="center">状态</th></tr></thead>
        <tbody>${rows.length ? rows.map(r => {
          const st = r.status === "待归集" ? '<span class="badge info">待归集</span>'
            : (r.valid === "有效" ? '<span class="badge ok">有效</span>' : '<span class="badge bad">无效</span>');
          const ct = splitClassTime(r.class_time);
          return `<tr><td class="cell-strong">${esc(r.course)}</td>
          <td class="small">${esc(r.teacher || "—")}</td>
          <td class="small muted nowrap">${esc(ct.date || "—")}${ct.wd ? `<span class="muted"> ${esc(ct.wd.replace("星期", "周"))}</span>` : ""}</td>
          <td class="small muted nowrap">${esc(ct.period || "—")}</td>
          <td class="small muted nowrap">${esc(ct.week || "—")}</td>
          <td class="small muted">${esc(r.class_place || ct.place || "—")}</td>
          <td class="small muted nowrap">${esc(r.submit_time)}</td>
          <td class="center">${st}</td></tr>`; }).join("")
          : `<tr><td colspan="8" class="muted" style="text-align:center;padding:24px">还没有提交过反馈</td></tr>`}</tbody>
      </table></div>
      <div class="card-pad small muted" style="padding-top:10px">已导入批次的记录按学号自动归到本人名下；完整评价原文可在「我的反馈 → 我的评教明细」查看。</div>
    </div>
  </div>`;

  const hint = $("#f-tidhint");
  const courseCombo = bindCombo("f-course", courses, {
    onPick: (it) => {
      const tnames = (opt.course_teacher || {})[it.v] || [];
      if (tnames.length === 1) { teacherCombo.set(tnames[0]); showTid(tnames[0]); }
    },
  });
  const teacherCombo = bindCombo("f-teacher", teachers, { onPick: (it) => showTid(it.v, it.tid) });
  const weekCombo = bindCombo("f-week", (opt.weeks || []).map(w => ({ v: `第${w}周`, label: `第${w}周`, sub: weekSub(w) })),
    { empty: "周次由「设置」限定范围，也可直接输入" });
  const periodCombo = bindCombo("f-period", (opt.periods || []).map(p => ({ v: p, label: p })),
    { empty: "节次候选可在「填报选项」页维护" });
  bindCombo("f-place", places, { empty: "还没有常用地点，可在「填报选项」页维护，或直接输入" });

  // 选择日期后自动带出星期与周次（周次按学期起始日推算，可再手动改）
  const dateEl = $("#f-date"), wdHint = $("#f-wdhint");
  const syncDate = () => {
    const v = dateEl.value;
    if (!v) { wdHint.textContent = "选择日期后自动带出星期与周次"; return; }
    const wd = weekdayCN(v);
    let wk = weekOfTerm(v, opt.term_start);
    wdHint.innerHTML = `当天是 <b>${esc(wd)}</b>${wk ? `　学期第 <b>${wk}</b> 周` : ""}`;
    if (wk) weekCombo.set(`第${wk}周`);
  };
  dateEl.addEventListener("change", syncDate);
  syncDate();

  function showTid(name, tid) {
    if (!name) { hint.textContent = "工号由系统按姓名自动匹配"; return; }
    const found = (tid && teachers.find(t => t.tid === tid)) || teachers.find(t => t.v === name);
    if (found) hint.innerHTML = `工号 ${esc(found.tid)} <span class="muted">· 已自动匹配</span>`;
    else hint.innerHTML = `<span class="muted">工号提交时由后台按姓名自动匹配，无需填写</span>`;
  }
  teacherCombo.input.addEventListener("blur", () => showTid(teacherCombo.get()));

  const ta = $("#f-content");
  ta.addEventListener("input", () => { $("#f-count").textContent = `${ta.value.trim().length} 字`; });
  $("#f-submit").addEventListener("click", async () => {
    const sel = teacherCombo.selected();
    const date = $("#f-date").value;
    const week = weekCombo.get(), period = periodCombo.get(), place = $("#f-place").value.trim();
    const body = {
      course: courseCombo.get(), teacher: teacherCombo.get(),
      teacher_id: sel ? (sel.tid || "") : "",
      date, week, period, class_place: place,
      class_time: buildClassTime(date, week, period),
      content: ta.value.trim(),
    };
    if (!body.course || !body.teacher || !date || !week || !period || !place || !body.content) {
      toast("课程、教师、日期、周次、节次、地点和评价内容都要填", true); return;
    }
    try {
      const r = await api("/api/my/feedback", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body) });
      toast(r.matched ? `提交成功，工号已自动匹配 ${r.teacher_id}` : "提交成功，感谢反馈");
      await renderSubmit(v);
    } catch (e) { toast(e.message, true); }
  });
}

/* ================================================================ 系统管理员：账号 / 名册 */
async function renderUsers(v) {
  const me = (S.me && S.me.role) || "college";
  const isCollege = me === "college";
  const isSupervisor = me === "supervisor";
  const isAdmin = me === "admin";
  const d = await api("/api/users");
  const rows = d.rows || [];
  const roles = d.roles || {};
  let ov = null;
  if (!isCollege) { try { ov = await api("/api/roster/overview"); } catch (e) { ov = null; } }
  const collegeOpts = [...new Set(rows.map(r => r.college).filter(Boolean))].sort();
  const cnt = (role) => rows.filter(r => r.role === role).length;
  S.users = S.users || { q: "", role: "", college: "", status: "" };
  const F = S.users;
  const roleKeys = Object.keys(roles).filter(k => !(isSupervisor && k === "admin"));
  const canReset = r => (isSupervisor ? r.role !== "admin" : true);
  const canDelete = r => {
    if (isCollege) return false;
    if (isAdmin) return r.username !== "admin";
    return isSupervisor && r.role === "informant";
  };

  v.innerHTML = `
  <div class="roster-cards">
    <div class="roster-card"><h4>账号总数</h4><div class="n">${int(rows.length)}</div>
      <div class="d">${isCollege
        ? `本学院信息员账号 ${int(rows.length)} 个`
        : `系统管理员 ${cnt("admin")} · 督导中心 ${cnt("supervisor")} · 二级学院 ${cnt("college")} · 信息员 ${cnt("informant")}`}</div></div>
    ${isCollege ? `
    <div class="roster-card"><h4>本学院账号规则</h4><div class="d" style="margin-top:8px">
      可为本学院信息员重置密码；新增信息员请到「名册管理」，新号自动开通登录账号（账号＝学号，初始密码＝学号）。删除账号请联系督导中心。</div></div>
    <div class="roster-card"><h4>安全提示</h4><div class="d" style="margin-top:8px">首次登录强制改密；重置后密码恢复为学号。</div></div>` : `
    <div class="roster-card"><h4>批量导入</h4><div class="d" style="margin-top:8px">按模板填账号、姓名、角色，一次导入全校账号；新账号初始密码与账号相同。</div>
      <div class="row mt12"><a class="btn sm" href="/api/users/template.xlsx">下载模板</a>
        <button class="btn sm primary" id="u-import">导入账号</button></div></div>
    <div class="roster-card"><h4>安全提示</h4><div class="d" style="margin-top:8px">首次登录强制改密；${isSupervisor ? "督导中心不能创建或修改系统管理员账号。" : "忘记密码可在此重置为账号（管理员重置为 admin123）。"}</div></div>`}
  </div>

  ${(isAdmin || isSupervisor) && ov ? `
  <div class="card mt18">
    <div class="card-h"><h3>与名册同步</h3>
      <div class="desc">名册在册 → 账号：缺号自动补建（初始密码＝学号）、姓名与学院对齐、离册账号停用</div></div>
    <div class="card-pad">
      <div class="row" style="gap:26px;flex-wrap:wrap;font-size:13px">
        <span>名册在册 <b>${int(ov.informants)}</b> 人</span>
        <span>信息员账号 <b>${int((ov.users || {}).informant || 0)}</b> 个</span>
        <span>缺账号 <b style="color:${ov.informants_without_account ? "#b9554a" : "var(--ink-2)"}">${int(ov.informants_without_account)}</b> 人</span>
        <span>名册外启用账号 <b>${int(ov.accounts_not_in_roster)}</b> 个</span>
      </div>
      <div class="row mt12" style="gap:10px;flex-wrap:wrap">
        <button class="btn sm" id="u-sync-preview">预览差异</button>
        <button class="btn sm primary" id="u-sync">一键同步</button>
        <span class="small muted" id="u-sync-msg">先预览再同步更稳妥；学号与非信息员账号冲突时会跳过</span>
      </div>
      <div class="small mt12" id="u-sync-detail"></div>
    </div>
  </div>` : ""}

  ${(isAdmin || isSupervisor) ? `
  <div class="card mt18">
    <div class="card-h"><h3>新增 / 修改账号</h3><div class="desc">账号重复即为修改，不填密码时新账号默认用账号作初始密码</div></div>
    <div class="card-pad">
      <div class="grid g4">
        <div class="field"><label>账号（学号/工号）*</label><input class="input" id="u-username"></div>
        <div class="field"><label>姓名 *</label><input class="input" id="u-name"></div>
        <div class="field"><label>角色 *</label><select class="input" id="u-role">${roleKeys.map(k => `<option value="${k}">${esc(roles[k])}</option>`).join("")}</select></div>
        <div class="field"><label>所属学院（学院账号必填）</label>
          <input class="input" id="u-college" list="u-college-list" placeholder="如：文学院">
          <datalist id="u-college-list"></datalist></div>
      </div>
      <div class="grid g4 mt12">
        <div class="field"><label>手机号</label><input class="input" id="u-phone"></div>
        <div class="field"><label>状态</label><select class="input" id="u-status"><option>启用</option><option>停用</option></select></div>
        <div class="field"><label>初始密码（可空）</label><input class="input" id="u-password" placeholder="留空则用账号作初始密码"></div>
        <div class="field" style="display:flex;align-items:flex-end"><button class="btn primary" id="u-save">保存账号</button></div>
      </div>
    </div>
  </div>` : ""}

  ${isAdmin ? (() => {
    const cards = d.role_cards || [];
    const PK = d.page_keys || [];
    return `<div class="card mt18">
    <div class="card-h"><h3>角色设置</h3><div class="desc">内置角色固定；出台新政策需要新角色时在此新增，可单独指定可见页面</div></div>
    <div class="card-pad">
      <div class="table-wrap"><table class="data compact">
        <thead><tr><th>角色编码</th><th>名称</th><th>可见页面</th><th class="num">账号数</th><th>类型</th><th class="center" style="width:132px">操作</th></tr></thead>
        <tbody>${cards.map(r => `<tr>
          <td class="small">${esc(r.code)}</td><td>${esc(r.name)}</td>
          <td class="small muted" style="max-width:430px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${r.builtin
            ? (r.pages === "*" ? "全部" : esc((r.pages || "").split(",").filter(Boolean).map(k => (PAGES[k] || [k])[0]).join("、")))
            : esc((r.pages || "").split(",").filter(Boolean).map(k => (PAGES[k] || [k])[0]).join("、"))}</td>
          <td class="num">${int(r.in_use)}</td>
          <td>${r.builtin ? '<span class="badge plain">内置</span>' : '<span class="badge info">自定义</span>'}</td>
          <td class="center nowrap">${r.builtin ? '<span class="small muted">—</span>' :
            `<button class="btn sm" data-redit="${esc(r.code)}">编辑</button><button class="btn sm danger" data-rdel="${esc(r.code)}">删除</button>`}</td>
        </tr>`).join("")}</tbody>
      </table></div>
      <div class="divider"></div>
      <div class="grid g3">
        <div class="field"><label>角色编码 *</label><input class="input" id="role-code" placeholder="英文，如 policy_a"></div>
        <div class="field"><label>角色名称 *</label><input class="input" id="role-name" placeholder="如：教学督导员"></div>
        <div class="field" style="display:flex;align-items:flex-end;gap:8px"><button class="btn primary" id="role-save">新增角色</button>
          <button class="btn ghost" id="role-clear">清空</button></div>
      </div>
      <div class="field mt8"><label>可访问页面 *</label>
        <div class="row" id="role-pages" style="flex-wrap:wrap;gap:8px 18px">
          ${PK.map(k => `<label class="check" style="margin:0"><input type="checkbox" value="${k}"> ${esc((PAGES[k] || [k])[0])}</label>`).join("")}
        </div>
        <div class="hint">自定义角色为只读：只能查看所勾选页面的数据，不能导入、修改、导出或发布。</div></div>
    </div>
  </div>`;
  })() : ""}

  <div class="card mt18">
    <div class="card-h"><h3>账号列表</h3><div class="desc" id="u-count"></div></div>
    <div class="card-pad" style="border-bottom:1px solid var(--line-soft)">
      <div class="row" style="gap:10px;flex-wrap:wrap;align-items:center">
        <input class="input" id="u-q" style="max-width:240px" placeholder="搜索账号 / 姓名" value="${esc(F.q)}">
        ${isCollege ? "" : `<select class="input" id="u-f-role" style="max-width:160px"><option value="">全部角色</option>${roleKeys.map(k => `<option value="${k}" ${F.role === k ? "selected" : ""}>${esc(roles[k])}</option>`).join("")}</select>`}
        ${isCollege ? "" : `<select class="input" id="u-f-college" style="max-width:190px"><option value="">全部学院</option>${collegeOpts.map(c => `<option ${F.college === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`}
        <select class="input" id="u-f-status" style="max-width:130px"><option value="">全部状态</option>
          <option ${F.status === "启用" ? "selected" : ""}>启用</option><option ${F.status === "停用" ? "selected" : ""}>停用</option></select>
        <button class="btn sm ghost" id="u-f-clear">清空筛选</button>
      </div>
    </div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>账号</th><th>姓名</th><th>角色</th><th>学院</th><th class="center">状态</th><th>最近登录</th><th class="center" style="width:150px">操作</th></tr></thead>
      <tbody id="u-rows"></tbody>
    </table></div>
  </div>
  <input type="file" id="u-file" accept=".xlsx,.xls" hidden>`;

  const paint = () => {
    const q = F.q.trim().toLowerCase();
    const out = rows.filter(r =>
      (!q || r.username.toLowerCase().includes(q) || (r.name || "").toLowerCase().includes(q)) &&
      (!F.role || r.role === F.role) &&
      (!F.college || (r.college || "") === F.college) &&
      (!F.status || r.status === F.status));
    const box = $("#u-rows"); if (!box) return;
    box.innerHTML = out.length ? out.map(r => `<tr>
        <td class="cell-strong">${esc(r.username)}</td><td>${esc(r.name)}</td>
        <td><span class="badge role-${esc(r.role)}">${esc(r.role_name)}</span></td>
        <td class="small">${esc(r.college || "—")}</td>
        <td class="center">${r.status === "启用" ? '<span class="badge ok">启用</span>' : '<span class="badge bad">停用</span>'}</td>
        <td class="small muted">${esc(r.last_login || "—")}</td>
        <td class="center nowrap">
          ${canReset(r) ? `<button class="btn sm" data-reset="${r.id}" data-name="${esc(r.name)}">重置密码</button>` : ""}
          ${canDelete(r) ? `<button class="btn sm danger" data-udel="${r.id}">删除</button>` : ""}
        </td></tr>`).join("") : `<tr><td colspan="7" class="muted" style="text-align:center;padding:24px">没有匹配的账号</td></tr>`;
    const c = $("#u-count");
    if (c) c.textContent = out.length === rows.length ? `共 ${rows.length} 个账号` : `筛选出 ${out.length} 个 / 全部 ${rows.length} 个`;
  };
  paint();

  const qEl = $("#u-q");
  if (qEl) qEl.addEventListener("input", () => { F.q = qEl.value; paint(); });
  const bindSel = (id, key) => { const el = $(id); if (el) el.addEventListener("change", () => { F[key] = el.value; paint(); }); };
  bindSel("#u-f-role", "role"); bindSel("#u-f-college", "college"); bindSel("#u-f-status", "status");
  const clr = $("#u-f-clear");
  if (clr) clr.addEventListener("click", () => { S.users = { q: "", role: "", college: "", status: "" }; renderUsers(v); });

  $("#u-rows").addEventListener("click", async e => {
    const rs = e.target.closest("[data-reset]");
    if (rs) {
      try {
        const r = await api(`/api/users/${rs.dataset.reset}/reset`, { method: "POST" });
        toast(`${rs.dataset.name || ""} 密码已重置为 ${r.password}`);
      } catch (err) { toast(err.message, true); }
      return;
    }
    const dl = e.target.closest("[data-udel]");
    if (dl) {
      if (!confirm("删除该账号？")) return;
      try { await api(`/api/users/${dl.dataset.udel}`, { method: "DELETE" }); toast("已删除"); await renderUsers(v); }
      catch (err) { toast(err.message, true); }
    }
  });

  const syncBody = async dry => api("/api/users/sync-roster", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dry ? { dry_run: true } : {}) });
  const syncDetail = r => {
    const el = $("#u-sync-detail"); if (!el) return;
    const list = (arr, fn) => arr.length ? arr.slice(0, 12).map(fn).join("；") + (arr.length > 12 ? " …" : "") : "无";
    el.innerHTML = `<div>补建 ${r.created_count} 个：<span class="muted">${list(r.created, x => esc(x.username + " " + x.name))}</span></div>
      <div class="mt8">对齐 ${r.updated_count} 个：<span class="muted">${list(r.updated, x => esc(x.username + " " + x.name))}</span></div>
      <div class="mt8">停用 ${r.disabled_count} 个：<span class="muted">${list(r.disabled, x => esc(x.username + " " + x.name))}</span></div>
      ${r.conflict_count ? `<div class="mt8" style="color:#b9554a">冲突跳过 ${r.conflict_count} 个：${list(r.conflicts, x => esc(x.username + "（" + x.role_name + "）"))}</div>` : ""}`;
  };
  const prev = $("#u-sync-preview");
  if (prev) prev.addEventListener("click", async () => {
    try { const r = await syncBody(true); syncDetail(r);
      $("#u-sync-msg").textContent = `预览：补建 ${r.created_count}、对齐 ${r.updated_count}、停用 ${r.disabled_count}`;
    } catch (e) { toast(e.message, true); }
  });
  const syncBtn = $("#u-sync");
  if (syncBtn) syncBtn.addEventListener("click", async () => {
    try {
      const pre = await syncBody(true); syncDetail(pre);
      if (!pre.created_count && !pre.updated_count && !pre.disabled_count) return toast("账号与名册已完全一致");
      if (!confirm(`将补建 ${pre.created_count} 个、对齐 ${pre.updated_count} 个、停用 ${pre.disabled_count} 个账号，确认执行？`)) return;
      const r = await syncBody(false);
      toast(`同步完成：补建 ${r.created_count}、对齐 ${r.updated_count}、停用 ${r.disabled_count}`);
      await renderUsers(v);
    } catch (e) { toast(e.message, true); }
  });

  const roleSave = $("#role-save");
  if (roleSave) {
    let editing = "";
    const clearRole = () => {
      editing = ""; $("#role-code").value = ""; $("#role-code").disabled = false;
      $("#role-name").value = ""; $$("#role-pages input").forEach(c => { c.checked = false; });
      roleSave.textContent = "新增角色";
    };
    $("#role-clear").addEventListener("click", clearRole);
    $$("[data-redit]").forEach(b => b.addEventListener("click", () => {
      const r = (d.role_cards || []).find(x => x.code === b.dataset.redit);
      if (!r) return;
      editing = r.code;
      $("#role-code").value = r.code; $("#role-code").disabled = true;
      $("#role-name").value = r.name;
      const ps = (r.pages || "").split(",");
      $$("#role-pages input").forEach(c => { c.checked = ps.includes(c.value); });
      roleSave.textContent = "保存修改";
      $("#role-name").focus();
    }));
    roleSave.addEventListener("click", async () => {
      const code = editing || $("#role-code").value.trim().toLowerCase();
      const name = $("#role-name").value.trim();
      const pages = $$("#role-pages input").filter(c => c.checked).map(c => c.value);
      if (!code) return toast("请填写角色编码", true);
      if (!name) return toast("请填写角色名称", true);
      if (!pages.length) return toast("至少勾选一个可访问页面", true);
      roleSave.disabled = true;
      try {
        await api("/api/roles", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, name, pages }) });
        toast(editing ? "角色已更新" : "角色已新增");
        await renderUsers(v);
      } catch (e) { toast(e.message, true); }
      roleSave.disabled = false;
    });
    $$("[data-rdel]").forEach(b => b.addEventListener("click", async () => {
      if (!confirm(`删除角色「${b.dataset.rdel}」？该角色下如仍有账号需先调整。`)) return;
      try { await api(`/api/roles/${b.dataset.rdel}`, { method: "DELETE" }); toast("已删除"); await renderUsers(v); }
      catch (e) { toast(e.message, true); }
    }));
  }

  const dl = $("#u-college-list");
  if (dl) dl.innerHTML = ((S.sum && S.sum.colleges) || []).map(c => `<option value="${esc(c.college)}">`).join("");

  const save = $("#u-save");
  if (save) save.addEventListener("click", async () => {
    const body = { username: $("#u-username").value.trim(), name: $("#u-name").value.trim(),
      role: $("#u-role").value, college: $("#u-college").value.trim(),
      phone: $("#u-phone").value.trim(), status: $("#u-status").value,
      password: $("#u-password").value.trim() };
    try {
      const r = await api("/api/users", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body) });
      toast(r.initial_password ? `已创建，初始密码 ${r.initial_password}` : "已保存");
      await renderUsers(v);
    } catch (e) { toast(e.message, true); }
  });
  const imp = $("#u-import");
  if (imp) imp.addEventListener("click", () => $("#u-file").click());
  const uf = $("#u-file");
  if (uf) uf.addEventListener("change", async e => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/users/import", { method: "POST", body: fd });
      toast(`导入完成：新增 ${r.created}，更新 ${r.updated}${r.error_count ? `，跳过 ${r.error_count}` : ""}`);
      await renderUsers(v);
    } catch (err) { toast(err.message, true); }
  });
}

/* ------------------------------------------------ 名册管理：单条增删改 */
const ROSTER_HINT = {
  teachers: "工号唯一，用于教师归属校验；导入与手工新增可并存",
  informants: "学号唯一，默认账号=学号；可在此改学院、班级、状态",
  stations: "工号唯一，默认账号=工号；站长可查看本院数据、向督导中心报送评教",
  teaching: "教师—课程—班级—学期，用于课程归属分析（可选）",
  classes: "用于按实核算班级数（可选），信息员可留空",
  pending: "学生在页面提交后先进入待归集，归集后生成批次",
};
const ROSTER_FORMS = {
  teachers: {
    url: "/api/teachers", key: "tid", title: "教师", tip: "工号保存后不可修改；如需换号请删除后新增。",
    fields: [["tid", "工号", { ro: true, req: true }], ["name", "姓名", { req: true }],
      ["college", "学院", {}], ["title", "职称", {}],
      ["status", "状态", { type: "select", opts: ["在岗", "调离", "退休", "外聘"] }],
      ["note", "备注", { wide: true }]],
  },
  informants: {
    url: "/api/informants", key: "sid", title: "学生信息员", tip: "学号保存后不可修改；删除名册不会自动删除其登录账号（账号管理里单独处理）。",
    fields: [["sid", "学号", { ro: true, req: true }], ["name", "姓名", { req: true }],
      ["college", "学院", {}], ["class_name", "班级", {}],
      ["status", "状态", { type: "select", opts: ["在册", "休学", "退出", "毕业"] }],
      ["phone", "手机", {}], ["note", "备注", { wide: true }]],
  },
  stations: {
    url: "/api/stations", key: "tid", title: "站长", tip: "站长属个人账号，账号＝工号，首次登录须改密；一个学院一般设一名，可查看本院数据并报送评教。",
    fields: [["tid", "工号", { ro: true, req: true }], ["name", "姓名", { req: true }],
      ["college", "学院", {}],
      ["status", "状态", { type: "select", opts: ["在册", "调离", "退休"] }],
      ["phone", "手机", {}], ["note", "备注", { wide: true }]],
  },
  teaching: {
    url: "/api/teaching", key: "id", title: "任课关系", tip: "同一工号＋课程＋班级＋学期只能有一条。",
    fields: [["tid", "工号", { req: true }], ["teacher", "教师", { req: true }],
      ["course", "课程", { req: true, wide: true }], ["class_name", "班级", { req: true }],
      ["term", "学期", { ph: "如 2026-2027-1" }]],
  },
  classes: {
    url: "/api/classes", key: "id", title: "班级台账", tip: "同学院同班级只能有一条。",
    fields: [["college", "学院", { req: true }], ["class_name", "班级名称", { req: true }],
      ["head_teacher", "班主任", {}], ["informant_sid", "信息员学号", {}],
      ["informant_name", "信息员姓名", {}], ["students", "人数", { type: "number" }],
      ["note", "备注", { wide: true }]],
  },
};

function openRosterForm(tabKey, row, onDone) {
  const f = ROSTER_FORMS[tabKey];
  if (!f) return;
  const isNew = !row;
  const v0 = (k) => (row && row[k] != null ? String(row[k]) : "");
  const isCollege = (S.me || {}).role === "college";
  const html = f.fields.map(([k, l, o = {}]) => {
    const dis = ((o.ro && !isNew) || (isCollege && k === "college")) ? "disabled" : "";
    if (o.type === "select") {
      return `<div class="field ${o.wide ? "wide" : ""}"><label>${l}</label>
        <select class="input" data-k="${k}" ${dis}>${(o.opts || []).map(x =>
        `<option ${x === v0(k) ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></div>`;
    }
    return `<div class="field ${o.wide ? "wide" : ""}"><label>${l}${o.req ? " *" : ""}</label>
      <input class="input" data-k="${k}" type="${o.type || "text"}" value="${esc(isCollege && k === "college" ? ((S.me || {}).college || "") : v0(k))}" ${dis}
        placeholder="${o.ph || ""}"></div>`;
  }).join("");
  openDrawer(`${isNew ? "新增" : "编辑"}${f.title}`, `
    <div class="small muted" style="margin-bottom:12px">${f.tip || ""}</div>
    <div class="g2" style="gap:12px">${html}</div>
    <div class="row" style="gap:8px;margin-top:18px">
      <button class="btn primary" id="rf-save">保存</button>
      <button class="btn ghost" id="rf-cancel">取消</button>
      ${isNew || isCollege ? "" : `<button class="btn danger" id="rf-del" style="margin-left:auto">删除</button>`}
    </div>`);

  const collect = () => {
    const out = {};
    $$("[data-k]", $("#drawer-body")).forEach(el => { out[el.dataset.k] = el.value.trim(); });
    if ((S.me || {}).role === "college") out.college = (S.me || {}).college || "";
    return out;
  };
  $("#rf-cancel").addEventListener("click", closeDrawer);
  $("#rf-save").addEventListener("click", async () => {
    const body = collect();
    const missing = f.fields.filter(([k, l, o = {}]) => o.req && !body[k]).map(([, l]) => l);
    if (missing.length) return toast(`请填写：${missing.join("、")}`, true);
    if (body.students != null && body.students !== "") body.students = Number(body.students) || 0;
    try {
      if (isNew) await api(f.url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      else await api(`${f.url}/${encodeURIComponent(row[f.key])}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      toast(isNew ? "已新增" : "已保存");
      if (tabKey === "informants") markDataDirty();
      closeDrawer();
      await onDone();
    } catch (e) { toast(e.message, true); }
  });
  const del = $("#rf-del");
  if (del) del.addEventListener("click", async () => {
    if (!confirm(`确认删除「${row[f.key]}」这条${f.title}记录？此操作不可撤销。`)) return;
    try {
      await api(`${f.url}/${encodeURIComponent(row[f.key])}`, { method: "DELETE" });
      toast("已删除");
      if (tabKey === "informants") markDataDirty();
      closeDrawer(); await onDone();
    } catch (e) { toast(e.message, true); }
  });
}

async function renderRoster(v) {
  const me = (S.me && S.me.role) || "college";
  const isCollege = me === "college";
  const [ov, tch] = await Promise.all([
    api("/api/roster/overview"),
    me === "admin" ? api("/api/teachers") : Promise.resolve({ rows: [] }),
  ]);
  const allTabs = [["teachers", "教师名册"], ["informants", "学生信息员"], ["stations", "站长"], ["teaching", "任课关系"], ["classes", "班级台账"], ["pending", "待归集提交"]];
  const tabs = me === "admin" ? allTabs
    : me === "supervisor" ? [["informants", "学生信息员"], ["stations", "站长"]]
    : [["informants", "学生信息员"], ["stations", "站长"]];
  const tab = (tabs.find(([k]) => k === (S.roster.tab || "")) || tabs[0])[0];
  S.roster.tab = tab;
  const fcol = [...new Set(((tch.rows || []).concat((S.sum && S.sum.colleges) || [])).map(r => r.college).filter(Boolean))].sort();

  v.innerHTML = `
  <div class="roster-cards">
    ${isCollege ? `
    <div class="roster-card"><h4>本学院信息员名册</h4><div class="n">${int(ov.informants)}</div>
      <div class="d">${ov.informants_without_account ? `其中 ${ov.informants_without_account} 人还没有账号` : "已全部生成账号"}</div></div>
    <div class="roster-card"><h4>本学院教师名册</h4><div class="n">${int(ov.teachers)}</div><div class="d">本院任课教师（用于报表归属）</div></div>
    <div class="roster-card"><h4>本学院站长</h4><div class="n">${int(ov.stations)}</div><div class="d">可查看本院数据、向督导中心报送评教</div></div>
    <div class="roster-card"><h4>维护权限</h4><div class="d" style="margin-top:8px">可新增、编辑本学院信息员，可为其重置密码；删除信息员需督导中心或系统管理员操作。</div></div>` : `
    <div class="roster-card"><h4>教师名册</h4><div class="n">${int(ov.teachers)}</div><div class="d">工号、姓名、学院、职称</div></div>
    <div class="roster-card"><h4>学生信息员名册</h4><div class="n">${int(ov.informants)}</div>
      <div class="d">${ov.informants_without_account ? `其中 ${ov.informants_without_account} 人还没有账号` : "已全部生成账号"}</div></div>
    <div class="roster-card"><h4>站长</h4><div class="n">${int(ov.stations)}</div>
      <div class="d">一人一院，账号＝工号；可查本院数据并报送评教</div></div>
    <div class="roster-card"><h4>任课关系（可选）</h4><div class="n">${int(ov.teaching)}</div><div class="d">教师—课程—班级对应</div></div>
    <div class="roster-card"><h4>班级台账（可选）</h4><div class="n">${int(ov.classes)}</div>
      <div class="d">${ov.pending_feedback ? `另有 ${ov.pending_feedback} 条页面提交待归集` : "页面提交已全部归集"}</div></div>`}
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>${isCollege ? "导入与账号" : "导入与生成"}</h3>
      <div class="desc">${isCollege ? "按模板批量导入本学院信息员，新号自动开通登录账号" : "基础名册必选，任课关系与班级台账可按需补充"}</div></div>
    <div class="card-pad">
      ${me === "admin" ? `<ol class="steps">
        <li>先导入<b>教师名册</b>与<b>学生信息员名册</b>（必选）：用于归属校验、生成账号与班级通报。</li>
        <li>再到「账号管理」按名册批量生成账号（可用名册导出为账号模板，或直接填账号表）。</li>
        <li>任课关系、班级台账（可选）用于课程归属分析与按实核算班级数，可后续补。</li>
      </ol>` : ""}
      <div class="row" style="flex-wrap:wrap;gap:10px;${isCollege ? "" : "margin-top:12px"}">
        ${me !== "admin" ? `<a class="btn sm" href="/api/informants/template.xlsx">信息员模板</a><button class="btn sm" data-imp="informants">导入${isCollege ? "本学院" : ""}信息员</button><a class="btn sm" href="/api/stations/template.xlsx">站长模板</a><button class="btn sm" data-imp="stations">导入${isCollege ? "本学院" : ""}站长</button>${isCollege ? "" : `<button class="btn sm primary" id="gen-accounts">按名册生成账号</button>`}` : `
        <a class="btn sm" href="/api/teachers/template.xlsx">教师模板</a><button class="btn sm" data-imp="teachers">导入教师</button>
        <a class="btn sm" href="/api/informants/template.xlsx">信息员模板</a><button class="btn sm" data-imp="informants">导入信息员</button>
        <a class="btn sm" href="/api/stations/template.xlsx">站长模板</a><button class="btn sm" data-imp="stations">导入站长</button>
        <a class="btn sm" href="/api/teaching/template.xlsx">任课关系模板</a><button class="btn sm" data-imp="teaching">导入任课关系</button>
        <a class="btn sm" href="/api/classes/template.xlsx">班级台账模板</a><button class="btn sm" data-imp="classes">导入班级台账</button>
        <button class="btn sm primary" id="gen-accounts">按信息员名册生成账号</button>`}
      </div>
    </div>
  </div>

  <div class="card mt18">
    <div class="card-h"><h3>名册明细</h3>
      <div class="row" style="gap:6px">${tabs.map(([k, n]) => `<button class="btn sm ${k === tab ? "primary" : ""}" data-tab="${k}">${n}</button>`).join("")}</div></div>
    <div class="table-wrap" id="roster-table">加载中…</div>
  </div>
  <input type="file" id="r-file" accept=".xlsx,.xls" hidden>`;

  const statusOpts = t => t === "teachers" ? ["在岗", "调离", "退休", "外聘"]
    : t === "informants" ? ["在册", "休学", "退出", "毕业"]
    : t === "stations" ? ["在册", "调离", "退休"] : [];

  const loadTab = async (t) => {
    S.roster.tab = t;
    const box = $("#roster-table");
    const hint = ROSTER_HINT[t] || "";
    const hideCol = (t === "teaching" || t === "pending" || t === "classes");
    const opts = statusOpts(t);
    const bar = `<div class="card-pad" style="border-bottom:1px solid var(--line-soft)">
        <div class="row" style="gap:10px;flex-wrap:wrap;align-items:center">
          <input class="input" id="r-q" style="max-width:230px" placeholder="${t === "teachers" ? "搜索工号 / 姓名" : t === "informants" ? "搜索学号 / 姓名 / 班级" : t === "stations" ? "搜索工号 / 姓名 / 学院" : "搜索"}">
          ${(hideCol || isCollege) ? "" : `<select class="input" id="r-f-college" style="max-width:190px"><option value="">全部学院</option>${fcol.map(c => `<option>${esc(c)}</option>`).join("")}</select>`}
          ${opts.length ? `<select class="input" id="r-f-status" style="max-width:130px"><option value="">全部状态</option>${opts.map(o => `<option>${esc(o)}</option>`).join("")}</select>` : ""}
          <button class="btn sm ghost" id="r-f-clear">清空筛选</button>
          <span class="small muted" id="r-count"></span>
          <button class="btn sm primary" data-new="${t}" style="margin-left:auto">+ 新增一条</button>
        </div>
        <div class="small muted mt8">${hint}</div>
      </div>`;

    const tbl = (head, bodyId, cols) => `<div class="table-wrap"><table class="data"><thead><tr>${head}</tr></thead><tbody id="${bodyId}">${cols}</tbody></table></div>`;

    const paint = (data, filterFn, renderRows, emptyText, ncol) => {
      const q = ($("#r-q") && $("#r-q").value || "").trim().toLowerCase();
      const fcolv = $("#r-f-college") ? $("#r-f-college").value : "";
      const fst = $("#r-f-status") ? $("#r-f-status").value : "";
      const out = data.filter(r => filterFn(r, q, fcolv, fst));
      const body = $("#roster-body");
      if (body) body.innerHTML = out.length ? renderRows(out) : `<tr><td colspan="${ncol}" class="muted" style="text-align:center;padding:24px">${emptyText}</td></tr>`;
      const c = $("#r-count");
      if (c) c.textContent = out.length === data.length ? `共 ${data.length} 条` : `筛选出 ${out.length} 条 / 全部 ${data.length} 条`;
    };

    try {
      if (t === "teachers") {
        const d = await api("/api/teachers");
        const data = d.rows || [];
        box.innerHTML = bar + tbl("<th>工号</th><th>姓名</th><th>学院</th><th>职称</th><th class='center'>状态</th><th class='center' style='width:140px'>操作</th>", "roster-body", "");
        const draw = (arr) => arr.map(r => `<tr><td class="cell-strong">${esc(r.tid)}</td><td>${esc(r.name)}</td><td class="small">${esc(r.college)}</td><td class="small">${esc(r.title || "—")}</td><td class="center small">${esc(r.status)}</td><td class="center nowrap"><button class="btn sm" data-edit="teachers" data-key="${esc(r.tid)}">编辑</button> <button class="btn sm danger" data-del="teachers" data-key="${esc(r.tid)}">删除</button></td></tr>`).join("");
        const doPaint = () => paint(data, (r, q, c, s) => (!q || (r.tid + r.name + (r.college || "")).toLowerCase().includes(q)) && (!c || r.college === c) && (!s || r.status === s), draw, "没有匹配的教师", 6);
        doPaint();
        ["r-q"].forEach(id => { const el = $("#" + id); if (el) el.addEventListener("input", doPaint); });
        ["r-f-college", "r-f-status"].forEach(id => { const el = $("#" + id); if (el) el.addEventListener("change", doPaint); });
        const cl = $("#r-f-clear"); if (cl) cl.addEventListener("click", () => { $("#r-q").value = ""; $("#r-f-college").value = ""; $("#r-f-status").value = ""; doPaint(); });
      } else if (t === "informants") {
        const d = await api("/api/informants");
        const data = d.rows || [];
        box.innerHTML = bar + tbl("<th>学号</th><th>姓名</th><th>学院</th><th>班级</th><th class='center'>状态</th><th class='center' style='width:210px'>操作</th>", "roster-body", "");
        const draw = (arr) => arr.map(r => `<tr><td class="cell-strong">${esc(r.sid)}</td><td>${esc(r.name)}</td><td class="small">${esc(r.college)}</td><td class="small">${esc(r.class_name || "—")}</td><td class="center small">${esc(r.status)}</td><td class="center nowrap"><button class="btn sm" data-edit="informants" data-key="${esc(r.sid)}">编辑</button> <button class="btn sm" data-rpw="${esc(r.sid)}" data-name="${esc(r.name)}">重置密码</button>${isCollege ? "" : ` <button class="btn sm danger" data-del="informants" data-key="${esc(r.sid)}">删除</button>`}</td></tr>`).join("");
        const doPaint = () => paint(data, (r, q, c, s) => (!q || (r.sid + r.name + (r.class_name || "") + (r.college || "")).toLowerCase().includes(q)) && (!c || r.college === c) && (!s || r.status === s), draw, "没有匹配的信息员", 6);
        doPaint();
        const qe = $("#r-q"); if (qe) qe.addEventListener("input", doPaint);
        ["r-f-college", "r-f-status"].forEach(id => { const el = $("#" + id); if (el) el.addEventListener("change", doPaint); });
        const cl = $("#r-f-clear"); if (cl) cl.addEventListener("click", () => { $("#r-q").value = ""; $("#r-f-college").value = ""; $("#r-f-status").value = ""; doPaint(); });
      } else if (t === "stations") {
        const d = await api("/api/stations");
        const data = d.rows || [];
        box.innerHTML = bar + tbl("<th>工号</th><th>姓名</th><th>学院</th><th class='center'>状态</th><th>手机</th><th class='center' style='width:230px'>操作</th>", "roster-body", "");
        const draw = (arr) => arr.map(r => `<tr><td class="cell-strong">${esc(r.tid)}</td><td>${esc(r.name)}</td><td class="small">${esc(r.college)}</td><td class="center small">${esc(r.status)}</td><td class="small muted">${esc(r.phone || "—")}</td><td class="center nowrap"><button class="btn sm" data-edit="stations" data-key="${esc(r.tid)}">编辑</button> <button class="btn sm" data-spw="${esc(r.tid)}" data-name="${esc(r.name)}">重置密码</button>${isCollege ? "" : ` <button class="btn sm danger" data-del="stations" data-key="${esc(r.tid)}">删除</button>`}</td></tr>`).join("");
        const doPaint = () => paint(data, (r, q, c, s) => (!q || (r.tid + r.name + (r.college || "")).toLowerCase().includes(q)) && (!c || r.college === c) && (!s || r.status === s), draw, "没有匹配的站长", 6);
        doPaint();
        const qe = $("#r-q"); if (qe) qe.addEventListener("input", doPaint);
        ["r-f-college", "r-f-status"].forEach(id => { const el = $("#" + id); if (el) el.addEventListener("change", doPaint); });
        const cl = $("#r-f-clear"); if (cl) cl.addEventListener("click", () => { $("#r-q").value = ""; if ($("#r-f-college")) $("#r-f-college").value = ""; if ($("#r-f-status")) $("#r-f-status").value = ""; doPaint(); });
      } else if (t === "teaching") {
        const d = await api("/api/teaching");
        const data = d.rows || [];
        box.innerHTML = bar + tbl("<th>工号</th><th>教师</th><th>课程</th><th>班级</th><th>学期</th><th class='center' style='width:120px'>操作</th>", "roster-body", "");
        const draw = (arr) => arr.map(r => `<tr><td>${esc(r.tid)}</td><td>${esc(r.teacher)}</td><td class="cell-strong">${esc(r.course)}</td><td class="small">${esc(r.class_name)}</td><td class="small muted">${esc(r.term || "—")}</td><td class="center nowrap"><button class="btn sm" data-edit="teaching" data-key="${r.id}">编辑</button> <button class="btn sm danger" data-del="teaching" data-key="${r.id}">删除</button></td></tr>`).join("");
        const doPaint = () => paint(data, (r, q) => !q || (r.tid + r.teacher + r.course + r.class_name).toLowerCase().includes(q), draw, "没有匹配的任课关系", 6);
        doPaint();
        const qe = $("#r-q"); if (qe) qe.addEventListener("input", doPaint);
        const cl = $("#r-f-clear"); if (cl) cl.addEventListener("click", () => { $("#r-q").value = ""; doPaint(); });
      } else if (t === "classes") {
        const d = await api("/api/classes");
        const data = d.rows || [];
        box.innerHTML = bar + tbl("<th>学院</th><th>班级</th><th>班主任</th><th>信息员</th><th class='num'>人数</th><th class='center' style='width:120px'>操作</th>", "roster-body", "");
        const draw = (arr) => arr.map(r => `<tr><td class="small">${esc(r.college)}</td><td class="cell-strong">${esc(r.class_name)}</td><td>${esc(r.head_teacher || "—")}</td><td class="small">${esc(r.informant_name || r.informant_sid || "—")}</td><td class="num">${r.students || "—"}</td><td class="center nowrap"><button class="btn sm" data-edit="classes" data-key="${r.id}">编辑</button> <button class="btn sm danger" data-del="classes" data-key="${r.id}">删除</button></td></tr>`).join("");
        const doPaint = () => paint(data, (r, q, c) => (!q || (r.college + r.class_name + (r.head_teacher || "")).toLowerCase().includes(q)) && (!c || r.college === c), draw, "没有匹配的班级", 6);
        doPaint();
        const qe = $("#r-q"); if (qe) qe.addEventListener("input", doPaint);
        const cs = $("#r-f-college"); if (cs) cs.addEventListener("change", doPaint);
        const cl = $("#r-f-clear"); if (cl) cl.addEventListener("click", () => { $("#r-q").value = ""; if ($("#r-f-college")) $("#r-f-college").value = ""; doPaint(); });
      } else {
        const d = await api("/api/feedback/pending");
        box.innerHTML = `
          <div class="card-pad row between" style="border-bottom:1px solid var(--line-soft)">
            <div class="small muted">共 ${d.count} 条待归集；归集后自动生成一个批次并完成判定。</div>
            <button class="btn sm primary" id="do-collect" ${d.count ? "" : "disabled"}>立即归集</button></div>
          <table class="data"><thead><tr><th>学号</th><th>姓名</th><th>课程</th><th>教师</th><th>上课地点</th><th>提交时间</th><th class="center">状态</th></tr></thead><tbody>
          ${d.rows.length ? d.rows.map(r => `<tr><td>${esc(r.sid)}</td><td>${esc(r.sname)}</td><td class="cell-strong">${esc(r.course)}</td><td>${esc(r.teacher)}</td><td class="small muted">${esc(r.class_place || "—")}</td><td class="small muted">${esc(r.submit_time)}</td><td class="center"><span class="badge info">待归集</span></td></tr>`).join("") : `<tr><td colspan="7" class="muted" style="text-align:center;padding:24px">没有待归集的页面提交</td></tr>`}
          </tbody></table>`;
        const btn = $("#do-collect");
        if (btn) btn.addEventListener("click", async () => {
          try {
            const r = await api("/api/feedback/collect", { method: "POST" });
            toast(`已归集 ${r.ok} 条，生成批次 ${r.batch_id}`);
            await refreshScopeOpts();
            await loadTab("pending");
          } catch (e) { toast(e.message, true); }
        });
      }
    } catch (e) { box.innerHTML = `<div class="card-pad muted">加载失败：${esc(e.message)}</div>`; }
  };

  const listUrl = { teachers: "/api/teachers", informants: "/api/informants", stations: "/api/stations",
    teaching: "/api/teaching", classes: "/api/classes" };
  const findRow = async (tabKey, key) => {
    const d = await api(listUrl[tabKey]);
    const kk = ROSTER_FORMS[tabKey].key;
    return (d.rows || []).find(r => String(r[kk]) === String(key)) || null;
  };
  if (!v.dataset.rosterBound) {
    v.dataset.rosterBound = "1";
    v.addEventListener("click", async (e) => {
      const sp = e.target.closest("[data-spw]");
      if (sp) {
        if (!confirm(`将站长「${sp.dataset.name || sp.dataset.spw}」的登录密码重置为工号 ${sp.dataset.spw}？`)) return;
        try {
          const r = await api(`/api/stations/${encodeURIComponent(sp.dataset.spw)}/reset-password`, { method: "POST" });
          toast(r.account_created ? `已开通账号，初始密码 ${r.password}` : `密码已重置为 ${r.password}，首次登录需改密`);
        } catch (err) { toast(err.message, true); }
        return;
      }
      const rp = e.target.closest("[data-rpw]");
      if (rp) {
        if (!confirm(`将「${rp.dataset.name || rp.dataset.rpw}」的登录密码重置为学号 ${rp.dataset.rpw}？`)) return;
        try {
          const r = await api(`/api/informants/${encodeURIComponent(rp.dataset.rpw)}/reset-password`, { method: "POST" });
          toast(r.account_created ? `已开通账号，初始密码 ${r.password}` : `密码已重置为 ${r.password}，首次登录需改密`);
        } catch (err) { toast(err.message, true); }
        return;
      }
      const ed = e.target.closest("[data-edit]");
      if (ed) {
        try {
          const row = await findRow(ed.dataset.edit, ed.dataset.key);
          if (row) openRosterForm(ed.dataset.edit, row, () => renderRoster(v));
        } catch (err) { toast(err.message, true); }
        return;
      }
      const dl = e.target.closest("[data-del]");
      if (dl) {
        const f = ROSTER_FORMS[dl.dataset.del];
        if (!confirm(`确认删除「${dl.dataset.key}」这条${f.title}记录？此操作不可撤销。`)) return;
        try {
          await api(`${f.url}/${encodeURIComponent(dl.dataset.key)}`, { method: "DELETE" });
          toast("已删除");
          if (dl.dataset.del === "informants") markDataDirty();
          await renderRoster(v);
        } catch (err) { toast(err.message, true); }
        return;
      }
      const nw = e.target.closest("[data-new]");
      if (nw) openRosterForm(nw.dataset.new, null, () => renderRoster(v));
    });
  }

  $$("[data-tab]", v).forEach(b => b.addEventListener("click", async () => {
    $$("[data-tab]", v).forEach(x => x.classList.remove("primary"));
    b.classList.add("primary");
    await loadTab(b.dataset.tab);
  }));
  $$("[data-imp]", v).forEach(b => b.addEventListener("click", () => {
    S.roster.importTarget = b.dataset.imp;
    $("#r-file").click();
  }));
  const rf = $("#r-file");
  if (rf) rf.addEventListener("change", async e => {
    const f = e.target.files[0]; if (!f) return;
    const target = S.roster.importTarget;
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api(`/api/${target}/import`, { method: "POST", body: fd });
      const extra = (r.accounts_created != null)
        ? `；账号：新建 ${r.accounts_created}、对齐 ${r.accounts_updated || 0}、停用 ${r.accounts_disabled || 0}`
        : "";
      toast(`导入完成：${r.ok} 条${r.error_count ? `，跳过 ${r.error_count}` : ""}${extra}`);
      if (target === "informants") markDataDirty();
      await renderRoster(v);
    } catch (err) { toast(err.message, true); }
  });
  const gen = $("#gen-accounts");
  if (gen) gen.addEventListener("click", async () => {
    try {
      const pre = await api("/api/users/sync-roster", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dry_run: true }) });
      const msg = `名册同步：补建 ${pre.created_count} 个、对齐 ${pre.updated_count} 个、停用 ${pre.disabled_count} 个`
        + (pre.conflict_count ? `，${pre.conflict_count} 个学号与非信息员账号冲突已跳过` : "");
      if (!pre.created_count && !pre.updated_count && !pre.disabled_count) return toast("账号与名册已完全一致");
      if (!confirm(msg + "。确认执行？")) return;
      const r = await api("/api/users/sync-roster", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}) });
      toast(`同步完成：补建 ${r.created_count}、对齐 ${r.updated_count}、停用 ${r.disabled_count}`);
      await renderRoster(v);
    } catch (e) { toast(e.message, true); }
  });

  await loadTab(tab);
}

boot().catch(e => { $("#view").innerHTML = `<div class="card card-pad"><b>启动失败：</b>${esc(e.message)}</div>`; });


/* ---------------------------------------------------------------- 通用统计图 */
function hBarChart(items) {
  if (!items || !items.length) return `<div class="muted small">暂无数据</div>`;
  const max = Math.max(...items.map(i => i.value), 1);
  return `<div class="hchart">${items.map((it, i) => `
    <div class="hrow" title="${esc(it.label)}：${esc(it.text ?? it.value)}">
      <span class="hl">${esc(it.label)}</span>
      <span class="hb"><i style="width:${Math.max(2, it.value / max * 100)}%;background:${it.color || (i < 3 ? "#1f4e79" : "#5b93c4")}"></i></span>
      <span class="hv">${esc(it.text ?? it.value)}</span>
    </div>`).join("")}</div>`;
}

function vBarChart(items) {
  if (!items || !items.length) return `<div class="muted small">暂无数据</div>`;
  const max = Math.max(...items.map(i => i.value), 1);
  return `<div class="vchart">${items.map(it => `
    <div class="vcol" title="${esc(it.label)}：${esc(it.text ?? it.value)}">
      <div class="vv">${esc(it.text ?? it.value)}</div>
      <div class="vb"><i style="height:${Math.max(2, it.value / max * 100)}%;background:${it.color || "#2c6fa8"}"></i></div>
      <div class="vl">${esc(it.label)}</div>
    </div>`).join("")}</div>`;
}

function lineChart(items) {
  if (!items || !items.length) return `<div class="muted small">暂无数据</div>`;
  const w = 560, h = 232, pl = 42, pr = 16, pt = 18, pb = 34;
  const max = Math.max(...items.map(i => i.value), 1) * 1.18;
  const iw = w - pl - pr, ih = h - pt - pb;
  const X = i => pl + (items.length === 1 ? iw / 2 : iw * i / (items.length - 1));
  const Y = v => pt + ih * (1 - v / (max || 1));
  const grid = [0, .25, .5, .75, 1].map(t => {
    const y = pt + ih * t;
    return `<line x1="${pl}" y1="${y}" x2="${w - pr}" y2="${y}" stroke="#e9eff5"/>
      <text x="${pl - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="#93a3b3">${(max * (1 - t)).toFixed(0)}</text>`;
  }).join("");
  const path = items.map((it, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(it.value).toFixed(1)}`).join(" ");
  const area = `${path} L${X(items.length - 1).toFixed(1)},${pt + ih} L${pl},${pt + ih} Z`;
  const dots = items.map((it, i) => `<circle cx="${X(i).toFixed(1)}" cy="${Y(it.value).toFixed(1)}" r="3.4" fill="#fff" stroke="#1f4e79" stroke-width="2"><title>${esc(it.label)}：${esc(it.text ?? it.value)}</title></circle>`).join("");
  const labels = items.map((it, i) => `<text x="${X(i).toFixed(1)}" y="${h - 12}" text-anchor="middle" font-size="10" fill="#8193a5">${esc(it.label)}</text>`).join("");
  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block">
    ${grid}
    <defs><linearGradient id="lgArea" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2c6fa8" stop-opacity=".22"/><stop offset="1" stop-color="#2c6fa8" stop-opacity="0"/></linearGradient></defs>
    <path d="${area}" fill="url(#lgArea)"/>
    <path d="${path}" fill="none" stroke="#1f4e79" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>
    ${dots}${labels}</svg>`;
}


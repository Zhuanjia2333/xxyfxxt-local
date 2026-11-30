# -*- coding: utf-8 -*-
"""学期分析总结报告（Markdown），可直接粘进 Word 或飞书文档再排版。"""
from __future__ import annotations

import re
import time


def _p(x):
    return f"{x*100:.1f}%"


def build_report(res: dict, ledger: dict | None = None) -> str:
    m, c, g = res["metrics"], res["colleges"], res["informants"]
    ledger = ledger or {}
    term = m.get("term") or "本期"
    top = m["top_issues"]
    ru = (res.get("config") or {}).get("rules") or {}
    j = ru.get("judge", {})
    q = ru.get("quality", {})
    wq = q.get("weights", {})
    ip = ru.get("informant", {})
    lim = m.get("limits", {})
    VMAX, CMAX = lim.get("verify", 62), lim.get("current", 84)
    LED, BON = lim.get("ledger", 16), lim.get("bonus", 5)
    low3 = c.nsmallest(3, "verify_score")
    high3 = c.nlargest(3, "verify_score")
    lines = []
    agg = bool((res.get("meta") or {}).get("aggregate"))
    if agg:
        lines.append(f"# 学生信息员随堂评教反馈质量分析报告（{term}）")
    else:
        lines.append(f"# {term}学生信息员随堂评教反馈质量分析报告")
    lines.append("")
    lines.append(f"教育督导中心　{time.strftime('%Y年%m月%d日')}")
    lines.append("")
    lines.append("## 一、总体情况")
    lines.append("")
    scope_txt = (f"统计范围内（{term}，提交时间 {m.get('date_from','—')} 至 {m.get('date_to','—')}）共收到"
                 if agg else "本期共收到")
    lines.append(f"{scope_txt}随堂评教反馈 {m['records']:,} 条，涉及学生信息员 {m['informants']} 人（按一班一名计 {m['classes']} 个班级）、"
                 f"被评教师 {m['teachers']} 人、课程 {m['courses']} 门、信息员所属学院 {m['colleges']} 个。"
                 f"经逐条判定，有效 {m['valid']:,} 条，有效率 {_p(m['rate'])}；无效 {m['invalid']:,} 条，占 {_p(1-m['rate'])}。"
                 f"质量分级为 A—优质 {m['A']} 条、B—合格 {m['B']} 条、C—基本合格 {m['C']} 条、D—无效 {m['D']} 条。")
    lines.append("")
    lines.append(f"从履职节奏看，课后 7 日内提交占 {_p(m['within7_rate'])}，早于上课时间提交 {m['early']:,} 条（{_p(m['early_rate'])}）；"
                 f"存在“单日提交≥10 条且占个人总量≥50%”突击填报行为的信息员占 {_p(m['batch_share'])}。"
                 f"说明反馈总体可用，但**“先填后听、集中补填”的问题仍然明显**。")
    lines.append("")
    lines.append("## 二、无效反馈的结构")
    lines.append("")
    lines.append("| 无效主因 | 条数 | 占无效反馈 | 占全部反馈 |")
    lines.append("| --- | ---: | ---: | ---: |")
    for i in top:
        lines.append(f"| {i['name']} | {i['count']} | {_p(i['share'])} | {_p(i['count']/max(1,m['records']))} |")
    lines.append(f"| 合计 | {m['invalid']} | 100.0% | {_p(m['invalid']/max(1,m['records']))} |")
    lines.append("")
    lines.append(f"整段与他人文字完全相同且≥{j.get('dup_invalid', 3)} 次的反馈 {m['dup_rows']} 条，涉及 {m['dup_persons']} 名信息员，单条最多重复 {m['dup_max']} 次；"
                 f"同一信息员对同一课程重复提交同一文本 {m['self_dup']} 条。前三位主因合计占无效反馈的 "
                 f"{sum(i['share'] for i in top[:3])*100:.1f}%，其中**“篇幅不足、要素单一、整段照搬”属于最易通过系统校验和培训解决的类型**。")
    lines.append("")
    lines.append("## 三、信息员所属学院比较")
    lines.append("")
    lines.append(f"| 信息员学院 | 信息员 | 条数 | 有效率 | 模板重复率 | 零有效人数 | 7日内提交 | 考核可核验({VMAX:g}) |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for _, r in c.iterrows():
        lines.append(f"| {r.college} | {int(r.informants)} | {int(r.records)} | {_p(r.rate)} | {_p(r.duprate)} | "
                     f"{int(r.zero)} | {_p(r.within7)} | {r.verify_score:.1f} |")
    lines.append("")
    lines.append(f"考核可核验项排名前三为：" + "、".join(f"{r.college}（{r.verify_score:.1f}分）" for _, r in high3.iterrows()) +
                 "；后三位为：" + "、".join(f"{r.college}（{r.verify_score:.1f}分）" for _, r in low3.iterrows()) +
                 "。差距主要集中在模板重复率、零有效信息员人数和按时提交率三项，均属学院可直接管理的环节。")
    lines.append("")
    lines.append("## 四、信息员履职")
    lines.append("")
    lv = m["levels"]
    iw_sum = sum(float(v) for v in (ru.get("informant", {}).get("weights") or {}).values())
    lines.append(f"按综合得分（{iw_sum:g} 分，六维指标）评定：优秀 {lv.get('优秀', 0)} 人、良好 {lv.get('良好', 0)} 人、"
                 f"合格 {lv.get('合格', 0)} 人、不合格 {lv.get('不合格', 0)} 人；优秀名额按 {ip.get('quota_rate', .15)*100:.0f}% 测算、"
                 f"每院保底 {ip.get('min_per_college', 0):g} 名，共 {m['quota_sum']} 个。")
    zero = g[g["valid"] == 0].sort_values("college")
    if len(zero):
        lines.append("")
        lines.append("全部反馈判为无效的信息员 " + str(len(zero)) + " 人（" +
                     "、".join(f"{r['信息员姓名']}（{r.college}，{int(r['n'])}条）" for _, r in zero.iterrows()) +
                     "），应按“约谈—限期整改—更换补位”处理。")
    tr = res.get("teacher_records")
    if tr is not None and len(tr) and "任课教师姓名" in tr.columns:
        lines.append("")
        lines.append("## 附：本院任课教师被评情况")
        lines.append("")
        vs = int((tr["valid"] == "有效").sum()) if "valid" in tr.columns else 0
        lines.append(f"本院任课教师中有 {tr['任课教师姓名'].nunique()} 人被学生评教，涉及反馈 {len(tr):,} 条"
                     f"（含外院学生报送），有效 {vs:,} 条，有效率 {_p(vs / max(1, len(tr)))}。"
                     "该部分仅作本院掌握教师课堂反馈的参考，不并入学院考核按信息员所属学院的归集口径。")

    lines.append("")
    lines.append("## 五、学院考核试算")
    lines.append("")
    lines.append(f"按满分 100 分＋加分 {BON:g} 分的标准，本期系统可核验 {VMAX:g} 分，暂缓项 {lim.get('suspended', 22):g} 分因班级台账未固定、系统未开通回复功能暂按满分统一计，"
                 f"台账 {LED:g} 分与加分 {BON:g} 分待学院报送材料后录入，因此当期可比较口径为 {VMAX:g} 分。")
    lines.append("")
    lines.append(f"| 排名 | 二级学院 | 可核验({VMAX:g}) | 当期合计({CMAX:g}) | 台账({LED:g}) | 加分({BON:g}) | 试算总分 | 等次 |")
    lines.append("| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for i, (_, r) in enumerate(c.iterrows(), 1):
        led = ledger.get(r.college, {})
        total = r.current_total + led.get("ledger", 0) + led.get("bonus", 0)
        lines.append(f"| {i} | {r.college} | {r.verify_score:.1f} | {r.current_total:.1f} | "
                     f"{led.get('ledger', 0):.1f} | {led.get('bonus', 0):.1f} | {total:.1f} | {r.exam_level} |")
    lines.append("")
    lines.append("## 六、问题与建议")
    lines.append("")
    lines.append("（一）反馈内容模板化、期末集中补填的问题仍然突出。整段重复与突击填报高度重合，**建议实行导出即判、当场退回重填**，并在系统中增加有效字数、课程匹配、提交时间窗三项校验。")
    lines.append("（二）对全部反馈无效的信息员实行一人一策。由所属学院约谈并限期一个月整改，连续两学期不合格的按程序更换，空缺岗位两周内补齐。")
    lines.append("（三）将可核验指标纳入学院日常管理。有效率、模板重复率、零有效人数、按时提交率按月通报，避免期末一次性追责。")
    lines.append("（四）补齐两项制度空白。一是固定班级台账，使配备率可核算；二是开通回复功能，使收集、核实、整改、销号形成闭环。")
    lines.append("（五）严格把握判定结果的使用边界。无效反馈不作为教师评价依据；有效反馈反映的问题按教学问题流程转办，避免信息员与被评教师对立。")
    lines.append("")
    lines.append("## 附：口径说明")
    lines.append("")
    lines.append(f"1. 有效性判定：硬性无效（有效字数＜{j.get('min_chars', 15)} 字、敷衍表述、教师口吻、教学要素＜{j.get('min_cats', 1)} 类、"
                 f"与他人整段相同≥{j.get('dup_invalid', 3)} 次、质量分＜{j.get('min_score', 45)} 分）＋质量分五维"
                 f"（篇幅 {wq.get('len', 20)}、要素 {wq.get('cat', 30)}、具体性 {wq.get('spec', 25)}、原创性 {wq.get('orig', 15)}、规范性 {wq.get('norm', 10)}）。"
                 f"以上阈值与分值可在平台「规则配置」调整，本报告按当前参数生成。")
    lines.append("2. 学院归属：以源表“学生信息员学院”为准。学院考核按信息员所属学院归集，不按任课教师单位归集。")
    lines.append("3. 班级数：按“一班一名信息员”暂按学号数计；英语、体育、数学等公共课合班时同一课堂可能有两名分属不同行政班的信息员，"
                 "学号第 5—6 位为专业班段而非行政班号，正式实施时以学院班级台账固定。")
    lines.append("4. 回复记录：系统未开通回复功能，回复率项暂缓计分；优秀名额比例由督导中心每学年发文确定。")
    lines.append("")
    lines.append("> 本报告由教育督导中心信息员评教分析平台生成，数据口径与《学生信息员随堂评教反馈有效性判定办法（试行）》《优秀学生信息员评定办法（试行）》《二级学院学生信息员管理考核标准（试行）》一致。")
    return "\n".join(lines)


def _svg_hbar(items, label_w=150, bar_w=430, row_h=26, color="#2c6fa8"):
    """横向条形图（纯 SVG，打印与浏览器均可渲染）。"""
    if not items:
        return ""
    mx = max(v for _, v, _ in items) or 1
    h = row_h * len(items) + 16
    w = label_w + bar_w + 70
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px;display:block;margin:10px 0">']
    for i, (lab, v, txt) in enumerate(items):
        y = 8 + i * row_h
        bw = max(2, v / mx * bar_w)
        out.append(f'<text x="{label_w - 8}" y="{y + 15}" text-anchor="end" font-size="11" fill="#41566b">{_x(lab)}</text>')
        out.append(f'<rect x="{label_w}" y="{y + 4}" width="{bar_w}" height="13" rx="3" fill="#eef3f8"/>')
        out.append(f'<rect x="{label_w}" y="{y + 4}" width="{bw:.1f}" height="13" rx="3" fill="{color}"/>')
        out.append(f'<text x="{label_w + bar_w + 8}" y="{y + 15}" font-size="11" font-weight="bold" fill="#1f4e79">{_x(txt)}</text>')
    out.append("</svg>")
    return "".join(out)


def _svg_vbar(items, w=620, h=210, bar_w=70):
    """竖向柱状图。items = [(标签, 数值, 颜色)]"""
    if not items:
        return ""
    mx = max(v for _, v, _ in items) or 1
    pad_l, pad_b, pad_t = 34, 34, 22
    ih = h - pad_b - pad_t
    n = len(items)
    step = (w - pad_l - 20) / max(1, n)
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px;display:block;margin:10px 0">']
    for k in range(5):
        y = pad_t + ih * k / 4
        val = mx * (1 - k / 4)
        out.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - 12}" y2="{y:.1f}" stroke="#e9eff5"/>')
        out.append(f'<text x="{pad_l - 6}" y="{y + 4:.1f}" text-anchor="end" font-size="9" fill="#93a3b3">{val:.0f}</text>')
    for i, (lab, v, col) in enumerate(items):
        cx = pad_l + step * (i + 0.5)
        bh = max(2, v / mx * ih)
        x = cx - bar_w / 2
        y = pad_t + ih - bh
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w}" height="{bh:.1f}" rx="4" fill="{col}"/>')
        out.append(f'<text x="{cx:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="11" font-weight="bold" fill="#1f4e79">{v}</text>')
        out.append(f'<text x="{cx:.1f}" y="{h - 12}" text-anchor="middle" font-size="11" fill="#6b7f92">{_x(lab)}</text>')
    out.append("</svg>")
    return "".join(out)


def _svg_donut(items, size=250, center_pct=None):
    """环形图。items = [(标签, 数值)]"""
    items = [(k, v) for k, v in items if v]
    if not items:
        return ""
    total = sum(v for _, v in items) or 1
    cx = cy = size / 2
    r, sw = size * 0.34, size * 0.17
    colors = ["#1f4e79", "#3f7cb0", "#79a9cf", "#a9c6dd", "#ddb673", "#c8786c"]
    import math
    out = [f'<svg viewBox="0 0 {size} {size + 30 + 18 * len(items[:6])}" '
           f'width="100%" style="max-width:{size + 140}px;display:block;margin:10px auto">']
    a0 = -90.0
    for i, (k, v) in enumerate(items):
        frac = v / total
        a1 = a0 + 360 * frac
        la = 1 if frac > 0.5 else 0
        x0 = cx + r * math.cos(math.radians(a0)); y0 = cy + r * math.sin(math.radians(a0))
        x1 = cx + r * math.cos(math.radians(a1)); y1 = cy + r * math.sin(math.radians(a1))
        out.append(f'<path d="M {x0:.2f} {y0:.2f} A {r} {r} 0 {la} 1 {x1:.2f} {y1:.2f}" fill="none" '
                   f'stroke="{colors[i % len(colors)]}" stroke-width="{sw}"><title>{_x(k)} {v}（{frac*100:.1f}%）</title></path>')
        a0 = a1
    cp = f"{center_pct:.1f}%" if center_pct is not None else f"{items[0][1]/total*100:.0f}%"
    out.append(f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" font-size="10" fill="#7b8b9c">无效占比</text>')
    out.append(f'<text x="{cx}" y="{cy + 16}" text-anchor="middle" font-size="17" font-weight="bold" fill="#1f4e79">{cp}</text>')
    for i, (k, v) in enumerate(items[:6]):
        yy = size + 12 + i * 18
        out.append(f'<rect x="6" y="{yy - 8}" width="9" height="9" rx="2" fill="{colors[i % len(colors)]}"/>')
        out.append(f'<text x="20" y="{yy}" font-size="10.5" fill="#5b6f82">{_x(k)}　{v} 条（{v/total*100:.1f}%）</text>')
    out.append("</svg>")
    return "".join(out)


def _x(s):
    import html as _h
    return _h.escape(str(s))


def _report_charts(res):
    """按章节准备的图表 HTML。"""
    m, c = res["metrics"], res.get("colleges")
    grade = _svg_vbar([
        ("A 优质", int(m.get("A", 0)), "#2c6fa8"),
        ("B 合格", int(m.get("B", 0)), "#79a9cf"),
        ("C 基本合格", int(m.get("C", 0)), "#ddb673"),
        ("D 无效", int(m.get("D", 0)), "#c8786c"),
    ])
    donut = _svg_donut([(i["name"], i["count"]) for i in (m.get("top_issues") or [])[:6]],
                       center_pct=(1 - float(m.get("rate", 1))) * 100)
    hbar = ""
    if c is not None and len(c):
        rows = c.sort_values("rate", ascending=False).head(10)
        hbar = _svg_hbar([(r.college, float(r.rate) * 100, f"{float(r.rate)*100:.1f}%") for _, r in rows.iterrows()])
    return grade, donut, hbar


def build_html(res: dict, ledger: dict | None = None):
    """简易 HTML 版报告，便于直接打印或发群。"""
    md = build_report(res, ledger)
    import html as _h
    _pat = re.compile(r"\*\*(.+?)\*\*")

    def _md(s):
        return _pat.sub(r"<strong>\1</strong>", _h.escape(str(s)))
    rows = []
    in_table = False
    grade_svg, donut_svg, hbar_svg = _report_charts(res)
    inserts = {}
    if grade_svg:
        inserts["## 一、总体情况"] = ('<div class="chart-wrap">' + grade_svg + "</div>")
        inserts["## 二、无效反馈的结构"] = ('<div class="chart-wrap">' + donut_svg + "</div>") if donut_svg else ""
        inserts["## 三、信息员所属学院比较"] = ('<div class="chart-wrap">' + hbar_svg + "</div>") if hbar_svg else ""
    pending = ""
    for line in md.split("\n"):
        if line.startswith("| "):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            tag = "th" if not in_table else "td"
            if not in_table:
                in_table = True
                rows.append("<table><thead><tr>" + "".join(f"<th>{_md(c)}</th>" for c in cells) + "</tr></thead><tbody>")
            else:
                rows.append("<tr>" + "".join(f"<td>{_md(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            rows.append("</tbody></table>")
            in_table = False
        if line.startswith("# "):
            rows.append(f"<h1>{_md(line[2:])}</h1>")
        elif line.startswith("## "):
            if pending:
                rows.append(pending)
                pending = ""
            pending = inserts.get(line.strip(), "")
            rows.append(f"<h2>{_md(line[3:])}</h2>")
        elif line.startswith("> "):
            rows.append(f"<blockquote>{_md(line[2:])}</blockquote>")
        elif line.strip().startswith("1. ") or line.strip()[:2] in ("2.", "3.", "4.", "5.") or line.strip().startswith(("1.", "2.", "3.", "4.", "5.")):
            rows.append(f"<p class='li'>{_md(line.strip())}</p>")
        elif line.strip():
            rows.append(f"<p>{_md(line)}</p>")
    if in_table:
        rows.append("</tbody></table>")
    if pending:
        rows.append(pending)
    body = "\n".join(rows)
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>信息员评教反馈质量分析报告</title>
<style>
body{{font-family:"Microsoft YaHei","PingFang SC",sans-serif;max-width:900px;margin:36px auto;padding:0 24px;color:#262626;line-height:1.8}}
h1{{font-size:24px;color:#1F4E79;border-bottom:2px solid #1F4E79;padding-bottom:10px}}
h2{{font-size:17px;color:#1F4E79;margin-top:28px}}
table{{border-collapse:collapse;width:100%;margin:12px 0;font-size:13px}}
th{{background:#1F4E79;color:#fff;padding:8px;border:1px solid #d9d9d9}}
td{{padding:7px 8px;border:1px solid #e5e5e5}}
tr:nth-child(even) td{{background:#fafbfc}}
blockquote{{border-left:3px solid #1F4E79;margin:16px 0;padding:8px 14px;background:#f5f8fb;color:#595959;font-size:13px}}
p.li{{margin:6px 0;padding-left:8px}}
.chart-wrap{{margin:10px 0 16px;border:1px solid #eef2f6;border-radius:8px;padding:8px 12px;background:#fcfdfe}}
.chart-wrap svg{{max-width:100%}}
@media print{{body{{margin:0}}.chart-wrap{{break-inside:avoid;page-break-inside:avoid}}}}
</style></head><body>{body}</body></html>"""


def build_print_html(res: dict, ledger: dict | None = None) -> str:
    """打印视图：打开即调起系统打印对话框（可选打印机、纸张与份数）。"""
    html = build_html(res, ledger)
    style = """
<style>
@page{size:A4;margin:18mm 16mm}
body{max-width:none;margin:0;padding:0;font-size:13px}
h2{page-break-after:avoid}
tr{page-break-inside:avoid}
@media screen{body{margin:28px auto;max-width:900px;padding:0 24px}}
</style>"""
    script = """
<div id="print-tip" style="position:fixed;right:18px;top:18px;background:#1F4E79;color:#fff;
padding:9px 14px;border-radius:8px;font:13px 微软雅黑,sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.18)">
打印对话框未出现？点此 <button onclick="window.print()" style="margin-left:6px;border:0;border-radius:6px;
padding:3px 10px;background:#fff;color:#1F4E79;cursor:pointer">打印</button></div>
<script>
window.addEventListener("load", function () {
  var t = document.getElementById("print-tip");
  setTimeout(function () { try { window.print(); } catch (e) {} }, 350);
  window.addEventListener("afterprint", function () { if (t) t.style.display = "none"; });
});
</script>"""
    return html.replace("</head>", style + "</head>").replace("</body>", script + "</body>")

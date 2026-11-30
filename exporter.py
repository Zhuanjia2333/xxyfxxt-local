# -*- coding: utf-8 -*-
"""Excel 导出：一个批次一份工作簿，七个工作表，版式按部门既有报表习惯（A4 横向、首行冻结）。"""
from __future__ import annotations

import io
import os

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "1F4E79"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
TITLE_FONT = Font(name="微软雅黑", size=14, bold=True, color=NAVY)
SUB_FONT = Font(name="微软雅黑", size=9.5, color="595959")
HEAD_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=9.5, color="262626")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _sheet(wb, title, subtitle, headers, widths, rows, freeze=True, align_center=None, pct_cols=(), num_cols=()):
    ws = wb.create_sheet(title=title[:31])
    ws.sheet_view.showGridLines = False
    ws.append([title])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    c = ws.cell(1, 1)
    c.font = TITLE_FONT
    c.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28
    ws.append([subtitle])
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    ws.cell(2, 1).font = SUB_FONT
    ws.row_dimensions[2].height = 18
    ws.append(headers)
    hr = 3
    for i, h in enumerate(headers, 1):
        cell = ws.cell(hr, i)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[hr].height = 30

    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, max_col=len(headers)):
        for cell in row:
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        if align_center:
            for idx in align_center:
                row[idx - 1].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]
    for i in pct_cols:
        for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, min_col=i, max_col=i):
            for cell in row:
                cell.number_format = "0.0%"
    for i in num_cols:
        for row in ws.iter_rows(min_row=hr + 1, max_row=ws.max_row, min_col=i, max_col=i):
            for cell in row:
                cell.number_format = "0.0"
    if freeze:
        ws.freeze_panes = ws.cell(hr + 1, 1)
    ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(headers))}{ws.max_row}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = f"{hr}:{hr}"
    return ws


def build_xlsx(res: dict, ledger: dict | None = None, template: str = "full") -> bytes:
    m, df, g, c = res["metrics"], res["records"], res["informants"], res["colleges"]
    ledger = ledger or {}
    wb = Workbook()
    wb.remove(wb.active)
    term = m.get("term") or "未命名批次"

    # 01 说明与口径
    ws = wb.create_sheet("01 说明与口径")
    ws.sheet_view.showGridLines = False
    ws["A1"] = "教育督导中心信息员评教分析平台——反馈质量分析"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:B1")
    cfg = res["config"]
    ru = cfg.get("rules") or {}
    j = ru.get("judge", {})
    q = ru.get("quality", {})
    wq = q.get("weights", {})
    gr = q.get("grade", {})
    ip = ru.get("informant", {})
    cp = ru.get("college", {})
    lim = m.get("limits", {})
    lines = [
        ("统计学期", term),
        ("数据来源", f"信息员反馈系统导出，共 {m['records']:,} 条，提交时间 {res['records']['提交时间'].min()} 至 {res['records']['提交时间'].max()}"),
        ("学院归属", "以源表“学生信息员学院”为准；学院考核按信息员所属学院归集"),
        ("判定口径", f"六项硬性无效＋质量分门槛：有效字数＜{j.get('min_chars', 15)}字、敷衍表述、教师口吻、"
                     f"教学要素＜{j.get('min_cats', 1)}类、与他人整段相同≥{j.get('dup_invalid', 3)}次、"
                     f"质量分＜{j.get('min_score', 45)}分"),
        ("质量分构成", f"篇幅{wq.get('len', 20)}＋要素维度{wq.get('cat', 30)}＋具体性{wq.get('spec', 25)}"
                       f"＋原创性{wq.get('orig', 15)}＋规范性{wq.get('norm', 10)}，满分100"),
        ("质量等级", f"A-优质≥{gr.get('A', 85)}；B-合格{gr.get('B', 70)}—{gr.get('A', 85) - 0.1:g}；"
                     f"C-基本合格{gr.get('C', 45)}—{gr.get('B', 70) - 0.1:g}；D-无效"),
        ("班级数口径", "信息员由各班学习委员担任，按“一班一名信息员”暂按学号数计；公共课合班时同一课堂可能有两名分属不同行政班的信息员；学号第5—6位为专业班段，不是行政班号，正式实施时以学院班级台账固定"),
        ("配备率口径", "实际配备接近100%，暂按满分统一计，不形成院际差异"),
        ("回复记录", "系统未开通回复功能，默认无回复，“4.1 回复率”10分暂缓计分"),
        ("优秀名额", f"比例由督导中心每学年发文确定，当前按 {ip.get('quota_rate', .15)*100:.0f}% 测算，"
                     f"每院不足1名按1名，另设每院保底 {ip.get('min_per_college', 0):g} 名，合计 {m['quota_sum']} 名；"
                     f"优秀门槛 得分≥{ip.get('excellent', {}).get('score', 85)}、"
                     f"有效率≥{ip.get('excellent', {}).get('rate', 85)}%、有效≥{ip.get('excellent', {}).get('valid', 10)}条"),
        ("重复判定", f"与他人逐字完全相同≥{j.get('dup_invalid', 3)}次判无效；相同2次仍有效，原创性维度降为"
                     f"{q.get('orig', {}).get('dup_soft', 6)}分；同一课程重复提交同一文本再扣{q.get('orig', {}).get('self_dup_penalty', 4)}分"),
        ("判定结果", f"有效 {m['valid']:,} 条（{m['rate']*100:.1f}%），无效 {m['invalid']:,} 条（{(1-m['rate'])*100:.1f}%）"),
        ("学院考核", f"满分100＋加分{lim.get('bonus', 5):g}：可核验{lim.get('verify', 62):g}＋暂缓{lim.get('suspended', 22):g}"
                     f"（配备率{cp.get('suspended', {}).get('equip', 12):g}、回复率{cp.get('suspended', {}).get('reply', 10):g}）"
                     f"＋台账{lim.get('ledger', 16):g}；本期可比较口径为{lim.get('verify', 62):g}分；以上分值均可在「规则配置」调整"),
        ("数据用途", "用于信息员评定与学院考核；无效反馈不作为教师评价依据"),
    ]
    for i, (k, v) in enumerate(lines, start=3):
        ws.cell(i, 1, k).font = Font(name="微软雅黑", size=10, bold=True, color=NAVY)
        ws.cell(i, 2, v).font = BODY_FONT
        ws.cell(i, 2).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 34
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 110
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1

    # 02 学院汇总
    rows = []
    for _, r in c.iterrows():
        rows.append([r.college, int(r.informants), int(r.records), int(r.valid), int(r.invalid),
                     round(r.rate, 4), round(r.duprate, 4), int(r.zero), round(r.within7, 4),
                     round(r.valid_per_capita, 1), round(r.avgscore, 1),
                     round(r.verify_score, 1), round(r.current_total, 1), r.exam_level])
    rows.append(["合计", int(c.informants.sum()), int(c.records.sum()), int(c.valid.sum()), int(c.invalid.sum()),
                 round(m["rate"], 4), round(c.dup.sum() / max(1, c.records.sum()), 4), int(c.zero.sum()),
                 round(m["within7_rate"], 4), round(m["valid"] / max(1, m["informants"]), 1),
                 round(df["score"].mean(), 1), round(c.verify_score.sum(), 1),
                 round(c.current_total.sum(), 1), ""])
    _sheet(wb, "02 学院汇总", f"{term}　各信息员所属学院反馈质量与考核试算", 
           ["信息员学院", "信息员数", "提交条数", "有效条数", "无效条数", "有效率", "模板重复率",
            "零有效人数", "7日内提交率", "人均有效", "平均质量分",
            f"考核可核验({lim.get('verify', 62):g})", f"当期合计({lim.get('current', 84):g})", "等次"],
           [22, 9, 9, 9, 9, 9, 10, 10, 11, 10, 11, 13, 12, 10], rows,
           align_center=[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14], pct_cols=(6, 7, 9))

    # 03 信息员一览
    rows = []
    for _, r in g.iterrows():
        rows.append([r.college, r["信息员姓名"], r["信息员学号"], int(r.n), int(r.valid), int(r.invalid),
                     round(r.rate, 4), int(r.course), int(r.week), round(r.valid_score, 1),
                     round(r.duprate, 4), round(r.constrrate, 4), round(r.earlyrate, 4),
                     round(r.score_total, 1), int(r["rank"]), int(r["quota"]), r["level"]])
    _sheet(wb, "03 信息员一览", f"{term}　信息员履职与评定结果",
           ["信息员学院", "姓名", "学号", "提交条数", "有效条数", "无效条数", "有效率", "覆盖课程",
            "覆盖周次", "有效均分", "模板重复率", "建议占比", "早于上课率", "综合得分", "院内排名", "优秀名额", "等级"],
           [22, 8, 12, 9, 9, 9, 9, 9, 9, 9, 10, 9, 10, 9, 9, 9, 8], rows,
           align_center=[4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], pct_cols=(7, 11, 12, 13))

    # 04 无效清单
    inv = df[df["valid"] == "无效"].sort_values(["college", "信息员学号"])
    rows = []
    for i, (_, r) in enumerate(inv.iterrows(), 1):
        rows.append([i, r.college, r["信息员姓名"], r["信息员学号"], r["任课教师姓名"], r["课程"],
                     r["上课时间"], r["提交时间"], int(r.nchar), int(r.score), r.main_reason, r.reason, r.text[:120]])
    _sheet(wb, "04 无效信息清单", f"{term}　共 {len(inv):,} 条无效反馈，逐条可追溯",
           ["序号", "信息员学院", "信息员", "学号", "任课教师", "课程", "上课时间", "提交时间",
            "有效字数", "质量分", "无效主因", "判定说明", "反馈原文"],
           [6, 20, 9, 12, 10, 24, 20, 18, 8, 8, 20, 34, 60], rows,
           align_center=[1, 4, 9, 10], num_cols=(10,))

    # 05 判定明细
    rows = []
    for _, r in df.iterrows():
        rows.append([r.college, r["信息员姓名"], r["信息员学号"], r["任课教师姓名"], r["课程"],
                     r["上课时间"], r["提交时间"],
                     "" if pd.isna(r.gap) else round(float(r.gap), 1), int(r.nchar), r.catstr,
                     int(r.score), r.grade, r.valid, r.main_reason, r.reason, r.text[:150]])
    _sheet(wb, "05 反馈明细判定", f"{term}　全部 {len(df):,} 条逐条判定结果",
           ["信息员学院", "信息员", "学号", "任课教师", "课程", "上课时间", "提交时间", "提交间隔(天)",
            "有效字数", "要素维度", "质量分", "等级", "结论", "无效主因", "判定说明", "反馈原文"],
           [20, 9, 12, 10, 24, 20, 18, 11, 8, 24, 8, 11, 7, 20, 34, 60], rows,
           align_center=[4, 8, 9, 11, 12, 13], num_cols=(11,))

    # 06 无效主因分布
    rows = [[i["name"], i["count"], i["share"], round(i["count"] / max(1, m["records"]), 4)]
            for i in m["top_issues"]]
    rows.append(["合计", m["invalid"], 1.0, round(m["invalid"] / max(1, m["records"]), 4)])
    _sheet(wb, "06 无效主因分布", f"{term}　无效反馈结构（按主因归类，一条只计一次）",
           ["无效主因", "条数", "占无效反馈", "占全部反馈"],
           [30, 10, 14, 14], rows, align_center=[2, 3, 4], pct_cols=(3, 4))

    # 07 学院考核试算
    rows = []
    for i, (_, r) in enumerate(c.iterrows(), 1):
        led = ledger.get(r.college, {})
        rows.append([i, r.college, int(r.informants), round(r.verify_score, 1), round(r.verify_score / max(1, r.verify_max), 4),
                     round(r.current_total, 1), round(led.get("ledger", 0), 1), round(led.get("bonus", 0), 1),
                     round(r.current_total + led.get("ledger", 0) + led.get("bonus", 0), 1), r.exam_level,
                     round(r.k21, 1), round(r.k22, 1), round(r.k23, 1), round(r.k31, 1),
                     round(r.k32, 1), round(r.k33, 1), round(r.k34, 1)])
    _sheet(wb, "07 学院考核试算", f"{term}　系统可核验{lim.get('verify', 62):g}分＋台账{lim.get('ledger', 16):g}＋"
                                    f"加分{lim.get('bonus', 5):g}（台账分由页面录入）",
           ["排名", "信息员学院", "信息员数", f"可核验得分({lim.get('verify', 62):g})", "得分率",
            f"当期合计({lim.get('current', 84):g})", f"台账分({lim.get('ledger', 16):g})",
            f"加分({lim.get('bonus', 5):g})", "试算总分", "等次", "2.1人均有效", "2.2按时", "2.3突击", "3.1有效率",
            "3.2无效占比", "3.3模板重复", "3.4零有效"],
           [6, 22, 9, 13, 9, 12, 10, 8, 11, 10, 11, 9, 9, 9, 10, 10, 10], rows,
           align_center=[1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], pct_cols=(5,))

    # 08 本院任课教师被评（仅学院视角附带，供学院掌握本院教师课堂反馈）
    tr = res.get("teacher_records")
    if tr is not None and len(tr):
        trows = []
        for i, (tname, sub) in enumerate(tr.groupby(tr["任课教师姓名"].astype(str), dropna=False), 1):
            courses = int(sub["课程"].nunique()) if "课程" in sub.columns else 0
            valid = int((sub["valid"] == "有效").sum()) if "valid" in sub.columns else 0
            n = int(len(sub))
            score = float(sub["score"].mean()) if "score" in sub.columns else 0.0
            ppl = sub["信息员学号"].nunique() if "信息员学号" in sub.columns else 0
            cols = sub["college"].unique().tolist() if "college" in sub.columns else []
            trows.append([i, tname, courses, n, valid, valid / max(1, n), round(score, 1), int(ppl),
                          "、".join(sorted(cols))])
        _sheet(wb, "08 本院任课教师被评",
               f"{term}　本院任课教师被评情况（含外院学生报送，供学院掌握本院教师课堂反馈）",
               ["序号", "任课教师", "课程数", "被评条数", "有效条数", "有效率", "平均质量分", "报送信息员", "信息员学院"],
               [6, 12, 8, 10, 10, 10, 10, 10, 26], trows,
               align_center=(1, 3, 4, 5, 6, 7, 8), pct_cols=(6,), num_cols=(7,))

    # 按模板裁剪工作表（08 附表只要有就保留）
    keep = {
        "brief": ("01", "02", "07"),
        "informant": ("01", "03"),
        "detail": ("01", "04", "05", "06"),
    }.get((template or "full").strip().lower())
    if keep:
        for ws in list(wb.worksheets):
            if ws.title.startswith("08"):
                continue
            if not ws.title.startswith(keep):
                wb.remove(ws)

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def build_source(res: dict) -> bytes:
    """源数据导出：逐条原始上报字段（按当前统计范围/学院视角裁剪）。"""
    df = res.get("records")
    if df is None:
        df = pd.DataFrame()
    cols = [c for c in ("学期", "信息员姓名", "信息员学号", "学生信息员学院", "任课教师姓名",
                        "任课教师工号", "任课教师单位", "课程", "上课时间", "上课地点",
                        "评价内容（主观题）", "提交时间", "回复内容") if c in df.columns]
    if not cols:
        cols = list(df.columns)
    out = df[cols].copy()
    wb = Workbook()
    ws = wb.active
    ws.title = "源数据"
    ws.sheet_view.showGridLines = False
    ws.append([f"信息员评教源数据（{len(out):,} 条）"])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(cols)))
    ws.cell(1, 1).font = TITLE_FONT
    ws.row_dimensions[1].height = 26
    ws.append(cols)
    for c in ws[2]:
        c.font = HEAD_FONT
        c.fill = HEAD_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = BORDER
    for row in out.itertuples(index=False):
        ws.append(["" if (v is None or (isinstance(v, float) and pd.isna(v))) else v for v in row])
    widths = {"评价内容（主观题）": 70, "课程": 26, "上课时间": 24, "提交时间": 20,
              "信息员姓名": 10, "信息员学号": 14, "学生信息员学院": 22, "任课教师姓名": 12,
              "任课教师工号": 12, "任课教师单位": 22, "上课地点": 22, "学期": 22, "回复内容": 20}
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(c, 16)
    for row in ws.iter_rows(min_row=3, max_row=ws.max_row, max_col=len(cols)):
        for cell in row:
            cell.font = BODY_FONT
            cell.alignment = Alignment(vertical="top", wrap_text=False)
    ws.freeze_panes = ws.cell(3, 1)
    ws.auto_filter.ref = f"A2:{get_column_letter(len(cols))}{ws.max_row}"
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def save_xlsx(res, path, ledger=None):
    with open(path, "wb") as f:
        f.write(build_xlsx(res, ledger))
    return path

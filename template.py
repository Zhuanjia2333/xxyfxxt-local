# -*- coding: utf-8 -*-
"""生成信息员评教反馈数据标准模板（可直接导入本平台）。

模板为单行表头，字段顺序固定；「学生信息员学院」提供学院全称下拉，
避免源表按任课教师单位或学号推断造成学院归属错误。
"""
from __future__ import annotations

import io
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

import engine

NAVY = "1F4E79"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
HEAD_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=10, color="262626")
TITLE_FONT = Font(name="微软雅黑", size=16, bold=True, color=NAVY)
SUB_FONT = Font(name="微软雅黑", size=10, color="595959")
NOTE_FONT = Font(name="微软雅黑", size=10, color="7F7F7F")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

COLUMNS = [
    ("学期", 20, "2026-2027学年第一学期"),
    ("信息员姓名", 10, "张明"),
    ("信息员学号", 14, "25020101"),
    ("学生信息员学院", 22, "文旅学院"),
    ("任课教师姓名", 12, "李建国"),
    ("任课教师工号", 12, "T1001"),
    ("课程", 24, "导游业务"),
    ("上课时间", 34, "2026-09-15，第2周，星期二，1-2，弘礼楼201"),
    ("评价内容（主观题）", 60, "本节课讲解导游词的结构，老师用本地酒店案例拆解开场、景点介绍和应急处理三个部分，并让我们分组练习。"),
    ("提交时间", 20, "2026-09-15 12:30:00"),
    ("回复内容", 14, "可空"),
]

FIELD_NOTES = [
    ("学期", "必填", "学年学期全称，与批次归档一致。", "2026-2027学年第一学期"),
    ("信息员姓名", "必填", "学生信息员本人姓名。", "张明"),
    ("信息员学号", "必填", "唯一标识，按文本填写，保留前导零。", "25020101"),
    ("学生信息员学院", "必填", "信息员所属二级学院全称，从下拉列表选择；不得填写任课教师单位。", "文旅学院"),
    ("任课教师姓名", "必填", "被评教师姓名。", "李建国"),
    ("任课教师工号", "必填", "用于区分重名教师，按文本填写。", "T1001"),
    ("课程", "必填", "课程名称，与课表一致。", "导游业务"),
    ("上课时间", "必填", "格式：日期，第N周，星期X，节次，地点。", "2026-09-15，第2周，星期二，1-2，弘礼楼201"),
    ("评价内容（主观题）", "必填", "反馈正文，不少于 15 字；应写明课程、环节、具体表现。", "见示例行"),
    ("提交时间", "必填", "格式：YYYY-MM-DD HH:MM:SS。", "2026-09-15 12:30:00"),
    ("回复内容", "可空", "系统未开通回复功能时留空或填“无”。", "无"),
]


def _colleges():
    return list(dict.fromkeys(engine.COLLEGE_MAP.values()))


def build_template() -> bytes:
    wb = Workbook()

    # ---------------------------------------------------------------- 反馈数据
    ws = wb.active
    ws.title = "反馈数据"
    ws.sheet_view.showGridLines = False
    for i, (name, width, _) in enumerate(COLUMNS, 1):
        cell = ws.cell(1, i, name)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
        ws.column_dimensions[cell.column_letter].width = width
    ws.row_dimensions[1].height = 34
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:K1"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:1"

    # 学号、工号整列设为文本，避免前导零丢失
    for col in ("C", "F"):
        for row in ws[f"{col}2:{col}5000"]:
            for cell in row:
                cell.number_format = "@"

    # 学院下拉
    colleges = _colleges()
    names = wb.create_sheet("学院名单")
    names["A1"] = "学院全称"
    names["A1"].font = HEAD_FONT
    names["A1"].fill = HEAD_FILL
    names["A1"].alignment = Alignment(horizontal="center")
    names.column_dimensions["A"].width = 30
    for i, name in enumerate(colleges, 2):
        names.cell(i, 1, name).font = BODY_FONT
    names["C1"] = "供「反馈数据」D 列下拉选择，请按本校实际学院增删"
    names["C1"].font = NOTE_FONT

    dv = DataValidation(
        type="list",
        formula1=f"=学院名单!$A$2:$A${len(colleges) + 1}",
        allow_blank=True,
        showDropDown=False,
        showErrorMessage=True,
        errorTitle="学院名称不在名单内",
        error="请从下拉列表选择学院全称；如学院新设或更名，请先在「学院名单」中补充。",
        promptTitle="学生信息员学院",
        prompt="填写信息员本人所属学院，不能填任课教师单位。",
    )
    ws.add_data_validation(dv)
    dv.add("D2:D5000")

    # ---------------------------------------------------------------- 填写说明
    doc = wb.create_sheet("填写说明", 0)
    doc.sheet_view.showGridLines = False
    doc.column_dimensions["A"].width = 4
    doc.column_dimensions["B"].width = 22
    doc.column_dimensions["C"].width = 10
    doc.column_dimensions["D"].width = 58
    doc.column_dimensions["E"].width = 32

    doc.merge_cells("B2:E2")
    doc["B2"] = "信息员评教反馈数据标准模板"
    doc["B2"].font = TITLE_FONT
    doc.row_dimensions[2].height = 32
    doc.merge_cells("B3:E3")
    doc["B3"] = "教育督导中心信息员评教分析平台 · 导入格式"
    doc["B3"].font = SUB_FONT

    doc.merge_cells("B5:E5")
    doc["B5"] = "一、填写要求"
    doc["B5"].font = Font(name="微软雅黑", size=11, bold=True, color=NAVY)

    doc.merge_cells("B6:E6")
    doc["B6"] = ("1. 一行一条反馈，不合并单元格，不加小计、合计或空行。\n"
                 "2. 表头名称不得改动；字段顺序可调整，平台按名称识别。\n"
                 "3. 学号、工号按文本填写，保留前导零。\n"
                 "4. 「学生信息员学院」必须填写信息员本人所属学院，不能按任课教师单位填写。")
    doc["B6"].font = BODY_FONT
    doc["B6"].alignment = Alignment(wrap_text=True, vertical="top")
    doc.row_dimensions[6].height = 66

    hr = 8
    for j, h in enumerate(["字段", "是否必填", "填写说明", "示例"], 2):
        c = doc.cell(hr, j, h)
        c.fill = HEAD_FILL
        c.font = HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = BORDER
    doc.row_dimensions[hr].height = 24

    for i, (field, required, note, example) in enumerate(FIELD_NOTES, hr + 1):
        values = [field, required, note, example]
        for j, value in enumerate(values, 2):
            c = doc.cell(i, j, value)
            c.font = BODY_FONT if j != 2 else Font(name="微软雅黑", size=10, bold=True)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDER

    tail = hr + len(FIELD_NOTES) + 2
    doc.merge_cells(f"B{tail}:E{tail}")
    doc[f"B{tail}"] = "二、口径提示"
    doc[f"B{tail}"].font = Font(name="微软雅黑", size=11, bold=True, color=NAVY)
    doc.merge_cells(f"B{tail + 1}:E{tail + 1}")
    doc[f"B{tail + 1}"] = ("1. 有效性判定按平台当前规则执行：有效字数、教学要素、整段重复、质量分等门槛均可在「规则配置」调整。\n"
                           "2. 公共课合班时，同一课堂可能有两名分属不同行政班的信息员；各自独立撰写，学院按各自「学生信息员学院」归集。\n"
                           "3. 学院归属优先取「学生信息员学院」；该列为空时，平台才按学号第 3—4 位识别。\n"
                           "4. 本模板中的示例仅用于说明格式，正式填报前请清空示例数据。")
    doc[f"B{tail + 1}"].font = NOTE_FONT
    doc[f"B{tail + 1}"].alignment = Alignment(wrap_text=True, vertical="top")
    doc.row_dimensions[tail + 1].height = 82

    # ---------------------------------------------------------------- 填写示例
    demo = wb.create_sheet("填写示例")
    demo.sheet_view.showGridLines = False
    for i, (name, width, _) in enumerate(COLUMNS, 1):
        c = demo.cell(1, i, name)
        c.fill = HEAD_FILL
        c.font = HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
        demo.column_dimensions[c.column_letter].width = width
    demo.row_dimensions[1].height = 34
    examples = [
        ["2026-2027学年第一学期", "张明", "25020101", "文旅学院", "李建国", "T1001", "导游业务",
         "2026-09-15，第2周，星期二，1-2，弘礼楼201",
         "本节课讲解导游词的结构，老师用本地酒店案例拆解开场、景点介绍和应急处理三个部分，并让我们分组练习。",
         "2026-09-15 12:30:00", "无"],
        ["2026-2027学年第一学期", "王雨欣", "25080102", "人工智能与大数据学院", "陈志强", "T1002", "Python程序设计",
         "2026-09-17，第2周，星期四，3-4，实训楼305",
         "老师先演示了列表和字典的遍历方法，再让我们用课堂练习数据完成统计，对报错信息逐个讲解。",
         "2026-09-17 18:05:00", "无"],
    ]
    for i, row in enumerate(examples, 2):
        for j, value in enumerate(row, 1):
            c = demo.cell(i, j, value)
            c.font = BODY_FONT
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDER
        demo.row_dimensions[i].height = 58
    demo["A4"] = "示例仅用于格式说明；导入前请删除示例行，或直接在「反馈数据」工作表中填报。"
    demo["A4"].font = NOTE_FONT
    demo.merge_cells("A4:K4")

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def save_template(path: str | None = None) -> str:
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "信息员评教反馈导入模板.xlsx")
    with open(path, "wb") as f:
        f.write(build_template())
    return path

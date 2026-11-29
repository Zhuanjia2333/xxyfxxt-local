# -*- coding: utf-8 -*-
"""账号与名册的导入模板生成、Excel 解析。

三级别名册：
A 基础名册（必选）：教师工号/姓名/学院；信息员学号/姓名/学院/班级
B 任课关系（可选）：教师工号、教师、课程、班级、学期
C 班级台账（可选）：学院、班级、班主任、信息员学号、人数
"""
from __future__ import annotations

import io
import re

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

TITLE_FONT = Font(name="微软雅黑", size=13, bold=True)
HEAD_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F4E79")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")

ROLE_ALIAS = {
    "系统管理员": "admin", "管理员": "admin", "admin": "admin",
    "操作员": "operator", "督导员": "operator", "operator": "operator",
    "学生信息员": "informant", "信息员": "informant", "informant": "informant",
}
ROLE_NAME = {"admin": "系统管理员", "operator": "操作员", "informant": "学生信息员"}


def _wb_sheet(wb, title, subtitle, headers, widths, samples, note):
    ws = wb.create_sheet(title)
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    ws["A2"] = note
    ws["A2"].font = Font(name="微软雅黑", size=9, color="7F7F7F")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    for i, h in enumerate(headers, 1):
        cell = ws.cell(4, i, h)
        cell.font = HEAD_FONT
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]
    ws.freeze_panes = "A5"
    ws.row_dimensions[4].height = 24
    # 示例单独放一页，填写页只留表头，避免示例数据被当作正式数据导入
    if samples:
        ex = wb.create_sheet("填写示例")
        ex["A1"] = "填写示例（仅供参照，导入时不会读取本页）"
        ex["A1"].font = TITLE_FONT
        ex.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        for i, h in enumerate(headers, 1):
            cell = ex.cell(3, i, h)
            cell.font = HEAD_FONT
            cell.fill = HEAD_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = BORDER
            ex.column_dimensions[get_column_letter(i)].width = widths[i - 1]
        for r, row in enumerate(samples, 4):
            for i, v in enumerate(row, 1):
                cell = ex.cell(r, i, v)
                cell.border = BORDER
                cell.alignment = WRAP
    return ws


def _drop_default(wb):
    if "Sheet" in wb.sheetnames:
        wb.remove(wb["Sheet"])


def _dv(ws, formula, cells):
    dv = DataValidation(type="list", formula1=formula, allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(cells)


def users_template() -> bytes:
    wb = Workbook(); _drop_default(wb)
    ws = _wb_sheet(
        wb, "账号导入", "",
        ["账号（学号/工号）", "姓名", "角色", "所属学院", "手机号", "状态"],
        [20, 12, 14, 24, 14, 10],
        [["2023010101", "张示例", "学生信息员", "文旅学院", "", "启用"],
         ["T1001", "李示例", "操作员", "教育督导中心", "", "启用"]],
        "账号即学号/工号，导入后初始密码与账号相同，首次登录须修改；同一账号重复导入会更新角色与学院。")
    _dv(ws, '"系统管理员,操作员,学生信息员"', "C5:C1000")
    _dv(ws, '"启用,停用"', "F5:F1000")
    for row in range(5, 1000):
        ws.cell(row, 1).number_format = "@"
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def teachers_template() -> bytes:
    wb = Workbook(); _drop_default(wb)
    ws = _wb_sheet(
        wb, "教师名册", "",
        ["教师工号", "姓名", "所属学院", "职称", "状态", "备注"],
        [16, 12, 24, 12, 10, 20],
        [["T1001", "李示例", "文旅学院", "讲师", "在岗", ""]],
        "工号、姓名、学院为必填；学院请与「信息员学院」中名称一致，便于后续按学院统计。")
    _dv(ws, '"在岗,调离,退休"', "E5:E1000")
    ws.cell(4, 1).value = "教师工号"
    for row in range(5, 1000):
        ws.cell(row, 1).number_format = "@"
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def informants_template() -> bytes:
    wb = Workbook(); _drop_default(wb)
    ws = _wb_sheet(
        wb, "学生信息员名册", "",
        ["学号", "姓名", "所属学院", "班级", "状态", "手机号", "备注"],
        [16, 12, 24, 20, 10, 14, 18],
        [["2023010101", "张示例", "文旅学院", "2023级旅游管理1班", "在册", "", ""]],
        "学号、姓名、学院为必填；班级用于「本班通报」，请按“年级+专业+班号”填写。")
    _dv(ws, '"在册,离任,更换"', "E5:E1000")
    for row in range(5, 1000):
        ws.cell(row, 1).number_format = "@"
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def teaching_template() -> bytes:
    wb = Workbook(); _drop_default(wb)
    _wb_sheet(
        wb, "任课关系（可选）", "",
        ["教师工号", "教师姓名", "课程", "班级", "学年学期"],
        [16, 12, 24, 22, 20],
        [["T1001", "李示例", "导游业务", "2023级旅游管理1班", "2026-2027学年第一学期"]],
        "用于把反馈按课程/班级归属核对，可选导入；工号、课程、班级为必填。")
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def classes_template() -> bytes:
    wb = Workbook(); _drop_default(wb)
    _wb_sheet(
        wb, "班级台账（可选）", "",
        ["学院", "班级", "班主任", "信息员学号", "班级人数", "备注"],
        [24, 22, 12, 16, 10, 18],
        [["文旅学院", "2023级旅游管理1班", "王示例", "2023010101", 45, ""]],
        "班级台账用于按实际班级数核算配备率，可选导入；学院、班级为必填。")
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


# ------------------------------------------------------------------ 解析
ALIAS = {
    "账号": ["账号", "账号（学号/工号）", "用户名", "登录名", "学号/工号", "工号/学号"],
    "学号": ["学号", "学生学号", "信息员学号"],
    "工号": ["教师工号", "工号", "职工号"],
    "姓名": ["姓名", "名称", "教师姓名", "信息员姓名", "学生姓名"],
    "角色": ["角色", "身份", "用户类型", "账号类型"],
    "学院": ["所属学院", "学院", "信息员学院", "学生信息员学院", "二级学院", "单位"],
    "班级": ["班级", "行政班", "班级名称"],
    "手机": ["手机号", "手机", "电话", "联系电话"],
    "状态": ["状态", "在职状态", "在册状态"],
    "职称": ["职称", "职务", "岗位"],
    "备注": ["备注", "说明"],
    "课程": ["课程", "课程名称", "任教课程"],
    "学期": ["学年学期", "学期", "学年"],
    "班主任": ["班主任", "辅导员"],
    "人数": ["班级人数", "人数", "学生人数"],
}


def _norm(s) -> str:
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def read_table(path_or_bytes) -> pd.DataFrame:
    src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) else path_or_bytes
    raw = pd.read_excel(src, header=None, dtype=str)
    header_row = 0
    best = -1
    canon = {k: {_norm(a) for a in v} for k, v in ALIAS.items()}
    for i in range(min(12, len(raw))):
        cells = [_norm(x) for x in raw.iloc[i].tolist()]
        hit = sum(1 for c in cells if any(c in names for names in canon.values()))
        if hit > best:
            best, header_row = hit, i
    if best < 2:
        raise ValueError("未识别到表头，请使用平台提供的导入模板，或保证首行是字段名")
    header = [str(x).strip() if not pd.isna(x) else "" for x in raw.iloc[header_row].tolist()]
    df = raw.iloc[header_row + 1:].copy()
    df.columns = header
    df = df.dropna(how="all")
    # 模板里的“示例”行一律跳过
    def _is_sample(row):
        return any("示例" in s for s in (str(v) for v in row.tolist()))
    if len(df):
        df = df[~df.apply(_is_sample, axis=1)]
    out = {}
    for key, names in ALIAS.items():
        hit = next((c for c in df.columns if _norm(c) in {_norm(n) for n in names}), None)
        if hit:
            out[key] = df[hit].map(lambda v: "" if pd.isna(v) else str(v).strip())
    return pd.DataFrame(out)


def parse_users(data) -> tuple[list, list]:
    df = read_table(data)
    rows, errs = [], []
    for i, r in df.iterrows():
        name = r.get("姓名", "")
        username = r.get("账号") or r.get("学号") or r.get("工号") or ""
        if not username and not name:
            continue
        role_raw = r.get("角色", "") or ""
        role = ROLE_ALIAS.get(role_raw, "")
        if not username:
            errs.append(f"第 {i + 2} 行：缺少账号")
            continue
        if not name:
            errs.append(f"第 {i + 2} 行（{username}）：缺少姓名")
            continue
        if not role:
            role = "informant" if (r.get("学号") or len(username) >= 8) else "operator"
        rows.append({"username": username, "name": name, "role": role,
                     "college": r.get("学院", ""), "phone": r.get("手机", ""),
                     "status": r.get("状态", "启用") or "启用"})
    return rows, errs


def parse_teachers(data) -> tuple[list, list]:
    df = read_table(data)
    rows, errs = [], []
    for i, r in df.iterrows():
        tid = r.get("工号") or r.get("账号") or ""
        name = r.get("姓名", "")
        if not tid and not name:
            continue
        if not tid or not name:
            errs.append(f"第 {i + 2} 行：工号或姓名缺失")
            continue
        rows.append({"tid": tid, "name": name, "college": r.get("学院", ""),
                     "title": r.get("职称", ""), "status": r.get("状态", "在岗") or "在岗",
                     "note": r.get("备注", "")})
    return rows, errs


def parse_informants(data) -> tuple[list, list]:
    df = read_table(data)
    rows, errs = [], []
    for i, r in df.iterrows():
        sid = r.get("学号") or r.get("账号") or ""
        name = r.get("姓名", "")
        if not sid and not name:
            continue
        if not sid or not name:
            errs.append(f"第 {i + 2} 行：学号或姓名缺失")
            continue
        rows.append({"sid": sid, "name": name, "college": r.get("学院", ""),
                     "class_name": r.get("班级", ""), "status": r.get("状态", "在册") or "在册",
                     "phone": r.get("手机", ""), "note": r.get("备注", "")})
    return rows, errs


def parse_teaching(data) -> tuple[list, list]:
    df = read_table(data)
    rows, errs = [], []
    for i, r in df.iterrows():
        tid = r.get("工号", ""); teacher = r.get("姓名", "")
        course = r.get("课程", ""); cls = r.get("班级", "")
        if not any([tid, teacher, course, cls]):
            continue
        if not course or not cls:
            errs.append(f"第 {i + 2} 行：课程或班级缺失")
            continue
        rows.append({"tid": tid, "teacher": teacher, "course": course,
                     "class_name": cls, "term": r.get("学期", "")})
    return rows, errs


def parse_classes(data) -> tuple[list, list]:
    df = read_table(data)
    rows, errs = [], []
    for i, r in df.iterrows():
        college = r.get("学院", ""); cls = r.get("班级", "")
        if not college and not cls:
            continue
        if not cls:
            errs.append(f"第 {i + 2} 行：班级缺失")
            continue
        try:
            students = int(float(r.get("人数", 0) or 0))
        except ValueError:
            students = 0
        rows.append({"college": college, "class_name": cls, "head_teacher": r.get("班主任", ""),
                     "informant_sid": r.get("学号", ""), "informant_name": r.get("姓名", ""),
                     "students": students, "note": r.get("备注", "")})
    return rows, errs

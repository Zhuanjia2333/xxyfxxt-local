# -*- coding: utf-8 -*-
"""Flask 应用：页面 + JSON 接口。单机运行，无登录，所有数据落本地 data/ 目录。"""
from __future__ import annotations

import io
import json
import math
import os
import re
import time

import pandas as pd
from flask import Flask, jsonify, request, send_file, render_template

import ai
import engine
import exporter
import report
import rules as rules_mod
import store
import template as template_mod

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
store.init_db()


# ------------------------------------------------------------------ 工具
def _num(x, nd=1):
    try:
        if x is None or (isinstance(x, float) and math.isnan(x)):
            return None
        return round(float(x), nd)
    except Exception:
        return None


def _load(bid):
    res = store.load_cache(bid)
    if res is not None:
        return res
    b = store.get_batch(bid)
    if not b:
        return None
    res = engine.analyze(b["stored_path"], json.loads(b["config_json"] or "{}"))
    store.save_cache(bid, res)
    return res


# ------------------------------------------------------------------ 统计范围（批次 / 学年 / 学期 / 自定义日期段）
AGG_CACHE: dict = {}
AGG_MAX = 6


def clear_agg_cache():
    AGG_CACHE.clear()


def _scope_args():
    a = request.args
    return {"mode": (a.get("scope") or "batch").strip(),
            "ay": (a.get("ay") or "").strip(),
            "term": (a.get("term") or "").strip(),
            "start": (a.get("start") or "").strip(),
            "end": (a.get("end") or "").strip()}


def _scope_label(sc, ids):
    if sc["mode"] == "all":
        return "全部数据"
    if sc["mode"] == "ay":
        return f"{sc['ay']}学年"
    if sc["mode"] == "term":
        return f"{sc['ay']}学年{'第一学期' if sc['term'] == '1' else '第二学期'}"
    if sc["mode"] == "custom":
        return f"{sc['start'] or '最早'} 至 {sc['end'] or '最新'}"
    return ""


def _filter_scope(df, sc):
    if "学年" not in df.columns or "学期序号" not in df.columns:
        df = engine.add_time_labels(df)
    if sc["mode"] in ("ay", "term") and sc["ay"]:
        df = df[df["学年"] == sc["ay"]]
    if sc["mode"] == "term" and sc["term"] in ("1", "2"):
        df = df[df["学期序号"] == int(sc["term"])]
    if sc["mode"] == "custom":
        if sc["start"]:
            df = df[df["submit_dt"] >= pd.Timestamp(sc["start"])]
        if sc["end"]:
            df = df[df["submit_dt"] < pd.Timestamp(sc["end"]) + pd.Timedelta(days=1)]
    return df


def _build_scope(sc):
    """把选中范围的各批次记录合并后重新汇总，结果按范围缓存。"""
    batches = store.list_batches()
    key = (sc["mode"], sc["ay"], sc["term"], sc["start"], sc["end"],
           tuple(b["id"] for b in batches), os.path.getmtime(ai.CONFIG_PATH) if os.path.exists(ai.CONFIG_PATH) else 0)
    if key in AGG_CACHE:
        return AGG_CACHE[key]
    frames, ids = [], []
    for b in batches:
        res = _load(b["id"])
        if not res:
            continue
        frames.append(res["records"])
        ids.append(b["id"])
    if not frames:
        return None
    df = _filter_scope(pd.concat(frames, ignore_index=True), sc)
    cfg = ai.load_config()
    label = _scope_label(sc, ids)
    res = engine.aggregate(df, {"rules": rules_mod.merge(cfg.get("rules")), "term": label})
    res["metrics"]["term"] = label
    res["meta"] = {"id": None, "name": label, "term": label,
                   "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "source_name": f"{len(ids)} 个批次累计", "batches": ids, "aggregate": True}
    res["metrics"]["batch_count"] = len(ids)
    if len(AGG_CACHE) >= AGG_MAX:
        AGG_CACHE.pop(next(iter(AGG_CACHE)))
    AGG_CACHE[key] = res
    return res


def _scope_res(bid):
    sc = _scope_args()
    if sc["mode"] in ("", "batch"):
        res = _load(bid) if bid else None
        if res:
            res.setdefault("meta", {"id": bid, "name": (store.get_batch(bid) or {}).get("name", ""),
                                    "term": (store.get_batch(bid) or {}).get("term", "")})
        return res
    return _build_scope(sc)


def _colleges_payload(res):
    led = store.get_ledger(res["meta"]["id"]) if res.get("meta") else {}
    rows = []
    for _, r in res["colleges"].iterrows():
        l = led.get(r.college, {})
        ledger_pts = float(l.get("ledger", 0) or 0)
        bonus_pts = float(l.get("bonus", 0) or 0)
        total = float(r.current_total) + ledger_pts + bonus_pts
        gr = (res.get("config") or {}).get("rules", {}).get("college", {}).get("grade") or {}
        level = ("优秀" if total >= gr.get("excellent", 90) else "良好" if total >= gr.get("good", 80) else
                 "合格" if total >= gr.get("pass", 70) else "基本合格" if total >= gr.get("basic", 60) else "不合格")
        rows.append({
            "college": r.college, "informants": int(r.informants), "records": int(r.records),
            "valid": int(r.valid), "invalid": int(r.invalid), "rate": _num(r.rate, 4),
            "duprate": _num(r.duprate, 4), "zero": int(r.zero), "week7": _num(r.within7, 4),
            "per_capita": _num(r.valid_per_capita), "avgscore": _num(r.avgscore),
            "batch": _num(r.batch_share, 4),
            "verify": _num(r.verify_score), "verify_rate": _num(r.verify_rate, 4),
            "current": _num(r.current_total), "ledger": ledger_pts, "bonus": bonus_pts,
            "total": _num(total), "level": level,
            "k21": _num(r.k21), "k22": _num(r.k22), "k23": _num(r.k23), "k31": _num(r.k31),
            "k32": _num(r.k32), "k33": _num(r.k33), "k34": _num(r.k34),
            "verify_max": _num(r.verify_max), "ledger_max": _num(r.ledger_max),
            "bonus_max": _num(r.bonus_max),
            "note": l.get("note", ""),
        })
    rows.sort(key=lambda x: -(x["verify"] or 0))
    return rows


def _informants_payload(res):
    rows = []
    for _, r in res["informants"].iterrows():
        rows.append({
            "college": r["college"], "name": r["信息员姓名"], "sid": r["信息员学号"],
            "n": int(r.n), "valid": int(r.valid), "invalid": int(r.invalid), "rate": _num(r.rate, 4),
            "course": int(r.course), "week": int(r.week), "valid_score": _num(r.valid_score),
            "duprate": _num(r.duprate, 4), "constr": _num(r.constrrate, 4), "early": _num(r.earlyrate, 4),
            "score": _num(r.score_total), "rank": int(r["rank"]), "quota": int(r["quota"]),
            "level": r["level"],
            "s1": _num(r.s1), "s2": _num(r.s2), "s3": _num(r.s3),
            "s4": _num(r.s4), "s5": _num(r.s5), "s6": _num(r.s6),
        })
    return rows


# ------------------------------------------------------------------ 页面
@app.get("/")
def index():
    cfg = ai.load_config()
    return render_template("index.html", org=cfg["ui"].get("org_name", "教育督导中心"),
                           system_name=cfg["ui"].get("system_name", "教育督导中心信息员评教分析平台"))


@app.get("/api/template.xlsx")
def download_template():
    data = template_mod.build_template()
    return send_file(io.BytesIO(data), as_attachment=True, download_name="信息员评教反馈导入模板.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "time": time.strftime("%Y-%m-%d %H:%M:%S")})


@app.get("/api/state")
def state():
    cfg = ai.load_config()
    return jsonify({"batches": store.list_batches(), "settings": ai.masked(cfg),
                    "org": cfg["ui"].get("org_name"), "system_name": cfg["ui"].get("system_name")})


# ------------------------------------------------------------------ 批次
@app.post("/api/batches")
def upload():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "请选择要上传的反馈数据文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".xls", ".xlsx", ".xlsm"):
        return jsonify({"error": "仅支持 .xls / .xlsx 文件"}), 400
    term = (request.form.get("term") or "").strip()
    stamp = time.strftime("%Y%m%d%H%M%S")
    path = os.path.join(store.UPLOADS, f"{stamp}_{re.sub(r'[^\w\u4e00-\u9fa5.-]', '_', f.filename)}")
    f.save(path)
    cfg = ai.load_config()
    try:
        res = engine.analyze(path, {"rules": cfg.get("rules"), "term": term})
    except engine.EngineError as e:
        os.remove(path)
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        os.remove(path)
        return jsonify({"error": f"解析失败：{type(e).__name__} {e}"}), 400
    if not term:                      # 未填学期时按提交时间自动归纳
        m = res["metrics"]
        labels = list(m.get("terms") or {})
        if len(labels) == 1:
            term = labels[0]
        elif labels:
            term = f"{m.get('ay') or ''}学年（{len(labels)}个学期）"
        res["metrics"]["term"] = term
        res["config"]["term"] = term
    name = (request.form.get("name") or "").strip() or (term or os.path.splitext(f.filename)[0])
    bid = store.add_batch(name, term, f.filename, path, res["config"], res["metrics"])
    res["meta"] = {"id": bid, "name": name, "term": term, "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "source_name": f.filename}
    store.save_cache(bid, res)
    clear_agg_cache()
    return jsonify({"id": bid, "name": name, "metrics": res["metrics"]})


@app.delete("/api/batches/<int:bid>")
def remove(bid):
    if not store.get_batch(bid):
        return jsonify({"error": "批次不存在"}), 404
    store.delete_batch(bid)
    clear_agg_cache()
    return jsonify({"ok": True})


@app.get("/api/batches/<int:bid>/summary")
def summary(bid):
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    b = store.get_batch(bid) if bid else None
    m = dict(res["metrics"])
    m["quota_rate"] = (res["config"].get("rules") or {}).get("informant", {}).get("quota_rate", .15)
    meta = res.get("meta") or {}
    return jsonify({
        "meta": {"id": bid, "name": meta.get("name") or (b or {}).get("name", ""),
                 "term": meta.get("term") or (b or {}).get("term", ""),
                 "created_at": meta.get("created_at") or (b or {}).get("created_at", ""),
                 "source": meta.get("source_name") or (b or {}).get("source_name", ""),
                 "aggregate": bool(meta.get("aggregate")), "scope": m.get("term", "")},
        "metrics": m,
        "colleges": _colleges_payload(res),
        "informants": _informants_payload(res),
        "reasons": m.get("top_issues", []),
    })


@app.get("/api/batches/<int:bid>/records")
def records(bid):
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    df = res["records"]
    valid = request.args.get("valid", "")
    college = request.args.get("college", "")
    reason = request.args.get("reason", "")
    grade = request.args.get("grade", "")
    q = (request.args.get("q") or "").strip()
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(5, int(request.args.get("size", 20))))
    view = df
    if valid in ("有效", "无效"):
        view = view[view["valid"] == valid]
    if college:
        view = view[view["college"] == college]
    if reason:
        view = view[view["main_reason"] == reason]
    if grade:
        view = view[view["grade"] == grade]
    if q:
        mask = (view["text"].str.contains(q, case=False, na=False) |
                view["信息员姓名"].astype(str).str.contains(q, na=False) |
                view["任课教师姓名"].astype(str).str.contains(q, na=False) |
                view["课程"].astype(str).str.contains(q, na=False))
        view = view[mask]
    view = view.sort_values("submit_dt", ascending=False, na_position="last")
    total = len(view)
    start = (page - 1) * size
    rows = []
    for _, r in view.iloc[start:start + size].iterrows():
        rows.append({
            "college": r.college, "name": r["信息员姓名"], "sid": r["信息员学号"],
            "college_from": r["college_from"],
            "teacher": r["任课教师姓名"], "course": r["课程"], "class_time": r["上课时间"],
            "submit_time": str(r["提交时间"])[:19],
            "gap": None if pd.isna(r.gap) else _num(r.gap),
            "nchar": int(r.nchar), "cats": r.catstr, "score": int(r.score), "grade": r.grade,
            "valid": r.valid, "main_reason": r.main_reason, "reason": r.reason, "text": r.text,
        })
    facets = {"colleges": sorted(df["college"].unique().tolist()),
              "reasons": sorted([x for x in df["main_reason"].unique().tolist() if x])}
    return jsonify({"total": total, "page": page, "size": size, "rows": rows, "facets": facets})


@app.get("/api/batches/<int:bid>/informants")
def informants(bid):
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    return jsonify({"rows": _informants_payload(res)})


@app.get("/api/batches/<int:bid>/colleges")
def colleges(bid):
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    return jsonify({"rows": _colleges_payload(res)})


@app.post("/api/batches/<int:bid>/ledger")
def ledger(bid):
    if not store.get_batch(bid):
        return jsonify({"error": "批次不存在"}), 404
    d = request.get_json(force=True) or {}
    college = d.get("college")
    if not college:
        return jsonify({"error": "缺少学院"}), 400
    try:
        l = float(d.get("ledger", 0) or 0)
        b = float(d.get("bonus", 0) or 0)
    except ValueError:
        return jsonify({"error": "台账分、加分须为数字"}), 400
    cfg = ai.load_config()
    led_max = sum((cfg.get("rules") or {}).get("college", {}).get("ledger", {}).values()) or 16
    bonus_max = (cfg.get("rules") or {}).get("college", {}).get("bonus", 5)
    if not (0 <= l <= led_max):
        return jsonify({"error": f"台账分应在 0—{led_max:g} 之间"}), 400
    if not (0 <= b <= bonus_max):
        return jsonify({"error": f"加分应在 0—{bonus_max:g} 之间"}), 400
    store.set_ledger(bid, college, l, b, d.get("note", ""))
    clear_agg_cache()
    res = _scope_res(bid)
    return jsonify({"ok": True, "rows": _colleges_payload(res)})


# ------------------------------------------------------------------ 导出
@app.get("/api/batches/<int:bid>/export.xlsx")
def export_xlsx(bid):
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    meta = res.get("meta") or {}
    b = store.get_batch(bid) if bid else None
    led = {} if meta.get("aggregate") else store.get_ledger(bid)
    data = exporter.build_xlsx(res, led)
    tag = meta.get("term") or (b or {}).get("term") or (b or {}).get("name") or "统计范围"
    fn = f"信息员评教质量分析_{tag}_{time.strftime('%Y%m%d')}.xlsx"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=fn,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/batches/<int:bid>/report")
def report_file(bid):
    fmt = request.args.get("format", "md")
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    meta = res.get("meta") or {}
    b = store.get_batch(bid) if bid else None
    led = {} if meta.get("aggregate") else store.get_ledger(bid)
    tag = meta.get("term") or (b or {}).get("term") or (b or {}).get("name") or "统计范围"
    stem = f"信息员评教质量分析报告_{tag}_{time.strftime('%Y%m%d')}"
    if fmt == "html":
        html = report.build_html(res, led)
        return send_file(io.BytesIO(html.encode("utf-8")), as_attachment=True, download_name=stem + ".html",
                         mimetype="text/html")
    md = report.build_report(res, led)
    return send_file(io.BytesIO(md.encode("utf-8")), as_attachment=True, download_name=stem + ".md",
                     mimetype="text/markdown")


@app.get("/api/batches/<int:bid>/report/preview")
def report_preview(bid):
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    led = {} if (res.get("meta") or {}).get("aggregate") else store.get_ledger(bid)
    return jsonify({"md": report.build_report(res, led)})


@app.get("/api/scope/options")
def scope_options():
    """可选统计范围：学年、学期、提交时间边界。"""
    batches = store.list_batches()
    terms: dict = {}
    dmin, dmax = "", ""
    for b in batches:
        for label, n in (b.get("terms") or {}).items():
            terms[label] = terms.get(label, 0) + int(n or 0)
        if b.get("date_from") and (not dmin or b["date_from"] < dmin):
            dmin = b["date_from"]
        if b.get("date_to") and (not dmax or b["date_to"] > dmax):
            dmax = b["date_to"]
    years: dict = {}
    for label, n in terms.items():
        ay = label.split("学年")[0]
        tn = 1 if "第一学期" in label else 2
        years.setdefault(ay, {"ay": ay, "records": 0, "terms": []})
        years[ay]["records"] += n
        years[ay]["terms"].append({"tn": tn, "label": label, "records": n})
    out = []
    for ay in sorted(years, reverse=True):
        years[ay]["terms"].sort(key=lambda x: x["tn"])
        out.append(years[ay])
    return jsonify({"years": out, "date_from": dmin, "date_to": dmax,
                    "records": sum(b.get("records", 0) for b in batches), "batches": len(batches)})


# ------------------------------------------------------------------ 规则配置
@app.get("/api/rules")
def get_rules():
    cfg = ai.load_config()
    rules = rules_mod.merge(cfg.get("rules"))
    return jsonify({"rules": rules, "default": rules_mod.DEFAULT_RULES,
                    "college_map": engine.COLLEGE_MAP})


@app.post("/api/rules")
def save_rules():
    d = request.get_json(force=True) or {}
    incoming = d.get("rules") or {}
    if not isinstance(incoming, dict):
        return jsonify({"error": "规则格式不正确"}), 400
    cfg = ai.load_config()
    merged, errs = rules_mod.validate(rules_mod.merge(incoming))
    hard = [e for e in errs if ("必须大于 0" in e or "不能为空" in e or "至少 6 个值" in e or "需为 3 个值" in e)]
    if hard:
        return jsonify({"error": "；".join(hard)}), 400
    cfg["rules"] = merged
    # 旧版 judge 字段同步一份，方便老配置平滑迁移
    cfg["judge"] = {k: merged["judge"][k] for k in ("min_chars", "min_cats", "dup_invalid", "min_score")}
    cfg["judge"]["quota_rate"] = merged["informant"]["quota_rate"]
    ai.save_config(cfg)
    clear_agg_cache()
    recalc = None
    if d.get("recalc"):
        recalc = _recalc_all(merged)
    return jsonify({"ok": True, "rules": merged, "warnings": errs, "recalc": recalc})


@app.post("/api/rules/reset")
def reset_rules():
    cfg = ai.load_config()
    cfg["rules"] = rules_mod.merge(None)
    cfg["judge"] = {k: cfg["rules"]["judge"][k] for k in ("min_chars", "min_cats", "dup_invalid", "min_score")}
    cfg["judge"]["quota_rate"] = cfg["rules"]["informant"]["quota_rate"]
    ai.save_config(cfg)
    return jsonify({"ok": True, "rules": cfg["rules"]})


def _recalc_all(rules):
    ok, failed = 0, []
    for b in store.list_batches():
        full = store.get_batch(b["id"])
        if not full or not os.path.exists(full.get("stored_path") or ""):
            failed.append({"id": b["id"], "name": b["name"], "error": "源文件已丢失"})
            continue
        try:
            res = engine.analyze(full["stored_path"], {"rules": rules, "term": full.get("term") or ""})
            store.update_batch_result(full["id"], res["config"], res["metrics"])
            res["meta"] = {"id": full["id"], "name": full["name"], "term": full["term"],
                           "created_at": full["created_at"], "source_name": full["source_name"]}
            store.save_cache(full["id"], res)
            ok += 1
        except Exception as e:  # noqa: BLE001
            failed.append({"id": full["id"], "name": full["name"], "error": f"{type(e).__name__}: {e}"})
    clear_agg_cache()
    return {"ok": ok, "failed": failed}


@app.post("/api/recalc")
def recalc():
    d = request.get_json(force=True) or {}
    bid = d.get("batch_id")
    cfg = ai.load_config()
    rules = rules_mod.merge(cfg.get("rules"))
    if not bid:
        return jsonify(_recalc_all(rules))
    full = store.get_batch(int(bid))
    if not full:
        return jsonify({"error": "批次不存在"}), 404
    try:
        res = engine.analyze(full["stored_path"], {"rules": rules, "term": full.get("term") or ""})
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"重算失败：{type(e).__name__} {e}"}), 400
    store.update_batch_result(full["id"], res["config"], res["metrics"])
    res["meta"] = {"id": full["id"], "name": full["name"], "term": full["term"],
                   "created_at": full["created_at"], "source_name": full["source_name"]}
    store.save_cache(full["id"], res)
    clear_agg_cache()
    return jsonify({"ok": 1, "failed": [], "metrics": res["metrics"]})


# ------------------------------------------------------------------ 问答与设置
@app.post("/api/chat")
def chat():
    d = request.get_json(force=True) or {}
    bid = int(d.get("batch_id") or 0)
    q = (d.get("question") or "").strip()
    if not q:
        return jsonify({"error": "请输入问题"}), 400
    mode = _scope_args()["mode"]
    if not bid and mode in ("", "batch"):
        return jsonify({"error": "请先导入一个批次"}), 400
    res = _scope_res(bid)
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    hist_key = bid if mode in ("", "batch") else 0
    hist = store.list_chats(hist_key, 12)
    cfg = ai.load_config()
    out = ai.ask(q, res, cfg, hist)
    store.add_chat(hist_key, "user", q)
    store.add_chat(hist_key, "assistant", out["answer"], out.get("sources"))
    return jsonify({"answer": out["answer"], "sources": out.get("sources", []),
                    "engine": out.get("engine", "local"), "notice": out.get("notice")})


@app.get("/api/chat/<int:bid>/history")
def chat_history(bid):
    if _scope_args()["mode"] not in ("", "batch"):
        bid = 0
    return jsonify({"rows": store.list_chats(bid, 30)})

@app.post("/api/settings")
def save_settings():
    d = request.get_json(force=True) or {}
    cfg = ai.load_config()
    for k in ("ai", "ui"):
        if k in d and isinstance(d[k], dict):
            cfg.setdefault(k, {}).update(d[k])
    if "api_key" in d.get("ai", {}) and str(d["ai"]["api_key"]).startswith("****"):
        cfg["ai"]["api_key"] = ai.load_config()["ai"]["api_key"]
    ai.save_config(cfg)
    return jsonify({"ok": True, "settings": ai.masked(cfg)})


@app.post("/api/settings/test")
def test_settings():
    d = request.get_json(force=True) or {}
    cfg = ai.load_config()
    cfg.setdefault("ai", {}).update(d.get("ai", {}))
    if d.get("ai", {}).get("api_key", "").startswith("****"):
        cfg["ai"]["api_key"] = ai.load_config()["ai"]["api_key"]
    if not cfg["ai"].get("api_key"):
        return jsonify({"ok": False, "message": "未填写 API Key，当前使用本地规则问答"})
    import requests
    base = cfg["ai"]["base_url"].rstrip("/")
    url = base + "/chat/completions" if base.endswith("/v1") else base + "/v1/chat/completions"
    try:
        r = requests.post(url, headers={"Authorization": f"Bearer {cfg['ai']['api_key']}"},
                          json={"model": cfg["ai"]["model"], "messages": [{"role": "user", "content": "回复“连接成功”四个字"}],
                                "max_tokens": 16}, timeout=20)
        if r.status_code >= 400:
            return jsonify({"ok": False, "message": f"接口返回 {r.status_code}：{r.text[:200]}"})
        return jsonify({"ok": True, "message": "接口连通，可以正常调用"})
    except Exception as e:
        return jsonify({"ok": False, "message": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    print(f"教育督导中心信息员评教分析平台已启动： http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=False)

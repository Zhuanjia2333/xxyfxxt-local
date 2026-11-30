# -*- coding: utf-8 -*-
"""Flask 应用（服务器版）：页面 + JSON 接口，带登录与三类角色。"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import tempfile
import time
import uuid
from datetime import datetime

import pandas as pd
from flask import (Flask, Response, g, jsonify, redirect, render_template, request,
                   send_file, session, url_for)

import ai
import audit
import auth
import cert
import engine
import exporter
import imports
import report
import ruleparse
import rules as rules_mod
import store
import template as template_mod

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or "xxyfxxt-server-" + str(
    abs(hash(os.path.join(BASE, "data"))) % 10 ** 10)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 12
store.init_db()
audit.init()
auth.bootstrap()

PUBLIC_PREFIX = ("/static/", "/favicon", "/api/auth/login", "/api/health")
ADMIN_ONLY = ("/api/teachers", "/api/teaching", "/api/classes", "/api/feedback")
STAFF = ("admin", "supervisor", "college")
MY_PREFIX = ("/api/my", "/api/auth")
RULES_ZONE = ("/api/rules", "/api/recalc")
SETTINGS_ZONE = ("/api/settings",)
CHAT_ZONE = ("/api/chat",)


@app.before_request
def _guard():
    path = request.path
    if path in ("/login",) or path.startswith(PUBLIC_PREFIX):
        return None
    auth.load_session_user()
    if path == "/":
        if not g.get("user"):
            return redirect(url_for("login_page"))
        return None
    if not g.get("user"):
        if auth.wants_json():
            return jsonify({"error": "请先登录", "code": "unauthorized"}), 401
        return redirect(url_for("login_page"))
    role = g.user.get("role")
    if path.startswith(MY_PREFIX):
        return None
    if path.startswith("/api/notices"):
        return None      # 公告：登录即可读；发布权限在接口内按角色校验
    if auth.is_custom(role):
        # 自定义角色：只放行只读数据与制度文件查看，管理类接口一律拒绝
        read_ok = ("/api/state", "/api/scope", "/api/batches", "/api/docs", "/api/cert-style",
                   "/api/notices", "/api/form-options")
        if request.method == "GET" and path.startswith(read_ok):
            return None
        if auth.wants_json():
            return jsonify({"error": "该角色为只读权限，不能执行此项操作", "code": "forbidden"}), 403
        return redirect(url_for("index"))
    if role == "informant":
        if path.startswith("/api/docs") and request.method == "GET":
            return None      # 信息员可查看制度文件；发布/上传仍限管理员与督导中心
        if auth.wants_json():
            return jsonify({"error": "没有该操作权限", "code": "forbidden"}), 403
        return redirect(url_for("index"))
    if role == "station":
        # 站长：只读本院数据 + 本人在「报送」页提交，不能进管理类接口
        if path.startswith(("/api/users", "/api/informants", "/api/stations", "/api/roster",
                            "/api/teachers", "/api/teaching", "/api/classes", "/api/feedback",
                            "/api/recalc", "/api/settings", "/api/chat", "/api/certificates",
                            "/api/cert-style", "/api/cert-styles", "/api/cert-asset")):
            return jsonify({"error": "站长账号没有该操作权限", "code": "forbidden"}), 403
        if path.startswith("/api/batches") and request.method != "GET":
            return jsonify({"error": "站长账号为只读权限", "code": "forbidden"}), 403
        # 报表导出与学院考核不向站长开放
        if "/export" in path or "/report" in path or path.endswith("/ledger"):
            return jsonify({"error": "站长账号不能导出报表或查看学院考核", "code": "forbidden"}), 403
    if path.startswith("/api/stations") and role not in STAFF:
        return jsonify({"error": "没有该操作权限", "code": "forbidden"}), 403
    if role == "college" and path.startswith("/api/stations") and request.method == "DELETE":
        return jsonify({"error": "删除站长仅督导中心或系统管理员可操作", "code": "forbidden"}), 403
    if path.startswith(ADMIN_ONLY) and role != "admin":
        return jsonify({"error": "仅系统管理员可操作", "code": "forbidden"}), 403
    if path.startswith("/api/users") and role not in STAFF:
        return jsonify({"error": "没有该操作权限", "code": "forbidden"}), 403
    if path.startswith("/api/roles"):
        if request.method == "GET" and role in ("admin", "supervisor"):
            return None
        if role != "admin":
            return jsonify({"error": "角色设置仅系统管理员可操作", "code": "forbidden"}), 403
    if role == "college" and path.startswith("/api/users") and (
            request.method == "DELETE" or path.endswith("/import") or path.endswith("/template.xlsx")
            or path.endswith("/sync-roster")):
        return jsonify({"error": "二级学院账号只能维护本学院信息员账号", "code": "forbidden"}), 403
    if path.startswith("/api/users/sync-roster") and role not in ("admin", "supervisor"):
        return jsonify({"error": "名册同步仅督导中心与系统管理员可操作", "code": "forbidden"}), 403
    if path.startswith("/api/informants") or path.startswith("/api/roster"):
        if role not in STAFF:
            return jsonify({"error": "没有该操作权限", "code": "forbidden"}), 403
        if role == "college" and path.startswith("/api/informants") and request.method == "DELETE":
            return jsonify({"error": "删除信息员仅督导中心或系统管理员可操作", "code": "forbidden"}), 403
    if path.startswith(RULES_ZONE) and role not in ("admin", "supervisor") \
            and not (path == "/api/rules" and request.method == "GET"):
        return jsonify({"error": "规则配置仅督导中心与系统管理员可操作", "code": "forbidden"}), 403
    if path.startswith(SETTINGS_ZONE) and role != "admin":
        return jsonify({"error": "系统设置仅系统管理员可操作", "code": "forbidden"}), 403
    if path.startswith("/api/form-options") and role not in ("admin", "supervisor"):
        return jsonify({"error": "评教表单选项仅督导中心与系统管理员可维护", "code": "forbidden"}), 403
    if path.startswith(CHAT_ZONE) and role == "college":
        return jsonify({"error": "二级学院账号不开放数据问答", "code": "forbidden"}), 403
    if role == "college" and request.method in ("POST", "PUT", "PATCH", "DELETE") \
            and path.startswith("/api/batches"):
        return jsonify({"error": "二级学院账号为只读权限", "code": "forbidden"}), 403
    if path.startswith("/api/audit") and role != "admin":
        return jsonify({"error": "操作日志仅系统管理员可查看", "code": "forbidden"}), 403
    if path.endswith("/ledger") and role not in ("admin", "supervisor"):
        return jsonify({"error": "台账分与加分仅督导中心与系统管理员可录入", "code": "forbidden"}), 403
    return None


# 操作日志钩子：注册在权限校验之后，被拦下的请求不进入日志
app.before_request(audit.before_request)
app.after_request(audit.after_request)



@app.context_processor
def _inject_user():
    return {"current_user": g.get("user"), "ROLE_NAMES": auth.ROLES}



# ------------------------------------------------------------------ 工具
def _num(x, nd=1):
    try:
        if x is None or (isinstance(x, float) and math.isnan(x)):
            return None
        return round(float(x), nd)
    except Exception:
        return None


def _college_sig():
    """名册学院口径指纹：名册一有改动，指纹即变，缓存随之失效。"""
    m = store.college_map()
    raw = json.dumps(m, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12], m


def _load(bid):
    sig, cmap = _college_sig()
    res = store.load_cache(bid)
    if res is not None and res.get("college_sig") == sig:
        return res
    b = store.get_batch(bid)
    if not b:
        return None
    _cfg = json.loads(b["config_json"] or "{}")
    _cfg["college_map"] = cmap
    res = engine.analyze(b["stored_path"], _cfg)
    res["college_sig"] = sig
    store.save_cache(bid, res)
    return res


# ------------------------------------------------------------------ 统计范围（批次 / 学年 / 学期 / 自定义日期段）
AGG_CACHE: dict = {}
AGG_MAX = 6


def clear_agg_cache():
    AGG_CACHE.clear()
    COLLEGE_VIEW_CACHE.clear()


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
           tuple(b["id"] for b in batches), os.path.getmtime(ai.CONFIG_PATH) if os.path.exists(ai.CONFIG_PATH) else 0,
           _college_sig()[0])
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
    res = engine.aggregate(df, {"rules": rules_mod.merge(cfg.get("rules")), "term": label,
                                "college_map": store.college_map()})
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


def _colleges_payload(res, mine=""):
    led = store.get_ledger(res["meta"]["id"]) if res.get("meta") else {}
    roster_cnt = {}
    for info in _informant_roster(mine).values():
        if (info.get("status") or "在册") == "在册":
            c0 = info.get("college") or ""
            roster_cnt[c0] = roster_cnt.get(c0, 0) + 1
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
            "roster": int(roster_cnt.get(r.college, 0)),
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
            "self": bool(mine) and r.college == mine,
        })
    rows.sort(key=lambda x: -(x["verify"] or 0))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows



def _informant_roster(mine=""):
    """名册（以学号为键）。考核页的姓名、学院、状态一律以名册为准，避免录用源表快照。"""
    out = {}
    try:
        for r in store.list_informants():
            sid = str(r.get("sid") or "").strip()
            if not sid:
                continue
            if mine and (r.get("college") or "") != mine:
                continue
            out[sid] = r
    except Exception:  # noqa: BLE001
        return {}
    return out


def _informants_payload(res, mine=""):
    """在册信息员考核名单：名册在册者全部在列（未提交者按 0 条计），姓名/学院/状态随名册实时更新。"""
    g = res.get("informants")
    if g is None:
        return []
    roster = _informant_roster(mine)
    ip = (((res.get("config") or {}).get("rules") or {}).get("informant") or {})
    rows, seen = [], set()
    for _, r in g.iterrows():
        sid = str(r["信息员学号"] or "").strip()
        info = roster.get(sid) or {}
        college = (info.get("college") or r["college"] or "")
        if mine and college != mine:
            continue
        seen.add(sid)
        rows.append({
            "college": college,
            "name": (info.get("name") or r["信息员姓名"]),
            "sid": sid, "n": int(r.n), "valid": int(r.valid), "invalid": int(r.invalid),
            "rate": _num(r.rate, 4), "course": int(r.course), "week": int(r.week),
            "valid_score": _num(r.valid_score), "duprate": _num(r.duprate, 4),
            "constr": _num(r.constrrate, 4), "early": _num(r.earlyrate, 4),
            "score": _num(r.score_total), "rank": int(r["rank"]), "quota": int(r["quota"]),
            "level": r["level"], "status": (info.get("status") or "在册"),
            "in_roster": bool(info), "submitted": True,
            "s1": _num(r.s1), "s2": _num(r.s2), "s3": _num(r.s3),
            "s4": _num(r.s4), "s5": _num(r.s5), "s6": _num(r.s6),
        })
    # 名册在册、但本期没有任何提交记录的人：仍应出现在考核名单里
    for sid, info in roster.items():
        if sid in seen or (info.get("status") or "在册") != "在册":
            continue
        rows.append({
            "college": info.get("college") or "", "name": info.get("name") or "",
            "sid": sid, "n": 0, "valid": 0, "invalid": 0, "rate": 0,
            "course": 0, "week": 0, "valid_score": 0, "duprate": 0, "constr": 0,
            "early": 0, "score": 0, "rank": 0, "quota": 0, "level": "不合格",
            "status": "在册", "in_roster": True, "submitted": False,
            "s1": 0, "s2": 0, "s3": 0, "s4": 0, "s5": 0, "s6": 0,
        })
    rows.sort(key=lambda x: (x["college"], -(x["score"] or 0), x["sid"]))
    return rows


def _informant_stats(rows):
    active = [r for r in rows if (r.get("status") or "在册") == "在册"]
    return {
        "total": len(rows),
        "active": len(active),
        "no_record": len([r for r in active if r.get("submitted") is False]),
        "left": len([r for r in rows if (r.get("status") or "在册") != "在册"]),
        "not_in_roster": len([r for r in rows if r.get("in_roster") is False]),
    }


# ------------------------------------------------------------------ 二级学院账号：数据裁剪
COLLEGE_VIEW_CACHE: dict = {}
COLLEGE_VIEW_MAX = 12


def _my_college():
    u = getattr(g, "user", None) or {}
    return (u.get("college") or "").strip() if u.get("role") in ("college", "station") else ""


def _zero_metrics(base):
    m = dict(base or {})
    for k in ("records", "valid", "invalid", "informants", "classes", "colleges", "teachers",
              "courses", "A", "B", "C", "D", "dup_rows", "dup_persons", "self_dup", "early",
              "zero_persons", "class_segs", "college_provided", "college_fallback", "batch_count"):
        if k in m:
            m[k] = 0
    m["rate"] = 0
    m["early_rate"] = 0
    m["ontime_rate"] = 0
    m["within7_rate"] = 0
    m["reasons"] = {}
    m["top_issues"] = []
    return m


def _college_view(res):
    """把批次结果裁剪为本学院范围并重算指标；非学院账号原样返回。"""
    col = _my_college()
    if not col or not res:
        return res
    meta = res.get("meta") or {}
    sc = _scope_args()
    key = (meta.get("id"), sc["mode"], sc["ay"], sc["term"], sc["start"], sc["end"], col, _college_sig()[0])
    if key in COLLEGE_VIEW_CACHE:
        return COLLEGE_VIEW_CACHE[key]
    df = res.get("records")
    if df is None or "college" not in getattr(df, "columns", []):
        return res
    sub = df[df["college"] == col].reset_index(drop=True)
    cfg = {"rules": (res.get("config") or {}).get("rules") or {}, "term": meta.get("term") or ""}
    try:
        cfg = {**cfg, "college_map": store.college_map()}
        view = engine.aggregate(sub, cfg) if not sub.empty else None
    except Exception:  # noqa: BLE001
        view = None
    if view is None:
        view = {"records": sub, "metrics": _zero_metrics(res.get("metrics")),
                "colleges": res["colleges"].iloc[0:0] if "colleges" in res else None,
                "informants": res["informants"].iloc[0:0] if "informants" in res else None,
                "config": res.get("config") or {}}
    view["meta"] = dict(meta)
    view["meta"]["scoped_college"] = col
    view["meta"]["scope"] = (view.get("metrics") or {}).get("term", meta.get("term", ""))
    view["meta"]["scope_note"] = "本学院信息员报送（学院考核同口径）"
    try:  # 附：本院任课教师被评（可含外院学生报送），只作附表，不并入主口径
        teachers = store.list_teachers()
        tids = {str(t.get("tid") or "").strip() for t in teachers if (t.get("college") or "") == col}
        tids = {t for t in tids if t}
        tnames = {t.get("name") for t in teachers if (t.get("college") or "") == col and t.get("name")}
        tr = None
        if tids and "任课教师工号" in df.columns:
            ser = df["任课教师工号"].astype(str).str.strip()
            tr = df[ser.isin(tids) | ser.str.zfill(6).isin({t.zfill(6) for t in tids})]
        elif tnames and "任课教师姓名" in df.columns:
            tr = df[df["任课教师姓名"].isin(tnames)]
        if tr is not None and len(tr):
            view["teacher_records"] = tr.reset_index(drop=True)
            view["meta"]["teacher_scope"] = True
    except Exception:  # noqa: BLE001
        pass
    for k in ("colleges", "informants"):  # 学院/信息员维度只保留本院行，避免出现外院名单
        fr = view.get(k)
        try:
            if fr is not None and "college" in fr.columns:
                view[k] = fr[fr["college"] == col].reset_index(drop=True)
        except Exception:  # noqa: BLE001
            pass

    if len(COLLEGE_VIEW_CACHE) >= COLLEGE_VIEW_MAX:
        COLLEGE_VIEW_CACHE.pop(next(iter(COLLEGE_VIEW_CACHE)))
    COLLEGE_VIEW_CACHE[key] = view
    return view


def clear_college_cache():
    COLLEGE_VIEW_CACHE.clear()



# ------------------------------------------------------------------ 页面
@app.get("/")
def index():
    cfg = ai.load_config()
    ui = cfg["ui"]
    return render_template("index.html", org=ui.get("org_name", "教育督导中心"),
                           system_name=ui.get("system_name", "教育督导中心信息员评教分析平台"),
                           copyright=ui.get("copyright", ""), notice=ui.get("notice", ""),
                           icp=ui.get("icp", ""), tech=ui.get("tech", ""))


@app.get("/login")
def login_page():
    if session.get("uid"):
        return redirect(url_for("index"))
    cfg = ai.load_config()
    ui = cfg["ui"]
    return render_template("login.html", org=ui.get("org_name", "教育督导中心"),
                           system_name=ui.get("system_name", "教育督导中心信息员评教分析平台"),
                           copyright=ui.get("copyright", ""), notice=ui.get("notice", ""),
                           icp=ui.get("icp", ""), tech=ui.get("tech", ""))


# ------------------------------------------------------------------ 认证
@app.post("/api/auth/login")
def api_login():
    d = request.get_json(force=True, silent=True) or {}
    ok, msg, u = auth.login(d.get("username", ""), d.get("password", ""))
    if not ok:
        return jsonify({"error": msg}), 401
    return jsonify({"ok": True, "user": auth.me_payload(u)})


@app.post("/api/auth/logout")
def api_logout():
    auth.logout()
    return jsonify({"ok": True})


@app.get("/api/auth/me")
def api_me():
    u = getattr(g, "user", None)
    if not u:
        return jsonify({"error": "请先登录", "code": "unauthorized"}), 401
    return jsonify({"user": auth.me_payload(u)})


@app.post("/api/auth/password")
def api_password():
    u = auth.current_user()
    d = request.get_json(force=True) or {}
    old, new = d.get("old") or "", d.get("new") or ""
    if len(new) < 8:
        return jsonify({"error": "新密码至少 8 位"}), 400
    if new == old:
        return jsonify({"error": "新密码不能与原密码相同"}), 400
    if not auth.checkpw(u.get("pass_hash"), old):
        return jsonify({"error": "原密码不正确"}), 400
    store.set_user_password(u["id"], auth.hashpw(new), 0)
    return jsonify({"ok": True})


@app.post("/api/auth/profile")
def api_profile():
    """本人修改个人信息（姓名、手机号）。账号、角色、学院只能由管理员维护。"""
    u = auth.current_user()
    d = request.get_json(force=True) or {}
    name = (d.get("name") or "").strip()
    phone = (d.get("phone") or "").strip()
    if len(name) < 2:
        return jsonify({"error": "姓名至少 2 个字"}), 400
    if phone and (not phone.isdigit() or len(phone) not in (7, 8, 11)):
        return jsonify({"error": "手机号格式不正确"}), 400
    with store.conn() as c:
        c.execute("UPDATE users SET name=?, phone=? WHERE id=?", (name, phone, u["id"]))
    return jsonify({"ok": True, "user": auth.me_payload(store.get_user_by_id(u["id"]))})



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
    role = (getattr(g, "user", None) or {}).get("role")
    settings = ai.masked(cfg) if role == "admin" else {"ui": ai.masked(cfg).get("ui", {})}
    return jsonify({"batches": store.list_batches(), "settings": settings,
                    "org": cfg["ui"].get("org_name"), "system_name": cfg["ui"].get("system_name"),
                    "ui": cfg["ui"], "role": role})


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
    safe_name = re.sub(r"[^\w\u4e00-\u9fa5.-]", "_", f.filename)
    path = os.path.join(store.UPLOADS, f"{stamp}_{safe_name}")
    f.save(path)
    cfg = ai.load_config()
    try:
        res = engine.analyze(path, {"rules": cfg.get("rules"), "term": term,
                                    "college_map": store.college_map()})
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
    full = _scope_res(bid)
    if not full:
        return jsonify({"error": "批次不存在"}), 404
    res = _college_view(full)
    b = store.get_batch(bid) if bid else None
    m = dict(res["metrics"])
    m["quota_rate"] = (res["config"].get("rules") or {}).get("informant", {}).get("quota_rate", .15)
    meta = res.get("meta") or {}
    info_rows = _informants_payload(res, mine=_my_college()) if res.get("informants") is not None else []
    return jsonify({
        "meta": {"id": bid, "name": meta.get("name") or (b or {}).get("name", ""),
                 "term": meta.get("term") or (b or {}).get("term", ""),
                 "created_at": meta.get("created_at") or (b or {}).get("created_at", ""),
                 "source": meta.get("source_name") or (b or {}).get("source_name", ""),
                 "aggregate": bool(meta.get("aggregate")), "scope": m.get("term", ""),
                 "scoped_college": meta.get("scoped_college") or "",
                 "scope_note": meta.get("scope_note") or ""},
        "metrics": m,
        "colleges": _colleges_payload(full, mine=_my_college()),
        "informants": info_rows,
        "informant_stats": _informant_stats(info_rows) if res.get("informants") is not None else {},
        "reasons": m.get("top_issues", []),
    })


@app.get("/api/batches/<int:bid>/records")
def records(bid):
    full = _scope_res(bid)
    if not full:
        return jsonify({"error": "批次不存在"}), 404
    df = _college_view(full)["records"]
    valid = request.args.get("valid", "")
    college = request.args.get("college", "")
    reason = request.args.get("reason", "")
    grade = request.args.get("grade", "")
    q = (request.args.get("q") or "").strip()
    d1 = (request.args.get("d1") or "").strip()
    d2 = (request.args.get("d2") or "").strip()
    iname = (request.args.get("iname") or "").strip()
    tname = (request.args.get("tname") or "").strip()
    course = (request.args.get("course") or "").strip()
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
    if d1 or d2:
        sub = view["submit_dt"]
        if d1:
            view = view[sub >= pd.to_datetime(d1)]
        if d2:
            sub2 = view["submit_dt"]
            view = view[sub2 < pd.to_datetime(d2) + pd.Timedelta(days=1)]
    if iname:
        view = view[view["信息员姓名"].astype(str).str.contains(iname, na=False)]
    if tname:
        view = view[view["任课教师姓名"].astype(str).str.contains(tname, na=False)]
    if course:
        view = view[view["课程"].astype(str).str.contains(course, na=False)]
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
            "class_place": (str(r["上课地点"]) if "上课地点" in view.columns and not pd.isna(r.get("上课地点")) else ""),
            "submit_time": str(r["提交时间"])[:19],
            "gap": None if pd.isna(r.gap) else _num(r.gap),
            "nchar": int(r.nchar), "cats": r.catstr, "score": int(r.score), "grade": r.grade,
            "valid": r.valid, "main_reason": r.main_reason, "reason": r.reason, "text": r.text,
        })
    facets = {"colleges": sorted(df["college"].unique().tolist()),
              "reasons": sorted([x for x in df["main_reason"].unique().tolist() if x]),
              "grades": sorted([x for x in df["grade"].unique().tolist() if x]),
              "courses": sorted([str(x) for x in df["课程"].dropna().unique().tolist()])[:400],
              "date_from": "", "date_to": ""}
    try:
        dt = pd.to_datetime(df["submit_dt"], errors="coerce").dropna()
        if len(dt):
            facets["date_from"] = dt.min().strftime("%Y-%m-%d")
            facets["date_to"] = dt.max().strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        pass
    return jsonify({"total": total, "page": page, "size": size, "rows": rows, "facets": facets})


@app.get("/api/batches/<int:bid>/informants")
def informants(bid):
    full = _scope_res(bid)
    if not full:
        return jsonify({"error": "批次不存在"}), 404
    res = _college_view(full)
    payload = _informants_payload(res, mine=_my_college()) if res.get("informants") is not None else []
    return jsonify({"rows": payload, "stats": _informant_stats(payload)})


@app.get("/api/batches/<int:bid>/colleges")
def colleges(bid):
    full = _scope_res(bid)
    if not full:
        return jsonify({"error": "批次不存在"}), 404
    return jsonify({"rows": _colleges_payload(full, mine=_my_college())})


@app.post("/api/batches/<int:bid>/ledger")
def ledger(bid):
    role = g.user.get("role")
    if role not in ("admin", "supervisor"):
        return jsonify({"error": "台账分与加分仅督导中心与系统管理员可录入"}), 403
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
    return jsonify({"ok": True, "rows": _colleges_payload(res, mine=_my_college())})


# ------------------------------------------------------------------ 操作日志
@app.get("/api/audit")
def audit_list():
    a = request.args
    return jsonify(audit.query(
        page=a.get("page") or 1, size=a.get("size") or 20,
        q=(a.get("q") or "").strip(), action=a.get("action") or "",
        uname=(a.get("uname") or "").strip(),
        day_from=(a.get("from") or "").strip(), day_to=(a.get("to") or "").strip(),
        ok=a.get("ok") or "", batch_id=a.get("batch") or None,
        only_revertible=(a.get("revertible") == "1")))


@app.get("/api/audit/meta")
def audit_meta():
    return jsonify(audit.meta())


@app.get("/api/audit/<int:aid>")
def audit_detail(aid):
    d = audit.get(aid)
    if not d:
        return jsonify({"error": "日志不存在"}), 404
    return jsonify(d)


@app.post("/api/audit/<int:aid>/revert")
def audit_revert(aid):
    ok, msg = audit.restore(aid, g.get("user"))
    if not ok:
        return jsonify({"error": msg}), 400
    clear_agg_cache()
    return jsonify({"ok": True, "message": msg})


def _informants_df(res):
    """把名册驱动的考核名单转成导出用的 DataFrame（与页面口径一致）。"""
    rows = _informants_payload(res)
    import pandas as _pd
    return _pd.DataFrame([{
        "college": r["college"], "信息员姓名": r["name"], "信息员学号": r["sid"],
        "n": r["n"], "valid": r["valid"], "invalid": r["invalid"], "rate": r["rate"],
        "course": r["course"], "week": r["week"], "valid_score": r["valid_score"],
        "duprate": r["duprate"], "constrrate": r["constr"], "earlyrate": r["early"],
        "score_total": r["score"], "rank": r["rank"], "quota": r["quota"], "level": r["level"],
    } for r in rows])


# ------------------------------------------------------------------ 导出
@app.get("/api/batches/<int:bid>/export.xlsx")
def export_xlsx(bid):
    res = _college_view(_scope_res(bid))
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    meta = res.get("meta") or {}
    b = store.get_batch(bid) if bid else None
    led = {} if meta.get("aggregate") else store.get_ledger(bid)
    tpl = (request.args.get("template") or "full")
    if tpl == "source":
        data = exporter.build_source(res)
        tag0 = meta.get("term") or (b or {}).get("term") or (b or {}).get("name") or "统计范围"
        fn = f"信息员评教源数据_{tag0}_{time.strftime('%Y%m%d')}.xlsx"
        return send_file(io.BytesIO(data), as_attachment=True, download_name=fn,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    res2 = dict(res)
    try:
        res2["informants"] = _informants_df(res)
    except Exception:
        pass
    data = exporter.build_xlsx(res2, led, template=tpl)
    tag = meta.get("term") or (b or {}).get("term") or (b or {}).get("name") or "统计范围"
    tname = {"brief": "学院简报", "informant": "信息员考核单", "detail": "明细核查单"}.get(
        (request.args.get("template") or "full"), "完整台账")
    fn = f"信息员评教质量分析_{tname}_{tag}_{time.strftime('%Y%m%d')}.xlsx"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=fn,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/batches/<int:bid>/source-file")
def source_file(bid):
    """原始上报文件调阅：校级返回上传原表；学院/站长返回本院源数据。"""
    b = store.get_batch(bid)
    if not b:
        return jsonify({"error": "批次不存在"}), 404
    role = g.user["role"]
    if role in ("college", "station"):
        res = _college_view(_scope_res(bid))
        if not res:
            return jsonify({"error": "批次不存在"}), 404
        data = exporter.build_source(res)
        fn = f"本院源数据_{(res.get('meta') or {}).get('term') or b.get('term') or b.get('name') or ''}_{time.strftime('%Y%m%d')}.xlsx"
        return send_file(io.BytesIO(data), as_attachment=True, download_name=fn,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    path = b.get("stored_path") or ""
    if not path or not os.path.exists(path):
        return jsonify({"error": "原始文件已不在服务器上（可能被清理），请使用「源数据导出」"}), 404
    name = b.get("source_name") or os.path.basename(path)
    if not name.lower().endswith((".xlsx", ".xls", ".xlsm")):
        name += ".xlsx"
    return send_file(path, as_attachment=True, download_name=name)


@app.get("/api/batches/<int:bid>/report")
def report_file(bid):
    fmt = request.args.get("format", "md")
    res = _college_view(_scope_res(bid))
    if not res:
        return jsonify({"error": "批次不存在"}), 404
    meta = res.get("meta") or {}
    b = store.get_batch(bid) if bid else None
    led = {} if meta.get("aggregate") else store.get_ledger(bid)
    tag = meta.get("term") or (b or {}).get("term") or (b or {}).get("name") or "统计范围"
    stem = f"信息员评教质量分析报告_{tag}_{time.strftime('%Y%m%d')}"
    if fmt == "print":
        return Response(report.build_print_html(res, led), mimetype="text/html")
    if fmt == "docx":
        from docx_report import build_docx
        data = build_docx(res, led)
        return send_file(io.BytesIO(data), as_attachment=True, download_name=stem + ".docx",
                         mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if fmt == "html":
        html = report.build_html(res, led)
        return send_file(io.BytesIO(html.encode("utf-8")), as_attachment=True, download_name=stem + ".html",
                         mimetype="text/html")
    md = report.build_report(res, led)
    return send_file(io.BytesIO(md.encode("utf-8")), as_attachment=True, download_name=stem + ".md",
                     mimetype="text/markdown")


@app.get("/api/batches/<int:bid>/report/preview")
def report_preview(bid):
    res = _college_view(_scope_res(bid))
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


@app.post("/api/rules/parse")
def parse_rules_doc():
    """上传一份制度文件，自动识别其中的参数值（只识别、不保存）。"""
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "请选择要识别的文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".docx", ".pdf", ".xlsx", ".xlsm", ".csv", ".txt", ".md", ".json"):
        return jsonify({"error": "支持 .docx / .pdf / .xlsx / .csv / .txt / .md"}), 400
    tmp = os.path.join(tempfile.gettempdir(), "ruleparse_%s%s" % (uuid.uuid4().hex, ext))
    f.save(tmp)
    try:
        res = ruleparse.parse_rules_file(tmp, f.filename)
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return jsonify(res)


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
            res = engine.analyze(full["stored_path"], {"rules": rules, "term": full.get("term") or "",
                                                       "college_map": store.college_map()})
            store.update_batch_result(full["id"], res["config"], res["metrics"])
            res["meta"] = {"id": full["id"], "name": full["name"], "term": full["term"],
                           "created_at": full["created_at"], "source_name": full["source_name"]}
            res["college_sig"] = _college_sig()[0]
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
        res = engine.analyze(full["stored_path"], {"rules": rules, "term": full.get("term") or "",
                                                   "college_map": store.college_map()})
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"重算失败：{type(e).__name__} {e}"}), 400
    store.update_batch_result(full["id"], res["config"], res["metrics"])
    res["meta"] = {"id": full["id"], "name": full["name"], "term": full["term"],
                   "created_at": full["created_at"], "source_name": full["source_name"]}
    res["college_sig"] = _college_sig()[0]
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


@app.post("/api/form-options")
def save_form_options():
    """督导中心与系统管理员维护评教填报的下拉选项（节次、周次范围、常用地点）。"""
    d = request.get_json(force=True) or {}
    src = d.get("form") if isinstance(d.get("form"), dict) else d
    cfg = ai.load_config()
    cur = ((cfg.get("ui") or {}).get("form") or {})

    def _lines(v):
        if isinstance(v, str):
            v = v.splitlines()
        return [str(x).strip() for x in (v or []) if str(x).strip()]

    form = {
        "periods": _lines(src.get("periods")) or cur.get("periods") or [],
        "places": _lines(src.get("places")),
        "weeks": max(1, min(30, int(src.get("weeks") or cur.get("weeks") or 20))),
        "term_start": str(src.get("term_start") or cur.get("term_start") or "2026-09-07").strip(),
        "allow_free": bool(src.get("allow_free", cur.get("allow_free", True))),
    }
    cfg.setdefault("ui", {})["form"] = form
    ai.save_config(cfg)
    return jsonify({"ok": True, "form": form, "settings": ai.masked(cfg)})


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


@app.get("/api/settings/balance")
def api_balance():
    """查询大模型接口账户余额（仅返回金额，不回传 Key）。"""
    cfg = ai.load_config()
    a = cfg.get("ai") or {}
    key = (a.get("api_key") or "").strip()
    base = (a.get("base_url") or "").strip().rstrip("/")
    if not key:
        return jsonify({"ok": False, "message": "未配置 API Key"})
    if "deepseek" not in base.lower():
        return jsonify({"ok": False, "message": "当前接口不提供余额查询（DeepSeek 支持）"})
    root = base[:-3].rstrip("/") if base.endswith("/v1") else base
    import requests
    try:
        r = requests.get(root + "/user/balance",
                         headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}, timeout=15)
        if r.status_code >= 400:
            return jsonify({"ok": False, "message": f"接口返回 {r.status_code}：{r.text[:150]}"})
        d = r.json()
        return jsonify({"ok": True, "is_available": d.get("is_available"),
                        "balance_infos": d.get("balance_infos") or []})
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "message": f"{type(e).__name__}: {e}"})


# ------------------------------------------------------------------ 账号管理（系统管理员）
def _xlsx(data: bytes, name: str):
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/users")
def list_users():
    rows = store.list_users()
    col = _my_college()
    if col:
        rows = [r for r in rows if r["role"] == "informant" and (r.get("college") or "") == col]
    for r in rows:
        r["role_name"] = auth.role_name(r["role"])
        r["custom_role"] = auth.is_custom(r["role"])
        r["must_change"] = bool(r.get("must_change"))
    roles = {r["code"]: r["name"] for r in store.list_roles() if r.get("status") != "停用"}
    for k, v in auth.all_roles().items():
        roles.setdefault(k, v)
    cards = store.list_roles()
    for c in cards:
        c["in_use"] = sum(1 for r in store.list_users() if r["role"] == c["code"])
        c["builtin"] = bool(c.get("builtin"))
    return jsonify({"rows": rows, "roles": roles,
                    "role_cards": cards,
                    "builtin_pages": auth.BUILTIN_PAGES})


@app.post("/api/users")
def save_user():
    d = request.get_json(force=True) or {}
    username = (d.get("username") or "").strip()
    name = (d.get("name") or "").strip()
    role = d.get("role") or "college"
    me = (g.user or {}).get("role")
    mycol = _my_college()
    old = store.get_user(username) if username else None
    if not username or not name:
        return jsonify({"error": "账号与姓名必填"}), 400
    if me == "college":
        if not mycol:
            return jsonify({"error": "二级学院账号未配置所属学院"}), 403
        if old and not (old["role"] == "informant" and (old.get("college") or "") == mycol):
            return jsonify({"error": "只能维护本学院信息员账号"}), 403
        role = "informant"
        d["college"] = mycol
    if me == "supervisor":
        if role == "admin" or (old and old["role"] == "admin"):
            return jsonify({"error": "督导中心不能创建或修改系统管理员账号"}), 403
    if role not in auth.all_roles():
        return jsonify({"error": "角色不正确"}), 400
    if role == "college" and not (d.get("college") or "").strip():
        return jsonify({"error": "二级学院账号必须选择所属学院"}), 400
    pw = d.get("password") or ("" if old else username)
    uid = store.upsert_user(username, name, role, d.get("college", ""), d.get("phone", ""),
                            d.get("status", "启用"), auth.hashpw(pw) if pw else None, 1)
    if role == "informant" and (d.get("college") or "").strip():
        store.set_informant_college(username, d["college"].strip())
    return jsonify({"ok": True, "id": uid, "initial_password": pw if not old else ""})


@app.post("/api/users/<int:uid>/reset")
def reset_user(uid):
    u = store.get_user_by_id(uid)
    if not u:
        return jsonify({"error": "账号不存在"}), 404
    me = (g.user or {}).get("role")
    mycol = _my_college()
    if me == "college" and not (u["role"] == "informant" and (u.get("college") or "") == mycol):
        return jsonify({"error": "只能重置本学院信息员账号"}), 403
    if me == "supervisor" and u["role"] == "admin":
        return jsonify({"error": "督导中心不能重置系统管理员密码"}), 403
    if u["role"] == "admin" and u["username"] == "admin":
        pw = "admin123"
    else:
        pw = u["username"]
    store.set_user_password(uid, auth.hashpw(pw), 1)
    return jsonify({"ok": True, "password": pw})


@app.delete("/api/users/<int:uid>")
def remove_user(uid):
    u = store.get_user_by_id(uid)
    if not u:
        return jsonify({"error": "账号不存在"}), 404
    me = (g.user or {}).get("role")
    if me == "college":
        return jsonify({"error": "删除账号仅督导中心或系统管理员可操作"}), 403
    if me == "supervisor" and u["role"] != "informant":
        return jsonify({"error": "督导中心只能删除信息员账号"}), 403
    if u["username"] == "admin":
        return jsonify({"error": "内置管理员不能删除"}), 400
    if u["id"] == (g.user or {}).get("id"):
        return jsonify({"error": "不能删除当前登录账号"}), 400
    store.delete_user(uid)
    return jsonify({"ok": True})


@app.get("/api/users/template.xlsx")
def users_tpl():
    return _xlsx(imports.users_template(), "账号导入模板.xlsx")


# ------------------------------------------------------------------ 角色设置（系统管理员）
ROLE_PAGE_KEYS = ("overview,records,colleges,exam,export,files,notices,roster,users,rules,formopts,informants,certs,import,chat,my,submit")


@app.get("/api/roles")
def list_roles():
    rows = store.list_roles()
    for r in rows:
        r["builtin"] = bool(r.get("builtin"))
        r["in_use"] = sum(1 for u in store.list_users() if u["role"] == r["code"])
        r["page_list"] = [] if r["builtin"] else [x for x in (r.get("pages") or "").split(",") if x]
    return jsonify({"rows": rows, "page_keys": ROLE_PAGE_KEYS.split(","),
                    "builtin_pages": auth.BUILTIN_PAGES})


@app.post("/api/roles")
def save_role():
    d = request.get_json(force=True) or {}
    code = re.sub(r"[^a-z0-9_]", "", (d.get("code") or "").strip().lower())
    name = (d.get("name") or "").strip()
    pages = [p for p in (d.get("pages") or []) if p in ROLE_PAGE_KEYS.split(",")]
    if not name:
        return jsonify({"error": "角色名称必填"}), 400
    if not code:
        return jsonify({"error": "角色编码只能用英文字母、数字和下划线"}), 400
    if code in auth.ROLES:
        return jsonify({"error": "内置角色的编码不能修改，请新建角色"}), 400
    if not pages:
        return jsonify({"error": "至少勾选一个可访问页面"}), 400
    old = store.get_role(code)
    store.upsert_role(code, name, ",".join(pages), builtin=0,
                      status=d.get("status") or "启用", sort=int(d.get("sort") or 50))
    return jsonify({"ok": True, "created": not old, "code": code})


@app.delete("/api/roles/<code>")
def remove_role(code):
    r = store.get_role(code)
    if not r:
        return jsonify({"error": "角色不存在"}), 404
    if r.get("builtin"):
        return jsonify({"error": "内置角色不能删除"}), 400
    if any(u["role"] == code for u in store.list_users()):
        return jsonify({"error": "该角色下还有账号，请先调整这些账号的角色"}), 400
    store.delete_role(code)
    return jsonify({"ok": True})


@app.post("/api/users/import")
def import_users():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请选择文件"}), 400
    try:
        rows, errs = imports.parse_users(f.read())
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"解析失败：{e}"}), 400
    created = updated = 0
    for r in rows:
        existed = store.get_user(r["username"])
        store.upsert_user(r["username"], r["name"], r["role"], r["college"], r["phone"], r["status"],
                          None if existed else auth.hashpw(r["username"]), 1)
        created += 0 if existed else 1
        updated += 1 if existed else 0
    return jsonify({"ok": created + updated, "created": created, "updated": updated,
                    "errors": errs[:50], "error_count": len(errs)})


# ------------------------------------------------------------------ 名册管理（系统管理员）
@app.get("/api/teachers")
def list_teachers():
    return jsonify({"rows": store.list_teachers()})


@app.post("/api/teachers")
def create_teacher():
    d = request.get_json(silent=True) or {}
    tid = str(d.get("tid") or "").strip()
    name = str(d.get("name") or "").strip()
    if not tid or not name:
        return jsonify({"error": "工号与姓名必填"}), 400
    if store.get_teacher(tid):
        return jsonify({"error": f"工号 {tid} 已存在"}), 409
    store.upsert_teacher(tid, name, d.get("college", ""), d.get("title", ""),
                         d.get("status") or "在岗", d.get("note", ""))
    return jsonify({"ok": True, "tid": tid})


@app.put("/api/teachers/<tid>")
def update_teacher(tid):
    old = store.get_teacher(tid)
    if not old:
        return jsonify({"error": "未找到该教师"}), 404
    d = request.get_json(silent=True) or {}
    name = str(d.get("name") or "").strip()
    if not name:
        return jsonify({"error": "姓名必填"}), 400
    store.upsert_teacher(tid, name, d.get("college", old.get("college") or ""),
                         d.get("title", old.get("title") or ""),
                         d.get("status") or old.get("status") or "在岗",
                         d.get("note", old.get("note") or ""))
    return jsonify({"ok": True})


@app.delete("/api/teachers/<tid>")
def remove_teacher(tid):
    n = store.delete_teacher(tid)
    if not n:
        return jsonify({"error": "未找到该教师"}), 404
    return jsonify({"ok": True})


@app.get("/api/teachers/template.xlsx")
def teachers_tpl():
    return _xlsx(imports.teachers_template(), "教师名册导入模板.xlsx")


@app.post("/api/teachers/import")
def import_teachers():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请选择文件"}), 400
    try:
        rows, errs = imports.parse_teachers(f.read())
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"解析失败：{e}"}), 400
    for r in rows:
        store.upsert_teacher(r["tid"], r["name"], r["college"], r["title"], r["status"], r["note"])
    return jsonify({"ok": len(rows), "errors": errs[:50], "error_count": len(errs)})


@app.get("/api/informants")
def list_informants():
    rows = store.list_informants()
    col = _my_college()
    if col:
        rows = [r for r in rows if (r.get("college") or "") == col]
    return jsonify({"rows": rows, "scope_college": col})


@app.post("/api/informants")
def create_informant():
    d = request.get_json(silent=True) or {}
    sid = str(d.get("sid") or "").strip()
    name = str(d.get("name") or "").strip()
    if not sid or not name:
        return jsonify({"error": "学号与姓名必填"}), 400
    if store.get_informant(sid):
        return jsonify({"error": f"学号 {sid} 已存在"}), 409
    status = d.get("status") or "在册"
    mycol = _my_college()
    college = mycol or d.get("college", "")
    store.upsert_informant(sid, name, college, d.get("class_name", ""),
                           status, d.get("phone", ""), d.get("note", ""))
    acc = None
    if status == "在册" and not store.get_user(sid):
        store.upsert_user(sid, name, "informant", college, "", "启用",
                          auth.hashpw(sid), 1)
        acc = sid
    clear_agg_cache()
    return jsonify({"ok": True, "sid": sid, "account_created": acc})


@app.put("/api/informants/<sid>")
def update_informant(sid):
    old = store.get_informant(sid)
    if not old:
        return jsonify({"error": "未找到该信息员"}), 404
    d = request.get_json(silent=True) or {}
    name = str(d.get("name") or "").strip()
    if not name:
        return jsonify({"error": "姓名必填"}), 400
    mycol = _my_college()
    if mycol and (old.get("college") or "") != mycol:
        return jsonify({"error": "只能维护本学院信息员"}), 403
    store.upsert_informant(sid, name, mycol or d.get("college", old.get("college") or ""),
                           d.get("class_name", old.get("class_name") or ""),
                           d.get("status") or old.get("status") or "在册",
                           d.get("phone", old.get("phone") or ""),
                           d.get("note", old.get("note") or ""))
    store.set_user_college(sid, mycol or d.get("college", old.get("college") or ""))
    clear_agg_cache()
    return jsonify({"ok": True})


@app.post("/api/informants/<sid>/reset-password")
def reset_informant_password(sid):
    """重置信息员登录密码（默认重置为学号，首登强制改密）。"""
    info = store.get_informant(sid)
    if not info:
        return jsonify({"error": "未找到该信息员"}), 404
    mycol = _my_college()
    if mycol and (info.get("college") or "") != mycol:
        return jsonify({"error": "只能重置本学院信息员密码"}), 403
    pw = sid
    u = store.get_user(sid)
    if u:
        if u["role"] != "informant":
            return jsonify({"error": "该学号对应非信息员账号，请在账号管理处理"}), 400
        store.set_user_password(u["id"], auth.hashpw(pw), 1)
    else:
        store.upsert_user(sid, info.get("name") or "", "informant", info.get("college") or "",
                          "", "启用", auth.hashpw(pw), 1)
    return jsonify({"ok": True, "password": pw, "account_created": not bool(u)})


@app.delete("/api/informants/<sid>")
def remove_informant(sid):
    n = store.delete_informant(sid)
    if not n:
        return jsonify({"error": "未找到该信息员"}), 404
    clear_agg_cache()
    return jsonify({"ok": True})


@app.get("/api/informants/template.xlsx")
def informants_tpl():
    return _xlsx(imports.informants_template(), "学生信息员名册导入模板.xlsx")


@app.post("/api/informants/import")
def import_informants():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请选择文件"}), 400
    try:
        rows, errs = imports.parse_informants(f.read())
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"解析失败：{e}"}), 400
    mycol = _my_college()
    if mycol:
        for r in rows:
            r["college"] = mycol
    for r in rows:
        store.upsert_informant(r["sid"], r["name"], r["college"], r["class_name"], r["status"],
                               r["phone"], r["note"])
    if mycol:
        created = 0
        for r in rows:
            if (r.get("status") or "在册") != "在册" or store.get_user(r["sid"]):
                continue
            store.upsert_user(r["sid"], r["name"], "informant", mycol, "", "启用",
                              auth.hashpw(r["sid"]), 1)
            created += 1
        return jsonify({"ok": len(rows), "errors": errs[:50], "error_count": len(errs),
                        "accounts_created": created, "accounts_updated": 0, "accounts_disabled": 0,
                        "accounts_conflict": 0})
    synced = _sync_roster_accounts(False)
    clear_agg_cache()
    return jsonify({"ok": len(rows), "errors": errs[:50], "error_count": len(errs),
                    "accounts_created": synced["created_count"],
                    "accounts_updated": synced["updated_count"],
                    "accounts_disabled": synced["disabled_count"],
                    "accounts_conflict": synced["conflict_count"]})


# ------------------------------------------------------------------ 站长名册
STATION_HEADERS = ["工号", "姓名", "学院", "状态", "手机", "备注"]


@app.get("/api/stations")
def list_stations():
    rows = store.list_stations()
    mycol = _my_college()
    if mycol:
        rows = [r for r in rows if (r.get("college") or "") == mycol]
    return jsonify({"rows": rows})


@app.post("/api/stations")
def create_station():
    d = request.get_json(silent=True) or {}
    tid = str(d.get("tid") or "").strip()
    name = str(d.get("name") or "").strip()
    if not tid or not name:
        return jsonify({"error": "工号与姓名必填"}), 400
    if store.get_station(tid):
        return jsonify({"error": f"工号 {tid} 已在站长名册中"}), 409
    mycol = _my_college()
    college = mycol or str(d.get("college") or "").strip()
    if not college:
        return jsonify({"error": "请填写所属学院"}), 400
    status = d.get("status") or "在册"
    store.upsert_station(tid, name, college, status, d.get("phone", ""), d.get("note", ""))
    acc = None
    if status == "在册" and not store.get_user(tid):
        store.upsert_user(tid, name, "station", college, "", "启用", auth.hashpw(tid), 1)
        acc = tid
    return jsonify({"ok": True, "tid": tid, "account_created": acc})


@app.put("/api/stations/<tid>")
def update_station(tid):
    old = store.get_station(tid)
    if not old:
        return jsonify({"error": "未找到该站长"}), 404
    d = request.get_json(silent=True) or {}
    name = str(d.get("name") or "").strip()
    if not name:
        return jsonify({"error": "姓名必填"}), 400
    mycol = _my_college()
    if mycol and (old.get("college") or "") != mycol:
        return jsonify({"error": "只能维护本学院站长"}), 403
    college = mycol or str(d.get("college") or old.get("college") or "").strip()
    store.upsert_station(tid, name, college, d.get("status") or old.get("status") or "在册",
                         d.get("phone", old.get("phone") or ""), d.get("note", old.get("note") or ""))
    return jsonify({"ok": True})


@app.post("/api/stations/<tid>/reset-password")
def reset_station_password(tid):
    info = store.get_station(tid)
    if not info:
        return jsonify({"error": "未找到该站长"}), 404
    mycol = _my_college()
    if mycol and (info.get("college") or "") != mycol:
        return jsonify({"error": "只能重置本学院站长密码"}), 403
    pw = tid
    u = store.get_user(tid)
    if u:
        if u["role"] != "station":
            return jsonify({"error": "该工号对应非站长账号，请在账号管理处理"}), 400
        store.set_user_password(u["id"], auth.hashpw(pw), 1)
    else:
        store.upsert_user(tid, info.get("name") or "", "station", info.get("college") or "",
                          "", "启用", auth.hashpw(pw), 1)
    return jsonify({"ok": True, "password": pw, "account_created": not bool(u)})


@app.delete("/api/stations/<tid>")
def remove_station(tid):
    n = store.delete_station(tid)
    if not n:
        return jsonify({"error": "未找到该站长"}), 404
    return jsonify({"ok": True})


@app.get("/api/stations/template.xlsx")
def stations_tpl():
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "站长名册"
    ws.append(STATION_HEADERS)
    for i, c in enumerate(ws[1], 1):
        c.font = Font(name="微软雅黑", bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E79")
        c.alignment = Alignment(horizontal="center")
        ws.column_dimensions[chr(64 + i)].width = 18
    ws.append(["T20260101", "张力", "文旅学院", "在册", "13800000000", "示例行，导入前请删除"])
    bio = io.BytesIO()
    wb.save(bio)
    return _xlsx(bio.getvalue(), "站长名册导入模板.xlsx")


@app.post("/api/stations/import")
def import_stations():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请选择文件"}), 400
    try:
        df = pd.read_excel(io.BytesIO(f.read()))
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"解析失败：{e}"}), 400
    cols = {str(c).strip(): c for c in df.columns}
    need = [c for c in ("工号", "姓名") if c not in cols]
    if need:
        return jsonify({"error": f"缺少列：{'、'.join(need)}"}), 400
    mycol = _my_college()
    ok, errs = 0, []
    for idx, r in df.iterrows():
        tid = str(r[cols["工号"]] or "").strip()
        name = str(r[cols["姓名"]] or "").strip()
        if not tid or tid.lower() == "nan" or not name or name.lower() == "nan":
            errs.append(f"第 {idx + 2} 行：工号或姓名为空")
            continue
        college = mycol or (str(r[cols["学院"]]).strip() if "学院" in cols and pd.notna(r[cols["学院"]]) else "")
        if not college:
            errs.append(f"第 {idx + 2} 行：缺少学院")
            continue
        status = str(r[cols["状态"]]).strip() if "状态" in cols and pd.notna(r[cols["状态"]]) else "在册"
        phone = str(r[cols["手机"]]).strip() if "手机" in cols and pd.notna(r[cols["手机"]]) else ""
        note = str(r[cols["备注"]]).strip() if "备注" in cols and pd.notna(r[cols["备注"]]) else ""
        store.upsert_station(tid, name, college, status, phone, note)
        if status == "在册" and not store.get_user(tid):
            store.upsert_user(tid, name, "station", college, "", "启用", auth.hashpw(tid), 1)
        ok += 1
    return jsonify({"ok": ok, "errors": errs[:50], "error_count": len(errs)})


# ------------------------------------------------------------------ 公告
@app.get("/api/notices")
def list_notices():
    role = g.user["role"]
    mycol = _my_college() or ""
    rows = store.list_notices()
    out = []
    for n in rows:
        aud = (n.get("audience") or "all")
        tgt = (n.get("target_college") or "")
        owner = (n.get("from_college") or "")
        ok = False
        if role in ("admin", "supervisor"):
            ok = True
        elif role == "college":
            ok = (aud == "all") or (aud == "college" and (not tgt or tgt == mycol)) \
                or (bool(mycol) and owner == mycol)
        elif role in ("informant", "station"):
            if aud == "all":
                ok = True
            elif aud == role:
                ok = (not tgt) or (tgt == mycol)
        if ok:
            out.append(n)
    return jsonify({"rows": out, "can_post": role in ("admin", "supervisor", "college"),
                    "urgent_count": sum(1 for n in out if n.get("urgent")),
                    "colleges": sorted(set(engine.COLLEGE_MAP.values()))})


@app.post("/api/notices")
def create_notice():
    role = g.user["role"]
    if role not in ("admin", "supervisor", "college"):
        return jsonify({"error": "当前账号不能发布公告"}), 403
    d = request.get_json(silent=True) or {}
    title = str(d.get("title") or "").strip()
    body = str(d.get("body") or "").strip()
    if not title or not body:
        return jsonify({"error": "标题与正文必填"}), 400
    aud = str(d.get("audience") or "").strip()
    allowed = {"admin": ("all", "college", "informant", "station"),
               "supervisor": ("all", "college", "informant", "station"),
               "college": ("informant", "station")}[role]
    if aud not in allowed:
        return jsonify({"error": "发布对象不在权限范围内"}), 403
    mycol = g.user.get("college") or ""
    if role == "college":
        if not mycol:
            return jsonify({"error": "学院账号未绑定学院"}), 400
        target = mycol                     # 学院只能发给本院
    else:
        target = str(d.get("target_college") or "").strip()
        if target and target not in set(engine.COLLEGE_MAP.values()):
            return jsonify({"error": "指定的二级学院不存在"}), 400
    nid = store.add_notice(title, body, role, g.user.get("name") or "", mycol, aud,
                           urgent=1 if d.get("urgent") else 0, target_college=target)
    return jsonify({"ok": True, "id": nid})


@app.delete("/api/notices/<int:nid>")
def remove_notice(nid):
    role = g.user["role"]
    row = next((n for n in store.list_notices() if n["id"] == nid), None)
    if not row:
        return jsonify({"error": "公告不存在"}), 404
    if role == "admin":
        pass
    elif role == "supervisor" and row["from_role"] in ("admin", "supervisor", "college"):
        pass
    elif role == "college" and row["from_role"] == "college" and row["from_college"] == (g.user.get("college") or ""):
        pass
    else:
        return jsonify({"error": "只能删除本人（或本级）发布的公告"}), 403
    store.delete_notice(nid)
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 制度文件
@app.get("/api/docs")
def api_docs():
    rows = store.list_docs()
    out = []
    for r in rows:
        path = r.get("file_path") or ""
        has = bool(path) and os.path.exists(path)
        ext = os.path.splitext(r.get("file_name") or path)[1].lower()
        out.append({"key": r["key"], "title": r["title"], "summary": r["summary"],
                    "status": r["status"], "doc_no": r["doc_no"], "issued_at": r["issued_at"],
                    "file_name": r["file_name"], "has_file": has,
                    "sort": r.get("sort", 50),
                    "is_pdf": ext == ".pdf",
                    "url": f"/api/docs/{r['key']}/file" if has else "",
                    "updated_at": r["updated_at"], "updated_by": r["updated_by"]})
    return jsonify({"rows": out, "can_upload": g.user["role"] in ("admin", "supervisor")})


@app.post("/api/docs")
def api_docs_create():
    """新建制度文件条目（系统管理员、督导中心）。可同时上传正文。"""
    if g.user["role"] not in ("admin", "supervisor"):
        return jsonify({"error": "仅督导中心与系统管理员可新建制度文件"}), 403
    if request.files.get("file") or request.form:
        title = (request.form.get("title") or "").strip()
        body = request.form
    else:
        d = request.get_json(silent=True) or {}
        title = (d.get("title") or "").strip()
        body = d
    if not title:
        return jsonify({"error": "文件标题必填"}), 400
    key = re.sub(r"[^a-z0-9_]", "", (body.get("key") or "").strip().lower())
    if not key:
        key = "doc_" + uuid.uuid4().hex[:8]
    if store.get_doc(key):
        return jsonify({"error": "文件编码已存在，请换一个"}), 409
    f = request.files.get("file")
    fname = fpath = ""
    if f and f.filename:
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in (".pdf", ".docx", ".doc"):
            return jsonify({"error": "只支持 PDF 或 Word"}), 400
        fpath = os.path.join(store.DOCS, key + ext)
        f.save(fpath)
        fname = f.filename
    store.add_doc(key, title, str(body.get("summary") or "").strip(),
                  str(body.get("status") or "试行").strip(), str(body.get("doc_no") or "").strip(),
                  str(body.get("issued_at") or "").strip(), fname, fpath,
                  int(body.get("sort") or 50), g.user.get("name") or g.user.get("username") or "")
    return jsonify({"ok": True, "key": key, "has_file": bool(fpath)})


@app.put("/api/docs/<key>")
def api_docs_update(key):
    if g.user["role"] not in ("admin", "supervisor"):
        return jsonify({"error": "仅督导中心与系统管理员可修改制度文件"}), 403
    d = request.get_json(silent=True) or {}
    ok = store.update_doc_meta(key, d.get("title"), d.get("summary"), d.get("status"),
                               d.get("doc_no"), d.get("issued_at"), d.get("sort"),
                               g.user.get("name") or g.user.get("username") or "")
    if not ok:
        return jsonify({"error": "文件不存在"}), 404
    return jsonify({"ok": True})


@app.delete("/api/docs/<key>")
def api_docs_delete(key):
    if g.user["role"] not in ("admin", "supervisor"):
        return jsonify({"error": "仅督导中心与系统管理员可删除制度文件"}), 403
    doc = store.delete_doc(key)
    if not doc:
        return jsonify({"error": "文件不存在"}), 404
    return jsonify({"ok": True})


@app.post("/api/docs/<key>/upload")
def api_docs_upload(key):
    if g.user["role"] not in ("admin", "supervisor"):
        return jsonify({"error": "仅督导中心与系统管理员可上传"}), 403
    doc = store.get_doc(key)
    if not doc:
        return jsonify({"error": "文件不存在"}), 404
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "请选择文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".pdf", ".docx", ".doc"):
        return jsonify({"error": "只支持 PDF 或 Word"}), 400
    path = os.path.join(store.DOCS, key + ext)
    f.save(path)
    status = (request.form.get("status") or doc["status"] or "试行").strip()
    doc_no = (request.form.get("doc_no") or "").strip()
    issued_at = (request.form.get("issued_at") or "").strip()
    store.update_doc_file(key, f.filename, path, status, doc_no, issued_at,
                          g.user.get("name") or g.user.get("username") or "")
    return jsonify({"ok": True})


@app.get("/api/docs/<key>/file")
def api_docs_file(key):
    doc = store.get_doc(key)
    path = (doc or {}).get("file_path") or ""
    if not path or not os.path.exists(path):
        return jsonify({"error": "文件尚未上传"}), 404
    inline = path.lower().endswith(".pdf") and request.args.get("dl") != "1"
    return send_file(path, as_attachment=not inline,
                     download_name=doc.get("file_name") or os.path.basename(path))


@app.get("/api/docs/<key>/preview")
def api_docs_preview(key):
    """浏览器内预览：PDF 直接内嵌，Word（docx）转 HTML 返回。"""
    doc = store.get_doc(key)
    path = (doc or {}).get("file_path") or ""
    if not path or not os.path.exists(path):
        return jsonify({"error": "文件尚未上传"}), 404
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return jsonify({"type": "pdf", "url": f"/api/docs/{key}/file", "title": doc["title"]})
    if ext == ".docx":
        try:
            import mammoth
            with open(path, "rb") as f:
                html = mammoth.convert_to_html(f).value
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": f"Word 解析失败：{exc}"}), 500
        return jsonify({"type": "html", "html": html, "title": doc["title"]})
    if ext == ".doc":
        return jsonify({"error": "旧版 .doc 无法预览，请另存为 .docx 或 PDF 后上传"}), 400
    return jsonify({"error": "该格式暂不支持预览"}), 400


# ------------------------------------------------------------------ 优秀信息员奖状
CERT_ASSET_DIR = os.path.join(BASE, "data", "cert_assets")


def _cert_role_ok():
    return (g.user or {}).get("role") in ("admin", "supervisor")


def _cert_styles_payload():
    rows = store.list_cert_styles()
    if not rows:                       # 首次使用：新建一套标准样版
        lay = cert.normalize(cert.DEFAULT_LAYOUT)
        store.save_cert_style(None, "标准样版", json.dumps(lay, ensure_ascii=False), 1)
        rows = store.list_cert_styles()
    out = []
    for r in rows:
        try:
            data = json.loads(r.get("data") or "{}")
        except Exception:              # noqa: BLE001
            data = {}
        out.append({"id": r["id"], "name": r.get("name") or "未命名版式",
                    "is_default": int(r.get("is_default") or 0),
                    "updated_at": r.get("updated_at") or "",
                    "data": cert.normalize(data)})
    return out


def _cert_style_by_id(sid):
    if str(sid or "").isdigit():
        row = store.get_cert_style(int(sid))
        if row:
            try:
                return cert.normalize(json.loads(row.get("data") or "{}"))
            except Exception:          # noqa: BLE001
                pass
    rows = _cert_styles_payload()
    pick = [r for r in rows if r["is_default"]] or rows
    return pick[0]["data"] if pick else cert.normalize({})


@app.get("/api/cert-styles")
def api_cert_styles():
    if not _cert_role_ok():
        return jsonify({"error": "奖状版式仅督导中心与系统管理员可设置"}), 403
    return jsonify({"rows": _cert_styles_payload(), "fonts": cert.FONT_CHOICES,
                    "aligns": cert.ALIGN_CHOICES, "labels": cert.LABELS,
                    "order": cert.ORDER, "defaults": cert.DEFAULT_LAYOUT,
                    "presets": cert.PRESETS})


@app.post("/api/cert-styles")
def api_cert_style_save():
    if not _cert_role_ok():
        return jsonify({"error": "奖状版式仅督导中心与系统管理员可设置"}), 403
    d = request.get_json(force=True) or {}
    sid = d.get("id")
    if sid and not store.get_cert_style(sid):
        return jsonify({"error": "版式不存在或已被删除"}), 404
    name = str(d.get("name") or "").strip()[:30] or "未命名版式"
    lay = cert.normalize(d.get("data") or {})
    sid = store.save_cert_style(sid, name, json.dumps(lay, ensure_ascii=False))
    if d.get("make_default") or not store.default_cert_style():
        store.set_default_cert_style(sid)
    return jsonify({"ok": True, "id": sid, "name": name, "data": lay})


@app.post("/api/cert-styles/<int:sid>/default")
def api_cert_style_default(sid):
    if not _cert_role_ok():
        return jsonify({"error": "奖状版式仅督导中心与系统管理员可设置"}), 403
    if not store.get_cert_style(sid):
        return jsonify({"error": "版式不存在"}), 404
    store.set_default_cert_style(sid)
    return jsonify({"ok": True})


@app.delete("/api/cert-styles/<int:sid>")
def api_cert_style_delete(sid):
    if not _cert_role_ok():
        return jsonify({"error": "奖状版式仅督导中心与系统管理员可设置"}), 403
    rows = store.list_cert_styles()
    if len(rows) <= 1:
        return jsonify({"error": "至少要保留一套版式"}), 400
    row = store.get_cert_style(sid)
    if not row:
        return jsonify({"error": "版式不存在"}), 404
    store.delete_cert_style(sid)
    if int(row.get("is_default") or 0):
        left = store.list_cert_styles()
        if left:
            store.set_default_cert_style(left[0]["id"])
    return jsonify({"ok": True})


@app.get("/api/cert-style")
def get_cert_style():
    """兼容旧接口：返回当前默认版式。"""
    if not _cert_role_ok():
        return jsonify({"error": "奖状样式仅督导中心与系统管理员可设置"}), 403
    rows = _cert_styles_payload()
    pick = [r for r in rows if r["is_default"]] or rows
    return jsonify({"style": pick[0]["data"], "id": pick[0]["id"]})


@app.post("/api/cert-style")
def save_cert_style():
    """兼容旧接口：把传入的版式写进默认那套。"""
    if not _cert_role_ok():
        return jsonify({"error": "奖状样式仅督导中心与系统管理员可设置"}), 403
    d = request.get_json(force=True) or {}
    lay = cert.normalize(d.get("style") or d or {})
    rows = _cert_styles_payload()
    pick = [r for r in rows if r["is_default"]] or rows
    sid = store.save_cert_style(pick[0]["id"], pick[0]["name"],
                                json.dumps(lay, ensure_ascii=False))
    store.set_default_cert_style(sid)
    return jsonify({"ok": True, "style": lay, "id": sid})


@app.post("/api/cert-asset")
def cert_asset_upload():
    if not _cert_role_ok():
        return jsonify({"error": "仅督导中心与系统管理员可上传印章或底图"}), 403
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "请选择图片文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
        return jsonify({"error": "仅支持 PNG、JPG、WEBP、SVG 图片"}), 400
    if request.content_length and request.content_length > 4 * 1024 * 1024:
        return jsonify({"error": "图片不要超过 4MB"}), 400
    os.makedirs(CERT_ASSET_DIR, exist_ok=True)
    name = uuid.uuid4().hex + ext
    f.save(os.path.join(CERT_ASSET_DIR, name))
    return jsonify({"ok": True, "url": "/api/cert-asset/" + name})


@app.get("/api/cert-asset/<name>")
def cert_asset_file(name):
    if not _cert_role_ok():
        return jsonify({"error": "没有该操作权限"}), 403
    p = os.path.join(CERT_ASSET_DIR, os.path.basename(name))
    if not os.path.exists(p):
        return jsonify({"error": "图片不存在"}), 404
    return send_file(p, max_age=86400)


@app.get("/api/certificates")
def certificates():
    if not _cert_role_ok():
        return jsonify({"error": "奖状打印仅督导中心与系统管理员可操作"}), 403
    bid = request.args.get("batch") or request.args.get("bid") or ""
    sids = [s for s in (request.args.get("sids") or "").split(",") if s.strip()]
    preview = request.args.get("preview") in ("1", "true", "yes")
    st = _cert_style_by_id(request.args.get("style"))
    res = _college_view(_scope_res(int(bid))) if str(bid).isdigit() else None
    if not res:
        return jsonify({"error": "请先选择批次"}), 400
    gdf = res["informants"]
    term = (res.get("meta") or {}).get("term") or (res.get("metrics") or {}).get("term") or ""
    rows = []
    if preview:
        rows = [{"name": "张同学", "sid": "2025000001", "college": "文旅学院",
                 "score": 93.0, "level": "优秀", "award": (st.get("blocks") or {}).get(
                     "body", {}).get("award") or "优秀学生信息员"}]
    else:
        pick = gdf[gdf["信息员学号"].astype(str).isin(sids)] if sids else gdf[gdf["level"] == "优秀"]
        for _, r in pick.iterrows():
            rows.append({"name": r["信息员姓名"], "sid": r["信息员学号"], "college": r.college,
                         "score": round(float(r["score_total"]), 1), "level": r["level"]})
    return Response(cert.render_html(rows, term, st, auto_print=not preview),
                    mimetype="text/html")


@app.get("/api/teaching")
def list_teaching():
    return jsonify({"rows": store.list_teaching()})


@app.post("/api/teaching")
def create_teaching():
    d = request.get_json(silent=True) or {}
    tid = str(d.get("tid") or "").strip()
    teacher = str(d.get("teacher") or "").strip()
    course = str(d.get("course") or "").strip()
    class_name = str(d.get("class_name") or "").strip()
    if not tid or not teacher or not course or not class_name:
        return jsonify({"error": "工号、教师、课程、班级均为必填"}), 400
    store.upsert_teaching(tid, teacher, course, class_name, d.get("term", ""))
    return jsonify({"ok": True})


@app.put("/api/teaching/<int:row_id>")
def update_teaching(row_id):
    if not store.get_teaching(row_id):
        return jsonify({"error": "未找到该任课关系"}), 404
    d = request.get_json(silent=True) or {}
    tid = str(d.get("tid") or "").strip()
    teacher = str(d.get("teacher") or "").strip()
    course = str(d.get("course") or "").strip()
    class_name = str(d.get("class_name") or "").strip()
    if not tid or not teacher or not course or not class_name:
        return jsonify({"error": "工号、教师、课程、班级均为必填"}), 400
    if not store.update_teaching(row_id, tid, teacher, course, class_name, d.get("term", "")):
        return jsonify({"error": "与该教师已有记录重复（工号＋课程＋班级＋学期唯一）"}), 409
    return jsonify({"ok": True})


@app.delete("/api/teaching/<int:row_id>")
def remove_teaching(row_id):
    if not store.delete_teaching(row_id):
        return jsonify({"error": "未找到该任课关系"}), 404
    return jsonify({"ok": True})


@app.get("/api/teaching/template.xlsx")
def teaching_tpl():
    return _xlsx(imports.teaching_template(), "任课关系导入模板.xlsx")


@app.post("/api/teaching/import")
def import_teaching():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请选择文件"}), 400
    try:
        rows, errs = imports.parse_teaching(f.read())
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"解析失败：{e}"}), 400
    for r in rows:
        store.upsert_teaching(r["tid"], r["teacher"], r["course"], r["class_name"], r["term"])
    return jsonify({"ok": len(rows), "errors": errs[:50], "error_count": len(errs)})


@app.get("/api/classes")
def list_classes():
    return jsonify({"rows": store.list_classes()})


@app.post("/api/classes")
def create_class():
    d = request.get_json(silent=True) or {}
    college = str(d.get("college") or "").strip()
    class_name = str(d.get("class_name") or "").strip()
    if not college or not class_name:
        return jsonify({"error": "学院与班级必填"}), 400
    store.upsert_class(college, class_name, d.get("head_teacher", ""), d.get("informant_sid", ""),
                       d.get("informant_name", ""), d.get("students") or 0, d.get("note", ""))
    return jsonify({"ok": True})


@app.put("/api/classes/<int:row_id>")
def update_class(row_id):
    if not store.get_class(row_id):
        return jsonify({"error": "未找到该班级台账"}), 404
    d = request.get_json(silent=True) or {}
    college = str(d.get("college") or "").strip()
    class_name = str(d.get("class_name") or "").strip()
    if not college or not class_name:
        return jsonify({"error": "学院与班级必填"}), 400
    if not store.update_class(row_id, college, class_name, d.get("head_teacher", ""),
                              d.get("informant_sid", ""), d.get("informant_name", ""),
                              d.get("students") or 0, d.get("note", "")):
        return jsonify({"error": "已存在同学院同名的班级台账"}), 409
    return jsonify({"ok": True})


@app.delete("/api/classes/<int:row_id>")
def remove_class(row_id):
    if not store.delete_class(row_id):
        return jsonify({"error": "未找到该班级台账"}), 404
    return jsonify({"ok": True})


@app.get("/api/classes/template.xlsx")
def classes_tpl():
    return _xlsx(imports.classes_template(), "班级台账导入模板.xlsx")


@app.post("/api/classes/import")
def import_classes():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请选择文件"}), 400
    try:
        rows, errs = imports.parse_classes(f.read())
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"解析失败：{e}"}), 400
    for r in rows:
        store.upsert_class(r["college"], r["class_name"], r["head_teacher"], r["informant_sid"],
                           r["informant_name"], r["students"], r["note"])
    return jsonify({"ok": len(rows), "errors": errs[:50], "error_count": len(errs)})


@app.get("/api/roster/overview")
def roster_overview():
    users = store.list_users()
    teachers = store.list_teachers()
    informants = store.list_informants()
    stations = store.list_stations()
    teaching = store.list_teaching()
    classes = store.list_classes()
    mycol = _my_college()
    if mycol:
        users = [u for u in users if (u.get("college") or "") == mycol]
        teachers = [t for t in teachers if (t.get("college") or "") == mycol]
        informants = [i for i in informants if (i.get("college") or "") == mycol]
        stations = [s for s in stations if (s.get("college") or "") == mycol]
        classes = [c for c in classes if (c.get("college") or "") == mycol]
        teaching = []
    active_sids = {(i["sid"] or "").strip() for i in informants if (i.get("status") or "在册") == "在册"}
    no_account = sorted(s for s in active_sids if not any(u["username"] == s for u in users))
    extra = sorted(u["username"] for u in users
                   if u["role"] == "informant" and u.get("status") == "启用" and u["username"] not in active_sids)
    return jsonify({
        "users": {"total": len(users),
                  "admin": sum(1 for u in users if u["role"] == "admin"),
                  "supervisor": sum(1 for u in users if u["role"] == "supervisor"),
                  "college": sum(1 for u in users if u["role"] == "college"),
                  "informant": sum(1 for u in users if u["role"] == "informant"),
                  "station": sum(1 for u in users if u["role"] == "station")},
        "teachers": len(teachers), "informants": len(informants), "stations": len(stations),
        "teaching": len(teaching), "classes": len(classes),
        "informants_without_account": len(no_account),
        "accounts_not_in_roster": len(extra),
        "pending_feedback": len(store.list_feedback(status="待归集")),
    })


def _sync_roster_accounts(dry_run=False):
    """名册 → 账号 彻底同步：缺号补建（初始密码=学号）、姓名学院对齐、离册账号停用。"""
    informants = store.list_informants()
    stations = store.list_stations()
    users = store.list_users()
    by_name = {u["username"]: u for u in users}
    created, updated, disabled, conflicts = [], [], [], []
    active = []
    active_tids = []
    for st in stations:      # 站长：工号即账号，角色 station
        tid = (st.get("tid") or "").strip()
        if not tid or (st.get("status") or "在册") != "在册":
            continue
        active_tids.append(tid)
        u = by_name.get(tid)
        if not u:
            created.append({"username": tid, "name": st.get("name") or "", "college": st.get("college") or "",
                            "role": "station"})
        elif u["role"] != "station":
            conflicts.append({"username": tid, "role": u["role"],
                              "role_name": auth.ROLES.get(u["role"], u["role"])})
        elif (u.get("name") or "") != (st.get("name") or "") or (u.get("college") or "") != (st.get("college") or ""):
            updated.append({"username": tid, "name": st.get("name") or "", "college": st.get("college") or "",
                            "role": "station"})
    for i in informants:
        sid = (i.get("sid") or "").strip()
        if not sid or (i.get("status") or "在册") != "在册":
            continue
        active.append(i)
        u = by_name.get(sid)
        if not u:
            created.append({"username": sid, "name": i.get("name") or "", "college": i.get("college") or ""})
            continue
        if u["role"] != "informant":
            conflicts.append({"username": sid, "role": u["role"], "role_name": auth.ROLES.get(u["role"], u["role"])})
            continue
        if (u.get("name") or "") != (i.get("name") or "") or (u.get("college") or "") != (i.get("college") or ""):
            updated.append({"username": sid, "name": i.get("name") or "", "college": i.get("college") or ""})
    if active:      # 名册为空时不做停用，避免误伤
        active_sids = {i["sid"] for i in active}
        for u in users:
            if u["role"] == "informant" and u.get("status") == "启用" and u["username"] not in active_sids:
                disabled.append({"username": u["username"], "name": u.get("name") or ""})

    if not dry_run:
        for c in created:
            role = c.get("role") or "informant"
            store.upsert_user(c["username"], c["name"], role, c["college"], "", "启用",
                              auth.hashpw(c["username"]), 1)
        for c in updated:
            u = by_name[c["username"]]
            role = c.get("role") or "informant"
            store.upsert_user(c["username"], c["name"], role, c["college"],
                              u.get("phone") or "", u.get("status") or "启用")
        for d in disabled:
            u = by_name[d["username"]]
            store.upsert_user(u["username"], u.get("name") or "", "informant", u.get("college") or "",
                              u.get("phone") or "", "停用")
    return {"dry_run": dry_run, "created": created, "updated": updated,
            "disabled": disabled, "conflicts": conflicts,
            "roster_active": len(active), "accounts": len(users),
            "created_count": len(created), "updated_count": len(updated),
            "disabled_count": len(disabled), "conflict_count": len(conflicts)}


@app.post("/api/users/sync-roster")
def sync_roster():
    d = request.get_json(silent=True) or {}
    return jsonify(_sync_roster_accounts(bool(d.get("dry_run"))))


# ------------------------------------------------------------------ 页面提交与归集
@app.get("/api/feedback/pending")
def pending_feedback():
    rows = store.list_feedback(status="待归集")
    return jsonify({"rows": rows, "count": len(rows)})


@app.post("/api/feedback/collect")
def collect_feedback():
    rows = store.list_feedback(status="待归集")
    if not rows:
        return jsonify({"error": "没有待归集的页面提交"}), 400
    df = pd.DataFrame([{
        "学期": "", "信息员姓名": r["sname"], "信息员学号": r["sid"],
        "学生信息员学院": r["college"], "任课教师姓名": r["teacher"],
        "任课教师工号": r["teacher_id"], "任课教师单位": r["college"],
        "课程": r["course"], "上课时间": r["class_time"],
        "上课地点": r.get("class_place") or "",
        "评价内容（主观题）": r["content"], "提交时间": r["submit_time"], "回复内容": "无",
    } for r in rows])
    stamp = time.strftime("%Y%m%d%H%M%S")
    path = os.path.join(store.UPLOADS, f"{stamp}_页面提交.xlsx")
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        df.to_excel(w, index=False, startrow=3, sheet_name="信息员随堂评教结果统计EXCEL")
    cfg = ai.load_config()
    try:
        res = engine.analyze(path, {"rules": cfg.get("rules"), "term": "",
                                    "college_map": store.college_map()})
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"归集后判定失败：{type(e).__name__} {e}"}), 400
    m = res["metrics"]
    labels = list(m.get("terms") or {})
    term = labels[0] if len(labels) == 1 else (f"{m.get('ay')}学年（{len(labels)}个学期）" if labels else "页面提交")
    res["metrics"]["term"] = term
    res["config"]["term"] = term
    bid = store.add_batch(f"页面提交·{term}", term, "信息员页面提交", path, res["config"], res["metrics"])
    res["meta"] = {"id": bid, "name": f"页面提交·{term}", "term": term,
                   "created_at": time.strftime("%Y-%m-%d %H:%M:%S"), "source_name": "信息员页面提交"}
    store.save_cache(bid, res)
    clear_agg_cache()
    store.mark_feedback([r["id"] for r in rows], bid)
    return jsonify({"ok": len(rows), "batch_id": bid, "term": term, "records": len(rows)})


# ------------------------------------------------------------------ 信息员自助
def _all_records_df():
    frames = []
    for b in store.list_batches():
        res = _load(b["id"])
        if res is not None and not res["records"].empty:
            frames.append(res["records"])
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


@app.get("/api/my/summary")
def my_summary():
    u = g.user
    sid = u["username"]
    df = _all_records_df()
    mine = df[df["信息员学号"] == sid] if not df.empty else df
    info = store.get_informant(sid) or store.get_station(sid) or {}
    out = {"user": auth.me_payload(u), "info": info,
           "records": 0, "valid": 0, "invalid": 0, "rate": None, "level": "",
           "college_rank": None, "college_total": 0, "class_rank": None, "class_total": 0,
           "invalid_rows": [], "terms": [], "submitted": 0, "pending": 0}
    if mine.empty:
        out["pending"] = len(store.list_feedback(sid=sid, status="待归集"))
        out["submitted"] = len(store.list_feedback(sid=sid))
        return jsonify(out)
    n = len(mine)
    nv = int((mine["valid"] == "有效").sum())
    out.update({"records": n, "valid": nv, "invalid": n - nv, "rate": nv / n if n else None})
    # 逐人指标（全量口径，规则取当前配置）
    rules = rules_mod.merge(ai.load_config().get("rules"))
    gdf = engine.aggregate(df, {"rules": rules, "term": "",
                                "college_map": store.college_map()})["informants"] if not df.empty else None
    if gdf is not None:
        row = gdf[gdf["信息员学号"] == sid]
        if len(row):
            r = row.iloc[0]
            out["level"] = r["level"]
            out["score"] = _num(r["score_total"])
            same_col = gdf[gdf["college"] == r["college"]].sort_values("score_total", ascending=False)
            out["college_rank"] = int(list(same_col["信息员学号"]).index(sid) + 1)
            out["college_total"] = int(len(same_col))
    cls = info.get("class_name") or ""
    if gdf is not None:
        cols = gdf.groupby("college").apply(
            lambda s: pd.Series({"records": int(s["n"].sum()), "valid": int(s["valid"].sum())}),
            include_groups=False).reset_index()
        cols["rate"] = cols["valid"] / cols["records"].replace(0, 1)
        cols = cols.sort_values("rate", ascending=False)
        out["college_board"] = [{"college": r["college"], "rate": _num(r["rate"], 4),
                                 "records": int(r["records"]), "valid": int(r["valid"])}
                                for _, r in cols.iterrows()]
    if cls:
        peers = store.list_informants()
        sids = [p["sid"] for p in peers if (p.get("class_name") or "") == cls]
        sub = df[df["信息员学号"].isin(sids)]
        if not sub.empty:
            rate = sub.groupby("信息员学号")["valid"].apply(lambda s: (s == "有效").mean())
            order = rate.sort_values(ascending=False)
            if sid in order.index:
                out["class_rank"] = int(list(order.index).index(sid) + 1)
                out["class_total"] = int(len(order))
        if gdf is not None:
            same = gdf[gdf["信息员学号"].isin(sids)].sort_values("score_total", ascending=False)
            out["class_board"] = [{"name": r["信息员姓名"], "rate": _num(r["rate"], 4),
                                   "valid": int(r["valid"]), "n": int(r["n"]),
                                   "score": _num(r["score_total"]), "level": r["level"],
                                   "self": r["信息员学号"] == sid}
                                  for _, r in same.iterrows()]
    inv = mine[mine["valid"] == "无效"].sort_values("submit_dt", ascending=False).head(50)
    out["invalid_rows"] = [{
        "course": r["课程"], "teacher": r["任课教师姓名"] if "任课教师姓名" in mine.columns else "",
        "class_time": r["上课时间"], "submit_time": r["submit_dt"].strftime("%Y-%m-%d %H:%M") if pd.notna(r["submit_dt"]) else "",
        "reason": r["main_reason"], "score": _num(r["score"]),
    } for _, r in inv.iterrows()]
    terms = mine.groupby(["学年", "学期段"]).size()
    out["terms"] = [{"label": f"{a}学年{b}", "records": int(c)} for (a, b), c in terms.items() if a]
    out["submitted"] = len(store.list_feedback(sid=sid))
    out["pending"] = len(store.list_feedback(sid=sid, status="待归集"))
    return jsonify(out)


@app.get("/api/my/records")
def my_records():
    """信息员本人逐条评教明细（含评价原文，仅本人可见）。"""
    sid = g.user["username"]
    df = _all_records_df()
    if df.empty:
        return jsonify({"rows": [], "total": 0, "page": 1, "size": 20})
    mine = df[df["信息员学号"] == sid].sort_values("submit_dt", ascending=False, na_position="last")
    page = max(1, int(request.args.get("page") or 1))
    size = min(200, max(5, int(request.args.get("size") or 20)))
    sub = mine.iloc[(page - 1) * size: page * size]
    has_text = "评价内容（主观题）" in mine.columns
    has_place = "上课地点" in mine.columns
    rows = []
    for _, r in sub.iterrows():
        text = str(r["评价内容（主观题）"]) if has_text and pd.notna(r.get("评价内容（主观题）")) else ""
        place = str(r["上课地点"]) if has_place and pd.notna(r.get("上课地点")) else ""
        ay = str(r.get("学年") or "")
        tm = str(r.get("学期段") or "")
        rows.append({
            "course": r.get("课程") or "",
            "teacher": r.get("任课教师姓名") or "",
            "class_time": r.get("上课时间") or "",
            "class_place": place,
            "term": (f"{ay}学年{tm}" if ay else ""),
            "submit_time": r["submit_dt"].strftime("%Y-%m-%d %H:%M") if pd.notna(r["submit_dt"]) else "",
            "valid": r["valid"], "reason": r["main_reason"], "main_reason": r["main_reason"],
            "score": _num(r["score"]), "grade": r["grade"],
            "nchar": int(r["nchar"]) if "nchar" in mine.columns and pd.notna(r.get("nchar")) else len(text.strip()),
            "chars": int(r["chars"]) if "chars" in mine.columns and pd.notna(r.get("chars")) else len(text.strip()),
            "text": text,
            "status": "已判定",
        })
    for f in store.list_feedback(sid=sid):
        rows.append({
            "course": f.get("course") or "", "teacher": f.get("teacher") or "",
            "class_time": f.get("class_time") or "", "class_place": f.get("class_place") or "",
            "term": "待归集", "submit_time": (f.get("submit_time") or "")[:16],
            "valid": "", "reason": "", "main_reason": "", "score": None, "grade": "",
            "nchar": len((f.get("content") or "").strip()),
            "chars": len((f.get("content") or "").strip()),
            "text": f.get("content") or "", "status": f.get("status") or "待归集",
        })
    return jsonify({"rows": rows, "total": int(len(mine)) + len(store.list_feedback(sid=sid)),
                    "page": page, "size": size})


@app.get("/api/my/options")
def my_options():
    """评教表单的下拉候选：课程、教师、上课时间、上课地点（含历史提交自动累积）。"""
    df = _all_records_df()
    courses, times, places = {}, {}, {}

    def _bump(bag, v):
        s = str(v or "").strip()
        if s and s.lower() not in ("nan", "none"):
            bag[s] = bag.get(s, 0) + 1

    course_teacher = {}
    if not df.empty:
        if "课程" in df.columns:
            for v in df["课程"].dropna():
                _bump(courses, v)
        if "上课时间" in df.columns:
            for v in df["上课时间"].dropna():
                _bump(times, v)
        if "上课地点" in df.columns:
            for v in df["上课地点"].dropna():
                _bump(places, v)
        if "课程" in df.columns and "任课教师姓名" in df.columns:
            for c, t in zip(df["课程"], df["任课教师姓名"]):
                c, t = str(c or "").strip(), str(t or "").strip()
                if c and t and t.lower() != "nan":
                    course_teacher.setdefault(c, set()).add(t)
    for row in store.list_teaching():
        _bump(courses, row.get("course"))
    for row in store.list_feedback():
        _bump(times, row.get("class_time"))
        _bump(places, row.get("class_place"))
        _bump(courses, row.get("course"))

    teachers = [{"n": t.get("name") or "", "t": t.get("tid") or "", "c": t.get("college") or ""}
                for t in store.list_teachers()
                if (t.get("status") or "在岗") != "停用" and (t.get("name") or "").strip()]

    def _top(bag, limit):
        return [k for k, _ in sorted(bag.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]

    # 表单选项：由「设置 → 评教表单选项」维护，历史填写继续累积
    cfg = ai.load_config()
    form = (cfg.get("ui") or {}).get("form") or {}
    periods = [str(x).strip() for x in (form.get("periods") or []) if str(x).strip()]
    if not periods:
        periods = ["第1-2节", "第3-4节", "第5-6节", "第7-8节", "第9-10节", "第11-12节"]
    try:
        max_week = int(form.get("weeks") or 20)
    except (TypeError, ValueError):
        max_week = 20
    max_week = max(1, min(30, max_week))
    base_places = [str(x).strip() for x in (form.get("places") or []) if str(x).strip()]
    place_out = base_places + [p for p in _top(places, 300) if p not in base_places]

    return jsonify({
        "courses": _top(courses, 400),
        "times": _top(times, 300),
        "places": place_out[:400],
        "teachers": teachers,
        "course_teacher": {c: sorted(v) for c, v in course_teacher.items()},
        "periods": periods,
        "weeks": list(range(1, max_week + 1)),
        "term_start": (form.get("term_start") or "2026-09-07"),
        "allow_free": bool(form.get("allow_free", True)),
    })


def _nm(s):
    return re.sub(r"[\s·.．\-—_]", "", str(s or ""))


def _match_teacher_id(name, college=""):
    """按教师姓名自动匹配工号：先全等，再互相包含；同学院优先。匹配不到返回空。"""
    key = _nm((name or "").strip())
    if not key:
        return ""
    pool = [t for t in store.list_teachers() if (t.get("name") or "").strip()]
    exact = [t for t in pool if _nm(t["name"]) == key]
    cand = exact or [t for t in pool if key in _nm(t["name"]) or _nm(t["name"]) in key]
    if not cand:
        return ""
    if college:
        same = [t for t in cand if (t.get("college") or "") == college]
        if same:
            return same[0]["tid"]
    return cand[0]["tid"]


@app.post("/api/my/feedback")
def submit_feedback():
    u = g.user
    if u.get("role") not in ("informant", "station"):
        return jsonify({"error": "仅信息员或站长可提交评教"}), 403
    d = request.get_json(force=True) or {}
    # 新版表单按 日期 / 周次 / 节次 分开提交，这里拼回统一的“上课时间”
    date_s = str(d.get("date") or "").strip()
    if date_s:
        week_s = str(d.get("week") or "").strip()
        period_s = str(d.get("period") or "").strip()
        wd = ""
        try:
            _dt = datetime.strptime(date_s[:10], "%Y-%m-%d")
            wd = "星期" + "一二三四五六日"[_dt.weekday()]
        except ValueError:
            wd = ""
        if not week_s:
            form = ((ai.load_config().get("ui") or {}).get("form") or {})
            start = form.get("term_start") or "2026-09-07"
            try:
                days = (datetime.strptime(date_s[:10], "%Y-%m-%d")
                        - datetime.strptime(start, "%Y-%m-%d")).days
                if days >= 0:
                    week_s = "第%d周" % (days // 7 + 1)
            except ValueError:
                week_s = ""
        d["class_time"] = " ".join([x for x in (date_s, week_s, wd, period_s) if x])
    need = ["course", "teacher", "class_time", "class_place", "content"]
    miss = [k for k in need if not str(d.get(k) or "").strip()]
    if miss:
        return jsonify({"error": "请填写课程、任课教师、上课日期与节次、上课地点和评价内容"}), 400
    content = d["content"].strip()
    if len(content) < 15:
        return jsonify({"error": "评价内容过短（至少 15 字），请具体描述课堂情况"}), 400
    info = store.get_informant(u["username"]) or store.get_station(u["username"]) or {}
    college = info.get("college") or u.get("college") or ""
    submit_time = (d.get("submit_time") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    teacher = d["teacher"].strip()
    # 工号不由信息员填写：选了名册里的教师就用他，否则后台按姓名自动匹配
    tid = (d.get("teacher_id") or "").strip()
    if tid and not store.get_teacher(tid):
        tid = ""
    if not tid:
        tid = _match_teacher_id(teacher, college)
    store.add_feedback({
        "sid": u["username"], "sname": u["name"], "college": college,
        "class_name": info.get("class_name", ""),
        "teacher": teacher, "teacher_id": tid,
        "course": d["course"].strip(), "class_time": d["class_time"].strip(),
        "class_place": d["class_place"].strip(),
        "content": content, "submit_time": submit_time,
    })
    return jsonify({"ok": True, "teacher_id": tid, "matched": bool(tid)})


@app.get("/api/my/feedback")
def my_feedback():
    rows = store.list_feedback(sid=g.user["username"])
    return jsonify({"rows": rows, "count": len(rows)})


if __name__ == "__main__":
    _port = int(os.environ.get("PORT") or 8765)
    print(f"教育督导中心信息员评教分析平台已启动：http://127.0.0.1:{_port}")
    app.run(host="0.0.0.0", port=_port, threaded=True, debug=False)

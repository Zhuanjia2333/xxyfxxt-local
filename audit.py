# -*- coding: utf-8 -*-
"""操作日志：记录全部写操作（增删改），支持条件检索与单条回溯。

设计要点：
1. 不侵入业务代码——用 before/after 请求钩子按「路由 → 对象」映射表自动取快照；
2. 快照按主键取整行（或整份配置 JSON），回溯即把该行写回原状；
3. 日志表与被审计数据同库（data/app.db），随备份一起走。
"""
from __future__ import annotations

import json
import re
import time

from flask import g, request

import store

# ------------------------------------------------------------------ 路由映射
# (method, path 正则, 动作名, 表名, 主键规则, 类型)
#   主键规则：[(列名, (来源, 取值))]，来源 path=正则分组序号，body=请求体字段，
#             resp=响应 JSON 字段，session=当前登录用户字段
#   类型：row=整行快照；config=整份配置快照；log=只记操作不留快照
ROUTES = [
    ("POST", r"^/api/auth/login$", "登录平台", "users",
     [("username", ("body", "username"))], "log"),
    ("POST", r"^/api/auth/logout$", "退出登录", None, None, "log"),
    ("POST", r"^/api/auth/profile$", "修改本人资料", "users",
     [("id", ("session", "id"))], "row"),
    ("POST", r"^/api/auth/password$", "修改本人密码", None, None, "log"),

    ("POST", r"^/api/batches$", "导入评教数据批次", None, None, "log"),
    ("DELETE", r"^/api/batches/(\d+)$", "删除批次", None, None, "log"),
    ("POST", r"^/api/batches/(\d+)/ledger$", "录入学院台账与加分", "ledger",
     [("batch_id", ("path", 1)), ("college", ("body", "college"))], "row"),

    ("POST", r"^/api/rules$", "保存判定与考核规则", None, None, "config"),
    ("POST", r"^/api/rules/reset$", "恢复默认规则", None, None, "config"),
    ("POST", r"^/api/rules/parse$", "识别制度文件参数", None, None, "log"),
    ("POST", r"^/api/recalc$", "重算判定结果", None, None, "log"),
    ("POST", r"^/api/settings$", "保存系统设置", None, None, "config"),
    ("POST", r"^/api/form-options$", "保存填报选项", None, None, "config"),

    ("POST", r"^/api/users$", "新增账号", "users",
     [("username", ("body", "username"))], "row"),
    ("POST", r"^/api/users/(\d+)/reset$", "重置账号密码", None, None, "log"),
    ("DELETE", r"^/api/users/(\d+)$", "删除账号", "users",
     [("id", ("path", 1))], "row"),
    ("POST", r"^/api/users/import$", "批量导入账号", None, None, "log"),
    ("POST", r"^/api/users/sync-roster$", "按名册同步账号", None, None, "log"),
    ("POST", r"^/api/roles$", "保存角色与页面权限", "roles",
     [("code", ("body", "code"))], "row"),
    ("DELETE", r"^/api/roles/([^/]+)$", "删除角色", "roles",
     [("code", ("path", 1))], "row"),

    ("POST", r"^/api/teachers$", "新增教师", "teachers",
     [("tid", ("body", "tid"))], "row"),
    ("PUT", r"^/api/teachers/([^/]+)$", "修改教师", "teachers",
     [("tid", ("path", 1))], "row"),
    ("DELETE", r"^/api/teachers/([^/]+)$", "删除教师", "teachers",
     [("tid", ("path", 1))], "row"),
    ("POST", r"^/api/teachers/import$", "批量导入教师", None, None, "log"),

    ("POST", r"^/api/informants$", "新增信息员", "informants",
     [("sid", ("body", "sid"))], "row"),
    ("PUT", r"^/api/informants/([^/]+)$", "修改信息员", "informants",
     [("sid", ("path", 1))], "row"),
    ("POST", r"^/api/informants/([^/]+)/reset-password$", "重置信息员密码", None, None, "log"),
    ("DELETE", r"^/api/informants/([^/]+)$", "删除信息员", "informants",
     [("sid", ("path", 1))], "row"),
    ("POST", r"^/api/informants/import$", "批量导入信息员", None, None, "log"),

    ("POST", r"^/api/stations$", "新增站长", "stations",
     [("tid", ("body", "tid"))], "row"),
    ("PUT", r"^/api/stations/([^/]+)$", "修改站长", "stations",
     [("tid", ("path", 1))], "row"),
    ("POST", r"^/api/stations/([^/]+)/reset-password$", "重置站长密码", None, None, "log"),
    ("DELETE", r"^/api/stations/([^/]+)$", "删除站长", "stations",
     [("tid", ("path", 1))], "row"),
    ("POST", r"^/api/stations/import$", "批量导入站长", None, None, "log"),

    ("POST", r"^/api/notices$", "发布公告", "notices",
     [("id", ("resp", "id"))], "row"),
    ("DELETE", r"^/api/notices/(\d+)$", "删除公告", "notices",
     [("id", ("path", 1))], "row"),

    ("POST", r"^/api/docs$", "新建制度文件", "docs",
     [("key", ("body", "key"))], "row"),
    ("POST", r"^/api/docs/([^/]+)/upload$", "上传制度文件正文", "docs",
     [("key", ("path", 1))], "row"),
    ("PUT", r"^/api/docs/([^/]+)$", "修改制度文件", "docs",
     [("key", ("path", 1))], "row"),
    ("DELETE", r"^/api/docs/([^/]+)$", "删除制度文件", "docs",
     [("key", ("path", 1))], "row"),

    ("POST", r"^/api/cert-styles$", "新增奖状版式", "cert_styles",
     [("id", ("resp", "id"))], "row"),
    ("POST", r"^/api/cert-styles/(\d+)/default$", "设置默认奖状版式", "cert_styles",
     [("id", ("path", 1))], "row"),
    ("DELETE", r"^/api/cert-styles/(\d+)$", "删除奖状版式", "cert_styles",
     [("id", ("path", 1))], "row"),
    ("POST", r"^/api/cert-style$", "保存奖状版式", None, None, "log"),
    ("POST", r"^/api/cert-asset$", "上传印章或底图", None, None, "log"),

    ("POST", r"^/api/teaching$", "新增任课关系", "teaching",
     [("id", ("resp", "id"))], "row"),
    ("PUT", r"^/api/teaching/(\d+)$", "修改任课关系", "teaching",
     [("id", ("path", 1))], "row"),
    ("DELETE", r"^/api/teaching/(\d+)$", "删除任课关系", "teaching",
     [("id", ("path", 1))], "row"),
    ("POST", r"^/api/teaching/import$", "批量导入任课关系", None, None, "log"),

    ("POST", r"^/api/classes$", "新增班级台账", "classes",
     [("id", ("resp", "id"))], "row"),
    ("PUT", r"^/api/classes/(\d+)$", "修改班级台账", "classes",
     [("id", ("path", 1))], "row"),
    ("DELETE", r"^/api/classes/(\d+)$", "删除班级台账", "classes",
     [("id", ("path", 1))], "row"),
    ("POST", r"^/api/classes/import$", "批量导入班级台账", None, None, "log"),

    ("POST", r"^/api/feedback/collect$", "归集信息员提交的反馈", None, None, "log"),
    ("POST", r"^/api/my/feedback$", "信息员提交随堂评教", None, None, "log"),
]

_COMPILED = [(m, re.compile(p), a, t, pk, k) for (m, p, a, t, pk, k) in ROUTES]

# 日志里允许写入库的敏感字段：存库保留原值以便回溯，对外输出时打码
SECRET_KEYS = ("password", "pass_hash", "old_password", "new_password", "secret",
               "token", "api_key", "apikey", "access_key", "api_secret")
LOCAL_TABLES = ("batches", "ledger", "users", "teachers", "informants", "stations",
                "notices", "docs", "teaching", "classes", "cert_styles", "roles")

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT, uid INTEGER, uname TEXT, role TEXT, ip TEXT,
    method TEXT, path TEXT, action TEXT,
    target_table TEXT, target_label TEXT, pk_json TEXT,
    batch_id INTEGER, before_json TEXT, after_json TEXT,
    payload TEXT, status INTEGER, ok INTEGER, kind TEXT,
    revertible INTEGER DEFAULT 0, reverted INTEGER DEFAULT 0, note TEXT);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(uname);
"""


def init():
    with store.conn() as c:
        c.executescript(SCHEMA)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(audit_log)").fetchall()}
        for col, ddl in (("kind", "TEXT"), ("revertible", "INTEGER DEFAULT 0"),
                         ("reverted", "INTEGER DEFAULT 0"), ("target_table", "TEXT"),
                         ("pk_json", "TEXT"), ("note", "TEXT")):
            if col not in cols:
                c.execute("ALTER TABLE audit_log ADD COLUMN %s %s" % (col, ddl))


# ------------------------------------------------------------------ 工具
def _json_safe(obj, limit=20000):
    try:
        s = json.dumps(obj, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        s = json.dumps(str(obj), ensure_ascii=False)
    if len(s) > limit:
        s = s[:limit] + "…(截断)"
    return s


def redact(obj):
    """输出用：把口令、密钥类字段打码。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(sk in k.lower() for sk in SECRET_KEYS):
                out[k] = "******" if v else v
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def _row(table, pk):
    if not table or not pk:
        return None
    where = " AND ".join("%s=?" % k for k in pk)
    vals = []
    for k, v in pk.items():
        if isinstance(v, str) and v.isdigit():
            v = int(v)
        vals.append(v)
    with store.conn() as c:
        r = c.execute("SELECT * FROM %s WHERE %s" % (table, where), tuple(vals)).fetchone()
    return dict(r) if r else None


def _write_row(table, data):
    cols = [k for k in data.keys()]
    sql = "INSERT OR REPLACE INTO %s(%s) VALUES(%s)" % (
        table, ",".join(cols), ",".join("?" * len(cols)))
    with store.conn() as c:
        c.execute(sql, tuple(data[k] for k in cols))


def _delete_row(table, pk):
    where = " AND ".join("%s=?" % k for k in pk)
    vals = []
    for k, v in pk.items():
        if isinstance(v, str) and v.isdigit():
            v = int(v)
        vals.append(v)
    with store.conn() as c:
        c.execute("DELETE FROM %s WHERE %s" % (table, where), tuple(vals))


def _payload():
    """请求体摘要：JSON 取字典，表单/文件只留说明。"""
    try:
        ct = (request.content_type or "").lower()
        if "json" in ct:
            d = request.get_json(silent=True)
            if isinstance(d, dict):
                return redact(d)
            return d
        if request.files:
            return {"files": {k: getattr(v, "filename", "") for k, v in request.files.items()},
                    "form": {k: v for k, v in request.form.items()}}
        if request.form:
            return redact(dict(request.form))
    except Exception:  # noqa: BLE001
        return None
    return None


def _batch_id(route, pk, body):
    if pk and "batch_id" in pk:
        try:
            return int(pk["batch_id"])
        except (TypeError, ValueError):
            return None
    if isinstance(body, dict):
        for k in ("batch", "batch_id", "bid"):
            v = body.get(k)
            if v not in (None, ""):
                try:
                    return int(v)
                except (TypeError, ValueError):
                    pass
    if route and route.get("path", "").startswith("/api/batches/"):
        m = re.match(r"^/api/batches/(\d+)", route["path"])
        if m:
            return int(m.group(1))
    return None


def _pk_from(route, groups, body, resp_json, user):
    pk = {}
    rule = route.get("pk") if isinstance(route, dict) else route
    for col, (src, key) in (rule or []):
        val = None
        if src == "path":
            try:
                val = groups[key - 1]
            except (IndexError, TypeError):
                val = None
        elif src == "body":
            val = (body or {}).get(key) if isinstance(body, dict) else None
        elif src == "resp":
            val = (resp_json or {}).get(key) if isinstance(resp_json, dict) else None
        elif src == "session":
            val = (user or {}).get(key)
        if val in (None, ""):
            return None
        pk[col] = val
    return pk or None


# ------------------------------------------------------------------ 钩子
def before_request():
    """在权限校验通过之后调用；记下改动前的快照。"""
    method = request.method.upper()
    if method not in ("POST", "PUT", "DELETE", "PATCH"):
        return None
    ctx = {"method": method, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
           "route": None, "before": None, "body": None, "pk": None, "groups": None}
    g.audit_ctx = ctx
    path = request.path
    if not path.startswith("/api/"):
        return None
    body = _payload()
    ctx["body"] = body
    for m, rx, action, table, pkrule, kind in _COMPILED:
        if m != method:
            continue
        mm = rx.match(path)
        if not mm:
            continue
        route = {"method": m, "path": path, "action": action, "table": table,
                 "pk": pkrule, "kind": kind}
        ctx["route"] = route
        ctx["groups"] = mm.groups()
        if kind == "row" and pkrule:
            pk = _pk_from(route, mm.groups(), body, None, g.get("user"))
            if pk:
                ctx["pk"] = pk
                ctx["before"] = _row(table, pk)
        elif kind == "config":
            ctx["before"] = _load_config()
        break
    return None


def _load_config():
    try:
        import ai
        return ai.load_config()
    except Exception:  # noqa: BLE001
        return None


def after_request(response):
    """写入本次操作日志。"""
    ctx = g.get("audit_ctx")
    if not ctx:
        return response
    user = g.get("user") or {}
    route = ctx.get("route")
    try:
        body = ctx.get("body")
        resp_json = None
        if response.mimetype == "application/json":
            try:
                resp_json = json.loads(response.get_data(as_text=True) or "{}")
            except (ValueError, TypeError):
                resp_json = None
        ok = 1 if response.status_code < 400 else 0
        if route is None:
            # 回溯接口由 restore() 自行写入「回溯操作」日志，这里不重复记
            if re.match(r"^/api/audit/\d+/revert$", request.path):
                return response
            if not ok:
                return response
            # 未登记路由：只留方法、路径与请求体，便于排查遗漏
            route = {"method": ctx["method"], "path": request.path,
                     "action": "其他写操作", "table": None, "pk": None, "kind": "log"}
        kind = route.get("kind") or "log"
        pk = ctx.get("pk")
        if kind == "row" and not pk and route.get("pk"):
            pk = _pk_from(route, ctx.get("groups"), body, resp_json, user)
        after = None
        if ok and kind == "row" and pk:
            after = _row(route["table"], pk)
        elif ok and kind == "config":
            after = _load_config()
        before = ctx.get("before")
        if kind == "row" and before is None and after is None and not ok:
            pass
        revertible = 0
        if ok and kind == "row":
            revertible = 1 if (before is not None or after is not None) else 0
        elif ok and kind == "config":
            revertible = 1 if (before is not None and after is not None
                               and before != after) else 0
        label = _label(route, pk, body, after, before)
        uname_val = user.get("name") or user.get("username") or ""
        if not uname_val and isinstance(body, dict) and request.path.endswith("/auth/login"):
            uname_val = str(body.get("username") or "")
        with store.conn() as c:
            c.execute(
                "INSERT INTO audit_log(ts,uid,uname,role,ip,method,path,action,target_table,"
                "target_label,pk_json,batch_id,before_json,after_json,payload,status,ok,kind,"
                "revertible,reverted,note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ctx.get("ts") or time.strftime("%Y-%m-%d %H:%M:%S"),
                 user.get("id"), uname_val,
                 user.get("role_name") or user.get("role") or "",
                 (request.headers.get("X-Forwarded-For") or request.remote_addr or "")[:64],
                 ctx["method"], request.path, route.get("action") or "",
                 route.get("table") or "", label,
                 _json_safe(pk or {}, 400) if pk else "",
                 _batch_id(route, pk, body), _json_safe(before) if before is not None else "",
                 _json_safe(after) if after is not None else "",
                 _json_safe(body, 4000) if body is not None else "",
                 response.status_code, ok, kind, revertible, 0, ""))
    except Exception:  # noqa: BLE001  日志失败不能影响业务
        pass
    return response


def _label(route, pk, body, after, before):
    """给日志一行便于辨识的对象名。"""
    data = after or before or {}
    if isinstance(data, dict):
        for k in ("name", "title", "college", "username", "course", "class_name"):
            if data.get(k):
                return str(data[k])
    if isinstance(body, dict):
        for k in ("name", "title", "college", "username", "course", "class_name", "code"):
            if body.get(k):
                return str(body[k])
    if pk:
        return "，".join("%s=%s" % (k, v) for k, v in pk.items())
    return ""


# ------------------------------------------------------------------ 查询与回溯
def query(page=1, size=20, q="", action="", uname="", day_from="", day_to="",
          ok="", batch_id=None, only_revertible=False):
    where, vals = [], []
    if q:
        like = "%" + q + "%"
        where.append("(action LIKE ? OR target_label LIKE ? OR uname LIKE ? OR path LIKE ? "
                     "OR payload LIKE ?)")
        vals += [like] * 5
    if action:
        where.append("action=?")
        vals.append(action)
    if uname:
        where.append("(uname LIKE ? OR role LIKE ?)")
        vals += ["%" + uname + "%"] * 2
    if day_from:
        where.append("ts>=?")
        vals.append(day_from + " 00:00:00")
    if day_to:
        where.append("ts<=?")
        vals.append(day_to + " 23:59:59")
    if ok in ("0", "1"):
        where.append("ok=?")
        vals.append(int(ok))
    if batch_id:
        where.append("batch_id=?")
        vals.append(int(batch_id))
    if only_revertible:
        where.append("revertible=1")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    page = max(1, int(page or 1))
    size = min(200, max(5, int(size or 20)))
    with store.conn() as c:
        total = c.execute("SELECT COUNT(*) AS n FROM audit_log %s" % w, tuple(vals)).fetchone()["n"]
        rows = c.execute("SELECT id,ts,uid,uname,role,ip,method,path,action,target_table,"
                         "target_label,batch_id,status,ok,kind,revertible,reverted,"
                         "CASE WHEN before_json IS NULL OR before_json='' THEN 0 ELSE 1 END AS has_before,"
                         "CASE WHEN after_json IS NULL OR after_json='' THEN 0 ELSE 1 END AS has_after "
                         "FROM audit_log %s ORDER BY id DESC LIMIT ? OFFSET ?" % w,
                         tuple(vals) + (size, (page - 1) * size)).fetchall()
    return {"total": total, "page": page, "size": size,
            "rows": [dict(r) for r in rows]}


def get(aid):
    with store.conn() as c:
        r = c.execute("SELECT * FROM audit_log WHERE id=?", (aid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    for k in ("before_json", "after_json", "payload", "pk_json"):
        raw = d.get(k) or ""
        try:
            d[k] = json.loads(raw) if raw else None
        except (ValueError, TypeError):
            d[k] = raw
    d["before_json"] = redact(d["before_json"]) if d["before_json"] else None
    d["after_json"] = redact(d["after_json"]) if d["after_json"] else None
    return d


def meta():
    with store.conn() as c:
        acts = [r["action"] for r in c.execute(
            "SELECT action, COUNT(*) n FROM audit_log GROUP BY action ORDER BY n DESC").fetchall()]
        users = [r["uname"] for r in c.execute(
            "SELECT uname, COUNT(*) n FROM audit_log WHERE uname<>'' GROUP BY uname "
            "ORDER BY n DESC LIMIT 60").fetchall()]
    return {"actions": acts, "users": users}


def restore(aid, actor=None):
    """把某条日志对应的数据写回改动前状态。返回 (ok, 提示)。"""
    with store.conn() as c:
        r = c.execute("SELECT * FROM audit_log WHERE id=?", (aid,)).fetchone()
    if not r:
        return False, "日志不存在"
    d = dict(r)
    if not d.get("revertible"):
        return False, "该条操作未留存快照，无法回溯"
    if d.get("reverted"):
        return False, "该条已回溯过，请刷新后再看"
    kind = d.get("kind") or "log"
    before = json.loads(d["before_json"]) if d.get("before_json") else None
    after = json.loads(d["after_json"]) if d.get("after_json") else None
    pk = json.loads(d["pk_json"]) if d.get("pk_json") else {}
    try:
        if kind == "config":
            if before is None:
                return False, "缺少改动前配置快照"
            import ai
            ai.save_config(before)
            desc = "已恢复为改动前的配置"
        elif kind == "row":
            table = d.get("target_table") or ""
            if table not in LOCAL_TABLES:
                return False, "该对象不支持回溯"
            if before is None:
                if not after:
                    return False, "缺少可回溯的数据"
                _delete_row(table, pk or {k: after[k] for k in pk})
                desc = "已撤销本次新增记录"
            else:
                _write_row(table, before)
                desc = "已恢复为改动前的数据"
        else:
            return False, "该条操作未留存快照，无法回溯"
    except Exception as e:  # noqa: BLE001
        return False, "回溯失败：%s" % e

    # 记录回溯本身，便于二次追溯
    u = actor or {}
    with store.conn() as c:
        c.execute("UPDATE audit_log SET reverted=1 WHERE id=?", (aid,))
        c.execute(
            "INSERT INTO audit_log(ts,uid,uname,role,ip,method,path,action,target_table,"
            "target_label,pk_json,batch_id,before_json,after_json,payload,status,ok,kind,"
            "revertible,reverted,note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.strftime("%Y-%m-%d %H:%M:%S"), u.get("id"),
             u.get("name") or u.get("username") or "",
             u.get("role_name") or u.get("role") or "",
             (request.headers.get("X-Forwarded-For") or request.remote_addr or "")[:64]
             if request else "",
             "POST", "/api/audit/%d/revert" % aid, "回溯操作（第 %d 条）" % aid,
             d.get("target_table") or "", d.get("target_label") or "",
             d.get("pk_json") or "", d.get("batch_id"),
             d.get("after_json") or "", d.get("before_json") or "",
             "", 200, 1, "log", 0, 0, desc))
    return True, desc

# -*- coding: utf-8 -*-
"""登录与权限：会话、密码哈希、角色校验。

角色：admin（系统管理员）、supervisor（督导中心）、college（二级学院）、informant（学生信息员）。
账号即学号/工号；首次登录必须改密。
"""
from __future__ import annotations

import time
from functools import wraps

from flask import g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import store

ROLES = {"admin": "系统管理员", "supervisor": "督导中心", "college": "二级学院", "informant": "学生信息员",
         "station": "站长"}
LEGACY_ROLES = {"operator": "supervisor"}
DEFAULT_ADMIN = ("admin", "admin123")
FAIL_LIMIT = 5
FAIL_WINDOW = 600

# 内置角色的页面可见范围（自定义角色由「账号管理—角色设置」维护）
BUILTIN_PAGES = {
    "admin": "*",
    "supervisor": "overview,import,records,colleges,informants,exam,export,files,certs,notices,chat,roster,users,rules,formopts",
    "college": "overview,records,colleges,exam,export,files,notices,roster,users",
    "station": "overview,records,colleges,files,notices,my,submit",
    "informant": "notices,files,my,submit",
}


def seed_roles():
    """把内置角色写入 roles 表，便于在账号管理页统一展示与改名。"""
    for code, name in ROLES.items():
        if store.get_role(code):
            continue
        store.upsert_role(code, name, BUILTIN_PAGES.get(code, ""), builtin=1,
                          sort=list(ROLES).index(code) + 1)


def role_name(code: str) -> str:
    r = store.get_role(code)
    if r and r.get("name"):
        return r["name"]
    return ROLES.get(code, code)


def role_pages(code: str):
    if code in BUILTIN_PAGES:
        p = BUILTIN_PAGES[code]
        return "*" if p == "*" else [x for x in p.split(",") if x]
    r = store.get_role(code)
    if not r:
        return []
    return [x for x in (r.get("pages") or "").split(",") if x]


def all_roles() -> dict:
    out = dict(ROLES)
    for r in store.list_roles():
        if r["code"] not in out and r.get("status") != "停用":
            out[r["code"]] = r.get("name") or r["code"]
    return out


def is_custom(code: str) -> bool:
    return code not in ROLES


_fails: dict = {}


def hashpw(pw: str) -> str:
    return generate_password_hash(pw or "", method="pbkdf2:sha256")


def checkpw(pass_hash: str | None, pw: str) -> bool:
    if not pass_hash:
        return False
    try:
        return check_password_hash(pass_hash, pw or "")
    except Exception:  # noqa: BLE001
        return False


def bootstrap():
    """首次运行时创建内置管理员，避免装好进不去。"""
    seed_roles()
    if store.count_users() == 0:
        store.upsert_user(DEFAULT_ADMIN[0], ROLES["admin"], "admin",
                          pass_hash=hashpw(DEFAULT_ADMIN[1]), must_change=1)


def load_session_user():
    uid = session.get("uid")
    if not uid:
        return None
    u = store.get_user_by_id(uid)
    if not u or u.get("status") != "启用":
        session.clear()
        return None
    g.user = u
    return u


def current_user():
    return getattr(g, "user", None)


def login(username: str, password: str):
    username = (username or "").strip()
    if not username or not password:
        return False, "请输入账号和密码", None
    now = time.time()
    cnt, first = _fails.get(username, (0, now))
    if cnt >= FAIL_LIMIT and now - first < FAIL_WINDOW:
        left = int((FAIL_WINDOW - (now - first)) / 60) + 1
        return False, f"密码错误次数过多，请 {left} 分钟后再试", None
    u = store.get_user(username)
    if not u or not checkpw(u.get("pass_hash"), password):
        _fails[username] = (cnt + 1 if now - first < FAIL_WINDOW else 1, first if now - first < FAIL_WINDOW else now)
        return False, "账号或密码不正确", None
    if u.get("status") != "启用":
        return False, "账号已停用，请联系系统管理员", None
    _fails.pop(username, None)
    session.clear()
    session["uid"] = u["id"]
    session.permanent = True
    store.touch_login(u["id"])
    return True, "登录成功", u


def logout():
    session.clear()


def me_payload(u) -> dict:
    if not u:
        return {}
    role = u["role"]
    return {"id": u["id"], "username": u["username"], "name": u["name"], "role": role,
            "role_name": role_name(role), "college": u.get("college") or "",
            "phone": u.get("phone") or "",
            "pages": role_pages(role),
            "must_change": bool(u.get("must_change")), "last_login": u.get("last_login") or ""}


def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = getattr(g, "user", None)
            if not u:
                return jsonify({"error": "请先登录", "code": "unauthorized"}), 401
            if roles and u.get("role") not in roles:
                return jsonify({"error": "没有该操作权限", "code": "forbidden"}), 403
            return fn(*a, **kw)
        return wrapper
    return deco


STAFF = ("admin", "supervisor", "college")


def wants_json() -> bool:
    if request.path.startswith("/api/"):
        return True
    return "application/json" in (request.headers.get("Accept") or "")

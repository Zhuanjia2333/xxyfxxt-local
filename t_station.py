# -*- coding: utf-8 -*-
import store, auth
demo = [("T20260101","李文彬","中国酒业学院"),("T20260202","周雅琴","人工智能与大数据学院"),
        ("T20260303","罗建平","文旅学院"),("T20260404","曾梦洁","师范学院"),
        ("T20260505","蒋文卓","数字创意学院"),("T20260606","陈思远","泸州商学院"),
        ("T20260707","黄海涛","智能制造与汽车工程学院"),("T20260808","邓雪梅","电气与电子工程学院"),
        ("T20260909","王振宇","智能建造学院")]
for tid,name,col in demo:
    store.upsert_station(tid,name,col,"在册","","演示账号")
    if not store.get_user(tid):
        store.upsert_user(tid,name,"station",col,"","启用",auth.hashpw(tid),1)
print("stations:",len(store.list_stations()))
print("users:",len(store.list_users()))

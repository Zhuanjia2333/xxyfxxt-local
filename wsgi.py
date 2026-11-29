# -*- coding: utf-8 -*-
"""WSGI 入口：供 gunicorn / uWSGI 调用。

用法（Linux）：
    gunicorn -w 2 -b 127.0.0.1:8766 --timeout 120 wsgi:application
"""
from app import app as application

if __name__ == "__main__":
    application.run(host="0.0.0.0", port=8766)

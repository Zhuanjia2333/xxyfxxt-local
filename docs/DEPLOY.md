# 服务器版部署说明

面向场景：把「教育督导中心信息员评教分析平台」部署到一台服务器上，教师、督导人员、学生信息员用浏览器按角色登录使用。数据保存在服务器本地 SQLite（`data/` 目录），不依赖外部数据库。

---

## 一、环境要求

| 项 | 要求 |
| --- | --- |
| 操作系统 | Linux（推荐 Ubuntu 22.04 / CentOS 7+）或 Windows Server |
| Python | 3.10 及以上（3.11/3.12 验证通过） |
| 内存 | 2 GB 起；1500 条以内反馈数据 1 GB 也够用 |
| 磁盘 | 1 GB 起，数据按 Excel 体积的 2～3 倍估算 |
| 网络 | 内网可直接访问；对外需放通端口（默认 8766） |

## 二、Linux 部署（gunicorn + nginx）

### 1. 上传与安装

```bash
sudo mkdir -p /opt/xxyfxxt && sudo chown $USER /opt/xxyfxxt
# 将部署包解压到 /opt/xxyfxxt（含 app.py、static/、templates/ 等）
cd /opt/xxyfxxt
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -r requirements-server.txt
```

### 2. 设置密钥与端口

```bash
# 生成固定的会话密钥（务必设置，否则重启后所有人需重新登录）
export SECRET_KEY=$(python3 -c "import secrets;print(secrets.token_hex(32))")
echo "SECRET_KEY=$SECRET_KEY" | sudo tee -a /etc/xxyfxxt.env
```

### 3. systemd 常驻

`/etc/systemd/system/xxyfxxt.service`：

```ini
[Unit]
Description=教育督导中心信息员评教分析平台（服务器版）
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/xxyfxxt
EnvironmentFile=/etc/xxyfxxt.env
ExecStart=/opt/xxyfxxt/.venv/bin/gunicorn -w 2 -b 127.0.0.1:8766 --timeout 180 --access-logfile - wsgi:application
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo chown -R www-data /opt/xxyfxxt/data
sudo systemctl daemon-reload
sudo systemctl enable --now xxyfxxt
sudo systemctl status xxyfxxt
```

### 4. nginx 反向代理

`/etc/nginx/conf.d/xxyfxxt.conf`：

```nginx
server {
    listen 80;
    server_name paike.example.edu.cn;   # 换成实际域名或服务器 IP

    client_max_body_size 64m;           # 与后端 64MB 上传上限一致

    location / {
        proxy_pass http://127.0.0.1:8766;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }
}
```

```bash
sudo nginx -t && sudo systemctl reload nginx
```

需要 HTTPS 时用 `certbot --nginx` 申请证书即可，程序本身不区分协议。

### 5. 防火墙

```bash
sudo ufw allow 80,443/tcp      # Ubuntu
# 或 firewalld：sudo firewall-cmd --add-service=http --add-service=https --permanent && sudo firewall-cmd --reload
```

云服务器还需在控制台安全组放通 80/443。

## 三、Windows 部署（演示/小规模）

1. 安装 Python 3.10+，勾选“Add python.exe to PATH”。
2. 双击 `start-server.bat`：自动建 `.venv`、装依赖、启动 `http://本机IP:8766`。
3. 需要开机自启时，用「任务计划程序」新建任务，触发器选“计算机启动时”，操作指向 `.venv\Scripts\python.exe app.py`，起始目录填项目目录。

## 四、首次使用

1. 浏览器打开 `http://服务器地址/`，自动跳转登录页。
2. 用内置管理员 **admin / admin123** 登录，系统会强制要求改密（至少 8 位）。
3. 进入「名册管理」→ 先导入**教师名册**、**学生信息员名册**（必选）；任课关系、班级台账可选，后续补。
4. 进入「账号管理」→「按信息员名册生成账号」，账号即学号，初始密码与账号相同，学生首次登录强制改密。
5. 督导人员账号在「账号管理」手工新增或批量导入（角色选“操作员”），用于导入反馈表、看分析、导出报表。
6. 学生信息员从首页登录后，只能看到「我的反馈」「继续评教」两页。

## 五、角色与权限

| 角色 | 可用功能 |
| --- | --- |
| 系统管理员 | 全部功能 + 账号管理 + 教师/信息员/任课/班级名册导入 + 页面提交归集 |
| 操作员 | 数据导入、概览、判定明细、学院分析、信息员考核、学院考核、报表导出、数据问答、规则配置、设置 |
| 学生信息员 | 我的反馈（本人提交条数、有效率、等级、无效条目、本院与班级通报排名）、继续评教（提交后不可修改） |

权限在服务端统一拦截：非管理员访问 `/api/users` 等管理接口直接 403；信息员访问分析接口同样被拒，前端即使改 URL 也看不到数据。

## 六、数据与备份

- 全部数据在 `data/xxyfxxt.db`（SQLite 单文件）与 `data/uploads/`、`data/batches/` 下的 Excel。
- 备份：`tar czf backup-$(date +%F).tgz data config.json`，建议每日定时执行并异地保存。
- 迁移服务器：停服务 → 拷贝整个目录（至少 `data/` 与 `config.json`）→ 新机器起服务即可。
- 恢复：停止服务，用备份覆盖 `data/`，重启。

## 七、常见问题

**登录后一直跳回登录页**：多为反向代理未透传 Cookie 或 `SECRET_KEY` 每次重启都变。确认已设置固定 `SECRET_KEY`，且 nginx 未改写 Cookie 域。

**上传报 413**：nginx `client_max_body_size` 调大到 64m 以上。

**大批量导出超时**：gunicorn `--timeout` 提到 300，`-w` 保持 1～2（SQLite 写入并发不宜过高）。

**忘记管理员密码**：停服务后执行
`python -c "import auth,store;u=store.get_user('admin');store.set_user_password(u['id'],'admin123',must_change=1)"`，
再用 admin/admin123 登录并改密。

**学生反馈提交后多久能看到结果**：提交进入“待归集”，管理员在「名册管理 → 待归集提交」点“立即归集”，生成批次并完成判定后，学生端立即显示条数、有效率与无效条目。

## 八、升级

1. 备份 `data/`。
2. 覆盖程序文件（保留 `data/`、`config.json`、`.venv`）。
3. `.venv/bin/pip install -r requirements-server.txt`。
4. `sudo systemctl restart xxyfxxt`。

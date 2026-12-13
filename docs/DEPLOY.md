# 智约平台 · 生产环境部署文档

> 版本：V1.0
> 更新时间：2026-12-13
> 目标环境：腾讯云 Lighthouse（Ubuntu 22.04 LTS / 广州 / 2核2GB / 40GB SSD）
> 本文档覆盖「从一台空服务器到公网可访问」的完整部署步骤，所有真实密钥一律以占位符表示，禁止写入真实值。

---

## 一、部署架构总览

```mermaid
graph LR
    USER[公网用户] -->|HTTP :80| NGINX[Nginx 1.18]
    NGINX -->|静态资源 /| DIST[Vue3 管理后台构建产物 dist/]
    NGINX -->|反代 /api| BACKEND[FastAPI uvicorn<br/>127.0.0.1:8000]
    BACKEND -->|SQLAlchemy| MYSQL[(MySQL 8.0<br/>127.0.0.1:3306<br/>库 zhiyue_prod)]
    BACKEND -->|boto3 S3 协议| COS[腾讯云 COS<br/>私有桶 签名URL]
    BACKEND -->|systemd 托管| SYSTEMD[zhiyue-backend.service]
```

核心安全原则：

- MySQL 仅监听 `127.0.0.1`，**不开放公网 3306**；
- 后端仅监听 `127.0.0.1:8000`，由 Nginx 统一入口反代；
- UFW 仅放行 22 / 80 / 443；
- 所有真实密钥通过 `.env.prod` 注入，该文件已被 `.gitignore` 忽略，**不落盘、不入库、不提交 Git**。

---

## 二、环境准备（空服务器初始化）

```bash
# 1. 更新系统并安装基础依赖
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip curl git build-essential \
    libssl-dev libffi-dev pkg-config default-libmysqlclient-dev

# 2. 安装 Node.js 18 LTS（用于构建 Vue 管理后台）
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs
node -v   # 应输出 v18.x

# 3. 安装 Nginx
sudo apt install -y nginx
sudo systemctl enable --now nginx

# 4. 安装 MySQL 8.0
sudo apt install -y mysql-server
sudo systemctl enable --now mysql
```

---

## 三、MySQL 初始化（建库、建用户、收紧网络）

```bash
# 进入 MySQL
sudo mysql
```

在 MySQL 控制台执行：

```sql
-- 创建独立生产库
CREATE DATABASE IF NOT EXISTS zhiyue_prod
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- 创建独立应用账号（密码用强随机值替换 <DB_PASSWORD>）
CREATE USER IF NOT EXISTS 'zhiyue_app'@'127.0.0.1'
  IDENTIFIED BY '<DB_PASSWORD>';
GRANT ALL PRIVILEGES ON zhiyue_prod.* TO 'zhiyue_app'@'127.0.0.1';
FLUSH PRIVILEGES;
```

收紧网络（MySQL 仅本机访问）：

```bash
sudo sed -i 's/^bind-address.*/bind-address = 127.0.0.1/' /etc/mysql/mysql.conf.d/mysqld.cnf
sudo systemctl restart mysql
```

---

## 四、部署后端（FastAPI）

```bash
# 1. 上传代码（scp / sftp / 控制台）后解压
mkdir -p /opt/zhiyue && cd /opt/zhiyue
# 将 zhiyue_deploy.zip 上传至此并解压
unzip zhiyue_deploy.zip

cd /opt/zhiyue/backend

# 2. 创建虚拟环境并安装依赖
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 创建生产环境变量文件（真实值替换占位符，见下方清单）
cp .env.prod.example .env.prod
vim .env.prod

# 4. 执行数据库迁移（0001 → 0008）
alembic upgrade head
```

### 4.1 生产环境变量清单（`.env.prod`，密钥占位符）

| 变量 | 说明 | 示例值（占位符） |
|---|---|---|
| `APP_NAME` | 应用名 | `智约` |
| `APP_ENV` | 环境标识 | `production` |
| `DEBUG` | 调试开关 | `false` |
| `DATABASE_URL` | 生产库连接串 | `mysql+pymysql://zhiyue_app:<DB_PASSWORD>@127.0.0.1:3306/zhiyue_prod?charset=utf8mb4` |
| `DB_ECHO` | SQL 回显 | `false` |
| `DB_READY` | 数据库就绪 | `true` |
| `ENV_DB_SAFETY_CHECK` | 库名强校验（fail-closed） | `true` |
| `DB_EXPECTED_NAME` | 期望库名 | `zhiyue_prod` |
| `JWT_SECRET` | JWT 密钥（≥32 字节强随机） | `<JWT_SECRET>` |
| `JWT_ALGORITHM` | JWT 算法 | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token 有效期 | `60` |
| `CORS_ORIGINS` | 允许跨域来源 | `http://129.204.149.242` |
| `STORAGE_BACKEND` | 对象存储后端 | `s3` |
| `STORAGE_LOCAL_DIR` | 本地存储目录（local 模式） | `./storage` |
| `STORAGE_BASE_URL` | 存储基础路径 | `/storage` |
| `S3_ENDPOINT_URL` | COS 端点 | `https://cos.ap-guangzhou.myqcloud.com` |
| `S3_BUCKET` | COS 桶名 | `zhiyue-prod-<账号ID>` |
| `S3_REGION` | COS 区域 | `ap-guangzhou` |
| `S3_ACCESS_KEY_ID` | COS 密钥 ID | `<S3_ACCESS_KEY_ID>` |
| `S3_SECRET_ACCESS_KEY` | COS 密钥 | `<S3_SECRET_ACCESS_KEY>` |
| `AI_PROVIDER` / `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` | AI 找位服务 | `<占位符>` |
| `AI_TIMEOUT_SECONDS` | AI 超时 | `15` |

> ⚠️ 上表中 `<...>` 均为占位符，部署时替换为真实值；`.env.prod` 已被 `.gitignore` 忽略，**禁止提交真实密钥到 Git**。

### 4.2 systemd 服务（进程托管）

```bash
sudo tee /etc/systemd/system/zhiyue-backend.service > /dev/null <<'EOF'
[Unit]
Description=Zhiyue Backend (FastAPI)
After=network.target mysql.service

[Service]
User=ubuntu
WorkingDirectory=/opt/zhiyue/backend
Environment=ENV_FILE=.env.prod
ExecStart=/opt/zhiyue/backend/.venv/bin/uvicorn app.main:app \
    --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now zhiyue-backend
sudo systemctl status zhiyue-backend   # 应显示 active (running)
```

---

## 五、部署管理后台（Vue3）

```bash
cd /opt/zhiyue/admin-web

# 1. 安装依赖（配置国内镜像加速）
npm config set registry https://registry.npmmirror.com
npm install

# 2. 构建生产包
npm run build   # 产物在 dist/

# 3. 将构建产物交给 Nginx 托管
sudo cp -r dist /var/www/zhiyue-admin
```

---

## 六、Nginx 配置（静态托管 + API 反代 + 子路由刷新）

```bash
sudo tee /etc/nginx/sites-available/zhiyue > /dev/null <<'EOF'
server {
    listen 80;
    server_name _;

    # Vue 管理后台静态资源
    root /var/www/zhiyue-admin;
    index index.html;

    # 子路由 history 模式回退
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 反向代理到后端
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # 上传文件访问（若走本地存储）
    location /storage/ {
        alias /opt/zhiyue/backend/storage/;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/zhiyue /etc/nginx/sites-enabled/zhiyue
sudo nginx -t          # 语法校验
sudo systemctl reload nginx
```

---

## 七、防火墙与安全加固

```bash
# 启用 UFW，仅放行必要端口
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable
sudo ufw status

# 配置 2GB swap（2G 小内存机防 OOM）
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# 调低 MySQL 内存占用
sudo tee -a /etc/mysql/mysql.conf.d/mysqld.cnf > /dev/null <<'EOF'
innodb_buffer_pool_size = 256M
EOF
sudo systemctl restart mysql
```

---

## 八、初始化演示数据（生产库）

```bash
cd /opt/zhiyue/backend
source .venv/bin/activate

# 执行生产 DEMO 数据初始化（严格门控 + 二次确认 + 备份校验）
python scripts/seed_prod_demo.py \
    --yes-i-know-this-is-prod \
    --backup-file /opt/zhiyue/db_backups/zhiyue_prod_pre_demo.sql \
    --demo-password '<DEMO_PASSWORD>'
```

初始化后应满足：≥3 场地、≥5 时段规则、≥10 历史预约（实际写入 15 场地 / 30 时段 / 21 历史预约 + 3 角色账号）。

---

## 九、上线后验证清单

```bash
# 1. 后端健康检查（经 Nginx）
curl http://129.204.149.242/api/health          # 期望 code:0

# 2. 管理后台可访问
curl -I http://129.204.149.242/                 # 期望 200

# 3. 数据库连通
mysql -h 127.0.0.1 -u zhiyue_app -p zhiyue_prod -e "SELECT COUNT(*) FROM venues;"

# 4. COS 签名 URL 可访问
# 通过上传接口获取签名 URL，浏览器访问应返回 200
```

---

## 十、常见错误排查

| 现象 | 排查方向 |
|---|---|
| 后端启动即失败（JWT） | 检查 `JWT_SECRET` 是否 ≥32 字节强随机 |
| 误连测试库 | `ENV_DB_SAFETY_CHECK=true` + `DB_EXPECTED_NAME=zhiyue_prod` 双重校验 |
| `PathStyleDomainForbidden` | COS 需 virtual-hosted-style，见 `storage_service.py` 的 `addressing_style=virtual` |
| `InvalidAccessKeyId` | COS 密钥失效，需重新生成并更新 `.env.prod` |
| 私有桶图片 403 | 数据库须存 `object_key`，访问走 `presigned_get_url` 签名 URL |
| Nginx 反代 404 | 确认后端 8000 监听 + `proxy_pass http://127.0.0.1:8000` |
| 子路由刷新 404 | 确认 `try_files $uri $uri/ /index.html` 已配置 |
| `pip install` 超时 | 加 `-i https://pypi.tuna.tsinghua.edu.cn/simple` |
| `npm install` 慢 | `npm config set registry https://registry.npmmirror.com` |

---

## 十一、敏感信息声明

本文档及附录中所有数据库密码、JWT 密钥、COS 密钥、AI Key 等一律使用 `<占位符>` 表示，真实值仅存在于服务器 `.env.prod`（已 Git 忽略），**从未提交到代码仓库**。

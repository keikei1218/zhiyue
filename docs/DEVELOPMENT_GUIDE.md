# 智约平台 开发环境与启动说明

> 面向需要在本地运行、调试或复现验收的人员。本文以**仓库当前实际结构与本机实测环境**为准；功能怎么用见 `docs/STAGE3_USER_GUIDE.md`，验收结论见 `docs/STAGE3_ACCEPTANCE_REPORT.md`。
> 文中不包含任何真实密码、JWT 密钥、Token 或账号口令。

---

## 1. 技术栈（实际使用版本）

| 层次 | 技术 | 实际版本/说明 |
|---|---|---|
| 学生端 | 微信原生小程序 | 目录已存在，阶段三未接入预约功能 |
| 管理端 | Vue 3 + Vite 5 + Element Plus + Pinia + Vue Router + Axios | `vue ^3.4`、`vite ^5.2`、`element-plus ^2.7`、`pinia ^2.1`、`axios ^1.7`；已含 `echarts ^5.5` 依赖供统计模块后续使用 |
| 后端 | Python + FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic | 本机实测 **Python 3.13.12**（`backend/.venv`）；FastAPI ≥0.115、SQLAlchemy ≥2.0、Alembic ≥1.13 |
| 数据库 | MySQL | 本机实测 **MySQL 26.10.0**，库名 `zhiyue`，字符集 `utf8mb4` |
| 测试 | pytest + httpx | 后端集成测试直连真实 MySQL，不使用 SQLite 替代 |
| 验收自动化 | Playwright（Node）+ 本机 Chrome | 仅用于浏览器端到端验收，不参与构建 |

> 注意：部分历史脚本注释里写的是「MySQL 8」，那是阶段一的规划基线。**当前实际环境是 MySQL 26.10.0**，文档与验证均以实测版本为准。

---

## 2. 环境要求

| 项 | 要求 | 本机实测 |
|---|---|---|
| 操作系统 | Windows 10/11（命令按 PowerShell / Git Bash 给出） | Windows |
| Python | 3.11 及以上 | 3.13.12 |
| Node.js | 18 LTS 及以上 | 已满足 |
| MySQL | 已安装并运行，版本与团队一致 | 26.10.0 |
| Git | 任意近期版本 | 已满足 |
| 微信开发者工具 | 仅阶段四/五做小程序联调时需要 | 阶段三未使用 |

---

## 3. 仓库结构（实际）

```text
zhiyue/
├── backend/                     # FastAPI 后端
│   ├── app/
│   │   ├── api/                 # 路由（venues.py 为阶段三主入口）
│   │   ├── core/                # config / database / security / scopes / special_rules
│   │   ├── models/              # ORM（venue.py、venue_special_rule.py、audit_log.py 等）
│   │   ├── schemas/             # Pydantic 请求响应（venue.py、venue_special_rule.py）
│   │   ├── services/            # 业务服务
│   │   ├── tasks/               # 定时任务（阶段五使用）
│   │   └── main.py              # 应用入口
│   ├── alembic/versions/        # 0001_initial / 0002_venue_fields / 0003_venue_special_rules
│   ├── scripts/                 # init_db.sql（建库建用户）、seed_dev.py（开发数据）
│   ├── tests/                   # 15 个测试文件，182 个用例
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── .env.example             # 模板（可提交）
│   └── .env                     # 本机真实配置（已被 .gitignore 忽略）
├── admin-web/                   # Vue 3 管理后台
│   ├── src/api/index.js         # 接口封装
│   ├── src/views/venues/index.vue  # 场地管理页面（阶段三主体）
│   ├── src/config/roles.js      # 角色与菜单映射（仅展示用）
│   ├── vite.config.js
│   └── .env.development         # 开发环境模板（已提交，无凭据）
├── mini-program/                # 学生端小程序
├── docs/                        # 契约、设计与验收文档
│   └── acceptance/              # 验收脚本、结果 JSON、15 张截图
└── README.md
```

---

## 4. 首次初始化（按顺序执行一次）

### 4.1 数据库

1. 启动本机 MySQL 服务。
2. 用**管理员账号**执行建库与建应用账号脚本（脚本里 `<DB_PASSWORD>` 需替换为实际密码，不要写进 Git）：

```bash
mysql -u root -p < backend/scripts/init_db.sql
```

该脚本只做「建库 + 建用户 + 授权」：创建 `zhiyue` 库（utf8mb4）与应用账号 `zhiyue`，**不建表**——表结构统一由 Alembic 管理。
**应用连接请使用 `zhiyue` 账号，不要用 root 运行后端。**

### 4.2 后端环境

```bash
cd backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

### 4.3 后端配置

复制模板并填写本机值：

```bash
cd backend
cp .env.example .env
```

`backend/.env` 关键项（**该文件不入库**）：

| 变量 | 作用 | 说明 |
|---|---|---|
| `DATABASE_URL` | 数据库连接串 | 格式 `mysql+pymysql://<用户>:<密码>@localhost:3306/zhiyue?charset=utf8mb4`，使用 `zhiyue` 账号 |
| `DB_READY` | 是否启用真实数据库连接 | 迁移完成后设为 `true`；为 `false` 时后端不会连库，相关接口不可用 |
| `JWT_SECRET` | 令牌签名密钥 | 开发期可用占位值；生产必须换 ≥32 字节强随机值 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 令牌有效期 | 默认 60 |
| `CORS_ORIGINS` | 允许的前端来源 | 默认 `http://localhost:5173` |

### 4.4 执行迁移

```bash
cd backend
.venv/Scripts/python.exe -m alembic upgrade head      # 建表/升级到最新
.venv/Scripts/python.exe -m alembic current          # 查看当前版本，应为 0003_venue_special_rules (head)
.venv/Scripts/python.exe -m alembic history          # 查看迁移链
```

### 4.5 写入开发数据（Seed）

```bash
cd backend
.venv/Scripts/python.exe scripts/seed_dev.py
```

- 脚本**幂等**，可重复执行；已存在的数据会跳过，不覆盖、不删除。
- 生成四个开发账号：`DEVADMINA`（学院管理员）、`DEVVENUEA`（场地管理员，授权场地 id=1）、`DEV2024001` / `DEV2024002`（学生）。
- 口令为随机生成，明文只写入本地 `backend/.seed_credentials.txt`（**已被 `.gitignore` 忽略**），不打印、不入库明文。

### 4.6 管理端依赖

```bash
cd admin-web
npm install
```

---

## 5. 日常启动

### 5.1 后端

```bash
cd backend
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

- 接口文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/api/health`
- 启动前提：`backend/.env` 中 `DB_READY=true`，且数据库已迁移。

### 5.2 管理端

```bash
cd admin-web
npm run dev
```

打开 `http://localhost:5173`，用 `backend/.seed_credentials.txt` 中的管理员账号登录。

### 5.3 关于 `.env.development` 与代理

`admin-web/.env.development` 是**已提交的开发环境模板**，只含一行：

```text
VITE_API_BASE_URL=http://localhost:8000
```

作用与注意点（实测行为）：

- 前端 axios 的 `baseURL` 读 `import.meta.env.VITE_API_BASE_URL`，因此请求**直接发往 8000 端口**；后端 `CORS_ORIGINS` 默认允许 `http://localhost:5173`，跨域正常。
- `vite.config.js` 里的 `/api` 代理使用 `process.env.VITE_API_BASE_URL || 'http://localhost:8000'`。Vite 不会把 `.env` 文件注入 `process.env`（它用 `loadEnv`），所以**代理目标实际取默认值或 shell 环境变量**，与 `.env.development` 无关。两者当前取值相同，因此不影响运行；如需改后端地址，最稳妥的是同时设置 shell 环境变量与本地覆盖文件。
- 本机个性化配置请写 `admin-web/.env.development.local`：该文件名已由 `.gitignore` 的 `.env.*.local` 规则忽略，不会误提交。

---

## 6. 数据库结构（阶段三相关）

迁移链：`<base> → 0001_initial → 0002_venue_fields → 0003_venue_special_rules`（当前 head = `0003`）。

| 表 | 作用 | 关键字段 |
|---|---|---|
| `venues` | 场地基础信息 | `id`、`name`、`location`、`status`（`ENABLED`/`DISABLED`）、`college_id`（→`colleges`）、`capacity`（可空）、`description`、`created_at`、`updated_at` |
| `venue_hours` | 周期开放时间 | `id`、`venue_id`（→`venues`）、`weekday`（`0`–`6`，`NULL`=每天通用）、`open_time`、`close_time` |
| `venue_maintenance` | 临时维护窗口 | `id`、`venue_id`（→`venues`）、`start_at`、`end_at`（均为北京时间 naive）、`reason` |
| `venue_special_rules` | 特殊预约条件 | `id`、`venue_id`（→`venues`）、`rule_type`、`is_enabled`、`config`（JSON）；唯一约束 `(venue_id, rule_type)` |
| `audit_logs` | 操作审计 | `id`、`operator_id`、`action`（如 `venue_create`/`venue_update`/`venue_status_change`/`venue_hours_update`/`venue_maintenance_create`/`venue_special_rules_update`）、`target_type`、`target_id`、`detail`（JSON 文本，含变更前后）、`ip_address`、`created_at` |
| `bookings` | 预约（阶段四使用） | 阶段三只读取以便计算维护窗口的受影响预约，不写入 |

关系：

```text
colleges 1 ── n venues 1 ── n venue_hours
                     ├───── n venue_maintenance
                     └───── n venue_special_rules
users 1 ── n audit_logs（operator_id）
venues 1 ── n bookings（阶段四写入；阶段三仅查询重叠）
```

`rule_type` 取值（四类，第一版不支持自由表达式）：`PARTICIPANTS_THRESHOLD`、`ACTIVITY_TYPE`、`EXTERNAL_PARTICIPANTS`、`SPECIAL_EQUIPMENT`。

迁移纪律：

- **不修改已执行的旧迁移文件**（`0001`/`0002`/`0003`）；
- 新增结构一律新增迁移（例如阶段四需要时再建 `0004_*`）；
- 不手工 `DROP TABLE` 或手工改表绕过 Alembic；
- 不改动已有字段含义（如把 `weekday` 改成字符串）。

---

## 7. 测试

### 7.1 后端完整测试

```bash
cd backend
.venv/Scripts/python.exe -m pytest -q
```

前置条件：MySQL 已启动、已 `upgrade head`、已执行 `seed_dev.py`、`backend/.env` 中 `DB_READY=true`（测试直接连真实库，不使用 SQLite）。

实测结果（阶段三交付时）：

- **182 passed**，约 68 秒；
- 阶段三相关 86 项：`test_s32_venue_integration`(20)、`test_s33_hours_integration`(20)、`test_s34_maintenance_integration`(14)、`test_s35_special_rules_integration`(25)、`test_s36_list_weekly_hours`(7)；
- M1 基础 96 项：认证、JWT、权限依赖、数据范围、安全、审计、健康检查等。

运行时会看到 `InsecureKeyLengthWarning`（开发密钥过短的提示）与 `StarletteDeprecationWarning`（httpx 兼容提示），不影响结果；正式环境需换强密钥。

### 7.2 管理端构建

```bash
cd admin-web
npm run build
```

产物写入 `admin-web/dist/`（**已被 `.gitignore` 忽略**，不入库）。实测构建约 24 秒，`venues` 页面分包约 26 kB；会出现「chunk 体积超过 500 kB」的提示，属既有依赖体积，不影响构建成功。

---

## 8. 验收脚本复现

两个脚本都在 `docs/acceptance/`，**均不含硬编码口令**，从 `backend/.seed_credentials.txt` 读取；地址可用环境变量覆盖。

### 8.1 接口级验收（A01–A14）

```bash
# 前提：后端已在 127.0.0.1:8000 启动，数据库已 seed
cd backend
.venv/Scripts/python.exe ../docs/acceptance/s37_acceptance.py
```

- 输出 121 条断言；结果同时写入 `docs/acceptance/s37_results.json`。
- 脚本使用 `S37TEST%` 前缀的测试数据，结束时清理。

| 环境变量 | 默认值 | 作用 |
|---|---|---|
| `ZHIYUE_API_BASE` | `http://127.0.0.1:8000` | 后端地址 |
| `ZHIYUE_SEED_CREDENTIALS` | `backend/.seed_credentials.txt` | 凭据文件路径 |

### 8.2 浏览器验收（A16）

```bash
# 前提：后端 8000 已启动、管理端 vite dev 已在 5173 运行
npm i -D playwright            # 或在任意目录 npx playwright 安装
node docs/acceptance/browser_acceptance.cjs
```

- 使用本机 Chrome（`channel: 'chrome'`），headless 运行，不需要额外下载浏览器。
- 输出 35 条断言；截图写入 `docs/acceptance/screenshots/`（15 张，1500×950）。

| 环境变量 | 默认值 | 作用 |
|---|---|---|
| `ADMIN_WEB_BASE` | `http://localhost:5173` | 管理端地址 |
| `PLAYWRIGHT_MODULE` | 由 `require('playwright')` 解析 | 指定 Playwright 模块路径（如 npx 缓存目录） |

复现提示：Element Plus 的时间选择器把占位文字渲染在 `span` 中，自动化时需先定位 `.hours-slot .el-select`，再在**可见的** `.el-popper` 内取选项，否则会命中隐藏的下拉浮层。

---

## 9. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 后端启动但场地接口报 500 / 连接失败 | `DB_READY=false` 或 MySQL 未启动 | 改 `.env` 的 `DB_READY=true`，确认 MySQL 服务在跑 |
| 登录 401，提示账号或口令错误 | 未执行 seed，或口令与 `.seed_credentials.txt` 不一致 | 重新执行 `scripts/seed_dev.py`（幂等） |
| 迁移报「表已存在」 | 手工建过表，或迁移版本与库不一致 | 用 `alembic current` 核对；必要时在空库重跑 `upgrade head`，不要手工删表 |
| `git push` / `git fetch` 报 502 | 本机代理（如 `127.0.0.1:54241`）不稳定 | 临时清空 `HTTP_PROXY/HTTPS_PROXY` 后重试，直连 GitHub |
| 端口被占用 | 8000 或 5173 已有进程 | 结束占用进程，或换端口并同步 `CORS_ORIGINS` / `ADMIN_WEB_BASE` |
| 浏览器验收连不上页面 | vite dev 未启动，或地址不是 5173 | 先 `npm run dev`，必要时设 `ADMIN_WEB_BASE` |

---

## 10. 提交纪律（避免把本机配置带进仓库）

`.gitignore` 已覆盖：

- `backend/.env`、`.env.local`、`.env.*.local`（本地覆盖）、`.seed_credentials.txt`、`*.pem`、`*.key`；
- `backend/.venv/`、`node_modules/`、`admin-web/dist/`、`__pycache__/`、`.pytest_cache/`、日志。

因此：**不要** `git add -f` 强制加入上述文件，**不要**把密码、JWT 密钥、Token、真实账号口令写进代码或文档；新增配置项请同步更新 `.env.example` 模板。

`admin-web/.env.development` 与 `backend/.env.example` 属于**可提交的模板**，其中只允许出现占位值。

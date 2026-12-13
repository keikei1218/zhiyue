# 「智约」校园共享空间预约平台

> 面向校园共享空间的预约与管理平台，覆盖学生端预约、管理端场地运营、扫码签到、爽约处理、信用管理与 AI 找位。当前**代码功能已实现**阶段一至阶段八（后端、学生端小程序、管理后台、AI 找位、信用系统、腾讯云 COS 对象存储等模块均已完成开发）；**生产环境已验收并跑通全链路**的为：后端、MySQL、Nginx、管理后台与对象存储（场地图片、签到照片上传 → COS 私有存储 → 签名 URL 访问）均已部署至腾讯云 Lighthouse 并验证通过；学生端小程序与云端后端的联调仍在进行中，尚未正式上线。

## 项目仓库

- GitHub：https://github.com/keikei1218/zhiyue
- 长期开发分支：`main`
- 当前状态：阶段八「公有云部署」已完成（部署与交付检查见 `docs/audit/`）

## 项目简介

「智约」用于解决校园自习室、研讨室、活动室等共享空间在预约过程中存在的信息分散、时段冲突、签到监管和爽约处理不统一等问题。系统围绕「查询空档 → 提交预约 → 审批（如需）→ 扫码签到 → 完成/提前结束 → 信用结算」的业务链路建设，分阶段推进：

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| 阶段一 | 需求与数据模型、基础工程 | ✅ 完成 |
| 阶段二 | 认证、权限与角色 | ✅ 完成 |
| 阶段三 | 场地与时段管理 | ✅ 完成 |
| 阶段四 | 预约与审批 | ✅ 完成 |
| 阶段五 | 签到与信用 | ✅ 完成 |
| 阶段六 | 信用与申诉 | ✅ 完成 |
| 阶段七 | 学生端产品化 + AI 找位 + 对象存储 | ✅ 完成（本地存储与腾讯云 COS 均已接入） |
| 阶段八 | 公有云部署 | ✅ 完成（云服务器已上线，COS 生产链路已验收） |

## 项目成员与分工

| 成员 | 学号 | 主要职责 | Git 提交身份 |
|---|---|---|---|
| 唐子淇 | `2024***2111` | 后端业务与接口、数据模型与 Alembic 迁移、权限与审计、MySQL 集成测试、后端缺陷修复与技术文档 | `唐子淇 <keikei1218>` |
| 梁润怡 | `2024***2075` | 管理端页面与真实 API 接入、交互与权限展示、浏览器自动化验收、前端缺陷修复与交付材料 | `梁润怡 <181***@qq.com>` |

提交作者按**实际完成者**分别署名，不因分支或文件共享而统一归属。

## 项目角色

| 角色 | 标识 | 主要职责 |
| --- | --- | --- |
| 学生 | `STUDENT` | 查询空档、提交预约、扫码签到、取消预约、提前结束、查看信用分及申诉 |
| 场地管理员 | `VENUE_ADMIN` | 管理授权场地的开放时间与维护窗口、查看本场地信息 |
| 学院管理员 | `COLLEGE_ADMIN` | 管理本院场地（新增、编辑、启停用）、开放时间、维护窗口、特殊条件配置、预约审批、爽约与申诉处理 |

> 契约中学院管理员角色常量为 `COLLEGE_ADMIN`；前端菜单按主角色展示，最终授权以后端数据库角色与数据范围为准。

## 技术架构

```mermaid
flowchart LR
    subgraph 客户端
        MP[微信原生小程序<br/>学生端]
        WEB[Vue3 管理后台<br/>admin-web]
    end

    subgraph 接入层
        NGINX[Nginx :80<br/>静态托管 + /api 反代]
    end

    subgraph 应用层
        API[FastAPI 后端<br/>uvicorn 127.0.0.1:8000]
        WORKER[爽约定时 Worker<br/>APScheduler]
    end

    subgraph 数据层
        DB[(MySQL 8.0<br/>zhiyue / zhiyue_test / zhiyue_prod)]
        OBJ[对象存储<br/>腾讯云 COS 私有桶<br/>+ 签名 URL 访问]
    end

    subgraph 外部服务
        AI[AI 找位<br/>DeepSeek]
    end

    MP -->|HTTP /api| NGINX
    WEB -->|HTTP /api| NGINX
    NGINX -->|/api/* 反向代理| API
    API --> DB
    API --> OBJ
    WORKER --> DB
    API -.->|意图解析| AI
```

| 层次 | 技术方案 | 说明 |
| --- | --- | --- |
| 学生端 | 微信原生小程序 | `mini-program/`，登录/首页/找空间/详情/空档/预约/我的/信用/申诉/AI 找位 |
| 管理端 | Vue 3 + Vite 5 + Element Plus + Pinia + Vue Router + Axios | `admin-web/`，登录、场地、预约审批、爽约、申诉、用户、统计、日志 |
| 后端 | Python + FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic | `backend/`，统一响应信封 `{code, message, data}` |
| 数据库 | MySQL 8.0（开发 `zhiyue` / 测试 `zhiyue_test` / 生产 `zhiyue_prod`，utf8mb4） | 表结构由 Alembic 管理，迁移链 `0001 → 0008` |
| 对象存储 | 腾讯云 COS（S3 兼容接口，`STORAGE_BACKEND=s3`），开发可用本地 `local` | 私有桶 + 短时签名 URL；数据库仅存对象 key |
| 测试 | pytest + httpx + 真实 MySQL | 30 个测试文件；不使用 SQLite 替代 |
| 部署 | 腾讯云 Lighthouse（Ubuntu 22.04）+ systemd + Nginx | 阶段八已上线 |

## 项目目录结构

```text
zhiyue/
├── backend/                     # FastAPI 后端
│   ├── app/
│   │   ├── api/                 # 路由（auth/users/venues/bookings/credit/appeals/ai_find/uploads...）
│   │   ├── core/                # 配置、数据库、安全、枚举常量
│   │   ├── models/              # SQLAlchemy 模型（16 张表）
│   │   ├── schemas/             # Pydantic 请求/响应模型
│   │   ├── services/            # 业务逻辑（预约、信用、签到、AI 找位等）
│   │   └── tasks/               # 后台任务（爽约结算 Worker）
│   ├── alembic/versions/        # 0001 ~ 0008 共 8 个迁移
│   ├── scripts/                 # init_db.sql、seed_dev.py、seed_phase7_demo.py、seed_guard.py 等
│   ├── tests/                   # 30 个测试文件
│   ├── .env.example             # 开发环境变量模板
│   ├── .env.test.example        # 测试环境变量模板
│   ├── .env.prod.example        # 生产环境变量模板
│   └── requirements.txt
├── admin-web/                   # Vue 3 管理后台
│   ├── src/views/               # 页面：venues/bookings/appeals/no-shows/users/stats/logs/home/login/error
│   ├── src/api/                 # API 封装（同域 /api 前缀）
│   └── package.json
├── mini-program/                # 学生端小程序
│   ├── pages/                   # index/venues/venue-detail/availability/booking-create/my-bookings/
│   │                            #   booking-detail/profile/credit/appeals/ai-find/login/preview
│   ├── utils/                   # request 封装、图标、吉祥物素材
│   └── app.js / app.json
├── docs/                        # 契约、设计、交付与验收文档
│   ├── API_CONTRACT_V1.md       # API 接口契约
│   ├── DATABASE_DESIGN.md       # 数据库设计说明
│   ├── ai-log.md                # AI 使用日志
│   ├── DEVELOPMENT_GUIDE.md     # 开发指南
│   └── audit/                   # 审计与部署报告
└── README.md
```

## 环境要求

- Python 3.10+（本地实测 3.13.12，服务器 3.10.12）
- Node.js 18 LTS+（服务器 Node 20.19.0）
- MySQL 8.0（库 `zhiyue` / `zhiyue_test` / `zhiyue_prod`）
- Git
- 微信开发者工具：小程序联调时需要

## 本地开发启动步骤

完整步骤（建库、配置、迁移、Seed、排错）见 **`docs/DEVELOPMENT_GUIDE.md`**。

```bash
# 1) 建库与账号（用管理员执行，脚本内替换实际密码，勿提交）
mysql -u root -p < backend/scripts/init_db.sql

# 2) 后端
cd backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
cp .env.example .env            # 填 DATABASE_URL 与 DB_READY=true
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe scripts/seed_dev.py
.venv/Scripts/python.exe scripts/seed_phase7_demo.py   # 演示场地（10 个）
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000

# 3) 管理端（另开终端）
cd admin-web
npm install
npm run dev                     # http://localhost:5173
```

开发账号由 `seed_dev.py` 生成（`DEVADMINA` / `DEVVENUEA` / `DEV2024001` / `DEV2024002`），口令写入本地 `backend/.seed_credentials.txt`（已被 `.gitignore` 忽略，不入库、不公开）。

## 生产部署架构与访问方式

生产环境部署在腾讯云 Lighthouse（Ubuntu 22.04，公网 IP 访问，域名与 HTTPS 待配置）。

```mermaid
flowchart LR
    USER[公网用户] -->|HTTP :80| NGINX[Nginx]
    NGINX -->|/ 静态资源| DIST[Vue dist/]
    NGINX -->|/api/* 反代| API[FastAPI<br/>127.0.0.1:8000<br/>systemd 常驻]
    API --> DB[(MySQL<br/>127.0.0.1:3306<br/>zhiyue_prod)]
```

- 管理后台：`http://<公网IP>/`（Nginx 托管 Vue 构建产物，`/api` 反代到后端）
- 后端健康检查：`GET /api/health`
- MySQL 仅监听 `127.0.0.1`，不开放公网 3306
- 后端仅监听 `127.0.0.1:8000`，由 Nginx 反代对外
- 防火墙（UFW）仅放行 22（SSH）与 80（HTTP）

## 环境变量清单

完整字段见 `backend/.env.example`（开发）、`backend/.env.test.example`（测试）、`backend/.env.prod.example`（生产）。**所有密钥均为占位符，真实值不提交。**

| 变量 | 是否必填 | 示例占位值 | 说明 |
| --- | --- | --- | --- |
| `APP_NAME` | 否 | `智约` | 应用名 |
| `APP_ENV` | 是 | `development` / `test` / `production` | 运行环境 |
| `DEBUG` | 否 | `false` | 调试开关（生产必须 false） |
| `DATABASE_URL` | 是 | `mysql+pymysql://zhiyue:change_me@localhost:3306/zhiyue` | 数据库连接串 |
| `DB_ECHO` | 否 | `false` | 是否回显 SQL |
| `DB_READY` | 是 | `false` | 是否启用数据库（false 时跳过连接） |
| `ENV_DB_SAFETY_CHECK` | 生产必填 | `true` | 库名安全校验（fail-closed） |
| `DB_EXPECTED_NAME` | 生产必填 | `zhiyue_prod` | 期望连接的库名 |
| `JWT_SECRET` | 是 | `change_me`（生产须 ≥32 字节强随机） | JWT 密钥 |
| `JWT_ALGORITHM` | 否 | `HS256` | JWT 算法 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 否 | `60` | Token 有效期（分钟） |
| `CORS_ORIGINS` | 否 | `http://localhost:5173` | 允许的跨域来源 |
| `STORAGE_BACKEND` | 否 | `local` / `s3` | 对象存储后端（生产用 `s3` 走腾讯云 COS） |
| `STORAGE_LOCAL_DIR` | 否 | `./storage` | 本地存储目录 |
| `STORAGE_BASE_URL` | 否 | `/storage` | 存储访问前缀 |
| `AI_PROVIDER` | 否 | 空 | AI 服务商（不配置走降级） |
| `AI_BASE_URL` | 否 | 空 | AI 接口地址 |
| `AI_API_KEY` | 否 | 空 | AI 密钥（勿提交） |
| `AI_MODEL` | 否 | 空 | AI 模型名 |
| `AI_TIMEOUT_SECONDS` | 否 | `15` | AI 调用超时 |
| `S3_ENDPOINT_URL` / `S3_BUCKET` / `S3_REGION` / `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | 否（S3 模式时必填） | 空 | S3/COS 对象存储 |

> 生产环境加载约定：`APP_ENV=production` 时自动匹配 `.env.prod`。因历史代码存在 `.env.prod` 与 `.env.production` 拼写不一致问题，启动时显式用 `ENV_FILE=.env.prod` 指定（见「常见错误排查」）。

## 测试与验收

```bash
# 后端全量测试（需真实 MySQL + 已迁移 + 已 seed）
cd backend && .venv/Scripts/python.exe -m pytest -q

# 管理端构建
cd admin-web && npm run build
```

验收结论：阶段七已通过（学生端深度整改 PASS，AI 找位真实模型跑通，对象存储支持本地与腾讯云 COS 双后端）；阶段八已完成云部署，COS 生产链路（场地图片、签到照片上传 → 私有存储 → 签名 URL 访问）已验收跑通。详见 `docs/PHASE7_FINAL_ACCEPTANCE_REPORT.md` 与 `docs/audit/`。

## 业务规则摘要

| 规则 | 约定 |
| --- | --- |
| 最小预约粒度 | 30 分钟，起止时间对齐网格 |
| 单次最长时长 | 2 小时，最短 30 分钟 |
| 相邻预约间隔 | 半开区间 `[start_at, end_at)`，仅实际重叠才冲突 |
| 提前预约窗口 | 滚动 72 小时 |
| 签到窗口 | 开始前 10 分钟至开始后 20 分钟 |
| 未签到处理 | 超时自动标记爽约并释放时段 |
| 有效未来预约数 | 每名学生最多 2 笔 |
| 取消规则 | 开始前 30 分钟及以上取消不扣分；开始前不足 30 分钟取消扣 5 分；开始后不可取消 |
| 信用分 | 初始 100，范围 0–100；正常完成 +5、提前结束 +5、迟于规定时间取消 −5、爽约最多扣 20 |
| 停权 | 积分 ≤50 触发固定 7 天停权 |
| 申诉 | 爽约后 3 天内可申诉一次 |

## 关键设计原则

- **后端是规则唯一权威来源**：所有预约、签到、取消、信用结算和权限校验均由后端再次验证。
- **并发安全**：创建预约时在数据库事务中复核冲突，确保同场地同时段仅一笔成功。
- **任务幂等**：爽约定时任务可重试，不重复扣分或结算。
- **数据范围隔离**：学生仅本人数据；场地管理员仅授权场地；学院管理员仅本院范围。
- **审计可追溯**：场地/预约/审批/爽约/申诉等写操作均记录 AuditLog。
- **AI 能力受限**：LLM 只负责意图解析与补充提问，不直接决定空闲状态、不直接创建预约或修改信用分。

## 常见错误排查

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `1045 Access denied (using password: YES)` | 数据库密码不匹配 | 用 `ALTER USER ... IDENTIFIED BY` 重置密码，并同步 `.env` 中 `DATABASE_URL` |
| 启动报 `JWT_SECRET must be at least 32 bytes` | 生产 JWT_SECRET 过短或为 `change_me` | 用 `openssl rand -base64 48` 生成强随机密钥 |
| 生产环境读不到 `.env.prod` | 代码 `_resolve_env_file` 拼写 bug（生成 `.env.production`） | 启动时显式 `ENV_FILE=.env.prod` |
| 接口 404 | 路由前缀错误或服务未启动 | 后端路由统一前缀 `/api`，确认请求带 `/api` 前缀 |
| 前端无法访问 / 跨域报错 | 后端未配置 CORS 或前端地址错误 | 检查 `CORS_ORIGINS` 是否含前端域名；生产用 Nginx 同域反代规避跨域 |
| 登录失败 | 账号停用 / 密码错误 / JWT 配置问题 | 确认账号 `is_active=true`、密码正确、`JWT_SECRET` 配置一致 |
| Nginx 访问 dist 返回 `Permission denied` | `/home/ubuntu` 目录默认 750，www-data 进不去 | `chmod o+x /home/ubuntu` 放开目录遍历权限 |
| Nginx 反代 404 | `location /api/` 未生效或后端未启动 | 确认后端 8000 在监听，`proxy_pass http://127.0.0.1:8000` |
| 小程序真机连不上 | `apiBaseUrl` 是局域网 IP | 手机与后端同网段，或改用云服务器地址 |
| `pip install` 超时 | 境外源不可达 | 加 `-i https://pypi.tuna.tsinghua.edu.cn/simple` |
| `npm install` 慢/超时 | 官方源不可达 | `npm config set registry https://registry.npmmirror.com` |

## 文档索引

| 文档 | 用途 |
| --- | --- |
| `docs/API_CONTRACT_V1.md` | API 契约（预约/查询/签到/取消/统计等全部接口、错误码） |
| `docs/DATABASE_DESIGN.md` | 数据库设计说明（表结构、索引、字段取值） |
| `docs/DEVELOPMENT_GUIDE.md` | 开发环境、启动、迁移、Seed、测试与验收复现 |
| `docs/ai-log.md` | AI 使用日志 |
| `docs/PHASE7_FINAL_ACCEPTANCE_REPORT.md` | 阶段七最终验收报告 |
| `docs/audit/` | 环境隔离、数据清洗、部署包、交付检查等审计报告 |

## Git 分支与提交约定

- **`main` 是唯一长期开发与交付分支**；功能分支（如 `feat/zhiyue-cream-redesign`）合并后删除。
- 提交信息采用 `feat/fix/test/docs(范围): 说明` 形式。
- 作者按实际完成者署名，使用 `git -c user.name=... -c user.email=... commit` 临时指定，不改写他人或历史提交。
- 不使用 `git add -A`；禁止 force push、rebase、`git clean`、`git reset --hard`。
- 不提交 `.env`、`.seed_credentials.txt`、数据库密码、JWT 密钥、Token 等敏感文件。

## 系统边界

本项目不做支付、不做实名认证、不接学校统一身份认证；不直接控制门禁硬件；不允许 AI 模型直接创建预约或修改信用分。具体边界以需求说明书为准。

## License

课程项目，暂未指定开源许可证。

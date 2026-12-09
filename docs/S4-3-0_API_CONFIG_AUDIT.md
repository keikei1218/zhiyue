# 智约平台 API 架构与配置只读审计

> 性质：只读核查记录。未修改 `.env`、未修改任何业务代码、未新增任何配置、未启动新的后端服务、未写数据库。
> 安全约束：本文不记录任何密码、JWT Secret、完整连接串或 Token 的值，仅记录变量名、所在位置与「是否已配置」。
> 时间：2026-12-09 10:40（北京时间）

---

## 1. 结论摘要

| 问题 | 结论 |
|---|---|
| 是否有第三方外部 API（需额外申请 Key） | **没有。** 后端 `app/` 无任何出站第三方 HTTP 调用；小程序登录用「学号/工号 + 密码」自研认证，**未使用 `wx.login` / `code2session`**；无地图、短信、支付、LLM、天气等外部服务 |
| 后端 API 由谁提供 | 本项目自研 FastAPI（`backend/`），单进程、单端口 `8000` |
| 小程序 / 管理端 baseURL | 都是 `http://localhost:8000`，**同一个后端**，无第二套服务 |
| 真正需要「密钥」的东西 | 只有两类**自有**凭据：MySQL 账号密码、JWT 签名密钥。均非第三方 API Key |
| 后端当前是否在运行 | **否。** `127.0.0.1:8000` 无监听进程 |
| `POST /api/bookings` 是否存在 | **不存在**（HTTP 404 / code 10004，且不在 OpenAPI 中）。这正是 S4-3 待开发内容 |

---

## 2. 配置读取链路

### 2.1 后端（FastAPI）

- 入口：`backend/app/core/config.py` 的 `Settings(BaseSettings)`
- 加载方式：`SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore")`
  - `.env` 为**相对路径**，解析基准是进程工作目录。按项目约定在 `backend/` 下启动（`uvicorn app.main:app`），即读取 `backend/.env`。
  - 真实环境变量优先级高于 `.env`。
- 实例：模块级单例 `settings = get_settings()`（`@lru_cache`），全应用共用一份。
- 数据库：`backend/app/core/database.py` 读 `settings.database_url`、`settings.db_echo`、`settings.db_ready`；Engine 延迟创建（lazy），仅首次 `get_engine()/get_db()` 才真正连接。
  - `DB_READY = settings.db_ready`，当前 **true**，因此业务接口会真实访问 MySQL。
- JWT：`backend/app/core/jwt_token.py` 用 `settings.jwt_secret` / `settings.jwt_algorithm` 签发与校验；`main.py` 启动时调用 `settings.validate_jwt_secret()`。

### 2.2 `backend/.env` 实际内容（仅变量名）

文件共 143 字节，**只有 2 个变量**：

| 变量名 | 是否已配置 | 结构（脱敏） |
|---|---|---|
| `DATABASE_URL` | 是 | scheme=`mysql+pymysql`；user=`zhiyue_app`；口令字段**已设置**（长度已知，不输出）；host=`localhost`；port=`3306`；db=`zhiyue` |
| `DB_READY` | 是 | `true` |

**未出现在 `.env` 中的变量**（因此全部走 `config.py` 默认值）：

`APP_NAME`、`APP_ENV`、`DEBUG`、`DB_ECHO`、`JWT_SECRET`、`JWT_ALGORITHM`、`ACCESS_TOKEN_EXPIRE_MINUTES`、`CORS_ORIGINS`。

### 2.3 生效值（运行时实测，密钥已屏蔽）

| 配置项 | 生效值 | 来源 |
|---|---|---|
| `app_name` | 智约 | 默认值 |
| `app_env` | `development` | 默认值 |
| `debug` | `True` | 默认值 |
| `db_echo` | `False` | 默认值 |
| `db_ready` | `True` | `.env` |
| `jwt_algorithm` | `HS256` | 默认值 |
| `access_token_expire_minutes` | `60` | 默认值 |
| `cors_origins` | `http://localhost:5173` | 默认值 |
| `jwt_secret` | **默认占位值 `change_me`（9 字节），非自定义密钥** | 默认值 |

> **重要事实（非缺陷，但需登记）**：`JWT_SECRET` 未配置，当前签发的 token 使用 `config.py` 内的默认占位值。因 `app_env=development`，`validate_jwt_secret()` 只拦生产环境，开发环境不报错。含义：
> 1. 本地可正常登录联调；
> 2. **一旦把 `APP_ENV=production` 而未设 `JWT_SECRET`，应用会直接启动失败**（这是设计上的安全防线，符合预期）；
> 3. 当前 token 不具备真实安全性，任何知道默认值的人都可伪造——仅限本地开发，不能上线。

### 2.4 `backend/.env.example`

存在（1153 字节），是**模板**，全部为占位值（如 `DATABASE_URL=...:change_me@...`、`JWT_SECRET=change_me`）。它列出 10 个变量，是「应有配置」的清单，不代表真实值。

### 2.5 其他凭据文件

| 文件 | 状态 | 用途 |
|---|---|---|
| `backend/.seed_credentials.txt` | 存在，**未被 Git 跟踪** | 本地 seed 测试账号（DEV_ 前缀）口令，供验收脚本读取；内容不外泄 |
| `backend/.env` | 存在，**未被 Git 跟踪**（`.gitignore` 含 `.env`、`.env.local`、`.env.*.local`、`.seed_credentials.txt`） | 真实本地配置 |

---

## 3. 已注册的 API 路由（运行时从 OpenAPI 导出）

`backend/app/main.py` 注册 6 个 router，均挂 `prefix="/api"`：`health`、`auth`、`users`、`venues`、`admin_users`、`venues(admin_router)`。

共 **17 条路径 / 21 个操作**：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 根信息（非 `/api`） |
| GET | `/api/health` | 健康检查（含数据库连通性） |
| POST | `/api/auth/login` | 登录签发 JWT |
| GET | `/api/users/me` | 当前用户 |
| GET | `/api/venues` | 公开场地列表 |
| GET | `/api/venues/available` | **S4-2 空档查询**（公开只读，声明在 `{venue_id}` 之前） |
| GET | `/api/venues/{venue_id}` | 公开场地详情 |
| GET | `/api/admin/users` | 管理端用户列表 |
| GET | `/api/admin/users/{user_id}` | 管理端用户详情 |
| PATCH | `/api/admin/users/{user_id}/role` | 改角色 |
| POST | `/api/admin/users/{user_id}/suspend` | 停用/启用 |
| GET | `/api/admin/venues` | 管理端场地列表 |
| POST | `/api/admin/venues` | 新建场地 |
| PUT | `/api/admin/venues/{venue_id}` | 编辑场地 |
| GET | `/api/admin/venues/{venue_id}/hours` | 查开放时间 |
| PUT | `/api/admin/venues/{venue_id}/hours` | 整体替换开放时间 |
| GET | `/api/admin/venues/{venue_id}/maintenance` | 查维护窗口 |
| POST | `/api/admin/venues/{venue_id}/maintenance` | 建维护窗口 |
| GET | `/api/admin/venues/{venue_id}/special-rules` | 查特殊规则 |
| PUT | `/api/admin/venues/{venue_id}/special-rules` | 替换特殊规则 |
| PATCH | `/api/admin/venues/{venue_id}/status` | 启用/停用场地 |

**不存在**：`/api/bookings`（任何方法）、`/api/admin/bookings/*`、`/api/credits/*`、`/api/checkin/*`。

---

## 4. 三端 baseURL 与请求封装

### 4.1 微信小程序（`mini-program/`）

| 项 | 实际值 / 实现 |
|---|---|
| baseURL | `app.js` → `globalData.apiBaseUrl = 'http://localhost:8000'`（**硬编码**，非环境变量） |
| 请求封装 | `utils/request.js`：Promise 包装 `wx.request`；`url = baseUrl + options.url`；自动注入 `Authorization: Bearer <storage 中的 zhiyue_token>`；解包 `{code,message,data}`，`code===0` 才 resolve |
| 401 处理 | 提供 `handleUnauthorized()`（清 storage + `reLaunch` 登录页），**由调用方捕获后自行调用**，封装内不自动跳转 |
| API 封装 | `api/index.js`：`login`、`getCurrentUser`、`getHealth`、`getAvailableVenues`（手拼 query 以支持 `equipment` 重复参数） |
| 现有页面 | `pages/login/index`、`pages/index/index`、`pages/availability/index`（无 tabBar） |
| AppID | `project.config.json` → `touristappid`（游客模式，真机预览/上传受限） |
| 登录方式 | 表单 `username` + `password` → `POST /api/auth/login`，**未调用 `wx.login`** |

### 4.2 管理端（`admin-web/`，Vue 3 + Vite）

| 项 | 实际值 / 实现 |
|---|---|
| baseURL | `src/utils/request.js` → `axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL \|\| '' })` |
| 环境变量 | `admin-web/.env.development` → `VITE_API_BASE_URL=http://localhost:8000`（**该文件已被 Git 跟踪**，但只含本地地址，无密钥） |
| 开发代理 | `vite.config.js` → `server.proxy['/api'] = { target: process.env.VITE_API_BASE_URL \|\| 'http://localhost:8000' }` |
| 请求封装 | axios 实例，注入 Bearer token，解包 `{code,message,data}`，401 清理 `localStorage` 并跳 `/login` |
| API 封装 | `src/api/index.js`：login / me / health / 场地 CRUD / 开放时间 / 维护 / 特殊规则 |
| 后端归属 | **与小程序同一个 FastAPI**，没有独立的后端服务或 BFF |

> 说明：`VITE_API_BASE_URL` 在**构建期**注入；`vite.config.js` 里的 `process.env.VITE_API_BASE_URL` 是 Node 侧读取，Vite 不会自动把 `.env` 注入 `process.env`，因此代理 target 实际总是回退到 `http://localhost:8000`。当前开发态两者一致，不影响运行；若将来改地址，需要同步改两处（或改用 `loadEnv`），属可优化项，非当前缺陷。

---

## 5. 三类概念澄清

| 概念 | 本项目实际情况 |
|---|---|
| **① 自研 FastAPI 后端 API** | `backend/app/api/*`，21 个操作，统一信封 `{code,message,data}`，JWT 认证，真实 MySQL。全部由本项目开发 |
| **② 小程序 / 管理端调用的 baseURL** | 两端都指向 `http://localhost:8000`，即 ①。开发期本机回环地址，尚无域名、无 HTTPS、无网关、无反向代理 |
| **③ 需额外申请密钥的第三方外部 API** | **数量为 0**。无微信开放平台 `code2session`、无地图 SDK、无短信、无支付、无对象存储、无 LLM |

因此：**当前不需要你提供任何第三方 API Key 或外部 API 地址**。唯一「地址」类配置就是本机后端 `http://localhost:8000`，唯一「密钥」类是自有 MySQL 口令与 JWT 密钥。

---

## 6. 运行时只读验证

### 6.1 服务状态

- `netstat`：`127.0.0.1:8000` **无 LISTENING**。
- 结论：**后端当前未运行**。小程序 / 管理端此刻发起请求会得到网络层失败（非业务报错）。
- 遵守「不启动重复服务」：本机无既有实例，本次**未启动任何监听端口的服务**，改用进程内 `TestClient`（不绑端口、不产生后台进程）完成验证。

### 6.2 接口验证（进程内，只读 GET）

| 请求 | 结果 |
|---|---|
| `GET /api/health` | 200，`code=0`，`data.database = {available: true, detail: "ok"}` |
| `GET /api/venues/available?date=2026-12-10&page_size=3` | 200，`code=0`，`total=98`，返回 3 条；`window.now=2026-12-09T10:40:15`，`window.latest_bookable_at=2026-12-12T10:40:15` |
| 返回字段 | `venue_id / name / location / capacity / college_id / college_name / slots / available_minutes / rule_hint`（与 S4-2 契约一致） |
| `POST /api/bookings` | **404**，`code=10004 Not Found`；OpenAPI 中不存在该路径 |

数据库连通、空档接口可用、预约创建接口未实现——三者均已实证。

### 6.3 如何自行启动（供你操作，本次未执行）

在 `backend/` 下：`.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`。前提：MySQL 服务已启动、`DB_READY=true`（已满足）。管理端 `npm run dev` 后访问 `http://localhost:5173`；小程序用微信开发者工具打开 `mini-program/`（`touristappid`，需关闭域名校验，`urlCheck:false` 已设）。

---

## 7. `POST /api/bookings` 状态

- **不存在**：无路由、无 Schema、无 Service（S4-3-0 已核验 `app/api/`、`app/services/`、`app/schemas/` 无 booking 相关文件）。
- 它正是 **S4-3 本次要开发的内容**（预约创建，含编号生成、特殊规则匹配、并发锁、审计）。
- 与之相邻但已存在的只有 `GET /api/venues/available`（S4-2 空档查询，只读），**不能**替代创建接口，也不能作为创建授权依据。

---

## 8. 配置对照表（交付项 8）

| # | 配置项 | 所在文件 | 当前是否存在 | 用途 | 是否需要你提供 |
|---|---|---|---|---|---|
| 1 | `DATABASE_URL` | `backend/.env` | **存在**（真实 MySQL，口令已设置） | 后端连接 `zhiyue` 库 | 否（已可用）。仅在换库/换机时需要 |
| 2 | `DB_READY` | `backend/.env` | 存在（`true`） | 是否启用真实数据库 | 否 |
| 3 | `APP_NAME` | 未配置 → `config.py` 默认「智约」 | 默认值生效 | 应用名 | 否 |
| 4 | `APP_ENV` | 未配置 → 默认 `development` | 默认值生效 | 环境影响 JWT 强校验、日志级别 | 否（开发期）。上线前需设 `production` |
| 5 | `DEBUG` | 未配置 → 默认 `True` | 默认值生效 | FastAPI debug | 否（上线前应为 `false`） |
| 6 | `DB_ECHO` | 未配置 → 默认 `False` | 默认值生效 | 打印 SQL | 否 |
| 7 | `JWT_SECRET` | **未配置** → 默认占位 `change_me` | **默认占位值** | JWT 签名/校验 | **建议由你提供强随机值（≥32 字节）**；开发期可暂缺，上线前必须配置 |
| 8 | `JWT_ALGORITHM` | 未配置 → 默认 `HS256` | 默认值生效 | 签名算法 | 否 |
| 9 | `ACCESS_TOKEN_EXPIRE_MINUTES` | 未配置 → 默认 `60` | 默认值生效 | token 有效期 | 否（如需调整请告知） |
| 10 | `CORS_ORIGINS` | 未配置 → 默认 `http://localhost:5173` | 默认值生效 | 管理端浏览器跨域白名单 | 否（与 Vite 5173 一致）。上线换域名时需配 |
| 11 | `VITE_API_BASE_URL` | `admin-web/.env.development`（已跟踪） | 存在 = `http://localhost:8000` | 管理端 baseURL | 否 |
| 12 | 小程序 baseURL | `mini-program/app.js` 硬编码 | 存在 = `http://localhost:8000` | 小程序请求地址 | 否（真机联调需改为局域网 IP 或域名） |
| 13 | 微信小程序 AppID | `mini-program/project.config.json` | `touristappid`（游客） | 开发者工具身份 | **可选**：如需真机预览/上传，需你提供真实 AppID |
| 14 | 第三方 API Key（地图/短信/支付/LLM 等） | 无 | **不存在，也不需要** | — | **不需要** |

---

## 9. 风险与待你确认

1. **`JWT_SECRET` 使用默认占位值**：开发期可接受，**上线前必须配置**强随机值，否则存在 token 伪造风险；且生产环境若不配置会启动失败（预期行为）。
2. **后端当前未运行**：小程序与管理端此刻直连会失败，属环境状态而非代码缺陷。
3. **小程序 baseURL 硬编码**：真机调试需改成电脑局域网 IP（`localhost` 在手机上指向手机自身），且 `touristappid` 限制预览能力。
4. **无 HTTPS / 无域名 / 无网关**：纯本机开发形态，尚未具备部署条件（不影响阶段四开发）。
5. **`admin-web/.env.development` 已入库**：内容仅为本地地址，无密钥，可接受；但若将来写入敏感值需先移出跟踪。
6. 本文与 S4-3 决策无关，**未改变任何 S4-3 设计结论**，也未推进 S4-3 编码。

---

**审计边界声明**：本轮只读。未改 `.env`、未改业务代码、未新建迁移、未写库、未提交、未推送、未启动监听服务。本文亦未记录任何密码/密钥/连接串/Token 明文。

# M1-0 基线只读核查报告

- 阶段：阶段二（用户身份与角色权限）M1-0 基线核查
- 执行日期：2026-12-07
- 执行方式：**只读**（未修改/创建/删除任何项目文件，未安装依赖，未迁移数据库，未切换分支，未 commit/merge/push）
- 核查依据（按优先级）：业务规则卡 V1.1 ＞ 需求说明书 V1.2 ＞ 项目总文档 V1.0；另对照 API_CONTRACT_V1.md、总阶段开发实施计划 V1.0、第一阶段分工说明 V1.0、阶段二实施计划 V1.0、A7 验收报告

---

## 一、结论摘要

**结论：不满足进入 M1-1 的条件，需先完成 3 项前置确认（详见第十节）。**

> **验证状态四级区分**（本报告全篇统一采用）：**已实现** / **静态检查通过** / **运行测试通过** / **尚未验证**。静态代码检查不写成运行测试通过，未实现的功能不描述为已完成。

本次只读核查发现的核心问题：

1. **【契约版本冲突】** 仓库内 `docs/API_CONTRACT_V1.md`（36 个 TC）与桌面 `Desktop/智约平台/API_CONTRACT_V1.md`（27 个 TC）不一致，**只记录差异和建议，不覆盖或删除任何版本**，需确认权威版本。
2. **【TC 编号语义冲突】** 阶段二实施计划（表格 4）把 TC-16~TC-19 重新定义为"登录/认证/角色/学院范围"，与需求说明书和 API 契约（TC-16~TC-19 = 越权/未登录/越权/跨场地）冲突。**保留 TC-16~TC-19 原始语义；阶段二新增用例暂定为 TC-37 起（待确认），不直接修改正式契约。**
3. **【契约字段缺口】** 契约 `/api/users/me` 响应未定义 `college_id`、`venue_scopes` 等数据范围字段，而阶段二实施计划要求返回"学院/授权范围所需信息"。
4. **【退出接口未定义】** 契约无 `POST /api/auth/logout`，实施计划表格 2 标注"如契约定义"需核实。
5. **【密码哈希/JWT 依赖缺失】** 后端 `password_hash` 字段可空，无密码哈希库、无 JWT 库，认证能力完全未实现（尚未验证）。

---

## 二、当前 Git 分支及工作区状态 — PASS（已核实）

| 项目 | 状态 | 结果 |
|---|---|---|
| 当前分支 | `feat/tang-booking` | PASS（未切换） |
| 远程仓库 | `https://github.com/keikei1218/zhiyue.git` | PASS |
| 最近提交 | `76eb07f` 唐子淇 `<1946657609@qq.com>` A6 数据库设计 | PASS |
| 工作区 | 含 A7 联调遗留的跨分支暂存文件 | PASS（已识别，见风险） |

**分支归属（已核实）**：

| 分支 | HEAD | 负责人 | 内容 |
|---|---|---|---|
| `feat/tang-booking`（当前） | 76eb07f | 唐子淇 | 后端基础（e61cc9b）+ A6 数据库（76eb07f） |
| `feat/liang-credit` | 8f16c99 | 梁润怡 | 前端基础（50d005a）+ A5 契约定稿（8f16c99） |
| `main` | eac136b | — | 仅 README |

**工作区未提交文件**（A7 联调遗留，均未提交/未推送）：

- 暂存区 `A`：`admin-web/`（15 文件）、`mini-program/`（16 文件）、`docs/API_CONTRACT_V1.md` —— 从 `feat/liang-credit` 临时取出，**不得提交**。
- 修改 `M`：`backend/app/main.py`（A7 修复 `ok` 导入遗漏）。
- 未跟踪 `??`：`admin-web/package-lock.json`、`backend/app/logs/`、`docs/A7_ACCEPTANCE_REPORT.md`。

> ⚠️ 注意：阶段二实施计划第 26 段明确要求——不要用 `git restore --staged docs` 一次性清理，因为 `docs/` 同时含临时 API 契约和 A7 报告，须逐文件识别。当前 `docs/` 下两个文件（`API_CONTRACT_V1.md` 为暂存、`A7_ACCEPTANCE_REPORT.md` 为未跟踪）状态不同，符合该提示。

---

## 三、后端现有功能核查结果

### 3.1 现有接口 — PASS（已核实，仅 2 个）

| 接口 | 状态 | 说明 |
|---|---|---|
| `GET /` | 已实现 | 返回应用信息（A7 已修复 `ok` 导入） |
| `GET /api/health` | 已实现 | 报告 DB 未启用（`database_not_enabled_in_phase1`） |
| 其余 28 个契约接口 | **未实现** | 属后续阶段 |

### 3.2 登录接口 — FAIL（不存在）

- `POST /api/auth/login`：**不存在**，返回 404。
- 无 `app/api/auth.py`，无任何登录处理代码。

### 3.3 用户信息接口 — FAIL（不存在）

- `GET /api/users/me`：**不存在**，返回 404。
- 无 `app/api/users.py`。

### 3.4 认证中间件 / 依赖 — FAIL（不存在）

- 无 `Depends` 认证依赖、无 `get_current_user`、无 OAuth2/JWT 校验。
- `app/core/responses.py` 仅有 `unauthorized()` / `forbidden()` 辅助函数（用于抛 `ApiError`），**未接入任何请求处理**。
- `app/core/config.py` 有 `jwt_secret`、`jwt_algorithm`、`access_token_expire_minutes` 配置项，但**无 JWT 签发/校验库**。

### 3.5 权限校验 — FAIL（不存在）

- 无角色依赖注入、无 `requires_role` / `require_permission`、无学院/场地数据范围过滤代码。

### 3.6 密码哈希 — FAIL（未实现）

- `User.password_hash` 字段**可空**（`nullable=True`），模型注释明确"后续登录模块落地"。
- `requirements.txt` 无 `bcrypt` / `passlib` / `python-jose` / `PyJWT` / `cryptography`。

### 3.7 数据模型（A6 已建立）— PASS（字段充分支撑 M1）

| 模型 | 关键字段 | M1 所需 | 结果 |
|---|---|---|---|
| `users` | `student_no`、`name`、`password_hash`、`phone`、`college_id`、`is_active` | 登录、当前用户、学院范围 | PASS |
| `user_roles` | `user_id`、`role`(STRING)、`venue_id`(可空)、唯一约束 `uq_user_role_venue` | 三角色、场地授权范围 | PASS |
| `colleges` | `id`、`name`、`code` | 学院范围 | PASS |
| `venues` | `id`、`name`、`status`、`college_id` | 场地归属学院 | PASS |

> 模型已具备 `college_id`（学院范围）和 `venue_id`（场地授权范围）字段，**数据范围所需的数据结构已就绪**。但契约 `/api/users/me` 响应未定义如何返回这些字段（见第六节缺口）。

---

## 四、前端现有功能核查结果

### 4.1 管理端（admin-web）— 已核实

| 项目 | 现状 | 结果 |
|---|---|---|
| 登录页面 | `views/login/index.vue`，表单 + Mock 跳转（`setTimeout` 后 `router.push('/')`），**不调用真实登录 API** | FAIL（真实登录未接入） |
| 请求封装 | `utils/request.js` Axios，解包信封、预留 token 注入（从 `localStorage['zhiyue_token']`） | PASS（封装就绪，但无真实接口对接） |
| API 封装 | `api/index.js` 定义 `login()`→`/api/auth/login`、`getCurrentUser()`→`/api/users/me`、`getHealth()` | PASS（路径与契约一致） |
| 用户状态管理 | `stores/user.js` Pinia，含 `token`/`userInfo`/`setToken`/`setUserInfo`/`logout`/`isLoggedIn` | PASS（骨架就绪，未接入真实登录） |
| 路由守卫 | `router/index.js` `beforeEach` 仅设置 `document.title`，**无登录态/角色校验** | FAIL（无权限守卫） |
| 菜单权限 | `MainLayout.vue` 仅"首页"一项，用户名写死"管理员（Mock）"，退出仅跳转 | FAIL（无角色菜单控制） |

### 4.2 学生端小程序（mini-program）— 已核实

| 项目 | 现状 | 结果 |
|---|---|---|
| 登录状态 | `app.js` `globalData` 仅 `apiBaseUrl`、`userInfo`，**无 token 存储** | FAIL（无登录态管理） |
| Token 管理 | `utils/request.js` 预留 token 注入注释，**未实际注入 token** | FAIL（未接入真实 token） |
| 用户信息获取 | `api/index.js` 定义 `getCurrentUser()`，但未在页面调用 | FAIL（未接入） |
| 登录页 | `pages/login/index.js` Mock 跳转，不调用真实 API | FAIL（真实登录未接入） |

---

## 五、登录、用户信息、角色权限相关接口核查结果

基于 API 契约（仓库版，A5 定稿）逐项核对：

| 接口 | 契约定义 | 后端实现 | 结果 |
|---|---|---|---|
| `POST /api/auth/login` | 定义完整（username/password → token/expires_in/user，失败 30012） | 无 | FAIL（未实现） |
| `GET /api/users/me` | 定义完整（id/student_no/name/role/credit_score/suspended_until） | 无 | FAIL（未实现） |
| `POST /api/auth/logout` | **契约未定义**（实施计划标注"如契约定义"） | 无 | BLOCKED（契约待确认） |
| 角色枚举 | `STUDENT`/`VENUE_ADMIN`/`COLLEGE_ADMIN` | 模型 STRING 枚举一致 | PASS（一致） |
| 权限矩阵 | 契约第 11 节完整定义 | 无后端校验 | FAIL（未实现） |
| 数据范围（场地/学院） | 契约权限矩阵有定义 | 模型字段具备，无校验代码 | FAIL（未实现） |

---

## 六、文档一致性核对（发现的冲突）

### 冲突 1：API 契约存在两个版本 — FAIL

- 仓库 `docs/API_CONTRACT_V1.md`：36 个 TC（A5 两轮修订定稿）。
- 桌面 `Desktop/智约平台/API_CONTRACT_V1.md`：27 个 TC（更早版本）。
- 差异：仓库版新增 TC-28~TC-36（签到窗口、QR 校验、附件上传、错误码 30012~30015 等）。
- **处理**：需确认以仓库版（A5 定稿）为权威，并同步桌面版，或明确标注差异。

### 冲突 2：TC-16~TC-19 语义不一致 — FAIL（必须澄清）

| TC | 需求说明书 V1.2（作业一） | API 契约（仓库版） | 阶段二实施计划（表格4） |
|---|---|---|---|
| TC-16 | 学生A请求学生B预约详情 → 403 | 学生访问他人预约详情 → 403 | **登录与身份**（有效登录/错误凭据） |
| TC-17 | 未登录请求预约列表 → 401 | 未登录访问预约列表 → 401 | **认证边界**（无token/token过期） |
| TC-18 | 学生调用场地管理员审批接口 → 403 | 学生调用审批接口 → 403 | **角色权限**（学生访问管理接口） |
| TC-19 | 场地管理员请求场地B → 403/空范围 | 场地管理员跨场地 → 403/空范围 | **学院范围**（学院管理员跨学院） |

- 需求说明书与 API 契约 **TC-16~TC-19 完全一致**。
- 阶段二实施计划把 TC-16~TC-19 **重新定义为登录/认证/角色/学院范围**，与前者**冲突**。
- 实施计划第 56 段自己也提示："第一阶段分工文档将 TC-16 至 TC-19 指向登录、角色识别和越权测试；具体用例名称与 API_CONTRACT_V1.md 的 TC 描述须在 M1-0 逐条对照，不得在编号不一致时擅自改写原 TC。"
- **处理（待确认）**：
  - **保留 TC-16~TC-19 的原始语义**（越权 / 未登录 / 越权 / 跨场地），**不得擅自改写**。
  - 阶段二新增的"登录 / 认证 / 角色 / 学院范围"测试用例，**暂定为 TC-37 起**（标记为**待确认**）。
  - **不得直接修改正式 API 契约**，新增编号仅在阶段二文档范围内暂用，待双方确认后再决定是否回写契约。

### 冲突 3：`/api/users/me` 响应字段缺口 — BLOCKED

- 契约 `/api/users/me` 响应仅 `id/student_no/name/role/credit_score/suspended_until`。
- 阶段二实施计划要求返回"用户基础信息、角色、**学院/授权范围所需信息**"。
- 数据模型已具备 `college_id`、`venue_id`，但契约响应未定义这些字段。
- **处理**：需在 M1-1 设计时补充契约字段（如 `college_id`、`venue_scopes`），并同步契约。

### 冲突 4：退出接口未冻结 — BLOCKED

- 契约无 `POST /api/auth/logout`，实施计划表格 2 标注"如契约定义"。
- 需确认：是否采用无状态 JWT（退出仅清客户端 token，无服务端撤销），还是需服务端撤销机制。实施计划明确"若采用无状态 JWT，说明服务端是否维护撤销机制，不得虚称服务端已失效"。

### 冲突 5：规则优先级已明确 — PASS（无冲突）

- 总阶段计划第 8 行：业务规则卡 V1.1 ＞ 需求说明书 V1.2 ＞ 项目总文档 V1.0。
- 六项业务参数（粒度 30 分钟、最长 2 小时、紧邻、72 小时窗口、20 分钟释放、积分停权）在业务规则卡、需求说明书、契约中**一致**，无冲突。

---

## 七、A7 遗留问题处理情况

| 编号 | A7 遗留项 | 当前状态 | 结果 |
|---|---|---|---|
| B1 | 登录接口 404 | **未处理**，仍是 404（M1 核心任务） | BLOCKED（待 M1-1/M1-2） |
| B2 | 当前用户接口 404 | **未处理**，仍是 404（M1 核心任务） | BLOCKED（待 M1-1/M1-2） |
| B3 | MySQL 8 未部署 | **未处理**（阶段一 A6/A7 遗留门槛） | BLOCKED（待部署） |
| B4 | 无三类角色 seed | **未处理**（依赖 DB） | BLOCKED（待 M1-6） |
| — | 小程序编译未测试 | **未处理**（A7 遗留） | BLOCKED（待人工编译） |
| — | A7 报告第二项 NOT TESTED 未展开 | **具体测试项目待核实**：回查工作区日志（仅记录至 A6）与 MEMORY.md，均无 A7 第二项 NOT TESTED 的原始测试清单，无法确认其确切测试范围 | FAIL（待核实，不得认定为"三角色权限矩阵实测"） |

---

## 八、数据库及测试账号准备情况

| 项目 | 现状 | 结果 |
|---|---|---|
| MySQL 8 | **未安装**（`DB_READY=false`） | BLOCKED |
| 建库脚本 | `scripts/init_db.sql` 已就绪（建库+建用户+授权） | PASS（脚本已备） |
| 迁移 | `alembic/versions/0001_initial.py` 已就绪（14 表） | PASS（迁移已备） |
| Seed 脚本 | **无**（无三类角色测试账号数据脚本） | FAIL（待 M1-6） |
| 测试账号 | **无**（STUDENT/VENUE_ADMIN/COLLEGE_ADMIN 三类账号均无） | FAIL（待 M1-6） |

> 健康检查实测：`/api/health` 返回 `database.available: false`，`detail: "database_not_enabled_in_phase1"`，如实报告未连接，未用 SQLite/Mock 冒充。

---

## 九、与 M1-1 至 M1-7 的任务对应关系及差距

| 任务 | 负责人 | 现状 | 差距 |
|---|---|---|---|
| M1-0 基线核对 | 梁主责/唐复核 | **本次执行中** | — |
| M1-1 认证设计 | 梁主责/唐确认 | 未开始 | 需先解决契约冲突（第六节 1/2/3/4） |
| M1-2 后端认证实现 | 梁/唐协商 | 未开始 | 无 JWT/密码哈希库；无 auth 接口 |
| M1-3 角色与数据范围 | 梁主责/唐确认 | 未开始 | 无权限依赖/范围过滤；模型字段已备 |
| M1-4 前端登录态 | 梁主责 | 未开始 | 前端全是 Mock，需移除 Mock 接真实 API |
| M1-5 菜单/路由权限 | 梁主责 | 未开始 | 路由守卫无角色校验；菜单无角色控制 |
| M1-6 Seed 与集成测试 | 梁主责/唐复核 | 未开始 | 无 seed 脚本；依赖 MySQL 部署 |
| M1-7 独立 Review 与验收 | 唐评审/梁修复 | 未开始 | — |

---

## 十、是否满足进入 M1-1 的条件

**结论：不满足。** 需先完成以下 3 项前置确认（均为文档/契约问题，不涉及代码）：

1. **确认 API 契约权威版本**：仓库版（36 TC，A5 定稿）vs 桌面版（27 TC，旧版），需确认以仓库版为准。**只记录差异和建议，不擅自覆盖或删除任何版本。**
2. **澄清 TC-16~TC-19 编号冲突**：**保留 TC-16~TC-19 原始语义**；阶段二新增"登录/认证/角色/学院范围"测试用例**暂定为 TC-37 起（待确认）**，不直接修改正式契约。
3. **补充契约字段缺口**：确认 `/api/users/me` 响应是否需新增 `college_id`/`venue_scopes` 等数据范围字段，以及 `POST /api/auth/logout` 是否纳入契约。

---

## 十一、已具备的开发条件（PASS 汇总）

> **验证状态四级区分**（本报告全篇统一采用，不得混淆）：
> - **已实现**：代码已存在且能正常运行；
> - **静态检查通过**：仅通过语法/结构/一致性等静态手段核对，未实际运行；
> - **运行测试通过**：已实际启动并验证结果（如 pytest 通过、接口返回正确）；
> - **尚未验证**：代码或条件尚不具备，未做任何验证。

1. 数据模型（A6）已建立，`users`/`user_roles`/`colleges`/`venues` 字段充分支撑 M1（含 `college_id`、`venue_id`、`password_hash`、`is_active`）。——**静态检查通过**（模型与迁移字段一致，未在真实 MySQL 运行验证）
2. 统一响应信封 `{code, message, data}` 已在后端 `responses.py` 和前端请求封装落地，一致。——**运行测试通过**（A7 实测 `/api/health` 返回 code:0）
3. 错误码体系（系统层 0/1xxxx/2xxxx/9xxxx + 业务层 3xxxx）已在 `codes.py` 与契约对齐。——**静态检查通过**（逐项比对一致）
4. 前端骨架（管理端 Vue3 + 小程序）已建立，登录页、请求封装、Pinia store 骨架就绪。——**静态检查通过**（Vite 编译无错；小程序 node --check 语法通过，IDE 真实编译尚未验证）
5. 后端可启动，`pytest` 2 用例通过。——**运行测试通过**（A7 实测）
6. 建库脚本、Alembic 初始迁移（14 表）已就绪。——**静态检查通过**（未在真实 MySQL 执行）
7. JWT 配置项（`jwt_secret`/`jwt_algorithm`/`access_token_expire_minutes`）已在 `config.py` 预留。——**静态检查通过**（仅配置项存在，无 JWT 库可运行）

## 十二、尚未具备的开发条件（BLOCKED/FAIL 汇总）

1. **BLOCKED**：MySQL 8 未部署，seed/迁移/持久化/端到端认证无法验收。
2. **FAIL（尚未验证）**：无登录接口、无用户信息接口、无认证中间件、无权限校验代码。
3. **FAIL（尚未验证）**：无密码哈希库、无 JWT 库（`requirements.txt` 未声明）。
4. **FAIL（尚未验证）**：无三类角色 seed 脚本和测试账号。
5. **FAIL（尚未验证）**：前端登录全是 Mock，路由守卫无角色校验，菜单无权限控制。
6. **BLOCKED（尚未验证）**：小程序未登录开发者工具，IDE 真实编译未验证。

## 十三、发现的问题及风险

| # | 问题/风险 | 影响 | 建议 |
|---|---|---|---|
| 1 | 契约双版本不一致（36 vs 27 TC） | 前后端对契约理解偏差 | 只记录差异，确认权威版本；不覆盖/删除任何版本 |
| 2 | TC-16~TC-19 编号语义冲突 | 测试用例编号混乱，验收标准不清 | 保留原语义，新增用例暂定 TC-37 起（待确认） |
| 3 | `/api/users/me` 缺数据范围字段 | 无法满足"返回学院/授权范围"要求 | M1-1 补充契约字段 |
| 4 | 退出接口未冻结 | JWT 撤销语义不明 | 确认无状态 JWT 方案 |
| 5 | `password_hash` 可空 + 无哈希库 | 无法安全存储密码 | M1-2 选型并补齐依赖 |
| 6 | Mock 登录残留 | 演示误当真实认证 | 保留显式开关，验收时关闭并抓网络证据 |
| 7 | 仅前端权限控制风险 | 直接调 API 可越权 | 后端依赖 + 范围过滤 + 自动化测试 |
| 8 | 单机单 WorkBuddy 误操作分支 | 污染另一成员贡献记录 | 每轮核对分支/作者/暂存区 |
| 9 | A7 联调跨分支文件仍在暂存区 | 误提交风险 | 逐文件识别后清理（需人工确认） |

---

## 十四、本次执行范围确认

本次仅完成 M1-0 只读核查，**未执行任何修改操作**：

- ✅ 未修改/创建/删除任何项目文件（仅生成本报告）。
- ✅ 未安装/升级任何依赖。
- ✅ 未修改数据库结构或执行迁移。
- ✅ 未修改 API 接口或业务规则。
- ✅ 未切换 Git 分支。
- ✅ 未执行 commit/merge/push。
- ✅ 未清理/覆盖/恢复跨分支文件。
- ✅ 未擅自修复发现的问题（仅记录）。

**状态：M1-0 完成，等待人工审核，未进入 M1-1。**

# A7 阶段验收报告 — 三端联调

- 验收阶段：A7（三端联调 / 联调验证）
- 执行日期：2026-12-07
- 执行分支：`feat/tang-booking`（未切换）
- 联调方式：临时从 `feat/liang-credit` 取出 `admin-web/`、`mini-program/`、`docs/API_CONTRACT_V1.md`，**仅联调、不合并、不提交、不推送**
- 结论：**部分通过，存在 BLOCKED 项（登录 / 权限 / 数据库），等待人工复核**

---

## 一、总体结论

| 分类 | 数量 |
|---|---|
| PASS | 6 |
| FAIL | 0 |
| BLOCKED | 4 |
| NOT TESTED | 2 |

三端（后端 FastAPI / 管理端 Vue / 学生端小程序）代码均可正常启动与加载，前后端通信打通，统一响应信封、错误码、CORS 与 API 契约一致。**登录与三角色权限、数据库真实连接、测试数据均因对应模块尚未实现或依赖未部署而 BLOCKED**，符合预期（属 A8 / M1 待办）。

---

## 二、逐项验证结果

### 1. 临时整理三端联调工作区 — PASS

- 执行前检查：`admin-web/`、`mini-program/`、`docs/` 在工作区均不存在，无冲突、无覆盖。
- 通过 `git checkout feat/liang-credit -- admin-web/ mini-program/ docs/` 取出 33 个文件（admin-web 15、mini-program 16、docs 2）。
- 当前分支仍为 `feat/tang-booking`，未切换；这些文件处于暂存区，**未提交、未推送**，不改变两名成员原有 Git 贡献记录。

### 2. 安装后端依赖 — PASS

- 在 `backend/` 下创建 `.venv`（Python 3.13.14，符合项目 Python 3.13 要求）。
- `pip install -r requirements.txt` 成功，11 个依赖全部安装（fastapi / uvicorn / SQLAlchemy / alembic / pydantic / pydantic-settings / PyMySQL / python-dotenv / APScheduler / pytest / httpx）。
- `.venv` 已在 `.gitignore` 中，不会提交。

### 3. 安装管理端 npm 依赖 — PASS

- `admin-web` 无 `package-lock.json`，按授权使用 `npm install`（非 `npm ci`）。
- 成功安装 85 个包。npm audit 提示 3 个漏洞（2 moderate、1 high），未执行 `npm audit fix --force`（避免擅自升级依赖）。

### 4. 启动 FastAPI 并测试健康检查 — PASS（含 1 处修复）

- 后端启动成功，实测结果：

| 接口 | 结果 | 说明 |
|---|---|---|
| `GET /` | PASS | 返回 `{code:0, ...}`，含 docs/health 信息 |
| `GET /api/health` | PASS | `code:0`，`database.available:false`，`detail:"database_not_enabled_in_phase1"`（符合 `DB_READY=false` 预期） |
| `GET /docs` | PASS | HTTP 200 |
| `POST /api/auth/login` | BLOCKED | 404（接口未实现） |
| `GET /api/users/me` | BLOCKED | 404（接口未实现） |

- **发现的 Bug（已修复）**：`app/main.py` 的 `root()` 使用了 `ok()` 但 import 遗漏，导致根路径 `/` 抛 `NameError: name 'ok' is not defined`。已补全 `from app.core.responses import ... ok`。修复后根路径正常返回，且 `pytest` 的 `test_root_ok` 由失败转为通过。
- 后端测试：`pytest -q` → `2 passed`（`test_root_ok`、`test_health_ok_without_database`）。

### 5. 启动 Vue 管理端检查页面 — PASS

- `npm run dev` 启动 Vite dev server（`http://localhost:5173/`）。
- 首页 HTML 正常（title「智约 · 管理后台」），`/login` 路由正常。
- 所有模块（`main.js`、`App.vue`、`views/login/index.vue`、`router/index.js`）经 Vite 编译均返回 200，无语法/导入错误；vue / vue-router / pinia / element-plus 依赖正确解析。
- 登录页结构完整（账号/密码输入 + 登录按钮），明确标注「Mock 演示，暂不接入真实认证」，登录逻辑为前端演示跳转，**未冒充真实认证**。

### 6. 微信开发者工具编译学生端 — NOT TESTED（部分 PASS）

- **静态结构 + 语法检查：PASS**。全部 5 个 JS 文件通过 `node --check`，全部 5 个 JSON 文件格式正确；`app.json` 声明的 2 个页面文件齐全。
- **IDE 真实编译：NOT TESTED**。开发者工具未登录（`islogin` 返回 `false`），项目使用 `touristappid`（游客模式）；`open` 命令已成功加载项目（说明 `project.config.json` 有效），但 `preview` / `auto` 因未登录 + IDE HTTP 服务端口通信不稳定无法自动触发真实编译。属环境限制，非代码问题。

### 7. 验证前后端通信 — PASS

- **CORS**：后端返回 `access-control-allow-origin: http://localhost:5173`、`access-control-allow-credentials: true`，与 `config.py` 的 `cors_origins` 一致。
- **Vite 代理**：`http://localhost:5173/api/health` 成功转发到后端并返回 `code:0`，前后端通信打通。
- **统一响应信封**：后端所有响应（含 404）均返回 `{code, message, data}`，`code===0` 成功；前端 Axios / wx.request 封装均正确按 `code===0` 解包 `data`，与契约 1.1 一致。
- **错误码一致**：后端 `codes.py` 系统层错误码（0/10001/10002/10004/10005/10500/20001/20003/20401/20402/90000）与契约第 12 节完全一致；业务层错误码（30001~30015）已在契约定义，待业务模块实现。

### 8. 契约与现有后端一致性 — 见「三、BLOCKED 项」

契约（`docs/API_CONTRACT_V1.md`）定义了 30 个接口，后端当前仅实现 `GET /`、`GET /api/health`。其余接口（登录、用户、场地、预约、签到、信用、申诉、管理端等）均未实现，属后续阶段（A8 / M1）产出。

---

## 三、BLOCKED 项（4 项，全部记入 M1 待办）

| # | 阻塞项 | 现状 | 处置 |
|---|---|---|---|
| B1 | **登录接口未实现** | `POST /api/auth/login` 返回 404；管理端/小程序登录逻辑为前端 Mock 演示跳转 | 记入 M1 待办，A7 不使用 Mock 冒充真实认证 |
| B2 | **当前用户接口未实现** | `GET /api/users/me` 返回 404 | 记入 M1 待办 |
| B3 | **数据库未部署** | MySQL 8 未安装，`DB_READY=false`，健康检查如实报告 `database_not_enabled_in_phase1`，未改用 SQLite、未 Mock | 12-13 预留部署 MySQL 8，随后执行 `init_db.sql` + `alembic upgrade head` |
| B4 | **三种角色测试数据缺失** | 无 seed/测试数据脚本，`STUDENT` / `VENUE_ADMIN` / `COLLEGE_ADMIN` 三类角色无真实数据可测权限 | 记入 M1 待办，需 seed 脚本生成 |

### 未实现接口（契约 30 个中，后端已实现 2 个，未实现 28 个）

未实现接口清单（非本次验收范围，属后续阶段）：
- 2.1 登录 `POST /api/auth/login`、2.2 当前用户 `GET /api/users/me`
- 3.x 场地（列表/详情/空闲时段）
- 4.x 预约（创建/查询/取消）
- 5.x 预约审批（待审批列表/审批操作）
- 6.x 签到（扫码签到/提前结束）
- 7.x 信用分（查询/变动记录）
- 8.x 爽约与申诉（爽约名单/提交申诉/附件上传/审核申诉）
- 9.x 管理端（场地/用户角色/预约管理）
- 10.x 利用率统计与操作日志

---

## 四、NOT TESTED 项（2 项）

| # | 项目 | 原因 |
|---|---|---|
| N1 | 微信小程序 IDE 真实编译 | 开发者工具未登录 + 游客模式，CLI 无法自动触发编译（静态结构/语法已 PASS） |
| N2 | 具体测试项目待核实 | A7 执行时未保留针对该项的原始测试清单，无法确认其确切测试范围（不得认定为"三角色权限矩阵实测"） |

---

## 五、遗留问题与风险

1. **`main.py` 的 `ok` 导入遗漏**（已修复）——建议在后续阶段补充 lint / import 检查，避免同类低级错误。
2. npm 依赖存在 3 个已知漏洞（2 moderate、1 high），建议 M1 阶段评估是否升级（需人工确认，不擅自升级）。
3. 微信开发者工具未登录，导致小程序无法走完整 IDE 编译链路；建议在有人工环境时手动打开确认一次编译。
4. 联调用的跨分支文件（`admin-web/`、`mini-program/`、`docs/`）仍在工作区暂存区，**请勿提交/推送**；联调结束后可通过 `git restore --staged` 清理（需人工确认后执行）。

---

## 六、下一步（M1 待办，不自动进入）

- [ ] M1-1：实现登录接口 `POST /api/auth/login`（JWT 颁发）
- [ ] M1-2：实现当前用户接口 `GET /api/users/me`
- [ ] M1-3：部署 MySQL 8，执行 `init_db.sql` + `alembic upgrade head`，`DB_READY=true`
- [ ] M1-4：编写 seed 脚本生成 `STUDENT` / `VENUE_ADMIN` / `COLLEGE_ADMIN` 三类角色测试数据
- [ ] M1-5：实现三角色权限校验（依赖注入 / 中间件），对齐契约第 11 节权限矩阵

**状态：等待人工复核，不自动进入 M1。**

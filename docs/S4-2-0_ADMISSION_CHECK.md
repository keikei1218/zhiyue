# 智约平台阶段四 S4-2-0 准入检查报告

> 执行日期：2026-12-09（GMT+8）
> 范围：**仅 S4-2-0 准入检查**（全部只读）；未重复执行 S4-0，未进入 S4-2-1～S4-2-4，未进入 S4-3。
> **结论：准入未通过（BLOCKED）。** 存在两个相互独立的阻塞项：
> 1. 真实 MySQL 不可连接（`pymysql 2003 / WinError 10061`）；
> 2. S4-2 专属接口决策尚未取得项目负责人正式认可（未签字、未冻结）。
>
> 本轮只产出：本报告 + `docs/S4-1_OPEN_DECISIONS.md` 附录「S4-2 专属接口决策记录」。**没有任何实现、迁移、测试或提交被标记为完成。**

---

## 1. 结论速览

| # | 准入检查项 | 结果 | 关键事实 |
|---|---|---|---|
| 1 | `main` / HEAD / `origin/main` / git status | **PASS** | 三者同为 `58d71ee…`；已跟踪文件零修改 |
| 2 | 其他成员未提交修改 | **本机 PASS / 跨机 UNKNOWN** | 本机工作区仅有 7 个未跟踪文档；Git 无法获知其他成员机器上的本地修改 |
| 3 | 保护历史文件 | **PASS** | 两份文件均存在且未被删除/覆盖 |
| 4 | MySQL 连通性与目标库确认 | **FAIL（阻塞）** | `127.0.0.1:3306` 拒绝连接；`SELECT VERSION()`、`alembic current`、表结构均无法执行 |
| 5 | 微信开发者工具 / touristappid / 本地 API 地址 | **PARTIAL** | 工具已安装但未运行、未编译验证；`touristappid` 限制存在；运行验证 **NOT TESTED** |
| 6 | S4-2 接口决策正式认可 | **PENDING（阻塞）** | 方案已登记，未签字、未冻结 |

---

## 2. Git 与工作区（只读）

| 项目 | 实测值 |
|---|---|
| 当前分支 | `main`（唯一长期分支），追踪 `origin/main` |
| HEAD | `58d71ee3737ee6462ee8e10abd20e2b86b45175d` |
| `origin/main`（本地远程引用） | `58d71ee3737ee6462ee8e10abd20e2b86b45175d` |
| `git ls-remote origin refs/heads/main`（已清空代理环境变量，退出码 0） | `58d71ee3737ee6462ee8e10abd20e2b86b45175d` |
| 远程地址 | `https://github.com/keikei1218/zhiyue.git` |
| 已跟踪文件改动 | `git diff --stat` 为空 |
| 最近提交 | `58d71ee` / `da1a525` / `eef75e4` / `d590641` / `fb2799e` |

本机未跟踪文件（7 个，均未被本轮改动，除注明者外）：

```
docs/A7_ACCEPTANCE_REPORT.md            （保护文件）
docs/M1-0_BASELINE_REVIEW.md           （保护文件）
docs/S4-1_API_CONTRACT_V2_DRAFT.md
docs/S4-1_BOOKING_MODEL_FREEZE.md
docs/S4-1_OPEN_DECISIONS.md             （本轮追加附录）
docs/S4-1_ROLES_AND_INTEGRATION.md
docs/S4-1_STATE_MACHINE_AND_RULE_MATCHING.md
```

说明：本机没有任何已跟踪文件的本地修改，也没有他人代码被覆盖的迹象。**但 Git 只能反映本机工作区，无法判断其他成员机器上的未提交修改**，需人工协调确认；本轮未执行 `fetch` / `pull` / `merge` / `commit` / `push`。

### 保护文件核验

| 文件 | 状态 | 大小 |
|---|---|---|
| `docs/A7_ACCEPTANCE_REPORT.md` | 存在、未删除、未覆盖 | 8497 bytes |
| `docs/M1-0_BASELINE_REVIEW.md` | 存在、未删除、未覆盖 | 19298 bytes |

---

## 3. MySQL 服务与目标数据库（只读检查，未修改任何数据）

### 3.1 实测结果

| 检查 | 结果 |
|---|---|
| `socket.connect_ex(("127.0.0.1", 3306))` | `10061`（WSAECONNREFUSED，无监听） |
| `netstat -an \| grep 3306` | 无输出，无 3306 监听 |
| 项目虚拟环境 `pymysql` 只读连接 | `OperationalError: (2003, "Can't connect to MySQL server on 'localhost' ([WinError 10061] 由于目标计算机积极拒绝，无法连接。)")` |
| `SELECT VERSION()` | **无法执行**（连接失败） |
| `SELECT DATABASE()` / `SHOW TABLES` / `SHOW CREATE TABLE bookings` | **无法执行**（连接失败） |
| `alembic current` | 退出码 `1`，同一 `sqlalchemy.exc.OperationalError (pymysql 2003 / WinError 10061)` |
| `sc query MySQL` | 被沙箱安全策略（程序黑名单 `sc.exe`）阻止；**未重试、未绕过** |

虚拟环境依赖就绪：`backend/.venv/Scripts/python.exe` 中 `pymysql / sqlalchemy / alembic / fastapi` 均可用。因此本次失败**纯属数据库服务不可达，不是代码或依赖缺陷**。

### 3.2 目标库性质判定

| 依据 | 内容 |
|---|---|
| `backend/.env`（已脱敏，仅列 host/port/db） | `DATABASE_URL` → `host=localhost`, `port=3306`, `db=zhiyue`, `driver=mysql+pymysql`；`DB_READY=true` |
| `docs/DEVELOPMENT_GUIDE.md:15-19` | 本机实测 **MySQL 26.10.0**、库名 `zhiyue`、字符集 `utf8mb4`；集成测试直连真实 MySQL，不使用 SQLite |
| 同文档 `:81-82, :120-128` | `zhiyue` 为本机开发库，seed 写入 `DEVADMINA` 等开发账号 |

**判定**：从配置与文档层面可判定目标为**本机开发测试库 `zhiyue`**，而非生产库；但**因 MySQL 不可连接，本轮无法在线核验 `alembic_version`、实际表结构、记录数与数据量**，故不能视为「已确认的目标数据库」。按指令要求：**不执行数据库迁移、不修改数据库、不执行备份/回滚、不创建任何真实 MySQL 测试结果**。

### 3.3 启动服务所需环境信息（本轮未启动服务）

| 项目 | 值 |
|---|---|
| Windows 服务名（注册表） | `MySQL2610`（`Start=2` 自动启动，但当前无监听） |
| mysqld | `C:\Program Files\MySQL\MySQL Server 26.10\bin\mysqld.exe` |
| 配置文件 | `D:\Mysql\my.ini` |
| 端口 / 库 | `3306` / `zhiyue` |
| 应用 Python | `C:/Users/keikei/WorkBuddy/2026-12-06-16-35-36/zhiyue/backend/.venv/Scripts/python.exe` |

服务恢复后建议的只读复核顺序（本轮**未执行**）：端口连通 → `SELECT VERSION()` → `SELECT DATABASE()` → `SHOW TABLES` → `SHOW CREATE TABLE bookings` → `alembic current` → 确认 `alembic_version` 与 `bookings` 记录数，再讨论备份与 `0004` 迁移。

---

## 4. 微信开发者工具与小程序环境（只读）

| 检查 | 结果 |
|---|---|
| 安装 | 注册表存在 `微信开发者工具 1.06.2504030` |
| 可执行文件 | `D:\微信web开发者工具\微信开发者工具.exe`（`DisplayIcon`；`InstallLocation` 为空，常见 C 盘路径均不存在） |
| 进程 | `NO_DEVTOOL_PROCESS`，工具当前未运行 |
| AppID | `mini-program/project.config.json` → `"appid": "touristappid"`，`urlCheck: false`，`libVersion: 3.5.0` |
| touristappid 限制 | 游客模式，无真实 AppID；真机预览 / 上传 / 需要 AppID 的能力受限。**本轮未在工具内验证实际限制，不得写成「已确认可用」或「真机联调通过」** |
| 本地 API 地址 | `mini-program/app.js` → `apiBaseUrl: 'http://localhost:8000'`；后端即使启动，当前也因 MySQL 不可连接无法提供数据 |
| 可复用封装 | `mini-program/utils/request.js`（统一 `code/message/data` 信封、`zhiyue_token` 注入、`handleUnauthorized` 401 处理）、`mini-program/api/index.js`（`login` / `getCurrentUser` / `getHealth`）均存在，**无需另建 request 工具** |
| 现有页面 | `mini-program/app.json` 仅 `pages/login/index`、`pages/index/index`；尚无空档查询页面 |
| 运行验证 | **NOT TESTED**（未打开工具、未编译、未真机联调） |

---

## 5. 只读代码核对（为后续实现准备，本轮未改任何业务代码）

| 事实 | 位置 | 对 S4-2 的意义 |
|---|---|---|
| `@router.get("/venues")` 在 `:168`，`@router.get("/venues/{venue_id}")` 在 `:190` 且 `venue_id: int` | `backend/app/api/venues.py` | 新增 `/venues/available` 必须插在 `:190` **之前**，否则 FastAPI 会把 `available` 当 `venue_id` 返回 422 |
| `WINDOW_EXCEEDED = 30005`「超出 72 小时提前预约窗口」 | `backend/app/core/codes.py:44,68` | D-3 的错误码已存在，无需新增码 |
| `_ACTIVE_BOOKING_STATUSES = ("PENDING_APPROVAL","PENDING_CHECKIN","CHECKED_IN")` | `backend/app/api/venues.py:70` | 与本次指令要求剔除的占用状态一致 |
| 已有 `ix_bookings_venue_time (venue_id, start_at, end_at)`、`ix_bookings_status` | `backend/alembic/versions/0001_initial.py:160-161` | 供 `ix_bookings_status_venue_start` 是否新增的执行计划分析使用（**本轮未做设计、未创建索引**） |
| `ix_bookings_status_venue_start` | 全仓库未检索到 | 尚不存在 |
| `alembic/versions/` | 仅 `0001_initial.py`、`0002_venue_fields.py`、`0003_venue_special_rules.py` | **未创建 `0004_booking_special_fields.py`** |
| `start_time` / `end_time` 仍列为可选参数 | `docs/S4-1_API_CONTRACT_V2_DRAFT.md:42-43` | 与本次「第一版不实现」不一致，正式认可后需同步修订草案（本轮未改草案） |

---

## 6. 停止点矩阵

| 步骤 | 状态 | 停止原因 |
|---|---|---|
| S4-2-1 创建并执行 `0004` 迁移、真实 MySQL 表结构核验、downgrade 验证 | **STOPPED** | MySQL 不可连接；目标库无法在线确认与备份；`alembic current` 失败。未创建迁移文件、未执行 upgrade/downgrade、未写库 |
| S4-2-2 后端 `GET /api/venues/available` 实现 | **STOPPED** | D-3 / D-4 / D-6 / D-7 / S4-2-R1 未获正式认可；且后端联调依赖数据库 |
| S4-2-3 小程序筛选与结果展示（责任人：梁润怡） | **STOPPED / NOT TESTED** | 决策未认可、责任人非本轮执行者、微信开发者工具未运行验证 |
| S4-2-4 A4-01～A4-04 及补充用例、100 场地/10000 预约性能数据、SQL 查询计划 | **STOPPED** | 依赖上述接口与真实 MySQL；**未产出任何 PASS / P95 / 执行计划数据**，不得把小数据量或模拟结果写成 NFR-P02 通过 |
| 交付物 1～11（除本报告与决策记录） | **未产出** | 未迁移、未实现、未测试、未提交，不得虚报完成 |

---

## 7. 需负责人 / 成员确认的事项

1. **恢复 MySQL**：启动 `MySQL2610` 并确认 `127.0.0.1:3306` 可连；确认 `zhiyue` 即本次迁移的目标开发测试库；确认备份方式与备份存放路径（迁移前必需）。
2. **正式认可 S4-2 接口决策**：D-3、D-4、D-6、D-7 及新增的「第一版不实现 `start_time` / `end_time`」是否已获项目负责人签字认可；确认人与日期由实际签字人提供，**禁止代签**。认可后需同步修订《API_CONTRACT_V2 草案》§2 与 §2.5，并在《双人职责与联调约定》§9 追加签署行。
3. **Q8 北京时间工具函数位置**：空档计算强依赖北京时间口径，Q8 目前仅口径统一、落地位置待定，建议在 S4-2-2 开工前确认。
4. **小程序环境**：是否接受 `touristappid` 下的降级验收口径；是否能提供真实 AppID 与可用的微信开发者工具运行环境。
5. **协作确认**：其他成员机器上是否存在尚未提交、会与本阶段冲突的修改（Git 无法跨机判断）。
6. S4-1 其余待签字事项（Q3 / Q5 / Q6 / Q7 / Q9 / Q11、D-1 / D-2 / D-5 / D-8 / D-9 / D-10、规则配置 fail-closed）状态**保持不变**，本轮未擅自改为已批准。

---

## 8. 合规声明

- 未删除、未覆盖两份保护文件；未修改任何已跟踪的业务代码；未创建 `0004` 迁移文件。
- 未执行任何数据库迁移、备份、写入、`upgrade` / `downgrade`；未伪造任何真实 MySQL 测试结果。
- 未声称微信开发者工具编译、真机联调或小程序运行验证通过（记为 NOT TESTED）。
- 未代签、未把待确认事项写成已批准 / 已冻结；S4-1 五份草案其余内容未改动。
- 未使用 `git add -A`、rebase、amend、force push；**本轮无 commit、无 push**；未覆盖他人修改。
- 未提前开发 S4-3 预约创建功能；未重复执行 S4-0。

**当时状态：停在 S4-2-0 准入检查之后，等待上述阻塞项解除再按 S4-2-1 → S4-2-2 → S4-2-3 → S4-2-4 依次推进。**

---

## 复核补记（2026-12-09 10:00，阻塞解除后重新执行只读核验）

用户告知「MySQL 已解决，接口决策先不管，等开发完 S4-2 再说」。本轮**重新实测**（未沿用上次结论）：

| 项目 | 复核结果 |
|---|---|
| `socket.connect_ex(127.0.0.1:3306)` | `0`（已监听） |
| `SELECT VERSION()` | `26.10.0` |
| `SELECT DATABASE()` / `CURRENT_USER()` | `zhiyue` / `zhiyue_app@localhost` |
| `@@transaction_isolation` | `REPEATABLE-READ` |
| `alembic current` | `0003_venue_special_rules (head)` |
| `bookings` | 15 列、0 行、`ck_bookings_status` 七状态（无 EXPIRED） |
| seed 账号 | `DEV2024001` / `DEV2024002` / `DEVADMINA` / `DEVVENUEA`；场地 `DEV场地A/B` |
| 结论 | 目标为本机**开发测试库** `zhiyue`（与 `DEVELOPMENT_GUIDE.md` 一致），非生产环境；已备份后允许执行 0004 迁移 |

接口决策：按用户指示「先不管，等开发完 S4-2 再说」——**实现按启动指令给出的 D-3 / D-4 / D-6 / D-7 与「第一版不实现 start_time/end_time」口径推进，但 `docs/S4-1_OPEN_DECISIONS.md` 附录中的决策状态仍为「待项目负责人正式认可；未签字、未冻结」，本阶段不代签、不改成已批准**。正式认可留待 S4-2 开发完成后由负责人处理。

因此 S4-2-1 → S4-2-2 → S4-2-3 → S4-2-4 已依次执行，逐项结果见 `docs/S4-2_ACCEPTANCE_REPORT.md`。本报告上文「准入未通过、全部 STOPPED、未修改业务代码、无 commit」等描述均为**当时事实**，已被本补记取代，不代表 S4-2 最终状态。

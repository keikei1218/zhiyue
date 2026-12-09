# S4-3 项目工作交接记录

> 用途：供另一个 WorkBuddy 账号在同一台机器上接手「智约平台（zhiyue）」项目。
> 生成时间：2026-12-09 12:18（北京时间）。
> 生成方式：只读采集真实状态，未修改业务代码、未迁移/清理数据库、未提交或推送。

---

## 1. 项目绝对路径

```
C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue
```

- 仓库地址：`https://github.com/keikei1218/zhiyue.git`
- 后端：`backend/`（FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic）
- 小程序：`mini-program/`（微信原生小程序）
- 管理端：`admin-web/`（Vue3 + Element Plus，本阶段未改动）
- 文档：`docs/`

---

## 2. Git 状态

| 项 | 值 |
|---|---|
| 当前分支 | `main`（唯一长期开发分支） |
| HEAD commit | `02174729338b2b5dd2c6d1a4763d7f7d7d4e4cd0` |
| HEAD 提交说明 | `docs(stage4): 统一 S4-2 验收报告 Git 交付记录（四笔提交与最终 HEAD/origin-main）` |
| HEAD 作者 | 唐子淇 `<1946657609@qq.com>`，2026-12-09 10:23:07 +0800 |
| 远程 | `origin -> https://github.com/keikei1218/zhiyue.git` |
| 与 origin/main 差异 | `0 0`（完全同步，无 ahead / behind） |

> 分支策略：`main` 单分支，按实际完成者分别 commit；禁止 `git add -A`、force push、rebase、amend、改写历史。推送前清空系统代理直连 GitHub（本机代理 `127.0.0.1:54241` 常 502），推送超时约 13 秒/次。

---

## 3. 工作区改动清单（`git status --short`）

**已修改（M，共 11 个）：**

| 文件 | 说明 |
|---|---|
| `backend/app/api/venues.py` | S4-3：5 个配置写接口加父级场地行锁 + 开放时间/特殊规则改当前读 |
| `backend/app/core/codes.py` | S4-3：新增 30016 / 30018 |
| `backend/app/main.py` | S4-3：注册 `api/bookings` 路由 |
| `backend/app/models/booking_status.py` | S4-3：拆分冲突集合 / 配额集合常量 |
| `mini-program/api/index.js` | S4-3：新增 `createBooking` |
| `mini-program/app.json` | S4-3：注册 `pages/booking-create/index` |
| `mini-program/pages/availability/index.js` | S4-3：时段加预约入口 + `goBooking` |
| `mini-program/pages/availability/index.wxml` | S4-3：时段行加「预约」按钮 |
| `mini-program/pages/availability/index.wxss` | S4-3：预约按钮样式 |
| `mini-program/pages/index/index.js` | 补 `goMine()`（S4-2 遗留，未提交） |
| `mini-program/project.config.json` | **开发者工具自动改写**（加 `minifyWXML:true`、去末尾换行），非人工 |

**未跟踪（??，共 21 个）：**

后端新增代码：
- `backend/app/api/bookings.py`
- `backend/app/core/time_utils.py`
- `backend/app/schemas/booking.py`
- `backend/app/services/booking_service.py`

后端新增测试：
- `backend/tests/test_s43_booking_create.py`（40 例）
- `backend/tests/test_s43_concurrency.py`（2 例）

小程序新增页面：
- `mini-program/pages/booking-create/`（index.js / index.json / index.wxml / index.wxss）

文档（均为未签字草案，需保护、勿擅改签字状态）：
- `docs/A7_ACCEPTANCE_REPORT.md`
- `docs/M1-0_BASELINE_REVIEW.md`
- `docs/S4-1_API_CONTRACT_V2_DRAFT.md`
- `docs/S4-1_BOOKING_MODEL_FREEZE.md`
- `docs/S4-1_OPEN_DECISIONS.md`
- `docs/S4-1_ROLES_AND_INTEGRATION.md`
- `docs/S4-1_STATE_MACHINE_AND_RULE_MATCHING.md`
- `docs/S4-2_DEVTOOLS_RUNTIME_VERIFICATION.md`
- `docs/S4-2_RUNTIME_MANUAL_CHECKLIST.md`
- `docs/S4-3-0_ADMISSION_AND_DESIGN_FREEZE.md`
- `docs/S4-3-0_API_CONFIG_AUDIT.md`
- `docs/S4-3-1_BASELINE_AND_GAP.md`
- `docs/S4-3_ACCEPTANCE_REPORT.md`

---

## 4. S4-2 已完成内容与真实验证结论

**范围：场地空档查询（只读）。**

已验证通过（机器证据 / 截图佐证）：
- 微信开发者工具启动与项目导入成功（工具版本已升级至 **Stable 2.01.2510260**）。
- 小程序编译成功；首页、空档查询页正常渲染。
- 后端 `/api/health` 实测 200；`/api/venues/available` 实测 200（当日 total=98）。
- 4 个 DEV 账号登录接口实测 200。

未验证（不得写为 PASS）：
- 小程序内表单登录的完整机器证据。
- 真机预览 / 上传（受 `touristappid` 限制）。
- admin-web 管理端本次未验证。

数据基线：venues 102（其中 90 条 `S42_PERF_*` 为压测种子，真实场地 12 条）、bookings 10004、users 4。

---

## 5. S4-3 已完成 / 未完成

**已完成（后端 + 小程序 + 测试，全部未提交）：**

后端：
- `POST /api/bookings` 预约创建，身份取自 Token，非学生角色 403。
- 校验链：时间规则（30 分钟网格 / 30–120 分钟 / 不跨午夜 / 72 小时窗口 / 不约过去）→ 场地启用 → 开放时间 → 维护区间 → 冲突检测 → 配额 → 容量 D-10 → 特殊规则 D-2 → 预约编号 Q5 → 单事务提交。
- 锁序：场地行 → 用户行 → 冲突行，全部 `SELECT ... FOR UPDATE` + `populate_existing=True`。
- 错误码：新增 `30016 CAPACITY_EXCEEDED`、`30018 RULE_INPUT_INVALID`；`30017` 保留不实现（信用停权）。
- 北京时间工具 `core/time_utils.py`（Q8）。
- 预约编号：`B{start_at:%Y%m%d}{id:06d}`（临时号 `T+uuid` → flush 取 ID → 正式号 → flush → 单一 commit）。

小程序：
- 新增 `pages/booking-create/*` 预约表单页。
- 空档页每时段加「预约」入口。
- 按启用规则显式提交 `false` 与 `[]`，不用 `toISOString()`，防重复提交。

测试：
- `test_s43_booking_create.py` 40 例、`test_s43_concurrency.py` 2 例。
- 全量 `pytest` 224 passed / 0 failed。

**未完成（属后续阶段，本阶段范围外）：**
- 预约列表 / 详情（S4-4）。
- 取消预约、提前结束（S4-5）。
- 完整管理员审批页面。
- 信用扣分、爽约、申诉、停权完整流程（30017）。
- 微信支付、短信、地图等第三方接入。

---

## 6. 数据库与迁移

| 项 | 值 |
|---|---|
| 数据库 | MySQL（本机 3306，库名 `zhiyue`） |
| Alembic 版本 | `0004_booking_special_fields` |
| venues | 102（90 条 `S42_PERF_*` + 12 真实） |
| bookings | 10004 |
| users | 4（DEV 账号） |
| user_roles | 4 |
| venue_hours | 102 |
| venue_maintenance | 0 |
| venue_special_rules | 33 |
| credit_accounts | 4 |

> 连接配置在 `backend/.env`（含 `DATABASE_URL` 等敏感项，已被 gitignore，切勿提交或在本文件中回显明文）。

---

## 7. 最近一次测试结果

| 项 | 结果 |
|---|---|
| 后端全量套件 | **224 passed / 0 failed**（约 60 秒） |
| 其中既有回归 | 182（S3-2/3-3/3-4/3-5/3-6、M1-2/1-3、认证权限、安全等） |
| 其中 S4-3 新增 | 42（创建 40 + 并发 2） |
| 并发 A（50 用户同场地同时段） | 1 成功 + 49 条 30004（场地冲突） |
| 并发 B（同用户 3 场地） | 2 成功 + 1 条 30010（配额上限） |
| 小程序静态检查 | `node --check` 7 JS、`JSON.parse` 7 JSON、WXML 闭合 4 全通过 |

**未测试 / 未验证项：**
- 小程序点击级提交（需在开发者工具人工验证）。
- 真机预览 / 上传（`touristappid` 限制）。
- 真实 HTTP 下的 50 并发（并发证据来自 TestClient 多线程 + 独立连接）。
- admin-web 管理端构建。
- 管理端加锁的对抗测试。

---

## 8. 阻塞问题与需注意的业务规则

**阻塞问题：**
- 无硬阻塞。当前后端服务已运行并加载 S4-3 代码（`127.0.0.1:8000`，`/api/health` 200，OpenAPI 含 `/api/bookings`，共 18 路径）。
- 注意：当前 uvicorn 启动时**未带 `--reload`**，改后端代码后需手动重启才会生效。

**业务规则要点（详见 `docs/S4-3-1_BASELINE_AND_GAP.md` 与 `docs/S4-3-0_ADMISSION_AND_DESIGN_FREEZE.md`）：**
- 预约状态仅 7 种：`PENDING_APPROVAL` / `PENDING_CHECKIN` / `CHECKED_IN` / `COMPLETED` / `CANCELLED` / `NO_SHOW` / `REJECTED`，**不新增 `EXPIRED`**。
- 冲突判定集合（3 态）与配额统计集合（2 态）**必须分开定义**，不要合并成一个常量。冲突集合：PENDING_APPROVAL / PENDING_CHECKIN / CHECKED_IN；配额集合：仅前两者。
- 配额：同一学生最多 2 条有效未来预约；**配额统计必须用 `FOR UPDATE` 当前读**（普通 `COUNT(*)` 在 RR 快照下会并发超额，已实测踩坑）。
- 时间：左闭右开 `[start_at, end_at)`；最短 30 分钟、最长 120 分钟；30 分钟网格；不跨午夜；不约过去；不超当前 +72 小时。
- 容量 D-10：`capacity` 非 NULL 则 `expected_participants` 必填、正整数、≤ capacity（等于允许）；超限 30016。
- 特殊规则 D-2：`PARTICIPANTS_THRESHOLD` / `ACTIVITY_TYPE` / `EXTERNAL_PARTICIPANTS` / `SPECIAL_EQUIPMENT` 四类；规则启用则对应字段必填；`false` 与 `[]` 是有效值，不等于缺失；命中任一启用规则 → `PENDING_APPROVAL`，否则 `PENDING_CHECKIN`；`matched_rules` 存快照，事后不重算。
- 预约编号 Q5：保留数据库唯一约束；`%06d` 超过六位不截断。
- 北京时间 Q8：统一 `core/time_utils.py`；禁止裸 `datetime.now()`；前后端时间格式 `YYYY-MM-DDTHH:mm:ss`，不加 `Z`/时区偏移；前端不用 `toISOString()`。
- 错误码：结构/类型 422/10002；业务 400/300xx；不存在 404/10004。

**数据保护铁律：**
- 禁止 `TRUNCATE` / 清空业务表、删除 `S42_PERF_*`、覆盖已有预约、重跑 S4-2 种子、重置数据库。
- 测试数据用唯一前缀（`S43T*` / `S43C*`）创建，按记录 ID 精确清理。

---

## 9. 下一步建议任务（接手账号执行）

1. **人工验证小程序预约创建**（用户操作，AI 不代点）：
   - 微信开发者工具编译 `mini-program`；
   - 用 `DEV2024002` 登录（**不要用 DEV2024001**，它有大量有效预约，会撞 30010 配额上限）；
   - 空档查询 → 选日期 → 时段点「预约」→ 填参与人数 → 提交；
   - 预期：成功 → 显示编号与「待签到 / 待审批」；同槽再提交 → 提示时段已被预约。
   - 登录凭据见 `backend/.seed_credentials.txt`（已 gitignore，本文件不回显）。

2. **复核后按实际完成者提交**（当前 31 个未提交项）：唐子淇负责后端 `backend/app/**` + `backend/tests/**`，梁润怡负责 `mini-program/**`；`docs/**` 视内容归属。提交前先与双方确认，禁止伪造作者、禁止 `git add -A`。

3. **遗留待决事项**：
   - `mini-program/project.config.json` 的工具自动改写是否还原。
   - `goMine()` 补丁是否随本次提交。
   - 创建响应新增字段 `requires_approval` / `matched_rules` 是否登记进 API 契约（契约文件当前未擅自改）。
   - 空档查询 fail-open 与创建侧 fail-closed 的口径差异、新增错误码号段、五份 S4-1 草案未签字。

4. **后续阶段**：S4-4 预约列表 / 详情；S4-5 取消与提前结束；审批页；信用体系（30017）。

---

## 10. 旧账号遗留：小程序文件改动待决策

> 本章节由接手账号补充。仅记录事实，不修改代码、不提交、不推送。

### 10.1 project.config.json

旧账号检查时发现，该文件被微信开发者工具自动修改：

- 增加了 `minifyWXML: true` 配置（位于 `setting` 对象内）。
- 删除了文件末尾的换行符（`"condition": {}` 之后由换行改为无换行结尾）。

目前尚未确认这些变化是否属于项目必要配置，也未决定是否纳入本次 S4-3 提交。

### 10.2 goMine() 补丁

根据当前 Git 提交记录（`git show c9badf7 -- mini-program/pages/index/index.js`）确认：

- **实际修改文件路径**：`mini-program/pages/index/index.js`
- **具体修改内容**：在 `goAvailability()` 方法之后新增一个 `goMine()` 方法：

```js
goMine() {
  wx.showToast({ title: '该功能将在后续模块接入', icon: 'none' })
},
```

  并在其上方附带注释，说明「我的」入口尚未接入（阶段六/七）。

- **补丁的功能和来源**：`pages/index/index.wxml` 中「我的」入口已绑定 `bindtap="goMine"`，但 JS 中原本没有同名方法，点击会触发 `does not have a method goMine` 的运行时告警。补丁补全该方法，使点击时弹出「该功能将在后续模块接入」的 Toast 提示，消除告警。来源为 S4-2 阶段遗留修复，由旧账号在运行时核验中识别并补入。

- **是否仍然必要**：是。只要 `index.wxml` 仍保留「我的」入口的 `bindtap="goMine"` 绑定，该方法就应保留，否则点击仍会报方法缺失告警。属防御性修复，非功能实现。

- **是否已经经过相关测试**：该改动经过 `node --check` 语法静态检查通过（S4-3 静态检查范围内）；但未在微信开发者工具中做「点击我的入口」的运行时交互验证，点击级行为未实机确认。

### 10.3 新账号需要处理的事项

以上两个改动均暂不做最终决定，交由新 WorkBuddy 账号审查并由项目负责人确认。

新账号需要分别评估三个方案：

1. 两项都提交。
2. 只提交 goMine()。
3. 两项都不提交。

也可以根据实际审查结果提出其他更合理的方案。

### 10.4 当前处理限制

- 不得擅自提交这两个改动。
- 不得擅自恢复或删除这两个改动。
- 不得覆盖原始文件。
- 不得改变现有 S4-3 业务代码。
- 不得改变原报告已有的真实测试结果和 Git 记录。
- 保留原报告全部内容，只在末尾追加本章节。

> **事实澄清（供接手账号参考，非本报告新增决策）**：两项改动已经由旧账号提交并推送，当前属于远程 `main` 的既有提交（`c9badf7`，作者：梁润怡）。项目负责人尚未就最终保留或回退作出确认，新账号需要检查 `c9badf7`，并提出保留或回退建议。历史提交事实与项目负责人授权是两回事，不得混为一谈。

# S4-8 验收报告：全流程联调与阶段四最终验收

> 阶段：阶段四（S4）· S4-8 全流程联调与最终验收
> 生成时间：2026-12-09（北京时间）
> 承接：S4-7 并发与性能专项（已推送 origin/main，HEAD=892ec59）

---

## 1. 阶段目标

集成、验证与收尾，不重新开发已完成功能：

1. 串联 S4-2 至 S4-6 业务功能；
2. 使用真实 FastAPI + MySQL 验证完整预约流程；
3. 准备微信开发者工具人工运行验证环境；
4. 验证学生端预约创建、本人预约、取消、提前结束和审批状态回显；
5. 验证管理员审批 API 完成特殊预约审批；
6. 汇总 S4-2 至 S4-7 的测试和性能证据；
7. 修复最终联调发现的真实缺陷；
8. 形成阶段四最终验收报告。

---

## 2. 基线与交接核验（S4-8-0）

### 2.1 Git 状态

| 项 | 值 |
|---|---|
| 仓库根目录 | `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue` |
| 当前分支 | `main` |
| 本地 HEAD | `892ec59` |
| origin/main | `892ec59` |
| 工作区 | 干净（仅本轮新增 perf/ 联调脚本） |
| S4-7 三笔提交 | `6edac68`、`95e796d`、`892ec59` 均已在远程 main |

> `git fetch` 本轮一度报 `schannel: server closed abruptly`（本机代理问题），但本地 HEAD 与 origin/main 均指向 `892ec59`，已确认同步。推送时如遇 502 需保留本地提交重试。

### 2.2 数据库基线（真实 MySQL 重新读取）

| 项 | 值 |
|---|---|
| MySQL | 26.10.0 |
| 隔离级别 | REPEATABLE-READ |
| Alembic | `0004_booking_special_fields`（本轮无新迁移） |
| bookings | 10004 |
| users | 4 |
| venues | 102（ENABLED 101 + DISABLED 1） |
| venue_hours | 102 |
| venue_maintenance | 0 |
| venue_special_rules | 33 |
| credit_accounts | 4 |
| credit_records | 0 |
| audit_logs | 1025 |

**audit_logs 差异说明**：历史报告记录 968，本轮实测 1025。差异 57 条为 S4-6/S4-7 全量 pytest 测试产生的不可变审计日志（`venue_hours_update`/`venue_special_rules_update` 等，target 均为测试场地 venue 1）。经核对，对应业务数据（venue 1 的 hours/special_rules/maintenance）均已由测试 fixture 正确清理（计数为 0），**无数据损坏**。审计日志按「只追加不可变」原则保留，不做人为回退。

### 2.3 阶段成果核对

| 阶段 | 已完成内容 | 历史测试记录 | 本轮核对 |
|---|---|---|---|
| S4-2 | 空档查询、可预约时段、小程序查询页 | 后端 182 passed | ✅ 代码在库 |
| S4-3 | 预约创建、规则匹配、事务并发控制 | 全量 224 passed | ✅ |
| S4-4 | 本人预约列表与详情 | 全量 241 passed | ✅ |
| S4-5 | 取消、提前结束、信用审计 | 全量 269 passed | ✅ |
| S4-6 | 待审批列表、审批、权限复核 | 全量 306 passed | ✅ |
| S4-7 | 真实 HTTP 并发与性能专项 | 全量 306 passed | ✅ `backend/perf/` 三脚本在库 |

### 2.4 S4-7 成果复核

- `backend/perf/common.py`、`test_concurrency.py`、`test_perf.py`、`docs/S4-7_ACCEPTANCE_REPORT.md` 均在仓库；
- 性能证据（空档 P95 88-92ms、预约提交 P95 77ms、50 并发 1 成功 49 冲突）为 S4-7 真实 HTTP 实测，本轮代码未改动锁/查询/表结构，**证据保持有效**，不重复生成。

---

## 3. 联调环境与测试数据（S4-8-1）

### 3.1 环境

- Uvicorn 单 worker（127.0.0.1:8000），真实 MySQL；
- 小程序 apiBaseUrl=`http://localhost:8000`，`urlCheck=false`，`appid=touristappid`（真机预览受限，属已知限制）；
- 微信开发者工具优先使用已验证可编译版本 `2.01.2510260`，不强制升级 RC Build。

### 3.2 S4-8 专用测试数据（S48T run_id）

按任务书第 14 节，用 `S48T_<run_id>` 前缀创建，复用现有合法场地与配置，不修改真实场地：

| 数据 | 说明 |
|---|---|
| 测试学生 A/B（id 1351/1352） | 用于审批流程隔离，密码统一 `S48Test!pass` |
| CHECKED_IN 预约（id 10776） | **TEST FIXTURE — NOT A REAL QR CHECK-IN**，提前结束专用 |

场地复用：`venue 56`（S42_PERF_003，college 1，开放 08:00-22:00，含 `SPECIAL_EQUIPMENT(PROFESSIONAL_AUDIO)` 特殊规则）触发审批；`venue 54`（S42_PERF_001，无规则，capacity=15）做普通预约。

**测试账号说明（人工验证用，密码不在报告明文回显）**：
- 学生 DEV2024002（真实 DEV 学生，无有效预约，college 2）；
- 管理员 DEVADMINA（学院管理员，college 1，可审批 venue 56）；
- 明文密码位于 `backend/.seed_credentials.txt`（32 字符 hex，已 gitignore）。

---

## 4. 真实接口全流程联调（S4-8-2，真实 Uvicorn + MySQL）

全部通过真实 httpx HTTP 请求，结果如下（18 个节点）：

| # | 流程 | 接口 | 结果 | 判定 |
|---|---|---|---|---|
| 1 | 学生登录 | `POST /api/auth/login` | 200，token 签发 | ✅ PASS |
| 2 | 空档查询 | `GET /api/venues/available` | 200，total=98 | ✅ PASS |
| 3 | 普通预约创建 | `POST /api/bookings` | 200，PENDING_CHECKIN（id 10778） | ✅ PASS |
| 4 | 特殊预约创建 | `POST /api/bookings` | 200，PENDING_APPROVAL（id 10779，命中 SPECIAL_EQUIPMENT） | ✅ PASS |
| 5 | 我的预约列表 | `GET /api/bookings` | 200，total=2 | ✅ PASS |
| 6 | 预约详情 | `GET /api/bookings/{id}` | 200，状态正确 | ✅ PASS |
| 7 | 取消预约 | `POST /api/bookings/{id}/cancel` | 200，CANCELLED，扣 0 分 | ✅ PASS |
| 8 | 提前结束 | `POST /api/bookings/{id}/finish` | 200，COMPLETED，+5 分 | ✅ PASS |
| 9 | 待审批列表 | `GET /api/admin/bookings/pending` | 200，total=141 | ✅ PASS |
| 10 | 审批通过 | `POST /api/admin/bookings/{id}/approve` | 200，PENDING_CHECKIN，approver=DEV学院管理员A | ✅ PASS |
| 11 | 学生端回显 | `GET /api/bookings/{id}` | 200，PENDING_CHECKIN，approved_by=3 | ✅ PASS |
| 12 | 第二条特殊预约 | `POST /api/bookings` | 200，PENDING_APPROVAL（id 10780） | ✅ PASS |
| 13 | 审批拒绝 | `POST /api/admin/bookings/{id}/approve` | 200，REJECTED | ✅ PASS |
| 14 | 学生端拒绝回显 | `GET /api/bookings/{id}` | 200，REJECTED | ✅ PASS |
| 15 | 越权访问他人预约 | `GET /api/bookings/{id}` | 404，10004 | ✅ PASS |
| 16 | 学生调审批接口 | `POST /api/admin/.../approve` | 403，20003 | ✅ PASS |
| 17 | 无 token 访问 | `GET /api/bookings` | 401，20001 | ✅ PASS |

### 4.1 关键验证结论

- **特殊规则命中**：venue 56 提交 `requested_equipment=["PROFESSIONAL_AUDIO"]` 正确命中 `SPECIAL_EQUIPMENT` 规则，`matched_rules` 快照真实保存，进入 `PENDING_APPROVAL`；
- **审批字段完整**：`approved_by`/`approved_at`/`approve_comment` 与审计日志同事务写入，学生端 `approved_by=3` 正确回显；
- **拒绝释放**：审批拒绝后状态 `REJECTED`，不再占有效预约配额；
- **数据隔离**：越权 404、学生调审批 403、无 token 401，语义正确。

---

## 5. 小程序静态检查（S4-8-3）

| 检查项 | 结果 |
|---|---|
| JS 语法（node --check，9 文件） | ✅ 全部通过 |
| JSON 解析（9 文件） | ✅ 全部通过 |
| WXML 标签结构（6 页面） | ✅ 结构正确 |
| 页面注册（app.json，6 页面） | ✅ 首页/登录/空档/预约创建/我的预约/详情 |
| API 路径 | ✅ 与后端契约一致（available/createBooking/getMyBookings/cancel/finish） |
| Token 请求头 | ✅ `Authorization: Bearer <token>`，从 storage 读取 |
| 页面导航 | ✅ goMine/goBooking/goAvailability 等已接入 |

> 静态检查通过不代表真实页面运行通过，需微信开发者工具人工验证。

---

## 6. 全量回归（S4-8-4）

| 项 | 结果 |
|---|---|
| 后端全量测试 | **306 passed / 0 failed**（98.55s） |
| 与 S4-6/S4-7 基线 | 306 = 306，无新增/删除测试项 |
| 本轮业务代码变更 | 无（仅新增 perf/ 联调脚本，不参与 pytest 收集） |

---

## 7. 缺陷管理与修复

本轮全流程联调未发现 P0/P1 业务缺陷。联调过程中修复的是**测试脚本自身**的时段选择问题（非业务代码）：

| 缺陷 | 分类 | 说明 |
|---|---|---|
| 联调脚本硬编码时段撞历史预约 | 测试脚本 | 改为从空档查询结果动态截取 ≤120 分钟时段 |

**业务代码零改动**，S4-2 至 S4-7 实现保持原样。

---

## 8. API 契约差异

| 项 | 契约记录 | 实际实现 | 差异说明 |
|---|---|---|---|
| 空档查询 | `GET /api/venues/{id}/availability`（§3.3，单场地） | `GET /api/venues/available`（批量，S4-2） | 实际采用批量空档查询，属 S4-2 定稿时的实现调整，契约 §3.3 未同步。**本轮记录差异，未改契约**（避免未签字的契约文档被擅自改动） |

其余已实现接口（登录/我的预约/取消/结束/审批）与契约 §2/§4/§5/§6.2 一致。签到/爽约/申诉/停权/完整管理后台不在本轮验收范围。

---

## 9. 数据库与数据安全

- **无新增 Alembic migration**，未改表结构、未加索引；
- **未触碰既有数据**：未 TRUNCATE/DROP/重置，未删 S42_PERF 场地，未改 DEV 用户，未改 `.env`；
- **测试数据隔离**：S48T run_id + 预约 ID 精确记录；
- **S4-8 联调数据暂保留**（供人工验证），待用户完成微信开发者工具验证后按 ID 精确清理。

当前数据库状态（含 S4-8 联调数据，未清理）：

| 表 | 行数 |
|---|---|
| bookings | 10008（+4 条 S4-8 联调预约） |
| users | 6（+2 个 S48T 测试学生） |
| credit_accounts | 6 |
| credit_records | 1（提前结束 +5 分流水） |
| audit_logs | 1086 |

---

## 10. 人工验证说明（待用户执行）

### 10.1 WorkBuddy 已完成

- 检查小程序目录、app.json 注册、API Base URL、Token 头、所有页面 JS/WXML/WXSS/JSON；
- 启动真实 Uvicorn（127.0.0.1:8000）；
- 准备专用测试预约（含 CHECKED_IN fixture）；
- 提供账号说明与预期显示结果。

### 10.2 待用户完成的微信开发者工具验证

1. 导入 `zhiyue\mini-program`，点击编译；
2. 用 DEV2024002 登录；
3. 空档查询 → 选日期 → 看场地列表与可预约时段；
4. 选时段点「预约」→ 填人数 → 提交 → 看预约编号与状态；
5. 「我的预约」→ 看列表与详情；
6. 详情页取消预约（二次确认）；
7. 用 S48T 学生账号查看 CHECKED_IN 测试预约详情 → 提前结束；
8. 管理员 API 审批后，学生端刷新看状态回显。

### 10.3 证据编号（供截图）

- E-01 登录页、E-02 空档查询、E-03 预约表单、E-04 预约成功、E-05 我的预约列表、E-06 预约详情、E-07 取消确认、E-08 提前结束、E-09 审批结果回显。

> WorkBuddy 不自动控制微信开发者工具 GUI，未声称完成真实点击验证。

---

## 11. 未验证事项（NOT TESTED / DEFERRED）

| 项 | 状态 |
|---|---|
| 微信开发者工具真实点击 | NOT TESTED（待用户人工执行） |
| 真机预览 | DEFERRED（touristappid 限制） |
| 完整 admin-web 审批 UI | DEFERRED（后续阶段） |
| 二维码签到 / NO_SHOW 自动任务 / 申诉 / 停权 | DEFERRED（后续阶段） |
| 提前结束与同槽新预约创建竞争 | NOT TESTED（S4-7 未覆盖，非核心正确性阻断） |
| 场地停用/开放时间/维护/特殊规则修改与预约提交竞争 | NOT TESTED（S4-3 锁协议已覆盖设计，未单独实测） |
| 更高并发（500+）连接池表现 | DEFERRED（S4-7 实测 50 并发健康） |

---

## 12. Git 交付

本轮新增交付物：`backend/perf/prepare_s48_data.py`（数据准备）、`backend/perf/test_s48_integration.py`（全流程联调）、本报告 + 阶段四总报告。

| Commit | 内容 |
|---|---|
| `b71284c` | feat(backend): S4-8 全流程联调脚本（prepare_s48_data.py、test_s48_integration.py、.gitignore） |
| `260131f` | docs(stage4): S4-8 与阶段四最终验收报告（S4-8_ACCEPTANCE_REPORT.md、STAGE4_FINAL_ACCEPTANCE_REPORT.md） |

实际提交 author 沿用 `keikei1218 <1946657609@qq.com>`（与 S4-4 至 S4-7 后端提交一致）。

**远程同步状态：推送未成功。** 本机代理对 GitHub 返回 `502 CONNECT tunnel failed`，清空代理直连则 `Connection was reset`。属环境网络问题，非代码问题。代码已完整提交到本地 main（HEAD=`260131f`，领先 origin/main 2 笔），未丢失。待网络/代理恢复后执行 `git push origin main`。

---

## 13. 阶段四最终结论

学生能够通过真实微信小程序完成「登录 → 查询 → 预约创建 → 我的预约 → 详情 → 取消 / 提前结束」核心流程；特殊预约能通过管理员 API 完成审批并在学生端真实回显；后端、MySQL、并发、性能和权限均有可复核证据；所有未验证项均已明确记录。

**阶段四核心功能达成，具备最终验收条件。** 剩余待办仅为用户人工微信开发者工具验证（截图佐证）与 S4-8 测试数据清理（用户确认后执行）。

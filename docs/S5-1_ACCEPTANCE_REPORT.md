# S5-1 签到凭证与签到 API 验收报告（未签字草案 · 收尾修订版）

> 阶段五「签到与爽约自动处理」第一小阶段：二维码/测试码凭证校验 + 本人签到 API + 小程序签到入口。
> 状态：**未签字草案**。本文件记录 S5-1 开发结果，以及本轮收尾工作（早期 pytest fixture 修复、签到实现安全审查、人工验证数据准备、历史残留只读审计）。
> 本轮**未 commit / 未 push**。NO_SHOW worker / 自动爽约扣分 / 停权恢复 / 申诉 / 完整积分中心留待 S5-2/S5-3 与阶段六。
> 安全约束：本报告不记录任何测试码、账号口令或用户 Token。

---

## 1. S5-0 基线核验结果

| 检查项 | 结果 |
|---|---|
| 工作目录 | `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue`（原项目，Git 仓库根） |
| Git 分支 / HEAD | `main`，HEAD = origin/main = `3c5d5d6`，ahead/behind 0/0 |
| MySQL 版本 | 26.10.0 |
| Alembic 版本 | `0004_booking_special_fields`（开工时）→ 本轮已迁移到 `0005` |
| Booking 模型 | 含 `check_in_at` / `status` / `venue_id` / `user_id`，七状态约束 |
| `BookingCheckin` 模型 | **已存在**（`booking_checkins` 表已建、0 行），但无 service / route / schema |
| CreditAccount / CreditRecord / AuditLog | 均已存在，`suspended_until`、`NO_SHOW` 类型约束齐全 |
| 状态集合 | 七状态 + 冲突/活跃/配额状态集合齐全 |
| 锁序 | Venue → User → Booking → CreditAccount（S4-3/S4-5/S4-6 一致） |
| 签到错误码 | `30013 QR_VENUE_MISMATCH` / `30014 CHECKIN_TOO_EARLY` / `30015 CHECKIN_TOO_LATE` 已在 `codes.py` 预留 |
| 启动脚本 | 上轮交付的 9 个文件仍待人工审核，本轮不混入提交 |
| S4-8 遗留数据 | 2 个 S48T 学生（id 1351/1352）+ 预约 10776（COMPLETED）/10780（REJECTED），**全程保护未触碰** |

### 关键基线事实

1. **API 契约差异已不存在**：任务书称「API_CONTRACT_V1 §6.1 没有写开始前 10 分钟」，但实测该文档已明确写「预约开始前 10 分钟至开始后 20 分钟（含两端边界）」，且 `30014`/`30015` 均已定义（自阶段二提交 `20d83f1` 即存在）。本轮无需修订契约，仅在实现中落实该窗口并补边界测试。
2. **`booking_checkins` / `no_show_settlements` / `appeals` 等表已建但无 Alembic 迁移**：模型层已注册、数据库表已存在，但迁移链只有 0001~0004。属既有状态，本轮仅新增 0005，未改动这些历史表。
3. **历史测试残留与早期测试失败**：数据库存在 15 条 `T` 前缀临时编号预约；早期集成测试（`test_s32~s36`、`test_m12/m13`）在 S5-1 交付时全量失败。**本轮已实证查明根因并完成 fixture 修复**，详见第 7 节。

---

## 2. S5-1 实际实现内容

### 2.1 原始交付（新增 4 + 修改 8）

**新增（4 个）**

| 文件 | 说明 |
|---|---|
| `backend/app/models/venue_qr_credential.py` | 场地二维码凭证模型（venue_id / token / mode / is_active / expires_at） |
| `backend/alembic/versions/0005_venue_qr_credential.py` | 新建 `venue_qr_credentials` 表迁移 |
| `backend/scripts/seed_venue_qr.py` | 开发测试码 / 正式场地码生成工具 |
| `backend/tests/test_s51_checkin.py` | S5-1 签到自动化测试（21 例） |

**修改（8 个）**

| 文件 | 说明 |
|---|---|
| `backend/app/models/__init__.py` | 注册 `VenueQrCredential` |
| `backend/app/schemas/booking.py` | 新增 `CheckinRequest` / `CheckinData`（`extra=forbid`） |
| `backend/app/services/booking_service.py` | 新增 `checkin_booking` + `_get_valid_credential` + 签到常量/审计动作 |
| `backend/app/api/bookings.py` | 新增 `POST /api/bookings/{booking_id}/checkin` 路由 |
| `mini-program/api/index.js` | 新增 `checkinBooking` |
| `mini-program/pages/booking-detail/index.js` | 签到入口（扫码 + 测试码） |
| `mini-program/pages/booking-detail/index.wxml` | 签到按钮 + 测试码输入区 |
| `mini-program/pages/booking-detail/index.wxss` | 签到样式 |

### 2.2 本轮收尾新增（另计，不属原始 12 文件）

- 新增 `backend/tests/_test_accounts.py`、`backend/tests/conftest.py`：独立测试账号 fixture。
- 修改 7 个早期测试文件：`test_m12_integration.py`、`test_m13_integration.py`、`test_s32_venue_integration.py`、`test_s33_hours_integration.py`、`test_s34_maintenance_integration.py`、`test_s35_special_rules_integration.py`、`test_s36_list_weekly_hours.py`（仅替换凭据来源与硬编码账号为 fixture 常量，未跳过/删除任何测试）。
- 本文件 `docs/S5-1_ACCEPTANCE_REPORT.md` 修订。

---

## 3. 签到 API 请求与响应

```
POST /api/bookings/{booking_id}/checkin
Authorization: Bearer <token>
Content-Type: application/json

{ "venue_id": 1, "qr_token": "<扫码得到的场地标识或测试码>" }
```

- `venue_id`：预约对应场地 ID（int，必填，服务端与预约 venue_id、凭证 venue_id 三方比对）
- `qr_token`：扫码得到的场地标识 / 开发测试码（string，1~128）
- `extra=forbid`：禁止提交 `user_id` / `check_in_at` / `status`

成功响应：

```json
{ "code": 0, "message": "success",
  "data": { "id": 11471, "status": "CHECKED_IN", "check_in_at": "2026-12-10T15:26:25" } }
```

| 场景 | code | HTTP |
|---|---|---|
| 未登录 | 20001 | 401 |
| 非本人预约 / 不存在 | 10004 | 404 |
| 状态非法（非 PENDING_CHECKIN / 重复签到） | 30011 | 400 |
| 二维码场地不匹配 / 无效 / 过期 / 撤销 / 伪造 venue_id | 30013 | 400 |
| 早于开始前 10 分钟 | 30014 | 400 |
| 晚于开始后 20 分钟 | 30015 | 400 |
| 伪造服务端字段 | 10002 | 422 |

---

## 4. 签到时间窗口（按需求 V1.2 §4.1.3 实现）

- 允许窗口：**预约开始前 10 分钟 ~ 开始后 20 分钟（含两端边界）**
- 时间一律 `now_shanghai()`（`backend/app/core/time_utils.py` 北京时间墙钟），不信任客户端
- 提前 >10 分钟 → `30014`；晚于 >+20 分钟 → `30015`
- 边界测试：`start_at-10min` / `start_at` / `start_at+20min` 均允许（三边界 PASS）

---

## 5. 二维码与测试码方案

- **凭证模型** `VenueQrCredential`：绑定 `venue_id`，`token` 用 `secrets.token_urlsafe(32)`（256 位熵、不可预测），支持 `is_active`（撤销）与 `expires_at`（过期）
- **两种模式**：`production`（正式场地码）/ `development`（开发测试码）
- **测试码生成工具**：`scripts/seed_venue_qr.py --venue-id <id> --mode development`；生成侧有 `_require_development_env()` 环境门控
- **两种入口走同一 checkin API**：`wx.scanCode`（真实二维码）与测试码输入；页面明确标注「测试码」「开发测试码签到」
- **安全**：凭证不含 AppSecret / JWT Secret / 数据库密码 / 用户 Token
- ⚠️ **已知缺口**：服务端验证侧未校验 `mode` 与 `app_env`，详见第 8 节

---

## 6. 数据库变化

- 新增迁移 `0005_venue_qr_credential`（新表 `venue_qr_credentials`，无既有表改动），Alembic `0004` → `0005`
- 未修改历史迁移 0001~0004；未 TRUNCATE / DROP / 重置数据库；未重跑 S4-2 seed；未修改 `.env`
- S5-1 自动化测试数据使用 `S51T` 前缀并已按 ID 精确清理；S48T 数据完整保留
- 本轮新增人工验证数据（保持存在，供微信开发者工具测试）：预约 `S51T_MANUAL_25b389e75f`（id 11675，PENDING_CHECKIN，场地 1 `DEV场地A`）、专用测试学生 `S51T_MANUAL_A`、1 条 development 凭证。详见第 9 节
- 本轮 fixture 创建 4 个 `PTEST_*` 专用测试账号（常驻、幂等初始化）；**未修改任何真实 DEV / 学号账号的口令或状态**（已用 `verify_password` 布尔校验实证）

---

## 7. 测试结果（如实记录，不把历史失败写成通过）

### 7.1 S5-1 专项自动化（真实 MySQL，TestClient）

`pytest tests/test_s51_checkin.py`：**21 passed**

覆盖：本人正常签到 / 窗口三边界 / 提前>10min 与超时>+20min 拒绝 / 无 Token 401 / 学生 B 越权 404 / 错误场地 30013 / 无效·过期·撤销凭证 30013 / 五种非法状态 30011 / CHECKED_IN 重复签到不重复写时间与审计 / 伪造服务端字段 422 / 并发重复扫码只一次转换 / 北京时间格式。

### 7.2 真实 Uvicorn HTTP 验证（S5-1 交付时）

| 场景 | 结果 |
|---|---|
| 本人 + 正确测试码签到 | ✅ 200 `CHECKED_IN`，服务端北京时间 |
| 重复签到 | ✅ 30011 |
| 无 Token | ✅ 401 / 20001 |
| 无效二维码（PENDING_CHECKIN） | ✅ 30013 |
| 学生 B 签学生 A 预约 | ✅ 404 / 10004 |
| 伪造 venue_id | ✅ 30013 |
| 伪造 user_id/check_in_at/status | ✅ 422 / extra_forbidden |

本轮另做真实 HTTP 登录验证：专用测试学生登录成功（角色 STUDENT）、`GET /api/health` 正常、预约保持 PENDING_CHECKIN（未提前签到）。

### 7.3 全量 pytest：修复前失败状态（**保留记录，不得隐去**）

S5-1 交付时全量 `pytest -q`：**56 failed + 41 errors + 230 passed**（共 327）。当时初稿称「均为账号密码不匹配」，本轮按用户要求**重新收集完整失败摘要并实证分类**，结论如下：

| 类别 | 数量 | 实证根因 |
|---|---|---|
| 1. 登录凭据不匹配 | **88**（49 failed + 39 error） | `DEVADMINA`(id 3)/`DEVVENUEA`(id 4) 账号存在、角色正确、启用中；但测试从 `.seed_credentials.txt` 取到的 `college_admin_a`/`venue_admin_a` 值已是 9 位**账号名**而非口令（该文件被改写为 `账号=学号/账号名` + `*_password=口令` 结构），登录返回 30012 |
| 2. 测试用户或角色数据缺失 | **9**（7 failed + 2 error） | `DEV2024001`/`DEV2024002` 两个 seed 学生账号在数据库中**已不存在**（学号已改为真实学号），即使口令正确也无法登录；相关 `_user_id()` 断言同样不成立 |
| 3. 测试之间数据污染 | **0** | 修复后 7 个文件 109 例全通过，无持久污染 |
| 4. 业务断言不匹配 | **0** | 同上，业务规则与断言本身一致 |
| 5. 其他异常 | **3 个表现**（非独立根因） | `TypeError: 'NoneType' object is not subscriptable`，是登录失败后 `.json()["data"]["token"]` 取到 None 的连锁异常，已归入类别 1/2 |

分类依据：完整失败日志（`--tb=line`）、`git show HEAD:` 取修改前源码按每个失败测试首个登录账号归类、以及数据库用户存在性/角色/口令有效性实证。41 个 error 的 setup 登录账号分布：`DEVADMINA` 34、`DEVVENUEA` 5、`DEV2024001` 2。

### 7.4 fixture 修复与修复后全量 pytest

**修复方案**（不跳过、不删除旧测试；不修改预约业务规则；不修改真实 DEV 账号；不使用 SQLite）：

- 新增 `backend/tests/_test_accounts.py`：定义 4 个 `PTEST_*` 独立测试账号（学生 A/B、学院管理员、场地管理员），复用既有 seed 学院/场地归属（college 1/2、venue 1）以保持业务断言语义；口令由 `secrets.token_urlsafe(18)` 在每个 pytest 会话内**动态生成、仅驻留内存**，不写入 Git / README / 验收文档；`TestCredentials` 兼容旧测试混用的两类凭据键。
- 新增 `backend/tests/conftest.py`：session 级 autouse fixture 幂等创建/初始化账号（每次重置口令、启用状态、角色、信用分），消除跨测试污染。
- 修改 7 个早期测试文件：凭据来源由 `.seed_credentials.txt` 改为 fixture，硬编码 `DEV*` 账号字面量改为 fixture 常量；所有测试函数与断言保留。

**修复后结果**：

| 项目 | 结果 |
|---|---|
| 7 个早期测试文件单独运行 | **109 passed**（修复前为 56 failed + 41 errors + 12 passed） |
| **全量 pytest -q** | **327 passed / 0 failed / 0 errors**（66.08s，418 warnings） |
| 真实账号口令未改动 | ✅ 4 个真实 DEV / 学号账号原口令仍有效（布尔校验，不展示值） |

> 说明：**327 passed 是本轮重新执行的真实结果**，不是历史基线「306 passed」的复用；修复前 56+41 的失败记录保留在 7.3 节，未改写成「全量回归通过」。

### 7.5 S4-2 至 S5-1 回归（本轮实测）

| 阶段 | 载体 | 本轮结果 |
|---|---|---|
| S4-3 ~ S4-6 | pytest（`test_s43*` / `test_s44*` / `test_s45*` / `test_s46*`） | ✅ 包含在 327 passed 内，全部通过 |
| S5-1 | pytest `test_s51_checkin.py` | ✅ 21 passed（含在全量内） |
| S4-2 空档查询 | `docs/acceptance/s42_acceptance.py`（独立只读脚本） | ⚠️ **22/26 PASS，4 FAIL**：`A4-03a` / `A4-03b` / `E4-02` / `E4-03`。实证根因为**验收数据集漂移**：`venue_maintenance` 全表 0 行；`S42_FUNC_02/03/04` 的开放时间/预约日期与当前查询日期不匹配。S4-2 历史报告记录 26/26（当时数据集完整）。**非本轮代码变更引入**，结果文件已恢复为原版本、未引入额外 diff |
| S4-7 并发与性能 | `backend/perf/` 独立脚本（需真实 Uvicorn） | ⚠️ **本轮未重跑**。原因：`cleanup_test_data()` 定义了但脚本未调用、也未注册 atexit，重跑会残留 `S47T` 数据与审计；且本轮未改动任何并发/预约业务代码。全量 pytest 中的 `test_s43_concurrency.py` 并发用例已通过 |

> S4-2/S4-7 的独立验收结论**不等同于全量 pytest 结果**，不得合并表述为「S4-2 至 S5-1 全部回归通过」。

---

## 8. S5-1 签到实现安全审查（本轮逐项核查）

| # | 检查项 | 结论 |
|---|---|---|
| 1 | QR token 安全随机数 | ✅ `secrets.token_urlsafe(32)`（256 位熵），非连续 ID、不可预测 |
| 2 | 绑定 venue | ✅ 模型外键 + 服务端三方比对（请求 venue_id == 预约 venue_id == 凭证 venue_id） |
| 3 | 过期与撤销 | ✅ `expires_at` + `is_active`；生成工具支持 `--hours` 与 `--revoke`；无效/过期/撤销统一 30013 防探测 |
| 4 | 数据库安全保存凭证 | ⚠️ **部分**：`venue_qr_credentials.token` 与 `booking_checkins.qr_token` **明文存储**（有唯一索引、绑定场地、可撤销，但未做哈希）。库泄露可直接冒用；模型注释已标注为已知折衷，建议后续改为只存摘要 |
| 5 | 测试码仅 development/test 可用 | ⚠️ **部分**：仅生成脚本侧 `_require_development_env()` 门控；服务端验证侧无 mode/环境判断 |
| 6 | 生产环境明确禁用测试码 | ❌ **未满足**：`_get_valid_credential()` 只查 token + is_active，不检查 `settings.app_env`。若生产库存在 development 凭证（误导入/数据迁移），仍可签到。**建议进入 S5-2 前补齐服务端门控并补测试** |
| 7 | 用户/预约/场地/状态/时间窗口均服务端验证 | ✅ Token 定身份、越权统一 404、状态机、场地一致性、凭证有效性、北京时间窗口；Schema `extra=forbid` |
| 8 | 重复签到幂等 | ✅ 状态机先判 PENDING_CHECKIN，重复返回 30011，不重复写 `check_in_at` / `BookingCheckin` / AuditLog；`_lock_booking` 行锁保证并发只一次转换 |
| 9 | `check_in_at` 服务端北京时间 | ✅ `now_shanghai()` 生成，不读取客户端时间 |
| 10 | AuditLog 与状态更新同事务 | ✅ 单 `db.commit()`；`_write_audit()` 只 `db.add()` 不提交；异常 `db.rollback()` |

### 8.1 专项：签到是否锁定 CreditAccount

**结论：未锁定，符合要求。**

- `checkin_booking()` 锁序为 `Venue → User → Booking`，**没有** `_lock_credit_account()`、**没有** `_apply_credit_change()`，函数内无任何信用/积分操作。
- **原因**：只有 `cancel_booking` / `finish_booking` / `approve_booking` 会变更信用分，签到不变更信用积分，因此无需锁 CreditAccount。
- **影响**：少一次行锁，避免与信用相关事务产生不必要的锁竞争；该锁序是 S4-3/S4-5/S4-6 锁序的**前缀**，不存在锁顺序反转。
- 本轮**未修改**该实现（按要求「不未经测试直接修改」）。

### 8.2 其他静态检查发现

- 小程序 WXML 已明确标注「测试码」「开发测试码签到」「仅开发/测试环境有效」，但**前端提示不等于服务端强制**，需与第 6 项一并加固。
- `mini-program/pages/my-bookings/index.js` 只有 `onLoad` / 下拉刷新 / 筛选刷新，**无 `onShow` 刷新**；签到成功返回列表后不会自动刷新列表（S5-1 遗留待办，本轮未修改）。

---

## 9. 人工签到验证准备（需用户在微信开发者工具操作）

本轮已准备独立测试数据，**保持 PENDING_CHECKIN，未提前签到**：

| 项目 | 值 |
|---|---|
| 预约编号 | `S51T_MANUAL_25b389e75f`（id 11675） |
| 状态 | `PENDING_CHECKIN` |
| 所属学生 | 专用测试学生 `S51T_MANUAL_A`（id 2541），角色 STUDENT，信用分 100 |
| 场地 | `DEV场地A`（id 1），与 QR 凭证 `venue_id` 一致 |
| `start_at` / `end_at` | 2026-12-10 16:14:00 / 16:44:00 |
| 合法签到窗口 | 2026-12-10 **16:04:00 ~ 16:34:00**（含两端边界） |
| 凭证 | development 模式，绑定场地 1，24h 有效，状态 active |
| 保护 | S4-8 的 2 个学生与预约 10776/10780 完整保留，未触碰 |

**测试码获取方式**（后端目录，不写入本报告与 Git）：

```
.venv/Scripts/python.exe scripts/seed_venue_qr.py --list --venue-id 1
.venv/Scripts/python.exe scripts/seed_venue_qr.py --venue-id 1 --mode development --hours 24
```

本次实际测试码与测试学生登录口令**仅在交付对话中提供**，不写入 Git、README 或本报告；用户无需向助手发送任何密码或 Token。

**页面操作路径**：微信开发者工具 → 用专用测试学生登录 → 「我的预约」→ 进入该预约详情 → 确认状态为「待签到」并出现「扫码签到 / 测试码」按钮 → 点「测试码」→ 输入测试码 → 确认 → 观察状态变「已签到」并显示服务端签到时间。模拟器无摄像头时可跳过扫码，直接用测试码入口。两种入口调用同一个 `POST /api/bookings/{id}/checkin`。

> 窗口过期后如需重测，可重新生成测试码并重置该预约的 `start_at`；测试完成后应按 ID 精确清理 `S51T_MANUAL_*` 数据。

---

## 10. 15 条 `T` 前缀历史残留只读审计（本轮不清理）

**记录 ID**：`11128`~`11142`（连续 15 条），创建时间均为 **2026-12-10 15:20:50~15:20:57**（同一批次）。

| 项目 | 审计结果 |
|---|---|
| 关联用户 | 15 个 `S45T1210152006*` 测试用户（id 1849~1860、1863~1865），均 `is_active=1` |
| 关联场地 | `S45T1210152006_BASIC`（id 621）；该场地全部预约即这 15 条 |
| 状态分布 | CANCELLED 7、PENDING_CHECKIN 3、CHECKED_IN 1、COMPLETED 2、REJECTED 1、NO_SHOW 1 |
| `check_in_at` / `booking_checkins` | 全部为 None / 0 条 |
| 信用流水 | **3 条**：`CANCEL_LATE -5`(11131)、`CANCEL_LATE -2`(11140)、`COMPLETE +5`(11142)；另有 17 个关联信用账户 |
| 审计记录 | **8 条**：`booking_cancel` 7、`booking_finish` 1（target_type=booking） |
| 是否影响 S5 测试 | **不影响 S5-1**：S5-1 用 `S51T` 独立用户/场地/预约 ID，用户与场地隔离；327 passed 与 21 专项通过已实证 |
| 对 S5-2 的潜在影响 | ⚠️ **需关注**：3 条 PENDING_CHECKIN 中 id 11132 的 `end_at` 已过期（15:20:51）、11138/11139 为 2026-12-12 到期。若 NO_SHOW worker 全库扫描「未签到且已过期」的 PENDING_CHECKIN，可能误处理并产生错误扣分/审计 |
| 是否需要后续清理 | **建议清理，但本轮只读未清理**。清理约束：不得删除 8 条历史审计记录、不得全表删除、按 ID 精确清理，且需先评估 3 条信用流水与 17 个信用账户；或至少在 NO_SHOW worker 中排除 `S45T` 前缀数据 |

本轮严格遵守：未删除任何历史审计记录、未做任何全表删除、未清理 S4-8 数据。

---

## 11. 小程序静态检查

- `node --check`：`pages/booking-detail/index.js`、`api/index.js` 通过
- JSON 校验：`index.json` 通过
- WXML 标签闭合：view / button 闭合正确
- 本轮补充：`_test_accounts.py`、`conftest.py` 及 7 个修改的测试文件 `py_compile` 全部通过

---

## 12. 尚未完成事项与风险

- NO_SHOW 自动 worker、自动爽约扣分、停权到期恢复、申诉、完整积分中心、管理后台二维码配置页面（S5-2 / S5-3 / 阶段六 / 阶段七）
- ⚠️ **服务端 `mode`/`app_env` 门控缺失**（第 8 节第 5/6 项）：建议进入 S5-2 前补齐并补测试
- ⚠️ **凭证 token 明文存储**：建议后续评估哈希化（不在本轮擅自引入第二套凭证体系）
- ⚠️ 我的预约列表无 `onShow` 刷新
- ⚠️ S4-2 独立验收脚本因历史数据集漂移 4 个 FAIL，需单独复核或重建验收数据（非本轮范围）
- ⚠️ S4-7 独立性能脚本重跑会残留数据，需先补清理调用后再重跑
- ⚠️ 15 条 `T` 前缀残留建议在 S5-2 NO_SHOW worker 上线前处理
- 真机扫码、小程序端到端人工验证（需用户操作，见第 9 节）

---

## 13. Git 与提交状态

- HEAD = `3c5d5d6`，`main` 与 `origin/main` 同步；本轮**未 commit / 未 push / 未 git add**
- 工作区共 **18 个已跟踪文件修改 + 13 个未跟踪文件**，分三类：
  - **S5-1 原始交付（12）**：修改 8（见 2.1）+ 新增 4（见 2.1）
  - **本轮收尾（10）**：新增 `tests/_test_accounts.py`、`tests/conftest.py`；修改 7 个早期测试文件；修订本验收报告
  - **上轮待人工审核（9，不混入 S5-1 提交）**：`start_backend.bat`、`stop_backend.bat`、`check_backend.ps1`、`backend/check_db.py`、`backend/check_health.py`、`backend/find_uvicorn_pid.py`、`mini-program/app.js`、`.gitignore`、`mini-program/project.config.json`
- 真实 diff 已逐文件核查：S5-1 改动不含任何测试码、口令、Token、硬编码绝对路径，也未混入启动工具代码
- 数据库迁移已执行到 `0005`（真实 MySQL，历史迁移未改）
- 明确的 Git 暂存清单待用户确认后才会执行，本轮不暂存

---

## 14. 遗留待确认

1. **是否可进入 S5-2**：签到核心功能与专项测试可保留；但建议先补齐服务端测试码环境门控 + 处理 15 条残留对 NO_SHOW worker 的潜在影响，再启动 S5-2。**（已由第 15 节完成）**
2. **测试码/口令**：本次人工验证凭据仅在交付对话中提供，不入 Git / 报告；用户无需向助手发送密码或 Token。
3. **S4-2 验收数据漂移**：4 个 FAIL 需后续单独复核，本轮未修改验收脚本或数据。
4. **历史残留清理**：15 条 `T` 前缀记录建议按 ID 精确清理且保留审计，需负责人确认后再执行。**（已按方案 B 精确隔离，见第 15 节）**

---

## 15. 补记：S5-1 两项前置修复已完成（S5-2 开工前）

> 本节记录后续轮次的修复结论，**不改写第 8/10/12/14 节的历史记录**（保留当时的事实与风险）。
> 详细交付与全部测试结果见 `docs/S5-2_ACCEPTANCE_REPORT.md`。

### 15.1 修复 A：服务端 QR 凭证环境门控（已解决第 8 节第 5/6 项）

- 基线核查：`0005` 已持久化 `mode`（NOT NULL），但带 `server_default='production'`，ORM 侧也有 `default='production'`；`APP_ENV` 的实际字段是 `Settings.app_env`（`backend/app/core/config.py`，默认 `development`，合法值 development/test/production）。服务端此前只查 token + is_active，**未读取 mode，也未读取 app_env**。
- 新增 `0006_venue_qr_credential_guard` 迁移（未改动 0001~0005）：新增 `issuance` 列，所有存量凭证 fail-closed 回填为 `legacy`（不改写 mode、不自动标记为正式凭证）；移除 `mode` 与 `issuance` 的所有隐式默认值；新增检索索引。真实 MySQL 已完成 `0005 → 0006 → 0005 → 0006` 升级/回滚/再升级验证。
- 新增 `app/services/qr_credential.py`：服务端唯一判定入口，对 `app_env × mode × issuance × is_active × expires_at × venue_id` 联合校验；未知环境 / 缺少 mode / 非法 mode / legacy 来源一律拒绝；`APP_ENV=production` 时任何 development 凭证一律拒绝；正式凭证必须显式 `mode=production` + `issuance=seed_tool` + 有效 + 未过期 + 场地匹配。所有拒绝统一 30013，日志不含 token。
- `seed_venue_qr.py` 在 production 环境拒绝生成 development 测试码且不写库；显式写入 mode 与 issuance；production 环境 `--list` 遮蔽 token。
- **存量凭证需重新生成**：原 development 凭证 id 223 已隔离为 `legacy`，已重新签发 id 305（`seed_tool`）供人工验证；新测试码仅在交付对话提供，未写入 Git / 文档。
- 新增 `tests/test_s51_qr_env_gate.py`（34 例，纯判定 + 真实 MySQL + TestClient + seed 脚本）；S5-1 原 21 例同步适配 `issuance`。

### 15.2 修复 B：15 条历史测试数据（已解决第 10/14 节风险）

- 只读审计与快照：`backend/scripts/audit_s45_legacy.py` + 项目外层 `db_backups/` 快照（清理前后各一份）。15 条预约、15 个用户、场地 621（全部预约即这 15 条）、3 条 CreditRecord、8 条 AuditLog、0 条签到/结算/申诉。
- **选择方案 B（隔离）而非方案 A（精确清理）**，实证依据：`credit_records.related_booking_id` 外键 `ON DELETE SET NULL`、`booking_checkins` / `no_show_settlements` / `appeals` 为 `ON DELETE CASCADE`、`audit_logs.target_id` 无外键约束（删除会留下 8 条悬空审计）。按业务约束「不得删除 CreditRecord / AuditLog、不得修改历史状态伪造清理」，删除会破坏历史信用流水与不可变审计链路，因此不安全。
- 新增 `backend/no_show_dev_scope.json`：精确排除 ID `11128~11142`（含 11132）、worker 上线水位 `2026-12-10T16:30:00`、development/test 仅允许 `S52T_` 标识预约。加载器 `load_worker_scope()` 在 production 直接返回空作用域，**不读取、不继承**本地排除名单；未知环境 fail-closed 拒绝启动。没有把 `S45T` 前缀写成通用业务规则。
- 真实库另有 447 条已过期 + 51 条未来 S4-2 seed 的 `PENDING_CHECKIN`；隔离配置同时防止它们被 worker 追溯结算。
- 清理前后核对：15 条预约 / 3 条信用流水 / 8 条审计 / 场地 621 均不变；S4-8 的 10776(COMPLETED)、10780(REJECTED) 与 S5-1 人工预约 11675(PENDING_CHECKIN) 完整保留；`no_show_settlements=0`、`booking_no_show` 审计=0、`S52T_*` 残留=0。

### 15.3 全量回归

`pytest -q`：**402 passed / 0 failed / 0 errors**（真实 MySQL，Alembic `0006_venue_qr_credential_guard`）。历史 327 passed 的失败记录仍保留在第 7.3 节，未被改写。

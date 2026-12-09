# S4-3 预约创建 阶段验收报告（草案）

> 状态：**WORKING DRAFT / 未签字**
> 开发执行依据：`OWNER-DIRECTED IMPLEMENTATION BASELINE / 未签字`（用户 2026-12-09 指令）
> 报告时间：2026-12-09 12:20（北京时间）
> 说明：本文只记录本轮实际执行与实测结果，**未代替任何项目成员签字**，未签字项不得作为正式验收结论引用。

---

## 一、本阶段目标

在不破坏 S4-2 空档查询、阶段三场地配置与现有 MySQL 数据的前提下，完成「预约创建」的核心能力：

- 后端：`POST /api/bookings` 的 Schema / Service / API、业务规则校验、事务与并发控制、错误码；
- 小程序：从空档查询进入预约表单并提交，展示创建结果与状态；
- 测试：真实 MySQL 集成测试、50 并发测试、S4-2 与阶段三回归、小程序静态检查。

明确不在本阶段：预约列表 / 详情、取消与提前结束、完整管理审批页、信用扣分与停权、第三方 API。

---

## 二、实际完成内容

| 编号 | 内容 | 状态 |
|---|---|---|
| 1 | `core/time_utils.py` 北京时间工具（Q8） | 已实现 |
| 2 | `codes.py` 新增 `30016 CAPACITY_EXCEEDED` / `30018 RULE_INPUT_INVALID`（30017 保留） | 已实现 |
| 3 | `models/booking_status.py` 拆分 `CONFLICT_BOOKING_STATUSES`（3 状态）/ `QUOTA_BOOKING_STATUSES`（2 状态） | 已实现 |
| 4 | `schemas/booking.py`：创建请求 / 响应，区分「未提交 / null / false / []」 | 已实现 |
| 5 | `services/booking_service.py`：时间规则、场地规则、冲突、配额、容量、规则匹配、编号生成、事务与锁 | 已实现 |
| 6 | `api/bookings.py`：`POST /api/bookings`，身份取自 Token，非学生 403 | 已实现 |
| 7 | `main.py` 注册预约路由 | 已实现 |
| 8 | `api/venues.py` 5 个配置写接口加父级场地行锁（Q7 最小修改） | 已实现 |
| 9 | 小程序预约表单页 `pages/booking-create/*` + 空档页「预约」入口 + `api.createBooking` | 已实现 |
| 10 | 测试：`test_s43_booking_create.py`（40 例）、`test_s43_concurrency.py`（2 例） | 已实现并通过 |
| 11 | 阶段报告 | 本文 |

---

## 三、修改文件列表

### 新增

| 文件 | 说明 |
|---|---|
| `backend/app/core/time_utils.py` | `now_shanghai` / `to_shanghai_naive` / `format_shanghai` / `format_shanghai_date` |
| `backend/app/schemas/booking.py` | `BookingCreateRequest`、`BookingCreateData`、`MatchedRuleItem` |
| `backend/app/services/booking_service.py` | 预约创建领域服务（约 450 行） |
| `backend/app/api/bookings.py` | 预约路由 |
| `backend/tests/test_s43_booking_create.py` | 40 例（C-01~C-12、D-10、D-2、Q5、快照、越权） |
| `backend/tests/test_s43_concurrency.py` | 2 例（50 并发同槽、同用户 3 场地配额并发） |
| `mini-program/pages/booking-create/index.{js,json,wxml,wxss}` | 预约表单页 |
| `docs/S4-3-1_BASELINE_AND_GAP.md` | 基线复核与缺口（未签字） |

### 修改

| 文件 | 改动 |
|---|---|
| `backend/app/core/codes.py` | 业务码 30016 / 30018 与消息 |
| `backend/app/models/booking_status.py` | 冲突集合与配额集合分离，`ACTIVE_BOOKING_STATUSES` 保留为冲突集合别名 |
| `backend/app/main.py` | `include_router(bookings_router)` |
| `backend/app/api/venues.py` | 新增 `_lock_venue_row`；`update_venue` / `change_venue_status` / `replace_venue_hours` / `create_venue_maintenance` / `replace_venue_special_rules` 改为先锁父级场地行，开放时间与特殊规则改为当前读 |
| `mini-program/app.json` | 注册 `pages/booking-create/index` |
| `mini-program/api/index.js` | 新增 `createBooking` |
| `mini-program/pages/availability/index.{js,wxml,wxss}` | 时段增加「预约」入口、保留原始时间字符串、样式 |

### 明确未改

`backend/app/services/availability.py`（S4-2 口径未动）、`docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md`、全部 S4-1/S4-2/S4-3-0 草案、`.env`、数据库既有数据、`S42_PERF_*` 场地。

`mini-program/project.config.json` 与 `pages/index/index.js` 的改动为**本轮之前遗留**（前者由开发者工具自动写入 `minifyWXML`，后者为 S4-2 的 `goMine()` 补丁），本阶段未触碰、未提交。

---

## 四、API 接口说明

### `POST /api/bookings`

- 认证：`Authorization: Bearer <token>`；身份一律取自 Token，Schema `extra=forbid` 拒绝 `user_id` / `matched_rules` 等额外字段（422 / 10002）。
- 角色：仅纯学生（`STUDENT` 且无管理员角色），否则 403 / 20003。

请求：

```json
{
  "venue_id": 54,
  "start_at": "2026-12-11T08:00:00",
  "end_at": "2026-12-11T09:00:00",
  "expected_participants": 3,
  "activity_type": "ACADEMIC_LECTURE",
  "has_external_participants": false,
  "requested_equipment": []
}
```

后四个字段按场地启用规则决定是否必填，不是无条件必填。

响应（成功，`code=0`）：

```json
{
  "id": 10236,
  "booking_no": "B20261211010236",
  "venue_id": 54,
  "venue_name": "S42_PERF_001",
  "user_id": 5,
  "start_at": "2026-12-11T08:00:00",
  "end_at": "2026-12-11T09:00:00",
  "status": "PENDING_CHECKIN",
  "requires_approval": false,
  "matched_rules": [],
  "expected_participants": 3,
  "activity_type": null,
  "has_external_participants": null,
  "requested_equipment": [],
  "created_at": "2026-12-09T12:16:00"
}
```

业务错误（HTTP 400 / 3xxxx）：30001/30003/30004/30005/30006/30007/30008/30009/30010/30016/30018；结构与类型错误为 422 / 10002。

> 契约登记待办：`requires_approval`、`matched_rules` 为新增响应字段，需补登记到 `API_CONTRACT`（见第八节 G-1）。

---

## 五、数据库与迁移

| 项 | 结果 |
|---|---|
| 是否新增 Alembic 迁移 | **未新增** |
| 迁移版本 | `0004_booking_special_fields`（未变） |
| ORM 与 MySQL 结构一致性 | `bookings` ORM 20 列 / DB 20 列，双向差集为空 |
| 0004 新增列 | `expected_participants int NULL`、`activity_type varchar(32) NULL`、`has_external_participants tinyint(1) NULL`、`requested_equipment json NULL`、`matched_rules json NULL` |
| `booking_no` | `varchar(32)` + 唯一索引，格式 `B{YYYYMMDD}{id:06d}`（超过六位不截断，最长 15 位） |
| 执行前后数据 | `bookings` 10004 → 10004、`users` 4 → 4、`venues` 102 → 102 |

结论：0004 已覆盖本阶段全部字段，无缺失列或缺失约束，**不做空迁移、不改预约表结构**。

---

## 六、业务规则测试结果（真实 MySQL）

命令：`pytest tests/test_s43_booking_create.py -q` → **40 passed**。

| 规则 | 用例 | 期望 | 结果 |
|---|---|---|---|
| C-01 网格 | 10:07 起 | 30001 | PASS |
| C-01 最短 30 分钟 | 起止均对齐网格时最短即 30 分钟 | 30002 结构上不可达（见 G-2） | N/A |
| C-02 最长 120 分钟 | 10:00-12:30 | 30003 | PASS |
| C-03 时段冲突 | 与 PENDING_CHECKIN / PENDING_APPROVAL 重叠 | 30004 | PASS |
| C-04 相邻允许 | 10-11 与 11-12 | 200 | PASS |
| C-03 终态不占位 | 与 COMPLETED / CANCELLED 重叠 | 200 | PASS |
| C-05 72 小时 | +5 天 | 30005 | PASS |
| C-05 过去时间 | 开始早于当前 | 30006 | PASS |
| C-09 停用场地 | DISABLED | 30007 | PASS |
| C-09 维护重叠 | 与维护窗口重叠 | 30007 | PASS |
| C-09 非开放时间 | 06:00-07:00（开放 08:00 起） | 30009 | PASS |
| C-10 跨天 | 23:00 - 次日 01:00 | 30008 | PASS |
| C-11 时间非法 | start >= end | 30009 | PASS |
| C-12 配额 | 3 个不同场地依次创建 | 前 2 成功、第 3 条 30010 | PASS |
| Q5 编号 | 成功用例 | `^B\d{8}\d{6,}$`，日期段=start_at，序号段=id | PASS |
| 未登录 | 无 Token | 401 / 20001 | PASS |
| 非学生 | VENUE_ADMIN | 403 / 20003 | PASS |
| 场地不存在 | id=999999999 | 404 / 10004 | PASS |
| 额外字段 | 提交 `matched_rules` | 422 / 10002 | PASS |

### 容量（D-10）

| 场景 | 期望 | 结果 |
|---|---|---|
| capacity=NULL 且无人数规则，不提交人数 | 200 | PASS |
| capacity=10，不提交人数 | 30018 | PASS |
| capacity=10，人数=10 | 200 | PASS |
| capacity=10，人数=11 | 30016 | PASS |

### 特殊规则（D-2）

| 场景 | 期望 | 结果 |
|---|---|---|
| 人数阈值规则，人数缺失 | 30018 | PASS |
| 人数阈值规则，人数 ≥ 阈值 | PENDING_APPROVAL | PASS |
| 人数阈值规则，人数 < 阈值 | PENDING_CHECKIN | PASS |
| 活动类型规则命中 / 未命中 | 待审批 / 待签到 | PASS |
| 活动类型缺失 / 枚举非法 | 30018 | PASS |
| 校外人员 true | PENDING_APPROVAL | PASS |
| 校外人员 **false** | 200 且 `status=PENDING_CHECKIN`（不误判为缺失） | PASS |
| 校外人员缺失 / 显式 null | 30018 | PASS |
| 设备命中 | PENDING_APPROVAL | PASS |
| 设备**空数组** | 200 且 `requested_equipment=[]` | PASS |
| 设备缺失 / 枚举非法 | 30018 | PASS |
| 规则配置损坏（`config={}`） | 30018 + ERROR 日志（fail-closed） | PASS |
| `matched_rules` 落库快照 | `evaluated_at` / `requires_approval` / `matched[]` 持久化 | PASS |

---

## 七、并发测试结果（真实 MySQL，多线程独立连接）

命令：`pytest tests/test_s43_concurrency.py -q` → **2 passed**。

每个请求由 `get_db` 分配独立 Session 与独立连接，线程通过 `threading.Barrier` 同时发起。

| 场景 | 并发数 | 实测结果 |
|---|---|---|
| A：同一场地、同一时段、50 个不同用户 | 50 | **成功 1 条，冲突 30004 共 49 条**；库中该时段记录数 = 1 |
| B：同一用户、3 个不同场地、3 个不冲突时段 | 3 | **成功 2 条，超配额 30010 共 1 条**；库中有效预约 = 2 |

关键实现点：配额统计与冲突检测均使用**当前读**（`SELECT ... FOR UPDATE`）。首次实现用普通 `COUNT(*)` 时，因 `get_current_user` 已建立 RR 快照，3 个并发请求全部读到旧快照而同时成功（实测 3 条全部 200），已修正为当前读并复测为「2 成功 + 1 超限」。

### 真实 HTTP 证据（Uvicorn 127.0.0.1:8000 + 真实 MySQL）

| 步骤 | 请求 | 结果 |
|---|---|---|
| 登录 | `POST /api/auth/login` DEV2024002 | HTTP 200 / code 0 |
| 空档 | `GET /api/venues/available?date=2026-12-11&page_size=5` | HTTP 200 / total=98 |
| 创建 | `POST /api/bookings` 08:00-09:00 | **HTTP 200 / id=10236 / B20261211010236 / PENDING_CHECKIN** |
| 冲突 | 同场地同时段再提交 | HTTP 400 / 30004 |
| 网格 | 08:15-09:15 | HTTP 400 / 30001 |
| 未登录 | 无 Token | HTTP 401 / 20001 |
| 清理 | 按 id=10236 精确删除 | 删除后 `bookings` = 10004 |

> 说明：上述为**真实网络请求**，与上表的 TestClient 进程内测试分开记录，不混为一谈。

---

## 八、S4-2 与阶段三回归

| 项 | 命令 | 结果 |
|---|---|---|
| 后端完整套件 | `pytest -q` | **224 passed / 0 failed（60.01s）** |
| 其中本阶段新增 | — | 42（40 + 2） |
| 其中既有回归 | — | 182（阶段二/三/四既有用例，含 S3-2 20、S3-3 20、S3-4 14、S3-5 25、S3-6 7 等） |
| S4-2 空档查询 | 真实 HTTP `GET /api/venues/available` | total=98，与 S4-2 基线一致；`services/availability.py` 未修改 |
| 小程序静态检查 | `node --check` × 7 个 JS、`JSON.parse` × 7 个 JSON、WXML 标签闭合 × 4 | 全部通过 |
| 管理端构建 | 本阶段未改 `admin-web` | 未执行（不适用） |

---

## 九、小程序页面与人工验证步骤

新增页面：`pages/booking-create/index`（预约表单）。

流程：空档查询 → 每个可预约时段右侧「预约」→ 表单 → 提交 → 结果卡片。

表单字段：

- 开始 / 结束时间：由后端返回的可预约区间按 30 分钟网格展开选择，默认 60 分钟；
- 参与人数：场地配置容量或启用人数阈值规则时必填；
- 活动类型 / 是否有校外人员 / 申请特殊设备：仅当场地启用对应规则时显示，且**按规则显式提交**（`false` 与 `[]` 同样提交，不被当作未填）；
- 提交中按钮禁用，成功后不再重复提交；401 统一走 `handleUnauthorized`。

人工验证步骤（需你在开发者工具中执行）：

1. 确认后端已启动：`cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`；
2. 开发者工具打开 `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program` → 编译；
3. 用 `DEV2024002 / 17aeef3cd6456c57a1319dee6b7cc6cb` 登录（DEV2024001 已有 176 条有效未来预约，会直接命中配额上限 30010，属预期）；
4. 进入「场地空档查询」→ 选日期 → 任一可预约时段点「预约」；
5. 表单填参与人数（若该场地有容量）→ 提交；
6. 预期：弹出「预约创建成功」，卡片显示预约编号与「待签到 / 待审批」；
7. 反例：同一时段再提交一次 → 提示「该时段已被预约，请返回重新选择时段」。

> 该流程**尚未由我实际点击验证**，见第十一节。

---

## 十、已知问题

| 编号 | 问题 | 影响与处置 |
|---|---|---|
| G-1 | 创建响应新增 `requires_approval` / `matched_rules`，`API_CONTRACT_V1.md` 未登记 | 不影响功能；需补契约（未擅自改契约文件） |
| G-2 | `30002 DURATION_TOO_SHORT` 在实际路径上不可达（起止都对 30 分钟网格时，最短即 30 分钟） | 保留为防御性分支；契约无需变更 |
| G-3 | 空档查询（S4-2）对「启用规则但字段缺失」是 fail-open（只给提示），创建侧是 fail-closed（30018） | 口径差异为设计选择，已记录；如需统一需业务方裁定 |
| G-4 | 管理端 5 个写接口加锁属于最小改动，未做整体重构；锁顺序统一为「场地行 -> 子表」 | 与创建侧一致，避免死锁；并发专项测试仅覆盖创建侧 |
| G-5 | 30 条启用了 `SPECIAL_EQUIPMENT` 的真实场地，创建时必须提交 `requested_equipment`（可为 `[]`） | 小程序已在规则启用时自动带该字段；第三方调用方需注意 |
| G-6 | `30017` 未实现（信用停权） | 按指令保留，本阶段不扣分不停权 |

---

## 十一、未验证项目（**不得引用为通过**）

| 编号 | 项 | 原因 |
|---|---|---|
| N-1 | 小程序内完整预约提交（点击级） | 需你在开发者工具中人工执行，我未操作 GUI |
| N-2 | 真机预览 / 上传 | `appid=touristappid`，工具报 `41002 appid missing` |
| N-3 | 真实 HTTP 下的 50 并发 | 并发证据为 TestClient 多线程（独立 Session/连接），未对 Uvicorn 发起 50 并发 HTTP |
| N-4 | `admin-web` 管理端 | 本阶段未变更，未验证 |
| N-5 | 管理端加锁与创建侧的真实并发对抗测试 | 仅代码层保证锁协议，无专项并发用例 |

---

## 十二、Git 与工作区状态

| 项 | 值 |
|---|---|
| 分支 | `main` |
| HEAD | `0217472`（S4-2 验收报告 Git 记录统一） |
| origin/main | 与本地一致，无领先/落后（本阶段未提交） |
| 已修改未提交 | `backend/app/api/venues.py`、`core/codes.py`、`main.py`、`models/booking_status.py`；`mini-program/api/index.js`、`app.json`、`pages/availability/*`（3 个）、`pages/index/index.js`、`project.config.json` |
| 新增未跟踪 | `backend/app/{core/time_utils.py,schemas/booking.py,services/booking_service.py,api/bookings.py}`、`backend/tests/test_s43_*.py`、`mini-program/pages/booking-create/`、`docs/S4-3-1_BASELINE_AND_GAP.md`、本文 |
| 提交状态 | **未 commit、未 push**（本次指令未授权自动提交） |

---

## 声明

1. 本报告为**未签字草案**，所有结论仅代表本轮实测，不得作为正式验收依据。
2. 第十一节「未验证项目」不得在任何汇总材料中计为通过。
3. 测试数据已按运行前缀（`S43T*` / `S43C*`）与记录 ID 精确清理，执行后核对：`bookings` 10004、`users` 4、`venues` 102，与执行前一致。
4. 本阶段未执行 `TRUNCATE`、未删表、未重跑 S4-2 种子脚本、未修改 `.env` 与数据库连接配置。

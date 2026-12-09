# S4-3-1 基线与缺口复核（未签字工作稿）

> 状态：`WORKING DRAFT / 未签字`。本文只记录复核结果与实施计划，不构成验收结论。
> 复核时间：2026-12-09 11:35（北京时间）

## 一、Git 基线

| 项 | 值 |
|---|---|
| 当前分支 | `main`（唯一长期分支） |
| HEAD | `0217472` `docs(stage4): 统一 S4-2 验收报告 Git 交付记录（四笔提交与最终 HEAD/origin-main）` |
| 与远程 | `git fetch` 后 `origin/main...main` = `0 0`，无领先/落后 |
| 工作区改动 | `M mini-program/pages/index/index.js`（S4-2 遗留 `goMine()` 补丁）、`M mini-program/project.config.json`（**微信开发者工具自动写入** `minifyWXML`，非人工修改） |
| 未跟踪 | 11 份 docs 草案（A7/M1-0/S4-1×5/S4-2×2/S4-3-0×2），全部保持未跟踪，不提交 |

## 二、数据库实测基线（本次重新读取，未沿用旧值）

| 指标 | 实测值 | 与上次报告 |
|---|---|---|
| `alembic_version` | `0004_booking_special_fields` | 一致 |
| `venues` | 102（`S42_PERF_*` 90，真实 12） | 一致 |
| `venues` 状态 | `ENABLED` 101 / `DISABLED` 1 | 一致 |
| `bookings` | 10004 | 一致 |
| `users` | 4 | 一致 |
| `venue_hours` | 102 | — |
| `venue_maintenance` | 0 | 一致 |
| `venue_special_rules` | `SPECIAL_EQUIPMENT` 32（启用 31）、`PARTICIPANTS_THRESHOLD` 1（启用 1） | 新增观测：**无 `ACTIVITY_TYPE` / `EXTERNAL_PARTICIPANTS` 配置** |
| 预约状态分布 | `COMPLETED` 6036、`CANCELLED` 1973、`REJECTED` 526、`NO_SHOW` 502、`PENDING_CHECKIN` 494、`PENDING_APPROVAL` 275、`CHECKED_IN` 198 | — |

**数据保护结论**：本次只读，未做任何写操作。S4-3 测试数据将以 `S43_TEST_<run_id>` 前缀与独立用户标识，仅清理本次创建记录。

## 三、代码缺口

| 编号 | 缺口 | 现状 | 影响 |
|---|---|---|---|
| G-01 | 时间工具未落位（Q8） | `services/availability.py` 内置 `beijing_now()`；`schemas/venue.py` 另有 `_to_shanghai_naive` | 两处重复实现，S4-3 需要统一入口 |
| G-02 | 错误码缺失 | `codes.py` 业务码只到 `30015` | `30016 CAPACITY_EXCEEDED`、`30018 RULE_INPUT_INVALID` 未定义 |
| G-03 | 预约创建三件套缺失 | 无 `schemas/booking.py`、`services/booking_service.py`、`api/bookings.py` | 无法创建预约 |
| G-04 | 路由未注册 | `main.py` 仅 6 个 router | `POST /api/bookings` 不存在 |
| G-05 | 状态常量单一口径 | `ACTIVE_BOOKING_STATUSES` 含 3 个状态（C-03 冲突口径） | C-12 配额只算 2 个状态，**不能复用同一集合** |
| G-06 | 管理端配置写入无父级场地锁 | `replace_venue_hours` / `create_venue_maintenance` / `replace_venue_special_rules` / `update_venue` / `change_venue_status` 未锁 venue 行 | 与预约创建并发时存在配置穿透风险（Q7 要求） |
| G-07 | 无创建侧测试 | `tests/` 无 booking 创建用例 | C-01~C-12 无证据 |

## 四、必须分开的两套状态集合（重要）

| 来源 | 集合 | 成员 |
|---|---|---|
| C-03 冲突判定 | `CONFLICT_BOOKING_STATUSES` | `PENDING_APPROVAL`、`PENDING_CHECKIN`、`CHECKED_IN` |
| C-12 配额统计 | `QUOTA_BOOKING_STATUSES` | `PENDING_APPROVAL`、`PENDING_CHECKIN` |

业务规则卡 C-12 原文：**"每个学生最多 2 条 PENDING_APPROVAL 或 PENDING_CHECKIN 状态的有效预约；其他终态不计入"**——`CHECKED_IN` 不在配额集合内。

指令要求"使用统一的有效预约状态常量，不要在多个文件中分别维护冲突状态列表"。本实现的处理：**两个集合都定义在 `models/booking_status.py` 同一文件内**，作为唯一来源；`ACTIVE_BOOKING_STATUSES` 保留为 `CONFLICT_BOOKING_STATUSES` 的别名，避免 S4-2 空档查询口径漂移。

## 五、待确认设计问题（本次按此执行，如负责人不同意请指出）

| 编号 | 问题 | 本次执行口径 | 依据 |
|---|---|---|---|
| D-A | C-03 与 C-12 集合不同 | 分两常量，同文件维护 | 业务规则卡 C-12 / C-03 |
| D-B | "不在开放时间范围内"用哪个码 | `30009 TIME_INVALID`（时间非法）；`30007 VENUE_UNAVAILABLE` 仅用于停用与维护重叠 | C-09/C-11 语义最接近 |
| D-C | `30017` | 保留不实现（不提前做信用停权） | 指令 §四.9 |
| D-D | `matched_rules` 快照结构 | `{"evaluated_at","requires_approval","matched":[{"rule_type","reason"}]}`，写入后不再重算 | 指令 §四.6 |
| D-E | 管理端加锁范围 | 仅在 5 个配置写入接口首行加 `SELECT ... FOR UPDATE` 锁 venue 行，不改业务逻辑 | 指令 §四.7「最小修改」 |
| D-F | 创建成功响应字段 | 契约 4.1 字段为基础，额外返回 `requires_approval` 与 `matched_rules`（新增字段需登记契约） | 契约 §4.1 |

## 六、文件清单

### 新增

| 文件 | 内容 |
|---|---|
| `backend/app/core/time_utils.py` | `now_shanghai` / `to_shanghai_naive` / `format_shanghai` |
| `backend/app/schemas/booking.py` | 创建请求/响应 Schema |
| `backend/app/services/booking_service.py` | 校验、规则匹配、锁与事务、编号生成 |
| `backend/app/api/bookings.py` | `POST /api/bookings` |
| `backend/tests/test_s43_booking_create.py` | C-01~C-12 + 规则 + 容量用例 |
| `backend/tests/test_s43_concurrency.py` | 50 并发同槽 + 同用户配额并发 |
| `mini-program/pages/booking-create/*` | 预约表单页 4 件套 |

### 修改

| 文件 | 改动 |
|---|---|
| `backend/app/core/codes.py` | 增 `30016` / `30018` 及消息 |
| `backend/app/models/booking_status.py` | 增 `CONFLICT_BOOKING_STATUSES` / `QUOTA_BOOKING_STATUSES` |
| `backend/app/main.py` | 注册 bookings 路由 |
| `backend/app/services/availability.py` | `beijing_now()` 委托 `time_utils`（语义不变） |
| `backend/app/api/venues.py` | 5 个配置写入接口加 venue 行锁 |
| `mini-program/api/index.js` | 增 `createBooking` |
| `mini-program/app.json` | 注册预约页 |
| `mini-program/pages/availability/index.*` | 增加"预约"入口并带参跳转 |

### 明确不改

`docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md`、全部 S4-1/S4-2/S4-3-0 草案、数据库既有数据、`.env`、`S42_PERF_*` 场地、`project.config.json`（工具自动改动不还原也不提交）。

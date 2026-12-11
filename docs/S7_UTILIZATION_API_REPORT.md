# 智约平台 S7-F：管理端场地利用率统计接口专项报告

生成时间：2026-12-11
任务：补齐 API_CONTRACT_V1.md 第 10.1 节定义的 `GET /api/admin/stats/utilization` 接口
状态：✅ 已完成（代码 + 测试 + 文档同步，未提交，待人工 Review）

---

## 一、实现文件清单

| 文件 | 操作 | 说明 |
|---|---|---|
| `backend/app/schemas/stat.py` | 新增 | `VenueUtilizationItem` / `UtilizationData` 响应 DTO，字段对齐契约 10.1 节 |
| `backend/app/services/utilization_service.py` | 新增 | 利用率计算服务（只读，含开放时长展开、区间合并、状态过滤、裁剪） |
| `backend/app/api/admin_stats.py` | 新增 | `GET /api/admin/stats/utilization` 只读接口 |
| `backend/app/main.py` | 修改 | 注册 `admin_stats_router` |
| `backend/tests/test_s7_utilization_api.py` | 新增 | 21 个测试用例（单元 mock + 纯函数 + 真实 MySQL 集成） |
| `docs/API_CONTRACT_V1.md` | 修改 | 10.1 节补充真实权限、数据范围、计算口径与边界条件 |
| `docs/S7_BACKEND_HANDOVER_AUDIT.md` | 修改 | 利用率统计接口标记为已实现 |
| `docs/S7_UTILIZATION_API_REPORT.md` | 新增 | 本报告 |

未改动：`Venue`/`Booking`/`VenueHours` 模型、阶段五/六业务逻辑、历史数据。**无新增数据库迁移**。

---

## 二、接口契约

```
GET /api/admin/stats/utilization
```

**参数**：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `venue_id` | int | 否 | 指定场地（不传则统计授权范围内全部场地） |
| `start_date` | string | 是 | 起始日期（含，`YYYY-MM-DD`） |
| `end_date` | string | 是 | 结束日期（含，`YYYY-MM-DD`） |

**权限**：仅 `COLLEGE_ADMIN` / `VENUE_ADMIN`；学生 403；未登录 401。

**数据范围**（后端强制，不信任前端 `venue_id`）：
- `COLLEGE_ADMIN`：仅 `Venue.college_id == user.college_id`。
- `VENUE_ADMIN`：仅 `Venue.id ∈ venue_admin_scope(user)`。
- `venue_id` 超出授权范围返回 `403`（不泄露存在性）。

**响应示例（脱敏数据）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "utilization": 0.3333,
    "total_booked_minutes": 60,
    "total_open_minutes": 180,
    "by_venue": [
      {
        "venue_id": 1995,
        "venue_name": "演示·自习室 101",
        "utilization": 0.3333,
        "total_booked_minutes": 60,
        "total_open_minutes": 180
      }
    ]
  }
}
```

**错误码**：

| HTTP | code | 场景 |
|---|---|---|
| 401 | 20001 | 未登录或登录态失效 |
| 403 | 20003 | 学生/无权限角色访问；venue_id 越权 |
| 422 | 10002 | 参数校验失败（start_date > end_date 等） |
| 500 | 10500 | 数据库未就绪 |

---

## 三、利用率计算口径

**利用率 = 有效预约时长 / 场地开放时长**（分钟，保留 4 位小数）。

### 分母（`total_open_minutes`）

按 `venue_hours` 展开统计周期内开放时长：
- `weekday` 0=周一…6=周日；**具体星期配置优先于 `weekday IS NULL` 通用配置**（与 availability 服务一致）。
- 同一场地同一天多条开放区间**先合并**，避免重叠重复累计（复用 `_merge_intervals` 逻辑）。
- `close_time <= open_time` 的规则视为跨天/无效，**保守跳过**（不猜测跨天语义）。

### 分子（`total_booked_minutes`）

有效预约时长：
- 有效状态 = `PENDING_APPROVAL` / `PENDING_CHECKIN` / `CHECKED_IN` / `COMPLETED`。
- **排除** `CANCELLED` / `REJECTED` / `NO_SHOW`。
- 预约只计与统计周期 `[start_date, end_date]` **相交**的部分。
- 预约时长进一步**裁剪到开放时段内**，不把开放时间之外的预约计入。

### 除零保护

场地无开放规则或开放时长为 0 时，`utilization` 返回 `0`（不产生除零错误）。

### 边界条件记录（契约未明确，本轮采用的保守方案）

1. **有效预约状态集合**：契约只说「不得统计已取消、已拒绝、爽约」，故有效 = 其余四种正式状态。若后续需仅统计「已完成」预约，需单独确认业务口径。
2. **维护时段**：契约口径只提「场地开放时长」，本轮分母**不额外扣除维护时段**（维护时段本质是开放时间内的临时关闭，且契约未要求）。
3. **跨天开放规则**：`close_time <= open_time` 保守跳过。本项目预约最长 120 分钟且禁止跨天（30008），跨天开放场景极少；若需支持，需单独确认跨天开放语义。

---

## 四、测试结果

新增 `tests/test_s7_utilization_api.py`，**21 个用例全部通过**：

| # | 要求 | 测试用例 | 结果 |
|---|---|---|---|
| 1 | 未登录访问 | `test_requires_login` | ✅ |
| 2 | 学生访问 | `test_student_forbidden` + `test_require_admin_rejects_student` | ✅ |
| 3 | 学院管理员本学院 | `test_college_admin_ok` + `test_college_admin_scopes_own_college` | ✅ |
| 4 | 学院管理员跨学院 | `test_college_admin_scopes_own_college`（v2 不可见） | ✅ |
| 5 | 场地管理员授权场地 | `test_venue_admin_scopes_authorized_venue` | ✅ |
| 6 | 场地管理员未授权场地 | `test_venue_admin_unauthorized_venue`（403） | ✅ |
| 7 | 指定 venue_id | `test_specific_venue_id_calc` | ✅ |
| 8 | 日期范围校验 | `test_date_range_validation`（422） | ✅ |
| 9 | 无预约记录 | `test_no_booking_zero` | ✅ |
| 10 | 无开放规则/分母为零 | `test_open_minutes_no_rules_zero` + `test_utilization_zero_open_no_division` | ✅ |
| 11 | 已取消/拒绝/爽约不计入 | `test_utilization_effective_status_only` | ✅ |
| 12 | 有效预约计算 | `test_specific_venue_id_calc` | ✅ |
| 13 | 跨日期预约 | `test_utilization_cross_day_booking` | ✅ |
| 14 | 跨统计周期预约 | `test_utilization_cross_period_clamp` | ✅ |
| 15 | 预约与开放时间交集 | `test_utilization_clamp_to_open` | ✅ |
| 16 | 多条开放规则不重复累计 | `test_open_minutes_merges_overlap` | ✅ |

**完整后端测试**：`484 passed, 1 skipped`（基线 463 + 新增 21），无阶段五/六回归。

**测试数据清理**：集成测试用 `S7UTIL_` 独立标识，按 ID 精确清理；验证残留为 0（场地 0、预约 0）；不删除历史审计记录。

---

## 五、真实接口验证

- 接口已注册，未登录访问返回 401（`code=20001`）。
- COLLEGE_ADMIN（PTEST_CA_A，college 1）查询本学院返回统一结构；跨学院场地（college 2）不可见。
- VENUE_ADMIN（PTEST_VA_A，授权 venue 1）看不到非授权场地。
- 指定本学院场地查询，正确返回开放时长 180 分钟、预约时长 60 分钟、利用率 0.3333。

---

## 六、遗留问题

1. **admin-web stats 页面前端**仍为占位（`ModulePlaceholder`），后端接口已就绪，可直接接入。
2. **计算口径的潜在业务确认项**（见第三节「边界条件记录」）：有效状态集合、维护时段是否扣减、跨天开放规则三处，当前采用保守方案，如产品侧有不同口径需单独确认后调整。

---

## 七、Git 状态

- 本轮改动**未提交**，等待人工 Review 后按真实贡献者提交。
- 未使用 `git add -A`；未触碰阶段五/六历史代码与受保护本地配置。

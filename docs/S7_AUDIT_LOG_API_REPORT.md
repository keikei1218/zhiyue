# 智约平台 S7-P0-1：管理员操作日志只读查询接口专项报告

生成时间：2026-12-11
任务：补齐缺失的管理员操作日志查询接口 `GET /api/admin/audit-logs`
状态：✅ 已完成（代码 + 测试 + 文档同步，未提交，待人工 Review）

---

## 一、实现文件清单

| 文件 | 操作 | 说明 |
|---|---|---|
| `backend/app/schemas/audit_log.py` | 新增 | `AuditLogItem` / `AuditLogListData` 响应 DTO，字段严格对齐 AuditLog 模型 |
| `backend/app/api/admin_audit_log.py` | 新增 | `GET /api/admin/audit-logs` 只读分页查询接口 |
| `backend/app/main.py` | 修改 | 注册 `admin_audit_log_router` |
| `backend/tests/test_s7_audit_log_api.py` | 新增 | 19 个测试用例（单元 mock + 真实 MySQL 集成） |
| `docs/API_CONTRACT_V1.md` | 修改 | 10.2 节操作日志契约对齐真实实现；接口汇总表同步 |
| `docs/S7_BACKEND_HANDOVER_AUDIT.md` | 修改 | P0-1 标记为已解决，结论同步 |
| `docs/S7_AUDIT_LOG_API_REPORT.md` | 新增 | 本报告 |

未改动：`AuditLog` 模型、所有审计写入服务、阶段五/六业务逻辑、历史数据。

---

## 二、接口契约

```
GET /api/admin/audit-logs
```

**权限**：仅 `COLLEGE_ADMIN` 可访问；场地管理员 `VENUE_ADMIN` 与普通学生 403；未登录 401。

> 权限说明：`AuditLog` 表无场地维度，无法可靠还原日志的场地归属。若开放给场地管理员，将无法按「本场地」过滤，导致跨场地信息泄露。故采取最保守策略——**本接口仅对学院管理员开放**，场地管理员一律 403。

**数据范围**：按「操作者所属学院」过滤——学院管理员只能看到 `operator.college_id == 当前管理员.college_id` 的日志。不信任前端传入的 college_id；操作者已删除（operator_id 为 NULL）的日志对管理员不可见，避免跨院泄露。

**查询参数**（全部可选）：

| 参数 | 类型 | 说明 |
|---|---|---|
| page | int | 页码，默认 1（ge=1） |
| page_size | int | 每页条数，默认 20（1~100） |
| operator_id | int | 操作人 ID |
| action | string | 操作类型 |
| target_type | string | 业务对象类型（user / venue / booking / appeal） |
| target_id | int | 业务对象 ID |
| start_at | datetime | 时间范围起点（含） |
| end_at | datetime | 时间范围终点（含） |

**排序**：`created_at desc, id desc`（最新优先）。

**响应 JSON 示例（脱敏数据）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "id": 3254,
        "operator_id": 3,
        "operator_name": "DEV学院管理员A",
        "action": "venue_create",
        "target_type": "venue",
        "target_id": 1995,
        "detail": "{\"name\": \"演示·自习室 101\"}",
        "ip_address": null,
        "created_at": "2026-12-11T13:30:23"
      }
    ],
    "total": 1957,
    "page": 1,
    "page_size": 20
  }
}
```

**分页字段**：`items`（列表）、`total`（总数）、`page`、`page_size`——与 admin-web 现有列表接口（爽约名单、用户列表）结构一致。

**错误码**：

| HTTP | code | 场景 |
|---|---|---|
| 401 | 20001 | 未登录或登录态失效 |
| 403 | 20003 | 场地管理员 / 学生 / 无权限角色访问 |
| 500 | 10500 | 数据库未就绪（服务暂时不可用） |

**字段说明**：`detail` 为 JSON 文本，写入时已确保不含密码/Token/AppSecret/JWT 等敏感字段；`ip_address` 写入端当前未统一填充，可能为 null；`operator_name` 通过 relationship 冗余返回，操作者删除时为 null。

---

## 三、设计说明

### 数据范围过滤的取舍

`AuditLog` 表无 `college_id` / `venue_id` 字段（追加式审计，不虚构字段）。本轮采用**按操作者学院过滤**：`outerjoin(User, AuditLog.operator_id == User.id).filter(User.college_id == user.college_id)`。

理由：
- 管理端操作日志本质是「谁在哪个学院做了什么」，操作者归属即数据范围；
- 不新增字段、不改表结构、不迁移，符合「不虚构字段」「复用现有模型」要求；
- 操作者被删除（SET NULL）的日志不归属任何学院，对管理员不可见，偏保守安全。

### 场地管理员为何不开放（权限边界 Review 结论）

`AuditLog` 无场地维度，且 `target_type` / `target_id` 是「操作对象」而非日志自身归属，
不同 action 的对象语义不同（user / venue / booking / appeal 等），且对象可能已删除，
**无法从现有字段可靠还原某条日志对应的场地**。若强行开放给场地管理员，只能退化为
「按操作者所属学院过滤」，会让场地管理员看到全院日志，造成跨场地信息泄露。

因此按任务「不得猜测归属、采用最保守权限策略」要求，本接口**仅对学院管理员开放**，
场地管理员返回 403。此限制已在 `API_CONTRACT_V1.md` 10.2 节与权限矩阵中同步。

### 敏感信息保护

- 响应仅返回模型已有字段，`operator_name` 为姓名（非敏感），`detail` 写入时已过滤密码/token/secret；
- 测试 `test_no_sensitive_fields_in_response` 断言响应中不含 password/token/secret/jwt/password_hash。

---

## 四、测试结果

新增 `tests/test_s7_audit_log_api.py`，**19 个用例全部通过**，覆盖任务要求的 10 项 + 场地管理员拒绝场景：

| # | 要求 | 测试用例 | 结果 |
|---|---|---|---|
| 1 | 学院管理员正常查询 | `test_admin_list_ok`（真实 MySQL） | ✅ |
| 2 | 学院管理员分页查询 | `test_admin_pagination`（真实 MySQL） | ✅ |
| 3 | 普通学生访问被拒绝 | `test_student_forbidden`（真实 MySQL）+ `test_require_admin_rejects_student`（mock） | ✅ |
| 4 | 场地管理员访问被拒绝 | `test_venue_admin_forbidden`（真实 MySQL）+ `test_require_admin_rejects_venue_admin`（mock） | ✅ |
| 5 | 未登录访问被拒绝 | `test_requires_login`（真实 MySQL） | ✅ |
| 6 | 超出授权范围不可见 | `test_cross_college_data_invisible`（真实 MySQL）+ `test_list_audit_logs_filters_by_operator_college`（mock） | ✅ |
| 7 | 时间范围筛选 | `test_time_range_filter`（真实 MySQL） | ✅ |
| 8 | 操作类型筛选 | `test_action_filter`（真实 MySQL） | ✅ |
| 9 | 不存在的业务对象查询 | `test_target_type_and_id_filter`（真实 MySQL） | ✅ |
| 10 | 敏感字段不出现 | `test_no_sensitive_fields_in_response` + `test_to_item_fields_no_sensitive` | ✅ |
| 11 | 查询不改库 | `test_query_does_not_modify_records`（真实 MySQL） | ✅ |

**完整后端测试**：`462 passed, 1 skipped`（原 444 + 新增 19，其中 1 个用例含多断言），无回归。

### 真实接口验证（curl）

- 演示学院管理员（DEMOADMINA）查询 → code=0，统一分页结构，total=0（演示学院暂无日志，符合预期）。
- DEV 学院管理员（DEVADMINA，college=1）查询 → total=1957，返回 venue_create/venue_publication_change 等真实审计，operator_name 正确。
- 学生访问 → HTTP 403；未登录 → HTTP 401。
- `action=venue_create` → total=80；`target_type=user` → total=169；未来时间范围 → total=0（筛选真实生效）。

---

## 五、admin-web logs 页面接入要点

后端接口已就绪，前端接入只需：

1. **API 地址**：`GET /api/admin/audit-logs`（相对 admin-web 的 axios baseURL）。
2. **请求**：携带 Bearer token；可选 query 参数见第二节。
3. **响应**：`res.data.data.items`（列表）、`res.data.data.total`（总数）、`page` / `page_size`。
4. **字段映射**：`operator_name`（操作人）、`action`（操作类型）、`target_type` / `target_id`（对象）、`detail`（JSON 文本，需 `JSON.parse` 后展示摘要）、`created_at`（时间）。
5. **错误处理**：401 → 跳登录；403 → 提示无权限。

本轮不要求完成 logs 页面实现，仅保证接口可用。

---

## 六、遗留问题与边界

1. **操作日志前端页面**（admin-web `logs`）仍为占位，属 7-F 范畴，后端已就绪。
2. **`ip_address` 未统一填充**：现有审计写入服务多数未记录来源 IP，该字段多为 null。属既有现象，非本轮引入；如需在日志页展示 IP，需在后续审计写入处统一补录（不在本轮范围）。
3. **场地管理员不可访问本接口**：因 `AuditLog` 无场地维度，无法可靠还原日志的场地归属。若未来需要场地管理员查看本场地操作日志，需在 `AuditLog` 增加冗余 `venue_id` / `college_id` 字段 + 迁移并回填历史数据（本轮明确不做，避免扩大改动）。
4. **测试插入的 S7T 标识审计日志不删除**：审计日志为追加式不可删记录，测试用 `S7T_TEST_SUSPEND` 标识 + 精确时间窗口隔离，不主动删除，避免污染历史断言。

---

## 七、Git 状态

- 本轮改动**未提交**，等待人工 Review 后按真实贡献者提交。
- 未使用 `git add -A`；未触碰阶段五/六历史代码与受保护本地配置。

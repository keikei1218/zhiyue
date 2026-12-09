# S4-1 API_CONTRACT_V2 草案（预约域）

> 状态：**草案，待评审**；未合入 `docs/API_CONTRACT_V1.md`，不作为既成契约
> 版本：S4-1-D2 / 2026-12-09
> 定位：**增量修订稿**。V1 其余章节（登录、场地管理、统计、日志、申诉等）保持不变，本文只给变更部分可直接替换的正文。

---

## 1. 变更清单

| # | 变更类型 | V1 现状 | V2 草案 | 依据 |
|---|---|---|---|---|
| 1 | **路径替换** | `GET /api/venues/{venue_id}/availability?date=`（V1 §3.3，`docs/API_CONTRACT_V1.md:297-329`） | `GET /api/venues/available?date=`（支持容量/设备/时段筛选、分页） | 已批准 Q1 |
| 2 | **路径删除** | — | 不再提供 `/api/venues/{venue_id}/availability`，避免两套空档语义 | 已批准 Q1 |
| 3 | **请求字段新增** | `POST /api/bookings` 仅 `venue_id/start_at/end_at`（V1:339-347） | 增加 `expected_participants`、`activity_type`、`has_external_participants`、`requested_equipment` | 已批准 Q2 |
| 4 | **响应字段新增** | V1 §4.2 预约对象 **12 个字段**（`docs/API_CONTRACT_V1.md:391-406`，逐项为 `id`/`booking_no`/`venue_id`/`venue_name`/`user_id`/`start_at`/`end_at`/`status`/`check_in_at`/`actual_end_at`/`credit_deduction`/`created_at`） | 增至 **19 个字段**：原 12 + 5 个特殊字段 + `approval` 子对象 + `updated_at` | 已批准 Q2 / Q4 |
| 5 | **路径确认** | `GET /api/bookings`（V1 §4.2） | 保持 `/api/bookings`，**不新增** `/api/bookings/my` | 已批准 Q10 |
| 6 | **审批口径** | V1 §5 仅给列表与动作 | 明确最小审批范围、复核规则、审计 | 已批准 Q4 |
| 7 | **错误码新增** | 30001–30015（V1:1102-1118，已核对 `core/codes.py:38-57` 无 30016 及以上） | 增加 30016 `CAPACITY_EXCEEDED`、30017 `ACCOUNT_SUSPENDED`、30018 `RULE_INPUT_INVALID`，三者**统一为 HTTP 400** | 本文 §9（**待批准**） |
| 8 | **路由注册顺序约束** | — | `/venues/available` 必须在 `/venues/{venue_id}` **之前**注册 | 实现约束，见 §2.5 |

### 1.1 明确不做

- 不新增 `GET /api/bookings/my`；
- 不新增 `GET /api/admin/bookings`（V1 §9.3 的管理端列表仍留待阶段七，阶段四只做待审批）；
- 不新增 `EXPIRED` 状态、审批超时、附件上传；
- 不改变 V1 已冻结的响应信封、分页、时间格式、登录方式。

---

## 2. §3.3 替换稿：空档查询

### 2.1 请求

```
GET /api/venues/available?date=2026-12-10&capacity_min=10&equipment=PROFESSIONAL_AUDIO&page=1&page_size=20
```

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `date` | string | 是 | 查询日期 `YYYY-MM-DD` |
| `start_time` | string | 否 | 当日筛选起点 `HH:MM`，须与 `end_time` 同时提供 |
| `end_time` | string | 否 | 当日筛选终点 `HH:MM`，须晚于 `start_time` |
| `capacity_min` | int | 否 | 最小容量；仅返回 `venues.capacity >= capacity_min` 的场地，`capacity` 为 NULL 的场地**不返回**（未配置容量不能声称满足） |
| `equipment` | string（可重复） | 否 | 需要的设备类型，值必须 ∈ `EQUIPMENT_TYPES`；语义见 §2.4 |
| `page` / `page_size` | int | 否 | 默认 1 / 20，`page_size` 上限 100（与 V1 全局分页一致） |

**权限（D-7 待负责人确认，确认前按推荐口径实现）**：推荐**公开只读、无需登录**（与 `GET /api/venues` 一致）；带 Token 不改变结果。响应**不含任何个人数据**（只有场地与时段），因此公开不构成隐私问题。
若 D-7 改为「要求登录」，本接口需加 `Depends(get_current_user)`，小程序未登录时的首页空档预览将不可用——该影响需一并评估，**不得单方面改动**。

### 2.2 响应

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "date": "2026-12-10",
    "window": {
      "now": "2026-12-09T10:00:00",
      "latest_bookable_at": "2026-12-12T10:00:00"
    },
    "items": [
      {
        "venue_id": 1,
        "name": "研讨室A",
        "location": "图书馆3层",
        "capacity": 12,
        "college_id": 1,
        "college_name": "计算机学院",
        "slots": [
          {"start_at": "2026-12-10T08:00:00", "end_at": "2026-12-10T10:00:00"},
          {"start_at": "2026-12-10T14:00:00", "end_at": "2026-12-10T17:30:00"}
        ],
        "available_minutes": 330,
        "rule_hint": {
          "rule_types": ["SPECIAL_EQUIPMENT"],
          "requires_approval_possible": true
        }
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

字段说明：

| 字段 | 类型 | 说明 |
|---|---|---|
| `window.now` | string | 本次查询的服务端当前时间（北京时间，秒级） |
| `window.latest_bookable_at` | string | `now + 72h`，即最早不可预约时刻 |
| `slots[]` | array | **30 分钟刻度合并后的连续可预约区间**，按开始时间升序；空数组的场地不返回 |
| `available_minutes` | int | `slots` 总分钟数，便于前端直接展示/排序 |
| `rule_hint.rule_types` | array | 该场地**已启用**的规则类型（静态信息，不含本次输入判定） |
| `rule_hint.requires_approval_possible` | bool | 是否存在启用规则（`true` 表示提交后可能进入 `PENDING_APPROVAL`） |

### 2.3 计算口径（必须与服务端后续校验一致）

1. **星期映射**：`date` 的 `weekday()`（周一 = 0），与 `venue_hours.weekday` 语义一致（`models/venue.py:59-60`，前端 `WEEKDAYS` 同源）。
2. **开放时间选取**：该星期有具体配置则用具体配置；否则用 `weekday IS NULL` 的每天通用配置；两者皆无 → 该场地无空档。配置层已禁止两者混用（`schemas/venue.py:146-149`）。
3. **30 分钟网格**：在每个开放区间 `[open, close)` 内按 30 分钟切分；同一场地相邻区间先合并（如 `08:00-12:00` + `12:00-14:00` 视为连续）。
4. **72 小时窗口**：仅保留满足 `now <= slot_start` 且 `slot_start <= now + 72h` 的时段；当天已过去的时段剔除。
5. **维护窗口剔除**：与 `venue_maintenance` 任一段半开区间重叠即剔除（`booking.start < m.end AND booking.end > m.start`，与 `venues.py:485-498` 同口径）。
6. **占用剔除**：与活跃预约重叠即剔除；活跃状态集合固定为 `PENDING_APPROVAL / PENDING_CHECKIN / CHECKED_IN`（`venues.py:70`，不得另定义）。
7. **场地状态**：仅返回 `venues.status = 'ENABLED'` 的场地（A4-02）。
8. **只读**：本接口不加锁、不写库、不占位（A4-04）；提交预约时服务端以 §3 规则全量复核。

### 2.4 `equipment` 参数语义（**唯一解释，不得改写成能力过滤**）

`venues` 表**没有设备能力字段**（`models/venue.py:10-33` 只有 `name/location/status/college_id/capacity/description`），因此系统**无法回答**「这个场地有没有专业音响」。

本草案将 `equipment` **定义死**为：

> 筛选「**对该设备类型设有启用中的特殊设备审批条件**」的场地，即：使用此类设备需要走审批。

**不是**：「场地已配备该设备」。这两种语义在数据库里没有交集，混用会让用户看到「有音响」却被拒绝使用。

- 命中条件：存在 `venue_special_rules.rule_type = 'SPECIAL_EQUIPMENT' AND is_enabled = 1`，且 `JSON_EXTRACT(config, '$.equipment_types')` 与请求集合**有交集**。
- 请求值必须 ∈ `EQUIPMENT_TYPES`（`core/special_rules.py:34-38`），非法值按 §2.6 返回 `422 / 10002`。

**前端文案约定（避免误导用户）**：

| 位置 | 必须写 | 禁止写 |
|---|---|---|
| 小程序筛选面板 | 「需要特殊设备（需审批）」 | 「设备配备」「已配备专业音响」 |
| 结果列表标签 | 「含特殊设备审批条件」 | 「有音响」「设备齐全」 |
| 场地详情 | 「使用该类设备需管理员审批」 | 「本场地配备……」 |

**明确不做**：不新增 `venues` 设备能力字段、不新增迁移、不虚构「设备清单」数据。若产品真实意图是能力过滤，须列入 D-4 由负责人裁定后另立设计与迁移。

### 2.5 实现约束：路由注册顺序

`venues.py:190` 已存在 `@router.get("/venues/{venue_id}")` 且 `venue_id: int`。若把 `/venues/available` 注册在其后，FastAPI 会先匹配 `{venue_id}` 并因 `"available"` 不是整数返回 422。

**冻结要求**：`GET /venues/available` 的声明必须位于 `GET /venues/{venue_id}` 之前（建议紧接 `list_venues` 之后），并在测试中用 `GET /api/venues/available` 直接断言 200 而非 422。

### 2.6 错误码

| 场景 | HTTP | code |
|---|---|---|
| `date` 格式非法 / `start_time >= end_time` / `equipment` 非法枚举 | 422 | 10002 |
| `date` 早于今天或晚于 `now+72h` | 400 | 30005 `WINDOW_EXCEEDED` |
| `page/page_size` 越界 | 422 | 10002 |

---

## 3. §4.1 创建预约

### 3.1 请求

```
POST /api/bookings
Authorization: Bearer <token>
```

**示例 A：场地未启用任何特殊规则（普通预约）**

```json
{
  "venue_id": 1,
  "start_at": "2026-12-10T14:00:00",
  "end_at": "2026-12-10T15:00:00"
}
```

**示例 B：场地启用了人数与设备规则，且本次命中（进入审批）**

```json
{
  "venue_id": 1,
  "start_at": "2026-12-10T14:00:00",
  "end_at": "2026-12-10T15:00:00",
  "expected_participants": 40,
  "activity_type": "ACADEMIC_LECTURE",
  "has_external_participants": true,
  "requested_equipment": ["PROFESSIONAL_AUDIO"]
}
```

> 两个示例对应两种不同场地配置，**不可混用**。下文响应示例与之一一对应，请求值与响应回显必须完全一致。

| 字段 | 类型 | 必填 | 说明 | 取值非法时 |
|---|---|---|---|---|
| `venue_id` | int | 是 | 场地 ID | 422 / `10002` |
| `start_at` | string | 是 | **`YYYY-MM-DDTHH:mm:ss`**，北京时间墙钟，不带 `Z`、不带偏移；30 分钟刻度 | 422 / `10002` |
| `end_at` | string | 是 | 同上，须晚于 `start_at` | 422 / `10002` |
| `expected_participants` | int \| null | 条件必填 | 场地启用 `PARTICIPANTS_THRESHOLD` 时必填；`1 ≤ x ≤ 10000`；与 `capacity` 关系见下文「遗留」 | 越界 → 400 / `30018`；超容量 → 400 / `30016` |
| `activity_type` | str \| null | 条件必填 | 场地启用 `ACTIVITY_TYPE` 时必填；∈ `ACTIVITY_TYPES` 四值 | 400 / `30018` |
| `has_external_participants` | bool \| null | 条件必填 | 场地启用 `EXTERNAL_PARTICIPANTS` 时必填；`null` ≠ `false` | 400 / `30018` |
| `requested_equipment` | string[] \| null | 条件必填 | 场地启用 `SPECIAL_EQUIPMENT` 时必填，**允许 `[]`**；元素 ∈ `EQUIPMENT_TYPES`，去重后 ≤ 4 | 400 / `30018` |

**禁止提交的字段**：`matched_rules`、`status`、`booking_no`、`user_id`、`approval`、`credit_deduction` —— 一律由服务端生成。若 Schema 采用 `extra="forbid"`，提交即 422 / `10002`（推荐）；否则静默忽略，但**绝不写入**。

**「条件必填」的三态判定**（详见模型冻结方案 §3.1.1）：

| 提交形态 | 场地启用对应规则时 | 场地未启用时 |
|---|---|---|
| 键缺失 | 400 / `30018` | 允许，存 NULL |
| 显式 `null` | 400 / `30018`（`expected_participants` / `activity_type` / `requested_equipment` 同此） | 允许，存 NULL |
| 显式 `false`（仅布尔字段） | 允许，参与判定（不命中） | 允许 |
| 显式 `[]`（仅设备字段） | 允许，参与判定（不命中） | 允许 |

> **遗留（D-10，未决）**：若场地配置了 `capacity` 但未启用人数规则，且请求未填 `expected_participants`，当前规则会跳过容量校验，存在超员绕过。是否改为「`capacity` 非空即无条件必填」待负责人裁定，**确认前按现状描述，不得自行收紧或放宽**。

### 3.2 响应

**响应 A（对应示例 A：未命中，`PENDING_CHECKIN`）**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "booking_no": "B20261210-000001",
    "venue_id": 1,
    "venue_name": "研讨室A",
    "user_id": 5,
    "start_at": "2026-12-10T14:00:00",
    "end_at": "2026-12-10T15:00:00",
    "status": "PENDING_CHECKIN",
    "expected_participants": null,
    "activity_type": null,
    "has_external_participants": null,
    "requested_equipment": null,
    "matched_rules": null,
    "approval": null,
    "check_in_at": null,
    "actual_end_at": null,
    "credit_deduction": null,
    "created_at": "2026-12-09T10:00:00",
    "updated_at": "2026-12-09T10:00:00"
  }
}
```

**响应 B（对应示例 B：命中 2 条规则，`PENDING_APPROVAL`）**

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1002,
    "booking_no": "B20261210-000002",
    "venue_id": 1,
    "venue_name": "研讨室A",
    "user_id": 5,
    "start_at": "2026-12-10T14:00:00",
    "end_at": "2026-12-10T15:00:00",
    "status": "PENDING_APPROVAL",
    "expected_participants": 40,
    "activity_type": "ACADEMIC_LECTURE",
    "has_external_participants": true,
    "requested_equipment": ["PROFESSIONAL_AUDIO"],
    "matched_rules": {
      "version": 1,
      "evaluated_at": "2026-12-09T10:00:00",
      "rule_set_size": 3,
      "rules": [
        {
          "rule_id": 12,
          "rule_type": "PARTICIPANTS_THRESHOLD",
          "config": {"min_participants": 30},
          "basis": {"field": "expected_participants", "operator": ">=", "value": 40}
        },
        {
          "rule_id": 13,
          "rule_type": "SPECIAL_EQUIPMENT",
          "config": {"equipment_types": ["PROFESSIONAL_AUDIO"]},
          "basis": {"field": "requested_equipment", "operator": "intersects", "value": ["PROFESSIONAL_AUDIO"]}
        }
      ]
    },
    "approval": null,
    "check_in_at": null,
    "actual_end_at": null,
    "credit_deduction": null,
    "created_at": "2026-12-09T10:00:00",
    "updated_at": "2026-12-09T10:00:00"
  }
}
```

要点：

1. **回显一致**：`has_external_participants`、`requested_equipment`、`activity_type`、`expected_participants` 必须与请求等值，不做任何转换或默认填充。
2. **命中 ⇒ `PENDING_APPROVAL` + `matched_rules` 非空**；未命中 ⇒ `PENDING_CHECKIN` + `matched_rules = null`。二者不可交叉。
3. `booking_no` 示例值 **仅为示意**，Q5 编号格式尚未批准（见《剩余决策问题清单》Q5），实现时以批准的格式为准。
4. HTTP 状态统一 `200`（与 V1 现有实现一致，不引入 201）。

### 3.3 服务端校验顺序（固定，保证错误码可预测）

严格按下列顺序执行，命中即返回，不继续后续校验：

| 序 | 校验 | 失败 HTTP / code |
|---|---|---|
| 1 | 登录态（`get_current_user`） | 401 / 20001 |
| 2 | 参数**结构与类型**（Pydantic；**不含枚举取值**） | 422 / 10002 |
| 3 | 场地存在 | 404 / 10004 |
| 4 | 场地 `ENABLED` | 400 / 30007 |
| 5 | 时间基础合法性：`end_at > start_at`、同日、30 分钟刻度、30 ≤ 时长 ≤ 120 | 400 / 30009 / 30008 / 30001 / 30002 / 30003 |
| 6 | 72 小时窗口与不得早于当前：`now <= start_at <= now + 72h` | 400 / 30006 / 30005 |
| 7 | 完整落在当日开放时段内（合并相邻区间后判断包含） | 400 / 30009 |
| 8 | 与维护窗口无重叠 | 400 / 30007 |
| 9 | 与同场地活跃预约无重叠（半开区间） | 400 / 30004 |
| 10 | 当前用户有效预约数 < 2（`PENDING_APPROVAL`/`PENDING_CHECKIN`/`CHECKED_IN` 计入） | 400 / 30010 |
| 11 | 信用停权（`suspended_until > now`）**（Q6 待确认，确认前不实现）** | 400 / 30017 |
| 12 | 容量：`expected_participants <= capacity`（capacity 非空时） | 400 / 30016 |
| 13 | 规则入参完整性与合法性（§3.1） | 400 / 30018 |
| 14 | 规则匹配 → 决定 `status` 与 `matched_rules` | — |

顺序理由：先做与数据库状态无关的时间校验（便宜且错误更明确），再做资源占用类校验（需要查询/锁），最后做规则判定（需要读规则）。该顺序一经确认即写入测试用例断言。

**错误码分层（避免同一错误两套口径）**：

- 第 2 步只负责「JSON 结构/字段类型」→ `422 / 10002`。
- 第 12、13 步负责「业务取值」→ `400 / 30016`、`400 / 30018`。
- 因此 `activity_type` 传了非法字符串（如 `"LECTURE"`）属第 13 步 `30018`，**不是** 422；传了数字属第 2 步 422。这一区分必须写进测试用例（各一条）。
- 第 11 步（停权）**Q6 未确认前不实现**；第 12 步的容量口径受 **D-10 未决**影响。两者若变更，只改实现不改顺序。

### 3.4 事务与并发（**已修正**，详见 Q7）

**先纠正一个此前写错的前提**：原草案要求「场地行 `FOR UPDATE` 必须是事务第一条语句」。这在当前代码结构下**做不到**，因为认证依赖 `get_current_user` 在进入路由前已经执行了 `db.get(User, user_id)`（`api/deps.py:52`），SQLAlchemy 随即 autobegin。本轮实测：调用前 `session.in_transaction()` 为 `False`，调用后为 `True`；连接隔离级别为 `REPEATABLE READ`。

因此事务在业务代码开始时**已经开启，且 REPEATABLE READ 快照已在第一次一致性读时建立**。后续所有普通 `SELECT` 都可能读到过期数据。可执行方案：

```text
-- 会话已由认证依赖开启（RR），此处不再"开事务"
SELECT ... FROM venues WHERE id = :venue_id FOR UPDATE;            -- ① 当前读 + 场地互斥
SELECT 1 FROM bookings
 WHERE venue_id = :venue_id
   AND status IN ('PENDING_APPROVAL','PENDING_CHECKIN','CHECKED_IN')
   AND start_at < :end_at AND end_at > :start_at
 FOR UPDATE;                                                       -- ② 也必须是当前读
INSERT bookings (...);
INSERT audit_logs (...);
COMMIT;
```

三条硬性要求：

1. **冲突查询必须带 `FOR UPDATE`**（或 `LOCK IN SHARE MODE`），不能是普通 `SELECT`。锁定读在 InnoDB 里总是读最新已提交版本，能跳过认证阶段建立的旧快照；普通 `SELECT` 会沿用旧快照，导致两个请求都判定「无冲突」。
2. **场地行锁提供同场地串行**：实测两个会话同时 `SELECT venues ... FOR UPDATE NOWAIT`，第二个立即报 `(3572, 'Statement aborted because lock(s) could not be acquired immediately')`。故方案在锁语义上成立（本轮只验证了互斥，**未验证 50 并发业务结果**）。
3. **锁序全局固定**：场地行 → 预约行，禁止反向。审批与创建共用同一把场地锁，避免「审批通过与新建同时成功」。

补充实现细节：

- 场地行锁用 `db.execute(select(Venue).where(...).with_for_update(), execution_options={"populate_existing": True})` 取回**最新**场地行，避免 identity map 中的旧对象掩盖「刚被停用」。
- `get_db` 只 `close()` 不 `commit()`（`core/database.py:62-68`），事务提交由服务层显式 `db.commit()`，失败 `db.rollback()`。
- 若后续评估认为 RR 快照风险过大，备选是**连接级 `READ COMMITTED`**，但需在 Engine 或会话建立时统一设置并全量回归，不在本阶段默认采用（见 Q7）。

冲突失败返回 `30004`，不写任何数据（A4-16）。**并发结论以 S4-7 实测为准，届时才可写「已通过」。**

### 3.5 错误码汇总

| 码 | 场景 |
|---|---|
| 30001 / 30002 / 30003 | 刻度 / 时长过短 / 超 120 分钟 |
| 30004 | 时段冲突（含并发失败） |
| 30005 / 30006 | 超 72 小时 / 早于当前 |
| 30007 | 场地停用或落在维护窗口 |
| 30008 / 30009 | 跨天 / 时间非法或不在开放时段 |
| 30010 | 有效预约已达 2 条 |
| 30016 / 30017 / 30018 | 超容量 / 停权 / 规则入参缺失或非法（新增，待批准） |

---

## 4. §4.2 我的预约列表与详情

### 4.1 列表

```
GET /api/bookings?status=PENDING_CHECKIN&page=1&page_size=20
Authorization: Bearer <token>
```

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `status` | string | 否 | 7 状态之一；非法值 422 |
| `page` / `page_size` | int | 否 | 默认 1 / 20，上限 100 |

**权限**：登录用户；`user_id` **只能取自 Token**。**不接受** `user_id` 查询参数（传了也忽略或被 422 拒绝，实现须显式拒绝未知参数以免误用）。

响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [ { "...BookingDetail..." } ],
    "total": 3,
    "page": 1,
    "page_size": 20
  }
}
```

排序：`start_at DESC, id DESC`（最近预约优先）。`items` 使用 §8 的统一 `BookingDetail` 结构。

### 4.2 详情

```
GET /api/bookings/{booking_id}
Authorization: Bearer <token>
```

| 结果 | 条件 | HTTP / code |
|---|---|---|
| 本人 | `booking.user_id == 当前用户` | 200 |
| 他人预约（学生） | 非本人且无管理角色 | **403 / 20003**（不区分「不存在」与「非本人」，避免探测） |
| 不存在 | 无此 ID | 404 / 10004 |
| 管理员 | 场地管理员（本场地）/ 学院管理员（本院） | 200，与契约权限矩阵一致 |

> A4-08 要求「仅返回当前用户数据、不可越权读取他人预约」，以 403 断言。

---

## 5. §4.3 取消预约

```
POST /api/bookings/{booking_id}/cancel
Authorization: Bearer <token>
```

请求体：无（空对象可接受，字段一律忽略）。

### 5.1 校验与状态

| 序 | 校验 | 失败 |
|---|---|---|
| 1 | 登录 | 401 / 20001 |
| 2 | 预约存在 | 404 / 10004 |
| 3 | 本人操作（管理员代取消不在阶段四范围） | 403 / 20003 |
| 4 | 状态 ∈ {`PENDING_CHECKIN`}（`PENDING_APPROVAL` 是否允许见 D-1） | 400 / 30011 |
| 5 | 当前时间早于 `start_at` | 400 / 30011（开始后不允许普通取消，V1:459） |

### 5.2 扣分计算（服务端时间，边界含等号）

| 条件 | `credit_deduction` | 说明 |
|---|---|---|
| `now <= start_at - 30min` | `0` | 不扣分 |
| `start_at - 30min < now < start_at` | `5` | 扣 5 分 |
| `now >= start_at` | — | 拒绝（30011） |

响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "CANCELLED",
    "credit_deduction": 5,
    "credit_change": -5
  }
}
```

响应中两个字段必须区分清楚（Q3 待确认前的口径，**不得混用**）：

| 字段 | 含义 | 计算方式 |
|---|---|---|
| `credit_deduction` | 业务**名义**扣分，落库到 `bookings.credit_deduction` | 按上表 0 / 5 |
| `credit_change` | 账户**实际**变化值（可能因 0–100 上下限裁剪而小于名义值） | `credit_service` 返回的 `actual_change` |

> 例：用户当前 3 分，晚取消名义扣 5 分，裁剪后实际只扣 3 分 → `credit_deduction = 5`、`credit_change = -3`。
> 前端提示文案应使用 `credit_change`（真实影响），`credit_deduction` 仅用于业务解释与审计。
> `credit_change` 的落地依赖 Q3 积分服务边界；**Q3 未确认前不实现 `credit_records` 写入**，但响应字段名与语义先冻结，避免联调返工。

---

## 6. §6.2 提前结束

```
POST /api/bookings/{booking_id}/finish
Authorization: Bearer <token>
```

| 序 | 校验 | 失败 |
|---|---|---|
| 1 | 登录 | 401 / 20001 |
| 2 | 预约存在 | 404 / 10004 |
| 3 | 本人操作 | 403 / 20003 |
| 4 | 状态 == `CHECKED_IN`（隐含已签到、已开始） | 400 / 30011 |
| 5 | `now < end_at`（仍在原定结束时间之前；到达或超过 `end_at` 应走正常完成，不接受 `finish`） | 400 / 30011 |

行为：`status = COMPLETED`、`actual_end_at = now`（真实时刻，不裁剪到 `end_at`）、信用 `+5`（Q3 边界待确认）、释放剩余时段（后续同场地预约查询自然可见）。

`actual_end_at` 的约束（写入层保证，测试断言）：

- `actual_end_at` 非空；
- `check_in_at < actual_end_at`（先签到才开始）；
- `actual_end_at < end_at`（`finish` 的本义是「提前」结束；等于 `end_at` 时属正常完成，由阶段五/六结算）。

响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "COMPLETED",
    "actual_end_at": "2026-12-10T14:40:00",
    "credit_change": 5
  }
}
```

> **命名统一说明**：取消与结束统一使用 `credit_change`（带符号整数），**不再使用** V1 §6.2 的 `credit_added`。二者语义重叠且符号相反，保留两个名字会让前端写两套逻辑。V1 的替换记录见 §13。

> **可测性说明（必须如实记录）**：`CHECKED_IN` 由签到产生，签到属阶段五。阶段四内 `finish` 无法通过自身流程到达，验收 A4-10 需**直接构造 `CHECKED_IN` 数据**（测试夹具写库）或在阶段五联调时补测。该限制写入阶段四验收报告，不视为阶段四失败。

---

## 7. §5 预约审批（最小范围）

### 7.1 待审批列表

```
GET /api/admin/bookings/pending?venue_id=1&page=1&page_size=20
Authorization: Bearer <token>
```

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `venue_id` | int | 否 | 进一步限定单一场地；必须在权限范围内 |
| `page` / `page_size` | int | 否 | 默认 1 / 20，上限 100 |

**权限与范围**：

| 角色 | 可见范围 | 无管理角色 |
|---|---|---|
| `COLLEGE_ADMIN` | `venues.college_id = user.college_id` 的场地 | 403 / 20003 |
| `VENUE_ADMIN` | `scopes.venue_admin_scope(user)` 内场地，**空集合返回空列表**（不 403） | — |

排序：`start_at ASC, id ASC`（先到期的先审）。响应 `items` 为 `BookingDetail` + `applicant` 子对象：

```json
{
  "id": 1001,
  "booking_no": "B20261210-000001",
  "venue_id": 1,
  "venue_name": "研讨室A",
  "start_at": "2026-12-10T14:00:00",
  "end_at": "2026-12-10T15:00:00",
  "status": "PENDING_APPROVAL",
  "expected_participants": 40,
  "activity_type": "ACADEMIC_LECTURE",
  "has_external_participants": true,
  "requested_equipment": ["PROFESSIONAL_AUDIO"],
  "matched_rules": { "...": "..." },
  "applicant": {
    "name": "张同学",
    "student_no_masked": "2024****11"
  },
  "created_at": "2026-12-09T10:00:00"
}
```

脱敏规则（**D-8 待负责人确认，确认前按此实现但不视为冻结**）：`student_no` 保留前 4 位与后 2 位，中间以 `****` 代替；长度不足 6 位时仅显示前 2 位 + `****`。数据源为 `users.student_no`（`models/user.py:22`）。

**不返回**：`phone`（`models/user.py:30`）、`password_hash`、其他学院以外的个人信息（权限矩阵「最小必要、脱敏」）。`applicant.name` 是否也需脱敏由 D-8 一并裁定；当前按「审批人需要辨认申请人」保留完整姓名。

### 7.2 审批动作

```
POST /api/admin/bookings/{booking_id}/approve
Authorization: Bearer <token>
```

```json
{
  "decision": "APPROVE",
  "comment": "同意预约"
}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `decision` | string | 是 | `APPROVE` / `REJECT`（Pydantic `Literal`，非法值 422） |
| `comment` | string \| null | **D-5 待确认**：推荐「驳回时必填」；确认前按「驳回必填」实现草案，但不得写成已冻结规则 | ≤ 255 字符（`bookings.approve_comment` 列宽） |

### 7.3 校验顺序

| 序 | 校验 | 失败 |
|---|---|---|
| 1 | 登录 | 401 / 20001 |
| 2 | 角色与场地范围（`_check_venue_scope` 同口径，`venues.py:299-315`） | 403 / 20003 |
| 3 | 预约存在 | 404 / 10004 |
| 4 | 状态 == `PENDING_APPROVAL` | 400 / 30011 |
| 5 | 场地仍 `ENABLED` | 400 / 30007 |
| 6 | 仍在开放时段内 | 400 / 30009 |
| 7 | 与维护窗口无重叠 | 400 / 30007 |
| 8 | 与其他活跃预约无重叠（**排除自身** `id != :id`） | 400 / 30004 |
| 9 | `start_at` 仍未过期（`start_at > now`） | 400 / 30006 |
| 10 | 写入审批结果 | — |

**A4-12 的落点**：第 5–9 项即「审批通过前重新复核开放、维护与冲突」；必须在同一事务内**先取场地行锁、再取预约行锁**后重新查询，不得复用创建时的判断结果。

具体锁与读法（与创建一致，见 §3.4）：

```text
-- 会话已由认证依赖开启（RR）
SELECT ... FROM venues   WHERE id = :venue_id   FOR UPDATE;   -- ① 场地行，当前读
SELECT ... FROM bookings WHERE id = :booking_id FOR UPDATE;   -- ② 预约行，当前读
-- 复核开放/维护/停用：读 venue 用 populate_existing 取最新值
-- 复核冲突：SELECT 1 FROM bookings WHERE venue_id=:vid AND id <> :bid
--           AND status IN (活跃三态) AND start_at < :end AND end_at > :start
--           FOR UPDATE;                                      -- ③ 必须当前读且排除自身
```

第 8 项「排除自身」必须写进 SQL（`id != :booking_id`），否则一条预约永远与自己冲突。第 5–9 项任一项失败即返回对应业务码，**不写审批字段、不写审计**（与 A4-16 的「失败不留痕」口径一致）。

### 7.4 写入字段与审计

| 字段 | APPROVE | REJECT |
|---|---|---|
| `status` | `PENDING_CHECKIN` | `REJECTED` |
| `approved_by` | 当前用户 ID | 当前用户 ID |
| `approved_at` | 服务端当前时间 | 同 |
| `approve_comment` | `comment` 或 NULL | `comment`（必填） |
| `audit_logs.action` | `booking_approve` | `booking_reject` |

审计 detail 建议：`{"from":"PENDING_APPROVAL","to":"...","decision":"...","matched_rule_ids":[12,13]}`；不得写入学生姓名、学号、手机号。

### 7.5 响应

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "PENDING_CHECKIN",
    "approver_id": 10,
    "approver_name": "李老师",
    "approved_at": "2026-12-09T10:05:00",
    "comment": "同意预约"
  }
}
```

字段名与 V1:496-507 保持一致（`approver_id`/`approver_name`/`approved_at`/`comment`），不另起命名。

---

## 8. 统一 `BookingDetail` 对象

列表项、详情、创建响应共用同一结构（V1:391 的「字段不凭空新增」原则延续）。

| 字段 | 类型 | 说明 | 来源 |
|---|---|---|---|
| `id` | int | 主键 | `bookings.id` |
| `booking_no` | string | 业务编号 | `bookings.booking_no` |
| `venue_id` | int | 场地 ID | — |
| `venue_name` | string | 场地名称（冗余展示） | `venues.name` |
| `user_id` | int | 预约人（仅本人/授权管理员可见） | — |
| `start_at` / `end_at` | string | ISO 8601，北京时间，**不带时区偏移** | — |
| `status` | string | 7 状态之一 | — |
| `expected_participants` | int \| null | 预计人数 | 新增 |
| `activity_type` | string \| null | 活动类型 | 新增 |
| `has_external_participants` | bool \| null | 是否含校外人员 | 新增 |
| `requested_equipment` | string[] \| null | 设备类型数组 | 新增 |
| `matched_rules` | object \| null | 命中规则快照（`null`=未命中） | 新增 |
| `approval` | object \| null | `{approver_id, approver_name, approved_at, comment}`，未审批为 `null` | 新增（读现有列） |
| `check_in_at` | string \| null | 签到时间 | 现有列 |
| `actual_end_at` | string \| null | 实际结束 | 现有列 |
| `credit_deduction` | int \| null | 扣分（名义值） | 现有列 |
| `created_at` / `updated_at` | string | 创建/更新时间 | 现有列 |

**字段总数：19**（V1 现有 12 + 新增 5 个特殊字段 + `approval` + `updated_at`）。该数字须与 §1 变更清单、创建响应示例、列表响应一致；任何一处增删字段必须同步改这三处。

`approval` 为**响应聚合**，不对应新数据库列；数据来自 `approved_by`/`approved_at`/`approve_comment` 三列与 `users.name` 关联。子对象内统一用 `approver_id`（**不用** `approved_by`），与 §7.5 审批响应、V1:496-507 的命名保持一致。

---

## 9. 错误码增量（**待批准**）

| 字符串标识 | 整数 | HTTP | 说明 | 触发点（唯一） |
|---|---|---|---|---|
| `CAPACITY_EXCEEDED` | 30016 | 400 | 预计人数超过场地容量 | 创建预约 §3.3 第 12 步 |
| `ACCOUNT_SUSPENDED` | 30017 | 400 | 信用停权期间不可预约（Q6 确认后启用） | 创建预约第 11 步 |
| `RULE_INPUT_INVALID` | 30018 | 400 | 特殊预约条件**入参取值**非法：条件必填缺失、枚举值非法、数值越界、规则配置异常（fail-closed） | 创建预约第 13 步；规则读取异常 |

三条统一口径（消除此前的 422/30018 双口径）：

1. **`30018` 一律 HTTP 400**，不再出现在 422 分支。422 只用于「JSON 结构/字段类型错误」→ `10002`。
2. `30018` 覆盖四类业务由头，前端只需一条提示：「预约条件填写不完整或场地配置异常，请联系管理员」。服务端日志再区分具体原因。
3. 号段已核对：`core/codes.py:38-57` 的 `BUSINESS_CODES` 只到 `30015`，`30016–30018` 未被占用，可安全新增；`BUSINESS_MESSAGES`（`codes.py:63-79`）同步追加三条中文文案。

接入方式：在 `app/core/codes.py` 的 `BUSINESS_CODES` 与 `BUSINESS_MESSAGES` 追加，不改动 30001–30015 任何既有映射。前端统一按整数 code 提示。**本表三项在负责人书面批准前不得写入代码。**

---

## 10. 权限矩阵增量

V1 §11 表格不重写，仅补预约域明细：

| 接口 | 学生 | 场地管理员 | 学院管理员 |
|---|---|---|---|
| `GET /api/venues/available` | 可（公开） | 可 | 可 |
| `POST /api/bookings` | 可（本人） | 可（本人） | 可（本人） |
| `GET /api/bookings` | 本人 | 本人 | 本人 |
| `GET /api/bookings/{id}` | 本人 | 本场地 | 本院 |
| `POST /api/bookings/{id}/cancel` | 本人 | 本人 | 本人 |
| `POST /api/bookings/{id}/finish` | 本人 | 本人 | 本人 |
| `GET /api/admin/bookings/pending` | 403 | 本场地 | 本院 |
| `POST /api/admin/bookings/{id}/approve` | 403 | 本场地 | 本院 |

说明：管理员以「本人」身份预约时，只能操作自己的预约；管理权限只体现在 `admin/*` 与详情读取。将「管理员代学生取消」列为阶段四范围外（V1 未定义该动作）。

---

## 11. 时间与并发约定

### 11.1 时间口径（Q8：统一为「北京时间墙钟」，接口形态已定，工具函数位置待确认）

**客户端（小程序为标准实现）**

- 一律发送 `YYYY-MM-DDTHH:mm:ss`，**不带 `Z`、不带时区偏移**，按北京时间墙钟。
- 例：`"2026-12-10T14:00:00"` ✅；`"2026-12-10T06:00:00Z"` ❌；`"2026-12-10T14:00:00+08:00"` ⚠️（服务端兼容但不推荐）。
- 小程序收到响应后**不得**再做任何时区换算，直接按字符串展示（S3-7 已因 `toISOString()` 出现 8 小时偏移，本阶段不得重犯）。

**服务端**

| 环节 | 规则 |
|---|---|
| 存储 | 继续使用 naive `DATETIME`，值为北京时间（与阶段三 `venue_maintenance`、`venue_hours` 一致，不改列类型） |
| 入参兼容 | **带 tzinfo**（`Z` 或 `+08:00`）→ 先 `astimezone(Asia/Shanghai)` 再去掉 tzinfo；**不带 tzinfo** → 视为已是北京时间，原样使用 |
| 当前时间 | 统一 `now_shanghai()` = `datetime.now(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)`；**禁止**裸 `datetime.now()` / `date.today()` |
| 输出 | `strftime("%Y-%m-%dT%H:%M:%S")`，不带偏移、不带微秒 |
| 数据库时间列 | `created_at` / `updated_at` 仍用 `server_default=func.now()`（`models/booking.py:60-65`）；实测库 `@@time_zone=SYSTEM` 但 `NOW()` 为北京时间，属「依赖宿主机」的既有风险，不因本阶段扩大 |

**是否抽取公共函数**：`schemas/venue.py:188` 已有 `_to_shanghai_naive`（仅维护窗口在用）。建议上移为 `app/core/time_utils.py`，导出 `to_shanghai_naive(dt)` 与 `now_shanghai()`，`schemas/venue.py` 改为 import 并**行为不变**。这是设计建议，**本轮不改代码**（Q8 待确认）。

**对阶段三的影响**：若上移函数，`VenueMaintenanceCreateRequest` 的归一化行为必须逐字保持（S3-7 修过的时区 bug 不得回归）。回归要求：

- `backend/tests/test_s34_maintenance_integration.py` 全部通过（含 `test_utc_offset_input_normalized_to_beijing`）；
- 额外断言：`+08:00` 输入与无偏移输入产生**相同**落库值（墙钟不变）；
- 阶段三全量 182 项不得减少。

### 11.2 并发

- **不使用**「场地行锁必须是事务第一条语句」这一表述——认证依赖已在路由前开启事务（见 §3.4 与 Q7）。
- 正确做法：场地行 `SELECT ... FOR UPDATE`（当前读）提供同场地互斥；**冲突查询也必须 `FOR UPDATE`**（当前读），不能是普通 `SELECT`。
- 创建与审批使用**同一把场地锁**，加锁顺序固定为「场地行 → 预约行」。
- 冲突判断使用半开区间：`new.start_at < old.end_at AND new.end_at > old.start_at`（与 `venues.py:488-498` 完全一致）。
- 失败只返回业务码（`30004`），不返回数据库异常文本。
- **并发结论标注**：本轮仅验证「场地行锁能互斥」（实测错误码 3572），**未做 50 并发业务验证**，该结论待 S4-7 实测后才可写「已通过」。

---

## 12. 验收点映射（附录 A）

| 验收点 | 对应接口/规则 | 证据形式 |
|---|---|---|
| A4-01 | §2 空档查询，与 `weekly_hours` 一致 | HTTP 断言 + 与 `venue_hours` 直查比对 |
| A4-02 | §2.3 第 7 条、`capacity_min`、`equipment` 语义 | 断言 ENABLED 过滤与筛选 |
| A4-03 | §2.3 第 5 条 | 维护窗口前后对比 |
| A4-04 | §2.3 第 8 条 + §3.3 全量复核 | 查询前后 `bookings` 计数不变 |
| A4-05 / A4-07 | §3.1 / §3.2 | 创建响应 `status`、`booking_no` |
| A4-06 | §3.3 第 13–14 步、`matched_rules` | 四类规则逐项 + 组合 + 禁用 |
| A4-08 | §4 | 403 断言 |
| A4-09 | §5.2 | 两个时间边界（29/30 分钟） |
| A4-10 | §6 | 构造 `CHECKED_IN` 后调用（见 §6 说明） |
| A4-11 / A4-12 | §7.3 | 审批字段 + 复核场景（场地停用/维护/冲突） |
| A4-13 | §3.3 第 5–6 步 | 6 类时间用例 |
| A4-14 | §3.3 第 10 步 | 第 3 条拒绝 |
| A4-15 | §11.2 | 50 并发，1 成功 |
| A4-16 | §3.4 事务 | 失败后计数与审计不增 |
| A4-17 | §2 / §3 性能 | 100 场地/10000 预约数据集 |
| A4-18 / A4-19 | 小程序端（Q11 环境） | 见 Q11 结论，可能 NOT TESTED |

---

## 13. 与 V1 的冲突处理与合入方式

| 项 | 处理 |
|---|---|
| `GET /api/venues/{venue_id}/availability` | V2 合入时从 V1 §3.3 删除，并同步移除 V1 §13 变更清单中的对应行；保留历史说明「V1 曾定义，S4-1 起由 `/venues/available` 取代」 |
| `GET /api/bookings/my` | 从未进入 V1，明确不新增 |
| `GET /api/admin/bookings`（V1 §9.3） | 保留在 V1，标注「阶段七实现」，阶段四不实现 |
| V1 §4.2 响应字段表 | 用本文 §8 表格整体替换（12 → 19 字段，**新增 7 项**：5 个特殊字段 + `approval` + `updated_at`） |
| V1 §4.3 取消响应 | `credit_change` 语义改为「实际变化」（见 §5.2）；字段名不变 |
| V1 §6.2 结束响应 | `credit_added` **替换为** `credit_change`（带符号），并保留历史说明「V1 曾用 `credit_added`」 |
| V1 §12.2 错误码表 | 追加 30016–30018 三行，其余不动；三者统一 HTTP 400 |
| V1 附录状态机 | 用《S4-1 预约状态机与特殊规则匹配设计》替换（7 状态不变，`PENDING_APPROVAL` 取消边待 D-1） |

合入前置条件（缺一不可）：

1. Q1/Q2/Q4/Q10 已批准，本草案与其一致；
2. **Q6、Q7、D-1、D-4、D-5、D-10 至少全部给出结论**——它们直接决定接口形态或错误码归属；
3. Q3 的积分服务签名经梁润怡书面 Review（否则 `credit_change` 无法落地）；
4. 合入时按《双人职责与联调约定》§5.2 的变更单流程执行，唐子淇主笔、梁润怡 Review 后方可提交。

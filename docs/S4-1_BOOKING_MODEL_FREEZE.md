# S4-1 Booking 数据模型冻结方案（草案）

> 状态：**待审核**（需唐子淇、梁润怡确认后生效）
> 版本：S4-1-D1 / 2026-12-09
> 依据：项目负责人已批准的 Q1、Q2、Q4、Q10 四项决策；S4-0《现有项目基线检查报告》
> 本轮性质：**设计与文档，不执行迁移、不改模型代码、不写数据库**

---

## 0. 范围与依据

### 0.1 本轮已批准的前置决策

| 决策 | 结论 | 对本文档的影响 |
|---|---|---|
| Q1 空档查询 | 统一 `GET /api/venues/available`，支持日期、容量、设备等筛选，删除冲突路径 | 接口定义见《S4-1 API_CONTRACT_V2 草案》§2 |
| Q2 特殊预约字段 | 新增 4 个入参字段 + `matched_rules` 快照；枚举复用 `core/special_rules.py` | 本文档 §2–§5 |
| Q4 审批范围 | 仅最小审批 API（待审批查询、通过、驳回），保存审批人/时间/意见，审批时复核 | 接口与复核规则见契约草案 §7 |
| Q10 我的预约 | 学生列表 `GET /api/bookings`，身份取自 Token，不新增 `/my` | 见契约草案 §4 |

### 0.2 事实依据（全部为实际代码）

| 事实 | 位置 |
|---|---|
| `Booking` 模型与 7 状态约束 | `backend/app/models/booking.py:17-77` |
| 7 种状态常量 | `backend/app/models/booking_status.py:8-31` |
| 四类规则类型、活动类型、设备类型枚举 | `backend/app/core/special_rules.py:10-38` |
| 错误码 30001–30015 | `backend/app/core/codes.py:38-79` |
| `bookings` 建表与 6 个索引 | `backend/alembic/versions/0001_initial.py:128-162` |
| 实际库版本 `0003_venue_special_rules`、MySQL 26.10.0 | S4-0 只读查询结果 |
| 特殊规则模型（`is_enabled`、`config` JSON） | `backend/app/models/venue_special_rule.py` |
| 信用账户/流水模型 | `backend/app/models/credit.py` |
| 认证依赖在路由前已开启事务 | `api/deps.py:52` 调 `db.get(User, user_id)`；实测 `session.in_transaction()` 由 `False` → `True`（见 Q7） |
| 会话工厂配置 `autoflush=False / autocommit=False`，`get_db` 只 `close()` 不 `commit()` | `core/database.py:50-68` |
| 连接级隔离级别实测 `REPEATABLE READ` | `SELECT @@transaction_isolation` → `REPEATABLE-READ`；`@@autocommit = 0` |
| 时间归一化函数已存在 | `schemas/venue.py:188 _to_shanghai_naive`，当前仅供维护窗口使用 |

### 0.3 本阶段明确不做

- 不执行 `alembic upgrade`，不新建 migration 文件（本文档只给设计）。
- 不修改 `backend/app/models/booking.py`。
- 不新增 `EXPIRED` 状态、不做审批超时。
- 不改动 `0001/0002/0003` 任何已执行迁移。

---

## 1. 现有字段全表（不改动）

`bookings` 表当前 15 列，与 ORM 完全一致（S4-0 已用 `SHOW CREATE TABLE` 核对）。

| 字段 | DB 类型 | 可空 | 默认 | 用途 | 现有约束 |
|---|---|---|---|---|---|
| `id` | INT PK AUTO_INCREMENT | 否 | — | 主键 | PK |
| `booking_no` | VARCHAR(32) | 否 | — | 业务唯一编号 | UNIQUE + `ix_bookings_booking_no` |
| `venue_id` | INT | 否 | — | 场地 | FK `venues.id` ON DELETE RESTRICT |
| `user_id` | INT | 否 | — | 预约人 | FK `users.id` ON DELETE RESTRICT |
| `start_at` | DATETIME（naive，北京时间） | 否 | — | 开始时间 | `ix_bookings_venue_time` 组成列 |
| `end_at` | DATETIME（naive，北京时间） | 否 | — | 结束时间 | 同上 |
| `status` | VARCHAR(32) | 否 | — | 7 状态之一 | `ck_bookings_status` + `ix_bookings_status` |
| `check_in_at` | DATETIME | 是 | NULL | 实际签到 | 阶段五使用 |
| `actual_end_at` | DATETIME | 是 | NULL | 实际结束 | 提前结束时写入 |
| `credit_deduction` | INT | 是 | NULL | 本次扣分（0/NULL 表示无扣分） | 阶段四只写此列 |
| `approved_by` | INT | 是 | NULL | 审批人 | FK `users.id` ON DELETE SET NULL |
| `approved_at` | DATETIME | 是 | NULL | 审批时间 | — |
| `approve_comment` | VARCHAR(255) | 是 | NULL | 审批意见 | — |
| `created_at` | DATETIME | 否 | `now()` | 创建时间 | — |
| `updated_at` | DATETIME | 否 | `now()` / ON UPDATE | 更新时间 | — |

索引现状：`ix_bookings_booking_no`、`ix_bookings_venue_id`、`ix_bookings_user_id`、`ix_bookings_status`、`ix_bookings_venue_time(venue_id,start_at,end_at)`、`ix_bookings_user_status(user_id,status)`。

**结论：现有字段足以支撑状态、审批、签到与扣分记录，不需要修改任何既有列。**

---

## 2. 新增字段设计表（`0004` 内容）

| 字段 | DB 类型 | 可空 | 默认 | API 必填性 | 用途 | 校验规则 | 服务端是否可写 |
|---|---|---|---|---|---|---|---|
| `expected_participants` | INT | 是 | NULL | **条件必填**：场地启用 `PARTICIPANTS_THRESHOLD` 规则时必填 | 预计参与人数，用于人数阈值规则判定与容量校验 | 整数；`1 ≤ x ≤ 10000`；场地 `capacity` 非空时 `x ≤ capacity`，否则 `30016` | 创建时写入，之后不可改 |
| `activity_type` | VARCHAR(32) | 是 | NULL | **条件必填**：场地启用 `ACTIVITY_TYPE` 规则时必填 | 活动类型，用于活动类型规则判定 | 必须 ∈ `ACTIVITY_TYPES`（`core/special_rules.py:26-31`）四值之一，否则 `30018` | 创建时写入 |
| `has_external_participants` | BOOLEAN（MySQL TINYINT(1)） | 是 | NULL | **条件必填**：场地启用 `EXTERNAL_PARTICIPANTS` 规则时必填 | 是否有校外人员 | 仅接受 `true` / `false`；`NULL` 表示未声明（三值语义见 §3.2） | 创建时写入 |
| `requested_equipment` | JSON | 是 | NULL | **条件必填**：场地启用 `SPECIAL_EQUIPMENT` 规则时必填（可为空数组） | 本次需要的特殊设备/布置类型 | JSON 数组，元素 ∈ `EQUIPMENT_TYPES`（`core/special_rules.py:34-38`）四值之一，去重后长度 ≤ 4，否则 `30018` | 创建时写入 |
| `matched_rules` | JSON | 是 | NULL | **否**（客户端只读、禁止提交） | 本次预约命中的规则快照，用于审批依据与事后追溯 | 仅服务端生成；结构见 §4.2 | 仅创建时由服务端写入，此后不可变 |

### 2.1 为什么全部可空

`bookings` 现有数据为 0 行，但设计仍需同时满足「空库升级」与「已有历史数据升级」：

- 全部 `nullable=True` 且无 `server_default`，MySQL 加列可走 `ALGORITHM=INSTANT`/`INPLACE`，历史行取 NULL，不阻塞、不回填。
- 历史预约（若存在）没有特殊字段，语义即「未声明」，与阶段四新预约的「未命中规则」在读取层可区分（见 §5）。

### 2.2 为什么不在数据库加 CHECK 约束

现有 `bookings` 只有 `ck_bookings_status` 一条 CHECK，枚举校验一律在后端 Pydantic 层完成（`schemas/venue.py:117-136` 同风格）。新增字段的枚举集合来自 `core/special_rules.py`，若写进 DB CHECK，后续枚举调整需再改迁移；因此：

- **DB 层只保证类型与可空性**；
- **枚举合法性、容量、规则必填全部在后端校验**，错误码 `30018` / `30016`。

### 2.3 与既有状态约束的关系

`status` 的 `ck_bookings_status` 保持不变，仍为 7 值。`0004` **不触碰**该约束，也不新增 `EXPIRED`。

### 2.4 错误码口径（统一，消除 422 / 30018 双口径）

此前草案在「Pydantic 校验」与「业务校验」两处都提到 `30018`，导致同一种输入错误有两种响应。现统一为**两层，互不交叉**：

| 层 | 判定内容 | HTTP | 业务码 | 实现位置 |
|---|---|---|---|---|
| 第 1 层：结构/类型 | JSON 结构错误、字段类型错误（如 `expected_participants` 传字符串、`requested_equipment` 传对象、缺 `venue_id`） | **422** | `10002` | Pydantic Schema（与 V1 §1.5 一致） |
| 第 2 层：业务取值 | 枚举值非法、条件必填缺失、数值越界、容量超限、规则配置异常 | **400** | `30018` / `30016` | 服务层显式校验（**不用** Pydantic 枚举约束） |

推论（必须照此实现，否则口径再次分裂）：

- `activity_type` 在 Schema 中声明为 `str | None`（带 `max_length=32`），**不用** `Literal[...]`；枚举合法性在服务层判断 → `30018`。
- `requested_equipment` 声明为 `list[str] | None`（元素带 `max_length`），**不用** 枚举元素类型；元素合法性在服务层判断 → `30018`。
- `expected_participants` 声明为 `int | None`；`1 ≤ x ≤ 10000` 的越界在服务层判断 → `30018`；与 `capacity` 比较 → `30016`。
- `has_external_participants` 声明为 `bool | None`（Pydantic 会把 `"true"` 之类宽松转换，属第 1 层）。

这样划分的理由：第 1 层错误与场地配置无关，任何请求都能提前判定；第 2 层的「条件必填」依赖该场地当前启用的规则，**只能**在读取规则后判定，天然属于业务错误。

---

## 3. 字段必填策略（关键设计决策）

### 3.1 规则启用 ⇒ 对应入参必填

若场地启用了某一类特殊规则（`venue_special_rules.is_enabled = true`），但预约请求未提供对应字段，则该规则**无法判定**。允许「不填即不命中」会形成绕过审批的漏洞（学生只需不填人数即可避开人数阈值规则）。

因此冻结规则：

| 场地启用的规则类型 | 预约请求必须提供的字段 | 缺失/非法时 |
|---|---|---|
| `PARTICIPANTS_THRESHOLD` | `expected_participants` | `30018 RULE_INPUT_INVALID` |
| `ACTIVITY_TYPE` | `activity_type` | `30018` |
| `EXTERNAL_PARTICIPANTS` | `has_external_participants` | `30018` |
| `SPECIAL_EQUIPMENT` | `requested_equipment`（可为 `[]`） | `30018` |

场地未启用某类规则时，对应字段可不传（存 NULL），传了也必须合法。

#### 3.1.1 「未提交 / null / false / 空数组」四态必须区分

JSON 里「没这个键」和「键值为 null」在语义上不是一回事，落库后却都变成 NULL。本方案的判定口径是：**「未提交」与「显式 null」在「规则已启用」时同视为未声明并拒绝**，因此判定可以只看解析后的值；但 `false` 与 `[]` 必须被视为**有效声明**，不得与 `None` 合并。

| 提交形态 | Schema 解析结果 | 判定含义 | 场地启用对应规则时 |
|---|---|---|---|
| 键不存在（未提交） | 字段缺失 → `None` | 未声明 | **拒绝** `30018` |
| `"expected_participants": null` | `None` | 显式声明「不知道/不填」 | **拒绝** `30018`（与未提交同处理） |
| `"has_external_participants": false` | `False` | 明确「无校外人员」 | **放行**，`false` 参与判定（不命中） |
| `"requested_equipment": []` | `[]` | 明确「不需要任何特殊设备」 | **放行**，空数组参与判定（不命中） |

三条附加规则：

1. **`expected_participants` / `activity_type` 的显式 `null` 视为未声明**。理由：两者的合法取值域里没有「null 代表某个真实答案」的情况，允许 `null` 等价于允许绕过。
2. **`has_external_participants` 的 `null` 与 `false` 绝不能合并**。`false` 是「已确认为校内」，`null` 是「未确认」；若把 `null` 当 `false`，学生提交 `null` 即可绕过校外人员审批。实现必须用 `is True` / `is False` 显式判断，禁止 `if payload.has_external_participants:` 这类真值判断（`None` 与 `False` 同为假，会掩盖差异）。
3. `requested_equipment` 的 `null` 与 `[]` 也需区分：`null`=未声明（启用设备规则时拒绝），`[]`=明确不需要（放行）。

> 实现约束：由于「未提交」与「显式 null」已合并为同一处理（拒绝），**不需要**引入 `model_fields_set` 之类机制来判断字段是否出现。但必须保证 `false` 与 `[]` 不会被 `if not value:` 一类真值判断吞掉——这正是 §3.2 要求用 `is True` / `is False` 的原因。

### 3.2 `has_external_participants` 的三值语义

| 值 | 含义 | 规则命中 |
|---|---|---|
| `true` | 明确有校外人员 | 启用 `EXTERNAL_PARTICIPANTS` 规则时命中 |
| `false` | 明确全部校内 | 不命中 |
| `NULL` | 未声明（仅当场地未启用该规则时可能出现） | 不参与判定 |

匹配实现**必须使用 `is True` 判断**，不得使用真值判断（避免 `NULL`/`0` 混淆）。依据：`models/venue_special_rule.py` 中 `is_enabled` 亦为 Boolean，同样以显式布尔判断为准。

### 3.3 容量校验的边界

- 场地 `capacity` 为 `NULL`（未配置）时：`expected_participants` 只校验 `1–10000`，不做容量上限判断（不得把 NULL 当无限容量，也不得当 0）。
- 场地 `capacity` 非空时：`expected_participants > capacity` → `30016 CAPACITY_EXCEEDED`（新增码，见契约草案 §9）。
- `expected_participants` 未提供且场地未启用人数规则：跳过容量校验；若启用人数规则则按 §3.1 拒绝。

### 3.4 待决：`capacity` 究竟是硬上限还是「填了才校验」（D-10）

本节**不自行确定业务含义**，只把两种口径摊开，等负责人裁定。

现状事实：`venues.capacity` 可空（`models/venue.py:26`），`expected_participants` 条件必填——只在场地启用 `PARTICIPANTS_THRESHOLD` 规则时才强制。由此产生一个真实空隙：

> 场地 A 配置了 `capacity = 12`，但**没有**启用人数阈值规则。学生提交预约时不填 `expected_participants`。按 §3.3 第二/三条，容量校验被跳过 → 一个 12 人的房间可以被 200 人预约，且不会被拒。

| 口径 | 含义 | 后果 | 实现成本 |
|---|---|---|---|
| **甲：硬上限**（推荐） | `capacity` 是所有预约都必须遵守的人数上限。未填 `expected_participants` 时**无法判断是否超限**，因此：场地 `capacity` 非空时，`expected_participants` 变为**无条件必填** | 容量不会被绕过；但会改变「条件必填」的定义，前端必须在所有配置了容量的场地上都显示人数输入框 | 中：模型冻结 §3.1 的必填表需增加一行「`capacity` 非空 ⇒ 必填」 |
| **乙：填了才校验** | `capacity` 仅是「当你声明人数时」的参照；不填则不校验 | 改动最小，但存在上述绕过；等于把容量降级为提示信息 | 低 |
| **丙：容量非空 ⇒ 必填，但仅对启用人数规则的场地** | 兼顾两者，只对「需要审批人数」的场地强制 | 对无人数规则的场地仍有空隙 | 低 |

推荐**甲**，理由：`capacity` 是场地固有物理属性，与是否启用审批规则无关；「因为没启用审批规则所以可以超员」在业务上说不通。

**状态：待负责人确认（D-10）。确认前不写入契约、不实施。** 若采纳甲，需要同步修改本文档 §2 的 `expected_participants` 必填性、§3.1 的必填表、契约草案 §3.1 的字段表与校验顺序第 12 步。

---

## 4. JSON 字段存储结构

### 4.1 `requested_equipment`

存储为 JSON **数组**（不是对象），元素为 `EQUIPMENT_TYPES` 中的字符串，顺序保留用户提交顺序，服务端去重后落库。

```json
["PROFESSIONAL_AUDIO", "SPECIAL_SEATING_LAYOUT"]
```

| 情况 | 存储值 | 语义 |
|---|---|---|
| 未提交 | `NULL` | 未声明 |
| 提交空数组 | `[]` | 明确不需要任何特殊设备 |
| 提交值 | 非空数组 | 需要的设备类型集合 |

约束：元素必须是 4 个固定值之一；去重；长度 ≤ 4；不接受嵌套对象或自由文本。

### 4.2 `matched_rules`

存储为 JSON **对象**（带版本号，便于后续格式演进），仅在**命中至少一条规则**时写入；未命中写 `NULL`。

```json
{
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
}
```

字段说明：

| 键 | 类型 | 说明 |
|---|---|---|
| `version` | int | 快照格式版本，当前固定 `1` |
| `evaluated_at` | string | 规则判定时刻（北京时间，与 `created_at` 同源） |
| `rule_set_size` | int | 判定时该场地**启用**规则总数，用于事后判断「当时有几条规则参与」 |
| `rules[]` | array | 仅命中的规则，顺序按 `rule_id` 升序，保证同输入同输出 |
| `rules[].rule_id` | int | `venue_special_rules.id`，可回溯到具体规则记录 |
| `rules[].rule_type` | string | 四类之一 |
| `rules[].config` | object | 判定时的规则配置**原样快照**（规则后续被修改也不影响历史解释） |
| `rules[].basis` | object | 命中依据：字段名、比较方式、实际值 |

设计要点：

1. **快照而非引用**：规则被改配置或禁用后，历史预约仍能解释「当时为什么进审批」。这是 `config` 复制进快照的唯一理由。
2. **不存未命中规则**：`rules` 只含命中项，避免快照随规则数量膨胀；未命中信息由 `rule_set_size` 与 `rules` 长度差间接表达。
3. **不含个人敏感信息**：`config` 只有阈值与枚举值，`basis.value` 是本次提交的业务值，无姓名、学号、手机号。
4. **不可变**：审批通过、驳回、取消、结束后均不修改该字段。
5. **只能由服务端生成**：`BookingCreateRequest` **不声明** `matched_rules` 字段。若客户端提交该键，按以下任一方式处理，二者择一并在契约中写明：① Schema 设 `extra="forbid"` → 422 / `10002`（推荐，显式拒绝）；② 默认忽略未知字段（Pydantic 默认行为）→ 静默丢弃。**无论选哪种，都不得把客户端值写入数据库。**

---

## 5. `matched_rules` 的读取语义

| 存储值 | 含义 | API 输出 |
|---|---|---|
| `NULL` | 未命中任何已启用规则（或场地无规则） | `"matched_rules": null` |
| 非空对象 | 命中 ≥1 条规则，预约进入 `PENDING_APPROVAL` | 原样返回快照 |

**不使用空数组或空对象表示「未命中」**，避免与「命中但规则列表为空」的非法态混淆；写入层保证：命中则对象内 `rules` 长度 ≥ 1。

阶段四读取该字段的场景：

- 学生详情/列表：展示「因何进入审批」；
- 管理端待审批列表与审批动作：审批人查看命中依据（A4-06、A4-11、A4-19）；
- 审计 detail：可引用 `rule_id` 列表。

### 5.1 规则配置异常必须「失败关闭」（fail-closed）

规则配置来自 `venue_special_rules.config`（JSON），虽由 S3-5 的保存接口校验，但仍可能出现：人工改库、旧版本写入的结构、枚举调整后遗留的数据。此时若按「不命中」处理，等于**把审批要求静默降级为无需审批**，学生可借此绕过。

因此冻结：

| 情况 | 处理 |
|---|---|
| 规则 `config` 缺键、类型不符、引用了不存在的枚举值 | **不创建预约** |
| 学生侧返回 | `400 / 30018 RULE_INPUT_INVALID`，文案统一为「场地的特殊预约条件配置异常，请联系管理员」 |
| 服务端 | 记录 `ERROR` 级日志，含 `venue_id`、`rule_id`、异常说明；**不**把 JSON 原文、SQL、堆栈返回给客户端 |
| 管理端 | 待审批列表中该场地不出现（因为预约未创建）；由管理员在规则配置页自行发现并修正 |
| 明确禁止 | 不得「记 WARNING 后按不命中继续创建」 |

代价：一条坏配置会让该场地**无法预约**（而非悄悄放行）。这是有意的取舍——宁可拒绝服务，也不要在无人知情的情况下绕过审批。

> 该策略与《状态机与规则匹配设计》§5.3 严格一致；**任何一处改成「按不命中处理」都视为缺陷**。

---

## 6. 索引与约束冻结

### 6.1 新增索引（建议随 `0004` 一并创建）

```text
ix_bookings_status_venue_start (status, venue_id, start_at)
```

理由：待审批列表查询形态为 `WHERE status='PENDING_APPROVAL' AND venue_id IN (...) ORDER BY start_at`（契约草案 §7），现有 `ix_bookings_status` 只覆盖 `status`，范围过滤后仍需排序；该复合索引可覆盖过滤 + 排序。数据量 10000 行时收益有限，但成本低、为阶段七管理端预留。

### 6.2 不新增的约束（明确记录）

| 候选约束 | 决策 | 原因 |
|---|---|---|
| 时段排他唯一约束（如 `(venue_id, start_at)`） | **不加** | 预约时长可变（30–120 分钟），唯一键无法表达区间不重叠；并发由事务 + 行锁保证（见《S4-1 剩余决策问题清单》Q7） |
| `expected_participants > 0` CHECK | **不加** | 与现有「枚举/范围在后端校验」风格一致，避免 DB 与代码双份规则 |
| `matched_rules` 非空即必须 `PENDING_APPROVAL` | **不加** | 跨列 CHECK 在状态流转（审批通过后仍保留快照）时会误判 |
| 外键调整 | **不加不改** | 现有 FK 已满足，`0004` 不动外键 |

### 6.3 不改动的部分

- `booking_no` 的唯一约束与长度（32）不变；
- `booking_checkins`、`credit_accounts`、`credit_records`、`audit_logs` 均不改；
- 阶段三 `venues` / `venue_hours` / `venue_maintenance` / `venue_special_rules` 均不改。

---

## 7. migration `0004` 设计方案（**本轮不执行**）

### 7.1 文件命名与链位置

```text
backend/alembic/versions/0004_booking_special_fields.py
revision      = "0004_booking_special_fields"
down_revision = "0003_venue_special_rules"
```

链变为 `0001_initial → 0002_venue_fields → 0003_venue_special_rules → 0004_booking_special_fields`，当前库 `alembic_version = 0003_venue_special_rules` 为唯一 head，无分支冲突。

### 7.2 upgrade 内容

```python
op.add_column("bookings", sa.Column("expected_participants", sa.Integer(), nullable=True,
              comment="预计参与人数（特殊规则判定/容量校验）"))
op.add_column("bookings", sa.Column("activity_type", sa.String(length=32), nullable=True,
              comment="活动类型（枚举见 core.special_rules.ACTIVITY_TYPES）"))
op.add_column("bookings", sa.Column("has_external_participants", sa.Boolean(), nullable=True,
              comment="是否有校外人员（NULL=未声明）"))
op.add_column("bookings", sa.Column("requested_equipment", mysql.JSON(), nullable=True,
              comment="需要的设备类型数组（枚举见 core.special_rules.EQUIPMENT_TYPES）"))
op.add_column("bookings", sa.Column("matched_rules", mysql.JSON(), nullable=True,
              comment="命中规则快照（NULL=未命中）"))
op.create_index("ix_bookings_status_venue_start", "bookings", ["status", "venue_id", "start_at"])
```

要点：

- JSON 列使用 `from sqlalchemy.dialects.mysql import JSON`，与 `venue_special_rules.config` 现有写法一致（`models/venue_special_rule.py` 顶部导入）。
- 所有新列 `nullable=True`、**不设 `server_default`**：MySQL 8.0+ 对「尾部加可空列」可走 INSTANT，10000 行表也近乎瞬时；给默认值会强制重建表且写入无意义语义。
- 索引单独 `create_index`，不放进 `create_table`。
- 不得在 `0004` 中修改既有列类型或注释。

### 7.3 downgrade 内容

```python
op.drop_index("ix_bookings_status_venue_start", table_name="bookings")
op.drop_column("bookings", "matched_rules")
op.drop_column("bookings", "requested_equipment")
op.drop_column("bookings", "has_external_participants")
op.drop_column("bookings", "activity_type")
op.drop_column("bookings", "expected_participants")
```

**回滚代价（必须记录）**：降级会**丢弃全部已写入的特殊字段与规则快照**。若届时已有真实预约数据：

1. 升级前 `mysqldump --single-transaction zhiyue bookings > bookings_before_0004.sql`；
2. 降级仅在确认「可丢弃该批字段」时执行；
3. 降级后 `alembic_version` 回到 `0003_venue_special_rules`，业务代码必须同时回退（否则 ORM 引用不存在的列会全表查询报错）。

### 7.4 两种数据状态的处理

| 场景 | 行为 | 验证点 |
|---|---|---|
| 空表（当前实际：`bookings` 0 行） | 直接加列，无回填 | 升级后 `SHOW CREATE TABLE bookings` 含 5 新列 + 1 新索引；`SELECT COUNT(*)` 仍为 0 |
| 已有历史数据 | 历史行 5 列全部 NULL，无需 UPDATE 回填 | 随机抽样历史行，确认 `matched_rules IS NULL`、状态与时间未变；抽样行的 `booking_no`、`status` 不变 |

**不做数据回填**：历史预约无法事后推断「当时是否该审批」，虚构快照会污染审计，因此保持 NULL 并在报告中说明。

### 7.5 升级前后的只读校验清单（供 S4-2 执行时使用）

```sql
SELECT version_num FROM alembic_version;                     -- 期望 0004_booking_special_fields
SHOW CREATE TABLE bookings;                                   -- 5 新列 + ix_bookings_status_venue_start
SELECT COUNT(*) FROM bookings;                                -- 与升级前一致
SELECT COUNT(*) FROM bookings WHERE matched_rules IS NOT NULL; -- 升级后应为 0
```

### 7.6 迁移纪律

- 本轮**只写设计，不生成文件、不执行 upgrade**；
- `0001/0002/0003` 不改一字；
- 不执行 `alembic downgrade`；
- 不手工 `DROP`/`ALTER` 业务表。

---

## 8. 对代码的影响面（后续阶段实施，本轮不动）

| 位置 | 变更 | 阶段 |
|---|---|---|
| `backend/app/models/booking.py` | `Booking` 增加 5 个 `mapped_column`；`Mapped[dict \| None]` 用 `JSON` 类型 | S4-2 前（随 0004） |
| `backend/app/schemas/booking.py`（新建） | `BookingCreateRequest` / `BookingDetail` / `AvailabilityQuery` 等 | S4-2 |
| `backend/app/api/bookings.py`（新建） | 6 个学生接口 | S4-3 / S4-4 / S4-5 |
| `backend/app/api/admin_bookings.py`（新建） | 2 个审批接口 | S4-6 |
| `backend/app/core/codes.py` | 追加 30016–30018（见契约草案 §9，**号段已核对无占用，但仍待批准**） | S4-2 前 |
| `backend/app/services/credit_service.py`（新建，待 Q3 确认） | 积分唯一入口 | S4-5 |
| `backend/app/main.py` | 注册两个新 router | S4-3 / S4-6 |
| `docs/API_CONTRACT_V1.md` → V2 | 见契约草案 | S4-1 后评审 |

**不新增** `backend/app/services/booking_service.py` 亦可，但为保证「校验顺序唯一、事务边界唯一」，建议业务逻辑集中在 `services/booking_service.py`，路由只做参数与权限。该取舍列入《职责与联调约定》§4。

---

## 9. 冻结结论与变更控制

### 9.1 本方案冻结的内容

1. 新增 5 个字段的名称、类型、可空性、默认值、语义与校验规则（§2）。
2. 「规则启用 ⇒ 对应入参必填」的防绕过策略（§3.1）。
3. `requested_equipment` 与 `matched_rules` 的 JSON 结构（§4）。
4. `matched_rules = NULL` 表示未命中（§5）。
5. `0004` 的 revision 名、`down_revision`、加列/降级顺序与回滚代价（§7）。

### 9.2 变更控制

冻结后如需调整字段名、类型或 JSON 结构，必须：

1. 在《S4-1 剩余决策问题清单》新增编号并说明影响；
2. 唐子淇（数据模型）+ 梁润怡（接口消费方）双方确认；
3. 若 `0004` 已执行，**新增 `0005` 修正**，不回改 `0004`、不 downgrade 生产数据。

### 9.3 仍待确认（不视为已批准）

| 项 | 内容 | 对本文档的影响 |
|---|---|---|
| Q5 | 预约编号生成方式 | 影响 `booking_no` 写入，不影响列定义 |
| Q6 | 停权校验是否纳入阶段四 | 影响创建校验顺序（新增第 11 步是否生效） |
| Q7 | 并发锁方案（**本轮已推翻原「锁必须是第一条语句」的表述**，见该清单） | 影响是否需要额外表/约束；不影响列定义 |
| D-2 | 「规则启用 ⇒ 对应入参必填」是否采纳 | 若否决，§3.1 整节失效，且需承认存在绕过路径 |
| D-4 | `equipment` 筛选语义（能力过滤 vs 审批条件过滤） | 影响是否需要在 `venues` 侧扩展设备能力字段（另立迁移） |
| **D-10** | `capacity` 是硬上限还是「填了才校验」 | 影响 §2 `expected_participants` 必填性、§3.1 必填表、§3.4 结论 |
| **本方案 §5.1** | 规则配置异常 fail-closed | 若否决，需在验收报告中明确记录「配置异常时可能绕过审批」的风险 |

详见《S4-1 剩余决策问题清单》，其中 Q3/Q5/Q6/Q7/Q8/Q9/Q11 与 D 系列逐项给出证据与推荐。

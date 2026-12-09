# S4-1 预约状态机与特殊规则匹配设计

> 状态：**草案，待评审**
> 版本：S4-1-D3 / 2026-12-09
> 依据：已批准 Q2、Q4、Q10；`backend/app/models/booking_status.py:8-31`；`backend/app/core/special_rules.py:10-38`；V1 契约附录（`docs/API_CONTRACT_V1.md:1208-1227`）

---

## 1. 状态定义（严格 7 种，不新增）

| 状态 | 常量 | 含义 | 终态 | 阶段四是否可到达 |
|---|---|---|---|---|
| `PENDING_APPROVAL` | `BOOKING_STATUS_PENDING_APPROVAL` | 命中特殊规则，等待管理员审批；**占用时段** | 否 | 是（创建时命中） |
| `PENDING_CHECKIN` | `BOOKING_STATUS_PENDING_CHECKIN` | 待签到；**占用时段** | 否 | 是（创建未命中 / 审批通过） |
| `CHECKED_IN` | `BOOKING_STATUS_CHECKED_IN` | 已签到使用中；**占用时段** | 否 | 否（签到属阶段五） |
| `COMPLETED` | `BOOKING_STATUS_COMPLETED` | 正常或提前结束 | 是 | 是（仅当已是 `CHECKED_IN`） |
| `CANCELLED` | `BOOKING_STATUS_CANCELLED` | 学生取消 | 是 | 是 |
| `NO_SHOW` | `BOOKING_STATUS_NO_SHOW` | 超时未签到，爽约 | 是 | 否（阶段五/六） |
| `REJECTED` | `BOOKING_STATUS_REJECTED` | 审批驳回 | 是 | 是 |

**`EXPIRED` 不定义、不迁移、不判断。** 超时未签到一律走 `NO_SHOW`（阶段五/六实现），不存在「过期」第四种终态。

「占用时段」定义：出现在冲突判断与 C-12 计数中的状态集合，固定为
`("PENDING_APPROVAL", "PENDING_CHECKIN", "CHECKED_IN")`
——与 `backend/app/api/venues.py:70 _ACTIVE_BOOKING_STATUSES` 完全一致，**不得新增第四种**。

---

## 2. 状态流转表（唯一合法转移集）

| # | 起始状态 | 动作 | 目标状态 | 触发条件 | 失败码 | 实施阶段 |
|---|---|---|---|---|---|---|
| T1 | （无） | 创建，未命中规则 | `PENDING_CHECKIN` | 通过全部创建校验，`matched_rules = NULL` | 见契约草案 §3.5 | S4-2/S4-3 |
| T2 | （无） | 创建，命中 ≥1 规则 | `PENDING_APPROVAL` | 通过全部创建校验，`matched_rules` 非空 | 同上 | S4-2/S4-3 |
| T3 | `PENDING_APPROVAL` | 审批通过 | `PENDING_CHECKIN` | 复核开放/维护/冲突/未过期全部通过 | 30007/30009/30004/30006 | S4-6 |
| T4 | `PENDING_APPROVAL` | 审批驳回 | `REJECTED` | 审批人有权、状态正确、驳回意见必填（D-5） | 30011 | S4-6 |
| T5 | `PENDING_CHECKIN` | 取消（`now <= start-30min`） | `CANCELLED` | 本人操作；`credit_deduction=0` | 30011 | S4-5 |
| T6 | `PENDING_CHECKIN` | 取消（`start-30min < now < start`） | `CANCELLED` | 本人操作；`credit_deduction=5` | 30011 | S4-5 |
| T7 | `PENDING_CHECKIN` | 签到 | `CHECKED_IN` | 窗口 `[start-10min, start+20min]`，二维码场地匹配 | 30011/30013/30014/30015 | **阶段五** |
| T8 | `PENDING_CHECKIN` | 超 `start+20min` 未签到 | `NO_SHOW` | 定时/惰性结算，扣 20 分 | — | **阶段五/六** |
| T9 | `CHECKED_IN` | 提前结束 | `COMPLETED` | 本人操作；`check_in_at < now < end_at`（已开始且仍在原定结束前）；写 `actual_end_at = now`；`+5` 分（Q3） | 30011 | S4-5（数据需构造） |
| T10 | `CHECKED_IN` | 到达 `end_at` 正常完成 | `COMPLETED` | 由阶段五/六结算 | — | **阶段五/六** |

### 2.1 建议但**未批准**的转移（不得先行实现）

| # | 起始 | 动作 | 目标 | 说明 |
|---|---|---|---|---|
| T11 | `PENDING_APPROVAL` | 学生取消 | `CANCELLED` | 若不支持，学生提交后无法撤回，且占用时段直至审批；建议扣 0 分。V1 附录状态机未画此边，须负责人确认（D-1） |

**默认口径（未确认前）**：`PENDING_APPROVAL` 取消一律返回 `30011`，状态不变。

---

## 3. 非法转移矩阵

行 = 当前状态，列 = 动作；`—` 表示不可执行（返回 `30011 STATE_INVALID`），数字为合法转移编号。

| 当前 \ 动作 | 创建 | 审批通过 | 审批驳回 | 取消 | 签到 | 提前结束 |
|---|---|---|---|---|---|---|
| （无预约） | T1/T2 | — | — | — | — | — |
| `PENDING_APPROVAL` | — | T3 | T4 | —（T11 待批） | — | — |
| `PENDING_CHECKIN` | — | — | — | T5/T6 | T7 | — |
| `CHECKED_IN` | — | — | — | — | — | T9 |
| `COMPLETED` | — | — | — | — | — | — |
| `CANCELLED` | — | — | — | — | — | — |
| `NO_SHOW` | — | — | — | — | — | — |
| `REJECTED` | — | — | — | — | — | — |

规则：**终态不可再变更**。任何对终态的操作都返回 `30011`，不做「幂等成功」处理（避免前端误判为可再次取消）。唯一例外：重复调用 `cancel` 于已 `CANCELLED` 的预约同样返回 `30011`，不重复扣分。

---

## 4. 状态守卫（谁能做、校验什么）

| 动作 | 身份要求 | 数据范围 | 事务要求 |
|---|---|---|---|
| 创建 | 登录用户 | 只能以本人身份（`user_id` 取 Token） | 锁场地行 → 全量校验 → 插入 → 审计 |
| 取消 / 结束 | 本人 | `booking.user_id == 当前用户` | 锁预约行（`FOR UPDATE`）后判断状态 |
| 审批 | `VENUE_ADMIN` / `COLLEGE_ADMIN` | `_check_venue_scope`（`venues.py:299-315`） | 锁场地行 → 锁预约行 → 复核 → 更新 → 审计 |
| 待审批列表 | `VENUE_ADMIN` / `COLLEGE_ADMIN` | 同左，空范围返回空列表 | 只读 |

**加锁顺序全局固定：先场地行，后预约行。** 取消/结束只锁预约行，不反向获取场地锁，避免与审批形成环。

**关于「事务边界」的必要更正**：认证依赖 `get_current_user` 已用 `db.get(User, user_id)`（`api/deps.py:52`）开启事务，实测 `in_transaction()` 由 `False` → `True`，连接隔离级别为 `REPEATABLE READ`。因此业务代码**不掌握**事务起点，也就**不能**要求「场地行锁是第一条语句」。

可执行的等价手段：

1. 场地行全程用 `SELECT ... FOR UPDATE` 取（当前读，跳过旧快照，同时提供同场地互斥）；
2. **冲突查询必须是锁定读**（`FOR UPDATE`），不能是普通 `SELECT`——否则沿用认证阶段建立的旧快照，两个并发请求都会判定「无冲突」；
3. 读场地用 `execution_options={"populate_existing": True}`，避免 identity map 中的旧对象掩盖「刚被停用」。

上述结论来自本轮只读验证（场地锁互斥实测通过、隔离级别实测为 RR），**50 并发业务结果尚未实测**，见 Q7。

---

## 5. 特殊规则匹配流程

### 5.1 时序

```text
创建请求
  │
  ├─ 1. 读取场地（含 status / capacity / hours / maintenances）
  ├─ 2. 执行契约 §3.3 第 3–12 步（身份、状态、时间、开放、维护、冲突、计数、容量）
  ├─ 3. 读取该场地启用规则：SELECT * FROM venue_special_rules
  │      WHERE venue_id = :id AND is_enabled = 1 ORDER BY rule_type
  ├─ 4. 规则入参完整性校验（规则启用 ⇒ 对应字段必填，否则 30018）
  ├─ 5. 逐条匹配，收集命中规则
  ├─ 6. 命中 ≥1 → status = PENDING_APPROVAL，写 matched_rules 快照
  │      命中 = 0 → status = PENDING_CHECKIN，matched_rules = NULL
  ├─ 7. 生成 booking_no（Q5）
  ├─ 8. INSERT bookings + INSERT audit_logs（同事务）
  └─ 9. COMMIT，返回 BookingDetail
```

### 5.2 匹配算法（伪代码，与实现一一对应）

```python
def match_special_rules(rules: list[VenueSpecialRule], payload: BookingCreateRequest) -> list[RuleHit]:
    hits: list[RuleHit] = []
    for rule in rules:                      # 已过滤 is_enabled=1，按 rule_type 排序
        if rule.rule_type == RULE_TYPE_PARTICIPANTS_THRESHOLD:
            threshold = rule.config["min_participants"]
            if payload.expected_participants >= threshold:
                hits.append(RuleHit(rule, {"field": "expected_participants",
                                           "operator": ">=", "value": payload.expected_participants}))
        elif rule.rule_type == RULE_TYPE_ACTIVITY_TYPE:
            if payload.activity_type in rule.config["activity_types"]:
                hits.append(RuleHit(rule, {"field": "activity_type",
                                           "operator": "in", "value": payload.activity_type}))
        elif rule.rule_type == RULE_TYPE_EXTERNAL_PARTICIPANTS:
            if payload.has_external_participants is True:      # 必须显式 True，None/False 均不命中
                hits.append(RuleHit(rule, {"field": "has_external_participants",
                                           "operator": "is_true", "value": True}))
        elif rule.rule_type == RULE_TYPE_SPECIAL_EQUIPMENT:
            requested = set(payload.requested_equipment or [])
            configured = set(rule.config["equipment_types"])
            if requested & configured:                          # 交集非空即命中
                hits.append(RuleHit(rule, {"field": "requested_equipment",
                                           "operator": "intersects",
                                           "value": sorted(requested & configured)}))
    return hits
```

伪代码中的 `rule.config["min_participants"]` / `["activity_types"]` / `["equipment_types"]` 均为**假定键存在**的写法。实现时必须包一层取值校验：缺键或类型不符 → 抛业务异常 → 上层转 `400 / 30018`（fail-closed），**不允许** `try/except KeyError: pass`。

### 5.3 四类规则的判定口径（必须逐条对齐）

| 规则类型 | `config` 结构 | 命中条件 | 边界 |
|---|---|---|---|
| `PARTICIPANTS_THRESHOLD` | `{"min_participants": int}` | `expected_participants >= min_participants` | **含等号**：阈值 30、人数 30 → 命中（「达到 30 人」需审批） |
| `ACTIVITY_TYPE` | `{"activity_types": [str]}` | `activity_type ∈ activity_types` | 精确匹配，不做前缀/模糊；空数组合法但不命中 |
| `EXTERNAL_PARTICIPANTS` | `{}` | `has_external_participants is True` | `False`/`None` 均不命中 |
| `SPECIAL_EQUIPMENT` | `{"equipment_types": [str]}` | `requested_equipment ∩ equipment_types ≠ ∅` | **任一命中即命中**（不是「全部」）；空数组不命中 |

配置合法性由 S3-5 的规则保存接口保证（`schemas/venue_special_rule.py`），匹配侧不重复做结构校验。但**规则配置异常时必须失败关闭（fail-closed）**：

| 异常 | 处理 |
|---|---|
| `config` 缺键（如无 `min_participants`） | **不创建预约**，返回 `400 / 30018` |
| `config` 类型不符（如 `equipment_types` 不是数组） | 同上 |
| `config` 引用了不存在的枚举值 | 同上 |
| 服务端 | 记 `ERROR` 日志（含 `venue_id`、`rule_id`、原因），**不**返回 JSON 原文/堆栈给客户端 |
| 明确禁止 | 不得「记 `WARNING` 后按不命中继续创建」——那等于把审批要求静默降级为免审批，学生可借此绕过 |

这是**有意的取舍**：一条坏配置会让该场地暂时无法预约，而不是在无人察觉的情况下放行。与《Booking 数据模型冻结方案》§5.1 严格一致，两处若出现分歧以本节为准并立即修正另一处。

「含等号」与「任一交集」是 A4-06 的验收关键点，必须在测试中显式覆盖边界值。

### 5.4 `matched_rules` 快照生成

```python
snapshot = {
    "version": 1,
    "evaluated_at": now_iso,
    "rule_set_size": len(enabled_rules),
    "rules": [
        {"rule_id": h.rule.id, "rule_type": h.rule.rule_type,
         "config": h.rule.config, "basis": h.basis}
        for h in sorted(hits, key=lambda x: x.rule.id)
    ],
} if hits else None
```

写入约束（与《Booking 数据模型冻结方案》§4.2、§5 一致）：

- 命中才写，未命中写 `NULL`；
- `rules` 非空且按 `rule_id` 升序（同输入必得同输出，便于断言）；
- `config` 为判定时原样复制，后续规则被改不影响历史；
- 不含姓名/学号/手机号。

### 5.5 规则变更对既有预约的影响

| 场景 | 行为 |
|---|---|
| 规则配置被修改 | 已创建预约的 `matched_rules` 不变；新预约按新配置判定 |
| 规则被禁用（`is_enabled=0`） | 已进入 `PENDING_APPROVAL` 的不受影响，仍需审批；新预约不再命中 |
| 规则被删除 | 同上；快照中的 `rule_id` 可能已不存在，展示层只读快照，不反查 |
| 场地停用 | 不改变既有预约状态；审批时复核会因 `30007` 拒绝通过（A4-12） |

---

## 6. 审批复核（A4-12 的核心）

审批通过**不复用**创建时的校验结果，必须在锁定后重新执行：

```text
-- 事务已由认证依赖开启（RR），此处不加 BEGIN
SELECT ... FROM venues   WHERE id = :venue_id   FOR UPDATE;   -- ① 场地（当前读，populate_existing）
SELECT ... FROM bookings WHERE id = :booking_id FOR UPDATE;   -- ② 预约（当前读）
assert booking.status == 'PENDING_APPROVAL' else 30011
assert venue.status == 'ENABLED' else 30007
assert booking 时段 ⊆ 当日开放时段 else 30009
assert 与 maintenance 无重叠 else 30007
SELECT 1 FROM bookings
 WHERE venue_id = :venue_id AND id <> :booking_id
   AND status IN ('PENDING_APPROVAL','PENDING_CHECKIN','CHECKED_IN')
   AND start_at < :booking_end AND end_at > :booking_start
 FOR UPDATE;                                                  -- ③ 当前读 + 排除自身
assert 无返回行 else 30004
assert booking.start_at > now else 30006
UPDATE bookings SET status=..., approved_by=..., approved_at=..., approve_comment=...
INSERT audit_logs (action='booking_approve'|'booking_reject')
COMMIT
```

第 ③ 步的两个细节缺一不可：`id <> :booking_id`（否则永远与自己冲突）、`FOR UPDATE`（否则读到旧快照）。

拒绝（`REJECT`）路径：仅校验状态与权限，**不执行**场地可用性复核（驳回不需要场地可用）；写入 `REJECTED` 与意见。

**为什么要复核**：创建到审批之间存在时间差，期间场地可能被停用、被加入维护窗口，或出现其它预约（例如同一时段先被普通预约占用）。不复核会出现「审批通过后仍然冲突」的双占。

---

## 7. 状态与数据的一致性不变量（测试必须断言）

| 编号 | 不变量 | 验证方式 |
|---|---|---|
| I-1 | `status` ∈ 7 值 | DB CHECK `ck_bookings_status` 已强制 |
| I-2 | 若 `matched_rules IS NOT NULL`，则**结构成立**：`version = 1`、`rules` 长度 ≥ 1、每条 `rule_type` ∈ 四类枚举、每条含 `rule_id`/`config`/`basis` | 创建后与审批后各抽样断言；**不能**写成「`matched_rules` 非空 ⇒ status ∈ 某集合」——那只是把 7 个状态列一遍，没有约束力 |
| I-3 | `status = PENDING_APPROVAL` ⇒ `matched_rules` 非空（创建侧保证） | 创建后立即断言；注意反向不成立（审批后状态变了但快照保留） |
| I-4 | `CHECKED_IN` ⇒ `check_in_at` 非空；`COMPLETED` ⇒ `check_in_at` 非空；**`NO_SHOW` ⇒ `check_in_at` 为空**（未签到才叫爽约） | 阶段五/六断言；`NO_SHOW` 若出现非空 `check_in_at` 即为缺陷 |
| I-5 | `status = REJECTED` ⇒ `approved_by`、`approved_at` 非空 | 审批驳回后断言 |
| I-6 | `credit_deduction` ∈ {NULL, 0, 5, 20}（名义值，与账户实际变化解耦） | 阶段四只产生 NULL/0/5 |
| I-7 | **任意两个同场地的活跃预约，半开区间不得重叠**：不存在 a≠b 使 `a.start_at < b.end_at AND a.end_at > b.start_at` | 并发用例 A4-15 + 常规冲突用例；不是「开始与结束时间都相同才算重复」 |
| I-8 | 同一用户活跃预约数 ≤ 2（`PENDING_APPROVAL`/`PENDING_CHECKIN`/`CHECKED_IN`），与业务规则 C-12 完全一致 | A4-14；第 3 条必须被拒 |
| I-9 | 时段释放：`CANCELLED`/`REJECTED`/`COMPLETED` 后，该时段重新可预约 | 取消后重查空档 |
| I-10 | **终态无出边**：`COMPLETED`/`CANCELLED`/`NO_SHOW`/`REJECTED` 不得再迁移到任何状态（含重复取消、重复审批、重复结束） | 对终态逐一调用动作，断言 `30011` 且状态不变、`credit_deduction` 不二次变化 |
| I-11 | 提前结束的时序：`actual_end_at` 非空，且 `check_in_at < actual_end_at < end_at` | 构造 `CHECKED_IN` 后调用 `finish`；`now >= end_at` 时调用应返回 `30011` |

> 关于 I-2：命中快照在审批通过/取消/完成后仍保留，用于解释「这条预约当初为何被审」。因此**不能**用「快照存在 ⇔ 状态为待审批」做约束，只能约束快照自身的结构合法性。
> 关于 I-4：此前草案把 `NO_SHOW` 与 `CHECKED_IN`/`COMPLETED` 并列要求 `check_in_at` 非空，属逻辑错误——爽约的定义恰恰是**没有**签到。

---

## 8. 与阶段三资产的对接点

| 阶段三资产 | 复用方式 | 禁止做法 |
|---|---|---|
| `_ACTIVE_BOOKING_STATUSES`（`venues.py:70`） | 直接 import 或上移为共享常量 | 在预约模块重新定义一份 |
| `_affected_bookings` 半开区间（`venues.py:485-498`） | 抽取为公共函数 `has_conflict(db, venue_id, start, end, exclude_id=None)` | 复制一份略有差异的 SQL |
| `_hours_of` / `weekday` 语义（`venues.py:126`） | 空档与创建校验共用同一读取函数 | 前端自行算开放时间作为最终判定 |
| `core/special_rules.py` 枚举 | 匹配与 Schema 校验共用 | 新建 `activity_type` 枚举或中文映射表 |
| `_write_audit`（`venues.py:82-98`） | 预约审计沿用同事务写法（`target_type='booking'`） | 审计在 commit 之后再写 |
| `_check_venue_scope`（`venues.py:299-315`） | 审批权限直接复用 | 重新实现一套范围判断 |

---

## 9. 待确认事项

| 编号 | 事项 | 影响 | 状态 |
|---|---|---|---|
| D-1 | `PENDING_APPROVAL` 是否允许学生取消（T11） | 决定状态机边数、取消扣分口径与 A4-09 用例数 | **待负责人确认，确认前不加转移** |
| D-2 | 规则启用时字段「条件必填」是否采纳（防绕过） | 决定 `30018` 的触发面与前端必填校验 | **待确认，草案按采纳实现** |
| D-5 | 驳回是否强制填写意见 | 决定 422 还是业务码；推荐「驳回必填、≤255」 | **待确认** |
| D-10 | `capacity` 是硬上限还是「填了才校验」 | 影响创建校验第 12 步与 `expected_participants` 必填性 | **待确认** |
| Q3 | `finish` 的 `+5` 与 `cancel` 的 `-5` 是否通过统一积分服务 | 决定 T6/T9 是否写 `credit_records`、`credit_change` 取值口径 | **待确认（需梁润怡书面 Review）** |
| Q7 | 并发锁的最终实现（场地行锁 + 冲突查询当前读 + READ COMMITTED 备选） | 决定 T1/T2/T3 的事务写法与 A4-15 结论 | **待确认，未实测 50 并发** |
| 本文件 §5.3 | 规则配置异常 fail-closed | 决定坏配置场地的可用性与 `30018` 触发面 | **待确认** |

上述任一项确认后，本文件对应行改为「已确认」，并同步更新契约草案与模型冻结方案。

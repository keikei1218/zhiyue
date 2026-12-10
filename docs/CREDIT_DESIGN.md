# 智约平台 信用治理设计说明（阶段六）

> 本文档描述阶段六「积分、停权与申诉」的统一设计与实现要点，供阶段七及后续维护参考。

## 1. 设计目标

建立「学生预约行为 → 积分变化 → 信用余额/流水 → 停权判定 → 申诉返还」的完整信用治理闭环，并保证：

- 余额与流水严格一致（NFR-A03）；
- 关键写入事务一致、可审计；
- 历史 NO_SHOW 不重复结算；
- 前端不能绕过停权拦截、不能自行计算最终积分。

## 2. 积分规则（业务规则卡 V1.1）

| 事件 | 积分变动 | 事件类型（CreditRecord.type） |
|---|---|---|
| 初始账户 | 100 | — |
| 正常完成 / 提前结束 | +5 | `COMPLETE` |
| 开始前 ≥30 分钟取消 | 0（不写流水） | — |
| 开始前 <30 分钟取消 | -5 | `CANCEL_LATE` |
| 爽约（NO_SHOW） | -min(20, 当前分) | `NO_SHOW` |
| 申诉通过 | +原爽约实际扣分 | `APPEAL_REFUND` |

- 积分范围 0–100（`CreditAccount` 的 `ck_credit_accounts_score_range` 约束）。
- 爽约实际扣分 = `min(20, 当前分)`，下限 0；CreditRecord 记**实际变更值**。
- 任何积分变动同时写 `CreditAccount.score` 与 `CreditRecord`，`balance_after` 与实际余额一致。

## 3. 停权规则

- 爽约扣分后余额 ≤50 且**当前无有效停权**时，触发 7 天停权（截止时间由服务端统一北京时间计算）。
- 停权期间再次爽约**不重置**原停权截止时间（`_has_active_suspension` 判定已停权则不叠加）。
- 停权判定口径：`suspended_until > now` 才视为停权；到期（`now >= suspended_until`）即恢复，不返回过期的停权时间。
- 停权恢复后再次爽约，若扣分后仍 ≤50，可再次触发新停权。
- 预约创建后端强制拦截（`create_booking` 锁用户行后检查），隐藏前端按钮无法绕过。

## 4. 统一信用服务（S6-1）

`app/services/credit_service.py` 提供：

- `clamp_score` / `actual_no_show_deduction`：封顶、下限、实际扣分计算；
- `is_suspension_active` / `suspension_due` / `should_trigger_suspension`：停权判定；
- `apply_credit_change`：原子变更余额 + 追加流水（调用方持有 CreditAccount 行锁）；
- `get_credit_summary` / `list_credit_records`：学生信用概览与流水查询。

**渐进式接入**：阶段四/五已有的积分逻辑（`booking_service` 的取消/提前结束、`no_show_service` 的爽约结算）保留不动、不做重构，避免回归；统一服务作为**申诉返还 + 停权 + 查询**的新入口，并复用同一套 `CreditAccount`/`CreditRecord`，不新建第二套积分体系。

## 5. 历史 NO_SHOW 防重复结算

- 幂等三重保证：Booking 行锁 + 锁内状态复核 + `NoShowSettlement.booking_id` 唯一约束。
- 阶段六**不重跑**阶段五已结算的 NO_SHOW；`NoShowSettlement` 与 `CreditRecord.related_booking_id + type='NO_SHOW'` 作为历史结算识别依据。
- 申诉返还读取 `NoShowSettlement.deducted_score`（存负值，取绝对值）作为「实际扣分」，非固定 20。

## 6. 申诉闭环（S6-3）

- 数据结构：`Appeal`（booking_id 唯一约束，一条爽约一条申诉）+ `NoShowSettlement` + `CreditRecord` + `AuditLog`。
- 提交：本人 + 预约已 `NO_SHOW` + 存在结算记录 + 距结算 ≤3 天 + 无重复申诉。
- 审核通过（单事务）：锁定申诉 + 结算 + 信用账户 → 返还实际扣分（受 0–100 上限）→ 撤销该爽约关联且仍有效的停权 → 写 CreditRecord + AuditLog → 提交。
- 审核驳回：仅记录意见/审核人/时间，保留扣分与停权，不返还。
- 防重复：`Appeal.status` 状态机 + `booking_id` 唯一约束 + 锁内复核，并发审核仅一次成功。

## 7. 锁序（与全项目一致，禁止反转）

```
Venue -> User -> Booking -> CreditAccount
```

申诉审核追加锁定 `NoShowSettlement`（在 Booking 之后、CreditAccount 之前）。

## 8. 数据模型

- 复用 `CreditAccount`（score + suspended_until）、`CreditRecord`（type/change/balance_after/reason/related_booking_id）、`NoShowSettlement`（deducted_score/suspension_applied/settled_at）、`AuditLog`、`Appeal`。
- 阶段六**未新增 Alembic 迁移**：所需表结构与字段在 0001 初始迁移中已存在，无需变更。
